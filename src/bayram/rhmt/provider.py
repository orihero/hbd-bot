"""The checkout provider for Rahmat (rhmt.uz / MultiCard).

Implements ``bayram.checkout.CheckoutProvider``:
  - Opens a PaymentIntent row (provider="rhmt", public_ref as invoice_id)
  - Contacts Rahmat REST API to create an invoice and get checkout_url
  - Records the invoice uuid in ``rhmt_invoices`` — every one, a re-press included — so the
    worker's reconcile poll can ask Rahmat about a payment whose callback never arrived
    (``WEB_AND_MINI_APP_BUILD_PLAN §4.0 F5``)
  - Returns unpaid Purchase(checkout_url=...) to redirect customer
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Final, Protocol

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bayram.checkout import (
    ChannelIntentOpener,
    PaymentIntent,
    PaymentIntentOpener,
    Product,
    Purchase,
    PurchaseRequest,
)
from bayram.contracts import Err, Language, Result, SaleChannel, err, ok
from bayram.db.guard import run_guarded
from bayram.db.rhmt_sql import record_rhmt_invoice
from bayram.errors import CheckoutError, CheckoutPausedError
from bayram.logging import get_logger
from bayram.rhmt.client import RhmtClient
from bayram.rhmt.ports import RHMT_PROVIDER_NAME

__all__ = [
    "RHMT_PROVIDER_NAME",
    "RhmtCheckoutProvider",
    "RhmtInvoiceStore",
    "SqlRhmtInvoiceStore",
]

_LOG = get_logger(__name__)

_PAUSED_MESSAGE: Final[str] = "the checkout rail is paused; no intent was opened"


class RhmtInvoiceStore(Protocol):
    """The one write the bot needs after Multicard mints an invoice: remember its uuid.

    ADDITIVE, like :class:`~bayram.checkout.PaymentIntentOpener` beside it: it inserts a row
    for an intent that is still open and grants nothing, so it does not widen what a bot
    process can do to money. Keyed by ``public_ref`` because that is what
    :class:`~bayram.checkout.PaymentIntent` carries. Never raises.
    """

    async def record_invoice(
        self, *, public_ref: str, rhmt_uuid: str, now: datetime
    ) -> Result[bool]: ...


class SqlRhmtInvoiceStore:
    """:class:`RhmtInvoiceStore` over :func:`bayram.db.rhmt_sql.record_rhmt_invoice`.

    One short transaction behind :func:`bayram.db.guard.run_guarded`, which turns a database
    failure into an ``Err`` instead of an exception in the bot — ``SqlCheckoutUzPaymentStore``'s
    shape. A re-pressed pay button mints another invoice on the same intent; every one is kept
    and polled, because the customer can pay any link still in the chat. That is logged at
    INFO with the count, so an operator can see a customer holding several live links.
    """

    __slots__ = ("_sessions",)

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = session_factory

    async def record_invoice(
        self, *, public_ref: str, rhmt_uuid: str, now: datetime
    ) -> Result[bool]:
        async def _write() -> bool:
            async with self._sessions.begin() as session:
                recorded, earlier = await record_rhmt_invoice(
                    session, public_ref=public_ref, rhmt_uuid=rhmt_uuid, now=now
                )
            if recorded and earlier:
                _LOG.info(
                    "a rahmat intent got another invoice; every one of them is polled",
                    extra={
                        "event": "rhmt.invoice_added",
                        "public_ref": public_ref,
                        "rhmt_uuid": rhmt_uuid,
                        "earlier_invoices": earlier,
                    },
                )
            return recorded

        return await run_guarded("rhmt.record_invoice", _write, public_ref=public_ref)


class RhmtCheckoutProvider:
    """Starts a Rahmat payment by opening a PaymentIntent and calling Rahmat's invoice API.

    Satisfies ``bayram.checkout.CheckoutProvider`` structurally without subclassing it.
    """

    name: str = RHMT_PROVIDER_NAME

    def __init__(
        self,
        opener: PaymentIntentOpener,
        client: RhmtClient,
        *,
        invoices: RhmtInvoiceStore,
        store_id: int,
        callback_url: str,
        return_url: str,
        is_sandbox: bool,
        plan_songs: int,
        plan_days: int,
        language_of: Callable[[], Language],
        paused: Callable[[], Awaitable[bool]],
        channel_opener: ChannelIntentOpener | None = None,
    ) -> None:
        """``channel_opener`` is the web API's: the same store as ``opener``, typed so it may
        record a sale channel and a web draft. The bot passes none, and a request for another
        channel is then refused before any intent is opened (WEB_AND_MINI_APP_BUILD_PLAN §4.4).
        """
        self._opener = opener
        self._channel_opener = channel_opener
        self._client = client
        self._invoices = invoices
        self._store_id = store_id
        self._callback_url = callback_url
        self._return_url = return_url
        self._is_sandbox = is_sandbox
        self._plan_songs = plan_songs
        self._plan_days = plan_days
        self._language_of = language_of
        self._paused = paused

    async def charge(self, request: PurchaseRequest) -> Result[Purchase]:
        """Open an intent and call Rahmat API to obtain checkout_url. Never raises."""
        if await self._is_rail_paused():
            _LOG.info(
                "a purchase was refused because the checkout rail is paused",
                extra={
                    "telegram_user_id": request.telegram_user_id,
                    "product": request.product.value,
                    "idempotency_key": request.idempotency_key,
                },
            )
            return err(
                CheckoutPausedError(
                    _PAUSED_MESSAGE,
                    context={
                        "product": request.product.value,
                        "idempotency_key": request.idempotency_key,
                    },
                )
            )

        language = self._language_of()
        lang_code = language.value if isinstance(language, Language) else str(language)

        intent_res = await self._open_intent(request, lang_code)

        if isinstance(intent_res, Err):
            _LOG.error(
                "failed to open payment intent for rhmt",
                extra={"error": intent_res.error.to_log_dict()},
            )
            return intent_res

        intent = intent_res.value

        try:
            return_url = self._return_url_for(request, intent.public_ref)
        except ValueError as exc:
            # Unreachable for a reference the database minted; refused rather than sent to
            # the bot's return page, where a web buyer would be lost.
            _LOG.error(
                "a per-purchase return url could not be derived; no invoice was created",
                extra={"event": "rhmt.return_url_refused", "public_ref": intent.public_ref},
            )
            return err(
                CheckoutError(
                    "the purchase's return url could not be derived",
                    context={"public_ref": intent.public_ref, "detail": str(exc)},
                )
            )

        # The amount from the INTENT, never from the request — Payme and checkout.uz make the same
        # choice. ``open_intent`` is insert-or-ignore on the idempotency key, and a redirect rail
        # deliberately reuses the key for a second press on the same Confirm screen, so on a
        # replay the row comes back at the amount it was OPENED at while ``request`` carries
        # today's price. Those differ whenever the price moved in between — an operator changing
        # ``BAYRAM_SINGLE_SONG_PRICE_MINOR`` and restarting the bot while a Confirm screen is
        # still open is enough (§4.0 F1). An invoice at the request's amount would then be paid
        # in full and refused by the callback as an amount mismatch against the row: money
        # taken, nothing settled. The row is what the callback checks, so the row is what
        # Rahmat must be asked to collect.
        invoice_res = await self._client.create_invoice(
            store_id=self._store_id,
            amount_minor=intent.amount_minor,
            invoice_id=intent.public_ref,
            callback_url=self._callback_url,
            return_url=return_url,
            language=lang_code,
            ttl_s=_seconds_left(intent.valid_until),
        )
        if isinstance(invoice_res, Err):
            _LOG.error(
                "failed to create invoice at rhmt",
                extra={"error": invoice_res.error.to_log_dict()},
            )
            return invoice_res

        invoice = invoice_res.value
        # Recorded BEFORE the link is handed out, ``checkoutuz``'s rule: a link the customer can
        # pay is a link the worker's poll must be able to ask about, or a lost callback is money
        # taken with nothing to reconcile it against (§4.0 F5). A link whose uuid could not be
        # recorded is withheld; the invoice it belongs to is then payable by nobody, and its uuid
        # is logged in full so an operator can find it if that ever proves wrong.
        recorded = await self._invoices.record_invoice(
            public_ref=intent.public_ref, rhmt_uuid=invoice.uuid, now=datetime.now(UTC)
        )
        if isinstance(recorded, Err) or not recorded.value:
            _LOG.error(
                "a rahmat invoice was created and could not be recorded; not handed out",
                extra={
                    "event": "rhmt.invoice_unrecorded",
                    "public_ref": intent.public_ref,
                    "rhmt_uuid": invoice.uuid,
                    "intent_not_open": not isinstance(recorded, Err),
                },
            )
            if isinstance(recorded, Err):
                return recorded
            return err(
                CheckoutError(
                    "the rahmat intent is no longer open; the payment page was withheld",
                    context={"public_ref": intent.public_ref},
                )
            )

        _LOG.info(
            "rahmat invoice created successfully",
            extra={
                "public_ref": intent.public_ref,
                "rhmt_uuid": invoice.uuid,
                "checkout_url": invoice.checkout_url,
            },
        )

        return ok(
            Purchase(
                product=request.product,
                provider=RHMT_PROVIDER_NAME,
                reference=intent.public_ref,
                # The intent's, for the reason given at ``create_invoice`` above: this is the
                # amount the customer will actually be asked for.
                amount_minor=intent.amount_minor,
                currency=intent.currency,
                is_paid=False,
                checkout_url=invoice.checkout_url,
            )
        )

    async def _open_intent(self, request: PurchaseRequest, lang_code: str) -> Result[PaymentIntent]:
        """Open the intent — through the channel opener for anything but a bot purchase.

        A bot request takes exactly the call it always did. A web or Mini App request must be
        recorded as one, or the settlement would treat the intent as the bot's and look for a
        chat the buyer may not have; without a channel opener it is refused, nothing opened.
        """
        is_plan = request.product is Product.STARTER
        plan_songs = self._plan_songs if is_plan else None
        plan_days = self._plan_days if is_plan else None
        if request.channel is SaleChannel.BOT and request.web_draft_id is None:
            return await self._opener.open_intent(
                telegram_user_id=request.telegram_user_id,
                product=request.product,
                amount_minor=request.amount_minor,
                currency=request.currency,
                idempotency_key=request.idempotency_key,
                language=lang_code,
                merchant_id=str(self._store_id),
                is_sandbox=self._is_sandbox,
                plan_songs=plan_songs,
                plan_days=plan_days,
                resume_order_id=request.resume_order_id,
                provider=RHMT_PROVIDER_NAME,
            )
        if self._channel_opener is None:
            _LOG.error(
                "a non-bot purchase reached a rahmat provider that cannot record its channel",
                extra={"event": "rhmt.channel_unrecordable", "channel": request.channel.value},
            )
            return err(
                CheckoutError(
                    "this rail cannot record the purchase's sale channel; nothing was opened",
                    context={"channel": request.channel.value},
                )
            )
        return await self._channel_opener.open_intent(
            telegram_user_id=request.telegram_user_id,
            product=request.product,
            amount_minor=request.amount_minor,
            currency=request.currency,
            idempotency_key=request.idempotency_key,
            language=lang_code,
            merchant_id=str(self._store_id),
            is_sandbox=self._is_sandbox,
            plan_songs=plan_songs,
            plan_days=plan_days,
            resume_order_id=request.resume_order_id,
            provider=RHMT_PROVIDER_NAME,
            channel=request.channel,
            web_draft_id=request.web_draft_id,
        )

    def _return_url_for(self, request: PurchaseRequest, public_ref: str) -> str:
        """The request's own return URL when it carries one, else the process-wide value.

        WEB_AND_MINI_APP_BUILD_PLAN §4.2 item 1. The request carries a server-side derivation
        over the intent's ``public_ref`` (``bayram.app.checkout.return_urls``), never a client
        string; a bot request carries none and gets exactly the URL it always did.
        """
        if request.return_url is None:
            return self._return_url
        derived = request.return_url(public_ref)
        return derived if derived else self._return_url

    async def _is_rail_paused(self) -> bool:
        """Read the pause switch, failing open if the check fails."""
        try:
            return bool(await self._paused())
        except Exception as exc:
            _LOG.warning(
                "failed to read checkout pause switch; failing open",
                extra={"error": str(exc)},
            )
            return False


#: Multicard's floor is not documented; a link that dies inside a minute is not a product.
_MIN_INVOICE_TTL_S: Final[int] = 60


def _seconds_left(valid_until: datetime) -> int:
    """How long the invoice may stay payable: exactly as long as our intent does.

    Multicard keeps an invoice payable for a day unless told otherwise, while the intent
    expires sooner. A payment in between reached a callback with nothing left to settle and
    the customer's money was kept. Matching the two closes that window at the source.
    """
    remaining = int((valid_until - datetime.now(UTC)).total_seconds())
    return max(_MIN_INVOICE_TTL_S, remaining)
