"""``orders`` — the durable record of one celebration kit request.

Carries **no** recipient data. SoW DAT-3 requires the tax record and the personal-data
record to be separable at the schema level: the brief is purged on its own clock while
the order row survives, so a recipient's facts can never be a column here.
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Final
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column, relationship

from bayram.contracts import OrderState, SaleChannel
from bayram.db.base import Base, TimestampMixin, UtcDateTime, enum_type

if TYPE_CHECKING:
    from bayram.db.models.asset import AssetRow
    from bayram.db.models.brief import BriefRow

__all__ = ["OrderRow", "CORRELATION_ID_LENGTH", "FAILED_REASON_LENGTH"]

CORRELATION_ID_LENGTH: Final[int] = 128
FAILED_REASON_LENGTH: Final[int] = 256


class OrderRow(TimestampMixin, Base):
    """One order. Relationships are ``lazy="raise"`` on purpose.

    An implicit lazy load inside async SQLAlchemy surfaces as a confusing greenlet error
    at a random await point. Forcing every read to name its ``selectinload`` turns that
    class of bug into an immediate, local failure at development time.
    """

    __tablename__ = "orders"
    __table_args__ = (
        # The admin read layer's two list shapes (§5.11, migration 0009). Declared here and
        # not only in the migration so ``Base.metadata.create_all`` builds the same schema
        # the migration chain does — otherwise the unit suite exercises query plans that
        # production will not have, which is exactly how three unused indexes shipped.
        #
        # ``id`` is the third column because the keyset order is ``(created_at DESC, id
        # DESC)``: without it the trailing term is sorted at runtime on every page
        # (Postgres shows ``Incremental Sort … Presorted Key: created_at``), and the buffer
        # grows with the size of tie groups — which a bulk import is made of.
        sa.Index("ix_orders_state_created_at", "state", "created_at", "id"),
        sa.Index("ix_orders_telegram_user_id_created_at", "telegram_user_id", "created_at", "id"),
    )

    id: Mapped[UUID] = mapped_column(sa.Uuid, primary_key=True)
    user_id: Mapped[UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    #: Denormalised from ``users`` so the history listing is a single-table scan.
    telegram_user_id: Mapped[int] = mapped_column(sa.BigInteger, nullable=False, index=True)
    state: Mapped[OrderState] = mapped_column(enum_type(OrderState), nullable=False, index=True)
    correlation_id: Mapped[str] = mapped_column(
        sa.String(CORRELATION_ID_LENGTH), nullable=False, index=True
    )
    #: Latched true the first time the order reaches ``AUTHORIZED`` — that state IS the
    #: payment-authorised moment, whichever ``PaymentProvider`` produced it. It never
    #: returns to false, because retention is measured from what the customer paid for,
    #: not from where the order happens to sit now. This is the ONLY input that decides
    #: whether an asset gets the 12-month paid clock or the 30-day free one (FIL-7).
    is_paid: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, default=False)
    #: When the kit reached the customer. Written in exactly ONE place —
    #: ``repository.set_state``, only under ``state is OrderState.DELIVERED`` — and never
    #: cleared, so this column IS the delivery event: a ``state = 'delivered'`` predicate
    #: beside a ``delivered_at`` range predicate cannot exclude a row the range already
    #: included, and costs a heap fetch. It records the LAST delivery instant, so an
    #: idempotent re-delivery moves the order between throughput buckets.
    #:
    #: Indexed as of revision 0021, which overturns migration 0009's recorded refusal by
    #: name: that refusal was correct for the only query that then existed (a ``NOT NULL``
    #: test inside a ``created_at`` window, already served by ``ix_orders_created_at``) and
    #: is void now that the throughput series, the delivered-song count, the delivered-cohort
    #: latency percentiles and the cost-per-song join all put a half-open RANGE predicate on
    #: this column — which is what a b-tree serves and a ``NOT NULL`` test is not. NULL
    #: remains a state ("not delivered"), never a duration of zero.
    delivered_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True, index=True)
    failed_reason: Mapped[str | None] = mapped_column(
        sa.String(FAILED_REASON_LENGTH), nullable=True
    )
    #: The surface the order was placed on (revision 0041, WEB_AND_MINI_APP_BUILD_PLAN §4.4).
    #: NOT NULL with a server default of ``bot``: every order before the column was the bot's.
    channel: Mapped[SaleChannel] = mapped_column(
        enum_type(SaleChannel),
        nullable=False,
        default=SaleChannel.BOT,
        server_default=SaleChannel.BOT.value,
    )
    #: The marketing touch this order is credited to, when one is known. ``ON DELETE SET
    #: NULL``: an attribution row may be pruned without taking the order's history with it.
    attribution_id: Mapped[UUID | None] = mapped_column(
        sa.Uuid,
        sa.ForeignKey("channel_attributions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    brief: Mapped[BriefRow | None] = relationship(
        back_populates="order",
        cascade="all, delete-orphan",
        uselist=False,
        lazy="raise",
    )
    assets: Mapped[list[AssetRow]] = relationship(
        back_populates="order",
        cascade="all, delete-orphan",
        lazy="raise",
        order_by="(AssetRow.kind, AssetRow.variant_index)",
    )
