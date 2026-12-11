"""``name_videos`` — one New Year name-video REQUEST (NEW_YEAR_NAME_VIDEO_SPEC §3.1).

Revision 0049. A row is who asked (owner, channel, UI language), for what (template, version,
video language, the recipient's name as the engine draws it, the cache key), the render status
and, once ``done``, the media row it points at (``name_video_media``, possibly shared).

**Personal data, on a clock.** ``recipient_name`` is what a customer typed; ``cache_key`` is a
dictionary-recoverable function of it; ``photo_bytes`` is a face (often a child's). The photo
is held only from submit to render start: NULLed when the render starts, on any failure, on
erasure, and by the retention safety net (§3.2 step 4) — never on a ``done`` row. Every row
carries ``expires_at`` (done + retention, failed + 1 day, erased = now). ``/forget``
anonymises in place (:class:`bayram.db.name_videos.NameVideoEraser`).

**The in-flight guard is the database's**: :data:`IN_FLIGHT_INDEX`, a partial unique index on
``owner_key`` over ``status IN ('queued','rendering')``.
"""

from __future__ import annotations

from datetime import datetime
from typing import Final
from uuid import UUID, uuid4

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from bayram.db.base import ENUM_LENGTH, SHA256_LENGTH, Base, TimestampMixin, UtcDateTime
from bayram.db.models.newyear_card import OWNER_KEY_LENGTH

__all__ = [
    "IN_FLIGHT_INDEX",
    "IN_FLIGHT_PREDICATE",
    "MAX_PHOTO_BYTES",
    "NameVideoRow",
]

#: Hand-named, and spelled identically in revision 0049.
IN_FLIGHT_INDEX: Final[str] = "ux_name_videos_owner_in_flight"
IN_FLIGHT_PREDICATE: Final[str] = "status IN ('queued', 'rendering')"
#: ``bayram.namevideo.photo_intake.MAX_PHOTO_BYTES``, restated as a literal for the CHECK.
MAX_PHOTO_BYTES: Final[int] = 6_291_456
_TEMPLATE_ID_LENGTH: Final[int] = 32
_VERSION_LENGTH: Final[int] = 16
_LANG_LENGTH: Final[int] = 8
_LOCALES: Final[str] = "('uz_latn', 'uz_cyrl', 'ru', 'en')"
_MIMES: Final[str] = "('image/jpeg', 'image/png', 'image/webp')"


class NameVideoRow(TimestampMixin, Base):
    """One name-video request. See the module docstring."""

    __tablename__ = "name_videos"
    __table_args__ = (
        sa.CheckConstraint("owner_key LIKE 'tg:%'", name="owner_key_is_telegram"),
        sa.CheckConstraint("channel IN ('bot', 'web', 'miniapp')", name="channel_known"),
        sa.CheckConstraint("length(template_id) BETWEEN 2 AND 24", name="template_id_length"),
        sa.CheckConstraint("length(lang) = 2", name="lang_length"),
        sa.CheckConstraint(f"ui_language IN {_LOCALES}", name="ui_language_known"),
        sa.CheckConstraint(
            "status IN ('queued', 'rendering', 'done', 'failed')", name="status_known"
        ),
        sa.CheckConstraint(
            f"photo_bytes IS NULL OR length(photo_bytes) <= {MAX_PHOTO_BYTES}",
            name="photo_bytes_bounded",
        ),
        sa.CheckConstraint(
            f"photo_mime IS NULL OR photo_mime IN {_MIMES}", name="photo_mime_known"
        ),
        sa.Index("ix_name_videos_owner_key_cache_key", "owner_key", "cache_key"),
        sa.Index("ix_name_videos_owner_key_status", "owner_key", "status"),
        sa.Index(
            IN_FLIGHT_INDEX,
            "owner_key",
            unique=True,
            postgresql_where=sa.text(IN_FLIGHT_PREDICATE),
            sqlite_where=sa.text(IN_FLIGHT_PREDICATE),
        ),
    )

    id: Mapped[UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid4)
    #: ``tg:<telegram_user_id>``; ``tg:0`` once erased.
    owner_key: Mapped[str] = mapped_column(sa.String(OWNER_KEY_LENGTH), nullable=False)
    #: What ``/forget`` finds the rows by; NULLed on erasure.
    telegram_user_id: Mapped[int | None] = mapped_column(sa.BigInteger, nullable=True, index=True)
    channel: Mapped[str] = mapped_column(sa.String(ENUM_LENGTH), nullable=False)
    template_id: Mapped[str] = mapped_column(sa.String(_TEMPLATE_ID_LENGTH), nullable=False)
    template_version: Mapped[str] = mapped_column(sa.String(_VERSION_LENGTH), nullable=False)
    #: The VIDEO language (engine code).
    lang: Mapped[str] = mapped_column(sa.String(_LANG_LENGTH), nullable=False)
    ui_language: Mapped[str] = mapped_column(sa.String(ENUM_LENGTH), nullable=False)
    #: PII: the predicted engine display. NULLed on erasure.
    recipient_name: Mapped[str | None] = mapped_column(sa.Text, nullable=True)
    #: Dictionary-recoverable hash of the name; NULL with a photo; NULLed on erasure.
    cache_key: Mapped[str | None] = mapped_column(sa.String(SHA256_LENGTH), nullable=True)
    has_photo: Mapped[bool] = mapped_column(sa.Boolean, nullable=False)
    #: PII (a face). Held only from submit to render start (§3.2).
    photo_bytes: Mapped[bytes | None] = mapped_column(sa.LargeBinary, nullable=True, deferred=True)
    photo_mime: Mapped[str | None] = mapped_column(sa.String(ENUM_LENGTH), nullable=True)
    status: Mapped[str] = mapped_column(sa.String(ENUM_LENGTH), nullable=False)
    failure_code: Mapped[str | None] = mapped_column(sa.String(ENUM_LENGTH), nullable=True)
    #: The engine/intake refusal slug (``too_long_for_template``, ``not_an_image``, ``expired``).
    failure_reason: Mapped[str | None] = mapped_column(sa.String(ENUM_LENGTH), nullable=True)
    budget_day_index: Mapped[int | None] = mapped_column(sa.Integer, nullable=True)
    media_id: Mapped[UUID | None] = mapped_column(
        sa.Uuid,
        sa.ForeignKey("name_video_media.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    delivery_requested_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    delivered_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    delivery_error: Mapped[str | None] = mapped_column(sa.String(ENUM_LENGTH), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    #: The purge clock: done + retention, failed + 1 day, erased = now.
    expires_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True, index=True)
