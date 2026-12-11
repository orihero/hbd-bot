"""Add name_video_purchases: paid extra New Year name videos.

Revision ID: 0049
Revises: 0048
Create Date: 2026-12-09

NEW_YEAR_NAME_VIDEO_SPEC §10.2. One free name video per account per UTC day stays; every
further one that day is sold through the song rails. A row here is one OFFER — the request
(template, version, languages, the predicted name, the optional photo) held from the moment the
free video is found spent until the payment lands — and, once paid, its receipt and the video it
bought.

**Additive only.** One NEW table and nothing else: no existing table is altered, locked or read,
so the code before this release runs unchanged against ``0048``. ``payment_intents.product``
gains the value ``namevideo`` without DDL (``enum_type`` renders a plain ``VARCHAR(32)``).

* ``recipient_name`` and ``photo_bytes`` are personal data held only while the offer is open or
  the paid request is being started (CHECK-bounded to 6 MiB like ``name_videos``).
* ``ux_name_video_purchases_owner_awaiting`` — partial unique on ``owner_key`` over
  ``state = 'awaiting'``: one open offer per account.
* ``ux_name_video_purchases_paid_key`` — unique on ``paid_key`` (NULLs allowed on both
  dialects): one settlement per payment, so a replay writes nothing.

CHECK constraints are portable (``LIKE``, ``length()``, ``IN``) because the unit suite builds the
schema on SQLite. Every literal mirrors the model; migrations import no application code.

**The downgrade drops the table** with every name, photo and receipt it holds. The money itself
stays recorded on ``payment_intents``.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0049"
down_revision: str | None = "0048"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "name_video_purchases"
_OWNER_KEY_LENGTH = 80
_TEMPLATE_ID_LENGTH = 32
_VERSION_LENGTH = 16
_LANG_LENGTH = 8
_ENUM_LENGTH = 32
_KEY_LENGTH = 128
_PROVIDER_LENGTH = 32
_REFERENCE_LENGTH = 64
_MAX_PHOTO_BYTES = 6_291_456
_STATES = "('awaiting', 'expired', 'paid', 'used', 'credit')"
_MIMES = "('image/jpeg', 'image/png', 'image/webp')"
_AWAITING_INDEX = "ux_name_video_purchases_owner_awaiting"
_AWAITING_PREDICATE = "state = 'awaiting'"
_PAID_KEY_INDEX = "ux_name_video_purchases_paid_key"
_OWNER_STATE_INDEX = "ix_name_video_purchases_owner_key_state"
_INDEXES: tuple[str, ...] = ("telegram_user_id", "video_id", "expires_at", "created_at")


def upgrade() -> None:
    op.create_table(
        _TABLE,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner_key", sa.String(length=_OWNER_KEY_LENGTH), nullable=False),
        sa.Column("telegram_user_id", sa.BigInteger(), nullable=True),
        sa.Column("channel", sa.String(length=_ENUM_LENGTH), nullable=False),
        sa.Column("template_id", sa.String(length=_TEMPLATE_ID_LENGTH), nullable=True),
        sa.Column("template_version", sa.String(length=_VERSION_LENGTH), nullable=True),
        sa.Column("lang", sa.String(length=_LANG_LENGTH), nullable=True),
        sa.Column("ui_language", sa.String(length=_ENUM_LENGTH), nullable=True),
        sa.Column("recipient_name", sa.Text(), nullable=True),
        sa.Column("has_photo", sa.Boolean(), nullable=False),
        sa.Column("photo_bytes", sa.LargeBinary(), nullable=True),
        sa.Column("photo_mime", sa.String(length=_ENUM_LENGTH), nullable=True),
        sa.Column("state", sa.String(length=_ENUM_LENGTH), nullable=False),
        sa.Column("amount_minor", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("valid_until", sa.DateTime(timezone=True), nullable=False),
        sa.Column("paid_key", sa.String(length=_KEY_LENGTH), nullable=True),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("provider", sa.String(length=_PROVIDER_LENGTH), nullable=True),
        sa.Column("reference", sa.String(length=_REFERENCE_LENGTH), nullable=True),
        sa.Column("video_id", sa.Uuid(), nullable=True),
        sa.Column("claimed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "owner_key LIKE 'tg:%'", name=op.f("ck_name_video_purchases_owner_key_is_telegram")
        ),
        sa.CheckConstraint(
            "channel IN ('bot', 'web', 'miniapp')",
            name=op.f("ck_name_video_purchases_channel_known"),
        ),
        sa.CheckConstraint(f"state IN {_STATES}", name=op.f("ck_name_video_purchases_state_known")),
        sa.CheckConstraint(
            "amount_minor >= 0", name=op.f("ck_name_video_purchases_amount_not_negative")
        ),
        sa.CheckConstraint(
            f"photo_bytes IS NULL OR length(photo_bytes) <= {_MAX_PHOTO_BYTES}",
            name=op.f("ck_name_video_purchases_photo_bytes_bounded"),
        ),
        sa.CheckConstraint(
            f"photo_mime IS NULL OR photo_mime IN {_MIMES}",
            name=op.f("ck_name_video_purchases_photo_mime_known"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_name_video_purchases")),
    )
    with op.batch_alter_table(_TABLE, schema=None) as batch_op:
        for column in _INDEXES:
            batch_op.create_index(batch_op.f(f"ix_{_TABLE}_{column}"), [column], unique=False)
        batch_op.create_index(_OWNER_STATE_INDEX, ["owner_key", "state"], unique=False)
        batch_op.create_index(_PAID_KEY_INDEX, ["paid_key"], unique=True)
    op.create_index(
        _AWAITING_INDEX,
        _TABLE,
        ["owner_key"],
        unique=True,
        postgresql_where=sa.text(_AWAITING_PREDICATE),
        sqlite_where=sa.text(_AWAITING_PREDICATE),
    )


def downgrade() -> None:
    op.drop_index(_AWAITING_INDEX, table_name=_TABLE)
    with op.batch_alter_table(_TABLE, schema=None) as batch_op:
        batch_op.drop_index(_PAID_KEY_INDEX)
        batch_op.drop_index(_OWNER_STATE_INDEX)
        for column in reversed(_INDEXES):
            batch_op.drop_index(batch_op.f(f"ix_{_TABLE}_{column}"))
    op.drop_table(_TABLE)
