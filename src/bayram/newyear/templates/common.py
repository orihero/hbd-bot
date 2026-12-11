"""Pieces shared by the character templates: plates, clips, the gold end card and the audio mix."""

from __future__ import annotations

import math
import random
import subprocess
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from PIL import Image, ImageDraw, ImageFilter

from bayram.newyear import fx
from bayram.newyear.photo import appear, oval_frame
from bayram.newyear.typeset import FONT_DISPLAY, FONT_SERIF, FittedText, font, text_mask
from bayram.newyear.video import ENCODE_ARGS, FPS, HEIGHT, WIDTH, RenderError

__all__ = [
    "HANDLE",
    "PHOTO_END_NAME_Y",
    "SIZE",
    "Cue",
    "build_bed",
    "cover",
    "darken",
    "frames",
    "gold_endcard",
    "last_frame",
    "mix_order_audio",
    "CHIPMUNK",
    "LOUDSPEAKER",
    "PUSH_IN",
    "Move",
    "caption_png",
    "normalize_clip",
    "plate_segment",
    "process_audio",
    "still_frames",
    "synth_noise",
    "synth",
    "vertical_shade",
]

SIZE: Final[tuple[int, int]] = (WIDTH, HEIGHT)
HANDLE: Final[str] = "@bayram_uzbot"
#: End card with a photo: the oval's height and centre, and where the name moves to.
PHOTO_END_H: Final[int] = 330
PHOTO_END_Y: Final[int] = 330
PHOTO_END_NAME_Y: Final[int] = 650
AUDIO_RATE: Final[int] = 48_000


def frames(seconds: float) -> int:
    return round(seconds * FPS)


def cover(image: Image.Image) -> Image.Image:
    w, h = image.size
    scale = max(WIDTH / w, HEIGHT / h)
    resized = image.resize((math.ceil(w * scale), math.ceil(h * scale)), Image.Resampling.LANCZOS)
    left = (resized.width - WIDTH) // 2
    top = (resized.height - HEIGHT) // 2
    return resized.crop((left, top, left + WIDTH, top + HEIGHT))


def vertical_shade(size: tuple[int, int], *, top: float, bottom: float) -> Image.Image:
    w, h = size
    column = Image.new("L", (1, h))
    for y in range(h):
        column.putpixel((0, y), int(255 * (top + (bottom - top) * y / (h - 1))))
    return column.resize(size)


def darken(
    image: Image.Image, mask: Image.Image, color: tuple[int, int, int] = (4, 6, 18)
) -> Image.Image:
    return Image.composite(Image.new("RGB", image.size, color), image, mask)


def _run(argv: Sequence[str], what: str) -> None:
    result = subprocess.run(list(argv), capture_output=True, check=False, timeout=600)
    if result.returncode != 0:
        raise RenderError(f"{what}: {result.stderr.decode(errors='replace')[-2000:]}")


def normalize_clip(
    src: Path,
    out: Path,
    *,
    start: float,
    duration: float,
    speed: float = 1.0,
    overlay: Path | None = None,
) -> Path:
    """Cut ``duration`` seconds of ``src`` from ``start`` and re-encode with the shared args.

    ``speed`` < 1 slows the clip (a 4 s clip filling 5.2 s); any shortfall is padded by holding
    the last frame, so the segment is always exactly ``duration`` long.
    """
    vf = (
        f"trim=start={start},setpts=(PTS-STARTPTS)/{speed},fps={FPS},"
        f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase,crop={WIDTH}:{HEIGHT},"
        f"setsar=1,tpad=stop_mode=clone:stop_duration={duration},trim=duration={duration}"
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    if overlay is None:
        _run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(src), "-vf", vf,
              *ENCODE_ARGS, str(out)], f"normalize {src.name}")  # fmt: skip
    else:
        graph = f"[0:v]{vf}[v];[v][1:v]overlay=0:0:format=auto[o]"
        _run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(src),
              "-i", str(overlay), "-filter_complex", graph, "-map", "[o]",
              *ENCODE_ARGS, str(out)], f"normalize {src.name}")  # fmt: skip
    return out


def last_frame(clip: Path) -> Image.Image:
    result = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-sseof", "-0.2", "-i", str(clip),
         "-frames:v", "1", "-f", "image2pipe", "-vcodec", "png", "-"],
        capture_output=True, check=False, timeout=60,
    )  # fmt: skip
    if result.returncode != 0 or not result.stdout:
        raise RenderError(
            f"last frame of {clip.name}: {result.stderr.decode(errors='replace')[-500:]}"
        )
    import io

    return cover(Image.open(io.BytesIO(result.stdout)).convert("RGB"))


def gold_endcard(
    base: Image.Image,
    fitted: FittedText,
    *,
    weight: int,
    center: tuple[int, int],
    greeting: str,
    footer: str,
    seconds: float,
    seed: int,
    photo: Image.Image | None = None,
) -> Iterator[Image.Image]:
    """The name in gold on a blurred, darkened still, the greeting under it, the handle below.

    With ``photo`` the portrait sits in a gold oval above the name; pass a ``center`` that
    leaves room for it (:data:`PHOTO_END_NAME_Y`).
    """
    backdrop = darken(base.filter(ImageFilter.GaussianBlur(7)), Image.new("L", SIZE, 165))
    sprite = oval_frame(photo, PHOTO_END_H, warmth=0.08) if photo is not None else None
    mask = text_mask(fitted, font_name=FONT_SERIF, weight=weight, canvas=SIZE, center=center)
    bbox = mask.getbbox() or (0, 0, 1, 1)
    fill = fx.gold_fill(SIZE, bbox[1], bbox[3])
    greet_face = font(FONT_SERIF, 46, 600)
    handle_face = font(FONT_DISPLAY, 44, 700)
    foot_face = font(FONT_DISPLAY, 28, 500)
    snow = fx.Snow(SIZE, seed=seed + 3, count=110)
    rng = random.Random(seed + 4)
    twinkles = [
        (
            rng.uniform(bbox[0] - 40, bbox[2] + 40),
            rng.uniform(bbox[1] - 50, bbox[3] + 40),
            rng.uniform(0, 6.28),
        )
        for _ in range(26)
    ]
    greet_y = bbox[3] + 72
    for i in range(frames(seconds)):
        t = i / FPS
        a_name = fx.smoothstep(t / 0.5)
        frame = Image.composite(fill, backdrop, mask.point(lambda v, a=a_name: v * a))
        if sprite is not None:
            shown = appear(sprite, fx.smoothstep(t / 0.6))
            frame.paste(
                shown.convert("RGB"),
                (360 - sprite.width // 2, PHOTO_END_Y - sprite.height // 2),
                shown.getchannel("A"),
            )
        layer = Image.new("RGB", SIZE, (0, 0, 0))
        draw = ImageDraw.Draw(layer)
        for x, y, ph in twinkles:
            k = max(0.0, math.sin(ph + t * 4.0)) ** 3 * a_name
            if k > 0.05:
                r = 1 + 4 * k
                c = fx._scale((255, 240, 200), k)
                draw.line((x - r * 2, y, x + r * 2, y), fill=c, width=1)
                draw.line((x, y - r * 2, x, y + r * 2), fill=c, width=1)
        frame = fx.add_glow(frame, layer, radius=4)
        snow.draw(frame, t, opacity=0.6)
        draw = ImageDraw.Draw(frame)
        a2 = fx.smoothstep((t - 0.4) / 0.5)
        draw.text(
            (360, greet_y),
            greeting,
            font=greet_face,
            fill=fx._scale((250, 246, 236), a2),
            anchor="mm",
        )
        a3 = fx.smoothstep((t - 0.8) / 0.5)
        draw.text(
            (360, 1060), HANDLE, font=handle_face, fill=fx._scale((255, 214, 120), a3), anchor="mm"
        )
        draw.text(
            (360, 1112), footer, font=foot_face, fill=fx._scale((220, 220, 230), a3), anchor="mm"
        )
        yield frame


# --------------------------------------------------------------------------- audio


#: Loudness targets (LUFS). Speech sits well above the music, which dips under every line.
VOICE_LUFS: Final[float] = -16.0
MUSIC_LUFS: Final[float] = -23.0
#: How far the music falls while someone speaks (0.4 = to 40 %, about -8 dB), and how far the
#: finished bed falls under the per-order name and lines (its music is already low there).
MUSIC_DUCK: Final[float] = 0.4
BED_DUCK: Final[float] = 0.55
DUCK_ATTACK_S: Final[float] = 0.15
DUCK_RELEASE_S: Final[float] = 0.35


@dataclass(frozen=True, slots=True)
class Cue:
    """A sound placed at ``at`` seconds, at ``gain``.

    ``kind`` decides the level: a ``voice`` is brought to :data:`VOICE_LUFS` and a ``music``
    track to :data:`MUSIC_LUFS` (``gain`` then multiplies that); ``music`` and ``bed`` dip
    under every ``voice`` in the same mix. An ``fx`` plays at ``gain`` as it is.
    """

    path: Path
    at: float
    gain: float = 1.0
    kind: str = "fx"


def voice(path: Path, at: float, gain: float = 1.0) -> Cue:
    return Cue(path, at, gain, "voice")


def music(path: Path, at: float = 0.0, gain: float = 1.0) -> Cue:
    return Cue(path, at, gain, "music")


_LOUDNESS: dict[tuple[str, float], float] = {}


def loudness(path: Path) -> float:
    """Integrated loudness of ``path`` in LUFS (ffmpeg ebur128), cached per file version."""
    key = (str(path), path.stat().st_mtime)
    if key not in _LOUDNESS:
        result = subprocess.run(
            ["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", "ebur128",
             "-f", "null", "-"],
            capture_output=True, text=True, check=False, timeout=120,
        )  # fmt: skip
        values = [
            line.split()[1] for line in result.stderr.splitlines() if line.strip().startswith("I:")
        ]
        try:
            _LOUDNESS[key] = float(values[-1])
        except (IndexError, ValueError) as exc:
            raise RenderError(f"cannot measure the loudness of {path.name}") from exc
    return _LOUDNESS[key]


def _level(cue: Cue) -> float:
    target = {"voice": VOICE_LUFS, "music": MUSIC_LUFS}.get(cue.kind)
    if target is None:
        return cue.gain
    measured = loudness(cue.path)
    if measured < -70:  # silence: leave it
        return cue.gain
    return cue.gain * 10 ** ((target - measured) / 20)


def _duck_expr(spans: Sequence[tuple[float, float]], depth: float) -> str:
    """A ``volume`` expression: 1 outside ``spans``, ``1 - depth`` inside, with short ramps."""
    if not spans:
        return "1"
    a, r = DUCK_ATTACK_S, DUCK_RELEASE_S
    ramps = [
        f"clip(min((t-{start - a:.3f})/{a},({end + r:.3f}-t)/{r}),0,1)" for start, end in spans
    ]
    inside = ramps[0]
    for ramp in ramps[1:]:
        inside = f"max({inside},{ramp})"
    return f"1-{depth}*{inside}"


def _mix(inputs: Sequence[Cue], out: Path, *, duration: float, codec: Sequence[str]) -> Path:
    argv = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"]
    for cue in inputs:
        argv += ["-i", str(cue.path)]
    spans = [(c.at, c.at + media_seconds(c.path)) for c in inputs if c.kind == "voice"]
    parts = []
    for index, cue in enumerate(inputs):
        delay = max(0, int(cue.at * 1000))
        duck = ""
        if cue.kind in ("music", "bed") and spans:
            depth = MUSIC_DUCK if cue.kind == "music" else BED_DUCK
            # The expression runs on the delayed stream, so it sees mix time.
            duck = f",volume='{_duck_expr(spans, depth)}':eval=frame"
        parts.append(
            f"[{index}:a]aresample={AUDIO_RATE},aformat=channel_layouts=stereo,"
            f"volume={_level(cue):.4f},adelay={delay}|{delay}{duck}[a{index}]"
        )
    labels = "".join(f"[a{index}]" for index in range(len(inputs)))
    graph = ";".join(parts) + (
        f";{labels}amix=inputs={len(inputs)}:normalize=0:duration=longest,apad=whole_dur={duration},"
        f"atrim=0:{duration},alimiter=limit=0.95[out]"
    )
    argv += ["-filter_complex", graph, "-map", "[out]", *codec, str(out)]
    out.parent.mkdir(parents=True, exist_ok=True)
    _run(argv, f"mix {out.name}")
    return out


def build_bed(cues: Sequence[Cue], out: Path, *, duration: float) -> Path:
    """The name-free master audio (music, fixed lines, SFX) as lossless WAV, built once."""
    return _mix(cues, out, duration=duration, codec=["-c:a", "pcm_s16le", "-ar", str(AUDIO_RATE)])


def mix_order_audio(bed: Path, cues: Sequence[Cue], out: Path, *, duration: float) -> Path:
    """Per order: the bed plus the name (and whatever follows it), encoded once to AAC."""
    return _mix(
        [Cue(bed, 0.0, kind="bed"), *cues],
        out,
        duration=duration,
        codec=["-c:a", "aac", "-b:a", "160k"],
    )


def synth(path: Path, expr: str, seconds: float) -> Path:
    """A short synthesised sound (``aevalsrc`` expression), written once and reused."""
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        _run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
              "-i", f"aevalsrc='{expr}':d={seconds}:s={AUDIO_RATE}", str(path)],
             f"synth {path.name}")  # fmt: skip
    return path


# --------------------------------------------------------------------------- stills and plates


@dataclass(frozen=True, slots=True)
class Move:
    """A camera move over a still: zoom from/to, and the crop centre drifting (fractions)."""

    zoom: tuple[float, float] = (1.0, 1.08)
    pan: tuple[tuple[float, float], tuple[float, float]] = ((0.5, 0.5), (0.5, 0.5))
    shake: float = 0.0  # pixels, decaying over the first second
    bob: float = 0.0  # pixels, a slow vertical float (flying)


PUSH_IN: Final[Move] = Move()


def caption_png(text: str, out: Path, *, y: int = 1060, size: int = 46) -> Path:
    """A transparent full-frame PNG with ``text`` in white on a soft dark band (hook lines)."""
    layer = Image.new("RGBA", SIZE, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    while True:  # shrink until it fits inside the frame with a margin
        face = font(FONT_DISPLAY, size, 700)
        box = draw.multiline_textbbox((360, y), text, font=face, anchor="mm", align="center")
        if box[2] - box[0] <= WIDTH - 110 or size <= 24:
            break
        size -= 2
    band = Image.new("L", SIZE, 0)
    ImageDraw.Draw(band).rounded_rectangle(
        (box[0] - 28, box[1] - 18, box[2] + 28, box[3] + 18), radius=22, fill=150
    )
    layer.paste((0, 0, 0, 255), (0, 0), band.filter(ImageFilter.GaussianBlur(6)))
    draw = ImageDraw.Draw(layer)
    draw.multiline_text(
        (360, y), text, font=face, anchor="mm", align="center", spacing=10,
        fill=(255, 255, 255, 255),
    )  # fmt: skip
    out.parent.mkdir(parents=True, exist_ok=True)
    layer.save(out)
    return out


def still_frames(
    image: Image.Image,
    seconds: float,
    *,
    move: Move = PUSH_IN,
    snow: bool = True,
    seed: int = 1,
    caption: Image.Image | None = None,
) -> Iterator[Image.Image]:
    """A still brought to life: a slow camera move, optional shake/bob and falling snow."""
    base = cover(image.convert("RGB"))
    big = base.resize((WIDTH * 2, HEIGHT * 2), Image.Resampling.LANCZOS)
    flakes = fx.Snow(SIZE, seed=seed, count=90) if snow else None
    rng = random.Random(seed)
    n = frames(seconds)
    for i in range(n):
        t = i / FPS
        u = fx.smoothstep(i / max(1, n - 1))
        zoom = move.zoom[0] + (move.zoom[1] - move.zoom[0]) * u
        cx = move.pan[0][0] + (move.pan[1][0] - move.pan[0][0]) * u
        cy = move.pan[0][1] + (move.pan[1][1] - move.pan[0][1]) * u
        w, h = WIDTH * 2 / zoom, HEIGHT * 2 / zoom
        jx = jy = 0.0
        if move.shake:
            k = move.shake * 2 * max(0.0, 1 - t)
            jx, jy = rng.uniform(-k, k), rng.uniform(-k, k)
        if move.bob:
            jy += math.sin(t * 2.4) * move.bob * 2
        left = min(max(0.0, cx * WIDTH * 2 - w / 2 + jx), WIDTH * 2 - w)
        top = min(max(0.0, cy * HEIGHT * 2 - h / 2 + jy), HEIGHT * 2 - h)
        frame = big.resize(SIZE, Image.Resampling.BILINEAR, box=(left, top, left + w, top + h))
        if flakes is not None:
            flakes.draw(frame, t, opacity=0.7)
        if caption is not None:
            frame.paste(caption.convert("RGB"), (0, 0), caption.getchannel("A"))
        yield frame


def plate_segment(
    plates: Path,
    stem: str,
    out: Path,
    *,
    duration: float,
    start: float = 0.0,
    clip_s: float | None = None,
    move: Move = PUSH_IN,
    snow: bool = True,
    seed: int = 1,
    caption: Path | None = None,
) -> Path:
    """``stem.mp4`` (a Flow clip) when it exists, else ``stem.jpg``/``.png`` brought to life.

    A clip shorter than ``duration`` is slowed (never below 0.6x) and then held; so a still
    can be upgraded to a clip later by dropping the file in and rebuilding. ``clip_s`` is the
    usable length of the clip; by default its measured length.
    """
    clip = plates / f"{stem}.mp4"
    if clip.exists():
        usable = clip_s if clip_s is not None else media_seconds(clip)
        speed = max(0.6, min(1.0, (usable - start) / duration))
        return normalize_clip(
            clip, out, start=start, duration=duration, speed=speed, overlay=caption
        )
    still = next((p for p in (plates / f"{stem}.jpg", plates / f"{stem}.png") if p.exists()), None)
    if still is None:
        raise RenderError(f"plate {stem}: neither .mp4 nor .jpg/.png in {plates}")
    from bayram.newyear.video import encode_frames

    cap = Image.open(caption).convert("RGBA") if caption is not None else None
    encode_frames(
        still_frames(Image.open(still), duration, move=move, snow=snow, seed=seed, caption=cap),
        out,
    )
    return out


def media_seconds(path: Path) -> float:
    """The container duration of ``path`` (ffprobe)."""
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
         str(path)],
        capture_output=True, text=True, check=False, timeout=30,
    )  # fmt: skip
    try:
        return float(result.stdout.strip())
    except ValueError as exc:
        raise RenderError(f"cannot read the duration of {path.name}") from exc


# --------------------------------------------------------------------------- audio processing


def process_audio(src: Path, out: Path, audio_filter: str) -> Path:
    """``src`` through an ffmpeg ``-af`` chain (written once; the key is the output name)."""
    if not out.exists():
        out.parent.mkdir(parents=True, exist_ok=True)
        _run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(src),
              "-af", audio_filter, "-ar", str(AUDIO_RATE), str(out)],
             f"process {src.name}")  # fmt: skip
    return out


#: A mahalla horn loudspeaker: band-limited, a little crunch and a slapback off the houses.
LOUDSPEAKER: Final[str] = (
    "highpass=f=300,lowpass=f=4200,acompressor=threshold=0.12:ratio=4:makeup=1.6,"
    "aecho=0.9:0.5:45:0.18,volume=1.1"
)
#: A small cartoon helper: about +2.5 semitones at the same tempo.
CHIPMUNK: Final[str] = "asetrate=24000*1.155,aresample=24000,atempo=0.866"


def synth_noise(path: Path, graph: str, seconds: float) -> Path:
    """A noise-based sound (applause, crash) from a lavfi ``anoisesrc`` graph."""
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        _run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
              "-i", f"anoisesrc=d={seconds}:c=pink:r={AUDIO_RATE}:a=0.5",
              "-af", graph, str(path)], f"synth {path.name}")  # fmt: skip
    return path
