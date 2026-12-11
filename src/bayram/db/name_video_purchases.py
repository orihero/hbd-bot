"""Reads and writes against ``name_video_purchases`` — paid extra name videos
(NEW_YEAR_NAME_VIDEO_SPEC §10.2, §10.5, §10.7).

* :class:`SqlNameVideoPurchases` — :class:`bayram.namevideo.ports.NameVideoPurchaseStore`. Every
  state change is a conditional UPDATE whose rowcount says whether THIS call made it, so a
  retried job, a double tap or two racing requests move a row once.
* :func:`settle_purchase` — what a paid ``namevideo`` intent writes, INSIDE the rail's own
  settlement transaction (``bayram.db.intent_settlement.write_intent_sale``): the purchase row
  becomes paid, or — when it lapsed, was already paid by another rail, or names nobody — a new
  ``credit`` row records the payment, so money is never claimed without an entitlement.
  Idempotent on ``paid_key``.
* :func:`sweep_purchases` — the retention leg (§10.7).
* :func:`erase_purchases` — the ``/forget`` statements, run inside ``NameVideoEraser``'s
  transaction.

Every public method of the store owns one transaction and goes through
:func:`bayram.db.guard.run_guarded`, so none raises. **No log line here carries a name or photo
bytes**: a statement that binds either re-raises a sanitised :class:`StorageError` naming only
the failure's TYPE.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Any, Final, cast
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.exc import DBAPIError, IntegrityError, OperationalError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bayram.contracts import Err, Language, Result, ok
from bayram.db.credit_sql import rowcount_of
from bayram.db.guard import run_guarded
from bayram.db.models.name_video_purchase import (
    AWAITING_INDEX,
    OFFER_TTL,
    NameVideoPurchaseRow,
)
from bayram.errors import StorageError
from bayram.logging import get_logger
from bayram.namevideo.ports import NewPurchase, PurchaseRow, PurchaseState, VideoChannel
from bayram.namevideo.wire import ERASED_OWNER_KEY, owner_key_for_telegram, parse_purchase_key

__all__ = [
    "CLAIM_STALE_AFTER",
    "PURCHASE_PHOTO_SAFETY_AGE",
    "PurchaseSettlement",
    "PurchaseSweep",
    "SqlNameVideoPurchases",
    "erase_purchases",
    "lapsed_offers_predicate",
    "purchase_row_from",
    "settle_purchase",
    "sweep_purchases",
]

_LOG = get_logger(__name__)

#: A ``used`` purchase with no video after this long was claimed by a process that died before
#: it attached one; retention puts it back to ``paid`` so the next sweep run starts it (§10.5).
CLAIM_STALE_AFTER: Final[timedelta] = timedelta(minutes=15)
#: The photo safety net: no purchase row holds a photo longer than this (§10.7).
PURCHASE_PHOTO_SAFETY_AGE: Final[timedelta] = OFFER_TTL + timedelta(hours=1)
_UNPAID: Final[tuple[str, ...]] = ("awaiting", "expired")
_HOLDS_REQUEST: Final[tuple[str, ...]] = ("awaiting", "paid")


def purchase_row_from(row: NameVideoPurchaseRow) -> PurchaseRow:
    """The ORM row as :class:`bayram.namevideo.ports.PurchaseRow` (never the photo bytes)."""
    return PurchaseRow(
        id=row.id,
        owner_key=row.owner_key,
        telegram_user_id=row.telegram_user_id,
        channel=cast("VideoChannel", row.channel),
        template_id=row.template_id,
        template_version=row.template_version,
        lang=row.lang,
        ui_language=None if row.ui_language is None else Language(row.ui_language),
        recipient_name=row.recipient_name,
        has_photo=row.has_photo,
        state=cast("PurchaseState", row.state),
        amount_minor=row.amount_minor,
        currency=row.currency,
        valid_until=row.valid_until,
        paid_key=row.paid_key,
        paid_at=row.paid_at,
        video_id=row.video_id,
        created_at=row.created_at,
    )


def _sanitised(operation: str, exc: SQLAlchemyError) -> StorageError:
    """A :class:`StorageError` naming the failure's TYPE and nothing it was carrying."""
    original = exc.orig if isinstance(exc, DBAPIError) and exc.orig is not None else exc
    return StorageError(
        f"{operation} failed against the database",
        is_retryable=isinstance(exc, OperationalError),
        context={
            "operation": operation,
            "detail": type(exc).__name__,
            "driver_error": type(original).__name__,
        },
    )


def _is_awaiting_conflict(exc: IntegrityError) -> bool:
    detail = str(exc.orig)
    if AWAITING_INDEX in detail:
        return True
    return "UNIQUE constraint failed" in detail and "name_video_purchases.owner_key" in detail


def _unit(result: Result[bool]) -> Result[None]:
    return result if isinstance(result, Err) else ok(None)


_PURGED: Final[dict[str, Any]] = {"recipient_name": None, "photo_bytes": None, "photo_mime": None}


# ---------------------------------------------------------------------------
# Settlement (inside the rail's transaction)
# ---------------------------------------------------------------------------
class PurchaseSettlement(StrEnum):
    """What :func:`settle_purchase` did with one paid intent."""

    #: The offer became ``paid``: its request will be started (§10.4).
    PAID = "paid"
    #: The payment became a ``credit``: the offer had lapsed, or had already been paid on
    #: another rail, or no offer matched. The account's next request spends it.
    CREDITED = "credited"
    #: This key was settled before: nothing written.
    REPLAY = "replay"


async def settle_purchase(
    session: AsyncSession,
    *,
    paid_key: str,
    telegram_user_id: int,
    amount_minor: int,
    currency: str,
    provider: str,
    reference: str,
    channel: str,
    now: datetime,
) -> PurchaseSettlement:
    """Record one paid ``namevideo`` intent. Runs in the caller's transaction; commits nothing.

    Idempotent on ``paid_key`` (the intent's own idempotency key, unique here), so a replay or
    Payme's late Perform after a force-settle writes nothing. Never refuses money: every path
    that cannot mark the offer paid writes a ``credit`` row for the payer instead.
    """
    already = await session.scalar(
        sa.select(NameVideoPurchaseRow.id).where(NameVideoPurchaseRow.paid_key == paid_key)
    )
    if already is not None:
        return PurchaseSettlement.REPLAY
    owner_key = owner_key_for_telegram(telegram_user_id)
    paid = {
        "paid_key": paid_key,
        "paid_at": now,
        "provider": provider[:32],
        "reference": reference[:64],
        "expires_at": None,
        "updated_at": now,
    }
    purchase_id = parse_purchase_key(paid_key)
    if purchase_id is not None:
        result = await session.execute(
            sa.update(NameVideoPurchaseRow)
            .where(
                NameVideoPurchaseRow.id == purchase_id,
                NameVideoPurchaseRow.owner_key == owner_key,
                NameVideoPurchaseRow.state.in_(_UNPAID),
                NameVideoPurchaseRow.paid_key.is_(None),
            )
            .values(
                state=sa.case(
                    (
                        sa.and_(
                            NameVideoPurchaseRow.state == "awaiting",
                            NameVideoPurchaseRow.recipient_name.is_not(None),
                        ),
                        "paid",
                    ),
                    else_="credit",
                ),
                **paid,
            )
            .execution_options(synchronize_session=False)
        )
        if rowcount_of(result) == 1:
            state = await session.scalar(
                sa.select(NameVideoPurchaseRow.state).where(NameVideoPurchaseRow.id == purchase_id)
            )
            if state == "paid":
                return PurchaseSettlement.PAID
            await session.execute(
                sa.update(NameVideoPurchaseRow)
                .where(NameVideoPurchaseRow.id == purchase_id)
                .values(**_PURGED)
                .execution_options(synchronize_session=False)
            )
            return PurchaseSettlement.CREDITED
    _LOG.warning(
        "a name-video payment matched no open offer; it is kept as a credit",
        extra={"event": "namevideo.purchase.credited_unmatched", "provider": provider},
    )
    session.add(
        NameVideoPurchaseRow(
            owner_key=owner_key,
            telegram_user_id=telegram_user_id,
            channel=channel if channel in ("bot", "web", "miniapp") else "bot",
            has_photo=False,
            state="credit",
            amount_minor=amount_minor,
            currency=currency,
            valid_until=now,
            **paid,
        )
    )
    await session.flush()
    return PurchaseSettlement.CREDITED


# ---------------------------------------------------------------------------
# The store
# ---------------------------------------------------------------------------
class SqlNameVideoPurchases:
    """:class:`bayram.namevideo.ports.NameVideoPurchaseStore`. Never raises."""

    __slots__ = ("_sessions",)

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = session_factory

    async def open_offer(self, purchase: NewPurchase, now: datetime) -> Result[UUID]:
        async def _attempt() -> UUID:
            async with self._sessions.begin() as session:
                # One open offer per account: the previous one lapses NOW and loses its name and
                # photo. A payment that still lands on it becomes a credit (§10.2).
                await session.execute(
                    sa.update(NameVideoPurchaseRow)
                    .where(
                        NameVideoPurchaseRow.owner_key == purchase.owner_key,
                        NameVideoPurchaseRow.state == "awaiting",
                    )
                    .values(state="expired", updated_at=now, **_PURGED)
                    .execution_options(synchronize_session=False)
                )
                row = NameVideoPurchaseRow(
                    owner_key=purchase.owner_key,
                    telegram_user_id=purchase.telegram_user_id,
                    channel=purchase.channel,
                    template_id=purchase.template_id,
                    template_version=purchase.template_version,
                    lang=purchase.lang,
                    ui_language=str(purchase.ui_language),
                    recipient_name=purchase.recipient_name,
                    has_photo=purchase.photo is not None,
                    photo_bytes=purchase.photo,
                    photo_mime=purchase.photo_mime if purchase.photo is not None else None,
                    state="awaiting",
                    amount_minor=purchase.amount_minor,
                    currency=purchase.currency,
                    valid_until=purchase.valid_until,
                    expires_at=purchase.valid_until,
                    created_at=now,
                    updated_at=now,
                )
                session.add(row)
                await session.flush()
                return row.id

        async def _run() -> UUID:
            for attempt in range(2):
                try:
                    return await _attempt()
                except SQLAlchemyError as exc:
                    # Two offers racing for one account: the loser expires the winner and retries
                    # once. The bound parameters carry the name and the photo: never re-raised.
                    if (
                        attempt == 0
                        and isinstance(exc, IntegrityError)
                        and _is_awaiting_conflict(exc)
                    ):
                        continue
                    raise _sanitised("name_video_purchases.open_offer", exc) from None
            raise StorageError("name_video_purchases.open_offer lost twice")

        return await run_guarded("name_video_purchases.open_offer", _run)

    async def get(self, purchase_id: UUID) -> Result[PurchaseRow | None]:
        async def _run() -> PurchaseRow | None:
            async with self._sessions() as session:
                row = await session.get(NameVideoPurchaseRow, purchase_id)
                return None if row is None else purchase_row_from(row)

        return await run_guarded("name_video_purchases.get", _run, purchase_id=str(purchase_id))

    async def get_owned(self, purchase_id: UUID, owner_key: str) -> Result[PurchaseRow | None]:
        async def _run() -> PurchaseRow | None:
            async with self._sessions() as session:
                row = await session.scalar(
                    sa.select(NameVideoPurchaseRow).where(
                        NameVideoPurchaseRow.id == purchase_id,
                        NameVideoPurchaseRow.owner_key == owner_key,
                    )
                )
                return None if row is None else purchase_row_from(row)

        return await run_guarded(
            "name_video_purchases.get_owned", _run, purchase_id=str(purchase_id)
        )

    async def get_photo(self, purchase_id: UUID) -> Result[tuple[bytes, str] | None]:
        async def _run() -> tuple[bytes, str] | None:
            async with self._sessions() as session:
                found = (
                    await session.execute(
                        sa.select(
                            NameVideoPurchaseRow.photo_bytes, NameVideoPurchaseRow.photo_mime
                        ).where(
                            NameVideoPurchaseRow.id == purchase_id,
                            NameVideoPurchaseRow.photo_bytes.is_not(None),
                        )
                    )
                ).first()
            if found is None or found.photo_bytes is None or found.photo_mime is None:
                return None
            return bytes(found.photo_bytes), str(found.photo_mime)

        return await run_guarded(
            "name_video_purchases.get_photo", _run, purchase_id=str(purchase_id)
        )

    async def by_paid_key(self, paid_key: str) -> Result[PurchaseRow | None]:
        async def _run() -> PurchaseRow | None:
            async with self._sessions() as session:
                row = await session.scalar(
                    sa.select(NameVideoPurchaseRow).where(NameVideoPurchaseRow.paid_key == paid_key)
                )
                return None if row is None else purchase_row_from(row)

        return await run_guarded("name_video_purchases.by_paid_key", _run)

    async def settle_inline(
        self,
        purchase_id: UUID,
        *,
        paid_key: str,
        provider: str,
        reference: str,
        amount_minor: int,
        now: datetime,
    ) -> Result[bool]:
        async def _run() -> bool:
            async with self._sessions.begin() as session:
                row = await session.get(NameVideoPurchaseRow, purchase_id)
                if row is None or row.telegram_user_id is None:
                    return False
                outcome = await settle_purchase(
                    session,
                    paid_key=paid_key,
                    telegram_user_id=row.telegram_user_id,
                    amount_minor=amount_minor,
                    currency=row.currency,
                    provider=provider,
                    reference=reference,
                    channel=row.channel,
                    now=now,
                )
                return outcome is not PurchaseSettlement.REPLAY

        return await run_guarded(
            "name_video_purchases.settle_inline", _run, purchase_id=str(purchase_id)
        )

    async def claim_paid(self, purchase_id: UUID, now: datetime) -> Result[bool]:
        return await self._move(
            "claim_paid",
            purchase_id,
            NameVideoPurchaseRow.state == "paid",
            {"state": "used", "claimed_at": now, "video_id": None},
            now,
        )

    async def release_paid(self, purchase_id: UUID, now: datetime) -> Result[None]:
        moved = await self._move(
            "release_paid",
            purchase_id,
            sa.and_(NameVideoPurchaseRow.state == "used", NameVideoPurchaseRow.video_id.is_(None)),
            {"state": "paid", "claimed_at": None},
            now,
        )
        return _unit(moved)

    async def attach(self, purchase_id: UUID, video_id: UUID, now: datetime) -> Result[None]:
        moved = await self._move(
            "attach",
            purchase_id,
            NameVideoPurchaseRow.state == "used",
            {"video_id": video_id, **_PURGED},
            now,
        )
        return _unit(moved)

    async def to_credit(self, purchase_id: UUID, now: datetime) -> Result[None]:
        moved = await self._move(
            "to_credit",
            purchase_id,
            sa.or_(
                NameVideoPurchaseRow.state == "paid",
                sa.and_(
                    NameVideoPurchaseRow.state == "used", NameVideoPurchaseRow.video_id.is_(None)
                ),
            ),
            {"state": "credit", "claimed_at": None, **_PURGED},
            now,
        )
        return _unit(moved)

    async def claim_credit(self, owner_key: str, now: datetime) -> Result[UUID | None]:
        async def _run() -> UUID | None:
            async with self._sessions.begin() as session:
                candidates = (
                    await session.scalars(
                        sa.select(NameVideoPurchaseRow.id)
                        .where(
                            NameVideoPurchaseRow.owner_key == owner_key,
                            NameVideoPurchaseRow.state == "credit",
                        )
                        .order_by(NameVideoPurchaseRow.paid_at, NameVideoPurchaseRow.id)
                        .limit(3)
                    )
                ).all()
                for candidate in candidates:
                    # The conditional UPDATE is the lock: of two racing claims on one credit,
                    # exactly one sees rowcount 1.
                    result = await session.execute(
                        sa.update(NameVideoPurchaseRow)
                        .where(
                            NameVideoPurchaseRow.id == candidate,
                            NameVideoPurchaseRow.state == "credit",
                        )
                        .values(state="used", claimed_at=now, video_id=None, updated_at=now)
                        .execution_options(synchronize_session=False)
                    )
                    if rowcount_of(result) == 1:
                        return UUID(str(candidate))
                return None

        return await run_guarded("name_video_purchases.claim_credit", _run)

    async def restore_credit(self, video_id: UUID, now: datetime) -> Result[bool]:
        async def _run() -> bool:
            async with self._sessions.begin() as session:
                result = await session.execute(
                    sa.update(NameVideoPurchaseRow)
                    .where(
                        NameVideoPurchaseRow.video_id == video_id,
                        NameVideoPurchaseRow.state == "used",
                    )
                    .values(state="credit", claimed_at=None, video_id=None, updated_at=now)
                    .execution_options(synchronize_session=False)
                )
                return rowcount_of(result) > 0

        return await run_guarded(
            "name_video_purchases.restore_credit", _run, video_id=str(video_id)
        )

    async def credits(self, owner_key: str) -> Result[int]:
        async def _run() -> int:
            async with self._sessions() as session:
                count = await session.scalar(
                    sa.select(sa.func.count())
                    .select_from(NameVideoPurchaseRow)
                    .where(
                        NameVideoPurchaseRow.owner_key == owner_key,
                        NameVideoPurchaseRow.state == "credit",
                    )
                )
                return int(count or 0)

        return await run_guarded("name_video_purchases.credits", _run)

    async def _move(
        self,
        operation: str,
        purchase_id: UUID,
        condition: sa.ColumnElement[bool],
        values: dict[str, Any],
        now: datetime,
    ) -> Result[bool]:
        async def _run() -> bool:
            async with self._sessions.begin() as session:
                result = await session.execute(
                    sa.update(NameVideoPurchaseRow)
                    .where(NameVideoPurchaseRow.id == purchase_id, condition)
                    .values(**values, updated_at=now)
                    .execution_options(synchronize_session=False)
                )
                return rowcount_of(result) == 1

        return await run_guarded(
            f"name_video_purchases.{operation}", _run, purchase_id=str(purchase_id)
        )


# ---------------------------------------------------------------------------
# Retention (§10.7) and /forget
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class PurchaseSweep:
    """Counts only — never an id, never a name."""

    lapsed: int = 0
    photos_cleared: int = 0
    reclaimed: int = 0
    deleted: int = 0


def lapsed_offers_predicate(now: datetime) -> sa.ColumnElement[bool]:
    """The offers the sweep lapses: unpaid and past their clock. ``expires_at`` is the offer's
    retention clock (= ``valid_until`` while awaiting, cleared once paid)."""
    return sa.and_(
        NameVideoPurchaseRow.state == "awaiting",
        NameVideoPurchaseRow.expires_at < now,
    )


async def sweep_purchases(
    session_factory: async_sessionmaker[AsyncSession], *, now: datetime, retention_days: int
) -> Result[PurchaseSweep]:
    """The purchases' retention leg. Never raises.

    1. ``awaiting`` past ``valid_until`` → ``expired``, name and photo purged;
    2. the photo safety net: any photo on a row that does not hold a request, or older than
       :data:`PURCHASE_PHOTO_SAFETY_AGE` (the caller logs a non-zero count at ERROR);
    3. ``used`` with no video, claimed more than :data:`CLAIM_STALE_AFTER` ago → ``paid``;
    4. unpaid rows older than ``retention_days`` deleted (a paid row is a receipt and stays).
    """

    async def _run() -> PurchaseSweep:
        async with session_factory.begin() as session:
            lapsed = await session.execute(
                sa.update(NameVideoPurchaseRow)
                .where(lapsed_offers_predicate(now))
                .values(state="expired", updated_at=now, **_PURGED)
                .execution_options(synchronize_session=False)
            )
            photos = await session.execute(
                sa.update(NameVideoPurchaseRow)
                .where(
                    NameVideoPurchaseRow.photo_bytes.is_not(None),
                    sa.or_(
                        NameVideoPurchaseRow.state.not_in(_HOLDS_REQUEST),
                        NameVideoPurchaseRow.created_at < now - PURCHASE_PHOTO_SAFETY_AGE,
                    ),
                )
                .values(photo_bytes=None, updated_at=now)
                .execution_options(synchronize_session=False)
            )
            reclaimed = await session.execute(
                sa.update(NameVideoPurchaseRow)
                .where(
                    NameVideoPurchaseRow.state == "used",
                    NameVideoPurchaseRow.video_id.is_(None),
                    NameVideoPurchaseRow.claimed_at < now - CLAIM_STALE_AFTER,
                )
                .values(state="paid", claimed_at=None, updated_at=now)
                .execution_options(synchronize_session=False)
            )
            deleted = await session.execute(
                sa.delete(NameVideoPurchaseRow)
                .where(
                    NameVideoPurchaseRow.state.in_(_UNPAID),
                    NameVideoPurchaseRow.created_at < now - timedelta(days=retention_days),
                )
                .execution_options(synchronize_session=False)
            )
            return PurchaseSweep(
                lapsed=rowcount_of(lapsed),
                photos_cleared=rowcount_of(photos),
                reclaimed=rowcount_of(reclaimed),
                deleted=rowcount_of(deleted),
            )

    return await run_guarded("name_video_purchases.sweep", _run)


async def erase_purchases(session: AsyncSession, *, telegram_user_id: int, now: datetime) -> None:
    """``/forget`` for the purchases, in the eraser's transaction: name, photo and account id
    gone, owner ``tg:0``, an open offer lapsed. Paid rows stay as anonymous receipts."""
    await session.execute(
        sa.update(NameVideoPurchaseRow)
        .where(NameVideoPurchaseRow.telegram_user_id == telegram_user_id)
        .values(
            telegram_user_id=None,
            owner_key=ERASED_OWNER_KEY,
            state=sa.case(
                (NameVideoPurchaseRow.state == "awaiting", "expired"),
                else_=NameVideoPurchaseRow.state,
            ),
            updated_at=now,
            **_PURGED,
        )
        .execution_options(synchronize_session=False)
    )
