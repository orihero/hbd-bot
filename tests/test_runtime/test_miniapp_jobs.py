"""The Mini App's two worker jobs (WEB_AND_MINI_APP_BUILD_PLAN §11).

* the **chat copy**: a delivered Mini App library order is ALSO sent into the bot chat when one
  exists — queued only after the library run, best effort, never able to undo the library
  delivery or its settlement;
* the **prepared share**: ``savePreparedInlineMessage`` for ``shareMessage``, made here because
  the web API holds no bot token, and naming nobody.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from aiogram import Bot
from aiogram.exceptions import TelegramForbiddenError
from aiogram.methods import SavePreparedInlineMessage, SendAudio, SendPhoto
from aiogram.types import PreparedInlineMessage
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import StaticPool

from bayram.app.sharing.prepared import (
    PREPARE_SHARE_JOB_NAME,
    QueuedSharePreparer,
    decode_prepared,
)
from bayram.contracts import Err, Kit, Language, Ok, Order, OrderState, Result, SaleChannel, ok
from bayram.db.engine import create_session_factory
from bayram.db.models import Base
from bayram.db.users_sql import ensure_user, has_bot_chat
from bayram.runtime.jobs import CONTAINER_CTX_KEY, deliver_to_library
from bayram.runtime.render.chat_copy import (
    CHAT_COPY_CLAIM_PREFIX,
    CHAT_COPY_CLAIM_TTL_S,
    CHAT_COPY_JOB_NAME,
    CHAT_COPY_JOB_PREFIX,
    enqueue_chat_copy,
    send_library_kit_to_chat,
)
from bayram.runtime.share_job import prepare_share_message
from tests.conftest import FIXED_NOW
from tests.test_bot.conftest import RecordingSession
from tests.test_runtime.test_jobs import _Container, _outcome
from tests.test_runtime.test_submitter import FakeJob, RecordingRedis

_SHARE_URL = "https://bayrambot.uz/g/AbCdEf012345"


@pytest.fixture
async def sessions() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine: AsyncEngine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    yield create_session_factory(engine)
    await engine.dispose()


async def _user(
    sessions: async_sessionmaker[AsyncSession], telegram_user_id: int, *, is_bot_chat: bool
) -> None:
    async with sessions.begin() as session:
        await ensure_user(
            session,
            telegram_user_id=telegram_user_id,
            ui_language=None,
            now=FIXED_NOW,
            is_language_authoritative=False,
            is_bot_chat=is_bot_chat,
        )


def _miniapp(order: Order, *, state: OrderState = OrderState.DELIVERED) -> Order:
    return order.model_copy(update={"channel": SaleChannel.MINIAPP, "state": state})


class _KitRepository:
    def __init__(self, order: Order, kit: Kit) -> None:
        self._order, self._kit = order, kit

    async def get_order(self, order_id: UUID) -> Result[Order]:
        return ok(self._order)

    async def get_kit(self, order_id: UUID) -> Result[Kit]:
        return ok(self._kit)


def _copy_container(
    order: Order, kit: Kit, root: Path, sessions: async_sessionmaker[AsyncSession]
) -> _Container:
    container = _Container(order=order, outcome=ok(_outcome(kit)), root=root)
    object.__setattr__(container, "repository", _KitRepository(order, kit))
    object.__setattr__(container, "session_factory", sessions)
    return container


# ---------------------------------------------------------------------------
# has_bot_chat — the fail-closed reading of users.bot_chat_started_at
# ---------------------------------------------------------------------------
async def test_only_an_account_the_bot_talked_with_has_a_bot_chat(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    await _user(sessions, 1, is_bot_chat=True)
    await _user(sessions, 2, is_bot_chat=False)

    async with sessions() as session:
        assert await has_bot_chat(session, telegram_user_id=1) is True
        assert await has_bot_chat(session, telegram_user_id=2) is False
        assert await has_bot_chat(session, telegram_user_id=3) is False


# ---------------------------------------------------------------------------
# enqueue_chat_copy / deliver_to_library
# ---------------------------------------------------------------------------
async def test_a_delivered_mini_app_library_order_queues_one_chat_copy(
    order: Order, kit: Kit, tmp_path: Path
) -> None:
    miniapp = _miniapp(order, state=OrderState.AUTHORIZED)
    container = _Container(order=miniapp, outcome=ok(_outcome(kit)), root=tmp_path)
    redis = RecordingRedis(result=FakeJob("kitchat"))

    summary = await deliver_to_library(
        {CONTAINER_CTX_KEY: container, "redis": redis}, str(order.id)
    )

    assert summary["is_delivered"] is True
    assert redis.calls == [
        ((CHAT_COPY_JOB_NAME, str(order.id)), {"_job_id": f"{CHAT_COPY_JOB_PREFIX}{order.id}"})
    ]


@pytest.mark.parametrize("channel", [SaleChannel.WEB, SaleChannel.BOT])
async def test_a_website_or_bot_order_is_never_copied(
    order: Order, kit: Kit, tmp_path: Path, channel: SaleChannel
) -> None:
    other = order.model_copy(update={"channel": channel})
    container = _Container(order=other, outcome=ok(_outcome(kit)), root=tmp_path)
    redis = RecordingRedis(result=FakeJob("kitchat"))

    await deliver_to_library({CONTAINER_CTX_KEY: container, "redis": redis}, str(order.id))

    assert redis.calls == []


async def test_a_refused_enqueue_never_costs_the_library_delivery(
    order: Order, kit: Kit, tmp_path: Path
) -> None:
    miniapp = _miniapp(order, state=OrderState.AUTHORIZED)
    container = _Container(order=miniapp, outcome=ok(_outcome(kit)), root=tmp_path)
    redis = RecordingRedis(failure=ConnectionError("redis is down"))

    summary = await deliver_to_library(
        {CONTAINER_CTX_KEY: container, "redis": redis}, str(order.id)
    )

    assert summary["is_delivered"] is True
    assert len(redis.calls) == 1


async def test_without_a_queue_the_copy_is_skipped_quietly(order: Order) -> None:
    assert await enqueue_chat_copy({}, _miniapp(order)) is False


# ---------------------------------------------------------------------------
# send_library_kit_to_chat
# ---------------------------------------------------------------------------
async def test_the_kit_is_sent_into_an_existing_bot_chat(
    order: Order,
    kit: Kit,
    tmp_path: Path,
    sessions: async_sessionmaker[AsyncSession],
    bot: Bot,
    session: RecordingSession,
) -> None:
    await _user(sessions, order.telegram_user_id, is_bot_chat=True)
    container = _copy_container(_miniapp(order), kit, tmp_path, sessions)

    summary = await send_library_kit_to_chat(
        {CONTAINER_CTX_KEY: container, "bot": bot}, str(order.id)
    )

    assert summary == {"order_id": str(order.id), "is_sent": True, "reason": "sent"}
    sent = [type(call) for call in session.delivered]
    assert SendAudio in sent
    assert all(
        getattr(call, "chat_id", order.telegram_user_id) == order.telegram_user_id
        for call in session.delivered
    )


async def test_a_mini_app_only_buyer_gets_the_library_alone(
    order: Order,
    kit: Kit,
    tmp_path: Path,
    sessions: async_sessionmaker[AsyncSession],
    bot: Bot,
    session: RecordingSession,
) -> None:
    await _user(sessions, order.telegram_user_id, is_bot_chat=False)
    container = _copy_container(_miniapp(order), kit, tmp_path, sessions)

    summary = await send_library_kit_to_chat(
        {CONTAINER_CTX_KEY: container, "bot": bot}, str(order.id)
    )

    assert summary["reason"] == "no_bot_chat"
    assert session.calls == []


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"channel": SaleChannel.WEB}, "not_miniapp"),
        ({"state": OrderState.FAILED}, "not_delivered"),
    ],
)
async def test_only_a_delivered_mini_app_order_is_copied(
    order: Order,
    kit: Kit,
    tmp_path: Path,
    sessions: async_sessionmaker[AsyncSession],
    bot: Bot,
    session: RecordingSession,
    change: dict[str, Any],
    reason: str,
) -> None:
    await _user(sessions, order.telegram_user_id, is_bot_chat=True)
    container = _copy_container(_miniapp(order).model_copy(update=change), kit, tmp_path, sessions)

    summary = await send_library_kit_to_chat(
        {CONTAINER_CTX_KEY: container, "bot": bot}, str(order.id)
    )

    assert summary["reason"] == reason
    assert session.calls == []


async def test_a_refused_chat_send_is_reported_and_never_raised(
    order: Order,
    kit: Kit,
    tmp_path: Path,
    sessions: async_sessionmaker[AsyncSession],
    bot: Bot,
    session: RecordingSession,
) -> None:
    await _user(sessions, order.telegram_user_id, is_bot_chat=True)
    container = _copy_container(_miniapp(order), kit, tmp_path, sessions)
    refused = TelegramForbiddenError(method=SendPhoto(chat_id=1, photo="x"), message="blocked")
    session.failures["SendPhoto"] = refused
    session.failures["SendAudio"] = refused

    summary = await send_library_kit_to_chat(
        {CONTAINER_CTX_KEY: container, "bot": bot}, str(order.id)
    )

    assert summary["is_sent"] is False
    assert summary["reason"] == "send_failed"


class _ClaimRedis:
    """Stands in for the worker's Redis: ``SET NX EX`` only, failing on demand."""

    def __init__(self, *, failure: Exception | None = None) -> None:
        self.keys: dict[str, tuple[str, int | None]] = {}
        self._failure = failure

    async def set(self, key: str, value: str, *, nx: bool = False, ex: int | None = None) -> bool:
        if self._failure is not None:
            raise self._failure
        if nx and key in self.keys:
            return False
        self.keys[key] = (value, ex)
        return True


async def test_a_replayed_copy_after_the_job_key_expired_sends_nothing_twice(
    order: Order,
    kit: Kit,
    tmp_path: Path,
    sessions: async_sessionmaker[AsyncSession],
    bot: Bot,
    session: RecordingSession,
) -> None:
    # arq's ``kitchat:<order_id>`` dedupe lasts only its keep_result window; the durable
    # claim is what stops a later replay of a delivered order from sending a second copy.
    await _user(sessions, order.telegram_user_id, is_bot_chat=True)
    container = _copy_container(_miniapp(order), kit, tmp_path, sessions)
    redis = _ClaimRedis()
    ctx = {CONTAINER_CTX_KEY: container, "bot": bot, "redis": redis}

    first = await send_library_kit_to_chat(ctx, str(order.id))
    sent_after_first = len(session.delivered)
    second = await send_library_kit_to_chat(ctx, str(order.id))

    assert first["reason"] == "sent"
    assert second == {"order_id": str(order.id), "is_sent": False, "reason": "already_sent"}
    assert len(session.delivered) == sent_after_first
    assert redis.keys == {f"{CHAT_COPY_CLAIM_PREFIX}{order.id}": ("1", CHAT_COPY_CLAIM_TTL_S)}


async def test_a_claim_that_cannot_be_checked_is_a_skip_not_a_send(
    order: Order,
    kit: Kit,
    tmp_path: Path,
    sessions: async_sessionmaker[AsyncSession],
    bot: Bot,
    session: RecordingSession,
) -> None:
    await _user(sessions, order.telegram_user_id, is_bot_chat=True)
    container = _copy_container(_miniapp(order), kit, tmp_path, sessions)
    ctx = {
        CONTAINER_CTX_KEY: container,
        "bot": bot,
        "redis": _ClaimRedis(failure=ConnectionError("redis is down")),
    }

    summary = await send_library_kit_to_chat(ctx, str(order.id))

    assert summary["reason"] == "claim_failed"
    assert session.calls == []


async def test_an_unwired_context_is_reported_not_raised(order: Order) -> None:
    summary = await send_library_kit_to_chat({}, str(order.id))

    assert summary["reason"] == "unwired"


# ---------------------------------------------------------------------------
# prepare_share_message
# ---------------------------------------------------------------------------
def _prepared(session: RecordingSession, *, expires: datetime) -> None:
    session.responses["SavePreparedInlineMessage"] = PreparedInlineMessage(
        id="prep-1", expiration_date=expires
    )


async def test_a_share_message_is_prepared_for_the_buyer_and_names_nobody(
    bot: Bot, session: RecordingSession
) -> None:
    expires = datetime(2026, 3, 22, 9, 0, tzinfo=UTC)
    _prepared(session, expires=expires)

    payload = await prepare_share_message({"bot": bot}, 424242, _SHARE_URL, "ru")

    decoded = decode_prepared(payload)
    assert isinstance(decoded, Ok)
    assert decoded.value.prepared_message_id == "prep-1"
    assert decoded.value.expires_at == expires
    (call,) = session.calls
    assert isinstance(call, SavePreparedInlineMessage)
    assert call.user_id == 424242
    assert call.allow_user_chats is True
    assert call.allow_group_chats is True
    assert not call.allow_bot_chats
    assert not call.allow_channel_chats
    text = call.result.input_message_content.message_text  # type: ignore[union-attr]
    assert _SHARE_URL in text
    assert text.startswith("🎵 Песня")
    button = call.result.reply_markup.inline_keyboard[0][0]  # type: ignore[union-attr]
    assert button.url == _SHARE_URL


@pytest.mark.parametrize(
    ("user_id", "url"),
    [
        (424242, "https://evil.example/phish"),
        (424242, "javascript:alert(1)"),
        (True, _SHARE_URL),
        (-1, _SHARE_URL),
        ("424242", _SHARE_URL),
    ],
)
async def test_malformed_arguments_are_refused_without_a_telegram_call(
    bot: Bot, session: RecordingSession, user_id: object, url: object
) -> None:
    payload = await prepare_share_message({"bot": bot}, user_id, url, "uz_latn")

    assert isinstance(decode_prepared(payload), Err)
    assert session.calls == []


async def test_a_telegram_refusal_is_an_answer_not_a_raise(
    bot: Bot, session: RecordingSession
) -> None:
    session.failures["SavePreparedInlineMessage"] = TelegramForbiddenError(
        method=SendPhoto(chat_id=1, photo="x"), message="no"
    )

    payload = await prepare_share_message({"bot": bot}, 424242, _SHARE_URL, "en")

    decoded = decode_prepared(payload)
    assert isinstance(decoded, Err)
    assert decoded.error.is_retryable is True


# ---------------------------------------------------------------------------
# QueuedSharePreparer — the web API's side of the queue
# ---------------------------------------------------------------------------
class _AnsweringJob:
    def __init__(self, job_id: str, answer: Any) -> None:
        self.job_id, self._answer = job_id, answer

    async def result(self, *, poll_delay: float = 0.5) -> Any:
        return self._answer


class _Queue:
    def __init__(self, answer: Any = None, failure: Exception | None = None) -> None:
        self.enqueued: list[tuple[tuple[Any, ...], dict[str, Any]]] = []
        self.deleted: list[str] = []
        self._answer, self._failure = answer, failure

    async def enqueue_job(self, function: str, *args: Any, **kwargs: Any) -> Any:
        self.enqueued.append(((function, *args), kwargs))
        if self._failure is not None:
            raise self._failure
        return _AnsweringJob(kwargs["_job_id"], self._answer)

    async def delete(self, *names: str) -> None:
        self.deleted.extend(names)


async def test_the_queued_preparer_enqueues_three_plain_values_and_deletes_the_answer() -> None:
    expires = int((FIXED_NOW + timedelta(days=1)).timestamp())
    queue = _Queue(answer={"ok": True, "id": "prep-1", "expiresAt": expires})

    prepared = await QueuedSharePreparer(queue).prepare(
        telegram_user_id=7, share_url=_SHARE_URL, language=Language.UZ_LATN
    )

    assert isinstance(prepared, Ok)
    assert prepared.value.prepared_message_id == "prep-1"
    ((args, kwargs),) = queue.enqueued
    assert args == (PREPARE_SHARE_JOB_NAME, 7, _SHARE_URL, "uz_latn")
    assert kwargs["_job_id"].startswith("shareprep:")
    assert queue.deleted == [f"arq:result:{kwargs['_job_id']}"]


async def test_a_queue_that_is_down_is_unavailable_not_raised() -> None:
    queue = _Queue(failure=ConnectionError("redis is down"))

    prepared = await QueuedSharePreparer(queue).prepare(
        telegram_user_id=7, share_url=_SHARE_URL, language=Language.EN
    )

    assert isinstance(prepared, Err)
    assert prepared.error.is_retryable is True
