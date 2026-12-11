"""The per-process cache of the commerce settings (``DECISIONS.md D34``).

One :class:`CommerceSettingsReader` per process, built at its composition root (bot, worker,
webapi). A value is trusted for :data:`~bayram.commerce.settings.COMMERCE_TTL_S` seconds, so a
save in the panel reaches every process within about ten seconds with no pub/sub and no
restart — the TTL poll is the backstop ADMIN_PANEL_PLAN §8.2 asks for anyway.

**It never raises, and it never falls back to free.** A database error serves the last good
snapshot (marked ``is_fallback``) and retries after the TTL; with no snapshot it serves the
env defaults, also marked. A price therefore comes from a saved override or from env, never
from a failure.

**A missing table is not an outage.** Once migration 0047 is downgraded the table is gone for
good, so holding on to the last snapshot would keep a reverted override (a raised price, a
product off sale) live until each process restarts. When the error says the table does not
exist, the reader drops its last good snapshot and serves the env defaults — the rollback
D34 "Fallback" promises, within one TTL and with no restart.

The admin process does not use this class: it reads fresh on every request.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from dataclasses import replace
from typing import Final

from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bayram.commerce.settings import COMMERCE_TTL_S, CommerceSettings
from bayram.db.commerce_settings import load_commerce
from bayram.db.models.commerce_settings_version import CommerceSettingsVersionRow
from bayram.logging import get_logger

__all__ = ["CommerceSettingsReader"]

_LOG: Final = get_logger(__name__)

#: At most one "cannot read the commerce settings" warning per this many seconds, so a
#: database outage logs a heartbeat rather than one line per customer press.
_WARN_EVERY_S: Final[float] = 60.0

_TABLE: Final[str] = CommerceSettingsVersionRow.__tablename__

#: How each supported driver says "this table does not exist": asyncpg's UndefinedTableError
#: (``relation "…" does not exist``) and SQLite's ``no such table: …``. Both name the table.
_MISSING_TABLE_MARKERS: Final[tuple[str, ...]] = ("does not exist", "no such table")


def _is_missing_table(exc: Exception) -> bool:
    """True when ``exc`` says the settings table is gone (migration 0047 downgraded)."""
    if not isinstance(exc, DBAPIError):
        return False
    text = str(exc.orig if exc.orig is not None else exc)
    return _TABLE in text and any(marker in text for marker in _MISSING_TABLE_MARKERS)


class CommerceSettingsReader:
    """A TTL cache over :func:`bayram.db.commerce_settings.load_commerce`."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession] | None,
        defaults: CommerceSettings,
        *,
        ttl_s: float = COMMERCE_TTL_S,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._session_factory = session_factory
        self._defaults = defaults
        self._ttl_s = ttl_s
        self._clock = clock
        self._lock = asyncio.Lock()
        self._snapshot: CommerceSettings | None = None
        self._last_good: CommerceSettings | None = None
        self._expires_at = 0.0
        self._last_warned_at: float | None = None

    @property
    def defaults(self) -> CommerceSettings:
        """The env defaults this process was built with."""
        return self._defaults

    def invalidate(self) -> None:
        """Forget the cached value; the next :meth:`current` reads the database."""
        self._snapshot = None
        self._expires_at = 0.0

    def _cached(self) -> CommerceSettings | None:
        if self._snapshot is not None and self._clock() < self._expires_at:
            return self._snapshot
        return None

    async def current(self) -> CommerceSettings:
        """The settings in force. A cache hit does no I/O. **Never raises.**"""
        if self._session_factory is None:
            return self._defaults
        hit = self._cached()
        if hit is not None:
            return hit
        # Single flight: concurrent misses queue here and the first one refreshes for all.
        async with self._lock:
            hit = self._cached()
            if hit is not None:
                return hit
            return await self._refresh(self._session_factory)

    async def _refresh(self, session_factory: async_sessionmaker[AsyncSession]) -> CommerceSettings:
        try:
            async with session_factory() as session:
                fresh = await load_commerce(session, self._defaults)
        except Exception as exc:  # a settings read must never take a press down
            if _is_missing_table(exc):
                # Downgraded: the overrides no longer exist, so env is the truth now.
                self._last_good = None
            served = replace(self._last_good or self._defaults, is_fallback=True)
            self._warn(exc, served)
        else:
            served = fresh
            self._last_good = fresh
        self._snapshot = served
        self._expires_at = self._clock() + self._ttl_s
        return served

    def _warn(self, exc: Exception, served: CommerceSettings) -> None:
        now = self._clock()
        if self._last_warned_at is not None and now - self._last_warned_at < _WARN_EVERY_S:
            return
        self._last_warned_at = now
        _LOG.warning(
            "commerce settings could not be read; serving the last good or env values",
            extra={
                "event": "commerce.read_failed",
                "served_version": served.version,
                "detail": repr(exc),
            },
        )
