"""The render job split (WEB_AND_MINI_APP_BUILD_PLAN §4.3 items 1 and 5).

The Telegram job keeps its own suite (``test_jobs``, ``test_settlement``), unchanged, which is
what proves the split moved code without moving behaviour. This module pins what is NEW:

* ``deliver_to_library`` runs the same ``run_order`` — the same settlement rules, the same
  retry ladder and cancellation — with no bot in its context at all;
* the archive is its delivery: an asset the pipeline failed to archive is re-archived, and a
  song that cannot be kept is a delivery failure like a refused send;
* ``submit(order, target=...)`` picks the job by target, under ONE deterministic job id, and
  the bot's old call shape still means a Telegram target;
* ``pipeline.worker.generate_kit`` — which never settles — refuses to run in production.
"""

from __future__ import annotations

import asyncio
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from arq.worker import Retry

from bayram.config import Settings
from bayram.contracts import Err, Kit, Ok, Order, Result, StoredObject, err, ok
from bayram.errors import ConfigError, PipelineError, StorageError
from bayram.payments import PIPELINE_ACTOR
from bayram.pipeline.assets import storage_key
from bayram.pipeline.outcome import PipelineOutcome
from bayram.pipeline.worker import (
    KIT_JOB_NAME,
    LIBRARY_JOB_NAME,
    build_worker_settings,
    generate_kit,
    job_id_for,
)
from bayram.runtime.jobs import CONTAINER_CTX_KEY, deliver_to_library
from bayram.runtime.render.targets import LibraryTarget, TelegramTarget
from bayram.runtime.submitter import ArqOrderSubmitter, InProcessOrderSubmitter
from bayram.storage import LocalFileStorage
from tests.test_runtime.conftest import RecordingEntitlementStore
from tests.test_runtime.test_jobs import _Container, _final_attempt, _outcome
from tests.test_runtime.test_submitter import (
    CHAT_ID,
    MESSAGE_ID,
    FakeJob,
    RecordingRedis,
    RecordingRepository,
)


async def _charged(store: RecordingEntitlementStore, order: Order) -> None:
    """One open debit — the state the render gate leaves an account in (see test_settlement)."""
    charged = await store.charge(
        telegram_user_id=order.telegram_user_id, order_id=order.id, actor=PIPELINE_ACTOR
    )
    assert isinstance(charged, Ok), f"arrange failed to open a debit: {charged}"


class _BrokenStorage:
    """An archive that holds nothing and accepts nothing."""

    async def size(self, key: str) -> Result[int]:
        return err(StorageError("absent", context={"key": key}))

    async def put(self, key: str, data: bytes, *, content_type: str) -> Result[StoredObject]:
        return err(StorageError("refused", context={"key": key}))


def _break_storage(container: _Container) -> None:
    object.__setattr__(container, "storage", _BrokenStorage())


class _RefusingStorage:
    """A working archive that refuses the given keys: they are never kept."""

    def __init__(self, inner: Any, refused: set[str]) -> None:
        self._inner, self._refused = inner, refused

    async def size(self, key: str) -> Result[int]:
        if key in self._refused:
            return err(StorageError("absent", context={"key": key}))
        result: Result[int] = await self._inner.size(key)
        return result

    async def put(self, key: str, data: bytes, *, content_type: str) -> Result[StoredObject]:
        if key in self._refused:
            return err(StorageError("refused", context={"key": key}))
        result: Result[StoredObject] = await self._inner.put(key, data, content_type=content_type)
        return result


# ---------------------------------------------------------------------------
# deliver_to_library
# ---------------------------------------------------------------------------
async def test_a_library_run_keeps_the_kit_in_the_archive_and_consumes_the_credit(
    order: Order, kit: Kit, tmp_path: Path
) -> None:
    # Arrange — the pipeline's archival step "failed": nothing is in the archive yet
    store = RecordingEntitlementStore()
    await _charged(store, order)
    container = _Container(order=order, outcome=ok_outcome(kit), root=tmp_path, credits=store)
    archive = container.storage
    assert isinstance(archive, LocalFileStorage)
    assert isinstance(await archive.size(storage_key(kit.order_id, kit.song)), Err)

    # Act — no bot in the context at all: the library job must never need one
    summary = await deliver_to_library({CONTAINER_CTX_KEY: container}, str(order.id))

    # Assert
    assert summary["is_delivered"] is True
    assert store.kinds_for(order.id) == ["debit", "consume"]
    for asset in kit.all_assets:
        assert isinstance(await archive.size(storage_key(kit.order_id, asset)), Ok)


async def test_a_missing_greeting_or_cover_alone_still_delivers_and_is_not_retried(
    order: Order, kit_with_cover: Kit, tmp_path: Path
) -> None:
    """Only the song and the lyric sheet are required; an optional gap is logged, not failed."""
    # Arrange — the archive keeps the song and the lyric sheet, and refuses everything else
    kit = kit_with_cover
    optional = [a for a in kit.all_assets if a not in (kit.song, kit.lyric_sheet)]
    assert kit.cover is not None and kit.greetings, "arrange: the kit needs optional assets"
    store = RecordingEntitlementStore()
    await _charged(store, order)
    container = _Container(order=order, outcome=ok_outcome(kit), root=tmp_path, credits=store)
    refused = {storage_key(kit.order_id, asset) for asset in optional}
    object.__setattr__(container, "storage", _RefusingStorage(container.storage, refused))

    # Act — the first attempt: a wrongly required asset would raise Retry here
    summary = await deliver_to_library({CONTAINER_CTX_KEY: container, "job_try": 1}, str(order.id))

    # Assert
    assert summary["is_delivered"] is True
    assert store.kinds_for(order.id) == ["debit", "consume"]
    for asset in (kit.song, kit.lyric_sheet):
        assert isinstance(await container.storage.size(storage_key(kit.order_id, asset)), Ok)


async def test_a_failed_library_render_refunds_and_sends_nothing(
    order: Order, tmp_path: Path
) -> None:
    # Arrange
    store = RecordingEntitlementStore()
    await _charged(store, order)
    failure = PipelineError("no", user_message_key="error.content_not_allowed")
    container = _Container(order=order, outcome=err(failure), root=tmp_path, credits=store)

    # Act
    summary = await deliver_to_library({CONTAINER_CTX_KEY: container}, str(order.id))

    # Assert
    assert summary["is_delivered"] is False
    assert summary["user_message_key"] == "error.content_not_allowed"
    assert store.kinds_for(order.id) == ["debit", "refund"]


async def test_a_song_that_cannot_be_kept_is_retried_while_attempts_remain(
    order: Order, kit: Kit, tmp_path: Path
) -> None:
    # Arrange
    store = RecordingEntitlementStore()
    await _charged(store, order)
    container = _Container(order=order, outcome=ok_outcome(kit), root=tmp_path, credits=store)
    _break_storage(container)

    # Act / Assert — coming back, so nothing is settled
    with pytest.raises(Retry):
        await deliver_to_library({CONTAINER_CTX_KEY: container, "job_try": 1}, str(order.id))
    assert store.kinds_for(order.id) == ["debit"]


async def test_a_song_that_cannot_be_kept_on_the_last_attempt_is_not_delivered_and_consumed(
    order: Order, kit: Kit, tmp_path: Path
) -> None:
    """The Telegram rule, unchanged: a rendered kit that was not handed over is not refunded."""
    # Arrange
    store = RecordingEntitlementStore()
    await _charged(store, order)
    container = _Container(order=order, outcome=ok_outcome(kit), root=tmp_path, credits=store)
    _break_storage(container)
    ctx = {CONTAINER_CTX_KEY: container, "job_try": _final_attempt(container)}

    # Act
    summary = await deliver_to_library(ctx, str(order.id))

    # Assert
    assert summary["is_delivered"] is False
    assert store.kinds_for(order.id) == ["debit", "consume"]


async def test_a_cancelled_library_run_settles_nothing_and_re_raises(
    order: Order, kit: Kit, tmp_path: Path
) -> None:
    # Arrange
    store = RecordingEntitlementStore()
    await _charged(store, order)
    container = _Container(
        order=order, outcome=ok_outcome(kit), root=tmp_path, credits=store, hangs=True
    )
    task = asyncio.create_task(deliver_to_library({CONTAINER_CTX_KEY: container}, str(order.id)))
    await asyncio.sleep(0.01)

    # Act
    task.cancel()

    # Assert
    with pytest.raises(asyncio.CancelledError):
        await task
    assert store.kinds_for(order.id) == ["debit"]


# ---------------------------------------------------------------------------
# submit(order, target=...)
# ---------------------------------------------------------------------------
async def test_a_telegram_target_enqueues_exactly_what_the_old_call_shape_did(
    order: Order,
) -> None:
    # Arrange
    legacy, targeted = RecordingRedis(result=FakeJob("a")), RecordingRedis(result=FakeJob("b"))

    # Act
    await ArqOrderSubmitter(legacy, RecordingRepository()).submit(  # type: ignore[arg-type]
        order, chat_id=CHAT_ID, progress_message_id=MESSAGE_ID
    )
    await ArqOrderSubmitter(targeted, RecordingRepository()).submit(  # type: ignore[arg-type]
        order, target=TelegramTarget(chat_id=CHAT_ID, progress_message_id=MESSAGE_ID)
    )

    # Assert
    assert legacy.calls == targeted.calls
    args, kwargs = targeted.calls[0]
    assert args == (KIT_JOB_NAME, str(order.id), CHAT_ID, MESSAGE_ID)
    assert kwargs == {"_job_id": job_id_for(order.id)}


async def test_a_library_target_enqueues_the_library_job_under_the_same_job_id(
    order: Order,
) -> None:
    # Arrange
    repository = RecordingRepository()
    redis = RecordingRedis(result=FakeJob("job-1"))

    # Act
    result = await ArqOrderSubmitter(redis, repository).submit(  # type: ignore[arg-type]
        order, target=LibraryTarget()
    )

    # Assert — persisted first, and one id for every target so two submits collapse
    assert isinstance(result, Ok)
    assert repository.created == [order]
    args, kwargs = redis.calls[0]
    assert args == (LIBRARY_JOB_NAME, str(order.id))
    assert kwargs == {"_job_id": job_id_for(order.id)}


@pytest.mark.parametrize(
    "shape",
    [
        {"target": LibraryTarget(), "chat_id": CHAT_ID, "progress_message_id": MESSAGE_ID},
        {"chat_id": CHAT_ID},
        {},
    ],
)
async def test_a_mixed_or_half_call_shape_is_a_programming_error(
    order: Order, shape: dict[str, Any]
) -> None:
    # Arrange
    repository = RecordingRepository()
    redis = RecordingRedis(result=FakeJob("x"))

    # Act / Assert — refused before anything is written
    with pytest.raises(TypeError):
        await ArqOrderSubmitter(redis, repository).submit(order, **shape)  # type: ignore[arg-type]
    assert repository.created == []
    assert redis.calls == []


async def test_the_in_process_submitter_refuses_a_library_target_it_cannot_run(
    order: Order,
) -> None:
    # Arrange
    async def runner(order_id: str, chat_id: int, progress_message_id: int) -> None:
        raise AssertionError("the Telegram runner must not run a library order")

    repository = RecordingRepository()
    submitter = InProcessOrderSubmitter(repository, runner)  # type: ignore[arg-type]

    # Act
    result = await submitter.submit(order, target=LibraryTarget())

    # Assert
    assert isinstance(result, Err)
    assert isinstance(result.error, ConfigError)
    assert repository.created == []


async def test_the_in_process_submitter_runs_a_library_target_on_its_library_runner(
    order: Order,
) -> None:
    # Arrange
    ran: list[str] = []

    async def runner(order_id: str, chat_id: int, progress_message_id: int) -> None:
        raise AssertionError("the Telegram runner must not run a library order")

    async def library_runner(order_id: str) -> None:
        ran.append(order_id)

    submitter = InProcessOrderSubmitter(
        RecordingRepository(),  # type: ignore[arg-type]
        runner,
        library_runner=library_runner,
    )

    # Act
    result = await submitter.submit(order, target=LibraryTarget())
    await submitter.drain()

    # Assert
    assert isinstance(result, Ok)
    assert ran == [str(order.id)]


# ---------------------------------------------------------------------------
# the import seam
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "module",
    [
        "bayram.runtime.render.targets",
        "bayram.runtime.render.core",
        "bayram.runtime.render.library",
        "bayram.runtime.submitter",
    ],
)
def test_the_web_side_of_the_render_job_loads_no_bot(module: str) -> None:
    """A web process names a target or runs a library job without aiogram or ``bayram.bot``.

    Runs in a fresh interpreter: in this one the bot is already imported. It pins the lazy
    ``bayram.runtime`` package, whose eager re-export of ``runtime.jobs`` used to pull the bot in
    through any ``bayram.runtime.*`` import.
    """
    # Arrange / Act
    probe = subprocess.run(
        [
            sys.executable,
            "-c",
            f"import sys; import {module}; "
            "print(sorted(m for m in sys.modules "
            "if m == 'aiogram' or m == 'bayram.bot' or m.startswith('bayram.bot.')))",
        ],
        capture_output=True,
        text=True,
        check=True,
    )

    # Assert
    assert probe.stdout.strip() == "[]", probe.stdout


# ---------------------------------------------------------------------------
# pipeline.worker.generate_kit is test-only
# ---------------------------------------------------------------------------
async def test_the_settlement_free_worker_refuses_to_run_in_production(settings: Settings) -> None:
    # Arrange
    production = settings.model_copy(update={"environment": "prod"})

    async def dependencies() -> dict[str, Any]:
        return {}

    # Act / Assert — both the job and its settings class
    with pytest.raises(ConfigError):
        build_worker_settings(settings=production, build_dependencies=dependencies)
    with pytest.raises(ConfigError):
        await generate_kit(
            {"pipeline": _AnyPipeline(), "settings": production, "repository": object()},
            "00000000-0000-0000-0000-000000000000",
        )


class _AnyPipeline:
    """Never reached: the production guard runs before the pipeline is touched."""


def ok_outcome(kit: Kit) -> Result[PipelineOutcome]:
    return ok(_outcome(kit))
