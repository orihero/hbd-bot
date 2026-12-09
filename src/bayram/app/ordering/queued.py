"""The queued song starter: the web API asks the WORKER to start a song from a draft, and waits.

The web and Mini App "use a song from my balance" press. The web API never writes a credit or
a plan (``bayram.webapi.checkout_rail.RedirectOnly``), and it may not import the runtime that
persists and enqueues an order. So ``POST /api/checkout/credit`` enqueues
:data:`WEB_SONG_JOB_NAME` — the worker's ``bayram.runtime.web_song_job.start_web_song``, which
runs the SAME :class:`bayram.app.ordering.service.OrderingService` ``confirm`` the bot's
Confirm button runs — and awaits its answer with a bounded wait, exactly as
:mod:`bayram.app.lyrics.queued` does for a lyric.

**Nothing is debited here or in that job.** Like the bot's Confirm, the job only passes the
read-only gates, writes the ``orders`` row and queues the library render. The one debit is
taken by the render job (``CreditGatedPaymentProvider`` → ``credits.charge``, keyed on the
order id), whose end states own every refund. A start that fails before the render runs has
therefore cost the customer nothing.

**One draft, one job.** The job id is ``webspend:<order_id>``, and the order id is the UUID5
over the whole draft (``bayram.app.ordering.ids.order_id_for``). ARQ refuses an enqueue while
that id is queued, running or holds a result, so a double tap, two tabs and a retry after a
timeout all read the SAME answer (:meth:`QueuedSongStarter.start` then reads the existing
job's result instead of starting a second one).

**A wait that runs out is not a failure.** The job keeps its place in the queue for
:data:`WEB_SONG_JOB_EXPIRES_S`, so :meth:`QueuedSongStarter.start` answers
:class:`SongStillStartingError` and the next press re-attaches to that same job.

**A refusal is not remembered.** A ``no_balance`` answer kept under the fixed id would also
answer a press made after a top-up, so :class:`QueuedSongStarter` deletes a refusal's result as
soon as it has read it, and so does a FAILED result ARQ stored itself (a job that expired in
the queue): that one is deleted and the press enqueued afresh. A ``started`` answer is kept for
:data:`WEB_SONG_KEEP_RESULT_S`: it is true for as long as it exists, and it holds no personal
data, only the order id.

**The wire format is plain JSON-shaped dicts**, both sides in this one module, so the web API
never unpickles a worker class. The job never raises.

This module imports no ``arq``: the queue is :class:`bayram.app.lyrics.queued.LyricQueue`'s
protocol, and the lookup of an existing job is handed in as ``job_for`` by the composition
root, so ``bayram.app`` stays free of a transport.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Final, Protocol
from uuid import UUID

from bayram.app.lyrics.queued import LyricQueue, QueuedLyricJob
from bayram.contracts import Err, Result, SaleChannel, err, ok
from bayram.errors import BayramError, ErrorCode
from bayram.logging import get_logger

__all__ = [
    "DEFAULT_SONG_WAIT_S",
    "WEB_SONG_JOB_EXPIRES_S",
    "WEB_SONG_JOB_NAME",
    "WEB_SONG_JOB_PREFIX",
    "WEB_SONG_KEEP_RESULT_S",
    "QueuedSongStarter",
    "SongStartOutcome",
    "SongStartReason",
    "SongStartRequest",
    "SongStartUnavailableError",
    "SongStarter",
    "SongStillStartingError",
    "decode_outcome",
    "decode_request",
    "encode_outcome",
    "encode_request",
    "song_job_id",
]

_LOGGER: Final = get_logger(__name__)

#: The arq function name the worker registers and the web API enqueues. A string across a
#: process boundary: ``tests/test_runtime/test_entrypoints.py`` pins it in the worker's list.
WEB_SONG_JOB_NAME: Final[str] = "start_web_song"

#: Job ids are ``webspend:<order_id>`` — deterministic per draft, so presses merge.
WEB_SONG_JOB_PREFIX: Final[str] = "webspend:"

#: How long the worker keeps the answer (seconds). A ``started`` answer is left to expire on
#: its own and re-answers a late duplicate press; a refusal is deleted on read.
WEB_SONG_KEEP_RESULT_S: Final[int] = 300

#: The default bounded wait (seconds). The job itself is a few short database writes and one
#: enqueue, but it shares the worker's one ARQ queue with the music renders, so after a campaign
#: broadcast it can sit behind a render backlog before a slot frees. The lyric writer's 90 s
#: minus a margin, still well under Cloudflare's 100-second proxy read timeout. A constant
#: rather than a setting on purpose.
DEFAULT_SONG_WAIT_S: Final[float] = 45.0

#: How long an unstarted job may wait in the queue (seconds) before ARQ drops it. Deliberately
#: much longer than the wait: a press that timed out leaves its job queued, the customer's retry
#: re-attaches to that SAME job (the enqueue answers ``None``) instead of starting a fresh one at
#: the back of the backlog, and a late run is safe because the job re-reads the draft and
#: refuses one that moved or was parked meanwhile (``bayram.runtime.web_song_job``).
WEB_SONG_JOB_EXPIRES_S: Final[float] = 900.0

_POLL_DELAY_S: Final[float] = 0.25
_RESULT_KEY_PREFIX: Final[str] = "arq:result:"
_WEB_CHANNELS: Final[frozenset[SaleChannel]] = frozenset({SaleChannel.WEB, SaleChannel.MINIAPP})


class SongStartReason(StrEnum):
    """How a start ended. A closed vocabulary; the web API maps each onto one answer."""

    #: The order was written and its render queued by this job.
    STARTED = "started"
    #: An earlier press already started this very draft's order; nothing new was done.
    REPLAY = "replay"
    #: The balance cannot pay for one song. Nothing was written.
    NO_BALANCE = "no_balance"
    #: Another render of this account is still unsettled (the in-flight cap).
    RENDER_IN_FLIGHT = "render_in_flight"
    #: The account is blocked.
    BLOCKED = "blocked"
    #: The draft is not complete, has no approved lyric, or is not on its last step.
    DRAFT_INCOMPLETE = "draft_incomplete"
    #: The draft changed after the press: it is no longer the draft whose order was named.
    DRAFT_MOVED = "draft_moved"
    #: The draft is already parked on a DIFFERENT order.
    ALREADY_ORDERED = "already_ordered"
    #: The draft is gone (expired, purged) or is not this account's.
    NO_DRAFT = "no_draft"
    #: The order was written but its render could not be queued. Nothing was debited.
    QUEUE_FAILED = "queue_failed"
    #: The worker could not decide (no wiring, an unreadable meter, a storage fault).
    UNAVAILABLE = "unavailable"


#: The two answers that name an order the customer can watch.
_STARTED_REASONS: Final[frozenset[SongStartReason]] = frozenset(
    {SongStartReason.STARTED, SongStartReason.REPLAY}
)


@dataclass(frozen=True, slots=True)
class SongStartRequest:
    """What the web API asks: start ``order_id`` from ``draft_id``, for this account."""

    draft_id: UUID
    telegram_user_id: int
    channel: SaleChannel
    #: ``order_id_for(telegram_user_id, draft)`` as the web API read the draft. The worker
    #: re-derives it from its own read and refuses (``draft_moved``) when they differ.
    order_id: UUID


@dataclass(frozen=True, slots=True)
class SongStartOutcome:
    """The worker's answer. ``order_id`` is set exactly for ``started`` and ``replay``."""

    reason: SongStartReason
    order_id: UUID | None = None

    @property
    def is_started(self) -> bool:
        return self.reason in _STARTED_REASONS


class SongStartUnavailableError(BayramError):
    """The worker could not be asked, or did not answer in time. The route answers 503."""

    code = ErrorCode.UPSTREAM_TIMEOUT
    default_is_retryable = True


class SongStillStartingError(SongStartUnavailableError):
    """The wait ran out while this draft's job was queued or running. Not a failure.

    The job keeps its place for :data:`WEB_SONG_JOB_EXPIRES_S`, so a press after this one
    re-attaches to the SAME job (one draft, one job id, one order) and reads its answer, or
    finds the draft already parked on its order. The campaign rush, when the spend waits behind
    music renders on the worker's one queue, is the case this names. The route answers it
    with its own code so the screen can say "in the queue, press again" rather than "failed".
    """


class SongStarter(Protocol):
    """Start the song a draft describes, paid from the account's balance."""

    async def start(self, request: SongStartRequest) -> Result[SongStartOutcome]: ...


def song_job_id(order_id: UUID) -> str:
    """The one job id every press for this order's draft shares."""
    return f"{WEB_SONG_JOB_PREFIX}{order_id}"


# ---------------------------------------------------------------------------
# Wire format
# ---------------------------------------------------------------------------
def encode_request(request: SongStartRequest) -> dict[str, Any]:
    """The request as JSON-shaped data, for the job's argument."""
    return {
        "draftId": str(request.draft_id),
        "telegramUserId": request.telegram_user_id,
        "channel": request.channel.value,
        "orderId": str(request.order_id),
    }


def _bad_request(reason: str) -> Result[SongStartRequest]:
    return err(
        BayramError(
            "the queued song request did not decode",
            code=ErrorCode.INVALID_INPUT,
            is_retryable=False,
            context={"reason": reason},
        )
    )


def decode_request(payload: object) -> Result[SongStartRequest]:
    """The job argument back as a :class:`SongStartRequest`, or an ``Err`` naming why not."""
    if not isinstance(payload, dict):
        return _bad_request("not_an_object")
    telegram_user_id = payload.get("telegramUserId")
    if not isinstance(telegram_user_id, int) or isinstance(telegram_user_id, bool):
        return _bad_request("telegram_user_id")
    try:
        draft_id = UUID(str(payload.get("draftId")))
        order_id = UUID(str(payload.get("orderId")))
        channel = SaleChannel(str(payload.get("channel")))
    except ValueError:
        return _bad_request("field")
    if channel not in _WEB_CHANNELS:
        return _bad_request("channel")
    return ok(
        SongStartRequest(
            draft_id=draft_id,
            telegram_user_id=telegram_user_id,
            channel=channel,
            order_id=order_id,
        )
    )


def encode_outcome(outcome: SongStartOutcome) -> dict[str, Any]:
    """The worker's answer as JSON-shaped data, for the job's return value."""
    return {
        "reason": outcome.reason.value,
        "orderId": None if outcome.order_id is None else str(outcome.order_id),
    }


def _unreadable(payload: object) -> Result[SongStartOutcome]:
    return err(
        SongStartUnavailableError(
            "the queued song job answered with an unreadable payload",
            context={"found": type(payload).__name__},
        )
    )


def decode_outcome(payload: object) -> Result[SongStartOutcome]:
    """The job's return value back as a :class:`SongStartOutcome`.

    Anything this module did not write — or a ``started``/``replay`` without an order id — is
    :class:`SongStartUnavailableError`: the queue answered with something other than a start.
    """
    if not isinstance(payload, dict):
        return _unreadable(payload)
    try:
        reason = SongStartReason(str(payload.get("reason")))
    except ValueError:
        return _unreadable(payload)
    raw_order = payload.get("orderId")
    order_id: UUID | None = None
    if raw_order is not None:
        try:
            order_id = UUID(str(raw_order))
        except ValueError:
            return _unreadable(payload)
    if reason in _STARTED_REASONS and order_id is None:
        return _unreadable(payload)
    return ok(SongStartOutcome(reason, order_id if reason in _STARTED_REASONS else None))


# ---------------------------------------------------------------------------
# The client
# ---------------------------------------------------------------------------
class QueuedSongStarter:
    """A :class:`SongStarter` that runs the start in the worker.

    ``job_for`` turns a job id into a handle on an EXISTING job (``arq.jobs.Job`` over the same
    pool), used when the enqueue answers ``None`` because this draft's job already exists.
    ``wait_s`` bounds the whole call. Never raises.
    """

    __slots__ = ("_job_for", "_poll_delay_s", "_queue", "_wait_s")

    def __init__(
        self,
        queue: LyricQueue,
        *,
        job_for: Callable[[str], QueuedLyricJob],
        wait_s: float = DEFAULT_SONG_WAIT_S,
        poll_delay_s: float = _POLL_DELAY_S,
    ) -> None:
        if wait_s <= 0:
            raise ValueError("wait_s must be positive")
        self._queue = queue
        self._job_for = job_for
        self._wait_s = wait_s
        self._poll_delay_s = poll_delay_s

    @property
    def wait_s(self) -> float:
        return self._wait_s

    async def start(self, request: SongStartRequest) -> Result[SongStartOutcome]:
        job_id = song_job_id(request.order_id)
        try:
            async with asyncio.timeout(self._wait_s):
                payload = await self._run(request, job_id)
        except TimeoutError:
            # The job outlives the wait (``WEB_SONG_JOB_EXPIRES_S``): the next press joins it.
            context: dict[str, Any] = {"job_id": job_id, "wait_s": self._wait_s}
            _LOGGER.warning(
                "the song start is still queued behind other jobs; the next press joins it",
                extra={"event": "webapi.spend.still_starting", **context},
            )
            return err(
                SongStillStartingError(
                    "the worker did not answer the song start in time", context=context
                )
            )
        except Exception as exc:  # the queue's own failure: Redis down, a vanished result
            return self._unavailable(
                "the song start could not be queued or read", job_id, detail=type(exc).__name__
            )
        decoded = decode_outcome(payload)
        if isinstance(decoded, Err) or not decoded.value.is_started:
            await self._forget(job_id)
        return decoded

    async def _run(self, request: SongStartRequest, job_id: str) -> Any:
        """Enqueue (or join) this draft's job and read its answer. Raises the queue's failures.

        A FAILED result stored under the fixed id — ARQ's ``job expired`` for a job no worker
        reached in time, or its timeout — would otherwise answer every later press until Redis
        drops it (the worker-wide ``queue_result_ttl_s``, an hour). It is not an answer the job
        gave (the job never raises), so it is deleted and the press is enqueued afresh, once.
        """
        for attempt in range(2):
            job = await self._queue.enqueue_job(
                WEB_SONG_JOB_NAME,
                encode_request(request),
                _job_id=job_id,
                _expires=WEB_SONG_JOB_EXPIRES_S,
            )
            if job is not None:
                return await job.result(poll_delay=self._poll_delay_s)
            # This draft's job is already queued, running or answered: the same press.
            try:
                return await self._job_for(job_id).result(poll_delay=self._poll_delay_s)
            except Exception as exc:
                if attempt:
                    raise
                _LOGGER.warning(
                    "an earlier song start job failed in the queue; starting afresh",
                    extra={
                        "event": "webapi.spend.stale_job_failure",
                        "job_id": job_id,
                        "detail": type(exc).__name__,
                    },
                )
                await self._forget(job_id)
        raise AssertionError("unreachable")  # pragma: no cover

    async def _forget(self, job_id: str) -> None:
        """Delete a refusal now it is read, so the next press is decided afresh."""
        try:
            await self._queue.delete(_RESULT_KEY_PREFIX + job_id)
        except Exception as exc:
            _LOGGER.warning(
                "the read song start result could not be deleted; it expires on its own",
                extra={"event": "webapi.spend.result_delete_failed", "detail": type(exc).__name__},
            )

    def _unavailable(
        self, message: str, job_id: str, *, detail: str | None = None
    ) -> Result[SongStartOutcome]:
        context: dict[str, Any] = {"job_id": job_id, "wait_s": self._wait_s}
        if detail is not None:
            context["detail"] = detail
        _LOGGER.error(message, extra={"event": "webapi.spend.queue_unavailable", **context})
        return err(SongStartUnavailableError(message, context=context))
