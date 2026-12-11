"""Reads and writes of ``commerce_settings_versions`` (``DECISIONS.md D34``).

The ``bayram.db`` rules hold: the session comes first, ``now`` is a parameter, exceptions
propagate, and nothing here commits — the caller owns the transaction. The admin route writes
a version and its audit row in ONE transaction, so a failed audit append rolls the version
back with it.

Freshness: :func:`load_commerce` reads the database every call and is what the admin route and
the welcome claim use. Every other reader goes through ``bayram.commerce.reader``'s 10-second
cache instead.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Final
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from bayram.commerce.settings import CommerceSettings, parse_payload
from bayram.db.enums import AuditReasonCode, CreditReason
from bayram.db.models.commerce_settings_version import CommerceSettingsVersionRow
from bayram.db.models.credit_ledger import CreditLedgerRow
from bayram.errors import StorageError

__all__ = [
    "CommerceVersion",
    "CommerceVersionConflictError",
    "append_version",
    "count_welcome_grants",
    "list_versions",
    "load_commerce",
    "load_latest",
]

_VERSION_CONSTRAINT: Final[str] = "uq_commerce_settings_versions_version"


class CommerceVersionConflictError(StorageError):
    """Another save took ``base_version + 1`` first. ``context['conflict']`` is ``True``.

    A :class:`StorageError` subclass because no general conflict error exists in
    :mod:`bayram.errors`; the admin route maps it to a 409 and the operator reloads.
    """


@dataclass(frozen=True, slots=True)
class CommerceVersion:
    """One stored version, as the history table shows it."""

    version: int
    payload: Mapping[str, Any]
    changed_keys: tuple[str, ...]
    created_by_id: UUID | None
    created_by_username: str
    reason_code: str
    reason_ref: str | None
    created_at: datetime


def _to_version(row: CommerceSettingsVersionRow) -> CommerceVersion:
    payload = row.payload if isinstance(row.payload, dict) else {}
    keys = row.changed_keys if isinstance(row.changed_keys, list) else []
    return CommerceVersion(
        version=row.version,
        payload=dict(payload),
        changed_keys=tuple(str(key) for key in keys),
        created_by_id=row.created_by_id,
        created_by_username=row.created_by_username,
        reason_code=row.reason_code,
        reason_ref=row.reason_ref,
        created_at=row.created_at,
    )


async def load_latest(session: AsyncSession) -> CommerceVersion | None:
    """The version in force, or ``None`` when nothing has ever been saved."""
    row = await session.scalar(
        sa.select(CommerceSettingsVersionRow)
        .order_by(CommerceSettingsVersionRow.version.desc())
        .limit(1)
    )
    return None if row is None else _to_version(row)


async def load_commerce(session: AsyncSession, defaults: CommerceSettings) -> CommerceSettings:
    """The effective settings, read fresh. **Raises** on a database error.

    No row is ``defaults`` (version 0). A row is parsed key by key, and a bad value falls back
    to its default rather than failing the read (``parse_payload``).
    """
    latest = await load_latest(session)
    if latest is None:
        return defaults
    return parse_payload(latest.payload, defaults, version=latest.version)


async def append_version(
    session: AsyncSession,
    *,
    base_version: int,
    values: Mapping[str, object],
    changed_keys: tuple[str, ...],
    actor_id: UUID | None,
    actor_username: str,
    reason_code: AuditReasonCode,
    reason_ref: str | None,
    now: datetime,
) -> int:
    """Insert version ``base_version + 1`` and return it.

    ``values`` is the WHOLE next payload (the previous overrides with this save's changes
    applied), not a diff. The insert is flushed inside a SAVEPOINT so a ``UNIQUE(version)``
    violation — a concurrent save from the same base — is raised as
    :class:`CommerceVersionConflictError` and leaves the caller's transaction usable.
    """
    version = base_version + 1
    row = CommerceSettingsVersionRow(
        version=version,
        payload=dict(values),
        changed_keys=list(changed_keys),
        created_by_id=actor_id,
        created_by_username=actor_username,
        reason_code=reason_code.value,
        reason_ref=reason_ref,
        created_at=now,
    )
    try:
        async with session.begin_nested():
            session.add(row)
            await session.flush()
    except IntegrityError as exc:
        message = str(exc.orig)
        if _VERSION_CONSTRAINT in message or "commerce_settings_versions.version" in message:
            raise CommerceVersionConflictError(
                "another commerce settings version was saved first",
                context={"conflict": True, "version": version},
                cause=exc,
            ) from exc
        raise
    return version


async def list_versions(session: AsyncSession, *, limit: int) -> tuple[CommerceVersion, ...]:
    """The newest ``limit`` versions, newest first."""
    rows = await session.scalars(
        sa.select(CommerceSettingsVersionRow)
        .order_by(CommerceSettingsVersionRow.version.desc())
        .limit(limit)
    )
    return tuple(_to_version(row) for row in rows)


async def count_welcome_grants(session: AsyncSession, *, since: datetime) -> int:
    """Welcome-gift ledger rows written at or after ``since``. Uses the ``created_at`` index."""
    count = await session.scalar(
        sa.select(sa.func.count())
        .select_from(CreditLedgerRow)
        .where(
            CreditLedgerRow.reason == CreditReason.WELCOME_GRANT,
            CreditLedgerRow.created_at >= since,
        )
    )
    return int(count or 0)
