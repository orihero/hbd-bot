"""Greeting copy (NEW_YEAR_CARDS_SPEC §2.3, §7.1)."""

from __future__ import annotations

import re

import pytest

from bayram.cards.catalogue import CARD_LOCALES, STYLE_IDS
from bayram.cards.copy import (
    EXTRAS,
    NAME_PLACEHOLDER,
    SENDER_PLACEHOLDER,
    SHARED,
    SHARED_SLOTS,
    extra,
    extra_items,
    fill,
)

_LATIN = re.compile(r"[A-Za-z]")
_CYRILLIC = re.compile(r"[Ѐ-ӿ]")

#: §2.3 "Where the name goes": the per-style extras that carry ``{name}``.
_NAME_EXTRAS = {("s08", "line"), ("s20", "wish")}


def _all_texts() -> list[tuple[str, str, str]]:
    """``(locale, where, text)`` for every shared slot and every extra."""
    out = [
        (loc, f"shared.{slot}", text)
        for loc, slots in SHARED.items()
        for slot, text in slots.items()
    ]
    for style_id, by_locale in EXTRAS.items():
        for loc, keys in by_locale.items():
            out.extend((loc, f"{style_id}.{key}", text) for key, text in keys.items())
    return out


def _without_placeholders(text: str) -> str:
    return text.replace(NAME_PLACEHOLDER, "").replace(SENDER_PLACEHOLDER, "")


def test_every_locale_has_every_shared_slot() -> None:
    assert tuple(SHARED) == CARD_LOCALES
    for locale in CARD_LOCALES:
        assert tuple(SHARED[locale]) == SHARED_SLOTS


def test_every_extra_exists_in_every_locale_with_the_same_keys() -> None:
    for style_id, by_locale in EXTRAS.items():
        assert style_id in STYLE_IDS
        assert tuple(by_locale) == CARD_LOCALES
        keys = {tuple(keys) for keys in by_locale.values()}
        assert len(keys) == 1, style_id


def test_the_name_placeholder_appears_exactly_where_the_spec_puts_it() -> None:
    for locale in CARD_LOCALES:
        assert SHARED[locale]["greeting_to"].count(NAME_PLACEHOLDER) == 1
        assert NAME_PLACEHOLDER not in SHARED[locale]["greeting"]
        assert NAME_PLACEHOLDER not in SHARED[locale]["greeting_lines"]
        assert SHARED[locale]["signature"] == "— {sender}"
        for style_id, by_locale in EXTRAS.items():
            for key, text in by_locale[locale].items():
                expected = 1 if (style_id, key) in _NAME_EXTRAS else 0
                assert text.count(NAME_PLACEHOLDER) == expected, (locale, style_id, key)
                assert SENDER_PLACEHOLDER not in text


def test_uz_latn_copy_uses_the_turned_comma_only() -> None:
    for locale, where, text in _all_texts():
        if locale == "uz_latn":
            assert not any(m in text for m in ("'", "‘", "’")), where
    assert "ʻ" in extra("s10", "uz_latn", "l2")
    assert "ʻ" in extra("s29", "uz_latn", "in_head")


@pytest.mark.parametrize(
    ("locale", "forbidden"),
    [("uz_cyrl", _LATIN), ("ru", _LATIN), ("uz_latn", _CYRILLIC), ("en", _CYRILLIC)],
)
def test_each_locale_stays_in_its_own_script(locale: str, forbidden: re.Pattern[str]) -> None:
    for loc, where, text in _all_texts():
        if loc == locale:
            assert not forbidden.search(_without_placeholders(text)), (where, text)


def test_names_are_never_inflected() -> None:
    for _loc, where, text in _all_texts():
        assert "{name}ga" not in text and "{name}ka" not in text, where
        assert "{name}га" not in text and "{name}ка" not in text, where
        assert "Дорог" not in text, where


def test_fill_replaces_without_format() -> None:
    assert fill(SHARED["en"]["greeting_to"], name="Gʻayrat aka") == "Happy New Year, Gʻayrat aka!"
    assert fill(SHARED["ru"]["signature"], sender="Азиз") == "— Азиз"
    assert fill("{name} {0} {sender.__class__}", name="X") == "X {0} {sender.__class__}"


def test_list_extras_split_on_the_separator() -> None:
    assert extra_items("s16", "en", "words") == ("HAPPY", "NEW", "YEAR!")
    assert len(extra_items("s29", "uz_latn", "ins")) == 4
    assert len(extra_items("s29", "ru", "outs")) == 4


def test_no_literal_spaced_capitals() -> None:
    """§2.3: tracking is the recipe's job; ``"O ʻ L M A S O Y"`` was a prototype bug."""
    spaced = re.compile(r"(?:\b\w ){3,}\w\b")
    for _loc, where, text in _all_texts():
        assert not spaced.search(text), where
