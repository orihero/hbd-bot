"""Re-export shim. The name step moved to ``bayram.app.drafts.name``.

WEB_AND_MINI_APP_BUILD_PLAN §4.1: the resolver adapter is channel-neutral, so it lives in the
application layer where the web surface can reach it. This module keeps the old import path
working; new code imports from ``bayram.app.drafts``.
"""

from __future__ import annotations

from bayram.app.drafts.name import (
    NAME_INVALID_KEY,
    NAME_TOO_LONG_KEY,
    NAME_TOO_MANY_WORDS_KEY,
    NAME_UNRESOLVED_KEY,
    resolve_typed_name,
)

__all__ = [
    "resolve_typed_name",
    "NAME_INVALID_KEY",
    "NAME_TOO_LONG_KEY",
    "NAME_TOO_MANY_WORDS_KEY",
    "NAME_UNRESOLVED_KEY",
]
