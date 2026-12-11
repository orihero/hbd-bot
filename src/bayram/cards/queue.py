"""``ArqCardQueue``: the enqueue port over an ``ArqRedis`` (NEW_YEAR_CARDS_SPEC §2.8).

The webapi hands it the **bytes** ``ArqRedis`` (``container.queue``, never the decoding
``container.redis``, §5.1); the bot hands it its own. Fire and forget: the caller polls the
database row, never the arq result.

**Light module** (§2.1): ``arq`` is the one third-party import allowed here, and this module
does not even need it at runtime: anything with ``enqueue_job`` fits :class:`CardJobEnqueuer`,
which is also what lets the tests pass a fake.
"""

from __future__ import annotations

from typing import Any, Protocol
from uuid import UUID

from bayram.cards.wire import (
    NEWYEAR_CARD_JOB_NAME,
    CardJobPayload,
    encode_job_payload,
    job_id_for,
)
from bayram.contracts import Result, err, ok
from bayram.errors import BayramError, ErrorCode
from bayram.logging import get_logger

__all__ = ["ArqCardQueue", "CardJobEnqueuer", "CardQueueUnavailableError"]

_LOGGER = get_logger(__name__)


class CardQueueUnavailableError(BayramError):
    """The card job could not be put on the queue. ``request_card`` answers ``UNAVAILABLE``."""

    code = ErrorCode.UPSTREAM_TIMEOUT
    default_is_retryable = True


class CardJobEnqueuer(Protocol):
    """What ``arq.ArqRedis`` offers that this port uses."""

    async def enqueue_job(self, function: str, *args: Any, _job_id: str | None = None) -> Any: ...


class ArqCardQueue:
    """Implements ``bayram.cards.ports.CardQueue``. Never raises."""

    __slots__ = ("_redis",)

    def __init__(self, redis: CardJobEnqueuer) -> None:
        self._redis = redis

    async def enqueue(
        self, card_id: UUID, deliver_chat_id: int | None, progress_message_id: int | None
    ) -> Result[None]:
        payload = encode_job_payload(
            CardJobPayload(
                card_id=card_id,
                deliver_chat_id=deliver_chat_id,
                progress_message_id=progress_message_id,
            )
        )
        job_id = job_id_for(card_id)
        try:
            job = await self._redis.enqueue_job(NEWYEAR_CARD_JOB_NAME, payload, _job_id=job_id)
        except Exception as exc:  # Redis down, a connection reset: never raise to the caller
            return self._unavailable(card_id, job_id, detail=type(exc).__name__)
        if job is None:  # pragma: no cover - a fresh random suffix never collides
            return self._unavailable(card_id, job_id, detail="job_id_taken")
        return ok(None)

    @staticmethod
    def _unavailable(card_id: UUID, job_id: str, *, detail: str) -> Result[None]:
        context = {"card_id": str(card_id), "job_id": job_id, "detail": detail}
        _LOGGER.error(
            "the New Year card job could not be queued",
            extra={"event": "newyear.enqueue_failed", **context},
        )
        return err(CardQueueUnavailableError("the card job could not be queued", context=context))
