"""The EPHEMERAL clock over ``var/workspace`` (``WEB_AND_MINI_APP_BUILD_PLAN §4.0 F7``).

Real directories under ``tmp_path`` and a real ``LocalFileStorage`` for the archive, so every
assertion is about what is actually on disk afterwards rather than about a call being made.
The ledger is a dict: the decision logic is what these tests pin, and the SQL read behind it
has its own tests in ``tests/test_db/test_workspace_ledger.py``.

The last test runs the whole job (``run_retention_sweep``) against a real SQLite container,
because the sweep is only worth anything if the hourly cron actually reaches it.
"""

from __future__ import annotations

import os
import shutil
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest

from bayram.config import Settings
from bayram.contracts import Ok, OrderState, Result, StoredObject, err, is_err, is_ok
from bayram.db.retention import DEFAULT_RETENTION_POLICY, RetentionPolicy
from bayram.db.workspace import ArchivedFile, WorkspaceOrder
from bayram.errors import StorageError
from bayram.runtime import workspace_sweep
from bayram.runtime.container import WORKSPACE_DIRNAME, build_container
from bayram.runtime.retention_job import run_retention_sweep
from bayram.runtime.workspace_sweep import (
    DEFAULT_WORKSPACE_SWEEP_BATCH,
    TERMINAL_ORDER_STATES,
    sweep_workspaces,
    workspace_grace,
)
from bayram.storage import LocalFileStorage, archive_key
from tests.test_db.conftest import new_order

NOW = datetime(2026, 11, 26, 12, 0, tzinfo=UTC)
GRACE = timedelta(days=7)
LONG_AGO = NOW - timedelta(days=30)
SONG = b"the delivered birthday song"
_MIME = "audio/mpeg"


class _Ledger:
    """``WorkspaceLedger`` over a dict. Records what it was asked, to prove batching works."""

    def __init__(self, orders: Mapping[UUID, WorkspaceOrder] | None = None) -> None:
        self.known = dict(orders or {})
        self.asked: list[UUID] = []

    async def orders(self, order_ids: Sequence[UUID]) -> Mapping[UUID, WorkspaceOrder]:
        self.asked.extend(order_ids)
        return {order_id: self.known[order_id] for order_id in order_ids if order_id in self.known}


class _RecordingPut(LocalFileStorage):
    """A real archive that remembers the content type each ``put`` was handed."""

    def __init__(self, root: Path) -> None:
        super().__init__(root)
        self.content_types: dict[str, str] = {}

    async def put(self, key: str, data: bytes, *, content_type: str) -> Result[StoredObject]:
        self.content_types[key] = content_type
        return await super().put(key, data, content_type=content_type)


class _RefusingPut(LocalFileStorage):
    """An archive whose writes fail. Reads still work, so ``size`` answers honestly."""

    async def put(self, key: str, data: bytes, *, content_type: str) -> Result[StoredObject]:
        return err(StorageError("the archive is read-only today", context={"key": key}))


@pytest.fixture
def root(tmp_path: Path) -> Path:
    workspace = tmp_path / WORKSPACE_DIRNAME
    workspace.mkdir()
    return workspace


@pytest.fixture
def storage(tmp_path: Path) -> LocalFileStorage:
    archive = tmp_path / "archive"
    archive.mkdir()
    return LocalFileStorage(archive)


def _workspace(root: Path, order_id: UUID, *, age: timedelta | None = None) -> Path:
    """A render's working directory: the delivered song plus the intermediates beside it."""
    directory = root / str(order_id)
    directory.mkdir()
    (directory / "song.mp3").write_bytes(SONG)
    (directory / "song-raw.mp3").write_bytes(b"the vendor's raw download")
    (directory / "lyrics-card.png").write_bytes(b"png")
    if age is not None:
        stamp = (NOW - age).timestamp()
        for path in (*directory.iterdir(), directory):
            os.utime(path, (stamp, stamp))
    return directory


def _finished(
    order_id: UUID,
    *,
    state: OrderState = OrderState.DELIVERED,
    updated_at: datetime = LONG_AGO,
    filenames: tuple[str, ...] = ("song.mp3",),
) -> WorkspaceOrder:
    return WorkspaceOrder(
        state=state,
        updated_at=updated_at,
        files=tuple(
            ArchivedFile(filename=name, storage_key=archive_key(order_id, name), mime=_MIME)
            for name in filenames
        ),
    )


async def _archive(storage: LocalFileStorage, order_id: UUID, data: bytes = SONG) -> None:
    stored = await storage.put(archive_key(order_id, "song.mp3"), data, content_type="audio/mpeg")
    assert is_ok(stored)


async def _archived(storage: LocalFileStorage, order_id: UUID) -> bytes:
    fetched = await storage.get(archive_key(order_id, "song.mp3"))
    assert isinstance(fetched, Ok)
    return fetched.value


async def _sweep(root: Path, ledger: _Ledger, storage: LocalFileStorage, **overrides: Any) -> Any:
    arguments: dict[str, Any] = {
        "root": root,
        "ledger": ledger,
        "storage": storage,
        "now": NOW,
        "grace": GRACE,
        **overrides,
    }
    return await sweep_workspaces(**arguments)


# ---------------------------------------------------------------------------
# The EPHEMERAL class is the grace window — the wiring F7 asked for
# ---------------------------------------------------------------------------
def test_the_grace_window_is_the_ephemeral_retention_period() -> None:
    assert workspace_grace(DEFAULT_RETENTION_POLICY) == timedelta(days=7)
    assert workspace_grace(RetentionPolicy(ephemeral_days=2)) == timedelta(days=2)


def test_terminal_means_the_three_states_nothing_renders_after() -> None:
    assert (
        frozenset({OrderState.DELIVERED, OrderState.FAILED, OrderState.CANCELLED})
        == TERMINAL_ORDER_STATES
    )


# ---------------------------------------------------------------------------
# Finished orders
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("state", sorted(TERMINAL_ORDER_STATES))
async def test_a_finished_archived_order_loses_its_whole_workspace(
    root: Path, storage: LocalFileStorage, state: OrderState
) -> None:
    # Arrange
    order_id = uuid4()
    directory = _workspace(root, order_id)
    await _archive(storage, order_id)

    # Act
    report = await _sweep(root, _Ledger({order_id: _finished(order_id, state=state)}), storage)

    # Assert — the intermediates go with it; they were never archived and never needed to be.
    assert not directory.exists()
    assert report.deleted_finished == 1
    assert report.deleted == 1
    # The archive copy — the one the 12-month clock owns — is untouched.
    assert await _archived(storage, order_id) == SONG


@pytest.mark.parametrize(
    "state",
    [
        OrderState.DRAFT,
        OrderState.BRIEF_READY,
        OrderState.LYRICS_READY,
        OrderState.AUTHORIZED,
        OrderState.GENERATING,
    ],
)
async def test_a_live_order_is_never_touched_however_old(
    root: Path, storage: LocalFileStorage, state: OrderState
) -> None:
    order_id = uuid4()
    directory = _workspace(root, order_id, age=timedelta(days=365))
    await _archive(storage, order_id)

    report = await _sweep(root, _Ledger({order_id: _finished(order_id, state=state)}), storage)

    assert directory.is_dir()
    assert report.kept_live == 1
    assert report.deleted == 0


async def test_a_finished_order_inside_its_grace_window_is_kept(
    root: Path, storage: LocalFileStorage
) -> None:
    """A late retry or replay of this order still reads the workspace; seven days covers it."""
    order_id = uuid4()
    directory = _workspace(root, order_id)
    await _archive(storage, order_id)
    recent = _finished(order_id, updated_at=NOW - GRACE + timedelta(minutes=1))

    report = await _sweep(root, _Ledger({order_id: recent}), storage)

    assert directory.is_dir()
    assert report.kept_in_grace == 1


async def test_a_naive_timestamp_from_sqlite_is_read_as_utc(
    root: Path, storage: LocalFileStorage
) -> None:
    order_id = uuid4()
    directory = _workspace(root, order_id)
    await _archive(storage, order_id)
    naive = _finished(order_id, updated_at=LONG_AGO.replace(tzinfo=None))

    await _sweep(root, _Ledger({order_id: naive}), storage)

    assert not directory.exists()


# ---------------------------------------------------------------------------
# The archive must hold every delivered file before the workspace copy goes
# ---------------------------------------------------------------------------
async def test_a_delivered_file_missing_from_the_archive_is_archived_before_deletion(
    root: Path, storage: LocalFileStorage
) -> None:
    """The render-time ``put`` failed; the workspace is the only copy, so it is copied first."""
    order_id = uuid4()
    directory = _workspace(root, order_id)

    report = await _sweep(root, _Ledger({order_id: _finished(order_id)}), storage)

    assert not directory.exists()
    assert report.archived_now == 1
    assert await _archived(storage, order_id) == SONG


async def test_an_archive_copy_of_a_different_size_is_replaced_from_the_workspace(
    root: Path, storage: LocalFileStorage
) -> None:
    order_id = uuid4()
    _workspace(root, order_id)
    await _archive(storage, order_id, data=b"stale")

    report = await _sweep(root, _Ledger({order_id: _finished(order_id)}), storage)

    assert report.archived_now == 1
    assert await _archived(storage, order_id) == SONG


async def test_a_file_that_cannot_be_archived_keeps_the_whole_workspace(
    root: Path, tmp_path: Path
) -> None:
    archive = tmp_path / "archive"
    archive.mkdir()
    refusing = _RefusingPut(archive)
    order_id = uuid4()
    directory = _workspace(root, order_id)

    report = await _sweep(root, _Ledger({order_id: _finished(order_id)}), refusing)

    assert directory.is_dir()
    assert (directory / "song.mp3").read_bytes() == SONG
    assert report.kept_unarchived == 1
    assert report.deleted == 0


@pytest.mark.skipif(
    hasattr(os, "geteuid") and os.geteuid() == 0, reason="root reads a mode-000 file anyway"
)
async def test_an_unreadable_delivered_file_keeps_its_directory_and_the_run_goes_on(
    root: Path, storage: LocalFileStorage
) -> None:
    """A read failure is per directory: it must not abort the run for everything after it.

    Candidates are visited in a fixed name order, so a directory that raised would raise
    first on every hourly run and nothing sorted after it would ever be deleted.
    """
    blocked, first_after, second_after = sorted((uuid4(), uuid4(), uuid4()), key=str)
    blocked_directory = _workspace(root, blocked)
    after_directories = [_workspace(root, first_after), _workspace(root, second_after)]
    for order_id in (first_after, second_after):
        await _archive(storage, order_id)
    unreadable = blocked_directory / "song.mp3"
    unreadable.chmod(0)
    ledger = _Ledger(
        {order_id: _finished(order_id) for order_id in (blocked, first_after, second_after)}
    )
    try:
        report = await _sweep(root, ledger, storage)
    finally:
        unreadable.chmod(0o644)

    assert blocked_directory.is_dir()
    assert all(not directory.exists() for directory in after_directories)
    assert report.kept_unarchived == 1
    assert report.deleted_finished == 2
    assert report.archived_now == 0


async def test_a_delivered_file_already_gone_from_the_workspace_does_not_pin_it(
    root: Path, storage: LocalFileStorage
) -> None:
    """Keeping the directory would protect nothing for a file it does not hold."""
    order_id = uuid4()
    directory = _workspace(root, order_id)
    await _archive(storage, order_id)
    ledger = _Ledger({order_id: _finished(order_id, filenames=("song.mp3", "greeting-1.ogg"))})

    report = await _sweep(root, ledger, storage)

    assert not directory.exists()
    assert report.archived_now == 0


async def test_an_asset_row_naming_an_unsafe_filename_keeps_the_workspace(
    root: Path, storage: LocalFileStorage
) -> None:
    order_id = uuid4()
    directory = _workspace(root, order_id)
    hostile = WorkspaceOrder(
        state=OrderState.DELIVERED,
        updated_at=LONG_AGO,
        files=(ArchivedFile(filename="..", storage_key="orders/x/..", mime=_MIME),),
    )

    report = await _sweep(root, _Ledger({order_id: hostile}), storage)

    assert directory.is_dir()
    assert report.kept_unarchived == 1


# ---------------------------------------------------------------------------
# Orphans and things that are not ours
# ---------------------------------------------------------------------------
async def test_an_old_orphan_is_deleted_and_a_young_one_is_kept(
    root: Path, storage: LocalFileStorage
) -> None:
    old, young = uuid4(), uuid4()
    old_directory = _workspace(root, old, age=timedelta(days=8))
    young_directory = _workspace(root, young, age=timedelta(days=1))

    report = await _sweep(root, _Ledger(), storage)

    assert not old_directory.exists()
    assert young_directory.is_dir()
    assert report.deleted_orphans == 1
    assert report.kept_young_orphans == 1


async def test_an_orphan_removed_between_listing_and_judging_does_not_abort_the_run(
    root: Path, storage: LocalFileStorage, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The first ``stat`` of an orphan can fail; that orphan is kept, the rest are judged."""
    vanishing, old = sorted((uuid4(), uuid4()), key=str)
    vanishing_directory = _workspace(root, vanishing, age=timedelta(days=30))
    old_directory = _workspace(root, old, age=timedelta(days=30))
    listing = workspace_sweep._list_candidates

    def list_then_lose_one(
        root: Path, report: workspace_sweep.WorkspaceSweepReport
    ) -> list[tuple[UUID, Path]]:
        found = listing(root, report)
        shutil.rmtree(vanishing_directory)
        return found

    monkeypatch.setattr(workspace_sweep, "_list_candidates", list_then_lose_one)

    report = await _sweep(root, _Ledger(), storage)

    assert not old_directory.exists()
    assert report.kept_young_orphans == 1
    assert report.deleted_orphans == 1


def test_the_age_of_a_directory_that_cannot_be_stated_is_unknown(tmp_path: Path) -> None:
    assert workspace_sweep._newest_mtime(tmp_path / "gone") is None


async def test_an_orphan_with_one_fresh_file_deep_inside_is_still_young(
    root: Path, storage: LocalFileStorage
) -> None:
    order_id = uuid4()
    directory = _workspace(root, order_id, age=timedelta(days=30))
    nested = directory / "chunks"
    nested.mkdir()
    (nested / "chunk-0.mp3").write_bytes(b"just written")
    stamp = (NOW - timedelta(hours=1)).timestamp()
    os.utime(nested / "chunk-0.mp3", (stamp, stamp))
    os.utime(nested, ((NOW - timedelta(days=30)).timestamp(),) * 2)
    os.utime(directory, ((NOW - timedelta(days=30)).timestamp(),) * 2)

    report = await _sweep(root, _Ledger(), storage)

    assert directory.is_dir()
    assert report.kept_young_orphans == 1


async def test_entries_that_are_not_order_directories_are_left_alone(
    root: Path, storage: LocalFileStorage, tmp_path: Path
) -> None:
    stray_dir = root / "not-an-order"
    stray_dir.mkdir()
    stray_file = root / f"{uuid4()}"
    stray_file.write_bytes(b"a file, not a directory")
    braced = root / ("{" + str(uuid4()) + "}")
    braced.mkdir()
    target = tmp_path / "elsewhere"
    target.mkdir()
    (target / "precious.txt").write_text("keep me")
    link = root / str(uuid4())
    link.symlink_to(target, target_is_directory=True)
    for path in (stray_dir, braced, target):
        os.utime(path, ((NOW - timedelta(days=365)).timestamp(),) * 2)

    report = await _sweep(root, _Ledger(), storage)

    assert stray_dir.is_dir()
    assert stray_file.is_file()
    assert braced.is_dir()
    assert link.is_symlink()
    assert (target / "precious.txt").read_text() == "keep me"
    assert report.skipped_unrecognised == 4
    assert report.deleted == 0


async def test_a_root_that_is_not_a_workspace_directory_is_refused(
    tmp_path: Path, storage: LocalFileStorage
) -> None:
    """``AppContainer(workspace_root=Path())`` must never become ``rm -r .``."""
    elsewhere = tmp_path / "var"
    elsewhere.mkdir()
    order_id = uuid4()
    orphan = elsewhere / str(order_id)
    orphan.mkdir()
    os.utime(orphan, ((NOW - timedelta(days=365)).timestamp(),) * 2)

    report = await _sweep(elsewhere, _Ledger(), storage)

    assert orphan.is_dir()
    assert report.refused == "root_is_not_a_workspace_directory"
    assert report.scanned == 0


# ---------------------------------------------------------------------------
# Bounded, and honest in a dry run
# ---------------------------------------------------------------------------
async def test_one_run_deletes_at_most_the_batch_and_says_more_remain(
    root: Path, storage: LocalFileStorage
) -> None:
    for _ in range(5):
        _workspace(root, uuid4(), age=timedelta(days=30))

    first = await _sweep(root, _Ledger(), storage, batch_size=2)
    second = await _sweep(root, _Ledger(), storage, batch_size=2)
    third = await _sweep(root, _Ledger(), storage, batch_size=2)

    assert (first.deleted, first.is_batch_full) == (2, True)
    assert (second.deleted, second.is_batch_full) == (2, True)
    assert (third.deleted, third.is_batch_full) == (1, False)
    assert list(root.iterdir()) == []


async def test_a_dry_run_decides_everything_and_changes_nothing(
    root: Path, storage: LocalFileStorage, caplog: pytest.LogCaptureFixture
) -> None:
    finished, orphan, unarchived = uuid4(), uuid4(), uuid4()
    paths = [
        _workspace(root, finished),
        _workspace(root, orphan, age=timedelta(days=30)),
        _workspace(root, unarchived),
    ]
    await _archive(storage, finished)
    ledger = _Ledger({finished: _finished(finished), unarchived: _finished(unarchived)})

    with caplog.at_level("INFO", logger="bayram.runtime.workspace_sweep"):
        report = await _sweep(root, ledger, storage, dry_run=True)

    assert all(path.is_dir() for path in paths)
    assert report.dry_run is True
    assert (report.deleted_finished, report.deleted_orphans) == (2, 1)
    assert report.archived_now == 1
    # Counted as "would archive", and genuinely NOT archived.
    assert is_err(await storage.size(archive_key(unarchived, "song.mp3")))
    would = [record for record in caplog.records if "would delete" in record.getMessage()]
    assert len(would) == 3


async def test_the_ledger_is_asked_only_about_order_directories(
    root: Path, storage: LocalFileStorage
) -> None:
    order_id = uuid4()
    _workspace(root, order_id)
    (root / "README").write_text("not an order")
    ledger = _Ledger()

    await _sweep(root, ledger, storage)

    assert ledger.asked == [order_id]


async def test_an_empty_workspace_asks_the_database_nothing(
    root: Path, storage: LocalFileStorage
) -> None:
    ledger = _Ledger()

    report = await _sweep(root, ledger, storage)

    assert ledger.asked == []
    assert report.scanned == 0


async def test_a_re_archived_file_keeps_the_content_type_it_was_delivered_under(
    root: Path, tmp_path: Path
) -> None:
    """``mimetypes`` would flatten the lyric sheet's ``; charset=utf-8``; the row does not."""
    archive = tmp_path / "archive"
    archive.mkdir()
    recording = _RecordingPut(archive)
    order_id = uuid4()
    directory = _workspace(root, order_id)
    (directory / "lyrics.txt").write_text("the customer's own words", encoding="utf-8")
    sheet_mime = "text/plain; charset=utf-8"
    order = WorkspaceOrder(
        state=OrderState.DELIVERED,
        updated_at=LONG_AGO,
        files=(
            ArchivedFile(
                filename="lyrics.txt",
                storage_key=archive_key(order_id, "lyrics.txt"),
                mime=sheet_mime,
            ),
        ),
    )

    report = await _sweep(root, _Ledger({order_id: order}), recording)

    assert not directory.exists()
    assert report.archived_now == 1
    assert recording.content_types == {archive_key(order_id, "lyrics.txt"): sheet_mime}


async def test_an_asset_whose_recorded_key_is_not_its_own_keeps_the_workspace(
    root: Path, storage: LocalFileStorage
) -> None:
    """No reader looks anywhere but the rebuilt key, so a divergent row proves nothing."""
    order_id = uuid4()
    directory = _workspace(root, order_id)
    await _archive(storage, order_id)
    divergent = WorkspaceOrder(
        state=OrderState.DELIVERED,
        updated_at=LONG_AGO,
        files=(
            ArchivedFile(
                filename="song.mp3",
                storage_key=archive_key(order_id, "song.mp3"),
                mime=_MIME,
                is_key_divergent=True,
            ),
        ),
    )

    report = await _sweep(root, _Ledger({order_id: divergent}), storage)

    assert directory.is_dir()
    assert report.kept_unarchived == 1


# ---------------------------------------------------------------------------
# The cron reaches it
# ---------------------------------------------------------------------------
def _settings(tmp_path: Path, **overrides: Any) -> Settings:
    return Settings(
        _env_file=None,
        telegram_bot_token="t",
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'sweep.db'}",
        elevenlabs_api_key="k",
        llm_api_key="k",
        **overrides,
    )


@pytest.mark.parametrize("dry_run", [False, True])
async def test_the_hourly_retention_job_sweeps_the_workspace(tmp_path: Path, dry_run: bool) -> None:
    # Arrange — a real container: SQLite on disk, the real archive, the real workspace root.
    container = await build_container(
        _settings(tmp_path, workspace_sweep_dry_run=dry_run),
        data_root=tmp_path / "var",
        with_providers=False,
    )
    try:
        delivered = new_order(state=OrderState.BRIEF_READY)
        await container.repository.create_order(delivered)
        await container.repository.set_order_state(
            delivered.id, OrderState.DELIVERED, now=datetime.now(UTC)
        )
        live = new_order(state=OrderState.BRIEF_READY)
        await container.repository.create_order(live)
        delivered_dir = _workspace(container.workspace_root, delivered.id)
        live_dir = _workspace(container.workspace_root, live.id)
        orphan_dir = _workspace(container.workspace_root, uuid4(), age=timedelta(days=30))
        orphan_stamp = (datetime.now(UTC) - timedelta(days=30)).timestamp()
        for path in (*orphan_dir.iterdir(), orphan_dir):
            os.utime(path, (orphan_stamp, orphan_stamp))

        # Act — eight days on, past the EPHEMERAL window but nowhere near any row's clock.
        summary = await run_retention_sweep(
            {"container": container}, now=datetime.now(UTC) + timedelta(days=8)
        )
    finally:
        await container.aclose()

    # Assert
    workspace = summary["workspace"]
    assert workspace["error"] is None
    assert workspace["dry_run"] is dry_run
    assert workspace["deleted_finished"] == 1
    assert workspace["deleted_orphans"] == 1
    assert workspace["kept_live"] == 1
    assert live_dir.is_dir()
    assert delivered_dir.exists() is dry_run
    assert orphan_dir.exists() is dry_run
    # The database clocks' own record is untouched by the workspace leg.
    assert summary["error"] is None


async def test_a_failing_workspace_sweep_does_not_fail_the_retention_job(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    container = await build_container(
        _settings(tmp_path), data_root=tmp_path / "var", with_providers=False
    )
    _workspace(container.workspace_root, uuid4())

    async def _broken(self: object, order_ids: Sequence[UUID]) -> Mapping[UUID, WorkspaceOrder]:
        raise RuntimeError("the database went away mid-run")

    monkeypatch.setattr("bayram.db.workspace.SqlWorkspaceLedger.orders", _broken)
    try:
        summary = await run_retention_sweep({"container": container}, now=datetime.now(UTC))
    finally:
        await container.aclose()

    assert summary["workspace"] == {"enabled": True, "error": "RuntimeError"}
    assert summary["error"] is None
    assert len(list(container.workspace_root.iterdir())) == 1


async def test_the_kill_switch_skips_the_workspace_and_nothing_else(tmp_path: Path) -> None:
    container = await build_container(
        _settings(tmp_path, workspace_sweep_enabled=False),
        data_root=tmp_path / "var",
        with_providers=False,
    )
    orphan_dir = _workspace(container.workspace_root, uuid4())
    stamp = (datetime.now(UTC) - timedelta(days=30)).timestamp()
    for path in (*orphan_dir.iterdir(), orphan_dir):
        os.utime(path, (stamp, stamp))
    try:
        summary = await run_retention_sweep({"container": container}, now=datetime.now(UTC))
    finally:
        await container.aclose()

    assert summary["workspace"] == {"enabled": False, "error": None}
    assert orphan_dir.is_dir()
    # The database clocks ran regardless.
    assert summary["error"] is None


async def test_the_batch_comes_from_settings(tmp_path: Path) -> None:
    container = await build_container(
        _settings(tmp_path, workspace_sweep_batch=1),
        data_root=tmp_path / "var",
        with_providers=False,
    )
    stamp = (datetime.now(UTC) - timedelta(days=30)).timestamp()
    orphans = [_workspace(container.workspace_root, uuid4()) for _ in range(2)]
    for orphan in orphans:
        for path in (*orphan.iterdir(), orphan):
            os.utime(path, (stamp, stamp))
    try:
        summary = await run_retention_sweep({"container": container}, now=datetime.now(UTC))
    finally:
        await container.aclose()

    assert summary["workspace"]["deleted_orphans"] == 1
    assert summary["workspace"]["is_batch_full"] is True
    assert sum(orphan.exists() for orphan in orphans) == 1


def test_the_shipped_batch_setting_is_the_sweeps_own_default(tmp_path: Path) -> None:
    assert _settings(tmp_path).workspace_sweep_batch == DEFAULT_WORKSPACE_SWEEP_BATCH
    assert _settings(tmp_path).workspace_sweep_enabled is True
    assert _settings(tmp_path).workspace_sweep_dry_run is False
