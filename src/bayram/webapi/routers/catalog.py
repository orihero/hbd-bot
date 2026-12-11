"""``GET /api/catalog`` — what the web wizard offers and what a song costs.

WEB_AND_MINI_APP_BUILD_PLAN §2; WEB_AND_MINI_APP_PLAN §0 and §5.1. Values only — the SPA labels
them from its generated locale files (``python -m bayram.i18n.export``) — and nothing a caller
can change:

* **occasions** are ``OFFERED_OCCASIONS``, so a retired one (the legacy
  ``Occasion.TEACHERS_DAY``) is never offered; genres and voices are the bot's own lists
  (``bayram.app.catalog.choices``);
* **the price is soʻm, from ``DomainSettings`` overlaid with the operator's live commerce
  settings** (DECISIONS.md D34) — the same ``Pricing`` the bot quotes, the single song only,
  with ``forSale`` for its sale switch. No Stars price, no plan on the web (owner decisions §0);
* **the rail is Rahmat, alone** (DECISIONS.md D30);
* **``features``** says which seasonal surfaces the SPA may show in its always-visible chrome
  (header link, landing section, Mini App tile): ``newyearCards`` when the cards are wired and
  switched on, ``nameVideos`` when the name videos are wired, switched on AND the host offers at
  least one template (NEW_YEAR_NAME_VIDEO_SPEC §2.13). Off means invisible.

Public and unauthenticated; ``Cache-Control`` stays the middleware's ``no-store``, because the
price is configuration and must change the moment the operator changes it.
"""

from __future__ import annotations

from typing import Any, Final

from fastapi import APIRouter, Request

from bayram.app.catalog.choices import OFFERED_GENRES, OFFERED_OCCASIONS, VOCAL_GENDER_CHOICES
from bayram.app.catalog.pricing import Pricing
from bayram.app.drafts.model import MAX_NOTE_CHARS
from bayram.app.lyrics.service import MAX_LYRIC_WRITES
from bayram.checkout import Product
from bayram.contracts import MAX_RECIPIENT_NAME_CHARS
from bayram.i18n.catalog import SUPPORTED_LANGUAGES
from bayram.webapi.container import WebApiContainer

__all__ = [
    "CATALOG_ROUTE",
    "WEB_RAIL",
    "build_catalog_router",
    "catalog_body",
    "features_body",
    "live_web_pricing",
]

CATALOG_ROUTE: Final[str] = "/api/catalog"
#: The only rail the web and the Mini App sell on.
WEB_RAIL: Final[str] = "rhmt"


def features_body(container: WebApiContainer) -> dict[str, bool]:
    """The seasonal switches as the SPA reads them (§2.13). Never raises."""
    newyear = container.newyear
    namevideo = container.namevideo
    return {
        "newyearCards": newyear is not None and newyear.policy.enabled,
        "nameVideos": namevideo is not None and namevideo.is_visible,
    }


async def live_web_pricing(container: WebApiContainer) -> Pricing:
    """The web's catalogue RIGHT NOW: this process's env overlaid with the operator's settings.

    One read through the container's TTL-cached reader (DECISIONS.md D34), which never raises
    — an unreadable store is its last good snapshot, then env, never a price of 0. No reader
    wired (a hand-built container) is env alone, as before.
    """
    settings = container.settings
    if container.commerce is None:
        return Pricing.from_settings(settings)
    return Pricing.from_commerce(settings, await container.commerce.current())


async def catalog_body(container: WebApiContainer) -> dict[str, Any]:
    """The catalog as JSON, priced from ONE live read (:func:`live_web_pricing`).

    ``price.forSale`` is the operator's sale switch for the song: false means the SPA shows
    the price and no pay button (spending a credit already held still works).
    """
    settings = container.settings
    pricing = await live_web_pricing(container)
    languages = [language.value for language in SUPPORTED_LANGUAGES]
    return {
        "occasions": [occasion.value for occasion in OFFERED_OCCASIONS],
        "genres": [genre.value for genre in OFFERED_GENRES],
        "voices": [voice.value for voice in VOCAL_GENDER_CHOICES],
        "languages": {"ui": languages, "output": languages},
        "price": {
            "product": Product.SINGLE.value,
            "amountMinor": pricing.single_amount_minor,
            "amount": pricing.single_amount,
            "currency": pricing.currency,
            "forSale": pricing.is_single_sold,
        },
        "rails": [WEB_RAIL],
        "limits": {
            "recipientNameMaxChars": MAX_RECIPIENT_NAME_CHARS,
            "noteMaxChars": MAX_NOTE_CHARS,
            "lyricWritesPerDraft": MAX_LYRIC_WRITES,
        },
        "client": {
            "telegramBotUsername": settings.webapi_telegram_bot_username or None,
            "turnstileSiteKey": settings.webapi_turnstile_site_key or None,
        },
        "features": features_body(container),
    }


def build_catalog_router() -> APIRouter:
    router = APIRouter(tags=["catalog"])

    @router.get(CATALOG_ROUTE)
    async def get_catalog(request: Request) -> dict[str, Any]:
        container: WebApiContainer = request.app.state.container
        return await catalog_body(container)

    return router
