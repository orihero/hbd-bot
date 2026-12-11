"""Where a submitted order's kit should end up (WEB_AND_MINI_APP_BUILD_PLAN §4.3 item 5).

A leaf module: it imports nothing from ``bayram``, so the submitter, the application layer and
the job modules can all name a target without dragging each other in.
"""

from __future__ import annotations

from dataclasses import dataclass

__all__ = ["LibraryTarget", "RenderTarget", "TelegramTarget"]


@dataclass(frozen=True, slots=True)
class TelegramTarget:
    """The bot's target: the chat to send the kit to, and the progress message to edit.

    The progress message is posted BEFORE the submit (``OrderingService.confirm``), so the
    worker's frames land in a message that already exists.
    """

    chat_id: int
    progress_message_id: int


@dataclass(frozen=True, slots=True)
class LibraryTarget:
    """The web and Mini App target: the kit is kept in the archive, and nothing is sent.

    It carries no address. The buyer finds the song in their library (``/api/orders``); the
    progress stream is keyed by the order id alone (§4.3 item 2).
    """


type RenderTarget = TelegramTarget | LibraryTarget
