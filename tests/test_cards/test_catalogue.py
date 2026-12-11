"""The style catalogue (NEW_YEAR_CARDS_SPEC §2.2, §7.1).

The asset half of §7.1's catalogue checks (background files, ``BACKGROUNDS.json``, ``RECIPES``,
previews) belongs with the renderer and its assets; this module pins the pure data.
"""

from __future__ import annotations

import pytest

from bayram.cards import catalogue
from bayram.cards.catalogue import (
    CARD_LOCALES,
    CATALOGUE,
    EXCLUDED_STYLE_IDS,
    PREVIEW_VERSION,
    STYLE_ID_PATTERN,
    STYLE_IDS,
    StyleId,
    neighbours,
    preview_filename,
    style,
)

_EXPECTED_IDS = {
    "s01", "s02", "s03", "s04", "s05", "s06", "s07", "s08", "s09", "s10", "s11", "s13", "s14",
    "s15", "s16", "s17", "s18", "s19", "s20", "s21", "s23", "s24", "s25", "s27", "s28", "s29",
}  # fmt: skip

_FORBIDDEN_APOSTROPHES = ("'", "‘", "’")

#: The font ids FONTS.json ships (feat/postcards, §2.7).
_KNOWN_FACES = {
    "noto-sans", "noto-serif", "montserrat", "nunito", "raleway", "lora", "eb-garamond",
    "cormorant-garamond", "playfair", "oswald", "playpen-sans", "caveat", "bad-script",
    "pacifico", "marmelad",
}  # fmt: skip


def test_exactly_the_26_owner_approved_ids() -> None:
    assert len(CATALOGUE) == 26
    assert set(STYLE_IDS) == _EXPECTED_IDS


def test_the_dropped_styles_appear_nowhere_in_the_catalogue() -> None:
    assert {"s12", "s22", "s26"} == EXCLUDED_STYLE_IDS
    for card in CATALOGUE:
        assert card.id not in EXCLUDED_STYLE_IDS
        assert not any(bg.startswith(("12_", "22_", "26_")) for bg in card.backgrounds)
    for dropped in EXCLUDED_STYLE_IDS:
        assert style(dropped) is None


def test_ids_match_the_pattern_and_the_slug() -> None:
    for card in CATALOGUE:
        assert STYLE_ID_PATTERN.fullmatch(card.id)
        assert card.slug.startswith(f"{card.id}_")


def test_order_is_unique_one_based_and_sorted() -> None:
    orders = [card.order for card in CATALOGUE]
    assert orders == sorted(orders)
    assert sorted(orders) == list(range(1, 27))


def test_every_style_has_exactly_the_four_titles() -> None:
    for card in CATALOGUE:
        assert tuple(card.titles) == CARD_LOCALES, card.id
        assert all(title.strip() for title in card.titles.values()), card.id


def test_uz_latn_titles_and_sample_names_use_the_turned_comma() -> None:
    for card in CATALOGUE:
        for text in (card.titles["uz_latn"], card.sample_name):
            assert not any(mark in text for mark in _FORBIDDEN_APOSTROPHES), (card.id, text)
    s21 = style("s21")
    assert s21 is not None
    assert "ʻ" in s21.titles["uz_latn"]


def test_backgrounds_are_the_26_prototype_files() -> None:
    backgrounds = [bg for card in CATALOGUE for bg in card.backgrounds]
    assert len(backgrounds) == len(set(backgrounds)) == 26
    two = {card.id for card in CATALOGUE if len(card.backgrounds) == 2}
    none = {card.id for card in CATALOGUE if not card.backgrounds}
    assert two == {"s01", "s13"}
    assert none == {"s16", "s29"}


def test_every_face_is_a_shipped_font() -> None:
    for card in CATALOGUE:
        assert card.faces, card.id
        assert set(card.faces) <= _KNOWN_FACES, card.id


@pytest.mark.parametrize("bad", ["", "s1", "s012", "S01", "s12", "s99", "x01", " s01", "s01\n"])
def test_style_refuses_malformed_unknown_and_dropped_ids(bad: str) -> None:
    assert style(bad) is None


def test_style_finds_every_entry() -> None:
    for card in CATALOGUE:
        assert style(card.id) is card


def test_neighbours_wrap_around() -> None:
    first, last = STYLE_IDS[0], STYLE_IDS[-1]
    assert neighbours(first) == (last, STYLE_IDS[1])
    assert neighbours(last) == (STYLE_IDS[-2], first)
    assert neighbours(StyleId("s07")) == (StyleId("s06"), StyleId("s08"))


def test_neighbours_of_an_unknown_id_restart_the_carousel() -> None:
    assert neighbours(StyleId("s12")) == (STYLE_IDS[-1], STYLE_IDS[0])


def test_preview_filename_is_versioned() -> None:
    assert preview_filename(StyleId("s07"), "mp4") == f"s07-v{PREVIEW_VERSION}.mp4"
    assert preview_filename(StyleId("s07"), "jpg") == f"s07-v{PREVIEW_VERSION}.jpg"


def test_catalogue_is_immutable() -> None:
    card = CATALOGUE[0]
    with pytest.raises(TypeError):
        card.titles["en"] = "x"  # type: ignore[index]
    assert isinstance(catalogue.CATALOGUE, tuple)
