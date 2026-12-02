"""``bayram.app.drafts.validate.validate_note``: the two rules that keep non-answers out of a song.

Extracted from the bot's note handler (WEB_AND_MINI_APP_BUILD_PLAN §4.1). The handler's
behaviour is still pinned end to end in the bot suite; these pin the rule itself.
"""

from __future__ import annotations

from bayram.app.drafts import MAX_NOTE_CHARS, NoteRejection, validate_note
from bayram.app.drafts.validate import COMMAND_PREFIX, NOTE_TOO_LONG_KEY
from bayram.bot.handlers.common import COMMAND_PREFIX as BOT_COMMAND_PREFIX
from bayram.bot.handlers.common import is_menu_label
from bayram.contracts import Err, Ok


def test_a_note_is_stripped_and_accepted() -> None:
    result = validate_note("  Loves the mountains \n")

    assert isinstance(result, Ok)
    assert result.value == "Loves the mountains"


def test_no_text_is_an_empty_note() -> None:
    result = validate_note(None)

    assert isinstance(result, Ok)
    assert result.value == ""


def test_command_shaped_text_is_not_an_answer() -> None:
    result = validate_note("  /help")

    assert isinstance(result, Err)
    assert result.error.context["reason"] == NoteRejection.NOT_AN_ANSWER


def test_reserved_text_is_not_an_answer() -> None:
    result = validate_note(" Menu ", is_reserved=lambda text: text == "Menu")

    assert isinstance(result, Err)
    assert result.error.context["reason"] == NoteRejection.NOT_AN_ANSWER


def test_the_bot_menu_predicate_plugs_in() -> None:
    # Any real label of the persistent keyboard. Read off the predicate's own source of truth
    # so this does not hard-code a translation.
    from bayram.bot.keyboards import MENU_LABELS

    label = next(iter(MENU_LABELS))

    result = validate_note(label, is_reserved=is_menu_label)

    assert isinstance(result, Err)
    assert result.error.context["reason"] == NoteRejection.NOT_AN_ANSWER


def test_a_note_at_the_limit_is_accepted_and_one_over_is_too_long() -> None:
    at_limit = validate_note("a" * MAX_NOTE_CHARS)
    over = validate_note("a" * (MAX_NOTE_CHARS + 1))

    assert isinstance(at_limit, Ok)
    assert isinstance(over, Err)
    assert over.error.context["reason"] == NoteRejection.TOO_LONG
    assert over.error.context["limit"] == MAX_NOTE_CHARS
    assert over.error.user_message_key == NOTE_TOO_LONG_KEY


def test_the_command_prefix_matches_the_bot() -> None:
    assert COMMAND_PREFIX == BOT_COMMAND_PREFIX
