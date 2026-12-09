"""Direct tests for the Confirm handler's private gates, written BEFORE they moved.

WEB_AND_MINI_APP_BUILD_PLAN §4.1 asks for these first: ``_refusal_for``, ``_meter_unreadable``,
``_sells`` and ``checkout._resumable_order_id`` had no direct test, only the end-to-end bot
suites that reach them through a press. They are pinned here at the bot's own import paths, so
the same assertions keep holding after the logic moves into ``bayram.app.ordering``.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from bayram.bot.deps import BotDeps
from bayram.bot.draft import WizardDraft
from bayram.bot.handlers import checkout, confirm
from bayram.bot.order_id import order_id_for
from bayram.bot.pricing import Pricing
from bayram.config import Settings
from bayram.contracts import Genre, Language, Occasion, VoiceGender
from bayram.entitlements import (
    CreditBalance,
    EntitlementError,
    InsufficientCreditsError,
    TooManyOrdersInFlightError,
    resolve_entitlement_policy,
)
from bayram.errors import StorageError
from tests.conftest import make_lyrics, make_name
from tests.test_bot.conftest import FakePurchases, RecordingContentWriter, RecordingSubmitter

_NOW = datetime(2026, 3, 21, 9, 0, 0, tzinfo=UTC)

_PRICING = Pricing(
    single_amount_minor=700_000,
    plan_amount_minor=4_900_000,
    plan_songs=12,
    plan_days=30,
    is_plan_sold=False,
    currency="UZS",
)


def _balance(**overrides: object) -> CreditBalance:
    fields: dict[str, object] = {
        "telegram_user_id": 7,
        "credits": 1,
        "in_flight": 0,
        "is_blocked": False,
    }
    fields.update(overrides)
    return CreditBalance.model_validate(fields)


def _complete_draft(**changes: object) -> WizardDraft:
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
# _refusal_for — pure; severity order block > in-flight > balance (behind the flag)
# ---------------------------------------------------------------------------
def test_an_account_in_good_standing_is_not_refused(settings: Settings) -> None:
    assert confirm._refusal_for(_balance(), settings=settings, now=_NOW) is None


def test_a_block_outranks_every_other_refusal(settings: Settings) -> None:
    refusal = confirm._refusal_for(
        _balance(is_blocked=True, in_flight=9, credits=0), settings=settings, now=_NOW
    )

    assert type(refusal) is EntitlementError
    assert refusal.context == {"telegram_user_id": 7}


def test_the_in_flight_cap_refuses_before_the_balance(settings: Settings) -> None:
    limit = resolve_entitlement_policy(settings).max_orders_in_flight
    enforced = settings.model_copy(update={"credits_enforced": True})

    refusal = confirm._refusal_for(
        _balance(in_flight=limit, credits=0), settings=enforced, now=_NOW
    )

    assert isinstance(refusal, TooManyOrdersInFlightError)
    assert refusal.context == {"in_flight": limit, "limit": limit}


def test_one_below_the_in_flight_cap_passes(settings: Settings) -> None:
    limit = resolve_entitlement_policy(settings).max_orders_in_flight

    assert confirm._refusal_for(_balance(in_flight=limit - 1), settings=settings, now=_NOW) is None


def test_a_dark_meter_never_refuses_on_balance(settings: Settings) -> None:
    dark = settings.model_copy(update={"credits_enforced": False})

    assert confirm._refusal_for(_balance(credits=0), settings=dark, now=_NOW) is None


def test_an_enforced_meter_refuses_an_empty_account_with_the_next_window(
    settings: Settings,
) -> None:
    enforced = settings.model_copy(update={"credits_enforced": True})

    refusal = confirm._refusal_for(_balance(credits=0), settings=enforced, now=_NOW)

    assert isinstance(refusal, InsufficientCreditsError)
    assert refusal.context["balance"] == 0
    assert refusal.context["needed"] == 1
    opens = refusal.context["next_grant_at"]
    assert isinstance(opens, str)
    assert len(opens) == 10  # a plain YYYY-MM-DD date, never an instant
    assert opens > _NOW.date().isoformat()


def test_an_enforced_meter_lets_one_credit_through(settings: Settings) -> None:
    enforced = settings.model_copy(update={"credits_enforced": True})

    assert confirm._refusal_for(_balance(credits=1), settings=enforced, now=_NOW) is None


# ---------------------------------------------------------------------------
# _sells / _meter_unreadable
# ---------------------------------------------------------------------------
def _deps(settings: Settings, **fields: object) -> BotDeps:
    return BotDeps(
        settings=settings,
        submitter=RecordingSubmitter(),
        content=RecordingContentWriter(),
        **fields,  # type: ignore[arg-type]
    )


def test_a_deployment_sells_only_with_both_purchases_and_pricing(settings: Settings) -> None:
    assert confirm._sells(_deps(settings)) is False
    assert confirm._sells(_deps(settings, purchases=FakePurchases())) is False
    assert confirm._sells(_deps(settings, pricing=_PRICING)) is False
    assert confirm._sells(_deps(settings, purchases=FakePurchases(), pricing=_PRICING)) is True


def test_an_unreadable_meter_is_a_storage_error_not_an_entitlement_refusal() -> None:
    draft = _complete_draft()
    brief = draft.to_brief()
    assert not isinstance(brief, Exception)
    order_id = order_id_for(7, draft)

    class _Order:
        id = order_id
        telegram_user_id = 7

    error = confirm._meter_unreadable(_Order())  # type: ignore[arg-type]

    assert type(error) is StorageError
    assert not isinstance(error, EntitlementError)
    assert error.context == {"order_id": str(order_id), "telegram_user_id": 7}


# ---------------------------------------------------------------------------
# checkout._resumable_order_id — the Confirm handler's two draft gates, in its order
# ---------------------------------------------------------------------------
def test_a_complete_draft_with_an_approved_lyric_resumes_under_its_own_order_id() -> None:
    draft = _complete_draft()

    assert checkout._resumable_order_id(7, draft) == order_id_for(7, draft)


def test_a_draft_without_an_approved_lyric_resumes_nothing() -> None:
    assert checkout._resumable_order_id(7, _complete_draft(lyrics=None)) is None


@pytest.mark.parametrize("missing", ["occasion", "genre", "vocal_gender", "recipient"])
def test_an_incomplete_draft_resumes_nothing(missing: str) -> None:
    draft = _complete_draft().model_copy(update={missing: None})

    assert checkout._resumable_order_id(7, draft) is None


def test_the_order_id_is_per_customer_and_per_run() -> None:
    draft = _complete_draft()

    assert order_id_for(7, draft) == order_id_for(7, draft)
    assert order_id_for(7, draft) != order_id_for(8, draft)
    assert order_id_for(7, draft) != order_id_for(7, draft.model_copy(update={"session_id": "x"}))
