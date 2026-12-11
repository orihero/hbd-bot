"""Greeting text drawn on the cards, per card locale: pure data (NEW_YEAR_CARDS_SPEC §2.3).

**Names are never inflected or gendered.** There is no ``-ga``/``-ka`` suffix and no
«Дорогой/Дорогая»: the name always stands alone, or in the vocative after a comma. In uz_latn
every oʻ/gʻ is U+02BB, pinned by a test.

Spaced capitals are the RECIPE's job (``text_mask(..., tracking=…)`` on ``str.upper()`` of a
slot). Never put literal spaces between letters here.

``{name}`` and ``{sender}`` are the only placeholders. They are filled with
:func:`fill`, a plain replace and not ``str.format``, so a template can never be made to read
an attribute and a brace in future copy cannot raise.

``|`` separates list items (:func:`extra_items`). The uz_cyrl and ru copy has **not** been
read by a native speaker yet (§9 Q1).

**Light module** (§2.1): stdlib plus :mod:`bayram.cards.catalogue`.
"""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from bayram.cards.catalogue import CARD_LOCALES, CardLocale

__all__ = [
    "EXTRAS",
    "LIST_SEPARATOR",
    "NAME_PLACEHOLDER",
    "SENDER_PLACEHOLDER",
    "SHARED",
    "SHARED_SLOTS",
    "extra",
    "extra_items",
    "fill",
    "shared",
]

NAME_PLACEHOLDER: Final[str] = "{name}"
SENDER_PLACEHOLDER: Final[str] = "{sender}"
LIST_SEPARATOR: Final[str] = "|"

#: The slots every locale carries.
SHARED_SLOTS: Final[tuple[str, ...]] = ("greeting", "greeting_to", "greeting_lines", "signature")


def _freeze(table: dict[str, dict[str, str]]) -> Mapping[str, Mapping[str, str]]:
    return MappingProxyType({key: MappingProxyType(value) for key, value in table.items()})


#: ``SHARED[locale][slot]``.
SHARED: Final[Mapping[str, Mapping[str, str]]] = _freeze(
    {
        "uz_latn": {
            "greeting": "Yangi yilingiz muborak!",
            "greeting_to": "Yangi yilingiz muborak, {name}!",
            "greeting_lines": "Yangi yilingiz\nmuborak!",
            "signature": "— {sender}",
        },
        "uz_cyrl": {
            "greeting": "Янги йилингиз муборак!",
            "greeting_to": "Янги йилингиз муборак, {name}!",
            "greeting_lines": "Янги йилингиз\nмуборак!",
            "signature": "— {sender}",
        },
        "ru": {
            "greeting": "С Новым годом!",
            "greeting_to": "С Новым годом, {name}!",
            "greeting_lines": "С Новым\nгодом!",
            "signature": "— {sender}",
        },
        "en": {
            "greeting": "Happy New Year!",
            "greeting_to": "Happy New Year, {name}!",
            "greeting_lines": "Happy\nNew Year!",
            "signature": "— {sender}",
        },
    }
)


def _per_locale(uz_latn: str, uz_cyrl: str, ru: str, en: str) -> Mapping[str, str]:
    return MappingProxyType(dict(zip(CARD_LOCALES, (uz_latn, uz_cyrl, ru, en), strict=True)))


def _extras(
    rows: dict[str, dict[str, Mapping[str, str]]],
) -> Mapping[str, Mapping[str, Mapping[str, str]]]:
    """Turn ``{style: {key: {locale: text}}}`` (how §2.3 is written) into
    ``{style: {locale: {key: text}}}`` (how a recipe reads it)."""
    out: dict[str, Mapping[str, Mapping[str, str]]] = {}
    for style_id, by_key in rows.items():
        by_locale: dict[str, dict[str, str]] = {locale: {} for locale in CARD_LOCALES}
        for key, texts in by_key.items():
            for locale in CARD_LOCALES:
                by_locale[locale][key] = texts[locale]
        out[style_id] = _freeze(by_locale)
    return MappingProxyType(out)


#: ``EXTRAS[style_id][locale][key]``. A style not listed uses only the shared slots.
EXTRAS: Final[Mapping[str, Mapping[str, Mapping[str, str]]]] = _extras(
    {
        "s03": {
            "years": _per_locale("1977 → 2027", "1977 → 2027", "1977 → 2027", "1977 → 2027"),
        },
        "s08": {
            "hero": _per_locale("Yangi\nyil!", "Янги\nйил!", "Новый\nгод!", "New\nYear!"),
            "line": _per_locale(
                "{name}, 2027 — seniki!",
                "{name}, 2027 — сеники!",
                "{name}, 2027 — твой!",
                "{name}, 2027 is yours!",
            ),
        },
        "s10": {
            "l1": _per_locale(
                "2027-yilda barcha rejalaringiz\namalga oshsin.",
                "2027 йилда барча режаларингиз\nамалга ошсин.",
                "Пусть в 2027 году сбудутся\nвсе ваши планы.",
                "May all your plans\nfor 2027 come true.",
            ),
            "l2": _per_locale(
                "Hech boʻlmasa — yarmi.",
                "Ҳеч бўлмаса — ярми.",
                "Ну хотя бы половина.",
                "Well, at least half.",
            ),
        },
        "s11": {
            "l1": _per_locale(
                "1-YANVAR REJASI:",
                "1-ЯНВАР РЕЖАСИ:",
                "ПЛАН НА 1 ЯНВАРЯ:",
                "PLAN FOR JANUARY 1:",
            ),
            "l2": _per_locale(
                "plov, mandarin\nva uyqu.",
                "палов, мандарин\nва уйқу.",
                "плов, мандарины\nи сон.",
                "plov, tangerines\nand sleep.",
            ),
        },
        "s13": {
            "old": _per_locale("rejalar", "режалар", "планы", "plans"),
            "new": _per_locale("natijalar", "натижалар", "итоги", "results"),
        },
        "s15": {
            "kicker": _per_locale("ECHKI YILI", "ЭЧКИ ЙИЛИ", "ГОД КОЗЫ", "YEAR OF THE GOAT"),
        },
        "s16": {
            "words": _per_locale(
                "YANGI|YILINGIZ|MUBORAK!",
                "ЯНГИ|ЙИЛИНГИЗ|МУБОРАК!",
                "С|НОВЫМ|ГОДОМ!",
                "HAPPY|NEW|YEAR!",
            ),
        },
        "s17": {
            "kicker": _per_locale(
                "2027 · OLOVLI ECHKI YILI",
                "2027 · ОЛОВЛИ ЭЧКИ ЙИЛИ",
                "2027 · ГОД ОГНЕННОЙ КОЗЫ",
                "2027 · YEAR OF THE FIRE GOAT",
            ),
        },
        "s18": {
            "l1": _per_locale(
                "Xonadoningizga tinchlik,\nqalbingizga iliqlik.",
                "Хонадонингизга тинчлик,\nқалбингизга илиқлик.",
                "Мира вашему дому,\nтепла вашему сердцу.",
                "Peace to your home,\nwarmth to your heart.",
            ),
        },
        "s20": {
            "hero": _per_locale(
                "Yangi yil uchun!", "Янги йил учун!", "За Новый год!", "To the New Year!"
            ),
            "wish": _per_locale(
                "{name}, sizga sogʻlik, baraka\nva shirin choy suhbatlari!",
                "{name}, сизга соғлиқ, барака\nва ширин чой суҳбатлари!",
                "{name}, здоровья, достатка\nи тёплых чаепитий!",
                "{name}, wishing you health, plenty\nand long talks over tea!",
            ),
        },
        "s29": {
            "head": _per_locale("2027 SIZNIKI", "2027 СИЗНИКИ", "2027 — ВАШ", "2027 IS YOURS"),
            "in_head": _per_locale("OLIB OʻTAMIZ", "ОЛИБ ЎТАМИЗ", "БЕРЁМ С СОБОЙ", "TAKING ALONG"),
            "out_head": _per_locale("QOLDIRAMIZ", "ҚОЛДИРАМИЗ", "ОСТАВЛЯЕМ", "LEAVING BEHIND"),
            "ins": _per_locale(
                "oilaviy kechalar|sport|yangi shahar|kitoblar",
                "оилавий кечалар|спорт|янги шаҳар|китоблар",
                "семейные вечера|спорт|новый город|книги",
                "family evenings|sport|a new city|books",
            ),
            "outs": _per_locale(
                "kechikishlar|ortiqcha tashvish|«ertaga»|kechki ovqat 23:00 da",
                "кечикишлар|ортиқча ташвиш|«эртага»|кечки овқат 23:00 да",
                "опоздания|лишние тревоги|«завтра»|ужин в 23:00",
                "being late|needless worry|“tomorrow”|dinner at 11 pm",
            ),
        },
    }
)


def shared(locale: CardLocale, slot: str) -> str:
    """The raw shared template, placeholders unfilled. ``KeyError`` on a bad slot: ours, a bug."""
    return SHARED[locale][slot]


def extra(style_id: str, locale: CardLocale, key: str) -> str:
    """The raw per-style template. ``KeyError`` on a style or key §2.3 does not define."""
    return EXTRAS[style_id][locale][key]


def extra_items(style_id: str, locale: CardLocale, key: str) -> tuple[str, ...]:
    """A ``|``-separated extra as its items: ``s16 words``, ``s29 ins``/``outs``."""
    return tuple(extra(style_id, locale, key).split(LIST_SEPARATOR))


def fill(template: str, *, name: str | None = None, sender: str | None = None) -> str:
    """Put the (already validated, §2.5) names into a template.

    A plain replace, never ``str.format``: see the module docstring. A placeholder whose value
    is not supplied is left as is, which a recipe test will catch on sight.
    """
    out = template
    if name is not None:
        out = out.replace(NAME_PLACEHOLDER, name)
    if sender is not None:
        out = out.replace(SENDER_PLACEHOLDER, sender)
    return out
