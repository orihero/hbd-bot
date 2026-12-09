"""``bayram.app.ordering``: the order id, the submit gates and ``OrderingService.confirm``.

WEB_AND_MINI_APP_BUILD_PLAN §4.1 (R1 item 2). The bot's end-to-end Confirm suites
(``test_submitting``, ``test_payment_gate``, ``test_credit_gate``, ``test_checkout``…) pin the
behaviour through a press; these drive the service with no aiogram in sight, the way the web
API will, and pin the ORDER of its steps directly.
"""

from __future__ import annotations

import subprocess
import sys
from datetime import UTC, datetime
from uuid import UUID

import pytest

import bayram.app.ordering as ordering
import bayram.app.ordering.gates as gates
import bayram.app.ordering.ids as ids
import bayram.bot.handlers.checkout as bot_checkout
import bayram.bot.handlers.confirm as bot_confirm
import bayram.bot.order_id as bot_order_id
from bayram.app.catalog import Pricing
from bayram.app.drafts.model import WizardDraft
from bayram.app.identity import Account
from bayram.app.ordering import (
    DraftIncomplete,
    DraftNeedsLyric,
    DraftReady,
    MeterUnreadable,
    NoProgressTarget,
    OrderingService,
    PaymentDeclined,
    PaymentFailed,
    Paywalled,
    ProgressAddress,
    Queued,
    QueueFailed,
    Refused,
    SecondLine,
)
from bayram.app.ordering.service import build_order
from bayram.config import Settings
from bayram.contracts import (
    Genre,
    Language,
    Occasion,
    Order,
    OrderState,
    PaymentAuthorization,
    Result,
    SaleChannel,
    VoiceGender,
    err,
    ok,
)
from bayram.entitlements import CreditBalance, EntitlementError, TooManyOrdersInFlightError
from bayram.errors import BayramError, StorageError
from tests.conftest import make_lyrics, make_name

_NOW = datetime(2026, 3, 21, 9, 0, 0, tzinfo=UTC)
_PRICING = Pricing(
    single_amount_minor=700_000,
    plan_amount_minor=4_900_000,
    plan_songs=12,
    plan_days=30,
    is_plan_sold=False,
    currency="UZS",
)
_ACCOUNT = Account(telegram_user_id=7, ui_language=Language.EN)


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


def _balance(**overrides: object) -> CreditBalance:
    fields: dict[str, object] = {"telegram_user_id": 7, "credits": 1, "in_flight": 0}
    fields.setdefault("is_blocked", False)
    fields.update(overrides)
    return CreditBalance.model_validate(fields)


# ---------------------------------------------------------------------------
# Fakes, each appending to one shared log so the ORDER of the steps is observable
# ---------------------------------------------------------------------------
class _Meter:
    def __init__(self, log: list[str], *answers: Result[CreditBalance]) -> None:
        self._log = log
        self._answers = list(answers)
        self.excluded: list[UUID | None] = []

    async def balance_for(
        self, telegram_user_id: int, *, exclude_order_id: UUID | None = None
    ) -> Result[CreditBalance]:
        self._log.append("meter")
        self.excluded.append(exclude_order_id)
        return self._answers.pop(0)


class _Payment:
    name = "fake"

    def __init__(
        self, log: list[str], *, authorized: bool = True, error: BayramError | None = None
    ) -> None:
        self._log = log
        self._authorized = authorized
        self._error = error

    async def authorize(
        self, *, order_id: UUID, amount_minor: int, currency: str, telegram_user_id: int
    ) -> Result[PaymentAuthorization]:
        self._log.append("authorize")
        if self._error is not None:
            return err(self._error)
        return ok(
            PaymentAuthorization(
                order_id=order_id,
                provider=self.name,
                reference="ref",
                amount_minor=amount_minor,
                currency=currency,
                is_authorized=self._authorized,
            )
        )


class _Progress:
    def __init__(self, log: list[str], *, address: ProgressAddress | None) -> None:
        self._log = log
        self._address = address
        self.calls: list[tuple[Language, str | None]] = []

    async def start(
        self, *, language: Language, recipient_name: str | None
    ) -> ProgressAddress | None:
        self._log.append("progress")
        self.calls.append((language, recipient_name))
        return self._address


class _Queue:
    def __init__(self, log: list[str], *, error: BayramError | None = None) -> None:
        self._log = log
        self._error = error
        self.submitted: list[tuple[Order, int, int]] = []

    async def submit(self, order: Order, *, chat_id: int, progress_message_id: int) -> Result[str]:
        self._log.append("submit")
        if self._error is not None:
            return err(self._error)
        self.submitted.append((order, chat_id, progress_message_id))
        return ok(f"job-{order.id}")


def _service(
    settings: Settings,
    log: list[str],
    *,
    meter: _Meter | None = None,
    sells: bool = False,
    payment: _Payment | None = None,
    queue: _Queue | None = None,
) -> OrderingService:
    return OrderingService(
        settings=settings,
        queue=queue or _Queue(log),
        payment=payment or _Payment(log),
        clock=lambda: _NOW,
        amount_minor=0,
        currency="UZS",
        meter=meter,
        sells=sells,
        pricing=_PRICING if sells else None,
    )


_ADDRESS = ProgressAddress(chat_id=7, message_id=99)


# ---------------------------------------------------------------------------
# The happy path and the order of the steps
# ---------------------------------------------------------------------------
async def test_a_ready_draft_is_authorised_then_framed_then_queued(settings: Settings) -> None:
    log: list[str] = []
    queue = _Queue(log)
    progress = _Progress(log, address=_ADDRESS)

    outcome = await _service(settings, log, queue=queue).confirm(_ACCOUNT, _draft(), progress)

    assert isinstance(outcome, Queued)
    assert log == ["authorize", "progress", "submit"]
    draft = _draft()
    assert outcome.order.id == ids.order_id_for(7, draft)
    assert outcome.order.state is OrderState.AUTHORIZED
    assert outcome.order.telegram_user_id == 7
    assert outcome.progress == _ADDRESS
    assert outcome.job_id == f"job-{outcome.order.id}"
    assert queue.submitted == [(outcome.order, 7, 99)]
    assert progress.calls == [(Language.EN, make_name().display)]


async def test_authorize_is_the_first_await_when_no_meter_is_wired(settings: Settings) -> None:
    """The bot's double-tap tests park a tap on ``authorize``; nothing may suspend before it."""
    log: list[str] = []

    await _service(settings, log).confirm(_ACCOUNT, _draft(), _Progress(log, address=_ADDRESS))

    assert log[0] == "authorize"


async def test_a_selling_deployment_reads_the_meter_twice_before_authorising(
    settings: Settings,
) -> None:
    log: list[str] = []
    meter = _Meter(log, ok(_balance()), ok(_balance()))

    outcome = await _service(settings, log, meter=meter, sells=True).confirm(
        _ACCOUNT, _draft(), _Progress(log, address=_ADDRESS)
    )

    assert isinstance(outcome, Queued)
    assert log == ["meter", "meter", "authorize", "progress", "submit"]
    # Both reads leave this very order out of the in-flight count.
    assert meter.excluded == [outcome.order.id, outcome.order.id]


async def test_a_meter_on_a_deployment_that_does_not_sell_is_read_once(
    settings: Settings,
) -> None:
    log: list[str] = []
    meter = _Meter(log, ok(_balance()))

    await _service(settings, log, meter=meter).confirm(
        _ACCOUNT, _draft(), _Progress(log, address=_ADDRESS)
    )

    assert log == ["meter", "authorize", "progress", "submit"]


# ---------------------------------------------------------------------------
# Every early outcome, and that nothing after it ran
# ---------------------------------------------------------------------------
async def test_an_incomplete_draft_is_returned_before_anything_is_awaited(
    settings: Settings,
) -> None:
    log: list[str] = []

    outcome = await _service(settings, log).confirm(
        _ACCOUNT, _draft().model_copy(update={"genre": None}), _Progress(log, address=_ADDRESS)
    )

    assert isinstance(outcome, DraftIncomplete)
    assert log == []


async def test_a_draft_with_no_approved_lyric_is_never_queued(settings: Settings) -> None:
    log: list[str] = []

    outcome = await _service(settings, log).confirm(
        _ACCOUNT, _draft(lyrics=None), _Progress(log, address=_ADDRESS)
    )

    assert isinstance(outcome, DraftNeedsLyric)
    assert log == []


async def test_a_blocked_account_is_refused_before_authorisation(settings: Settings) -> None:
    log: list[str] = []
    meter = _Meter(log, ok(_balance(is_blocked=True)))

    outcome = await _service(settings, log, meter=meter).confirm(
        _ACCOUNT, _draft(), _Progress(log, address=_ADDRESS)
    )

    assert isinstance(outcome, Refused)
    assert type(outcome.error) is EntitlementError
    assert log == ["meter"]


async def test_a_render_in_flight_is_refused(settings: Settings) -> None:
    log: list[str] = []
    meter = _Meter(log, ok(_balance(in_flight=99)))

    outcome = await _service(settings, log, meter=meter).confirm(
        _ACCOUNT, _draft(), _Progress(log, address=_ADDRESS)
    )

    assert isinstance(outcome, Refused)
    assert isinstance(outcome.error, TooManyOrdersInFlightError)


async def test_an_unreadable_meter_fails_closed_on_a_selling_deployment(
    settings: Settings,
) -> None:
    log: list[str] = []
    meter = _Meter(log, err(StorageError("down")))

    outcome = await _service(settings, log, meter=meter, sells=True).confirm(
        _ACCOUNT, _draft(), _Progress(log, address=_ADDRESS)
    )

    assert isinstance(outcome, Refused)
    assert type(outcome.error) is StorageError
    assert outcome.error.context["order_id"] == str(outcome.order.id)
    assert log == ["meter"]


async def test_an_unreadable_meter_fails_open_where_nothing_is_sold(settings: Settings) -> None:
    log: list[str] = []
    meter = _Meter(log, err(StorageError("down")))

    outcome = await _service(settings, log, meter=meter).confirm(
        _ACCOUNT, _draft(), _Progress(log, address=_ADDRESS)
    )

    assert isinstance(outcome, Queued)


async def test_an_account_that_cannot_afford_the_render_is_paywalled(settings: Settings) -> None:
    log: list[str] = []
    meter = _Meter(log, ok(_balance(credits=0)), ok(_balance(credits=0)))

    outcome = await _service(settings, log, meter=meter, sells=True).confirm(
        _ACCOUNT, _draft(), _Progress(log, address=_ADDRESS)
    )

    assert isinstance(outcome, Paywalled)
    assert log == ["meter", "meter"]


async def test_a_second_read_that_fails_is_unreadable_not_allowed(settings: Settings) -> None:
    log: list[str] = []
    meter = _Meter(log, ok(_balance(credits=0)), err(StorageError("down")))

    outcome = await _service(settings, log, meter=meter, sells=True).confirm(
        _ACCOUNT, _draft(), _Progress(log, address=_ADDRESS)
    )

    assert isinstance(outcome, MeterUnreadable)
    assert type(outcome.error) is StorageError
    assert log == ["meter", "meter"]


async def test_a_failed_authorisation_stops_before_the_progress_frame(settings: Settings) -> None:
    log: list[str] = []
    payment = _Payment(log, error=StorageError("rail down"))

    outcome = await _service(settings, log, payment=payment).confirm(
        _ACCOUNT, _draft(), _Progress(log, address=_ADDRESS)
    )

    assert isinstance(outcome, PaymentFailed)
    assert log == ["authorize"]


async def test_a_declined_authorisation_stops_before_the_progress_frame(
    settings: Settings,
) -> None:
    log: list[str] = []
    payment = _Payment(log, authorized=False)

    outcome = await _service(settings, log, payment=payment).confirm(
        _ACCOUNT, _draft(), _Progress(log, address=_ADDRESS)
    )

    assert outcome == PaymentDeclined("fake")
    assert log == ["authorize"]


async def test_no_progress_frame_means_nothing_is_queued(settings: Settings) -> None:
    log: list[str] = []

    outcome = await _service(settings, log).confirm(
        _ACCOUNT, _draft(), _Progress(log, address=None)
    )

    assert isinstance(outcome, NoProgressTarget)
    assert log == ["authorize", "progress"]


async def test_a_failed_submit_reports_the_frame_it_left_behind(settings: Settings) -> None:
    log: list[str] = []
    queue = _Queue(log, error=StorageError("redis down"))

    outcome = await _service(settings, log, queue=queue).confirm(
        _ACCOUNT, _draft(), _Progress(log, address=_ADDRESS)
    )

    assert isinstance(outcome, QueueFailed)
    assert outcome.progress == _ADDRESS
    assert log == ["authorize", "progress", "submit"]


# ---------------------------------------------------------------------------
# The pure gates
# ---------------------------------------------------------------------------
def test_check_draft_applies_completeness_before_the_lyric() -> None:
    assert isinstance(gates.check_draft(_draft()), DraftReady)
    assert isinstance(gates.check_draft(_draft(lyrics=None)), DraftNeedsLyric)
    incomplete = _draft(lyrics=None).model_copy(update={"occasion": None})
    assert isinstance(gates.check_draft(incomplete), DraftIncomplete)


def test_a_deployment_sells_only_with_both_ports() -> None:
    assert gates.deployment_sells(purchases=None, pricing=None) is False
    assert gates.deployment_sells(purchases=object(), pricing=None) is False
    assert gates.deployment_sells(purchases=None, pricing=_PRICING) is False
    assert gates.deployment_sells(purchases=object(), pricing=_PRICING) is True


async def test_second_line_does_not_read_where_nothing_is_sold() -> None:
    log: list[str] = []
    draft = _draft()
    brief = gates.check_draft(draft)
    assert isinstance(brief, DraftReady)
    order = build_order(_ACCOUNT, draft, brief.brief, now=_NOW)

    line = await gates.second_line(_Meter(log), order, sells=False, pricing=None)

    assert line is SecondLine.ALLOW
    assert log == []


def test_resumable_order_id_follows_the_draft_gates() -> None:
    draft = _draft()

    assert ids.resumable_order_id(7, draft) == ids.order_id_for(7, draft)
    assert ids.resumable_order_id(7, _draft(lyrics=None)) is None
    assert ids.resumable_order_id(7, draft.model_copy(update={"recipient": None})) is None


# ---------------------------------------------------------------------------
# Shims hand back the SAME objects
# ---------------------------------------------------------------------------
def test_the_bot_order_id_module_reexports_the_same_objects() -> None:
    assert bot_order_id.ORDER_NAMESPACE is ids.ORDER_NAMESPACE is ordering.ORDER_NAMESPACE
    assert bot_order_id.order_fingerprint is ids.order_fingerprint
    assert bot_order_id.order_id_for is ids.order_id_for is ordering.order_id_for


def test_the_confirm_handler_keeps_its_private_names_as_aliases() -> None:
    assert bot_confirm._order_id_for is ids.order_id_for
    assert bot_confirm._order_fingerprint is ids.order_fingerprint
    assert bot_confirm._refusal_for is gates.refusal_for
    assert bot_confirm._insufficient_credits is gates.insufficient_credits
    assert bot_confirm._meter_unreadable is gates.meter_unreadable
    assert bot_confirm._SecondLine is gates.SecondLine
    assert bot_confirm._RENDER_COST == gates.RENDER_COST == 1


@pytest.mark.parametrize("telegram_user_id", [1, 7, 8_512_686_028])
def test_checkout_resume_marker_is_the_application_layer_answer(telegram_user_id: int) -> None:
    for draft in (_draft(), _draft(lyrics=None)):
        assert bot_checkout._resumable_order_id(telegram_user_id, draft) == (
            ids.resumable_order_id(telegram_user_id, draft)
        )


def test_the_order_namespace_never_changes() -> None:
    """Changing it would move every order id, including those on open payment intents."""
    assert UUID("aa9941d0-85de-4c03-9e82-059b15b28fb7") == ids.ORDER_NAMESPACE


# ---------------------------------------------------------------------------
# The ordering package loads no aiogram and nothing under bayram.bot
# ---------------------------------------------------------------------------
_PROBE = """
import sys
import bayram.app.ordering
import bayram.app.ordering.gates
import bayram.app.ordering.ids
import bayram.app.ordering.service
heavy = sorted(
    k for k in sys.modules
    if k.split(".")[:2] in (["bayram", "bot"], ["bayram", "pipeline"], ["bayram", "db"])
    or k == "aiogram" or k.startswith("aiogram.") or k == "fastapi"
)
print(",".join(heavy))
"""


def test_the_ordering_package_imports_without_aiogram_or_the_bot() -> None:
    out = subprocess.run(
        [sys.executable, "-c", _PROBE], capture_output=True, text=True, check=True
    ).stdout.strip()
    assert out == ""


# ---------------------------------------------------------------------------
# The surface the order was placed on
# ---------------------------------------------------------------------------
def test_an_order_is_a_bot_order_unless_the_surface_says_otherwise() -> None:
    draft = _draft()
    brief = gates.check_draft(draft)
    assert isinstance(brief, DraftReady)

    assert build_order(_ACCOUNT, draft, brief.brief, now=_NOW).channel is SaleChannel.BOT
    miniapp = build_order(_ACCOUNT, draft, brief.brief, now=_NOW, channel=SaleChannel.MINIAPP)
    assert miniapp.channel is SaleChannel.MINIAPP
    # The id is the draft's alone: the surface never changes which order a draft stands for.
    assert miniapp.id == ids.order_id_for(7, draft)


async def test_confirm_records_the_surface_on_the_queued_order(settings: Settings) -> None:
    log: list[str] = []
    queue = _Queue(log)
    progress = _Progress(log, address=_ADDRESS)
    service = _service(settings, log, queue=queue)

    outcome = await service.confirm(_ACCOUNT, _draft(), progress, channel=SaleChannel.WEB)
    default = await service.confirm(_ACCOUNT, _draft(), progress)

    assert isinstance(outcome, Queued)
    assert outcome.order.channel is SaleChannel.WEB
    assert isinstance(default, Queued)
    assert default.order.channel is SaleChannel.BOT
