"""Procedural effects drawn with Pillow: snow, ambient firework bursts, and the name firework.

Everything is deterministic for a given seed — no wall clock, no global RNG — so a re-render
of the same name is byte-for-byte reproducible and tests can pin behaviour.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from functools import lru_cache
from typing import Final

from PIL import Image, ImageChops, ImageDraw, ImageFilter

__all__ = [
    "AmbientBursts",
    "NameFirework",
    "Snow",
    "add_glow",
    "gold_fill",
    "smoothstep",
]

Color = tuple[int, int, int]

GOLDS: Final[tuple[Color, ...]] = (
    (255, 214, 120),
    (255, 196, 80),
    (255, 236, 170),
    (250, 180, 60),
    (255, 250, 220),
)
PALETTE: Final[tuple[Color, ...]] = (
    (255, 120, 120),
    (120, 200, 255),
    (180, 255, 160),
    (255, 200, 90),
    (230, 150, 255),
    (255, 255, 230),
)


def _value(pixel: float | tuple[int, ...]) -> float:
    """An ``L`` image's pixel; Pillow types it as possibly a tuple."""
    return float(pixel[0]) if isinstance(pixel, tuple) else float(pixel)


def smoothstep(x: float) -> float:
    x = 0.0 if x < 0 else 1.0 if x > 1 else x
    return x * x * (3 - 2 * x)


def _scale(color: Color, k: float) -> Color:
    k = 0.0 if k < 0 else k
    return (min(255, int(color[0] * k)), min(255, int(color[1] * k)), min(255, int(color[2] * k)))


def add_glow(
    frame: Image.Image, layer: Image.Image, *, radius: float = 5.0, strength: int = 1
) -> Image.Image:
    """Additively composite ``layer`` and ``strength`` soft blurred copies of it onto ``frame``."""
    w, h = layer.size
    small = layer.resize((w // 2, h // 2), Image.Resampling.BILINEAR)
    glow = small.filter(ImageFilter.GaussianBlur(radius)).resize((w, h), Image.Resampling.BILINEAR)
    out = frame
    for _ in range(strength):
        out = ImageChops.add(out, glow)
    return ImageChops.add(out, layer)


@lru_cache(maxsize=2)
def _soft_disc(diameter: int) -> Image.Image:
    disc = Image.new("L", (diameter, diameter), 0)
    pad = diameter // 4
    ImageDraw.Draw(disc).ellipse((pad, pad, diameter - pad, diameter - pad), fill=255)
    return disc.filter(ImageFilter.GaussianBlur(diameter / 6))


@lru_cache(maxsize=4)
def gold_fill(size: tuple[int, int], top: int, bottom: int) -> Image.Image:
    """A vertical gold gradient, brightest at ``top``, used under the text mask."""
    w, h = size
    column = Image.new("RGB", (1, h))
    span = max(1, bottom - top)
    for y in range(h):
        u = min(1.0, max(0.0, (y - top) / span))
        a, b = (255, 226, 140), (214, 128, 24)
        column.putpixel((0, y), tuple(int(a[i] + (b[i] - a[i]) * u) for i in range(3)))
    return column.resize((w, h))


# --------------------------------------------------------------------------- snow


@dataclass(slots=True)
class _Flake:
    x: float
    y: float
    r: float
    speed: float
    drift: float
    phase: float


class Snow:
    """Slow falling snow; the loop wraps vertically so any duration works."""

    def __init__(self, size: tuple[int, int], *, seed: int, count: int = 140) -> None:
        rng = random.Random(seed)
        self.w, self.h = size
        self.flakes = [
            _Flake(
                x=rng.uniform(0, self.w),
                y=rng.uniform(0, self.h),
                r=rng.choice((1.0, 1.5, 2.0, 2.0, 2.5, 3.5)),
                speed=rng.uniform(40, 110),
                drift=rng.uniform(8, 30),
                phase=rng.uniform(0, math.tau),
            )
            for _ in range(count)
        ]

    def draw(self, frame: Image.Image, t: float, *, opacity: float = 1.0) -> None:
        draw = ImageDraw.Draw(frame)
        for f in self.flakes:
            y = (f.y + f.speed * t * (f.r / 2.0)) % (self.h + 10) - 5
            x = (f.x + math.sin(f.phase + t * 0.9) * f.drift) % self.w
            v = int(200 * opacity * (0.55 + 0.45 * (f.r / 3.5)))
            draw.ellipse((x - f.r, y - f.r, x + f.r, y + f.r), fill=(v, v, min(255, v + 15)))


# --------------------------------------------------------------------------- ambient bursts


@dataclass(slots=True)
class _Burst:
    t0: float
    cx: float
    cy: float
    color: Color
    radius: float
    rays: tuple[tuple[float, float], ...]  # (angle, speed factor)


class AmbientBursts:
    """Small distant fireworks for life in the background. Purely decorative, name-free."""

    def __init__(
        self,
        *,
        seed: int,
        duration: float,
        area: tuple[int, int, int, int],
        every: float = 0.9,
        radius: tuple[float, float] = (40, 90),
    ) -> None:
        rng = random.Random(seed)
        x0, y0, x1, y1 = area
        self.bursts: list[_Burst] = []
        t = rng.uniform(0, every)
        while t < duration:
            rays = tuple(
                (rng.uniform(0, math.tau), rng.uniform(0.75, 1.0))
                for _ in range(rng.randint(26, 40))
            )
            self.bursts.append(
                _Burst(
                    t0=t,
                    cx=rng.uniform(x0, x1),
                    cy=rng.uniform(y0, y1),
                    color=rng.choice(PALETTE),
                    radius=rng.uniform(*radius),
                    rays=rays,
                )
            )
            t += rng.uniform(every * 0.5, every * 1.4)

    def draw(self, layer: Image.Image, t: float, *, intensity: float = 1.0) -> None:
        draw = ImageDraw.Draw(layer)
        for b in self.bursts:
            age = t - b.t0
            if age < 0 or age > 1.6:
                continue
            grow = 1 - math.exp(-age * 4.0)
            fade = (1 - age / 1.6) ** 1.6 * intensity
            sag = 18 * age * age
            for angle, k in b.rays:
                r = b.radius * k * grow
                x = b.cx + math.cos(angle) * r
                y = b.cy + math.sin(angle) * r + sag
                c = _scale(b.color, fade)
                draw.ellipse((x - 1.6, y - 1.6, x + 1.6, y + 1.6), fill=c)
                # a short tail toward the centre
                tx = b.cx + math.cos(angle) * r * 0.86
                ty = b.cy + math.sin(angle) * r * 0.86 + sag
                draw.line((tx, ty, x, y), fill=_scale(b.color, fade * 0.45), width=1)


# --------------------------------------------------------------------------- the name firework


@dataclass(slots=True)
class _Spark:
    tx: float
    ty: float
    angle: float
    speed: float
    color: Color
    phase: float
    size: float
    delay: float


@dataclass(slots=True)
class _Ember:
    t0: float
    x: float
    y: float
    vx: float
    life: float


class NameFirework:
    """A rocket rises, bursts, and its sparks converge into the name, which then shimmers.

    Timeline (seconds from the segment start): rocket ``0 → burst_at``; flash; sparks fly out
    and are pulled onto points sampled from ``mask`` over ~1 s; a gold fill fades in under the
    sparks so the name stays legible; embers drip from the letters' bottom edges.
    """

    def __init__(
        self,
        mask: Image.Image,
        *,
        seed: int,
        origin: tuple[float, float],
        burst_at: float = 0.6,
        max_sparks: int = 1400,
    ) -> None:
        self.mask = mask
        self.size = mask.size
        self.ox, self.oy = origin
        self.burst_at = burst_at
        rng = random.Random(seed)
        bbox = mask.getbbox() or (0, 0, 1, 1)
        self.bbox = bbox
        self.cx = (bbox[0] + bbox[2]) / 2
        self.cy = (bbox[1] + bbox[3]) / 2
        points = self._sample(mask, bbox, max_sparks)
        rng.shuffle(points)
        self.sparks = [
            _Spark(
                tx=x + rng.uniform(-1.2, 1.2),
                ty=y + rng.uniform(-1.2, 1.2),
                angle=rng.uniform(0, math.tau),
                speed=rng.uniform(260, 640),
                color=rng.choice(GOLDS),
                phase=rng.uniform(0, math.tau),
                size=rng.choice((1.4, 1.8, 1.8, 2.2, 2.6)),
                delay=rng.uniform(0.0, 0.25),
            )
            for x, y in points
        ]
        self.embers = self._embers(mask, bbox, rng)
        self.fill = gold_fill(self.size, bbox[1], bbox[3])

    @staticmethod
    def _sample(
        mask: Image.Image, bbox: tuple[int, int, int, int], cap: int
    ) -> list[tuple[float, float]]:
        x0, y0, x1, y1 = bbox
        pixels = mask.load()
        assert pixels is not None
        step = 4
        while True:
            pts = [
                (float(x), float(y))
                for y in range(y0, y1, step)
                for x in range(x0 + (step // 2 if (y // step) % 2 else 0), x1, step)
                if _value(pixels[x, y]) > 140
            ]
            if len(pts) <= cap or step > 12:
                return pts[:cap]
            step += 1

    @staticmethod
    def _embers(
        mask: Image.Image, bbox: tuple[int, int, int, int], rng: random.Random
    ) -> list[_Ember]:
        pixels = mask.load()
        assert pixels is not None
        x0, y0, x1, y1 = bbox
        edges: list[tuple[int, int]] = []
        for x in range(x0, x1, 3):
            for y in range(y1 - 1, y0, -1):
                if _value(pixels[x, y]) > 140:
                    edges.append((x, y))
                    break
        embers: list[_Ember] = []
        if not edges:
            return embers
        t = 1.4
        while t < 8.0:
            x, y = rng.choice(edges)
            embers.append(_Ember(t0=t, x=x, y=y, vx=rng.uniform(-8, 8), life=rng.uniform(0.9, 1.6)))
            t += rng.uniform(0.02, 0.07)
        return embers

    def frame(self, plate: Image.Image, t: float) -> Image.Image:
        frame = plate.copy()
        layer = Image.new("RGB", self.size, (0, 0, 0))
        draw = ImageDraw.Draw(layer)
        tau = t - self.burst_at

        if tau < 0:  # the rocket
            u = smoothstep(t / self.burst_at) if self.burst_at > 0 else 1.0
            x = self.ox + (self.cx - self.ox) * u
            y = self.oy + (self.cy - self.oy) * u
            for k in range(14):
                back = k * 0.018
                uu = smoothstep(max(0.0, (t - back)) / self.burst_at)
                px = self.ox + (self.cx - self.ox) * uu + math.sin(k * 1.7 + t * 30) * 1.5
                py = self.oy + (self.cy - self.oy) * uu
                c = _scale((255, 210, 140), 1 - k / 14)
                draw.ellipse((px - 2, py - 2, px + 2, py + 2), fill=c)
            draw.ellipse((x - 4, y - 4, x + 4, y + 4), fill=(255, 250, 230))
            return add_glow(frame, layer)

        # gold fill under the sparks, so the name reads even on a phone in sunlight
        alpha = smoothstep((tau - 0.9) / 0.9) * 0.92
        if alpha > 0:
            shimmer = 0.92 + 0.08 * math.sin(t * 5.0)
            m = self.mask.point(lambda v, a=alpha * shimmer: v * a)
            frame = Image.composite(self.fill, frame, m)

        # flash: a soft radial bloom, never a hard-edged disc
        if tau < 0.4:
            flash = (1 - tau / 0.4) ** 2
            d = int(160 + 900 * tau)
            bloom = _soft_disc(256).resize((d, d), Image.Resampling.BILINEAR)
            tint = Image.new("RGB", (d, d), _scale((255, 225, 170), 0.8 * flash))
            patch = ImageChops.multiply(tint, bloom.convert("RGB"))
            layer.paste(patch, (int(self.cx - d / 2), int(self.cy - d / 2)), bloom)

        for s in self.sparks:
            local = tau - s.delay * 0.4
            if local < 0:
                local = 0.0
            x, y, w = self._spark_at(s, local)
            if w >= 1.0:
                bright = 0.4 + 0.45 * (0.5 + 0.5 * math.sin(s.phase + t * 9.0))
            else:
                bright = 1.0 - 0.35 * w
                if w < 0.6:  # a streak while it flies
                    px, py, _ = self._spark_at(s, max(0.0, local - 0.06))
                    draw.line((px, py, x, y), fill=_scale(s.color, 0.55 * (1 - w)), width=2)
            r = s.size * (1.2 - 0.3 * w)
            draw.ellipse((x - r, y - r, x + r, y + r), fill=_scale(s.color, bright))

        for e in self.embers:
            age = t - e.t0
            if age < 0 or age > e.life:
                continue
            fade = 1 - age / e.life
            x = e.x + e.vx * age
            y = e.y + 4 + 60 * age * age
            draw.ellipse((x - 1.3, y - 1.3, x + 1.3, y + 1.3), fill=_scale((255, 190, 90), fade))

        return add_glow(frame, layer, radius=4)

    def _spark_at(self, s: _Spark, local: float) -> tuple[float, float, float]:
        spread = (1 - math.exp(-local * 2.4)) / 2.4
        fx_ = self.cx + math.cos(s.angle) * s.speed * spread
        fy_ = self.cy + math.sin(s.angle) * s.speed * spread * 0.85 + 40 * local * local
        w = smoothstep((local - 0.5 - s.delay) / 0.9)
        return fx_ + (s.tx - fx_) * w, fy_ + (s.ty - fy_) * w, w
