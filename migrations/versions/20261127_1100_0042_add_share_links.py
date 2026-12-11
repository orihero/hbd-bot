"""Add the public share link (``/g/<code>``) and its counters.

Revision ID: 0042
Revises: 0041
Create Date: 2026-11-27

WEB_AND_MINI_APP_BUILD_PLAN §4.4 (R4, MUST). Two new tables and nothing else:

* ``share_links`` — one public link to one order's song. ``short_code`` is unique;
  ``order_id`` cascades with its order; ``expires_at`` is copied from the song asset's clock
  and swept by the purge. **At most one LIVE link per order** is a partial unique index on
  ``order_id`` ``WHERE revoked_at IS NULL`` (hand-named ``uq_share_links_live_order_id``,
  matching ``bayram.db.models.share_link.LIVE_LINK_INDEX``). Expiry cannot be part of that
  predicate — ``now()`` is not immutable — so an expired, unrevoked row is hidden by every
  read and deleted by the purge.
* ``share_link_stats`` — views, plays and the last view, one row per link, cascading with it.

Nothing here holds the recipient's name, and the public query never joins ``briefs``.

**The downgrade drops both tables**, and every link already handed out stops resolving.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0042"
down_revision: str | None = "0041"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_LINKS = "share_links"
_STATS = "share_link_stats"
#: Literal widths; no migration imports application code.
_SHORT_CODE_LENGTH = 24
_SENDER_DISPLAY_LENGTH = 64
_ENUM_LENGTH = 32
_LIVE_LINK_INDEX = "uq_share_links_live_order_id"
_LIVE_LINK_PREDICATE = "revoked_at IS NULL"

#: ``(column, unique)`` through ``batch_op.f()`` — the names ``create_all`` derives.
_INDEXES: tuple[tuple[str, bool], ...] = (
    ("short_code", True),
    ("order_id", False),
    ("telegram_user_id", False),
    ("expires_at", False),
)


def upgrade() -> None:
    op.create_table(
        _LINKS,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("short_code", sa.String(length=_SHORT_CODE_LENGTH), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("telegram_user_id", sa.BigInteger(), nullable=False),
        sa.Column("show_lyrics", sa.Boolean(), nullable=False),
        sa.Column("sender_display", sa.String(length=_SENDER_DISPLAY_LENGTH), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoke_reason", sa.String(length=_ENUM_LENGTH), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["orders.id"],
            name=op.f("fk_share_links_order_id_orders"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_share_links")),
    )
    with op.batch_alter_table(_LINKS, schema=None) as batch_op:
        for column, unique in _INDEXES:
            batch_op.create_index(batch_op.f(f"ix_{_LINKS}_{column}"), [column], unique=unique)
    op.create_index(
        _LIVE_LINK_INDEX,
        _LINKS,
        ["order_id"],
        unique=True,
        postgresql_where=sa.text(_LIVE_LINK_PREDICATE),
        sqlite_where=sa.text(_LIVE_LINK_PREDICATE),
    )

    op.create_table(
        _STATS,
        sa.Column("share_link_id", sa.Uuid(), nullable=False),
        sa.Column("views", sa.Integer(), nullable=False),
        sa.Column("plays", sa.Integer(), nullable=False),
        sa.Column("last_viewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["share_link_id"],
            ["share_links.id"],
            name=op.f("fk_share_link_stats_share_link_id_share_links"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("share_link_id", name=op.f("pk_share_link_stats")),
    )


def downgrade() -> None:
    op.drop_table(_STATS)
    op.drop_index(_LIVE_LINK_INDEX, table_name=_LINKS)
    with op.batch_alter_table(_LINKS, schema=None) as batch_op:
        for column, _ in reversed(_INDEXES):
            batch_op.drop_index(batch_op.f(f"ix_{_LINKS}_{column}"))
    op.drop_table(_LINKS)
