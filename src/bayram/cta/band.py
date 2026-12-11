"""Draw the CTA band with Pillow (NEW_YEAR_NAME_VIDEO_SPEC §2.6).

**Heavy module** (Pillow): imported only by render children — the name-video render child
and previews CLI (through :mod:`bayram.cta.overlay`) and the cards render child.

The band is a scrim, not a box: a vertical gradient from fully transparent on its inner edge
to ``rgba(6, 8, 20, 0.62)`` on the frame edge, so it reads on snow and on night sky alike. Two
centred lines in Montserrat (the cards' vendored face): the localized call in gold, then
``bayrambot.uz · @bayram_uzbot`` in white. When a caller caps the height below the natural
one (the cards' 81 px safe margin), the band switches to **compact mode**: one line, the site
and handle only, large enough to stay readable on a phone.

Pure and deterministic: the same arguments give byte-identical pixels. No emoji and no logo
image (the host has no colour-emoji font).
"""

from __future__ import annotations

from typing import Final

from PIL import Image, ImageDraw, ImageFont

from bayram.cards.fonts import LayoutEngine, alias_for_drawing, get_font
from bayram.cta.copy import CALL, CtaLocale, CtaPosition, second_line

__all__ = [
    "BAND_HEIGHT_RATIO",
    "FONT_FACE",
    "band_height",
    "band_layer",
    "draw_band",
    "is_compact",
]

FONT_FACE: Final[str] = "montserrat"
#: 84 px on a 720-wide video, 126 px on a 1080-wide frame.
BAND_HEIGHT_RATIO: Final[float] = 0.117

_SCRIM_RGB: Final[tuple[int, int, int]] = (6, 8, 20)
_SCRIM_MAX_ALPHA: Final[float] = 0.62
#: < 1 lifts the curve so the middle of the band (where the text sits) is already fairly dark.
_SCRIM_GAMMA: Final[float] = 0.6

_GOLD: Final[tuple[int, int, int, int]] = (255, 214, 120, 255)
_WHITE: Final[tuple[int, int, int, int]] = (236, 236, 244, 255)
_SHADOW: Final[tuple[int, int, int, int]] = (0, 0, 0, 170)
_SHADOW_OFFSET: Final[int] = 2

_CALL_SIZE: Final[float] = 0.30
_SITE_SIZE: Final[float] = 0.24
_COMPACT_SIZE: Final[float] = 0.44
_FIT_WIDTH: Final[float] = 0.90
#: Gap between the two lines, as a fraction of the band height.
_LINE_GAP: Final[float] = 0.07
_MIN_FONT_PX: Final[int] = 8


def band_height(width: int) -> int:
    """The natural band height for a frame ``width`` px wide."""
    return round(width * BAND_HEIGHT_RATIO)


def is_compact(width: int, max_height: int | None) -> bool:
    """Whether a band capped at ``max_height`` draws the single-line compact form."""
    return max_height is not None and max_height < band_height(width)


def _font(size: int, weight: float) -> ImageFont.FreeTypeFont:
    return get_font(FONT_FACE, size, (("wght", weight),), LayoutEngine.BASIC)


def _fitted(text: str, size: int, weight: float, max_width: float) -> ImageFont.FreeTypeFont:
    """The largest font at most ``size`` px whose ``text`` fits ``max_width`` on one line."""
    size = max(size, _MIN_FONT_PX)
    font = _font(size, weight)
    while size > _MIN_FONT_PX and font.getlength(text) > max_width:
        size -= 1
        font = _font(size, weight)
    return font


def _scrim(width: int, height: int, position: CtaPosition) -> Image.Image:
    column = Image.new("L", (1, height))
    for y in range(height):
        # t = 0 on the inner edge, 1 on the frame edge.
        t = y / (height - 1) if height > 1 else 1.0
        if position == "top":
            t = 1 - t
        column.putpixel((0, y), round(255 * _SCRIM_MAX_ALPHA * (t**_SCRIM_GAMMA)))
    alpha = column.resize((width, height), Image.Resampling.NEAREST)
    band = Image.new("RGBA", (width, height), (*_SCRIM_RGB, 0))
    band.putalpha(alpha)
    return band


def _line(
    draw: ImageDraw.ImageDraw,
    centre: tuple[float, float],
    text: str,
    font: ImageFont.FreeTypeFont,
    fill: tuple[int, int, int, int],
) -> None:
    x, y = centre
    draw.text((x + _SHADOW_OFFSET, y + _SHADOW_OFFSET), text, font=font, fill=_SHADOW, anchor="mm")
    draw.text((x, y), text, font=font, fill=fill, anchor="mm")


def _draw(
    width: int, height: int, *, locale: CtaLocale, position: CtaPosition, compact: bool
) -> Image.Image:
    band = _scrim(width, height, position)
    text_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(text_layer)
    max_width = width * _FIT_WIDTH
    site = alias_for_drawing(FONT_FACE, second_line())
    if compact:
        font = _fitted(site, round(height * _COMPACT_SIZE), 700, max_width)
        _line(draw, (width / 2, height / 2), site, font, _WHITE)
    else:
        call = alias_for_drawing(FONT_FACE, CALL[locale])
        call_font = _fitted(call, round(height * _CALL_SIZE), 700, max_width)
        site_font = _fitted(site, round(height * _SITE_SIZE), 600, max_width)
        call_h, site_h, gap = call_font.size, site_font.size, height * _LINE_GAP
        top = (height - (call_h + gap + site_h)) / 2
        _line(draw, (width / 2, top + call_h / 2), call, call_font, _GOLD)
        _line(draw, (width / 2, top + call_h + gap + site_h / 2), site, site_font, _WHITE)
    return Image.alpha_composite(band, text_layer)


def draw_band(width: int, *, locale: CtaLocale, position: CtaPosition) -> Image.Image:
    """The two-line band, RGBA, ``width`` x :func:`band_height` (``width``)."""
    return _draw(width, band_height(width), locale=locale, position=position, compact=False)


def band_layer(
    size: tuple[int, int],
    *,
    locale: CtaLocale,
    position: CtaPosition,
    max_height: int | None = None,
) -> Image.Image:
    """A full-frame RGBA layer, transparent except the band at the ``position`` edge.

    ``max_height`` caps the band (the cards keep it inside their 6 % safe margin); a cap below
    the natural height switches to the single-line compact form.
    """
    width, frame_height = size
    natural = band_height(width)
    compact = is_compact(width, max_height)
    height = min(natural, max_height) if max_height is not None else natural
    height = min(height, frame_height)
    band = _draw(width, height, locale=locale, position=position, compact=compact)
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    layer.paste(band, (0, 0 if position == "top" else frame_height - height))
    return layer
