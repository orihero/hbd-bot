"""The Rahmat poll and a late callback, truly concurrent, on real Postgres (§4.0 F5).

``test_jobs.py`` proves the race deterministically on SQLite, by delivering the callback
between the poll's batch read and its settlement. SQLite cannot prove the other half: two
transactions genuinely in flight at once, each having read the intent as ``pending``. That is
what this module does, on the schema ``create_all`` builds on Postgres 16 through asyncpg —
the claim's conditional ``UPDATE`` must serialise them so exactly ONE receipt and ONE grant
exist however the two interleave. It also runs the poll's own statements (``FOR UPDATE``,
``NULLS FIRST``, the invoice/intent join) on the engine production runs.

Marked ``integration``; set ``BAYRAM_TEST_POSTGRES_URL`` to the isolated test database.
"""

from __future__ import annotations

import asyncio
import os
from collections.abc import AsyncIterator
from datetime import timedelta
from typing import Any, Final
from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from bayram.checkout import Product
from bayram.contracts import Result, is_ok, ok
from bayram.db.base import utc_now
from bayram.db.engine import create_engine, create_session_factory, ping
from bayram.db.enums import PaymentIntentState
from bayram.db.models import Base, CreditLedgerRow
from bayram.db.models.payment_intent import PaymentIntentRow
from bayram.db.models.topup_purchase import TopupPurchaseRow
from bayram.db.payme import SqlPaymeLedger
from bayram.rhmt.client import RhmtInvoiceState, read_invoice
from bayram.rhmt.jobs import run_rhmt_poll
from bayram.rhmt.ports import RHMT_POLL_SETTLE_DELAY_S, RHMT_PROVIDER_NAME
from bayram.rhmt.provider import SqlRhmtInvoiceStore
from bayram.rhmt.service import RhmtSettleStatus, settle_rhmt_payment

pytestmark = pytest.mark.integration

_POSTGRES_URL: Final[str] = os.environ.get(
    "BAYRAM_TEST_POSTGRES_URL", "postgresql+asyncpg://hbd:hbd@localhost:5432/hbd_test"
)
_USER: Final[int] = 8_912_345_678_901
_PRICE: Final[int] = 700_000
_ROUNDS: Final[int] = 12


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


async def _open(sessions: async_sessionmaker[AsyncSession]) -> tuple[str, str]:
    ledger = SqlPaymeLedger(sessions, merchant_id="1001")
    res = await ledger.open_intent(
        telegram_user_id=_USER,
        product=Product.SINGLE,
        amount_minor=_PRICE,
        currency="UZS",
        idempotency_key=f"topup:{_USER}:single:{uuid4().hex[:12]}",
        language="uz_latn",
        merchant_id="1001",
        is_sandbox=True,
        provider=RHMT_PROVIDER_NAME,
    )
    assert is_ok(res), res
    rhmt_uuid = str(uuid4())
    recorded = await SqlRhmtInvoiceStore(sessions).record_invoice(
        public_ref=res.value.public_ref, rhmt_uuid=rhmt_uuid, now=utc_now()
    )
    assert is_ok(recorded) and recorded.value
    return res.value.public_ref, rhmt_uuid


async def _count(sessions: async_sessionmaker[AsyncSession], model: Any) -> int:
    async with sessions() as session:
        return int(await session.scalar(sa.select(sa.func.count()).select_from(model)) or 0)


async def test_a_concurrent_poll_and_callback_settle_each_payment_exactly_once(
    pg_sessions: async_sessionmaker[AsyncSession],
) -> None:
    notified: list[str] = []

    async def _notify(public_ref: str) -> None:
        notified.append(public_ref)

    refs: list[str] = []
    for _ in range(_ROUNDS):
        public_ref, rhmt_uuid = await _open(pg_sessions)
        refs.append(public_ref)
        outcomes = await asyncio.gather(
            *(
                settle_rhmt_payment(
                    pg_sessions,
                    invoice_id=public_ref,
                    uuid=rhmt_uuid,
                    status="success",
                    amount_minor=_PRICE,
                    now=utc_now(),
                    notifier=_notify,
                    source=source,
                )
                for source in ("callback", "poll")
            )
        )
        statuses = sorted(outcome.status.value for outcome in outcomes)
        assert statuses.count(RhmtSettleStatus.SETTLED.value) == 1, statuses
        assert set(statuses) - {RhmtSettleStatus.SETTLED.value} <= {
            RhmtSettleStatus.ALREADY_SETTLED.value,
            RhmtSettleStatus.ALREADY_CLAIMED.value,
        }

    assert await _count(pg_sessions, TopupPurchaseRow) == _ROUNDS
    assert await _count(pg_sessions, CreditLedgerRow) == _ROUNDS
    assert sorted(notified) == sorted(refs)


class _PaidRahmat:
    """``GET /payment/invoice/{uuid}`` answering ``success`` in the documented shape."""

    def __init__(self, answers: dict[str, str]) -> None:
        self._answers = answers

    async def invoice_status(self, uuid: str) -> Result[RhmtInvoiceState]:
        body: dict[str, Any] = {
            "success": True,
            "data": {
                "uuid": uuid,
                "amount": _PRICE,
                "invoice_id": self._answers[uuid],
                "payment": {"uuid": f"pay-{uuid}", "status": "success", "payment_amount": _PRICE},
            },
        }
        return ok(read_invoice(body, uuid=uuid))


class _Container:
    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self.settings = type("S", (), {"rhmt_poll_batch": 50})()
        self._sessions = sessions

    def require_session_factory(self) -> async_sessionmaker[AsyncSession]:
        return self._sessions


async def test_the_poll_runs_its_statements_and_settles_on_postgres(
    pg_sessions: async_sessionmaker[AsyncSession],
) -> None:
    first_ref, first_uuid = await _open(pg_sessions)
    second_ref, second_uuid = await _open(pg_sessions)
    client = _PaidRahmat({first_uuid: first_ref, second_uuid: second_ref})

    ctx = {"container": _Container(pg_sessions)}
    first_run = utc_now() + timedelta(minutes=10)
    seen = await run_rhmt_poll(ctx, now=first_run, client=client)
    summary = await run_rhmt_poll(
        ctx, now=first_run + timedelta(seconds=RHMT_POLL_SETTLE_DELAY_S), client=client
    )

    assert seen["awaiting_confirmation"] == 2
    assert summary["settled"] == 2
    assert summary["faults"] == 0
    async with pg_sessions() as session:
        states = (
            (
                await session.execute(
                    sa.select(PaymentIntentRow.state).where(
                        PaymentIntentRow.public_ref.in_([first_ref, second_ref])
                    )
                )
            )
            .scalars()
            .all()
        )
    assert set(states) == {PaymentIntentState.PAID}
    assert await _count(pg_sessions, CreditLedgerRow) == 2
