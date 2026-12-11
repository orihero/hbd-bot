"""The template catalogue's SHAPE (NEW_YEAR_NAME_VIDEO_SPEC §2.3, §7.2).

These pin rules, never the set of ids: a new template is one ``TemplateEntry`` and needs no
test edit.
"""

from __future__ import annotations

from bayram.cta.copy import CTA_LOCALES
from bayram.namevideo.catalogue import (
    CATALOGUE,
    DEFAULT_CAPTIONS,
    TEMPLATE_ID_PATTERN,
    VIDEO_LANG_PATTERN,
    caption_for,
    entry,
)

_FORBIDDEN_APOSTROPHES = ("'", "‘", "’")


def test_every_entry_has_the_required_shape() -> None:
    for item in CATALOGUE:
        assert TEMPLATE_ID_PATTERN.fullmatch(item.id), item.id
        assert set(item.titles) == set(CTA_LOCALES), item.id
        assert all(title.strip() for title in item.titles.values())
        assert item.cta_position in ("top", "bottom")
        assert item.captions, item.id
        for lang, caption in item.captions.items():
            assert VIDEO_LANG_PATTERN.fullmatch(lang)
            assert caption.count("{name}") == 1, (item.id, lang)
        for lang, sample in item.sample_names.items():
            assert VIDEO_LANG_PATTERN.fullmatch(lang)
            assert sample.strip()


def test_orders_are_unique_positive_and_sorted() -> None:
    orders = [item.order for item in CATALOGUE]
    assert len(set(orders)) == len(orders)
    assert all(order >= 1 for order in orders)
    assert orders == sorted(orders)
    assert len({item.id for item in CATALOGUE}) == len(CATALOGUE)


def test_uz_latn_copy_uses_the_modifier_letter_apostrophe() -> None:
    strings = [item.titles["uz_latn"] for item in CATALOGUE]
    strings += [item.captions["uz"] for item in CATALOGUE if "uz" in item.captions]
    strings.append(DEFAULT_CAPTIONS["uz"])
    for text in strings:
        assert not any(mark in text for mark in _FORBIDDEN_APOSTROPHES), text


def test_entry_applies_the_pattern_and_caption_for_falls_back() -> None:
    assert entry("NOT VALID") is None
    assert entry("zz_unknown_template") is None
    first = CATALOGUE[0]
    assert entry(first.id) is first
    assert caption_for(first, "uz") == first.captions["uz"]
    assert caption_for(first, "xx") == DEFAULT_CAPTIONS["uz"]
    assert DEFAULT_CAPTIONS["uz"].count("{name}") == 1
    assert DEFAULT_CAPTIONS["ru"].count("{name}") == 1
