"""Add the web surface's drafts and sessions, and count their sweeps.

Revision ID: 0043
Revises: 0042
Create Date: 2026-11-27

WEB_AND_MINI_APP_BUILD_PLAN §4.4 (R4, SHOULD — M1 needs both):

* ``web_drafts`` — wizard answers parked server-side so the draft can be claimed atomically
  at sign-in. ``payload`` is JSONB (JSON on SQLite) and holds personal data; ``version`` is
  optimistic concurrency; ``expires_at`` is the retention clock the purge reads. Indexed on
  ``(telegram_user_id, updated_at DESC)`` for "this account's latest draft" (hand-named
  ``ix_web_drafts_telegram_user_id_updated_at``).
* ``web_sessions`` — ``admin_sessions``' shape for customers, minus step-up: a token digest,
  a CSRF token, three clocks, a revocation instant and recorded-not-enforced IPs.
* ``purge_runs`` gains ``share_links_deleted``, ``web_drafts_deleted`` and
  ``web_sessions_deleted``, defaulting to 0 so every stored run still reads, because a sweep
  whose count is not stored is a backlog the panel reports as zero.

**The downgrade drops both tables and the three counters.** Every web customer is signed out
and every parked draft is lost.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0043"
down_revision: str | None = "0042"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_DRAFTS = "web_drafts"
_SESSIONS = "web_sessions"
_SHA256_LENGTH = 64
_CSRF_TOKEN_LENGTH = 64
_IP_LENGTH = 45
_USER_AGENT_LENGTH = 256
_DRAFTS_BY_ACCOUNT_INDEX = "ix_web_drafts_telegram_user_id_updated_at"
_PURGE_COUNTERS = ("share_links_deleted", "web_drafts_deleted", "web_sessions_deleted")

_DRAFT_INDEXES: tuple[str, ...] = ("visitor_key_sha256", "expires_at")
#: ``(column, unique)``.
_SESSION_INDEXES: tuple[tuple[str, bool], ...] = (
    ("telegram_user_id", False),
    ("token_sha256", True),
    ("expires_at", False),
)


def upgrade() -> None:
    op.create_table(
        _DRAFTS,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("telegram_user_id", sa.BigInteger(), nullable=True),
        sa.Column("visitor_key_sha256", sa.String(length=_SHA256_LENGTH), nullable=True),
        sa.Column(
            "payload",
            sa.JSON(none_as_null=True).with_variant(
                postgresql.JSONB(none_as_null=True), "postgresql"
            ),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_web_drafts")),
    )
    with op.batch_alter_table(_DRAFTS, schema=None) as batch_op:
        for column in _DRAFT_INDEXES:
            batch_op.create_index(batch_op.f(f"ix_{_DRAFTS}_{column}"), [column], unique=False)
    op.create_index(
        _DRAFTS_BY_ACCOUNT_INDEX,
        _DRAFTS,
        ["telegram_user_id", sa.text("updated_at DESC")],
        unique=False,
    )

    op.create_table(
        _SESSIONS,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("telegram_user_id", sa.BigInteger(), nullable=False),
        sa.Column("token_sha256", sa.String(length=_SHA256_LENGTH), nullable=False),
        sa.Column("csrf_token", sa.String(length=_CSRF_TOKEN_LENGTH), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_ip", sa.String(length=_IP_LENGTH), nullable=True),
        sa.Column("last_ip", sa.String(length=_IP_LENGTH), nullable=True),
        sa.Column("user_agent", sa.String(length=_USER_AGENT_LENGTH), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_web_sessions")),
    )
    with op.batch_alter_table(_SESSIONS, schema=None) as batch_op:
        for column, unique in _SESSION_INDEXES:
            batch_op.create_index(batch_op.f(f"ix_{_SESSIONS}_{column}"), [column], unique=unique)

    with op.batch_alter_table("purge_runs", schema=None) as batch_op:
        for column in _PURGE_COUNTERS:
            batch_op.add_column(sa.Column(column, sa.Integer(), nullable=False, server_default="0"))


def downgrade() -> None:
    with op.batch_alter_table("purge_runs", schema=None) as batch_op:
        for column in reversed(_PURGE_COUNTERS):
            batch_op.drop_column(column)

    with op.batch_alter_table(_SESSIONS, schema=None) as batch_op:
        for column, _ in reversed(_SESSION_INDEXES):
            batch_op.drop_index(batch_op.f(f"ix_{_SESSIONS}_{column}"))
    op.drop_table(_SESSIONS)

    op.drop_index(_DRAFTS_BY_ACCOUNT_INDEX, table_name=_DRAFTS)
    with op.batch_alter_table(_DRAFTS, schema=None) as batch_op:
        for column in reversed(_DRAFT_INDEXES):
            batch_op.drop_index(batch_op.f(f"ix_{_DRAFTS}_{column}"))
    op.drop_table(_DRAFTS)
