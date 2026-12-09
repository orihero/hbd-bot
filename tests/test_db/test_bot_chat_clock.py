"""``users.bot_chat_started_at`` fails closed (WEB_AND_MINI_APP_BUILD_PLAN §4.4).

A broadcast can only reach someone who pressed Start. An account the web creates has not, so
the safe mistake is "no bot chat": a writer that forgets the column keeps the account OUT of
every campaign rather than quietly putting it in. Only writers that really are a bot
conversation stamp it.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Final
from uuid import uuid4

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bayram.contracts import Language
from bayram.db.credits import set_blocked, touch
from bayram.db.models.user import UserRow
from bayram.db.users_sql import ensure_user

_ALICE: Final[int] = 7_100_000_001
_NOON: Final[datetime] = datetime(2026, 11, 27, 12, 0, tzinfo=UTC)


async def _clock_of(sessions: async_sessionmaker[AsyncSession]) -> datetime | None:
    async with sessions() as session:
        return await session.scalar(
            sa.select(UserRow.bot_chat_started_at).where(UserRow.telegram_user_id == _ALICE)
        )


async def test_a_row_written_without_the_column_has_no_bot_chat(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange / Act — an ORM insert that says nothing about the bot chat
    async with sessions.begin() as session:
        session.add(
            UserRow(
                id=uuid4(),
                telegram_user_id=_ALICE,
                ui_language=Language.UZ_LATN,
                is_blocked=False,
                last_seen_at=_NOON,
            )
        )

    # Assert
    assert await _clock_of(sessions) is None


async def test_a_web_side_ensure_user_has_no_bot_chat_until_the_bot_hears_from_them(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange — the web creates the account
    async with sessions.begin() as session:
        await ensure_user(
            session,
            telegram_user_id=_ALICE,
            ui_language=None,
            now=_NOON,
            is_language_authoritative=False,
            is_bot_chat=False,
        )
    assert await _clock_of(sessions) is None

    # Act — their first message to the bot
    later = _NOON + timedelta(hours=2)
    async with sessions.begin() as session:
        await touch(session, telegram_user_id=_ALICE, ui_language=None, now=later)

    # Assert
    assert await _clock_of(sessions) == later


async def test_a_bot_side_ensure_user_stamps_the_clock_and_keeps_the_first_instant(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    async with sessions.begin() as session:
        await ensure_user(
            session,
            telegram_user_id=_ALICE,
            ui_language=Language.EN,
            now=_NOON,
            is_language_authoritative=True,
            is_bot_chat=True,
        )

    # Act — a later bot-side write must not move the first instant
    async with sessions.begin() as session:
        await ensure_user(
            session,
            telegram_user_id=_ALICE,
            ui_language=None,
            now=_NOON + timedelta(days=1),
            is_language_authoritative=False,
            is_bot_chat=True,
        )

    # Assert
    assert await _clock_of(sessions) == _NOON


async def test_touch_creating_the_row_stamps_the_clock(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions.begin() as session:
        await touch(session, telegram_user_id=_ALICE, ui_language=None, now=_NOON)

    assert await _clock_of(sessions) == _NOON


async def test_an_operator_block_alone_is_not_a_bot_chat(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions.begin() as session:
        await set_blocked(session, telegram_user_id=_ALICE, is_blocked=True, now=_NOON)

    assert await _clock_of(sessions) is None
