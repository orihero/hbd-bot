"""The worker job that renders and delivers one New Year card (NEW_YEAR_CARDS_SPEC §2.8).

``render_newyear_card(ctx, payload)`` is registered in :mod:`bayram.runtime.jobs` as
:data:`bayram.cards.wire.NEWYEAR_CARD_JOB_NAME` with ``max_tries=1`` and the DERIVED timeout
``bayram.cards.policy.newyear_job_timeout_s``. Its enqueue side is
``bayram.cards.queue.ArqCardQueue`` (bot and web API, through ``request_card``).

**Cards go dark, songs keep running** (§1). The job shares the worker with the paid song
render, so:

* it re-checks the kill switch from the worker's own settings (step 2), so a card queued by a
  web API whose env was not mirrored still cannot render when ``bot.env`` says off;
* it holds a card SLOT (``AppContainer.card_slots``, ``newyear_render_concurrency``) only for
  the render, and waits for one at most ``newyear_slot_wait_s``; the global backlog cap in
  ``request_card`` bounds how many card jobs can wait here at all;
* the render runs in a CHILD PROCESS (``python -m bayram.cards.render``) in its own process
  group, niced and address-space-limited by the child itself, and the whole group is killed
  on a timeout or a cancellation — so no ``ffmpeg`` outlives its job. It is never
  ``to_thread``: the particle loops hold the GIL and would stall the event loop the song
  jobs share.

**The payload carries no name** (``bayram.cards.wire``); the names are read from the row, and
the child reads them from ``spec.json`` in a scratch directory the job removes in a
``finally``. Hard kills skip a ``finally``, so :func:`sweep_newyear_scratch` removes leftovers
older than an hour, from the worker's startup hook and from the hourly retention pass.

**Logs never carry a name** (§3.2): only the card id, the style id, the channel and the
child's own sanitised one-line stderr (truncated to 120 characters).

**Cancellation** (step 9). arq's job timeout and a SIGTERM during a release both arrive as
``CancelledError``. The job then runs the failure path (``timeout``) under ``asyncio.shield``
and re-raises, so the row does not stay ``rendering``, the budget is refunded and the
customer's progress message is replaced; the retention reaper is the backstop if even that is
cut short.
"""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import os
import shutil
import signal
import sys
import time
from collections.abc import Awaitable, Callable, Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Final

from bayram.cards.catalogue import CARD_LOCALES
from bayram.cards.policy import resolve_newyear_card_policy
from bayram.cards.ports import CardRow, NewYearCardRepo, StoredCardMedia
from bayram.cards.render_spec import (
    GIF_MAX_BYTES,
    SPEC_FILE_NAME,
    CardSpec,
    encode_spec,
    parse_failure_line,
)
from bayram.cards.wire import NEWYEAR_CARD_JOB_NAME, CardJobPayload, decode_job_payload
from bayram.contracts import Err, Storage
from bayram.logging import get_logger
from bayram.runtime.container import AppContainer
from bayram.storage import CardFilename, card_key

__all__ = [
    "MAX_GIF_BYTES",
    "NEWYEAR_HOST_OK_CTX_KEY",
    "NEWYEAR_SCRATCH_DIRNAME",
    "SCRATCH_MAX_AGE",
    "ChildOutcome",
    "SpawnChild",
    "render_newyear_card",
    "run_card_child",
    "scratch_root",
    "sweep_newyear_scratch",
]

_LOG = get_logger(__name__)

#: Set by the worker's startup hook from ``bayram.runtime.startup.probe_libx264``.
NEWYEAR_HOST_OK_CTX_KEY: Final[str] = "newyear_host_ok"
#: Re-stated rather than imported, for ``retention_job``'s reason (no import cycle with jobs).
_CONTAINER_CTX_KEY: Final[str] = "container"
_BOT_CTX_KEY: Final[str] = "bot"

#: ``var/workspace/newyear/<card_id>/`` — deliberately NOT a UUID directly under the workspace,
#: so the song workspace sweep never considers it (§2.4).
NEWYEAR_SCRATCH_DIRNAME: Final[str] = "newyear"
#: A scratch directory older than this is a leftover of a hard kill (§2.4, §3.2).
SCRATCH_MAX_AGE: Final[timedelta] = timedelta(hours=1)
#: A GIF above this is dropped; the card stays ``done`` with no GIF (§2.4).
MAX_GIF_BYTES: Final[int] = GIF_MAX_BYTES
#: How much of the child's sanitised stderr line is logged as ``failure_detail`` (§2.8).
_STDERR_DETAIL_CHARS: Final[int] = 120

_SPEC_FILENAME: Final[str] = SPEC_FILE_NAME
_OUT_DIRNAME: Final[str] = "out"
_RENDER_MODULE: Final[str] = "bayram.cards.render"

_MEDIA: Final[tuple[tuple[CardFilename, str], ...]] = (
    ("card.mp4", "video/mp4"),
    ("card.jpg", "image/jpeg"),
    ("card.gif", "image/gif"),
)

type SpawnChild = Callable[..., Awaitable[asyncio.subprocess.Process]]


def _utc_now() -> datetime:
    return datetime.now(UTC)


# ---------------------------------------------------------------------------
# Scratch
# ---------------------------------------------------------------------------
def scratch_root(workspace_root: Path) -> Path:
    """``<workspace>/newyear``: the parent of every card's scratch directory."""
    return workspace_root / NEWYEAR_SCRATCH_DIRNAME


def _sweep_sync(root: Path, cutoff_epoch: float) -> int:
    if not root.is_dir():
        return 0
    removed = 0
    for entry in root.iterdir():
        try:
            if entry.lstat().st_mtime >= cutoff_epoch:
                continue
            if entry.is_dir() and not entry.is_symlink():
                shutil.rmtree(entry, ignore_errors=True)
            else:
                entry.unlink(missing_ok=True)
            removed += 1
        except OSError:
            continue
    return removed


async def sweep_newyear_scratch(
    workspace_root: Path, *, now: datetime | None = None, max_age: timedelta = SCRATCH_MAX_AGE
) -> int:
    """Remove ``var/workspace/newyear/*`` entries older than ``max_age``. Never raises.

    The ``finally`` in the job removes its own directory; this catches what a ``kill -9``, an
    OOM kill or a hard restart left behind, because ``spec.json`` holds the names. Returns how
    many entries were removed.
    """
    moment = now or _utc_now()
    cutoff = (moment - max_age).timestamp()
    try:
        return await asyncio.to_thread(_sweep_sync, scratch_root(workspace_root), cutoff)
    except Exception as exc:
        _LOG.error(
            "the New Year card scratch sweep failed",
            extra={"event": "newyear.scratch.sweep_failed", "detail": type(exc).__name__},
        )
        return 0


# ---------------------------------------------------------------------------
# The child process
# ---------------------------------------------------------------------------
@dataclasses.dataclass(frozen=True, slots=True)
class ChildOutcome:
    """How the render child ended. ``detail`` is its sanitised one-liner, truncated."""

    returncode: int
    detail: str


def _sanitised_detail(raw: bytes) -> str:
    """The child's one ``"<stage> <style_id> <ExceptionType>"`` line, and nothing else.

    Anything that is not exactly that line (an interpreter crash before ``main`` ran, a
    traceback) is NOT echoed: it could carry the text being drawn (§2.4, §3.2).
    """
    failure = parse_failure_line(raw)
    if failure is None:
        return "unparseable stderr" if raw.strip() else ""
    line = f"{failure.stage} {failure.style_id} {failure.exception_type}"
    return line[:_STDERR_DETAIL_CHARS]


def _kill_group(pid: int) -> None:
    with contextlib.suppress(OSError):
        os.killpg(pid, signal.SIGKILL)


async def run_card_child(
    spec_path: Path,
    out_dir: Path,
    *,
    timeout_s: float,
    spawn: SpawnChild | None = None,
    kill_group: Callable[[int], None] | None = None,
) -> ChildOutcome:
    """Run ``python -m bayram.cards.render --spec F --out D`` in its own process group.

    The spec travels in a FILE, never on argv. On ``TimeoutError`` and on ``CancelledError``
    the whole process group (the child, ffmpeg, a GIF pass) is ``SIGKILL``ed and reaped, then
    the exception propagates. Not ``audio.runner.run_command``: that logs the stderr tail and
    kills only the direct child.
    """
    create = spawn or asyncio.create_subprocess_exec
    proc = await create(
        sys.executable,
        "-m",
        _RENDER_MODULE,
        "--spec",
        str(spec_path),
        "--out",
        str(out_dir),
        start_new_session=True,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        _, stderr = await asyncio.wait_for(proc.communicate(), timeout_s)
    except (TimeoutError, asyncio.CancelledError):
        (kill_group or _kill_group)(proc.pid)
        await asyncio.shield(proc.wait())
        raise
    return ChildOutcome(returncode=proc.returncode or 0, detail=_sanitised_detail(stderr or b""))


# ---------------------------------------------------------------------------
# The job
# ---------------------------------------------------------------------------
class _CardFailedError(Exception):
    """Internal: a step decided the card fails with ``code``."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(code)
        self.code = code
        self.detail = detail


class _CardGoneError(Exception):
    """Internal: the row was erased, reaped or moved on by someone else — a no-op."""


class _CardJob:
    """One run of :func:`render_newyear_card`. Holds what the failure path needs."""

    def __init__(
        self,
        ctx: Mapping[str, Any],
        container: AppContainer,
        payload: CardJobPayload,
        *,
        clock: Callable[[], datetime],
        spawn: SpawnChild | None,
    ) -> None:
        self.ctx = ctx
        self.container = container
        self.payload = payload
        self.clock = clock
        self.spawn = spawn
        self.row: CardRow | None = None
        self.settled = False
        #: Every object ``_store`` has put so far. Until ``mark_done`` records them on the row,
        #: nothing else knows they exist, so any exit short of ``done`` deletes them (§3.2).
        self.stored: dict[str, StoredCardMedia] = {}

    @property
    def card_id(self) -> str:
        return str(self.payload.card_id)

    def _log_context(self) -> dict[str, Any]:
        context: dict[str, Any] = {"card_id": self.card_id}
        if self.row is not None:
            context["style_id"] = self.row.style_id
            context["channel"] = self.row.channel
        return context

    def _result(self, status: str) -> dict[str, Any]:
        return {"cardId": self.card_id, "status": status}

    # -- the happy path --------------------------------------------------------
    async def run(self) -> dict[str, Any]:
        repo = self.container.newyear_repo
        if repo is None:
            _LOG.error(
                "the New Year card job has no repository; the card cannot be loaded",
                extra={"event": "newyear.job.unwired", **self._log_context()},
            )
            return self._result("unwired")
        loaded = await repo.get(self.payload.card_id)
        if isinstance(loaded, Err):
            _LOG.error(
                "the New Year card could not be loaded; the reaper will settle it",
                extra={"event": "newyear.job.load_failed", **self._log_context()},
            )
            return self._result("unavailable")
        row = loaded.value
        if row is None or row.recipient_name is None:
            return self._result("gone")
        self.row = row

        settings = self.container.settings
        policy = resolve_newyear_card_policy(
            settings, host_ok=self.ctx.get(NEWYEAR_HOST_OK_CTX_KEY) is True
        )
        if row.status == "done":
            if not policy.enabled:
                # Switched off means inert (NEW_YEAR_CARDS_SPEC §2.6): a delivery queued
                # before the switch flipped uploads nothing; the row records why, so a waiting
                # page stops.
                await repo.set_delivery_error(row.id, "disabled", self.clock())
                return self._result("disabled")
            await self._deliver()
            return self._result("done")
        if row.status != "queued":
            # Another job already took it, or it was failed (reaped, erased) meanwhile: nothing
            # to do. Checked BEFORE the switch, so a late job on a settled row never fails it,
            # refunds it or notifies about it a second time.
            return self._result(row.status)
        if not policy.enabled:
            await self.fail("disabled")
            return self._result("failed")

        try:
            await self._render(gif=policy.gif, retention_days=policy.retention_days)
        except _CardGoneError:
            self.settled = True
            return self._result("gone")
        except _CardFailedError as failed:
            await self.fail(failed.code, detail=failed.detail)
            return self._result("failed")
        await self._deliver()
        return self._result("done")

    async def _render(self, *, gif: bool, retention_days: int) -> None:
        container = self.container
        settings = container.settings
        repo = container.newyear_repo
        slots = container.card_slots
        row = self.row
        if repo is None or slots is None or row is None:
            raise _CardFailedError("render", "unwired")
        try:
            await asyncio.wait_for(slots.acquire(), settings.newyear_slot_wait_s)
        except TimeoutError as exc:
            raise _CardFailedError("timeout", "slot_wait") from exc
        try:
            await self._render_and_record(row, repo, slots, gif=gif, retention_days=retention_days)
        except BaseException:
            # A failure, an erasure, a cancellation (SIGTERM, the arq timeout): the stored files
            # are on no row, so they go now — shielded, so a cancellation cannot cut it short.
            await asyncio.shield(self._discard_unrecorded())
            raise
        # Settled the moment ``mark_done`` committed: a cancellation from here on must not run
        # the failure path (no refund, no "something went wrong" for a card that rendered).
        self.settled = True
        self.row = dataclasses.replace(row, status="done")
        reloaded = await repo.get(row.id)
        if not isinstance(reloaded, Err) and reloaded.value is not None:
            self.row = reloaded.value

    async def _render_and_record(
        self,
        row: CardRow,
        repo: NewYearCardRepo,
        slots: asyncio.Semaphore,
        *,
        gif: bool,
        retention_days: int,
    ) -> None:
        """``rendering`` → child → storage → ``done``. The caller holds the slot already."""
        try:
            marked = await repo.mark_rendering(row.id, self.clock())
            if isinstance(marked, Err):
                raise _CardFailedError("render", "mark_rendering")
            if not marked.value:
                raise _CardGoneError
            self.row = dataclasses.replace(row, status="rendering")
            media = await self._produce(row, gif=gif)
        finally:
            slots.release()

        now = self.clock()
        done = await repo.mark_done(
            row.id,
            mp4=media["card.mp4"],
            jpg=media["card.jpg"],
            gif=media.get("card.gif"),
            now=now,
            expires_at=now + timedelta(days=retention_days),
        )
        if isinstance(done, Err):
            raise _CardFailedError("storage", "mark_done")
        if not done.value:
            raise _CardGoneError  # erased (or reaped) mid-render

    async def _discard_unrecorded(self) -> None:
        """Delete what ``_store`` put, unless the row turned out ``done`` after all. Never raises.

        The row is re-read because a cancellation can land after ``mark_done`` committed but
        before it returned; a ``done`` row's files are its card and stay. When the row cannot
        be read the files are left: the purge deletes every ``card_key`` of a row whether or not
        its columns name them (§3.2), so nothing is orphaned either way.
        """
        if not self.stored:
            return
        stored = dict(self.stored)
        try:
            repo = self.container.newyear_repo
            if repo is not None:
                loaded = await repo.get(self.payload.card_id)
                if isinstance(loaded, Err):
                    return
                if loaded.value is not None and loaded.value.status == "done":
                    self.settled = True
                    self.row = loaded.value
                    return
            await _delete_media(self.container.storage, stored)
            self.stored.clear()
        except Exception as exc:
            _LOG.error(
                "unrecorded New Year card files could not be discarded; the purge will",
                extra={
                    "event": "newyear.job.discard_failed",
                    **self._log_context(),
                    "detail": type(exc).__name__,
                },
            )

    async def _produce(self, row: CardRow, *, gif: bool) -> dict[str, StoredCardMedia]:
        """Write the spec, run the child, store its outputs. Raises :class:`_CardFailedError`."""
        settings = self.container.settings
        workdir = scratch_root(self.container.workspace_root) / str(row.id)
        out_dir = workdir / _OUT_DIRNAME
        spec_path = workdir / _SPEC_FILENAME
        if row.recipient_name is None or row.locale not in CARD_LOCALES:
            raise _CardFailedError("render", "unrenderable row")
        spec = encode_spec(
            CardSpec(
                style_id=row.style_id,
                locale=row.locale,
                recipient=row.recipient_name,
                sender=row.sender_name,
                gif=gif,
                ffmpeg_binary=settings.ffmpeg_binary,
                # Every delivered card carries the Bayram CTA band (NEW_YEAR_NAME_VIDEO_SPEC §2.6).
                cta=True,
            )
        )
        try:
            await asyncio.to_thread(_write_spec, spec_path, out_dir, spec)
            started = time.monotonic()
            try:
                outcome = await run_card_child(
                    spec_path,
                    out_dir,
                    timeout_s=settings.newyear_render_timeout_s,
                    spawn=self.spawn,
                )
            except TimeoutError as exc:
                raise _CardFailedError("timeout", "render_timeout") from exc
            except OSError as exc:
                raise _CardFailedError("render", type(exc).__name__) from exc
            if outcome.returncode != 0:
                raise _CardFailedError("render", outcome.detail or f"exit {outcome.returncode}")
            _LOG.info(
                "a New Year card was rendered",
                extra={
                    "event": "newyear.job.rendered",
                    **self._log_context(),
                    "duration_ms": int((time.monotonic() - started) * 1000),
                },
            )
            return await self._store(row, out_dir)
        finally:
            await asyncio.to_thread(shutil.rmtree, workdir, ignore_errors=True)

    async def _store(self, row: CardRow, out_dir: Path) -> dict[str, StoredCardMedia]:
        """Put the outputs, recording each in ``self.stored`` as it lands (``_render`` cleans)."""
        storage = self.container.storage
        stored = self.stored
        for filename, content_type in _MEDIA:
            path = out_dir / filename
            exists = await asyncio.to_thread(path.is_file)
            if not exists:
                if filename == "card.gif":
                    continue
                raise _CardFailedError("render", f"missing {filename}")
            data = await asyncio.to_thread(path.read_bytes)
            if filename == "card.gif" and len(data) > MAX_GIF_BYTES:
                _LOG.info(
                    "a New Year card GIF was over the size cap and was dropped",
                    extra={"event": "newyear.job.gif_dropped", **self._log_context()},
                )
                continue
            put = await storage.put(card_key(row.id, filename), data, content_type=content_type)
            if isinstance(put, Err):
                raise _CardFailedError("storage", filename)
            stored[filename] = StoredCardMedia(
                key=put.value.key, sha256=put.value.sha256, size_bytes=put.value.size_bytes
            )
        return stored

    async def _deliver(self) -> None:
        """Step 7: send into the chat when asked. A delivery failure never changes status."""
        if self.payload.deliver_chat_id is None or self.row is None:
            return
        repo = self.container.newyear_repo
        if repo is None:
            return
        bot = self.ctx.get(_BOT_CTX_KEY)
        row = self.row
        if bot is None:
            _LOG.error(
                "the New Year card job has no bot; the card is not delivered",
                extra={"event": "newyear.job.no_bot", **self._log_context()},
            )
            await repo.set_delivery_error(row.id, "network", self.clock())
            return
        from bayram.bot.newyear_delivery import deliver_card, delivery_error_code

        delivered = await deliver_card(
            bot,
            row,
            storage=self.container.storage,
            progress_message_id=self.payload.progress_message_id,
        )
        if isinstance(delivered, Err):
            code = delivery_error_code(delivered.error)
            _LOG.warning(
                "a New Year card was rendered but not delivered",
                extra={
                    "event": "newyear.job.delivery_failed",
                    **self._log_context(),
                    "delivery_error": code,
                },
            )
            await repo.set_delivery_error(row.id, code, self.clock())
            return
        await repo.set_delivered(row.id, delivered.value, self.clock())

    # -- the failure path (§2.8 step 8) ------------------------------------------
    async def fail(self, code: str, *, detail: str = "") -> None:
        """Mark failed, refund, tell the customer. Never raises; runs at most once."""
        if self.settled or self.row is None or self.row.status == "done":
            return
        self.settled = True
        row = self.row
        _LOG.warning(
            "a New Year card failed",
            extra={
                "event": "newyear.job.failed",
                **self._log_context(),
                "failure_code": code,
                "failure_detail": detail[:_STDERR_DETAIL_CHARS],
            },
        )
        repo = self.container.newyear_repo
        try:
            if repo is None:
                return
            failed = await repo.mark_failed(row.id, code, self.clock())
            if isinstance(failed, Err):
                # Still in flight: the reaper fails AND refunds it. Refunding here as well
                # would grant a free card per occurrence.
                _LOG.error(
                    "a failed New Year card could not be marked failed; the reaper will",
                    extra={"event": "newyear.job.mark_failed_failed", **self._log_context()},
                )
                return
            if not failed.value:
                # Done, already failed (reaped) or erased: whoever settled it refunded and
                # notified. Nothing to undo and nothing to say.
                _LOG.info(
                    "a New Year card was already settled; the failure path stands down",
                    extra={"event": "newyear.job.already_settled", **self._log_context()},
                )
                return
            budget = self.container.newyear_budget
            if budget is not None and row.budget_day_index is not None:
                refunded = await budget.refund(row.owner_key, day_index=row.budget_day_index)
                if isinstance(refunded, Err):
                    _LOG.error(
                        "a failed New Year card could not be refunded",
                        extra={"event": "newyear.job.refund_failed", **self._log_context()},
                    )
            bot = self.ctx.get(_BOT_CTX_KEY)
            if self.payload.deliver_chat_id is not None and bot is not None:
                from bayram.bot.newyear_delivery import deliver_failure

                await deliver_failure(
                    bot,
                    dataclasses.replace(row, status="failed", failure_code=code),
                    progress_message_id=self.payload.progress_message_id,
                )
        except Exception as exc:
            _LOG.error(
                "the New Year card failure path raised",
                extra={
                    "event": "newyear.job.fail_raised",
                    **self._log_context(),
                    "detail": type(exc).__name__,
                },
            )


def _write_spec(spec_path: Path, out_dir: Path, spec: str) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    spec_path.write_text(spec, encoding="utf-8")


async def _delete_media(storage: Storage, media: Mapping[str, StoredCardMedia]) -> None:
    for item in media.values():
        removed = await storage.delete(item.key)
        if isinstance(removed, Err):
            _LOG.error(
                "a New Year card object could not be deleted; the retention pass cannot see it",
                extra={"event": "newyear.job.orphan", "key": item.key},
            )


async def render_newyear_card(
    ctx: Mapping[str, Any],
    payload: Any,
    *,
    clock: Callable[[], datetime] | None = None,
    spawn: SpawnChild | None = None,
) -> dict[str, Any]:
    """Render one New Year card and deliver it when asked (NEW_YEAR_CARDS_SPEC §2.8).

    Never raises anything but ``CancelledError``. Returns ``{"cardId", "status"}`` — no name,
    because arq keeps the result in Redis. ``clock`` and ``spawn`` are test seams; arq calls
    this with ``(ctx, payload)`` only.
    """
    decoded = decode_job_payload(payload)
    if decoded is None:
        _LOG.error(
            "a New Year card job carried a malformed payload",
            extra={"event": "newyear.job.bad_payload"},
        )
        return {"cardId": None, "status": "invalid"}
    container = ctx.get(_CONTAINER_CTX_KEY)
    if not isinstance(container, AppContainer):
        _LOG.error(
            "the New Year card job has no container",
            extra={"event": "newyear.job.unwired", "card_id": str(decoded.card_id)},
        )
        return {"cardId": str(decoded.card_id), "status": "unwired"}
    job = _CardJob(ctx, container, decoded, clock=clock or _utc_now, spawn=spawn)
    try:
        return await job.run()
    except asyncio.CancelledError:
        await asyncio.shield(job.fail("timeout", detail="cancelled"))
        raise
    except Exception as exc:
        _LOG.error(
            "the New Year card job raised",
            extra={
                "event": "newyear.job.raised",
                "card_id": str(decoded.card_id),
                "detail": type(exc).__name__,
            },
        )
        await job.fail("render", detail=type(exc).__name__)
        return {"cardId": str(decoded.card_id), "status": "failed"}


assert render_newyear_card.__name__ == NEWYEAR_CARD_JOB_NAME, (
    "the enqueue name and the job function have drifted apart; ARQ would never dispatch"
)
