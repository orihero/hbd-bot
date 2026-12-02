"""The worker's Rahmat reconcile poll (``WEB_AND_MINI_APP_BUILD_PLAN §4.0 F5``).

A lost Rahmat callback used to be a customer charged with nothing credited. These tests pin
the backstop: the poll asks Rahmat about every open Rahmat INVOICE through a SCRIPTED fake
client (no test reaches Rahmat), settles a paid one through the callback's own settlement once
its success has held for the settle delay, leaves every other answer alone, never lets an
invoice leave its window silently, and — the property the whole design rests on — can never
grant a payment twice, whichever of the poll and the callback gets there first.

The fake answers in the shape docs.multicard.uz documents for ``GET /payment/invoice/{uuid}``,
and its PAYMENT uuid is never the invoice uuid, so a poll asking the wrong endpoint with the
wrong key cannot pass here by coincidence (§4.0 F5 review).

In-memory SQLite with ``StaticPool`` and the real ledger, as ``test_service.py`` does, so the
receipt and the grant are the rows production writes.
"""

from __future__ import annotations

import hashlib
import json
import logging
from collections.abc import AsyncIterator, Iterator
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Final
from uuid import uuid4

import httpx
import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import StaticPool

from bayram.checkout import PaymentIntent, Product
from bayram.config import ENV_PREFIX, Settings
from bayram.contracts import Ok, Result, err, is_ok, ok
from bayram.db.base import Base, utc_now
from bayram.db.engine import create_session_factory
from bayram.db.enums import PaymentIntentState
from bayram.db.models import CreditLedgerRow
from bayram.db.models.payment_intent import PaymentIntentRow
from bayram.db.models.rhmt_invoice import RhmtInvoiceRow
from bayram.db.models.topup_purchase import TopupPurchaseRow
from bayram.db.payme import SqlPaymeLedger
from bayram.db.rhmt_sql import RHMT_INTENT_PROVIDER, pollable_rhmt_invoices
from bayram.errors import PaymentError, PipelineError
from bayram.rhmt import jobs as jobs_module
from bayram.rhmt.client import RhmtClient, RhmtInvoiceState, read_invoice
from bayram.rhmt.jobs import RHMT_POLL_JOB_NAME, run_rhmt_poll
from bayram.rhmt.ports import (
    RHMT_POLL_GRACE_S,
    RHMT_POLL_MIN_AGE_S,
    RHMT_POLL_SETTLE_DELAY_S,
    RHMT_PROVIDER_NAME,
)
from bayram.rhmt.provider import SqlRhmtInvoiceStore
from bayram.rhmt.service import RhmtWebhookService
from bayram.runtime.jobs import (
    build_kit_worker_settings,
    checkoutuz_poll_minutes,
    rhmt_poll_minutes,
)

_USER: Final[int] = 8_912_345_678_901
_PRICE: Final[int] = 700_000
_SECRET: Final[str] = "test_rhmt_secret_12345"
_STORE: Final[int] = 1001
_DELAY: Final[timedelta] = timedelta(seconds=RHMT_POLL_SETTLE_DELAY_S)
_TASHKENT: Final[timedelta] = timedelta(hours=5)


# ---------------------------------------------------------------------------
# Fixtures and fakes
# ---------------------------------------------------------------------------
@pytest.fixture
async def engine() -> AsyncIterator[AsyncEngine]:
    built = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    async with built.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    yield built
    await built.dispose()


@pytest.fixture
def sessions(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return create_session_factory(engine)


class FakeRedis:
    def __init__(self) -> None:
        self.jobs: list[tuple[str, tuple[Any, ...], str | None]] = []

    async def enqueue_job(self, function: str, *args: Any, _job_id: str | None = None) -> Any:
        self.jobs.append((function, args, _job_id))
        return None


class FakeContainer:
    def __init__(self, sessions: async_sessionmaker[AsyncSession], **settings: Any) -> None:
        values: dict[str, Any] = {"rhmt_poll_batch": 50}
        values.update(settings)
        self.settings = SimpleNamespace(**values)
        self._sessions = sessions

    def require_session_factory(self) -> async_sessionmaker[AsyncSession]:
        return self._sessions


def _payment_uuid(invoice_uuid: str) -> str:
    """The payment's own uuid — deliberately NOT the invoice's, as at Multicard."""
    return f"pay-{invoice_uuid}"


def _tashkent(at: datetime) -> str:
    return (at + _TASHKENT).strftime("%Y-%m-%d %H:%M:%S")


def _invoice_body(
    uuid: str,
    *,
    status: str | None,
    amount: int | None = _PRICE,
    invoice_id: str | None,
    paid_at: datetime | None = None,
) -> dict[str, Any]:
    """A ``GET /payment/invoice/{uuid}`` answer in the documented shape."""
    data: dict[str, Any] = {"uuid": uuid, "store_id": _STORE, "checkout_url": "https://x"}
    if amount is not None:
        data["amount"] = amount
    if invoice_id is not None:
        data["invoice_id"] = invoice_id
    if status is not None:
        payment: dict[str, Any] = {
            "uuid": _payment_uuid(uuid),
            "status": status,
            "store_invoice_id": invoice_id,
            "total_amount": amount,
        }
        if amount is not None:
            payment["payment_amount"] = amount
        if paid_at is not None:
            payment["payment_time"] = _tashkent(paid_at)
        data["payment"] = payment
    return {"success": True, "data": data}


class FakeRahmat:
    """A scripted ``GET /payment/invoice/{uuid}``. Unknown uuids answer as Multicard does: an
    error. Asked with a PAYMENT uuid it knows nothing, exactly like the real endpoint."""

    def __init__(self) -> None:
        self.answers: dict[str, dict[str, Any]] = {}
        self.asked: list[str] = []
        self.before_answer: Any = None

    def say(
        self,
        uuid: str,
        *,
        status: str,
        amount: int | None = _PRICE,
        invoice_id: str | None,
        paid_at: datetime | None = None,
    ) -> None:
        self.answers[uuid] = _invoice_body(
            uuid, status=status, amount=amount, invoice_id=invoice_id, paid_at=paid_at
        )

    async def invoice_status(self, uuid: str) -> Result[RhmtInvoiceState]:
        self.asked.append(uuid)
        if self.before_answer is not None:
            await self.before_answer(uuid)
        body = self.answers.get(uuid)
        if body is None:
            return err(PaymentError("Invoice not found", context={"status_code": 404}))
        return ok(read_invoice(body, uuid=uuid))


@pytest.fixture
def redis() -> FakeRedis:
    return FakeRedis()


@pytest.fixture
def ctx(sessions: async_sessionmaker[AsyncSession], redis: FakeRedis) -> dict[str, Any]:
    return {"container": FakeContainer(sessions), "redis": redis}


@pytest.fixture
def rahmat() -> FakeRahmat:
    return FakeRahmat()


def _later(minutes: int = 10) -> datetime:
    """A poll instant comfortably past the minimum age of an invoice minted just now."""
    return utc_now() + timedelta(minutes=minutes)


async def _confirmed_runs(
    ctx: dict[str, Any], rahmat: FakeRahmat, *, first: datetime | None = None
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Two runs a settle delay apart: the first sees ``success``, the second may settle it."""
    at = first or _later()
    one = await run_rhmt_poll(ctx, now=at, client=rahmat)
    two = await run_rhmt_poll(ctx, now=at + _DELAY, client=rahmat)
    return one, two


async def _open(
    sessions: async_sessionmaker[AsyncSession],
    *,
    uuid: str | None = None,
    provider: str = RHMT_PROVIDER_NAME,
) -> tuple[PaymentIntent, str]:
    ledger = SqlPaymeLedger(sessions, merchant_id=str(_STORE))
    res = await ledger.open_intent(
        telegram_user_id=_USER,
        product=Product.SINGLE,
        amount_minor=_PRICE,
        currency="UZS",
        idempotency_key=f"topup:{_USER}:single:{uuid4().hex[:8]}",
        language="uz_latn",
        merchant_id=str(_STORE),
        is_sandbox=True,
        provider=provider,
    )
    assert is_ok(res), res
    intent = res.value
    rhmt_uuid = uuid or str(uuid4())
    if provider == RHMT_PROVIDER_NAME:
        recorded = await SqlRhmtInvoiceStore(sessions).record_invoice(
            public_ref=intent.public_ref, rhmt_uuid=rhmt_uuid, now=utc_now()
        )
        assert is_ok(recorded) and recorded.value
    return intent, rhmt_uuid


async def _intent(sessions: async_sessionmaker[AsyncSession], public_ref: str) -> PaymentIntentRow:
    async with sessions() as session:
        return (
            await session.execute(
                sa.select(PaymentIntentRow).where(PaymentIntentRow.public_ref == public_ref)
            )
        ).scalar_one()


async def _invoice(sessions: async_sessionmaker[AsyncSession], rhmt_uuid: str) -> RhmtInvoiceRow:
    async with sessions() as session:
        return (
            await session.execute(
                sa.select(RhmtInvoiceRow).where(RhmtInvoiceRow.rhmt_uuid == rhmt_uuid)
            )
        ).scalar_one()


async def _count(sessions: async_sessionmaker[AsyncSession], model: Any) -> int:
    async with sessions() as session:
        return int(await session.scalar(sa.select(sa.func.count()).select_from(model)) or 0)


def _events(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [str(getattr(record, "event", "")) for record in caplog.records]


def _legacy_callback(*, invoice_id: str, uuid: str, amount: int = _PRICE) -> dict[str, Any]:
    """The md5 ``success`` callback Rahmat really sends (``test_service.py`` has the capture).

    ``uuid`` is the PAYMENT uuid, ``invoice_uuid`` the invoice's — two different values."""
    sign = hashlib.md5(f"{_STORE}{invoice_id}{amount}{_SECRET}".encode()).hexdigest()
    return {
        "store_id": _STORE,
        "amount": amount,
        "invoice_id": invoice_id,
        "invoice_uuid": uuid,
        "uuid": _payment_uuid(uuid),
        "sign": sign,
    }


def _callback_service(
    sessions: async_sessionmaker[AsyncSession], notified: list[str], *, scheme: str = "success"
) -> RhmtWebhookService:
    async def _notify(public_ref: str) -> None:
        notified.append(public_ref)

    return RhmtWebhookService(sessions, secret=_SECRET, scheme=scheme, notifier=_notify)


async def _expire(sessions: async_sessionmaker[AsyncSession], public_ref: str) -> None:
    async with sessions.begin() as session:
        await session.execute(
            sa.update(PaymentIntentRow)
            .where(PaymentIntentRow.public_ref == public_ref)
            .values(state=PaymentIntentState.EXPIRED, valid_until=utc_now())
        )


# ---------------------------------------------------------------------------
# Names
# ---------------------------------------------------------------------------
def test_the_job_name_is_the_registered_function_name() -> None:
    assert run_rhmt_poll.__name__ == RHMT_POLL_JOB_NAME


def test_the_persistence_spelling_of_the_provider_is_the_rails() -> None:
    assert RHMT_INTENT_PROVIDER == RHMT_PROVIDER_NAME


def test_the_grace_outlasts_a_last_instant_payments_settle_delay() -> None:
    # A payment at ``valid_until`` must still be confirmable (two sightings a delay apart,
    # plus a poll interval of slack) before its final pass.
    assert RHMT_POLL_GRACE_S >= 2 * RHMT_POLL_SETTLE_DELAY_S


# ---------------------------------------------------------------------------
# The vendor call: the invoice endpoint, read in its documented shape
# ---------------------------------------------------------------------------
async def test_the_client_asks_the_invoice_endpoint_with_the_invoice_uuid() -> None:
    # §4.0 F5 review: ``GET /payment/{uuid}`` is keyed by the PAYMENT uuid; the poll holds the
    # INVOICE uuid, which only ``GET /payment/invoice/{uuid}`` takes.
    paths: list[str] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/auth":
            return httpx.Response(200, json={"token": "t", "expiry": "2030-01-01 12:00:00"})
        paths.append(request.url.path)
        return httpx.Response(200, json=_invoice_body("inv-1", status="draft", invoice_id="ref-1"))

    client = RhmtClient(
        application_id="app",
        secret="sec",
        base_url="https://mesh.multicard.uz",
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(_handler)),
    )

    res = await client.invoice_status("inv-1")

    assert paths == ["/payment/invoice/inv-1"]
    assert isinstance(res, Ok)
    assert res.value.status == "draft"


def test_the_invoice_body_is_read_from_its_payment_object() -> None:
    body = _invoice_body(
        "inv-1",
        status="SUCCESS",
        amount=_PRICE,
        invoice_id="ref-1",
        paid_at=datetime(2026, 9, 30, 9, 45, 21, tzinfo=utc_now().tzinfo),
    )

    state = read_invoice(body, uuid="inv-1")

    assert state.status == "success"
    assert state.amount_minor == _PRICE
    assert state.invoice_id == "ref-1"
    assert state.payment_uuid == "pay-inv-1"
    # ``payment_time`` is Tashkent wall-clock time; 14:45:21 there is 09:45:21 UTC.
    assert state.paid_at == datetime(2026, 9, 30, 9, 45, 21, tzinfo=utc_now().tzinfo)
    assert json.loads(json.dumps(state.raw)) == body


def test_an_invoice_with_no_payment_is_not_paid_whatever_else_it_says() -> None:
    # The invoice itself has no status field; a ``status`` anywhere but ``data.payment`` is not
    # the payment's and must never read as paid.
    body = {"success": True, "data": {"uuid": "inv-1", "status": "success", "amount": _PRICE}}

    state = read_invoice(body, uuid="inv-1")

    assert state.status == ""
    assert state.payment_uuid is None
    assert state.paid_at is None


# ---------------------------------------------------------------------------
# Paid: settled only once the success has held
# ---------------------------------------------------------------------------
async def test_a_paid_invoice_whose_callback_was_lost_is_settled_once_confirmed(
    sessions: async_sessionmaker[AsyncSession],
    ctx: dict[str, Any],
    rahmat: FakeRahmat,
    redis: FakeRedis,
) -> None:
    intent, uuid = await _open(sessions)
    rahmat.say(uuid, status="success", invoice_id=intent.public_ref, paid_at=utc_now())

    one, two = await _confirmed_runs(ctx, rahmat)

    assert one["awaiting_confirmation"] == 1
    assert one["settled"] == 0
    assert two["settled"] == 1
    assert two["faults"] == 0
    assert rahmat.asked == [uuid, uuid]
    row = await _intent(sessions, intent.public_ref)
    assert row.state is PaymentIntentState.PAID
    # The PAYMENT's uuid, which is what a callback for the same payment would have recorded.
    assert row.settle_note == f"rhmt:{_payment_uuid(uuid)}"
    assert await _count(sessions, TopupPurchaseRow) == 1
    assert await _count(sessions, CreditLedgerRow) == 1
    assert redis.jobs == [
        (
            "notify_payment_settled",
            (intent.public_ref,),
            f"notify_payment_settled:{intent.public_ref}",
        )
    ]


async def test_a_single_success_sighting_never_settles_however_old_the_intent(
    sessions: async_sessionmaker[AsyncSession], ctx: dict[str, Any], rahmat: FakeRahmat
) -> None:
    # §4.0 F5 review: Multicard reverses a payment whose callback got a non-200 and freezes one
    # that timed out — a lost callback is exactly that — so a fresh ``success`` may still be
    # undone. The intent's own age says nothing about how long ago the PAYMENT happened.
    intent, uuid = await _open(sessions)
    at = _later(120)
    rahmat.say(uuid, status="success", invoice_id=intent.public_ref, paid_at=at)

    summary = await run_rhmt_poll(ctx, now=at, client=rahmat)

    assert summary["awaiting_confirmation"] == 1
    assert (await _intent(sessions, intent.public_ref)).state is PaymentIntentState.PENDING
    assert (await _invoice(sessions, uuid)).success_seen_at == at
    assert await _count(sessions, CreditLedgerRow) == 0


async def test_a_success_reversed_before_confirmation_is_never_settled_and_restarts_the_wait(
    sessions: async_sessionmaker[AsyncSession],
    ctx: dict[str, Any],
    rahmat: FakeRahmat,
    caplog: pytest.LogCaptureFixture,
) -> None:
    intent, uuid = await _open(sessions)
    at = _later()
    rahmat.say(uuid, status="success", invoice_id=intent.public_ref, paid_at=utc_now())
    await run_rhmt_poll(ctx, now=at, client=rahmat)
    rahmat.say(uuid, status="revert", invoice_id=intent.public_ref)

    with caplog.at_level(logging.WARNING):
        reverted = await run_rhmt_poll(ctx, now=at + _DELAY, client=rahmat)

    assert reverted["failed"] == 1
    assert reverted["settled"] == 0
    assert "rhmt.poll_success_reversed" in _events(caplog)
    assert (await _invoice(sessions, uuid)).success_seen_at is None

    # Should it read ``success`` again, the wait starts over rather than counting the old one.
    rahmat.say(uuid, status="success", invoice_id=intent.public_ref, paid_at=utc_now())
    again = await run_rhmt_poll(ctx, now=at + 2 * _DELAY, client=rahmat)
    assert again["awaiting_confirmation"] == 1
    assert await _count(sessions, CreditLedgerRow) == 0


async def test_a_recent_payment_time_holds_the_settlement_after_two_sightings(
    sessions: async_sessionmaker[AsyncSession], ctx: dict[str, Any], rahmat: FakeRahmat
) -> None:
    # Both clocks must agree: two sightings a delay apart are not enough if Multicard itself
    # says the payment is younger than the delay.
    intent, uuid = await _open(sessions)
    at = _later()
    rahmat.say(
        uuid,
        status="success",
        invoice_id=intent.public_ref,
        paid_at=at + _DELAY - timedelta(minutes=1),
    )

    _, two = await _confirmed_runs(ctx, rahmat, first=at)

    assert two["awaiting_confirmation"] == 1
    assert two["settled"] == 0
    assert await _count(sessions, CreditLedgerRow) == 0


async def test_a_settled_intent_is_not_asked_about_again(
    sessions: async_sessionmaker[AsyncSession], ctx: dict[str, Any], rahmat: FakeRahmat
) -> None:
    intent, uuid = await _open(sessions)
    rahmat.say(uuid, status="success", invoice_id=intent.public_ref)
    at = _later()
    await _confirmed_runs(ctx, rahmat, first=at)

    summary = await run_rhmt_poll(ctx, now=at + 2 * _DELAY, client=rahmat)

    assert summary["polled"] == 0
    assert rahmat.asked == [uuid, uuid]
    assert await _count(sessions, CreditLedgerRow) == 1


@pytest.mark.parametrize("status", ["draft", "progress", "billing", "hold"])
async def test_a_payment_still_in_progress_is_left_pending_and_rotated(
    sessions: async_sessionmaker[AsyncSession],
    ctx: dict[str, Any],
    rahmat: FakeRahmat,
    status: str,
) -> None:
    intent, uuid = await _open(sessions)
    before = await _intent(sessions, intent.public_ref)
    rahmat.say(uuid, status=status, invoice_id=intent.public_ref)
    at = _later()

    summary = await run_rhmt_poll(ctx, now=at, client=rahmat)

    assert summary["not_paid"] == 1
    assert summary["settled"] == 0
    row = await _intent(sessions, intent.public_ref)
    assert row.state is PaymentIntentState.PENDING
    assert (await _invoice(sessions, uuid)).checked_at == at
    # A poll that learned nothing has not MOVED the payment; the intent's ``updated_at`` says
    # when it did, and the poll writes only its own table.
    assert row.updated_at == before.updated_at
    assert await _count(sessions, CreditLedgerRow) == 0


@pytest.mark.parametrize("status", ["error", "revert"])
async def test_a_failed_payment_never_cancels_the_intent(
    sessions: async_sessionmaker[AsyncSession],
    ctx: dict[str, Any],
    rahmat: FakeRahmat,
    status: str,
) -> None:
    # A declined card is one attempt on an invoice the customer can still pay; cancelling here
    # would turn their second, successful attempt into a refused, refunded one.
    intent, uuid = await _open(sessions)
    rahmat.say(uuid, status=status, invoice_id=intent.public_ref)

    summary = await run_rhmt_poll(ctx, now=_later(), client=rahmat)

    assert summary["failed"] == 1
    assert (await _intent(sessions, intent.public_ref)).state is PaymentIntentState.PENDING
    assert await _count(sessions, CreditLedgerRow) == 0


async def test_an_unknown_uuid_is_asked_again_next_run_and_grants_nothing(
    sessions: async_sessionmaker[AsyncSession],
    ctx: dict[str, Any],
    rahmat: FakeRahmat,
    caplog: pytest.LogCaptureFixture,
) -> None:
    intent, uuid = await _open(sessions)  # nothing scripted: Rahmat answers "not found"

    with caplog.at_level(logging.WARNING):
        summary = await run_rhmt_poll(ctx, now=_later(), client=rahmat)

    assert summary["retry_later"] == 1
    assert summary["unresolved"] == 0
    assert summary["faults"] == 0
    assert rahmat.asked == [uuid]
    assert (await _intent(sessions, intent.public_ref)).state is PaymentIntentState.PENDING
    assert await _count(sessions, CreditLedgerRow) == 0
    assert "rhmt.poll_retry_later" in _events(caplog)

    again = await run_rhmt_poll(ctx, now=_later(15), client=rahmat)
    assert again["retry_later"] == 1


async def test_a_client_that_raises_is_a_fault_and_not_a_crash(
    sessions: async_sessionmaker[AsyncSession], ctx: dict[str, Any]
) -> None:
    await _open(sessions)

    class Exploding:
        async def invoice_status(self, uuid: str) -> Result[RhmtInvoiceState]:
            raise RuntimeError("boom")

    summary = await run_rhmt_poll(ctx, now=_later(), client=Exploding())

    assert summary["retry_later"] == 1
    assert summary["faults"] == 1


# ---------------------------------------------------------------------------
# A re-pressed pay button: every link the customer holds stays askable
# ---------------------------------------------------------------------------
async def test_a_paid_earlier_link_is_settled_after_a_re_press_minted_another(
    sessions: async_sessionmaker[AsyncSession],
    ctx: dict[str, Any],
    rahmat: FakeRahmat,
) -> None:
    # §4.0 F5 review: the customer taps pay (link A), comes back and taps again (link B, same
    # intent — a redirect rail reuses the key), then pays through the FIRST message, and that
    # callback is lost. B is a draft; A is the money.
    intent, first_uuid = await _open(sessions)
    second_uuid = str(uuid4())
    recorded = await SqlRhmtInvoiceStore(sessions).record_invoice(
        public_ref=intent.public_ref, rhmt_uuid=second_uuid, now=utc_now()
    )
    assert is_ok(recorded) and recorded.value
    rahmat.say(first_uuid, status="success", invoice_id=intent.public_ref)
    rahmat.say(second_uuid, status="draft", invoice_id=intent.public_ref)

    _, two = await _confirmed_runs(ctx, rahmat)

    assert two["settled"] == 1
    assert first_uuid in rahmat.asked
    assert second_uuid in rahmat.asked
    row = await _intent(sessions, intent.public_ref)
    assert row.state is PaymentIntentState.PAID
    assert row.settle_note == f"rhmt:{_payment_uuid(first_uuid)}"
    assert await _count(sessions, CreditLedgerRow) == 1


async def test_every_invoice_of_an_intent_is_kept_and_a_repeat_is_one_row(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    intent, first_uuid = await _open(sessions)
    store = SqlRhmtInvoiceStore(sessions)

    second = await store.record_invoice(
        public_ref=intent.public_ref, rhmt_uuid="uuid-second-press", now=utc_now()
    )
    repeat = await store.record_invoice(
        public_ref=intent.public_ref, rhmt_uuid="uuid-second-press", now=utc_now()
    )

    assert is_ok(second) and second.value
    assert is_ok(repeat) and repeat.value
    async with sessions() as session:
        uuids = set((await session.execute(sa.select(RhmtInvoiceRow.rhmt_uuid))).scalars())
    assert uuids == {first_uuid, "uuid-second-press"}


async def test_no_invoice_is_recorded_against_a_settled_intent(
    sessions: async_sessionmaker[AsyncSession], ctx: dict[str, Any], rahmat: FakeRahmat
) -> None:
    intent, uuid = await _open(sessions)
    rahmat.say(uuid, status="success", invoice_id=intent.public_ref)
    await _confirmed_runs(ctx, rahmat)

    recorded = await SqlRhmtInvoiceStore(sessions).record_invoice(
        public_ref=intent.public_ref, rhmt_uuid="uuid-stale-press", now=utc_now()
    )

    assert is_ok(recorded) and recorded.value is False
    assert await _count(sessions, RhmtInvoiceRow) == 1


# ---------------------------------------------------------------------------
# The race with a late callback: double settlement must be impossible
# ---------------------------------------------------------------------------
async def test_a_late_callback_after_the_poll_settled_grants_nothing_more(
    sessions: async_sessionmaker[AsyncSession],
    ctx: dict[str, Any],
    rahmat: FakeRahmat,
    redis: FakeRedis,
) -> None:
    intent, uuid = await _open(sessions)
    rahmat.say(uuid, status="success", invoice_id=intent.public_ref)
    await _confirmed_runs(ctx, rahmat)
    notified: list[str] = []

    code, body = await _callback_service(sessions, notified).handle_callback(
        _legacy_callback(invoice_id=intent.public_ref, uuid=uuid)
    )

    assert (code, body) == (200, {"success": True, "message": "already settled"})
    assert await _count(sessions, TopupPurchaseRow) == 1
    assert await _count(sessions, CreditLedgerRow) == 1
    assert notified == []
    assert len(redis.jobs) == 1


async def test_the_poll_after_a_callback_settled_grants_nothing_more(
    sessions: async_sessionmaker[AsyncSession],
    ctx: dict[str, Any],
    rahmat: FakeRahmat,
    redis: FakeRedis,
) -> None:
    intent, uuid = await _open(sessions)
    notified: list[str] = []
    code, _ = await _callback_service(sessions, notified).handle_callback(
        _legacy_callback(invoice_id=intent.public_ref, uuid=uuid)
    )
    assert code == 200
    rahmat.say(uuid, status="success", invoice_id=intent.public_ref)

    summary = await run_rhmt_poll(ctx, now=_later(), client=rahmat)

    # Already paid, so it is not even in the batch: Rahmat is never asked.
    assert summary["polled"] == 0
    assert rahmat.asked == []
    assert await _count(sessions, CreditLedgerRow) == 1
    assert notified == [intent.public_ref]
    assert redis.jobs == []


async def test_a_callback_landing_between_the_batch_read_and_the_settlement_wins_alone(
    sessions: async_sessionmaker[AsyncSession],
    ctx: dict[str, Any],
    rahmat: FakeRahmat,
    redis: FakeRedis,
) -> None:
    # The real race: the poll has already read the invoice as open and is waiting on Rahmat
    # when the delayed callback arrives and settles it. The poll's settlement must then find
    # the claim taken and write nothing — one receipt, one grant, one announcement.
    intent, uuid = await _open(sessions)
    rahmat.say(uuid, status="success", invoice_id=intent.public_ref)
    at = _later()
    await run_rhmt_poll(ctx, now=at, client=rahmat)  # first sighting
    notified: list[str] = []
    service = _callback_service(sessions, notified)

    async def _callback_arrives(asked_uuid: str) -> None:
        code, _ = await service.handle_callback(
            _legacy_callback(invoice_id=intent.public_ref, uuid=asked_uuid)
        )
        assert code == 200

    rahmat.before_answer = _callback_arrives

    summary = await run_rhmt_poll(ctx, now=at + _DELAY, client=rahmat)

    assert summary["polled"] == 1
    assert summary["settled"] == 0
    assert summary["already_settled"] == 1
    assert await _count(sessions, TopupPurchaseRow) == 1
    assert await _count(sessions, CreditLedgerRow) == 1
    assert notified == [intent.public_ref]
    assert redis.jobs == []
    assert (await _intent(sessions, intent.public_ref)).state is PaymentIntentState.PAID


async def test_a_revert_callback_for_a_settled_intent_is_an_error_not_a_quiet_replay(
    sessions: async_sessionmaker[AsyncSession],
    ctx: dict[str, Any],
    rahmat: FakeRahmat,
    caplog: pytest.LogCaptureFixture,
) -> None:
    # §4.0 F5 review: should Multicard ever reverse a payment the poll settled, the callback
    # saying so must reach a human. The answer to Multicard and the grant are unchanged.
    intent, uuid = await _open(sessions)
    rahmat.say(uuid, status="success", invoice_id=intent.public_ref)
    await _confirmed_runs(ctx, rahmat)
    payment_uuid = _payment_uuid(uuid)
    sign = hashlib.sha1(f"{payment_uuid}{intent.public_ref}{_PRICE}{_SECRET}".encode()).hexdigest()
    payload = {
        "uuid": payment_uuid,
        "invoice_id": intent.public_ref,
        "amount": _PRICE,
        "status": "revert",
        "sign": sign,
    }

    with caplog.at_level(logging.ERROR):
        code, body = await _callback_service(sessions, [], scheme="webhooks").handle_callback(
            payload
        )

    assert (code, body) == (200, {"success": True, "message": "already settled"})
    assert "rhmt.revert_after_settlement" in _events(caplog)
    assert (await _intent(sessions, intent.public_ref)).state is PaymentIntentState.PAID
    assert await _count(sessions, CreditLedgerRow) == 1


# ---------------------------------------------------------------------------
# Paid, but not ours to grant: escalated, never granted
# ---------------------------------------------------------------------------
async def test_a_paid_answer_for_an_intent_the_sweep_already_expired_is_escalated(
    sessions: async_sessionmaker[AsyncSession],
    ctx: dict[str, Any],
    rahmat: FakeRahmat,
    caplog: pytest.LogCaptureFixture,
) -> None:
    intent, uuid = await _open(sessions)
    await _expire(sessions, intent.public_ref)
    rahmat.say(uuid, status="success", invoice_id=intent.public_ref)

    with caplog.at_level(logging.ERROR):
        _, two = await _confirmed_runs(ctx, rahmat)

    assert two["unresolved"] == 1
    assert two["settled"] == 0
    assert (await _intent(sessions, intent.public_ref)).state is PaymentIntentState.EXPIRED
    assert await _count(sessions, CreditLedgerRow) == 0
    assert "rhmt.poll_paid_unsettled" in _events(caplog)


async def test_a_paid_answer_with_another_amount_is_escalated_and_grants_nothing(
    sessions: async_sessionmaker[AsyncSession], ctx: dict[str, Any], rahmat: FakeRahmat
) -> None:
    intent, uuid = await _open(sessions)
    rahmat.say(uuid, status="success", amount=1, invoice_id=intent.public_ref)

    _, two = await _confirmed_runs(ctx, rahmat)

    assert two["unresolved"] == 1
    assert (await _intent(sessions, intent.public_ref)).state is PaymentIntentState.PENDING
    assert await _count(sessions, CreditLedgerRow) == 0


async def test_a_paid_answer_naming_another_reference_is_escalated_and_grants_nothing(
    sessions: async_sessionmaker[AsyncSession], ctx: dict[str, Any], rahmat: FakeRahmat
) -> None:
    intent, uuid = await _open(sessions)
    rahmat.say(uuid, status="success", invoice_id="somebody-elses-ref")

    _, two = await _confirmed_runs(ctx, rahmat)

    assert two["unresolved"] == 1
    assert (await _intent(sessions, intent.public_ref)).state is PaymentIntentState.PENDING
    assert await _count(sessions, CreditLedgerRow) == 0


async def test_a_paid_answer_without_an_amount_is_escalated_and_grants_nothing(
    sessions: async_sessionmaker[AsyncSession], ctx: dict[str, Any], rahmat: FakeRahmat
) -> None:
    intent, uuid = await _open(sessions)
    rahmat.say(uuid, status="success", amount=None, invoice_id=intent.public_ref)

    _, two = await _confirmed_runs(ctx, rahmat)

    assert two["unresolved"] == 1
    assert await _count(sessions, CreditLedgerRow) == 0


# ---------------------------------------------------------------------------
# Leaving the window: one final pass, closed, never silently
# ---------------------------------------------------------------------------
async def _past_the_window(sessions: async_sessionmaker[AsyncSession], public_ref: str) -> datetime:
    row = await _intent(sessions, public_ref)
    return row.valid_until + timedelta(seconds=RHMT_POLL_GRACE_S + 1)


async def test_an_invoice_whose_status_never_resolved_is_escalated_and_closed(
    sessions: async_sessionmaker[AsyncSession],
    ctx: dict[str, Any],
    rahmat: FakeRahmat,
    caplog: pytest.LogCaptureFixture,
) -> None:
    # §4.0 F5 review: an invoice Rahmat never answered for used to drop out of the batch with
    # nothing but a stream of retry warnings behind it.
    intent, uuid = await _open(sessions)  # nothing scripted: every call fails
    at = await _past_the_window(sessions, intent.public_ref)

    with caplog.at_level(logging.ERROR):
        summary = await run_rhmt_poll(ctx, now=at, client=rahmat)

    assert summary["retry_later"] == 1
    assert summary["unresolved"] == 1
    assert summary["closed"] == 1
    assert "rhmt.poll_gave_up" in _events(caplog)
    assert (await _invoice(sessions, uuid)).closed_at == at

    again = await run_rhmt_poll(ctx, now=at + timedelta(minutes=5), client=rahmat)
    assert again["polled"] == 0
    assert rahmat.asked == [uuid]


async def test_an_unpaid_invoice_past_the_window_is_closed_quietly(
    sessions: async_sessionmaker[AsyncSession],
    ctx: dict[str, Any],
    rahmat: FakeRahmat,
    caplog: pytest.LogCaptureFixture,
) -> None:
    intent, uuid = await _open(sessions)
    rahmat.say(uuid, status="draft", invoice_id=intent.public_ref)
    at = await _past_the_window(sessions, intent.public_ref)

    with caplog.at_level(logging.ERROR):
        summary = await run_rhmt_poll(ctx, now=at, client=rahmat)

    assert summary["closed"] == 1
    assert summary["unresolved"] == 0
    assert not {"rhmt.poll_gave_up", "rhmt.poll_paid_unsettled"} & set(_events(caplog))


async def test_a_success_first_seen_on_the_final_pass_is_escalated_not_dropped(
    sessions: async_sessionmaker[AsyncSession],
    ctx: dict[str, Any],
    rahmat: FakeRahmat,
    caplog: pytest.LogCaptureFixture,
) -> None:
    intent, uuid = await _open(sessions)
    rahmat.say(uuid, status="success", invoice_id=intent.public_ref)
    at = await _past_the_window(sessions, intent.public_ref)

    with caplog.at_level(logging.ERROR):
        summary = await run_rhmt_poll(ctx, now=at, client=rahmat)

    assert summary["unresolved"] == 1
    assert summary["closed"] == 1
    assert "rhmt.poll_gave_up" in _events(caplog)
    assert await _count(sessions, CreditLedgerRow) == 0


async def test_invoices_of_a_settled_intent_are_closed_without_asking(
    sessions: async_sessionmaker[AsyncSession], ctx: dict[str, Any], rahmat: FakeRahmat
) -> None:
    intent, uuid = await _open(sessions)
    code, _ = await _callback_service(sessions, []).handle_callback(
        _legacy_callback(invoice_id=intent.public_ref, uuid=uuid)
    )
    assert code == 200
    at = await _past_the_window(sessions, intent.public_ref)

    summary = await run_rhmt_poll(ctx, now=at, client=rahmat)

    assert summary["closed"] == 1
    assert summary["polled"] == 0
    assert rahmat.asked == []


# ---------------------------------------------------------------------------
# Which invoices are asked about at all
# ---------------------------------------------------------------------------
async def test_a_fresh_invoice_is_left_to_its_callback(
    sessions: async_sessionmaker[AsyncSession], ctx: dict[str, Any], rahmat: FakeRahmat
) -> None:
    await _open(sessions)

    summary = await run_rhmt_poll(
        ctx, now=utc_now() + timedelta(seconds=RHMT_POLL_MIN_AGE_S - 30), client=rahmat
    )

    assert summary["polled"] == 0
    assert rahmat.asked == []


async def test_other_rails_and_intents_without_an_invoice_are_never_asked_about(
    sessions: async_sessionmaker[AsyncSession], ctx: dict[str, Any], rahmat: FakeRahmat
) -> None:
    await _open(sessions, provider="payme")
    ledger = SqlPaymeLedger(sessions, merchant_id=str(_STORE))
    opened = await ledger.open_intent(
        telegram_user_id=_USER,
        product=Product.SINGLE,
        amount_minor=_PRICE,
        currency="UZS",
        idempotency_key=f"topup:{_USER}:single:no-invoice",
        language="uz_latn",
        merchant_id=str(_STORE),
        is_sandbox=True,
        provider=RHMT_PROVIDER_NAME,
    )
    assert is_ok(opened)

    summary = await run_rhmt_poll(ctx, now=_later(), client=rahmat)

    assert summary["polled"] == 0


async def test_the_batch_rotates_so_an_unanswered_invoice_cannot_starve_the_rest(
    sessions: async_sessionmaker[AsyncSession], redis: FakeRedis, rahmat: FakeRahmat
) -> None:
    ctx = {"container": FakeContainer(sessions, rhmt_poll_batch=1), "redis": redis}
    first, first_uuid = await _open(sessions)
    second, second_uuid = await _open(sessions)
    rahmat.say(first_uuid, status="progress", invoice_id=first.public_ref)
    rahmat.say(second_uuid, status="progress", invoice_id=second.public_ref)

    await run_rhmt_poll(ctx, now=_later(10), client=rahmat)
    await run_rhmt_poll(ctx, now=_later(15), client=rahmat)

    assert sorted(rahmat.asked) == sorted([first_uuid, second_uuid])


async def test_the_batch_query_orders_never_asked_first(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    _, first_uuid = await _open(sessions)
    _, second_uuid = await _open(sessions)
    async with sessions.begin() as session:
        await session.execute(
            sa.update(RhmtInvoiceRow)
            .where(RhmtInvoiceRow.rhmt_uuid == first_uuid)
            .values(checked_at=utc_now())
        )

    async with sessions() as session:
        rows = await pollable_rhmt_invoices(
            session, now=_later(), min_age_s=RHMT_POLL_MIN_AGE_S, grace_s=RHMT_POLL_GRACE_S, limit=2
        )

    assert [row.rhmt_uuid for row in rows] == [second_uuid, first_uuid]


# ---------------------------------------------------------------------------
# Credentials and context
# ---------------------------------------------------------------------------
async def test_an_empty_batch_never_builds_a_client(
    ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    def _must_not_build(settings: Any) -> None:
        raise AssertionError("a client was built with nothing to ask")

    monkeypatch.setattr(jobs_module, "_build_client", _must_not_build)

    summary = await run_rhmt_poll(ctx, now=_later())

    assert summary["polled"] == 0


async def test_open_intents_with_no_credentials_are_skipped_loudly(
    sessions: async_sessionmaker[AsyncSession],
    ctx: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    await _open(sessions)
    monkeypatch.setattr(jobs_module, "_build_client", lambda settings: None)

    with caplog.at_level(logging.WARNING):
        summary = await run_rhmt_poll(ctx, now=_later())

    assert summary["skipped"] == "no credentials"
    assert summary["unasked"] == 1
    assert any(getattr(record, "event", None) == "rhmt.poll_skipped" for record in caplog.records)


def test_placeholder_credentials_build_no_client(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (f"{ENV_PREFIX}RHMT_APPLICATION_ID", f"{ENV_PREFIX}RHMT_SECRET"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv(f"{ENV_PREFIX}RHMT_ENV_FILE", "/nonexistent/.env.rhmt")
    settings = SimpleNamespace(
        rhmt_application_id="placeholder_app_id",
        rhmt_store_id=0,
        rhmt_checkout_base_url="",
        rhmt_is_sandbox=True,
    )

    assert jobs_module._build_client(settings) is None  # type: ignore[arg-type]


async def test_the_poll_settles_with_no_queue_handle(
    sessions: async_sessionmaker[AsyncSession], rahmat: FakeRahmat
) -> None:
    # The Payme sweep re-announces every settled, unannounced intent, so a missing queue
    # handle must not stop the money from landing.
    intent, uuid = await _open(sessions)
    rahmat.say(uuid, status="success", invoice_id=intent.public_ref)

    _, summary = await _confirmed_runs({"container": FakeContainer(sessions)}, rahmat)

    assert summary["settled"] == 1


async def test_a_context_without_a_container_is_refused() -> None:
    with pytest.raises(PipelineError):
        await run_rhmt_poll({}, now=_later())


# ---------------------------------------------------------------------------
# Scheduling and the kill switch
# ---------------------------------------------------------------------------
@pytest.fixture
def _isolated_environment(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    import os

    for name in tuple(os.environ):
        if name.startswith(ENV_PREFIX):
            monkeypatch.delenv(name, raising=False)
    yield


def _settings(tmp_path: Path, **overrides: Any) -> Settings:
    return Settings(
        _env_file=None,
        telegram_bot_token="t",
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'cron.db'}",
        elevenlabs_api_key="k",
        llm_api_key="k",
        **overrides,
    )


async def _dependencies() -> dict[str, Any]:
    return {}


@pytest.mark.usefixtures("_isolated_environment")
def test_the_poll_is_scheduled_by_default_and_registered_by_name(tmp_path: Path) -> None:
    worker = build_kit_worker_settings(
        settings=_settings(tmp_path), build_dependencies=_dependencies
    )

    names = {job.name for job in worker.cron_jobs}
    assert RHMT_POLL_JOB_NAME in names
    registered = {
        getattr(entry, "name", getattr(entry, "__name__", None)) for entry in worker.functions
    }
    assert RHMT_POLL_JOB_NAME in registered


@pytest.mark.usefixtures("_isolated_environment")
def test_the_kill_switch_removes_the_cron_but_keeps_the_function(tmp_path: Path) -> None:
    worker = build_kit_worker_settings(
        settings=_settings(tmp_path, rhmt_poll_enabled=False), build_dependencies=_dependencies
    )

    assert RHMT_POLL_JOB_NAME not in {job.name for job in worker.cron_jobs}
    registered = {
        getattr(entry, "name", getattr(entry, "__name__", None)) for entry in worker.functions
    }
    assert RHMT_POLL_JOB_NAME in registered


@pytest.mark.usefixtures("_isolated_environment")
def test_the_poll_shares_no_minute_with_any_other_cron(tmp_path: Path) -> None:
    # checkout.uz keyed too, so every five-minutely entry is present at once.
    settings = _settings(tmp_path, checkoutuz_api_key="key")
    worker = build_kit_worker_settings(settings=settings, build_dependencies=_dependencies)

    ours = set(rhmt_poll_minutes(settings))
    others: set[int] = set()
    for job in worker.cron_jobs:
        if job.name == RHMT_POLL_JOB_NAME:
            continue
        minute = job.minute
        others.update(minute if isinstance(minute, set | list | tuple) else {minute})
    assert ours
    assert not ours & others
    assert not ours & set(checkoutuz_poll_minutes(settings))
    assert rhmt_poll_minutes(settings)[:3] == (3, 8, 13)
