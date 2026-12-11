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
    "NEWYEAR_PARKED_STATE_KEY",
    "NEWYEAR_PREVIEW_MESSAGE_ID_KEY",
    "NEWYEAR_RECIPIENT_KEY",
    "NEWYEAR_STYLE_KEY",
    "NAMEVIDEO_LANG_KEY",
    "NAMEVIDEO_PARKED_STATE_KEY",
    "NAMEVIDEO_PREVIEW_MESSAGE_ID_KEY",
    "NAMEVIDEO_RECIPIENT_KEY",
    "NAMEVIDEO_TEMPLATE_KEY",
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

#: The New Year card carousel: the id of the animated preview message currently on the chat
#: (NEW_YEAR_CARDS_SPEC §4.3). Chat layout, not session state, so it is one of the
#: :data:`TRACKING_KEYS` below: a later ``clear_keeping_identity`` keeps it, and the next
#: carousel open can still find and retire the old carousel. ``present``'s text-screen
#: tracker never touches it — the preview is media and has its own retire path
#: (``bayram.bot.newyear_screens.retire_preview``).
NEWYEAR_PREVIEW_MESSAGE_ID_KEY: Final[str] = "newyear_preview_message_id"

#: The style the customer picked, held while they type the recipient and sender names.
NEWYEAR_STYLE_KEY: Final[str] = "newyear_style"

#: The recipient name that passed ``bayram.cards.text.clean_name``, held while the sender
#: step is answered. Normalised text only; it is popped the moment the card is submitted or
#: the flow is cancelled.
NEWYEAR_RECIPIENT_KEY: Final[str] = "newyear_recipient"

#: The FSM state the customer was in when they picked a card (a parked ``Wizard.*`` step, or
#: ``None``). The two ``NewYearCard`` states borrow the FSM for the name steps and put this
#: back on finish or cancel, so a half-written song draft is never lost to a card.
NEWYEAR_PARKED_STATE_KEY: Final[str] = "newyear_parked_state"

#: The name-video carousel's preview message (NEW_YEAR_NAME_VIDEO_SPEC §4.3): chat layout,
#: a tracking key, retired by ``bayram.bot.namevideo_screens.retire_preview``.
NAMEVIDEO_PREVIEW_MESSAGE_ID_KEY: Final[str] = "namevideo_preview_message_id"

#: The template the customer picked, held through the language, name and photo steps.
NAMEVIDEO_TEMPLATE_KEY: Final[str] = "namevideo_template"

#: The video language chosen (``"uz"`` | ``"ru"``) for the picked template.
NAMEVIDEO_LANG_KEY: Final[str] = "namevideo_lang"

#: The recipient name that passed ``clean_name``, held while the photo step is answered.
#: **No photo bytes and no photo file_id ever go into FSM data** (§4.3).
NAMEVIDEO_RECIPIENT_KEY: Final[str] = "namevideo_recipient"

#: The state the customer was in when they picked a video; put back on finish or cancel.
NAMEVIDEO_PARKED_STATE_KEY: Final[str] = "namevideo_parked_state"

#: The screen keys above (screen, menu, notices, and the two carousels) that are chat layout
#: rather than session state; ``ORDER_ID_KEY`` and ``PROGRESS_MESSAGE_ID_KEY`` are
#: deliberately not among them. They survive ``handlers.common.clear_keeping_identity``: a
#: cancelled run's last screen is still on the customer's chat, and forgetting its id is
#: exactly how it would become a leftover.
TRACKING_KEYS: Final[tuple[str, ...]] = (
    SCREEN_MESSAGE_ID_KEY,
    MENU_MESSAGE_ID_KEY,
    NOTICE_MESSAGE_IDS_KEY,
    NEWYEAR_PREVIEW_MESSAGE_ID_KEY,
    NAMEVIDEO_PREVIEW_MESSAGE_ID_KEY,
)
