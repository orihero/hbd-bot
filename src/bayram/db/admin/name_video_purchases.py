"""Name-video sales (``name_video_purchases``) as the admin console reads them.

A paid extra New Year name video (NEW_YEAR_NAME_VIDEO_SPEC §10) is sold on the same rails as a
song but settles into its own table instead of ``topup_purchases``/``plan_purchases``: the
``payment_intents`` row carries product ``namevideo`` and ``db.intent_settlement`` marks the
offer row paid under the intent's own idempotency key (``paid_key``). This module is that
table's third leg of the revenue union, next to :mod:`bayram.db.admin.topup_purchases` and
:mod:`bayram.db.admin.plan_purchases`, under the same rules: one module reads one TABLE, money is
never summed across ``(currency, provider)``, and the ROUTER joins sources.

**What counts as a sale.** A row whose ``paid_key`` is set — states ``paid``, ``used`` and
``credit``. ``credit`` is still revenue: it is money taken for a video that could not be made
(or a payment that matched no open offer), held for the payer's next video. ``awaiting`` and
``expired`` rows are offers nobody paid for and are never counted. The window is on ``paid_at``
(when the money landed), not ``created_at`` (when the offer was made).

``/forget`` keeps a paid row as an anonymous receipt (``erase_purchases``), so erasure never
removes revenue from a past period.
"""

from __future__ import annotations

from typing import Any, Final

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import Select

from bayram.db.admin.sql import (
    SeriesGrain,
    TimeWindow,
    apply_window,
    bucket_expression,
    bucket_started_at,
)
from bayram.db.admin.views import PaymentReceipt, RevenueBucket, RevenueSource, RevenueTotal
from bayram.db.enums import IntentProduct
from bayram.db.models.name_video_purchase import NameVideoPurchaseRow

__all__ = [
    "NAMEVIDEO_RECEIPT_SOURCE",
    "namevideo_bookings_per_bucket",
    "namevideo_revenue_totals",
    "receipt_for_key",
]

#: What :attr:`~bayram.db.admin.views.PaymentReceipt.source` says when the sale landed here —
#: the table name, as for the other two books.
NAMEVIDEO_RECEIPT_SOURCE: Final[str] = "name_video_purchases"

#: The product string on the wire: the intent's own product, so the console's filter, the
#: revenue rows and the dossier all say the same word.
_PRODUCT: Final[str] = IntentProduct.NAMEVIDEO.value


def _is_sold() -> sa.ColumnElement[bool]:
    """Paid, used or credit: money was taken. ``paid_key`` is set exactly then."""
    return NameVideoPurchaseRow.paid_key.is_not(None)


async def namevideo_bookings_per_bucket(
    session: AsyncSession,
    *,
    window: TimeWindow | None = None,
    grain: SeriesGrain = SeriesGrain.DAY,
) -> tuple[RevenueBucket, ...]:
    """Name videos sold per bucket of ``paid_at``, keyed by ``(currency, provider)``. Oldest first.

    A bucket with no sale is ABSENT, not zero, as for the other two books.
    """
    bucket = bucket_expression(grain, NameVideoPurchaseRow.paid_at)
    grouping = (NameVideoPurchaseRow.currency, NameVideoPurchaseRow.provider)
    statement: Select[Any] = sa.select(
        bucket.label("bucket"),
        *grouping,
        sa.func.count().label("sales"),
        sa.func.sum(NameVideoPurchaseRow.amount_minor).label("amount_minor"),
    ).where(_is_sold())
    statement = apply_window(statement, NameVideoPurchaseRow.paid_at, window)
    rows = (
        await session.execute(statement.group_by(bucket, *grouping).order_by(bucket, *grouping))
    ).all()
    return tuple(
        RevenueBucket(
            bucket=str(row.bucket),
            started_at=bucket_started_at(grain, str(row.bucket)),
            source=RevenueSource.NAMEVIDEO,
            product=_PRODUCT,
            currency=str(row.currency),
            provider=str(row.provider),
            sales=int(row.sales),
            amount_minor=int(row.amount_minor),
        )
        for row in rows
    )


async def namevideo_revenue_totals(
    session: AsyncSession, *, window: TimeWindow | None = None
) -> tuple[RevenueTotal, ...]:
    """The window's name-video sales, one row per ``(currency, provider)``."""
    grouping = (NameVideoPurchaseRow.currency, NameVideoPurchaseRow.provider)
    amount = sa.func.sum(NameVideoPurchaseRow.amount_minor).label("amount_minor")
    statement: Select[Any] = sa.select(*grouping, sa.func.count().label("sales"), amount).where(
        _is_sold()
    )
    statement = apply_window(statement, NameVideoPurchaseRow.paid_at, window)
    rows = (
        await session.execute(statement.group_by(*grouping).order_by(amount.desc(), *grouping))
    ).all()
    return tuple(
        RevenueTotal(
            source=RevenueSource.NAMEVIDEO,
            product=_PRODUCT,
            currency=str(row.currency),
            provider=str(row.provider),
            sales=int(row.sales),
            amount_minor=int(row.amount_minor),
        )
        for row in rows
    )


async def receipt_for_key(session: AsyncSession, *, idempotency_key: str) -> PaymentReceipt | None:
    """The name-video sale written under one payment's key, or ``None`` if none was.

    The dossier's receipt panel for ``product = 'namevideo'``. ``None`` on a paid intent means
    the buyer was erased before settlement (``write_intent_sale`` writes nothing then), as for
    a song. A name video grants no song credit and is not a plan, so every song- and plan-only
    field is ``None``. INDEX: the unique ``ux_name_video_purchases_paid_key``.
    """
    row = (
        await session.execute(
            sa.select(
                NameVideoPurchaseRow.amount_minor,
                NameVideoPurchaseRow.currency,
                NameVideoPurchaseRow.provider,
                NameVideoPurchaseRow.reference,
                NameVideoPurchaseRow.paid_at,
                NameVideoPurchaseRow.created_at,
            ).where(NameVideoPurchaseRow.paid_key == idempotency_key)
        )
    ).one_or_none()
    if row is None:
        return None
    return PaymentReceipt(
        source=NAMEVIDEO_RECEIPT_SOURCE,
        amount_minor=int(row.amount_minor),
        currency=str(row.currency),
        provider="" if row.provider is None else str(row.provider),
        reference=None if row.reference is None else str(row.reference),
        credits_granted=None,
        songs_included=None,
        songs_used=None,
        plan_ends_at=None,
        # The receipt is when the money landed; the row itself was the offer, made earlier.
        created_at=row.created_at if row.paid_at is None else row.paid_at,
    )
