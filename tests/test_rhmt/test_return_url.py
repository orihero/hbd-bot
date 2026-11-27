"""Per-purchase return URLs: derived server-side, used ahead of the process value.

WEB_AND_MINI_APP_BUILD_PLAN §4.2 item 1. A bot purchase keeps the process-wide URL byte for
byte; a web or Mini App purchase lands on its own order, built from a fixed allow-list over the
intent's own ``public_ref``.
"""

from __future__ import annotations

from typing import Any

import pytest

from bayram.app.checkout import SaleChannel, return_url_for, return_url_resolver
from bayram.checkout import Product, PurchaseRequest
from bayram.contracts import Err, Language, Ok
from bayram.errors import CheckoutError
from bayram.rhmt.provider import RhmtCheckoutProvider
from tests.test_rhmt.test_provider import FakeInvoiceStore, FakeOpener, FakeRhmtClient

_PROCESS_URL = "https://t.me/BayramBot"


async def _not_paused() -> bool:
    return False


def _provider(client: FakeRhmtClient) -> RhmtCheckoutProvider:
    return RhmtCheckoutProvider(
        opener=FakeOpener(),
        client=client,  # type: ignore[arg-type]
        invoices=FakeInvoiceStore(),
        store_id=1010,
        callback_url="https://pay.bayrambot.uz/rhmt/callback",
        return_url=_PROCESS_URL,
        is_sandbox=True,
        plan_songs=12,
        plan_days=30,
        language_of=lambda: Language.UZ_LATN,
        paused=_not_paused,
    )


def _request(**extra: Any) -> PurchaseRequest:
    return PurchaseRequest(
        telegram_user_id=12345,
        product=Product.SINGLE,
        amount_minor=700000,
        currency="UZS",
        idempotency_key="topup:12345:s1:0",
        **extra,
    )


# -- the derivation ----------------------------------------------------------
def test_the_web_and_miniapp_urls_are_the_allow_listed_templates() -> None:
    ref = "0123456789abcdef01234567"
    assert return_url_for(SaleChannel.WEB, ref) == f"https://app.bayrambot.uz/o/{ref}"
    assert (
        return_url_for(SaleChannel.MINIAPP, ref)
        == f"https://t.me/bayram_uzbot/app?startapp=o_{ref}"
    )


def test_the_bot_channel_means_the_process_value() -> None:
    assert return_url_for(SaleChannel.BOT, "abc") is None
    assert return_url_resolver(SaleChannel.BOT) is None


@pytest.mark.parametrize(
    "ref",
    ["", "a/b", "../x", "a?b=c", "a#b", "a b", "a.evil.com", "x" * 63, "é"],
)
def test_a_reference_that_is_not_a_plain_token_is_refused(ref: str) -> None:
    with pytest.raises(ValueError):
        return_url_for(SaleChannel.WEB, ref)
    with pytest.raises(ValueError):
        return_url_for(SaleChannel.MINIAPP, ref)


def test_the_miniapp_startapp_parameter_stays_within_telegrams_limit() -> None:
    url = return_url_for(SaleChannel.MINIAPP, "x" * 62)
    assert url is not None
    assert len(url.split("startapp=", 1)[1]) == 64


def test_an_unknown_channel_is_refused() -> None:
    with pytest.raises(ValueError):
        return_url_for("https://evil.example", "abc")  # type: ignore[arg-type]


# -- the provider ------------------------------------------------------------
async def test_a_bot_purchase_sends_the_process_return_url_unchanged() -> None:
    client = FakeRhmtClient()

    res = await _provider(client).charge(_request())

    assert isinstance(res, Ok)
    assert client.invoice_calls[0]["return_url"] == _PROCESS_URL


async def test_a_web_purchase_returns_to_its_own_order_by_the_intents_ref() -> None:
    client = FakeRhmtClient()

    res = await _provider(client).charge(_request(return_url=return_url_resolver(SaleChannel.WEB)))

    assert isinstance(res, Ok)
    # ``ref_rhmt_123456`` is the ref FakeOpener mints — the INTENT's, not anything requested.
    assert client.invoice_calls[0]["return_url"] == "https://app.bayrambot.uz/o/ref_rhmt_123456"


async def test_a_miniapp_purchase_returns_to_the_mini_app() -> None:
    client = FakeRhmtClient()

    await _provider(client).charge(_request(return_url=return_url_resolver(SaleChannel.MINIAPP)))

    assert (
        client.invoice_calls[0]["return_url"]
        == "https://t.me/bayram_uzbot/app?startapp=o_ref_rhmt_123456"
    )


async def test_a_resolver_answering_none_falls_back_to_the_process_value() -> None:
    client = FakeRhmtClient()

    await _provider(client).charge(_request(return_url=lambda _ref: None))

    assert client.invoice_calls[0]["return_url"] == _PROCESS_URL


async def test_a_derivation_that_refuses_mints_no_invoice() -> None:
    client = FakeRhmtClient()

    def _refuse(_ref: str) -> str:
        raise ValueError("not a token")

    res = await _provider(client).charge(_request(return_url=_refuse))

    assert isinstance(res, Err)
    assert isinstance(res.error, CheckoutError)
    assert client.invoice_calls == []
