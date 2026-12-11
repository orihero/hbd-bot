"""Render one New Year card: the child-process entry point (NEW_YEAR_CARDS_SPEC §2.4).

``python -m bayram.cards.render --spec <file.json> --out <dir>`` reads a
:class:`~bayram.cards.render_spec.CardSpec` from the file and writes ``card.mp4``,
``card.jpg`` and (when asked) ``card.gif`` into the directory. The worker job runs it in its
own process group and kills the group on timeout or cancellation (§2.8).

The contract, all of it load-bearing:

- **The spec travels in a file**, never on argv, so no process listing can show a name.
- **First thing in** :func:`main`: ``os.nice(10)`` and, on Linux, a 1 GiB ``RLIMIT_AS``.
  ffmpeg inherits both. The rlimit turns a runaway into a failed card instead of an OOM kill
  of the worker; the < 350 MB RSS target is a manual gate (§7.1).
- **ffmpeg dies with the child**: on Linux it is spawned with ``PR_SET_PDEATHSIG = SIGKILL``.
- **Frames are streamed** into ffmpeg's stdin one at a time and never kept in a list (the
  prototype peaked at 490–790 MB; the host has about 830 MB free).
- **The Bayram CTA band** (NEW_YEAR_NAME_VIDEO_SPEC §2.6): when ``spec.cta`` is set, every
  frame is passed through :func:`_branded` before it is written or saved as the poster, so the
  MP4, the JPG, the hold frames and the GIF made from the MP4 all carry it. The band is compact
  (one line) and lives inside the bottom 6 % safe margin, below all card text.
- **Exit 0 on success.** On any failure, exactly one stderr line ``"<stage> <style_id>
  <ExceptionType>"`` and exit 2. No traceback, no message, no repr: a Pillow ``ValueError``
  can contain the text it was drawing. ``sys.excepthook`` and warnings are silenced the same
  way, and ffmpeg's own stderr goes to ``/dev/null``.

**Heavy module**: Pillow and numpy.
"""

from __future__ import annotations

import contextlib
import ctypes
import hashlib
import os
import signal
import subprocess
import sys
import warnings
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import TracebackType
from typing import IO, Final

from PIL import Image

from bayram.cards.catalogue import STYLE_ID_PATTERN, StyleId
from bayram.cards.engine import CANVAS, FPS, H, W
from bayram.cards.recipes import RECIPES, Recipe, RecipeContext, TextBox
from bayram.cards.render_spec import (
    EXIT_FAILED,
    EXIT_OK,
    GIF_MAX_BYTES,
    GIF_NAME,
    JPG_NAME,
    MP4_MAX_BYTES,
    MP4_NAME,
    CardSpec,
    decode_spec,
)
from bayram.cta.band import band_layer

__all__ = [
    "CANVAS",
    "CardSpec",
    "EncodeError",
    "LayoutReport",
    "OutputTooLargeError",
    "RenderedPaths",
    "build_recipe",
    "cta_layer",
    "layout",
    "main",
    "render",
]

#: §2.4: card encoding. Previews override crf/preset (``bayram.cards.previews``).
CARD_CRF: Final[int] = 23
CARD_PRESET: Final[str] = "veryfast"
CARD_JPG_QUALITY: Final[int] = 90

#: The GIF pass (§2.4): from the MP4, 540 px wide, 12 fps.
GIF_WIDTH: Final[int] = 540
GIF_FPS: Final[int] = 12

#: 1 GiB of address space (§2.4): not RSS; numpy and x264 reserve well above what they touch.
ADDRESS_SPACE_LIMIT: Final[int] = 1024 * 1024 * 1024

_PR_SET_PDEATHSIG: Final[int] = 1

#: The CTA band's height cap: the 6 % safe margin of the 1350 px canvas (single-line form).
CTA_MAX_HEIGHT: Final[int] = 81


class EncodeError(RuntimeError):
    """ffmpeg exited non-zero, or closed its input early."""


class OutputTooLargeError(RuntimeError):
    """The MP4 came out over :data:`~bayram.cards.render_spec.MP4_MAX_BYTES`."""


@dataclass(frozen=True, slots=True)
class LayoutReport:
    """What ``layout`` drew: the text boxes on the poster frame and the poster's hash."""

    style_id: str
    canvas: tuple[int, int]
    boxes: tuple[TextBox, ...]
    #: sha256 of the poster's RGB bytes: the determinism test compares two of these.
    poster_sha256: str


@dataclass(frozen=True, slots=True)
class RenderedPaths:
    mp4: Path
    jpg: Path
    #: ``None`` when no GIF was asked for, or it came out over 8 MB and was deleted.
    gif: Path | None


# ------------------------------------------------------------------ stage tracking


class _Stage:
    """Where the child is, for the one-line failure report. Never holds user text."""

    name: str = "start"


def _enter(stage: str) -> None:
    _Stage.name = stage


# ------------------------------------------------------------------ building and layout


def cta_layer(spec: CardSpec) -> Image.Image | None:
    """The full-canvas band layer for ``spec``, or ``None`` when the card is unbranded."""
    if not spec.cta:
        return None
    return band_layer(CANVAS, locale=spec.locale, position="bottom", max_height=CTA_MAX_HEIGHT)


def _branded(frame: Image.Image, layer: Image.Image | None) -> Image.Image:
    """``frame`` with the band alpha-blended on, as a new image (recipes may reuse frames)."""
    if layer is None:
        return frame
    out = frame.copy()
    out.paste(layer, (0, 0), layer)
    return out


def build_recipe(spec: CardSpec, recorder: list[TextBox] | None = None) -> Recipe:
    """The recipe for ``spec``. ``KeyError`` (carrying only the style id) for an unknown style."""
    builder = RECIPES.get(StyleId(spec.style_id))
    if builder is None:
        raise KeyError(spec.style_id if STYLE_ID_PATTERN.fullmatch(spec.style_id) else "-")
    ctx = RecipeContext(
        style_id=StyleId(spec.style_id),
        locale=spec.locale,
        recipient=spec.recipient,
        sender=spec.sender,
        recorder=recorder,
    )
    return builder(ctx)


def layout(spec: CardSpec) -> LayoutReport:
    """Draw the poster frame only (no ffmpeg) and report every text box drawn on it."""
    boxes: list[TextBox] = []
    recipe = build_recipe(spec, boxes)
    poster = _branded(recipe.frame(recipe.poster_index), cta_layer(spec))
    if poster.size != CANVAS:
        raise ValueError("recipe frame size")
    digest = hashlib.sha256(poster.tobytes()).hexdigest()
    return LayoutReport(spec.style_id, CANVAS, tuple(boxes), digest)


# ------------------------------------------------------------------ ffmpeg


def _die_with_parent() -> None:  # pragma: no cover - runs in the forked ffmpeg, Linux only
    libc = ctypes.CDLL("libc.so.6", use_errno=True)
    libc.prctl(_PR_SET_PDEATHSIG, signal.SIGKILL, 0, 0, 0)


def _preexec() -> Callable[[], None] | None:
    return _die_with_parent if sys.platform.startswith("linux") else None


def _run_ffmpeg(argv: Sequence[str]) -> None:
    completed = subprocess.run(
        list(argv),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        preexec_fn=_preexec(),
        check=False,
    )
    if completed.returncode != 0:
        raise EncodeError(f"ffmpeg exited {completed.returncode}")


def _mp4_argv(
    spec: CardSpec, out: Path, *, crf: int, preset: str, out_size: tuple[int, int] | None
) -> list[str]:
    argv = [
        spec.ffmpeg_binary,
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{W}x{H}",
        "-r",
        str(FPS),
        "-i",
        "-",
    ]
    if out_size is not None:
        ow, oh = out_size
        vf = f"scale={ow}:{oh}:flags=lanczos"
        even = (ow - ow % 2, oh - oh % 2)
        if even != out_size:
            # yuv420p needs even dimensions and the previews' 540x675 has an odd height, so
            # the MP4 drops the last row (540x674) rather than stretch; the JPG keeps 675.
            vf += f",crop={even[0]}:{even[1]}:0:0"
        argv += ["-vf", vf]
    argv += [
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-preset",
        preset,
        "-crf",
        str(crf),
        "-threads",
        "1",
        "-movflags",
        "+faststart",
        "-an",
        str(out),
    ]
    return argv


def _gif_argv(spec: CardSpec, mp4: Path, out: Path) -> list[str]:
    graph = (
        f"fps={GIF_FPS},scale={GIF_WIDTH}:-2:flags=lanczos,split[a][b];"
        "[a]palettegen=stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=4"
    )
    return [
        spec.ffmpeg_binary,
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-threads",
        "1",
        "-i",
        str(mp4),
        "-filter_threads",
        "1",
        "-filter_complex",
        graph,
        "-loop",
        "0",
        str(out),
    ]


def _stream(
    recipe: Recipe,
    stdin: IO[bytes],
    on_poster: Callable[[Image.Image], None],
    layer: Image.Image | None = None,
) -> None:
    last: bytes = b""
    for i in range(recipe.frame_count):
        frame = _branded(recipe.frame(i), layer)
        if i == recipe.poster_index:
            on_poster(frame)
        last = frame.tobytes()
        stdin.write(last)
    for _ in range(recipe.hold_frames):
        stdin.write(last)


# ------------------------------------------------------------------ render


def render(
    spec: CardSpec,
    out_dir: Path,
    *,
    crf: int = CARD_CRF,
    preset: str = CARD_PRESET,
    out_size: tuple[int, int] | None = None,
    jpg_quality: int = CARD_JPG_QUALITY,
) -> RenderedPaths:
    """Write ``card.mp4``, ``card.jpg`` and (if ``spec.gif``) ``card.gif`` into ``out_dir``.

    Raises on any failure; :func:`main` turns that into the one-line report.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    mp4, jpg, gif = out_dir / MP4_NAME, out_dir / JPG_NAME, out_dir / GIF_NAME

    _enter("recipe")
    recipe = build_recipe(spec)
    _enter("cta")
    layer = cta_layer(spec)

    def save_poster(frame: Image.Image) -> None:
        poster = frame if out_size is None else frame.resize(out_size, Image.Resampling.LANCZOS)
        poster.save(jpg, "JPEG", quality=jpg_quality, optimize=True)

    _enter("encode")
    proc = subprocess.Popen(
        _mp4_argv(spec, mp4, crf=crf, preset=preset, out_size=out_size),
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        preexec_fn=_preexec(),
    )
    assert proc.stdin is not None
    try:
        _enter("frames")
        try:
            _stream(recipe, proc.stdin, save_poster, layer)
        except BrokenPipeError as exc:
            raise EncodeError("ffmpeg closed its input") from exc
        finally:
            with contextlib.suppress(BrokenPipeError):
                proc.stdin.close()
        _enter("encode")
        if proc.wait() != 0:
            raise EncodeError(f"ffmpeg exited {proc.returncode}")
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()

    if mp4.stat().st_size > MP4_MAX_BYTES:
        raise OutputTooLargeError("mp4 over cap")

    if not spec.gif:
        return RenderedPaths(mp4, jpg, None)
    _enter("gif")
    _run_ffmpeg(_gif_argv(spec, mp4, gif))
    if gif.stat().st_size > GIF_MAX_BYTES:
        # §2.4: a GIF over the cap is dropped; the card is still done, with gif_key NULL.
        gif.unlink()
        return RenderedPaths(mp4, jpg, None)
    return RenderedPaths(mp4, jpg, gif)


# ------------------------------------------------------------------ the child's main


def _failure_line(style_id: str, exc: BaseException) -> str:
    style = style_id if STYLE_ID_PATTERN.fullmatch(style_id) else "-"
    return f"{_Stage.name} {style} {type(exc).__name__}\n"


class _Report:
    style_id: str = "-"


def _write_failure(exc: BaseException) -> None:
    try:
        sys.stderr.write(_failure_line(_Report.style_id, exc))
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
    _Report.style_id = "-"
    try:
        _enter("setup")
        _harden_process()
        _enter("args")
        spec_path, out_dir = _parse_args(sys.argv[1:] if argv is None else argv)
        _enter("spec")
        spec = decode_spec(spec_path.read_text(encoding="utf-8"))
        _Report.style_id = spec.style_id
        render(spec, out_dir)
    except BaseException as exc:
        _write_failure(exc)
        return EXIT_FAILED
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
