"""``handlers.balance.build_offer``: which checkout face the Confirm and /balance screens wear.

Until WEB_AND_MINI_APP_BUILD_PLAN §4.1 this decision had no direct test — it was asserted only
through the end-to-end checkout walkers. These pin it at the bot's own call shape (``deps``) so
the move of the decision into the application layer cannot change a single answer.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime

from bayram.bot.deps import BotDeps
from bayram.bot.handlers.balance import _offered_rails, build_offer
from bayram.bot.pricing import Pricing
from bayram.contracts import err, ok
from bayram.entitlements import CreditBalance
from bayram.errors import ValidationError
from tests.test_bot.conftest import FakePurchases

_PRICING = Pricing(
    single_amount_minor=1_500_000,
    plan_amount_minor=4_900_000,
    plan_songs=12,
    plan_days=30,
    is_plan_sold=True,
    currency="UZS",
)


def _balance(
    *,
    credits: int = 0,
    is_blocked: bool = False,
    plan_songs_left: int = 0,
    plan_ends_at: datetime | None = None,
) -> CreditBalance:
    return CreditBalance(
        telegram_user_id=1,
        credits=credits,
        in_flight=0,
        is_blocked=is_blocked,
        plan_songs_left=plan_songs_left,
        plan_ends_at=plan_ends_at,
    )


def _selling(deps: BotDeps, *, rails: tuple[str, ...] = ()) -> BotDeps:
    return replace(deps, purchases=FakePurchases(), pricing=_PRICING, checkout_rails=rails)


def test_a_deployment_that_does_not_sell_gets_no_offer(deps: BotDeps) -> None:
    assert build_offer(ok(_balance()), deps) is None
    assert build_offer(ok(_balance()), replace(deps, pricing=_PRICING)) is None
    assert build_offer(ok(_balance()), replace(deps, purchases=FakePurchases())) is None


def test_no_meter_or_a_failed_read_gets_no_offer(deps: BotDeps) -> None:
    selling = _selling(deps)

    assert build_offer(None, selling) is None
    assert build_offer(err(ValidationError("meter down")), selling) is None


def test_an_empty_account_is_paywalled_and_offered_the_plan(deps: BotDeps) -> None:
    offer = build_offer(ok(_balance(credits=0)), _selling(deps))

    assert offer is not None
    assert offer.is_paywalled
    assert offer.credits == 0
    assert offer.is_plan_offered
    assert offer.plan_ends_on is None
    assert offer.pricing is _PRICING
    assert offer.rails == ("stub",)
    assert offer.primary_rail == "stub"


def test_an_account_with_a_credit_is_not_paywalled(deps: BotDeps) -> None:
    offer = build_offer(ok(_balance(credits=1)), _selling(deps))

    assert offer is not None
    assert not offer.is_paywalled


def test_a_blocked_account_is_never_paywalled(deps: BotDeps) -> None:
    offer = build_offer(ok(_balance(credits=0, is_blocked=True)), _selling(deps))

    assert offer is not None
    assert not offer.is_paywalled


def test_a_running_or_spent_plan_is_not_offered_a_second_plan(deps: BotDeps) -> None:
    ends_at = datetime(2026, 10, 6, 12, 0, tzinfo=UTC)

    offer = build_offer(ok(_balance(plan_songs_left=0, plan_ends_at=ends_at)), _selling(deps))

    assert offer is not None
    assert not offer.is_plan_offered
    assert offer.plan_ends_on == "2026-10-06"


def test_a_withdrawn_plan_is_not_offered(deps: BotDeps) -> None:
    withdrawn = replace(_selling(deps), pricing=replace(_PRICING, is_plan_sold=False))

    offer = build_offer(ok(_balance()), withdrawn)

    assert offer is not None
    assert not offer.is_plan_offered


def test_wired_rails_are_filtered_by_the_switch_in_wired_order(deps: BotDeps) -> None:
    selling = _selling(deps, rails=("payme", "rhmt", "checkoutuz"))

    every = build_offer(ok(_balance()), selling)
    some = build_offer(ok(_balance()), selling, enabled_rails=("checkoutuz", "payme"))
    none = build_offer(ok(_balance()), selling, enabled_rails=())

    assert every is not None and every.rails == ("payme", "rhmt", "checkoutuz")
    assert some is not None and some.rails == ("payme", "checkoutuz")
    assert none is not None and none.rails == ()
    # The primary rail is the first WIRED rail whether or not it is switched on.
    assert none.primary_rail == "payme"


def test_offered_rails_never_filters_the_stub() -> None:
    assert _offered_rails((), None) == ("stub",)
    assert _offered_rails((), ()) == ("stub",)
    assert _offered_rails(("payme", "rhmt"), None) == ("payme", "rhmt")
    assert _offered_rails(("payme", "rhmt"), ("rhmt",)) == ("rhmt",)
    assert _offered_rails(("payme",), ("rhmt",)) == ()
