"""A Mini App's ``shareMessage``: the web API asks the WORKER to prepare it, and waits.

WEB_AND_MINI_APP_BUILD_PLAN §5 (M2: ``shareMessage``) and §11. ``Telegram.WebApp.shareMessage``
takes the id of a message the BOT prepared for this user with ``savePreparedInlineMessage``.
That is a Bot API call, and the web API never holds the bot token (§2; only the derived login
and ``initData`` keys), so ``POST /api/orders/{id}/share/prepared`` cannot make it. It enqueues
:data:`PREPARE_SHARE_JOB_NAME` — the worker's
``bayram.runtime.share_job.prepare_share_message``, which already holds a send-only ``Bot`` —
and waits a few seconds for the prepared message id, exactly as
:mod:`bayram.app.lyrics.queued` does for a lyric.

**What crosses the queue is three plain values**: the Telegram user id (the Bot API prepares a
message only that user may send), the public share URL (``/g/<code>``, minted by the
owner's live share link) and the language. Never the recipient's name, the note or the lyric:
the prepared message says only that this is a song and links the share page, which itself
names nobody (WEB_AND_MINI_APP_PLAN §6, FR-61).

The answer is ``{"ok": true, "id", "expiresAt"}`` or ``{"ok": false, "error": <code>}`` —
JSON-shaped, so this process never unpickles a worker class. The job never raises.
:class:`QueuedSharePreparer` deletes the result as soon as it has read it.

This module imports no ``arq``: the queue is :class:`bayram.app.lyrics.queued.LyricQueue`'s
protocol (``ArqRedis`` satisfies it).
"""

from __future__ import annotations

import asyncio
import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Final, Protocol

from bayram.app.lyrics.queued import LyricQueue
from bayram.contracts import Err, Language, Result, err, ok
from bayram.errors import BayramError, ErrorCode
from bayram.logging import get_logger

__all__ = [
    "DEFAULT_SHARE_WAIT_S",
    "PREPARE_SHARE_JOB_NAME",
    "PREPARE_SHARE_JOB_PREFIX",
    "PREPARE_SHARE_KEEP_RESULT_S",
    "SHARE_URL",
    "PreparedShare",
    "QueuedSharePreparer",
    "SharePrepareFailedError",
    "SharePrepareUnavailableError",
    "SharePreparer",
    "decode_prepared",
    "encode_prepared",
]

_LOGGER: Final = get_logger(__name__)

#: The arq function name the worker registers and the web API enqueues. Pinned in
#: ``tests/test_runtime/test_entrypoints.py``'s worker list.
PREPARE_SHARE_JOB_NAME: Final[str] = "prepare_share_message"
#: ``shareprep:<uuid4>`` — one job per press; a prepared message is cheap and short-lived.
PREPARE_SHARE_JOB_PREFIX: Final[str] = "shareprep:"
#: How long the worker keeps the answer (seconds). The caller deletes it on read.
PREPARE_SHARE_KEEP_RESULT_S: Final[int] = 60
#: One Bot API call: a caller waiting longer than this is better told to try again.
DEFAULT_SHARE_WAIT_S: Final[float] = 10.0

#: What a share URL looks like on both sides of the queue: an http(s) origin, then ``/g/`` and
#: a base62 code (``bayram.webapi.routers.share.SHARE_CODE``'s shape). The worker refuses
#: anything else, so a malformed enqueue cannot make the bot link somewhere arbitrary.
SHARE_URL: Final[re.Pattern[str]] = re.compile(
    r"https?://[a-z0-9]([a-z0-9.-]*[a-z0-9])?(:\d{1,5})?/g/[0-9A-Za-z]{10,24}"
)

_POLL_DELAY_S: Final[float] = 0.2
_RESULT_KEY_PREFIX: Final[str] = "arq:result:"


class SharePrepareUnavailableError(BayramError):
    """The worker could not be asked, or did not answer in time. The route answers 503."""

    code = ErrorCode.UPSTREAM_TIMEOUT
    default_is_retryable = True


class SharePrepareFailedError(BayramError):
    """The worker asked Telegram and Telegram refused. Carries only the worker's code."""


@dataclass(frozen=True, slots=True)
class PreparedShare:
    """A prepared inline message: the id ``shareMessage`` takes, and when it stops working."""

    prepared_message_id: str
    expires_at: datetime


class SharePreparer(Protocol):
    """Prepare a message ``telegram_user_id`` may send through ``shareMessage``."""

    async def prepare(
        self, *, telegram_user_id: int, share_url: str, language: Language
    ) -> Result[PreparedShare]: ...


# ---------------------------------------------------------------------------
# Wire format
# ---------------------------------------------------------------------------
def encode_prepared(result: Result[PreparedShare]) -> dict[str, Any]:
    """The worker's answer as JSON-shaped data, for the job's return value."""
    if isinstance(result, Err):
        return {
            "ok": False,
            "error": {
                "code": str(result.error.error_code),
                "retryable": result.error.is_retryable,
            },
        }
    return {
        "ok": True,
        "id": result.value.prepared_message_id,
        "expiresAt": int(result.value.expires_at.timestamp()),
    }


def decode_prepared(payload: object) -> Result[PreparedShare]:
    """The job's return value back as a ``Result``; anything else is "unavailable"."""
    if isinstance(payload, dict):
        if payload.get("ok") is True:
            prepared_id, expires = payload.get("id"), payload.get("expiresAt")
            if isinstance(prepared_id, str) and prepared_id and isinstance(expires, int):
                return ok(PreparedShare(prepared_id, datetime.fromtimestamp(expires, tz=UTC)))
        elif payload.get("ok") is False:
            error = payload.get("error")
            raw_code = error.get("code") if isinstance(error, dict) else None
            try:
                code = ErrorCode(str(raw_code))
            except ValueError:
                code = ErrorCode.UNKNOWN
            return err(
                SharePrepareFailedError(
                    "the worker could not prepare the share message",
                    code=code,
                    is_retryable=isinstance(error, dict) and error.get("retryable") is True,
                    context={"error_code": str(code)},
                )
            )
    return err(
        SharePrepareUnavailableError(
            "the share preparation job answered with an unreadable payload",
            context={"found": type(payload).__name__},
        )
    )


# ---------------------------------------------------------------------------
# The client
# ---------------------------------------------------------------------------
class QueuedSharePreparer:
    """A :class:`SharePreparer` that runs ``savePreparedInlineMessage`` in the worker.

    ``wait_s`` bounds the whole call. Never raises.
    """

    __slots__ = ("_poll_delay_s", "_queue", "_wait_s")

    def __init__(
        self,
        queue: LyricQueue,
        *,
        wait_s: float = DEFAULT_SHARE_WAIT_S,
        poll_delay_s: float = _POLL_DELAY_S,
    ) -> None:
        if wait_s <= 0:
            raise ValueError("wait_s must be positive")
        self._queue = queue
        self._wait_s = wait_s
        self._poll_delay_s = poll_delay_s

    async def prepare(
        self, *, telegram_user_id: int, share_url: str, language: Language
    ) -> Result[PreparedShare]:
        if SHARE_URL.fullmatch(share_url) is None:
            raise ValueError("share_url is not a share page URL")  # ours: a bug, never input
        job_id = f"{PREPARE_SHARE_JOB_PREFIX}{uuid.uuid4().hex}"
        try:
            async with asyncio.timeout(self._wait_s):
                job = await self._queue.enqueue_job(
                    PREPARE_SHARE_JOB_NAME,
                    telegram_user_id,
                    share_url,
                    language.value,
                    _job_id=job_id,
                    _expires=self._wait_s,
                )
                if job is None:  # pragma: no cover - a fresh uuid never collides
                    return self._unavailable("the share job id was already taken", job_id)
                payload = await job.result(poll_delay=self._poll_delay_s)
        except TimeoutError:
            return self._unavailable("the worker did not prepare the share in time", job_id)
        except Exception as exc:  # Redis down, a job that raised
            return self._unavailable(
                "the share job could not be queued or read", job_id, detail=type(exc).__name__
            )
        await self._forget(job_id)
        return decode_prepared(payload)

    async def _forget(self, job_id: str) -> None:
        try:
            await self._queue.delete(_RESULT_KEY_PREFIX + job_id)
        except Exception as exc:
            _LOGGER.warning(
                "the read share job result could not be deleted; it expires on its own",
                extra={"event": "webapi.share.result_delete_failed", "detail": type(exc).__name__},
            )

    def _unavailable(
        self, message: str, job_id: str, *, detail: str | None = None
    ) -> Result[PreparedShare]:
        context: dict[str, Any] = {"job_id": job_id, "wait_s": self._wait_s}
        if detail is not None:
            context["detail"] = detail
        _LOGGER.error(message, extra={"event": "webapi.share.prepare_unavailable", **context})
        return err(SharePrepareUnavailableError(message, context=context))
