"""The job that makes the FIL-7 retention schedule actually run.

Everything under it already existed and none of it had ever executed. ``purge_expired``
was complete, tested and called by nothing: ``WorkerSettings`` registered one function and
no ``cron_jobs``, so every retention clock in the schema was decorative. This module is the
caller, and the hourly ``cron`` entry in :mod:`bayram.runtime.jobs` is the thing that fires it.

It exists as its own module rather than as another function in ``jobs.py`` because it
shares nothing with the kit job: no ``Bot``, no chat, no progress sink, no FSM session, no
retry ladder. The only thing the two have in common is the ARQ context, and joining them
would drag ``aiogram`` into the one job that has no user waiting on it.

**Three things it does that the report alone cannot.**

*It deletes the bytes.* ``purge_expired`` deliberately returns storage keys instead of
deleting the objects itself — it owns rows, not a bucket, and must not half-succeed by
deleting bytes and then failing to commit (see :mod:`bayram.db.purge`). That design was
correct and load-bearing and had no counterpart: with no caller, an archived song's row
vanished on schedule and its file stayed on disk forever. The deletion loop below is that
counterpart.

*It records the mismatch rather than smoothing it over.* ``storage_keys_returned`` and
``storage_keys_deleted`` are written as two numbers. When they differ, bytes were orphaned,
and that is the exact failure this job exists to make visible — an averaged "objects
cleaned up" figure would have hidden it. Every failing delete is logged individually, with
its error, before the count is incremented.

*It writes a row for a FAILED sweep too.* A run that returned ``Err`` is the run an
operator most needs to see; recording nothing would make it indistinguishable from a
scheduler that stopped firing, which is the one thing ``purge_runs`` exists to tell apart.

*It sweeps the workspace too.* The archive is not the only copy of a song: every render
also leaves its working directory under ``var/workspace/{order_id}``, and nothing ever
deleted one (``WEB_AND_MINI_APP_BUILD_PLAN §4.0 F7``). That sweep is the EPHEMERAL clock and
lives in :mod:`bayram.runtime.workspace_sweep`; it runs here, after the purge and the object
deletes, because it needs exactly what this job already has — the container's storage, its
session factory and an hourly, ``unique``, single-try slot — and a second cron over the same
host would be a second schedule to keep off every other entry's minute. It is ISOLATED from
the purge in both directions: it runs whether or not the purge succeeded (a broken clock in
the database is no reason to keep a disk full of renders), and anything it raises is logged
and summarised under ``workspace`` without touching ``error`` or the ``purge_runs`` row,
which remain the record of the database clocks alone.

*It sweeps New Year cards too* (NEW_YEAR_CARDS_SPEC §3.2), in its own isolated leg after the
workspace: the stuck-row reaper (``queued``/``rendering`` past the derived job timeout + 60 s is
failed with ``timeout`` and refunded), the purge (each expired card's files deleted one by one,
and the row only once every file is gone — otherwise it is counted as ``card_files_pending``
and retried next hour, so no MP4 with a name drawn on it is orphaned), the stale budget rows,
and the card scratch directories a hard kill left behind. Like the workspace sweep it never
touches ``error`` or the ``purge_runs`` row, and anything it raises is logged and summarised
under ``newyear``.

Note on today's honest zero: nothing writes ``assets.storage_key`` yet (the repository's
asset replace path does not set it), so ``purge_expired`` hands back an empty tuple and
this job records deleting zero keys. That is the truth about today and it is recorded as
such — not asserted away — and the loop is already correct for the day the column starts
being written.
"""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import time
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Final

from bayram.cards.policy import newyear_job_timeout_s
from bayram.cards.ports import CardRow
from bayram.contracts import Result, is_err
from bayram.db.admin import retention as retention_queries
from bayram.db.base import utc_now
from bayram.db.enums import PurgeTrigger
from bayram.db.name_video_purchases import sweep_purchases
from bayram.db.name_videos import clear_leaked_photos, delete_stale_video_budgets
from bayram.db.newyear_cards import delete_stale_budgets
from bayram.db.purge import DEFAULT_PURGE_BATCH_SIZE, PurgeReport, purge_expired
from bayram.db.retention import resolve_retention_policy
from bayram.db.workspace import SqlWorkspaceLedger
from bayram.errors import PipelineError
from bayram.logging import get_logger
from bayram.namevideo.policy import (
    name_video_job_timeout_s,
    namevideo_root,
    resolve_name_video_policy,
)
from bayram.namevideo.ports import VideoRow
from bayram.namevideo.service import restore_paid_credit
from bayram.runtime.container import AppContainer
from bayram.runtime.namevideo_job import sweep_namevideo_scratch
from bayram.runtime.newyear_job import sweep_newyear_scratch
from bayram.runtime.workspace_sweep import sweep_workspaces, workspace_grace
from bayram.storage import (
    NAMEVIDEO_KEY_PREFIX,
    CardFilename,
    LocalFileStorage,
    NameVideoFilename,
    card_key,
    namevideo_key,
)

__all__ = [
    "run_retention_sweep",
    "RETENTION_JOB_NAME",
    "RETENTION_CRON_MINUTE",
    "StorageSweepResult",
    "reap_stuck_newyear_cards",
    "reap_stuck_name_videos",
    "sweep_name_videos",
    "sweep_newyear_cards",
    "sweep_tts_cache",
]

_LOG = get_logger(__name__)

#: ARQ dispatches by function name, so the enqueue side (``POST /api/retention/run``) and
#: the worker side must agree on this exact string. Asserted against the function at import.
RETENTION_JOB_NAME: Final[str] = "run_retention_sweep"

#: Minute past the hour the cron fires. Deliberately not ``:00``: every other scheduled
#: thing in the world fires on the hour, and a bounded sweep of five tables has no reason
#: to queue behind them.
RETENTION_CRON_MINUTE: Final[int] = 17

#: The kit job's context key, re-stated rather than imported. Importing it from ``jobs``
#: would make this module depend on the one that depends on it.
CONTAINER_CTX_KEY: Final[str] = "container"
#: The worker's ``Bot``, re-stated for the same reason (``jobs.BOT_CTX_KEY``).
_BOT_CTX_KEY: Final[str] = "bot"


@dataclass(frozen=True, slots=True)
class StorageSweepResult:
    """How the object-store leg went. Two numbers, never collapsed into one.

    ``deleted < len(keys)`` means bytes were orphaned. Reporting only "objects cleaned up"
    would make that arithmetically invisible, which is the failure this job exists to
    surface.
    """

    deleted: int = 0
    failed: int = 0


def _as_trigger(value: object) -> PurgeTrigger:
    """Coerce whatever the queue handed over into a ``PurgeTrigger``.

    ARQ round-trips job kwargs through a serializer, and the admin enqueue side may well
    send a plain string. An unrecognised value is recorded as ``CRON`` with a warning
    rather than raising: the sweep itself is the important part, and refusing to run a
    legally required purge over a mislabelled trigger would be the wrong trade.
    """
    if isinstance(value, PurgeTrigger):
        return value
    if isinstance(value, str):
        try:
            return PurgeTrigger(value)
        except ValueError:
            pass
    _LOG.warning(
        "unrecognised purge trigger; recording it as cron",
        extra={"trigger": repr(value)},
    )
    return PurgeTrigger.CRON


def _require_container(ctx: Mapping[str, Any]) -> AppContainer:
    container = ctx.get(CONTAINER_CTX_KEY)
    if not isinstance(container, AppContainer):
        raise PipelineError(
            "worker context is missing a usable 'container'",
            context={"key": CONTAINER_CTX_KEY, "found": type(container).__name__},
        )
    return container


async def _delete_objects(container: AppContainer, keys: tuple[str, ...]) -> StorageSweepResult:
    """Delete every key the purge handed back. Never raises; logs each failure by itself.

    Failures do not stop the loop. One unreachable object must not strand the other four
    hundred, and the run's job is to remove as much as it can and then report honestly on
    what is left — which the caller does by writing both counts to the row.
    """
    deleted = 0
    failed = 0
    for key in keys:
        removed = await container.storage.delete(key)
        if is_err(removed):
            failed += 1
            # Logged one by one, with the storage layer's own error. A summary count alone
            # would say bytes leaked and never say which bytes, and the key is the only
            # handle an operator has for a manual sweep.
            #
            # This is a DELIBERATE asymmetry with ``bayram.db.purge._purge``, which excludes
            # ``storage_keys`` from its success line because "an object key is the only
            # thing standing between a signed URL and someone else's birthday song". The
            # difference is the path: on success the bytes are gone and the key buys an
            # attacker a 404, while on failure the object is still there and orphaned, and
            # unrecoverable without its key. One key per failure, on an ERROR line, is the
            # smallest thing that makes the manual sweep possible. The key is not repeated
            # as a separate field — ``to_log_dict`` already carries it, and the duplicate
            # was unintentional.
            _LOG.error(
                "an expired object could not be deleted from storage",
                extra=removed.error.to_log_dict(),
            )
            continue
        deleted += 1
    return StorageSweepResult(deleted=deleted, failed=failed)


async def _record(
    container: AppContainer,
    *,
    report: PurgeReport,
    trigger: PurgeTrigger,
    tally: StorageSweepResult,
    duration_ms: int,
    triggered_by_username: str | None,
    error_code: str | None,
) -> None:
    """Write the ``purge_runs`` row. Never raises — the sweep already happened.

    A failure here loses the record of a purge that did occur, which is bad, but raising
    would additionally hand ARQ a failed job for work that succeeded and get the whole
    thing retried. The failure is logged with its cause instead.
    """
    try:
        async with container.require_session_factory().begin() as session:
            await retention_queries.record_run(
                session,
                report=report,
                trigger=trigger,
                duration_ms=duration_ms,
                storage_keys_deleted=tally.deleted,
                storage_delete_failures=tally.failed,
                triggered_by_username=triggered_by_username,
                error_code=error_code,
            )
    except Exception as exc:
        _LOG.error(
            "the retention sweep ran but its record could not be written",
            extra={"trigger": trigger.value, "failure": repr(exc)},
            exc_info=exc,
        )


def _summary(
    *,
    report: PurgeReport,
    trigger: PurgeTrigger,
    tally: StorageSweepResult,
    duration_ms: int,
    error_code: str | None,
) -> dict[str, Any]:
    """The JSON-safe dict ARQ stores as the job result, and the log line's body."""
    return {
        "trigger": trigger.value,
        "duration_ms": duration_ms,
        "rows_affected": report.total_rows_affected,
        "storage_keys_returned": len(report.storage_keys),
        "storage_keys_deleted": tally.deleted,
        "storage_delete_failures": tally.failed,
        "is_batch_full": report.has_work_remaining,
        "error": error_code,
    }


async def run_retention_sweep(
    ctx: Mapping[str, Any],
    *,
    trigger: PurgeTrigger = PurgeTrigger.CRON,
    triggered_by_username: str | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Run every retention clock once, delete the bytes behind it, and record the run.

    ``trigger`` defaults to ``CRON`` because ARQ's ``cron()`` invokes a job with the context
    and nothing else; the manual and erasure paths pass their own and are accountable
    differently (see :class:`bayram.db.enums.PurgeTrigger`).

    ``now`` is injectable for the same reason ``purge_expired`` takes it: a test advances
    thirteen months instead of waiting for them.

    Returns a JSON-safe summary. Raises only ``PipelineError`` when the worker was wired
    up wrong — a startup bug, not a run-time one.
    """
    container = _require_container(ctx)
    resolved_trigger = _as_trigger(trigger)
    ran_at = now or utc_now()
    started = time.monotonic()

    outcome = await purge_expired(
        container.require_session_factory(),
        now=ran_at,
        policy=resolve_retention_policy(container.settings),
        batch_size=DEFAULT_PURGE_BATCH_SIZE,
    )
    report, error_code = _unpack(outcome, ran_at=ran_at)
    tally = await _delete_objects(container, report.storage_keys)
    duration_ms = int((time.monotonic() - started) * 1000)

    await _record(
        container,
        report=report,
        trigger=resolved_trigger,
        tally=tally,
        duration_ms=duration_ms,
        triggered_by_username=triggered_by_username,
        error_code=error_code,
    )
    summary = _summary(
        report=report,
        trigger=resolved_trigger,
        tally=tally,
        duration_ms=duration_ms,
        error_code=error_code,
    )
    _LOG.info("retention sweep finished", extra=summary)
    summary["workspace"] = await _sweep_workspace(container, now=ran_at)
    summary["newyear"] = await sweep_newyear_cards(container, now=ran_at, bot=ctx.get(_BOT_CTX_KEY))
    summary["namevideo"] = await sweep_name_videos(container, now=ran_at, bot=ctx.get(_BOT_CTX_KEY))
    return summary


async def _sweep_workspace(container: AppContainer, *, now: datetime) -> dict[str, Any]:
    """Run the EPHEMERAL clock over ``var/workspace``. Never raises; see the module docstring.

    The grace window is the retention policy's EPHEMERAL period, resolved from the same
    settings the purge's policy is, so the two can never be configured apart.

    ``BAYRAM_WORKSPACE_SWEEP_ENABLED=false`` is the kill switch: the sweep is not called at
    all and the summary says ``enabled: false``, so a job result read back later tells
    "switched off" apart from "ran and found nothing to delete".
    """
    settings = container.settings
    if not settings.workspace_sweep_enabled:
        _LOG.info("workspace sweep skipped: switched off", extra={"enabled": False})
        return {"enabled": False, "error": None}
    try:
        report = await sweep_workspaces(
            root=container.workspace_root,
            ledger=SqlWorkspaceLedger(container.require_session_factory()),
            storage=container.storage,
            now=now,
            grace=workspace_grace(resolve_retention_policy(settings)),
            batch_size=settings.workspace_sweep_batch,
            dry_run=settings.workspace_sweep_dry_run,
        )
    except Exception as exc:
        _LOG.error(
            "the workspace sweep failed; no working directory was judged past the failure",
            extra={"failure": repr(exc)},
            exc_info=exc,
        )
        return {"enabled": True, "error": type(exc).__name__}
    return {"enabled": True, **report.as_log_dict(), "error": None}


#: How far past the derived card job timeout a ``queued``/``rendering`` row counts as stuck.
_REAPER_MARGIN: Final[timedelta] = timedelta(seconds=60)
_CARD_KEY_FIELDS: Final[Mapping[CardFilename, str]] = {
    "card.mp4": "mp4_key",
    "card.jpg": "jpg_key",
    "card.gif": "gif_key",
}
_CARD_FILENAMES: Final[tuple[CardFilename, ...]] = tuple(_CARD_KEY_FIELDS)


async def sweep_newyear_cards(
    container: AppContainer, *, now: datetime, bot: Any = None
) -> dict[str, Any]:
    """The New Year cards pass (NEW_YEAR_CARDS_SPEC §3.2). Never raises.

    Reaper, then purge (with the ``expires_at IS NULL`` safety net inside the repository's
    ``expired`` read), then stale budget rows, then the scratch directories. ``bot`` (the
    worker's, when it has one) tells the owner of a reaped bot card that it failed. Returns
    counts only — no card id, no name.
    """
    summary: dict[str, Any] = {
        "reaped": 0,
        "purged": 0,
        "card_files_deleted": 0,
        "card_files_pending": 0,
        "budgets_deleted": 0,
        "scratch_removed": 0,
        "error": None,
    }
    try:
        summary["reaped"] = await reap_stuck_newyear_cards(container, now=now, bot=bot)
        await _purge_cards(container, now=now, summary=summary)
    except Exception as exc:
        _LOG.error(
            "the New Year cards retention pass failed",
            extra={"event": "newyear.retention.failed", "failure": type(exc).__name__},
            exc_info=exc,
        )
        summary["error"] = type(exc).__name__
    summary["scratch_removed"] = await sweep_newyear_scratch(container.workspace_root, now=now)
    _LOG.info("New Year cards retention pass finished", extra={"newyear": summary})
    return summary


async def reap_stuck_newyear_cards(
    container: AppContainer,
    *,
    now: datetime,
    bot: Any = None,
    at_boot: bool = False,
) -> int:
    """Fail and refund ``queued``/``rendering`` cards no job will finish. Returns how many.

    A ``queued`` row counts as stuck once the derived job timeout plus a margin has passed
    since it was created. A ``rendering`` row counts on the same clock — except ``at_boot``:
    the worker's startup hook runs before this process takes any job, and there is one worker
    (host inventory row 9), so every row still ``rendering`` belongs to a process that died
    without its ``finally`` (a SIGKILL, a reboot) and is failed at once instead of keeping its
    owner refused BUSY, and the global backlog full, until the next hourly pass.

    Only a row this pass actually moved to ``failed`` (``mark_failed`` → ``Ok(True)``) is
    refunded and announced: a row the job settled between the read and the write must not be
    refunded twice. The announcement goes to bot cards only (the web polls its status) and is
    a new message, because the progress message id lives only in the job's payload.
    """
    repo = container.newyear_repo
    if repo is None:
        return 0
    budget = container.newyear_budget
    queued_before = (
        now - timedelta(seconds=newyear_job_timeout_s(container.settings)) - _REAPER_MARGIN
    )
    stuck = await repo.stuck(
        now if at_boot else queued_before,
        DEFAULT_PURGE_BATCH_SIZE,
        queued_older_than=queued_before,
    )
    if is_err(stuck):
        _LOG.error("stuck New Year cards could not be read", extra=stuck.error.to_log_dict())
        return 0
    reaped = 0
    for row in stuck.value:
        failed = await repo.mark_failed(row.id, "timeout", now)
        if is_err(failed) or not failed.value:
            continue
        if budget is not None and row.budget_day_index is not None:
            await budget.refund(row.owner_key, day_index=row.budget_day_index)
        reaped += 1
        if bot is not None and row.channel == "bot":
            from bayram.bot.newyear_delivery import deliver_failure

            await deliver_failure(
                bot,
                dataclasses.replace(row, status="failed", failure_code="timeout"),
                progress_message_id=None,
            )
    if reaped:
        _LOG.warning(
            "stuck New Year cards were failed and refunded",
            extra={"event": "newyear.reaped", "count": reaped, "at_boot": at_boot},
        )
    return reaped


async def _purge_cards(container: AppContainer, *, now: datetime, summary: dict[str, Any]) -> None:
    repo = container.newyear_repo
    if repo is None:
        return
    expired = await repo.expired(now, DEFAULT_PURGE_BATCH_SIZE)
    if is_err(expired):
        _LOG.error("expired New Year cards could not be read", extra=expired.error.to_log_dict())
    else:
        for row in expired.value:
            pending = 0
            # EVERY well-known key, not only the ones the row records: a job cancelled after
            # storing a file but before ``mark_done`` leaves a file no column names (§3.2,
            # "no MP4 with a name drawn on it is orphaned"). An absent object is success.
            for filename in _CARD_FILENAMES:
                removed = await container.storage.delete(card_key(row.id, filename))
                if is_err(removed):
                    pending += 1
                    _LOG.error(
                        "an expired New Year card file could not be deleted; the row is kept",
                        extra=removed.error.to_log_dict(),
                    )
                elif _recorded(row, filename):
                    summary["card_files_deleted"] += 1
            if pending:
                summary["card_files_pending"] += 1
                continue
            deleted = await repo.delete(row.id)
            if is_err(deleted):
                continue
            await _remove_card_dir(container, row.id)
            summary["purged"] += 1

    session_factory = container.session_factory
    if session_factory is not None:
        budgets = await delete_stale_budgets(session_factory, now=now)
        if not is_err(budgets):
            summary["budgets_deleted"] = budgets.value


def _recorded(row: CardRow, filename: CardFilename) -> bool:
    return getattr(row, _CARD_KEY_FIELDS[filename]) is not None


async def _remove_card_dir(container: AppContainer, card_id: object) -> None:
    """Remove the now-empty ``cards/<uuid>/`` directory. Local storage only; never raises."""
    storage = container.storage
    if not isinstance(storage, LocalFileStorage):
        return
    directory = storage.root / "cards" / str(card_id)
    with contextlib.suppress(OSError):
        await asyncio.to_thread(directory.rmdir)


# ---------------------------------------------------------------------------
# New Year name videos (NEW_YEAR_NAME_VIDEO_SPEC §3.2)
# ---------------------------------------------------------------------------
_NAMEVIDEO_FILENAMES: Final[tuple[NameVideoFilename, ...]] = (
    "video.mp4",
    "poster.jpg",
    "thumb.jpg",
)
_TTS_CACHE_DIRNAME: Final[str] = "tts-cache"
_MASTERS_DIRNAME: Final[str] = "masters"


async def sweep_name_videos(
    container: AppContainer, *, now: datetime, bot: Any = None
) -> dict[str, Any]:
    """The name-video pass (§3.2), an isolated leg after the cards. Never raises.

    Reaper → expired request rows → expired, unreferenced media (files first, then the row) →
    the photo safety net → stale budgets → the paid-extra offers (§10.7) → scratch older than an
    hour → the TTS cache (only when ``namevideo_tts_cache_days > 0``). Returns counts only — no
    id, no name.
    """
    summary: dict[str, Any] = {
        "reaped": 0,
        "videos_purged": 0,
        "media_purged": 0,
        "namevideo_files_deleted": 0,
        "namevideo_files_pending": 0,
        "photos_cleared": 0,
        "budgets_deleted": 0,
        "scratch_removed": 0,
        "tts_clips_removed": 0,
        "offers_lapsed": 0,
        "offer_photos_cleared": 0,
        "paid_claims_reclaimed": 0,
        "offers_deleted": 0,
        "error": None,
    }
    try:
        summary["reaped"] = await reap_stuck_name_videos(container, now=now, bot=bot)
        await _purge_name_videos(container, now=now, summary=summary)
    except Exception as exc:
        _LOG.error(
            "the name-video retention pass failed",
            extra={"event": "namevideo.retention.failed", "failure": type(exc).__name__},
        )
        summary["error"] = type(exc).__name__
    summary["scratch_removed"] = await sweep_namevideo_scratch(container.workspace_root, now=now)
    summary["tts_clips_removed"] = await sweep_tts_cache(container.settings, now=now)
    _LOG.info("name-video retention pass finished", extra={"namevideo": summary})
    return summary


async def reap_stuck_name_videos(
    container: AppContainer,
    *,
    now: datetime,
    bot: Any = None,
    at_boot: bool = False,
) -> int:
    """Fail and refund ``queued``/``rendering`` name videos no job will finish (§3.2 step 1).

    The cards' reaper exactly: ``rendering`` rows past the derived job timeout + 60 s (every
    one ``at_boot``: one worker, so a ``rendering`` row at startup died with the previous
    process), ``queued`` rows on the same clock, never "now" at boot (a queued job survives a
    restart in Redis). Refund and announce **only on** ``mark_failed`` → ``Ok(True)``.
    """
    repo = container.namevideo_repo
    if repo is None:
        return 0
    budget = container.namevideo_budget
    queued_before = (
        now - timedelta(seconds=name_video_job_timeout_s(container.settings)) - _REAPER_MARGIN
    )
    stuck = await repo.stuck(
        now if at_boot else queued_before,
        DEFAULT_PURGE_BATCH_SIZE,
        queued_older_than=queued_before,
    )
    if is_err(stuck):
        _LOG.error("stuck name videos could not be read", extra=stuck.error.to_log_dict())
        return 0
    reaped = 0
    for row in stuck.value:
        failed = await repo.mark_failed(row.id, "timeout", None, now)
        if is_err(failed) or not failed.value:
            continue
        if budget is not None and row.budget_day_index is not None:
            await budget.refund(row.owner_key, day_index=row.budget_day_index)
        # A paid video gives its payment back as a credit (NEW_YEAR_NAME_VIDEO_SPEC §10.5).
        await restore_paid_credit(container.namevideo_purchases, row.id, now)
        reaped += 1
        if bot is not None and row.channel == "bot":
            await _announce_reaped(bot, row)
    if reaped:
        _LOG.warning(
            "stuck name videos were failed and refunded",
            extra={"event": "namevideo.reaped", "count": reaped, "at_boot": at_boot},
        )
    return reaped


async def _announce_reaped(bot: Any, row: VideoRow) -> None:
    from bayram.bot.namevideo_delivery import deliver_failure

    await deliver_failure(
        bot,
        dataclasses.replace(row, status="failed", failure_code="timeout"),
        progress_message_id=None,
    )


async def _purge_name_videos(
    container: AppContainer, *, now: datetime, summary: dict[str, Any]
) -> None:
    repo = container.namevideo_repo
    if repo is None:
        return
    # 2. Request rows (they hold the name).
    videos = await repo.expired_videos(now, DEFAULT_PURGE_BATCH_SIZE)
    if is_err(videos):
        _LOG.error("expired name videos could not be read", extra=videos.error.to_log_dict())
    else:
        for video in videos.value:
            if not is_err(await repo.delete_video(video.id)):
                summary["videos_purged"] += 1

    # 3. Media: expired and referenced by no live request. Files first, every well-known key.
    media = await repo.expired_media(now, DEFAULT_PURGE_BATCH_SIZE)
    if is_err(media):
        _LOG.error("expired name-video media could not be read", extra=media.error.to_log_dict())
    else:
        for item in media.value:
            pending = 0
            for filename in _NAMEVIDEO_FILENAMES:
                removed = await container.storage.delete(namevideo_key(item.id, filename))
                if is_err(removed):
                    pending += 1
                    _LOG.error(
                        "an expired name-video file could not be deleted; the row is kept",
                        extra=removed.error.to_log_dict(),
                    )
                else:
                    summary["namevideo_files_deleted"] += 1
            if pending:
                summary["namevideo_files_pending"] += 1
                continue
            if is_err(await repo.delete_media(item.id)):
                continue
            await _remove_storage_dir(container, NAMEVIDEO_KEY_PREFIX, item.id)
            summary["media_purged"] += 1

    session_factory = container.session_factory
    if session_factory is None:
        return
    # 4. The photo safety net: should always be zero.
    cleared = await clear_leaked_photos(session_factory, now=now)
    if not is_err(cleared):
        summary["photos_cleared"] = cleared.value
        if cleared.value:
            _LOG.error(
                "name-video photos outlived their render and were cleared by the safety net",
                extra={"event": "namevideo.photo_leak", "count": cleared.value},
            )
    # 5. Budgets.
    budgets = await delete_stale_video_budgets(session_factory, now=now)
    if not is_err(budgets):
        summary["budgets_deleted"] = budgets.value
    # 6. Paid-extra offers (§10.7): lapse unpaid ones (name and photo purged), the photo safety
    #    net, stuck claims back to ``paid``, old unpaid rows deleted. Paid rows are receipts.
    swept = await sweep_purchases(
        session_factory,
        now=now,
        retention_days=resolve_name_video_policy(container.settings).retention_days,
    )
    if is_err(swept):
        _LOG.error("the name-video offers could not be swept", extra=swept.error.to_log_dict())
    else:
        summary["offers_lapsed"] = swept.value.lapsed
        summary["offer_photos_cleared"] = swept.value.photos_cleared
        summary["paid_claims_reclaimed"] = swept.value.reclaimed
        summary["offers_deleted"] = swept.value.deleted
        if swept.value.photos_cleared:
            _LOG.error(
                "name-video offer photos outlived their offer and were cleared by the safety net",
                extra={"event": "namevideo.offer_photo_leak", "count": swept.value.photos_cleared},
            )


async def _remove_storage_dir(container: AppContainer, prefix: str, object_id: object) -> None:
    """Remove the now-empty ``<prefix>/<uuid>/`` directory. Local storage only; never raises."""
    storage = container.storage
    if not isinstance(storage, LocalFileStorage):
        return
    directory = storage.root / prefix / str(object_id)
    with contextlib.suppress(OSError):
        await asyncio.to_thread(directory.rmdir)


def _sweep_tts_sync(cache: Path, cutoff_epoch: float) -> int:
    removed = 0
    for clip in cache.rglob("*.wav"):
        try:
            if clip.is_file() and not clip.is_symlink() and clip.stat().st_mtime < cutoff_epoch:
                clip.unlink()
                removed += 1
        except OSError:
            continue
    return removed


async def sweep_tts_cache(settings: Any, *, now: datetime) -> int:
    """Delete spoken clips older than ``namevideo_tts_cache_days`` (§3.2 step 7). Never raises.

    Off at 0 (the code default). Never run on a root without ``masters/`` (not a render root).
    Safe for renders: at render time the engine reads only NAME clips from the cache, and a
    swept name is synthesised again on its next use.
    """
    days = getattr(settings, "namevideo_tts_cache_days", 0)
    if isinstance(days, bool) or not isinstance(days, int) or days <= 0:
        return 0
    root = namevideo_root(settings)
    cache = root / _TTS_CACHE_DIRNAME
    cutoff = (now - timedelta(days=days)).timestamp()
    try:
        if not (root / _MASTERS_DIRNAME).is_dir() or not cache.is_dir():
            return 0
        return await asyncio.to_thread(_sweep_tts_sync, cache, cutoff)
    except Exception as exc:
        _LOG.error(
            "the name-video TTS cache sweep failed",
            extra={"event": "namevideo.tts_cache.sweep_failed", "detail": type(exc).__name__},
        )
        return 0


def _unpack(outcome: Result[PurgeReport], *, ran_at: datetime) -> tuple[PurgeReport, str | None]:
    """The report, or an all-zero stand-in plus the error code that produced it.

    A failed sweep still gets a row, so it still needs a report shape to build one from.
    The zeros are the truth — nothing was purged — and ``error_code`` is what says why,
    which is the difference between "the clocks had nothing due" and "the clocks did not
    run".
    """
    if is_err(outcome):
        _LOG.error("the retention purge failed", extra=outcome.error.to_log_dict())
        zeroed = PurgeReport(ran_at=ran_at, batch_size=DEFAULT_PURGE_BATCH_SIZE)
        return zeroed, str(outcome.error.error_code)
    return outcome.value, None


assert run_retention_sweep.__name__ == RETENTION_JOB_NAME, (
    "the enqueue name and the job function have drifted apart; ARQ would never dispatch"
)
