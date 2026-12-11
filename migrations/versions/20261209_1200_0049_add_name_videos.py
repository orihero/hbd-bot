"""Add name_video_media, name_videos and name_video_budgets.

Revision ID: 0049
Revises: 0048
Create Date: 2026-12-09

NEW_YEAR_NAME_VIDEO_SPEC §3.1. The New Year name videos: a pre-produced video with music in
which the recipient's name is drawn and spoken, optionally with their photo, rendered by the
worker and requested from the bot, the website or the Mini App.

**Additive only.** Three NEW tables and nothing else: no existing table is altered, locked or
read, so the code before this release runs unchanged against ``0047``.

* ``name_video_media`` — the files of one render (``namevideos/<id>/…``). ``cache_key`` is set
  only for a shareable name-only render; its unique index allows any number of NULLs on both
  dialects. ``expires_at`` is extended by every shared hit.
* ``name_videos`` — one request. ``recipient_name``, ``cache_key`` and ``photo_bytes`` are
  personal data on the ``expires_at`` clock; ``photo_bytes`` is held only from submit to render
  start (bounded by a CHECK to 6 MiB). ``media_id`` references ``name_video_media`` ON DELETE
  SET NULL. The **partial unique index** ``ux_name_videos_owner_in_flight`` is the atomic
  one-video-in-flight-per-owner guard.
* ``name_video_budgets`` — the free daily cap, one row per owner (the ``0046`` budget shape).

CHECK constraints are portable (``LIKE``, ``length()``, ``IN``) because the unit suite builds
the schema on SQLite. Every literal mirrors the models; migrations import no application code.

**The downgrade drops all three tables** together with every name and photo they hold. Files
already in storage under ``namevideos/`` are NOT deleted by the downgrade; remove that prefix by
hand if the feature is rolled back for good.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0049"
down_revision: str | None = "0048"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_MEDIA = "name_video_media"
_VIDEOS = "name_videos"
_BUDGETS = "name_video_budgets"
#: Literal widths; no migration imports application code.
_OWNER_KEY_LENGTH = 80
_TEMPLATE_ID_LENGTH = 32
_VERSION_LENGTH = 16
_LANG_LENGTH = 8
_ENUM_LENGTH = 32
_SHA256_LENGTH = 64
_MAX_PHOTO_BYTES = 6_291_456
_LOCALES = "('uz_latn', 'uz_cyrl', 'ru', 'en')"
_MIMES = "('image/jpeg', 'image/png', 'image/webp')"
_CACHE_KEY_INDEX = "ux_name_video_media_cache_key"
_IN_FLIGHT_INDEX = "ux_name_videos_owner_in_flight"
_IN_FLIGHT_PREDICATE = "status IN ('queued', 'rendering')"

_MEDIA_INDEXES: tuple[str, ...] = ("expires_at", "created_at")
_VIDEO_INDEXES: tuple[str, ...] = ("telegram_user_id", "media_id", "expires_at", "created_at")
_VIDEO_COMPOSITES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("ix_name_videos_owner_key_cache_key", ("owner_key", "cache_key")),
    ("ix_name_videos_owner_key_status", ("owner_key", "status")),
)


def upgrade() -> None:
    op.create_table(
        _MEDIA,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("cache_key", sa.String(length=_SHA256_LENGTH), nullable=True),
        sa.Column("template_id", sa.String(length=_TEMPLATE_ID_LENGTH), nullable=False),
        sa.Column("template_version", sa.String(length=_VERSION_LENGTH), nullable=False),
        sa.Column("lang", sa.String(length=_LANG_LENGTH), nullable=False),
        sa.Column("photo_used", sa.Boolean(), nullable=False),
        sa.Column("video_key", sa.Text(), nullable=False),
        sa.Column("poster_key", sa.Text(), nullable=False),
        sa.Column("thumb_key", sa.Text(), nullable=False),
        sa.Column("video_sha256", sa.String(length=_SHA256_LENGTH), nullable=False),
        sa.Column("poster_sha256", sa.String(length=_SHA256_LENGTH), nullable=False),
        sa.Column("thumb_sha256", sa.String(length=_SHA256_LENGTH), nullable=False),
        sa.Column("video_bytes", sa.Integer(), nullable=False),
        sa.Column("poster_bytes", sa.Integer(), nullable=False),
        sa.Column("thumb_bytes", sa.Integer(), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("tg_video_file_id", sa.Text(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "length(template_id) BETWEEN 2 AND 24",
            name=op.f("ck_name_video_media_template_id_length"),
        ),
        sa.CheckConstraint("length(lang) = 2", name=op.f("ck_name_video_media_lang_length")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_name_video_media")),
    )
    with op.batch_alter_table(_MEDIA, schema=None) as batch_op:
        for column in _MEDIA_INDEXES:
            batch_op.create_index(batch_op.f(f"ix_{_MEDIA}_{column}"), [column], unique=False)
        batch_op.create_index(_CACHE_KEY_INDEX, ["cache_key"], unique=True)

    op.create_table(
        _VIDEOS,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner_key", sa.String(length=_OWNER_KEY_LENGTH), nullable=False),
        sa.Column("telegram_user_id", sa.BigInteger(), nullable=True),
        sa.Column("channel", sa.String(length=_ENUM_LENGTH), nullable=False),
        sa.Column("template_id", sa.String(length=_TEMPLATE_ID_LENGTH), nullable=False),
        sa.Column("template_version", sa.String(length=_VERSION_LENGTH), nullable=False),
        sa.Column("lang", sa.String(length=_LANG_LENGTH), nullable=False),
        sa.Column("ui_language", sa.String(length=_ENUM_LENGTH), nullable=False),
        sa.Column("recipient_name", sa.Text(), nullable=True),
        sa.Column("cache_key", sa.String(length=_SHA256_LENGTH), nullable=True),
        sa.Column("has_photo", sa.Boolean(), nullable=False),
        sa.Column("photo_bytes", sa.LargeBinary(), nullable=True),
        sa.Column("photo_mime", sa.String(length=_ENUM_LENGTH), nullable=True),
        sa.Column("status", sa.String(length=_ENUM_LENGTH), nullable=False),
        sa.Column("failure_code", sa.String(length=_ENUM_LENGTH), nullable=True),
        sa.Column("failure_reason", sa.String(length=_ENUM_LENGTH), nullable=True),
        sa.Column("budget_day_index", sa.Integer(), nullable=True),
        sa.Column("media_id", sa.Uuid(), nullable=True),
        sa.Column("delivery_requested_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delivery_error", sa.String(length=_ENUM_LENGTH), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "owner_key LIKE 'tg:%'", name=op.f("ck_name_videos_owner_key_is_telegram")
        ),
        sa.CheckConstraint(
            "channel IN ('bot', 'web', 'miniapp')", name=op.f("ck_name_videos_channel_known")
        ),
        sa.CheckConstraint(
            "length(template_id) BETWEEN 2 AND 24",
            name=op.f("ck_name_videos_template_id_length"),
        ),
        sa.CheckConstraint("length(lang) = 2", name=op.f("ck_name_videos_lang_length")),
        sa.CheckConstraint(
            f"ui_language IN {_LOCALES}", name=op.f("ck_name_videos_ui_language_known")
        ),
        sa.CheckConstraint(
            "status IN ('queued', 'rendering', 'done', 'failed')",
            name=op.f("ck_name_videos_status_known"),
        ),
        sa.CheckConstraint(
            f"photo_bytes IS NULL OR length(photo_bytes) <= {_MAX_PHOTO_BYTES}",
            name=op.f("ck_name_videos_photo_bytes_bounded"),
        ),
        sa.CheckConstraint(
            f"photo_mime IS NULL OR photo_mime IN {_MIMES}",
            name=op.f("ck_name_videos_photo_mime_known"),
        ),
        sa.ForeignKeyConstraint(
            ["media_id"],
            [f"{_MEDIA}.id"],
            name=op.f("fk_name_videos_media_id_name_video_media"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_name_videos")),
    )
    with op.batch_alter_table(_VIDEOS, schema=None) as batch_op:
        for column in _VIDEO_INDEXES:
            batch_op.create_index(batch_op.f(f"ix_{_VIDEOS}_{column}"), [column], unique=False)
        for name, columns in _VIDEO_COMPOSITES:
            batch_op.create_index(name, list(columns), unique=False)
    op.create_index(
        _IN_FLIGHT_INDEX,
        _VIDEOS,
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
        sa.CheckConstraint("used >= 0", name=op.f("ck_name_video_budgets_used_not_negative")),
        sa.PrimaryKeyConstraint("owner_key", name=op.f("pk_name_video_budgets")),
    )
    with op.batch_alter_table(_BUDGETS, schema=None) as batch_op:
        batch_op.create_index(batch_op.f(f"ix_{_BUDGETS}_created_at"), ["created_at"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table(_BUDGETS, schema=None) as batch_op:
        batch_op.drop_index(batch_op.f(f"ix_{_BUDGETS}_created_at"))
    op.drop_table(_BUDGETS)

    op.drop_index(_IN_FLIGHT_INDEX, table_name=_VIDEOS)
    with op.batch_alter_table(_VIDEOS, schema=None) as batch_op:
        for name, _ in reversed(_VIDEO_COMPOSITES):
            batch_op.drop_index(name)
        for column in reversed(_VIDEO_INDEXES):
            batch_op.drop_index(batch_op.f(f"ix_{_VIDEOS}_{column}"))
    op.drop_table(_VIDEOS)

    with op.batch_alter_table(_MEDIA, schema=None) as batch_op:
        batch_op.drop_index(_CACHE_KEY_INDEX)
        for column in reversed(_MEDIA_INDEXES):
            batch_op.drop_index(batch_op.f(f"ix_{_MEDIA}_{column}"))
    op.drop_table(_MEDIA)
