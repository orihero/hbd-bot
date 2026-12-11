"""The commerce settings an owner can change at runtime, and the one rule for reading them.

``DECISIONS.md D34``. Prices, per-product sale switches and the new-user welcome gift live in
Postgres as append-only versions (``commerce_settings_versions``); the newest version is in
force. A version's payload holds **only the keys an operator has set** — a key that is absent
falls back to the reading process's own env value, so the release that ships this module
changes nothing until somebody saves something.

**This is a leaf.** It imports the standard library, :mod:`bayram.errors`,
:mod:`bayram.contracts` (for ``Result``) and :mod:`bayram.logging` and nothing else, because
every process — bot, worker, webapi, admin — and the feature branches that merge later import
it, and a leaf cannot grow an import cycle.

**Reading never fails and never resolves a price to zero.** :func:`parse_payload` re-applies
the write bounds key by key; a hand-edited row with a wrong type or an out-of-bounds value
falls back to that key's env default and is logged at ERROR once per ``(key, version)``. The
write bounds forbid a price below 1 000 soʻm, so "the override could not be read" can never
become "the song is free".

**Two switches are AND-gated with boot-time wiring** (:func:`overlay_settings`): the postcard
sale switch and the name-video switch can turn a feature the host wired OFF, never turn on a
feature the host did not wire — the handlers, rails and workers a feature needs are composed
at boot, and a database row cannot compose them.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from types import MappingProxyType
from typing import TYPE_CHECKING, Final, Literal

from bayram.contracts import Result, err, ok
from bayram.errors import ValidationError
from bayram.logging import get_logger

if TYPE_CHECKING:
    from pydantic import BaseModel

__all__ = [
    "COMMERCE_TTL_S",
    "DEFAULT_SONG_PRICE_MINOR",
    "DEFAULT_WELCOME_CREDITS",
    "DEFAULT_WELCOME_DAILY_CAP",
    "KEY_SPECS",
    "WELCOME_SINCE_KEY",
    "CommerceKey",
    "CommerceSettings",
    "KeySpec",
    "apply_changes",
    "commerce_defaults",
    "effective_value",
    "overlay_settings",
    "override_of",
    "parse_payload",
    "validate_changes",
]

_LOG: Final = get_logger(__name__)

#: How long a process trusts its cached copy. The panel says "within about 10 seconds"
#: because this is the number it is quoting (D34).
COMMERCE_TTL_S: Final[float] = 10.0

#: ``bayram.config.DomainSettings.single_song_price_minor``'s own default, restated so this
#: leaf need not import the settings model. Used only when the settings object has no such
#: field at all (a test double); a real process always has it.
DEFAULT_SONG_PRICE_MINOR: Final[int] = 1_500_000
#: feat/postcards' ``postcard_price_minor`` default, for the same reason.
_DEFAULT_POSTCARD_PRICE_MINOR: Final[int] = 1_500_000
#: The welcome keys have no env variable at all; these are their defaults everywhere.
DEFAULT_WELCOME_CREDITS: Final[int] = 1
DEFAULT_WELCOME_DAILY_CAP: Final[int] = 300

#: Server-managed: stamped on every false -> true transition of the welcome switch, never
#: accepted from a request body. Stored in the payload as an ISO-8601 string.
WELCOME_SINCE_KEY: Final[str] = "welcome_credits_since"


class CommerceKey(StrEnum):
    """The nine writable keys. The value is the payload key and the wire key."""

    SONG_PRICE_MINOR = "song_price_minor"
    SONG_SALE_ENABLED = "song_sale_enabled"
    POSTCARD_PRICE_MINOR = "postcard_price_minor"
    POSTCARD_SALE_ENABLED = "postcard_sale_enabled"
    NAMEVIDEO_ENABLED = "namevideo_enabled"
    NAMEVIDEO_PRICE_CREDITS = "namevideo_price_credits"
    WELCOME_CREDITS_ENABLED = "welcome_credits_enabled"
    WELCOME_CREDITS = "welcome_credits"
    WELCOME_DAILY_CAP = "welcome_daily_cap"


KeyKind = Literal["price_minor", "credits", "bool", "count"]
KeyProduct = Literal["song", "postcard", "namevideo", "welcome"]


@dataclass(frozen=True, slots=True)
class KeySpec:
    """How one key is bounded and which product card it belongs to.

    ``step`` is a divisibility rule: prices are whole soʻm (``% 100 == 0``) because
    ``format_amount`` truncates the tiyin, and a price the button cannot print is a price the
    customer cannot read. ``is_prepared`` marks a key whose product ships on another branch:
    the value is stored and editable now and does nothing until that branch merges.
    """

    kind: KeyKind
    minimum: int | None
    maximum: int | None
    step: int | None
    product: KeyProduct
    is_prepared: bool


#: 1 000 .. 1 000 000 soʻm, in tiyin — inside checkout.uz's own 1 000 .. 10 000 000 soʻm.
_PRICE_MIN: Final[int] = 100_000
_PRICE_MAX: Final[int] = 100_000_000
_PRICE_STEP: Final[int] = 100

KEY_SPECS: Final[Mapping[CommerceKey, KeySpec]] = MappingProxyType(
    {
        CommerceKey.SONG_PRICE_MINOR: KeySpec(
            "price_minor", _PRICE_MIN, _PRICE_MAX, _PRICE_STEP, "song", False
        ),
        CommerceKey.SONG_SALE_ENABLED: KeySpec("bool", None, None, None, "song", False),
        CommerceKey.POSTCARD_PRICE_MINOR: KeySpec(
            "price_minor", _PRICE_MIN, _PRICE_MAX, _PRICE_STEP, "postcard", True
        ),
        CommerceKey.POSTCARD_SALE_ENABLED: KeySpec("bool", None, None, None, "postcard", True),
        CommerceKey.NAMEVIDEO_ENABLED: KeySpec("bool", None, None, None, "namevideo", True),
        # CREDITS, not soʻm: a name video is paid from the balance. 0 is free.
        CommerceKey.NAMEVIDEO_PRICE_CREDITS: KeySpec("credits", 0, 5, None, "namevideo", True),
        CommerceKey.WELCOME_CREDITS_ENABLED: KeySpec("bool", None, None, None, "welcome", False),
        CommerceKey.WELCOME_CREDITS: KeySpec("credits", 0, 5, None, "welcome", False),
        CommerceKey.WELCOME_DAILY_CAP: KeySpec("count", 1, 10_000, None, "welcome", False),
    }
)


@dataclass(frozen=True, slots=True)
class CommerceSettings:
    """The effective commerce settings, as one process sees them right now."""

    song_price_minor: int
    song_sale_enabled: bool
    postcard_price_minor: int
    postcard_sale_enabled: bool
    namevideo_enabled: bool
    namevideo_price_credits: int
    welcome_credits_enabled: bool
    welcome_credits: int
    welcome_daily_cap: int
    welcome_credits_since: datetime | None
    #: The version in force; 0 means "no row, everything from env".
    version: int
    #: True when served from env defaults or a stale snapshot because the DB could not be read.
    is_fallback: bool

    def value_of(self, key: CommerceKey) -> int | bool:
        """The effective value of one writable key."""
        value: int | bool = getattr(self, key.value)
        return value


def commerce_defaults(settings: object) -> CommerceSettings:
    """Every key at the reading process's env value. ``version=0``, ``is_fallback=False``.

    Read with ``getattr`` and a default throughout: the postcard and name-video fields exist
    only on their own branches today, and become real env values the day those branches merge
    without this function changing.
    """
    return CommerceSettings(
        song_price_minor=int(
            getattr(settings, "single_song_price_minor", DEFAULT_SONG_PRICE_MINOR)
        ),
        song_sale_enabled=True,
        postcard_price_minor=int(
            getattr(settings, "postcard_price_minor", _DEFAULT_POSTCARD_PRICE_MINOR)
        ),
        postcard_sale_enabled=bool(getattr(settings, "postcard_standalone_enabled", False)),
        namevideo_enabled=bool(getattr(settings, "namevideo_enabled", False)),
        namevideo_price_credits=int(getattr(settings, "namevideo_price_credits", 0)),
        welcome_credits_enabled=False,
        welcome_credits=DEFAULT_WELCOME_CREDITS,
        welcome_daily_cap=DEFAULT_WELCOME_DAILY_CAP,
        welcome_credits_since=None,
        version=0,
        is_fallback=False,
    )


def _check(key: CommerceKey, value: object) -> int | bool | None:
    """``value`` if it is a legal value for ``key``, else ``None``. Pure, never raises.

    ``bool`` is checked before ``int`` and kept apart from it on purpose: ``True`` is an
    ``int`` in Python, and a price of ``True`` tiyin is exactly the hand-edit this refuses.
    """
    spec = KEY_SPECS[key]
    if spec.kind == "bool":
        return value if isinstance(value, bool) else None
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    if spec.minimum is not None and value < spec.minimum:
        return None
    if spec.maximum is not None and value > spec.maximum:
        return None
    if spec.step is not None and value % spec.step != 0:
        return None
    return value


#: ``(key, version)`` pairs already reported, so a bad row logs once per process, not once
#: per TTL refresh for as long as it stays the newest version.
_REPORTED: set[tuple[str, int]] = set()


def _report_bad(key: str, version: int, value: object) -> None:
    if (key, version) in _REPORTED:
        return
    _REPORTED.add((key, version))
    _LOG.error(
        "a stored commerce setting is invalid; using the env default for this key",
        extra={
            "event": "commerce.invalid_value",
            "key": key,
            "version": version,
            "value_type": type(value).__name__,
        },
    )


def _parse_since(raw: object, version: int) -> datetime | None:
    if raw is None:
        return None
    if isinstance(raw, str):
        try:
            parsed = datetime.fromisoformat(raw)
        except ValueError:
            parsed = None
        if parsed is not None:
            return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=UTC)
    _report_bad(WELCOME_SINCE_KEY, version, raw)
    return None


def parse_payload(
    payload: Mapping[str, object], defaults: CommerceSettings, *, version: int
) -> CommerceSettings:
    """The effective settings for one stored version. **Never raises.**

    Each key present and valid overrides its default; a key absent uses the default; a key
    present and invalid uses the default AND logs. Unknown keys are ignored (a newer release
    may have written them) rather than refused.
    """

    def pick(key: CommerceKey) -> int | bool:
        default = defaults.value_of(key)
        if key.value not in payload:
            return default
        raw = payload[key.value]
        checked = _check(key, raw)
        if checked is None:
            _report_bad(key.value, version, raw)
            return default
        return checked

    return CommerceSettings(
        song_price_minor=int(pick(CommerceKey.SONG_PRICE_MINOR)),
        song_sale_enabled=bool(pick(CommerceKey.SONG_SALE_ENABLED)),
        postcard_price_minor=int(pick(CommerceKey.POSTCARD_PRICE_MINOR)),
        postcard_sale_enabled=bool(pick(CommerceKey.POSTCARD_SALE_ENABLED)),
        namevideo_enabled=bool(pick(CommerceKey.NAMEVIDEO_ENABLED)),
        namevideo_price_credits=int(pick(CommerceKey.NAMEVIDEO_PRICE_CREDITS)),
        welcome_credits_enabled=bool(pick(CommerceKey.WELCOME_CREDITS_ENABLED)),
        welcome_credits=int(pick(CommerceKey.WELCOME_CREDITS)),
        welcome_daily_cap=int(pick(CommerceKey.WELCOME_DAILY_CAP)),
        welcome_credits_since=_parse_since(payload.get(WELCOME_SINCE_KEY), version),
        version=version,
        is_fallback=False,
    )


def override_of(payload: Mapping[str, object], key: CommerceKey) -> int | bool | None:
    """The stored override for ``key`` if there is a VALID one, else ``None``."""
    if key.value not in payload:
        return None
    return _check(key, payload[key.value])


def effective_value(
    payload: Mapping[str, object], key: CommerceKey, defaults: CommerceSettings
) -> int | bool:
    """The value in force for ``key``: the valid override, else the default."""
    override = override_of(payload, key)
    return defaults.value_of(key) if override is None else override


def validate_changes(
    changes: Mapping[str, object | None], current: CommerceSettings
) -> Result[dict[str, object | None]]:
    """Check one write's changes. ``None`` means "revert this key to env".

    An unknown key (including the server-managed ``welcome_credits_since``), a wrong type, an
    out-of-bounds value or a non-multiple of 100 on a price is a :class:`ValidationError`
    naming the key. So is the welcome switch ending up ON with 0 credits — a gift of nothing
    that would still stamp ``since`` and count against the daily cap.

    ``current`` supplies the values the write does not touch. The welcome keys' env defaults
    are constants (no env variable exists), so a revert of either is decidable here.
    """
    normalised: dict[str, object | None] = {}
    known = {key.value: key for key in CommerceKey}
    for name, value in changes.items():
        key = known.get(name)
        if key is None:
            return err(
                ValidationError("unknown or read-only commerce setting", context={"key": name})
            )
        if value is None:
            normalised[name] = None
            continue
        checked = _check(key, value)
        if checked is None:
            spec = KEY_SPECS[key]
            return err(
                ValidationError(
                    "commerce setting out of bounds or of the wrong type",
                    context={
                        "key": name,
                        "kind": spec.kind,
                        "minimum": spec.minimum,
                        "maximum": spec.maximum,
                        "step": spec.step,
                    },
                )
            )
        normalised[name] = checked
    enabled = _resulting(normalised, CommerceKey.WELCOME_CREDITS_ENABLED, current, False)
    credits = _resulting(normalised, CommerceKey.WELCOME_CREDITS, current, DEFAULT_WELCOME_CREDITS)
    if enabled is True and credits == 0:
        return err(
            ValidationError(
                "the welcome gift cannot be switched on with 0 credits",
                context={"key": CommerceKey.WELCOME_CREDITS.value},
            )
        )
    return ok(normalised)


def _resulting(
    changes: Mapping[str, object | None],
    key: CommerceKey,
    current: CommerceSettings,
    env_default: int | bool,
) -> object:
    if key.value not in changes:
        return current.value_of(key)
    value = changes[key.value]
    return env_default if value is None else value


def apply_changes(
    payload: Mapping[str, object], changes: Mapping[str, object | None]
) -> dict[str, object]:
    """The next version's payload: ``payload`` with each change set, or removed on ``None``."""
    merged = dict(payload)
    for name, value in changes.items():
        if value is None:
            merged.pop(name, None)
        else:
            merged[name] = value
    return merged


def overlay_settings[S: BaseModel](settings: S, commerce: CommerceSettings) -> S:
    """A copy of ``settings`` with the commerce values laid over the fields it HAS.

    The merge hook for the feature branches (D34): a field the settings model does not
    declare is skipped, so this works on today's ``DomainSettings`` and on the postcard and
    name-video branches' wider ones without a change here.

    * ``single_song_price_minor`` <- ``song_price_minor``
    * ``postcard_price_minor`` <- ``postcard_price_minor``
    * ``postcard_standalone_enabled`` <- env AND ``postcard_sale_enabled``
    * ``namevideo_enabled`` <- env AND ``namevideo_enabled``
    * ``namevideo_price_credits`` <- ``namevideo_price_credits``

    The two booleans are AND-gated: the host's boot-time wiring is what makes a feature
    exist, and an override may only switch an existing feature off.
    """
    fields = type(settings).model_fields
    update: dict[str, object] = {}
    if "single_song_price_minor" in fields:
        update["single_song_price_minor"] = commerce.song_price_minor
    if "postcard_price_minor" in fields:
        update["postcard_price_minor"] = commerce.postcard_price_minor
    if "postcard_standalone_enabled" in fields:
        update["postcard_standalone_enabled"] = (
            bool(
                getattr(settings, "postcard_standalone_enabled")  # noqa: B009 - optional field
            )
            and commerce.postcard_sale_enabled
        )
    if "namevideo_enabled" in fields:
        update["namevideo_enabled"] = (
            bool(
                getattr(settings, "namevideo_enabled")  # noqa: B009 - optional field
            )
            and commerce.namevideo_enabled
        )
    if "namevideo_price_credits" in fields:
        update["namevideo_price_credits"] = commerce.namevideo_price_credits
    return settings.model_copy(update=update)
