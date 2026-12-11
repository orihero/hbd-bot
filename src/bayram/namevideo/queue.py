"""``ArqNameVideoQueue``: the enqueue port over an ``ArqRedis`` (NEW_YEAR_NAME_VIDEO_SPEC §2.8).

The webapi hands it the **bytes** ``ArqRedis`` (``container.queue``); the bot its own. Fire
and forget: callers poll the database row, never the arq result. The shape of
``bayram.cards.queue.ArqCardQueue``.

**Light module** (§2.1).
"""

from __future__ import annotations

from typing import Any, Protocol
from uuid import UUID

from bayram.contracts import Result, err, ok
from bayram.errors import BayramError, ErrorCode
from bayram.logging import get_logger
from bayram.namevideo.wire import (
    NAME_VIDEO_JOB_NAME,
    VideoJobPayload,
    encode_job_payload,
    job_id_for,
)

__all__ = ["ArqNameVideoQueue", "NameVideoQueueUnavailableError", "VideoJobEnqueuer"]

_LOGGER = get_logger(__name__)


class NameVideoQueueUnavailableError(BayramError):
    """The name-video job could not be queued. ``request_video`` answers ``UNAVAILABLE``."""

    code = ErrorCode.UPSTREAM_TIMEOUT
    default_is_retryable = True


class VideoJobEnqueuer(Protocol):
    """What ``arq.ArqRedis`` offers that this port uses."""

    async def enqueue_job(self, function: str, *args: Any, _job_id: str | None = None) -> Any: ...


class ArqNameVideoQueue:
    """Implements ``bayram.namevideo.ports.VideoQueue``. Never raises."""

    __slots__ = ("_redis",)

    def __init__(self, redis: VideoJobEnqueuer) -> None:
        self._redis = redis

    async def enqueue(
        self, video_id: UUID, deliver_chat_id: int | None, progress_message_id: int | None
    ) -> Result[None]:
        payload = encode_job_payload(
            VideoJobPayload(
                video_id=video_id,
                deliver_chat_id=deliver_chat_id,
                progress_message_id=progress_message_id,
            )
        )
        job_id = job_id_for(video_id)
        try:
            job = await self._redis.enqueue_job(NAME_VIDEO_JOB_NAME, payload, _job_id=job_id)
        except Exception as exc:  # Redis down, a reset: never raise to the caller
            return self._unavailable(video_id, job_id, detail=type(exc).__name__)
        if job is None:  # pragma: no cover - a fresh random suffix never collides
            return self._unavailable(video_id, job_id, detail="job_id_taken")
        return ok(None)

    @staticmethod
    def _unavailable(video_id: UUID, job_id: str, *, detail: str) -> Result[None]:
        context = {"video_id": str(video_id), "job_id": job_id, "detail": detail}
        _LOGGER.error(
            "the name-video job could not be queued",
            extra={"event": "namevideo.enqueue_failed", **context},
        )
        return err(
            NameVideoQueueUnavailableError(
                "the name-video job could not be queued", context=context
            )
        )
