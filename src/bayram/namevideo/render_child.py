"""Render one name video: the child-process entry point (NEW_YEAR_NAME_VIDEO_SPEC §2.10).

``python -m bayram.namevideo.render_child --spec <dir>/spec.json --out <dir>`` reads a
:class:`~bayram.namevideo.render_spec.VideoSpec`, runs the frozen engine
(``bayram.newyear.render.render``, public API only), burns in the Bayram CTA band
(:func:`bayram.cta.overlay.apply_band`), extracts a poster and a thumbnail, and writes
``result.json``. The worker job runs it in its own process group with an environment it builds
itself (TTS keys, ``TMPDIR``, ``PATH``) and kills the group on timeout or cancellation.

The contract, all of it load-bearing:

- **First thing in** :func:`main`: ``os.nice(10)`` and, on Linux, a 1.5 GiB ``RLIMIT_AS``
  (the engine composes 720x1280 RGBA layers and may load OpenCV). ffmpeg inherits both.
- **Version gate**: the engine's ``TEMPLATES[id].version`` must equal the spec's version and
  offer the spec's language, else stage ``version`` (the job maps it to a refunded
  ``unavailable``): a stale manifest never produces a broken file.
- **TTS observer**: ``bayram.newyear.tts.speak_name`` (a module attribute, which the templates
  call through the module) is wrapped in memory to count calls and ``None`` returns. Nothing on
  disk is touched. A render with a fallback is delivered but never cached (§2.9).
- **Exit 0 on success.** On any failure exactly one stderr line and exit 2:
  ``"<stage> <template_id|-> <ExceptionType>"`` or ``"refused name|photo <reason>"``. No
  traceback, no message, no name: the engine's exceptions carry stderr tails and names.

**Heavy module**: imports the engine (Pillow, numpy) and Pillow directly.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import warnings
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType, TracebackType
from typing import Any, Final

from bayram.namevideo.render_spec import (
    EXIT_FAILED,
    EXIT_OK,
    POSTER_NAME,
    REFUSED,
    RESULT_FILE_NAME,
    TEMPLATE_ID_RE,
    THUMB_MAX_BYTES,
    THUMB_NAME,
    VIDEO_MAX_BYTES,
    VIDEO_NAME,
    RenderResult,
    VideoSpec,
    decode_spec,
    encode_result,
)

__all__ = [
    "ADDRESS_SPACE_LIMIT",
    "OVERLAY_TIMEOUT_S",
    "RAW_NAME",
    "TtsObserver",
    "VersionMismatchError",
    "install_tts_observer",
    "main",
    "render_video",
]

#: 1.5 GiB of address space (§2.10): not RSS; numpy, OpenCV and x264 reserve above what they use.
ADDRESS_SPACE_LIMIT: Final[int] = 1536 * 1024 * 1024
#: The band re-encode at ``-threads 1`` takes ~10–25 s on the host; the job's own timeout
#: (``namevideo_render_timeout_s``) is the real bound.
OVERLAY_TIMEOUT_S: Final[float] = 300.0
_FFPROBE_TIMEOUT_S: Final[float] = 30.0
_FRAME_TIMEOUT_S: Final[float] = 60.0

#: The engine's output before the band pass; deleted once the band is in.
RAW_NAME: Final[str] = "raw.mp4"
_FRAME_NAME: Final[str] = "poster-frame.png"
#: The poster is the end card: the frame 1.5 s before the end (name, greeting, band).
POSTER_OFFSET_S: Final[float] = 1.5
POSTER_QUALITY: Final[int] = 85
THUMB_SIZE: Final[tuple[int, int]] = (180, 320)
THUMB_QUALITY: Final[int] = 80

_SLUG: Final = re.compile(r"^[a-z_]{1,32}$")


class VersionMismatchError(RuntimeError):
    """The engine on this host is not the version (or lacks the language) the spec was made for."""


class OutputTooLargeError(RuntimeError):
    """The finished video is over ``VIDEO_MAX_BYTES``."""


class ProbeError(RuntimeError):
    """ffprobe / the poster frame failed. Never carries ffmpeg's text."""


# ------------------------------------------------------------------ stage tracking


class _Stage:
    """Where the child is, for the one-line failure report. Never holds user text."""

    name: str = "start"
    template_id: str = "-"


def _enter(stage: str) -> None:
    _Stage.name = stage


class _Refused(Exception):  # noqa: N818 - a refusal, carried to main()
    def __init__(self, kind: str, reason: object) -> None:
        super().__init__(kind)
        self.kind = kind
        self.reason = reason if isinstance(reason, str) and _SLUG.fullmatch(reason) else "invalid"


# ------------------------------------------------------------------ the TTS observer


@dataclass(slots=True)
class TtsObserver:
    """Counts ``speak_name`` calls and ``None`` (fallback) returns seen during one render."""

    probe: bool = False
    calls: int = 0
    fallbacks: int = 0
    _restore: Callable[[], None] | None = field(default=None, repr=False)

    def uninstall(self) -> None:
        if self._restore is not None:
            self._restore()
            self._restore = None


def install_tts_observer(module: ModuleType | None = None) -> TtsObserver:
    """Wrap ``module.speak_name`` (default: ``bayram.newyear.tts``) in a counting wrapper.

    The wrapper calls the original and returns its result unchanged. If the module or the
    attribute is missing (an engine re-sync renamed it), nothing is installed and
    ``probe`` is ``False`` — such a render is never cached.
    """
    observer = TtsObserver()
    if module is None:
        try:
            from bayram.newyear import tts as engine_tts
        except Exception:
            return observer
        module = engine_tts
    target: ModuleType = module
    original = getattr(target, "speak_name", None)
    if not callable(original):
        return observer

    def speak_name(*args: Any, **kwargs: Any) -> Any:
        observer.calls += 1
        result = original(*args, **kwargs)
        if result is None:
            observer.fallbacks += 1
        return result

    setattr(target, "speak_name", speak_name)  # noqa: B010 - an in-memory wrap, never on disk
    observer.probe = True

    def restore() -> None:
        setattr(target, "speak_name", original)  # noqa: B010

    observer._restore = restore
    return observer


# ------------------------------------------------------------------ ffmpeg helpers


def ffprobe_for(ffmpeg_binary: str) -> str:
    """``ffprobe`` beside ``ffmpeg_binary`` (``ffmpeg`` -> ``ffprobe`` in the basename)."""
    path = Path(ffmpeg_binary)
    probe_name = path.name.replace("ffmpeg", "ffprobe")
    return probe_name if path.parent == Path() else str(path.with_name(probe_name))


def probe_video(video: Path, ffmpeg_binary: str) -> tuple[int, int, int]:
    """``(duration_ms, width, height)`` of ``video``. Raises :class:`ProbeError`."""
    argv = [
        ffprobe_for(ffmpeg_binary),
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
        "format=duration:stream=width,height",
        "-of",
        "json",
        str(video),
    ]
    try:
        completed = subprocess.run(
            argv,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=_FFPROBE_TIMEOUT_S,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ProbeError("ffprobe failed") from exc
    if completed.returncode != 0:
        raise ProbeError("ffprobe failed")
    try:
        body = json.loads(completed.stdout)
        duration = float(body["format"]["duration"])
        stream = body["streams"][0]
        width, height = int(stream["width"]), int(stream["height"])
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise ProbeError("ffprobe output") from exc
    return round(duration * 1000), width, height


def write_stills(video: Path, out_dir: Path, *, duration_ms: int, ffmpeg_binary: str) -> None:
    """``poster.jpg`` (full size, q85) and ``thumb.jpg`` (180x320, ≤ 200 KB) from the end card."""
    from PIL import Image

    frame = out_dir / _FRAME_NAME
    at = max(0.0, duration_ms / 1000 - POSTER_OFFSET_S)
    argv = [
        ffmpeg_binary,
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-ss",
        f"{at:.3f}",
        "-i",
        str(video),
        "-frames:v",
        "1",
        "-threads",
        "1",
        str(frame),
    ]
    try:
        completed = subprocess.run(
            argv,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=_FRAME_TIMEOUT_S,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ProbeError("poster frame failed") from exc
    if completed.returncode != 0 or not frame.is_file():
        raise ProbeError("poster frame failed")
    try:
        with Image.open(frame) as opened:
            image = opened.convert("RGB")
        image.save(out_dir / POSTER_NAME, "JPEG", quality=POSTER_QUALITY, optimize=True)
        thumb = image.resize(THUMB_SIZE, Image.Resampling.LANCZOS)
        quality = THUMB_QUALITY
        while True:
            thumb.save(out_dir / THUMB_NAME, "JPEG", quality=quality, optimize=True)
            if (out_dir / THUMB_NAME).stat().st_size <= THUMB_MAX_BYTES or quality <= 40:
                break
            quality -= 10
    finally:
        frame.unlink(missing_ok=True)
    if (out_dir / THUMB_NAME).stat().st_size > THUMB_MAX_BYTES:
        raise OutputTooLargeError("thumb over cap")


# ------------------------------------------------------------------ the render


def _check_version(spec: VideoSpec) -> None:
    from bayram.newyear.templates import TEMPLATES

    template = TEMPLATES.get(spec.template_id)
    if template is None:
        raise VersionMismatchError("unknown template")
    if template.version != spec.template_version or spec.lang not in template.languages:
        raise VersionMismatchError("version or language")


def render_video(spec: VideoSpec, spec_dir: Path, out_dir: Path) -> RenderResult:
    """Render, brand and still ``spec`` into ``out_dir``. Raises on any failure."""
    from bayram.cta.overlay import apply_band
    from bayram.newyear import render as engine
    from bayram.newyear.photo import PhotoRefused

    out_dir.mkdir(parents=True, exist_ok=True)
    _enter("version")
    _check_version(spec)

    _enter("tts")
    observer = install_tts_observer()
    raw = out_dir / RAW_NAME
    photo = spec_dir / spec.photo_file if spec.photo_file is not None else None
    _enter("render")
    try:
        rendered = engine.render(
            Path(spec.root), spec.template_id, spec.lang, spec.name, raw, photo=photo
        )
    except engine.NameRefused as exc:
        raise _Refused("name", exc.reason) from None
    except PhotoRefused as exc:
        raise _Refused("photo", exc.reason) from None
    finally:
        observer.uninstall()

    _enter("cta")
    video = out_dir / VIDEO_NAME
    apply_band(
        raw,
        video,
        locale=spec.cta_locale,
        position=spec.cta_position,
        ffmpeg_binary=spec.ffmpeg_binary,
        workdir=out_dir,
        timeout_s=OVERLAY_TIMEOUT_S,
    )
    raw.unlink(missing_ok=True)

    _enter("size")
    if video.stat().st_size > VIDEO_MAX_BYTES:
        raise OutputTooLargeError("video over cap")

    _enter("probe")
    duration_ms, width, height = probe_video(video, spec.ffmpeg_binary)
    write_stills(video, out_dir, duration_ms=duration_ms, ffmpeg_binary=spec.ffmpeg_binary)

    return RenderResult(
        photo_used=bool(rendered.photo_used),
        duration_ms=duration_ms,
        width=width,
        height=height,
        engine_key=rendered.key,
        display_matches=rendered.display == spec.name,
        tts_probe=observer.probe,
        tts_calls=observer.calls,
        tts_fallbacks=observer.fallbacks,
    )


# ------------------------------------------------------------------ the child's main


def _failure_line(exc: BaseException) -> str:
    if isinstance(exc, _Refused):
        return f"{REFUSED} {exc.kind} {exc.reason}\n"
    template = _Stage.template_id if TEMPLATE_ID_RE.fullmatch(_Stage.template_id) else "-"
    stage = _Stage.name if _Stage.name != REFUSED else "start"
    return f"{stage} {template} {type(exc).__name__}\n"


def _write_failure(exc: BaseException) -> None:
    try:
        sys.stderr.write(_failure_line(exc))
        sys.stderr.flush()
    except Exception:  # pragma: no cover - nothing left to report to
        pass


def _excepthook(_type: type[BaseException], exc: BaseException, _tb: TracebackType | None) -> None:
    _write_failure(exc)


def _harden_process() -> None:
    """``nice 10`` and, on Linux, the address-space cap. ffmpeg inherits both."""
    os.nice(10)
    if sys.platform.startswith("linux"):
        import resource

        if hasattr(resource, "RLIMIT_AS"):
            resource.setrlimit(resource.RLIMIT_AS, (ADDRESS_SPACE_LIMIT, ADDRESS_SPACE_LIMIT))


def _parse_args(argv: Sequence[str]) -> tuple[Path, Path]:
    """``--spec F --out D``, in either order. Hand-rolled: argparse prints usage to stderr."""
    if len(argv) != 4:
        raise ValueError("argv")
    pairs = dict(zip(argv[0::2], argv[1::2], strict=True))
    if set(pairs) != {"--spec", "--out"}:
        raise ValueError("argv")
    return Path(pairs["--spec"]), Path(pairs["--out"])


def main(argv: Sequence[str] | None = None) -> int:
    """The child's entry point. Returns the exit code; see the module docstring."""
    sys.excepthook = _excepthook
    warnings.simplefilter("ignore")
    _Stage.template_id = "-"
    try:
        _enter("setup")
        _harden_process()
        _enter("args")
        spec_path, out_dir = _parse_args(sys.argv[1:] if argv is None else argv)
        _enter("spec")
        spec = decode_spec(spec_path.read_text(encoding="utf-8"))
        _Stage.template_id = spec.template_id
        result = render_video(spec, spec_path.parent, out_dir)
        _enter("result")
        tmp = out_dir / (RESULT_FILE_NAME + ".tmp")
        tmp.write_text(encode_result(result), encoding="utf-8")
        tmp.replace(out_dir / RESULT_FILE_NAME)
    except BaseException as exc:
        _write_failure(exc)
        return EXIT_FAILED
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
