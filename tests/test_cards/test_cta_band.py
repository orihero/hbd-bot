"""The Bayram CTA band on rendered cards (NEW_YEAR_NAME_VIDEO_SPEC §2.6, §7.1).

No ffmpeg: ``layout`` and ``_branded`` apply the band to the poster frame in Pillow.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from PIL import Image, ImageChops

from bayram.cards import previews, render
from bayram.cards.catalogue import RENDERER_VERSION
from bayram.cards.render import CANVAS, CTA_MAX_HEIGHT, build_recipe, cta_layer, layout
from bayram.cards.render_spec import CardSpec
from bayram.cta.copy import CTA_REVISION

W, H = CANVAS


def _spec(**overrides: Any) -> CardSpec:
    fields: dict[str, Any] = {
        "style_id": "s07",
        "locale": "uz_latn",
        "recipient": "Gʻayrat aka",
        "sender": None,
        "gif": False,
        "ffmpeg_binary": "ffmpeg",
    }
    fields.update(overrides)
    return CardSpec(**fields)


def test_renderer_version_moves_with_the_cta_revision() -> None:
    # Bumping one forces a look at the other: the cards' cache is keyed by RENDERER_VERSION.
    assert (RENDERER_VERSION, CTA_REVISION) == (
        2,
        2,
    )  # the cards band is pasted per frame: unaffected by revision 2


def test_cta_band_fits_inside_the_safe_margin() -> None:
    assert H * 0.06 >= CTA_MAX_HEIGHT


def test_no_layer_without_cta() -> None:
    assert cta_layer(_spec()) is None


@pytest.mark.parametrize("locale", ["uz_latn", "uz_cyrl", "ru", "en"])
def test_branded_poster_differs_only_in_the_bottom_margin(locale: str) -> None:
    spec = _spec(locale=locale, cta=True)
    recipe = build_recipe(spec)
    plain = recipe.frame(recipe.poster_index).convert("RGB")
    branded = render._branded(plain, cta_layer(spec)).convert("RGB")
    diff = ImageChops.difference(plain, branded).getbbox()
    assert diff is not None, "the band was not drawn"
    assert diff[1] >= H - CTA_MAX_HEIGHT
    # the frame handed in is not mutated (recipes may cache frames)
    assert (
        ImageChops.difference(plain, recipe.frame(recipe.poster_index).convert("RGB")).getbbox()
        is None
    )


def test_layout_applies_the_band_only_when_asked() -> None:
    assert layout(_spec(cta=True)).poster_sha256 != layout(_spec()).poster_sha256
    assert layout(_spec(cta=False)).poster_sha256 == layout(_spec()).poster_sha256


def test_layout_text_boxes_are_unchanged_by_the_band() -> None:
    assert layout(_spec(cta=True)).boxes == layout(_spec()).boxes


def test_gallery_previews_are_rendered_without_the_band(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    seen: list[CardSpec] = []

    class _StopError(Exception):
        pass

    def fake_render(spec: CardSpec, *_args: object, **_kwargs: object) -> Image.Image:
        seen.append(spec)
        raise _StopError

    monkeypatch.setattr(render, "render", fake_render)
    with pytest.raises(_StopError):
        previews.generate(["s07"], "ffmpeg", tmp_path)
    assert [spec.cta for spec in seen] == [False]
