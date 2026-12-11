"""Checkout: idempotency keys per surface, and ``CheckoutService.start``.

WEB_AND_MINI_APP_BUILD_PLAN §4.1, R1 item 3. Channel-neutral: no aiogram, nothing under
``bayram.bot``. The bot's purchase buttons mint a key from their FSM counter, run their replay
guards, then call :class:`CheckoutService`; the web/Mini App API will mint a ``web:`` key from
the client's ``Idempotency-Key`` header and call the same service.
"""

from __future__ import annotations

from bayram.app.checkout.keys import (
    BALANCE_SCOPE,
    MAX_KEY_LENGTH,
    WEB_KEY_PREFIX,
    InvalidIdempotencyKeyError,
    balance_scope,
    idempotency_key,
    web_idempotency_key,
)
from bayram.app.checkout.return_urls import (
    SaleChannel,
    return_url_for,
    return_url_resolver,
)
from bayram.app.checkout.service import (
    ChargeRefused,
    CheckoutOutcome,
    CheckoutService,
    CheckoutUnavailable,
    FulfilmentFailed,
    NowhereToPay,
    PaidInline,
    PaymentStarted,
    PlanStarted,
    SingleFulfilled,
)

__all__ = [
    "BALANCE_SCOPE",
    "MAX_KEY_LENGTH",
    "WEB_KEY_PREFIX",
    "ChargeRefused",
    "CheckoutOutcome",
    "CheckoutService",
    "CheckoutUnavailable",
    "FulfilmentFailed",
    "InvalidIdempotencyKeyError",
    "NowhereToPay",
    "PaidInline",
    "PaymentStarted",
    "PlanStarted",
    "SaleChannel",
    "SingleFulfilled",
    "balance_scope",
    "idempotency_key",
    "return_url_for",
    "return_url_resolver",
    "web_idempotency_key",
]
