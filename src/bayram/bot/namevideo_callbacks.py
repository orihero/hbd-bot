"""The name-video buttons' callback data (NEW_YEAR_NAME_VIDEO_SPEC §4.2).

**A frozen contract, CORE-PLATFORM-owned** (§8). Its own module, importing aiogram only, so the
worker-side ``bayram.bot.namevideo_delivery`` can draw the "another video" / "try again"
buttons; ``bayram.bot.callbacks`` re-exports both names (BOT).

The payload carries the **template id, not a carousel index**, so a catalogue reorder or a
template that stopped being offered can never make a button pick another video. The longest
packed value is ``nv:l:<24-char id>:uz`` (32 bytes), far inside Telegram's 64-byte limit.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Final

from aiogram.filters.callback_data import CallbackData

__all__ = [
    "NAMEVIDEO_DEFAULT_RAIL",
    "NAMEVIDEO_NO_LANG",
    "NAMEVIDEO_NO_TEMPLATE",
    "NameVideoAction",
    "NameVideoCB",
    "NameVideoPayCB",
]

#: The ``template`` of a button that is about no particular video (e.g. CLOSE).
NAMEVIDEO_NO_TEMPLATE: Final[str] = "-"
#: The ``lang`` of every button but LANG.
NAMEVIDEO_NO_LANG: Final[str] = "-"
#: The ``rail`` of a pay button that names no rail: the deployment's default (the stub).
NAMEVIDEO_DEFAULT_RAIL: Final[str] = "-"


class NameVideoAction(StrEnum):
    #: Draw template ``template`` in the carousel (prev/next carry the target id).
    SHOW = "s"
    #: Choose ``template`` (also the "try again" button).
    PICK = "p"
    #: Choose video language ``lang`` for the picked template.
    LANG = "l"
    #: No photo: submit.
    SKIP_PHOTO = "k"
    #: "Another video": reopen the carousel at ``template``.
    AGAIN = "a"
    #: Leave the carousel, back to the menu.
    CLOSE = "x"


class NameVideoCB(CallbackData, prefix="nv"):
    """``nv:<action>:<template>:<lang>``."""

    action: NameVideoAction
    #: A template id or :data:`NAMEVIDEO_NO_TEMPLATE`.
    template: str
    #: ``"uz"`` | ``"ru"`` | :data:`NAMEVIDEO_NO_LANG`.
    lang: str = NAMEVIDEO_NO_LANG


class NameVideoPayCB(CallbackData, prefix="nvp"):
    """``nvp:<purchase hex>:<rail>`` — pay for one extra video (NEW_YEAR_NAME_VIDEO_SPEC §10.6).

    The purchase id, not the request: the name and the photo stay on the server. The longest
    packed value is ``nvp:<32 hex>:checkoutuz`` (47 bytes), inside Telegram's 64-byte limit.
    """

    #: The purchase's UUID as 32 hex digits.
    purchase: str
    #: A wired rail name, or :data:`NAMEVIDEO_DEFAULT_RAIL`.
    rail: str = NAMEVIDEO_DEFAULT_RAIL
