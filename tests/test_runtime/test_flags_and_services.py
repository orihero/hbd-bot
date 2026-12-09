"""The Redis flag readers and the container's ``AppServices`` (WEB_AND_MINI_APP_BUILD_PLAN §4.5).

The readers moved from ``bayram.main`` to ``bayram.runtime.flags``; ``bayram.main`` keeps its
old private names as aliases. ``AppContainer.services()`` is the bundle ``bayram.main`` now builds
``BotDeps`` from, so it must hand over the container's own objects, not equal copies.
"""

from __future__ import annotations

from pathlib import Path

import bayram.main as main_module
from bayram.app.catalog import Pricing
from bayram.checkout_rails import rail_switch_key, wired_rails
from bayram.config import Settings
from bayram.payme.pause import PAYME_PAUSE_KEY
from bayram.providers.music.switch import MUSIC_PROVIDER_KEY
from bayram.runtime import flags
from bayram.runtime.container import build_container


class _Redis:
    """The one method every flag read calls: ``get``."""

    def __init__(self, values: dict[str, bytes]) -> None:
        self._values = values

    async def get(self, key: str) -> bytes | None:
        return self._values.get(key)


class _BrokenRedis:
    async def get(self, key: str) -> bytes | None:
        raise ConnectionError("redis is down")


def test_every_reader_is_absent_without_a_pool() -> None:
    assert flags.pause_reader(None) is None
    assert flags.rail_switch_reader(None) is None
    assert flags.music_provider_reader(None, default="elevenlabs") is None


def test_main_keeps_its_old_names_for_the_moved_readers() -> None:
    assert main_module._pause_reader is flags.pause_reader
    assert main_module._rail_switch_reader is flags.rail_switch_reader
    assert main_module._music_provider_reader is flags.music_provider_reader


async def test_the_readers_read_the_operators_keys() -> None:
    redis = _Redis(
        {
            PAYME_PAUSE_KEY: b"1",
            rail_switch_key("payme"): b"off",
            MUSIC_PROVIDER_KEY: b"gemini",
        }
    )

    paused = flags.pause_reader(redis)
    rail = flags.rail_switch_reader(redis)
    music = flags.music_provider_reader(redis, default="elevenlabs")

    assert paused is not None and rail is not None and music is not None
    assert await paused() is True
    assert await rail("payme") is False
    assert await rail("rhmt") is True
    assert await music() == "gemini"


async def test_an_unreadable_redis_fails_open_on_every_flag() -> None:
    redis = _BrokenRedis()

    paused = flags.pause_reader(redis)
    rail = flags.rail_switch_reader(redis)
    music = flags.music_provider_reader(redis, default="elevenlabs")

    assert paused is not None and rail is not None and music is not None
    assert await paused() is False
    assert await rail("rhmt") is True
    assert await music() == "elevenlabs"


async def test_the_container_hands_its_own_ports_to_the_bundle(
    settings: Settings, tmp_path: Path
) -> None:
    configured = Settings(
        _env_file=None,
        **{
            **settings.model_dump(),
            "use_fake_providers": True,
            "database_url": f"sqlite+aiosqlite:///{tmp_path / 'test.db'}",
        },
    )

    async def rail_enabled(rail: str) -> bool:
        return True

    container = await build_container(configured, data_root=tmp_path, rail_enabled=rail_enabled)
    try:
        services = container.services(rail_enabled=rail_enabled)

        assert services.settings is container.settings
        assert services.payment is container.payment
        assert services.checkout is container.checkout
        assert services.credits is container.credits
        assert services.lyric_budget is container.lyric_budget
        assert services.profiles is container.profiles
        assert services.purchases is container.purchases
        assert services.intents is container.intents
        assert services.rail_enabled is rail_enabled
        assert services.checkout_rails == wired_rails(configured)
        assert services.pricing == Pricing.from_settings(configured)
        assert services.amount_minor == configured.single_song_price_minor
        assert services.currency == configured.kit_currency
    finally:
        await container.aclose()
