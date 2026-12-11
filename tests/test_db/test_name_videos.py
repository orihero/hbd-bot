"""``bayram.db.name_videos``: the request/media repository, the daily budget, ``/forget``.

NEW_YEAR_NAME_VIDEO_SPEC §3.1, §3.2, §7.2. SQLite through ``tests/test_db/conftest.py``; the
partial unique index, the cache-key unique index and the conditional updates run for real.
"""

from __future__ import annotations

import dataclasses
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bayram.contracts import Language, Result, is_ok
from bayram.db.models.name_video import NameVideoRow
from bayram.db.models.name_video_budget import NameVideoBudgetRow
from bayram.db.models.name_video_media import NameVideoMediaRow
from bayram.db.name_videos import (
    NameVideoEraser,
    SqlNameVideoRepo,
    SqlVideoBudget,
    clear_leaked_photos,
    delete_stale_video_budgets,
)
from bayram.lyric_budget import day_index_for
from bayram.namevideo.ports import (
    NameVideoRepo,
    NewMedia,
    NewVideo,
    StoredFile,
    VideoBudgetStore,
)
from bayram.namevideo.wire import ERASED_OWNER_KEY, cache_key

NOW = datetime(2026, 12, 20, 10, 0, tzinfo=UTC)
USER = 880_001
OTHER = 880_002
OWNER = f"tg:{USER}"
OTHER_OWNER = f"tg:{OTHER}"
NAME = "Gʻuncha"
KEY = cache_key("qorbobo", "v1", "uz", "bottom", NAME)
PHOTO = b"\xff\xd8\xff" + b"\x00" * 2048
LATER = NOW + timedelta(days=30)


def _video(
    owner: str = OWNER,
    user: int = USER,
    *,
    photo: bytes | None = None,
    key: str | None = KEY,
    day: int | None = None,
) -> NewVideo:
    return NewVideo(
        owner_key=owner,
        telegram_user_id=user,
        channel="bot",
        template_id="qorbobo",
        template_version="v1",
        lang="uz",
        ui_language=Language.UZ_LATN,
        recipient_name=NAME,
        cache_key=None if photo is not None else key,
        photo=photo,
        photo_mime="image/jpeg" if photo is not None else None,
        budget_day_index=day,
    )


def _file(media_id: UUID, name: str) -> StoredFile:
    return StoredFile(key=f"namevideos/{media_id}/{name}", sha256="a" * 64, size_bytes=10)


def _media(*, key: str | None = KEY, photo_used: bool = False) -> NewMedia:
    media_id = uuid4()
    return NewMedia(
        media_id=media_id,
        cache_key=key,
        template_id="qorbobo",
        template_version="v1",
        lang="uz",
        photo_used=photo_used,
        video=_file(media_id, "video.mp4"),
        poster=_file(media_id, "poster.jpg"),
        thumb=_file(media_id, "thumb.jpg"),
        duration_ms=27_000,
        width=720,
        height=1280,
    )


def _value[T](result: Result[T]) -> T:
    assert is_ok(result), result
    return result.value


async def _insert(repo: SqlNameVideoRepo, video: NewVideo | None = None) -> UUID:
    inserted = _value(await repo.insert(video or _video()))
    assert inserted is not None
    return inserted


async def _complete(repo: SqlNameVideoRepo, video_id: UUID, media: NewMedia) -> bool:
    assert _value(await repo.mark_rendering(video_id, NOW)) is True
    return _value(await repo.complete(video_id, media, NOW, expires_at=LATER))


def test_the_sql_stores_satisfy_the_frozen_ports(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    assert isinstance(SqlNameVideoRepo(sessions), NameVideoRepo)
    assert isinstance(SqlVideoBudget(sessions), VideoBudgetStore)


# ---------------------------------------------------------------------------
# The budget (the cards' semantics)
# ---------------------------------------------------------------------------
async def test_the_budget_is_charge_first_and_refunds_only_its_day(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    budget = SqlVideoBudget(sessions)
    today = day_index_for(NOW)

    first = _value(await budget.claim(OWNER, limit=1, now=NOW))
    second = _value(await budget.claim(OWNER, limit=1, now=NOW))
    assert (first.allowed, second.allowed, second.used) == (True, False, 2)

    assert is_ok(await budget.refund(OWNER, day_index=today - 1))
    assert _value(await budget.peek(OWNER, limit=1, now=NOW)).used == 2
    for _ in range(3):
        assert is_ok(await budget.refund(OWNER, day_index=today))
    peeked = _value(await budget.peek(OWNER, limit=1, now=NOW))
    assert (peeked.used, peeked.allowed) == (0, True)
    tomorrow = _value(await budget.peek(OWNER, limit=1, now=NOW + timedelta(days=1)))
    assert tomorrow.used == 0


async def test_stale_budget_rows_are_deleted(sessions: async_sessionmaker[AsyncSession]) -> None:
    budget = SqlVideoBudget(sessions)
    assert is_ok(await budget.claim(OWNER, limit=1, now=NOW - timedelta(days=5)))
    assert is_ok(await budget.claim(OTHER_OWNER, limit=1, now=NOW))

    assert _value(await delete_stale_video_budgets(sessions, now=NOW)) == 1


# ---------------------------------------------------------------------------
# Inserts and the in-flight guard
# ---------------------------------------------------------------------------
async def test_the_partial_index_allows_one_in_flight_video_per_owner(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    repo = SqlNameVideoRepo(sessions)
    first = await _insert(repo)

    assert _value(await repo.insert(_video())) is None
    assert _value(await repo.in_flight(OWNER)) == first
    assert _value(await repo.backlog()) == 1
    assert await _insert(repo, _video(OTHER_OWNER, OTHER)) != first
    assert _value(await repo.backlog()) == 2


async def test_insert_done_points_at_shared_media_and_extends_its_expiry(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    repo = SqlNameVideoRepo(sessions)
    first = await _insert(repo)
    media = _media()
    assert await _complete(repo, first, media) is True
    shared = _value(await repo.find_media(KEY, NOW))
    assert shared is not None

    later = LATER + timedelta(days=5)
    second = _value(await repo.insert_done(_video(OTHER_OWNER, OTHER), shared.id, NOW, later))

    assert second is not None
    row = _value(await repo.get(second))
    assert row is not None
    assert (row.status, row.media_id, row.has_photo) == ("done", shared.id, False)
    refreshed = _value(await repo.get_media(shared.id))
    assert refreshed is not None
    assert refreshed.expires_at == later
    assert _value(await repo.find_owned_done(OTHER_OWNER, KEY, NOW)) is not None


# ---------------------------------------------------------------------------
# Transitions
# ---------------------------------------------------------------------------
async def test_complete_stores_the_media_and_settles_the_request(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    repo = SqlNameVideoRepo(sessions)
    video_id = await _insert(repo)
    media = _media()

    assert await _complete(repo, video_id, media) is True

    row = _value(await repo.get(video_id))
    assert row is not None
    assert (row.status, row.media_id, row.expires_at) == ("done", media.media_id, LATER)
    stored = _value(await repo.get_media(media.media_id))
    assert stored is not None
    assert (stored.cache_key, stored.video_key) == (KEY, media.video.key)
    assert _value(await repo.in_flight(OWNER)) is None


async def test_a_cache_key_conflict_stores_the_second_render_unshared(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    repo = SqlNameVideoRepo(sessions)
    first = await _insert(repo)
    second = await _insert(repo, _video(OTHER_OWNER, OTHER))
    assert await _complete(repo, first, _media()) is True
    late = _media()

    assert await _complete(repo, second, late) is True

    stored = _value(await repo.get_media(late.media_id))
    assert stored is not None
    assert stored.cache_key is None
    row = _value(await repo.get(second))
    assert row is not None
    assert (row.status, row.media_id) == ("done", late.media_id)


async def test_complete_on_an_erased_row_rolls_the_media_back(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    repo = SqlNameVideoRepo(sessions)
    video_id = await _insert(repo)
    assert _value(await repo.mark_rendering(video_id, NOW)) is True
    assert is_ok(await NameVideoEraser(sessions, clock=lambda: NOW).erase(USER))
    media = _media()

    assert _value(await repo.complete(video_id, media, NOW, expires_at=LATER)) is False
    assert _value(await repo.get_media(media.media_id)) is None


async def test_mark_failed_settles_once_and_drops_the_photo(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    repo = SqlNameVideoRepo(sessions)
    video_id = await _insert(repo, _video(photo=PHOTO))
    assert _value(await repo.get_photo(video_id)) == (PHOTO, "image/jpeg")

    assert _value(await repo.mark_failed(video_id, "name", "too_long_for_template", NOW)) is True
    assert _value(await repo.mark_failed(video_id, "timeout", None, NOW)) is False

    row = _value(await repo.get(video_id))
    assert row is not None
    assert (row.status, row.failure_code, row.failure_reason, row.has_photo) == (
        "failed",
        "name",
        "too_long_for_template",
        True,
    )
    assert row.expires_at == NOW + timedelta(days=1)
    assert _value(await repo.get_photo(video_id)) is None


async def test_clear_photo_keeps_has_photo(sessions: async_sessionmaker[AsyncSession]) -> None:
    repo = SqlNameVideoRepo(sessions)
    video_id = await _insert(repo, _video(photo=PHOTO))

    assert is_ok(await repo.clear_photo(video_id))
    assert is_ok(await repo.clear_photo(video_id))

    assert _value(await repo.get_photo(video_id)) is None
    row = _value(await repo.get(video_id))
    assert row is not None
    assert (row.has_photo, row.cache_key) == (True, None)


async def test_claim_resend_throttles_and_set_delivered_stores_the_file_id_on_media(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    repo = SqlNameVideoRepo(sessions)
    video_id = await _insert(repo)
    media = _media()
    await _complete(repo, video_id, media)

    assert _value(await repo.claim_resend(video_id, NOW, min_gap_s=30)) is True
    assert _value(await repo.claim_resend(video_id, NOW, min_gap_s=30)) is False
    assert is_ok(await repo.set_delivered(video_id, media.media_id, "FILE-1", NOW))

    stored = _value(await repo.get_media(media.media_id))
    assert stored is not None
    assert stored.tg_video_file_id == "FILE-1"
    assert is_ok(await repo.clear_media_file_id(media.media_id))
    cleared = _value(await repo.get_media(media.media_id))
    assert cleared is not None
    assert cleared.tg_video_file_id is None


async def test_stuck_reads_rendering_and_queued_on_their_own_clocks(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    repo = SqlNameVideoRepo(sessions)
    rendering = await _insert(repo)
    queued = await _insert(repo, _video(OTHER_OWNER, OTHER))
    async with sessions.begin() as session:
        await session.execute(sa.update(NameVideoRow).values(created_at=NOW - timedelta(minutes=5)))
    assert _value(await repo.mark_rendering(rendering, NOW - timedelta(minutes=5))) is True

    found = _value(await repo.stuck(NOW, 10, queued_older_than=NOW - timedelta(minutes=10)))

    assert [row.id for row in found] == [rendering]
    both = _value(await repo.stuck(NOW, 10))
    assert {row.id for row in both} == {rendering, queued}


# ---------------------------------------------------------------------------
# Retention
# ---------------------------------------------------------------------------
async def test_expired_media_skips_media_still_referenced_by_a_live_row(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    repo = SqlNameVideoRepo(sessions)
    first = await _insert(repo)
    media = _media()
    await _complete(repo, first, media)
    shared = _value(await repo.find_media(KEY, NOW))
    assert shared is not None
    second = _value(
        await repo.insert_done(_video(OTHER_OWNER, OTHER), shared.id, NOW, LATER + timedelta(9))
    )
    assert second is not None
    async with sessions.begin() as session:
        await session.execute(
            sa.update(NameVideoMediaRow).values(expires_at=NOW - timedelta(days=1))
        )
        await session.execute(
            sa.update(NameVideoRow)
            .where(NameVideoRow.id == first)
            .values(expires_at=NOW - timedelta(days=1))
        )

    assert _value(await repo.expired_media(NOW, 10)) == []
    assert [row.id for row in _value(await repo.expired_videos(NOW, 10))] == [first]

    assert is_ok(await repo.delete_video(second))
    expired = _value(await repo.expired_media(NOW, 10))
    assert [row.id for row in expired] == [media.media_id]
    assert is_ok(await repo.delete_media(media.media_id))
    row = _value(await repo.get(first))
    assert row is not None
    assert row.media_id is None


async def test_the_photo_safety_net_clears_settled_and_old_photos_only(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    repo = SqlNameVideoRepo(sessions)
    fresh = await _insert(repo, _video(photo=PHOTO))
    old = await _insert(repo, _video(OTHER_OWNER, OTHER, photo=PHOTO))
    async with sessions.begin() as session:
        await session.execute(
            sa.update(NameVideoRow).where(NameVideoRow.id == fresh).values(created_at=NOW)
        )
        await session.execute(
            sa.update(NameVideoRow)
            .where(NameVideoRow.id == old)
            .values(created_at=NOW - timedelta(hours=2))
        )

    assert _value(await clear_leaked_photos(sessions, now=NOW)) == 1

    assert _value(await repo.get_photo(fresh)) is not None
    assert _value(await repo.get_photo(old)) is None


# ---------------------------------------------------------------------------
# /forget
# ---------------------------------------------------------------------------
async def test_the_eraser_anonymises_rows_and_expires_only_unshared_media(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    repo = SqlNameVideoRepo(sessions)
    budget = SqlVideoBudget(sessions)
    assert is_ok(await budget.claim(OWNER, limit=1, now=NOW))
    # A shared name-only video, also delivered to OTHER.
    mine = await _insert(repo)
    shared_media = _media()
    await _complete(repo, mine, shared_media)
    theirs = _value(
        await repo.insert_done(_video(OTHER_OWNER, OTHER), shared_media.media_id, NOW, LATER)
    )
    assert theirs is not None
    # A photo render that only I have.
    photo_row = await _insert(repo, _video(photo=PHOTO))
    photo_media = _media(key=None, photo_used=True)
    await _complete(repo, photo_row, photo_media)
    # And one still in flight, with its photo.
    in_flight = await _insert(repo, _video(photo=PHOTO))

    assert is_ok(await NameVideoEraser(sessions, clock=lambda: NOW).erase(USER))
    assert is_ok(await NameVideoEraser(sessions, clock=lambda: NOW).erase(USER))

    async with sessions() as session:
        rows = (
            await session.scalars(
                sa.select(NameVideoRow).where(NameVideoRow.id.in_([mine, photo_row, in_flight]))
            )
        ).all()
        for row in rows:
            await session.refresh(row, ["photo_bytes"])
            assert row.recipient_name is None
            assert row.telegram_user_id is None
            assert row.cache_key is None
            assert row.photo_bytes is None
            assert row.owner_key == ERASED_OWNER_KEY
            assert row.expires_at == NOW
        statuses = {row.id: (row.status, row.failure_code) for row in rows}
        budget_row = await session.get(NameVideoBudgetRow, OWNER)
    assert statuses[in_flight] == ("failed", "erased")
    assert statuses[mine] == ("done", None)
    shared = _value(await repo.get_media(shared_media.media_id))
    photo = _value(await repo.get_media(photo_media.media_id))
    assert shared is not None
    assert photo is not None
    assert shared.expires_at == LATER  # OTHER's delivered video too
    assert (photo.expires_at, photo.cache_key) == (NOW, None)
    other = _value(await repo.get(theirs))
    assert other is not None
    assert other.recipient_name == NAME
    assert budget_row is not None  # abuse control, kept


async def test_an_erased_row_cannot_be_rendered(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    repo = SqlNameVideoRepo(sessions)
    video_id = await _insert(repo)
    assert is_ok(await NameVideoEraser(sessions, clock=lambda: NOW).erase(USER))

    assert _value(await repo.mark_rendering(video_id, NOW)) is False
    assert _value(await repo.mark_failed(video_id, "timeout", None, NOW)) is False
    row = _value(await repo.get(video_id))
    assert row is not None
    assert dataclasses.astuple(row)[0] == video_id
    assert (row.status, row.failure_code) == ("failed", "erased")


async def test_own_resend_never_serves_an_unshareable_render(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    """§2.8 step 6 / §2.9: a render stored unshared (TTS fallback, display mismatch) keeps the
    request row's key, but must not be served again to its owner either."""
    repo = SqlNameVideoRepo(sessions)
    video_id = await _insert(repo)
    assert await _complete(repo, video_id, _media(key=None)) is True

    assert _value(await repo.find_owned_done(OWNER, KEY, NOW)) is None
    assert _value(await repo.find_media(KEY, NOW)) is None

    shared_id = await _insert(repo)
    assert await _complete(repo, shared_id, _media()) is True
    found = _value(await repo.find_owned_done(OWNER, KEY, NOW))
    assert found is not None
    assert found.id == shared_id


async def test_failed_cache_lookups_never_log_the_cache_key(
    sessions: async_sessionmaker[AsyncSession], caplog: Any
) -> None:
    """§3.2: the cache key is a dictionary-recoverable hash of the name; a SQLAlchemy error
    stringifies WITH its bound parameters, so both lookups re-raise a sanitised error."""
    import logging

    from bayram.contracts import Err
    from bayram.errors import StorageError
    from bayram.logging import JsonFormatter

    caplog.set_level(logging.DEBUG, logger="bayram")
    repo = SqlNameVideoRepo(sessions)
    async with sessions.begin() as session:
        await session.execute(sa.text("ALTER TABLE name_videos RENAME TO name_videos_gone"))
        await session.execute(
            sa.text("ALTER TABLE name_video_media RENAME TO name_video_media_gone")
        )
    try:
        owned = await repo.find_owned_done(OWNER, KEY, NOW)
        media = await repo.find_media(KEY, NOW)
    finally:
        async with sessions.begin() as session:
            await session.execute(sa.text("ALTER TABLE name_videos_gone RENAME TO name_videos"))
            await session.execute(
                sa.text("ALTER TABLE name_video_media_gone RENAME TO name_video_media")
            )

    for outcome in (owned, media):
        assert isinstance(outcome, Err)
        assert isinstance(outcome.error, StorageError)
        assert outcome.error.__cause__ is None
        assert KEY not in str(outcome.error.to_log_dict())
    rendered = " ".join(JsonFormatter().format(record) for record in caplog.records)
    assert caplog.records
    assert KEY not in rendered
    assert OWNER not in rendered
