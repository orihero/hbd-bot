"""``share_links`` and ``share_link_stats`` — the public ``/g/<code>`` link to one song.

WEB_AND_MINI_APP_BUILD_PLAN §4.4 (R4), revision 0042.

**The recipient's name is never public, and that is structural.** Nothing on this table holds
it, and the one query that serves the public page
(:func:`bayram.db.share_links.public_share_statement`) never joins ``briefs`` at all, so no
``recipient_*`` column can reach it; a test asserts that on the compiled SQL.
``sender_display`` is what the SENDER chose to show about themselves, typed on the share
screen, and nothing else.

**At most one LIVE link per order, enforced by the database.** :data:`LIVE_LINK_INDEX` is a
partial unique index on ``order_id`` over rows with ``revoked_at IS NULL``. Revoking and
re-sharing is therefore "revoke the old row, insert a new one" — the old code stops working
the moment it is revoked, and the revoked row stays as the record of when and why. Expiry is
NOT part of the predicate (``now()`` is not immutable, and a partial index cannot use it);
an expired-but-unrevoked row is invisible to every read and is deleted by the purge.

**Lifetime.** ``expires_at`` is copied from the song asset's own retention clock when the link
is minted: a link must never outlive the bytes it plays. The purge deletes rows past it
(``bayram.db.purge``), and the stats go with them by ``ON DELETE CASCADE``. A refund revokes
the order's live link in the same transaction as the refund itself
(``bayram.db.credit_settlement.refund``, FR-104), and ``/forget`` deletes the owner's links.

**Stats live in their own table** so a page view is an ``UPDATE`` on a narrow counter row
and never a write to the link a customer can revoke — and so the counters carry no person:
a link id, two integers and a clock.
"""

from __future__ import annotations

from datetime import datetime
from typing import Final
from uuid import UUID, uuid4

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from bayram.db.base import Base, UtcDateTime, enum_type, utc_now
from bayram.db.enums import ShareLinkRevokeReason

__all__ = [
    "LIVE_LINK_INDEX",
    "LIVE_LINK_PREDICATE",
    "SENDER_DISPLAY_LENGTH",
    "SHORT_CODE_LENGTH",
    "SHORT_CODE_MIN_LENGTH",
    "ShareLinkRow",
    "ShareLinkStatsRow",
]

#: The column width. Codes are minted at :data:`SHORT_CODE_MIN_LENGTH` or longer.
SHORT_CODE_LENGTH: Final[int] = 24
#: At least 10 base62 characters (≈59.5 bits) — the plan's floor, so a code cannot be walked.
SHORT_CODE_MIN_LENGTH: Final[int] = 10
#: What the sender chose to show as "from". Short, because it is rendered in a page title.
SENDER_DISPLAY_LENGTH: Final[int] = 64

#: Hand-named, and spelled identically in revision 0042.
LIVE_LINK_INDEX: Final[str] = "uq_share_links_live_order_id"
#: A bare predicate both engines accept in a partial index.
LIVE_LINK_PREDICATE: Final[str] = "revoked_at IS NULL"


class ShareLinkRow(Base):
    """One public link to one order's song. See the module docstring."""

    __tablename__ = "share_links"
    __table_args__ = (
        sa.Index(
            LIVE_LINK_INDEX,
            "order_id",
            unique=True,
            postgresql_where=sa.text(LIVE_LINK_PREDICATE),
            sqlite_where=sa.text(LIVE_LINK_PREDICATE),
        ),
    )

    id: Mapped[UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid4)
    #: Base62, at least :data:`SHORT_CODE_MIN_LENGTH` characters. The only public handle.
    short_code: Mapped[str] = mapped_column(
        sa.String(SHORT_CODE_LENGTH), nullable=False, unique=True, index=True
    )
    order_id: Mapped[UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    #: Whose link this is: the account that may revoke it, and what ``/forget`` deletes by.
    telegram_user_id: Mapped[int] = mapped_column(sa.BigInteger, nullable=False, index=True)
    #: Whether the public page shows the lyric. The sender's choice; off unless chosen.
    show_lyrics: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, default=False)
    sender_display: Mapped[str | None] = mapped_column(
        sa.String(SENDER_DISPLAY_LENGTH), nullable=True
    )
    #: Copied from the song asset's retention clock at mint time. The purge sweeps it.
    expires_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, index=True)
    revoked_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    revoke_reason: Mapped[ShareLinkRevokeReason | None] = mapped_column(
        enum_type(ShareLinkRevokeReason), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=utc_now)


class ShareLinkStatsRow(Base):
    """Counters for one link. No person on it: a link id, two integers, one clock."""

    __tablename__ = "share_link_stats"

    share_link_id: Mapped[UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("share_links.id", ondelete="CASCADE"), primary_key=True
    )
    views: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0)
    plays: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0)
    last_viewed_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
