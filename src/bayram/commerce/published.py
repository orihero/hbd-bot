"""The bot's env defaults, published for the panel (``DECISIONS.md D34``). Advisory only.

The admin process does not read the bot's env file, so it cannot know what "revert to
default" will revert to. The bot writes its :func:`~bayram.commerce.settings.commerce_defaults`
here at boot, in the style of ``checkout_rails.publish_wired_rails``: no TTL, never raises, and
a missing or unreadable value means the panel says "unknown" — nothing sells or refuses on it.

Stored as ONE JSON string under :data:`COMMERCE_ENV_DEFAULTS_KEY` rather than a hash, so the
write is a single atomic ``SET`` and a half-published record cannot be read.
"""

from __future__ import annotations

import json
from typing import Any, Final

from bayram.commerce.settings import KEY_SPECS, CommerceKey, CommerceSettings
from bayram.logging import get_logger

__all__ = ["COMMERCE_ENV_DEFAULTS_KEY", "publish_env_defaults", "read_env_defaults"]

_LOG: Final = get_logger(__name__)

COMMERCE_ENV_DEFAULTS_KEY: Final[str] = "bayram:commerce:env_defaults"


async def publish_env_defaults(redis: Any | None, defaults: CommerceSettings) -> None:
    """Write every key's env default. **Never raises.**"""
    if redis is None:
        return
    document = {key.value: defaults.value_of(key) for key in CommerceKey}
    try:
        await redis.set(COMMERCE_ENV_DEFAULTS_KEY, json.dumps(document, sort_keys=True))
    except Exception as exc:  # publishing is advisory
        _LOG.warning(
            "the commerce env defaults could not be published for the admin panel",
            extra={"key": COMMERCE_ENV_DEFAULTS_KEY, "detail": repr(exc)},
        )


async def read_env_defaults(redis: Any | None) -> dict[str, int | bool] | None:
    """The published defaults, or ``None`` when unknown. **Never raises.**

    Each value is type-checked against its key's kind; a key with the wrong type is dropped
    rather than trusted, so the panel shows "unknown" for it instead of a wrong number.
    """
    if redis is None:
        return None
    try:
        raw = await redis.get(COMMERCE_ENV_DEFAULTS_KEY)
    except Exception as exc:  # the panel renders "unknown" instead
        _LOG.warning(
            "the published commerce env defaults could not be read",
            extra={"key": COMMERCE_ENV_DEFAULTS_KEY, "detail": repr(exc)},
        )
        return None
    if raw is None:
        return None
    try:
        document = json.loads(raw.decode() if isinstance(raw, bytes) else str(raw))
    except ValueError:
        return None
    if not isinstance(document, dict):
        return None
    values: dict[str, int | bool] = {}
    for key in CommerceKey:
        value = document.get(key.value)
        if not isinstance(value, int):  # ``bool`` is an ``int``; both kinds pass here
            continue
        if isinstance(value, bool) == (KEY_SPECS[key].kind == "bool"):
            values[key.value] = value
    return values
