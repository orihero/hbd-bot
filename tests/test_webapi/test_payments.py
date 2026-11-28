"""``GET /api/payments/{ref}``: the return page's poll, owner-scoped and silent about others.

WEB_AND_MINI_APP_BUILD_PLAN §2.
"""

from __future__ import annotations

from uuid import UUID, uuid4

import sqlalchemy as sa

from bayram.checkout import PaymentIntent, Product
from bayram.contracts import OrderState, SaleChannel, is_ok
from bayram.db.enums import PaymentIntentState as RowState
from bayram.db.models import PaymentIntentRow
from bayram.db.payme import SqlPaymeLedger
from bayram.db.repository import SqlKitRepository
from tests.test_db.conftest import new_order
from tests.test_webapi.conftest import TELEGRAM_USER_ID, Wizard, sign_in


async def _intent(
    wizard: Wizard,
    *,
    telegram_user_id: int = TELEGRAM_USER_ID,
    key: str = "web:1:d:press-0001:topup:rhmt",
    resume_order_id: UUID | None = None,
) -> PaymentIntent:
    ledger = SqlPaymeLedger(wizard.container.session_factory, merchant_id="42")
    opened = await ledger.open_intent(
        telegram_user_id=telegram_user_id,
        product=Product.SINGLE,
        amount_minor=700_000,
        currency="UZS",
        idempotency_key=key,
        language="uz_latn",
        merchant_id="42",
        is_sandbox=False,
        resume_order_id=resume_order_id,
        provider="rhmt",
        channel=SaleChannel.WEB,
    )
    assert is_ok(opened)
    return opened.value


async def _mark_paid(wizard: Wizard, public_ref: str) -> None:
    async with wizard.container.session_factory.begin() as session:
        await session.execute(
            sa.update(PaymentIntentRow)
            .where(PaymentIntentRow.public_ref == public_ref)
            .values(state=RowState.PAID)
        )


async def test_the_owner_sees_a_pending_payment(wizard: Wizard) -> None:
    await sign_in(wizard)
    intent = await _intent(wizard)

    response = await wizard.client.get(f"/api/payments/{intent.public_ref}")

    assert response.status_code == 200
    body = response.json()
    assert body["state"] == "pending"
    assert body["isPaid"] is False
    assert body["amountMinor"] == 700_000
    assert body["orderId"] is None


async def test_a_paid_payment_names_its_order_once_it_exists(wizard: Wizard) -> None:
    # Arrange
    await sign_in(wizard)
    order = new_order(state=OrderState.AUTHORIZED).model_copy(
        update={"telegram_user_id": TELEGRAM_USER_ID}
    )
    intent = await _intent(wizard, resume_order_id=order.id)
    await _mark_paid(wizard, intent.public_ref)

    # Act / Assert — paid, the render not started yet
    before = (await wizard.client.get(f"/api/payments/{intent.public_ref}")).json()
    assert before["isPaid"] is True
    assert before["orderId"] == str(order.id)
    assert before["isOrderStarted"] is False

    repository = SqlKitRepository(wizard.container.session_factory)
    assert is_ok(await repository.create_order(order))
    after = (await wizard.client.get(f"/api/payments/{intent.public_ref}")).json()
    assert after["isOrderStarted"] is True


async def test_another_accounts_payment_reads_exactly_like_an_unknown_one(wizard: Wizard) -> None:
    await sign_in(wizard)
    theirs = await _intent(wizard, telegram_user_id=TELEGRAM_USER_ID + 1)

    foreign = await wizard.client.get(f"/api/payments/{theirs.public_ref}")
    unknown = await wizard.client.get(f"/api/payments/{uuid4().hex[:24]}")

    assert foreign.status_code == unknown.status_code == 404
    assert foreign.json()["error"]["code"] == unknown.json()["error"]["code"] == "not_found"
    assert foreign.json()["error"]["message"] == unknown.json()["error"]["message"]
    assert theirs.public_ref not in foreign.text


async def test_a_malformed_reference_is_not_found(wizard: Wizard) -> None:
    await sign_in(wizard)

    response = await wizard.client.get("/api/payments/not%20a%20ref")

    assert response.status_code == 404


async def test_the_poll_needs_a_signed_in_account(wizard: Wizard) -> None:
    intent = await _intent(wizard)

    response = await wizard.client.get(f"/api/payments/{intent.public_ref}")

    assert response.status_code == 401
