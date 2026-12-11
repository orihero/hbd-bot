"""The per-process cache: TTL, single flight, last-good then env fallback, never raising."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Final

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from bayram.commerce.reader import CommerceSettingsReader
from bayram.commerce.settings import CommerceSettings, commerce_defaults
from bayram.db.commerce_settings import append_version
from bayram.db.enums import AuditReasonCode
from tests.conftest import FIXED_NOW

_ENV_PRICE: Final[int] = 1_500_000
_OVERRIDE_PRICE: Final[int] = 2_000_000
_TTL: Final[float] = 10.0


class _Clock:
    def __init__(self) -> None:
        self.now = 1_000.0

    def __call__(self) -> float:
        return self.now


class _CountingFactory:
    """Wraps a real session factory and counts how many sessions the reader opened."""

    def __init__(self, inner: async_sessionmaker[AsyncSession]) -> None:
        self._inner = inner
        self.opened = 0
        self.is_broken = False

    def __call__(self) -> AsyncSession:
        self.opened += 1
        if self.is_broken:
            raise ConnectionError("database is down")
        return self._inner()


class _Defaults:
    single_song_price_minor = _ENV_PRICE


def _defaults() -> CommerceSettings:
    return commerce_defaults(_Defaults())


@pytest.fixture
def factory(engine: AsyncEngine) -> _CountingFactory:
    return _CountingFactory(async_sessionmaker(engine, expire_on_commit=False))


@pytest.fixture
def clock() -> _Clock:
    return _Clock()


@pytest.fixture
async def reader(factory: _CountingFactory, clock: _Clock) -> AsyncIterator[CommerceSettingsReader]:
    yield CommerceSettingsReader(
        factory,  # type: ignore[arg-type]
        _defaults(),
        ttl_s=_TTL,
        clock=clock,
    )


async def _save(factory: _CountingFactory, *, base: int, price: int) -> None:
    async with factory._inner.begin() as session:
        await append_version(
            session,
            base_version=base,
            values={"song_price_minor": price},
            changed_keys=("song_price_minor",),
            actor_id=None,
            actor_username="owner",
            reason_code=AuditReasonCode.ROUTINE_OPS,
            reason_ref=None,
            now=FIXED_NOW,
        )


async def test_no_row_serves_the_env_defaults(reader: CommerceSettingsReader) -> None:
    current = await reader.current()
    assert current == _defaults()
    assert current.is_fallback is False


async def test_a_cache_hit_within_the_ttl_does_no_database_call(
    reader: CommerceSettingsReader, factory: _CountingFactory, clock: _Clock
) -> None:
    # Arrange
    await reader.current()
    opened = factory.opened
    await _save(factory, base=0, price=_OVERRIDE_PRICE)

    # Act
    clock.now += _TTL - 0.1
    current = await reader.current()

    # Assert — still the cached env value, and no session was opened for it.
    assert factory.opened == opened
    assert current.song_price_minor == _ENV_PRICE


async def test_the_value_refreshes_after_the_ttl(
    reader: CommerceSettingsReader, factory: _CountingFactory, clock: _Clock
) -> None:
    # Arrange
    await reader.current()
    await _save(factory, base=0, price=_OVERRIDE_PRICE)

    # Act
    clock.now += _TTL
    current = await reader.current()

    # Assert
    assert current.song_price_minor == _OVERRIDE_PRICE
    assert current.version == 1


async def test_invalidate_forces_a_read(
    reader: CommerceSettingsReader, factory: _CountingFactory
) -> None:
    await reader.current()
    await _save(factory, base=0, price=_OVERRIDE_PRICE)
    reader.invalidate()
    assert (await reader.current()).song_price_minor == _OVERRIDE_PRICE


async def test_a_database_error_serves_the_last_good_snapshot_marked_fallback(
    reader: CommerceSettingsReader, factory: _CountingFactory, clock: _Clock
) -> None:
    # Arrange
    await _save(factory, base=0, price=_OVERRIDE_PRICE)
    assert (await reader.current()).song_price_minor == _OVERRIDE_PRICE
    factory.is_broken = True

    # Act
    clock.now += _TTL
    served = await reader.current()

    # Assert
    assert served.song_price_minor == _OVERRIDE_PRICE
    assert served.version == 1
    assert served.is_fallback is True


async def test_a_dropped_table_serves_the_env_defaults_not_the_last_good_snapshot(
    reader: CommerceSettingsReader,
    factory: _CountingFactory,
    clock: _Clock,
    engine: AsyncEngine,
) -> None:
    # Arrange — an override is in force, then migration 0047 is downgraded (D34 "Fallback").
    await _save(factory, base=0, price=_OVERRIDE_PRICE)
    assert (await reader.current()).song_price_minor == _OVERRIDE_PRICE
    async with engine.begin() as connection:
        await connection.execute(sa.text("DROP TABLE commerce_settings_versions"))

    # Act — one TTL later, with no restart.
    clock.now += _TTL
    served = await reader.current()

    # Assert — back on env, not stuck on the reverted override.
    assert served.song_price_minor == _ENV_PRICE
    assert served.version == _defaults().version
    assert served.welcome_credits_enabled is False
    assert served.is_fallback is True


async def test_a_database_error_with_no_snapshot_serves_the_defaults(
    reader: CommerceSettingsReader, factory: _CountingFactory
) -> None:
    factory.is_broken = True
    served = await reader.current()
    assert served.song_price_minor == _ENV_PRICE
    assert served.is_fallback is True
    assert served.welcome_credits_enabled is False


async def test_a_failed_read_is_retried_only_after_the_ttl(
    reader: CommerceSettingsReader, factory: _CountingFactory, clock: _Clock
) -> None:
    # Arrange
    factory.is_broken = True
    await reader.current()
    attempts = factory.opened

    # Act — a second press inside the TTL does not hammer a sick database.
    await reader.current()
    clock.now += _TTL
    factory.is_broken = False
    recovered = await reader.current()

    # Assert
    assert factory.opened == attempts + 1
    assert recovered.is_fallback is False


async def test_concurrent_misses_refresh_once(
    reader: CommerceSettingsReader, factory: _CountingFactory
) -> None:
    results = await asyncio.gather(*(reader.current() for _ in range(10)))
    assert factory.opened == 1
    assert len({result.version for result in results}) == 1


async def test_a_stored_price_below_the_floor_never_reaches_a_caller(
    reader: CommerceSettingsReader, factory: _CountingFactory
) -> None:
    # Arrange — a hand-edited row; the write path would have refused it.
    await _save(factory, base=0, price=0)

    # Act
    served = await reader.current()

    # Assert
    assert served.song_price_minor == _ENV_PRICE
    assert served.song_price_minor >= 100_000


async def test_without_a_session_factory_it_always_serves_the_defaults() -> None:
    reader = CommerceSettingsReader(None, _defaults())
    assert await reader.current() == _defaults()
    assert reader.defaults == _defaults()
