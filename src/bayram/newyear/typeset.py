"""Fonts, glyph coverage and fitting a name into a box. Pure Pillow, no I/O but font files."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from importlib import resources
from pathlib import Path
from typing import Final

from PIL import Image, ImageDraw, ImageFont

__all__ = [
    "FONT_DISPLAY",
    "FONT_SERIF",
    "FittedText",
    "covers",
    "fit_text",
    "font",
    "text_mask",
]

_FONTS = resources.files("bayram.newyear") / "assets" / "fonts"

#: Montserrat (OFL) — heavy geometric sans; the fireworks sample its strokes into dots.
FONT_DISPLAY: Final[str] = "montserrat/Montserrat[wght].ttf"
#: Playfair (OFL) — the end card and the blessing lines.
FONT_SERIF: Final[str] = "playfair/Playfair[opsz,wdth,wght].ttf"


def _path(name: str) -> Path:
    return Path(str(_FONTS / name))


@lru_cache(maxsize=256)
def font(name: str, size: int, weight: int = 400) -> ImageFont.FreeTypeFont:
    """A variable font instance at ``size`` px and ``weight``. Cached: Pillow fonts are immutable
    once the variation is set and we never mutate them after this call."""
    face = ImageFont.truetype(str(_path(name)), size)
    axes = face.get_variation_axes()
    values: list[float] = []
    for axis in axes:
        raw = axis["name"]
        label = raw.decode() if isinstance(raw, bytes) else str(raw)
        low, high = float(axis["minimum"] or 0), float(axis["maximum"] or 0)
        if label == "Weight":
            values.append(max(low, min(high, weight)))
        elif label == "Optical size":
            values.append(max(low, min(high, size)))
        else:
            values.append(float(axis["default"] or 0))
    if values:
        face.set_variation_by_axes(values)
    return face


@lru_cache(maxsize=8)
def _notdef_signature(name: str) -> tuple[tuple[int, int], bytes]:
    probe = font(name, 48)
    mask = probe.getmask("￿")
    return mask.size, bytes(mask)


def covers(name: str, text: str) -> bool:
    """True when every non-space character of ``text`` has a real glyph (not .notdef)."""
    probe = font(name, 48)
    notdef = _notdef_signature(name)
    for character in set(text):
        if character.isspace():
            continue
        mask = probe.getmask(character)
        if (mask.size, bytes(mask)) == notdef:
            return False
    return True


@dataclass(frozen=True, slots=True)
class FittedText:
    lines: tuple[str, ...]
    size: int
    line_height: int
    width: int
    height: int


def _measure(face: ImageFont.FreeTypeFont, line: str) -> tuple[int, int]:
    left, top, right, bottom = face.getbbox(line)
    return int(right - left), int(bottom - top)


def _layouts(text: str, max_lines: int) -> list[tuple[str, ...]]:
    words = text.split(" ")
    options: list[tuple[str, ...]] = [(text,)]
    if max_lines >= 2 and len(words) >= 2:
        for cut in range(1, len(words)):
            options.append((" ".join(words[:cut]), " ".join(words[cut:])))
    return options


def fit_text(
    text: str,
    *,
    font_name: str,
    weight: int,
    box: tuple[int, int],
    max_size: int,
    min_size: int,
    max_lines: int = 2,
    line_spacing: float = 1.08,
) -> FittedText | None:
    """The largest size (and line split) at which ``text`` fits ``box``; ``None`` if even
    ``min_size`` does not fit — the caller refuses the name for this template."""
    box_w, box_h = box
    best: FittedText | None = None
    for lines in _layouts(text, max_lines):
        low, high = min_size, max_size
        found: FittedText | None = None
        while low <= high:
            size = (low + high) // 2
            face = font(font_name, size, weight)
            widths = [_measure(face, line)[0] for line in lines]
            ascent, descent = face.getmetrics()
            line_h = int((ascent + descent) * line_spacing)
            total_h = line_h * len(lines)
            if max(widths) <= box_w and total_h <= box_h:
                found = FittedText(lines, size, line_h, max(widths), total_h)
                low = size + 1
            else:
                high = size - 1
        if found and (best is None or found.size > best.size):
            best = found
    return best


def text_mask(
    fitted: FittedText,
    *,
    font_name: str,
    weight: int,
    canvas: tuple[int, int],
    center: tuple[int, int],
) -> Image.Image:
    """An ``L`` mask the size of ``canvas`` with the fitted lines centred on ``center``."""
    mask = Image.new("L", canvas, 0)
    draw = ImageDraw.Draw(mask)
    face = font(font_name, fitted.size, weight)
    cx, cy = center
    top = cy - fitted.height // 2
    for index, line in enumerate(fitted.lines):
        y = top + index * fitted.line_height + fitted.line_height // 2
        draw.text((cx, y), line, font=face, fill=255, anchor="mm")
    return mask
