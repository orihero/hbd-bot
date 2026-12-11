"""The paste-your-own lyric path, as the lyrics package names it.

WEB_AND_MINI_APP_BUILD_PLAN §4.1, R1 item 4. The parser itself moved to
``bayram.app.drafts.own_lyrics`` in item 1 (it is one of the draft's three typed answers) and
stays there; this module is its home under ``bayram.app.lyrics`` so the web ``/api/lyrics``
router can import "everything about lyrics" from one package. One implementation, two names —
``bayram.bot.lyrics_entry`` is the third, for the bot's existing imports.

Importing this module loads ``bayram.pipeline`` (``lyric_shape`` is the one place that decides
what a well-formed lyric looks like), which is why the package ``__init__`` does not.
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
    "LYRICS_TOO_LONG_KEY",
    "LYRICS_TOO_SHORT_KEY",
    "MAX_LYRIC_CHARS",
    "MIN_LYRIC_CHARS",
    "parse_typed_lyrics",
]
