"""The Mini App's second delivery: a library order's kit, also sent into the bot chat.

WEB_AND_MINI_APP_BUILD_PLAN §5 (M2: "Order arrives in chat too") and §11. A Mini App order is
rendered to the buyer's LIBRARY (:mod:`bayram.runtime.render.library`) — that is the delivery,
the one the order is settled on. When the buyer also has a chat with the bot, the same kit is
sent there afterwards, so the song is where a Telegram user expects it.

**Best effort, and structurally unable to cost the library delivery anything:**

* it is a SEPARATE arq job (:data:`CHAT_COPY_JOB_NAME`), enqueued by ``deliver_to_library``
  only after ``run_order`` has returned delivered — the order is settled, the progress stream
  has ended and the archive holds the kit before this job exists. A failure to enqueue it is
  a log line;
* the job never raises and is registered with ``max_tries=1``: a refused send is not retried
  into a duplicate kit, and nothing about settlement, the order's state or the library is
  touched by it;
* at most one copy per order, held by a DURABLE claim, not by the job id. The job id
  (``kitchat:<order_id>``) only dedupes while arq still holds that job or its result — the
  worker-wide ``keep_result``, about an hour — and a library run that replays an
  already-DELIVERED order after that (a hand re-enqueue, a late resume) would queue a second
  copy. So the job claims ``kitchat:sent:<order_id>`` in Redis (``SET NX``, kept
  :data:`CHAT_COPY_CLAIM_TTL_S`) just before it sends, and a run that finds the claim taken
  sends nothing. The claim is never released: a send that half-failed is not repeated into a
  duplicate lyric card, and a Redis that cannot be asked is a skip, not a send — the library
  already has the song.

**"When a bot chat exists"** is ``users.bot_chat_started_at IS NOT NULL`` and no
``blocked_bot_at`` (:func:`bayram.db.users_sql.has_bot_chat`) — the column fails closed, and
the Mini App's sign-in never sets it (``initData`` does not prove a chat). A buyer who only
ever used the Mini App therefore gets the library alone; once they press Start in the bot,
their later orders arrive in both places. Only ``miniapp`` orders are copied: a website buyer
is not a Telegram user in front of the bot, and a bot order is delivered to the chat already.

``aiogram`` and the bot's delivery module are imported inside the job, so
:mod:`bayram.runtime.render.library` (which only enqueues) stays free of them.

The kit is read back from the database (``KitRepository.get_kit``) and sent from the files
the render left in the worker's workspace, exactly as the bot's job sends them.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Final

from bayram.contracts import Err, Order, OrderState, SaleChannel
from bayram.db.users_sql import has_bot_chat
from bayram.logging import get_logger
from bayram.runtime.container import AppContainer
from bayram.runtime.render.core import CONTAINER_CTX_KEY, load_order, order_uuid

__all__ = [
    "CHAT_COPY_CLAIM_PREFIX",
    "CHAT_COPY_CLAIM_TTL_S",
    "CHAT_COPY_JOB_NAME",
    "CHAT_COPY_JOB_PREFIX",
    "CHAT_COPY_JOB_TIMEOUT_S",
    "enqueue_chat_copy",
    "send_library_kit_to_chat",
]

_LOG = get_logger(__name__)

#: The arq function name. Pinned in ``tests/test_runtime/test_entrypoints.py``'s worker list.
CHAT_COPY_JOB_NAME: Final[str] = "send_library_kit_to_chat"
#: ``kitchat:<order_id>`` — deterministic, so one order is copied at most once.
CHAT_COPY_JOB_PREFIX: Final[str] = "kitchat:"
#: ``kitchat:sent:<order_id>`` — the durable once-only marker; outlives arq's job/result keys.
CHAT_COPY_CLAIM_PREFIX: Final[str] = "kitchat:sent:"
#: Far longer than any replay of an order could arrive (180 days).
CHAT_COPY_CLAIM_TTL_S: Final[int] = 180 * 24 * 60 * 60
#: Two sends (the lyric card, the song) and their uploads; not the render's 900 s.
CHAT_COPY_JOB_TIMEOUT_S: Final[float] = 180.0

#: Re-stated, not imported from ``render.telegram`` (that module is the bot job's).
_BOT_CTX_KEY: Final[str] = "bot"
_REDIS_CTX_KEY: Final[str] = "redis"


def _wants_chat_copy(order: Order) -> bool:
    return order.channel is SaleChannel.MINIAPP


async def enqueue_chat_copy(ctx: Mapping[str, Any], order: Order) -> bool:
    """Queue the chat copy of a delivered Mini App order. Never raises; ``True`` when queued.

    Called by ``deliver_to_library`` after a delivered run. Any other order, a context with no
    queue, or a queue that refuses is a no-op with a log line: the library already has the song.
    """
    if not _wants_chat_copy(order):
        return False
    redis = ctx.get(_REDIS_CTX_KEY)
    enqueue = getattr(redis, "enqueue_job", None)
    if enqueue is None:
        _LOG.warning(
            "no queue in the worker context; the Mini App order is not copied to the chat",
            extra={"event": "worker.chat_copy.no_queue", "order_id": str(order.id)},
        )
        return False
    try:
        job = await enqueue(
            CHAT_COPY_JOB_NAME, str(order.id), _job_id=f"{CHAT_COPY_JOB_PREFIX}{order.id}"
        )
    except Exception as exc:
        _LOG.warning(
            "the chat copy of a Mini App order could not be queued; the library has it",
            extra={
                "event": "worker.chat_copy.enqueue_failed",
                "order_id": str(order.id),
                "detail": type(exc).__name__,
            },
        )
        return False
    return job is not None


async def _bot_chat_exists(container: AppContainer, telegram_user_id: int) -> bool:
    session_factory = container.session_factory
    if session_factory is None:
        return False
    async with session_factory() as session:
        return await has_bot_chat(session, telegram_user_id=telegram_user_id)


async def _claim(ctx: Mapping[str, Any], order_id: str) -> bool | None:
    """Take the order's once-only chat-copy claim. ``True`` taken now, ``False`` already taken,
    ``None`` when the context carries no Redis at all (a unit test's bare context)."""
    redis = ctx.get(_REDIS_CTX_KEY)
    claim = getattr(redis, "set", None)
    if claim is None:
        return None
    taken = await claim(
        f"{CHAT_COPY_CLAIM_PREFIX}{order_id}", "1", nx=True, ex=CHAT_COPY_CLAIM_TTL_S
    )
    return bool(taken)


async def send_library_kit_to_chat(ctx: Mapping[str, Any], order_id: str) -> dict[str, Any]:
    """Send a delivered Mini App order's kit into the buyer's bot chat. Never raises.

    Returns a JSON-safe summary whose ``reason`` says what happened: ``sent``, ``not_miniapp``,
    ``not_delivered``, ``no_bot_chat``, ``already_sent``, ``claim_failed``, ``send_failed`` or
    ``unwired``.
    """
    try:
        return await _copy(ctx, order_id)
    except Exception as exc:  # best effort: the job must never fail loudly or retry
        _LOG.exception(
            "the chat copy of a Mini App order raised",
            extra={
                "event": "worker.chat_copy.raised",
                "order_id": order_id,
                "detail": type(exc).__name__,
            },
        )
        return {"order_id": order_id, "is_sent": False, "reason": "raised"}


async def _copy(ctx: Mapping[str, Any], order_id: str) -> dict[str, Any]:
    from aiogram import Bot

    from bayram.bot.delivery import deliver_kit

    container = ctx.get(CONTAINER_CTX_KEY)
    bot = ctx.get(_BOT_CTX_KEY)
    if not isinstance(container, AppContainer) or not isinstance(bot, Bot):
        _LOG.error(
            "the chat copy job has no container or bot",
            extra={"event": "worker.chat_copy.unwired", "order_id": order_id},
        )
        return {"order_id": order_id, "is_sent": False, "reason": "unwired"}

    def summary(reason: str, *, is_sent: bool = False) -> dict[str, Any]:
        _LOG.info(
            "the chat copy of a Mini App order was considered",
            extra={"event": "worker.chat_copy.done", "order_id": order_id, "reason": reason},
        )
        return {"order_id": order_id, "is_sent": is_sent, "reason": reason}

    order = await load_order(container, order_id)
    if isinstance(order, dict):
        return summary("not_found")
    if not _wants_chat_copy(order):
        return summary("not_miniapp")
    if order.state is not OrderState.DELIVERED:
        return summary("not_delivered")
    if not await _bot_chat_exists(container, order.telegram_user_id):
        return summary("no_bot_chat")
    kit = await container.repository.get_kit(order_uuid(order_id))
    if isinstance(kit, Err):
        _LOG.warning(
            "the delivered Mini App order's kit could not be read",
            extra={"event": "worker.chat_copy.kit_unreadable", **kit.error.to_log_dict()},
        )
        return summary("kit_unreadable")
    try:
        claimed = await _claim(ctx, order_id)
    except Exception as exc:  # at most once: a claim that cannot be checked is a skip
        _LOG.warning(
            "the chat copy's once-only claim could not be taken; nothing is sent",
            extra={
                "event": "worker.chat_copy.claim_failed",
                "order_id": order_id,
                "detail": type(exc).__name__,
            },
        )
        return summary("claim_failed")
    if claimed is False:
        return summary("already_sent")
    sent = await deliver_kit(
        bot,
        chat_id=order.telegram_user_id,
        kit=kit.value,
        language=order.brief.ui_language,
    )
    if isinstance(sent, Err):
        _LOG.warning(
            "the chat copy of a Mini App order was not delivered; the library has it",
            extra={"event": "worker.chat_copy.send_failed", **sent.error.to_log_dict()},
        )
        return summary("send_failed")
    return summary("sent", is_sent=True)


if send_library_kit_to_chat.__name__ != CHAT_COPY_JOB_NAME:  # pragma: no cover - import guard
    raise RuntimeError("send_library_kit_to_chat must be registered under CHAT_COPY_JOB_NAME")
