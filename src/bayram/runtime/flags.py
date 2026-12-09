"""The operator's Redis flags, as the argument-free readers the composition roots hand out.

Three flags, each a key an operator (the admin panel or a CLI) writes and a process reads:

* the **checkout pause** (:func:`bayram.payme.pause.is_paused`);
* the owner's **per-rail sale switch** (:func:`bayram.checkout_rails.read_rail_enabled`,
  DECISIONS.md D28);
* the **music provider** switch (:func:`bayram.providers.music.switch.read_music_provider`).

Moved out of ``bayram.main`` (WEB_AND_MINI_APP_BUILD_PLAN §4.5) so the worker and the web API
can build the same readers over their own pool instead of copying them. Every reader here
takes an already-open connection and opens none of its own, and every one answers ``None``
when there is no pool — the demo path — because a switch nobody can operate is not a switch,
and inventing one would be a control that reports itself deployed when it is not. The
underlying reads never raise and fail OPEN (no pause, rail enabled, configured provider), so
nothing on a customer path can fail because Redis is unwell.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from bayram.checkout_rails import read_rail_enabled
from bayram.payme.pause import is_paused
from bayram.providers.music.switch import read_music_provider

__all__ = ["music_provider_reader", "pause_reader", "rail_switch_reader"]


def pause_reader(pool: Any | None) -> Callable[[], Awaitable[bool]] | None:
    """The pause switch as ``build_checkout`` wants it: one argument-free awaitable.

    ``None`` when there is no pool. :func:`bayram.payme.pause.is_paused` never raises and
    answers "open" when Redis cannot be read.
    """
    if pool is None:
        return None

    async def read() -> bool:
        return await is_paused(pool)

    return read


def rail_switch_reader(pool: Any | None) -> Callable[[str], Awaitable[bool]] | None:
    """The owner's per-rail switch as ``build_checkout`` and ``BotDeps`` want it.

    ``None`` without a pool, for :func:`pause_reader`'s reason. Otherwise one argument — the
    rail's name — over the SAME pool the pause switch reads, so arming it costs no second
    connection. :func:`bayram.checkout_rails.read_rail_enabled` never raises and answers
    "enabled" on a missing key or a Redis error (DECISIONS.md D28): an unreadable switch keeps
    selling, exactly like an unreadable pause.
    """
    if pool is None:
        return None

    async def read(rail: str) -> bool:
        return await read_rail_enabled(pool, rail)

    return read


def music_provider_reader(pool: Any | None, default: str) -> Callable[[], Awaitable[str]] | None:
    """The music-provider switch, answering ``default`` when the key is unset or unreadable."""
    if pool is None:
        return None

    async def read() -> str:
        return await read_music_provider(pool, default=default)

    return read
