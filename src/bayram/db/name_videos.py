"""Reads and writes against ``name_videos``, ``name_video_media`` and ``name_video_budgets``
(NEW_YEAR_NAME_VIDEO_SPEC §3.1, §3.2).

* :class:`SqlNameVideoRepo` — :class:`bayram.namevideo.ports.NameVideoRepo`. State transitions
  are **conditional updates** (the cards pattern): ``mark_rendering`` only moves a ``queued``
  row that still has its name, ``complete`` only a ``rendering`` one, ``mark_failed`` only an
  in-flight one (its ``bool`` gates the refund). ``complete`` inserts the media row and settles
  the request in ONE transaction, so a media row never exists for a request that was erased
  mid-render, and a ``cache_key`` collision (two renders of one name at once) stores the second
  render unshared instead of failing it.
* :class:`SqlVideoBudget` — :class:`bayram.namevideo.ports.VideoBudgetStore`, the exact
  charge-first semantics of ``bayram.db.newyear_cards.SqlCardBudget``.
* :class:`NameVideoEraser` — the ``/forget`` arm (``bayram.db.web_erasure``).
* :func:`delete_stale_video_budgets`, :func:`clear_leaked_photos` — retention helpers (§3.2).

Every public method owns one transaction and goes through :func:`bayram.db.guard.run_guarded`,
so none raises. **No log line here carries a name, a cache key or photo bytes**: a statement
that binds any of them re-raises a sanitised :class:`StorageError` naming only the failure's
TYPE (the cards fix — a SQLAlchemy error stringifies with its bound parameters).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any, Final, cast
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.exc import DBAPIError, IntegrityError, OperationalError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import InstrumentedAttribute, aliased

from bayram.cards.ports import BudgetVerdict
from bayram.contracts import Language, Result
from bayram.db.base import utc_now
from bayram.db.credit_sql import rowcount_of, upsert_statement
from bayram.db.guard import run_guarded
from bayram.db.models.name_video import IN_FLIGHT_INDEX, NameVideoRow
from bayram.db.models.name_video_budget import NameVideoBudgetRow
from bayram.db.models.name_video_media import CACHE_KEY_INDEX, NameVideoMediaRow
from bayram.db.name_video_purchases import erase_purchases
from bayram.errors import StorageError
from bayram.lyric_budget import day_index_for, day_resets_at
from bayram.namevideo.ports import (
    MediaRow,
    NewMedia,
    NewVideo,
    VideoChannel,
    VideoRow,
    VideoStatus,
)
from bayram.namevideo.wire import ERASED_OWNER_KEY

__all__ = [
    "FAILED_VIDEO_GRACE",
    "NAME_VIDEOS_ARM",
    "PHOTO_SAFETY_AGE",
    "NameVideoEraser",
    "SqlNameVideoRepo",
    "SqlVideoBudget",
    "clear_leaked_photos",
    "delete_stale_video_budgets",
    "expired_media_predicate",
    "expired_videos_predicate",
    "media_row_from",
    "video_row_from",
]

#: The arm's name in erasure logs; appended after ``newyear_cards`` (§3.2).
NAME_VIDEOS_ARM: Final[str] = "name_videos"
#: A failed video keeps its row (and name) for one day, then the purge removes it.
FAILED_VIDEO_GRACE: Final[timedelta] = timedelta(days=1)
#: The photo safety net clears any photo older than this, whatever the status (§3.2 step 4).
PHOTO_SAFETY_AGE: Final[timedelta] = timedelta(hours=1)
#: The ``expires_at IS NULL`` safety net: such a row older than this counts as expired.
_NULL_CLOCK_GRACE: Final[timedelta] = timedelta(days=1)
_BUDGET_KEEP_DAYS: Final[int] = 2
_IN_FLIGHT: Final[tuple[str, ...]] = ("queued", "rendering")


def video_row_from(row: NameVideoRow) -> VideoRow:
    """The ORM row as :class:`bayram.namevideo.ports.VideoRow` (never the photo bytes)."""
    return VideoRow(
        id=row.id,
        owner_key=row.owner_key,
        telegram_user_id=row.telegram_user_id,
        channel=cast("VideoChannel", row.channel),
        template_id=row.template_id,
        template_version=row.template_version,
        lang=row.lang,
        ui_language=Language(row.ui_language),
        recipient_name=row.recipient_name,
        cache_key=row.cache_key,
        has_photo=row.has_photo,
        status=cast("VideoStatus", row.status),
        failure_code=row.failure_code,
        failure_reason=row.failure_reason,
        budget_day_index=row.budget_day_index,
        media_id=row.media_id,
        delivery_requested_at=row.delivery_requested_at,
        delivered_at=row.delivered_at,
        delivery_error=row.delivery_error,
        finished_at=row.finished_at,
        expires_at=row.expires_at,
        created_at=row.created_at,
    )


def media_row_from(row: NameVideoMediaRow) -> MediaRow:
    return MediaRow(
        id=row.id,
        cache_key=row.cache_key,
        template_id=row.template_id,
        template_version=row.template_version,
        lang=row.lang,
        photo_used=row.photo_used,
        video_key=row.video_key,
        poster_key=row.poster_key,
        thumb_key=row.thumb_key,
        video_sha256=row.video_sha256,
        poster_sha256=row.poster_sha256,
        thumb_sha256=row.thumb_sha256,
        video_bytes=row.video_bytes,
        poster_bytes=row.poster_bytes,
        thumb_bytes=row.thumb_bytes,
        duration_ms=row.duration_ms,
        width=row.width,
        height=row.height,
        tg_video_file_id=row.tg_video_file_id,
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
    detail = str(exc.orig)
    if IN_FLIGHT_INDEX in detail:
        return True
    return "UNIQUE constraint failed" in detail and "name_videos.owner_key" in detail


def _is_cache_key_conflict(exc: IntegrityError) -> bool:
    detail = str(exc.orig)
    if CACHE_KEY_INDEX in detail:
        return True
    return "UNIQUE constraint failed" in detail and "name_video_media.cache_key" in detail


def expired_videos_predicate(now: datetime) -> sa.ColumnElement[bool]:
    """Request rows due for deletion (§3.2 step 2), with the cards' ``expires_at IS NULL``
    safety net. Public so the retention-clock guard in ``tests/test_db`` reads the same SQL."""
    return sa.or_(
        NameVideoRow.expires_at < now,
        sa.and_(
            NameVideoRow.expires_at.is_(None),
            NameVideoRow.created_at < now - _NULL_CLOCK_GRACE,
        ),
    )


def expired_media_predicate(now: datetime) -> sa.ColumnElement[bool]:
    """Media due for deletion (§3.2 step 3): past ``expires_at`` and referenced by no live
    request row. Public for the retention-clock guard in ``tests/test_db``."""
    return sa.and_(
        NameVideoMediaRow.expires_at < now,
        ~_live_reference(NameVideoMediaRow.id, now),
    )


def _live_reference(
    media_id: sa.ColumnElement[UUID] | InstrumentedAttribute[UUID], now: datetime
) -> sa.Exists:
    """A request row that still points at this media and has not expired."""
    other = aliased(NameVideoRow)
    return sa.exists().where(
        other.media_id == media_id,
        sa.or_(other.expires_at.is_(None), other.expires_at > now),
    )


class _GoneError(Exception):
    """Internal: ``complete`` found the request erased or reaped; roll back."""


def _row_values(video: NewVideo) -> dict[str, Any]:
    return {
        "owner_key": video.owner_key,
        "telegram_user_id": video.telegram_user_id,
        "channel": video.channel,
        "template_id": video.template_id,
        "template_version": video.template_version,
        "lang": video.lang,
        "ui_language": str(video.ui_language),
        "recipient_name": video.recipient_name,
        "cache_key": video.cache_key,
        "has_photo": video.photo is not None,
        "photo_bytes": video.photo,
        "photo_mime": video.photo_mime if video.photo is not None else None,
        "budget_day_index": video.budget_day_index,
    }


class SqlNameVideoRepo:
    """:class:`bayram.namevideo.ports.NameVideoRepo`. Never raises."""

    __slots__ = ("_sessions",)

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = session_factory

    # -- inserts -------------------------------------------------------------------
    async def insert(self, video: NewVideo) -> Result[UUID | None]:
        async def _run() -> UUID | None:
            row = NameVideoRow(status="queued", **_row_values(video))
            try:
                async with self._sessions.begin() as session:
                    session.add(row)
                    await session.flush()
                    return row.id
            except SQLAlchemyError as exc:
                if isinstance(exc, IntegrityError) and _is_in_flight_conflict(exc):
                    return None
                # Never re-raised as-is: the bound parameters carry the name and the photo.
                raise _sanitised_storage_error("name_videos.insert", exc) from None

        return await run_guarded("name_videos.insert", _run, template_id=video.template_id)

    async def insert_done(
        self, video: NewVideo, media_id: UUID, now: datetime, expires_at: datetime
    ) -> Result[UUID | None]:
        async def _run() -> UUID | None:
            values = _row_values(video)
            values.update(photo_bytes=None, photo_mime=None, has_photo=False)
            row = NameVideoRow(
                status="done",
                media_id=media_id,
                finished_at=now,
                expires_at=expires_at,
                **values,
            )
            try:
                async with self._sessions.begin() as session:
                    session.add(row)
                    await session.flush()
                    # A shared hit keeps the media alive at least as long as this request.
                    await session.execute(
                        sa.update(NameVideoMediaRow)
                        .where(
                            NameVideoMediaRow.id == media_id,
                            NameVideoMediaRow.expires_at < expires_at,
                        )
                        .values(expires_at=expires_at, updated_at=now)
                    )
                    return row.id
            except SQLAlchemyError as exc:
                if isinstance(exc, IntegrityError) and _is_in_flight_conflict(exc):
                    return None
                raise _sanitised_storage_error("name_videos.insert_done", exc) from None

        return await run_guarded("name_videos.insert_done", _run, media_id=str(media_id))

    # -- reads ---------------------------------------------------------------------
    async def get(self, video_id: UUID) -> Result[VideoRow | None]:
        async def _run() -> VideoRow | None:
            async with self._sessions() as session:
                row = await session.get(NameVideoRow, video_id)
                return None if row is None else video_row_from(row)

        return await run_guarded("name_videos.get", _run, video_id=str(video_id))

    async def get_owned(self, video_id: UUID, owner_key: str) -> Result[VideoRow | None]:
        async def _run() -> VideoRow | None:
            async with self._sessions() as session:
                row = await session.scalar(
                    sa.select(NameVideoRow).where(
                        NameVideoRow.id == video_id, NameVideoRow.owner_key == owner_key
                    )
                )
                return None if row is None else video_row_from(row)

        return await run_guarded("name_videos.get_owned", _run, video_id=str(video_id))

    async def get_media(self, media_id: UUID) -> Result[MediaRow | None]:
        async def _run() -> MediaRow | None:
            async with self._sessions() as session:
                row = await session.get(NameVideoMediaRow, media_id)
                return None if row is None else media_row_from(row)

        return await run_guarded("name_video_media.get", _run, media_id=str(media_id))

    async def get_photo(self, video_id: UUID) -> Result[tuple[bytes, str] | None]:
        async def _run() -> tuple[bytes, str] | None:
            async with self._sessions() as session:
                found = (
                    await session.execute(
                        sa.select(NameVideoRow.photo_bytes, NameVideoRow.photo_mime).where(
                            NameVideoRow.id == video_id,
                            NameVideoRow.photo_bytes.is_not(None),
                            NameVideoRow.recipient_name.is_not(None),
                        )
                    )
                ).first()
            if found is None or found.photo_bytes is None or found.photo_mime is None:
                return None
            return bytes(found.photo_bytes), str(found.photo_mime)

        return await run_guarded("name_videos.get_photo", _run, video_id=str(video_id))

    async def clear_photo(self, video_id: UUID) -> Result[None]:
        async def _run() -> None:
            async with self._sessions.begin() as session:
                await session.execute(
                    sa.update(NameVideoRow)
                    .where(NameVideoRow.id == video_id, NameVideoRow.photo_bytes.is_not(None))
                    .values(photo_bytes=None)
                )

        return await run_guarded("name_videos.clear_photo", _run, video_id=str(video_id))

    async def find_owned_done(
        self, owner_key: str, cache_key: str, now: datetime
    ) -> Result[VideoRow | None]:
        async def _run() -> VideoRow | None:
            try:
                async with self._sessions() as session:
                    # Only a SHAREABLE render is served again (§2.8 step 6, §2.9): the request
                    # row keeps its key even when the job stored its media unshared (a TTS
                    # fallback, a display mismatch), so the media row's key must match too.
                    row = await session.scalar(
                        sa.select(NameVideoRow)
                        .join(NameVideoMediaRow, NameVideoMediaRow.id == NameVideoRow.media_id)
                        .where(
                            NameVideoRow.owner_key == owner_key,
                            NameVideoRow.cache_key == cache_key,
                            NameVideoRow.status == "done",
                            NameVideoRow.recipient_name.is_not(None),
                            NameVideoRow.media_id.is_not(None),
                            NameVideoRow.expires_at > now,
                            NameVideoMediaRow.cache_key == cache_key,
                        )
                        .order_by(NameVideoRow.created_at.desc())
                        .limit(1)
                    )
                    return None if row is None else video_row_from(row)
            except SQLAlchemyError as exc:
                raise _sanitised_storage_error("name_videos.find_owned_done", exc) from None

        return await run_guarded("name_videos.find_owned_done", _run)

    async def find_media(self, cache_key: str, now: datetime) -> Result[MediaRow | None]:
        async def _run() -> MediaRow | None:
            try:
                async with self._sessions() as session:
                    row = await session.scalar(
                        sa.select(NameVideoMediaRow).where(
                            NameVideoMediaRow.cache_key == cache_key,
                            NameVideoMediaRow.expires_at > now,
                        )
                    )
                    return None if row is None else media_row_from(row)
            except SQLAlchemyError as exc:
                raise _sanitised_storage_error("name_video_media.find", exc) from None

        return await run_guarded("name_video_media.find", _run)

    async def in_flight(self, owner_key: str) -> Result[UUID | None]:
        async def _run() -> UUID | None:
            async with self._sessions() as session:
                found: UUID | None = await session.scalar(
                    sa.select(NameVideoRow.id)
                    .where(
                        NameVideoRow.owner_key == owner_key,
                        NameVideoRow.status.in_(_IN_FLIGHT),
                    )
                    .limit(1)
                )
                return found

        return await run_guarded("name_videos.in_flight", _run)

    async def backlog(self) -> Result[int]:
        async def _run() -> int:
            async with self._sessions() as session:
                count = await session.scalar(
                    sa.select(sa.func.count())
                    .select_from(NameVideoRow)
                    .where(NameVideoRow.status.in_(_IN_FLIGHT))
                )
                return int(count or 0)

        return await run_guarded("name_videos.backlog", _run)

    # -- transitions -----------------------------------------------------------------
    async def claim_resend(self, video_id: UUID, now: datetime, *, min_gap_s: int) -> Result[bool]:
        threshold = now - timedelta(seconds=min_gap_s)

        async def _run() -> bool:
            async with self._sessions.begin() as session:
                result = await session.execute(
                    sa.update(NameVideoRow)
                    .where(
                        NameVideoRow.id == video_id,
                        sa.or_(
                            NameVideoRow.delivery_requested_at.is_(None),
                            NameVideoRow.delivery_requested_at < threshold,
                        ),
                    )
                    .values(
                        delivery_requested_at=now,
                        delivered_at=None,
                        delivery_error=None,
                        updated_at=now,
                    )
                )
                return rowcount_of(result) == 1

        return await run_guarded("name_videos.claim_resend", _run, video_id=str(video_id))

    async def mark_rendering(self, video_id: UUID, now: datetime) -> Result[bool]:
        async def _run() -> bool:
            async with self._sessions.begin() as session:
                result = await session.execute(
                    sa.update(NameVideoRow)
                    .where(
                        NameVideoRow.id == video_id,
                        NameVideoRow.status == "queued",
                        NameVideoRow.recipient_name.is_not(None),
                    )
                    .values(status="rendering", updated_at=now)
                )
                return rowcount_of(result) == 1

        return await run_guarded("name_videos.mark_rendering", _run, video_id=str(video_id))

    async def complete(
        self, video_id: UUID, media: NewMedia, now: datetime, expires_at: datetime
    ) -> Result[bool]:
        def media_row(cache_key: str | None) -> NameVideoMediaRow:
            return NameVideoMediaRow(
                id=media.media_id,
                cache_key=cache_key,
                template_id=media.template_id,
                template_version=media.template_version,
                lang=media.lang,
                photo_used=media.photo_used,
                video_key=media.video.key,
                poster_key=media.poster.key,
                thumb_key=media.thumb.key,
                video_sha256=media.video.sha256,
                poster_sha256=media.poster.sha256,
                thumb_sha256=media.thumb.sha256,
                video_bytes=media.video.size_bytes,
                poster_bytes=media.poster.size_bytes,
                thumb_bytes=media.thumb.size_bytes,
                duration_ms=media.duration_ms,
                width=media.width,
                height=media.height,
                expires_at=expires_at,
                created_at=now,
                updated_at=now,
            )

        async def _attempt(cache_key: str | None) -> bool:
            async with self._sessions.begin() as session:
                session.add(media_row(cache_key))
                await session.flush()
                result = await session.execute(
                    sa.update(NameVideoRow)
                    .where(
                        NameVideoRow.id == video_id,
                        NameVideoRow.status == "rendering",
                        NameVideoRow.recipient_name.is_not(None),
                    )
                    .values(
                        status="done",
                        failure_code=None,
                        failure_reason=None,
                        media_id=media.media_id,
                        photo_bytes=None,
                        finished_at=now,
                        expires_at=expires_at,
                        updated_at=now,
                    )
                )
                if rowcount_of(result) != 1:
                    raise _GoneError  # rolls the media row back with it
                return True

        async def _run() -> bool:
            try:
                try:
                    return await _attempt(media.cache_key)
                except IntegrityError as exc:
                    if media.cache_key is None or not _is_cache_key_conflict(exc):
                        raise
                # A concurrent render of the same name won the shared slot: store this one
                # valid but unshared (§2.8 step 6), in a fresh transaction (no savepoint, so
                # both dialects behave the same).
                return await _attempt(None)
            except _GoneError:
                return False
            except SQLAlchemyError as exc:
                raise _sanitised_storage_error("name_videos.complete", exc) from None

        return await run_guarded("name_videos.complete", _run, video_id=str(video_id))

    async def mark_failed(
        self, video_id: UUID, code: str, reason: str | None, now: datetime
    ) -> Result[bool]:
        async def _run() -> bool:
            async with self._sessions.begin() as session:
                result = await session.execute(
                    sa.update(NameVideoRow)
                    .where(
                        NameVideoRow.id == video_id,
                        NameVideoRow.status.in_(_IN_FLIGHT),
                        NameVideoRow.recipient_name.is_not(None),
                    )
                    .values(
                        status="failed",
                        failure_code=code,
                        failure_reason=reason,
                        photo_bytes=None,
                        finished_at=now,
                        expires_at=now + FAILED_VIDEO_GRACE,
                        updated_at=now,
                    )
                )
                settled = rowcount_of(result) == 1
                if not settled:
                    # Whatever else happened to it, a failure path never leaves a photo behind.
                    await session.execute(
                        sa.update(NameVideoRow)
                        .where(
                            NameVideoRow.id == video_id,
                            NameVideoRow.status != "rendering",
                            NameVideoRow.photo_bytes.is_not(None),
                        )
                        .values(photo_bytes=None)
                    )
                return settled

        return await run_guarded("name_videos.mark_failed", _run, video_id=str(video_id))

    async def set_delivered(
        self, video_id: UUID, media_id: UUID, file_id: str | None, now: datetime
    ) -> Result[None]:
        async def _run() -> None:
            async with self._sessions.begin() as session:
                await session.execute(
                    sa.update(NameVideoRow)
                    .where(NameVideoRow.id == video_id, NameVideoRow.recipient_name.is_not(None))
                    .values(delivered_at=now, delivery_error=None, updated_at=now)
                )
                if file_id is not None:
                    await session.execute(
                        sa.update(NameVideoMediaRow)
                        .where(NameVideoMediaRow.id == media_id)
                        .values(tg_video_file_id=file_id, updated_at=now)
                    )

        return await run_guarded("name_videos.set_delivered", _run, video_id=str(video_id))

    async def set_delivery_error(self, video_id: UUID, code: str, now: datetime) -> Result[None]:
        async def _run() -> None:
            async with self._sessions.begin() as session:
                await session.execute(
                    sa.update(NameVideoRow)
                    .where(NameVideoRow.id == video_id)
                    .values(delivery_error=code, updated_at=now)
                )

        return await run_guarded("name_videos.set_delivery_error", _run, video_id=str(video_id))

    async def stuck(
        self,
        older_than: datetime,
        limit: int,
        *,
        queued_older_than: datetime | None = None,
    ) -> Result[list[VideoRow]]:
        queued_before = older_than if queued_older_than is None else queued_older_than

        async def _run() -> list[VideoRow]:
            async with self._sessions() as session:
                rows = await session.scalars(
                    sa.select(NameVideoRow)
                    .where(
                        sa.or_(
                            sa.and_(
                                NameVideoRow.status == "rendering",
                                NameVideoRow.updated_at < older_than,
                            ),
                            sa.and_(
                                NameVideoRow.status == "queued",
                                NameVideoRow.created_at < queued_before,
                            ),
                        )
                    )
                    .order_by(NameVideoRow.created_at)
                    .limit(limit)
                )
                return [video_row_from(row) for row in rows]

        return await run_guarded("name_videos.stuck", _run)

    async def clear_media_file_id(self, media_id: UUID) -> Result[None]:
        async def _run() -> None:
            async with self._sessions.begin() as session:
                await session.execute(
                    sa.update(NameVideoMediaRow)
                    .where(NameVideoMediaRow.id == media_id)
                    .values(tg_video_file_id=None)
                )

        return await run_guarded("name_video_media.clear_file_id", _run, media_id=str(media_id))

    # -- retention ---------------------------------------------------------------------
    async def expired_videos(self, now: datetime, limit: int) -> Result[list[VideoRow]]:
        async def _run() -> list[VideoRow]:
            async with self._sessions() as session:
                rows = await session.scalars(
                    sa.select(NameVideoRow)
                    .where(expired_videos_predicate(now))
                    .order_by(NameVideoRow.created_at)
                    .limit(limit)
                )
                return [video_row_from(row) for row in rows]

        return await run_guarded("name_videos.expired", _run)

    async def expired_media(self, now: datetime, limit: int) -> Result[list[MediaRow]]:
        async def _run() -> list[MediaRow]:
            async with self._sessions() as session:
                rows = await session.scalars(
                    sa.select(NameVideoMediaRow)
                    .where(expired_media_predicate(now))
                    .order_by(NameVideoMediaRow.created_at)
                    .limit(limit)
                )
                return [media_row_from(row) for row in rows]

        return await run_guarded("name_video_media.expired", _run)

    async def delete_video(self, video_id: UUID) -> Result[None]:
        async def _run() -> None:
            async with self._sessions.begin() as session:
                await session.execute(sa.delete(NameVideoRow).where(NameVideoRow.id == video_id))

        return await run_guarded("name_videos.delete", _run, video_id=str(video_id))

    async def delete_media(self, media_id: UUID) -> Result[None]:
        async def _run() -> None:
            async with self._sessions.begin() as session:
                # ON DELETE SET NULL, spelled out: SQLite enforces foreign keys only by pragma.
                await session.execute(
                    sa.update(NameVideoRow)
                    .where(NameVideoRow.media_id == media_id)
                    .values(media_id=None)
                )
                await session.execute(
                    sa.delete(NameVideoMediaRow).where(NameVideoMediaRow.id == media_id)
                )

        return await run_guarded("name_video_media.delete", _run, media_id=str(media_id))


# ---------------------------------------------------------------------------
# The daily cap
# ---------------------------------------------------------------------------
class SqlVideoBudget:
    """:class:`bayram.namevideo.ports.VideoBudgetStore` over ``name_video_budgets``."""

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
                        NameVideoBudgetRow,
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
                            "used": sa.case(
                                (
                                    NameVideoBudgetRow.day_index == day,
                                    NameVideoBudgetRow.used + 1,
                                ),
                                else_=1,
                            ),
                            "updated_at": now,
                        },
                    )
                )
                used = await session.scalar(
                    sa.select(NameVideoBudgetRow.used).where(
                        NameVideoBudgetRow.owner_key == owner_key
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

        return await run_guarded("name_video_budgets.claim", _run)

    async def refund(self, owner_key: str, *, day_index: int) -> Result[None]:
        async def _run() -> None:
            async with self._sessions.begin() as session:
                await session.execute(
                    sa.update(NameVideoBudgetRow)
                    .where(
                        NameVideoBudgetRow.owner_key == owner_key,
                        NameVideoBudgetRow.day_index == day_index,
                        NameVideoBudgetRow.used > 0,
                    )
                    .values(used=NameVideoBudgetRow.used - 1)
                )

        return await run_guarded("name_video_budgets.refund", _run, day_index=day_index)

    async def peek(self, owner_key: str, *, limit: int, now: datetime) -> Result[BudgetVerdict]:
        day = day_index_for(now)

        async def _run() -> BudgetVerdict:
            async with self._sessions() as session:
                stored = (
                    await session.execute(
                        sa.select(NameVideoBudgetRow.day_index, NameVideoBudgetRow.used).where(
                            NameVideoBudgetRow.owner_key == owner_key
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

        return await run_guarded("name_video_budgets.peek", _run)


async def delete_stale_video_budgets(
    session_factory: async_sessionmaker[AsyncSession], *, now: datetime
) -> Result[int]:
    """Delete budget rows whose day is more than two days old (§3.2 step 5). Never raises."""
    cutoff = day_index_for(now) - _BUDGET_KEEP_DAYS

    async def _run() -> int:
        async with session_factory.begin() as session:
            result = await session.execute(
                sa.delete(NameVideoBudgetRow).where(NameVideoBudgetRow.day_index < cutoff)
            )
            return rowcount_of(result)

    return await run_guarded("name_video_budgets.delete_stale", _run)


async def clear_leaked_photos(
    session_factory: async_sessionmaker[AsyncSession], *, now: datetime
) -> Result[int]:
    """The photo safety net (§3.2 step 4): NULL every photo on a settled row or older than an
    hour. Should always touch 0 rows; the caller logs a non-zero count at ERROR."""
    cutoff = now - PHOTO_SAFETY_AGE

    async def _run() -> int:
        async with session_factory.begin() as session:
            result = await session.execute(
                sa.update(NameVideoRow)
                .where(
                    NameVideoRow.photo_bytes.is_not(None),
                    sa.or_(
                        NameVideoRow.status.in_(("done", "failed")),
                        NameVideoRow.created_at < cutoff,
                    ),
                )
                .values(photo_bytes=None)
                .execution_options(synchronize_session=False)
            )
            return rowcount_of(result)

    return await run_guarded("name_videos.clear_leaked_photos", _run)


# ---------------------------------------------------------------------------
# /forget
# ---------------------------------------------------------------------------
class NameVideoEraser:
    """``/forget``'s name-video arm (§3.2): anonymise the account's rows in one transaction.

    1. Every media row this account's requests point at expires NOW when it is ``photo_used``
       or no OTHER live account's request references it (a shared name-only video another
       customer also received is that customer's video too, and is about a name, not a
       person); its ``cache_key`` is NULLed with it so it can no longer be served.
    2. The account's requests: name, photo, cache key and account id NULLed, owner ``tg:0``,
       ``expires_at = now``, and anything not ``done`` failed with ``erased``.
    3. The account's paid-extra purchases (§10.7): name, photo and account id NULLed, owner
       ``tg:0``, an open offer lapsed; paid rows stay as anonymous receipts.

    The next retention pass deletes the files and then the rows (this arm runs in processes
    with no ``Storage``). The budget row is kept (abuse control, cards precedent).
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
        return NAME_VIDEOS_ARM

    def _now(self) -> datetime:
        return self._clock() if self._clock is not None else utc_now()

    async def erase(self, telegram_user_id: int) -> Result[None]:
        now = self._now()

        async def _run() -> None:
            mine = sa.select(NameVideoRow.media_id).where(
                NameVideoRow.telegram_user_id == telegram_user_id,
                NameVideoRow.media_id.is_not(None),
            )
            other = aliased(NameVideoRow)
            someone_else = sa.exists().where(
                other.media_id == NameVideoMediaRow.id,
                other.telegram_user_id.is_not(None),
                other.telegram_user_id != telegram_user_id,
                sa.or_(other.expires_at.is_(None), other.expires_at > now),
            )
            async with self._sessions.begin() as session:
                await session.execute(
                    sa.update(NameVideoMediaRow)
                    .where(
                        NameVideoMediaRow.id.in_(mine.scalar_subquery()),
                        sa.or_(NameVideoMediaRow.photo_used.is_(True), ~someone_else),
                    )
                    .values(expires_at=now, cache_key=None, updated_at=now)
                    .execution_options(synchronize_session=False)
                )
                await session.execute(
                    sa.update(NameVideoRow)
                    .where(NameVideoRow.telegram_user_id == telegram_user_id)
                    .values(
                        recipient_name=None,
                        photo_bytes=None,
                        cache_key=None,
                        telegram_user_id=None,
                        owner_key=ERASED_OWNER_KEY,
                        expires_at=now,
                        status=sa.case(
                            (NameVideoRow.status == "done", NameVideoRow.status),
                            else_="failed",
                        ),
                        failure_code=sa.case(
                            (NameVideoRow.status == "done", NameVideoRow.failure_code),
                            else_="erased",
                        ),
                        updated_at=now,
                    )
                    .execution_options(synchronize_session=False)
                )
                # 3. The paid-extra offers and receipts (NEW_YEAR_NAME_VIDEO_SPEC §10.7).
                await erase_purchases(session, telegram_user_id=telegram_user_id, now=now)

        return await run_guarded("name_videos.erase", _run)
