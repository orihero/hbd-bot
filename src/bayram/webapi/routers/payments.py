"""``GET /api/payments/{ref}`` — what the order page polls after the payer returns from Rahmat.

WEB_AND_MINI_APP_BUILD_PLAN §2. ``ref`` is the intent's ``public_ref`` — the one string the
payer's browser already holds, because it is in the return URL (``/o/{ref}``).

**Owner-scoped, and silent about everybody else.** The intent is read, then compared with the
signed-in account: an intent that is somebody else's answers the very 404 an unknown reference
answers, after the same read, so the route cannot be used to learn whether a reference exists,
let alone whose it is or what it bought. A malformed reference is the same 404 without a read.
Anonymous callers are 401: the payer signed in to pay.

**Read-only.** Settlement happens in the gateway (the Rahmat callback) and the worker's poll;
this route never settles, retries or nudges anything. ``orderId`` is the render the payment
was opened for, named once the intent is PAID, and ``isOrderStarted`` says whether its order
exists yet — the page then follows it on ``/api/orders/{id}/events``.
"""

from __future__ import annotations

import re
from typing import Any, Final

from fastapi import APIRouter, Request

from bayram.checkout import PaymentIntent, PaymentIntentState, Product
from bayram.contracts import Err
from bayram.db.payme import SqlPaymeLedger
from bayram.db.web_library import get_owned_order
from bayram.logging import get_logger
from bayram.namevideo.wire import parse_purchase_key
from bayram.webapi.checkout_rail import WEB_RAIL
from bayram.webapi.container import WebApiContainer
from bayram.webapi.errors import WebApiErrorCode, WebApiProblemError
from bayram.webapi.identity import resolve_caller

__all__ = ["PAYMENT_ROUTE", "build_payments_router"]

_LOGGER: Final = get_logger(__name__)

PAYMENT_ROUTE: Final[str] = "/api/payments/{ref}"

#: ``return_urls._REF``'s rule: a plain token. Anything else names no intent of ours.
_REF: Final[re.Pattern[str]] = re.compile(r"[A-Za-z0-9_-]{1,62}")


def _not_found() -> WebApiProblemError:
    return WebApiProblemError(WebApiErrorCode.NOT_FOUND, "not found")


def _name_video_purchase(intent: PaymentIntent) -> str | None:
    if intent.product is not Product.NAMEVIDEO:
        return None
    purchase_id = parse_purchase_key(intent.idempotency_key)
    return None if purchase_id is None else str(purchase_id)


def build_payments_router() -> APIRouter:
    router = APIRouter(tags=["payments"])

    @router.get(PAYMENT_ROUTE)
    async def get_payment(request: Request, ref: str) -> dict[str, Any]:
        container: WebApiContainer = request.app.state.container
        caller = await resolve_caller(request, container)
        telegram_user_id = caller.telegram_user_id
        if telegram_user_id is None:
            raise WebApiProblemError(WebApiErrorCode.AUTH_REQUIRED, "sign in to see this payment")
        if _REF.fullmatch(ref) is None:
            raise _not_found()
        # Reads only. The merchant id is the ledger's default for OPENING an intent, which this
        # route never does.
        found = await SqlPaymeLedger(container.session_factory, merchant_id=WEB_RAIL).intent(
            public_ref=ref
        )
        if isinstance(found, Err):
            raise WebApiProblemError(
                WebApiErrorCode.SERVICE_UNAVAILABLE,
                "payments are unavailable right now",
                details={"reason": "payments_unavailable"},
            )
        intent = found.value
        if intent is None or intent.telegram_user_id != telegram_user_id:
            if intent is not None:
                _LOGGER.warning(
                    "a signed-in caller asked about another account's payment",
                    extra={"event": "webapi.payments.foreign_ref"},
                )
            raise _not_found()

        is_paid = intent.state is PaymentIntentState.PAID
        order_id = intent.resume_order_id if is_paid else None
        is_order_started = False
        if order_id is not None:
            try:
                is_order_started = (
                    await get_owned_order(
                        container.session_factory,
                        order_id=order_id,
                        telegram_user_id=telegram_user_id,
                        now=container.clock(),
                    )
                    is not None
                )
            except Exception as exc:
                # The payment's own state is the answer that matters; the order's is a hint
                # the next poll will refresh.
                _LOGGER.warning(
                    "the paid intent's order could not be read",
                    extra={"event": "webapi.payments.order_unreadable", "detail": repr(exc)},
                )
        return {
            "ref": intent.public_ref,
            "state": intent.state.value,
            "isPaid": is_paid,
            "product": intent.product.value,
            "amountMinor": intent.amount_minor,
            "currency": intent.currency,
            "validUntil": intent.valid_until.isoformat(),
            "orderId": None if order_id is None else str(order_id),
            "isOrderStarted": is_order_started,
            # A paid extra name video (NEW_YEAR_NAME_VIDEO_SPEC §10.6): the order page sends
            # the payer back to the name-video page, which polls this purchase.
            "nameVideoPurchaseId": _name_video_purchase(intent),
        }

    return router
