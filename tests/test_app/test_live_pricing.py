"""Live pricing: the operator's commerce settings reach the checkout without a restart (D34).

``Pricing.from_commerce`` lays the live settings over env; ``build_offer`` draws no button for
a song switched off for sale; ``CheckoutService`` refuses it with ``not_for_sale`` before any
charge, charges the live price otherwise, and quotes the INTENT's amount on a replay; and
``AppServices.live_pricing`` reads the reader once per call, falling back to the boot-time
catalogue when no reader is wired.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from typing import Any, cast

from bayram.app.catalog import Pricing, build_offer
from bayram.app.checkout import CheckoutService, CheckoutUnavailable, PaymentStarted
from bayram.app.identity import Account
from bayram.app.services import AppServices
from bayram.checkout import Product, Purchase, PurchaseRequest, StubCheckoutProvider
from bayram.commerce.settings import CommerceSettings, commerce_defaults
from bayram.config import Settings
from bayram.contracts import Language, Result, ok
from bayram.entitlements import CreditBalance
from bayram.payments import NoopPaymentProvider

_ACCOUNT = Account(telegram_user_id=7, ui_language=Language.EN)
_LIVE_PRICE = 2_000_000


def _clock() -> datetime:
    return datetime(2026, 12, 9, tzinfo=UTC)


def _commerce(settings: Settings, **changes: Any) -> CommerceSettings:
    return replace(commerce_defaults(settings), version=3, **changes)


class _Reader:
    """A ``CommerceSettingsReader`` stand-in: one fixed snapshot, and a count of the reads."""

    def __init__(self, snapshot: CommerceSettings) -> None:
        self.snapshot = snapshot
        self.reads = 0

    async def current(self) -> CommerceSettings:
        self.reads += 1
        return self.snapshot


class _Rail:
    """A redirect rail whose intent was opened EARLIER at ``intent_amount`` (a replay)."""

    name = "rhmt"

    def __init__(self, *, intent_amount: int | None = None) -> None:
        self.requests: list[PurchaseRequest] = []
        self._intent_amount = intent_amount

    async def charge(self, request: PurchaseRequest) -> Result[Purchase]:
        self.requests.append(request)
        amount = request.amount_minor if self._intent_amount is None else self._intent_amount
        return ok(
            Purchase(
                product=request.product,
                provider=self.name,
                reference="ref-1",
                amount_minor=amount,
                currency=request.currency,
                is_paid=False,
                checkout_url="https://pay.example/ref-1",
            )
        )


def _balance(credits: int = 0) -> Result[CreditBalance]:
    return ok(CreditBalance(telegram_user_id=7, credits=credits, in_flight=0, is_blocked=False))


# ---------------------------------------------------------------------------
# Pricing.from_commerce
# ---------------------------------------------------------------------------
def test_from_commerce_overrides_the_single_price_and_the_sale_switch(settings: Settings) -> None:
    live = Pricing.from_commerce(
        settings, _commerce(settings, song_price_minor=_LIVE_PRICE, song_sale_enabled=False)
    )

    assert live.single_amount_minor == _LIVE_PRICE
    assert live.single_amount == "20\u00a0000"
    assert live.is_single_sold is False
    # Everything the commerce settings do not own is still env.
    env = Pricing.from_settings(settings)
    assert replace(live, single_amount_minor=env.single_amount_minor, is_single_sold=True) == env


def test_from_commerce_with_nothing_set_is_the_env_catalogue(settings: Settings) -> None:
    assert Pricing.from_commerce(settings, commerce_defaults(settings)) == Pricing.from_settings(
        settings
    )


# ---------------------------------------------------------------------------
# build_offer
# ---------------------------------------------------------------------------
def test_a_song_not_for_sale_offers_no_rail_and_is_still_paywalled(settings: Settings) -> None:
    sold = Pricing.from_settings(settings)
    unsold = replace(sold, is_single_sold=False)

    on = build_offer(_balance(), sold, wired_rails=("rhmt", "payme"))
    off = build_offer(_balance(), unsold, wired_rails=("rhmt", "payme"))

    assert on is not None and off is not None
    assert on.rails == ("rhmt", "payme")
    assert off.rails == ()
    assert off.generic_rail is None
    assert off.is_paywalled is on.is_paywalled is True
    # A credit holder is unaffected: no paywall either way.
    holder = build_offer(_balance(credits=1), unsold, wired_rails=("rhmt",))
    assert holder is not None and holder.is_paywalled is False


def test_a_stub_deployment_with_the_song_off_offers_no_rail_either(settings: Settings) -> None:
    off = build_offer(_balance(), replace(Pricing.from_settings(settings), is_single_sold=False))

    assert off is not None
    assert off.rails == ()


# ---------------------------------------------------------------------------
# CheckoutService
# ---------------------------------------------------------------------------
def _service(pricing: Pricing, rail: _Rail) -> CheckoutService:
    return CheckoutService(
        checkout=rail, purchases=cast(Any, object()), pricing=pricing, wired_rails=("rhmt",)
    )


async def test_start_charges_the_live_price(settings: Settings) -> None:
    rail = _Rail()
    live = Pricing.from_commerce(settings, _commerce(settings, song_price_minor=_LIVE_PRICE))

    outcome = await _service(live, rail).start(_ACCOUNT, Product.SINGLE, None, "rhmt", "k")

    assert isinstance(outcome, PaymentStarted)
    assert [r.amount_minor for r in rail.requests] == [_LIVE_PRICE]
    assert outcome.amount_minor == _LIVE_PRICE


async def test_a_song_not_for_sale_is_refused_before_any_charge(settings: Settings) -> None:
    rail = _Rail()
    unsold = replace(Pricing.from_settings(settings), is_single_sold=False)
    service = _service(unsold, rail)

    outcome = await service.start(_ACCOUNT, Product.SINGLE, None, "rhmt", "k")

    assert outcome == CheckoutUnavailable("not_for_sale")
    assert service.unavailable("rhmt", Product.SINGLE) == CheckoutUnavailable("not_for_sale")
    # The deployment-and-rail question alone is unchanged; the PLAN is not the song.
    assert service.unavailable("rhmt") is None
    assert service.unavailable("rhmt", Product.STARTER) is None
    assert rail.requests == []


async def test_a_replayed_intent_quotes_the_amount_it_was_opened_at(settings: Settings) -> None:
    # The intent was opened at the env price; the operator has since raised it. The rail
    # hands the ORIGINAL intent back (insert-or-ignore on the key) and will collect that.
    opened_at = settings.single_song_price_minor
    rail = _Rail(intent_amount=opened_at)
    live = Pricing.from_commerce(settings, _commerce(settings, song_price_minor=_LIVE_PRICE))
    assert opened_at != _LIVE_PRICE

    outcome = await _service(live, rail).start(_ACCOUNT, Product.SINGLE, None, "rhmt", "k")

    assert isinstance(outcome, PaymentStarted)
    assert outcome.amount_minor == outcome.purchase.amount_minor == opened_at


# ---------------------------------------------------------------------------
# AppServices.live_pricing and the builders
# ---------------------------------------------------------------------------
def _services(settings: Settings, **fields: Any) -> AppServices:
    defaults: dict[str, Any] = {
        "settings": settings,
        "payment": NoopPaymentProvider(),
        "checkout": StubCheckoutProvider(),
        "amount_minor": settings.single_song_price_minor,
        "currency": settings.kit_currency,
        "pricing": Pricing.from_settings(settings),
        "purchases": object(),
    }
    return AppServices(**{**defaults, **fields})


async def test_live_pricing_without_a_reader_is_the_boot_catalogue(settings: Settings) -> None:
    services = _services(settings)

    assert await services.live_pricing() is services.pricing


async def test_live_pricing_reads_the_reader_once_per_call(settings: Settings) -> None:
    reader = _Reader(_commerce(settings, song_price_minor=_LIVE_PRICE))
    services = _services(settings, commerce=reader)

    live = await services.live_pricing()

    assert live is not None and live.single_amount_minor == _LIVE_PRICE
    assert reader.reads == 1
    # The render gate's quote stays on env, by design.
    ordering = services.ordering(queue=cast(Any, object()), clock=_clock, pricing=live)
    assert ordering.amount_minor == settings.single_song_price_minor
    assert ordering.pricing == live
    assert services.checkout_service(pricing=live).pricing == live


async def test_live_pricing_never_makes_a_non_selling_deployment_sell(settings: Settings) -> None:
    reader = _Reader(_commerce(settings, song_price_minor=_LIVE_PRICE))

    assert await _services(settings, purchases=None, commerce=reader).live_pricing() is None
    assert await _services(settings, pricing=None, commerce=reader).live_pricing() is None
    assert reader.reads == 0
