"""The EPHEMERAL clock: deleting ``var/workspace/{order_id}`` once nothing needs it.

``WEB_AND_MINI_APP_BUILD_PLAN §4.0 F7``. Every render writes its working copy into a
per-order directory — the raw vendor download, the normalised and branded songs, the voice
notes, the cover, the lyric sheet, the lyric card image rendered at delivery — and until this
module nothing ever deleted one. The archive copy of the delivered files is swept on the paid
12-month clock (:mod:`bayram.db.purge`), but the workspace copy of the SAME song, plus every
intermediate render beside it, stayed on disk for ever: a privacy-notice promise the purge
kept for one copy and broke for the other, and a disk that grew by one render per sale.

**What the workspace is, in FIL-7's vocabulary.** ``RetentionPolicy.ephemeral_days`` was
written for "user voice input and intermediate renders", and no write site ever stamped it,
because the data it describes was never a row — it is this directory. So this sweep is the
EPHEMERAL clock: the grace period below IS
``RetentionPolicy.days_for(RetentionClass.EPHEMERAL)`` (7 days by default), and the class
stops being a promise nothing keeps.

**When a directory may go — all three must hold:**

1. **The order is finished.** ``DELIVERED``, ``FAILED`` or ``CANCELLED`` — the three states
   :data:`bayram.admin.serializers.stage_plan` already treats as terminal. A ``DRAFT`` through
   ``GENERATING`` order is never touched, however old: a render in flight is reading and
   writing these files right now.
2. **It has been finished for the whole grace window,** counted from ``orders.updated_at``.
   "Terminal" is not quite final in this codebase. ``FAILED`` can be retried out of
   (``repository._set_order_state`` clears ``failed_reason`` on that transition for exactly
   that case), and a ``DELIVERED`` order is re-entered whenever its job runs again — an ARQ
   retry of a send Telegram refused, a resume racing a 🎬 press, a job re-enqueued by hand —
   and :meth:`bayram.pipeline.orchestrator.KitPipeline._replay` then hands the stored kit to
   ``deliver_kit``, which reads the WORKSPACE (``FSInputFile(asset.path)``). The retry ladder
   is minutes long and a result is kept in Redis for an hour; seven days is two orders of
   magnitude past both. A move out of the terminal state bumps ``updated_at`` and restarts
   the window.
3. **Every delivered file in it has a copy in the archive.** For each ``assets`` row of the
   order whose file is present in the directory, the archive must hold an object of the same
   size under the row's key. Where it does not — archival is best effort, and a storage outage
   during ``persist_kit`` costs the operator the backup and nothing else — the sweep first
   COPIES the file into the archive (the same ``put`` ``archive_assets`` would have made) and
   deletes the directory only if that copy landed. A file it cannot archive keeps the whole
   directory; the 12-month purge eventually deletes the asset row, at which point the file is
   no longer something the order is owed and the directory goes on the next run.

**And after it goes, a late replay still works.** ``KitPipeline._replay`` now restores any
missing delivered file from the archive into the workspace before handing the kit over
(:func:`bayram.pipeline.assembly.restore_workspace`), so the workspace has become a cache of
the archive rather than the only copy delivery can read. That is what makes the grace window
a cost choice instead of a correctness bound.

**Orphans.** A directory named for an order that no longer exists — an abandoned draft the
14-day purge deleted, an order erased on request — has nothing to protect and nobody to keep
it for. It goes once the newest file in it is older than the same grace window; the age test
is there only so a directory being written in the same second its order row is committed
cannot be mistaken for one. A name that is not a UUID, or an entry that is not a plain
directory (a stray file, a symlink), is NOT ours to judge: it is counted, logged once per run
and left alone.

**Bounded and observable like every other purge.** At most ``batch_size`` directories are
deleted per run (a first run on a host with a year of renders must not hold a worker slot
while it unlinks a year of files), ``is_batch_full`` says when more remain, and one summary
line per run carries every count — the same shape as ``db.purge``'s "retention purge
complete". With ``dry_run`` every decision is made and logged, per directory, exactly as it
would be acted on, and nothing is deleted or archived: the lever an operator pulls before
trusting a destructive job on a host it has never run on (``BAYRAM_WORKSPACE_SWEEP_DRY_RUN``).
``BAYRAM_WORKSPACE_SWEEP_ENABLED=false`` is the kill switch and
``BAYRAM_WORKSPACE_SWEEP_BATCH`` the per-run cap; both are read by the caller,
:func:`bayram.runtime.retention_job.run_retention_sweep`, not here.
"""

from __future__ import annotations

import asyncio
import os
import re
import shutil
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from pathlib import Path
from typing import Final, Protocol
from uuid import UUID

from bayram.contracts import OrderState, Storage, is_err
from bayram.db.retention import RetentionClass, RetentionPolicy
from bayram.db.workspace import ArchivedFile, WorkspaceOrder
from bayram.logging import get_logger

__all__ = [
    "DEFAULT_WORKSPACE_SWEEP_BATCH",
    "TERMINAL_ORDER_STATES",
    "WorkspaceLedger",
    "WorkspaceSweepReport",
    "SweepVerdict",
    "sweep_workspaces",
    "workspace_grace",
]

_LOG = get_logger(__name__)

#: Directories deleted per run, at most. Hourly, so 200 is 4 800 a day — far above the sale
#: rate, which is what lets a first run's backlog drain in days without one long run. The
#: shipped value of ``Settings.workspace_sweep_batch``, which production passes explicitly.
DEFAULT_WORKSPACE_SWEEP_BATCH: Final[int] = 200

#: The states after which nothing renders into a workspace again. Spelled as members, not
#: literals, for the reason ``db.purge`` gives: the enum is the single definition.
TERMINAL_ORDER_STATES: Final[frozenset[OrderState]] = frozenset(
    {OrderState.DELIVERED, OrderState.FAILED, OrderState.CANCELLED}
)

#: The only name a directory this sweep deletes may carry. Anything else under the root was
#: not made by :func:`bayram.pipeline.assembly.order_workspace` and is not ours to remove.
_EXPECTED_ROOT_NAME: Final[str] = "workspace"

#: What a delivered filename may look like before it is joined onto a real directory — the
#: same narrow shape ``db.purge._ARCHIVED_FILENAME`` accepts. A stored path is data.
_SAFE_FILENAME: Final[re.Pattern[str]] = re.compile(r"^[A-Za-z0-9_-][A-Za-z0-9._-]{0,127}$")


class SweepVerdict(StrEnum):
    """Why one directory was deleted or kept. Also the log line's ``verdict`` field."""

    DELETE_FINISHED = "delete_finished"
    DELETE_ORPHAN = "delete_orphan"
    KEEP_LIVE = "keep_live"
    KEEP_IN_GRACE = "keep_in_grace"
    KEEP_YOUNG_ORPHAN = "keep_young_orphan"
    KEEP_UNARCHIVED = "keep_unarchived"


class WorkspaceLedger(Protocol):
    """The read the sweep needs. :class:`bayram.db.workspace.SqlWorkspaceLedger` in prod."""

    async def orders(self, order_ids: Sequence[UUID]) -> Mapping[UUID, WorkspaceOrder]: ...


@dataclass(slots=True)
class WorkspaceSweepReport:
    """Every count of one run. Mutable while the run builds it; logged and returned once."""

    dry_run: bool
    batch_size: int
    scanned: int = 0
    deleted_finished: int = 0
    deleted_orphans: int = 0
    kept_live: int = 0
    kept_in_grace: int = 0
    kept_young_orphans: int = 0
    kept_unarchived: int = 0
    #: Delivered files copied into the archive because the render-time ``put`` never landed.
    #: Non-zero means the archive had a hole that only the workspace could fill.
    archived_now: int = 0
    #: Entries under the root that are not ``{uuid}`` directories, left alone.
    skipped_unrecognised: int = 0
    #: Directories the sweep decided to delete and could not.
    delete_failures: int = 0
    #: True when the run stopped at ``batch_size`` with candidates still unvisited.
    is_batch_full: bool = False
    #: Set when the sweep refused to run at all (see :func:`sweep_workspaces`).
    refused: str | None = None
    _verdicts: list[tuple[UUID, SweepVerdict]] = field(default_factory=list, repr=False)

    @property
    def deleted(self) -> int:
        return self.deleted_finished + self.deleted_orphans

    def as_log_dict(self) -> dict[str, object]:
        """JSON-safe. Carries counts only — never an order id, never a path."""
        return {
            "dry_run": self.dry_run,
            "batch_size": self.batch_size,
            "scanned": self.scanned,
            "deleted_finished": self.deleted_finished,
            "deleted_orphans": self.deleted_orphans,
            "kept_live": self.kept_live,
            "kept_in_grace": self.kept_in_grace,
            "kept_young_orphans": self.kept_young_orphans,
            "kept_unarchived": self.kept_unarchived,
            "archived_now": self.archived_now,
            "skipped_unrecognised": self.skipped_unrecognised,
            "delete_failures": self.delete_failures,
            "is_batch_full": self.is_batch_full,
            "refused": self.refused,
        }


def workspace_grace(policy: RetentionPolicy) -> timedelta:
    """The EPHEMERAL period, as the sweep's grace window. The one place the two meet."""
    return timedelta(days=policy.days_for(RetentionClass.EPHEMERAL))


async def sweep_workspaces(
    *,
    root: Path,
    ledger: WorkspaceLedger,
    storage: Storage,
    now: datetime,
    grace: timedelta,
    batch_size: int = DEFAULT_WORKSPACE_SWEEP_BATCH,
    dry_run: bool = False,
) -> WorkspaceSweepReport:
    """Delete every workspace directory nothing needs any more, up to ``batch_size`` of them.

    Raises only what ``ledger`` raises: a database that cannot be read is not a reason to
    guess, and the caller (:func:`bayram.runtime.retention_job.run_retention_sweep`) catches
    and records it. Filesystem and archive failures are per directory, logged and counted.

    **Refuses — deletes nothing and says so — when ``root`` is not a directory named
    ``workspace``.** Every caller in production passes ``AppContainer.workspace_root``, which
    is ``{data_root}/workspace``; a container built by hand with ``Path()`` would otherwise
    point a recursive delete at the current directory, and a guard that costs one comparison
    is cheaper than trusting every future construction site.
    """
    if batch_size < 1:
        raise ValueError(f"batch_size must be positive, got {batch_size!r}")
    report = WorkspaceSweepReport(dry_run=dry_run, batch_size=batch_size)
    if root.name != _EXPECTED_ROOT_NAME or not root.is_dir():
        report.refused = "root_is_not_a_workspace_directory"
        _LOG.warning(
            "workspace sweep refused: the root is not a workspace directory",
            extra={"root_name": root.name, "is_dir": root.is_dir()},
        )
        return report

    candidates = await asyncio.to_thread(_list_candidates, root, report)
    known = await ledger.orders([order_id for order_id, _ in candidates]) if candidates else {}

    for index, (order_id, directory) in enumerate(candidates):
        if report.deleted + report.delete_failures >= batch_size:
            report.is_batch_full = index < len(candidates)
            break
        order = known.get(order_id)
        verdict = await _judge(
            order_id, directory, order, storage=storage, now=now, grace=grace, report=report
        )
        await _act(order_id, directory, verdict, report=report)

    _LOG.info("workspace sweep complete", extra=report.as_log_dict())
    return report


def _list_candidates(root: Path, report: WorkspaceSweepReport) -> list[tuple[UUID, Path]]:
    """Every ``{uuid}`` directory directly under ``root``, oldest name-sort first.

    Symlinks are NOT followed and NOT candidates: ``rmtree`` refuses a symlinked root anyway,
    and a link under the workspace is something somebody made by hand on purpose.
    """
    found: list[tuple[UUID, Path]] = []
    with os.scandir(root) as entries:
        for entry in entries:
            report.scanned += 1
            order_id = _as_uuid(entry.name)
            if order_id is None or not entry.is_dir(follow_symlinks=False):
                report.skipped_unrecognised += 1
                continue
            found.append((order_id, Path(entry.path)))
    if report.skipped_unrecognised:
        _LOG.info(
            "workspace sweep left entries it does not recognise",
            extra={"skipped_unrecognised": report.skipped_unrecognised},
        )
    found.sort(key=lambda pair: pair[1].name)
    return found


def _as_uuid(name: str) -> UUID | None:
    try:
        parsed = UUID(name)
    except ValueError:
        return None
    # ``UUID`` accepts braces, urn prefixes and missing hyphens; ``order_workspace`` writes
    # only the canonical form, so only the canonical form is ours.
    return parsed if str(parsed) == name else None


async def _judge(
    order_id: UUID,
    directory: Path,
    order: WorkspaceOrder | None,
    *,
    storage: Storage,
    now: datetime,
    grace: timedelta,
    report: WorkspaceSweepReport,
) -> SweepVerdict:
    if order is None:
        newest = await asyncio.to_thread(_newest_mtime, directory)
        if newest is None:
            # The directory could not be stat'ed: gone since the listing, or unreadable. An
            # age we cannot read is never old enough to delete on; count it young and move
            # on, so one bad entry cannot stall every directory sorted after it.
            _LOG.warning(
                "workspace sweep could not read an orphan directory's age; keeping it",
                extra={"order_id": str(order_id)},
            )
            return SweepVerdict.KEEP_YOUNG_ORPHAN
        if now - newest >= grace:
            return SweepVerdict.DELETE_ORPHAN
        return SweepVerdict.KEEP_YOUNG_ORPHAN
    if order.state not in TERMINAL_ORDER_STATES:
        return SweepVerdict.KEEP_LIVE
    if now - _aware(order.updated_at) < grace:
        return SweepVerdict.KEEP_IN_GRACE
    for archived in order.files:
        if not await _is_safe_in_archive(order_id, directory, archived, storage, report):
            return SweepVerdict.KEEP_UNARCHIVED
    return SweepVerdict.DELETE_FINISHED


async def _is_safe_in_archive(
    order_id: UUID,
    directory: Path,
    archived: ArchivedFile,
    storage: Storage,
    report: WorkspaceSweepReport,
) -> bool:
    """True when deleting this workspace cannot lose this delivered file.

    A file absent from the workspace is trivially safe — the directory holds nothing for it,
    so keeping the directory would protect nothing. A file present must be in the archive at
    the same size; if it is not, it is archived now (or, in a dry run, counted as if it
    would be) and the answer is whether that landed.
    """
    if _SAFE_FILENAME.fullmatch(archived.filename) is None:
        # A row naming a shape the pipeline never writes. Refuse to reason about it and keep
        # the directory: guessing here is a delete decision taken on unvalidated data.
        _LOG.warning(
            "workspace sweep kept a directory over an unrecognised asset filename",
            extra={"order_id": str(order_id), "filename_chars": len(archived.filename)},
        )
        return False
    if archived.is_key_divergent:
        # The row records a key that is not the one every archive reader rebuilds. Neither
        # key can be trusted to be the copy a replay will find, so nothing is deleted.
        _LOG.warning(
            "workspace sweep kept a directory over an asset whose recorded key is not its own",
            extra={"order_id": str(order_id), "asset_filename": archived.filename},
        )
        return False
    local = directory / archived.filename
    local_size = await asyncio.to_thread(_size_or_none, local)
    if local_size is None:
        return True
    stored = await storage.size(archived.storage_key)
    if not is_err(stored) and stored.value == local_size:
        return True
    if report.dry_run:
        report.archived_now += 1
        return True
    try:
        data = await asyncio.to_thread(local.read_bytes)
    except OSError as exc:
        # Unreadable (permissions, I/O error) or gone since the size check. The file is not
        # in the archive, so the directory is kept, and the failure stays per directory.
        # Raising here would abort the whole run, and because candidates are visited in a
        # fixed name order, the same directory would abort every hourly run after it.
        _LOG.warning(
            "workspace sweep could not read a delivered file to archive it; keeping it",
            extra={
                "order_id": str(order_id),
                "asset_filename": archived.filename,
                "failure": type(exc).__name__,
            },
        )
        return False
    put = await storage.put(archived.storage_key, data, content_type=archived.mime)
    if is_err(put):
        _LOG.warning(
            "workspace sweep could not archive a delivered file; keeping the workspace",
            extra={"order_id": str(order_id), **put.error.to_log_dict()},
        )
        return False
    report.archived_now += 1
    _LOG.warning(
        "workspace sweep archived a delivered file the render never archived",
        extra={"order_id": str(order_id), "asset_filename": archived.filename},
    )
    return True


async def _act(
    order_id: UUID, directory: Path, verdict: SweepVerdict, *, report: WorkspaceSweepReport
) -> None:
    match verdict:
        case SweepVerdict.KEEP_LIVE:
            report.kept_live += 1
            return
        case SweepVerdict.KEEP_IN_GRACE:
            report.kept_in_grace += 1
            return
        case SweepVerdict.KEEP_YOUNG_ORPHAN:
            report.kept_young_orphans += 1
            return
        case SweepVerdict.KEEP_UNARCHIVED:
            report.kept_unarchived += 1
            return
        case SweepVerdict.DELETE_FINISHED | SweepVerdict.DELETE_ORPHAN:
            pass
    # Per directory, at INFO, with the order id and never the path: the order id is the
    # handle an operator needs to answer "where did this render go?", and it is already on
    # every log line the render itself wrote.
    extra = {"order_id": str(order_id), "verdict": verdict.value, "dry_run": report.dry_run}
    if report.dry_run:
        _LOG.info("workspace sweep would delete a directory", extra=extra)
    else:
        try:
            await asyncio.to_thread(shutil.rmtree, directory)
        except OSError as exc:
            report.delete_failures += 1
            _LOG.error(
                "workspace sweep could not delete a directory",
                extra={**extra, "failure": type(exc).__name__},
            )
            return
        _LOG.info("workspace sweep deleted a directory", extra=extra)
    if verdict is SweepVerdict.DELETE_ORPHAN:
        report.deleted_orphans += 1
    else:
        report.deleted_finished += 1


def _newest_mtime(directory: Path) -> datetime | None:
    """The newest modification instant anywhere in the tree, the directory itself included.

    ``None`` when the directory itself cannot be stat'ed (removed since the listing, or
    unreadable). Entries inside it that cannot be stat'ed are skipped, and ``os.walk``
    ignores errors listing subdirectories by default.
    """
    try:
        newest = directory.stat().st_mtime
    except OSError:
        return None
    for current, dirnames, filenames in os.walk(directory, followlinks=False):
        for name in (*dirnames, *filenames):
            try:
                newest = max(newest, (Path(current) / name).lstat().st_mtime)
            except OSError:
                continue
    return datetime.fromtimestamp(newest, tz=UTC)


def _size_or_none(path: Path) -> int | None:
    try:
        status = path.lstat()
    except OSError:
        return None
    # A symlink or a directory where a delivered file should be is not a file we can archive
    # or lose; treat it like absence rather than reading through it.
    if not path.is_file() or path.is_symlink():
        return None
    return status.st_size


def _aware(instant: datetime) -> datetime:
    """SQLite hands back naive datetimes; ``UtcDateTime`` stores UTC either way."""
    return instant if instant.tzinfo is not None else instant.replace(tzinfo=UTC)
