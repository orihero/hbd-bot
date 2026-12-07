"""The read behind the workspace sweep (``WEB_AND_MINI_APP_BUILD_PLAN §4.0 F7``).

SQLite for behaviour, then the same assertions once on real Postgres (``integration``),
because the sweep's orphan verdict is "the id was not in the answer" — and an ``IN`` list of
UUIDs is exactly the kind of query that works on SQLite's text-typed ids and not on a real
``uuid`` column.
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Final
from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from bayram.contracts import AssetKind, OrderState
from bayram.db.engine import create_engine, create_session_factory, ping
from bayram.db.models import AssetRow, Base
from bayram.db.repository import SqlKitRepository
from bayram.db.workspace import WORKSPACE_LOOKUP_CHUNK, SqlWorkspaceLedger
from bayram.storage import archive_key
from tests.test_db.conftest import MovableClock, build_kit, new_order

_POSTGRES_URL: Final[str] = os.environ.get(
    "BAYRAM_TEST_POSTGRES_URL", "postgresql+asyncpg://hbd:hbd@localhost:5432/hbd_test"
)


async def _assert_the_ledger_reads_state_clock_and_files(
    sessions: async_sessionmaker[AsyncSession],
    repository: SqlKitRepository,
    clock: MovableClock,
    tmp_path: Path,
) -> None:
    # Arrange — one delivered order with a kit, one live order with none, one id that is
    # nobody's, and one LEGACY asset row written before ``storage_key`` was recorded.
    delivered = new_order()
    await repository.create_order(delivered)
    await repository.save_kit(build_kit(tmp_path, delivered.id, greeting_count=1))
    delivered_at = clock.advance(days=1)
    await repository.set_order_state(delivered.id, OrderState.DELIVERED, now=delivered_at)
    live = new_order()
    await repository.create_order(live)
    nobody = uuid4()
    async with sessions.begin() as session:
        await session.execute(
            sa.update(AssetRow)
            .where(AssetRow.order_id == delivered.id, AssetRow.kind == AssetKind.GREETING)
            .values(storage_key=None)
        )

    # Act
    found = await SqlWorkspaceLedger(sessions).orders([delivered.id, live.id, nobody])

    # Assert
    assert set(found) == {delivered.id, live.id}
    assert found[delivered.id].state is OrderState.DELIVERED
    assert found[delivered.id].updated_at.replace(tzinfo=None) == delivered_at.replace(tzinfo=None)
    assert found[live.id].state is OrderState.BRIEF_READY
    assert found[live.id].files == ()
    assert not any(item.is_key_divergent for item in found[delivered.id].files)
    assert {item.mime for item in found[delivered.id].files} >= {"audio/mpeg"}
    by_name = {item.filename: item.storage_key for item in found[delivered.id].files}
    # ``build_kit`` names files ``{order_id}-song.mp3`` etc.; only the LAST component is kept.
    assert by_name == {
        name: archive_key(delivered.id, name)
        for name in (
            f"{delivered.id}-song.mp3",
            f"{delivered.id}-greeting-0.ogg",
            f"{delivered.id}-lyrics.txt",
        )
    }


async def test_the_ledger_reads_state_clock_and_files(
    sessions: async_sessionmaker[AsyncSession],
    repository: SqlKitRepository,
    clock: MovableClock,
    tmp_path: Path,
) -> None:
    await _assert_the_ledger_reads_state_clock_and_files(sessions, repository, clock, tmp_path)


async def test_a_recorded_key_that_is_not_the_rebuilt_one_is_flagged(
    sessions: async_sessionmaker[AsyncSession],
    repository: SqlKitRepository,
    tmp_path: Path,
) -> None:
    """The ledger always hands back the key readers rebuild, and marks a row that disagrees."""
    order = new_order()
    await repository.create_order(order)
    await repository.save_kit(build_kit(tmp_path, order.id, greeting_count=0))
    async with sessions.begin() as session:
        await session.execute(
            sa.update(AssetRow)
            .where(AssetRow.order_id == order.id, AssetRow.kind == AssetKind.SONG)
            .values(storage_key="somewhere/else.mp3")
        )

    found = await SqlWorkspaceLedger(sessions).orders([order.id])

    song = next(item for item in found[order.id].files if item.filename.endswith("song.mp3"))
    assert song.is_key_divergent
    assert song.storage_key == archive_key(order.id, song.filename)
    others = [item for item in found[order.id].files if item is not song]
    assert others and not any(item.is_key_divergent for item in others)


async def test_the_ledger_chunks_a_long_id_list(
    sessions: async_sessionmaker[AsyncSession], repository: SqlKitRepository
) -> None:
    """More ids than one ``IN`` list holds — SQLite's bound-parameter ceiling is 999."""
    real = new_order()
    await repository.create_order(real)
    ids = [uuid4() for _ in range(WORKSPACE_LOOKUP_CHUNK * 2 + 7)]
    ids[-1] = real.id

    found = await SqlWorkspaceLedger(sessions).orders(ids)

    assert set(found) == {real.id}


async def test_an_empty_id_list_is_an_empty_answer(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    assert await SqlWorkspaceLedger(sessions).orders([]) == {}


# ---------------------------------------------------------------------------
# The same, on Postgres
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
async def test_the_ledger_reads_state_clock_and_files_on_postgres(
    pg_engine: AsyncEngine, clock: MovableClock, tmp_path: Path
) -> None:
    sessions = create_session_factory(pg_engine)
    repository = SqlKitRepository(sessions, clock=clock)
    await _assert_the_ledger_reads_state_clock_and_files(sessions, repository, clock, tmp_path)
