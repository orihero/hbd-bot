"""The 26 New Year card styles: pure data (NEW_YEAR_CARDS_SPEC §2.2).

The catalogue is the single source of every style's id, position and title for all three
surfaces. The bot reads titles straight from here (not through ``translate``) and the web API
returns them (§5.2), so no locale file duplicates them.

**Light module** (§2.1): stdlib only. The webapi imports it.

The style id, not an index, is what crosses every boundary (callback data, API bodies, the
database row), so reordering ``order`` can never make "Pick" choose a card other than the one
shown. ``s12``, ``s22`` and ``s26`` were dropped by the owner (§1.5) and must appear nowhere.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final, Literal, NewType

__all__ = [
    "CARD_LOCALES",
    "CATALOGUE",
    "EXCLUDED_STYLE_IDS",
    "PREVIEW_VERSION",
    "RENDERER_VERSION",
    "STYLE_IDS",
    "STYLE_ID_PATTERN",
    "CardLocale",
    "CardStyle",
    "StyleId",
    "neighbours",
    "preview_filename",
    "style",
]

#: ``"s01"`` … ``"s29"``: three characters, so it fits callback data with room to spare.
StyleId = NewType("StyleId", str)

#: The one format check for a style id, in code (§3.1: the database CHECK is only a length).
STYLE_ID_PATTERN: Final = re.compile(r"^s[0-9]{2}$")

#: Bump and the preview filenames change, which is what makes their URLs safe to cache
#: forever (``immutable``, §5.3).
PREVIEW_VERSION: Final[int] = 1

#: Bump on ANY visual change to a recipe: it is part of the render hash (§2.9), so every
#: cached personalised card is re-rendered rather than served stale. 2: the Bayram CTA band
#: (NEW_YEAR_NAME_VIDEO_SPEC §2.6; pinned together with ``bayram.cta.copy.CTA_REVISION``).
RENDERER_VERSION: Final[int] = 2

#: The locale a card is DRAWN in. Matches ``bayram.contracts.Language``'s four values, but is a
#: separate type because the card locale and the customer's UI language can differ (§2.5).
type CardLocale = Literal["uz_latn", "uz_cyrl", "ru", "en"]

#: Every card locale, in catalogue-file order (en is not first here: Uzbek is the product).
CARD_LOCALES: Final[tuple[CardLocale, ...]] = ("uz_latn", "uz_cyrl", "ru", "en")

#: Dropped by the owner (§1.5). A test pins that none of them appears anywhere.
EXCLUDED_STYLE_IDS: Final[frozenset[str]] = frozenset({"s12", "s22", "s26"})


@dataclass(frozen=True, slots=True)
class CardStyle:
    """One style, as every surface sees it."""

    #: ``"s07"``.
    id: StyleId
    #: ``"s07_gold_writeon"``: the prototype recipe name.
    slug: str
    #: Carousel and gallery position, 1-based.
    order: int
    #: Keys exactly :data:`CARD_LOCALES`.
    titles: Mapping[str, str]
    #: Font ids the recipe draws with (the glyph-coverage test reads these, §2.5).
    faces: tuple[str, ...]
    #: Background ids the recipe reads (§2.7); ``()`` for the flat-colour styles.
    backgrounds: tuple[str, ...]
    #: The name drawn on the generic preview (uz_latn, U+02BB where needed).
    sample_name: str


def _style(
    order: int,
    style_id: str,
    slug: str,
    titles: tuple[str, str, str, str],
    *,
    faces: tuple[str, ...],
    backgrounds: tuple[str, ...],
    sample_name: str,
) -> CardStyle:
    return CardStyle(
        id=StyleId(style_id),
        slug=slug,
        order=order,
        titles=MappingProxyType(dict(zip(CARD_LOCALES, titles, strict=True))),
        faces=faces,
        backgrounds=backgrounds,
        sample_name=sample_name,
    )


# Faces and backgrounds are read off the prototype (ny.py) recipe bodies. ``s01`` and ``s13``
# draw two backgrounds, ``s16`` and ``s29`` a flat colour: 26 background files in all (§2.7).
_STYLES: Final[tuple[CardStyle, ...]] = (
    _style(
        1,
        "s01",
        "s01_photo_card",
        ("Bayram dasturxoni", "Байрам дастурхони", "Праздничный стол", "Festive table"),
        faces=("montserrat", "cormorant-garamond"),
        backgrounds=("01_photo_paper", "01_photo_pic"),
        sample_name="Dilnoza",
    ),
    _style(
        2,
        "s02",
        "s02_cinematic_winter",
        ("Qishki oqshom", "Қишки оқшом", "Зимний вечер", "Winter evening"),
        faces=("montserrat", "playfair"),
        backgrounds=("02_winter_street",),
        sample_name="Gʻayrat aka",
    ),
    _style(
        3,
        "s03",
        "s03_retro_tashkent",
        ("Retro Toshkent", "Ретро Тошкент", "Ретро Ташкент", "Retro Tashkent"),
        faces=("eb-garamond", "oswald"),
        backgrounds=("03_retro_tashkent",),
        sample_name="Nodira",
    ),
    _style(
        4,
        "s04",
        "s04_gold_fireworks",
        ("Oltin mushak", "Олтин мушак", "Золотой салют", "Golden fireworks"),
        faces=("playfair",),
        backgrounds=("04_fireworks_skyline",),
        sample_name="Kamola",
    ),
    _style(
        5,
        "s05",
        "s05_black_gold",
        ("Qora va oltin", "Қора ва олтин", "Чёрное золото", "Black and gold"),
        faces=("montserrat", "cormorant-garamond", "playfair"),
        backgrounds=("05_black_gold",),
        sample_name="Shahzoda",
    ),
    _style(
        6,
        "s06",
        "s06_rollover",
        ("Yil almashuvi", "Йил алмашуви", "Смена года", "Year rollover"),
        faces=("montserrat", "playfair", "oswald"),
        backgrounds=("06_navy_texture",),
        sample_name="Bobur",
    ),
    _style(
        7,
        "s07",
        "s07_gold_writeon",
        ("Oltin yozuv", "Олтин ёзув", "Золотая надпись", "Golden script"),
        faces=("montserrat", "pacifico"),
        backgrounds=("07_gold_bokeh",),
        sample_name="Dilnoza",
    ),
    _style(
        8,
        "s08",
        "s08_disco",
        ("Disko", "Диско", "Диско", "Disco"),
        faces=("montserrat", "playfair"),
        backgrounds=("08_disco_ball",),
        sample_name="Malika",
    ),
    _style(
        9,
        "s09",
        "s09_evergreen",
        ("Archa va mandarin", "Арча ва мандарин", "Хвоя и мандарины", "Fir and tangerines"),
        faces=("cormorant-garamond",),
        backgrounds=("09_evergreen",),
        sample_name="Hilola opa",
    ),
    _style(
        10,
        "s10",
        "s10_humour",
        ("2027-yil rejalari", "2027 йил режалари", "Планы на 2027", "Plans for 2027"),
        faces=("montserrat", "playfair", "caveat"),
        backgrounds=("10_humour_snow",),
        sample_name="Jasur",
    ),
    _style(
        11,
        "s11",
        "s11_cheeky_illustration",
        ("1-yanvar rejasi", "1-январ режаси", "План на 1 января", "January 1st plan"),
        faces=("montserrat", "playfair"),
        backgrounds=("11_cheeky_illustration",),
        sample_name="Sardor",
    ),
    _style(
        12,
        "s13",
        "s13_year_vs_year",
        ("2026 / 2027", "2026 / 2027", "2026 / 2027", "2026 / 2027"),
        faces=("montserrat", "oswald", "caveat"),
        backgrounds=("13_split_winter", "13_split_spring"),
        sample_name="Nilufar",
    ),
    _style(
        13,
        "s14",
        "s14_chrome_2027",
        ("Ayozli 2027", "Аёзли 2027", "Морозный 2027", "Frosted 2027"),
        faces=("montserrat", "playfair", "oswald"),
        backgrounds=("14_frost_ornaments",),
        sample_name="Oʻlmasoy",
    ),
    _style(
        14,
        "s15",
        "s15_editorial_goat",
        ("Echki yili", "Эчки йили", "Год Козы", "Year of the Goat"),
        faces=("montserrat", "playfair"),
        backgrounds=("15_goat_linocut",),
        sample_name="Kamola",
    ),
    _style(
        15,
        "s16",
        "s16_kinetic_type",
        ("Harakatdagi yozuv", "Ҳаракатдаги ёзув", "Живой шрифт", "Kinetic type"),
        faces=("playfair", "oswald"),
        backgrounds=(),
        sample_name="Otabek aka",
    ),
    _style(
        16,
        "s17",
        "s17_fire_goat",
        ("Olovli echki", "Оловли эчки", "Огненная Коза", "Fire Goat"),
        faces=("montserrat", "cormorant-garamond"),
        backgrounds=("17_fire_goat",),
        sample_name="Gʻayrat aka",
    ),
    _style(
        17,
        "s18",
        "s18_cozy_window",
        ("Iliq deraza", "Илиқ дераза", "Уютное окно", "Cozy window"),
        faces=("lora", "caveat"),
        backgrounds=("18_cozy_window",),
        sample_name="Azizlarim",
    ),
    _style(
        18,
        "s19",
        "s19_frosty",
        ("Qirov", "Қиров", "Иней", "Frost"),
        faces=("raleway",),
        backgrounds=("19_frosty_blue",),
        sample_name="Shahzoda",
    ),
    _style(
        19,
        "s20",
        "s20_tea_toast",
        ("Choy ustida tilak", "Чой устида тилак", "Тост за чаем", "Tea toast"),
        faces=("lora", "playfair"),
        backgrounds=("20_tea_toast",),
        sample_name="Bobur",
    ),
    _style(
        20,
        "s21",
        "s21_glass_ornament",
        ("Shisha oʻyinchoq", "Шиша ўйинчоқ", "Стеклянный шар", "Glass ornament"),
        faces=("montserrat", "playfair"),
        backgrounds=("21_glass_ornament",),
        sample_name="Dilnoza",
    ),
    _style(
        21,
        "s23",
        "s23_handdrawn",
        ("Qoʻlda chizilgan", "Қўлда чизилган", "Нарисовано от руки", "Hand-drawn"),
        faces=("caveat",),
        backgrounds=("23_handdrawn",),
        sample_name="Ustozim",
    ),
    _style(
        22,
        "s24",
        "s24_stamp",
        ("Pochta markasi", "Почта маркаси", "Почтовая марка", "Postage stamp"),
        faces=("montserrat", "lora", "playfair", "oswald"),
        backgrounds=("24_stamp",),
        sample_name="Otabek aka",
    ),
    _style(
        23,
        "s25",
        "s25_art_deco",
        ("Ar-deko", "Ар-деко", "Ар-деко", "Art deco"),
        faces=("montserrat", "cormorant-garamond", "playfair"),
        backgrounds=("25_art_deco",),
        sample_name="Malika",
    ),
    _style(
        24,
        "s27",
        "s27_sparkler",
        ("Bengal olovi", "Бенгал олови", "Бенгальский огонь", "Sparkler"),
        faces=("montserrat", "pacifico"),
        backgrounds=("27_sparkler_night",),
        sample_name="Dilnoza",
    ),
    _style(
        25,
        "s28",
        "s28_snow_globe",
        ("Qorli shar", "Қорли шар", "Снежный шар", "Snow globe"),
        faces=("playfair", "caveat"),
        backgrounds=("28_snow_globe",),
        sample_name="Kamola",
    ),
    _style(
        26,
        "s29",
        "s29_wrapped",
        ("2027 sizniki", "2027 сизники", "2027 — ваш", "2027 is yours"),
        faces=("montserrat", "playfair", "oswald"),
        backgrounds=(),
        sample_name="Sardor",
    ),
)

#: Every style, sorted by ``order``. The owner reorders by editing ``order`` above.
CATALOGUE: Final[tuple[CardStyle, ...]] = tuple(sorted(_STYLES, key=lambda s: s.order))

#: The ids, in catalogue order.
STYLE_IDS: Final[tuple[StyleId, ...]] = tuple(s.id for s in CATALOGUE)

_BY_ID: Final[Mapping[str, CardStyle]] = MappingProxyType({s.id: s for s in CATALOGUE})


def style(style_id: str) -> CardStyle | None:
    """The style for ``style_id``, or ``None`` for a malformed, unknown or retired id.

    Applies :data:`STYLE_ID_PATTERN` first, so this is the one lookup every caller (bot
    callback, web body, worker row) can hand untrusted input to.
    """
    if not isinstance(style_id, str) or STYLE_ID_PATTERN.fullmatch(style_id) is None:
        return None
    return _BY_ID.get(style_id)


def neighbours(style_id: StyleId) -> tuple[StyleId, StyleId]:
    """``(previous, next)`` in catalogue order, wrapping around at both ends.

    An unknown id is treated as sitting before the first style, so its neighbours are the
    last and the first: the carousel redraws from the start rather than failing.
    """
    ids = STYLE_IDS
    try:
        index = ids.index(style_id)
    except ValueError:
        return ids[-1], ids[0]
    return ids[index - 1], ids[(index + 1) % len(ids)]


def preview_filename(style_id: StyleId, ext: Literal["mp4", "jpg"]) -> str:
    """``"s07-v1.mp4"``: the versioned, immutable preview file name (§2.7, §5.3)."""
    return f"{style_id}-v{PREVIEW_VERSION}.{ext}"
