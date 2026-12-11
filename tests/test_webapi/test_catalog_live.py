"""``GET /api/catalog`` prices from the operator's LIVE commerce settings (DECISIONS.md D34).

The container's ``CommerceSettingsReader`` is a per-process TTL cache over the
``commerce_settings_versions`` table. An operator's saved price reaches the catalogue once the
cached snapshot expires — never before, never needing a restart — and ``price.forSale`` is the
song's sale switch. An unreadable store quotes this process's env price, never 0.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bayram.app.catalog.pricing import format_amount
from bayram.commerce.reader import CommerceSettingsReader
from bayram.commerce.settings import COMMERCE_TTL_S, commerce_defaults
from bayram.db.commerce_settings import append_version
from bayram.db.enums import AuditReasonCode
from bayram.webapi.container import WebApiContainer
from tests.test_webapi.conftest import Wizard, use_container

LIVE_PRICE = 2_000_000


class ManualClock:
    """The reader's monotonic clock, moved by hand."""

    def __init__(self) -> None:
        self.now = 1_000.0

    def __call__(self) -> float:
        return self.now


async def save(
    session_factory: async_sessionmaker[AsyncSession],
    values: dict[str, Any],
    *,
    base_version: int = 0,
) -> int:
    """What the admin panel's POST writes: the whole next payload, as one new version."""
    async with session_factory.begin() as session:
        return await append_version(
            session,
            base_version=base_version,
            values=values,
            changed_keys=tuple(sorted(values)),
            actor_id=None,
            actor_username="owner",
            reason_code=AuditReasonCode.ROUTINE_OPS,
            reason_ref=None,
            now=datetime(2026, 12, 9, tzinfo=UTC),
        )


def with_reader(wizard: Wizard, clock: ManualClock) -> WebApiContainer:
    container = wizard.container
    reader = CommerceSettingsReader(
        container.session_factory, commerce_defaults(container.settings), clock=clock
    )
    swapped = replace(container, commerce=reader)
    use_container(wizard, swapped)
    return swapped


async def price(wizard: Wizard) -> dict[str, Any]:
    response = await wizard.client.get("/api/catalog")
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()["price"]
    return body


async def test_the_build_wires_a_reader_and_an_untouched_store_quotes_env(wizard: Wizard) -> None:
    assert isinstance(wizard.container.commerce, CommerceSettingsReader)

    body = await price(wizard)

    assert body["amountMinor"] == wizard.container.settings.single_song_price_minor
    assert body["forSale"] is True


async def test_a_saved_price_is_quoted_once_the_cached_snapshot_expires(wizard: Wizard) -> None:
    # Arrange
    clock = ManualClock()
    container = with_reader(wizard, clock)
    env_price = container.settings.single_song_price_minor
    assert (await price(wizard))["amountMinor"] == env_price

    # Act — the operator saves a price; this process is still inside its TTL.
    await save(container.session_factory, {"song_price_minor": LIVE_PRICE})
    cached = await price(wizard)
    clock.now += COMMERCE_TTL_S + 0.1
    fresh = await price(wizard)

    # Assert
    assert cached["amountMinor"] == env_price
    assert fresh["amountMinor"] == LIVE_PRICE
    assert fresh["amount"] == format_amount(LIVE_PRICE)
    assert fresh["forSale"] is True


async def test_a_song_switched_off_for_sale_is_quoted_but_not_for_sale(wizard: Wizard) -> None:
    clock = ManualClock()
    container = with_reader(wizard, clock)
    await save(container.session_factory, {"song_sale_enabled": False})

    body = await price(wizard)

    assert body["forSale"] is False
    assert body["amountMinor"] == container.settings.single_song_price_minor


class _BrokenFactory:
    """A session factory whose every session fails to open: the database is down."""

    def __call__(self) -> Any:
        raise ConnectionError("database is down")


async def test_an_unreadable_store_quotes_the_env_price(wizard: Wizard) -> None:
    container = wizard.container
    reader = CommerceSettingsReader(
        _BrokenFactory(),  # type: ignore[arg-type]
        commerce_defaults(container.settings),
    )
    use_container(wizard, replace(container, commerce=reader))

    body = await price(wizard)

    assert body["amountMinor"] == container.settings.single_song_price_minor
    assert body["amountMinor"] > 0
    assert body["forSale"] is True


async def test_no_reader_is_the_env_catalogue(wizard: Wizard) -> None:
    use_container(wizard, replace(wizard.container, commerce=None))

    body = await price(wizard)

    assert body["amountMinor"] == wizard.container.settings.single_song_price_minor
    assert body["forSale"] is True
