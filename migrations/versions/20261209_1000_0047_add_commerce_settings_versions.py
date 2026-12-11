"""Add commerce_settings_versions: the owner's prices, sale switches and welcome gift.

Revision ID: 0047
Revises: 0046
Create Date: 2026-12-09

DECISIONS.md D34. Money settings must survive a Redis ``FLUSHDB`` and eviction
(ADMIN_PANEL_PLAN §8.2), so they live here rather than beside the music and rail switches. The
table is append-only: each row is one immutable version of the operator's overrides, the
highest ``version`` is in force, and no row at all means "every process uses its env values".

* ``version`` — ``UNIQUE`` and ``>= 1``. Two owners saving from the same base both try to
  insert ``base + 1``; the second is refused by the constraint, not silently overwritten.
* ``payload`` — only the keys an operator has set; an absent key keeps tracking env.
* ``changed_keys`` — what this version changed, for the panel's history.
* ``created_by_id`` — ``ON DELETE SET NULL``; ``created_by_username`` keeps the row readable.
* ``reason_code`` / ``reason_ref`` — the closed code and ticket reference. The operator's
  free text is NOT stored here: it is on ``admin_audit_log``'s 90-day reason clock.

No personal data, no retention clock. No GRANT is issued: the GRANTs in 0007 and 0011 are on
functions, and table privileges for the application role come from the deployment's default
privileges, exactly as every other table since 0001.

``CreditReason.WELCOME_GRANT`` needs no DDL: enum columns are ``VARCHAR(32)`` without a CHECK.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0047"
down_revision: str | None = "0046"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "commerce_settings_versions"
#: Literals, not the model's constants: no migration imports application code.
_USERNAME_LENGTH = 64
_REASON_CODE_LENGTH = 32
_REASON_REF_LENGTH = 64


def upgrade() -> None:
    op.create_table(
        _TABLE,
        sa.Column(
            "id",
            sa.BigInteger().with_variant(sa.Integer, "sqlite"),
            autoincrement=True,
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("changed_keys", sa.JSON(), nullable=False),
        sa.Column("created_by_id", sa.Uuid(), nullable=True),
        sa.Column("created_by_username", sa.String(length=_USERNAME_LENGTH), nullable=False),
        sa.Column("reason_code", sa.String(length=_REASON_CODE_LENGTH), nullable=False),
        sa.Column("reason_ref", sa.String(length=_REASON_REF_LENGTH), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "version >= 1", name=op.f("ck_commerce_settings_versions_version_positive")
        ),
        sa.ForeignKeyConstraint(
            ["created_by_id"],
            ["admin_users.id"],
            name=op.f("fk_commerce_settings_versions_created_by_id_admin_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_commerce_settings_versions")),
        sa.UniqueConstraint("version", name=op.f("uq_commerce_settings_versions_version")),
    )
    with op.batch_alter_table(_TABLE, schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_commerce_settings_versions_created_at"), ["created_at"], unique=False
        )


def downgrade() -> None:
    """Drop the table. Every process then reverts to its env values on its next TTL expiry
    (at most ``COMMERCE_TTL_S`` later): prices, sale switches and the welcome gift — which is
    OFF by default — all go back to what the env files say."""
    with op.batch_alter_table(_TABLE, schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_commerce_settings_versions_created_at"))

    op.drop_table(_TABLE)
