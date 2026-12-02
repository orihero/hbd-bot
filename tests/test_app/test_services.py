"""``AppServices``: one bundle of domain ports, four builders (WEB_AND_MINI_APP_BUILD_PLAN §4.5).

The builders are the single place each application-layer service is assembled from the ports,
so these tests pin what each one hands through, including the one conditional — the ordering
service quotes prices only when the deployment can grant a purchase.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, cast

from bayram.app.catalog import Pricing
from bayram.app.checkout import CheckoutService
from bayram.app.erasure import ErasurePorts
from bayram.app.lyrics import FAIL_CLOSED, MAX_LYRIC_WRITES, LyricService
from bayram.app.ordering import OrderingService
from bayram.app.services import AppServices
from bayram.checkout import StubCheckoutProvider
from bayram.config import Settings
from bayram.payments import NoopPaymentProvider

_NOW = datetime(2026, 11, 27, 12, 0, tzinfo=UTC)


def _clock() -> datetime:
    return _NOW


async def _rail_on(rail: str) -> bool:
    return True


def _services(settings: Settings, **fields: Any) -> AppServices:
    defaults: dict[str, Any] = {
        "settings": settings,
        "payment": NoopPaymentProvider(),
        "checkout": StubCheckoutProvider(),
        "amount_minor": settings.single_song_price_minor,
        "currency": settings.kit_currency,
        "pricing": Pricing.from_settings(settings),
        "checkout_rails": ("rhmt",),
        "rail_enabled": _rail_on,
    }
    return AppServices(**{**defaults, **fields})


def test_a_selling_bundle_builds_an_ordering_service_that_quotes_its_prices(
    settings: Settings,
) -> None:
    meter, purchases, queue = object(), object(), object()
    services = _services(settings, credits=meter, purchases=purchases)

    built = services.ordering(queue=cast(Any, queue), clock=_clock)

    assert services.sells is True
    assert built == OrderingService(
        settings=settings,
        queue=cast(Any, queue),
        payment=services.payment,
        clock=_clock,
        amount_minor=settings.single_song_price_minor,
        currency=settings.kit_currency,
        meter=cast(Any, meter),
        sells=True,
        pricing=services.pricing,
        wired_rails=("rhmt",),
    )


def test_a_bundle_that_cannot_grant_quotes_no_price_and_does_not_sell(settings: Settings) -> None:
    services = _services(settings, purchases=None)

    built = services.ordering(queue=cast(Any, object()), clock=_clock)

    assert services.sells is False
    assert built.sells is False
    assert built.pricing is None


def test_the_checkout_service_holds_the_bundles_rail_ledger_and_prices(settings: Settings) -> None:
    purchases = object()
    services = _services(settings, purchases=purchases)

    assert services.checkout_service() == CheckoutService(
        checkout=services.checkout,
        purchases=cast(Any, purchases),
        pricing=services.pricing,
        wired_rails=("rhmt",),
    )


def test_the_lyric_service_takes_the_budget_from_the_bundle_and_the_policy_from_the_surface(
    settings: Settings,
) -> None:
    budget, writer = object(), object()
    services = _services(settings, lyric_budget=budget)

    built = services.lyrics(writer=cast(Any, writer), clock=_clock, on_budget_gap=FAIL_CLOSED)

    assert built == LyricService(
        writer=cast(Any, writer),
        budget=cast(Any, budget),
        clock=_clock,
        on_budget_gap=FAIL_CLOSED,
        max_writes=MAX_LYRIC_WRITES,
    )


def test_the_erasure_ports_reach_profile_and_credits_plus_the_surfaces_own(
    settings: Settings,
) -> None:
    profiles, credits, tickets = object(), object(), object()
    services = _services(settings, profiles=profiles, credits=credits)

    assert services.erasure_ports(tickets=cast(Any, tickets)) == ErasurePorts(
        profiles=cast(Any, profiles), credits=cast(Any, credits), tickets=cast(Any, tickets)
    )
    assert services.erasure_ports() == ErasurePorts(
        profiles=cast(Any, profiles), credits=cast(Any, credits)
    )
