"""The queued lyric writer: the web API asks the WORKER to write a lyric, and waits for it.

WEB_AND_MINI_APP_BUILD_PLAN §10, go-live item 1. The web API holds no LLM key (its boot refuses
one), so ``POST /api/drafts/{id}/lyrics`` cannot call the vendor itself. :class:`QueuedLyricWriter`
satisfies :class:`bayram.app.lyrics.LyricWriter` by enqueueing :data:`WEB_LYRICS_JOB_NAME` — the
worker's ``bayram.runtime.lyric_job.write_web_lyrics``, which runs the bot's own
``LlmContentWriter`` over the worker's LLM configuration — and awaiting its answer with a
bounded wait.

**Where it sits in the charge-before-write sequence.** :class:`bayram.app.lyrics.LyricService`
calls the writer only AFTER both caps passed and the surface stored the per-draft charge (the
route's compare-and-set). So every path through this class is a charged attempt: nothing here
can produce an uncharged write. What it adds is only the ways the attempt can fail without a
lyric — Redis refusing the enqueue, the worker not answering inside :attr:`wait_s`, an answer
that does not decode — and all of them come back as :class:`LyricQueueUnavailableError`, which
the route answers with 503 rather than the vendor's 502. The charge stays spent, exactly as a
vendor failure's does.

**A job the caller gave up on is not left to run.** It is enqueued with ``_expires`` equal to
the wait, so a worker that only reaches it after the caller left drops it instead of spending a
vendor call nobody will read. A job already running when the wait ends finishes and its answer
is discarded (the attempt was charged; that is the price of a bounded wait).

**The wire format is plain JSON-shaped dicts** — :func:`encode_brief` / :func:`decode_brief`
and :func:`encode_outcome` / :func:`decode_outcome`, both sides in this one module — so that
nothing the worker pickles can make this process import a worker class when it reads the
result. The job never raises; a failure travels as an ``error`` dict.

**Privacy.** The brief carries the recipient's name and the note, and the answer carries the
lyric. Both sit in Redis only as long as the job does: the result is kept for a few minutes at
most (the job's ``keep_result``) and :class:`QueuedLyricWriter` deletes it as soon as it has
read it. Nothing here logs the brief or the lyric.

This module imports no ``arq``: the queue is a protocol (``ArqRedis`` satisfies it), so
``bayram.app`` stays free of a transport and a test can drive it with a fake.
"""

from __future__ import annotations

import asyncio
import uuid
from typing import Any, Final, Protocol

from pydantic import ValidationError as PydanticValidationError

from bayram.contracts import Brief, Err, LyricDraft, Result, err, ok
from bayram.errors import BayramError, ErrorCode
from bayram.logging import get_logger

__all__ = [
    "DEFAULT_LYRIC_WAIT_S",
    "WEB_LYRICS_JOB_NAME",
    "WEB_LYRICS_JOB_PREFIX",
    "WEB_LYRICS_KEEP_RESULT_S",
    "LyricJobFailedError",
    "LyricQueue",
    "LyricQueueUnavailableError",
    "QueuedLyricJob",
    "QueuedLyricWriter",
    "decode_brief",
    "decode_outcome",
    "encode_brief",
    "encode_outcome",
]

_LOGGER: Final = get_logger(__name__)

#: The arq function name the worker registers and the web API enqueues. A string across a
#: process boundary: ``tests/test_runtime/test_entrypoints.py`` pins it in the worker's list.
WEB_LYRICS_JOB_NAME: Final[str] = "write_web_lyrics"

#: Job ids are ``weblyr:<uuid4>`` — every write is its own attempt, so the id never collapses
#: two of them, and the prefix tells an operator reading Redis whose job it is.
WEB_LYRICS_JOB_PREFIX: Final[str] = "weblyr:"

#: How long the worker keeps the answer (seconds). Long enough for a caller polling at
#: :data:`_POLL_DELAY_S` to read it, short because it holds a lyric with a name in it.
WEB_LYRICS_KEEP_RESULT_S: Final[int] = 120

#: The default bounded wait (seconds). Under Cloudflare's 100-second proxy read timeout, so the
#: browser gets our 503 rather than the edge's 524. ``BAYRAM_WEBAPI_LYRIC_WAIT_S`` overrides it.
DEFAULT_LYRIC_WAIT_S: Final[float] = 90.0

_POLL_DELAY_S: Final[float] = 0.25
_RESULT_KEY_PREFIX: Final[str] = "arq:result:"


class LyricQueueUnavailableError(BayramError):
    """The worker could not be asked, or did not answer in time. The route answers 503."""

    code = ErrorCode.UPSTREAM_TIMEOUT
    default_is_retryable = True


class LyricJobFailedError(BayramError):
    """The worker ran the write and the writer failed. Carries the worker's error code.

    Only the code and the retryable flag cross the process boundary — never the vendor's text.
    """


class QueuedLyricJob(Protocol):
    """What ``arq.jobs.Job`` offers that this writer uses."""

    job_id: str

    async def result(self, *, poll_delay: float = 0.5) -> Any: ...


class LyricQueue(Protocol):
    """What ``arq.ArqRedis`` offers that this writer uses."""

    async def enqueue_job(
        self, function: str, *args: Any, _job_id: str | None = None, _expires: float | None = None
    ) -> QueuedLyricJob | None: ...

    async def delete(self, *names: str) -> Any: ...


# ---------------------------------------------------------------------------
# Wire format
# ---------------------------------------------------------------------------
def encode_brief(brief: Brief) -> dict[str, Any]:
    """The brief as JSON-shaped data, for the job's argument."""
    return brief.model_dump(mode="json")


def decode_brief(payload: object) -> Result[Brief]:
    """The job argument back as a :class:`Brief`, or an ``Err`` naming why it is not one."""
    try:
        return ok(Brief.model_validate(payload))
    except PydanticValidationError as exc:
        return err(
            BayramError(
                "the queued lyric brief did not decode",
                code=ErrorCode.INVALID_INPUT,
                is_retryable=False,
                context={"error_count": exc.error_count()},
            )
        )


def encode_outcome(result: Result[LyricDraft]) -> dict[str, Any]:
    """The writer's answer as JSON-shaped data, for the job's return value."""
    if isinstance(result, Err):
        error = result.error
        return {
            "ok": False,
            "error": {"code": str(error.error_code), "retryable": error.is_retryable},
        }
    return {"ok": True, "lyrics": result.value.model_dump(mode="json")}


def decode_outcome(payload: object) -> Result[LyricDraft]:
    """The job's return value back as the writer's ``Result``.

    A payload that is not one this module wrote is :class:`LyricQueueUnavailableError` — the
    queue answered with something other than a write.
    """
    if isinstance(payload, dict):
        if payload.get("ok") is True:
            try:
                return ok(LyricDraft.model_validate(payload.get("lyrics")))
            except PydanticValidationError:
                pass
        elif payload.get("ok") is False:
            error = payload.get("error")
            raw_code = error.get("code") if isinstance(error, dict) else None
            try:
                code = ErrorCode(str(raw_code))
            except ValueError:
                code = ErrorCode.UNKNOWN
            retryable = isinstance(error, dict) and error.get("retryable") is True
            return err(
                LyricJobFailedError(
                    "the worker's lyric writer failed",
                    code=code,
                    is_retryable=retryable,
                    context={"error_code": str(code)},
                )
            )
    return err(
        LyricQueueUnavailableError(
            "the queued lyric job answered with an unreadable payload",
            context={"found": type(payload).__name__},
        )
    )


# ---------------------------------------------------------------------------
# The writer
# ---------------------------------------------------------------------------
class QueuedLyricWriter:
    """A :class:`bayram.app.lyrics.LyricWriter` that runs the write in the worker.

    ``wait_s`` bounds the whole call: the enqueue, the queue time and the write. Never raises.
    """

    __slots__ = ("_poll_delay_s", "_queue", "_wait_s")

    def __init__(
        self, queue: LyricQueue, *, wait_s: float, poll_delay_s: float = _POLL_DELAY_S
    ) -> None:
        if wait_s <= 0:
            raise ValueError("wait_s must be positive")
        self._queue = queue
        self._wait_s = wait_s
        self._poll_delay_s = poll_delay_s

    @property
    def wait_s(self) -> float:
        return self._wait_s

    async def write_lyrics(self, brief: Brief) -> Result[LyricDraft]:
        job_id = f"{WEB_LYRICS_JOB_PREFIX}{uuid.uuid4().hex}"
        try:
            async with asyncio.timeout(self._wait_s):
                job = await self._queue.enqueue_job(
                    WEB_LYRICS_JOB_NAME,
                    encode_brief(brief),
                    _job_id=job_id,
                    _expires=self._wait_s,
                )
                if job is None:  # pragma: no cover - a fresh uuid never collides
                    return self._unavailable("the lyric job id was already taken", job_id)
                payload = await job.result(poll_delay=self._poll_delay_s)
        except TimeoutError:
            return self._unavailable("the worker did not answer the lyric job in time", job_id)
        except Exception as exc:  # the queue's own failure: Redis down, a job that raised
            return self._unavailable(
                "the lyric job could not be queued or read", job_id, detail=type(exc).__name__
            )
        await self._forget(job_id)
        return decode_outcome(payload)

    async def _forget(self, job_id: str) -> None:
        """Delete the answer now it is read: it holds a lyric with a name in it."""
        try:
            await self._queue.delete(_RESULT_KEY_PREFIX + job_id)
        except Exception as exc:
            _LOGGER.warning(
                "the read lyric job result could not be deleted; it expires on its own",
                extra={"event": "webapi.lyrics.result_delete_failed", "detail": type(exc).__name__},
            )

    def _unavailable(
        self, message: str, job_id: str, *, detail: str | None = None
    ) -> Result[LyricDraft]:
        context: dict[str, Any] = {"job_id": job_id, "wait_s": self._wait_s}
        if detail is not None:
            context["detail"] = detail
        _LOGGER.error(message, extra={"event": "webapi.lyrics.queue_unavailable", **context})
        return err(LyricQueueUnavailableError(message, context=context))
