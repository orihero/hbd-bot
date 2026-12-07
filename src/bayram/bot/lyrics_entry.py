"""Re-export shim. The paste-your-own lyric parser moved to ``bayram.app.drafts.own_lyrics``.

WEB_AND_MINI_APP_BUILD_PLAN §4.1: the parser is channel-neutral, so it lives in the
application layer where the web surface can reach it. This module keeps the old import path
working; new code imports from ``bayram.app.drafts``.
"""

from __future__ import annotations

from bayram.app.drafts.own_lyrics import (
    LYRICS_TOO_LONG_KEY,
    LYRICS_TOO_SHORT_KEY,
    MAX_LYRIC_CHARS,
    MIN_LYRIC_CHARS,
    parse_typed_lyrics,
)

__all__ = [
    "parse_typed_lyrics",
    "MIN_LYRIC_CHARS",
    "MAX_LYRIC_CHARS",
    "LYRICS_TOO_SHORT_KEY",
    "LYRICS_TOO_LONG_KEY",
]
