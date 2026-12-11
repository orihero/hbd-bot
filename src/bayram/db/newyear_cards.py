"""Reads and writes against ``newyear_cards`` and ``newyear_card_budgets`` (NEW_YEAR_CARDS_SPEC
§3.1, §3.2).

Three classes, each the persistence side of one ``bayram.cards.ports`` contract:

* :class:`SqlNewYearCardRepo` — :class:`bayram.cards.ports.NewYearCardRepo`. The state
  transitions are **conditional updates**, never read-then-write: ``mark_rendering`` only moves
  a ``queued`` row that still has its name, ``mark_done`` only a ``rendering`` one,
  ``mark_failed`` only an in-flight one (its ``bool`` gates the refund), and ``claim_resend``
  only stamps a row whose last request is older than the throttle. A rowcount of 0 is the
  answer ("someone else got there", "erased meanwhile"), so no lock is needed.
* :class:`SqlCardBudget` — :class:`bayram.cards.ports.CardBudgetStore`. Charge-first, in one
  ``INSERT … ON CONFLICT DO UPDATE`` with a ``CASE`` over the stored day, exactly as
  :func:`bayram.db.lyric_budget.claim_write` (read that module's docstring for why).
* :class:`NewYearCardEraser` — the ``/forget`` arm (``bayram.db.web_erasure``). Anonymises in
  one statement; the files are left to the next retention pass because this arm runs in
  processes that hold no ``Storage``.

Every public method owns one transaction and goes through :func:`bayram.db.guard.run_guarded`,
so none of them raises. **No log line here carries a name**: the guard logs the operation and
the context passed to it, and only ids are passed.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any, Final, cast
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.exc import DBAPIError, IntegrityError, OperationalError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bayram.cards.ports import (
    BudgetVerdict,
    CardChannel,
    CardRow,
    CardStatus,
    DeliveredIds,
    NewCard,
    StoredCardMedia,
)
from bayram.cards.wire import ERASED_OWNER_KEY, ERASED_RENDER_HASH
from bayram.contracts import Language, Result
from bayram.db.base import utc_now
from bayram.db.credit_sql import rowcount_of, upsert_statement
from bayram.db.guard import run_guarded
from bayram.db.models.newyear_card import IN_FLIGHT_INDEX, NewYearCardRow
from bayram.db.models.newyear_card_budget import NewYearCardBudgetRow
from bayram.errors import StorageError
from bayram.lyric_budget import day_index_for, day_resets_at

__all__ = [
    "FAILED_CARD_GRACE",
    "NEWYEAR_CARDS_ARM",
    "NewYearCardEraser",
    "SqlCardBudget",
    "SqlNewYearCardRepo",
    "card_row_from",
    "delete_stale_budgets",
    "expired_cards_predicate",
]

#: The arm's name in erasure logs; appended after ``share_links`` (§3.2).
NEWYEAR_CARDS_ARM: Final[str] = "newyear_cards"
#: A failed card keeps its names for one day, then the purge removes it (§2.8 step 8).
FAILED_CARD_GRACE: Final[timedelta] = timedelta(days=1)
#: The ``expires_at IS NULL`` safety net: such a row older than this counts as expired (§3.2).
_NULL_CLOCK_GRACE: Final[timedelta] = timedelta(days=1)
#: Budget rows whose day is more than this many days old are deleted (§3.2 step 4).
_BUDGET_KEEP_DAYS: Final[int] = 2

_IN_FLIGHT: Final[tuple[str, ...]] = ("queued", "rendering")


def card_row_from(row: NewYearCardRow) -> CardRow:
    """The ORM row as the cross-team :class:`bayram.cards.ports.CardRow`."""
    return CardRow(
        id=row.id,
        owner_key=row.owner_key,
        telegram_user_id=row.telegram_user_id,
        channel=cast("CardChannel", row.channel),
        style_id=row.style_id,
        locale=row.locale,
        ui_language=Language(row.ui_language),
        recipient_name=row.recipient_name,
        sender_name=row.sender_name,
        render_hash=row.render_hash,
        renderer_version=row.renderer_version,
        status=cast("CardStatus", row.status),
        failure_code=row.failure_code,
        budget_day_index=row.budget_day_index,
        mp4_key=row.mp4_key,
        jpg_key=row.jpg_key,
        gif_key=row.gif_key,
        mp4_sha256=row.mp4_sha256,
        jpg_sha256=row.jpg_sha256,
        gif_sha256=row.gif_sha256,
        mp4_bytes=row.mp4_bytes,
        jpg_bytes=row.jpg_bytes,
        gif_bytes=row.gif_bytes,
        tg_animation_file_id=row.tg_animation_file_id,
        tg_photo_file_id=row.tg_photo_file_id,
        delivery_requested_at=row.delivery_requested_at,
        delivered_at=row.delivered_at,
        delivery_error=row.delivery_error,
        finished_at=row.finished_at,
        expires_at=row.expires_at,
        created_at=row.created_at,
    )


def _sanitised_storage_error(operation: str, exc: SQLAlchemyError) -> StorageError:
    """A :class:`StorageError` that names the failure's TYPE and nothing it was carrying."""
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


def _is_in_flight_conflict(exc: IntegrityError) -> bool:
    """Whether an insert lost to the partial unique index, and not to some other constraint.

    Postgres names the index in the message; SQLite names the column (``owner_key``), and a
    CHECK failure on SQLite says ``CHECK constraint failed`` instead, so the two cannot be
    confused.
    """
    detail = str(exc.orig)
    if IN_FLIGHT_INDEX in detail:
        return True
    return "UNIQUE constraint failed" in detail and "newyear_cards.owner_key" in detail


def expired_cards_predicate(now: datetime) -> sa.ColumnElement[bool]:
    """The purge predicate (§3.2): past ``expires_at``, plus the ``expires_at IS NULL`` safety
    net for a row older than a day (which the reaper and ``mark_failed`` should make
    impossible). Public so the retention-clock guard in ``tests/test_db`` reads the same SQL.
    """
    return sa.or_(
        NewYearCardRow.expires_at < now,
        sa.and_(
            NewYearCardRow.expires_at.is_(None),
            NewYearCardRow.created_at < now - _NULL_CLOCK_GRACE,
        ),
    )


class SqlNewYearCardRepo:
    """:class:`bayram.cards.ports.NewYearCardRepo` over ``newyear_cards``. Never raises."""

    __slots__ = ("_sessions",)

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = session_factory

    async def insert(self, card: NewCard) -> Result[UUID | None]:
        async def _run() -> UUID | None:
            row = NewYearCardRow(
                owner_key=card.owner_key,
                telegram_user_id=card.telegram_user_id,
                channel=card.channel,
                style_id=card.style_id,
                locale=card.locale,
                ui_language=str(card.ui_language),
                recipient_name=card.recipient_name,
                sender_name=card.sender_name,
                render_hash=card.render_hash,
                renderer_version=card.renderer_version,
                status="queued",
                budget_day_index=card.budget_day_index,
            )
            try:
                async with self._sessions.begin() as session:
                    session.add(row)
                    await session.flush()
                    return row.id
            except SQLAlchemyError as exc:
                if isinstance(exc, IntegrityError) and _is_in_flight_conflict(exc):
                    return None
                # NOT re-raised as-is: a SQLAlchemy error stringifies with its bound
                # parameters (the names) and Postgres adds "Failing row contains (...)", and
                # ``run_guarded`` logs ``str(exc)`` with the traceback. Names never reach a log
                # (§3.2), so only the type travels; ``from None`` drops the chained original.
                raise _sanitised_storage_error("newyear_cards.insert", exc) from None

        return await run_guarded("newyear_cards.insert", _run, style_id=card.style_id)

    async def get(self, card_id: UUID) -> Result[CardRow | None]:
        async def _run() -> CardRow | None:
            async with self._sessions() as session:
                row = await session.get(NewYearCardRow, card_id)
                return None if row is None else card_row_from(row)

        return await run_guarded("newyear_cards.get", _run, card_id=str(card_id))

    async def get_owned(self, card_id: UUID, owner_key: str) -> Result[CardRow | None]:
        async def _run() -> CardRow | None:
            async with self._sessions() as session:
                row = await session.scalar(
                    sa.select(NewYearCardRow).where(
                        NewYearCardRow.id == card_id, NewYearCardRow.owner_key == owner_key
                    )
                )
                return None if row is None else card_row_from(row)

        return await run_guarded("newyear_cards.get_owned", _run, card_id=str(card_id))

    async def find_done(
        self, owner_key: str, render_hash: str, now: datetime
    ) -> Result[CardRow | None]:
        async def _run() -> CardRow | None:
            async with self._sessions() as session:
                row = await session.scalar(
                    sa.select(NewYearCardRow)
                    .where(
                        NewYearCardRow.owner_key == owner_key,
                        NewYearCardRow.render_hash == render_hash,
                        NewYearCardRow.status == "done",
                        NewYearCardRow.recipient_name.is_not(None),
                        NewYearCardRow.expires_at > now,
                    )
                    .order_by(NewYearCardRow.created_at.desc())
                    .limit(1)
                )
                return None if row is None else card_row_from(row)

        return await run_guarded("newyear_cards.find_done", _run)

    async def in_flight(self, owner_key: str) -> Result[UUID | None]:
        async def _run() -> UUID | None:
            async with self._sessions() as session:
                found: UUID | None = await session.scalar(
                    sa.select(NewYearCardRow.id)
                    .where(
                        NewYearCardRow.owner_key == owner_key,
                        NewYearCardRow.status.in_(_IN_FLIGHT),
                    )
                    .limit(1)
                )
                return found

        return await run_guarded("newyear_cards.in_flight", _run)

    async def backlog(self) -> Result[int]:
        async def _run() -> int:
            async with self._sessions() as session:
                count = await session.scalar(
                    sa.select(sa.func.count())
                    .select_from(NewYearCardRow)
                    .where(NewYearCardRow.status.in_(_IN_FLIGHT))
                )
                return int(count or 0)

        return await run_guarded("newyear_cards.backlog", _run)

    async def claim_resend(self, card_id: UUID, now: datetime, *, min_gap_s: int) -> Result[bool]:
        threshold = now - timedelta(seconds=min_gap_s)

        async def _run() -> bool:
            async with self._sessions.begin() as session:
                result = await session.execute(
                    sa.update(NewYearCardRow)
                    .where(
                        NewYearCardRow.id == card_id,
                        sa.or_(
                            NewYearCardRow.delivery_requested_at.is_(None),
                            NewYearCardRow.delivery_requested_at < threshold,
                        ),
                    )
                    # The previous attempt's outcome goes in the same statement: a poll that
                    # follows this claim must see THIS delivery's outcome or none, never the
                    # last one's (the Mini App's "send to my chat" watches these two).
                    .values(
                        delivery_requested_at=now,
                        delivered_at=None,
                        delivery_error=None,
                        updated_at=now,
                    )
                )
                return rowcount_of(result) == 1

        return await run_guarded("newyear_cards.claim_resend", _run, card_id=str(card_id))

    async def mark_rendering(self, card_id: UUID, now: datetime) -> Result[bool]:
        return await self._transition(
            "newyear_cards.mark_rendering",
            card_id,
            from_status="queued",
            values={"status": "rendering", "updated_at": now},
        )

    async def mark_done(
        self,
        card_id: UUID,
        *,
        mp4: StoredCardMedia,
        jpg: StoredCardMedia,
        gif: StoredCardMedia | None,
        now: datetime,
        expires_at: datetime,
    ) -> Result[bool]:
        values: dict[str, Any] = {
            "status": "done",
            "failure_code": None,
            "mp4_key": mp4.key,
            "mp4_sha256": mp4.sha256,
            "mp4_bytes": mp4.size_bytes,
            "jpg_key": jpg.key,
            "jpg_sha256": jpg.sha256,
            "jpg_bytes": jpg.size_bytes,
            "gif_key": None if gif is None else gif.key,
            "gif_sha256": None if gif is None else gif.sha256,
            "gif_bytes": None if gif is None else gif.size_bytes,
            "finished_at": now,
            "expires_at": expires_at,
            "updated_at": now,
        }
        return await self._transition(
            "newyear_cards.mark_done", card_id, from_status="rendering", values=values
        )

    async def _transition(
        self, operation: str, card_id: UUID, *, from_status: str, values: dict[str, Any]
    ) -> Result[bool]:
        """One conditional ``UPDATE``: only from ``from_status`` and only while not erased."""

        async def _run() -> bool:
            async with self._sessions.begin() as session:
                result = await session.execute(
                    sa.update(NewYearCardRow)
                    .where(
                        NewYearCardRow.id == card_id,
                        NewYearCardRow.status == from_status,
                        NewYearCardRow.recipient_name.is_not(None),
                    )
                    .values(**values)
                )
                return rowcount_of(result) == 1

        return await run_guarded(operation, _run, card_id=str(card_id))

    async def mark_failed(self, card_id: UUID, code: str, now: datetime) -> Result[bool]:
        async def _run() -> bool:
            async with self._sessions.begin() as session:
                result = await session.execute(
                    sa.update(NewYearCardRow)
                    .where(
                        NewYearCardRow.id == card_id,
                        # Only an in-flight row: a done card stays done, and a row that is
                        # already failed was settled (and refunded) by whoever failed it.
                        NewYearCardRow.status.in_(_IN_FLIGHT),
                        # An erased row keeps its ``erased`` code and its ``now`` clock.
                        NewYearCardRow.recipient_name.is_not(None),
                    )
                    .values(
                        status="failed",
                        failure_code=code,
                        finished_at=now,
                        expires_at=now + FAILED_CARD_GRACE,
                        updated_at=now,
                    )
                )
                return rowcount_of(result) == 1

        return await run_guarded("newyear_cards.mark_failed", _run, card_id=str(card_id))

    async def set_delivered(self, card_id: UUID, ids: DeliveredIds, now: datetime) -> Result[None]:
        async def _run() -> None:
            values: dict[str, Any] = {
                "delivered_at": now,
                "delivery_error": None,
                "updated_at": now,
            }
            # Never overwrite a known file_id with None: a delivery that sent by file_id
            # returns the same id, and one that failed half-way returns what it has.
            if ids.animation_file_id is not None:
                values["tg_animation_file_id"] = ids.animation_file_id
            if ids.photo_file_id is not None:
                values["tg_photo_file_id"] = ids.photo_file_id
            async with self._sessions.begin() as session:
                await session.execute(
                    sa.update(NewYearCardRow)
                    .where(NewYearCardRow.id == card_id, NewYearCardRow.recipient_name.is_not(None))
                    .values(**values)
                )

        return await run_guarded("newyear_cards.set_delivered", _run, card_id=str(card_id))

    async def set_delivery_error(self, card_id: UUID, code: str, now: datetime) -> Result[None]:
        async def _run() -> None:
            async with self._sessions.begin() as session:
                await session.execute(
                    sa.update(NewYearCardRow)
                    .where(NewYearCardRow.id == card_id)
                    .values(delivery_error=code, updated_at=now)
                )

        return await run_guarded("newyear_cards.set_delivery_error", _run, card_id=str(card_id))

    async def expired(self, now: datetime, limit: int) -> Result[list[CardRow]]:
        async def _run() -> list[CardRow]:
            async with self._sessions() as session:
                rows = await session.scalars(
                    sa.select(NewYearCardRow)
                    .where(expired_cards_predicate(now))
                    .order_by(NewYearCardRow.created_at)
                    .limit(limit)
                )
                return [card_row_from(row) for row in rows]

        return await run_guarded("newyear_cards.expired", _run)

    async def stuck(
        self,
        older_than: datetime,
        limit: int,
        *,
        queued_older_than: datetime | None = None,
    ) -> Result[list[CardRow]]:
        queued_before = older_than if queued_older_than is None else queued_older_than

        async def _run() -> list[CardRow]:
            async with self._sessions() as session:
                rows = await session.scalars(
                    sa.select(NewYearCardRow)
                    .where(
                        sa.or_(
                            # ``mark_rendering`` stamps ``updated_at``: the job's own clock.
                            sa.and_(
                                NewYearCardRow.status == "rendering",
                                NewYearCardRow.updated_at < older_than,
                            ),
                            sa.and_(
                                NewYearCardRow.status == "queued",
                                NewYearCardRow.created_at < queued_before,
                            ),
                        )
                    )
                    .order_by(NewYearCardRow.created_at)
                    .limit(limit)
                )
                return [card_row_from(row) for row in rows]

        return await run_guarded("newyear_cards.stuck", _run)

    async def delete(self, card_id: UUID) -> Result[None]:
        async def _run() -> None:
            async with self._sessions.begin() as session:
                await session.execute(sa.delete(NewYearCardRow).where(NewYearCardRow.id == card_id))

        return await run_guarded("newyear_cards.delete", _run, card_id=str(card_id))


# ---------------------------------------------------------------------------
# The daily cap
# ---------------------------------------------------------------------------
class SqlCardBudget:
    """:class:`bayram.cards.ports.CardBudgetStore` over ``newyear_card_budgets``. Never raises."""

    __slots__ = ("_sessions",)

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = session_factory

    async def claim(self, owner_key: str, *, limit: int, now: datetime) -> Result[BudgetVerdict]:
        day = day_index_for(now)

        async def _run() -> BudgetVerdict:
            async with self._sessions.begin() as session:
                await session.execute(
                    upsert_statement(
                        session,
                        NewYearCardBudgetRow,
                        {
                            "owner_key": owner_key,
                            "day_index": day,
                            "used": 1,
                            "created_at": now,
                            "updated_at": now,
                        },
                        index_elements=["owner_key"],
                        set_={
                            "day_index": day,
                            # A bare column is the STORED row on both dialects (see
                            # ``bayram.db.lyric_budget``): same day → one more, else 1.
                            "used": sa.case(
                                (
                                    NewYearCardBudgetRow.day_index == day,
                                    NewYearCardBudgetRow.used + 1,
                                ),
                                else_=1,
                            ),
                            "updated_at": now,
                        },
                    )
                )
                used = await session.scalar(
                    sa.select(NewYearCardBudgetRow.used).where(
                        NewYearCardBudgetRow.owner_key == owner_key
                    )
                )
            count = int(used or 0)
            return BudgetVerdict(
                allowed=count <= limit,
                used=count,
                limit=limit,
                day_index=day,
                resets_at=day_resets_at(day),
            )

        return await run_guarded("newyear_card_budgets.claim", _run)

    async def refund(self, owner_key: str, *, day_index: int) -> Result[None]:
        async def _run() -> None:
            async with self._sessions.begin() as session:
                await session.execute(
                    sa.update(NewYearCardBudgetRow)
                    .where(
                        NewYearCardBudgetRow.owner_key == owner_key,
                        NewYearCardBudgetRow.day_index == day_index,
                        NewYearCardBudgetRow.used > 0,
                    )
                    .values(used=NewYearCardBudgetRow.used - 1)
                )

        return await run_guarded("newyear_card_budgets.refund", _run, day_index=day_index)

    async def peek(self, owner_key: str, *, limit: int, now: datetime) -> Result[BudgetVerdict]:
        day = day_index_for(now)

        async def _run() -> BudgetVerdict:
            async with self._sessions() as session:
                stored = (
                    await session.execute(
                        sa.select(NewYearCardBudgetRow.day_index, NewYearCardBudgetRow.used).where(
                            NewYearCardBudgetRow.owner_key == owner_key
                        )
                    )
                ).first()
            used = int(stored.used) if stored is not None and stored.day_index == day else 0
            return BudgetVerdict(
                allowed=used < limit,
                used=used,
                limit=limit,
                day_index=day,
                resets_at=day_resets_at(day),
            )

        return await run_guarded("newyear_card_budgets.peek", _run)


async def delete_stale_budgets(
    session_factory: async_sessionmaker[AsyncSession], *, now: datetime
) -> Result[int]:
    """Delete budget rows whose day is more than two days old (§3.2 step 4). Never raises."""
    cutoff = day_index_for(now) - _BUDGET_KEEP_DAYS

    async def _run() -> int:
        async with session_factory.begin() as session:
            result = await session.execute(
                sa.delete(NewYearCardBudgetRow).where(NewYearCardBudgetRow.day_index < cutoff)
            )
            return rowcount_of(result)

    return await run_guarded("newyear_card_budgets.delete_stale", _run)


# ---------------------------------------------------------------------------
# /forget
# ---------------------------------------------------------------------------
class NewYearCardEraser:
    """``/forget``'s card arm: anonymise every card the account owns, in one statement (§3.2).

    Anonymise rather than delete, because the files are still in storage and this arm runs in
    processes with no ``Storage``: the row has to survive as the purge's pointer to them.
    ``expires_at = now`` makes the next hourly pass delete the files and then the row. Every
    column that could identify the account or the names is overwritten: the names and the id
    NULLed, the dictionary-recoverable hash zeroed, the owner rewritten to ``tg:0``. A card
    still in flight is failed with ``erased``, and the conditional ``mark_rendering`` /
    ``mark_done`` (``recipient_name IS NOT NULL``) cannot bring it back.

    The budget row is deliberately left (``lyric_budgets`` precedent): deleting it would make
    ``/forget`` a repeatable cap reset.
    """

    __slots__ = ("_clock", "_sessions")

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        *,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._sessions = session_factory
        self._clock = clock

    @property
    def name(self) -> str:
        return NEWYEAR_CARDS_ARM

    def _now(self) -> datetime:
        return self._clock() if self._clock is not None else utc_now()

    async def erase(self, telegram_user_id: int) -> Result[None]:
        now = self._now()

        async def _run() -> None:
            async with self._sessions.begin() as session:
                await session.execute(
                    sa.update(NewYearCardRow)
                    .where(NewYearCardRow.telegram_user_id == telegram_user_id)
                    .values(
                        recipient_name=None,
                        sender_name=None,
                        telegram_user_id=None,
                        render_hash=ERASED_RENDER_HASH,
                        owner_key=ERASED_OWNER_KEY,
                        expires_at=now,
                        status=sa.case(
                            (NewYearCardRow.status == "done", NewYearCardRow.status),
                            else_="failed",
                        ),
                        failure_code=sa.case(
                            (NewYearCardRow.status == "done", NewYearCardRow.failure_code),
                            else_="erased",
                        ),
                        updated_at=now,
                    )
                )

        return await run_guarded("newyear_cards.erase", _run)
