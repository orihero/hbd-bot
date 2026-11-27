"""Direct tests for the checkout handler's private key helpers, written BEFORE they moved.

WEB_AND_MINI_APP_BUILD_PLAN §4.1 (R1 item 3) asks for these first: ``_idempotency_key`` and
``_balance_scope`` were reached only through a press in the end-to-end suites
(``test_checkout``, ``test_checkout_redirect``, ``test_bot_multi_checkout``). They are pinned
here at the bot's own import paths, so the same assertions keep holding after the minting moves
into ``bayram.app.checkout.keys``. (``_refusal_for``'s direct tests are in
``test_confirm_helpers``, written for R1 item 2.)

Every string below is a key that is ALREADY on a unique index in production — the ledger, the
plan receipts and ``payment_intents``. A change to any of them would let a retry that should
collapse onto an existing grant mint a fresh one, so they are spelled out literally.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import cast

import pytest
from aiogram.types import CallbackQuery

from bayram.bot.handlers import checkout as checkout_handlers
from bayram.checkout import Product


def _callback(message_id: int | None) -> CallbackQuery:
    message = None if message_id is None else SimpleNamespace(message_id=message_id)
    return cast(CallbackQuery, SimpleNamespace(message=message))


# ---------------------------------------------------------------------------
# _idempotency_key
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("product", "seq", "rail", "expected"),
    [
        (Product.SINGLE, 0, None, "topup:7:sess:0"),
        (Product.SINGLE, 3, None, "topup:7:sess:3"),
        (Product.STARTER, 0, None, "plan:starter:7:sess:0"),
        (Product.SINGLE, 0, "payme", "topup:7:sess:0:payme"),
        (Product.STARTER, 2, "checkoutuz", "plan:starter:7:sess:2:checkoutuz"),
        (Product.SINGLE, 1, "rhmt", "topup:7:sess:1:rhmt"),
    ],
)
def test_the_key_shape_is_the_one_already_on_the_unique_indexes(
    product: Product, seq: int, rail: str | None, expected: str
) -> None:
    key = checkout_handlers._idempotency_key(7, "sess", product=product, seq=seq, rail=rail)

    assert key == expected


def test_the_two_products_never_share_a_key() -> None:
    single = checkout_handlers._idempotency_key(7, "s", product=Product.SINGLE, seq=0)
    plan = checkout_handlers._idempotency_key(7, "s", product=Product.STARTER, seq=0)

    assert single != plan


def test_a_new_counter_value_is_a_new_purchase() -> None:
    first = checkout_handlers._idempotency_key(7, "s", product=Product.SINGLE, seq=0)
    second = checkout_handlers._idempotency_key(7, "s", product=Product.SINGLE, seq=1)

    assert first != second


def test_the_key_is_deterministic_so_a_retry_collapses_onto_it() -> None:
    args = (7, "s")
    assert checkout_handlers._idempotency_key(
        *args, product=Product.SINGLE, seq=4, rail="payme"
    ) == checkout_handlers._idempotency_key(*args, product=Product.SINGLE, seq=4, rail="payme")


def test_two_customers_in_the_same_scope_never_share_a_key() -> None:
    a = checkout_handlers._idempotency_key(7, "s", product=Product.SINGLE, seq=0)
    b = checkout_handlers._idempotency_key(8, "s", product=Product.SINGLE, seq=0)

    assert a != b


# ---------------------------------------------------------------------------
# _balance_scope
# ---------------------------------------------------------------------------
def test_a_balance_purchase_is_scoped_to_the_message_it_was_drawn_on() -> None:
    assert checkout_handlers._balance_scope(_callback(42)) == "balance:42"


def test_a_button_on_no_message_falls_back_to_a_constant_scope() -> None:
    assert checkout_handlers._balance_scope(_callback(None)) == "balance"
