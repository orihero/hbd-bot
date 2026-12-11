"""The worker job that starts a web or Mini App song from the balance: ``start_web_song``.

The web API's ``POST /api/checkout/credit`` enqueues this through
:class:`bayram.app.ordering.queued.QueuedSongStarter` and waits for the answer. The web API may
not persist and enqueue an order itself (it does not import the runtime), and it never writes a
credit; this job does what the bot's Confirm button does, with the SAME
:class:`~bayram.app.ordering.service.OrderingService`:

1. re-read the draft through its owner (``SqlBackedWebDraftStore``, scoped to the buyer as the
   settlement's ``render_resume.web_draft_store`` is) and prove it is still the draft that was
   pressed — the order id the web API derived must equal the one derived from this read;
2. ``OrderingService.confirm`` with ``sells=True``: the draft gates, the entitlement refusal and
   the paywall second line, both READ-ONLY. ``sells=True`` is the line that matters: it makes
   the second line paywall a balance below one song whatever ``BAYRAM_CREDITS_ENFORCED`` says,
   so this path can never be a free song;
3. persist the order (on the session's channel, so a web buyer is never marked as having a bot
   chat) and queue ``deliver_to_library`` under the order's one job id
   (``ArqOrderSubmitter`` with a ``LibraryTarget``);
4. park the draft on the order, AFTER the submit, as the bot and the settlement do.

**No debit is taken here.** The render job takes the one debit (``CreditGatedPaymentProvider``
→ ``credits.charge``, keyed on the order id, answering ``ALREADY_PAID`` to a replay) and its end
states own every refund: a terminal failure refunds, and the stale-debit sweep refunds a job
that never came back. So a failure anywhere in this job costs the customer nothing, and there is
nothing here to compensate.

**One draft, one order.** The order id is the UUID5 over the whole draft. A second run for the
same draft finds the draft parked (``replay``) or the order already written. An order left in
``AUTHORIZED`` by a run whose enqueue failed is re-enqueued — ARQ ignores a duplicate job id —
and an order in any later state is NEVER re-enqueued: re-running a delivered order would bill
the vendors a second time.

**It never raises.** Every outcome returns :func:`bayram.app.ordering.queued.encode_outcome`'s
wire dict. Registered with ``max_tries=1``: the customer's next press is the retry, and it is
idempotent. Nothing here logs a name, a note or a lyric — only ids and reasons.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Final

from bayram.app.catalog.pricing import Pricing
from bayram.app.drafts.web_store import SqlBackedWebDraftStore
from bayram.app.identity import Account
from bayram.app.ordering.gates import DraftIncomplete, DraftNeedsLyric
from bayram.app.ordering.ids import order_id_for
from bayram.app.ordering.queued import (
    WEB_SONG_JOB_NAME,
    WEB_SONG_KEEP_RESULT_S,
    SongStartOutcome,
    SongStartReason,
    SongStartRequest,
    decode_request,
    encode_outcome,
)
from bayram.app.ordering.service import (
    ConfirmOutcome,
    OrderingService,
    Paywalled,
    Queued,
    QueueFailed,
    Refused,
)
from bayram.contracts import Err, Order, OrderState, Result
from bayram.db.base import utc_now
from bayram.db.web_drafts import SqlWebDrafts
from bayram.errors import (
    EntitlementError,
    InsufficientCreditsError,
    NotFoundError,
    TooManyOrdersInFlightError,
)
from bayram.logging import get_logger
from bayram.pipeline.worker import LIBRARY_JOB_NAME, job_id_for
from bayram.runtime.container import AppContainer
from bayram.runtime.render.targets import LibraryTarget
from bayram.runtime.render_resume import LibraryProgressTarget
from bayram.runtime.submitter import ArqOrderSubmitter

__all__ = [
    "WEB_SONG_JOB_NAME",
    "WEB_SONG_JOB_TIMEOUT_S",
    "WEB_SONG_KEEP_RESULT_S",
    "start_web_song",
]

_LOG = get_logger(__name__)

#: The job context's keys, re-stated (``jobs`` imports this module, not the other way round).
CONTAINER_CTX_KEY: Final[str] = "container"
REDIS_CTX_KEY: Final[str] = "redis"

#: The job's arq ``timeout``: a few short database round trips and one enqueue. Deliberately not
#: ``queue_job_timeout_s`` (sized for a music render).
WEB_SONG_JOB_TIMEOUT_S: Final[int] = 30

#: The rail the deployment's paywall offer is built over. Only ``is_paywalled`` is read from
#: that offer, and it depends on the balance alone (``build_offer``).
_WIRED_RAILS: Final[tuple[str, ...]] = ("rhmt",)


class _LibraryQueue:
    """``OrderQueue`` over the submitter, always into the buyer's library (no chat frame)."""

    __slots__ = ("_submitter",)

    def __init__(self, submitter: ArqOrderSubmitter) -> None:
        self._submitter = submitter

    async def submit(self, order: Order, *, chat_id: int, progress_message_id: int) -> Result[str]:
        return await self._submitter.submit(order, target=LibraryTarget())


def _answer(
    reason: SongStartReason, request: SongStartRequest | None = None, **extra: Any
) -> dict[str, Any]:
    order_id = (
        request.order_id
        if request is not None and reason in (SongStartReason.STARTED, SongStartReason.REPLAY)
        else None
    )
    log_extra: dict[str, Any] = {"event": f"worker.web_song.{reason.value}", **extra}
    if request is not None:
        log_extra["order_id"] = str(request.order_id)
        log_extra["channel"] = request.channel.value
    if reason in (SongStartReason.QUEUE_FAILED, SongStartReason.UNAVAILABLE):
        _LOG.warning("a web song could not be started", extra=log_extra)
    else:
        _LOG.info("a web song start was answered", extra=log_extra)
    return encode_outcome(SongStartOutcome(reason, order_id))


def _refusal_reason(error: Exception) -> SongStartReason:
    if isinstance(error, TooManyOrdersInFlightError):
        return SongStartReason.RENDER_IN_FLIGHT
    if isinstance(error, InsufficientCreditsError):
        return SongStartReason.NO_BALANCE
    if isinstance(error, EntitlementError):
        return SongStartReason.BLOCKED
    # ``meter_unreadable``'s StorageError, or anything else: nobody could read the balance.
    return SongStartReason.UNAVAILABLE


def _reason_for(outcome: ConfirmOutcome) -> SongStartReason:
    if isinstance(outcome, Queued):
        return SongStartReason.STARTED
    if isinstance(outcome, Paywalled):
        return SongStartReason.NO_BALANCE
    if isinstance(outcome, Refused):
        return _refusal_reason(outcome.error)
    if isinstance(outcome, DraftIncomplete | DraftNeedsLyric):
        return SongStartReason.DRAFT_INCOMPLETE
    if isinstance(outcome, QueueFailed):
        return SongStartReason.QUEUE_FAILED
    # MeterUnreadable, PaymentFailed, PaymentDeclined, NoProgressTarget: nothing was written.
    return SongStartReason.UNAVAILABLE


async def _requeue_if_never_started(redis: Any, order: Order) -> bool:
    """Re-enqueue an order an earlier run wrote but could not queue. ``False`` on a fault.

    Only ``AUTHORIZED``: the render job moves the order on as soon as it runs, so any later
    state means a job ran, and running it again would bill the vendors again. ARQ refuses a
    duplicate of a job id that is still queued or running, so this cannot double a live job.
    """
    if order.state is not OrderState.AUTHORIZED:
        return True
    try:
        await redis.enqueue_job(LIBRARY_JOB_NAME, str(order.id), _job_id=job_id_for(order.id))
    except (TimeoutError, OSError):
        return False
    return True


async def start_web_song(ctx: Mapping[str, Any], payload: object) -> dict[str, Any]:
    """Start the song ``payload`` names, paid from the balance. Never raises."""
    try:
        return await _start(ctx, payload)
    except Exception as exc:  # the contract is a wire dict, whatever went wrong underneath
        _LOG.exception(
            "the web song start raised",
            extra={"event": "worker.web_song.raised", "detail": type(exc).__name__},
        )
        return encode_outcome(SongStartOutcome(SongStartReason.UNAVAILABLE))


async def _start(ctx: Mapping[str, Any], payload: object) -> dict[str, Any]:
    container = ctx.get(CONTAINER_CTX_KEY)
    redis = ctx.get(REDIS_CTX_KEY)
    if (
        not isinstance(container, AppContainer)
        or container.session_factory is None
        or container.credits is None
        or redis is None
        or getattr(redis, "enqueue_job", None) is None
    ):
        # No meter means no paywall at all: refuse rather than start a song nobody pays for.
        return _answer(SongStartReason.UNAVAILABLE, detail="unwired")

    decoded = decode_request(payload)
    if isinstance(decoded, Err):
        return _answer(SongStartReason.UNAVAILABLE, detail="bad_request")
    request = decoded.value
    tg = request.telegram_user_id

    # 1. The draft, through its owner, and proof it is the one that was pressed.
    store = SqlBackedWebDraftStore(
        SqlWebDrafts(container.session_factory),
        draft_id=request.draft_id,
        telegram_user_id=tg,
        channel=request.channel,
    )
    parked = await store.read()
    if parked.draft is None:
        return _answer(SongStartReason.NO_DRAFT, request)
    if parked.is_render_in_flight:
        if parked.in_flight_order_id == str(request.order_id):
            return _answer(SongStartReason.REPLAY, request)
        return _answer(SongStartReason.ALREADY_ORDERED, request)
    if not parked.is_awaiting_render:
        return _answer(SongStartReason.DRAFT_INCOMPLETE, request)
    draft = parked.draft
    if order_id_for(tg, draft) != request.order_id:
        return _answer(SongStartReason.DRAFT_MOVED, request)

    # 2. An earlier run already wrote this order (then lost the enqueue, or the park).
    existing = await container.repository.get_order(request.order_id)
    if isinstance(existing, Err):
        if not isinstance(existing.error, NotFoundError):
            return _answer(SongStartReason.UNAVAILABLE, request, detail="order_unreadable")
    else:
        order = existing.value
        if order.telegram_user_id != tg:  # pragma: no cover - a UUID5 over the owner
            return _answer(SongStartReason.UNAVAILABLE, request, detail="foreign_order")
        if not await _requeue_if_never_started(redis, order):
            return _answer(SongStartReason.QUEUE_FAILED, request)
        await store.park(order_id=str(order.id), progress_message_id=0)
        return _answer(SongStartReason.REPLAY, request, state=order.state.value)

    # 3. The bot's own Confirm sequence, selling, into the library.
    settings = container.settings
    service = OrderingService(
        settings=settings,
        queue=_LibraryQueue(ArqOrderSubmitter(redis, container.repository)),
        payment=container.payment,
        clock=utc_now,
        # The RENDER gate's quote, deliberately still the env price: it authorises a CREDIT
        # debit against the no-op provider, never money, so the operator's live price has
        # nothing to change here (DECISIONS.md D34).
        amount_minor=settings.single_song_price_minor,
        currency=settings.kit_currency,
        meter=container.credits,
        sells=True,
        # The live catalogue, read once for this job (DECISIONS.md D34). It feeds only the
        # paywall second line, which reads the balance alone.
        pricing=await _live_pricing(container),
        wired_rails=_WIRED_RAILS,
    )
    outcome = await service.confirm(
        Account(telegram_user_id=tg, ui_language=draft.ui_language),
        draft,
        LibraryProgressTarget(telegram_user_id=tg),
        channel=request.channel,
    )
    reason = _reason_for(outcome)
    if isinstance(outcome, Queued):
        # 4. Park AFTER the submit, in one write. Never raises.
        await store.park(order_id=str(outcome.order.id), progress_message_id=0)
        if outcome.order.id != request.order_id:  # pragma: no cover - same draft, same UUID5
            return _answer(SongStartReason.UNAVAILABLE, request, detail="order_id_drift")
    return _answer(reason, request)


async def _live_pricing(container: AppContainer) -> Pricing:
    """The worker's live catalogue: env overlaid with the operator's settings, or env alone.

    Never ``None``: this job sells by construction (``sells=True``). The reader never raises.
    """
    if container.commerce is None:
        return Pricing.from_settings(container.settings)
    return Pricing.from_commerce(container.settings, await container.commerce.current())


if start_web_song.__name__ != WEB_SONG_JOB_NAME:  # pragma: no cover - import-time guard
    raise RuntimeError("start_web_song must be registered under WEB_SONG_JOB_NAME")
