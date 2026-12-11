"""``POST /api/checkout`` opens the intent at the operator's LIVE price (DECISIONS.md D34).

The price is read once at the press, through the container's TTL-cached reader, and the
Rahmat intent — the amount Rahmat collects and the callback checks — is opened at it. A song
switched off for sale is a 503 ``not_for_sale`` that opens nothing.
"""

from __future__ import annotations

from dataclasses import replace

import sqlalchemy as sa

from bayram.commerce.reader import CommerceSettingsReader
from bayram.commerce.settings import commerce_defaults
from bayram.db.models import PaymentIntentRow
from bayram.webapi.identity import CSRF_HEADER
from tests.test_webapi.conftest import Wizard, sign_in, use_container
from tests.test_webapi.test_catalog_live import LIVE_PRICE, save
from tests.test_webapi.test_checkout import (
    _KEY,
    FakeRhmtClient,
    _never_paused_rail,
    stored_draft,
)


async def _paying(wizard: Wizard, rhmt: FakeRhmtClient) -> dict[str, str]:
    container = wizard.container
    reader = CommerceSettingsReader(
        container.session_factory, commerce_defaults(container.settings)
    )
    use_container(
        wizard,
        replace(container, rahmat=_never_paused_rail(container, rhmt), commerce=reader),
    )
    session = await sign_in(wizard)
    return {CSRF_HEADER: session["csrfToken"], "Idempotency-Key": _KEY}


async def _intent_amounts(wizard: Wizard) -> list[int]:
    async with wizard.container.session_factory() as session:
        rows = (await session.scalars(sa.select(PaymentIntentRow))).all()
    return [row.amount_minor for row in rows]


async def test_the_rahmat_intent_is_opened_at_the_saved_price(wizard: Wizard) -> None:
    # Arrange
    rhmt = FakeRhmtClient()
    await save(wizard.container.session_factory, {"song_price_minor": LIVE_PRICE})
    headers = await _paying(wizard, rhmt)
    draft_id = await stored_draft(wizard.container)

    # Act
    response = await wizard.client.post(
        "/api/checkout", json={"draftId": str(draft_id)}, headers=headers
    )

    # Assert
    assert response.status_code == 200, response.text
    assert response.json()["amountMinor"] == LIVE_PRICE
    assert rhmt.calls[0].amount_minor == LIVE_PRICE
    assert await _intent_amounts(wizard) == [LIVE_PRICE]


async def test_a_song_off_for_sale_is_a_503_that_opens_nothing(wizard: Wizard) -> None:
    # Arrange
    rhmt = FakeRhmtClient()
    await save(wizard.container.session_factory, {"song_sale_enabled": False})
    headers = await _paying(wizard, rhmt)
    draft_id = await stored_draft(wizard.container)

    # Act
    response = await wizard.client.post(
        "/api/checkout", json={"draftId": str(draft_id)}, headers=headers
    )

    # Assert
    assert response.status_code == 503, response.text
    assert response.json()["error"]["code"] == "not_for_sale"
    assert rhmt.calls == []
    assert await _intent_amounts(wizard) == []
