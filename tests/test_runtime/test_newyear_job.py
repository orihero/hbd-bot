"""``bayram.runtime.newyear_job``: the worker job that renders and delivers a New Year card.

NEW_YEAR_CARDS_SPEC §2.8, §7.1. A real container on SQLite (real repository, budget and local
storage), a FAKE render child (``spawn`` seam: it writes the outputs the real child would) and a
recording Telegram session.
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
from aiogram.methods import EditMessageText, SendAnimation
from aiogram.types import BufferedInputFile
from arq.worker import Function

from bayram.bot.i18n import translate
from bayram.cards.catalogue import RENDERER_VERSION
from bayram.cards.policy import newyear_job_timeout_s
from bayram.cards.ports import CardRow, DeliveredIds, NewCard
from bayram.cards.wire import (
    NEWYEAR_CARD_JOB_NAME,
    CardJobPayload,
    encode_job_payload,
    render_hash,
)
from bayram.config import Settings
from bayram.contracts import Language, is_ok
from bayram.runtime import newyear_job
from bayram.runtime.container import AppContainer, build_container
from bayram.runtime.jobs import build_kit_worker_settings
from bayram.runtime.newyear_job import NEWYEAR_HOST_OK_CTX_KEY, render_newyear_card
from bayram.storage import card_key
from tests.test_bot.conftest import RecordingSession

USER = 1_000_777
OWNER = f"tg:{USER}"
NAME = "Gʻayrat aka"
SENDER = "Aziz"
PROGRESS_ID = 41


def _settings(tmp_path: Path, **overrides: Any) -> Settings:
    return Settings(
        _env_file=None,
        telegram_bot_token="123456:test-token-value-for-unit-tests-only",
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'cards.db'}",
        elevenlabs_api_key="k",
        llm_api_key="k",
        newyear_cards_enabled=True,
        **overrides,
    )


@pytest.fixture
async def container(tmp_path: Path) -> AsyncIterator[AppContainer]:
    built = await build_container(
        _settings(tmp_path), data_root=tmp_path / "var", with_providers=False
    )
    yield built
    await built.aclose()


class FakeProc:
    """Stands in for the render child. Writes outputs like the real one would."""

    def __init__(
        self,
        argv: tuple[str, ...],
        *,
        returncode: int,
        stderr: bytes,
        hang: bool,
        gif_bytes: int | None,
    ) -> None:
        self.argv = argv
        self.pid = 4242
        self.returncode: int | None = None
        self._code = returncode
        self._stderr = stderr
        self._hang = hang
        self._gif_bytes = gif_bytes
        self.waited = False

    async def communicate(self) -> tuple[bytes, bytes]:
        if self._hang:
            await asyncio.sleep(3600)
        out = Path(self.argv[self.argv.index("--out") + 1])
        if self._code == 0:
            out.mkdir(parents=True, exist_ok=True)
            (out / "card.mp4").write_bytes(b"mp4-bytes")
            (out / "card.jpg").write_bytes(b"jpg-bytes")
            if self._gif_bytes is not None:
                (out / "card.gif").write_bytes(b"g" * self._gif_bytes)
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
    gif_bytes: int | None = None
    calls: list[tuple[str, ...]] = dataclasses.field(default_factory=list)
    procs: list[FakeProc] = dataclasses.field(default_factory=list)
    seen_spec: dict[str, Any] = dataclasses.field(default_factory=dict)
    spec_path: Path | None = None
    on_spawn: Callable[[], None] | None = None

    async def __call__(self, *argv: str, **kwargs: Any) -> asyncio.subprocess.Process:
        assert kwargs["start_new_session"] is True
        self.calls.append(argv)
        self.spec_path = Path(argv[argv.index("--spec") + 1])
        self.seen_spec = json.loads(self.spec_path.read_text(encoding="utf-8"))
        if self.on_spawn is not None:
            self.on_spawn()
        proc = FakeProc(
            argv,
            returncode=self.returncode,
            stderr=self.stderr,
            hang=self.hang,
            gif_bytes=self.gif_bytes,
        )
        self.procs.append(proc)
        return cast("asyncio.subprocess.Process", proc)


def _ctx(container: AppContainer, bot: Bot | None, *, host_ok: bool = True) -> dict[str, Any]:
    return {"container": container, "bot": bot, NEWYEAR_HOST_OK_CTX_KEY: host_ok}


async def _queued(container: AppContainer, *, claim: bool = True) -> CardRow:
    """A queued card whose budget claim was made, as ``request_card`` leaves it."""
    assert container.newyear_repo is not None
    assert container.newyear_budget is not None
    day: int | None = None
    if claim:
        verdict = await container.newyear_budget.claim(OWNER, limit=5, now=datetime.now(UTC))
        assert is_ok(verdict)
        day = verdict.value.day_index
    inserted = await container.newyear_repo.insert(
        NewCard(
            owner_key=OWNER,
            telegram_user_id=USER,
            channel="bot",
            style_id="s07",
            locale="uz_latn",
            ui_language=Language.UZ_LATN,
            recipient_name=NAME,
            sender_name=SENDER,
            render_hash=render_hash(
                style_id="s07", locale="uz_latn", recipient=NAME, sender=SENDER
            ),
            renderer_version=RENDERER_VERSION,
            budget_day_index=day,
        )
    )
    assert is_ok(inserted)
    assert inserted.value is not None
    return await _row(container, inserted.value)


async def _row(container: AppContainer, card_id: UUID) -> CardRow:
    assert container.newyear_repo is not None
    loaded = await container.newyear_repo.get(card_id)
    assert is_ok(loaded)
    assert loaded.value is not None
    return loaded.value


async def _used(container: AppContainer) -> int:
    assert container.newyear_budget is not None
    peeked = await container.newyear_budget.peek(OWNER, limit=5, now=datetime.now(UTC))
    assert is_ok(peeked)
    return peeked.value.used


def _log_dump(caplog: pytest.LogCaptureFixture) -> str:
    """Every captured record with its structured extras — what a log shipper would see."""
    return " ".join(f"{r.getMessage()} {r.__dict__}" for r in caplog.records)


def _payload(card_id: UUID, *, deliver: bool = True) -> dict[str, Any]:
    return encode_job_payload(
        CardJobPayload(
            card_id=card_id,
            deliver_chat_id=USER if deliver else None,
            progress_message_id=PROGRESS_ID if deliver else None,
        )
    )


# ---------------------------------------------------------------------------
# The happy path
# ---------------------------------------------------------------------------
async def test_a_queued_card_is_rendered_stored_marked_done_and_delivered(
    container: AppContainer, bot: Bot, session: RecordingSession, caplog: pytest.LogCaptureFixture
) -> None:
    # Arrange
    caplog.set_level(logging.DEBUG, logger="bayram")
    row = await _queued(container)
    spawn = Spawner()

    # Act
    result = await render_newyear_card(_ctx(container, bot), _payload(row.id), spawn=spawn)

    # Assert — the row
    assert result == {"cardId": str(row.id), "status": "done"}
    done = await _row(container, row.id)
    assert done.status == "done"
    assert done.mp4_key == card_key(row.id, "card.mp4")
    assert done.jpg_key == card_key(row.id, "card.jpg")
    assert done.gif_key is None
    assert done.mp4_bytes == len(b"mp4-bytes")
    assert done.expires_at is not None and done.finished_at is not None
    assert done.expires_at - done.finished_at == timedelta(days=30)
    assert await _used(container) == 1  # no refund on success
    # the media is in storage under the card key
    stored = await container.storage.get(card_key(row.id, "card.jpg"))
    assert is_ok(stored)
    assert stored.value == b"jpg-bytes"
    # the child: spec on argv, the NAME is not; the spec file holds it
    (argv,) = spawn.calls
    assert argv[1:3] == ("-m", "bayram.cards.render")
    assert NAME not in " ".join(argv)
    assert SENDER not in " ".join(argv)
    assert spawn.seen_spec == {
        "style_id": "s07",
        "locale": "uz_latn",
        "recipient": NAME,
        "sender": SENDER,
        "gif": False,
        "ffmpeg_binary": container.settings.ffmpeg_binary,
        "cta": True,  # every delivered card carries the CTA band (NEW_YEAR_NAME_VIDEO_SPEC §2.6)
    }
    # the scratch dir lived under workspace/newyear/<card_id> and is gone
    assert spawn.spec_path is not None
    assert spawn.spec_path.parent == container.workspace_root / "newyear" / str(row.id)
    assert not spawn.spec_path.parent.exists()
    # delivered from storage as an upload, and the file ids recorded
    animation = session.last_named("SendAnimation")
    assert isinstance(animation, SendAnimation)
    assert isinstance(animation.animation, BufferedInputFile)
    assert animation.animation.data == b"mp4-bytes"
    assert done.delivered_at is not None
    assert (done.tg_animation_file_id, done.delivery_error) == (None, None)
    # no log line carries a name
    assert caplog.records
    assert NAME not in _log_dump(caplog)
    assert SENDER not in _log_dump(caplog)


async def test_rendering_is_set_only_once_the_slot_is_held(
    container: AppContainer, bot: Bot
) -> None:
    # Arrange
    row = await _queued(container)
    slots = container.card_slots
    assert slots is not None
    await slots.acquire()
    statuses: list[str] = []
    spawn = Spawner()

    async def record_status() -> None:
        statuses.append((await _row(container, row.id)).status)

    # Act
    task = asyncio.create_task(
        render_newyear_card(_ctx(container, None), _payload(row.id, deliver=False), spawn=spawn)
    )
    await asyncio.sleep(0.05)
    await record_status()  # waiting for the slot
    slots.release()
    result = await task

    # Assert
    assert statuses == ["queued"]
    assert result["status"] == "done"
    assert (await _row(container, row.id)).status == "done"


async def test_a_large_gif_is_dropped_and_the_card_stays_done(
    container: AppContainer, monkeypatch: pytest.MonkeyPatch
) -> None:
    container = dataclasses.replace(
        container,
        settings=container.settings.model_copy(update={"newyear_card_gif": True}),
    )
    monkeypatch.setattr(newyear_job, "MAX_GIF_BYTES", 10)
    row = await _queued(container)

    result = await render_newyear_card(
        _ctx(container, None), _payload(row.id, deliver=False), spawn=Spawner(gif_bytes=11)
    )

    assert result["status"] == "done"
    assert (await _row(container, row.id)).gif_key is None


# ---------------------------------------------------------------------------
# The failure path
# ---------------------------------------------------------------------------
async def test_a_slot_wait_timeout_fails_with_timeout_refunds_and_tells_the_customer(
    container: AppContainer, bot: Bot, session: RecordingSession
) -> None:
    # Arrange
    container = dataclasses.replace(
        container,
        settings=container.settings.model_copy(update={"newyear_slot_wait_s": 0.05}),
    )
    row = await _queued(container)
    assert container.card_slots is not None
    await container.card_slots.acquire()
    spawn = Spawner()

    # Act
    result = await render_newyear_card(_ctx(container, bot), _payload(row.id), spawn=spawn)
    container.card_slots.release()

    # Assert
    assert result["status"] == "failed"
    failed = await _row(container, row.id)
    assert (failed.status, failed.failure_code) == ("failed", "timeout")
    assert spawn.calls == []
    assert await _used(container) == 0
    edit = session.last_named("EditMessageText")
    assert isinstance(edit, EditMessageText)
    assert edit.message_id == PROGRESS_ID
    assert edit.text == translate("newyear.failed", Language.UZ_LATN)


async def test_a_switch_off_in_the_worker_fails_with_disabled_and_refunds(
    container: AppContainer, bot: Bot, session: RecordingSession
) -> None:
    row = await _queued(container)
    spawn = Spawner()

    result = await render_newyear_card(
        _ctx(container, bot, host_ok=False), _payload(row.id), spawn=spawn
    )

    assert result["status"] == "failed"
    failed = await _row(container, row.id)
    assert (failed.status, failed.failure_code) == ("failed", "disabled")
    assert spawn.calls == []
    assert await _used(container) == 0
    edit = session.last_named("EditMessageText")
    assert isinstance(edit, EditMessageText)
    assert edit.text == translate("newyear.unavailable", Language.UZ_LATN)


async def test_a_render_failure_refunds_logs_one_sanitised_line_and_offers_a_retry(
    container: AppContainer,
    bot: Bot,
    session: RecordingSession,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG, logger="bayram")
    row = await _queued(container)
    spawn = Spawner(returncode=2, stderr=b"recipe s07 ValueError\n")

    result = await render_newyear_card(_ctx(container, bot), _payload(row.id), spawn=spawn)

    assert result["status"] == "failed"
    failed = await _row(container, row.id)
    assert (failed.status, failed.failure_code) == ("failed", "render")
    assert failed.expires_at is not None
    assert await _used(container) == 0
    details = [getattr(r, "failure_detail", None) for r in caplog.records]
    assert "recipe s07 ValueError" in details
    assert NAME not in _log_dump(caplog)
    assert spawn.spec_path is not None and not spawn.spec_path.parent.exists()
    assert isinstance(session.last_named("EditMessageText"), EditMessageText)


async def test_cancellation_kills_the_group_fails_refunds_tells_and_reraises(
    container: AppContainer,
    bot: Bot,
    session: RecordingSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    killed: list[int] = []
    monkeypatch.setattr(newyear_job, "_kill_group", killed.append)
    row = await _queued(container)
    spawn = Spawner(hang=True)
    task = asyncio.create_task(
        render_newyear_card(_ctx(container, bot), _payload(row.id), spawn=spawn)
    )
    for _ in range(100):
        await asyncio.sleep(0.01)
        if spawn.procs:
            break
    assert spawn.procs, "the child was never spawned"

    # Act
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    # Assert
    assert killed == [4242]
    assert spawn.procs[0].waited
    failed = await _row(container, row.id)
    assert (failed.status, failed.failure_code) == ("failed", "timeout")
    assert await _used(container) == 0
    assert isinstance(session.last_named("EditMessageText"), EditMessageText)
    assert container.card_slots is not None
    assert not container.card_slots.locked()  # the slot came back


# ---------------------------------------------------------------------------
# Delivery and resends
# ---------------------------------------------------------------------------
async def test_a_delivery_error_on_a_done_card_never_changes_its_status(
    container: AppContainer, bot: Bot, session: RecordingSession
) -> None:
    session.failures["SendAnimation"] = TelegramForbiddenError(
        method=SendAnimation(chat_id=USER, animation="x"),
        message="Forbidden: bot was blocked by the user",
    )
    row = await _queued(container)

    result = await render_newyear_card(_ctx(container, bot), _payload(row.id), spawn=Spawner())

    assert result["status"] == "done"
    done = await _row(container, row.id)
    assert done.status == "done"
    assert done.delivery_error == "blocked"
    assert await _used(container) == 1


async def test_a_done_card_is_resent_by_file_id_with_no_render(
    container: AppContainer, bot: Bot, session: RecordingSession
) -> None:
    row = await _queued(container)
    first = await render_newyear_card(
        _ctx(container, None), _payload(row.id, deliver=False), spawn=Spawner()
    )
    assert first["status"] == "done"
    assert container.newyear_repo is not None

    assert is_ok(
        await container.newyear_repo.set_delivered(
            row.id, DeliveredIds("anim-cached", "photo-cached"), datetime.now(UTC)
        )
    )
    spawn = Spawner()

    result = await render_newyear_card(_ctx(container, bot), _payload(row.id), spawn=spawn)

    assert result["status"] == "done"
    assert spawn.calls == []
    animation = session.last_named("SendAnimation")
    assert isinstance(animation, SendAnimation)
    assert animation.animation == "anim-cached"


async def test_switched_off_a_done_card_is_not_delivered(
    container: AppContainer, bot: Bot, session: RecordingSession
) -> None:
    """§2.6: a delivery queued before the switch flipped uploads nothing."""
    row = await _queued(container)
    first = await render_newyear_card(
        _ctx(container, None), _payload(row.id, deliver=False), spawn=Spawner()
    )
    assert first["status"] == "done"

    result = await render_newyear_card(
        _ctx(container, bot, host_ok=False), _payload(row.id), spawn=Spawner()
    )

    assert result["status"] == "disabled"
    assert not session.named("SendAnimation")
    done = await _row(container, row.id)
    assert (done.status, done.delivery_error) == ("done", "disabled")


async def test_an_erased_or_missing_card_is_a_no_op(
    container: AppContainer, bot: Bot, session: RecordingSession
) -> None:
    from uuid import uuid4

    from bayram.db.newyear_cards import NewYearCardEraser

    row = await _queued(container)
    assert container.session_factory is not None
    assert is_ok(await NewYearCardEraser(container.session_factory).erase(USER))
    spawn = Spawner()

    erased = await render_newyear_card(_ctx(container, bot), _payload(row.id), spawn=spawn)
    missing = await render_newyear_card(_ctx(container, bot), _payload(uuid4()), spawn=spawn)
    malformed = await render_newyear_card(_ctx(container, bot), {"cardId": "nope"}, spawn=spawn)

    assert erased["status"] == "gone"
    assert missing["status"] == "gone"
    assert malformed["status"] == "invalid"
    assert spawn.calls == []
    assert session.calls == []


# ---------------------------------------------------------------------------
# Registration and the scratch sweep
# ---------------------------------------------------------------------------
def test_the_job_is_registered_by_name_once_with_the_derived_timeout(settings: Settings) -> None:
    async def dependencies() -> dict[str, Any]:
        return {}

    worker_settings = build_kit_worker_settings(settings=settings, build_dependencies=dependencies)

    entries = [
        fn
        for fn in worker_settings.functions
        if isinstance(fn, Function) and fn.name == NEWYEAR_CARD_JOB_NAME
    ]
    assert len(entries) == 1
    (entry,) = entries
    assert entry.coroutine is render_newyear_card
    assert entry.max_tries == 1
    assert entry.timeout_s == newyear_job_timeout_s(settings) == 270
    assert entry.keep_result_s == 60


async def test_old_scratch_dirs_are_swept_and_fresh_ones_kept(tmp_path: Path) -> None:
    import os

    root = tmp_path / "workspace" / "newyear"
    old, fresh = root / "old-card", root / "fresh-card"
    for directory in (old, fresh):
        directory.mkdir(parents=True)
        (directory / "spec.json").write_text("{}")
    two_hours_ago = (datetime.now(UTC) - timedelta(hours=2)).timestamp()
    os.utime(old, (two_hours_ago, two_hours_ago))

    removed = await newyear_job.sweep_newyear_scratch(tmp_path / "workspace")

    assert removed == 1
    assert not old.exists()
    assert fresh.exists()
    assert await newyear_job.sweep_newyear_scratch(tmp_path / "missing") == 0


async def test_a_child_stderr_that_is_not_the_one_line_is_never_logged(
    container: AppContainer, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger="bayram")
    row = await _queued(container)
    leaky = f"Traceback (most recent call last):\nValueError: cannot draw {NAME}\n"
    spawn = Spawner(returncode=1, stderr=leaky.encode())

    result = await render_newyear_card(
        _ctx(container, None), _payload(row.id, deliver=False), spawn=spawn
    )

    assert result["status"] == "failed"
    assert "unparseable stderr" in [getattr(r, "failure_detail", None) for r in caplog.records]
    assert NAME not in _log_dump(caplog)


# ---------------------------------------------------------------------------
# Settling exactly once (no double refund, no orphaned file)
# ---------------------------------------------------------------------------
class _WrappedRepo:
    """Delegates to the real repository; a test overrides one method on an instance."""

    def __init__(self, real: Any) -> None:
        self.real = real

    def __getattr__(self, name: str) -> Any:
        return getattr(self.real, name)


async def _wait_until(predicate: Callable[[], bool]) -> None:
    for _ in range(300):
        if predicate():
            return
        await asyncio.sleep(0.01)
    raise AssertionError("the condition never came true")


async def test_a_late_job_on_a_reaped_row_with_the_switch_off_neither_refunds_nor_tells(
    container: AppContainer, bot: Bot, session: RecordingSession
) -> None:
    # Arrange — the reaper failed and refunded card A; the owner's card B claimed again
    assert container.newyear_repo is not None and container.newyear_budget is not None
    row = await _queued(container)
    assert is_ok(await container.newyear_repo.mark_failed(row.id, "timeout", datetime.now(UTC)))
    assert row.budget_day_index is not None
    assert is_ok(await container.newyear_budget.refund(OWNER, day_index=row.budget_day_index))
    assert is_ok(await container.newyear_budget.claim(OWNER, limit=5, now=datetime.now(UTC)))

    # Act — A's job finally runs, with the switch off
    result = await render_newyear_card(
        _ctx(container, bot, host_ok=False), _payload(row.id), spawn=Spawner()
    )

    # Assert
    assert result["status"] == "failed"
    assert await _used(container) == 1  # card B's claim stands
    assert session.calls == []
    assert (await _row(container, row.id)).failure_code == "timeout"


async def test_a_cancellation_after_mark_done_neither_refunds_nor_reports_a_failure(
    container: AppContainer, bot: Bot, session: RecordingSession
) -> None:
    # Arrange — the reload after ``mark_done`` hangs, and a SIGTERM lands there
    real = container.newyear_repo
    wrapped = _WrappedRepo(real)
    marked_done = asyncio.Event()

    async def mark_done(*args: Any, **kwargs: Any) -> Any:
        outcome = await real.mark_done(*args, **kwargs)  # type: ignore[union-attr]
        marked_done.set()
        return outcome

    async def get(card_id: UUID) -> Any:
        if marked_done.is_set():
            await asyncio.sleep(3600)
        return await real.get(card_id)  # type: ignore[union-attr]

    wrapped.mark_done = mark_done  # type: ignore[attr-defined]
    wrapped.get = get  # type: ignore[attr-defined]
    hooked = dataclasses.replace(container, newyear_repo=wrapped)
    row = await _queued(container)
    task = asyncio.create_task(
        render_newyear_card(_ctx(hooked, bot), _payload(row.id), spawn=Spawner())
    )
    await _wait_until(marked_done.is_set)
    await asyncio.sleep(0.01)

    # Act
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    # Assert
    done = await _row(container, row.id)
    assert done.status == "done"
    assert await _used(container) == 1
    assert session.named("EditMessageText") == ()
    assert is_ok(await container.storage.get(card_key(row.id, "card.mp4")))


async def test_a_cancellation_before_mark_done_deletes_the_stored_files(
    container: AppContainer, bot: Bot, session: RecordingSession
) -> None:
    # Arrange — ``mark_done`` never returns (a SIGTERM while it runs)
    real = container.newyear_repo
    wrapped = _WrappedRepo(real)
    entered = asyncio.Event()

    async def mark_done(*args: Any, **kwargs: Any) -> Any:
        entered.set()
        await asyncio.sleep(3600)

    wrapped.mark_done = mark_done  # type: ignore[attr-defined]
    hooked = dataclasses.replace(container, newyear_repo=wrapped)
    row = await _queued(container)
    task = asyncio.create_task(
        render_newyear_card(_ctx(hooked, bot), _payload(row.id), spawn=Spawner())
    )
    await _wait_until(entered.is_set)
    assert is_ok(await container.storage.get(card_key(row.id, "card.mp4")))

    # Act
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    # Assert — no named file outlives the job; the row failed and was refunded once
    for filename in ("card.mp4", "card.jpg"):
        assert not is_ok(await container.storage.get(card_key(row.id, filename)))
    failed = await _row(container, row.id)
    assert (failed.status, failed.failure_code) == ("failed", "timeout")
    assert await _used(container) == 0
    assert isinstance(session.last_named("EditMessageText"), EditMessageText)


async def test_a_mark_failed_error_leaves_the_refund_to_the_reaper(
    container: AppContainer, bot: Bot, session: RecordingSession
) -> None:
    from bayram.contracts import err
    from bayram.errors import StorageError

    real = container.newyear_repo
    wrapped = _WrappedRepo(real)

    async def mark_failed(*_: Any, **__: Any) -> Any:
        return err(StorageError("db down"))

    wrapped.mark_failed = mark_failed  # type: ignore[attr-defined]
    hooked = dataclasses.replace(container, newyear_repo=wrapped)
    row = await _queued(container)

    result = await render_newyear_card(
        _ctx(hooked, bot), _payload(row.id), spawn=Spawner(returncode=2)
    )

    assert result["status"] == "failed"
    assert await _used(container) == 1  # the reaper refunds when it fails the row
    assert (await _row(container, row.id)).status == "rendering"
    assert session.named("EditMessageText") == ()
