"""Where a payer lands after the rail's payment page — derived here, never taken from a client.

WEB_AND_MINI_APP_BUILD_PLAN §4.2 (R2 item 1). A redirect rail sends the customer back to a
URL we hand it when the invoice is minted. For the bot that is one process-wide value
(``bayram.main.resolve_return_urls``: "back to this bot"). A web or Mini App buyer must come
back to THEIR order instead, so the URL is per purchase.

**The allow-list is this module.** The URL is a pure function of ``(channel, public_ref)`` over
two fixed templates, so nothing a browser sends can steer a payer to another origin: a client
names at most a channel the server already knows it is on, and the reference is the intent's
own, minted by the database. There is deliberately no function here that accepts a URL.

``public_ref`` exists only once the intent is opened, which happens inside the provider's
``charge``. So :class:`bayram.checkout.PurchaseRequest` carries a *derivation*
(:func:`return_url_resolver`), not a string, and the provider applies it to the intent it just
opened.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from enum import StrEnum
from functools import partial
from typing import Final

__all__ = [
    "MINIAPP_RETURN_TEMPLATE",
    "WEB_RETURN_TEMPLATE",
    "SaleChannel",
    "return_url_for",
    "return_url_resolver",
]


class SaleChannel(StrEnum):
    """The surface a purchase was started on."""

    #: The Telegram bot. Its return URL is the process-wide value, unchanged.
    BOT = "bot"
    #: The web app at ``app.bayrambot.uz``.
    WEB = "web"
    #: The Telegram Mini App.
    MINIAPP = "miniapp"


#: The web order page. ``<ref>`` is the intent's ``public_ref``.
WEB_RETURN_TEMPLATE: Final[str] = "https://app.bayrambot.uz/o/{ref}"
#: The Mini App direct link. ``startapp`` takes at most 64 characters of ``[A-Za-z0-9_-]``.
MINIAPP_RETURN_TEMPLATE: Final[str] = "https://t.me/bayram_uzbot/app?startapp=o_{ref}"

_TEMPLATES: Final[dict[SaleChannel, str]] = {
    SaleChannel.WEB: WEB_RETURN_TEMPLATE,
    SaleChannel.MINIAPP: MINIAPP_RETURN_TEMPLATE,
}

#: ``startapp`` allows 64 characters and the ``o_`` prefix takes two. ``public_ref`` is 24 hex
#: characters today (``SqlPaymeLedger``), well inside this; the charset rule is what keeps a
#: reference from ever adding a path segment, a query or a fragment to the URL.
_REF: Final[re.Pattern[str]] = re.compile(r"[A-Za-z0-9_-]{1,62}")


def return_url_for(channel: SaleChannel, public_ref: str) -> str | None:
    """The return URL for an order on ``channel``, or ``None`` for "use the process value".

    ``None`` for :attr:`SaleChannel.BOT`: the bot's buyers keep today's return URL exactly.
    Raises ``ValueError`` for a reference that is not a plain token — it would be ours, so
    that is a bug to surface, never a URL to build.
    """
    channel = SaleChannel(channel)
    template = _TEMPLATES.get(channel)
    if template is None:
        return None
    if _REF.fullmatch(public_ref) is None:
        raise ValueError("public_ref is not a plain token; refusing to build a return URL")
    return template.format(ref=public_ref)


def return_url_resolver(channel: SaleChannel) -> Callable[[str], str | None] | None:
    """What :attr:`bayram.checkout.PurchaseRequest.return_url` carries for ``channel``.

    ``None`` for the bot, so its requests are exactly what they were before this field.
    """
    channel = SaleChannel(channel)
    if channel is SaleChannel.BOT:
        return None
    return partial(return_url_for, channel)
