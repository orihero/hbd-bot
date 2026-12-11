"""The web API's error taxonomy and handlers, on the shared envelope.

``{"error": {"code", "message", "correlationId"[, "details"]}}`` is :mod:`bayram.http.errors`'s
shape; the CODES are this process's own (each process keeps its own taxonomy, §4.6), and the
SPA branches on ``code``, never on ``message``.

M0's codes plus M1's routes (auth, catalog, drafts, lyrics, checkout, payments, orders, share —
WEB_AND_MINI_APP_BUILD_PLAN §2), plus the New Year cards' ``card_*`` codes (NEW_YEAR_CARDS_SPEC
§5.4), plus the New Year name videos' ``video_*`` codes and ``payload_too_large``
(NEW_YEAR_NAME_VIDEO_SPEC §5.4).
"""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from typing import Any, Final

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse, Response

from bayram.http.errors import error_envelope, validation_fields
from bayram.logging import get_logger

__all__ = [
    "STATUS_BY_CODE",
    "WebApiErrorCode",
    "WebApiProblemError",
    "handle_unexpected",
    "install_error_handlers",
    "problem_response",
]

_LOGGER: Final = get_logger(__name__)


class WebApiErrorCode(StrEnum):
    NOT_FOUND = "not_found"
    #: A state-changing request whose ``Origin`` is absent or not ours.
    ORIGIN_REFUSED = "origin_refused"
    #: A signed-in state-changing request without the session's CSRF token.
    CSRF_FAILED = "csrf_failed"
    #: The route needs a signed-in account.
    AUTH_REQUIRED = "auth_required"
    #: A Telegram login whose signature does not verify, or that is malformed.
    LOGIN_INVALID = "login_invalid"
    #: A genuine Telegram login that is too old (or dated in the future): sign in again.
    LOGIN_EXPIRED = "login_expired"
    #: A Mini App bearer that is malformed, unknown, revoked or expired: exchange ``initData``
    #: again (``POST /api/auth/miniapp``).
    SESSION_EXPIRED = "session_expired"
    #: The route is the Mini App's alone (it needs a Telegram ``initData`` session).
    MINIAPP_REQUIRED = "miniapp_required"
    #: Another tab wrote the draft first; ``details.version`` is the current one.
    VERSION_CONFLICT = "version_conflict"
    #: An answer the wizard does not accept; ``details`` carries ``field``, ``reason`` and the
    #: locale ``messageKey`` (plus ``limit`` where the message interpolates one).
    DRAFT_INVALID = "draft_invalid"
    #: The draft cannot have lyrics written yet (an answer is missing).
    DRAFT_INCOMPLETE = "draft_incomplete"
    #: The Turnstile token is missing or Cloudflare rejected it.
    TURNSTILE_FAILED = "turnstile_failed"
    #: Too many requests; ``Retry-After`` says when to come back.
    RATE_LIMITED = "rate_limited"
    #: This draft has used every lyric write it is allowed.
    LYRIC_CAP_REACHED = "lyric_cap_reached"
    #: The lyric writer answered with a failure. Nothing to show; the attempt still counted.
    LYRICS_FAILED = "lyrics_failed"
    #: A genuine signed link past its expiry: the page should ask for a fresh one.
    LINK_EXPIRED = "link_expired"
    #: The ``Idempotency-Key`` header is absent or not 8-40 of ``[A-Za-z0-9_-]``.
    IDEMPOTENCY_KEY_INVALID = "idempotency_key_invalid"
    #: The draft has already been paid for and its song started; it cannot be bought again.
    ALREADY_ORDERED = "already_ordered"
    #: The balance cannot pay for one song; nothing was taken. Pay by card instead.
    NO_BALANCE = "no_balance"
    #: Another song of this account is still being made; the balance spend waits for it.
    RENDER_IN_FLIGHT = "render_in_flight"
    #: The balance spend is still waiting in the worker's queue (the campaign rush). Nothing
    #: was taken; ``Retry-After`` says when to press again, and that press joins the SAME job.
    STILL_STARTING = "still_starting"
    #: This deployment does not sell on the web right now (no Rahmat rail, no pricing).
    CHECKOUT_UNAVAILABLE = "checkout_unavailable"
    #: The operator switched the song off for sale in the admin panel (DECISIONS.md D34).
    NOT_FOR_SALE = "not_for_sale"
    #: The operator paused the checkout, or the owner switched Rahmat off. Try again later.
    CHECKOUT_PAUSED = "checkout_paused"
    #: Rahmat refused or could not be reached; nothing was charged.
    CHECKOUT_FAILED = "checkout_failed"
    #: The order cannot be shared: it is not delivered, or its song is no longer archived.
    SHARE_UNAVAILABLE = "share_unavailable"
    #: A public share link that is revoked, expired, refunded or unknown — one answer for all.
    SHARE_GONE = "share_gone"
    #: A card name that ``bayram.cards.text.clean_name`` or the moderator refused;
    #: ``details`` carries ``field`` (``recipientName``/``senderName``) and ``reason``.
    CARD_NAME_REFUSED = "card_name_refused"
    #: This Telegram account has used today's free cards; ``details`` has ``limit``/``resetsAt``.
    CARD_DAILY_LIMIT = "card_daily_limit"
    #: A card of this account is still rendering (``details.id``), or it is not done yet.
    CARD_BUSY = "card_busy"
    #: Too many cards are rendering across all accounts; ``Retry-After`` says when to retry.
    CARD_QUEUE_FULL = "card_queue_full"
    #: Cards are switched off, priced, unwired or the store failed. Try again later.
    CARD_UNAVAILABLE = "card_unavailable"
    #: A name-video recipient name refused by ``clean_name``, the moderator or the engine's
    #: own spelling rules; ``details.reason`` is the ``NameRefusal`` value.
    VIDEO_NAME_REFUSED = "video_name_refused"
    #: The uploaded photo was refused; ``details.reason`` is ``too_large``, ``not_an_image``
    #: or ``unsupported_type``.
    VIDEO_PHOTO_REFUSED = "video_photo_refused"
    #: Today's free name videos are used up; ``details`` has ``limit``/``resetsAt``.
    VIDEO_DAILY_LIMIT = "video_daily_limit"
    #: A name video of this account is still being made (``details.id``).
    VIDEO_BUSY = "video_busy"
    #: Too many name videos are rendering; ``Retry-After`` says when to retry.
    VIDEO_QUEUE_FULL = "video_queue_full"
    #: Name videos are switched off, priced, unwired, not offered here, or the store failed.
    VIDEO_UNAVAILABLE = "video_unavailable"
    #: Today's free video is used and the next one may be bought (NEW_YEAR_NAME_VIDEO_SPEC
    #: §10.6): ``details`` has ``purchaseId``/``amountMinor``/``currency``/``resetsAt``/
    #: ``validUntil``. The request is kept as an offer; pay it through the purchase route.
    VIDEO_PAYMENT_REQUIRED = "video_payment_required"
    #: The paid-extra offer lapsed (or was replaced) before it was paid: make the video again.
    VIDEO_OFFER_EXPIRED = "video_offer_expired"
    #: The request body is larger than the route accepts (name-video photo upload).
    PAYLOAD_TOO_LARGE = "payload_too_large"
    RANGE_NOT_SATISFIABLE = "range_not_satisfiable"
    METHOD_NOT_ALLOWED = "method_not_allowed"
    VALIDATION_FAILED = "validation_failed"
    SERVICE_UNAVAILABLE = "service_unavailable"
    INTERNAL_ERROR = "internal_error"


STATUS_BY_CODE: Final[dict[WebApiErrorCode, int]] = {
    WebApiErrorCode.NOT_FOUND: 404,
    WebApiErrorCode.ORIGIN_REFUSED: 403,
    WebApiErrorCode.CSRF_FAILED: 403,
    WebApiErrorCode.AUTH_REQUIRED: 401,
    WebApiErrorCode.LOGIN_INVALID: 401,
    WebApiErrorCode.LOGIN_EXPIRED: 401,
    WebApiErrorCode.SESSION_EXPIRED: 401,
    WebApiErrorCode.MINIAPP_REQUIRED: 403,
    WebApiErrorCode.VERSION_CONFLICT: 409,
    WebApiErrorCode.DRAFT_INVALID: 422,
    WebApiErrorCode.DRAFT_INCOMPLETE: 409,
    WebApiErrorCode.TURNSTILE_FAILED: 403,
    WebApiErrorCode.RATE_LIMITED: 429,
    WebApiErrorCode.LYRIC_CAP_REACHED: 429,
    WebApiErrorCode.LYRICS_FAILED: 502,
    WebApiErrorCode.LINK_EXPIRED: 410,
    WebApiErrorCode.IDEMPOTENCY_KEY_INVALID: 400,
    WebApiErrorCode.ALREADY_ORDERED: 409,
    WebApiErrorCode.NO_BALANCE: 409,
    WebApiErrorCode.RENDER_IN_FLIGHT: 409,
    WebApiErrorCode.STILL_STARTING: 503,
    WebApiErrorCode.CHECKOUT_UNAVAILABLE: 503,
    WebApiErrorCode.NOT_FOR_SALE: 503,
    WebApiErrorCode.CHECKOUT_PAUSED: 503,
    WebApiErrorCode.CHECKOUT_FAILED: 502,
    WebApiErrorCode.SHARE_UNAVAILABLE: 409,
    WebApiErrorCode.SHARE_GONE: 410,
    WebApiErrorCode.CARD_NAME_REFUSED: 422,
    WebApiErrorCode.CARD_DAILY_LIMIT: 429,
    WebApiErrorCode.CARD_BUSY: 409,
    WebApiErrorCode.CARD_QUEUE_FULL: 503,
    WebApiErrorCode.CARD_UNAVAILABLE: 503,
    WebApiErrorCode.VIDEO_NAME_REFUSED: 422,
    WebApiErrorCode.VIDEO_PHOTO_REFUSED: 422,
    WebApiErrorCode.VIDEO_DAILY_LIMIT: 429,
    WebApiErrorCode.VIDEO_BUSY: 409,
    WebApiErrorCode.VIDEO_QUEUE_FULL: 503,
    WebApiErrorCode.VIDEO_UNAVAILABLE: 503,
    WebApiErrorCode.VIDEO_PAYMENT_REQUIRED: 402,
    WebApiErrorCode.VIDEO_OFFER_EXPIRED: 410,
    WebApiErrorCode.PAYLOAD_TOO_LARGE: 413,
    WebApiErrorCode.RANGE_NOT_SATISFIABLE: 416,
    WebApiErrorCode.METHOD_NOT_ALLOWED: 405,
    WebApiErrorCode.VALIDATION_FAILED: 422,
    WebApiErrorCode.SERVICE_UNAVAILABLE: 503,
    WebApiErrorCode.INTERNAL_ERROR: 500,
}

#: Starlette's own statuses, mapped onto the taxonomy so a router 404 or 405 is an envelope.
_CODE_BY_STATUS: Final[dict[int, WebApiErrorCode]] = {
    404: WebApiErrorCode.NOT_FOUND,
    405: WebApiErrorCode.METHOD_NOT_ALLOWED,
    410: WebApiErrorCode.LINK_EXPIRED,
    416: WebApiErrorCode.RANGE_NOT_SATISFIABLE,
    503: WebApiErrorCode.SERVICE_UNAVAILABLE,
}


class WebApiProblemError(Exception):
    """Raise from a route to answer with the envelope. ``headers`` travel with it."""

    def __init__(
        self,
        code: WebApiErrorCode,
        message: str,
        *,
        headers: dict[str, str] | None = None,
        details: Mapping[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.headers = headers or {}
        self.details = dict(details) if details else None


def problem_response(
    code: WebApiErrorCode,
    message: str,
    *,
    headers: dict[str, str] | None = None,
    details: Mapping[str, Any] | None = None,
) -> JSONResponse:
    return error_envelope(
        code=code.value,
        message=message,
        status=STATUS_BY_CODE[code],
        headers=headers,
        details=details,
    )


async def _handle_problem(request: Request, exc: Exception) -> Response:
    assert isinstance(exc, WebApiProblemError)
    return problem_response(exc.code, exc.message, headers=exc.headers, details=exc.details)


async def _handle_http_exception(request: Request, exc: Exception) -> Response:
    assert isinstance(exc, HTTPException)
    code = _CODE_BY_STATUS.get(exc.status_code, WebApiErrorCode.INTERNAL_ERROR)
    headers = dict(exc.headers) if exc.headers else None
    message = {
        WebApiErrorCode.NOT_FOUND: "not found",
        WebApiErrorCode.METHOD_NOT_ALLOWED: "method not allowed",
    }.get(code, "request failed")
    return error_envelope(code=code.value, message=message, status=exc.status_code, headers=headers)


async def _handle_validation(request: Request, exc: Exception) -> Response:
    # Locations only, never the submitted values: a draft carries a recipient's name.
    return error_envelope(
        code=WebApiErrorCode.VALIDATION_FAILED.value,
        message="the request did not validate",
        status=STATUS_BY_CODE[WebApiErrorCode.VALIDATION_FAILED],
        details={"fields": validation_fields(exc)},
    )


async def handle_unexpected(request: Request, exc: Exception) -> Response:
    """The last resort, mounted as :class:`bayram.http.unhandled.UnhandledErrorMiddleware`'s
    renderer so the 500 still carries the security headers and the correlation id."""
    _LOGGER.exception(
        "unhandled error in a web API request",
        extra={"event": "webapi.request.unhandled", "method": request.method},
        exc_info=exc,
    )
    return problem_response(WebApiErrorCode.INTERNAL_ERROR, "internal error")


def install_error_handlers(application: FastAPI) -> None:
    """The in-stack handlers. The catch-all is a middleware, as on admin (see ``app.py``)."""
    application.add_exception_handler(WebApiProblemError, _handle_problem)
    application.add_exception_handler(RequestValidationError, _handle_validation)
    application.add_exception_handler(HTTPException, _handle_http_exception)
