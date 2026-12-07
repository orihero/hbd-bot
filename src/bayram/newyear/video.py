"""Encode Pillow frames to segments that concatenate by stream copy, and assemble the result.

Every segment — built once or rendered per order — goes through :data:`ENCODE_ARGS`, so the
concat demuxer can join them with ``-c copy``: same codec, profile, size, pixel format, frame
rate and timebase, and each segment opens on an IDR frame.

Synchronous by design: rendering is CPU-bound Pillow work, run by a worker in a thread.
"""

from __future__ import annotations

import subprocess
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Final

from PIL import Image

__all__ = [
    "ENCODE_ARGS",
    "FPS",
    "HEIGHT",
    "WIDTH",
    "RenderError",
    "assemble",
    "encode_frames",
]

WIDTH: Final[int] = 720
HEIGHT: Final[int] = 1280
FPS: Final[int] = 30

#: The one encoder setting every segment shares. Change it and every static segment must be
#: rebuilt (bump the template version), or stream-copy concat produces a broken file.
ENCODE_ARGS: Final[tuple[str, ...]] = (
    "-c:v", "libx264",
    "-preset", "veryfast",
    "-crf", "20",
    "-pix_fmt", "yuv420p",
    "-profile:v", "high",
    "-level", "4.0",
    "-r", str(FPS),
    "-g", str(FPS * 2),
    "-bf", "2",
    "-x264-params", "scenecut=0:open-gop=0",
    "-video_track_timescale", "15360",
    "-an",
)  # fmt: skip

_TIMEOUT_S: Final[float] = 300.0


class RenderError(RuntimeError):
    """ffmpeg failed or the inputs are inconsistent. Carries the stderr tail."""


def _ffmpeg() -> str:
    return "ffmpeg"


def _check_size(frame: Image.Image, index: int) -> None:
    if frame.size != (WIDTH, HEIGHT):
        raise RenderError(f"frame {index} is {frame.size}, expected {(WIDTH, HEIGHT)}")


def encode_frames(frames: Iterable[Image.Image], out: Path) -> int:
    """Pipe RGB frames into ffmpeg; returns the frame count. Raises :class:`RenderError`."""
    out.parent.mkdir(parents=True, exist_ok=True)
    argv = [
        _ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{WIDTH}x{HEIGHT}", "-r", str(FPS),
        "-i", "-",
        *ENCODE_ARGS,
        str(out),
    ]  # fmt: skip
    process = subprocess.Popen(argv, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    assert process.stdin is not None
    count = 0
    try:
        for frame in frames:
            _check_size(frame, count)
            process.stdin.write(frame.convert("RGB").tobytes())
            count += 1
        process.stdin.close()
        assert process.stderr is not None
        stderr = process.stderr.read()
        process.wait(timeout=_TIMEOUT_S)
    except BaseException:
        process.kill()
        process.wait()
        raise
    if process.returncode != 0:
        raise RenderError(f"encode {out.name}: {stderr.decode(errors='replace')[-2000:]}")
    return count


def assemble(segments: Sequence[Path], audio: Path | None, out: Path) -> None:
    """Concat ``segments`` by stream copy and mux ``audio`` (copied, shortest wins)."""
    out.parent.mkdir(parents=True, exist_ok=True)
    listing = out.with_suffix(".concat.txt")
    listing.write_text(
        "".join(f"file '{segment.resolve().as_posix()}'\n" for segment in segments),
        encoding="utf-8",
    )
    argv = [_ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
            "-f", "concat", "-safe", "0", "-i", str(listing)]  # fmt: skip
    if audio is not None:
        argv += ["-i", str(audio), "-map", "0:v:0", "-map", "1:a:0", "-shortest"]
    argv += ["-c", "copy", "-movflags", "+faststart", str(out)]
    try:
        result = subprocess.run(argv, capture_output=True, timeout=_TIMEOUT_S, check=False)
    finally:
        listing.unlink(missing_ok=True)
    if result.returncode != 0:
        raise RenderError(f"assemble {out.name}: {result.stderr.decode(errors='replace')[-2000:]}")
