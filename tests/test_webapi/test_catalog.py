"""``GET /api/catalog``: offered occasions only, soʻm from DomainSettings, Rahmat alone.

WEB_AND_MINI_APP_PLAN §0; WEB_AND_MINI_APP_BUILD_PLAN §2.
"""

from __future__ import annotations

from bayram.contracts import RETIRED_OCCASIONS, Genre, Occasion
from tests.test_webapi.conftest import Wizard


async def test_the_catalog_offers_what_the_bot_offers_and_nothing_retired(wizard: Wizard) -> None:
    body = (await wizard.client.get("/api/catalog")).json()

    assert Occasion.TEACHERS_DAY.value not in body["occasions"]
    assert not set(body["occasions"]) & {occasion.value for occasion in RETIRED_OCCASIONS}
    assert body["occasions"][0] == Occasion.BIRTHDAY.value
    assert body["occasions"][-1] == Occasion.CUSTOM.value
    assert body["genres"] == [genre.value for genre in Genre]
    assert body["voices"] == ["female", "male", "duet", "any"]
    assert body["languages"]["output"] == ["uz_latn", "uz_cyrl", "ru", "en"]


async def test_the_price_is_the_configured_single_song_in_som_on_rahmat_only(
    wizard: Wizard,
) -> None:
    settings = wizard.container.settings

    body = (await wizard.client.get("/api/catalog")).json()

    assert body["price"] == {
        "product": "single",
        "amountMinor": settings.single_song_price_minor,
        "amount": body["price"]["amount"],
        "currency": "UZS",
        "forSale": True,
    }
    assert body["price"]["amount"].replace(" ", "").isdigit()
    assert body["rails"] == ["rhmt"]
    assert "stars" not in str(body).lower()
    assert body["client"] == {
        "telegramBotUsername": "bayram_uzbot",
        "turnstileSiteKey": "0x4AAAAAAAsitekey",
    }


async def test_the_seasonal_features_are_off_by_default(wizard: Wizard) -> None:
    """NEW_YEAR_NAME_VIDEO_SPEC §2.13: both switches ship off, so the SPA shows neither link.
    The switch-and-offer cases are in ``test_namevideo.py``."""
    body = (await wizard.client.get("/api/catalog")).json()

    assert body["features"] == {"newyearCards": False, "nameVideos": False}
