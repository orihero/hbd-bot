"""``web_drafts`` — wizard answers parked server-side for the web and the Mini App.

WEB_AND_MINI_APP_BUILD_PLAN §4.4 (SHOULD, needed by M1), revision 0043.

**Postgres, not Redis**, so a draft written by an anonymous browser can be CLAIMED by the
account that signs in at the pay step in one conditional ``UPDATE`` — the claim is atomic, and
a draft is never half-owned. ``telegram_user_id`` is therefore nullable: ``NULL`` is a draft
nobody has signed in for yet, found by ``visitor_key_sha256`` (the digest of the anonymous
browser's cookie; the raw value never reaches this table, like ``admin_sessions``' token).

**``payload`` is the draft, and it holds personal data** — the recipient's name and the
sender's note, exactly what ``briefs`` holds for a placed order. It is JSONB on Postgres and
plain JSON on SQLite. It is NOT a ``WizardDraft`` column-for-column: that model's serialized
fields hash into every order id (``order_fingerprint``), so the draft is stored as the
document the API validated, and the model never grows a field for the web.

**``version`` is optimistic concurrency.** Every write names the version it read and bumps it
in the same ``UPDATE``; a write that matched no row lost a race with another tab and is told
so, rather than silently overwriting the newer answers.

**Lifetime.** ``expires_at`` is a retention clock the purge reads (``bayram.db.purge``): an
abandoned draft is deleted, not kept. ``/forget`` deletes the account's drafts outright.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Final
from uuid import UUID, uuid4

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from bayram.db.base import SHA256_LENGTH, Base, UtcDateTime, utc_now

__all__ = ["WEB_DRAFTS_BY_ACCOUNT_INDEX", "WebDraftRow"]

#: Hand-named because its second column is descending, and spelled identically in 0043.
WEB_DRAFTS_BY_ACCOUNT_INDEX: Final[str] = "ix_web_drafts_telegram_user_id_updated_at"


class WebDraftRow(Base):
    """One parked draft. See the module docstring."""

    __tablename__ = "web_drafts"
    __table_args__ = (
        # "This account's most recent draft" is the one read the API makes after sign-in.
        sa.Index(WEB_DRAFTS_BY_ACCOUNT_INDEX, "telegram_user_id", sa.text("updated_at DESC")),
    )

    id: Mapped[UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid4)
    #: ``NULL`` until the draft is claimed at sign-in.
    telegram_user_id: Mapped[int | None] = mapped_column(sa.BigInteger, nullable=True)
    #: ``sha256`` of the anonymous browser's cookie. Cleared when the draft is claimed.
    visitor_key_sha256: Mapped[str | None] = mapped_column(
        sa.String(SHA256_LENGTH), nullable=True, index=True
    )
    payload: Mapped[dict[str, Any]] = mapped_column(
        sa.JSON(none_as_null=True).with_variant(JSONB(none_as_null=True), "postgresql"),
        nullable=False,
    )
    version: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=utc_now)
    #: The retention clock. Pushed forward on every write; swept by the purge.
    expires_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, index=True)
