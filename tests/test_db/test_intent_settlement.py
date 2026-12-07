"""``bayram.db.intent_settlement`` — the one claim-then-sale every rail settles through.

WEB_AND_MINI_APP_BUILD_PLAN §4.2 (R2 item 2). The rails' own suites (``test_rhmt``,
``test_payme``, ``test_checkoutuz``) pin each rail's answers end to end; these pin the shared
function directly: a lost claim writes nothing, a won one writes exactly one receipt and one
grant under the intent's key, an erased buyer is claimed and granted nothing, the re-read sees
what the claim and ``/forget`` did, and ``payment.settled`` is emitted with a notifier whose
failure never escapes. The concurrent half is ``test_intent_settlement_postgres.py``.
"""

from __future__ import annotations

import logging
from functools import partial
from typing import Any

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bayram.db.enums import IntentProduct, PaymentIntentState
from bayram.db.intent_settlement import (
    PAYMENT_SETTLED_EVENT,
    PaymentSettled,
    SaleOutcome,
    emit_payment_settled,
    settle_intent,
    write_intent_sale,
)
from bayram.db.models import CreditLedgerRow
from bayram.db.models.payment_intent import PaymentIntentRow
from bayram.db.models.plan_purchase import PlanPurchaseRow
from bayram.db.models.topup_purchase import TopupPurchaseRow
from bayram.db.rhmt_sql import claim_intent_for_rhmt
from tests.conftest import FIXED_NOW
from tests.test_db.rail_helpers import USER, add, make_intent

_NOW = FIXED_NOW


async def _count(sessions: async_sessionmaker[AsyncSession], table: type[Any]) -> int:
    async with sessions() as session:
        return int(await session.scalar(sa.select(sa.func.count()).select_from(table)) or 0)


async def _intent(sessions: async_sessionmaker[AsyncSession], ref: str) -> PaymentIntentRow:
    async with sessions() as session:
        row = await session.scalar(
            sa.select(PaymentIntentRow).where(PaymentIntentRow.public_ref == ref)
        )
        assert row is not None
        return row


async def _settle(
    session: AsyncSession, intent: PaymentIntentRow, *, provider: str | None = "rhmt"
) -> Any:
    return await settle_intent(
        session,
        intent_id=intent.id,
        claim=partial(
            claim_intent_for_rhmt, session, intent_id=intent.id, now=_NOW, note="rhmt:u-1"
        ),
        reference="u-1",
        provider=provider,
        rail="rhmt",
        now=_NOW,
    )


async def test_a_won_claim_writes_one_receipt_and_one_grant_and_describes_the_event(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    intent = make_intent(now=_NOW, provider="rhmt")
    await add(sessions, intent)

    async with sessions.begin() as session:
        settled = await _settle(session, intent)

    assert settled.claimed is True
    assert settled.sale is SaleOutcome.WRITTEN
    assert settled.event == PaymentSettled(
        public_ref=intent.public_ref,
        rail="rhmt",
        product="single",
        amount_minor=intent.amount_minor,
        currency="UZS",
        reference="u-1",
        granted=True,
    )
    assert await _count(sessions, TopupPurchaseRow) == 1
    assert await _count(sessions, CreditLedgerRow) == 1
    row = await _intent(sessions, intent.public_ref)
    assert row.state is PaymentIntentState.PAID
    assert row.settle_note == "rhmt:u-1"
    async with sessions() as session:
        receipt = await session.scalar(sa.select(TopupPurchaseRow))
        assert receipt is not None
        assert (receipt.provider, receipt.reference) == ("rhmt", "u-1")
        assert receipt.idempotency_key == intent.idempotency_key


async def test_a_lost_claim_writes_nothing_and_reads_nothing_back(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    intent = make_intent(now=_NOW, state=PaymentIntentState.CANCELLED)
    await add(sessions, intent)

    async with sessions.begin() as session:
        settled = await _settle(session, intent)

    assert settled.claimed is False
    assert settled.intent is None and settled.sale is None and settled.event is None
    assert await _count(sessions, TopupPurchaseRow) == 0
    assert await _count(sessions, CreditLedgerRow) == 0
    assert (await _intent(sessions, intent.public_ref)).state is PaymentIntentState.CANCELLED


async def test_a_second_settlement_of_a_paid_intent_claims_nothing(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    intent = make_intent(now=_NOW)
    await add(sessions, intent)
    async with sessions.begin() as session:
        assert (await _settle(session, intent)).claimed

    async with sessions.begin() as session:
        again = await _settle(session, intent)

    assert again.claimed is False
    assert await _count(sessions, TopupPurchaseRow) == 1
    assert await _count(sessions, CreditLedgerRow) == 1


async def test_an_erased_buyer_is_claimed_and_granted_nothing(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    intent = make_intent(now=_NOW, telegram_user_id=None, idempotency_key="topup:gone:1")
    await add(sessions, intent)

    async with sessions.begin() as session:
        settled = await _settle(session, intent)

    assert settled.claimed is True
    assert settled.sale is SaleOutcome.BUYER_ERASED
    assert settled.event is not None and settled.event.granted is False
    assert await _count(sessions, TopupPurchaseRow) == 0
    assert (await _intent(sessions, intent.public_ref)).state is PaymentIntentState.PAID


async def test_the_reread_sees_an_erasure_the_callers_copy_does_not(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    """The caller's ORM copy was loaded before ``/forget`` nulled the buyer; the grant must
    follow the database, not that copy."""
    intent = make_intent(now=_NOW)
    await add(sessions, intent)

    async with sessions.begin() as session:
        loaded = await session.scalar(
            sa.select(PaymentIntentRow).where(PaymentIntentRow.id == intent.id)
        )
        assert loaded is not None and loaded.telegram_user_id == USER
        await session.execute(
            sa.update(PaymentIntentRow)
            .where(PaymentIntentRow.id == intent.id)
            .values(telegram_user_id=None)
        )
        settled = await _settle(session, loaded)

    assert settled.sale is SaleOutcome.BUYER_ERASED
    assert await _count(sessions, TopupPurchaseRow) == 0


async def test_a_plan_intent_writes_a_plan_receipt(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    intent = make_intent(now=_NOW, product=IntentProduct.STARTER)
    await add(sessions, intent)

    async with sessions.begin() as session:
        settled = await _settle(session, intent)

    assert settled.sale is SaleOutcome.WRITTEN
    assert settled.event is not None and settled.event.product == "starter"
    assert await _count(sessions, PlanPurchaseRow) == 1
    assert await _count(sessions, TopupPurchaseRow) == 0


async def test_no_provider_stamps_the_intents_own_rail(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    intent = make_intent(now=_NOW, provider="checkoutuz")
    await add(sessions, intent)

    async with sessions.begin() as session:
        await _settle(session, intent, provider=None)

    async with sessions() as session:
        receipt = await session.scalar(sa.select(TopupPurchaseRow))
        assert receipt is not None and receipt.provider == "checkoutuz"


async def test_writing_the_sale_twice_under_one_key_grants_once(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    """The operator-then-genuine replay Payme depends on: same key, same unique indexes."""
    intent = make_intent(now=_NOW, state=PaymentIntentState.PAID)
    await add(sessions, intent)

    for reference in ("operator-ref", "payme-tx-1"):
        async with sessions.begin() as session:
            outcome = await write_intent_sale(
                session, intent=intent, reference=reference, provider=None, now=_NOW
            )
            assert outcome is SaleOutcome.WRITTEN

    assert await _count(sessions, TopupPurchaseRow) == 1
    assert await _count(sessions, CreditLedgerRow) == 1


# -- payment.settled -----------------------------------------------------------
_EVENT = PaymentSettled(
    public_ref="ab12",
    rail="rhmt",
    product="single",
    amount_minor=700_000,
    currency="UZS",
    reference="u-1",
    granted=True,
)


async def test_the_event_is_logged_and_the_buyer_announced(
    caplog: pytest.LogCaptureFixture,
) -> None:
    announced: list[str] = []

    async def _notify(ref: str) -> None:
        announced.append(ref)

    with caplog.at_level(logging.INFO):
        assert await emit_payment_settled(_EVENT, notifier=_notify, source="callback") is True

    assert announced == ["ab12"]
    events = [getattr(record, "event", None) for record in caplog.records]
    assert PAYMENT_SETTLED_EVENT in events


async def test_a_failing_notifier_is_logged_and_never_raises(
    caplog: pytest.LogCaptureFixture,
) -> None:
    async def _down(ref: str) -> None:
        raise ConnectionError("redis down")

    with caplog.at_level(logging.ERROR):
        assert await emit_payment_settled(_EVENT, notifier=_down) is False

    assert f"{PAYMENT_SETTLED_EVENT}.enqueue_failed" in [
        getattr(record, "event", None) for record in caplog.records
    ]


async def test_no_notifier_only_emits() -> None:
    assert await emit_payment_settled(_EVENT, notifier=None) is True
