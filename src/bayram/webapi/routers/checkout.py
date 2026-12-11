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

**Or from the balance** — ``POST /api/checkout/credit`` and ``GET /api/balance``. An account
whose balance can pay for one song (credits, an active plan's songs and any allowance that is
due, exactly the bot's paywall rule: ``not is_blocked and credits >= RENDER_COST``) may start
the song from it instead of paying. This process still writes no credit and no order: after the
same draft checks and park on ``CONFIRM`` as a payment, it asks the worker
(:class:`bayram.app.ordering.queued.QueuedSongStarter`) to run the bot's own Confirm sequence,
and the render job takes the one debit and owns its refund. The guarantee that one draft is
spent at most once is the draft's own order id (``resumable_order_id``): it is the ``orders``
primary key, the render job's id, the spend job's id and the key ``credits.charge`` answers
``ALREADY_PAID`` on — so a double tap, two tabs or a retry after a timeout land on one order. A
draft already started answers 200 with that order (``isReplay``), so a retry reaches the song.
A wait that runs out while the job is still queued (the campaign rush: the spend shares the
worker's one queue with the renders) is 503 ``still_starting`` with ``Retry-After``, not a
failure: the job keeps its place, and the next press joins that same job.
The balance check here is a fast answer only; the worker's is the one that decides.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any, Final, Literal
from uuid import UUID

from fastapi import APIRouter, Request
from pydantic import Field

from bayram.app.catalog.catalog import RENDER_COST
from bayram.app.checkout.keys import InvalidIdempotencyKeyError, web_idempotency_key
from bayram.app.checkout.service import (
    ChargeRefused,
    CheckoutOutcome,
    CheckoutUnavailable,
    PaymentStarted,
)
from bayram.app.drafts.flow import WizardStep
from bayram.app.drafts.model import WizardDraft
from bayram.app.drafts.web_document import WebDraftDocument
from bayram.app.identity import Account
from bayram.app.ordering.gates import refusal_for
from bayram.app.ordering.ids import resumable_order_id
from bayram.app.ordering.queued import SongStartReason, SongStartRequest, SongStillStartingError
from bayram.checkout import Product
from bayram.contracts import Err
from bayram.db.web_drafts import DraftOwner, WebDraft
from bayram.errors import CheckoutPausedError, TooManyOrdersInFlightError
from bayram.logging import get_logger
from bayram.rhmt.ports import RhmtInvoiceStatus
from bayram.rhmt.service import RhmtSettleStatus, settle_rhmt_payment
from bayram.webapi.checkout_rail import WEB_RAIL, open_intent_key_for_draft
from bayram.webapi.container import WebApiContainer
from bayram.webapi.errors import WebApiErrorCode, WebApiProblemError
from bayram.webapi.identity import Caller, guard_write, resolve_caller
from bayram.webapi.routers.catalog import live_web_pricing
from bayram.webapi.routers.drafts import ApiBody, load_owned_draft, save_document, version_conflict

__all__ = [
    "BALANCE_ROUTE",
    "CHECKOUT_ROUTE",
    "CREDIT_ROUTE",
    "IDEMPOTENCY_HEADER",
    "STILL_STARTING_RETRY_AFTER_S",
    "CheckoutBody",
    "CreditBody",
    "build_checkout_router",
    "dev_settle_intent",
]

_LOGGER: Final = get_logger(__name__)

CHECKOUT_ROUTE: Final[str] = "/api/checkout"
#: Start the draft's song from the balance instead of paying.
CREDIT_ROUTE: Final[str] = "/api/checkout/credit"
#: The signed-in account's own balance, for the checkout screen.
BALANCE_ROUTE: Final[str] = "/api/balance"
#: The header a client names its purchase attempt in. Retried unchanged, it is the same purchase.
IDEMPOTENCY_HEADER: Final[str] = "Idempotency-Key"
#: The web order page a payer lands on (``return_url_for``'s path), for the SPA's own routing.
_ORDER_PAGE: Final[str] = "/o/{ref}"
#: The SPA's song page (``PATHS.song``): the progress a started order is watched on.
_SONG_PAGE: Final[str] = "/qoshiq/{order_id}"
#: Seconds the SPA is told to wait before pressing again after ``still_starting``.
STILL_STARTING_RETRY_AFTER_S: Final[int] = 5


class CheckoutBody(ApiBody):
    draft_id: UUID
    #: The web sells the single song only (no plan, WEB_AND_MINI_APP_PLAN §0).
    product: Literal["single"] = Field(default="single")


class CreditBody(ApiBody):
    draft_id: UUID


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
        if outcome.reason == "not_for_sale":
            # The operator switched the song off for sale (DECISIONS.md D34). Nothing charged.
            raise _problem(WebApiErrorCode.NOT_FOR_SALE, "the song is not for sale right now")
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


async def _park_on_confirm(
    container: WebApiContainer,
    row: WebDraft,
    owner: DraftOwner,
    document: WebDraftDocument,
    caller: Caller,
) -> None:
    """Move the draft onto its last step, compare-and-set on its version.

    The settlement and the balance spend both start only a draft parked on ``CONFIRM``
    (``is_awaiting_render``). A lost race against a double tap of the same draft goes on; a
    lost race against a real edit is a 409 (:func:`_lost_park_race`).
    """
    if document.step is WizardStep.CONFIRM:
        return
    confirmed = document.with_draft(document.draft, step=WizardStep.CONFIRM)
    if confirmed.step is not WizardStep.CONFIRM:
        raise _problem(WebApiErrorCode.DRAFT_INCOMPLETE, "the draft cannot reach its last step")
    if await save_document(container, row, owner, confirmed) is None:
        await _lost_park_race(container, row.id, caller, owner, document.draft)


def _song_started(order_id: str, *, is_replay: bool) -> dict[str, Any]:
    """The answer the SPA navigates on: the order, and the page its progress is shown on."""
    return {
        "orderId": order_id,
        "songPath": _SONG_PAGE.format(order_id=order_id),
        "isReplay": is_replay,
    }


def _spend_unavailable(reason: str) -> WebApiProblemError:
    return _problem(
        WebApiErrorCode.SERVICE_UNAVAILABLE,
        "the song could not be started right now; nothing was taken from the balance",
        reason=reason,
    )


def _no_balance(**details: Any) -> WebApiProblemError:
    return _problem(
        WebApiErrorCode.NO_BALANCE,
        "the balance cannot pay for a song; nothing was taken",
        **details,
    )


def _ordered_on(document: WebDraftDocument) -> str | None:
    """The order this draft is parked on, as a canonical UUID string, or ``None``."""
    if document.render_order_id is None:
        return None
    try:
        return str(UUID(document.render_order_id))
    except ValueError:
        return None


async def _balance_refusal(
    container: WebApiContainer, telegram_user_id: int, order_id: UUID
) -> None:
    """The fast, read-only balance check before anything is queued. Raises the refusal.

    The worker's own check (``OrderingService.confirm`` with ``sells=True``) is the one that
    decides; this one spares an account that cannot pay a trip through the queue.
    """
    credits = container.credits
    if credits is None:
        raise _spend_unavailable("no_meter")
    read = await credits.balance_for(telegram_user_id, exclude_order_id=order_id)
    if isinstance(read, Err):
        raise _spend_unavailable("balance_unreadable")
    state = read.value
    refusal = refusal_for(state, settings=container.settings, now=container.clock())
    if isinstance(refusal, TooManyOrdersInFlightError):
        raise _problem(WebApiErrorCode.RENDER_IN_FLIGHT, "another song is still being made")
    if refusal is not None or state.is_blocked or state.credits < RENDER_COST:
        raise _no_balance()


async def _answer_start(
    container: WebApiContainer,
    caller: Caller,
    draft_id: UUID,
    owner: DraftOwner,
    reason: SongStartReason,
    order_id: str | None,
) -> dict[str, Any]:
    """The worker's answer as the SPA reads it, or the problem that says why not."""
    if order_id is not None and reason in (SongStartReason.STARTED, SongStartReason.REPLAY):
        return _song_started(order_id, is_replay=reason is SongStartReason.REPLAY)
    if reason in (SongStartReason.NO_BALANCE, SongStartReason.BLOCKED):
        raise _no_balance()
    if reason is SongStartReason.RENDER_IN_FLIGHT:
        raise _problem(WebApiErrorCode.RENDER_IN_FLIGHT, "another song is still being made")
    if reason is SongStartReason.ALREADY_ORDERED:
        raise _problem(WebApiErrorCode.ALREADY_ORDERED, "this draft's song has started")
    if reason is SongStartReason.DRAFT_INCOMPLETE:
        raise _problem(WebApiErrorCode.DRAFT_INCOMPLETE, "the draft cannot start a song yet")
    if reason is SongStartReason.DRAFT_MOVED:
        raise await version_conflict(container, draft_id, owner)
    if reason is SongStartReason.NO_DRAFT:
        raise _problem(WebApiErrorCode.NOT_FOUND, "not found")
    raise _spend_unavailable(reason.value)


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
        await _park_on_confirm(container, row, owner, document, caller)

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

        # The LIVE price, read once at the press (DECISIONS.md D34): the intent is opened at it
        # and Rahmat charges the intent. A reused intent keeps the amount it was opened at,
        # and ``_answer`` quotes the intent's amount, so the SPA shows what will be collected.
        pricing = await live_web_pricing(container)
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

    @router.get(BALANCE_ROUTE)
    async def balance(request: Request) -> dict[str, Any]:
        """The caller's OWN balance. Takes no account id: the session is the only key."""
        container: WebApiContainer = request.app.state.container
        caller = await resolve_caller(request, container)
        telegram_user_id = caller.telegram_user_id
        if telegram_user_id is None:
            raise _problem(WebApiErrorCode.AUTH_REQUIRED, "sign in with Telegram to see a balance")
        credits = container.credits
        if credits is None:
            raise _spend_unavailable("no_meter")
        read = await credits.balance_for(telegram_user_id)
        if isinstance(read, Err):
            raise _spend_unavailable("balance_unreadable")
        state = read.value
        return {
            # Already counts an active plan's unminted songs and any allowance that is due.
            "songs": state.credits,
            "planSongsLeft": state.plan_songs_left,
            # The bot's paywall rule, plus "this process can start one at all".
            "canSpend": (
                container.song_starter is not None
                and not state.is_blocked
                and state.credits >= RENDER_COST
            ),
        }

    @router.post(CREDIT_ROUTE)
    async def spend(request: Request, body: CreditBody) -> dict[str, Any]:
        container: WebApiContainer = request.app.state.container
        caller = await guard_write(request, container)
        telegram_user_id = _signed_in_user(caller.telegram_user_id)
        starter = container.song_starter
        if starter is None or container.credits is None:
            raise _spend_unavailable("no_starter")

        row, document, owner = await load_owned_draft(container, body.draft_id, caller)
        started = _ordered_on(document)
        if started is not None:
            # A retry after a timeout, a second tab, or a song already paid by card: the song.
            return _song_started(started, is_replay=True)
        if document.render_order_id is not None:
            raise _problem(WebApiErrorCode.ALREADY_ORDERED, "this draft's song has started")
        draft = document.draft
        order_id = resumable_order_id(telegram_user_id, draft)
        if order_id is None:
            raise _problem(
                WebApiErrorCode.DRAFT_INCOMPLETE,
                "finish the draft and approve its lyrics before starting the song",
                missing=list(draft.missing_answers),
                hasLyrics=draft.lyrics is not None,
            )
        await _balance_refusal(container, telegram_user_id, order_id)
        await _park_on_confirm(container, row, owner, document, caller)

        outcome = await starter.start(
            SongStartRequest(
                draft_id=row.id,
                telegram_user_id=telegram_user_id,
                channel=caller.sale_channel,
                order_id=order_id,
            )
        )
        if isinstance(outcome, Err):
            # The wait ended, but the worker may have finished anyway: a parked draft is the
            # proof, and then the answer is the song rather than a "try again".
            _, fresh, _ = await load_owned_draft(container, body.draft_id, caller)
            recovered = _ordered_on(fresh)
            if recovered is not None:
                return _song_started(recovered, is_replay=True)
            if isinstance(outcome.error, SongStillStartingError):
                # The campaign rush: the job is queued behind renders and keeps its place.
                raise WebApiProblemError(
                    WebApiErrorCode.STILL_STARTING,
                    "the song is still waiting in the queue; press again, nothing was taken",
                    headers={"Retry-After": str(STILL_STARTING_RETRY_AFTER_S)},
                    details={"retryAfterS": STILL_STARTING_RETRY_AFTER_S},
                )
            raise _spend_unavailable("worker_unavailable")
        answer = await _answer_start(
            container,
            caller,
            body.draft_id,
            owner,
            outcome.value.reason,
            None if outcome.value.order_id is None else str(outcome.value.order_id),
        )
        _LOGGER.info(
            "a web song was started from the balance",
            extra={
                "event": "webapi.spend.started",
                "order_id": answer["orderId"],
                "is_replay": answer["isReplay"],
                "channel": caller.sale_channel.value,
            },
        )
        return answer

    return router
