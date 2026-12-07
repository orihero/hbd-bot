"""Lyrics: writing a lyric for a draft under both spend caps, and the paste-your-own path.

WEB_AND_MINI_APP_BUILD_PLAN §4.1, R1 item 4. Channel-neutral: no aiogram, nothing under
``bayram.bot``. The bot's lyric step and the web/Mini App ``/api/lyrics`` call
:class:`LyricService`; what differs between them is only the injected
:class:`BudgetGapPolicy` — the bot fails OPEN on an unreadable counter as it always has, the
web fails CLOSED.

:mod:`bayram.app.lyrics.own` (the paste-your-own parser) is deliberately NOT re-exported
here, for the reason ``bayram.app.drafts`` gives: it reaches ``bayram.pipeline``, whose
package ``__init__`` loads the worker, audio and DB stack.
"""

from __future__ import annotations

from bayram.app.lyrics.service import (
    FAIL_CLOSED,
    FAIL_OPEN,
    MAX_LYRIC_WRITES,
    Admitted,
    BudgetGap,
    BudgetGapPolicy,
    BudgetSpent,
    BudgetUnavailable,
    CapReached,
    FailClosed,
    FailOpen,
    LyricService,
    LyricWriteOutcome,
    LyricWriter,
    NoBrief,
    NoRecipient,
    OwnLyricsDraft,
    Written,
)

__all__ = [
    "FAIL_CLOSED",
    "FAIL_OPEN",
    "MAX_LYRIC_WRITES",
    "Admitted",
    "BudgetGap",
    "BudgetGapPolicy",
    "BudgetSpent",
    "BudgetUnavailable",
    "CapReached",
    "FailClosed",
    "FailOpen",
    "LyricService",
    "LyricWriteOutcome",
    "LyricWriter",
    "NoBrief",
    "NoRecipient",
    "OwnLyricsDraft",
    "Written",
]
