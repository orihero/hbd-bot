"""The 26 New Year card recipes, one per style (NEW_YEAR_CARDS_SPEC §2.3, §2.4).

Ported from the prototype (scratchpad ``ny/ny.py``) and parameterised: every word drawn comes
from :mod:`bayram.cards.copy` in the card locale, the recipient's name goes where §2.3 says,
and the optional sender is drawn with the ``signature`` slot at the recipe's own anchor in its
secondary face. **No sender, nothing drawn, nothing moves.**

A recipe builds its static layers once and returns a :class:`Recipe` whose ``frame(i)`` is
**pure in i**: the encoder streams frames in order, ``layout`` draws only the poster, and both
must see the same pixels (§2.4 rule 5).

Every user-supplied string, and every slot that holds one, goes through :func:`engine.fit`
with a maximum width that keeps it inside the 6% safe area (§2.4 rule 3, pinned by
``tests/test_cards/test_layout.py``). Positions differ from the prototype only where that test
needed them to (s14, s17, s21, s24, s28) or where the sender needed room.

Prototype bugs fixed (§2.4 rule 6): s20 now draws its name (in the ``wish`` line); s11's
unused snow is gone; s10/s23 no longer strip emoji; s14 tracks its capitals instead of
hand-spacing them; s29 no longer rewrites quotes; s01 and s13 read backgrounds through
:func:`engine.background` like the rest.

**Heavy module**: Pillow and numpy, through :mod:`bayram.cards.engine`.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Final

import numpy as np
from PIL import Image, ImageDraw, ImageOps

from bayram.cards import copy as card_copy
from bayram.cards.catalogue import CardLocale, StyleId
from bayram.cards.engine import (
    Colour,
    Dust,
    Fireworks,
    Glints,
    H,
    Img,
    Snow,
    W,
    background,
    background_source,
    chrome,
    ease,
    ease_out,
    fit,
    flat,
    font,
    frame_np_rng,
    frame_rng,
    glow,
    gold,
    kenburns,
    paint,
    put,
    reveal,
    scrim,
    shadow,
    star,
    sweep,
    text_mask,
)

__all__ = [
    "RECIPES",
    "Recipe",
    "RecipeContext",
    "TextBox",
]

#: Widest a centred line may be: the canvas minus the 6% safe margin on both sides, minus a
#: little for shadow and glow padding.
_FULL: Final[int] = 900


@dataclass(frozen=True, slots=True)
class TextBox:
    """Where one piece of text landed on the poster frame (``layout``, §7.1 geometry test)."""

    label: str
    x0: int
    y0: int
    x1: int
    y1: int


@dataclass(frozen=True, slots=True)
class Recipe:
    """A built recipe: how many frames, which is the poster, and how to draw frame ``i``."""

    #: Animated frames.
    frame_count: int
    #: Repeats of the last frame after the animation (s01's ``+ [last] * 36``).
    hold_frames: int
    #: The frame written as the still JPG; always ``< frame_count``.
    poster_index: int
    #: ``i -> RGB frame at CANVAS``; pure in ``i``.
    frame: Callable[[int], Img]

    def __post_init__(self) -> None:
        if not 0 <= self.poster_index < self.frame_count or self.hold_frames < 0:
            raise ValueError("recipe frame counts")


@dataclass(slots=True)
class RecipeContext:
    """What a recipe draws: style, card locale and the two (validated) names."""

    style_id: StyleId
    locale: CardLocale
    recipient: str
    sender: str | None
    #: When a list, :meth:`put_text` appends the box of every text layer it places.
    recorder: list[TextBox] | None = field(default=None)

    # -------------------------------------------------------------- copy

    def shared(self, slot: str) -> str:
        """A shared slot (§2.3) with the recipient filled in."""
        return card_copy.fill(card_copy.shared(self.locale, slot), name=self.recipient)

    def extra(self, key: str) -> str:
        """A per-style extra (§2.3) with the recipient filled in."""
        return card_copy.fill(card_copy.extra(self.style_id, self.locale, key), name=self.recipient)

    def items(self, key: str) -> tuple[str, ...]:
        """A ``|``-separated extra as items."""
        return card_copy.extra_items(self.style_id, self.locale, key)

    def signature(
        self,
        face: str,
        size: int,
        colour: Colour,
        *,
        wght: float = 500,
        max_w: int = 760,
    ) -> Img | None:
        """The sender's ``— {sender}`` layer, or ``None`` when there is no sender."""
        if self.sender is None:
            return None
        text = card_copy.fill(card_copy.shared(self.locale, "signature"), sender=self.sender)
        return paint(fit(text, face, max_w, size, wght=wght), colour)

    # -------------------------------------------------------------- placement

    def put_text(
        self,
        frame: Img,
        layer: Img,
        cx: float,
        cy: float,
        label: str = "copy",
        *,
        alpha: float = 1.0,
        scale: float = 1.0,
        dy: int = 0,
    ) -> None:
        """:func:`engine.put` for a text layer, recording its box when asked to."""
        x0, y0, placed = put(frame, layer, cx, cy, alpha=alpha, scale=scale, dy=dy)
        self._record(label, x0, y0, placed)

    def put_text_at(self, frame: Img, layer: Img, x0: int, y0: int, label: str = "copy") -> None:
        """Composite a text layer by its top-left corner (s29's two columns)."""
        frame.alpha_composite(layer, (x0, y0))
        self._record(label, x0, y0, layer)

    def _record(self, label: str, x0: int, y0: int, layer: Img) -> None:
        if self.recorder is None:
            return
        # Threshold the alpha so a faint shadow or glow fringe does not count as text.
        solid = layer.getchannel("A").point([255 if p >= 128 else 0 for p in range(256)])
        box = solid.getbbox()
        if box is None:
            return
        self.recorder.append(TextBox(label, x0 + box[0], y0 + box[1], x0 + box[2], y0 + box[3]))


type Builder = Callable[[RecipeContext], Recipe]

_REGISTRY: dict[str, Builder] = {}


def _recipe(style_id: str) -> Callable[[Builder], Builder]:
    def register(fn: Builder) -> Builder:
        _REGISTRY[style_id] = fn
        return fn

    return register


def _rgb(frame: Img) -> Img:
    return frame.convert("RGB")


def _t(i: int, n: int) -> float:
    return i / n


# ------------------------------------------------------------------ s01 photo card


@_recipe("s01")
def s01_photo_card(ctx: RecipeContext) -> Recipe:
    paper = background("01_photo_paper")
    pic = ImageOps.fit(background_source("01_photo_pic"), (760, 820), Image.Resampling.LANCZOS)
    m = Image.new("L", pic.size)
    d = ImageDraw.Draw(m)
    d.rectangle((0, 380, 760, 820), fill=255)
    d.ellipse((0, 0, 760, 760), fill=255)
    photo = pic.convert("RGBA")
    photo.putalpha(m)
    framed = shadow(photo, blur=18, offset=(0, 12), alpha=0.35)
    title = paint(
        fit(ctx.shared("greeting"), "cormorant-garamond", 700, 86, wght=600), (58, 46, 36)
    )
    sub = paint(
        fit(f"2027 · {ctx.recipient}", "montserrat", 700, 30, wght=500, tracking=3), (140, 110, 80)
    )
    sig = ctx.signature("cormorant-garamond", 40, (110, 84, 60), max_w=700)
    n = 96

    def frame(i: int) -> Img:
        t = _t(i, n)
        fr = paper.copy()
        k = ease_out(min(1, t / 0.35))
        put(fr, framed, 520, 560, alpha=k, dy=int((1 - k) * 60))
        kt = ease(min(1, max(0, (t - 0.3) / 0.3)))
        ctx.put_text(fr, title, 470, 1090, alpha=kt, dy=int((1 - kt) * 20))
        ctx.put_text(fr, sub, 470, 1160, "recipient", alpha=kt)
        if sig is not None:
            ctx.put_text(fr, sig, 470, 1218, "sender", alpha=kt)
        return _rgb(fr)

    return Recipe(n, 36, n - 1, frame)


# ------------------------------------------------------------------ s02 cinematic winter


@_recipe("s02")
def s02_cinematic_winter(ctx: RecipeContext) -> Recipe:
    base = background("02_winter_street")
    snow = Snow(170, seed=2, speed=1)
    title = paint(
        fit(ctx.shared("greeting_lines"), "playfair", 820, 104, wght=500, spacing=1.05),
        (255, 250, 240),
    )
    title = shadow(title, blur=14, offset=(0, 4), alpha=0.5)
    name = shadow(
        paint(fit(ctx.recipient, "montserrat", 860, 46, wght=500, tracking=4), (255, 245, 230)),
        8,
        (0, 3),
        0.6,
    )
    sig = ctx.signature("playfair", 40, (255, 240, 220))
    sig = shadow(sig, 8, (0, 3), 0.6) if sig is not None else None
    n = 72

    def frame(i: int) -> Img:
        t = _t(i, n)
        fr = kenburns(base, t, 0.04, 0.6, 0.5)
        snow.draw(fr, t)
        ctx.put_text(fr, title, W / 2, 250)
        ctx.put_text(fr, name, W / 2, 420, "recipient")
        if sig is not None:
            ctx.put_text(fr, sig, W / 2, 490, "sender")
        return _rgb(fr)

    return Recipe(n, 0, 0, frame)


# ------------------------------------------------------------------ s03 retro Tashkent


@_recipe("s03")
def s03_retro_tashkent(ctx: RecipeContext) -> Recipe:
    base = background("03_retro_tashkent")
    snow = Snow(110, seed=3, colour=(250, 245, 230), big=0.9)
    m = fit(ctx.shared("greeting_lines").upper(), "oswald", 880, 112, wght=600, spacing=1.0)
    title = shadow(
        paint(m, (196, 44, 36)), blur=0, offset=(5, 5), alpha=1.0, colour=(244, 232, 205)
    )
    year = paint(
        text_mask(ctx.extra("years"), "eb-garamond", 40, wght=600, tracking=8), (60, 70, 50)
    )
    name = paint(fit(ctx.recipient, "eb-garamond", 860, 62, wght=600), (150, 36, 30))
    sig = ctx.signature("eb-garamond", 40, (60, 70, 50), wght=500)
    n = 72
    grain: dict[int, np.ndarray] = {}

    def noise(i: int) -> np.ndarray:
        # A new grain every third frame, as in the prototype, but seeded by the frame block
        # so frame i never depends on the frames drawn before it.
        block = i // 3
        if block not in grain:
            grain.clear()
            rng = frame_np_rng(ctx.style_id, block, "grain")
            grain[block] = rng.normal(0, 9, (H, W)).astype(np.int16)
        return grain[block]

    def frame(i: int) -> Img:
        t = _t(i, n)
        fr = base.copy()
        snow.draw(fr, t)
        # Lower than the prototype's 200: Cyrillic Й's breve rose out of the safe area.
        ctx.put_text(fr, title, W / 2, 212)
        ctx.put_text(fr, year, W / 2, 362)
        ctx.put_text(fr, name, W / 2, 432, "recipient")
        if sig is not None:
            ctx.put_text(fr, sig, W / 2, 497, "sender")
        g = np.array(fr, np.int16)
        g[..., :3] = np.clip(g[..., :3] + noise(i)[..., None] // 2, 0, 255)
        return Image.fromarray(g.astype(np.uint8)).convert("RGB")

    return Recipe(n, 0, 0, frame)


# ------------------------------------------------------------------ s04 gold fireworks


@_recipe("s04")
def s04_gold_fireworks(ctx: RecipeContext) -> Recipe:
    base = background("04_fireworks_skyline")
    fw = Fireworks(
        [
            (300, 330, 0.0, 230),
            (790, 260, 0.33, 260),
            (560, 520, 0.66, 200),
            (860, 560, 0.15, 150),
            (210, 600, 0.5, 160),
        ]
    )
    title = gold(fit(ctx.shared("greeting_lines"), "playfair", 860, 108, wght=600, spacing=1.05))
    title = shadow(title, 16, (0, 6), 0.7)
    name = paint(fit(ctx.recipient, "playfair", 860, 56, wght=400), (255, 236, 190))
    sig = ctx.signature("playfair", 40, (240, 215, 165), wght=400)
    n = 96

    def frame(i: int) -> Img:
        t = _t(i, n)
        fr = base.copy()
        fw.draw(fr, t)
        ctx.put_text(fr, title, W / 2, 820)
        ctx.put_text(fr, name, W / 2, 965, "recipient")
        if sig is not None:
            ctx.put_text(fr, sig, W / 2, 1035, "sender")
        return _rgb(fr)

    return Recipe(n, 0, 30, frame)


# ------------------------------------------------------------------ s05 black and gold


@_recipe("s05")
def s05_black_gold(ctx: RecipeContext) -> Recipe:
    base = background("05_black_gold")
    year = gold(fit("2027", "playfair", 700, 330, wght=500))
    head = gold(fit(ctx.shared("greeting").upper(), "montserrat", _FULL, 30, wght=500, tracking=12))
    name = paint(fit(ctx.recipient, "cormorant-garamond", 860, 64, wght=500), (230, 205, 150))
    sig = ctx.signature("cormorant-garamond", 40, (200, 175, 120))
    dust = Dust(55, seed=5, up=True, region=(0, 0, W, 700))
    n = 96

    def frame(i: int) -> Img:
        t = _t(i, n)
        fr = base.copy()
        dust.draw(fr, t)
        ctx.put_text(fr, sweep(year, (t * 1.6) % 1.6 if t < 0.62 else 2), W / 2, 300)
        ctx.put_text(fr, head, W / 2, 500)
        ctx.put_text(fr, name, W / 2, 575, "recipient")
        if sig is not None:
            # Below the pomegranate, on the dark floor: at 645 it sat on the fruit.
            ctx.put_text(fr, sig, W / 2, 1200, "sender")
        return _rgb(fr)

    return Recipe(n, 0, 70, frame)


# ------------------------------------------------------------------ s06 year rollover


@_recipe("s06")
def s06_rollover(ctx: RecipeContext) -> Recipe:
    base = background("06_navy_texture")
    face, size = "oswald", 380
    fixed = text_mask("202", face, size, wght=300)
    d6, d7 = text_mask("6", face, size, wght=300), text_mask("7", face, size, wght=300)
    cell_w = max(d6.width, d7.width) + 10
    cell_h = int(size * 1.05)
    cap = paint(
        fit(ctx.shared("greeting").upper(), "montserrat", _FULL, 28, wght=500, tracking=10),
        (200, 210, 235),
    )
    name = paint(fit(ctx.recipient, "playfair", 860, 64, wght=400), (255, 255, 255))
    sig = ctx.signature("playfair", 40, (200, 210, 235), wght=400)
    n = 96

    def digit(t: float) -> Img:
        cell = Image.new("L", (cell_w, cell_h))
        k = ease(min(1, max(0, (t - 0.25) / 0.25)))
        off = int(k * cell_h)
        cell.paste(d6, ((cell_w - d6.width) // 2, (cell_h - d6.height) // 2 - off))
        cell.paste(d7, ((cell_w - d7.width) // 2, (cell_h - d7.height) // 2 + cell_h - off))
        return cell

    def frame(i: int) -> Img:
        t = _t(i, n)
        fr = base.copy()
        row = Image.new("L", (fixed.width + 24 + cell_w, cell_h))
        row.paste(fixed, (0, (cell_h - fixed.height) // 2))
        row.paste(digit(t), (fixed.width + 24, 0))
        k2 = ease(min(1, max(0, (t - 0.5) / 0.2)))
        col = paint(row, (255, 255, 255))
        if t >= 0.5:
            col = Image.blend(col, gold(row), k2)
        halo = (255, 210, 120) if t > 0.5 else (140, 170, 255)
        ctx.put_text(fr, glow(col, halo, 26, 0.5 + 0.4 * k2), W / 2, 560)
        ctx.put_text(fr, cap, W / 2, 820, alpha=k2)
        ctx.put_text(fr, name, W / 2, 900, "recipient", alpha=k2)
        if sig is not None:
            ctx.put_text(fr, sig, W / 2, 975, "sender", alpha=k2)
        return _rgb(fr)

    return Recipe(n, 0, 80, frame)


# ------------------------------------------------------------------ s07 golden write-on


@_recipe("s07")
def s07_gold_writeon(ctx: RecipeContext) -> Recipe:
    base = background("07_gold_bokeh")
    script = gold(fit(ctx.shared("greeting_lines"), "pacifico", 860, 140, spacing=1.15))
    script = glow(script, (255, 200, 110), 14, 0.6)
    name = paint(
        fit(ctx.recipient.upper(), "montserrat", _FULL, 34, wght=500, tracking=10), (255, 230, 180)
    )
    sig = ctx.signature("pacifico", 40, (255, 225, 170), wght=400)
    dust = Dust(80, seed=7, up=True)
    n = 96

    def frame(i: int) -> Img:
        t = _t(i, n)
        fr = base.copy()
        dust.draw(fr, t)
        k = min(1, t / 0.55)
        ctx.put_text(fr, reveal(script, ease(k), soft=60), W / 2, 600)
        ka = ease((t - 0.55) / 0.15)
        ctx.put_text(fr, name, W / 2, 860, "recipient", alpha=ka)
        if sig is not None:
            ctx.put_text(fr, sig, W / 2, 945, "sender", alpha=ka)
        return _rgb(fr)

    return Recipe(n, 30, n - 1, frame)


# ------------------------------------------------------------------ s08 disco


@_recipe("s08")
def s08_disco(ctx: RecipeContext) -> Recipe:
    base = background("08_disco_ball")
    gl = Glints(base, 45, seed=8, region=(450, 0, W, 700), sizes=(8, 12, 18, 26), power=4)
    m = fit(ctx.extra("hero"), "playfair", 560, 220, wght=800, spacing=0.95)
    w, h = m.size
    yy, xx = np.mgrid[0:h, 0:w]

    def holo(t: float) -> Img:
        ph = (xx + yy) / 220.0 + t * 2 * math.pi
        rgb = np.stack(
            [170 + 85 * np.sin(ph), 170 + 85 * np.sin(ph + 2.1), 200 + 55 * np.sin(ph + 4.2)], -1
        )
        im = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8)).convert("RGBA")
        im.putalpha(m)
        return im

    # Centred on x=380, so at most 2 * (380 - 65) wide to stay in the safe area. A long name
    # would shrink the line below legibility, so it breaks after the name instead.
    line_text = ctx.extra("line")
    if text_mask(line_text, "montserrat", 40, wght=600).width > 600 * 1.35:
        line_text = line_text.replace(", ", ",\n", 1)
    line = paint(fit(line_text, "montserrat", 600, 40, wght=600, spacing=1.2), (240, 220, 255))
    sig = ctx.signature("playfair", 38, (220, 200, 245), wght=400, max_w=600)
    n = 72

    def frame(i: int) -> Img:
        t = _t(i, n)
        fr = base.copy()
        gl.draw(fr, t)
        ctx.put_text(fr, shadow(holo(t), 20, (0, 8), 0.6), 360, 880)
        ctx.put_text(fr, line, 380, 1130, "recipient")
        if sig is not None:
            ctx.put_text(fr, sig, 380, 1215, "sender")
        return _rgb(fr)

    return Recipe(n, 0, 0, frame)


# ------------------------------------------------------------------ s09 evergreen


@_recipe("s09")
def s09_evergreen(ctx: RecipeContext) -> Recipe:
    base = background("09_evergreen")
    gl = Glints(base, 14, seed=9, sizes=(8, 12), power=8)
    title = paint(
        fit(ctx.shared("greeting_lines"), "cormorant-garamond", 860, 112, wght=600, spacing=1.0),
        (240, 222, 180),
    )
    title = shadow(title, 18, (0, 6), 0.7)
    name = paint(fit(ctx.recipient, "cormorant-garamond", 860, 60, wght=500), (210, 190, 150))
    sig = ctx.signature("cormorant-garamond", 40, (210, 190, 150))
    warm = Image.new("RGBA", (W, H), (255, 160, 60, 0))
    n = 72

    def frame(i: int) -> Img:
        t = _t(i, n)
        fr = kenburns(base, t, 0.03, 0.5, 0.8)
        flick = 0.06 + 0.04 * math.sin(2 * math.pi * t * 3) + 0.02 * math.sin(2 * math.pi * t * 7)
        w2 = warm.copy()
        w2.putalpha(int(255 * flick))
        fr.alpha_composite(w2)
        gl.draw(fr, t)
        ctx.put_text(fr, title, W / 2, 270)
        ctx.put_text(fr, name, W / 2, 440, "recipient")
        if sig is not None:
            ctx.put_text(fr, sig, W / 2, 505, "sender")
        return _rgb(fr)

    return Recipe(n, 0, 0, frame)


# ------------------------------------------------------------------ s10 humour


@_recipe("s10")
def s10_humour(ctx: RecipeContext) -> Recipe:
    base = background("10_humour_snow")
    snow = Snow(150, seed=10)
    l1 = paint(fit(ctx.extra("l1"), "playfair", 860, 62, wght=600, spacing=1.15), (255, 255, 255))
    l2 = paint(fit(ctx.extra("l2"), "caveat", 700, 84, wght=600), (255, 214, 120))
    sig_line = paint(
        fit(ctx.shared("greeting_to"), "montserrat", 880, 32, wght=500), (220, 230, 245)
    )
    sender = ctx.signature("caveat", 46, (255, 214, 120), wght=600)
    n = 96

    def frame(i: int) -> Img:
        t = _t(i, n)
        fr = base.copy()
        snow.draw(fr, t)
        ctx.put_text(fr, scrim(l1, (10, 20, 40), 0.55, 36), W / 2, 230)
        k = ease((t - 0.35) / 0.15)
        ctx.put_text(fr, shadow(l2, 10, (0, 3), 0.8), W / 2, 400, alpha=k, scale=0.9 + 0.1 * k)
        ka = ease((t - 0.5) / 0.15)
        ctx.put_text(fr, scrim(sig_line, (10, 20, 40), 0.5, 18), W / 2, 500, "recipient", alpha=ka)
        if sender is not None:
            ctx.put_text(fr, shadow(sender, 8, (0, 3), 0.8), W / 2, 575, "sender", alpha=ka)
        return _rgb(fr)

    return Recipe(n, 0, 80, frame)


# ------------------------------------------------------------------ s11 cheeky illustration


@_recipe("s11")
def s11_cheeky_illustration(ctx: RecipeContext) -> Recipe:
    base = background("11_cheeky_illustration")
    l1 = paint(fit(ctx.extra("l1"), "montserrat", 700, 44, wght=800), (190, 70, 50))
    l2 = paint(fit(ctx.extra("l2"), "playfair", 860, 118, wght=800, spacing=1.0), (36, 44, 52))
    sig_line = paint(fit(ctx.shared("greeting_to"), "montserrat", 880, 32, wght=600), (60, 70, 70))
    sender = ctx.signature("playfair", 40, (60, 70, 70), wght=500)
    # The prototype built a Snow here and never drew it; it is removed (§2.4 rule 6).
    n = 48

    def frame(i: int) -> Img:
        t = _t(i, n)
        fr = base.copy()
        ctx.put_text(fr, l1, W / 2, 140)
        ctx.put_text(fr, l2, W / 2, 290, dy=int(4 * math.sin(2 * math.pi * t)))
        ctx.put_text(fr, sig_line, W / 2, 430, "recipient")
        if sender is not None:
            ctx.put_text(fr, sender, W / 2, 490, "sender")
        return _rgb(fr)

    return Recipe(n, 0, 0, frame)


# ------------------------------------------------------------------ s13 year vs year


@_recipe("s13")
def s13_year_vs_year(ctx: RecipeContext) -> Recipe:
    a = background("13_split_winter")
    b = background("13_split_spring")
    y6 = paint(text_mask("2026", "oswald", 170, wght=500), (70, 80, 95))
    y7 = paint(text_mask("2027", "oswald", 170, wght=500), (34, 58, 96))
    l6 = paint(fit(ctx.extra("old"), "caveat", 800, 64, wght=600), (70, 80, 95))
    l7 = paint(fit(ctx.extra("new"), "caveat", 800, 64, wght=600), (200, 60, 90))
    cap = paint(fit(ctx.shared("greeting_to"), "montserrat", _FULL, 38, wght=700), (34, 58, 96))
    sig = ctx.signature("caveat", 46, (200, 60, 90), wght=600)
    n = 96

    def frame(i: int) -> Img:
        t = _t(i, n)
        k = ease(min(1, max(0, (t - 0.2) / 0.4)))
        edge = int(W * k)
        fr = a.copy()
        if edge > 0:
            fr.paste(b.crop((0, 0, edge, H)), (0, 0))
        if k < 1:
            ctx.put_text(fr, y6, W / 2, 300, alpha=1 - k)
            ctx.put_text(fr, l6, W / 2, 430, alpha=1 - k)
        if k > 0:
            ctx.put_text(fr, y7, W / 2, 300, alpha=k)
            ctx.put_text(fr, l7, W / 2, 430, alpha=k)
            ka = ease((t - 0.6) / 0.15)
            ctx.put_text(fr, cap, W / 2, 1170, "recipient", alpha=ka)
            if sig is not None:
                ctx.put_text(fr, sig, W / 2, 1228, "sender", alpha=ka)
        if 0 < k < 1:
            ImageDraw.Draw(fr).line((edge, 0, edge, H), fill=(255, 255, 255, 200), width=3)
        return _rgb(fr)

    return Recipe(n, 0, 85, frame)


# ------------------------------------------------------------------ s14 chrome 2027


@_recipe("s14")
def s14_chrome_2027(ctx: RecipeContext) -> Recipe:
    base = background("14_frost_ornaments")
    year = chrome(fit("2027", "oswald", 820, 360, wght=600), (215, 230, 255))
    year = shadow(year, 24, (0, 18), 0.35, (20, 40, 80))
    cap = paint(fit(ctx.shared("greeting"), "playfair", _FULL, 70, wght=600), (40, 60, 100))
    # Tracked capitals, not the prototype's hand-spaced "O ʻ L M A S O Y" (§2.3).
    name = paint(
        fit(ctx.recipient.upper(), "montserrat", _FULL, 32, wght=600, tracking=10), (60, 90, 140)
    )
    sig = ctx.signature("playfair", 36, (40, 60, 100))
    n = 96

    def frame(i: int) -> Img:
        t = _t(i, n)
        fr = base.copy()
        y = sweep(year, (t * 1.5) % 1.5, width=0.10, strength=0.7)
        ctx.put_text(fr, y, W / 2, 930, dy=int(6 * math.sin(2 * math.pi * t)))
        ctx.put_text(fr, cap, W / 2, 1120)
        ctx.put_text(fr, name, W / 2, 1185, "recipient")
        if sig is not None:
            ctx.put_text(fr, sig, W / 2, 1238, "sender")
        return _rgb(fr)

    return Recipe(n, 0, 30, frame)


# ------------------------------------------------------------------ s15 editorial goat


@_recipe("s15")
def s15_editorial_goat(ctx: RecipeContext) -> Recipe:
    base = background("15_goat_linocut")
    year = paint(fit("2027", "playfair", 820, 300, wght=800), (28, 26, 24))
    l1 = paint(
        fit(ctx.extra("kicker"), "montserrat", _FULL, 34, wght=700, tracking=8), (170, 40, 34)
    )
    l2 = paint(fit(ctx.shared("greeting_to"), "playfair", _FULL, 54, wght=400), (28, 26, 24))
    sig = ctx.signature("playfair", 36, (90, 80, 70), wght=400)
    n = 72

    def frame(i: int) -> Img:
        t = _t(i, n)
        fr = base.copy()
        k = ease(min(1, t / 0.4))
        ctx.put_text(fr, reveal(year, k, soft=80, vertical=True), W / 2, 215)
        ctx.put_text(fr, l1, W / 2, 375, alpha=ease((t - 0.35) / 0.15))
        ka = ease((t - 0.45) / 0.15)
        ctx.put_text(fr, l2, W / 2, 440, "recipient", alpha=ka)
        if sig is not None:
            # Under the goat's hooves: under the greeting it sat on the horns.
            ctx.put_text(fr, sig, W / 2, 1238, "sender", alpha=ka)
        return _rgb(fr)

    return Recipe(n, 36, n - 1, frame)


# ------------------------------------------------------------------ s16 kinetic type


@_recipe("s16")
def s16_kinetic_type(ctx: RecipeContext) -> Recipe:
    base = flat((214, 40, 52), grain=5, seed=16)
    snow = Snow(90, seed=16, big=0.9)
    masks = [fit(word, "oswald", _FULL, 250, wght=700) for word in ctx.items("words")]
    name = paint(fit(ctx.recipient, "playfair", 860, 64, wght=400), (255, 235, 230))
    sig = ctx.signature("playfair", 42, (255, 215, 210), wght=400)
    n = 96

    def frame(i: int) -> Img:
        t = _t(i, n)
        fr = base.copy()
        snow.draw(fr, t)
        y = 330
        for j, m in enumerate(masks):
            k = ease_out(min(1, max(0, (t - j * 0.12) / 0.18)))
            ctx.put_text(fr, paint(m, (255, 255, 255)), W / 2, y, alpha=k, dy=int((1 - k) * 80))
            y += m.height + 40
        ka = ease((t - 0.45) / 0.15)
        ctx.put_text(fr, name, W / 2, y + 40, "recipient", alpha=ka)
        if sig is not None:
            ctx.put_text(fr, sig, W / 2, y + 115, "sender", alpha=ka)
        return _rgb(fr)

    return Recipe(n, 0, 80, frame)


# ------------------------------------------------------------------ s17 fire goat


@_recipe("s17")
def s17_fire_goat(ctx: RecipeContext) -> Recipe:
    base = background("17_fire_goat")
    title = gold(fit(ctx.shared("greeting"), "cormorant-garamond", _FULL, 96, wght=600))
    title = shadow(title, 10, (0, 4), 0.5)
    sub = gold(fit(ctx.extra("kicker"), "montserrat", _FULL, 30, wght=600, tracking=3))
    name = paint(fit(ctx.recipient, "cormorant-garamond", 860, 64, wght=500), (255, 225, 190))
    sig = ctx.signature("cormorant-garamond", 40, (255, 215, 170))
    gl = Glints(base, 30, seed=17, region=(0, 500, W, H), sizes=(8, 12, 18), power=5)
    n = 96

    def frame(i: int) -> Img:
        t = _t(i, n)
        fr = base.copy()
        gl.draw(fr, t)
        ctx.put_text(fr, sweep(title, (t * 1.4) % 1.4), W / 2, 150)
        ctx.put_text(fr, sub, W / 2, 240)
        ctx.put_text(fr, name, W / 2, 312, "recipient")
        if sig is not None:
            ctx.put_text(fr, sig, W / 2, 380, "sender")
        return _rgb(fr)

    return Recipe(n, 0, 30, frame)


# ------------------------------------------------------------------ s18 cozy window


@_recipe("s18")
def s18_cozy_window(ctx: RecipeContext) -> Recipe:
    base = background("18_cozy_window")
    snow = Snow(120, seed=18, region=(0, 0, W, 900), big=0.8)
    title = paint(fit(ctx.extra("l1"), "lora", 880, 66, wght=500, spacing=1.15), (255, 244, 225))
    title = shadow(title, 14, (0, 4), 0.7)
    sub = paint(fit(ctx.shared("greeting_to"), "caveat", _FULL, 58, wght=600), (255, 210, 140))
    sub = shadow(sub, 10, (0, 3), 0.6)
    sig = ctx.signature("caveat", 46, (255, 225, 180), wght=600)
    sig = shadow(sig, 8, (0, 3), 0.6) if sig is not None else None
    warm = Image.new("RGBA", (W, H), (255, 150, 60, 0))
    n = 96

    def frame(i: int) -> Img:
        t = _t(i, n)
        fr = kenburns(base, t, 0.035, 0.5, 0.7)
        snow.draw(fr, t)
        w2 = warm.copy()
        w2.putalpha(int(255 * (0.05 + 0.03 * math.sin(2 * math.pi * 4 * t))))
        fr.alpha_composite(w2)
        ctx.put_text(fr, title, W / 2, 200)
        ctx.put_text(fr, sub, W / 2, 340, "recipient")
        if sig is not None:
            ctx.put_text(fr, sig, W / 2, 410, "sender")
        return _rgb(fr)

    return Recipe(n, 0, 0, frame)


# ------------------------------------------------------------------ s19 frosty


@_recipe("s19")
def s19_frosty(ctx: RecipeContext) -> Recipe:
    base = background("19_frosty_blue")
    gl = Glints(base, 40, seed=19, sizes=(8, 12, 18), power=6)
    snow = Snow(100, seed=19, colour=(255, 255, 255), big=0.8)
    title = paint(
        fit(ctx.shared("greeting_lines"), "raleway", 820, 104, wght=300, spacing=1.05),
        (36, 74, 120),
    )
    name = paint(
        fit(ctx.recipient.upper(), "raleway", 860, 40, wght=600, tracking=10), (70, 120, 170)
    )
    sig = ctx.signature("raleway", 34, (36, 74, 120))
    line = Image.new("RGBA", (220, 2), (70, 120, 170, 255))
    n = 72

    def frame(i: int) -> Img:
        t = _t(i, n)
        fr = base.copy()
        snow.draw(fr, t)
        gl.draw(fr, t)
        ctx.put_text(fr, title, W / 2, 620)
        put(fr, line, W / 2, 750)
        ctx.put_text(fr, name, W / 2, 800, "recipient")
        if sig is not None:
            ctx.put_text(fr, sig, W / 2, 865, "sender")
        return _rgb(fr)

    return Recipe(n, 0, 0, frame)


# ------------------------------------------------------------------ s20 tea toast


@_recipe("s20")
def s20_tea_toast(ctx: RecipeContext) -> Recipe:
    base = background("20_tea_toast")
    dust = Dust(60, seed=20, up=True, region=(150, 300, 930, 1100))
    title = gold(fit(ctx.extra("hero"), "playfair", 860, 120, wght=600))
    title = shadow(title, 14, (0, 5), 0.6)
    # The name lives inside ``wish`` (§2.3); the prototype built a separate name and never
    # drew it (§2.4 rule 6).
    sub = paint(fit(ctx.extra("wish"), "lora", 860, 46, wght=500, spacing=1.2), (240, 220, 180))
    sig = ctx.signature("playfair", 42, (255, 236, 190), wght=400)
    n = 72

    def frame(i: int) -> Img:
        t = _t(i, n)
        fr = kenburns(base, t, 0.03, 0.5, 0.7)
        dust.draw(fr, t)
        ctx.put_text(fr, title, W / 2, 220)
        ctx.put_text(fr, sub, W / 2, 360, "recipient")
        if sig is not None:
            ctx.put_text(fr, sig, W / 2, 460, "sender")
        return _rgb(fr)

    return Recipe(n, 0, 0, frame)


# ------------------------------------------------------------------ s21 glass ornament


@_recipe("s21")
def s21_glass_ornament(ctx: RecipeContext) -> Recipe:
    base = background("21_glass_ornament")
    snow = Snow(70, seed=21, region=(340, 350, 740, 780), big=0.6)
    gl = Glints(base, 18, seed=21, region=(250, 200, 830, 900), sizes=(10, 16), power=6)
    title = paint(fit(ctx.shared("greeting"), "playfair", _FULL, 76, wght=500), (240, 240, 255))
    title = shadow(title, 12, (0, 4), 0.6)
    name = paint(
        fit(ctx.recipient.upper(), "montserrat", _FULL, 32, wght=500, tracking=10), (190, 205, 240)
    )
    sig = ctx.signature("playfair", 36, (220, 225, 250), wght=400)
    n = 72

    def frame(i: int) -> Img:
        t = _t(i, n)
        fr = base.copy()
        snow.draw(fr, t)
        gl.draw(fr, t)
        ctx.put_text(fr, title, W / 2, 1095)
        ctx.put_text(fr, name, W / 2, 1170, "recipient")
        if sig is not None:
            ctx.put_text(fr, sig, W / 2, 1228, "sender")
        return _rgb(fr)

    return Recipe(n, 0, 0, frame)


# ------------------------------------------------------------------ s23 hand-drawn


@_recipe("s23")
def s23_handdrawn(ctx: RecipeContext) -> Recipe:
    base = background("23_handdrawn")
    title_m = fit(ctx.shared("greeting_lines"), "caveat", 860, 150, wght=700, spacing=1.0)
    name_m = fit(ctx.recipient, "caveat", 860, 84, wght=500)
    sig = ctx.signature("caveat", 54, (30, 30, 34), wght=500)
    jitter = ((0, 0, 0.0), (2, -1, 0.6), (-1, 2, -0.5))
    n = 48

    def frame(i: int) -> Img:
        fr = base.copy()
        jx, jy, rot = jitter[(i // 4) % 3]
        tl = paint(title_m, (30, 30, 34)).rotate(
            rot, expand=True, resample=Image.Resampling.BICUBIC
        )
        ctx.put_text(fr, tl, W / 2 + jx, 380 + jy)
        nm = paint(name_m, (196, 50, 40)).rotate(
            -rot, expand=True, resample=Image.Resampling.BICUBIC
        )
        ctx.put_text(fr, nm, W / 2 - jx, 640 - jy, "recipient")
        if sig is not None:
            ctx.put_text(fr, sig, W / 2, 722, "sender")
        return _rgb(fr)

    return Recipe(n, 0, 0, frame)


# ------------------------------------------------------------------ s24 postage stamp


def _postmark() -> Img:
    r0 = 170
    pm = Image.new("RGBA", (2 * r0 + 40, 2 * r0 + 40))
    d = ImageDraw.Draw(pm)
    c = r0 + 20
    ink = (150, 30, 40, 210)
    d.ellipse((c - r0, c - r0, c + r0, c + r0), outline=ink, width=7)
    d.ellipse((c - r0 + 26, c - r0 + 26, c + r0 - 26, c + r0 - 26), outline=ink, width=3)
    f_ring = font("montserrat", 30, 700)
    ring = "TOSHKENT • 31.12.2026 • "
    for k, ch in enumerate(ring):
        ang = -math.pi / 2 + 2 * math.pi * k / len(ring)
        x, y = c + (r0 - 13) * math.cos(ang), c + (r0 - 13) * math.sin(ang)
        g = Image.new("RGBA", (40, 40))
        ImageDraw.Draw(g).text((20, 20), ch, font=f_ring, fill=ink, anchor="mm")
        g = g.rotate(-math.degrees(ang) - 90, resample=Image.Resampling.BICUBIC)
        pm.alpha_composite(g, (int(x - 20), int(y - 20)))
    d.text((c, c), "2027", font=font("oswald", 96, 700), fill=ink, anchor="mm")
    rough = np.array(pm)
    keep = np.random.default_rng(24).random(rough.shape[:2]) > 0.18
    rough[..., 3] = (rough[..., 3] * keep).astype(np.uint8)
    return Image.fromarray(rough).rotate(-14, resample=Image.Resampling.BICUBIC, expand=True)


@_recipe("s24")
def s24_stamp(ctx: RecipeContext) -> Recipe:
    base = background("24_stamp")
    title = paint(
        fit(ctx.shared("greeting_lines"), "playfair", 820, 104, wght=600, spacing=1.05),
        (40, 50, 70),
    )
    # The recipient replaces the prototype's "Hurmatli Otabek akaga" (§2.3).
    name = paint(fit(ctx.recipient, "lora", 860, 56, wght=500), (90, 80, 70))
    sig = ctx.signature("lora", 38, (90, 80, 70))
    pm = _postmark()
    n = 72

    def frame(i: int) -> Img:
        t = _t(i, n)
        fr = base.copy()
        ctx.put_text(fr, title, W / 2, 230)
        ctx.put_text(fr, name, W / 2, 390, "recipient")
        if sig is not None:
            ctx.put_text(fr, sig, W / 2, 458, "sender")
        k = (t - 0.3) / 0.08
        if k > 0:
            s = 1.6 - 0.6 * ease_out(min(1, k))
            ctx.put_text(fr, pm, 780, 940, "postmark", alpha=min(1, k * 1.5), scale=s)
        return _rgb(fr)

    return Recipe(n, 30, n - 1, frame)


# ------------------------------------------------------------------ s25 art deco


@_recipe("s25")
def s25_art_deco(ctx: RecipeContext) -> Recipe:
    base = background("25_art_deco")
    year = gold(fit("2027", "playfair", 560, 260, wght=500))
    title = gold(
        fit(
            ctx.shared("greeting_lines").upper(),
            "montserrat",
            560,
            54,
            wght=600,
            spacing=1.3,
            tracking=8,
        )
    )
    name = paint(fit(ctx.recipient, "cormorant-garamond", 700, 70, wght=500), (230, 210, 160))
    sig = ctx.signature("cormorant-garamond", 42, (210, 190, 140), max_w=640)
    gl = Glints(base, 22, seed=25, sizes=(10, 16, 22), power=7)
    n = 96

    def frame(i: int) -> Img:
        t = _t(i, n)
        fr = base.copy()
        gl.draw(fr, t)
        ctx.put_text(fr, sweep(year, (t * 1.4) % 1.4), W / 2, 640)
        ctx.put_text(fr, title, W / 2, 860)
        ctx.put_text(fr, name, W / 2, 990, "recipient")
        if sig is not None:
            ctx.put_text(fr, sig, W / 2, 1060, "sender")
        return _rgb(fr)

    return Recipe(n, 0, 40, frame)


# ------------------------------------------------------------------ s27 sparkler


@_recipe("s27")
def s27_sparkler(ctx: RecipeContext) -> Recipe:
    base = background("27_sparkler_night")
    m = fit(ctx.recipient, "pacifico", 860, 230)
    stroke = paint(m, (255, 236, 190))
    sub = shadow(
        paint(fit(ctx.shared("greeting"), "montserrat", _FULL, 44, wght=500), (255, 220, 160)),
        10,
        (0, 3),
        0.9,
    )
    sig = ctx.signature("montserrat", 36, (255, 220, 160))
    sig = shadow(sig, 8, (0, 3), 0.9) if sig is not None else None
    ma = np.array(m)
    cols = np.where(ma.max(axis=0) > 0)[0]
    x_start, x_end = int(cols.min()), int(cols.max())
    cy = 520
    ox, oy = W / 2 - m.width / 2, cy - m.height / 2
    spark = star(36)
    n = 96

    def head_y(x: float) -> float:
        c = ma[:, min(max(int(x), 0), m.width - 1)]
        ys = np.where(c > 128)[0]
        return float(ys.mean()) if len(ys) else m.height / 2

    def frame(i: int) -> Img:
        t = _t(i, n)
        fr = base.copy()
        k = min(1, t / 0.6)
        frac = ease(k)
        lit = reveal(stroke, frac, soft=12)
        ctx.put_text(fr, glow(lit, (255, 170, 60), 16, 0.9), W / 2, cy, "recipient")
        if k < 1:
            hx = x_start + (x_end - x_start) * frac
            hy = head_y(hx)
            d = ImageDraw.Draw(fr)
            # Seeded per frame, not one Random(27) shared by all frames (§2.4 rule 5).
            rng = frame_rng(ctx.style_id, i, "sparks")
            for _ in range(70):
                ang = rng.uniform(0, 2 * math.pi)
                r = rng.uniform(4, 90) * rng.random()
                x, y = ox + hx + math.cos(ang) * r, oy + hy + math.sin(ang) * r
                x2 = x + math.cos(ang) * rng.uniform(4, 14)
                y2 = y + math.sin(ang) * rng.uniform(4, 14)
                d.line((x, y, x2, y2), fill=(255, 230, 170, rng.randint(120, 255)), width=2)
            put(fr, spark, ox + hx, oy + hy)
        ka = ease((t - 0.62) / 0.12)
        ctx.put_text(fr, sub, W / 2, 330, alpha=ka)
        if sig is not None:
            ctx.put_text(fr, sig, W / 2, 770, "sender", alpha=ka)
        return _rgb(fr)

    return Recipe(n, 24, n - 1, frame)


# ------------------------------------------------------------------ s28 snow globe


@_recipe("s28")
def s28_snow_globe(ctx: RecipeContext) -> Recipe:
    base = background("28_snow_globe")
    snow = Snow(120, seed=28, region=(260, 330, 820, 860), big=0.55)
    title = paint(fit(ctx.shared("greeting"), "playfair", _FULL, 80, wght=600), (255, 245, 230))
    title = shadow(title, 14, (0, 4), 0.7)
    name = paint(fit(ctx.recipient, "caveat", 860, 72, wght=600), (255, 210, 150))
    name = shadow(name, 10, (0, 3), 0.6)
    sig = ctx.signature("playfair", 38, (255, 240, 220), wght=400)
    sig = shadow(sig, 8, (0, 3), 0.7) if sig is not None else None
    n = 72

    def frame(i: int) -> Img:
        t = _t(i, n)
        fr = base.copy()
        snow.draw(fr, t)
        ctx.put_text(fr, title, W / 2, 140)
        ctx.put_text(fr, name, W / 2, 236, "recipient")
        if sig is not None:
            ctx.put_text(fr, sig, W / 2, 1215, "sender")
        return _rgb(fr)

    return Recipe(n, 0, 0, frame)


# ------------------------------------------------------------------ s29 wrapped


@_recipe("s29")
def s29_wrapped(ctx: RecipeContext) -> Recipe:
    base = flat((18, 18, 22), grain=4, seed=29)
    head = paint(fit(ctx.extra("head"), "oswald", _FULL, 120, wght=700), (255, 214, 92))
    col_l = paint(
        fit(ctx.extra("in_head"), "montserrat", 420, 34, wght=800, tracking=4), (140, 230, 170)
    )
    col_r = paint(
        fit(ctx.extra("out_head"), "montserrat", 420, 34, wght=800, tracking=4), (255, 130, 130)
    )
    li = [
        paint(fit("+ " + s, "montserrat", 420, 40, wght=500), (235, 235, 240))
        for s in ctx.items("ins")
    ]
    lo = [
        paint(fit("– " + s, "montserrat", 420, 40, wght=500), (170, 170, 180))
        for s in ctx.items("outs")
    ]
    sig_line = paint(
        fit(ctx.shared("greeting_to"), "playfair", _FULL, 52, wght=600), (255, 255, 255)
    )
    sender = ctx.signature("playfair", 40, (255, 214, 92), wght=400)
    n = 120

    def frame(i: int) -> Img:
        t = _t(i, n)
        fr = base.copy()
        ctx.put_text(fr, head, W / 2, 190, alpha=ease(t / 0.08))
        ka = ease((t - 0.08) / 0.06)
        ctx.put_text(fr, col_l, 290, 380, alpha=ka)
        ctx.put_text(fr, col_r, 790, 380, alpha=ka)
        for j, (a, b) in enumerate(zip(li, lo, strict=True)):
            k = ease((t - 0.14 - j * 0.07) / 0.06)
            if k > 0:
                y = int(470 + j * 110 + (1 - k) * 20)
                ctx.put_text_at(fr, a, 90, y)
                ctx.put_text_at(fr, b, 590, y)
        ks = ease((t - 0.5) / 0.1)
        ctx.put_text(fr, sig_line, W / 2, 1100, "recipient", alpha=ks)
        if sender is not None:
            ctx.put_text(fr, sender, W / 2, 1172, "sender", alpha=ks)
        return _rgb(fr)

    return Recipe(n, 0, 100, frame)


#: Exactly the 26 catalogue ids (§2.2), each to its builder.
RECIPES: Final[Mapping[StyleId, Builder]] = MappingProxyType(
    {StyleId(k): v for k, v in sorted(_REGISTRY.items())}
)
