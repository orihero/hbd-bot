"""Name validation, rules 1–5 (NEW_YEAR_CARDS_SPEC §2.5, §7.1)."""

from __future__ import annotations

from typing import Literal

import pytest

from bayram.cards.text import (
    ALLOWED_CHARACTERS,
    MAX_NAME_CHARS,
    CardName,
    NameField,
    NameRefusal,
    card_locale_for,
    clean_name,
)
from bayram.contracts import Language


@pytest.mark.parametrize(
    ("raw", "text", "script"),
    [
        ("Gʻayrat aka", "Gʻayrat aka", "latn"),
        ("G'ayrat", "Gʻayrat", "latn"),
        ("G‘ayrat", "Gʻayrat", "latn"),
        ("O’lmasoy", "Oʻlmasoy", "latn"),
        ("Ma'ruf", "Maʼruf", "latn"),
        ("Ҳилола опа", "Ҳилола опа", "cyrl"),
        ("Анна-Мария", "Анна-Мария", "cyrl"),
        ("O. Bobur", "O. Bobur", "latn"),
        ("  Dilnoza   va\toilasi ", "Dilnoza va oilasi", "latn"),
        ("Ёқубжон", "Ёқубжон", "cyrl"),
        ("Al", "Al", "latn"),
        ("a" * MAX_NAME_CHARS, "a" * MAX_NAME_CHARS, "latn"),
        ("Bir Ikki Uch Tort", "Bir Ikki Uch Tort", "latn"),
        ("Anna Иванова", "Anna Иванова", "cyrl"),
        ("Dil\u200bnoza", "Dilnoza", "latn"),
    ],
)
def test_accepts_and_normalises(raw: str, text: str, script: Literal["latn", "cyrl"]) -> None:
    fields: tuple[NameField, ...] = ("recipient", "sender")
    for field in fields:
        assert clean_name(raw, field=field) == CardName(text=text, script=script)


@pytest.mark.parametrize(
    ("raw", "refusal"),
    [
        ("", NameRefusal.EMPTY),
        ("   ", NameRefusal.EMPTY),
        ("\u200b", NameRefusal.EMPTY),
        ("@x", NameRefusal.LINK),
        ("@durov", NameRefusal.LINK),
        ("t.me/x", NameRefusal.LINK),
        ("x.uz", NameRefusal.LINK),
        ("bayram.uz", NameRefusal.LINK),
        ("#tag", NameRefusal.LINK),
        ("http:x", NameRefusal.LINK),
        ("www", NameRefusal.LINK),
        ("WWW Bobur", NameRefusal.LINK),
        ("Bobur 2027", NameRefusal.BAD_CHARS),
        ("+998901234567", NameRefusal.BAD_CHARS),
        ("Dilnoza 🎄", NameRefusal.BAD_CHARS),
        ("Zoë", NameRefusal.BAD_CHARS),
        ("Bobur!", NameRefusal.BAD_CHARS),
        ("<b>", NameRefusal.BAD_CHARS),
        ("{name}", NameRefusal.BAD_CHARS),
        ("--", NameRefusal.BAD_CHARS),
        ("A", NameRefusal.TOO_SHORT),
        ("a" * (MAX_NAME_CHARS + 1), NameRefusal.TOO_LONG),
        ("Bir Ikki Uch Tort Besh", NameRefusal.TOO_MANY_WORDS),
        ("Dilнoza", NameRefusal.MIXED_SCRIPT),
        ("Аnna", NameRefusal.MIXED_SCRIPT),  # Cyrillic А, Latin nna: a homoglyph paste
    ],
)
def test_refuses(raw: str, refusal: NameRefusal) -> None:
    assert clean_name(raw, field="recipient") is refusal
    assert clean_name(raw, field="sender") is refusal


def test_the_length_limit_counts_code_points_after_normalising() -> None:
    assert isinstance(clean_name("  " + "a" * MAX_NAME_CHARS + "  ", field="recipient"), CardName)


def test_the_allowed_set_is_exactly_the_spec() -> None:
    assert "ʻ" in ALLOWED_CHARACTERS
    assert "ʼ" in ALLOWED_CHARACTERS
    for character in "ЁёЎўҚқҒғҲҳ -.":
        assert character in ALLOWED_CHARACTERS
    for character in "0123456789'‘’_@#/:!?,\"":
        assert character not in ALLOWED_CHARACTERS
    assert len(ALLOWED_CHARACTERS) == 52 + 2 + 64 + 10 + 3


_LATN = CardName("Dilnoza", "latn")
_CYRL = CardName("Дилноза", "cyrl")


@pytest.mark.parametrize(
    ("ui", "name", "locale"),
    [
        (Language.UZ_LATN, _LATN, "uz_latn"),
        (Language.UZ_LATN, _CYRL, "uz_cyrl"),
        (Language.UZ_CYRL, _CYRL, "uz_cyrl"),
        (Language.UZ_CYRL, _LATN, "uz_latn"),
        (Language.RU, _CYRL, "ru"),
        (Language.RU, _LATN, "ru"),
        (Language.EN, _LATN, "en"),
        (Language.EN, _CYRL, "en"),
    ],
)
def test_card_locale_follows_the_matrix(ui: Language, name: CardName, locale: str) -> None:
    assert card_locale_for(ui, name) == locale
