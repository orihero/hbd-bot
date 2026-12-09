"""The welcome gift (``DECISIONS.md D34``): who gets it, exactly once, and who never does.

Every test runs on in-memory SQLite and, marked ``integration``, on the Postgres at
``BAYRAM_TEST_POSTGRES_URL`` (skipped when none answers). The ledger's unique
``idempotency_key`` and the ``users`` upsert are the two things whose dialect behaviour matters.
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from datetime import datetime, timedelta
from typing import Final

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from bayram.commerce.settings import CommerceSettings, commerce_defaults
from bayram.contracts import SaleChannel, is_err, is_ok
from bayram.db.commerce_settings import append_version, load_latest
from bayram.db.credit_erasure import forget_account
from bayram.db.credits import grant, set_blocked
from bayram.db.engine import create_engine, create_session_factory, ping
from bayram.db.enums import AuditReasonCode, CreditReason
from bayram.db.models import Base, CreditAccountRow, CreditLedgerRow
from bayram.db.models.user import UserRow
from bayram.db.models.user_profile import UserProfileRow
from bayram.db.users_sql import ensure_user
from bayram.db.welcome_credits import (
    WELCOME_KEY_PREFIX,
    SqlWelcomeCredits,
    WelcomeOutcome,
    WelcomeStatus,
    claim_welcome_credit,
    welcome_grant_key,
)
from tests.conftest import FIXED_NOW
from tests.test_db.conftest import refuse_a_foreign_database

_POSTGRES_URL: Final[str] = os.environ.get(
    "BAYRAM_TEST_POSTGRES_URL", "postgresql+asyncpg://hbd:hbd@localhost:5432/hbd_test"
)
DEFAULTS: Final[CommerceSettings] = commerce_defaults(object())
TG: Final[int] = 555_000_111
SINCE: Final[datetime] = FIXED_NOW - timedelta(hours=1)


@pytest.fixture(params=["sqlite", pytest.param("postgres", marks=pytest.mark.integration)])
async def db(request: pytest.FixtureRequest) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    if request.param == "sqlite":
        engine = create_async_engine(
            "sqlite+aiosqlite:///:memory:",
            poolclass=StaticPool,
            connect_args={"check_same_thread": False},
        )
    else:
        engine = create_engine(_POSTGRES_URL)
        if not await ping(engine):
            await engine.dispose()
            pytest.skip(f"no Postgres at {_POSTGRES_URL}")
        await refuse_a_foreign_database(engine)
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.drop_all)
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    yield create_session_factory(engine)
    if request.param == "postgres":
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.drop_all)
    await engine.dispose()


async def _save(
    db: async_sessionmaker[AsyncSession],
    *,
    enabled: bool,
    credits: int = 2,
    cap: int = 300,
    since: datetime | None = SINCE,
) -> None:
    """Append a version the way the admin route does: the WHOLE payload, base = latest."""
    async with db.begin() as session:
        latest = await load_latest(session)
        payload: dict[str, object] = {
            "welcome_credits_enabled": enabled,
            "welcome_credits": credits,
            "welcome_daily_cap": cap,
        }
        if since is not None:
            payload["welcome_credits_since"] = since.isoformat()
        await append_version(
            session,
            base_version=0 if latest is None else latest.version,
            values=payload,
            changed_keys=tuple(payload),
            actor_id=None,
            actor_username="owner",
            reason_code=next(iter(AuditReasonCode)),
            reason_ref=None,
            now=FIXED_NOW - timedelta(hours=2),
        )


async def _claim(
    db: async_sessionmaker[AsyncSession], tg: int = TG, *, now: datetime = FIXED_NOW
) -> WelcomeOutcome:
    async with db.begin() as session:
        return await claim_welcome_credit(
            session, telegram_user_id=tg, now=now, defaults=DEFAULTS, is_bot_chat=True
        )


async def _count(db: async_sessionmaker[AsyncSession], model: type[Base]) -> int:
    async with db() as session:
        return int(await session.scalar(sa.select(sa.func.count()).select_from(model)) or 0)


async def _balance(db: async_sessionmaker[AsyncSession], tg: int = TG) -> int:
    async with db() as session:
        value = await session.scalar(
            sa.select(CreditAccountRow.balance).where(CreditAccountRow.telegram_user_id == tg)
        )
        return int(value or 0)


async def test_disabled_by_default_writes_nothing_not_even_a_users_row(
    db: async_sessionmaker[AsyncSession],
) -> None:
    assert await _claim(db) == WelcomeOutcome(WelcomeStatus.DISABLED)
    assert await _count(db, UserRow) == 0
    assert await _count(db, CreditLedgerRow) == 0


async def test_switched_off_writes_nothing(db: async_sessionmaker[AsyncSession]) -> None:
    await _save(db, enabled=False)
    assert (await _claim(db)).status is WelcomeStatus.DISABLED
    assert await _count(db, UserRow) == 0


async def test_a_new_account_is_granted_once_under_its_own_key(
    db: async_sessionmaker[AsyncSession],
) -> None:
    await _save(db, enabled=True, credits=2)

    assert await _claim(db) == WelcomeOutcome(WelcomeStatus.GRANTED, 2)

    async with db() as session:
        rows = (await session.scalars(sa.select(CreditLedgerRow))).all()
    assert len(rows) == 1
    assert rows[0].reason is CreditReason.WELCOME_GRANT
    assert rows[0].idempotency_key == f"{WELCOME_KEY_PREFIX}{TG}" == welcome_grant_key(TG)
    assert rows[0].delta == 2
    assert rows[0].actor == "welcome"
    assert await _balance(db) == 2
    # The gift never writes a profile row: that would skip the bot's language screen.
    assert await _count(db, UserProfileRow) == 0

    assert await _claim(db, now=FIXED_NOW + timedelta(minutes=5)) == WelcomeOutcome(
        WelcomeStatus.ALREADY
    )
    assert await _balance(db) == 2
    assert await _count(db, CreditLedgerRow) == 1


async def test_an_account_born_before_the_switch_is_not_new(
    db: async_sessionmaker[AsyncSession],
) -> None:
    async with db.begin() as session:
        await ensure_user(
            session,
            telegram_user_id=TG,
            ui_language=None,
            now=SINCE - timedelta(days=3),
            is_language_authoritative=False,
            is_bot_chat=True,
        )
    await _save(db, enabled=True)

    assert (await _claim(db)).status is WelcomeStatus.NOT_NEW
    assert await _count(db, CreditLedgerRow) == 0


async def test_any_ledger_history_is_not_new(db: async_sessionmaker[AsyncSession]) -> None:
    await _save(db, enabled=True)
    async with db.begin() as session:
        await grant(
            session,
            telegram_user_id=TG,
            credits=1,
            idempotency_key=f"grant:admin:{TG}:x",
            actor="cli",
            now=FIXED_NOW,
        )

    assert (await _claim(db)).status is WelcomeStatus.NOT_NEW
    assert await _balance(db) == 1


async def test_a_blocked_account_is_refused(db: async_sessionmaker[AsyncSession]) -> None:
    await _save(db, enabled=True)
    async with db.begin() as session:
        await set_blocked(session, telegram_user_id=TG, is_blocked=True, now=FIXED_NOW)

    assert (await _claim(db)).status is WelcomeStatus.BLOCKED
    assert await _count(db, CreditLedgerRow) == 0


async def test_the_daily_cap_stops_the_gift_and_a_new_utc_day_resets_it(
    db: async_sessionmaker[AsyncSession],
) -> None:
    await _save(db, enabled=True, credits=1, cap=2)

    assert (await _claim(db, 1)).status is WelcomeStatus.GRANTED
    assert (await _claim(db, 2)).status is WelcomeStatus.GRANTED
    assert (await _claim(db, 3)).status is WelcomeStatus.CAPPED
    assert await _count(db, CreditLedgerRow) == 2

    tomorrow = FIXED_NOW + timedelta(days=1)
    assert (await _claim(db, 3, now=tomorrow)).status is WelcomeStatus.GRANTED


async def test_forget_then_return_cannot_replay_the_gift(
    db: async_sessionmaker[AsyncSession],
) -> None:
    await _save(db, enabled=True, credits=2)
    assert (await _claim(db)).status is WelcomeStatus.GRANTED
    async with db.begin() as session:
        await forget_account(session, telegram_user_id=TG)

    assert (await _claim(db, now=FIXED_NOW + timedelta(hours=1))).status is WelcomeStatus.ALREADY
    assert await _count(db, CreditLedgerRow) == 1


async def test_toggling_off_and_on_or_raising_n_never_gifts_twice(
    db: async_sessionmaker[AsyncSession],
) -> None:
    await _save(db, enabled=True, credits=1)
    assert (await _claim(db)).status is WelcomeStatus.GRANTED
    await _save(db, enabled=False, credits=1)
    assert (await _claim(db)).status is WelcomeStatus.DISABLED
    # Turned back on with a fresh stamp that predates this account's row, and a bigger N.
    await _save(db, enabled=True, credits=3, since=SINCE)
    assert (await _claim(db)).status is WelcomeStatus.ALREADY
    assert await _balance(db) == 1


async def test_enabled_without_a_since_stamp_is_disabled(
    db: async_sessionmaker[AsyncSession],
) -> None:
    await _save(db, enabled=True, since=None)
    assert (await _claim(db)).status is WelcomeStatus.DISABLED
    assert await _count(db, UserRow) == 0


async def test_the_facade_answers_the_credits_and_stamps_a_bot_chat_only_for_the_bot(
    db: async_sessionmaker[AsyncSession],
) -> None:
    await _save(db, enabled=True, credits=2)
    claimer = SqlWelcomeCredits(db, defaults=DEFAULTS, clock=lambda: FIXED_NOW)

    first = await claimer.claim(1, channel=SaleChannel.MINIAPP)
    second = await claimer.claim(1, channel=SaleChannel.MINIAPP)
    bot = await claimer.claim(2, channel=SaleChannel.BOT)

    assert is_ok(first) and first.value == 2
    assert is_ok(second) and second.value == 0
    assert is_ok(bot) and bot.value == 2
    async with db() as session:
        chats = dict(
            (
                await session.execute(
                    sa.select(UserRow.telegram_user_id, UserRow.bot_chat_started_at)
                )
            )
            .tuples()
            .all()
        )
    assert chats[1] is None
    assert chats[2] is not None


async def test_the_facade_turns_a_storage_failure_into_an_err() -> None:
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    # No schema at all: the settings read fails.
    claimer = SqlWelcomeCredits(create_session_factory(engine), defaults=DEFAULTS)
    try:
        assert is_err(await claimer.claim(TG, channel=SaleChannel.BOT))
    finally:
        await engine.dispose()
