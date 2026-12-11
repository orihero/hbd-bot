"""The worker job that renders and delivers one New Year name video
(NEW_YEAR_NAME_VIDEO_SPEC §2.8).

``render_name_video(ctx, payload)`` is registered in :mod:`bayram.runtime.jobs` as
:data:`bayram.namevideo.wire.NAME_VIDEO_JOB_NAME` with ``max_tries=1`` and the DERIVED timeout
``bayram.namevideo.policy.name_video_job_timeout_s``. Its enqueue side is
``bayram.namevideo.queue.ArqNameVideoQueue`` (bot and web API, through ``request_video``).

**Name videos go dark, songs keep running** (§1). The job copies ``render_newyear_card``:

* it re-checks the kill switch AND the host offer from the worker's own settings and asset
  root, so a request admitted by a web API with stale env or assets cannot render;
* it holds the **cards' render slot** (``AppContainer.card_slots``) only for the render, so a
  card and a video never render at the same time on the 2-vCPU host, and waits for it at most
  ``namevideo_slot_wait_s``;
* the render runs in a CHILD PROCESS (``python -m bayram.namevideo.render_child``) in its own
  process group, niced and address-space-limited by the child, with an environment built
  from scratch (the TTS keys travel there, never on argv; §2.2 fact 1); the group is killed
  on a timeout or a cancellation, so no ffmpeg outlives its job.

**Privacy.** The payload carries no name and no photo. The photo is copied from the row into
the scratch directory and **deleted from the database before the child starts**; the scratch
directory (spec with the name, photo, outputs, the engine's temp files via ``TMPDIR``) is
removed in a ``finally``, and by :func:`sweep_namevideo_scratch` after a hard kill. **Logs
never carry** the name, the cache key, the engine key, photo bytes or the child's environment.

**Cancellation.** arq's timeout and a SIGTERM arrive as ``CancelledError``: the failure path
(``timeout``) runs under ``asyncio.shield`` and files stored but not yet recorded are deleted
(the cards "discard unrecorded files on cancel" fix); the retention reaper is the backstop.
"""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import json
import os
import shutil
import signal
import sys
import time
from collections.abc import Awaitable, Callable, Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Final
from uuid import UUID, uuid4

from bayram.contracts import Err, Storage
from bayram.cta.copy import cta_locale_for_video
from bayram.logging import get_logger
from bayram.namevideo.catalogue import entry as catalogue_entry
from bayram.namevideo.photo_intake import extension_for
from bayram.namevideo.policy import namevideo_root, resolve_name_video_policy
from bayram.namevideo.ports import MediaRow, NameVideoRepo, NewMedia, StoredFile, VideoRow
from bayram.namevideo.render_spec import (
    POSTER_NAME,
    RESULT_FILE_NAME,
    SPEC_FILE_NAME,
    THUMB_NAME,
    VIDEO_NAME,
    ChildFailure,
    RenderResult,
    VideoSpec,
    decode_result,
    encode_spec,
    parse_failure_line,
)
from bayram.namevideo.service import restore_paid_credit
from bayram.namevideo.wire import NAME_VIDEO_JOB_NAME, VideoJobPayload, decode_job_payload
from bayram.runtime.container import AppContainer
from bayram.runtime.newyear_job import NEWYEAR_HOST_OK_CTX_KEY
from bayram.storage import NameVideoFilename, namevideo_key

__all__ = [
    "NAMEVIDEO_SCRATCH_DIRNAME",
    "SCRATCH_MAX_AGE",
    "NameVideoChildOutcome",
    "SpawnChild",
    "build_child_env",
    "render_name_video",
    "run_namevideo_child",
    "run_namevideo_preflight",
    "scratch_root",
    "sweep_namevideo_scratch",
]

_LOG = get_logger(__name__)

_CONTAINER_CTX_KEY: Final[str] = "container"
_BOT_CTX_KEY: Final[str] = "bot"

#: ``var/workspace/namevideo/<video_id>/`` — not a UUID directly under the workspace, so the
#: song workspace sweep never considers it (§2.8 step 6).
NAMEVIDEO_SCRATCH_DIRNAME: Final[str] = "namevideo"
#: A scratch directory older than this is a leftover of a hard kill (§3.2 step 6).
SCRATCH_MAX_AGE: Final[timedelta] = timedelta(hours=1)
_STDERR_DETAIL_CHARS: Final[int] = 120
_OUT_DIRNAME: Final[str] = "out"
_TMP_DIRNAME: Final[str] = "tmp"
_RENDER_MODULE: Final[str] = "bayram.namevideo.render_child"
_PREFLIGHT_MODULE: Final[str] = "bayram.namevideo.preflight"
_PREFLIGHT_TIMEOUT_S: Final[float] = 30.0

#: The engine's three TTS key variables (``bayram.newyear.tts``), and the root variable.
TTS_KEYS_ENV: Final[str] = "BAYRAM_GEMINI_TTS_API_KEYS"
TTS_KEY_ENV: Final[str] = "BAYRAM_GEMINI_API_KEY"
ROOT_ENV: Final[str] = "BAYRAM_NEWYEAR_ROOT"

_MEDIA: Final[tuple[tuple[NameVideoFilename, str, str], ...]] = (
    ("video.mp4", VIDEO_NAME, "video/mp4"),
    ("poster.jpg", POSTER_NAME, "image/jpeg"),
    ("thumb.jpg", THUMB_NAME, "image/jpeg"),
)
#: Child stages that mean "this host cannot render that template now" (§2.8 step 7).
_UNAVAILABLE_STAGES: Final[frozenset[str]] = frozenset({"version", "offer"})

type SpawnChild = Callable[..., Awaitable[asyncio.subprocess.Process]]

#: The "no TTS key at all" warning is logged once per process (§2.4), never per render.
_TTS_WARNED: list[bool] = []


def _utc_now() -> datetime:
    return datetime.now(UTC)


# ---------------------------------------------------------------------------
# Scratch
# ---------------------------------------------------------------------------
def scratch_root(workspace_root: Path) -> Path:
    """``<workspace>/namevideo``: the parent of every video's scratch directory."""
    return workspace_root / NAMEVIDEO_SCRATCH_DIRNAME


def _sweep_sync(root: Path, cutoff_epoch: float | None) -> int:
    if not root.is_dir():
        return 0
    removed = 0
    for entry in root.iterdir():
        try:
            if cutoff_epoch is not None and entry.lstat().st_mtime >= cutoff_epoch:
                continue
            if entry.is_dir() and not entry.is_symlink():
                shutil.rmtree(entry, ignore_errors=True)
            else:
                entry.unlink(missing_ok=True)
            removed += 1
        except OSError:
            continue
    return removed


async def sweep_namevideo_scratch(
    workspace_root: Path,
    *,
    now: datetime | None = None,
    max_age: timedelta | None = SCRATCH_MAX_AGE,
) -> int:
    """Remove ``var/workspace/namevideo/*`` older than ``max_age`` (``None``: ALL of them —
    the worker's startup, after the boot reaper, because any scratch directory at boot belongs
    to a render that died with the previous process and may hold a customer's photo). Never
    raises; returns how many entries were removed."""
    cutoff: float | None = None
    if max_age is not None:
        cutoff = ((now or _utc_now()) - max_age).timestamp()
    try:
        return await asyncio.to_thread(_sweep_sync, scratch_root(workspace_root), cutoff)
    except Exception as exc:
        _LOG.error(
            "the name-video scratch sweep failed",
            extra={"event": "namevideo.scratch.sweep_failed", "detail": type(exc).__name__},
        )
        return 0


# ---------------------------------------------------------------------------
# The child process
# ---------------------------------------------------------------------------
@dataclasses.dataclass(frozen=True, slots=True)
class NameVideoChildOutcome:
    """How the render child ended: its exit code and its parsed one-line failure."""

    returncode: int
    failure: ChildFailure | None
    #: The sanitised line for logs (slugs and type names only), truncated.
    detail: str


def _outcome_detail(failure: ChildFailure | None, raw: bytes) -> str:
    if failure is None:
        return "unparseable stderr" if raw.strip() else ""
    return f"{failure.stage} {failure.template_id} {failure.detail}"[:_STDERR_DETAIL_CHARS]


def _kill_group(pid: int) -> None:
    with contextlib.suppress(OSError):
        os.killpg(pid, signal.SIGKILL)


def _ffmpeg_dir(ffmpeg_binary: str) -> str | None:
    resolved = shutil.which(ffmpeg_binary)
    return str(Path(resolved).parent) if resolved else None


def build_child_env(
    settings: Any, *, root: Path, tmpdir: Path, parent_env: Mapping[str, str] | None = None
) -> dict[str, str]:
    """The render child's environment, built from scratch (§2.8 step 6), NOT inherited.

    ``PATH`` starts with the directory of ``settings.ffmpeg_binary`` so the engine's bare
    ``ffmpeg`` is the probed one (§2.2 fact 9). The TTS keys are added only when set. **Never
    log the result**: it holds secrets.
    """
    parent = os.environ if parent_env is None else parent_env
    path_parts = [part for part in parent.get("PATH", "").split(os.pathsep) if part]
    ffmpeg_dir = _ffmpeg_dir(str(getattr(settings, "ffmpeg_binary", "ffmpeg")))
    if ffmpeg_dir:
        path_parts = [ffmpeg_dir, *(part for part in path_parts if part != ffmpeg_dir)]
    env: dict[str, str] = {
        "PATH": os.pathsep.join(path_parts) or os.defpath,
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "TMPDIR": str(tmpdir),
        "PYTHONDONTWRITEBYTECODE": "1",
        "OMP_NUM_THREADS": "1",
        "OPENBLAS_NUM_THREADS": "1",
        ROOT_ENV: str(root),
    }
    home = parent.get("HOME")
    if home:
        env["HOME"] = home
    tts_keys = str(getattr(settings, "namevideo_tts_api_key", "") or "").strip()
    gemini_key = str(getattr(settings, "gemini_api_key", "") or "").strip()
    if tts_keys:
        env[TTS_KEYS_ENV] = tts_keys
    if gemini_key:
        env[TTS_KEY_ENV] = gemini_key
    if not (tts_keys or gemini_key) and not _TTS_WARNED:
        _TTS_WARNED.append(True)
        _LOG.warning(
            "no Gemini TTS key is configured; every name video uses its template's fixed line",
            extra={"event": "namevideo.tts.no_key"},
        )
    return env


async def run_namevideo_child(
    spec_path: Path,
    out_dir: Path,
    *,
    env: Mapping[str, str],
    timeout_s: float,
    spawn: SpawnChild | None = None,
    kill_group: Callable[[int], None] | None = None,
) -> NameVideoChildOutcome:
    """Run ``python -m bayram.namevideo.render_child --spec F --out D`` in its own process
    group, with ``env`` as its WHOLE environment.

    The spec travels in a FILE, never on argv. On ``TimeoutError`` and ``CancelledError`` the
    whole group (the child, the engine's ffmpeg, the overlay pass) is ``SIGKILL``ed and reaped,
    then the exception propagates (``run_card_child``'s pattern).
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
        env=dict(env),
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
    raw = stderr or b""
    failure = parse_failure_line(raw) if raw.strip() else None
    return NameVideoChildOutcome(
        returncode=proc.returncode or 0, failure=failure, detail=_outcome_detail(failure, raw)
    )


async def run_namevideo_preflight(settings: Any, *, spawn: SpawnChild | None = None) -> list[str]:
    """Run the preflight CLI once (worker startup, §2.5) and log what is offered. Never raises.

    Returns the offered template ids (``[]`` on any failure). Problems are logged at ERROR, one
    line each; nothing here gates anything (the offer reader and the render child do).
    """
    root = namevideo_root(settings)
    create = spawn or asyncio.create_subprocess_exec
    try:
        proc = await create(
            sys.executable,
            "-m",
            _PREFLIGHT_MODULE,
            "--root",
            str(root),
            "--json",
            start_new_session=True,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            stdout, _ = await asyncio.wait_for(proc.communicate(), _PREFLIGHT_TIMEOUT_S)
        except TimeoutError:
            _kill_group(proc.pid)
            await proc.wait()
            raise
        report = json.loads(stdout or b"{}")
        templates = report.get("templates", []) if isinstance(report, dict) else []
    except Exception as exc:
        _LOG.warning(
            "the name-video preflight could not run",
            extra={"event": "namevideo.preflight.failed", "detail": type(exc).__name__},
        )
        return []
    offered: list[str] = []
    for item in templates if isinstance(templates, list) else []:
        if not isinstance(item, dict):
            continue
        template_id = str(item.get("id", "?"))[:32]
        if item.get("offered") is True:
            offered.append(template_id)
        problems = item.get("problems")
        for problem in problems if isinstance(problems, list) else []:
            _LOG.error(
                "a name-video template has a host problem",
                extra={
                    "event": "namevideo.preflight.problem",
                    "template_id": template_id,
                    "problem": str(problem)[:120],
                },
            )
    _LOG.info(
        "name-video preflight finished",
        extra={"event": "namevideo.preflight", "root": str(root), "offered": offered},
    )
    return offered


# ---------------------------------------------------------------------------
# The job
# ---------------------------------------------------------------------------
class _VideoFailedError(Exception):
    """Internal: a step decided the video fails with ``code`` (and ``reason``)."""

    def __init__(self, code: str, detail: str = "", *, reason: str | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.detail = detail
        self.reason = reason


class _VideoGoneError(Exception):
    """Internal: the row was erased, reaped or moved on by someone else — a no-op."""


def _shareable(result: RenderResult) -> bool:
    """§2.9: only a name-only render whose name was really spoken as predicted is reused."""
    return (
        not result.photo_used
        and result.display_matches
        and result.tts_probe
        and result.tts_fallbacks == 0
    )


class _VideoJob:
    """One run of :func:`render_name_video`. Holds what the failure path needs."""

    def __init__(
        self,
        ctx: Mapping[str, Any],
        container: AppContainer,
        payload: VideoJobPayload,
        *,
        clock: Callable[[], datetime],
        spawn: SpawnChild | None,
    ) -> None:
        self.ctx = ctx
        self.container = container
        self.payload = payload
        self.clock = clock
        self.spawn = spawn
        self.row: VideoRow | None = None
        self.settled = False
        #: Every object stored so far. Until ``complete`` records them, nothing else knows
        #: they exist, so any exit short of ``done`` deletes them.
        self.stored: dict[str, StoredFile] = {}

    @property
    def video_id(self) -> str:
        return str(self.payload.video_id)

    def _log_context(self) -> dict[str, Any]:
        context: dict[str, Any] = {"video_id": self.video_id}
        if self.row is not None:
            context["template_id"] = self.row.template_id
            context["lang"] = self.row.lang
            context["channel"] = self.row.channel
            context["has_photo"] = self.row.has_photo
        return context

    def _result(self, status: str) -> dict[str, Any]:
        return {"videoId": self.video_id, "status": status}

    # -- the happy path --------------------------------------------------------
    async def run(self) -> dict[str, Any]:
        repo = self.container.namevideo_repo
        if repo is None:
            _LOG.error(
                "the name-video job has no repository; the video cannot be loaded",
                extra={"event": "namevideo.job.unwired", **self._log_context()},
            )
            return self._result("unwired")
        loaded = await repo.get(self.payload.video_id)
        if isinstance(loaded, Err):
            _LOG.error(
                "the name video could not be loaded; the reaper will settle it",
                extra={"event": "namevideo.job.load_failed", **self._log_context()},
            )
            return self._result("unavailable")
        row = loaded.value
        if row is None or row.recipient_name is None:
            return self._result("gone")
        self.row = row

        settings = self.container.settings
        policy = resolve_name_video_policy(
            settings, host_ok=self.ctx.get(NEWYEAR_HOST_OK_CTX_KEY) is True
        )
        if row.status == "done":
            if not policy.enabled:
                # Switched off means inert (NEW_YEAR_NAME_VIDEO_SPEC §2.13): a delivery queued
                # before the switch flipped uploads nothing; the row records why, so a waiting
                # page stops.
                await repo.set_delivery_error(row.id, "disabled", self.clock())
                return self._result("disabled")
            await self._deliver()
            return self._result("done")
        if row.status != "queued":
            return self._result(row.status)
        if not policy.enabled:
            await self.fail("disabled")
            return self._result("failed")

        try:
            self._check_offer(row)
            await self._render(row, retention_days=policy.retention_days)
        except _VideoGoneError:
            self.settled = True
            return self._result("gone")
        except _VideoFailedError as failed:
            await self.fail(failed.code, detail=failed.detail, reason=failed.reason)
            return self._result("failed")
        await self._deliver()
        return self._result("done")

    def _check_offer(self, row: VideoRow) -> None:
        """Step 4: the worker's OWN offer must still render (template, version, lang)."""
        reader = self.container.namevideo_offer
        offered = reader.current().get(row.template_id) if reader is not None else None
        if (
            offered is None
            or row.lang not in offered.languages
            or offered.version != row.template_version
        ):
            raise _VideoFailedError("unavailable", "not offered")

    async def _render(self, row: VideoRow, *, retention_days: int) -> None:
        container = self.container
        settings = container.settings
        repo = container.namevideo_repo
        slots = container.card_slots
        if repo is None or slots is None:
            raise _VideoFailedError("render", "unwired")
        try:
            # THE CARDS' semaphore: a card and a video never render at the same time.
            await asyncio.wait_for(slots.acquire(), settings.namevideo_slot_wait_s)
        except TimeoutError as exc:
            raise _VideoFailedError("timeout", "slot_wait") from exc
        try:
            await self._render_and_record(row, repo, slots, retention_days=retention_days)
        except BaseException:
            await asyncio.shield(self._discard_unrecorded())
            raise
        self.settled = True
        reloaded = await repo.get(row.id)
        if not isinstance(reloaded, Err) and reloaded.value is not None:
            self.row = reloaded.value
        else:
            self.row = dataclasses.replace(row, status="done")

    async def _render_and_record(
        self,
        row: VideoRow,
        repo: NameVideoRepo,
        slots: asyncio.Semaphore,
        *,
        retention_days: int,
    ) -> None:
        """``rendering`` → child → storage → ``complete``. The caller holds the slot."""
        workdir = scratch_root(self.container.workspace_root) / str(row.id)
        try:
            try:
                marked = await repo.mark_rendering(row.id, self.clock())
                if isinstance(marked, Err):
                    raise _VideoFailedError("render", "mark_rendering")
                if not marked.value:
                    raise _VideoGoneError
                self.row = dataclasses.replace(row, status="rendering")
                result, out_dir = await self._produce(row, repo, workdir)
            finally:
                slots.release()
            media_id, media = await self._store(row, out_dir, result)
            now = self.clock()
            completed = await repo.complete(
                row.id, media, now, expires_at=now + timedelta(days=retention_days)
            )
            if isinstance(completed, Err):
                raise _VideoFailedError("storage", "complete")
            if not completed.value:
                raise _VideoGoneError  # erased (or reaped) mid-render
            self.stored.clear()  # recorded: the files are the video now
            _LOG.info(
                "a name video was stored",
                extra={
                    "event": "namevideo.job.stored",
                    **self._log_context(),
                    "media_id": str(media_id),
                    "shared": media.cache_key is not None,
                },
            )
        finally:
            await asyncio.to_thread(shutil.rmtree, workdir, ignore_errors=True)
            # Idempotent; covers every failure path between the two clears.
            await repo.clear_photo(row.id)

    async def _produce(
        self, row: VideoRow, repo: NameVideoRepo, workdir: Path
    ) -> tuple[RenderResult, Path]:
        """Write spec (+ photo), drop the DB photo, run the child, read its result."""
        settings = self.container.settings
        out_dir = workdir / _OUT_DIRNAME
        tmp_dir = workdir / _TMP_DIRNAME
        spec_path = workdir / SPEC_FILE_NAME
        template = catalogue_entry(row.template_id)
        if row.recipient_name is None or template is None:
            raise _VideoFailedError("unavailable", "not in catalogue")

        photo: tuple[bytes, str] | None = None
        if row.has_photo:
            fetched = await repo.get_photo(row.id)
            if isinstance(fetched, Err):
                raise _VideoFailedError("render", "get_photo")
            if fetched.value is None:
                # Cleared while queued (safety net, erasure): never render without the face.
                raise _VideoFailedError("photo", "photo expired", reason="expired")
            photo = fetched.value
        photo_file = None if photo is None else f"photo.{extension_for(photo[1])}"
        root = namevideo_root(settings).resolve()
        spec = encode_spec(
            VideoSpec(
                template_id=row.template_id,
                template_version=row.template_version,
                lang=row.lang,
                name=row.recipient_name,
                photo_file=photo_file,
                cta_position=template.cta_position,
                cta_locale=cta_locale_for_video(row.lang),
                ffmpeg_binary=settings.ffmpeg_binary,
                root=str(root),
            )
        )
        await asyncio.to_thread(
            _write_scratch, workdir, spec_path, out_dir, tmp_dir, spec, photo_file, photo
        )
        del photo
        # From here the only copy of the photo is in the scratch directory (§2.8 step 6).
        cleared = await repo.clear_photo(row.id)
        if isinstance(cleared, Err):
            _LOG.error(
                "a name-video photo could not be cleared before the render; the safety net will",
                extra={"event": "namevideo.job.clear_photo_failed", **self._log_context()},
            )

        env = build_child_env(settings, root=root, tmpdir=tmp_dir)
        started = time.monotonic()
        try:
            outcome = await run_namevideo_child(
                spec_path,
                out_dir,
                env=env,
                timeout_s=settings.namevideo_render_timeout_s,
                spawn=self.spawn,
            )
        except TimeoutError as exc:
            raise _VideoFailedError("timeout", "render_timeout") from exc
        except OSError as exc:
            raise _VideoFailedError("render", type(exc).__name__) from exc
        if outcome.returncode != 0:
            raise _child_failure(outcome)
        try:
            text = await asyncio.to_thread((out_dir / RESULT_FILE_NAME).read_text, encoding="utf-8")
            result = decode_result(text)
        except (OSError, ValueError) as exc:
            raise _VideoFailedError("render", f"result {type(exc).__name__}") from exc
        _LOG.info(
            "a name video was rendered",
            extra={
                "event": "namevideo.job.rendered",
                **self._log_context(),
                "duration_ms": int((time.monotonic() - started) * 1000),
                "video_ms": result.duration_ms,
                "photo_used": result.photo_used,
                "tts_calls": result.tts_calls,
                "tts_fallbacks": result.tts_fallbacks,
            },
        )
        if result.tts_fallbacks > 0:
            # The R3 metric: a render whose name was NOT spoken (quota, outage).
            _LOG.info(
                "a name video fell back to its fixed voice line",
                extra={
                    "event": "namevideo.tts_fallback",
                    "video_id": self.video_id,
                    "template_id": row.template_id,
                    "lang": row.lang,
                },
            )
        return result, out_dir

    async def _store(
        self, row: VideoRow, out_dir: Path, result: RenderResult
    ) -> tuple[UUID, NewMedia]:
        """Put the three outputs under a fresh media id, recording each as it lands."""
        storage = self.container.storage
        media_id = uuid4()
        files: dict[str, StoredFile] = {}
        for filename, local_name, content_type in _MEDIA:
            path = out_dir / local_name
            try:
                data = await asyncio.to_thread(path.read_bytes)
            except OSError as exc:
                raise _VideoFailedError("render", f"missing {local_name}") from exc
            key = namevideo_key(media_id, filename)
            put = await storage.put(key, data, content_type=content_type)
            if isinstance(put, Err):
                raise _VideoFailedError("storage", filename)
            stored = StoredFile(
                key=put.value.key, sha256=put.value.sha256, size_bytes=put.value.size_bytes
            )
            self.stored[filename] = stored
            files[filename] = stored
        media = NewMedia(
            media_id=media_id,
            cache_key=row.cache_key if _shareable(result) else None,
            template_id=row.template_id,
            template_version=row.template_version,
            lang=row.lang,
            photo_used=result.photo_used,
            video=files["video.mp4"],
            poster=files["poster.jpg"],
            thumb=files["thumb.jpg"],
            duration_ms=result.duration_ms,
            width=result.width,
            height=result.height,
        )
        return media_id, media

    async def _discard_unrecorded(self) -> None:
        """Delete what ``_store`` put that ``complete`` never recorded. Never raises."""
        if not self.stored:
            return
        stored = dict(self.stored)
        try:
            # A cancellation can land after ``complete`` committed but before it returned: a
            # ``done`` row's files are its video and stay. Unreadable: leave them, the purge
            # deletes every key of an expired media row whether or not a column names it.
            repo = self.container.namevideo_repo
            if repo is not None:
                loaded = await repo.get(self.payload.video_id)
                if isinstance(loaded, Err):
                    return
                if loaded.value is not None and loaded.value.status == "done":
                    self.settled = True
                    self.row = loaded.value
                    return
            await _delete_files(self.container.storage, stored)
            self.stored.clear()
        except Exception as exc:
            _LOG.error(
                "unrecorded name-video files could not be discarded",
                extra={
                    "event": "namevideo.job.discard_failed",
                    **self._log_context(),
                    "detail": type(exc).__name__,
                },
            )

    async def _deliver(self) -> None:
        """Step 8: send into the chat when asked. A delivery failure never changes status."""
        if self.payload.deliver_chat_id is None or self.row is None:
            return
        repo = self.container.namevideo_repo
        if repo is None:
            return
        row = self.row
        media: MediaRow | None = None
        if row.media_id is not None:
            loaded = await repo.get_media(row.media_id)
            if not isinstance(loaded, Err):
                media = loaded.value
        if media is None:
            await repo.set_delivery_error(row.id, "storage", self.clock())
            return
        bot = self.ctx.get(_BOT_CTX_KEY)
        if bot is None:
            _LOG.error(
                "the name-video job has no bot; the video is not delivered",
                extra={"event": "namevideo.job.no_bot", **self._log_context()},
            )
            await repo.set_delivery_error(row.id, "network", self.clock())
            return
        from bayram.bot.namevideo_delivery import deliver_video, delivery_error_code

        delivered = await deliver_video(
            bot,
            row,
            media,
            storage=self.container.storage,
            progress_message_id=self.payload.progress_message_id,
            forget_file_id=repo.clear_media_file_id,
        )
        if isinstance(delivered, Err):
            code = delivery_error_code(delivered.error)
            _LOG.warning(
                "a name video was rendered but not delivered",
                extra={
                    "event": "namevideo.job.delivery_failed",
                    **self._log_context(),
                    "delivery_error": code,
                },
            )
            await repo.set_delivery_error(row.id, code, self.clock())
            return
        await repo.set_delivered(row.id, media.id, delivered.value, self.clock())

    # -- the failure path (§2.8 step 9) ------------------------------------------
    async def fail(self, code: str, *, detail: str = "", reason: str | None = None) -> None:
        """Mark failed, refund (only on ``Ok(True)``), tell the customer. Never raises."""
        if self.settled or self.row is None or self.row.status == "done":
            return
        self.settled = True
        row = self.row
        _LOG.warning(
            "a name video failed",
            extra={
                "event": "namevideo.job.failed",
                **self._log_context(),
                "failure_code": code,
                "failure_reason": reason,
                "failure_detail": detail[:_STDERR_DETAIL_CHARS],
            },
        )
        repo = self.container.namevideo_repo
        try:
            if repo is None:
                return
            failed = await repo.mark_failed(row.id, code, reason, self.clock())
            if isinstance(failed, Err):
                _LOG.error(
                    "a failed name video could not be marked failed; the reaper will",
                    extra={"event": "namevideo.job.mark_failed_failed", **self._log_context()},
                )
                return
            if not failed.value:
                _LOG.info(
                    "a name video was already settled; the failure path stands down",
                    extra={"event": "namevideo.job.already_settled", **self._log_context()},
                )
                return
            budget = self.container.namevideo_budget
            if budget is not None and row.budget_day_index is not None:
                refunded = await budget.refund(row.owner_key, day_index=row.budget_day_index)
                if isinstance(refunded, Err):
                    _LOG.error(
                        "a failed name video could not be refunded",
                        extra={"event": "namevideo.job.refund_failed", **self._log_context()},
                    )
            # A video a payment bought gives the payment back as a credit (§10.5, the song rule).
            await restore_paid_credit(self.container.namevideo_purchases, row.id, self.clock())
            bot = self.ctx.get(_BOT_CTX_KEY)
            if self.payload.deliver_chat_id is not None and bot is not None:
                from bayram.bot.namevideo_delivery import deliver_failure

                await deliver_failure(
                    bot,
                    dataclasses.replace(
                        row, status="failed", failure_code=code, failure_reason=reason
                    ),
                    progress_message_id=self.payload.progress_message_id,
                )
        except Exception as exc:
            _LOG.error(
                "the name-video failure path raised",
                extra={
                    "event": "namevideo.job.fail_raised",
                    **self._log_context(),
                    "detail": type(exc).__name__,
                },
            )


def _child_failure(outcome: NameVideoChildOutcome) -> _VideoFailedError:
    """Map the child's one line to a failure (§2.8 step 7)."""
    failure = outcome.failure
    detail = outcome.detail or f"exit {outcome.returncode}"
    if failure is not None and failure.refusal is not None:
        return _VideoFailedError(failure.refusal, detail, reason=failure.detail)
    if failure is not None and failure.stage in _UNAVAILABLE_STAGES:
        return _VideoFailedError("unavailable", detail)
    return _VideoFailedError("render", detail)


def _write_scratch(
    workdir: Path,
    spec_path: Path,
    out_dir: Path,
    tmp_dir: Path,
    spec: str,
    photo_file: str | None,
    photo: tuple[bytes, str] | None,
) -> None:
    workdir.mkdir(parents=True, exist_ok=True)
    workdir.chmod(0o700)
    out_dir.mkdir(exist_ok=True)
    tmp_dir.mkdir(exist_ok=True)
    spec_path.write_text(spec, encoding="utf-8")
    if photo_file is not None and photo is not None:
        (workdir / photo_file).write_bytes(photo[0])


async def _delete_files(storage: Storage, files: Mapping[str, StoredFile]) -> None:
    for item in files.values():
        removed = await storage.delete(item.key)
        if isinstance(removed, Err):
            _LOG.error(
                "a name-video object could not be deleted; the retention pass will",
                extra={"event": "namevideo.job.orphan", "key": item.key},
            )


async def render_name_video(
    ctx: Mapping[str, Any],
    payload: Any,
    *,
    clock: Callable[[], datetime] | None = None,
    spawn: SpawnChild | None = None,
) -> dict[str, Any]:
    """Render one name video and deliver it when asked (NEW_YEAR_NAME_VIDEO_SPEC §2.8).

    Never raises anything but ``CancelledError``. Returns ``{"videoId", "status"}`` — no name.
    ``clock`` and ``spawn`` are test seams; arq calls this with ``(ctx, payload)`` only.
    """
    decoded = decode_job_payload(payload)
    if decoded is None:
        _LOG.error(
            "a name-video job carried a malformed payload",
            extra={"event": "namevideo.job.bad_payload"},
        )
        return {"videoId": None, "status": "invalid"}
    container = ctx.get(_CONTAINER_CTX_KEY)
    if not isinstance(container, AppContainer):
        _LOG.error(
            "the name-video job has no container",
            extra={"event": "namevideo.job.unwired", "video_id": str(decoded.video_id)},
        )
        return {"videoId": str(decoded.video_id), "status": "unwired"}
    job = _VideoJob(ctx, container, decoded, clock=clock or _utc_now, spawn=spawn)
    try:
        return await job.run()
    except asyncio.CancelledError:
        await asyncio.shield(job.fail("timeout", detail="cancelled"))
        raise
    except Exception as exc:
        _LOG.error(
            "the name-video job raised",
            extra={
                "event": "namevideo.job.raised",
                "video_id": str(decoded.video_id),
                "detail": type(exc).__name__,
            },
        )
        await job.fail("render", detail=type(exc).__name__)
        return {"videoId": str(decoded.video_id), "status": "failed"}


assert render_name_video.__name__ == NAME_VIDEO_JOB_NAME, (
    "the enqueue name and the job function have drifted apart; ARQ would never dispatch"
)
