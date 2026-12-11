"""Drawing the CTA band (NEW_YEAR_NAME_VIDEO_SPEC §2.6, §7.1)."""

from __future__ import annotations

from typing import get_args

import pytest
from PIL import Image

from bayram.cards.fonts import missing_characters
from bayram.cta import band as band_module
from bayram.cta.band import FONT_FACE, band_height, band_layer, draw_band, is_compact
from bayram.cta.copy import CALL, CTA_LOCALES, CtaLocale, second_line

POSITIONS = ("top", "bottom")


def test_band_height() -> None:
    assert band_height(720) == 84
    assert band_height(1080) == 126


@pytest.mark.parametrize("locale", CTA_LOCALES)
def test_draw_band_size_and_mode(locale: CtaLocale) -> None:
    image = draw_band(720, locale=locale, position="bottom")
    assert image.size == (720, band_height(720))
    assert image.mode == "RGBA"


@pytest.mark.parametrize("position", POSITIONS)
def test_draw_band_is_deterministic(position: str) -> None:
    first = draw_band(720, locale="uz_latn", position=position)  # type: ignore[arg-type]
    second = draw_band(720, locale="uz_latn", position=position)  # type: ignore[arg-type]
    assert first.tobytes() == second.tobytes()


def test_scrim_is_dark_on_the_frame_edge_and_clear_inside() -> None:
    bottom = draw_band(720, locale="en", position="bottom")
    top = draw_band(720, locale="en", position="top")
    alpha_bottom = bottom.getchannel("A")
    alpha_top = top.getchannel("A")
    # column 2 is clear of text in every locale
    assert alpha_bottom.getpixel((2, 0)) == 0
    assert alpha_bottom.getpixel((2, 83)) == round(255 * 0.62)
    assert alpha_top.getpixel((2, 83)) == 0
    assert alpha_top.getpixel((2, 0)) == round(255 * 0.62)


def test_font_covers_every_cta_character() -> None:
    for text in (*CALL.values(), second_line()):
        assert missing_characters(FONT_FACE, text) == ()


@pytest.mark.parametrize("width", [720, 1080])
@pytest.mark.parametrize("locale", CTA_LOCALES)
def test_every_line_fits_ninety_percent_of_the_width(width: int, locale: CtaLocale) -> None:
    height = band_height(width)
    call = band_module._fitted(CALL[locale], round(height * 0.30), 700, width * 0.9)
    site = band_module._fitted(second_line(), round(height * 0.24), 600, width * 0.9)
    assert call.getlength(CALL[locale]) <= width * 0.9
    assert site.getlength(second_line()) <= width * 0.9
    # and nothing had to shrink to illegibility
    assert call.size >= round(height * 0.30) - 2
    assert site.size >= round(height * 0.24) - 2


@pytest.mark.parametrize("position", POSITIONS)
def test_band_layer_is_transparent_outside_the_band(position: str) -> None:
    layer = band_layer((720, 1280), locale="ru", position=position)  # type: ignore[arg-type]
    assert layer.size == (720, 1280)
    box = layer.getchannel("A").getbbox()
    assert box is not None
    h = band_height(720)
    if position == "bottom":
        assert box[1] >= 1280 - h and box[3] == 1280
    else:
        assert box[1] == 0 and box[3] <= h


def test_max_height_is_honoured_and_switches_to_compact() -> None:
    assert not is_compact(1080, None)
    assert not is_compact(1080, 200)
    assert is_compact(1080, 81)
    layer = band_layer((1080, 1350), locale="uz_latn", position="bottom", max_height=81)
    box = layer.getchannel("A").getbbox()
    assert box is not None and box[1] >= 1350 - 81
    # compact: one line, white, tall enough to read on a phone (>= 30 px at 81 px)
    strip = layer.crop((0, 1350 - 81, 1080, 1350))
    text_rows = [
        y
        for y in range(81)
        if any(
            px[3] == 255 and px[0] > 200 and px[2] > 200
            for px in (strip.getpixel((x, y)) for x in range(0, 1080, 2))
            if isinstance(px, tuple)
        )
    ]
    assert text_rows, "no text drawn"
    assert max(text_rows) - min(text_rows) + 1 >= 24  # cap height of a >= 30 px font
    font = band_module._fitted(second_line(), round(81 * 0.44), 700, 1080 * 0.9)
    assert font.size >= 30
    # no gold line 1 in compact mode
    raw = strip.tobytes()
    pixels = [tuple(raw[i : i + 4]) for i in range(0, len(raw), 4)]
    gold = [
        px for px in pixels if px[3] == 255 and px[0] > 240 and 190 < px[1] < 230 and px[2] < 150
    ]
    assert not gold


def test_layer_composites_onto_a_frame() -> None:
    frame = Image.new("RGBA", (720, 1280), (255, 255, 255, 255))
    out = Image.alpha_composite(frame, band_layer((720, 1280), locale="en", position="bottom"))
    assert out.getpixel((2, 10)) == (255, 255, 255, 255)
    assert out.getpixel((2, 1279)) != (255, 255, 255, 255)


def test_positions_are_the_literal() -> None:
    from bayram.cta.copy import CtaPosition

    assert set(get_args(CtaPosition.__value__)) == set(POSITIONS)
