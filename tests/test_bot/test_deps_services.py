"""``BotDeps`` takes its domain half from ``AppServices`` (WEB_AND_MINI_APP_BUILD_PLAN §4.5).

``BotDeps.from_services`` spreads the bundle onto the flat fields the bot suite constructs by
keyword, and ``BotDeps.app_services`` folds them back, so a handler's service is built by the
same builder the web surface uses and a test that swaps a port on ``deps`` is still honoured.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any, cast

from bayram.app.catalog import Pricing
from bayram.app.lyrics import FAIL_OPEN
from bayram.app.services import AppServices
from bayram.bot.deps import BotDeps
from bayram.bot.handlers import commands, confirm, lyrics
from bayram.bot.handlers.lyrics import MAX_LYRIC_WRITES
from bayram.checkout import StubCheckoutProvider
from bayram.config import Settings
from bayram.contracts import Result, ok
from bayram.payments import NoopPaymentProvider
from tests.test_bot.conftest import FakePurchases, RecordingContentWriter, RecordingSubmitter


async def _rail_on(rail: str) -> bool:
    return True


def _services(settings: Settings) -> AppServices:
    return AppServices(
        settings=settings,
        payment=NoopPaymentProvider(),
        checkout=StubCheckoutProvider(),
        amount_minor=settings.single_song_price_minor,
        currency=settings.kit_currency,
        pricing=Pricing.from_settings(settings),
        credits=cast(Any, object()),
        lyric_budget=cast(Any, object()),
        profiles=cast(Any, object()),
        purchases=FakePurchases(),
        intents=cast(Any, object()),
        checkout_rails=("rhmt", "checkoutuz"),
        rail_enabled=_rail_on,
    )


def _deps(services: AppServices, settings: Settings) -> BotDeps:
    return BotDeps.from_services(
        services,
        settings=settings,
        submitter=RecordingSubmitter(),
        content=RecordingContentWriter(),
    )


def test_the_domain_half_round_trips_through_bot_deps(settings: Settings) -> None:
    services = _services(settings)

    deps = _deps(services, settings)

    assert deps.app_services == services
    assert deps.entitlements is services.credits
    assert deps.rail_enabled_reader is services.rail_enabled
    assert deps.checkout_rails == ("rhmt", "checkoutuz")


def test_the_handlers_build_their_services_from_the_bundle(settings: Settings) -> None:
    services = _services(settings)
    deps = _deps(services, settings)

    assert confirm.ordering_service(deps) == services.ordering(
        queue=deps.submitter, clock=deps.clock
    )
    assert lyrics._lyric_service(deps) == services.lyrics(
        writer=deps.content,
        clock=deps.clock,
        on_budget_gap=FAIL_OPEN,
        max_writes=MAX_LYRIC_WRITES,
    )
    assert commands._erasure_ports(deps) == services.erasure_ports(tickets=deps.support_erasure)


def test_a_port_swapped_on_deps_reaches_the_service_built_from_it(settings: Settings) -> None:
    deps = replace(_deps(_services(settings), settings), purchases=None)

    built = confirm.ordering_service(deps)

    assert built.sells is False
    assert built.pricing is None


def test_forget_reaches_the_web_surfaces_erasure_arms(settings: Settings) -> None:
    # Arrange — WEB_AND_MINI_APP_BUILD_PLAN §4.4: the bot's /forget erases what the web holds.
    class _Arm:
        name = "web_drafts"

        async def erase(self, telegram_user_id: int) -> Result[None]:
            return ok(None)

    arm = _Arm()
    deps = replace(_deps(_services(settings), settings), erasure_arms=(arm,))

    # Act
    ports = commands._erasure_ports(deps)

    # Assert
    assert tuple(ports.extra_arms) == (arm,)
