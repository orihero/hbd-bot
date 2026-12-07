"""The web API's one rail: Rahmat, built here, over the store every other process writes to.

WEB_AND_MINI_APP_BUILD_PLAN §4.2 and §7 Q2 (the web API holds the Rahmat create-invoice
credential). DECISIONS.md D30: the web and the Mini App sell on Rahmat alone, soʻm only.

**Not** ``bayram.runtime.container.build_checkout``: that module loads the bot's whole machinery
(the import-boundary test forbids it here), and it builds every rail the bot sells on. This
builds exactly the Rahmat provider, with the bot's precedence for each value:

* credentials — :func:`bayram.webapi.boot.rhmt_credentials_for` (``.env.rhmt`` first, then this
  process's own dotenv for the application id and store id), the function the boot refusal
  judges, so the values checked are the values built from;
* the API host — :func:`bayram.webapi.boot.rhmt_base_url_for`;
* the callback URL — ``BAYRAM_RHMT_CALLBACK_URL`` here, else ``.env.rhmt``'s;
* the return URL is always DERIVED per purchase (``return_url_for(WEB, public_ref)``); the
  process value is a fallback the provider never reaches for a web request;
* the operator's pause and the owner's Rahmat switch are read from Redis per purchase, failing
  OPEN exactly as the bot's do (``bayram.payme.pause``, ``bayram.checkout_rails``, D28).

The intents are opened through ``bayram.db.payme.SqlPaymeLedger`` — the ledger the bot opens
its Rahmat intents through — as a :class:`~bayram.checkout.ChannelIntentOpener`, so each one
records ``channel = web`` and the draft it renders from. The provider is built per purchase
(cheap), because Rahmat's page language is the buyer's draft language; the HTTP client and its
token cache are shared.

**No fulfiller grants anything.** Rahmat is a redirect rail: ``charge`` always answers an
unpaid purchase with a link, and the credit is granted by the gateway's settlement. The
fulfiller handed to ``CheckoutService`` therefore refuses every call (:class:`RedirectOnly`),
so even a provider defect that reported a purchase paid could not grant a song from here.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Final
from uuid import UUID

import sqlalchemy as sa
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bayram.app.catalog.pricing import Pricing
from bayram.app.checkout.service import CheckoutService
from bayram.checkout import PaymentIntentState, PlanState, Purchase
from bayram.checkout_rails import read_rail_enabled
from bayram.contracts import Language, Result, err, ok
from bayram.db.models import PaymentIntentRow
from bayram.db.payme import SqlPaymeLedger
from bayram.entitlements import CreditBalance
from bayram.errors import CheckoutError
from bayram.logging import get_logger
from bayram.payme.pause import is_paused
from bayram.rhmt.client import RhmtClient
from bayram.rhmt.ports import RHMT_PROVIDER_NAME
from bayram.rhmt.provider import RhmtCheckoutProvider, SqlRhmtInvoiceStore
from bayram.rhmt.settings import RhmtSettings
from bayram.webapi.boot import rhmt_base_url_for, rhmt_credentials_for
from bayram.webapi.settings import WebApiSettings

__all__ = [
    "WEB_RAIL",
    "RedirectOnly",
    "WebRahmatRail",
    "build_web_rahmat_rail",
    "open_intent_key_for_draft",
]

_LOGGER: Final = get_logger(__name__)

#: The only rail the web and the Mini App sell on (D30).
WEB_RAIL: Final[str] = RHMT_PROVIDER_NAME


class RedirectOnly:
    """A :class:`~bayram.checkout.PurchaseFulfiller` that grants nothing, ever.

    ``CheckoutService`` only reaches its fulfiller on a PAID answer, which a redirect rail never
    gives at charge time. Refusing here makes that an invariant of this process rather than an
    assumption about Rahmat: the web API cannot write a credit or a plan.
    """

    async def fulfil_single(
        self, *, telegram_user_id: int, purchase: Purchase, idempotency_key: str
    ) -> Result[CreditBalance]:
        return err(_refusal(purchase))

    async def start_plan(
        self,
        *,
        telegram_user_id: int,
        purchase: Purchase,
        songs: int,
        days: int,
        idempotency_key: str,
    ) -> Result[PlanState]:  # pragma: no cover - the web sells no plan
        return err(_refusal(purchase))

    async def plan_for(self, telegram_user_id: int) -> Result[PlanState | None]:
        """No plan is offered on the web, so there is never one to show here."""
        return ok(None)


def _refusal(purchase: Purchase) -> CheckoutError:
    _LOGGER.error(
        "a web purchase was reported paid at charge time; nothing was granted",
        extra={"event": "webapi.checkout.paid_at_charge", "provider": purchase.provider},
    )
    return CheckoutError(
        "the web API never fulfils a purchase; the settlement grants it",
        context={"provider": purchase.provider, "reference": purchase.reference},
    )


@dataclass(frozen=True, slots=True)
class WebRahmatRail:
    """Everything a web Rahmat purchase needs, already built. Immutable."""

    ledger: SqlPaymeLedger
    client: RhmtClient
    invoices: SqlRhmtInvoiceStore
    store_id: int
    callback_url: str
    fallback_return_url: str
    is_sandbox: bool
    plan_songs: int
    plan_days: int
    paused: Callable[[], Awaitable[bool]]

    def provider(self, language: Language) -> RhmtCheckoutProvider:
        """A provider whose payment page speaks ``language``. Cheap; built per purchase."""
        return RhmtCheckoutProvider(
            self.ledger,
            self.client,
            invoices=self.invoices,
            store_id=self.store_id,
            callback_url=self.callback_url,
            return_url=self.fallback_return_url,
            is_sandbox=self.is_sandbox,
            plan_songs=self.plan_songs,
            plan_days=self.plan_days,
            language_of=lambda: language,
            paused=self.paused,
            channel_opener=self.ledger,
        )

    def service(self, language: Language, pricing: Pricing) -> CheckoutService:
        """``CheckoutService`` over this rail alone, with a fulfiller that grants nothing."""
        return CheckoutService(
            checkout=self.provider(language),
            purchases=RedirectOnly(),
            pricing=pricing,
            wired_rails=(WEB_RAIL,),
        )

    async def aclose(self) -> None:
        await self.client.aclose()


#: An intent a buyer may still pay: handed a page (``PENDING``) or mid-charge (``AWAITING``).
_PAYABLE: Final[tuple[PaymentIntentState, ...]] = (
    PaymentIntentState.PENDING,
    PaymentIntentState.AWAITING,
)


async def open_intent_key_for_draft(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    web_draft_id: UUID,
    telegram_user_id: int,
    resume_order_id: UUID,
    now: datetime,
) -> str | None:
    """The idempotency key of a still-payable web intent for this draft AS IT IS NOW, or ``None``.

    WEB_AND_MINI_APP_BUILD_PLAN §4.2: one draft, one payable payment. A second press with a new
    ``Idempotency-Key`` (another tab, a reload that minted a new key) while an earlier intent
    for the same draft and the same song (``resume_order_id``) is still open re-answers THAT
    intent, so two payments can never both settle for one song and strand a credit the web
    cannot spend. An intent for an earlier version of the draft (a different order id) is not
    reused: it would render the old draft, or be declined as ``draft_moved``. Newest first.
    """
    query = (
        sa.select(PaymentIntentRow.idempotency_key)
        .where(
            PaymentIntentRow.web_draft_id == web_draft_id,
            PaymentIntentRow.telegram_user_id == telegram_user_id,
            PaymentIntentRow.provider == WEB_RAIL,
            PaymentIntentRow.resume_order_id == resume_order_id,
            PaymentIntentRow.state.in_(_PAYABLE),
            PaymentIntentRow.valid_until > now,
        )
        .order_by(PaymentIntentRow.created_at.desc())
        .limit(1)
    )
    async with session_factory() as session:
        found = await session.scalar(query)
    return None if found is None else str(found)


def _pause_reader(redis: Redis[str]) -> Callable[[], Awaitable[bool]]:
    """The operator's pause OR the owner's Rahmat switch off. Both fail OPEN, like the bot's."""

    async def read() -> bool:
        if await is_paused(redis):
            return True
        return not await read_rail_enabled(redis, WEB_RAIL)

    return read


def build_web_rahmat_rail(
    settings: WebApiSettings,
    *,
    session_factory: async_sessionmaker[AsyncSession],
    redis: Redis[str],
    rhmt_settings: RhmtSettings | None = None,
) -> WebRahmatRail | None:
    """The Rahmat rail, or ``None`` when this process has no usable credentials.

    ``None`` is reachable only outside production — the boot refuses blank or placeholder
    Rahmat credentials in prod (``refuse_an_unsafe_rahmat``) — and makes ``POST /api/checkout``
    answer 503 rather than create invoices with invented values.
    """
    resolved = rhmt_settings or RhmtSettings.from_env()
    credentials = rhmt_credentials_for(settings, resolved)
    if credentials.missing():
        _LOGGER.warning(
            "no Rahmat credentials are configured; the web checkout answers 503",
            extra={
                "event": "webapi.boot.rhmt_unset",
                "environment": settings.environment,
                "variables": list(credentials.missing()),
            },
        )
        return None
    client = RhmtClient(
        application_id=credentials.application_id,
        secret=credentials.secret,
        base_url=rhmt_base_url_for(settings, resolved),
        is_sandbox=settings.rhmt_is_sandbox,
    )
    ledger = SqlPaymeLedger(
        session_factory,
        merchant_id=str(credentials.store_id),
        intent_ttl_s=settings.payme_intent_ttl_s,
    )
    return WebRahmatRail(
        ledger=ledger,
        client=client,
        invoices=SqlRhmtInvoiceStore(session_factory),
        store_id=credentials.store_id,
        callback_url=settings.rhmt_callback_url.strip() or resolved.rhmt_callback_url,
        fallback_return_url=resolved.rhmt_return_url,
        is_sandbox=settings.rhmt_is_sandbox,
        plan_songs=settings.starter_plan_songs,
        plan_days=settings.starter_plan_days,
        paused=_pause_reader(redis),
    )
