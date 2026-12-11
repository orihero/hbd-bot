"""The name-video template catalogue: product data only (NEW_YEAR_NAME_VIDEO_SPEC §2.3).

Engine facts (version, languages, photo slot) come from the host offer (§2.5), never from here.
**A new template is one** :class:`TemplateEntry`: titles per UI locale, carousel order, where
the CTA band sits, the ``sendVideo`` captions and the preview sample names. A template the
engine has but this catalogue lacks is simply not offered.

**Light module** (§2.1): stdlib and ``bayram.cta.copy`` only.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from bayram.cta.copy import CtaPosition

__all__ = [
    "CATALOGUE",
    "DEFAULT_CAPTIONS",
    "TEMPLATE_ID_PATTERN",
    "UI_LOCALES",
    "VIDEO_LANG_PATTERN",
    "CtaPosition",
    "TemplateEntry",
    "caption_for",
    "entry",
]

#: Fits callback data; identical to ``render_spec.TEMPLATE_ID_RE``.
TEMPLATE_ID_PATTERN: Final = re.compile(r"^[a-z][a-z0-9_]{1,23}$")
#: Engine language codes.
VIDEO_LANG_PATTERN: Final = re.compile(r"^[a-z]{2}$")
UI_LOCALES: Final[tuple[str, ...]] = ("uz_latn", "uz_cyrl", "ru", "en")


@dataclass(frozen=True, slots=True)
class TemplateEntry:
    #: The engine's ``Template.id``.
    id: str
    #: Carousel/gallery position, 1-based.
    order: int
    #: Exactly ``uz_latn``, ``uz_cyrl``, ``ru``, ``en``.
    titles: Mapping[str, str]
    #: Per VIDEO language (``uz``, ``ru``); each contains ``{name}`` exactly once.
    captions: Mapping[str, str]
    #: Where the CTA band sits on THIS template (§2.6).
    cta_position: CtaPosition
    #: Per video language: the name drawn on the preview.
    sample_names: Mapping[str, str]
    #: Where the GALLERY poster is taken, as a fraction of the preview's duration (§2.7): a
    #: frame from the template's own main scene, so the six tiles look different before they
    #: play. (The end card — the sample name on the same closing frame — made all six alike.)
    poster_at: float = 0.25


def _m(**items: str) -> Mapping[str, str]:
    return MappingProxyType(dict(items))


_SAMPLES: Final[Mapping[str, str]] = _m(uz="Kamola", ru="Камила")

CATALOGUE: Final[tuple[TemplateEntry, ...]] = (
    TemplateEntry(
        id="qorbobo",
        order=1,
        titles=_m(
            uz_latn="Qorboboning oltin daftari",
            uz_cyrl="Қорбобонинг олтин дафтари",
            ru="Золотая книга Деда Мороза",
            en="Grandfather Frost's golden book",
        ),
        captions=_m(
            uz="Qorbobodan tabrik! 🎅 {name}, bu video — senga!",
            ru="Поздравление от Деда Мороза! 🎅 {name}, это видео — тебе!",
        ),
        cta_position="bottom",
        sample_names=_SAMPLES,
    ),
    TemplateEntry(
        id="qorqiz",
        order=2,
        titles=_m(
            uz_latn="Ayozli deraza",
            uz_cyrl="Аёзли дераза",
            ru="Морозное окно",
            en="The frosted window",
        ),
        captions=_m(
            uz="Qorqizdan tabrik ❄️ {name}, bu video — sizga!",
            ru="Поздравление от Снегурочки ❄️ {name}, это видео — вам!",
        ),
        cta_position="bottom",
        sample_names=_SAMPLES,
    ),
    TemplateEntry(
        id="bughujon",
        order=3,
        titles=_m(
            uz_latn="Bugʻujonning birinchi parvozi",
            uz_cyrl="Буғужоннинг биринчи парвози",
            ru="Первый полёт оленёнка",
            en="Bugʻujon's first flight",
        ),
        captions=_m(
            uz="Bugʻujondan tabrik! 🦌 {name}, osmonga qara!",
            ru="Поздравление от оленёнка! 🦌 {name}, посмотри на небо!",
        ),
        cta_position="bottom",
        sample_names=_SAMPLES,
    ),
    TemplateEntry(
        id="chaqqon",
        order=4,
        titles=_m(
            uz_latn="Chaqqon va yoʻqolgan yorliq",
            uz_cyrl="Чаққон ва йўқолган ёрлиқ",
            ru="Шустрик и потерянная бирка",
            en="Chaqqon and the lost gift tag",
        ),
        captions=_m(
            uz="Chaqqondan tabrik! 🎁 {name}, sovgʻang topildi!",
            ru="Поздравление от Шустрика! 🎁 {name}, твой подарок нашёлся!",
        ),
        cta_position="bottom",
        sample_names=_SAMPLES,
    ),
    TemplateEntry(
        id="yarim_tun",
        order=5,
        titles=_m(
            uz_latn="Yarim tun: osmondagi ism",
            uz_cyrl="Ярим тун: осмондаги исм",
            ru="Полночь: имя в небе",
            en="Midnight: your name in the sky",
        ),
        captions=_m(
            uz="{name}, Yangi yilingiz muborak boʻlsin! 🎆",
            ru="{name}, с Новым годом! 🎆",
        ),
        cta_position="bottom",
        sample_names=_SAMPLES,
        # A quarter in is the bare night sky; the opening countdown over the house reads best.
        poster_at=0.06,
    ),
    TemplateEntry(
        id="mahalla",
        order=6,
        titles=_m(
            uz_latn="Mahalla radiosi",
            uz_cyrl="Маҳалла радиоси",
            ru="Радио махалли",
            en="Mahalla radio",
        ),
        captions=_m(
            uz="Diqqat, eʼlon! 📢 {name}, bu tabrik — sizga!",
            ru="Внимание, объявление! 📢 {name}, это поздравление — вам!",
        ),
        cta_position="bottom",
        sample_names=_SAMPLES,
    ),
)

#: For a video language a template's own captions lack.
DEFAULT_CAPTIONS: Final[Mapping[str, str]] = _m(
    uz="{name}, Yangi yilingiz muborak boʻlsin! 🎄",
    ru="{name}, с Новым годом! 🎄",
)

_BY_ID: Final[Mapping[str, TemplateEntry]] = MappingProxyType({e.id: e for e in CATALOGUE})


def entry(template_id: str) -> TemplateEntry | None:
    """The catalogue entry for ``template_id``, or ``None`` (also for a malformed id)."""
    if TEMPLATE_ID_PATTERN.fullmatch(template_id) is None:
        return None
    return _BY_ID.get(template_id)


def caption_for(template: TemplateEntry, lang: str) -> str:
    """The caption template (with ``{name}``) for a video in ``lang``."""
    return template.captions.get(lang) or DEFAULT_CAPTIONS.get(lang) or DEFAULT_CAPTIONS["uz"]
