"""The answers the wizard offers, in the order every surface draws them.

WEB_AND_MINI_APP_BUILD_PLAN §4.1. The bot's keyboards and the web catalog
(``GET /api/catalog``) read these, so a choice cannot be offered on one surface and missing on
the other. Pure values.
"""

from __future__ import annotations

from typing import Final

from bayram.contracts import OFFERED_OCCASIONS, Genre, VoiceGender

__all__ = ["OFFERED_GENRES", "OFFERED_OCCASIONS", "VOCAL_GENDER_CHOICES"]

# ``OFFERED_OCCASIONS`` is the contracts tuple, re-exported: a retired occasion (the legacy
# ``Occasion.TEACHERS_DAY``) is never in it.

#: Every genre, in declaration order — the bot's genre keyboard draws ``Genre`` the same way.
OFFERED_GENRES: Final[tuple[Genre, ...]] = tuple(Genre)

#: Vocal options offered in the wizard. ``ANY`` is deliberately last: it is the escape
#: hatch, not the default. Moved here from ``bayram.bot.keyboards``, which re-exports it.
VOCAL_GENDER_CHOICES: Final[tuple[VoiceGender, ...]] = (
    VoiceGender.FEMALE,
    VoiceGender.MALE,
    VoiceGender.DUET,
    VoiceGender.ANY,
)
