"""Recipient and sender names: validation and the moderation hook (NEW_YEAR_CARDS_SPEC §2.5).

Whatever passes :func:`clean_name` is drawn on a branded card exactly as returned, so this is
the whole of the input boundary for the feature. Rules, in order:

1. **Normalise** with :func:`bayram.names.marks.normalize_input` (NFC, invisibles dropped,
   exotic spaces and dashes folded, whitespace collapsed, every apostrophe canonicalised to
   U+02BB/U+02BC).
2. **Links and mentions** → ``LINK``: ``@``, ``#``, ``/``, ``:``, ``www``, or a ``.`` followed
   by two or more letters (``a.uz``).
3. **Allowed characters** → ``BAD_CHARS``: ASCII letters, U+02BB, U+02BC, Cyrillic
   U+0410–U+044F, Ёё, Ўў, Ққ, Ғғ, Ҳҳ, space, hyphen and period. No digits (no phone numbers on a
   card) and no emoji.
4. **Length**: 2–24 code points and at most 4 words.
5. **Script**: a word that mixes Latin and Cyrillic letters → ``MIXED_SCRIPT``.
6. **Moderation**: :class:`CardTextModerator`. Async, so it is NOT in :func:`clean_name`;
   ``bayram.cards.service.request_card`` runs it.

The allowed set is fixed, so glyph coverage is a TEST-time check against every face
(``test_fonts_coverage``), which keeps this module free of Pillow so the webapi can import it.

**Light module** (§2.1): stdlib, ``bayram.contracts`` and ``bayram.names``.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum
from importlib import resources
from typing import Final, Literal, Protocol, runtime_checkable

from bayram.cards.catalogue import CardLocale
from bayram.contracts import Language
from bayram.names.marks import MODIFIER_APOSTROPHE, TURNED_COMMA, normalize_input, strip_marks
from bayram.names.script import detect_script
from bayram.names.translit import cyrillic_to_latin

__all__ = [
    "ALLOWED_CHARACTERS",
    "DENYLIST_RESOURCE",
    "MAX_NAME_CHARS",
    "MAX_NAME_WORDS",
    "MIN_NAME_CHARS",
    "CardName",
    "CardTextModerator",
    "DenylistModerator",
    "NameField",
    "NameRefusal",
    "card_locale_for",
    "clean_name",
]

MIN_NAME_CHARS: Final[int] = 2
MAX_NAME_CHARS: Final[int] = 24
MAX_NAME_WORDS: Final[int] = 4

type NameField = Literal["recipient", "sender"]

_ASCII_LETTERS: Final[str] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
_CYRILLIC_BASE: Final[str] = "".join(chr(code) for code in range(0x0410, 0x0450))
_CYRILLIC_EXTRA: Final[str] = "ЁёЎўҚқҒғҲҳ"

#: Every character a card name may contain (rule 3). The font-coverage test asserts every face
#: of every style draws all of them.
ALLOWED_CHARACTERS: Final[frozenset[str]] = frozenset(
    _ASCII_LETTERS + TURNED_COMMA + MODIFIER_APOSTROPHE + _CYRILLIC_BASE + _CYRILLIC_EXTRA + " -."
)

_LINK_CHARACTERS: Final[frozenset[str]] = frozenset("@#/:")
#: ``a.uz``, ``t.me``: a period followed by two or more letters.
_DOTTED_WORD: Final = re.compile(r"\.[^\W\d_]{2,}")
#: Token boundaries for the denylist: space, hyphen, period.
_TOKEN_SPLIT: Final = re.compile(r"[ \-.]+")

#: The shipped seed list, curated by the owner (§9 Q4). One WORD per line; ``#`` comments.
DENYLIST_RESOURCE: Final[str] = "assets/denylist.txt"


class NameRefusal(StrEnum):
    """Why a name was refused. The values are API wire values (§5.4) and locale-key suffixes."""

    EMPTY = "empty"
    TOO_SHORT = "too_short"
    TOO_LONG = "too_long"
    TOO_MANY_WORDS = "too_many_words"
    BAD_CHARS = "bad_chars"
    MIXED_SCRIPT = "mixed_script"
    LINK = "link"
    NOT_ALLOWED = "not_allowed"


@dataclass(frozen=True, slots=True)
class CardName:
    """A name that passed rules 1–5."""

    #: Normalised: exactly what is drawn, hashed (§2.9) and stored.
    text: str
    script: Literal["latn", "cyrl"]


def _has_link(text: str) -> bool:
    if any(character in _LINK_CHARACTERS for character in text):
        return True
    if "www" in text.casefold():
        return True
    return _DOTTED_WORD.search(text) is not None


def clean_name(raw: str, *, field: NameField) -> CardName | NameRefusal:
    """Apply rules 1–5. Sync, pure, never raises.

    ``field`` names which input this is. Both fields share one rule set today (§2.5 rule 4);
    the parameter exists so a future per-field rule changes no caller.
    """
    del field  # same limits for both fields in v1
    text = normalize_input(raw if isinstance(raw, str) else "")
    text = " ".join(text.split())
    if not text:
        return NameRefusal.EMPTY
    if _has_link(text):
        return NameRefusal.LINK
    if any(character not in ALLOWED_CHARACTERS for character in text):
        return NameRefusal.BAD_CHARS
    profile = detect_script(text)
    if not (profile.latin_letters or profile.cyrillic_letters):
        # Only spaces, hyphens, periods and marks: nothing a card could greet.
        return NameRefusal.BAD_CHARS
    if len(text) < MIN_NAME_CHARS:
        return NameRefusal.TOO_SHORT
    if len(text) > MAX_NAME_CHARS:
        return NameRefusal.TOO_LONG
    words = text.split(" ")
    if len(words) > MAX_NAME_WORDS:
        return NameRefusal.TOO_MANY_WORDS
    if any(detect_script(word).is_mixed for word in words):
        return NameRefusal.MIXED_SCRIPT
    script: Literal["latn", "cyrl"] = (
        "cyrl" if profile.cyrillic_letters > profile.latin_letters else "latn"
    )
    return CardName(text=text, script=script)


def card_locale_for(ui_language: Language, name: CardName) -> CardLocale:
    """The locale the card is drawn in (§2.5).

    The UI language, with one adjustment for Uzbek: a Cyrillic name on uz_latn draws in
    uz_cyrl, a Latin name on uz_cyrl draws in uz_latn, so the greeting and the name share a
    script. ru and en keep their locale whatever the name's script.
    """
    if ui_language is Language.UZ_LATN:
        return "uz_cyrl" if name.script == "cyrl" else "uz_latn"
    if ui_language is Language.UZ_CYRL:
        return "uz_latn" if name.script == "latn" else "uz_cyrl"
    if ui_language is Language.RU:
        return "ru"
    return "en"


@runtime_checkable
class CardTextModerator(Protocol):
    """Rule 6. A Protocol so an LLM or vendor check can replace the denylist later."""

    async def allows(self, text: str) -> bool:
        """``True`` when ``text`` may be drawn on a card. Must not raise."""
        ...


def _tokens(text: str) -> set[str]:
    folded = strip_marks(text).casefold()
    return {token for token in _TOKEN_SPLIT.split(folded) if token}


def _joined(text: str) -> set[str]:
    """The separator-free spellings: each word with its hyphens and periods removed, and the
    whole text with every separator removed. ``"a-b-c-d"``, ``"a.b.c.d"`` and ``"a b c d"``
    all yield ``"abcd"``, so spelling a listed word out with separators does not hide it."""
    folded = strip_marks(text).casefold()
    joined = {_TOKEN_SPLIT.sub("", word) for word in folded.split(" ")}
    joined.add(_TOKEN_SPLIT.sub("", folded))
    return {token for token in joined if token}


def _variants(text: str) -> set[str]:
    """``text``'s tokens in its own script and romanised both ways (Uzbek and Russian tables)."""
    tokens = _tokens(text)
    tokens |= _tokens(cyrillic_to_latin(text, language=Language.UZ_CYRL))
    tokens |= _tokens(cyrillic_to_latin(text, language=Language.RU))
    return tokens


def _checked_variants(text: str) -> set[str]:
    """What :meth:`DenylistModerator.allows` compares: the tokens and the joined spellings,
    each in its own script and romanised both ways."""
    spellings = (
        text,
        cyrillic_to_latin(text, language=Language.UZ_CYRL),
        cyrillic_to_latin(text, language=Language.RU),
    )
    checked: set[str] = set()
    for spelling in spellings:
        checked |= _tokens(spelling) | _joined(spelling)
    return checked


def _read_denylist() -> tuple[str, ...]:
    """The shipped list's entries. Read through ``importlib.resources``, never the CWD."""
    raw = (resources.files("bayram.cards") / DENYLIST_RESOURCE).read_text(encoding="utf-8")
    entries: list[str] = []
    for line in raw.splitlines():
        entry = line.split("#", 1)[0].strip()
        if entry:
            entries.append(entry)
    return tuple(entries)


class DenylistModerator:
    """Whole-token denylist (rule 6).

    The text is casefolded, marks stripped and split on space/hyphen/period; each token is
    compared against the list, and so are the separator-free spellings (each word with its
    hyphens and periods removed, and the whole text joined), so ``"a-b-c-d"`` cannot smuggle a
    listed ``"abcd"`` past it. Tokens, not substrings, so a real name that merely contains a
    listed word is not refused. Both the text and its romanisation are checked, and every
    entry is stored romanised too, so a word cannot pass by being typed in the other script.

    The list is read ONCE, here, at construction (process start), never per call.
    """

    __slots__ = ("_denied",)

    def __init__(self, entries: Iterable[str] | None = None) -> None:
        source = _read_denylist() if entries is None else tuple(entries)
        denied: set[str] = set()
        for entry in source:
            normalised = normalize_input(entry)
            if len(_tokens(normalised)) != 1:
                continue  # one word per entry: a phrase would deny each of its words alone
            denied |= _variants(normalised)
        self._denied: frozenset[str] = frozenset(denied)

    async def allows(self, text: str) -> bool:
        return not (_checked_variants(text) & self._denied)
