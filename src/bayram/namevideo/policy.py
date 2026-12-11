"""The name-video policy, the free daily cap and THE price switch point
(NEW_YEAR_NAME_VIDEO_SPEC §2.4).

The shape of ``bayram.cards.policy`` exactly: an immutable policy object, resolved from
settings defensively (``getattr``, never ``bayram.config``), so bot, worker and webapi resolve
it the same way.

**Production safety (§1).** Nothing here may stop a process from booting. A price above zero,
a failed libx264 probe or a nonsense value resolves to name videos being OFF, logged at ERROR
once per process per reason, never to an exception.

**Light module** (§2.1): stdlib, ``bayram.errors`` and ``bayram.logging``.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import timedelta
from enum import StrEnum
from pathlib import Path
from typing import Final

from bayram.errors import ConfigError
from bayram.logging import get_logger

__all__ = [
    "DEFAULT_NAME_VIDEO_POLICY",
    "NEWYEAR_ROOT_ENV",
    "OFFER_TTL",
    "NameVideoPolicy",
    "VideoCharge",
    "charge_for",
    "name_video_job_timeout_s",
    "namevideo_root",
    "resolve_name_video_policy",
]

_LOGGER = get_logger(__name__)

# Defaults mirror the ``Field`` defaults in ``bayram.config`` (§2.4).
_DEFAULT_PER_DAY: Final[int] = 1
_DEFAULT_RETENTION_DAYS: Final[int] = 30
_DEFAULT_MAX_BACKLOG: Final[int] = 4
_DEFAULT_SLOT_WAIT_S: Final[int] = 180
_DEFAULT_RENDER_TIMEOUT_S: Final[int] = 240
#: Headroom on top of slot wait + render: upload, ``complete`` and the delivery.
_JOB_TIMEOUT_HEADROOM_S: Final[int] = 60
_DEFAULT_CURRENCY: Final[str] = "UZS"
#: How long an unpaid paid-extra offer holds the request (name, photo) (§10.2).
OFFER_TTL: Final[timedelta] = timedelta(hours=1)

#: The engine's own root variable (``bayram.newyear``), honoured when the setting is empty.
NEWYEAR_ROOT_ENV: Final[str] = "BAYRAM_NEWYEAR_ROOT"
_DEFAULT_ROOT: Final[Path] = Path("var") / "newyear"

#: Reasons already logged in this process; each forced-off reason is logged once.
_LOGGED_REASONS: set[str] = set()


@dataclass(frozen=True, slots=True)
class NameVideoPolicy:
    """Everything ``request_video`` decides on. Immutable, injected, never ambient."""

    enabled: bool = False
    per_day: int = _DEFAULT_PER_DAY
    price_credits: int = 0
    retention_days: int = _DEFAULT_RETENTION_DAYS
    max_backlog: int = _DEFAULT_MAX_BACKLOG
    #: The price of every video after the free ones of the day, in minor units (§10). 0 = no
    #: extras: the daily cap refusal. Defaulted to 0 HERE (the setting defaults to 500 000) so a
    #: policy built without thinking about money never sells anything.
    extra_price_minor: int = 0
    #: ISO-4217 of ``extra_price_minor`` (``kit_currency``, the songs' currency).
    currency: str = _DEFAULT_CURRENCY

    @property
    def sells_extras(self) -> bool:
        """Whether a spent free video becomes an offer (§10.3) rather than the cap refusal."""
        return self.extra_price_minor > 0

    def __post_init__(self) -> None:
        problems = {
            "per_day": self.per_day < 1,
            "price_credits": self.price_credits < 0,
            "extra_price_minor": self.extra_price_minor < 0,
            "retention_days": self.retention_days < 1,
            "max_backlog": self.max_backlog < 1,
        }
        bad = sorted(name for name, is_bad in problems.items() if is_bad)
        if bad:
            raise ConfigError(
                "a name-video policy needs per_day, retention_days and max_backlog of at "
                "least one and prices of at least zero",
                context={name: getattr(self, name) for name in bad},
            )


#: Name videos off, every other number at its shipped default.
DEFAULT_NAME_VIDEO_POLICY: Final[NameVideoPolicy] = NameVideoPolicy()


def _int_setting(settings: object, name: str, default: int, *, minimum: int) -> int:
    value = getattr(settings, name, None)
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        return default
    return value


def _log_forced_off(reason: str, message: str, **context: object) -> None:
    if reason in _LOGGED_REASONS:
        return
    _LOGGED_REASONS.add(reason)
    _LOGGER.error(
        message, extra={"event": "namevideo.policy.forced_off", "reason": reason, **context}
    )


def resolve_name_video_policy(
    settings: object | None = None, *, host_ok: bool = True
) -> NameVideoPolicy:
    """The policy this process runs on. Never raises.

    ``enabled = settings.namevideo_enabled and host_ok and price_credits == 0``. The switch
    simply being off is the shipped state and is not logged.
    """
    if settings is None:
        return DEFAULT_NAME_VIDEO_POLICY
    switched_on = getattr(settings, "namevideo_enabled", False) is True
    price = _int_setting(settings, "namevideo_price_credits", 0, minimum=0)
    enabled = switched_on
    if switched_on and price > 0:
        enabled = False
        _log_forced_off(
            "priced",
            "name-video pricing is not implemented — NEW_YEAR_NAME_VIDEO_SPEC §2.4",
            price_credits=price,
        )
    if switched_on and not host_ok:
        enabled = False
        _log_forced_off(
            "host",
            "name videos are switched on but the host cannot encode them (libx264 probe "
            "failed); name videos stay off",
        )
    return NameVideoPolicy(
        enabled=enabled,
        per_day=_int_setting(settings, "namevideo_per_day", _DEFAULT_PER_DAY, minimum=1),
        price_credits=price,
        retention_days=_int_setting(
            settings, "namevideo_retention_days", _DEFAULT_RETENTION_DAYS, minimum=1
        ),
        max_backlog=_int_setting(
            settings, "namevideo_max_backlog", _DEFAULT_MAX_BACKLOG, minimum=1
        ),
        extra_price_minor=_int_setting(settings, "namevideo_extra_price_minor", 0, minimum=0),
        currency=_currency_setting(settings),
    )


def _currency_setting(settings: object) -> str:
    value = getattr(settings, "kit_currency", None)
    if isinstance(value, str) and len(value.strip()) == 3:
        return value.strip().upper()
    return _DEFAULT_CURRENCY


def name_video_job_timeout_s(settings: object) -> int:
    """The arq job timeout, DERIVED: slot wait + render timeout + 60 s (default 480).

    Used by the job registration and by the stuck-row reaper (§3.2).
    """
    slot_wait = _int_setting(settings, "namevideo_slot_wait_s", _DEFAULT_SLOT_WAIT_S, minimum=1)
    render = _int_setting(
        settings, "namevideo_render_timeout_s", _DEFAULT_RENDER_TIMEOUT_S, minimum=1
    )
    return slot_wait + render + _JOB_TIMEOUT_HEADROOM_S


def namevideo_root(settings: object | None = None) -> Path:
    """The host asset root (§2.5): the setting, else ``$BAYRAM_NEWYEAR_ROOT``, else
    ``<cwd>/var/newyear``. Never raises; never checks that the directory exists (the offer
    reader does, and an absent root is simply an empty offer)."""
    configured = getattr(settings, "namevideo_root", "") if settings is not None else ""
    if isinstance(configured, str) and configured.strip():
        return Path(configured.strip())
    from_env = os.environ.get(NEWYEAR_ROOT_ENV, "").strip()
    if from_env:
        return Path(from_env)
    return Path.cwd() / _DEFAULT_ROOT


class VideoCharge(StrEnum):
    FREE = "free"
    PRICED = "priced"


def charge_for(policy: NameVideoPolicy) -> VideoCharge:
    """THE switch point (§2.4): the only place a price may enter.

    When payment is built, ``request_video``'s ``PRICED`` branch becomes "debit or refuse", and
    :func:`resolve_name_video_policy` stops forcing the feature off for a price above zero.
    """
    return VideoCharge.PRICED if policy.price_credits > 0 else VideoCharge.FREE
