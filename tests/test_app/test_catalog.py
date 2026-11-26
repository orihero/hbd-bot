"""``bayram.app.catalog``: the offer decision and the product price, at the channel-neutral call shape.

The bot's adapter over the same decision is pinned in ``tests/test_bot/test_build_offer.py``;
these assert the application-layer function directly, with no ``BotDeps`` in sight, because
that is how the web checkout will call it (WEB_AND_MINI_APP_BUILD_PLAN §4.1).
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime

import pytest

from bayram.app.catalog import (
    RENDER_COST,
    STUB_RAIL,
    Pricing,
    build_offer,
    effective_price,
    offered_rails,
)
from bayram.checkout import Product
from bayram.contracts import err, ok
from bayram.entitlements import CreditBalance
from bayram.errors import ValidationError

_PRICING = Pricing(
    single_amount_minor=1_500_000,
    plan_amount_minor=4_900_000,
    plan_songs=12,
    plan_days=30,
    is_plan_sold=True,
    currency="UZS",
)


def _balance(**overrides: object) -> CreditBalance:
    fields: dict[str, object] = {
        "telegram_user_id": 1,
        "credits": 0,
        "in_flight": 0,
        "is_blocked": False,
    }
    fields.update(overrides)
    return CreditBalance.model_validate(fields)


def test_no_pricing_means_no_offer() -> None:
    assert build_offer(ok(_balance()), None) is None


def test_no_meter_or_an_unreadable_meter_means_no_offer() -> None:
    assert build_offer(None, _PRICING) is None
    assert build_offer(err(ValidationError("down")), _PRICING) is None


@pytest.mark.parametrize(
    ("credits", "is_blocked", "paywalled"),
    [
        (0, False, True),
        (RENDER_COST - 1, False, True),
        (RENDER_COST, False, False),
        (5, False, False),
        (0, True, False),
    ],
)
def test_the_paywall_is_drawn_only_for_an_unblocked_account_that_cannot_afford_a_render(
    credits: int, is_blocked: bool, paywalled: bool
) -> None:
    offer = build_offer(ok(_balance(credits=credits, is_blocked=is_blocked)), _PRICING)

    assert offer is not None
    assert offer.is_paywalled is paywalled
    assert offer.credits == credits


def test_a_plan_is_offered_only_when_sold_and_none_is_running() -> None:
    ends_at = datetime(2026, 10, 6, 23, 30, tzinfo=UTC)

    fresh = build_offer(ok(_balance()), _PRICING)
    running = build_offer(ok(_balance(plan_songs_left=3, plan_ends_at=ends_at)), _PRICING)
    withdrawn = build_offer(ok(_balance()), replace(_PRICING, is_plan_sold=False))

    assert fresh is not None and fresh.is_plan_offered and fresh.plan_ends_on is None
    assert running is not None and not running.is_plan_offered
    assert running.plan_ends_on == "2026-10-06"
    assert running.plan_songs_left == 3
    assert withdrawn is not None and not withdrawn.is_plan_offered


def test_rails_default_to_the_stub_and_follow_the_wired_order() -> None:
    stub = build_offer(ok(_balance()), _PRICING)
    wired = build_offer(
        ok(_balance()),
        _PRICING,
        wired_rails=("payme", "rhmt"),
        enabled_rails=("rhmt",),
    )

    assert stub is not None and stub.rails == (STUB_RAIL,) and stub.primary_rail == STUB_RAIL
    assert wired is not None and wired.rails == ("rhmt",) and wired.primary_rail == "payme"
    # The generic buttons stand only for the first wired rail, which is switched off here.
    assert wired.generic_rail is None


def test_offered_rails() -> None:
    assert offered_rails((), None) == (STUB_RAIL,)
    assert offered_rails((), ("payme",)) == (STUB_RAIL,)
    assert offered_rails(("payme", "rhmt"), None) == ("payme", "rhmt")
    assert offered_rails(("payme", "rhmt"), ("rhmt", "payme")) == ("payme", "rhmt")
    assert offered_rails(("payme", "rhmt"), ()) == ()


def test_effective_price_is_the_configured_amount_per_product() -> None:
    assert effective_price(_PRICING, Product.SINGLE) == 1_500_000
    assert effective_price(_PRICING, Product.STARTER) == 4_900_000
