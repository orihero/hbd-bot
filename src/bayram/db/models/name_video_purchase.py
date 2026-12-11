"""``name_video_purchases`` — one paid-extra OFFER and, once paid, its receipt
(NEW_YEAR_NAME_VIDEO_SPEC §10.2).

Revision 0050. A row is created when an account's free video of the day is spent and it asks for
another: it holds the request (template, version, video language, the predicted engine display,
the optional photo) until the payment lands, then the money (``paid_key``, ``paid_at``,
``provider``, ``reference``) and the video it bought (``video_id``).

**Personal data, on a short clock.** ``recipient_name`` and ``photo_bytes`` are held only while
the row is ``awaiting`` (at most :data:`OFFER_TTL` plus one retention pass) or ``paid`` (seconds,
until the video is started). Converting the row into a ``name_videos`` request drops both; an
unpaid offer loses both when it lapses; ``/forget`` drops both and the account id. A paid row
is then a receipt with no name on it and is KEPT, like ``topup_purchases``.

**One open offer per account** is the database's guard: :data:`AWAITING_INDEX`, a partial unique
index on ``owner_key`` over ``state = 'awaiting'``. **One settlement per payment** is
``paid_key``'s unique index.
"""

from __future__ import annotations

from datetime import datetime
from typing import Final
from uuid import UUID, uuid4

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from bayram.db.base import ENUM_LENGTH, Base, TimestampMixin, UtcDateTime
from bayram.db.models.name_video import MAX_PHOTO_BYTES
from bayram.db.models.newyear_card import OWNER_KEY_LENGTH
from bayram.namevideo.policy import OFFER_TTL

__all__ = [
    "AWAITING_INDEX",
    "AWAITING_PREDICATE",
    "OFFER_TTL",
    "PAID_KEY_INDEX",
    "NameVideoPurchaseRow",
]

AWAITING_INDEX: Final[str] = "ux_name_video_purchases_owner_awaiting"
AWAITING_PREDICATE: Final[str] = "state = 'awaiting'"
PAID_KEY_INDEX: Final[str] = "ux_name_video_purchases_paid_key"
_TEMPLATE_ID_LENGTH: Final[int] = 32
_VERSION_LENGTH: Final[int] = 16
_LANG_LENGTH: Final[int] = 8
_KEY_LENGTH: Final[int] = 128
_PROVIDER_LENGTH: Final[int] = 32
_REFERENCE_LENGTH: Final[int] = 64
_STATES: Final[str] = "('awaiting', 'expired', 'paid', 'used', 'credit')"
_MIMES: Final[str] = "('image/jpeg', 'image/png', 'image/webp')"


class NameVideoPurchaseRow(TimestampMixin, Base):
    """One paid-extra offer / receipt. See the module docstring."""

    __tablename__ = "name_video_purchases"
    __table_args__ = (
        sa.CheckConstraint("owner_key LIKE 'tg:%'", name="owner_key_is_telegram"),
        sa.CheckConstraint("channel IN ('bot', 'web', 'miniapp')", name="channel_known"),
        sa.CheckConstraint(f"state IN {_STATES}", name="state_known"),
        sa.CheckConstraint("amount_minor >= 0", name="amount_not_negative"),
        sa.CheckConstraint(
            f"photo_bytes IS NULL OR length(photo_bytes) <= {MAX_PHOTO_BYTES}",
            name="photo_bytes_bounded",
        ),
        sa.CheckConstraint(
            f"photo_mime IS NULL OR photo_mime IN {_MIMES}", name="photo_mime_known"
        ),
        sa.Index("ix_name_video_purchases_owner_key_state", "owner_key", "state"),
        sa.Index(PAID_KEY_INDEX, "paid_key", unique=True),
        sa.Index(
            AWAITING_INDEX,
            "owner_key",
            unique=True,
            postgresql_where=sa.text(AWAITING_PREDICATE),
            sqlite_where=sa.text(AWAITING_PREDICATE),
        ),
    )

    id: Mapped[UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid4)
    owner_key: Mapped[str] = mapped_column(sa.String(OWNER_KEY_LENGTH), nullable=False)
    telegram_user_id: Mapped[int | None] = mapped_column(sa.BigInteger, nullable=True, index=True)
    channel: Mapped[str] = mapped_column(sa.String(ENUM_LENGTH), nullable=False)
    template_id: Mapped[str | None] = mapped_column(sa.String(_TEMPLATE_ID_LENGTH), nullable=True)
    template_version: Mapped[str | None] = mapped_column(sa.String(_VERSION_LENGTH), nullable=True)
    lang: Mapped[str | None] = mapped_column(sa.String(_LANG_LENGTH), nullable=True)
    ui_language: Mapped[str | None] = mapped_column(sa.String(ENUM_LENGTH), nullable=True)
    #: PII: the predicted engine display. Held only while ``awaiting``/``paid``.
    recipient_name: Mapped[str | None] = mapped_column(sa.Text, nullable=True)
    has_photo: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, default=False)
    #: PII (often a child's face). Held only while ``awaiting``/``paid``.
    photo_bytes: Mapped[bytes | None] = mapped_column(sa.LargeBinary, nullable=True, deferred=True)
    photo_mime: Mapped[str | None] = mapped_column(sa.String(ENUM_LENGTH), nullable=True)
    state: Mapped[str] = mapped_column(sa.String(ENUM_LENGTH), nullable=False)
    amount_minor: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    currency: Mapped[str] = mapped_column(sa.String(3), nullable=False)
    #: When an unpaid offer lapses. A business clock, hence not ``*_expires_at``.
    valid_until: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    #: The idempotency key of the intent that paid it (unique: one settlement per payment).
    paid_key: Mapped[str | None] = mapped_column(sa.String(_KEY_LENGTH), nullable=True)
    paid_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    provider: Mapped[str | None] = mapped_column(sa.String(_PROVIDER_LENGTH), nullable=True)
    reference: Mapped[str | None] = mapped_column(sa.String(_REFERENCE_LENGTH), nullable=True)
    #: The ``name_videos`` request this payment bought. No FK: request rows are purged.
    video_id: Mapped[UUID | None] = mapped_column(sa.Uuid, nullable=True, index=True)
    claimed_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    #: Retention clock of an UNPAID row only; a paid row is a receipt and is kept.
    expires_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True, index=True)
