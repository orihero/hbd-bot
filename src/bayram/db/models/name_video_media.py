"""``name_video_media`` — the files of one rendered name video (NEW_YEAR_NAME_VIDEO_SPEC §3.1).

Revision 0047. One row per RENDER: the three storage keys (``namevideos/<id>/…``), their
digests and sizes, the probe facts and the Telegram ``file_id`` once the bot has sent it.

**Shared, sometimes.** A render made from a name alone (no photo, the name spoken, the engine
display as predicted) carries ``cache_key``, and any later request for the same name in the
same template, version, language and CTA band is answered from it (§2.9). Everything else
(a photo, a TTS fallback, a display mismatch) has ``cache_key IS NULL`` and belongs to its one
request. The unique index allows any number of NULLs on both dialects.

**Personal data by reference.** The row holds no name, but the files have the name drawn on
them (and, with a photo, a face). ``expires_at`` is the purge clock: extended on each shared
hit; the retention pass deletes the files first and the row once no live request references it.
"""

from __future__ import annotations

from datetime import datetime
from typing import Final
from uuid import UUID, uuid4

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from bayram.db.base import SHA256_LENGTH, Base, TimestampMixin, UtcDateTime

__all__ = ["CACHE_KEY_INDEX", "NameVideoMediaRow"]

#: Hand-named, and spelled identically in revision 0047.
CACHE_KEY_INDEX: Final[str] = "ux_name_video_media_cache_key"
_TEMPLATE_ID_LENGTH: Final[int] = 32
_VERSION_LENGTH: Final[int] = 16
_LANG_LENGTH: Final[int] = 8


class NameVideoMediaRow(TimestampMixin, Base):
    """One rendered file set. See the module docstring."""

    __tablename__ = "name_video_media"
    __table_args__ = (
        sa.CheckConstraint("length(template_id) BETWEEN 2 AND 24", name="template_id_length"),
        sa.CheckConstraint("length(lang) = 2", name="lang_length"),
        sa.Index(CACHE_KEY_INDEX, "cache_key", unique=True),
    )

    id: Mapped[UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid4)
    #: The shared-cache key (§2.9); NULL for anything not shareable.
    cache_key: Mapped[str | None] = mapped_column(sa.String(SHA256_LENGTH), nullable=True)
    template_id: Mapped[str] = mapped_column(sa.String(_TEMPLATE_ID_LENGTH), nullable=False)
    template_version: Mapped[str] = mapped_column(sa.String(_VERSION_LENGTH), nullable=False)
    lang: Mapped[str] = mapped_column(sa.String(_LANG_LENGTH), nullable=False)
    photo_used: Mapped[bool] = mapped_column(sa.Boolean, nullable=False)
    video_key: Mapped[str] = mapped_column(sa.Text, nullable=False)
    poster_key: Mapped[str] = mapped_column(sa.Text, nullable=False)
    thumb_key: Mapped[str] = mapped_column(sa.Text, nullable=False)
    video_sha256: Mapped[str] = mapped_column(sa.String(SHA256_LENGTH), nullable=False)
    poster_sha256: Mapped[str] = mapped_column(sa.String(SHA256_LENGTH), nullable=False)
    thumb_sha256: Mapped[str] = mapped_column(sa.String(SHA256_LENGTH), nullable=False)
    video_bytes: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    poster_bytes: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    thumb_bytes: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    duration_ms: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    width: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    height: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    #: Valid only for the bot that received it; cleared when Telegram rejects it (§2.12).
    tg_video_file_id: Mapped[str | None] = mapped_column(sa.Text, nullable=True)
    #: The purge clock; extended on each shared hit (§2.9).
    expires_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, index=True)
