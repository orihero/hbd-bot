"""The wire shapes of the commerce settings screen (``DECISIONS.md D34``).

Every item carries three numbers an operator needs to make a decision safely: the value IN
FORCE, the operator's OVERRIDE (``null`` when the key tracks env), and the ENV DEFAULT a
"revert" would fall back to (``null`` when the bot has not published it and this process has
no mirror of it). Keys stay snake_case on the wire — they are the payload keys and the names
the audit row's ``field_names`` records, so the panel, the history and the log spell them once.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from typing import Annotated, Final

from pydantic import Field, JsonValue, StrictBool, StrictInt

from bayram.admin.schemas.actions import ReasonedRequest
from bayram.admin.schemas.common import ApiModel
from bayram.commerce.settings import (
    COMMERCE_TTL_S,
    KEY_SPECS,
    CommerceKey,
    CommerceSettings,
    override_of,
)
from bayram.db.commerce_settings import CommerceVersion

__all__ = [
    "DEFAULT_HISTORY_LIMIT",
    "MAX_HISTORY_LIMIT",
    "CommerceConfigView",
    "CommerceHistoryView",
    "CommerceItemView",
    "CommerceVersionView",
    "SetCommerceRequest",
    "to_commerce_config_view",
    "to_commerce_history_view",
]

DEFAULT_HISTORY_LIMIT: Final[int] = 20
MAX_HISTORY_LIMIT: Final[int] = 50

#: A value on the wire: ``bool`` before ``int`` so ``true`` is never re-read as ``1``.
SettingValue = StrictBool | StrictInt


class CommerceItemView(ApiModel):
    """One key, with the three numbers the module docstring names and its bounds."""

    key: CommerceKey
    product: str
    kind: str
    #: In force now. ``null`` only when there is no override AND the env default is unknown
    #: to this process — the panel then says "unknown" rather than guessing a price.
    value: SettingValue | None
    override: SettingValue | None
    env_default: SettingValue | None
    min: int | None
    max: int | None
    step: int | None
    is_prepared: bool


class CommerceConfigView(ApiModel):
    """``GET /api/config/commerce``."""

    #: The version in force; 0 means nothing was ever saved. A save sends it back as
    #: ``baseVersion`` and is refused with a 409 if somebody saved in between.
    version: int
    updated_at: datetime | None
    updated_by: str | None
    #: How stale another process's copy may be: "takes effect within about 10 seconds".
    ttl_seconds: int
    currency: str
    #: Whether the bot's published env defaults were readable.
    env_defaults_known: bool
    welcome_since: datetime | None
    welcome_granted_today: int
    items: list[CommerceItemView]


class SetCommerceRequest(ReasonedRequest):
    """``POST /api/config/commerce``: the changed keys and the version they were made from.

    ``changes`` maps a key to its new value, or to ``null`` to revert it to env. The key set
    and the bounds are checked by ``bayram.commerce.settings.validate_changes`` so a refusal
    names the key; this model only refuses what is not JSON-shaped like a setting at all.
    ``welcome_credits_since`` is server-managed and refused as an unknown key.
    """

    base_version: Annotated[int, Field(ge=0)]
    changes: Annotated[dict[str, SettingValue | None], Field(max_length=len(CommerceKey))]


class CommerceVersionView(ApiModel):
    """One row of the history table."""

    version: int
    created_at: datetime
    created_by_username: str
    reason_code: str
    reason_ref: str | None
    changed_keys: list[str]
    #: The whole payload of that version — the overrides in force after it.
    values: dict[str, JsonValue]


class CommerceHistoryView(ApiModel):
    """``GET /api/config/commerce/history``, newest first."""

    versions: list[CommerceVersionView]


def to_commerce_config_view(
    *,
    effective: CommerceSettings,
    payload: Mapping[str, object],
    env_defaults: Mapping[str, int | bool | None],
    latest: CommerceVersion | None,
    currency: str,
    env_defaults_known: bool,
    welcome_granted_today: int,
) -> CommerceConfigView:
    """Assemble the screen. ``env_defaults`` holds ``None`` for a default nobody published."""
    items: list[CommerceItemView] = []
    for key in CommerceKey:
        spec = KEY_SPECS[key]
        override = override_of(payload, key)
        env_default = env_defaults.get(key.value)
        value = override if override is not None else env_default
        items.append(
            CommerceItemView(
                key=key,
                product=spec.product,
                kind=spec.kind,
                value=value,
                override=override,
                env_default=env_default,
                min=spec.minimum,
                max=spec.maximum,
                step=spec.step,
                is_prepared=spec.is_prepared,
            )
        )
    return CommerceConfigView(
        version=effective.version,
        updated_at=None if latest is None else latest.created_at,
        updated_by=None if latest is None else latest.created_by_username,
        ttl_seconds=int(COMMERCE_TTL_S),
        currency=currency,
        env_defaults_known=env_defaults_known,
        welcome_since=effective.welcome_credits_since,
        welcome_granted_today=welcome_granted_today,
        items=items,
    )


def to_commerce_history_view(versions: tuple[CommerceVersion, ...]) -> CommerceHistoryView:
    return CommerceHistoryView(
        versions=[
            CommerceVersionView(
                version=item.version,
                created_at=item.created_at,
                created_by_username=item.created_by_username,
                reason_code=item.reason_code,
                reason_ref=item.reason_ref,
                changed_keys=list(item.changed_keys),
                values=_json_values(item.payload),
            )
            for item in versions
        ]
    )


def _json_values(payload: Mapping[str, object]) -> dict[str, JsonValue]:
    """The payload's scalar values. A hand-edited non-scalar is shown as its type name."""
    values: dict[str, JsonValue] = {}
    for name, value in payload.items():
        if value is None or isinstance(value, bool | int | float | str):
            values[name] = value
        else:
            values[name] = f"<{type(value).__name__}>"
    return values
