"""Burn the CTA band into a finished name video (NEW_YEAR_NAME_VIDEO_SPEC §2.6).

The engine assembles its output by stream copy, so the band cannot be injected into its
segments without editing the engine (which is frozen, §2.2). Instead the render child
re-encodes the finished video **once**, overlaying a still PNG of the band::

    <ffmpeg> -hide_banner -loglevel error -y -i <src> -loop 1 -i <band.png>
      -filter_complex "[0:v][1:v]overlay=0:<y>:format=auto:shortest=1[v]"
      -map "[v]" -map "0:a?" <ENCODE_ARGS without -an> -threads 1
      -c:a copy -movflags +faststart <out>

The encoder settings are the engine's own :data:`bayram.newyear.video.ENCODE_ARGS` (minus
``-an``: the output keeps the master audio, stream-copied), so a re-sync that changes them
flows through. The host ffmpeg has no ``drawtext``; the text is drawn by Pillow
(:mod:`bayram.cta.band`). ffmpeg's stderr goes to ``/dev/null`` and a failure raises
:class:`OverlayError` without its text.

**Heavy module**: Pillow (through ``band``) and the engine's ``video`` module.
"""

from __future__ import annotations

import ctypes
import signal
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Final

from bayram.cta.band import band_height, draw_band
from bayram.cta.copy import CtaLocale, CtaPosition
from bayram.newyear.video import ENCODE_ARGS, HEIGHT, WIDTH

__all__ = ["BAND_PNG_NAME", "OverlayError", "apply_band", "band_y", "overlay_argv"]

BAND_PNG_NAME: Final[str] = "cta-band.png"

_PR_SET_PDEATHSIG: Final[int] = 1


class OverlayError(RuntimeError):
    """ffmpeg failed or timed out while burning in the band. Never carries ffmpeg's text."""


def band_y(position: CtaPosition, *, height: int = HEIGHT, width: int = WIDTH) -> int:
    """The band's top edge in the video: 0 for ``top``, ``height - band_height`` for ``bottom``."""
    return 0 if position == "top" else height - band_height(width)


def _video_encode_args() -> list[str]:
    """``ENCODE_ARGS`` with ``-an`` removed (the band pass keeps the audio)."""
    return [arg for arg in ENCODE_ARGS if arg != "-an"]


def overlay_argv(src: Path, band_png: Path, out: Path, *, y: int, ffmpeg_binary: str) -> list[str]:
    """The ffmpeg argv for one overlay pass. Carries file paths only, never a name."""
    return [
        ffmpeg_binary,
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(src),
        # The band is looped for the whole video and ``shortest=1`` ends with the video. A
        # single un-looped image frame stops being drawn partway through the engine's
        # concatenated output (found 2026-12-09: the band vanished after ~12 s of chaqqon).
        "-loop",
        "1",
        "-i",
        str(band_png),
        "-filter_complex",
        f"[0:v][1:v]overlay=0:{y}:format=auto:shortest=1[v]",
        "-map",
        "[v]",
        "-map",
        "0:a?",
        *_video_encode_args(),
        "-threads",
        "1",
        "-c:a",
        "copy",
        "-movflags",
        "+faststart",
        str(out),
    ]


def _die_with_parent() -> None:  # pragma: no cover - runs in the forked ffmpeg, Linux only
    libc = ctypes.CDLL("libc.so.6", use_errno=True)
    libc.prctl(_PR_SET_PDEATHSIG, signal.SIGKILL, 0, 0, 0)


def _preexec() -> Callable[[], None] | None:
    return _die_with_parent if sys.platform.startswith("linux") else None


def apply_band(
    src: Path,
    out: Path,
    *,
    locale: CtaLocale,
    position: CtaPosition,
    ffmpeg_binary: str,
    workdir: Path,
    timeout_s: float,
) -> None:
    """Write ``out``: ``src`` with the band burned in at ``position``.

    Raises :class:`OverlayError` on any ffmpeg failure or timeout.
    """
    workdir.mkdir(parents=True, exist_ok=True)
    band_png = workdir / BAND_PNG_NAME
    draw_band(WIDTH, locale=locale, position=position).save(band_png, "PNG")
    argv = overlay_argv(src, band_png, out, y=band_y(position), ffmpeg_binary=ffmpeg_binary)
    try:
        completed = subprocess.run(
            argv,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            preexec_fn=_preexec(),
            timeout=timeout_s,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise OverlayError("ffmpeg timed out") from exc
    except OSError as exc:
        raise OverlayError("ffmpeg could not start") from exc
    finally:
        band_png.unlink(missing_ok=True)
    if completed.returncode != 0:
        raise OverlayError(f"ffmpeg exited {completed.returncode}")
