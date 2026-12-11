"""``bayram.runtime.namevideo_job``: render, store, record and deliver one name video.

NEW_YEAR_NAME_VIDEO_SPEC §2.8, §7.2. A real container on SQLite (real repository, budget and
local storage), a fake asset root, a FAKE render child (the ``spawn`` seam writes what the real
child would) and a recording Telegram session.
"""

from __future__ import annotations

import asyncio
import dataclasses
import json
import logging
from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast
from uuid import UUID

import pytest
from aiogram import Bot
from aiogram.exceptions import TelegramForbiddenError
from aiogram.methods import EditMessageText, SendVideo
from aiogram.types import BufferedInputFile
from arq.worker import Function

from bayram.config import Settings
from bayram.contracts import Language, is_ok
from bayram.namevideo.catalogue import CATALOGUE
from bayram.namevideo.policy import name_video_job_timeout_s
from bayram.namevideo.ports import NewPurchase, NewVideo, VideoRow
from bayram.namevideo.render_spec import RenderResult, encode_result
from bayram.namevideo.wire import (
    NAME_VIDEO_JOB_NAME,
    VideoJobPayload,
    cache_key,
    encode_job_payload,
    purchase_key,
)
from bayram.runtime import namevideo_job
from bayram.runtime.container import AppContainer, build_container
from bayram.runtime.jobs import build_kit_worker_settings
from bayram.runtime.namevideo_job import (
    build_child_env,
    render_name_video,
    sweep_namevideo_scratch,
)
from bayram.runtime.newyear_job import NEWYEAR_HOST_OK_CTX_KEY
from tests.test_bot.conftest import RecordingSession
from tests.test_namevideo.fake_root import write_root

USER = 1_000_888
OWNER = f"tg:{USER}"
NAME = "Gʻuncha"
TEMPLATE = CATALOGUE[0]
PROGRESS_ID = 41
KEY = cache_key(TEMPLATE.id, "v1", "uz", TEMPLATE.cta_position, NAME)
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 4096


def _settings(tmp_path: Path, **overrides: Any) -> Settings:
    root = write_root(tmp_path / "assets", {TEMPLATE.id: {"languages": ["uz", "ru"]}})
    return Settings(
        _env_file=None,
        telegram_bot_token="123456:test-token-value-for-unit-tests-only",
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'videos.db'}",
        elevenlabs_api_key="k",
        llm_api_key="k",
        namevideo_enabled=True,
        namevideo_root=str(root),
        **overrides,
    )


@pytest.fixture
async def container(tmp_path: Path) -> AsyncIterator[AppContainer]:
    built = await build_container(
        _settings(tmp_path), data_root=tmp_path / "var", with_providers=False
    )
    yield built
    await built.aclose()


def _result(**overrides: Any) -> RenderResult:
    values: dict[str, Any] = {
        "photo_used": False,
        "duration_ms": 27_400,
        "width": 720,
        "height": 1280,
        "engine_key": "engine-key",
        "display_matches": True,
        "tts_probe": True,
        "tts_calls": 1,
        "tts_fallbacks": 0,
    }
    values.update(overrides)
    return RenderResult(**values)


class FakeProc:
    def __init__(
        self,
        argv: tuple[str, ...],
        *,
        returncode: int,
        stderr: bytes,
        hang: bool,
        result: RenderResult,
    ) -> None:
        self.argv = argv
        self.pid = 4343
        self.returncode: int | None = None
        self._code = returncode
        self._stderr = stderr
        self._hang = hang
        self._result = result
        self.waited = False

    async def communicate(self) -> tuple[bytes, bytes]:
        if self._hang:
            await asyncio.sleep(3600)
        out = Path(self.argv[self.argv.index("--out") + 1])
        if self._code == 0:
            out.mkdir(parents=True, exist_ok=True)
            (out / "video.mp4").write_bytes(b"mp4-bytes")
            (out / "poster.jpg").write_bytes(b"poster-bytes")
            (out / "thumb.jpg").write_bytes(b"thumb-bytes")
            (out / "result.json").write_text(encode_result(self._result), encoding="utf-8")
        self.returncode = self._code
        return b"", self._stderr

    async def wait(self) -> int:
        self.waited = True
        self.returncode = -9
        return -9


@dataclasses.dataclass
class Spawner:
    returncode: int = 0
    stderr: bytes = b""
    hang: bool = False
    result: RenderResult = dataclasses.field(default_factory=_result)
    calls: list[tuple[str, ...]] = dataclasses.field(default_factory=list)
    envs: list[dict[str, str]] = dataclasses.field(default_factory=list)
    procs: list[FakeProc] = dataclasses.field(default_factory=list)
    seen_spec: dict[str, Any] = dataclasses.field(default_factory=dict)
    seen_photo: bytes | None = None
    spec_path: Path | None = None
    on_spawn: Callable[[], Any] | None = None

    async def __call__(self, *argv: str, **kwargs: Any) -> asyncio.subprocess.Process:
        assert kwargs["start_new_session"] is True
        self.calls.append(argv)
        self.envs.append(kwargs["env"])
        self.spec_path = Path(argv[argv.index("--spec") + 1])
        self.seen_spec = json.loads(self.spec_path.read_text(encoding="utf-8"))
        if self.seen_spec["photo_file"]:
            self.seen_photo = (self.spec_path.parent / self.seen_spec["photo_file"]).read_bytes()
        if self.on_spawn is not None:
            outcome = self.on_spawn()
            if asyncio.iscoroutine(outcome):
                await outcome
        proc = FakeProc(
            argv,
            returncode=self.returncode,
            stderr=self.stderr,
            hang=self.hang,
            result=self.result,
        )
        self.procs.append(proc)
        return cast("asyncio.subprocess.Process", proc)


def _ctx(container: AppContainer, bot: Bot | None, *, host_ok: bool = True) -> dict[str, Any]:
    return {"container": container, "bot": bot, NEWYEAR_HOST_OK_CTX_KEY: host_ok}


async def _queued(
    container: AppContainer, *, photo: bytes | None = None, lang: str = "uz"
) -> VideoRow:
    """A queued video whose budget claim was made, as ``request_video`` leaves it."""
    assert container.namevideo_repo is not None
    assert container.namevideo_budget is not None
    verdict = await container.namevideo_budget.claim(OWNER, limit=5, now=datetime.now(UTC))
    assert is_ok(verdict)
    inserted = await container.namevideo_repo.insert(
        NewVideo(
            owner_key=OWNER,
            telegram_user_id=USER,
            channel="bot",
            template_id=TEMPLATE.id,
            template_version="v1",
            lang=lang,
            ui_language=Language.UZ_LATN,
            recipient_name=NAME,
            cache_key=None if photo is not None else KEY,
            photo=photo,
            photo_mime="image/jpeg" if photo is not None else None,
            budget_day_index=verdict.value.day_index,
        )
    )
    assert is_ok(inserted)
    assert inserted.value is not None
    return await _row(container, inserted.value)


async def _row(container: AppContainer, video_id: UUID) -> VideoRow:
    assert container.namevideo_repo is not None
    loaded = await container.namevideo_repo.get(video_id)
    assert is_ok(loaded)
    assert loaded.value is not None
    return loaded.value


async def _photo(container: AppContainer, video_id: UUID) -> object:
    assert container.namevideo_repo is not None
    loaded = await container.namevideo_repo.get_photo(video_id)
    assert is_ok(loaded)
    return loaded.value


async def _used(container: AppContainer) -> int:
    assert container.namevideo_budget is not None
    peeked = await container.namevideo_budget.peek(OWNER, limit=5, now=datetime.now(UTC))
    assert is_ok(peeked)
    return peeked.value.used


def _payload(video_id: UUID, *, deliver: bool = True) -> dict[str, Any]:
    return encode_job_payload(
        VideoJobPayload(
            video_id=video_id,
            deliver_chat_id=USER if deliver else None,
            progress_message_id=PROGRESS_ID if deliver else None,
        )
    )


def _log_dump(caplog: pytest.LogCaptureFixture) -> str:
    return " ".join(f"{r.getMessage()} {r.__dict__}" for r in caplog.records)


# ---------------------------------------------------------------------------
# The happy path
# ---------------------------------------------------------------------------
async def test_a_queued_video_is_rendered_stored_shared_and_delivered(
    container: AppContainer, bot: Bot, session: RecordingSession, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger="bayram")
    row = await _queued(container)
    spawn = Spawner()

    result = await render_name_video(_ctx(container, bot), _payload(row.id), spawn=spawn)

    assert result == {"videoId": str(row.id), "status": "done"}
    done = await _row(container, row.id)
    assert done.status == "done"
    assert done.media_id is not None
    assert done.delivered_at is not None
    assert await _used(container) == 1
    assert container.namevideo_repo is not None
    media = (await container.namevideo_repo.get_media(done.media_id)).value  # type: ignore[union-attr]
    assert media is not None
    assert media.cache_key == KEY  # shareable: no photo, display matched, spoken
    assert media.video_key == f"namevideos/{media.id}/video.mp4"
    stored = await container.storage.get(media.poster_key)
    assert is_ok(stored)
    assert stored.value == b"poster-bytes"
    # the spec: in a file, not on argv; the scratch dir is gone afterwards
    (argv,) = spawn.calls
    assert argv[1:3] == ("-m", "bayram.namevideo.render_child")
    assert NAME not in " ".join(argv)
    assert spawn.seen_spec["name"] == NAME
    assert spawn.seen_spec["photo_file"] is None
    assert spawn.seen_spec["cta_position"] == TEMPLATE.cta_position
    assert spawn.spec_path is not None
    assert spawn.spec_path.parent == container.workspace_root / "namevideo" / str(row.id)
    assert not spawn.spec_path.parent.exists()
    # the child env is built from scratch
    (env,) = spawn.envs
    assert "BAYRAM_TELEGRAM_BOT_TOKEN" not in env
    assert "BAYRAM_DATABASE_URL" not in env
    assert env["OMP_NUM_THREADS"] == "1"
    # delivered by upload, then the after-line
    sent = session.last_named("SendVideo")
    assert isinstance(sent, SendVideo)
    assert isinstance(sent.video, BufferedInputFile)
    assert sent.video.data == b"mp4-bytes"
    assert (sent.width, sent.height, sent.duration, sent.supports_streaming) == (
        720,
        1280,
        27,
        True,
    )
    assert "DeleteMessage" in session.call_names
    # no log carries the name or the key
    dump = _log_dump(caplog)
    assert NAME not in dump
    assert KEY not in dump


@pytest.mark.parametrize(
    "result",
    [
        _result(display_matches=False),
        _result(tts_probe=False),
        _result(tts_fallbacks=1),
    ],
)
async def test_an_unshareable_render_is_stored_without_a_cache_key(
    container: AppContainer, result: RenderResult
) -> None:
    row = await _queued(container)

    outcome = await render_name_video(
        _ctx(container, None), _payload(row.id, deliver=False), spawn=Spawner(result=result)
    )

    assert outcome["status"] == "done"
    done = await _row(container, row.id)
    assert container.namevideo_repo is not None
    assert done.media_id is not None
    media = (await container.namevideo_repo.get_media(done.media_id)).value  # type: ignore[union-attr]
    assert media is not None
    assert media.cache_key is None
    # ... and is never served again, not even to its owner (§2.8 step 6): the request row
    # still carries the key, so the own-resend lookup must check the media's key too.
    owned = await container.namevideo_repo.find_owned_done(OWNER, KEY, datetime.now(UTC))
    assert is_ok(owned)
    assert owned.value is None


async def test_the_photo_leaves_the_database_before_the_child_starts(
    container: AppContainer,
) -> None:
    row = await _queued(container, photo=JPEG)
    seen_in_db: list[object] = []
    spawn = Spawner(result=_result(photo_used=True))
    spawn.on_spawn = lambda: _record(seen_in_db, container, row.id)

    outcome = await render_name_video(
        _ctx(container, None), _payload(row.id, deliver=False), spawn=spawn
    )

    assert outcome["status"] == "done"
    assert spawn.seen_photo == JPEG
    assert spawn.seen_spec["photo_file"] == "photo.jpg"
    assert seen_in_db == [None]
    assert await _photo(container, row.id) is None


async def _record(into: list[object], container: AppContainer, video_id: UUID) -> None:
    into.append(await _photo(container, video_id))


async def test_rendering_is_set_only_once_the_shared_slot_is_held(
    container: AppContainer,
) -> None:
    row = await _queued(container)
    slots = container.card_slots
    assert slots is not None
    await slots.acquire()

    task = asyncio.create_task(
        render_name_video(_ctx(container, None), _payload(row.id, deliver=False), spawn=Spawner())
    )
    await asyncio.sleep(0.05)
    waiting = (await _row(container, row.id)).status
    slots.release()
    result = await task

    assert waiting == "queued"
    assert result["status"] == "done"
    assert not slots.locked()


# ---------------------------------------------------------------------------
# The failure path
# ---------------------------------------------------------------------------
async def test_a_slot_wait_timeout_fails_refunds_and_tells_the_customer(
    container: AppContainer, bot: Bot, session: RecordingSession
) -> None:
    container = dataclasses.replace(
        container,
        settings=container.settings.model_copy(update={"namevideo_slot_wait_s": 0.05}),
    )
    row = await _queued(container)
    assert container.card_slots is not None
    await container.card_slots.acquire()
    spawn = Spawner()
    try:
        result = await render_name_video(_ctx(container, bot), _payload(row.id), spawn=spawn)
    finally:
        container.card_slots.release()

    assert result["status"] == "failed"
    failed = await _row(container, row.id)
    assert (failed.status, failed.failure_code) == ("failed", "timeout")
    assert spawn.calls == []
    assert await _used(container) == 0
    assert isinstance(session.last_named("EditMessageText"), EditMessageText)


@pytest.mark.parametrize(
    ("stderr", "code", "reason"),
    [
        (b"refused name too_long_for_template", "name", "too_long_for_template"),
        (b"refused photo no_face", "photo", "no_face"),
        (b"version qorbobo VersionMismatch", "unavailable", None),
        (b"render - ValueError", "render", None),
        (b"Traceback (most recent call last):\n  boom", "render", None),
    ],
)
async def test_a_failing_child_is_mapped_and_refunded(
    container: AppContainer, stderr: bytes, code: str, reason: str | None
) -> None:
    row = await _queued(container)

    result = await render_name_video(
        _ctx(container, None),
        _payload(row.id, deliver=False),
        spawn=Spawner(returncode=2, stderr=stderr),
    )

    assert result["status"] == "failed"
    failed = await _row(container, row.id)
    assert (failed.status, failed.failure_code, failed.failure_reason) == ("failed", code, reason)
    assert await _used(container) == 0
    assert not (container.workspace_root / "namevideo" / str(row.id)).exists()


async def test_a_language_the_worker_no_longer_offers_is_unavailable(
    container: AppContainer,
) -> None:
    row = await _queued(container, lang="en")
    spawn = Spawner()

    result = await render_name_video(
        _ctx(container, None), _payload(row.id, deliver=False), spawn=spawn
    )

    assert result["status"] == "failed"
    assert (await _row(container, row.id)).failure_code == "unavailable"
    assert spawn.calls == []
    assert await _used(container) == 0


async def test_a_failed_host_probe_disables(container: AppContainer) -> None:
    row = await _queued(container)

    result = await render_name_video(
        _ctx(container, None, host_ok=False), _payload(row.id, deliver=False), spawn=Spawner()
    )

    assert result["status"] == "failed"
    assert (await _row(container, row.id)).failure_code == "disabled"


async def test_a_photo_cleared_while_queued_is_never_rendered_without_the_face(
    container: AppContainer,
) -> None:
    row = await _queued(container, photo=JPEG)
    assert container.namevideo_repo is not None
    assert is_ok(await container.namevideo_repo.clear_photo(row.id))
    spawn = Spawner()

    await render_name_video(_ctx(container, None), _payload(row.id, deliver=False), spawn=spawn)

    failed = await _row(container, row.id)
    assert (failed.failure_code, failed.failure_reason) == ("photo", "expired")
    assert spawn.calls == []


async def test_an_erasure_mid_render_discards_the_files_and_refunds_nothing(
    container: AppContainer, monkeypatch: pytest.MonkeyPatch
) -> None:
    row = await _queued(container)
    deleted: list[str] = []
    real_delete = container.storage.delete

    async def spy(key: str) -> Any:
        deleted.append(key)
        return await real_delete(key)

    monkeypatch.setattr(container.storage, "delete", spy)
    assert container.namevideo_repo is not None
    repo = container.namevideo_repo

    async def erase() -> None:
        from bayram.db.name_videos import NameVideoEraser

        assert is_ok(await NameVideoEraser(container.require_session_factory()).erase(USER))

    result = await render_name_video(
        _ctx(container, None), _payload(row.id, deliver=False), spawn=Spawner(on_spawn=erase)
    )

    assert result["status"] == "gone"
    assert len(deleted) == 3
    loaded = await repo.get(row.id)
    assert is_ok(loaded)
    assert loaded.value is not None
    assert (loaded.value.status, loaded.value.failure_code) == ("failed", "erased")
    assert await _used(container) == 1  # erased, not refunded


async def test_a_cancelled_job_kills_the_group_fails_with_timeout_and_returns_the_slot(
    container: AppContainer, bot: Bot, monkeypatch: pytest.MonkeyPatch
) -> None:
    killed: list[int] = []
    monkeypatch.setattr(namevideo_job, "_kill_group", killed.append)
    row = await _queued(container)
    spawn = Spawner(hang=True)
    task = asyncio.create_task(
        render_name_video(_ctx(container, bot), _payload(row.id), spawn=spawn)
    )
    for _ in range(200):
        await asyncio.sleep(0.01)
        if spawn.procs:
            break
    assert spawn.procs

    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert killed == [4343]
    assert spawn.procs[0].waited
    failed = await _row(container, row.id)
    assert (failed.status, failed.failure_code) == ("failed", "timeout")
    assert await _used(container) == 0
    assert container.card_slots is not None
    assert not container.card_slots.locked()


# ---------------------------------------------------------------------------
# Delivery
# ---------------------------------------------------------------------------
async def test_a_delivery_error_never_changes_the_status(
    container: AppContainer, bot: Bot, session: RecordingSession
) -> None:
    session.failures["SendVideo"] = TelegramForbiddenError(
        method=SendVideo(chat_id=USER, video="x"),
        message="Forbidden: bot was blocked by the user",
    )
    row = await _queued(container)

    result = await render_name_video(_ctx(container, bot), _payload(row.id), spawn=Spawner())

    assert result["status"] == "done"
    done = await _row(container, row.id)
    assert (done.status, done.delivery_error, done.delivered_at) == ("done", "blocked", None)
    assert await _used(container) == 1


async def test_a_done_row_is_delivered_without_rendering(
    container: AppContainer, bot: Bot, session: RecordingSession
) -> None:
    row = await _queued(container)
    await render_name_video(_ctx(container, None), _payload(row.id, deliver=False), spawn=Spawner())
    spawn = Spawner()

    result = await render_name_video(_ctx(container, bot), _payload(row.id), spawn=spawn)

    assert result["status"] == "done"
    assert spawn.calls == []
    assert session.named("SendVideo")


async def test_switched_off_a_done_row_is_not_delivered(
    container: AppContainer, bot: Bot, session: RecordingSession
) -> None:
    """§2.13: a delivery queued before the switch flipped uploads nothing."""
    row = await _queued(container)
    await render_name_video(_ctx(container, None), _payload(row.id, deliver=False), spawn=Spawner())

    result = await render_name_video(
        _ctx(container, bot, host_ok=False), _payload(row.id), spawn=Spawner()
    )

    assert result["status"] == "disabled"
    assert not session.named("SendVideo")
    done = await _row(container, row.id)
    assert (done.status, done.delivery_error, done.delivered_at) == ("done", "disabled", None)


# ---------------------------------------------------------------------------
# Wiring, env, scratch
# ---------------------------------------------------------------------------
def test_the_job_is_registered_with_one_try_and_the_derived_timeout(tmp_path: Path) -> None:
    settings = _settings(tmp_path)

    async def dependencies() -> dict[str, Any]:
        return {}

    worker = build_kit_worker_settings(settings=settings, build_dependencies=dependencies)
    entries = [
        f for f in worker.functions if isinstance(f, Function) and f.name == NAME_VIDEO_JOB_NAME
    ]
    (entry,) = entries
    assert entry.coroutine is render_name_video
    assert entry.max_tries == 1
    assert entry.timeout_s == name_video_job_timeout_s(settings) == 480
    assert entry.keep_result_s == 60


def test_the_child_env_carries_only_what_the_child_needs(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    ffmpeg = tmp_path / "ff" / "bin" / "ffmpeg"
    ffmpeg.parent.mkdir(parents=True)
    ffmpeg.write_text("#!/bin/sh\n")
    ffmpeg.chmod(0o755)
    settings = _settings(tmp_path, ffmpeg_binary=str(ffmpeg))
    parent = {"PATH": "/usr/bin", "BAYRAM_TELEGRAM_BOT_TOKEN": "secret", "HOME": "/h"}

    env = build_child_env(settings, root=tmp_path, tmpdir=tmp_path / "t", parent_env=parent)

    assert env["PATH"].split(":") == [str(ffmpeg.parent), "/usr/bin"]
    assert env["TMPDIR"] == str(tmp_path / "t")
    assert env["BAYRAM_NEWYEAR_ROOT"] == str(tmp_path)
    assert "BAYRAM_TELEGRAM_BOT_TOKEN" not in env
    assert env["HOME"] == "/h"
    assert set(env) <= {
        "PATH",
        "LANG",
        "LC_ALL",
        "TMPDIR",
        "PYTHONDONTWRITEBYTECODE",
        "OMP_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "BAYRAM_NEWYEAR_ROOT",
        "HOME",
        "BAYRAM_GEMINI_TTS_API_KEYS",
        "BAYRAM_GEMINI_API_KEY",
    }
    assert "secret" not in _log_dump(caplog)


async def test_the_scratch_sweep_removes_only_old_dirs(tmp_path: Path) -> None:
    root = tmp_path / "namevideo"
    (root / "old").mkdir(parents=True)
    (root / "new").mkdir()
    import os

    os.utime(root / "old", (0, 0))

    removed = await sweep_namevideo_scratch(tmp_path, now=datetime.now(UTC))

    assert removed == 1
    assert sorted(p.name for p in root.iterdir()) == ["new"]
    assert await sweep_namevideo_scratch(tmp_path, now=datetime.now(UTC), max_age=None) == 1


async def test_a_failed_paid_video_gives_its_payment_back_as_a_credit(
    container: AppContainer,
) -> None:
    """NEW_YEAR_NAME_VIDEO_SPEC §10.5: the song rule — a terminal render failure refunds."""
    store = container.namevideo_purchases
    assert store is not None
    now = datetime.now(UTC)
    opened = await store.open_offer(
        NewPurchase(
            owner_key=OWNER,
            telegram_user_id=USER,
            channel="bot",
            template_id=TEMPLATE.id,
            template_version="v1",
            lang="uz",
            ui_language=Language.UZ_LATN,
            recipient_name=NAME,
            photo=None,
            photo_mime=None,
            amount_minor=500_000,
            currency="UZS",
            valid_until=now + timedelta(hours=1),
        ),
        now,
    )
    assert is_ok(opened)
    purchase_id = opened.value
    paid = await store.settle_inline(
        purchase_id,
        paid_key=purchase_key(purchase_id),
        provider="stub",
        reference="stub-1",
        amount_minor=500_000,
        now=now,
    )
    assert is_ok(paid) and paid.value is True
    row = await _queued(container)
    assert is_ok(await store.claim_paid(purchase_id, now))
    assert is_ok(await store.attach(purchase_id, row.id, now))

    result = await render_name_video(
        _ctx(container, None),
        _payload(row.id, deliver=False),
        spawn=Spawner(returncode=2, stderr=b""),
    )

    assert result["status"] == "failed"
    credits = await store.credits(OWNER)
    assert is_ok(credits) and credits.value == 1
