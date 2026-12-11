"""``POST /api/checkout`` — pay for one draft's song on Rahmat, and get the payment page back.

WEB_AND_MINI_APP_BUILD_PLAN §2, §4.1 item 3 and §4.2; DECISIONS.md D30 (Rahmat only, soʻm
only, the single song only). The purchase runs through the SAME
:class:`bayram.app.checkout.CheckoutService` the bot's price buttons run, in the same order;
this route only decides what to hand it and how to answer.

**Signed in, always.** Telegram login is the pay step (WEB_AND_MINI_APP_PLAN §0): an anonymous
caller is 401. The draft is read through the account (``load_owned_draft``), so another
account's draft id is a 404 like an unknown one.

**The idempotency key is the client's ``Idempotency-Key`` header, inside our namespace**:
``web:{tg}:{draft_id}:{Idempotency-Key}:topup:rhmt``
(:func:`bayram.app.checkout.keys.web_idempotency_key`). The header must be 8–40 of
``[A-Za-z0-9_-]`` and is refused (400), never truncated. The same header pressed twice opens
ONE intent and answers the SAME ``intentRef`` (the ledger's insert-or-ignore), also when the two
presses are in flight at once. A new header is a new purchase only once the draft has no
payable intent left for the same song: while one is still open (another tab, a reload that
minted a new header) it is re-answered instead, so one draft can never be paid for twice.

**The draft must be able to render** — complete, with an approved lyric — because a web buyer
has no 🎬 button to press later: the payment's render marker is what starts their song when it
settles (D17), and a payment opened without one would be money with nothing to render. The
draft is moved onto its last step (``CONFIRM``) before the charge, compare-and-set on its
version, because that is the step the settlement resumes from. A draft whose render has
started is 409 ``already_ordered``.

**Server-side, never from the client:** the amount (``Pricing`` from ``DomainSettings``; the
answer quotes the INTENT's amount, which is what Rahmat will collect), the return URL
(``return_url_for(channel, public_ref)``, inside the provider), the sale channel and the draft
the intent renders from — both recorded on the intent. The channel is the SESSION's
(:attr:`bayram.webapi.identity.Caller.sale_channel`): ``web`` for the website's cookie,
``miniapp`` for a Mini App ``initData`` bearer, whose payer Rahmat sends back into the Mini App
(``t.me/<bot>/app?startapp=o_<ref>``). One edge is accepted: a draft whose payable intent was
opened on the other surface re-answers THAT intent (one payment per draft), channel and
return URL included.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any, Final, Literal
from uuid import UUID

from fastapi import APIRouter, Request
from pydantic import Field

from bayram.app.catalog.pricing import Pricing
from bayram.app.checkout.keys import InvalidIdempotencyKeyError, web_idempotency_key
from bayram.app.checkout.service import (
    ChargeRefused,
    CheckoutOutcome,
    CheckoutUnavailable,
    PaymentStarted,
)
from bayram.app.drafts.flow import WizardStep
from bayram.app.drafts.model import WizardDraft
from bayram.app.identity import Account
from bayram.app.ordering.ids import resumable_order_id
from bayram.checkout import Product
from bayram.db.web_drafts import DraftOwner
from bayram.errors import CheckoutPausedError
from bayram.logging import get_logger
from bayram.rhmt.ports import RhmtInvoiceStatus
from bayram.rhmt.service import RhmtSettleStatus, settle_rhmt_payment
from bayram.webapi.checkout_rail import WEB_RAIL, open_intent_key_for_draft
from bayram.webapi.container import WebApiContainer
from bayram.webapi.errors import WebApiErrorCode, WebApiProblemError
from bayram.webapi.identity import Caller, guard_write
from bayram.webapi.routers.drafts import ApiBody, load_owned_draft, save_document, version_conflict

__all__ = [
    "CHECKOUT_ROUTE",
    "IDEMPOTENCY_HEADER",
    "CheckoutBody",
    "build_checkout_router",
    "dev_settle_intent",
]

_LOGGER: Final = get_logger(__name__)

CHECKOUT_ROUTE: Final[str] = "/api/checkout"
#: The header a client names its purchase attempt in. Retried unchanged, it is the same purchase.
IDEMPOTENCY_HEADER: Final[str] = "Idempotency-Key"
#: The web order page a payer lands on (``return_url_for``'s path), for the SPA's own routing.
_ORDER_PAGE: Final[str] = "/o/{ref}"


class CheckoutBody(ApiBody):
    draft_id: UUID
    #: The web sells the single song only (no plan, WEB_AND_MINI_APP_PLAN §0).
    product: Literal["single"] = Field(default="single")


def _problem(code: WebApiErrorCode, message: str, **details: Any) -> WebApiProblemError:
    return WebApiProblemError(code, message, details=details or None)


def _signed_in_user(caller_tg: int | None) -> int:
    if caller_tg is None:
        raise _problem(WebApiErrorCode.AUTH_REQUIRED, "sign in with Telegram to pay")
    return caller_tg


def _answer(outcome: CheckoutOutcome) -> dict[str, Any]:
    """The outcome as the SPA reads it, or the problem that says why there is nothing to pay."""
    if isinstance(outcome, PaymentStarted):
        purchase = outcome.purchase
        return {
            "intentRef": purchase.reference,
            "checkoutUrl": outcome.checkout_url,
            # The INTENT's amount (the provider returns it): what Rahmat will collect, even
            # when the price changed since this purchase was first opened.
            "amountMinor": purchase.amount_minor,
            "currency": purchase.currency,
            "product": purchase.product.value,
            "orderPath": _ORDER_PAGE.format(ref=purchase.reference),
            "willStartSong": outcome.has_resume_marker,
        }
    if isinstance(outcome, CheckoutUnavailable):
        raise _problem(
            WebApiErrorCode.CHECKOUT_UNAVAILABLE,
            "the web checkout is unavailable right now",
            reason=outcome.reason,
        )
    if isinstance(outcome, ChargeRefused):
        if isinstance(outcome.error, CheckoutPausedError):
            raise _problem(WebApiErrorCode.CHECKOUT_PAUSED, "payments are paused; try again soon")
        _LOGGER.warning(
            "a web checkout was refused by the rail",
            extra={"event": "webapi.checkout.refused", **outcome.error.to_log_dict()},
        )
        raise _problem(WebApiErrorCode.CHECKOUT_FAILED, "the payment page could not be opened")
    # NowhereToPay, or anything that reached the fulfiller: a redirect rail never answers paid
    # at charge time, and ``RedirectOnly`` grants nothing — a defect to log, never a song.
    _LOGGER.error(
        "a web checkout ended without a payment page",
        extra={"event": "webapi.checkout.no_page", "outcome": type(outcome).__name__},
    )
    raise _problem(WebApiErrorCode.CHECKOUT_FAILED, "the payment page could not be opened")


#: The worker's "payment settled" job and its one-per-intent id, spelled as
#: ``bayram.payme.container`` spells them (this process may not import the gateway).
_NOTIFY_JOB: Final[str] = "notify_payment_settled"


def _dev_notifier(container: WebApiContainer) -> Callable[[str], Awaitable[None]] | None:
    queue = container.queue
    if queue is None:
        return None

    async def notify(public_ref: str) -> None:
        await queue.enqueue_job(_NOTIFY_JOB, public_ref, _job_id=f"{_NOTIFY_JOB}:{public_ref}")

    return notify


async def _dev_settle(container: WebApiContainer, answer: dict[str, Any]) -> bool:
    """DEV ONLY (``webapi_dev_free_checkout``): settle the intent just opened as if Rahmat's
    callback had said ``success``, through the rail's own settlement, so the render starts.

    The settings refuse the flag outside ``dev``; this re-checks so a mis-built settings
    object can never give a song away in production.
    """
    return await dev_settle_intent(container, answer["intentRef"], answer["amountMinor"])


async def dev_settle_intent(container: WebApiContainer, ref: str, amount_minor: int) -> bool:
    """:func:`_dev_settle` by reference — shared with the paid-extra name videos
    (NEW_YEAR_NAME_VIDEO_SPEC §10.6), whose settlement runs through the same Rahmat path."""
    if container.settings.environment != "dev":
        return False
    outcome = await settle_rhmt_payment(
        container.session_factory,
        invoice_id=ref,
        uuid=f"devfree-{ref}",
        status=RhmtInvoiceStatus.SUCCESS.value,
        amount_minor=amount_minor,
        now=container.clock(),
        notifier=_dev_notifier(container),
        source="dev_free_checkout",
    )
    _LOGGER.warning(
        "DEV free checkout settled a web intent without payment",
        extra={
            "event": "webapi.checkout.dev_free_settled",
            "public_ref": ref,
            "status": outcome.status.value,
        },
    )
    return outcome.status in (
        RhmtSettleStatus.SETTLED,
        RhmtSettleStatus.ALREADY_SETTLED,
        RhmtSettleStatus.ALREADY_CLAIMED,
    )


async def _lost_park_race(
    container: WebApiContainer,
    draft_id: UUID,
    caller: Caller,
    owner: DraftOwner,
    draft: WizardDraft,
) -> None:
    """Continue when a concurrent press parked the SAME draft on ``CONFIRM``; else 409.

    Two taps in flight at once both read the draft at one version and both try the move; one
    loses the compare-and-set. If the winner left exactly this draft on its last step, the loser
    is the same purchase and goes on to the same intent (the idempotency key) — a double tap
    must answer the same page twice, not a 200 and a 409. Any other change is a real conflict.
    """
    _, fresh, _ = await load_owned_draft(container, draft_id, caller)
    if fresh.step is WizardStep.CONFIRM and fresh.render_order_id is None and fresh.draft == draft:
        return
    raise await version_conflict(container, draft_id, owner)


def build_checkout_router() -> APIRouter:
    router = APIRouter(tags=["checkout"])

    @router.post(CHECKOUT_ROUTE)
    async def checkout(request: Request, body: CheckoutBody) -> dict[str, Any]:
        container: WebApiContainer = request.app.state.container
        caller = await guard_write(request, container)
        telegram_user_id = _signed_in_user(caller.telegram_user_id)
        try:
            idem_key = web_idempotency_key(
                telegram_user_id,
                str(body.draft_id),
                request.headers.get(IDEMPOTENCY_HEADER, ""),
                product=Product.SINGLE,
                rail=WEB_RAIL,
            )
        except InvalidIdempotencyKeyError as exc:
            raise _problem(WebApiErrorCode.IDEMPOTENCY_KEY_INVALID, str(exc)) from exc
        rail = container.rahmat
        if rail is None:
            raise _problem(
                WebApiErrorCode.CHECKOUT_UNAVAILABLE,
                "the web checkout is unavailable right now",
                reason="no_rail",
            )

        row, document, owner = await load_owned_draft(container, body.draft_id, caller)
        draft = document.draft
        if document.render_order_id is not None:
            raise _problem(WebApiErrorCode.ALREADY_ORDERED, "this draft's song has started")
        order_id = resumable_order_id(telegram_user_id, draft)
        if order_id is None:
            raise _problem(
                WebApiErrorCode.DRAFT_INCOMPLETE,
                "finish the draft and approve its lyrics before paying",
                missing=list(draft.missing_answers),
                hasLyrics=draft.lyrics is not None,
            )
        if document.step is not WizardStep.CONFIRM:
            # The settlement resumes only a draft parked on its last step (``is_awaiting_render``).
            confirmed = document.with_draft(draft, step=WizardStep.CONFIRM)
            if confirmed.step is not WizardStep.CONFIRM:
                raise _problem(
                    WebApiErrorCode.DRAFT_INCOMPLETE, "the draft cannot reach its last step"
                )
            if await save_document(container, row, owner, confirmed) is None:
                await _lost_park_race(container, body.draft_id, caller, owner, draft)

        # One payable intent per draft: a new header while an earlier intent for this same song
        # is still open re-answers that intent rather than opening a second payment.
        reused = await open_intent_key_for_draft(
            container.session_factory,
            web_draft_id=row.id,
            telegram_user_id=telegram_user_id,
            resume_order_id=order_id,
            now=container.clock(),
        )
        if reused is not None:
            idem_key = reused

        pricing = Pricing.from_settings(container.settings)
        service = rail.service(draft.ui_language, pricing)
        outcome = await service.start(
            Account(telegram_user_id=telegram_user_id, ui_language=draft.ui_language),
            Product.SINGLE,
            draft,
            WEB_RAIL,
            idem_key,
            channel=caller.sale_channel,
            web_draft_id=row.id,
        )
        answer = _answer(outcome)
        answer["devPaid"] = False
        if container.settings.webapi_dev_free_checkout:
            answer["devPaid"] = await _dev_settle(container, answer)
        _LOGGER.info(
            "a web checkout opened a payment page",
            extra={
                "event": "webapi.checkout.started",
                "public_ref": answer["intentRef"],
                "amount_minor": answer["amountMinor"],
                "channel": caller.sale_channel.value,
            },
        )
        return answer

    return router
