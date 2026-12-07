"""``QueuedLyricWriter``: the web API's lyric writer runs the write in the worker, bounded.

WEB_AND_MINI_APP_BUILD_PLAN §10, go-live item 1. Every failure of the queue — Redis refusing
the enqueue, a worker that never answers, a result that does not decode — is a
``LyricQueueUnavailableError`` (the route's 503), never a raise; a writer failure in the worker
comes back as ``LyricJobFailedError`` with only its code.
"""

from __future__ import annotations

import asyncio
from typing import Any

import pytest

from bayram.app.lyrics import LyricWriter
from bayram.app.lyrics.queued import (
    WEB_LYRICS_JOB_NAME,
    WEB_LYRICS_JOB_PREFIX,
    LyricJobFailedError,
    LyricQueueUnavailableError,
    QueuedLyricWriter,
    decode_brief,
    decode_outcome,
    encode_brief,
    encode_outcome,
)
from bayram.contracts import Err, Ok, err, ok
from bayram.errors import ErrorCode, LlmParseError
from tests.conftest import make_brief, make_lyrics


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
    """Records every enqueue and delete; answers with ``answer`` (or raises ``refuse``)."""

    def __init__(
        self, answer: Any = None, *, delay_s: float = 0.0, refuse: Exception | None = None
    ) -> None:
        self.answer = answer
        self.delay_s = delay_s
        self.refuse = refuse
        self.enqueued: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []
        self.deleted: list[str] = []

    async def enqueue_job(
        self, function: str, *args: Any, _job_id: str | None = None, _expires: float | None = None
    ) -> _Job | None:
        if self.refuse is not None:
            raise self.refuse
        self.enqueued.append((function, args, {"_job_id": _job_id, "_expires": _expires}))
        assert _job_id is not None
        return _Job(_job_id, self.answer, delay_s=self.delay_s)

    async def delete(self, *names: str) -> int:
        self.deleted.extend(names)
        return len(names)


def test_the_brief_and_the_lyric_survive_the_wire() -> None:
    brief = make_brief()
    decoded = decode_brief(encode_brief(brief))
    assert isinstance(decoded, Ok)
    assert decoded.value == brief

    lyrics = make_lyrics()
    back = decode_outcome(encode_outcome(ok(lyrics)))
    assert isinstance(back, Ok)
    assert back.value == lyrics


def test_a_failure_crosses_the_wire_as_its_code_only() -> None:
    failure = LlmParseError("raw vendor text with a name in it", provider="x", is_retryable=True)
    wire = encode_outcome(err(failure))

    assert wire == {"ok": False, "error": {"code": "PARSE_FAILED", "retryable": True}}
    back = decode_outcome(wire)
    assert isinstance(back, Err)
    assert isinstance(back.error, LyricJobFailedError)
    assert back.error.error_code is ErrorCode.PARSE_FAILED
    assert back.error.is_retryable


@pytest.mark.parametrize("payload", [None, "text", {"ok": True, "lyrics": {"title": ""}}, {}])
def test_an_unreadable_answer_is_the_queue_being_unavailable(payload: Any) -> None:
    back = decode_outcome(payload)
    assert isinstance(back, Err)
    assert isinstance(back.error, LyricQueueUnavailableError)


def test_a_brief_that_does_not_decode_is_an_err() -> None:
    decoded = decode_brief({"occasion": "nonsense"})
    assert isinstance(decoded, Err)
    assert decoded.error.error_code is ErrorCode.INVALID_INPUT


async def test_the_writer_enqueues_the_named_job_and_returns_the_lyric() -> None:
    lyrics = make_lyrics()
    queue = _Queue(encode_outcome(ok(lyrics)))
    writer = QueuedLyricWriter(queue, wait_s=5.0, poll_delay_s=0.01)
    assert isinstance(writer, LyricWriter)

    result = await writer.write_lyrics(make_brief())

    assert isinstance(result, Ok)
    assert result.value == lyrics
    [(function, args, options)] = queue.enqueued
    assert function == WEB_LYRICS_JOB_NAME == "write_web_lyrics"
    assert args == (encode_brief(make_brief()),)
    assert str(options["_job_id"]).startswith(WEB_LYRICS_JOB_PREFIX)
    # A job the caller gave up on is dropped unrun by the worker.
    assert options["_expires"] == 5.0
    # The answer holds a name: it is deleted the moment it is read.
    assert queue.deleted == [f"arq:result:{options['_job_id']}"]


async def test_two_writes_are_two_jobs() -> None:
    queue = _Queue(encode_outcome(ok(make_lyrics())))
    writer = QueuedLyricWriter(queue, wait_s=5.0, poll_delay_s=0.01)

    await writer.write_lyrics(make_brief())
    await writer.write_lyrics(make_brief())

    ids = {options["_job_id"] for _, _, options in queue.enqueued}
    assert len(ids) == 2


async def test_a_worker_that_does_not_answer_in_time_is_unavailable() -> None:
    queue = _Queue(encode_outcome(ok(make_lyrics())), delay_s=5.0)
    writer = QueuedLyricWriter(queue, wait_s=0.05, poll_delay_s=0.01)

    result = await writer.write_lyrics(make_brief())

    assert isinstance(result, Err)
    assert isinstance(result.error, LyricQueueUnavailableError)
    assert result.error.is_retryable


async def test_redis_refusing_the_enqueue_is_unavailable() -> None:
    queue = _Queue(refuse=ConnectionError("redis down"))
    writer = QueuedLyricWriter(queue, wait_s=1.0)

    result = await writer.write_lyrics(make_brief())

    assert isinstance(result, Err)
    assert isinstance(result.error, LyricQueueUnavailableError)
    assert queue.enqueued == []


@pytest.mark.parametrize("raised", [RuntimeError("boom"), TimeoutError()])
async def test_a_job_that_raised_in_the_worker_is_unavailable(raised: Exception) -> None:
    queue = _Queue(raised)
    writer = QueuedLyricWriter(queue, wait_s=1.0, poll_delay_s=0.01)

    result = await writer.write_lyrics(make_brief())

    assert isinstance(result, Err)
    assert isinstance(result.error, LyricQueueUnavailableError)


async def test_a_worker_side_writer_failure_is_a_job_failure_not_unavailable() -> None:
    queue = _Queue({"ok": False, "error": {"code": "UPSTREAM_5XX", "retryable": True}})
    writer = QueuedLyricWriter(queue, wait_s=1.0, poll_delay_s=0.01)

    result = await writer.write_lyrics(make_brief())

    assert isinstance(result, Err)
    assert isinstance(result.error, LyricJobFailedError)
    assert result.error.error_code is ErrorCode.UPSTREAM_5XX


def test_a_non_positive_wait_is_refused() -> None:
    with pytest.raises(ValueError):
        QueuedLyricWriter(_Queue(), wait_s=0)
