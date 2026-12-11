"""The New Year card buttons' callback data (NEW_YEAR_CARDS_SPEC §4.2).

**A frozen contract, CORE-owned** (§8). It lives in its own module, importing aiogram only, so
the worker-side ``bayram.bot.newyear_delivery`` can draw the "make another" / "try again"
buttons before the bot's handlers exist; ``bayram.bot.callbacks`` re-exports both names.

The payload carries the **style id, not a carousel index**, so a catalogue reorder can never
make a button pick a card other than the one it was drawn for. The longest packed value is
``ny:p:s07`` — far inside Telegram's 64-byte limit.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Final

from aiogram.filters.callback_data import CallbackData

__all__ = ["NEWYEAR_NO_STYLE", "NewYearAction", "NewYearCB"]

#: The ``style`` of a button that is about no particular card (e.g. CLOSE).
NEWYEAR_NO_STYLE: Final[str] = "-"


class NewYearAction(StrEnum):
    #: Draw style ``style`` in the carousel (prev/next carry the target id).
    SHOW = "s"
    #: Choose ``style`` and ask for the name (also the "try again" button).
    PICK = "p"
    #: No signature.
    SKIP_SENDER = "k"
    #: "Make another": reopen the carousel at ``style``.
    AGAIN = "a"
    #: Leave the carousel, back to the menu.
    CLOSE = "x"


class NewYearCB(CallbackData, prefix="ny"):
    """``ny:<action>:<style>`` — ``style`` is ``"s07"`` or :data:`NEWYEAR_NO_STYLE`."""

    action: NewYearAction
    style: str
