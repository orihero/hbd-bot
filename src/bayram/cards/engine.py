"""Drawing primitives for the New Year card recipes (NEW_YEAR_CARDS_SPEC §2.4).

A typed port of the prototype's helpers (scratchpad ``ny/ny.py``): text masks, fills, gold and
chrome, shadow/glow/scrim, compositing, wipes, specular sweeps, Ken Burns, and the four particle
systems. **Heavy module**: Pillow and numpy. Only the render child (``bayram.cards.render``)
and the previews CLI import it; the bot, worker and webapi never do (§2.1).

What changed from the prototype, and why:

- **Backgrounds come from package data** through :mod:`importlib.resources`, never relative to
  the working directory (the worker and webapi units run from different ones), and the decoded
  image is cached (§2.4 rule 4).
- **Every RNG is seeded.** Particle systems seed once at construction, which makes them pure
  in ``t``; per-frame randomness goes through :func:`frame_rng` / :func:`frame_np_rng`, seeded by
  ``(style_id, frame_index)``, so a frame never depends on which frames were drawn before it
  (§2.4 rule 5; the prototype's s27 sparks and s03 grain did).
- **All text is Pillow** with the BASIC layout engine. The host ffmpeg has no freetype, so
  there is no drawtext anywhere (§2.4 rule 7).
- :func:`fit` jumps straight to an estimated size before stepping down, instead of walking
  down 3 px at a time from the maximum: a 24-character name at 230 px would otherwise lay out
  the text some fifty times.
"""

from __future__ import annotations

import hashlib
import math
import random
from collections.abc import Callable, Sequence
from functools import lru_cache
from importlib.resources import files
from io import BytesIO
from typing import Any, Final, Literal

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

from bayram.cards.fonts import LayoutEngine, alias_for_drawing, get_font

__all__ = [
    "CANVAS",
    "FPS",
    "H",
    "W",
    "Colour",
    "Dust",
    "Fireworks",
    "Glints",
    "Snow",
    "background",
    "background_source",
    "chrome",
    "clear_caches",
    "dot",
    "ease",
    "ease_out",
    "fit",
    "flat",
    "font",
    "frame_np_rng",
    "frame_rng",
    "glow",
    "gold",
    "kenburns",
    "paint",
    "put",
    "reveal",
    "scrim",
    "shadow",
    "star",
    "sweep",
    "text_mask",
]

#: Every recipe draws at this size, always (§2.4). Output scaling is ffmpeg's job.
CANVAS: Final[tuple[int, int]] = (1080, 1350)
W: Final[int] = CANVAS[0]
H: Final[int] = CANVAS[1]
FPS: Final[int] = 24

#: The smallest size :func:`fit` will shrink text to.
_MIN_TEXT_SIZE: Final[int] = 20

type Colour = tuple[int, int, int]
type Img = Any  # PIL.Image.Image; PIL is untyped here (pyproject: ignore_missing_imports)
type Align = Literal["center", "left", "right"]

_BG_PACKAGE: Final[str] = "bayram.cards"
_BG_DIR: Final[str] = "assets/bg"


# ------------------------------------------------------------------ easing and seeding


def ease(x: float) -> float:
    """Smoothstep on ``x`` clamped to [0, 1]."""
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def ease_out(x: float) -> float:
    """Cubic ease-out on ``x`` clamped to [0, 1]."""
    x = min(max(x, 0.0), 1.0)
    return float(1 - (1 - x) ** 3)


def _seed(style_id: str, frame_index: int, salt: str) -> int:
    digest = hashlib.sha256(f"{style_id}|{frame_index}|{salt}".encode()).digest()
    return int.from_bytes(digest[:8], "big")


def frame_rng(style_id: str, frame_index: int, salt: str = "") -> random.Random:
    """A :class:`random.Random` that depends on ``(style_id, frame_index)`` and nothing else."""
    return random.Random(_seed(style_id, frame_index, salt))


def frame_np_rng(style_id: str, frame_index: int, salt: str = "") -> np.random.Generator:
    """The numpy twin of :func:`frame_rng`."""
    return np.random.default_rng(_seed(style_id, frame_index, salt))


# ------------------------------------------------------------------ backgrounds


@lru_cache(maxsize=4)
def _background_bytes(bg_id: str) -> bytes:
    return (files(_BG_PACKAGE) / _BG_DIR / f"{bg_id}.jpg").read_bytes()


@lru_cache(maxsize=4)
def background_source(bg_id: str) -> Img:
    """The background file as stored (RGB), decoded once. Callers must not mutate it."""
    image = Image.open(BytesIO(_background_bytes(bg_id)))
    return image.convert("RGB")


@lru_cache(maxsize=4)
def background(bg_id: str) -> Img:
    """The background fitted to :data:`CANVAS`, as RGBA, decoded once.

    Shared between frames: callers ``.copy()`` before drawing on it.
    """
    image = background_source(bg_id)
    if image.size != CANVAS:
        image = ImageOps.fit(image, CANVAS, Image.Resampling.LANCZOS)
    return image.convert("RGBA")


def clear_caches() -> None:
    """Drop decoded backgrounds (the previews CLI renders all 26 styles in one process)."""
    _background_bytes.cache_clear()
    background_source.cache_clear()
    background.cache_clear()


def flat(colour: Colour, grain: float = 6, seed: int = 1) -> Img:
    """A flat colour with a soft vertical vignette and seeded grain."""
    rng = np.random.default_rng(seed)
    a = np.zeros((H, W, 3), np.float32) + np.array(colour, np.float32)
    yy = np.linspace(-1, 1, H, dtype=np.float32)[:, None, None]
    a *= 1 - 0.10 * yy**2
    a += rng.normal(0, grain, (H, W, 1)).astype(np.float32)
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).convert("RGBA")


# ------------------------------------------------------------------ text


def font(face: str, size: int, wght: float = 400) -> Any:
    """The vendored ``face`` at ``size`` px and weight ``wght``, BASIC layout (§2.4 rule 7)."""
    return get_font(face, int(size), (("wght", float(wght)),), LayoutEngine.BASIC)


def text_mask(
    text: str,
    face: str,
    size: int,
    wght: float = 400,
    spacing: float = 1.1,
    align: Align = "center",
    tracking: float = 0,
) -> Img:
    """A tight L-mode mask of (multi-line) ``text``.

    ``tracking`` adds that many pixels between characters: spaced capitals are drawn this way,
    never with literal spaces (§2.3).
    """
    f = font(face, size, wght)
    lines = [alias_for_drawing(face, ln) for ln in text.split("\n")]

    def width(ln: str) -> float:
        if not tracking:
            return float(f.getbbox(ln)[2]) if ln else 0.0
        return float(sum(f.getlength(c) + tracking for c in ln) - tracking)

    ws = [max(1, int(width(ln))) for ln in lines]
    asc, desc = f.getmetrics()
    lh = int(size * spacing)
    w = max(ws) + 20
    h = lh * (len(lines) - 1) + asc + desc + 20
    m = Image.new("L", (w, h))
    d = ImageDraw.Draw(m)
    offsets: dict[Align, Callable[[int], int]] = {
        "center": lambda lw: (w - 20 - lw) // 2,
        "left": lambda lw: 0,
        "right": lambda lw: w - 20 - lw,
    }
    for i, ln in enumerate(lines):
        x: float = 10 + offsets[align](ws[i])
        y = 10 + i * lh
        if tracking:
            for c in ln:
                d.text((x, y), c, font=f, fill=255)
                x += f.getlength(c) + tracking
        else:
            d.text((x, y), ln, font=f, fill=255)
    box = m.getbbox()
    return m.crop(box) if box else m.crop((0, 0, 1, 1))


def fit(text: str, face: str, max_w: int, size: int, **kw: Any) -> Img:
    """:func:`text_mask` at the largest size up to ``size`` whose width is at most ``max_w``.

    Every user-supplied string goes through here (§2.4 rule 3). Below :data:`_MIN_TEXT_SIZE`
    it gives up shrinking; with the 24-character cap (§2.5) that never happens at the widths
    the recipes use, which the geometry test pins.
    """
    m = text_mask(text, face, size, **kw)
    if m.width <= max_w:
        return m
    size = max(_MIN_TEXT_SIZE, min(size - 1, int(size * max_w / m.width)))
    while True:
        m = text_mask(text, face, size, **kw)
        if m.width <= max_w or size <= _MIN_TEXT_SIZE:
            return m
        size = max(_MIN_TEXT_SIZE, size - 2)


# ------------------------------------------------------------------ fills and effects


def paint(mask: Img, colour: Colour, colour2: Colour | None = None) -> Img:
    """Solid or vertical-gradient fill through ``mask``."""
    w, h = mask.size
    if colour2 is None:
        im = Image.new("RGBA", (w, h), (*colour, 0))
    else:
        t = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
        g = np.array(colour, np.float32) * (1 - t) + np.array(colour2, np.float32) * t
        im = Image.fromarray(np.broadcast_to(g, (h, w, 3)).astype(np.uint8)).convert("RGBA")
    im.putalpha(mask)
    return im


def gold(mask: Img) -> Img:
    """Metallic gold: a banded gradient through ``mask``."""
    w, h = mask.size
    t = np.linspace(0, 1, h)[:, None]
    band = 0.5 + 0.5 * np.cos(t * math.pi * 2.2 + 0.6)
    c1, c2 = np.array([255, 236, 170.0]), np.array([176, 122, 38.0])
    g = c2 + (c1 - c2) * band[..., None]
    im = Image.fromarray(np.broadcast_to(g, (h, w, 3)).astype(np.uint8)).convert("RGBA")
    im.putalpha(mask)
    return im


def chrome(mask: Img, tint: Colour = (200, 225, 255)) -> Img:
    """Glass/chrome numerals: a horizon-line reflection plus a bevel from the mask's own blur."""
    w, h = mask.size
    t = np.linspace(0, 1, h)[:, None]
    base = np.where(
        t < 0.52, 235 - 120 * (t / 0.52), 40 + 160 * np.clip((t - 0.52) / 0.48, 0, 1) ** 0.8
    )
    rgb = np.stack([base * tint[0] / 255, base * tint[1] / 255, base * tint[2] / 255], -1)
    rgb = np.broadcast_to(rgb, (h, w, 3)).copy()
    blur = np.array(mask.filter(ImageFilter.GaussianBlur(6)), np.float32) / 255
    gy, gx = np.gradient(blur)
    light: np.ndarray = np.clip(-(gx + gy) * 9, -1, 1)
    light = light[..., None]
    rgb = np.clip(rgb + light * 90, 0, 255)
    im = Image.fromarray(rgb.astype(np.uint8)).convert("RGBA")
    im.putalpha(mask)
    return im


def _scale_alpha(layer: Img, factor: float) -> Img:
    lut = [min(255, int(p * factor)) for p in range(256)]
    return layer.getchannel("A").point(lut)


def shadow(
    layer: Img,
    blur: int = 10,
    offset: tuple[int, int] = (0, 6),
    alpha: float = 0.45,
    colour: Colour = (0, 0, 0),
) -> Img:
    """``layer`` over a blurred, offset drop shadow, on a canvas padded to hold both."""
    a = layer.getchannel("A")
    if blur:
        a = a.filter(ImageFilter.GaussianBlur(blur))
    a = a.point([int(p * alpha) for p in range(256)])
    s = Image.new("RGBA", layer.size, (*colour, 0))
    s.putalpha(a)
    pad_x, pad_y = blur + abs(offset[0]), blur + abs(offset[1])
    out = Image.new("RGBA", (layer.width + 2 * pad_x, layer.height + 2 * pad_y))
    out.alpha_composite(s, (pad_x + offset[0], pad_y + offset[1]))
    out.alpha_composite(layer, (pad_x, pad_y))
    return out


def glow(layer: Img, colour: Colour, blur: int = 18, strength: float = 0.9) -> Img:
    """``layer`` over a soft halo of ``colour``."""
    pad = blur * 2
    big = Image.new("RGBA", (layer.width + 2 * pad, layer.height + 2 * pad))
    a = Image.new("L", big.size)
    a.paste(layer.getchannel("A"), (pad, pad))
    a = a.filter(ImageFilter.GaussianBlur(blur)).point(
        [min(255, int(p * strength * 1.6)) for p in range(256)]
    )
    g = Image.new("RGBA", big.size, (*colour, 0))
    g.putalpha(a)
    big.alpha_composite(g)
    big.alpha_composite(layer, (pad, pad))
    return big


def scrim(
    layer: Img, colour: Colour = (0, 0, 0), alpha: float = 0.45, pad: int = 40, radius: int = 28
) -> Img:
    """``layer`` on a soft rounded panel, for legibility over a busy background."""
    out = Image.new("RGBA", (layer.width + 2 * pad, layer.height + 2 * pad))
    box = Image.new("L", out.size)
    ImageDraw.Draw(box).rounded_rectangle(
        (0, 0, out.width - 1, out.height - 1), radius=radius, fill=int(255 * alpha)
    )
    box = box.filter(ImageFilter.GaussianBlur(10))
    panel = Image.new("RGBA", out.size, (*colour, 0))
    panel.putalpha(box)
    out.alpha_composite(panel)
    out.alpha_composite(layer, (pad, pad))
    return out


def put(
    frame: Img,
    layer: Img,
    cx: float,
    cy: float,
    alpha: float = 1.0,
    scale: float = 1.0,
    dy: int = 0,
) -> tuple[int, int, Img]:
    """Composite ``layer`` centred on ``(cx, cy + dy)``.

    Returns the top-left it was placed at and the layer as placed (scaled), so a caller can
    report its box (:meth:`bayram.cards.recipes.RecipeContext.put_text`).
    """
    if scale != 1.0:
        layer = layer.resize(
            (max(1, int(layer.width * scale)), max(1, int(layer.height * scale))),
            Image.Resampling.LANCZOS,
        )
    placed = layer
    if alpha < 1.0:
        if alpha <= 0.0:
            x0, y0 = int(cx - layer.width / 2), int(cy - layer.height / 2 + dy)
            return x0, y0, placed
        layer = layer.copy()
        layer.putalpha(_scale_alpha(layer, alpha))
    x0, y0 = int(cx - layer.width / 2), int(cy - layer.height / 2 + dy)
    _paste(frame, layer, x0, y0)
    return x0, y0, placed


def reveal(layer: Img, frac: float, soft: int = 40, vertical: bool = False) -> Img:
    """Wipe ``layer`` in left-to-right (or top-down) with a soft edge."""
    w, h = layer.size
    n = h if vertical else w
    edge = frac * (n + soft) - soft
    ramp = np.clip((edge - np.arange(n)) / soft, 0, 1).astype(np.float32)
    ramp2 = ramp[:, None] if vertical else ramp[None, :]
    a = (np.array(layer.getchannel("A"), np.float32) * ramp2).astype(np.uint8)
    out = layer.copy()
    out.putalpha(Image.fromarray(a))
    return out


def sweep(
    layer: Img, t: float, width: float = 0.12, strength: float = 0.9, angle: float = 0.5
) -> Img:
    """A specular band crossing ``layer`` once as ``t`` goes over [0, 1]."""
    w, h = layer.size
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    pos = t * (w + h * angle + 2 * w * width) - w * width
    band = np.exp(-((((xx + yy * angle) - pos) / (w * width)) ** 2)) * strength
    a = np.array(layer.getchannel("A"), np.float32) / 255 * band
    hl = np.zeros((h, w, 4), np.uint8)
    hl[..., :3] = 255
    hl[..., 3] = (a * 255).astype(np.uint8)
    out = layer.copy()
    out.alpha_composite(Image.fromarray(hl))
    return out


def kenburns(base: Img, t: float, amount: float = 0.05, cx: float = 0.5, cy: float = 0.5) -> Img:
    """A loopable push-in: the scale goes 1 -> 1 + amount -> 1 over the loop."""
    s = 1 + amount * (0.5 - 0.5 * math.cos(2 * math.pi * t))
    w, h = int(W / s), int(H / s)
    x0, y0 = int((W - w) * cx), int((H - h) * cy)
    return base.crop((x0, y0, x0 + w, y0 + h)).resize((W, H), Image.Resampling.BICUBIC)


# ------------------------------------------------------------------ particles


def dot(r: int, colour: Colour, blur: float, alpha: int = 230) -> Img:
    """A soft round sprite."""
    im = Image.new("RGBA", (r * 4, r * 4))
    ImageDraw.Draw(im).ellipse((r, r, r * 3, r * 3), fill=(*colour, alpha))
    return im.filter(ImageFilter.GaussianBlur(blur)) if blur else im


def star(size: int) -> Img:
    """A four-ray glint sprite."""
    s = size * 2 + 1
    yy, xx = np.mgrid[-size : size + 1, -size : size + 1].astype(np.float32)
    r = np.hypot(xx, yy) + 1e-3
    rays = np.maximum(
        np.exp(-((yy / 1.8) ** 2)) * np.clip(1 - np.abs(xx) / size, 0, 1) ** 1.3,
        np.exp(-((xx / 1.8) ** 2)) * np.clip(1 - np.abs(yy) / size, 0, 1) ** 1.3,
    )
    core = np.exp(-((r / (size * 0.16)) ** 2))
    halo = 0.4 * np.exp(-((r / (size * 0.35)) ** 2))
    a = np.clip(np.maximum.reduce([rays, core, halo]), 0, 1)
    out = np.zeros((s, s, 4), np.uint8)
    out[..., :3] = 255
    out[..., 3] = (a * 255).astype(np.uint8)
    return Image.fromarray(out)


type Region = tuple[int, int, int, int]


class Snow:
    """Falling flakes at three depths; periodic over the loop (pure in ``t``)."""

    def __init__(
        self,
        n: int = 120,
        seed: int = 1,
        region: Region | None = None,
        colour: Colour = (255, 255, 255),
        speed: int = 1,
        big: float = 1.0,
    ) -> None:
        rng = random.Random(seed)
        self.region: Region = region or (0, 0, W, H)
        x0, y0, x1, y1 = self.region
        self.p: list[tuple[float, float, int, float, float, Img]] = []
        for _ in range(n):
            depth = rng.random()
            r = max(1, int((1.5 + depth * 5) * big))
            x, y = rng.uniform(x0, x1), rng.uniform(y0, y1)
            cyc = speed * (1 + int(depth * 2))
            sway, ph = rng.uniform(4, 18), rng.random()
            spr = dot(r, colour, r * (0.9 - depth * 0.5), int(150 + depth * 100))
            self.p.append((x, y, cyc, sway, ph, spr))

    def draw(self, fr: Img, t: float) -> None:
        _x0, y0, _x1, y1 = self.region
        span = y1 - y0 + 40
        for px, py, cyc, sway, ph, spr in self.p:
            y = y0 - 20 + (py - y0 + span * cyc * t) % span
            x = px + sway * math.sin(2 * math.pi * (t + ph))
            _paste(fr, spr, int(x - spr.width / 2), int(y - spr.height / 2))


def _paste(fr: Img, sprite: Img, x: int, y: int) -> None:
    """``alpha_composite`` that tolerates a sprite hanging off any edge."""
    if x >= fr.width or y >= fr.height or x + sprite.width <= 0 or y + sprite.height <= 0:
        return
    sx, sy = max(0, -x), max(0, -y)
    if sx or sy:
        sprite = sprite.crop((sx, sy, sprite.width, sprite.height))
    fr.alpha_composite(sprite, (max(0, x), max(0, y)))


class Dust:
    """Slow rising (or falling) twinkling gold motes."""

    def __init__(
        self,
        n: int = 70,
        seed: int = 2,
        colours: Sequence[Colour] = ((255, 220, 140), (255, 245, 210)),
        up: bool = True,
        region: Region | None = None,
    ) -> None:
        rng = random.Random(seed)
        self.region: Region = region or (0, 0, W, H)
        x0, y0, x1, y1 = self.region
        self.up = up
        self.p: list[tuple[float, float, float, int, Img]] = []
        for _ in range(n):
            x, y, ph = rng.uniform(x0, x1), rng.uniform(y0, y1), rng.random()
            k = rng.choice([1, 2])
            spr = dot(rng.randint(1, 4), rng.choice(list(colours)), 1.2, 255)
            self.p.append((x, y, ph, k, spr))

    def draw(self, fr: Img, t: float) -> None:
        _x0, y0, _x1, y1 = self.region
        span = y1 - y0
        for px, py, ph, k, spr in self.p:
            d = span * t * (-1 if self.up else 1)
            y = y0 + (py - y0 + d) % span
            tw = 0.5 + 0.5 * math.sin(2 * math.pi * (k * t + ph))
            s = spr.copy()
            s.putalpha(_scale_alpha(s, tw))
            _paste(fr, s, int(px), int(y))


class Glints:
    """Star glints placed on the brightest pixels of ``base``, twinkling over the loop."""

    def __init__(
        self,
        base: Img,
        n: int = 25,
        seed: int = 3,
        region: Region | None = None,
        sizes: Sequence[int] = (10, 16, 22),
        power: float = 6,
    ) -> None:
        rng = random.Random(seed)
        lum = np.array(base.convert("L"), np.float64)
        if region:
            x0, y0, x1, y1 = region
            m = np.zeros_like(lum)
            m[y0:y1, x0:x1] = 1
            lum = lum * m
        wgt = (lum / 255) ** power + 1e-9
        flat_w = wgt.ravel() / wgt.sum()
        idx = np.random.default_rng(seed).choice(flat_w.size, n, replace=False, p=flat_w)
        self.g: list[tuple[int, int, Img, float]] = [
            (int(i % W), int(i // W), star(rng.choice(list(sizes))), rng.random()) for i in idx
        ]

    def draw(self, fr: Img, t: float) -> None:
        for x, y, s, ph in self.g:
            v = math.sin(2 * math.pi * (t + ph))
            if v < 0.3:
                continue
            a = ((v - 0.3) / 0.7) ** 2
            g = s.copy()
            g.putalpha(_scale_alpha(g, a))
            _paste(fr, g, x - s.width // 2, y - s.height // 2)


type Burst = tuple[float, float, float, float]


class Fireworks:
    """Staggered single-colour chrysanthemum bursts; periodic over the loop."""

    def __init__(
        self,
        bursts: Sequence[Burst],
        seed: int = 4,
        colours: Sequence[Colour] = ((255, 214, 120), (255, 240, 200)),
    ) -> None:
        rng = random.Random(seed)
        self.b: list[tuple[float, float, float, float, Colour, list[tuple[float, float]]]] = []
        for cx, cy, start, radius in bursts:
            col = rng.choice(list(colours))
            n = 110
            sparks = [
                (2 * math.pi * i / n + rng.uniform(-0.05, 0.05), rng.uniform(0.75, 1.0))
                for i in range(n)
            ]
            self.b.append((cx, cy, start, radius, col, sparks))

    def draw(self, fr: Img, t: float) -> None:
        layer = Image.new("RGBA", (W, H))
        d = ImageDraw.Draw(layer)
        for cx, cy, start, radius, col, sparks in self.b:
            age = (t - start) % 1.0
            life = 0.55
            if age > life:
                continue
            k = age / life
            r = radius * ease_out(min(1, k * 1.6))
            fall = 140 * k * k
            fade = (1 - k) ** 1.4
            for ang, sp in sparks:
                x = cx + math.cos(ang) * r * sp
                y = cy + math.sin(ang) * r * sp + fall
                tx = cx + math.cos(ang) * r * sp * 0.82
                ty = cy + math.sin(ang) * r * sp * 0.82 + fall * 0.8
                a = int(255 * fade)
                d.line((tx, ty, x, y), fill=(*col, int(a * 0.8)), width=3)
                d.ellipse((x - 3, y - 3, x + 3, y + 3), fill=(255, 250, 235, a))
            if k < 0.12:
                f = 1 - k / 0.12
                d.ellipse((cx - 40, cy - 40, cx + 40, cy + 40), fill=(255, 240, 200, int(90 * f)))
        g = layer.filter(ImageFilter.GaussianBlur(9))
        fr.alpha_composite(g)
        fr.alpha_composite(g)
        fr.alpha_composite(layer)
