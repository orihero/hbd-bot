"""``settle_intent`` under genuine concurrency, on real Postgres (WEB_AND_MINI_APP_BUILD_PLAN §4.2).

SQLite serialises every writer, so it cannot show two transactions both having read an intent
as payable and both trying to claim it. Here several settlements of ONE intent run at once —
Rahmat's claim (callback and poll), the operator's claim, and checkout.uz's — and exactly one
may win: one ``paid`` intent, one receipt, one grant, one ``payment.settled`` event.

Marked ``integration``; set ``BAYRAM_TEST_POSTGRES_URL`` to the isolated test database.
"""

from __future__ import annotations

import asyncio
import os
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any, Final
from uuid import UUID

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from bayram.db.base import utc_now
from bayram.db.checkoutuz_sql import claim_intent_for_checkoutuz
from bayram.db.engine import create_engine, create_session_factory, ping
from bayram.db.enums import PaymentIntentState
from bayram.db.intent_settlement import IntentSettlement, settle_intent
from bayram.db.models import Base, CreditLedgerRow
from bayram.db.models.payment_intent import PaymentIntentRow
from bayram.db.models.topup_purchase import TopupPurchaseRow
from bayram.db.payme_sql import claim_intent_for_operator
from bayram.db.rhmt_sql import claim_intent_for_rhmt
from tests.test_db.rail_helpers import make_intent

pytestmark = pytest.mark.integration

_POSTGRES_URL: Final[str] = os.environ.get(
    "BAYRAM_TEST_POSTGRES_URL", "postgresql+asyncpg://hbd:hbd@localhost:5432/hbd_test"
)
_ROUNDS: Final[int] = 10

type _Claim = Callable[..., Awaitable[bool]]


@pytest.fixture
async def pg_engine() -> AsyncIterator[AsyncEngine]:
    engine = create_engine(_POSTGRES_URL)
    if not await ping(engine):
        await engine.dispose()
        pytest.skip(f"no Postgres at {_POSTGRES_URL}; run `docker compose up -d`")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
        await connection.run_sync(Base.metadata.create_all)
    yield engine
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest.fixture
def pg_sessions(pg_engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return create_session_factory(pg_engine)


async def _count(sessions: async_sessionmaker[AsyncSession], model: Any) -> int:
    async with sessions() as session:
        return int(await session.scalar(sa.select(sa.func.count()).select_from(model)) or 0)


async def _one_settlement(
    sessions: async_sessionmaker[AsyncSession],
    intent_id: UUID,
    claim: _Claim,
    label: str,
) -> IntentSettlement:
    now = utc_now()
    async with sessions.begin() as session:
        # Read first, as every rail does, so both transactions have seen the intent payable.
        await session.scalar(
            sa.select(PaymentIntentRow.state).where(PaymentIntentRow.id == intent_id)
        )
        await asyncio.sleep(0)
        return await settle_intent(
            session,
            intent_id=intent_id,
            claim=lambda: claim(session, intent_id=intent_id, now=now, note=label),
            reference=label,
            provider=None,
            rail="checkoutuz",
            now=now,
        )


@pytest.mark.parametrize(
    "claims",
    [
        pytest.param((claim_intent_for_rhmt, claim_intent_for_rhmt), id="rhmt-callback-vs-poll"),
        pytest.param(
            (claim_intent_for_rhmt, claim_intent_for_operator, claim_intent_for_checkoutuz),
            id="three-claims",
        ),
    ],
)
async def test_concurrent_settlements_of_one_intent_claim_it_exactly_once(
    pg_sessions: async_sessionmaker[AsyncSession], claims: tuple[_Claim, ...]
) -> None:
    for _ in range(_ROUNDS):
        intent = make_intent(now=utc_now(), provider="checkoutuz")
        async with pg_sessions.begin() as session:
            session.add(intent)

        outcomes = await asyncio.gather(
            *(
                _one_settlement(pg_sessions, intent.id, claim, f"c{index}")
                for index, claim in enumerate(claims)
            )
        )

        winners = [outcome for outcome in outcomes if outcome.claimed]
        assert len(winners) == 1, outcomes
        assert winners[0].event is not None and winners[0].event.granted
        assert all(o.event is None for o in outcomes if not o.claimed)
        async with pg_sessions() as session:
            state = await session.scalar(
                sa.select(PaymentIntentRow.state).where(PaymentIntentRow.id == intent.id)
            )
        assert state is PaymentIntentState.PAID

    assert await _count(pg_sessions, TopupPurchaseRow) == _ROUNDS
    assert await _count(pg_sessions, CreditLedgerRow) == _ROUNDS
