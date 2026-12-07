"""The recipient's photo: open it safely, find the face, crop a portrait around it.

The photo is composited into the scene as it is — never sent to an image model, never altered
beyond crop, resize and a light colour grade — and it lives only in the order's temporary work
directory, so nothing of it outlives the render.

Face detection uses OpenCV's bundled Haar cascade (the optional ``newyear`` extra). Without
OpenCV, or when no face is found, the crop falls back to the upper centre of the photo, which is
where a face sits in most phone photos.
"""

from __future__ import annotations

import io
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageOps

__all__ = ["PhotoRefused", "Portrait", "appear", "load_portrait", "oval_frame", "snapshot"]

MAX_BYTES: Final[int] = 20 * 1024 * 1024
MAX_PIXELS: Final[int] = 40_000_000
MIN_SIDE: Final[int] = 160
#: The portrait crop's aspect (width / height): an upright oval.
ASPECT: Final[float] = 0.8
OUT_HEIGHT: Final[int] = 640


class PhotoRefused(ValueError):  # noqa: N818 - a refusal, not a crash
    """The upload cannot be used; ``reason`` is a stable code for the bot's reply."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True, slots=True)
class Portrait:
    image: Image.Image  # RGB, ASPECT, OUT_HEIGHT tall
    face_found: bool


def _open(data: bytes) -> Image.Image:
    if len(data) > MAX_BYTES:
        raise PhotoRefused("too_large")
    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    try:
        opened = Image.open(io.BytesIO(data))
        opened.load()
    except (OSError, Image.DecompressionBombError) as error:
        raise PhotoRefused("not_an_image") from error
    image = ImageOps.exif_transpose(opened).convert("RGB")
    if min(image.size) < MIN_SIDE:
        raise PhotoRefused("too_small")
    return image


def _largest_face(image: Image.Image) -> tuple[int, int, int, int] | None:
    try:
        import cv2
        import numpy as np
    except ImportError:
        return None
    scale = 800 / max(image.size)
    small = image.resize((round(image.width * scale), round(image.height * scale)))
    gray = cv2.cvtColor(np.asarray(small), cv2.COLOR_RGB2GRAY)
    cascade = cv2.CascadeClassifier(
        cv2.data.haarcascades + "haarcascade_frontalface_default.xml"  # type: ignore[attr-defined]
    )
    found = cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=6, minSize=(40, 40))
    if len(found) == 0:
        return None
    x, y, w, h = max(found, key=lambda f: f[2] * f[3])
    return (round(x / scale), round(y / scale), round(w / scale), round(h / scale))


def _crop_box(
    size: tuple[int, int], face: tuple[int, int, int, int] | None
) -> tuple[int, int, int, int]:
    width, height = size
    h: float
    if face is None:
        # Upper centre: head-and-shoulders in most phone photos.
        h = min(height, width / ASPECT) * 0.8
        cx, cy = width / 2, h / 2 + height * 0.05
    else:
        fx_, fy, fw, fh = face
        h = fh * 2.6  # forehead room above, shoulders below
        cx, cy = fx_ + fw / 2, fy + fh * 0.62
    h = min(h, height, width / ASPECT)
    w = h * ASPECT
    left = min(max(0.0, cx - w / 2), width - w)
    top = min(max(0.0, cy - h / 2), height - h)
    return (round(left), round(top), round(left + w), round(top + h))


def load_portrait(source: Path | bytes) -> Portrait:
    """The face-centred portrait crop of an uploaded photo, or :class:`PhotoRefused`."""
    data = source.read_bytes() if isinstance(source, Path) else source
    image = _open(data)
    face = _largest_face(image)
    crop = image.crop(_crop_box(image.size, face))
    crop = crop.resize((round(OUT_HEIGHT * ASPECT), OUT_HEIGHT), Image.Resampling.LANCZOS)
    return Portrait(image=crop, face_found=face is not None)


def _oval(size: tuple[int, int], inset: float = 0) -> Image.Image:
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).ellipse((inset, inset, size[0] - inset, size[1] - inset), fill=255)
    return mask


def oval_frame(
    portrait: Image.Image, height: int, *, warmth: float = 0.15, feather: float = 0.0
) -> Image.Image:
    """An RGBA oval portrait in a thin gold ring, warm-graded to sit in a candle-lit scene.

    ``feather`` > 0 drops the ring and softens the edge instead (a photo seen through a thaw).
    """
    width = round(height * ASPECT)
    photo = portrait.resize((width, height), Image.Resampling.LANCZOS)
    photo = ImageEnhance.Color(photo).enhance(0.9)
    tint = Image.new("RGB", photo.size, (255, 196, 120))
    photo = Image.blend(photo, ImageChops.multiply(photo, tint), warmth)
    ring = max(4, height // 45)
    if feather > 0:
        sprite = photo.convert("RGBA")
        sprite.putalpha(
            _oval(photo.size, height * feather).filter(ImageFilter.GaussianBlur(height * feather))
        )
        return sprite
    sprite = Image.new("RGBA", (width + 2 * ring, height + 2 * ring), (0, 0, 0, 0))
    gold = Image.new("RGBA", sprite.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(gold)
    for i in range(ring):  # a little bevel: bright at the top, deeper at the bottom
        k = i / max(1, ring - 1)
        color = (
            round(250 - 60 * k),
            round(206 - 80 * k),
            round(110 - 80 * k),
            255,
        )
        draw.ellipse((i, i, sprite.width - i, sprite.height - i), outline=color, width=1)
    sprite.alpha_composite(gold)
    inner = photo.convert("RGBA")
    inner.putalpha(_oval(photo.size, 0.5))
    sprite.alpha_composite(inner, (ring, ring))
    return sprite


def appear(sprite: Image.Image, k: float) -> Image.Image:
    """``sprite`` at visibility ``k`` (0..1), easing in from 92 % scale."""
    k = max(0.0, min(1.0, k))
    if k >= 1:
        return sprite
    scale = 0.92 + 0.08 * (1 - math.cos(math.pi * k)) / 2
    size = (max(1, round(sprite.width * scale)), max(1, round(sprite.height * scale)))
    out = Image.new("RGBA", sprite.size, (0, 0, 0, 0))
    small = sprite.resize(size, Image.Resampling.BILINEAR)
    small.putalpha(small.getchannel("A").point(lambda v: round(v * k)))
    out.alpha_composite(small, ((sprite.width - size[0]) // 2, (sprite.height - size[1]) // 2))
    return out


def snapshot(photo: Image.Image, height: int, *, angle: float) -> Image.Image:
    """An instant-photo print: white border, thicker at the bottom, tilted, with a soft shadow."""
    width = round(height * 0.8)
    border, bottom = max(8, height // 18), max(20, height // 6)
    inner = photo.resize((width, height), Image.Resampling.LANCZOS)
    card = Image.new("RGBA", (width + 2 * border, height + border + bottom), (250, 248, 240, 255))
    card.paste(inner, (border, border))
    pad = 30
    out = Image.new("RGBA", (card.width + 2 * pad, card.height + 2 * pad), (0, 0, 0, 0))
    shadow = Image.new("L", out.size, 0)
    ImageDraw.Draw(shadow).rectangle(
        (pad + 6, pad + 10, pad + card.width + 6, pad + card.height + 10), fill=120
    )
    out.paste((0, 0, 0, 255), (0, 0), shadow.filter(ImageFilter.GaussianBlur(9)))
    out.alpha_composite(card, (pad, pad))
    return out.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)
