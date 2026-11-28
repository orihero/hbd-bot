"""Tests for RhmtCheckoutProvider and CompositeCheckoutProvider."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from bayram.checkout import (
    CompositeCheckoutProvider,
    PaymentIntent,
    PaymentIntentOpener,
    PaymentIntentState,
    Product,
    Purchase,
    PurchaseRequest,
)
from bayram.contracts import Err, Language, Ok, Result, SaleChannel, err, ok
from bayram.errors import CheckoutError, CheckoutPausedError, PaymentError
from bayram.rhmt.client import RhmtInvoice
from bayram.rhmt.ports import RHMT_PROVIDER_NAME
from bayram.rhmt.provider import RhmtCheckoutProvider


class FakeOpener(PaymentIntentOpener):
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.should_fail = False

    async def open_intent(
        self,
        *,
        telegram_user_id: int,
        product: Product,
        amount_minor: int,
        currency: str,
        idempotency_key: str,
        language: str,
        merchant_id: str,
        is_sandbox: bool,
        plan_songs: int | None = None,
        plan_days: int | None = None,
        resume_order_id: Any | None = None,
        provider: str = "payme",
    ) -> Result[PaymentIntent]:
        self.calls.append(
            {
                "telegram_user_id": telegram_user_id,
                "product": product,
                "amount_minor": amount_minor,
                "currency": currency,
                "idempotency_key": idempotency_key,
                "language": language,
                "merchant_id": merchant_id,
                "is_sandbox": is_sandbox,
                "plan_songs": plan_songs,
                "plan_days": plan_days,
                "resume_order_id": resume_order_id,
                "provider": provider,
            }
        )
        if self.should_fail:
            return err(PaymentError("Failed to open intent in DB"))

        now = datetime.now(UTC)
        return ok(
            PaymentIntent(
                public_ref="ref_rhmt_123456",
                idempotency_key=idempotency_key,
                telegram_user_id=telegram_user_id,
                product=product,
                amount_minor=amount_minor,
                currency=currency,
                language=language,
                merchant_id=merchant_id,
                is_sandbox=is_sandbox,
                plan_songs=plan_songs,
                plan_days=plan_days,
                state=PaymentIntentState.PENDING,
                valid_until=now + timedelta(hours=12),
                settled_at=None,
                notified_at=None,
                resume_order_id=resume_order_id,
            )
        )


class FakeRhmtClient:
    def __init__(self) -> None:
        self.invoice_calls: list[dict[str, Any]] = []
        self.should_fail = False

    async def create_invoice(
        self,
        *,
        store_id: int,
        amount_minor: int,
        invoice_id: str,
        callback_url: str,
        return_url: str,
        language: str = "uz",
        ofd: list[dict[str, Any]] | None = None,
        ttl_s: int | None = None,
    ) -> Result[RhmtInvoice]:
        self.invoice_calls.append(
            {
                "ttl_s": ttl_s,
                "store_id": store_id,
                "amount_minor": amount_minor,
                "invoice_id": invoice_id,
                "callback_url": callback_url,
                "return_url": return_url,
                "language": language,
            }
        )
        if self.should_fail:
            return err(PaymentError("Rahmat API refused invoice creation"))

        return ok(
            RhmtInvoice(
                uuid="uuid-rhmt-xyz",
                invoice_id=invoice_id,
                amount_minor=amount_minor,
                checkout_url="https://app.rhmt.uz/uuid-rhmt-xyz",
                status="created",
                raw={},
            )
        )


class FakeInvoiceStore:
    """Records what the provider asked to store; can be told to fail or to find no open intent."""

    def __init__(self, *, answer: Result[bool] | None = None) -> None:
        self.calls: list[tuple[str, str]] = []
        self._answer: Result[bool] = answer if answer is not None else ok(True)

    async def record_invoice(
        self, *, public_ref: str, rhmt_uuid: str, now: datetime
    ) -> Result[bool]:
        self.calls.append((public_ref, rhmt_uuid))
        return self._answer


async def _not_paused() -> bool:
    return False


async def _is_paused() -> bool:
    return True


async def test_rhmt_checkout_provider_charge_single_song_success() -> None:
    opener = FakeOpener()
    client = FakeRhmtClient()

    provider = RhmtCheckoutProvider(
        opener=opener,
        client=client,  # type: ignore[arg-type]
        invoices=FakeInvoiceStore(),
        store_id=1010,
        callback_url="https://pay.bayrambot.uz/rhmt/callback",
        return_url="https://t.me/BayramBot",
        is_sandbox=True,
        plan_songs=12,
        plan_days=30,
        language_of=lambda: Language.UZ_LATN,
        paused=_not_paused,
    )

    req = PurchaseRequest(
        telegram_user_id=12345,
        product=Product.SINGLE,
        amount_minor=700000,
        currency="UZS",
        idempotency_key="topup:12345:s1:0",
    )

    res = await provider.charge(req)
    assert isinstance(res, Ok)
    purchase = res.value
    assert isinstance(purchase, Purchase)
    assert purchase.is_paid is False
    assert purchase.provider == RHMT_PROVIDER_NAME
    assert purchase.reference == "ref_rhmt_123456"
    assert purchase.checkout_url == "https://app.rhmt.uz/uuid-rhmt-xyz"

    # Verify opener call
    assert len(opener.calls) == 1
    assert opener.calls[0]["provider"] == RHMT_PROVIDER_NAME
    assert opener.calls[0]["merchant_id"] == "1010"

    # Verify invoice call
    assert len(client.invoice_calls) == 1
    assert client.invoice_calls[0]["invoice_id"] == "ref_rhmt_123456"
    assert client.invoice_calls[0]["amount_minor"] == 700000
    # The invoice dies with the intent: a payment after the intent expired was kept unsettled
    ttl_s = client.invoice_calls[0]["ttl_s"]
    assert 12 * 3600 - 60 <= ttl_s <= 12 * 3600


async def test_rhmt_checkout_provider_charge_starter_plan() -> None:
    opener = FakeOpener()
    client = FakeRhmtClient()

    provider = RhmtCheckoutProvider(
        opener=opener,
        client=client,  # type: ignore[arg-type]
        invoices=FakeInvoiceStore(),
        store_id=1010,
        callback_url="https://pay.bayrambot.uz/rhmt/callback",
        return_url="https://t.me/BayramBot",
        is_sandbox=False,
        plan_songs=12,
        plan_days=30,
        language_of=lambda: Language.RU,
        paused=_not_paused,
    )

    req = PurchaseRequest(
        telegram_user_id=12345,
        product=Product.STARTER,
        amount_minor=4900000,
        currency="UZS",
        idempotency_key="plan:starter:12345:s1:0",
    )

    res = await provider.charge(req)
    assert isinstance(res, Ok)
    assert opener.calls[0]["plan_songs"] == 12
    assert opener.calls[0]["plan_days"] == 30
    assert opener.calls[0]["is_sandbox"] is False
    assert opener.calls[0]["language"] == "ru"


async def test_rhmt_checkout_provider_paused_rail_refuses() -> None:
    opener = FakeOpener()
    client = FakeRhmtClient()

    provider = RhmtCheckoutProvider(
        opener=opener,
        client=client,  # type: ignore[arg-type]
        invoices=FakeInvoiceStore(),
        store_id=1010,
        callback_url="https://pay.bayrambot.uz/rhmt/callback",
        return_url="https://t.me/BayramBot",
        is_sandbox=True,
        plan_songs=12,
        plan_days=30,
        language_of=lambda: Language.UZ_LATN,
        paused=_is_paused,
    )

    req = PurchaseRequest(
        telegram_user_id=12345,
        product=Product.SINGLE,
        amount_minor=700000,
        currency="UZS",
        idempotency_key="topup:12345:s1:0",
    )

    res = await provider.charge(req)
    assert isinstance(res, Err)
    assert isinstance(res.error, CheckoutPausedError)
    assert len(opener.calls) == 0
    assert len(client.invoice_calls) == 0


async def test_rhmt_checkout_provider_opener_failure() -> None:
    opener = FakeOpener()
    opener.should_fail = True
    client = FakeRhmtClient()

    provider = RhmtCheckoutProvider(
        opener=opener,
        client=client,  # type: ignore[arg-type]
        invoices=FakeInvoiceStore(),
        store_id=1010,
        callback_url="https://pay.bayrambot.uz/rhmt/callback",
        return_url="https://t.me/BayramBot",
        is_sandbox=True,
        plan_songs=12,
        plan_days=30,
        language_of=lambda: Language.UZ_LATN,
        paused=_not_paused,
    )

    req = PurchaseRequest(
        telegram_user_id=12345,
        product=Product.SINGLE,
        amount_minor=700000,
        currency="UZS",
        idempotency_key="topup:12345:s1:0",
    )

    res = await provider.charge(req)
    assert isinstance(res, Err)
    assert len(client.invoice_calls) == 0


async def test_composite_checkout_provider_routing() -> None:
    class StubProvider:
        def __init__(self, name: str) -> None:
            self.name = name
            self.calls: list[PurchaseRequest] = []

        async def charge(self, request: PurchaseRequest) -> Result[Purchase]:
            self.calls.append(request)
            return ok(
                Purchase(
                    product=request.product,
                    amount_minor=request.amount_minor,
                    currency=request.currency,
                    is_paid=False,
                    provider=self.name,
                    reference="ref",
                    checkout_url=f"https://{self.name}.example.com",
                )
            )

    primary = StubProvider("rhmt")
    secondary = StubProvider("payme")
    composite = CompositeCheckoutProvider(primary=primary, secondary=secondary)

    # 1. No preferred_provider -> primary (Rahmat)
    req1 = PurchaseRequest(
        telegram_user_id=1,
        product=Product.SINGLE,
        amount_minor=700000,
        currency="UZS",
        idempotency_key="k1",
        preferred_provider=None,
    )
    res1 = await composite.charge(req1)
    assert isinstance(res1, Ok)
    assert res1.value.provider == "rhmt"
    assert len(primary.calls) == 1
    assert len(secondary.calls) == 0

    # 2. Explicit preferred_provider="rhmt" -> primary (Rahmat)
    req2 = PurchaseRequest(
        telegram_user_id=1,
        product=Product.SINGLE,
        amount_minor=700000,
        currency="UZS",
        idempotency_key="k2",
        preferred_provider="rhmt",
    )
    res2 = await composite.charge(req2)
    assert isinstance(res2, Ok)
    assert res2.value.provider == "rhmt"
    assert len(primary.calls) == 2
    assert len(secondary.calls) == 0

    # 3. Explicit preferred_provider="payme" -> secondary (Payme)
    req3 = PurchaseRequest(
        telegram_user_id=1,
        product=Product.SINGLE,
        amount_minor=700000,
        currency="UZS",
        idempotency_key="k3",
        preferred_provider="payme",
    )
    res3 = await composite.charge(req3)
    assert isinstance(res3, Ok)
    assert res3.value.provider == "payme"
    assert len(primary.calls) == 2
    assert len(secondary.calls) == 1


def _provider(client: FakeRhmtClient, invoices: FakeInvoiceStore) -> RhmtCheckoutProvider:
    return RhmtCheckoutProvider(
        opener=FakeOpener(),
        client=client,  # type: ignore[arg-type]
        invoices=invoices,
        store_id=1010,
        callback_url="https://pay.bayrambot.uz/rhmt/callback",
        return_url="https://t.me/BayramBot",
        is_sandbox=True,
        plan_songs=12,
        plan_days=30,
        language_of=lambda: Language.UZ_LATN,
        paused=_not_paused,
    )


def _single() -> PurchaseRequest:
    return PurchaseRequest(
        telegram_user_id=12345,
        product=Product.SINGLE,
        amount_minor=700000,
        currency="UZS",
        idempotency_key="topup:12345:s1:0",
    )


async def test_the_invoice_uuid_is_recorded_against_the_intent_before_the_link_is_handed_out() -> (
    None
):
    # §4.0 F5: the uuid is the only thing Rahmat's status endpoint can be asked about, so a
    # link the customer can pay must be a link the worker's poll can reconcile.
    invoices = FakeInvoiceStore()

    res = await _provider(FakeRhmtClient(), invoices).charge(_single())

    assert isinstance(res, Ok)
    assert invoices.calls == [("ref_rhmt_123456", "uuid-rhmt-xyz")]


async def test_a_link_whose_uuid_could_not_be_recorded_is_withheld() -> None:
    invoices = FakeInvoiceStore(answer=err(PaymentError("database unavailable")))

    res = await _provider(FakeRhmtClient(), invoices).charge(_single())

    assert isinstance(res, Err)
    assert isinstance(res.error, PaymentError)


async def test_a_link_for_an_intent_that_is_no_longer_open_is_withheld() -> None:
    invoices = FakeInvoiceStore(answer=ok(False))

    res = await _provider(FakeRhmtClient(), invoices).charge(_single())

    assert isinstance(res, Err)
    assert isinstance(res.error, CheckoutError)


async def test_no_uuid_is_recorded_when_rahmat_refuses_the_invoice() -> None:
    client = FakeRhmtClient()
    client.should_fail = True
    invoices = FakeInvoiceStore()

    res = await _provider(client, invoices).charge(_single())

    assert isinstance(res, Err)
    assert invoices.calls == []


class ReplayingOpener(FakeOpener):
    """``open_intent`` as the SQL ledger behaves: insert-or-ignore on the idempotency key.

    The first open under a key fixes the row's amount; a later open under the same key returns
    that row unchanged, whatever amount it was asked for.
    """

    def __init__(self) -> None:
        super().__init__()
        self._rows: dict[str, PaymentIntent] = {}

    async def open_intent(self, **kwargs: Any) -> Result[PaymentIntent]:
        key = kwargs["idempotency_key"]
        if key in self._rows:
            self.calls.append(dict(kwargs))
            return ok(self._rows[key])
        opened = await super().open_intent(**kwargs)
        if isinstance(opened, Ok):
            self._rows[key] = opened.value
        return opened


async def test_a_replayed_press_invoices_the_intents_amount_not_todays_price() -> None:
    # §4.0 F1 review: the price can move while a Rahmat link is outstanding (an operator
    # changing the configured price and restarting the bot). The second press reuses the
    # idempotency key, the ledger hands back the row opened at the earlier price, and the
    # callback checks the payment against THAT row — so the invoice must be for the row's
    # amount, or a paid invoice is refused as a mismatch.
    opener = ReplayingOpener()
    client = FakeRhmtClient()
    provider = RhmtCheckoutProvider(
        opener=opener,
        client=client,  # type: ignore[arg-type]
        invoices=FakeInvoiceStore(),
        store_id=1010,
        callback_url="https://pay.bayrambot.uz/rhmt/callback",
        return_url="https://t.me/BayramBot",
        is_sandbox=True,
        plan_songs=12,
        plan_days=30,
        language_of=lambda: Language.UZ_LATN,
        paused=_not_paused,
    )
    earlier = PurchaseRequest(
        telegram_user_id=12345,
        product=Product.SINGLE,
        amount_minor=490000,
        currency="UZS",
        idempotency_key="topup:12345:s1:0",
    )
    full_price = PurchaseRequest(
        telegram_user_id=12345,
        product=Product.SINGLE,
        amount_minor=700000,
        currency="UZS",
        idempotency_key="topup:12345:s1:0",
    )

    first = await provider.charge(earlier)
    second = await provider.charge(full_price)

    assert isinstance(first, Ok)
    assert isinstance(second, Ok)
    assert [c["amount_minor"] for c in client.invoice_calls] == [490000, 490000]
    # What the bot is told it will collect is what Rahmat was asked to collect.
    assert second.value.amount_minor == 490000
    assert second.value.reference == first.value.reference


async def test_a_price_cut_also_keeps_the_intents_amount() -> None:
    # The price LOWERED while a link is outstanding: the replay must not invoice the new, lower
    # price against a row opened at the higher one either.
    opener = ReplayingOpener()
    client = FakeRhmtClient()
    provider = RhmtCheckoutProvider(
        opener=opener,
        client=client,  # type: ignore[arg-type]
        invoices=FakeInvoiceStore(),
        store_id=1010,
        callback_url="https://pay.bayrambot.uz/rhmt/callback",
        return_url="https://t.me/BayramBot",
        is_sandbox=True,
        plan_songs=12,
        plan_days=30,
        language_of=lambda: Language.UZ_LATN,
        paused=_not_paused,
    )
    key = "topup:12345:s1:0"
    base = {"telegram_user_id": 12345, "product": Product.SINGLE, "currency": "UZS"}

    await provider.charge(PurchaseRequest(amount_minor=700000, idempotency_key=key, **base))  # type: ignore[arg-type]
    res = await provider.charge(PurchaseRequest(amount_minor=490000, idempotency_key=key, **base))  # type: ignore[arg-type]

    assert isinstance(res, Ok)
    assert [c["amount_minor"] for c in client.invoice_calls] == [700000, 700000]
    assert res.value.amount_minor == 700000


# ---------------------------------------------------------------------------
# A non-bot purchase records its channel (WEB_AND_MINI_APP_BUILD_PLAN §4.4)
# ---------------------------------------------------------------------------
class FakeChannelOpener(FakeOpener):
    """The web API's opener: the bot's call plus the channel and the web draft."""

    async def open_intent(
        self,
        *,
        channel: SaleChannel = SaleChannel.BOT,
        web_draft_id: UUID | None = None,
        **fields: Any,
    ) -> Result[PaymentIntent]:
        opened = await super().open_intent(**fields)
        self.calls[-1].update({"channel": channel, "web_draft_id": web_draft_id})
        return opened


def _web_single(draft_id: UUID) -> PurchaseRequest:
    return replace(_single(), channel=SaleChannel.WEB, web_draft_id=draft_id)


async def test_a_web_purchase_records_its_channel_and_draft_on_the_intent() -> None:
    # Arrange
    bot_side, web_side = FakeOpener(), FakeChannelOpener()
    provider = RhmtCheckoutProvider(
        opener=bot_side,
        client=FakeRhmtClient(),  # type: ignore[arg-type]
        invoices=FakeInvoiceStore(),
        store_id=1010,
        callback_url="https://pay.bayrambot.uz/rhmt/callback",
        return_url="https://t.me/BayramBot",
        is_sandbox=False,
        plan_songs=12,
        plan_days=30,
        language_of=lambda: Language.UZ_LATN,
        paused=_not_paused,
        channel_opener=web_side,
    )
    draft_id = uuid4()

    # Act
    charged = await provider.charge(_web_single(draft_id))

    # Assert — opened through the channel opener, never the bot's port.
    assert isinstance(charged, Ok)
    assert bot_side.calls == []
    assert web_side.calls[0]["channel"] is SaleChannel.WEB
    assert web_side.calls[0]["web_draft_id"] == draft_id


async def test_a_web_purchase_is_refused_by_a_provider_that_cannot_record_its_channel() -> None:
    # Arrange — the bot's provider: no channel opener.
    invoices = FakeInvoiceStore()
    client = FakeRhmtClient()
    provider = _provider(client, invoices)

    # Act
    charged = await provider.charge(_web_single(uuid4()))

    # Assert — refused before any intent or invoice exists.
    assert isinstance(charged, Err)
    assert isinstance(charged.error, CheckoutError)
    assert client.invoice_calls == []
    assert invoices.calls == []


async def test_a_bot_purchase_still_takes_the_bots_port() -> None:
    opener = FakeOpener()
    provider = RhmtCheckoutProvider(
        opener=opener,
        client=FakeRhmtClient(),  # type: ignore[arg-type]
        invoices=FakeInvoiceStore(),
        store_id=1010,
        callback_url="https://pay.bayrambot.uz/rhmt/callback",
        return_url="https://t.me/BayramBot",
        is_sandbox=True,
        plan_songs=12,
        plan_days=30,
        language_of=lambda: Language.UZ_LATN,
        paused=_not_paused,
        channel_opener=FakeChannelOpener(),
    )

    assert isinstance(await provider.charge(_single()), Ok)
    assert len(opener.calls) == 1
