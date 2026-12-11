"""The name-video leg of the hourly retention job (NEW_YEAR_NAME_VIDEO_SPEC §3.2, §7.2).

A real container on SQLite with real local storage: the reaper fails and refunds stuck rows,
request rows go at expiry, media goes only when no live row points at it (files first, then the
row; a failed delete keeps the row), the photo safety net, stale budgets, scratch and the TTS
cache.
"""

from __future__ import annotations

import dataclasses
import os
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
import sqlalchemy as sa
from aiogram import Bot

from bayram.config import Settings
from bayram.contracts import Language, Result, err, is_ok
from bayram.db.models.name_video import NameVideoRow
from bayram.db.models.name_video_media import NameVideoMediaRow
from bayram.errors import StorageError
from bayram.namevideo.ports import NewMedia, NewVideo, StoredFile
from bayram.runtime.container import AppContainer, build_container
from bayram.runtime.retention_job import (
    reap_stuck_name_videos,
    run_retention_sweep,
    sweep_name_videos,
    sweep_tts_cache,
)
from bayram.storage import LocalFileStorage, namevideo_key
from tests.test_bot.conftest import RecordingSession

USER = 556_001
NOW = datetime.now(UTC)
NAME = "Anvar"


def _settings(tmp_path: Path, **overrides: Any) -> Settings:
    return Settings(
        _env_file=None,
        telegram_bot_token="123456:test-token-value-for-unit-tests-only",
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'retention-videos.db'}",
        elevenlabs_api_key="k",
        llm_api_key="k",
        **overrides,
    )


@pytest.fixture
async def container(tmp_path: Path) -> AsyncIterator[AppContainer]:
    built = await build_container(
        _settings(tmp_path), data_root=tmp_path / "var", with_providers=False
    )
    yield built
    await built.aclose()


class UndeletableStorage(LocalFileStorage):
    async def delete(self, key: str) -> Result[None]:
        return err(StorageError("delete refused", context={"key": key}))


async def _insert(
    container: AppContainer,
    user: int = USER,
    *,
    budget_day: int | None = None,
    photo: bytes | None = None,
    channel: str = "web",
) -> UUID:
    assert container.namevideo_repo is not None
    inserted = await container.namevideo_repo.insert(
        NewVideo(
            owner_key=f"tg:{user}",
            telegram_user_id=user,
            channel=channel,  # type: ignore[arg-type]
            template_id="qorbobo",
            template_version="v1",
            lang="uz",
            ui_language=Language.UZ_LATN,
            recipient_name=NAME,
            cache_key=None if photo is not None else f"key-{user}",
            photo=photo,
            photo_mime="image/jpeg" if photo is not None else None,
            budget_day_index=budget_day,
        )
    )
    assert is_ok(inserted)
    assert inserted.value is not None
    return inserted.value


async def _done(container: AppContainer, user: int = USER) -> tuple[UUID, UUID]:
    """A done video whose three files exist in storage. Returns ``(video_id, media_id)``."""
    repo = container.namevideo_repo
    assert repo is not None
    video_id = await _insert(container, user)
    assert is_ok(await repo.mark_rendering(video_id, NOW))
    media_id = uuid4()
    files: dict[str, StoredFile] = {}
    for filename in ("video.mp4", "poster.jpg", "thumb.jpg"):
        put = await container.storage.put(
            namevideo_key(media_id, filename), b"x", content_type="video/mp4"
        )
        assert is_ok(put)
        files[filename] = StoredFile(put.value.key, put.value.sha256, put.value.size_bytes)
    media = NewMedia(
        media_id=media_id,
        cache_key=None,
        template_id="qorbobo",
        template_version="v1",
        lang="uz",
        photo_used=False,
        video=files["video.mp4"],
        poster=files["poster.jpg"],
        thumb=files["thumb.jpg"],
        duration_ms=27_000,
        width=720,
        height=1280,
    )
    completed = await repo.complete(video_id, media, NOW, expires_at=NOW + timedelta(days=30))
    assert is_ok(completed) and completed.value is True
    return video_id, media_id


async def _expire(container: AppContainer, video_id: UUID, media_id: UUID | None) -> None:
    past = NOW - timedelta(days=1)
    async with container.require_session_factory().begin() as session:
        await session.execute(
            sa.update(NameVideoRow).where(NameVideoRow.id == video_id).values(expires_at=past)
        )
        if media_id is not None:
            await session.execute(
                sa.update(NameVideoMediaRow)
                .where(NameVideoMediaRow.id == media_id)
                .values(expires_at=past)
            )


async def _age(container: AppContainer, video_id: UUID, by: timedelta) -> None:
    async with container.require_session_factory().begin() as session:
        await session.execute(
            sa.update(NameVideoRow).where(NameVideoRow.id == video_id).values(created_at=NOW - by)
        )


async def _used(container: AppContainer, user: int = USER) -> int:
    assert container.namevideo_budget is not None
    peeked = await container.namevideo_budget.peek(f"tg:{user}", limit=5, now=NOW)
    assert is_ok(peeked)
    return peeked.value.used


async def test_the_reaper_fails_and_refunds_a_stuck_video_once(container: AppContainer) -> None:
    assert container.namevideo_budget is not None
    verdict = await container.namevideo_budget.claim(f"tg:{USER}", limit=5, now=NOW)
    assert is_ok(verdict)
    video_id = await _insert(container, budget_day=verdict.value.day_index)
    await _age(container, video_id, timedelta(minutes=30))

    assert await reap_stuck_name_videos(container, now=NOW) == 1
    assert await reap_stuck_name_videos(container, now=NOW) == 0

    assert container.namevideo_repo is not None
    row = (await container.namevideo_repo.get(video_id)).value  # type: ignore[union-attr]
    assert row is not None
    assert (row.status, row.failure_code) == ("failed", "timeout")
    assert await _used(container) == 0


async def test_a_fresh_queued_video_survives_the_boot_reaper_but_rendering_does_not(
    container: AppContainer, bot: Bot, session: RecordingSession
) -> None:
    assert container.namevideo_repo is not None
    queued = await _insert(container, USER, channel="bot")
    rendering = await _insert(container, USER + 1, channel="bot")
    assert is_ok(await container.namevideo_repo.mark_rendering(rendering, NOW))

    later = datetime.now(UTC) + timedelta(seconds=1)
    assert await reap_stuck_name_videos(container, now=later, bot=bot, at_boot=True) == 1

    still = (await container.namevideo_repo.get(queued)).value  # type: ignore[union-attr]
    assert still is not None
    assert still.status == "queued"
    assert session.named("SendMessage")


async def test_an_expired_request_row_is_deleted_and_unreferenced_media_loses_files_then_row(
    container: AppContainer,
) -> None:
    video_id, media_id = await _done(container)
    await _expire(container, video_id, media_id)

    summary = await sweep_name_videos(container, now=NOW)

    assert summary["error"] is None
    assert (summary["videos_purged"], summary["media_purged"]) == (1, 1)
    assert summary["namevideo_files_deleted"] == 3
    assert container.namevideo_repo is not None
    assert (await container.namevideo_repo.get_media(media_id)).value is None  # type: ignore[union-attr]
    stored = await container.storage.get(namevideo_key(media_id, "video.mp4"))
    assert not is_ok(stored)


async def test_expired_media_still_referenced_by_a_live_row_stays(
    container: AppContainer,
) -> None:
    video_id, media_id = await _done(container)
    await _expire(container, video_id, None)
    async with container.require_session_factory().begin() as session:
        await session.execute(
            sa.update(NameVideoMediaRow).values(expires_at=NOW - timedelta(days=1))
        )
        await session.execute(
            sa.update(NameVideoRow)
            .where(NameVideoRow.id == video_id)
            .values(expires_at=NOW + timedelta(days=1))
        )

    summary = await sweep_name_videos(container, now=NOW)

    assert summary["media_purged"] == 0
    assert container.namevideo_repo is not None
    assert (await container.namevideo_repo.get_media(media_id)).value is not None  # type: ignore[union-attr]


async def test_a_failed_file_delete_keeps_the_media_row(container: AppContainer) -> None:
    video_id, media_id = await _done(container)
    await _expire(container, video_id, media_id)
    assert isinstance(container.storage, LocalFileStorage)
    stuck = dataclasses.replace(container, storage=UndeletableStorage(container.storage.root))

    summary = await sweep_name_videos(stuck, now=NOW)

    assert (summary["media_purged"], summary["namevideo_files_pending"]) == (0, 1)
    assert container.namevideo_repo is not None
    assert (await container.namevideo_repo.get_media(media_id)).value is not None  # type: ignore[union-attr]


async def test_the_photo_safety_net_budgets_and_scratch(container: AppContainer) -> None:
    # A settled row still holding its photo: only a bug leaves one (a queued one this old is
    # the reaper's, whose mark_failed drops the photo itself).
    leaked = await _insert(container, photo=b"\xff\xd8\xff" + b"\x00" * 2048)
    async with container.require_session_factory().begin() as session:
        await session.execute(
            sa.update(NameVideoRow).where(NameVideoRow.id == leaked).values(status="done")
        )
    assert container.namevideo_budget is not None
    assert is_ok(
        await container.namevideo_budget.claim("tg:9", limit=1, now=NOW - timedelta(days=5))
    )
    scratch = container.workspace_root / "namevideo"
    (scratch / "old").mkdir(parents=True)
    (scratch / "new").mkdir()
    os.utime(scratch / "old", (0, 0))

    summary = await sweep_name_videos(container, now=NOW)

    assert summary["photos_cleared"] == 1
    assert summary["budgets_deleted"] == 1
    assert summary["scratch_removed"] == 1
    assert sorted(p.name for p in scratch.iterdir()) == ["new"]
    assert container.namevideo_repo is not None
    assert (await container.namevideo_repo.get_photo(leaked)).value is None  # type: ignore[union-attr]


async def test_the_tts_cache_sweep_is_off_by_default_and_needs_a_render_root(
    tmp_path: Path,
) -> None:
    root = tmp_path / "root"
    clips = root / "tts-cache" / "uz"
    clips.mkdir(parents=True)
    old = clips / "old.wav"
    old.write_bytes(b"w")
    os.utime(old, (0, 0))
    (clips / "new.wav").write_bytes(b"w")

    off = _settings(tmp_path, namevideo_root=str(root))
    on = _settings(tmp_path, namevideo_root=str(root), namevideo_tts_cache_days=7)
    assert await sweep_tts_cache(off, now=NOW) == 0
    assert await sweep_tts_cache(on, now=NOW) == 0  # no masters/: not a render root
    (root / "masters").mkdir()
    assert await sweep_tts_cache(on, now=NOW) == 1
    assert sorted(p.name for p in clips.iterdir()) == ["new.wav"]


async def test_the_hourly_job_runs_the_name_video_pass(container: AppContainer) -> None:
    summary = await run_retention_sweep({"container": container})

    assert "namevideo" in summary
    assert summary["namevideo"]["error"] is None
