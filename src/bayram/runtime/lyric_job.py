"""The worker job that writes a lyric for a web draft: ``write_web_lyrics``.

WEB_AND_MINI_APP_BUILD_PLAN §10, go-live item 1. The web API holds no LLM key, so its
``POST /api/drafts/{id}/lyrics`` enqueues this job through
:class:`bayram.app.lyrics.queued.QueuedLyricWriter` and waits for the answer. The job is the
vendor call and nothing else: both caps and the per-draft charge were already decided and
stored by the web API's ``LyricService`` before it enqueued, so this side spends exactly one
write and never decides whether it may.

It writes with the bot wizard's writer — ``LlmContentWriter`` over the PRIMARY LLM provider
(``bayram.main`` gives the bot the same one, for the same reason: a customer waiting on a
screen is better served by a quick "try again" than by a second slow vendor) — under a
``LYRICS_PREVIEW`` usage scope with no order id, which is how the bot's preview spend is
attributed too.

**It never raises.** Every outcome, a refused brief or a failed vendor call included, returns
the wire dict of :func:`bayram.app.lyrics.queued.encode_outcome`, so the web API never has to
unpickle a worker exception class. Registered with ``max_tries=1``: a retry would be a second
vendor call for an attempt the caller was charged once for, and the caller is gone by then.

Nothing here logs the brief or the lyric — only codes and timings.
"""

from __future__ import annotations

import time
from collections.abc import Mapping
from typing import Any, Final

from bayram.app.lyrics.queued import (
    WEB_LYRICS_JOB_NAME,
    WEB_LYRICS_KEEP_RESULT_S,
    decode_brief,
    encode_outcome,
)
from bayram.config import Settings
from bayram.contracts import Err, LyricDraft, Result, UsageTask, err
from bayram.errors import BayramError, ErrorCode
from bayram.logging import get_logger
from bayram.pipeline.content import LlmContentWriter
from bayram.runtime.container import AppContainer
from bayram.usage import usage_scope

__all__ = [
    "WEB_LYRICS_JOB_NAME",
    "WEB_LYRICS_KEEP_RESULT_S",
    "web_lyrics_job_timeout_s",
    "write_web_lyrics",
]

_LOG = get_logger(__name__)

#: The kit job's context key, re-stated for ``activity_job``'s reason (no import of ``jobs``).
CONTAINER_CTX_KEY: Final[str] = "container"

#: Slack on top of the writer's own worst case, for the provider's backoff between attempts.
_JOB_TIMEOUT_SLACK_S: Final[float] = 15.0


def web_lyrics_job_timeout_s(settings: Settings) -> float:
    """The job's arq ``timeout``: every parse attempt at its full LLM timeout, plus slack.

    Deliberately not ``queue_job_timeout_s`` (sized for a music render): a hung vendor call
    must not hold one of the render slots for fifteen minutes.
    """
    return settings.llm_timeout_s * settings.llm_parse_max_attempts + _JOB_TIMEOUT_SLACK_S


def _failure(message: str, *, code: ErrorCode, retryable: bool) -> Result[LyricDraft]:
    return err(BayramError(message, code=code, is_retryable=retryable))


async def write_web_lyrics(ctx: Mapping[str, Any], brief_payload: object) -> dict[str, Any]:
    """Write one lyric for ``brief_payload`` and return the wire outcome. Never raises."""
    started = time.monotonic()
    container = ctx.get(CONTAINER_CTX_KEY)
    if not isinstance(container, AppContainer) or container.providers is None:
        _LOG.error(
            "the web lyric job has no container with providers; refusing the write",
            extra={"event": "worker.web_lyrics.unwired", "found": type(container).__name__},
        )
        return encode_outcome(
            _failure(
                "the worker has no LLM provider", code=ErrorCode.CONFIG_INVALID, retryable=True
            )
        )

    decoded = decode_brief(brief_payload)
    if isinstance(decoded, Err):
        _LOG.error(
            "the web lyric job got a brief it cannot read", extra=decoded.error.to_log_dict()
        )
        return encode_outcome(decoded)
    brief = decoded.value
    if brief.recipient is None or brief.approved_lyrics is not None:
        # ``LyricService`` never sends either (it refuses a brief with no recipient and strips
        # the previous lyric). Refused here too, so a malformed enqueue cannot spend a write.
        _LOG.error(
            "the web lyric job got a brief the writer must not be called for",
            extra={"event": "worker.web_lyrics.bad_brief"},
        )
        return encode_outcome(
            _failure(
                "the brief has no recipient or already carries a lyric",
                code=ErrorCode.INVALID_INPUT,
                retryable=False,
            )
        )

    writer = LlmContentWriter(container.require_providers().llm, container.settings)
    try:
        with usage_scope(task=UsageTask.LYRICS_PREVIEW):
            written = await writer.write_lyrics(brief)
    except Exception as exc:  # the writer's contract is Result, but the job must never raise
        _LOG.exception(
            "the web lyric writer raised",
            extra={"event": "worker.web_lyrics.raised", "detail": type(exc).__name__},
        )
        written = _failure("the lyric writer raised", code=ErrorCode.UNKNOWN, retryable=True)

    duration_ms = int((time.monotonic() - started) * 1000)
    if isinstance(written, Err):
        _LOG.warning(
            "the web lyric write failed",
            extra={
                "event": "worker.web_lyrics.failed",
                "error_code": str(written.error.error_code),
                "duration_ms": duration_ms,
            },
        )
    else:
        _LOG.info(
            "the web lyric write finished",
            extra={"event": "worker.web_lyrics.written", "duration_ms": duration_ms},
        )
    return encode_outcome(written)


if write_web_lyrics.__name__ != WEB_LYRICS_JOB_NAME:  # pragma: no cover - import-time guard
    raise RuntimeError("write_web_lyrics must be registered under WEB_LYRICS_JOB_NAME")
