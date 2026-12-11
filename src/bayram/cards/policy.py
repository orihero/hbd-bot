"""The New Year cards policy, the free daily cap and THE price switch point
(NEW_YEAR_CARDS_SPEC §2.6, §2.10).

Shaped after ``bayram.lyric_budget``: an immutable policy object, resolved from ``Settings``
defensively (``getattr``, never ``bayram.config``), so bot, worker and webapi all resolve it
the same way from whichever settings object they hold.

**Production safety (§1).** Nothing here may stop a process from booting. A price above zero,
a failed libx264 probe or a nonsense value resolves to cards being OFF, logged at ERROR, never
to an exception: a typo in ``bot.env`` must darken cards, never stop songs.

**Light module** (§2.1): stdlib, ``bayram.errors`` and ``bayram.logging``.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from bayram.errors import ConfigError
from bayram.logging import get_logger

__all__ = [
    "DEFAULT_NEWYEAR_CARD_POLICY",
    "CardCharge",
    "NewYearCardPolicy",
    "charge_for",
    "newyear_job_timeout_s",
    "resolve_newyear_card_policy",
]

_LOGGER = get_logger(__name__)

# Defaults. They mirror the ``Field`` defaults in ``bayram.config`` (§2.6), so a settings object
# that lacks a field — an older one, a test double — resolves to what production ships.
_DEFAULT_PER_DAY: Final[int] = 5
_DEFAULT_RETENTION_DAYS: Final[int] = 30
_DEFAULT_MAX_BACKLOG: Final[int] = 4
_DEFAULT_SLOT_WAIT_S: Final[int] = 60
_DEFAULT_RENDER_TIMEOUT_S: Final[int] = 150
#: Headroom on top of slot wait + render: upload, ``mark_done`` and the delivery (§2.6).
_JOB_TIMEOUT_HEADROOM_S: Final[int] = 60

#: Reasons already logged in this process; each forced-off reason is logged once (§2.6).
_LOGGED_REASONS: set[str] = set()


@dataclass(frozen=True, slots=True)
class NewYearCardPolicy:
    """Everything ``request_card`` decides on. Immutable, injected, never ambient."""

    enabled: bool = False
    per_day: int = _DEFAULT_PER_DAY
    price_credits: int = 0
    retention_days: int = _DEFAULT_RETENTION_DAYS
    gif: bool = False
    max_backlog: int = _DEFAULT_MAX_BACKLOG

    def __post_init__(self) -> None:
        """Refuse a policy that cannot be enforced. Only ever reached by a hand-built policy:
        :func:`resolve_newyear_card_policy` never builds one of these from a bad value."""
        problems = {
            "per_day": self.per_day < 1,
            "price_credits": self.price_credits < 0,
            "retention_days": self.retention_days < 1,
            "max_backlog": self.max_backlog < 1,
        }
        bad = sorted(name for name, is_bad in problems.items() if is_bad)
        if bad:
            raise ConfigError(
                "a New Year card policy needs per_day, retention_days and max_backlog of at "
                "least one and a price of at least zero",
                context={name: getattr(self, name) for name in bad},
            )


#: Cards off, every other number at its shipped default.
DEFAULT_NEWYEAR_CARD_POLICY: Final[NewYearCardPolicy] = NewYearCardPolicy()


def _int_setting(settings: object, name: str, default: int, *, minimum: int) -> int:
    value = getattr(settings, name, None)
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        return default
    return value


def _bool_setting(settings: object, name: str) -> bool:
    return getattr(settings, name, False) is True


def _log_forced_off(reason: str, message: str, **context: object) -> None:
    if reason in _LOGGED_REASONS:
        return
    _LOGGED_REASONS.add(reason)
    _LOGGER.error(
        message, extra={"event": "newyear.policy.forced_off", "reason": reason, **context}
    )


def resolve_newyear_card_policy(
    settings: object | None = None, *, host_ok: bool = True
) -> NewYearCardPolicy:
    """The policy this process runs on. Never raises.

    ``enabled = settings.newyear_cards_enabled and host_ok and price_credits == 0``. Each
    reason that FORCES cards off despite the switch being on is logged at ERROR once per
    process; the switch simply being off is the shipped state and is not logged.

    ``host_ok`` is the libx264 probe's answer (``bayram.runtime.startup.probe_libx264``) in
    the bot and the worker; the webapi passes ``True`` and the worker re-checks (§2.8 step 2).
    """
    if settings is None:
        return DEFAULT_NEWYEAR_CARD_POLICY
    switched_on = _bool_setting(settings, "newyear_cards_enabled")
    price = _int_setting(settings, "newyear_card_price_credits", 0, minimum=0)
    enabled = switched_on
    if switched_on and price > 0:
        enabled = False
        _log_forced_off(
            "priced",
            "card pricing is not implemented — NEW_YEAR_CARDS_SPEC §2.10",
            price_credits=price,
        )
    if switched_on and not host_ok:
        enabled = False
        _log_forced_off(
            "host",
            "New Year cards are switched on but the host cannot encode them (libx264 probe "
            "failed); cards stay off",
        )
    return NewYearCardPolicy(
        enabled=enabled,
        per_day=_int_setting(settings, "newyear_cards_per_day", _DEFAULT_PER_DAY, minimum=1),
        price_credits=price,
        retention_days=_int_setting(
            settings, "newyear_card_retention_days", _DEFAULT_RETENTION_DAYS, minimum=1
        ),
        gif=_bool_setting(settings, "newyear_card_gif"),
        max_backlog=_int_setting(settings, "newyear_max_backlog", _DEFAULT_MAX_BACKLOG, minimum=1),
    )


def newyear_job_timeout_s(settings: object) -> int:
    """The arq job timeout, DERIVED: slot wait + render timeout + 60 s (default 270).

    Used by the job registration in ``bayram.runtime.jobs`` and by the stuck-row reaper
    (§3.2). Derived rather than configured, so the parts can never exceed the whole.
    """
    slot_wait = _int_setting(settings, "newyear_slot_wait_s", _DEFAULT_SLOT_WAIT_S, minimum=1)
    render = _int_setting(
        settings, "newyear_render_timeout_s", _DEFAULT_RENDER_TIMEOUT_S, minimum=1
    )
    return slot_wait + render + _JOB_TIMEOUT_HEADROOM_S


class CardCharge(StrEnum):
    FREE = "free"
    PRICED = "priced"


def charge_for(policy: NewYearCardPolicy) -> CardCharge:
    """THE switch point (§2.10): the only place a price may enter.

    When payment is built, ``request_card``'s ``PRICED`` branch becomes "debit
    ``price_credits`` from entitlements, or refuse", and :func:`resolve_newyear_card_policy`
    stops forcing cards off for a price above zero. No other file changes shape.
    """
    return CardCharge.PRICED if policy.price_credits > 0 else CardCharge.FREE
