"""``QueuedSongStarter``: the web API's balance spend runs in the worker, bounded and merged.

Every press for one draft shares the job id ``webspend:<order_id>``; an enqueue that ARQ refuses
because that job exists reads the existing job's answer instead. A refusal's result is deleted
on read so the next press (after a top-up) is decided afresh; a start's is kept. Every queue
failure is a ``SongStartUnavailableError`` (the route's 503), never a raise.
"""

from __future__ import annotations

import asyncio
from typing import Any
from uuid import UUID, uuid4

import pytest
from arq.worker import JobExecutionFailed

from bayram.app.ordering.queued import (
    DEFAULT_SONG_WAIT_S,
    WEB_SONG_JOB_EXPIRES_S,
    WEB_SONG_JOB_NAME,
    QueuedSongStarter,
    SongStartOutcome,
    SongStartReason,
    SongStartRequest,
    SongStartUnavailableError,
    SongStillStartingError,
    decode_outcome,
    decode_request,
    encode_outcome,
    encode_request,
    song_job_id,
)
from bayram.contracts import Err, Ok, SaleChannel

_ORDER = UUID("6a1e2c9d-3b4f-4a8e-8c7d-1f2e3d4c5b6a")


def _request(**changes: Any) -> SongStartRequest:
    fields: dict[str, Any] = {
        "draft_id": UUID("0b8f3a52-4f7e-4c1a-9d1b-2b7c9a1e5f10"),
        "telegram_user_id": 8_100_000_000_123,
        "channel": SaleChannel.MINIAPP,
        "order_id": _ORDER,
    }
    fields.update(changes)
    return SongStartRequest(**fields)


class _Job:
    def __init__(self, job_id: str, answer: Any, *, delay_s: float = 0.0) -> None:
        self.job_id = job_id
        self._answer = answer
        self._delay_s = delay_s

    async def result(self, *, poll_delay: float = 0.5) -> Any:
        if self._delay_s:
            await asyncio.sleep(self._delay_s)
        if isinstance(self._answer, BaseException):
            raise self._answer
        return self._answer


class _Queue:
    """ARQ's pool: refuses a second enqueue of a live id, as ``enqueue_job`` does."""

    def __init__(
        self,
        answer: Any = None,
        *,
        delay_s: float = 0.0,
        refuse: Exception | None = None,
        existing: set[str] | None = None,
        existing_answer: Any = None,
    ) -> None:
        self.answer = answer
        self.delay_s = delay_s
        self.refuse = refuse
        self.live: set[str] = set(existing or ())
        # What an EXISTING job's ``result()`` gives (default: the fresh job's answer).
        self.existing_answer = answer if existing_answer is None else existing_answer
        self.enqueued: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []
        self.deleted: list[str] = []
        self.looked_up: list[str] = []

    async def enqueue_job(
        self, function: str, *args: Any, _job_id: str | None = None, _expires: float | None = None
    ) -> _Job | None:
        if self.refuse is not None:
            raise self.refuse
        assert _job_id is not None
        if _job_id in self.live:
            return None
        self.live.add(_job_id)
        self.enqueued.append((function, args, {"_job_id": _job_id, "_expires": _expires}))
        return _Job(_job_id, self.answer, delay_s=self.delay_s)

    async def delete(self, *names: str) -> int:
        self.deleted.extend(names)
        # Deleting ``arq:result:<id>`` frees the id, as it does in Redis.
        for name in names:
            self.live.discard(name.removeprefix("arq:result:"))
        return len(names)

    def job_for(self, job_id: str) -> _Job:
        self.looked_up.append(job_id)
        return _Job(job_id, self.existing_answer, delay_s=self.delay_s)


def _starter(queue: _Queue, *, wait_s: float = 5.0) -> QueuedSongStarter:
    return QueuedSongStarter(queue, job_for=queue.job_for, wait_s=wait_s, poll_delay_s=0.0)


def _started(reason: SongStartReason = SongStartReason.STARTED) -> dict[str, Any]:
    return encode_outcome(SongStartOutcome(reason, _ORDER))


# ---------------------------------------------------------------------------
# Wire format
# ---------------------------------------------------------------------------
def test_the_request_survives_the_wire() -> None:
    request = _request()

    wire = encode_request(request)
    decoded = decode_request(wire)

    assert wire == {
        "draftId": "0b8f3a52-4f7e-4c1a-9d1b-2b7c9a1e5f10",
        "telegramUserId": 8_100_000_000_123,
        "channel": "miniapp",
        "orderId": str(_ORDER),
    }
    assert isinstance(decoded, Ok)
    assert decoded.value == request


@pytest.mark.parametrize(
    "payload",
    [
        None,
        "x",
        {"draftId": "nope", "telegramUserId": 1, "channel": "web", "orderId": str(_ORDER)},
        {"draftId": str(_ORDER), "telegramUserId": "1", "channel": "web", "orderId": str(_ORDER)},
        {"draftId": str(_ORDER), "telegramUserId": True, "channel": "web", "orderId": str(_ORDER)},
        # A bot draft is never started from here: the bot has its own Confirm button.
        {"draftId": str(_ORDER), "telegramUserId": 1, "channel": "bot", "orderId": str(_ORDER)},
    ],
)
def test_a_request_this_module_did_not_write_is_refused(payload: object) -> None:
    assert isinstance(decode_request(payload), Err)


def test_every_outcome_survives_the_wire() -> None:
    for reason in SongStartReason:
        order_id = _ORDER if reason in (SongStartReason.STARTED, SongStartReason.REPLAY) else None
        decoded = decode_outcome(encode_outcome(SongStartOutcome(reason, order_id)))
        assert isinstance(decoded, Ok)
        assert decoded.value == SongStartOutcome(reason, order_id)


@pytest.mark.parametrize(
    "payload",
    [
        None,
        {"reason": "free_song", "orderId": None},
        {"reason": "started", "orderId": None},
        {"reason": "replay", "orderId": "not-a-uuid"},
    ],
)
def test_an_unknown_answer_is_unavailable(payload: object) -> None:
    decoded = decode_outcome(payload)

    assert isinstance(decoded, Err)
    assert isinstance(decoded.error, SongStartUnavailableError)


# ---------------------------------------------------------------------------
# The client
# ---------------------------------------------------------------------------
async def test_a_start_enqueues_under_the_drafts_one_job_id_and_keeps_the_answer() -> None:
    queue = _Queue(_started())

    result = await _starter(queue, wait_s=7.0).start(_request())

    assert isinstance(result, Ok)
    assert result.value == SongStartOutcome(SongStartReason.STARTED, _ORDER)
    ((name, args, options),) = queue.enqueued
    assert name == WEB_SONG_JOB_NAME
    assert args == (encode_request(_request()),)
    # The job outlives the wait, so a retry after a timeout joins it rather than queueing anew.
    assert options == {"_job_id": f"webspend:{_ORDER}", "_expires": WEB_SONG_JOB_EXPIRES_S}
    assert WEB_SONG_JOB_EXPIRES_S > 10 * DEFAULT_SONG_WAIT_S
    # A start is true for as long as it exists: its result is left for a duplicate press.
    assert queue.deleted == []


async def test_a_second_press_reads_the_first_presses_answer() -> None:
    queue = _Queue(_started(), existing={song_job_id(_ORDER)})

    result = await _starter(queue).start(_request())

    assert isinstance(result, Ok)
    assert result.value.order_id == _ORDER
    assert queue.enqueued == []
    assert queue.looked_up == [f"webspend:{_ORDER}"]


async def test_two_presses_at_once_share_one_job() -> None:
    queue = _Queue(_started(), delay_s=0.01)
    starter = _starter(queue)

    first, second = await asyncio.gather(starter.start(_request()), starter.start(_request()))

    assert isinstance(first, Ok) and isinstance(second, Ok)
    assert first.value.order_id == second.value.order_id == _ORDER
    assert len(queue.enqueued) == 1


async def test_a_refusal_is_forgotten_so_the_next_press_is_decided_afresh() -> None:
    queue = _Queue(encode_outcome(SongStartOutcome(SongStartReason.NO_BALANCE)))

    result = await _starter(queue).start(_request())

    assert isinstance(result, Ok)
    assert result.value.reason is SongStartReason.NO_BALANCE
    assert result.value.is_started is False
    assert queue.deleted == [f"arq:result:webspend:{_ORDER}"]


async def test_a_worker_that_does_not_answer_in_time_is_unavailable() -> None:
    queue = _Queue(_started(), delay_s=1.0)

    result = await _starter(queue, wait_s=0.05).start(_request())

    assert isinstance(result, Err)
    assert isinstance(result.error, SongStartUnavailableError)
    assert result.error.is_retryable


async def test_a_wait_that_runs_out_is_still_starting_and_the_next_press_joins_the_job() -> None:
    """The campaign rush: the job is queued behind renders. The re-press joins it, never twice."""
    queue = _Queue(_started(), delay_s=1.0)
    starter = _starter(queue, wait_s=0.05)

    first = await starter.start(_request())

    assert isinstance(first, Err)
    assert isinstance(first.error, SongStillStartingError)
    assert isinstance(first.error, SongStartUnavailableError)  # older callers still see a 503
    assert first.error.is_retryable
    assert queue.deleted == []  # the job keeps its place

    queue.delay_s = 0.0
    second = await starter.start(_request())

    assert isinstance(second, Ok)
    assert second.value.order_id == _ORDER
    assert len(queue.enqueued) == 1
    assert queue.looked_up == [f"webspend:{_ORDER}"]


async def test_a_redis_fault_is_unavailable_and_never_raises() -> None:
    queue = _Queue(refuse=OSError("redis down"))

    result = await _starter(queue).start(_request())

    assert isinstance(result, Err)
    assert isinstance(result.error, SongStartUnavailableError)
    assert not isinstance(result.error, SongStillStartingError)


async def test_an_unreadable_answer_is_unavailable_and_forgotten() -> None:
    queue = _Queue({"ok": True})

    result = await _starter(queue).start(_request())

    assert isinstance(result, Err)
    assert isinstance(result.error, SongStartUnavailableError)
    assert queue.deleted == [f"arq:result:webspend:{_ORDER}"]


async def test_a_failed_job_arq_stored_is_deleted_and_the_press_enqueued_afresh() -> None:
    """ARQ's own ``job expired`` result must not answer every press for the next hour."""

    queue = _Queue(
        _started(),
        existing={song_job_id(_ORDER)},
        existing_answer=JobExecutionFailed("job expired"),
    )

    result = await _starter(queue).start(_request())

    assert isinstance(result, Ok)
    assert result.value == SongStartOutcome(SongStartReason.STARTED, _ORDER)
    assert queue.looked_up == [f"webspend:{_ORDER}"]
    assert queue.deleted == [f"arq:result:webspend:{_ORDER}"]
    assert len(queue.enqueued) == 1


async def test_a_failed_job_that_cannot_be_cleared_is_unavailable_once() -> None:
    class _StuckQueue(_Queue):
        async def delete(self, *names: str) -> int:
            self.deleted.extend(names)
            raise OSError("redis down")

    queue = _StuckQueue(existing={song_job_id(_ORDER)}, existing_answer=RuntimeError("expired"))

    result = await _starter(queue).start(_request())

    assert isinstance(result, Err)
    assert isinstance(result.error, SongStartUnavailableError)
    assert queue.enqueued == []
    assert len(queue.looked_up) == 2


def test_the_wait_stays_under_the_proxy_read_timeout() -> None:
    assert 20 <= DEFAULT_SONG_WAIT_S < 100


def test_the_wait_must_be_positive() -> None:
    queue = _Queue()
    with pytest.raises(ValueError, match="positive"):
        QueuedSongStarter(queue, job_for=queue.job_for, wait_s=0)


def test_job_ids_differ_per_draft() -> None:
    assert song_job_id(_ORDER) != song_job_id(uuid4())
