"""Add newyear_cards and newyear_card_budgets.

Revision ID: 0048
Revises: 0047
Create Date: 2026-12-07

NEW_YEAR_CARDS_SPEC §3.1. The New Year cards feature: a personalised animated card rendered
by the worker, requested from the bot, the website or the Mini App.

**Additive only.** Two NEW tables and nothing else: no existing table is altered, locked or
read, so the rc8 code runs unchanged against ``0046`` and the release can migrate before the
new wheel is installed.

* ``newyear_cards`` — one card render. ``recipient_name`` and ``sender_name`` are personal
  data on the ``expires_at`` clock (done + retention, failed + 1 day, erased = now); the
  hourly retention pass deletes the files and then the row, and ``/forget`` anonymises in
  place. The **partial unique index** ``ux_newyear_cards_owner_in_flight`` on ``owner_key``
  over ``status IN ('queued','rendering')`` is the atomic one-card-in-flight-per-owner guard
  (hand-named, matching ``bayram.db.models.newyear_card.IN_FLIGHT_INDEX``).
* ``newyear_card_budgets`` — the free daily cap, one row per owner, rolled over in place
  (the ``lyric_budgets`` shape of ``0013``).

CHECK constraints are portable (``LIKE``, ``length()``, ``IN``): the unit suite builds the
schema on SQLite, which has no regex operator. Every literal here mirrors the models rather
than importing them: migrations must not import application code, and a test asserts that.

**The downgrade drops both tables**, together with every card name they hold. Rendered files
already in storage under ``cards/`` are NOT deleted by the downgrade; remove that prefix by
hand if the feature is rolled back for good.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0048"
down_revision: str | None = "0047"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CARDS = "newyear_cards"
_BUDGETS = "newyear_card_budgets"
#: Literal widths; no migration imports application code.
_OWNER_KEY_LENGTH = 80
_STYLE_ID_LENGTH = 8
_ENUM_LENGTH = 32
_SHA256_LENGTH = 64
_LOCALES = "('uz_latn', 'uz_cyrl', 'ru', 'en')"
_IN_FLIGHT_INDEX = "ux_newyear_cards_owner_in_flight"
_IN_FLIGHT_PREDICATE = "status IN ('queued', 'rendering')"

#: ``(column, unique)`` through ``batch_op.f()`` — the names ``create_all`` derives.
_INDEXES: tuple[tuple[str, bool], ...] = (
    ("telegram_user_id", False),
    ("expires_at", False),
    ("created_at", False),
)
#: Hand-named composite indexes, spelled as on the model.
_COMPOSITES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("ix_newyear_cards_owner_key_render_hash", ("owner_key", "render_hash")),
    ("ix_newyear_cards_owner_key_status", ("owner_key", "status")),
)


def upgrade() -> None:
    op.create_table(
        _CARDS,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner_key", sa.String(length=_OWNER_KEY_LENGTH), nullable=False),
        sa.Column("telegram_user_id", sa.BigInteger(), nullable=True),
        sa.Column("channel", sa.String(length=_ENUM_LENGTH), nullable=False),
        sa.Column("style_id", sa.String(length=_STYLE_ID_LENGTH), nullable=False),
        sa.Column("locale", sa.String(length=_ENUM_LENGTH), nullable=False),
        sa.Column("ui_language", sa.String(length=_ENUM_LENGTH), nullable=False),
        sa.Column("recipient_name", sa.Text(), nullable=True),
        sa.Column("sender_name", sa.Text(), nullable=True),
        sa.Column("render_hash", sa.String(length=_SHA256_LENGTH), nullable=False),
        sa.Column("renderer_version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=_ENUM_LENGTH), nullable=False),
        sa.Column("failure_code", sa.String(length=_ENUM_LENGTH), nullable=True),
        sa.Column("budget_day_index", sa.Integer(), nullable=True),
        sa.Column("mp4_key", sa.Text(), nullable=True),
        sa.Column("jpg_key", sa.Text(), nullable=True),
        sa.Column("gif_key", sa.Text(), nullable=True),
        sa.Column("mp4_sha256", sa.String(length=_SHA256_LENGTH), nullable=True),
        sa.Column("jpg_sha256", sa.String(length=_SHA256_LENGTH), nullable=True),
        sa.Column("gif_sha256", sa.String(length=_SHA256_LENGTH), nullable=True),
        sa.Column("mp4_bytes", sa.Integer(), nullable=True),
        sa.Column("jpg_bytes", sa.Integer(), nullable=True),
        sa.Column("gif_bytes", sa.Integer(), nullable=True),
        sa.Column("tg_animation_file_id", sa.Text(), nullable=True),
        sa.Column("tg_photo_file_id", sa.Text(), nullable=True),
        sa.Column("delivery_requested_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delivery_error", sa.String(length=_ENUM_LENGTH), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "owner_key LIKE 'tg:%'", name=op.f("ck_newyear_cards_owner_key_is_telegram")
        ),
        sa.CheckConstraint(
            "channel IN ('bot', 'web', 'miniapp')", name=op.f("ck_newyear_cards_channel_known")
        ),
        sa.CheckConstraint("length(style_id) = 3", name=op.f("ck_newyear_cards_style_id_length")),
        sa.CheckConstraint(f"locale IN {_LOCALES}", name=op.f("ck_newyear_cards_locale_known")),
        sa.CheckConstraint(
            f"ui_language IN {_LOCALES}", name=op.f("ck_newyear_cards_ui_language_known")
        ),
        sa.CheckConstraint(
            "status IN ('queued', 'rendering', 'done', 'failed')",
            name=op.f("ck_newyear_cards_status_known"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_newyear_cards")),
    )
    with op.batch_alter_table(_CARDS, schema=None) as batch_op:
        for column, unique in _INDEXES:
            batch_op.create_index(batch_op.f(f"ix_{_CARDS}_{column}"), [column], unique=unique)
        for name, columns in _COMPOSITES:
            batch_op.create_index(name, list(columns), unique=False)
    op.create_index(
        _IN_FLIGHT_INDEX,
        _CARDS,
        ["owner_key"],
        unique=True,
        postgresql_where=sa.text(_IN_FLIGHT_PREDICATE),
        sqlite_where=sa.text(_IN_FLIGHT_PREDICATE),
    )

    op.create_table(
        _BUDGETS,
        sa.Column("owner_key", sa.String(length=_OWNER_KEY_LENGTH), nullable=False),
        sa.Column("day_index", sa.Integer(), nullable=False),
        sa.Column("used", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("used >= 0", name=op.f("ck_newyear_card_budgets_used_not_negative")),
        sa.PrimaryKeyConstraint("owner_key", name=op.f("pk_newyear_card_budgets")),
    )
    with op.batch_alter_table(_BUDGETS, schema=None) as batch_op:
        batch_op.create_index(batch_op.f(f"ix_{_BUDGETS}_created_at"), ["created_at"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table(_BUDGETS, schema=None) as batch_op:
        batch_op.drop_index(batch_op.f(f"ix_{_BUDGETS}_created_at"))
    op.drop_table(_BUDGETS)

    op.drop_index(_IN_FLIGHT_INDEX, table_name=_CARDS)
    with op.batch_alter_table(_CARDS, schema=None) as batch_op:
        for name, _ in reversed(_COMPOSITES):
            batch_op.drop_index(name)
        for column, _ in reversed(_INDEXES):
            batch_op.drop_index(batch_op.f(f"ix_{_CARDS}_{column}"))
    op.drop_table(_CARDS)
