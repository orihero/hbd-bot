"""``newyear_cards`` — one personalised New Year card render (NEW_YEAR_CARDS_SPEC §3.1).

Revision 0047. A row is the whole life of one card: the request (owner, style, locale, the
names), the render (status, failure code), the produced media (storage keys, digests, sizes),
the Telegram delivery (``file_id``s, the last delivery error) and the purge clock.

**Personal data, on a clock.** ``recipient_name`` and ``sender_name`` are what a customer typed
for a card; ``render_hash`` is a dictionary-recoverable function of them (§2.9). Every row
carries ``expires_at``: done + ``newyear_card_retention_days``, failed + 1 day, erased = now.
The hourly retention pass (``bayram.runtime.retention_job``) deletes the files and then the
row. ``/forget`` (:class:`bayram.db.newyear_cards.NewYearCardEraser`) anonymises in place —
names and the account id NULLed, the hash zeroed, the owner rewritten to ``tg:0`` — and sets
``expires_at = now`` so the next pass removes the files, because the erasure arm runs in
processes that hold no ``Storage``.

**Portable CHECKs only** (§3.1): ``LIKE``, ``length()`` and ``IN`` lists, because the unit
suite builds this schema on SQLite. The strict formats (style id, hash hex) are validated in
code (``bayram.cards.catalogue.STYLE_ID_PATTERN``, ``bayram.cards.wire``).

**The in-flight guard is the database's.** :data:`IN_FLIGHT_INDEX` is a partial unique index
on ``owner_key`` over ``status IN ('queued','rendering')``: a second concurrent insert for the
same owner fails, and the repository turns that into ``Ok(None)`` (§2.8 step 10).
"""

from __future__ import annotations

from datetime import datetime
from typing import Final
from uuid import UUID, uuid4

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from bayram.db.base import ENUM_LENGTH, SHA256_LENGTH, Base, TimestampMixin, UtcDateTime

__all__ = [
    "IN_FLIGHT_INDEX",
    "IN_FLIGHT_PREDICATE",
    "OWNER_KEY_LENGTH",
    "NewYearCardRow",
]

#: Hand-named, and spelled identically in revision 0047.
IN_FLIGHT_INDEX: Final[str] = "ux_newyear_cards_owner_in_flight"
#: A bare predicate both engines accept in a partial index.
IN_FLIGHT_PREDICATE: Final[str] = "status IN ('queued', 'rendering')"
#: ``tg:`` plus a Telegram id, with room for a future ``vis:``/``ip:`` key (§9 Q3).
OWNER_KEY_LENGTH: Final[int] = 80
_STYLE_ID_LENGTH: Final[int] = 8

_LOCALES: Final[str] = "('uz_latn', 'uz_cyrl', 'ru', 'en')"


class NewYearCardRow(TimestampMixin, Base):
    """One card render. See the module docstring."""

    __tablename__ = "newyear_cards"
    __table_args__ = (
        sa.CheckConstraint("owner_key LIKE 'tg:%'", name="owner_key_is_telegram"),
        sa.CheckConstraint("channel IN ('bot', 'web', 'miniapp')", name="channel_known"),
        sa.CheckConstraint("length(style_id) = 3", name="style_id_length"),
        sa.CheckConstraint(f"locale IN {_LOCALES}", name="locale_known"),
        sa.CheckConstraint(f"ui_language IN {_LOCALES}", name="ui_language_known"),
        sa.CheckConstraint(
            "status IN ('queued', 'rendering', 'done', 'failed')", name="status_known"
        ),
        sa.Index("ix_newyear_cards_owner_key_render_hash", "owner_key", "render_hash"),
        sa.Index("ix_newyear_cards_owner_key_status", "owner_key", "status"),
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
    style_id: Mapped[str] = mapped_column(sa.String(_STYLE_ID_LENGTH), nullable=False)
    #: The card locale — what the card is drawn in.
    locale: Mapped[str] = mapped_column(sa.String(ENUM_LENGTH), nullable=False)
    #: The customer's UI language — captions and failure copy.
    ui_language: Mapped[str] = mapped_column(sa.String(ENUM_LENGTH), nullable=False)
    #: PII. NULLed on erasure.
    recipient_name: Mapped[str | None] = mapped_column(sa.Text, nullable=True)
    #: PII. NULLed on erasure.
    sender_name: Mapped[str | None] = mapped_column(sa.Text, nullable=True)
    #: The per-owner cache key (§2.9); zeroed on erasure.
    render_hash: Mapped[str] = mapped_column(sa.String(SHA256_LENGTH), nullable=False)
    renderer_version: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    status: Mapped[str] = mapped_column(sa.String(ENUM_LENGTH), nullable=False)
    failure_code: Mapped[str | None] = mapped_column(sa.String(ENUM_LENGTH), nullable=True)
    #: The UTC day the budget claim was made; NULL means nothing to refund.
    budget_day_index: Mapped[int | None] = mapped_column(sa.Integer, nullable=True)
    mp4_key: Mapped[str | None] = mapped_column(sa.Text, nullable=True)
    jpg_key: Mapped[str | None] = mapped_column(sa.Text, nullable=True)
    gif_key: Mapped[str | None] = mapped_column(sa.Text, nullable=True)
    mp4_sha256: Mapped[str | None] = mapped_column(sa.String(SHA256_LENGTH), nullable=True)
    jpg_sha256: Mapped[str | None] = mapped_column(sa.String(SHA256_LENGTH), nullable=True)
    gif_sha256: Mapped[str | None] = mapped_column(sa.String(SHA256_LENGTH), nullable=True)
    mp4_bytes: Mapped[int | None] = mapped_column(sa.Integer, nullable=True)
    jpg_bytes: Mapped[int | None] = mapped_column(sa.Integer, nullable=True)
    gif_bytes: Mapped[int | None] = mapped_column(sa.Integer, nullable=True)
    tg_animation_file_id: Mapped[str | None] = mapped_column(sa.Text, nullable=True)
    tg_photo_file_id: Mapped[str | None] = mapped_column(sa.Text, nullable=True)
    #: The resend throttle (§2.8 step 7).
    delivery_requested_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    delivered_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    #: The last delivery failure; never changes ``status``.
    delivery_error: Mapped[str | None] = mapped_column(sa.String(ENUM_LENGTH), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    #: The purge clock: done + retention, failed + 1 day, erased = now.
    expires_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True, index=True)
