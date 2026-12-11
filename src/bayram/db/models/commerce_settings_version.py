"""``commerce_settings_versions`` — every save of the owner's commerce settings (D34).

**Append-only, newest wins.** Each row is one immutable version of the operator's overrides;
the row with the highest ``version`` is the one in force and "no row" means "everything from
env". A save never updates a row: it inserts ``base_version + 1``, and ``UNIQUE(version)`` is
what makes two owners saving from the same base a conflict rather than a lost write.

**``payload`` holds only the keys an operator has set** (``bayram.commerce.settings``), so an
absent key keeps tracking the reading process's env. ``changed_keys`` is what THIS version
changed, which is what the history table shows.

**Not personal data, and in neither of ``tests/test_db/test_privacy_constraints.py``'s sets.**
Every column is a counter, a price, a boolean, a clock, an operator's id and username, a
closed reason code or a ticket reference. The operator's free-text reason is deliberately NOT
stored here: it goes to ``admin_audit_log``, whose 90-day reason clock sweeps it, and a copy
here would be prose on a row with no clock (the argument ``broadcasts`` makes).

**No retention clock.** A small, append-only table of operator decisions about prices is kept
for ever on purpose: it is the answer to "what did a song cost on 3 March?".
"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from bayram.db.base import ENUM_LENGTH, Base, UtcDateTime, utc_now
from bayram.db.models.admin_audit import ACTOR_USERNAME_LENGTH, REASON_REF_LENGTH

__all__ = ["CommerceSettingsVersionRow"]


class CommerceSettingsVersionRow(Base):
    """One saved version of the owner's commerce overrides."""

    __tablename__ = "commerce_settings_versions"
    __table_args__ = (
        sa.UniqueConstraint("version", name="uq_commerce_settings_versions_version"),
        sa.CheckConstraint("version >= 1", name="version_positive"),
    )

    #: The variant is what makes SQLite treat the column as a ROWID alias and autoincrement
    #: (``admin_audit_log.seq`` argues it).
    id: Mapped[int] = mapped_column(
        sa.BigInteger().with_variant(sa.Integer, "sqlite"),
        primary_key=True,
        autoincrement=True,
    )
    version: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(sa.JSON, nullable=False)
    changed_keys: Mapped[list[str]] = mapped_column(sa.JSON, nullable=False)
    #: ``SET NULL`` rather than ``RESTRICT``: the username beside it keeps the history
    #: readable after an operator account is gone, and a price history must not be what
    #: blocks removing an account.
    created_by_id: Mapped[UUID | None] = mapped_column(
        sa.Uuid, sa.ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True
    )
    created_by_username: Mapped[str] = mapped_column(
        sa.String(ACTOR_USERNAME_LENGTH), nullable=False
    )
    #: An ``AuditReasonCode`` value, stored as its string so this table never needs DDL when
    #: the closed vocabulary grows.
    reason_code: Mapped[str] = mapped_column(sa.String(ENUM_LENGTH), nullable=False)
    reason_ref: Mapped[str | None] = mapped_column(sa.String(REASON_REF_LENGTH), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        UtcDateTime, nullable=False, default=utc_now, index=True
    )
