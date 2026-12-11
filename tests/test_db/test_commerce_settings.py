"""``commerce_settings_versions`` and its reads and writes (``DECISIONS.md D34``).

The SQLite tests use ``tests/test_db``'s in-memory schema. The two Postgres tests — the
migration applied and reversed on the real engine, and two saves racing from one base — are
marked ``integration`` and need ``BAYRAM_TEST_POSTGRES_URL``.
"""

from __future__ import annotations

import asyncio
import os
from collections.abc import AsyncIterator, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Final

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from bayram.commerce.settings import CommerceSettings, commerce_defaults
from bayram.config import get_settings
from bayram.db.commerce_settings import (
    CommerceVersionConflictError,
    append_version,
    count_welcome_grants,
    list_versions,
    load_commerce,
    load_latest,
)
from bayram.db.credits import grant
from bayram.db.engine import create_engine, create_session_factory, ping
from bayram.db.enums import AuditReasonCode, CreditReason
from bayram.db.models import Base
from tests.test_db.test_migrations import (
    _downgrade,
    _require_postgres,
    _schema_of,
    _sqlite_url,
    _upgrade,
)

_POSTGRES_URL: Final[str] = os.environ.get(
    "BAYRAM_TEST_POSTGRES_URL", "postgresql+asyncpg://hbd:hbd@localhost:5432/hbd_test"
)
_TABLE: Final[str] = "commerce_settings_versions"
_REVISION: Final[str] = "0047"
_PREVIOUS: Final[str] = "0046"
_NOW: Final[datetime] = datetime(2026, 12, 9, 10, 0, tzinfo=UTC)
_ENV_PRICE: Final[int] = 1_500_000


class _Env:
    single_song_price_minor = _ENV_PRICE


def _defaults() -> CommerceSettings:
    return commerce_defaults(_Env())


@pytest.fixture(autouse=True)
def _clean_settings_cache() -> Iterator[None]:
    """``get_settings`` is cached; the migration helpers point it at their own database."""
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


async def _append(
    session: AsyncSession, *, base: int, values: dict[str, object], now: datetime = _NOW
) -> int:
    return await append_version(
        session,
        base_version=base,
        values=values,
        changed_keys=tuple(sorted(values)),
        actor_id=None,
        actor_username="owner",
        reason_code=AuditReasonCode.ROUTINE_OPS,
        reason_ref="OPS-1",
        now=now,
    )


# ---------------------------------------------------------------------------
# SQLite: behaviour
# ---------------------------------------------------------------------------
async def test_no_row_loads_the_defaults(sessions: async_sessionmaker[AsyncSession]) -> None:
    async with sessions() as session:
        assert await load_latest(session) is None
        assert await load_commerce(session, _defaults()) == _defaults()


async def test_the_newest_version_is_in_force(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    async with sessions.begin() as session:
        assert await _append(session, base=0, values={"song_price_minor": 2_000_000}) == 1
        assert (
            await _append(
                session,
                base=1,
                values={"song_price_minor": 2_500_000, "song_sale_enabled": False},
                now=_NOW + timedelta(minutes=1),
            )
            == 2
        )

    # Act
    async with sessions() as session:
        current = await load_commerce(session, _defaults())
        history = await list_versions(session, limit=10)

    # Assert
    assert current.version == 2
    assert current.song_price_minor == 2_500_000
    assert current.song_sale_enabled is False
    assert current.is_fallback is False
    assert [item.version for item in history] == [2, 1]
    assert history[0].changed_keys == ("song_price_minor", "song_sale_enabled")
    assert history[1].reason_code == AuditReasonCode.ROUTINE_OPS.value
    assert history[1].created_at == _NOW


async def test_list_versions_honours_its_limit(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions.begin() as session:
        for base in range(3):
            await _append(session, base=base, values={"welcome_daily_cap": 10 + base})
    async with sessions() as session:
        assert [item.version for item in await list_versions(session, limit=2)] == [3, 2]


async def test_saving_from_a_taken_base_is_a_conflict_and_leaves_the_session_usable(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    async with sessions.begin() as session:
        await _append(session, base=0, values={"song_sale_enabled": False})

    # Act / Assert
    async with sessions.begin() as session:
        with pytest.raises(CommerceVersionConflictError) as caught:
            await _append(session, base=0, values={"song_sale_enabled": True})
        assert caught.value.context["conflict"] is True
        latest = await load_latest(session)
        assert latest is not None
        assert latest.version == 1


async def test_count_welcome_grants_counts_only_welcome_rows_since_the_instant(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange — two welcome gifts today, one yesterday, and a campaign grant today.
    start_of_day = _NOW.replace(hour=0, minute=0)
    async with sessions.begin() as session:
        for tg, at, reason in (
            (1, _NOW, CreditReason.WELCOME_GRANT),
            (2, _NOW + timedelta(hours=1), CreditReason.WELCOME_GRANT),
            (3, start_of_day - timedelta(seconds=1), CreditReason.WELCOME_GRANT),
            (4, _NOW, CreditReason.PROMO_GRANT),
        ):
            await grant(
                session,
                telegram_user_id=tg,
                credits=1,
                idempotency_key=f"grant:test:{tg}",
                actor="welcome",
                now=at,
                reason=reason,
            )

    # Act
    async with sessions() as session:
        today = await count_welcome_grants(session, since=start_of_day)
        ever = await count_welcome_grants(session, since=start_of_day - timedelta(days=1))

    # Assert
    assert today == 2
    assert ever == 3


# ---------------------------------------------------------------------------
# The migration
# ---------------------------------------------------------------------------
def test_the_table_is_added_and_dropped_by_its_own_revision(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Arrange
    url = _sqlite_url(tmp_path, "commerce.db")
    _upgrade(url, monkeypatch, to=_PREVIOUS)
    before = _schema_of(url)

    # Act
    _upgrade(url, monkeypatch, to=_REVISION)
    after = _schema_of(url)
    _downgrade(url, monkeypatch, to=_PREVIOUS)
    reverted = _schema_of(url)

    # Assert — exactly one new table, matching the model, and nothing else touched.
    assert _TABLE not in before
    assert set(after) == set(before) | {_TABLE}
    assert after[_TABLE] == {column.name for column in Base.metadata.tables[_TABLE].columns}
    assert reverted == before


def test_the_table_is_registered_as_well_as_migrated() -> None:
    assert _TABLE in Base.metadata.tables


@pytest.mark.integration
def test_the_migration_applies_and_reverses_against_postgres(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange — a clean database, then the chain to the revision before this one.
    _require_postgres(_POSTGRES_URL)
    asyncio.run(_reset_postgres(_POSTGRES_URL))
    try:
        _upgrade(_POSTGRES_URL, monkeypatch, to=_PREVIOUS)
        before = _schema_of(_POSTGRES_URL)

        # Act
        _upgrade(_POSTGRES_URL, monkeypatch, to=_REVISION)
        after = _schema_of(_POSTGRES_URL)
        constraints = asyncio.run(_constraints(_POSTGRES_URL))
        _downgrade(_POSTGRES_URL, monkeypatch, to=_PREVIOUS)
        reverted = _schema_of(_POSTGRES_URL)
    finally:
        _downgrade(_POSTGRES_URL, monkeypatch, to="base")

    # Assert
    assert _TABLE in after
    assert after[_TABLE] == {column.name for column in Base.metadata.tables[_TABLE].columns}
    assert {
        "uq_commerce_settings_versions_version",
        "ck_commerce_settings_versions_version_positive",
        "fk_commerce_settings_versions_created_by_id_admin_users",
    } <= constraints
    assert reverted == before


async def _reset_postgres(url: str) -> None:
    engine = create_engine(url)
    try:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.drop_all)
            await connection.execute(sa.text("DROP TABLE IF EXISTS alembic_version"))
    finally:
        await engine.dispose()


async def _constraints(url: str) -> set[str]:
    engine = create_engine(url)
    try:
        async with engine.connect() as connection:
            rows = await connection.execute(
                sa.text(
                    "SELECT conname FROM pg_constraint WHERE conrelid = "
                    "'commerce_settings_versions'::regclass"
                )
            )
            return {str(row[0]) for row in rows}
    finally:
        await engine.dispose()


# ---------------------------------------------------------------------------
# Postgres: two saves racing from one base
# ---------------------------------------------------------------------------
@pytest.fixture
async def pg_engine() -> AsyncIterator[AsyncEngine]:
    engine = create_engine(_POSTGRES_URL)
    if not await ping(engine):
        await engine.dispose()
        pytest.skip(f"no Postgres at {_POSTGRES_URL}; run `docker compose up -d`")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
        await connection.run_sync(Base.metadata.create_all)
    yield engine
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest.mark.integration
async def test_two_saves_from_one_base_on_postgres_admit_exactly_one(
    pg_engine: AsyncEngine,
) -> None:
    # Arrange — both owners loaded version 0.
    sessions = create_session_factory(pg_engine)
    first = sessions()
    second = sessions()
    try:
        await first.begin()
        await second.begin()
        assert await load_latest(first) is None
        assert await load_latest(second) is None

        # Act — the first insert holds the unique slot; the second blocks on it until the
        # first commits, then loses.
        assert await _append(first, base=0, values={"song_price_minor": 2_000_000}) == 1
        losing = asyncio.create_task(_append(second, base=0, values={"song_price_minor": 900_000}))
        await asyncio.sleep(0.2)
        assert not losing.done()
        await first.commit()

        # Assert
        with pytest.raises(CommerceVersionConflictError):
            await asyncio.wait_for(losing, timeout=10)
        await second.rollback()
    finally:
        await first.close()
        await second.close()

    async with sessions() as session:
        current = await load_commerce(session, _defaults())
    assert current.version == 1
    assert current.song_price_minor == 2_000_000
