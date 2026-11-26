"""Who is asking, independent of the surface they asked from.

Every surface this product has identifies a customer by their Telegram user id: the bot
directly, the Mini App through signed ``initData``, the web through Telegram login at the
pay step (WEB_AND_MINI_APP_PLAN §0). So the account is that id plus the one preference
every screen needs before it can say anything at all — the interface language.

Deliberately small. Anything else known about a customer (phone, onboarding, credits)
lives behind its own port and is read when a use case needs it, not carried on every call.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from bayram.contracts import Language

__all__ = ["Account", "DEFAULT_UI_LANGUAGE"]

#: Interface default when we have not asked the customer yet, and the first fallback for a
#: key a locale is missing. ``bayram.bot.i18n.FALLBACK_LANGUAGE`` is this value.
DEFAULT_UI_LANGUAGE: Final[Language] = Language.UZ_LATN


@dataclass(frozen=True, slots=True)
class Account:
    """One customer, as every application service receives them."""

    telegram_user_id: int
    ui_language: Language = DEFAULT_UI_LANGUAGE
