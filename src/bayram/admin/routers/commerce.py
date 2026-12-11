"""``/api/config/commerce`` — the owner's prices, sale switches and welcome gift (D34).

**Stored in Postgres, read fresh.** Unlike the music and rail switches beside it in
``routers/config.py``, which are Redis keys, these are money settings and must survive a
``FLUSHDB`` (ADMIN_PANEL_PLAN §8.2), so each save appends one immutable row to
``commerce_settings_versions``. This process keeps no cache: every GET and POST reads the
newest version inside its own transaction. The bot, worker and webapi each poll through a
10-second cache, which is why the screen says "takes effect within about 10 seconds".

**Two routers, and the split is the CREDIT_GRANT one.** Reading is ``CONFIG_READ`` (every
role). Writing stands on ``CONFIG_MANAGE`` at the router (owner, plain W) and the handler
enforces ``COMMERCE_WRITE``'s step-up on the fixed subject ``commerce`` — a cell carrying a
step-up cannot be a router guard (``security/permissions.py`` argues it). One save is ONE
transaction: base-version check (409), validation (422 naming the key), the version row and its
``CONFIG_COMMIT`` audit row; a failed audit append rolls the version back.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Annotated, Any, Final

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from bayram.admin import audit_sink
from bayram.admin.container import AdminContainer
from bayram.admin.deps import (
    API_PREFIX,
    Admin,
    Container,
    Db,
    Settings,
    enforce_step_up,
    require_permission,
)
from bayram.admin.errors import AdminErrorCode, AdminProblem, ProblemError, problem
from bayram.admin.schemas.commerce import (
    DEFAULT_HISTORY_LIMIT,
    MAX_HISTORY_LIMIT,
    CommerceConfigView,
    CommerceHistoryView,
    SetCommerceRequest,
    to_commerce_config_view,
    to_commerce_history_view,
)
from bayram.admin.security.permissions import Permission, StepUpAction
from bayram.admin.settings import AdminSettings
from bayram.commerce.published import read_env_defaults
from bayram.commerce.settings import (
    WELCOME_SINCE_KEY,
    CommerceKey,
    CommerceSettings,
    apply_changes,
    commerce_defaults,
    override_of,
    parse_payload,
    validate_changes,
)
from bayram.contracts import is_ok
from bayram.db.admin.audit import AuditEntry
from bayram.db.base import utc_now
from bayram.db.commerce_settings import (
    CommerceVersionConflictError,
    append_version,
    count_welcome_grants,
    list_versions,
    load_latest,
)
from bayram.db.enums import AuditAction
from bayram.db.models.admin_audit import ACTOR_USERNAME_LENGTH
from bayram.errors import ErrorCode

__all__ = [
    "COMMERCE_HISTORY_PATH",
    "COMMERCE_PATH",
    "COMMERCE_STEP_UP_SUBJECT",
    "build_commerce_manage_router",
    "build_commerce_router",
    "resolve_song_price",
]

COMMERCE_PATH: Final[str] = f"{API_PREFIX}/config/commerce"
COMMERCE_HISTORY_PATH: Final[str] = f"{COMMERCE_PATH}/history"
#: The one subject a commerce step-up is scoped to: there is one settings document.
COMMERCE_STEP_UP_SUBJECT: Final[str] = "commerce"
#: Prices are UZS tiyin throughout (``KEY_SPECS``); the mirror's currency wins when set.
_DEFAULT_CURRENCY: Final[str] = "UZS"

#: The keys whose default is a constant rather than an env value: no variable exists for
#: them, so their default is known even when the bot has published nothing.
_CONSTANT_DEFAULT_KEYS: Final[frozenset[CommerceKey]] = frozenset(
    {
        CommerceKey.SONG_SALE_ENABLED,
        CommerceKey.WELCOME_CREDITS_ENABLED,
        CommerceKey.WELCOME_CREDITS,
        CommerceKey.WELCOME_DAILY_CAP,
    }
)


def _start_of_utc_day(now: datetime) -> datetime:
    return now.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)


async def _env_defaults(
    container: AdminContainer, settings: AdminSettings
) -> tuple[dict[str, int | bool | None], bool]:
    """Each key's default as far as this process can know it, and whether the bot published.

    In order: the bot's published value; the constant for a key that has no env variable; the
    mirrored ``BAYRAM_ADMIN_SINGLE_SONG_PRICE_MINOR`` for the song price; else unknown.
    """
    published = await read_env_defaults(container.redis)
    constants = commerce_defaults(object())
    defaults: dict[str, int | bool | None] = {}
    for key in CommerceKey:
        if published is not None and key.value in published:
            defaults[key.value] = published[key.value]
        elif key in _CONSTANT_DEFAULT_KEYS:
            defaults[key.value] = constants.value_of(key)
        elif key is CommerceKey.SONG_PRICE_MINOR:
            defaults[key.value] = settings.admin_single_song_price_minor
        else:
            defaults[key.value] = None
    return defaults, published is not None


#: Which ``DomainSettings`` field each env-backed key defaults from, so the published values
#: can be fed back through :func:`commerce_defaults` — the one definition of a default.
_ENV_FIELDS: Final[Mapping[CommerceKey, str]] = {
    CommerceKey.SONG_PRICE_MINOR: "single_song_price_minor",
    CommerceKey.POSTCARD_PRICE_MINOR: "postcard_price_minor",
    CommerceKey.POSTCARD_SALE_ENABLED: "postcard_standalone_enabled",
    CommerceKey.NAMEVIDEO_ENABLED: "namevideo_enabled",
    CommerceKey.NAMEVIDEO_PRICE_CREDITS: "namevideo_price_credits",
}


def _known_defaults(env_defaults: Mapping[str, int | bool | None]) -> CommerceSettings:
    """A ``CommerceSettings`` of the defaults, unknown ones at the leaf's constants.

    Only the welcome keys — whose defaults are always known — decide anything in a write
    (validation and the ``since`` stamp), so an unknown price default here never matters.
    """
    known = {
        field: env_defaults[key.value]
        for key, field in _ENV_FIELDS.items()
        if env_defaults.get(key.value) is not None
    }
    return commerce_defaults(SimpleNamespace(**known))


async def _view(
    db: AsyncSession, container: AdminContainer, settings: AdminSettings, *, now: datetime
) -> CommerceConfigView:
    latest = await load_latest(db)
    env_defaults, is_known = await _env_defaults(container, settings)
    defaults = _known_defaults(env_defaults)
    payload: Mapping[str, object] = {} if latest is None else latest.payload
    effective = (
        defaults
        if latest is None
        else parse_payload(latest.payload, defaults, version=latest.version)
    )
    return to_commerce_config_view(
        effective=effective,
        payload=payload,
        env_defaults=env_defaults,
        latest=latest,
        currency=settings.admin_kit_currency or _DEFAULT_CURRENCY,
        env_defaults_known=is_known,
        welcome_granted_today=await count_welcome_grants(db, since=_start_of_utc_day(now)),
    )


async def resolve_song_price(
    db: AsyncSession, container: AdminContainer, settings: AdminSettings
) -> tuple[int, str] | None:
    """The song's unit price for the finance estimate, and its currency, or ``None``.

    In order: the operator's saved override; the bot's published env default; the mirrored
    ``BAYRAM_ADMIN_SINGLE_SONG_PRICE_MINOR`` with its currency; else unknown — which the
    finance card renders as ``NO_PRICE_PUBLISHED``, never as a guessed price. A price from the
    database or the bot is in UZS tiyin (``KEY_SPECS``), so the mirror's currency is used when
    it is set and ``UZS`` otherwise.
    """
    latest = await load_latest(db)
    if latest is not None:
        override = override_of(latest.payload, CommerceKey.SONG_PRICE_MINOR)
        if isinstance(override, int) and not isinstance(override, bool):
            return override, settings.admin_kit_currency or _DEFAULT_CURRENCY
    published = await read_env_defaults(container.redis)
    if published is not None:
        value = published.get(CommerceKey.SONG_PRICE_MINOR.value)
        if isinstance(value, int) and not isinstance(value, bool):
            return value, settings.admin_kit_currency or _DEFAULT_CURRENCY
    price, currency = settings.admin_single_song_price_minor, settings.admin_kit_currency
    if price is None or currency is None:
        return None
    return price, currency


def _refuse_invalid(changes_error: Any) -> ProblemError:
    """A 422 naming the key, in the shared envelope."""
    context = dict(getattr(changes_error, "context", {}) or {})
    return ProblemError(
        AdminProblem(
            code=ErrorCode.INVALID_INPUT,
            message=str(getattr(changes_error, "operator_message", "invalid change")),
            details={"fields": [context.get("key")], **context},
        )
    )


def _changed_keys(before: Mapping[str, object], after: Mapping[str, object]) -> tuple[str, ...]:
    """The payload keys whose stored override differs, presence included, sorted."""
    names = set(before) | set(after)
    return tuple(
        sorted(
            name
            for name in names
            if (name in before) != (name in after) or before.get(name) != after.get(name)
        )
    )


def build_commerce_router() -> APIRouter:
    """The read surface. Every role."""
    router = APIRouter(
        tags=["config"],
        dependencies=[Depends(require_permission(Permission.CONFIG_READ))],
    )

    @router.get(COMMERCE_PATH)
    async def get_commerce(db: Db, container: Container, settings: Settings) -> CommerceConfigView:
        """The settings in force, each with its override and env default, read fresh."""
        return await _view(db, container, settings, now=utc_now())

    @router.get(COMMERCE_HISTORY_PATH)
    async def get_commerce_history(
        db: Db,
        limit: Annotated[int, Query(ge=1, le=MAX_HISTORY_LIMIT)] = DEFAULT_HISTORY_LIMIT,
    ) -> CommerceHistoryView:
        """The newest saves, newest first."""
        return to_commerce_history_view(await list_versions(db, limit=limit))

    return router


def build_commerce_manage_router() -> APIRouter:
    """The write surface. Owner only, plus a step-up on ``commerce`` in the handler."""
    router = APIRouter(
        tags=["config"],
        dependencies=[Depends(require_permission(Permission.CONFIG_MANAGE))],
    )

    @router.post(COMMERCE_PATH)
    async def set_commerce(
        body: SetCommerceRequest,
        db: Db,
        admin: Admin,
        container: Container,
        settings: Settings,
    ) -> CommerceConfigView:
        """Save one version of the commerce settings. Owner, step-up, reasoned, audited.

        ``now`` is read once and threaded through the step-up window, the ``since`` stamp, the
        version row and the audit row.
        """
        now = utc_now()
        await enforce_step_up(
            admin,
            container,
            action=StepUpAction.COMMERCE_WRITE,
            subject_id=COMMERCE_STEP_UP_SUBJECT,
            now=now,
        )
        latest = await load_latest(db)
        current_version = 0 if latest is None else latest.version
        if body.base_version != current_version:
            raise problem(
                AdminErrorCode.CONFLICT,
                "the commerce settings were changed since this screen was loaded; reload",
                currentVersion=current_version,
                baseVersion=body.base_version,
            )
        env_defaults, _ = await _env_defaults(container, settings)
        defaults = _known_defaults(env_defaults)
        before: Mapping[str, object] = {} if latest is None else latest.payload
        current = parse_payload(before, defaults, version=current_version)
        checked = validate_changes(body.changes, current)
        if not is_ok(checked):
            raise _refuse_invalid(checked.error)
        after = apply_changes(before, checked.value)
        will_be_on = parse_payload(after, defaults, version=current_version + 1)
        if will_be_on.welcome_credits_enabled and not current.welcome_credits_enabled:
            # Only accounts born after the switch was last turned on qualify (D34), so turning
            # it on never gifts the existing base. Kept while N changes with the switch on.
            after[WELCOME_SINCE_KEY] = now.isoformat()
        changed = _changed_keys(before, after)
        if not changed:
            return await _view(db, container, settings, now=now)
        try:
            version = await append_version(
                db,
                base_version=current_version,
                values=after,
                changed_keys=changed,
                actor_id=admin.admin_user_id,
                actor_username=admin.username[:ACTOR_USERNAME_LENGTH],
                reason_code=body.reason_code,
                reason_ref=body.reason_ref,
                now=now,
            )
        except CommerceVersionConflictError as exc:
            # The losing side of two owners saving from one base at the same instant.
            raise problem(
                AdminErrorCode.CONFLICT,
                "another save landed first; reload and apply your change again",
                baseVersion=body.base_version,
            ) from exc
        await audit_sink.record(
            db,
            container,
            AuditEntry(
                action=AuditAction.CONFIG_COMMIT,
                actor_id=admin.admin_user_id,
                actor_username=admin.username[:ACTOR_USERNAME_LENGTH],
                actor_role=admin.role,
                subject_type="config",
                subject_id=f"commerce:v{version}",
                field_names=changed,
                config_version=version,
                reason_code=body.reason_code,
                reason_ref=body.reason_ref,
                reason_text=body.reason_text,
                ip=admin.client_ip,
            ),
            now=now,
        )
        return await _view(db, container, settings, now=now)

    return router
