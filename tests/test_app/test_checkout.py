"""``bayram.app.checkout``: the key helpers and ``CheckoutService.start``.

WEB_AND_MINI_APP_BUILD_PLAN §4.1 (R1 item 3). The bot's end-to-end purchase suites
(``test_checkout``, ``test_checkout_redirect``, ``test_bot_multi_checkout``…) pin the behaviour
through a press; these drive the service with no aiogram in sight, the way the web API will.
"""

from __future__ import annotations

import asyncio
import subprocess
import sys
from datetime import UTC, datetime
from uuid import UUID

import pytest

import bayram.app.checkout.keys as keys
import bayram.bot.handlers.checkout as bot_checkout
from bayram.app.catalog import Pricing
from bayram.app.checkout import (
    ChargeRefused,
    CheckoutService,
    CheckoutUnavailable,
    FulfilmentFailed,
    InvalidIdempotencyKeyError,
    NowhereToPay,
    PaymentStarted,
    PlanStarted,
    SaleChannel,
    SingleFulfilled,
    balance_scope,
    idempotency_key,
    web_idempotency_key,
)
from bayram.app.drafts.model import WizardDraft
from bayram.app.identity import Account
from bayram.app.ordering.ids import resumable_order_id
from bayram.checkout import Plan, PlanState, Product, Purchase, PurchaseRequest
from bayram.contracts import Genre, Language, Occasion, Result, VoiceGender, err, ok
from bayram.entitlements import CreditBalance
from bayram.errors import BayramError, CheckoutError, StorageError
from tests.conftest import make_lyrics, make_name

_PRICING = Pricing(
    single_amount_minor=700_000,
    plan_amount_minor=4_900_000,
    plan_songs=12,
    plan_days=30,
    is_plan_sold=True,
    currency="UZS",
)
_ACCOUNT = Account(telegram_user_id=7, ui_language=Language.EN)
_ENDS = datetime(2026, 4, 20, tzinfo=UTC)


def _draft(**changes: object) -> WizardDraft:
    return WizardDraft(
        ui_language=Language.EN,
        occasion=Occasion.BIRTHDAY,
        genre=Genre.POP,
        vocal_gender=VoiceGender.FEMALE,
        recipient=make_name(),
        output_language=Language.UZ_LATN,
        lyrics=make_lyrics(),
    ).updated(**changes)


# ---------------------------------------------------------------------------
# Fakes
# ---------------------------------------------------------------------------
class _Rail:
    name = "fake"

    def __init__(
        self,
        log: list[str],
        *,
        paid: bool = True,
        url: str | None = None,
        error: BayramError | None = None,
    ) -> None:
        self._log = log
        self._paid = paid
        self._url = url
        self._error = error
        self.requests: list[PurchaseRequest] = []

    async def charge(self, request: PurchaseRequest) -> Result[Purchase]:
        self._log.append("charge")
        self.requests.append(request)
        if self._error is not None:
            return err(self._error)
        return ok(
            Purchase(
                product=request.product,
                provider=self.name,
                reference="ref-1",
                amount_minor=request.amount_minor,
                currency=request.currency,
                is_paid=self._paid,
                checkout_url=self._url,
            )
        )


class _Store:
    def __init__(self, log: list[str], *, error: BayramError | None = None) -> None:
        self._log = log
        self._error = error
        self.keys: list[str] = []

    async def fulfil_single(
        self, *, telegram_user_id: int, purchase: Purchase, idempotency_key: str
    ) -> Result[CreditBalance]:
        self._log.append("fulfil_single")
        self.keys.append(idempotency_key)
        if self._error is not None:
            return err(self._error)
        return ok(
            CreditBalance(
                telegram_user_id=telegram_user_id, credits=2, in_flight=0, is_blocked=False
            )
        )

    async def start_plan(
        self,
        *,
        telegram_user_id: int,
        purchase: Purchase,
        songs: int,
        days: int,
        idempotency_key: str,
    ) -> Result[PlanState]:
        self._log.append(f"start_plan:{songs}:{days}")
        self.keys.append(idempotency_key)
        if self._error is not None:
            return err(self._error)
        return ok(PlanState(plan=Plan.STARTER, songs_included=songs, songs_used=0, ends_at=_ENDS))

    async def plan_for(self, telegram_user_id: int) -> Result[PlanState | None]:
        return ok(None)


def _service(
    log: list[str],
    *,
    rail: _Rail | None = None,
    store: _Store | None = None,
    sells: bool = True,
    wired: tuple[str, ...] = ("payme",),
) -> CheckoutService:
    return CheckoutService(
        checkout=rail or _Rail(log),
        purchases=(store or _Store(log)) if sells else None,
        pricing=_PRICING if sells else None,
        wired_rails=wired,
    )


# ---------------------------------------------------------------------------
# keys — the bot key, the balance scope, and the bot shims
# ---------------------------------------------------------------------------
def test_the_bot_key_helpers_are_the_application_layer_ones() -> None:
    for product in Product:
        for rail in (None, "payme", "checkoutuz"):
            assert bot_checkout._idempotency_key(
                7, "s", product=product, seq=3, rail=rail
            ) == idempotency_key(7, "s", product=product, seq=3, rail=rail)


def test_the_bot_key_shape_never_changes() -> None:
    assert idempotency_key(7, "s", product=Product.SINGLE, seq=0) == "topup:7:s:0"
    assert idempotency_key(7, "s", product=Product.STARTER, seq=1, rail="rhmt") == (
        "plan:starter:7:s:1:rhmt"
    )


def test_the_balance_scope_is_the_message_or_a_constant() -> None:
    assert balance_scope(42) == "balance:42"
    assert balance_scope(None) == "balance" == keys.BALANCE_SCOPE


# ---------------------------------------------------------------------------
# keys — the web namespace
# ---------------------------------------------------------------------------
_DRAFT_ID = "3f2c8f0e-6d1b-4f4a-9a57-1f0e2b3c4d5e"
_CLIENT = "0b6c1d6e-2a7f-4e1c-8d3b-5a9e7f6c4b2a"


def test_a_web_key_is_namespaced_by_customer_draft_and_header() -> None:
    key = web_idempotency_key(7, _DRAFT_ID, _CLIENT, product=Product.SINGLE)

    assert key == f"web:7:{_DRAFT_ID}:{_CLIENT}:topup"


def test_a_web_key_carries_the_product_and_the_rail() -> None:
    plan = web_idempotency_key(7, _DRAFT_ID, _CLIENT, product=Product.STARTER, rail="rhmt")

    assert plan == f"web:7:{_DRAFT_ID}:{_CLIENT}:plan:starter:rhmt"
    assert plan != web_idempotency_key(7, _DRAFT_ID, _CLIENT, product=Product.STARTER)
    assert plan != web_idempotency_key(7, _DRAFT_ID, _CLIENT, product=Product.SINGLE, rail="rhmt")


def test_a_retried_header_re_mints_the_same_web_key() -> None:
    first = web_idempotency_key(7, _DRAFT_ID, _CLIENT, product=Product.SINGLE, rail="rhmt")
    again = web_idempotency_key(7, _DRAFT_ID, _CLIENT, product=Product.SINGLE, rail="rhmt")

    assert first == again


def test_web_and_bot_keys_can_never_collide() -> None:
    bot_keys = {
        idempotency_key(7, scope, product=product, seq=seq, rail=rail)
        for scope in ("web", _DRAFT_ID, "balance:1")
        for product in Product
        for seq in range(3)
        for rail in (None, "rhmt")
    }
    web_key = web_idempotency_key(7, _DRAFT_ID, _CLIENT, product=Product.SINGLE)

    assert all(not k.startswith(f"{keys.WEB_KEY_PREFIX}:") for k in bot_keys)
    assert web_key.startswith(f"{keys.WEB_KEY_PREFIX}:")


def test_the_longest_web_key_fits_the_column() -> None:
    key = web_idempotency_key(
        2**63 - 1, _DRAFT_ID, "x" * 40, product=Product.STARTER, rail="checkoutuz"
    )

    assert len(key) <= keys.MAX_KEY_LENGTH


@pytest.mark.parametrize(
    "client_key",
    ["", "short", "x" * 41, "has:colon-1234", "space in it 12", "ünïcode-12345"],
)
def test_a_malformed_header_is_refused_not_truncated(client_key: str) -> None:
    with pytest.raises(InvalidIdempotencyKeyError):
        web_idempotency_key(7, _DRAFT_ID, client_key, product=Product.SINGLE)


@pytest.mark.parametrize("draft_id", ["", "a:b", "x" * 37])
def test_a_malformed_draft_id_is_refused(draft_id: str) -> None:
    with pytest.raises(InvalidIdempotencyKeyError):
        web_idempotency_key(7, draft_id, _CLIENT, product=Product.SINGLE)


def test_a_malformed_rail_is_refused() -> None:
    with pytest.raises(InvalidIdempotencyKeyError):
        web_idempotency_key(7, _DRAFT_ID, _CLIENT, product=Product.SINGLE, rail="pay:me")


# ---------------------------------------------------------------------------
# CheckoutService.start
# ---------------------------------------------------------------------------
async def test_a_paid_single_is_charged_then_fulfilled_under_the_same_key() -> None:
    log: list[str] = []
    rail, store = _Rail(log), _Store(log)

    outcome = await _service(log, rail=rail, store=store).start(
        _ACCOUNT, Product.SINGLE, _draft(), None, "topup:7:s:0"
    )

    assert isinstance(outcome, SingleFulfilled)
    assert outcome.balance.credits == 2
    assert log == ["charge", "fulfil_single"]
    assert store.keys == ["topup:7:s:0"]
    (request,) = rail.requests
    assert request.idempotency_key == "topup:7:s:0"
    assert request.amount_minor == _PRICING.single_amount_minor
    assert request.currency == "UZS"
    assert request.telegram_user_id == 7
    assert request.preferred_provider is None


async def test_a_paid_plan_opens_the_plan_at_the_priced_size() -> None:
    log: list[str] = []
    rail = _Rail(log)

    outcome = await _service(log, rail=rail).start(
        _ACCOUNT, Product.STARTER, None, "payme", "plan:starter:7:s:0:payme"
    )

    assert isinstance(outcome, PlanStarted)
    assert outcome.plan.songs_left == 12
    assert log == ["charge", "start_plan:12:30"]
    assert rail.requests[0].amount_minor == _PRICING.plan_amount_minor
    assert rail.requests[0].preferred_provider == "payme"


async def test_a_draft_becomes_the_render_marker_and_no_draft_records_none() -> None:
    log: list[str] = []
    rail = _Rail(log, paid=False, url="https://pay.example/x")
    service = _service(log, rail=rail)
    draft = _draft()

    with_draft = await service.start(_ACCOUNT, Product.SINGLE, draft, None, "k1")
    without = await service.start(_ACCOUNT, Product.SINGLE, None, None, "k2")

    expected: UUID | None = resumable_order_id(7, draft)
    assert expected is not None
    assert [r.resume_order_id for r in rail.requests] == [expected, None]
    assert isinstance(with_draft, PaymentStarted) and with_draft.has_resume_marker
    assert isinstance(without, PaymentStarted) and not without.has_resume_marker


async def test_a_draft_with_no_approved_lyric_records_no_marker() -> None:
    log: list[str] = []
    rail = _Rail(log, paid=False, url="https://pay.example/x")

    await _service(log, rail=rail).start(_ACCOUNT, Product.SINGLE, _draft(lyrics=None), None, "k")

    assert rail.requests[0].resume_order_id is None


async def test_a_started_redirect_payment_never_reaches_the_fulfiller() -> None:
    log: list[str] = []
    rail = _Rail(log, paid=False, url="https://pay.example/x")

    outcome = await _service(log, rail=rail).start(_ACCOUNT, Product.SINGLE, None, None, "k")

    assert isinstance(outcome, PaymentStarted)
    assert outcome.checkout_url == "https://pay.example/x"
    assert outcome.amount_minor == _PRICING.single_amount_minor
    assert log == ["charge"]


async def test_unpaid_with_nowhere_to_pay_grants_nothing() -> None:
    log: list[str] = []

    outcome = await _service(log, rail=_Rail(log, paid=False)).start(
        _ACCOUNT, Product.SINGLE, None, None, "k"
    )

    assert isinstance(outcome, NowhereToPay)
    assert log == ["charge"]


async def test_a_refused_charge_carries_the_typed_error() -> None:
    log: list[str] = []
    refusal = CheckoutError("declined")

    outcome = await _service(log, rail=_Rail(log, error=refusal)).start(
        _ACCOUNT, Product.SINGLE, None, None, "k"
    )

    assert outcome == ChargeRefused(refusal)
    assert log == ["charge"]


# The song products only: a name video is charged through ``start_namevideo`` and has no
# fulfiller (NEW_YEAR_NAME_VIDEO_SPEC §10.1); ``start`` refuses it, pinned below.
@pytest.mark.parametrize("product", [Product.SINGLE, Product.STARTER])
async def test_a_failed_grant_after_a_paid_charge_is_reported(product: Product) -> None:
    log: list[str] = []
    failure = StorageError("db down")

    outcome = await _service(log, store=_Store(log, error=failure)).start(
        _ACCOUNT, product, None, None, "k"
    )

    assert isinstance(outcome, FulfilmentFailed)
    assert outcome.error is failure
    assert outcome.purchase.is_paid


async def test_a_deployment_that_cannot_sell_charges_nothing() -> None:
    log: list[str] = []
    service = _service(log, sells=False)

    outcome = await service.start(_ACCOUNT, Product.SINGLE, None, None, "k")

    assert outcome == CheckoutUnavailable("cannot_sell")
    assert service.unavailable(None) == CheckoutUnavailable("cannot_sell")
    assert log == []


async def test_a_named_rail_this_deployment_does_not_wire_charges_nothing() -> None:
    log: list[str] = []
    service = _service(log, wired=("rhmt",))

    outcome = await service.start(_ACCOUNT, Product.SINGLE, None, "checkoutuz", "k")

    assert outcome == CheckoutUnavailable("rail_not_wired")
    assert service.unavailable("rhmt") is None
    assert service.unavailable(None) is None
    assert log == []


async def test_a_bot_purchase_carries_no_return_url_of_its_own() -> None:
    log: list[str] = []
    rail = _Rail(log)

    await _service(log, rail=rail).start(_ACCOUNT, Product.SINGLE, None, None, "k")

    assert rail.requests[0].return_url is None


@pytest.mark.parametrize(
    ("channel", "expected"),
    [
        (SaleChannel.WEB, "https://bayrambot.uz/o/ab12"),
        (SaleChannel.MINIAPP, "https://t.me/bayram_uzbot/app?startapp=o_ab12"),
    ],
)
async def test_a_web_purchase_carries_a_derivation_from_the_intent_ref(
    channel: SaleChannel, expected: str
) -> None:
    log: list[str] = []
    rail = _Rail(log, paid=False, url="https://pay.example/x")

    await _service(log, rail=rail).start(_ACCOUNT, Product.SINGLE, None, None, "k", channel=channel)

    derive = rail.requests[0].return_url
    assert derive is not None
    assert derive("ab12") == expected


class _SuspendingRail(_Rail):
    """A rail whose ``charge`` records entry, then yields to the event loop once."""

    async def charge(self, request: PurchaseRequest) -> Result[Purchase]:
        self._log.append("charge entered")
        await asyncio.sleep(0)
        return await super().charge(request)


def test_the_charge_is_the_first_await_of_start() -> None:
    """Nothing the service does may suspend before the rail is asked (the bot's guards rely
    on running immediately before it).

    The coroutine is stepped by hand: the FIRST point at which ``start`` yields control must
    be inside ``charge``. Any awaited call before it that suspends (a DB read, a lock, a
    sleep) would yield first, with ``charge`` not yet entered, and fail this test.
    """
    log: list[str] = []
    service = _service(log, rail=_SuspendingRail(log))

    coro = service.start(_ACCOUNT, Product.SINGLE, _draft(), None, "k")
    try:
        coro.send(None)
        assert log == ["charge entered"]
    finally:
        coro.close()


# ---------------------------------------------------------------------------
# The checkout package loads no aiogram and nothing under bayram.bot
# ---------------------------------------------------------------------------
_PROBE = """
import sys
import bayram.app.checkout
heavy = sorted(
    k for k in sys.modules
    if k.split(".")[:2] in (["bayram", "bot"], ["bayram", "pipeline"], ["bayram", "db"])
    or k == "aiogram" or k.startswith("aiogram.") or k == "fastapi"
)
print(",".join(heavy))
"""


def test_the_checkout_package_imports_without_aiogram_or_the_bot() -> None:
    out = subprocess.run(
        [sys.executable, "-c", _PROBE], capture_output=True, text=True, check=True
    ).stdout.strip()
    assert out == ""
