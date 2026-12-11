"""The CTA band's words and placement vocabulary (NEW_YEAR_NAME_VIDEO_SPEC §2.6).

**Light module**: stdlib and :mod:`bayram.watermark` only, so the bot, the worker and the
webapi can import it (the name-video cache key includes :data:`CTA_REVISION`) without loading
Pillow.

The handle is the watermark constant, so the band, the song watermark and the engine's end card
can never advertise different bots. The call is formal on purpose: the viewer of a forwarded
video is the *recipient*, often an elder (§9 Q2 keeps the informal wording one edit away).
"""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final, Literal

from bayram.watermark import WATERMARK_HANDLE

__all__ = [
    "CALL",
    "CTA_LOCALES",
    "CTA_REVISION",
    "HANDLE",
    "SITE",
    "CtaLocale",
    "CtaPosition",
    "cta_locale_for_video",
    "second_line",
]

SITE: Final[str] = "bayrambot.uz"
HANDLE: Final[str] = WATERMARK_HANDLE

type CtaPosition = Literal["top", "bottom"]
type CtaLocale = Literal["uz_latn", "uz_cyrl", "ru", "en"]

CTA_LOCALES: Final[tuple[CtaLocale, ...]] = ("uz_latn", "uz_cyrl", "ru", "en")

#: Line 1 of the band (gold, bold). uz_latn would use U+02BB for oʻ/gʻ; none occurs today.
CALL: Final[Mapping[CtaLocale, str]] = MappingProxyType(
    {
        "uz_latn": "Siz ham yuboring!",
        "uz_cyrl": "Сиз ҳам юборинг!",
        "ru": "Отправьте и вы!",
        "en": "Send one too!",
    }
)

#: Bump on ANY change to the band's copy, drawing or geometry. It is part of the name-video
#: cache key (§2.8 step 6), so a wording change or a flipped ``cta_position`` never serves an
#: old band from the shared cache. The cards' cache is keyed by ``RENDERER_VERSION`` instead;
#: a test pins ``(RENDERER_VERSION, CTA_REVISION) == (2, 2)`` so bumping one forces a look at
#: the other.
CTA_REVISION: Final[int] = 2  # 2: the band stays on every frame (overlay loops the image)


def second_line() -> str:
    """Line 2 of the band, the same in every locale: ``"bayrambot.uz  ·  @bayram_uzbot"``."""
    return f"{SITE}  ·  {HANDLE}"


def cta_locale_for_video(lang: str) -> CtaLocale:
    """The band locale for an engine video language: ``"ru"`` stays Russian, else uz_latn."""
    return "ru" if lang == "ru" else "uz_latn"
