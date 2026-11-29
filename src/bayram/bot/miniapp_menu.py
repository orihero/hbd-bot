"""The chat's menu button "Ilova", which opens the Mini App (WEB_AND_MINI_APP_BUILD_PLAN §11, M2).

**Off unless configured.** :attr:`~bayram.config.Settings.miniapp_url` is empty by default, and
an empty URL makes every function here return without a single Telegram call. That is what
keeps the live bot exactly as it was until the owner sets the address: no ``setChatMenuButton``
at start, none on a language tap, and whatever menu button the chat shows today (the command
list) is left alone.

**Two writes, because Telegram's menu button has no language.** ``setChatMenuButton`` takes a
``chat_id`` or nothing — there is no ``language_code`` as ``setMyCommands`` has. So:

* :func:`publish_menu_button` sets the **default** button once at start, labelled in the
  deployment's default interface language (Uzbek Latin, "Ilova"). Every chat without its own
  button shows this one.
* :func:`relabel_menu_button_for_chat` sets a **per-chat** button when a customer picks their
  language (onboarding and Settings), so a Russian speaker reads "Приложение". A per-chat
  button outranks the default one and stays until it is overwritten — see the rollback note in
  the webapi runbook §7.6. A customer who picks the **default** language gets a per-chat
  ``MenuButtonDefault`` instead: it inherits the bot-wide button (same label), clears any
  override an earlier language tap wrote, and so leaves per-chat overrides only on chats that
  read another language — the fewer of them, the smaller the no-bulk-reset exposure on a
  rollback or a URL change.

Both are best-effort and never raise: the button is a convenience, and a Telegram hiccup must
not stop a bot that is ready to take orders, nor fail the language tap that triggered it. The
same posture as :func:`bayram.bot.app.publish_commands`.

No ``/start`` payload is involved. A Mini App opened from the menu button or from a
``t.me/<bot>/app?startapp=…`` link receives its parameter as ``start_param`` inside the Mini
App; the bot never sees an update for it.
"""

from __future__ import annotations

from typing import Final

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.types import MenuButtonDefault, MenuButtonWebApp, WebAppInfo

from bayram.bot.i18n import translate
from bayram.contracts import Language
from bayram.logging import get_logger

__all__ = [
    "MENU_BUTTON_KEY",
    "menu_button_for",
    "publish_menu_button",
    "relabel_menu_button_for_chat",
]

_LOG = get_logger(__name__)

#: The catalogue key of the button's label, in every bot catalogue.
MENU_BUTTON_KEY: Final[str] = "miniapp.menu_button"


def menu_button_for(url: str, language: Language) -> MenuButtonWebApp:
    """The ``web_app`` menu button for ``url``, labelled in ``language``."""
    return MenuButtonWebApp(
        text=translate("miniapp.menu_button", language),
        web_app=WebAppInfo(url=url),
    )


async def publish_menu_button(bot: Bot, *, url: str, language: Language) -> bool:
    """Set the default menu button. No call at all when ``url`` is empty. Never raises.

    Returns whether Telegram accepted it, for the log and the tests; the caller ignores it.
    """
    if not url:
        return False
    try:
        await bot.set_chat_menu_button(menu_button=menu_button_for(url, language))
    except TelegramAPIError as exc:
        _LOG.error("could not publish the mini app menu button", extra={"failure": repr(exc)})
        return False
    _LOG.info("mini app menu button published", extra={"language": str(language)})
    return True


async def relabel_menu_button_for_chat(
    bot: Bot | None,
    *,
    chat_id: int | None,
    url: str,
    language: Language,
    default_language: Language | None = None,
) -> bool:
    """Set this chat's menu button in ``language``. No call when ``url`` is empty. Never raises.

    When ``language`` is ``default_language`` the chat is pointed back at the default button
    (``MenuButtonDefault``) rather than given an override with the same label.
    """
    if not url or bot is None or chat_id is None:
        return False
    button: MenuButtonDefault | MenuButtonWebApp = (
        MenuButtonDefault() if language == default_language else menu_button_for(url, language)
    )
    try:
        await bot.set_chat_menu_button(chat_id=chat_id, menu_button=button)
    except TelegramAPIError as exc:
        _LOG.warning(
            "could not relabel the mini app menu button for a chat",
            extra={"language": str(language), "failure": repr(exc)},
        )
        return False
    return True
