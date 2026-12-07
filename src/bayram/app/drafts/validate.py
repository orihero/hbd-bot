"""The note about the recipient: typed text in, an answer that may be sung, or a reason it may not.

Extracted from the bot's note handler (``bayram.bot.handlers.questions.handle_note``,
WEB_AND_MINI_APP_BUILD_PLAN §4.1) so the web wizard applies the same two rules. What lands
in ``WizardDraft.note`` is a fact we claim to know about a real person, and the lyric writer
turns it into a line that is sung to them — so text that is not an answer must never get in.

Two rejections, kept apart because a surface answers them differently:

* :attr:`NoteRejection.NOT_AN_ANSWER` — command-shaped text (``/help`` typed at the note
  step was once stored and sung back to somebody's mother) or text the surface itself put
  on the screen (a persistent menu label, which Telegram delivers as an ordinary message).
  The bot re-shows the question rather than replying.
* :attr:`NoteRejection.TOO_LONG` — longer than ``Brief.note`` allows. The customer is told
  the limit (:data:`NOTE_TOO_LONG_KEY`, ``{limit}``).

Pure: no I/O, no logging. The caller logs, because only it knows which surface it is.
"""

from __future__ import annotations

from collections.abc import Callable
from enum import StrEnum
from typing import Final

from bayram.app.drafts.model import MAX_NOTE_CHARS
from bayram.contracts import Result, err, ok
from bayram.errors import ValidationError

__all__ = [
    "validate_note",
    "NoteRejection",
    "NOTE_TOO_LONG_KEY",
    "COMMAND_PREFIX",
]

#: What every Telegram command starts with. ``bayram.bot.handlers.common.COMMAND_PREFIX`` is
#: the same character (a test pins the two together).
COMMAND_PREFIX: Final[str] = "/"

#: The message a too-long note is answered with; interpolates ``{limit}``.
NOTE_TOO_LONG_KEY: Final[str] = "wizard.note.too_long"


class NoteRejection(StrEnum):
    """Why a typed note was not accepted. Carried as ``context["reason"]`` on the error."""

    NOT_AN_ANSWER = "not_an_answer"
    TOO_LONG = "too_long"


def _never_reserved(_text: str) -> bool:
    return False


def validate_note(
    text: str | None,
    *,
    is_reserved: Callable[[str], bool] = _never_reserved,
) -> Result[str]:
    """The stripped note, or an ``Err`` whose context ``reason`` is a :class:`NoteRejection`.

    ``is_reserved`` answers "did this surface put that text on the screen itself?" — the bot
    passes ``handlers.common.is_menu_label``; a surface with no free-text-shaped buttons
    passes nothing. It is checked on the STRIPPED text, as the bot always has.

    An empty note is a valid answer (the field defaults to ``""``); skipping is the
    surface's own button, not a validation outcome.
    """
    note = (text or "").strip()
    if note.startswith(COMMAND_PREFIX) or is_reserved(note):
        return err(
            ValidationError(
                "command- or menu-shaped text is not a note",
                context={"reason": NoteRejection.NOT_AN_ANSWER.value, "length": len(note)},
            )
        )
    if len(note) > MAX_NOTE_CHARS:
        return err(
            ValidationError(
                "note rejected: too long",
                user_message_key=NOTE_TOO_LONG_KEY,
                context={
                    "reason": NoteRejection.TOO_LONG.value,
                    "length": len(note),
                    "limit": MAX_NOTE_CHARS,
                },
            )
        )
    return ok(note)
