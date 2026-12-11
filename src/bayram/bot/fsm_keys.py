"""The bot's FSM-data keys, in a leaf module that imports nothing.

The worker reads and writes the same FSM data the bot handlers do — the order a session is
parked on, the progress message it is editing, the screens it must not leave behind. Those
keys used to be declared in ``bayram.bot.handlers.submitting`` and ``bayram.bot.cleanup``, so
importing ``bayram.runtime.jobs`` or ``bayram.runtime.render_resume`` pulled in the whole
handler package (nineteen routers) just to learn a string. They live here now
(WEB_AND_MINI_APP_BUILD_PLAN §4.3 item 7); both old homes re-export them unchanged.

**No imports beyond ``typing``.** A test imports the runtime in a fresh interpreter and
asserts ``bayram.bot.handlers`` never loads; anything added here that reaches back into the
bot breaks it.
"""

from __future__ import annotations

from typing import Final

__all__ = [
    "MENU_MESSAGE_ID_KEY",
    "NOTICE_MESSAGE_IDS_KEY",
    "ORDER_ID_KEY",
    "PROGRESS_MESSAGE_ID_KEY",
    "SCREEN_MESSAGE_ID_KEY",
    "TRACKING_KEYS",
]

#: FSM-data key holding the id of the order this session is waiting on. Its PRESENCE is the
#: signal that a song is being made. See ``bayram.bot.handlers.submitting`` for the full list
#: of keys the FSM data dict carries.
ORDER_ID_KEY: Final[str] = "order_id"

#: The inline screen the customer is looking at — the last message ``present`` drew.
SCREEN_MESSAGE_ID_KEY: Final[str] = "screen_message_id"

#: The last message that carried the persistent reply keyboard (``menu_screen``).
MENU_MESSAGE_ID_KEY: Final[str] = "menu_message_id"

#: One-sentence notices ``say`` sent that have not been retired yet. A list, because one
#: handler can say two things.
NOTICE_MESSAGE_IDS_KEY: Final[str] = "notice_message_ids"

#: FSM-data key holding the message the worker is editing its progress frames into. Kept
#: because a session that outlives its own progress message is a session nobody can find
#: their way back to, and an operator reading a log wants both ids together. The screen
#: tracker (``bayram.bot.cleanup``) has to skip it.
PROGRESS_MESSAGE_ID_KEY: Final[str] = "progress_message_id"

#: The three screen keys above (screen, menu, notices) that are chat layout rather than
#: session state; ``ORDER_ID_KEY`` and ``PROGRESS_MESSAGE_ID_KEY`` are deliberately not
#: among them. They survive ``handlers.common.clear_keeping_identity``: a cancelled run's
#: last screen is still on the customer's chat, and forgetting its id is exactly how it
#: would become a leftover.
TRACKING_KEYS: Final[tuple[str, ...]] = (
    SCREEN_MESSAGE_ID_KEY,
    MENU_MESSAGE_ID_KEY,
    NOTICE_MESSAGE_IDS_KEY,
)
