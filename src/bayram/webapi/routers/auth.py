"""``/api/auth/*`` — Telegram sign-in at the pay step, the session it opens, and sign-out.

WEB_AND_MINI_APP_PLAN §0 (web identity = Telegram sign-in at the payment step; lyrics need no
login) and §7; WEB_AND_MINI_APP_BUILD_PLAN §2 and §4.4 (``web_sessions``, ``web_drafts``).

``POST /api/auth/telegram`` takes the Telegram Login Widget's result as a JSON object and:

1. refuses a foreign ``Origin`` (403) — before a session exists this is the only cross-site
   layer, and it stops login CSRF (a page signing a visitor into the attacker's account);
2. verifies it (:func:`bayram.webapi.telegram_login.verify_telegram_login`): the hash under the
   DERIVED key ``SHA256(bot_token)``, constant-time, then ``auth_date`` freshness. A forged or
   malformed login is 401 ``login_invalid``; a genuine stale one is 401 ``login_expired``;
3. in **one transaction**: revokes the session this browser already held (no fixation), opens a
   ``web_sessions`` row (the token's ``sha256`` only, plus a CSRF token), **claims every live
   anonymous draft under the visitor cookie** (one conditional ``UPDATE``,
   ``bayram.db.web_drafts.claim_visitor_drafts``) and finds-or-creates the account's ``users``
   row with ``is_bot_chat=False`` — a web sign-in is not a bot chat, so the account is not a
   broadcast audience member until it opens the bot (``users.bot_chat_started_at`` stays NULL);
4. sets the ``__Host-`` session cookie (``HttpOnly; Secure; SameSite=Lax``) and drops the
   visitor cookie. The body carries the CSRF token the SPA keeps in memory.

``GET /api/auth/telegram/start`` answers the Telegram sign-in page to send the browser to
(``oauth.telegram.org/auth`` with the public bot id, our origin and ``return_to`` =
:data:`LOGIN_RETURN_PATH`), or ``null`` when the bot id is not configured. It is a full-page
redirect rather than the widget script: the CSP allows no third-party script but Turnstile's,
and an in-app browser (Instagram) blocks the widget's popup. Telegram sends the browser back to
``return_to`` with the signed result in the ``#tgAuthResult=`` fragment, which the SPA posts
here unchanged (WEB_AND_MINI_APP_BUILD_PLAN §4.4 "M1 frontend").

``GET /api/auth/session`` reports the sign-in state (and the CSRF token, readable only by our own
origin — CORS is closed). ``POST /api/auth/logout`` revokes the row and clears the cookie.

Nothing here writes ``user_profiles`` (§4.4: a row's existence still reads as a language choice
in the bot's onboarding).
"""

from __future__ import annotations

import secrets
from typing import Any, Final
from urllib.parse import urlencode

from fastapi import APIRouter, Body, Request
from starlette.responses import JSONResponse, Response

from bayram.db import web_sessions
from bayram.db.users_sql import ensure_user
from bayram.db.web_drafts import claim_visitor_drafts
from bayram.logging import get_logger
from bayram.webapi.container import WebApiContainer
from bayram.webapi.errors import WebApiErrorCode, WebApiProblemError
from bayram.webapi.identity import (
    SESSION_COOKIE,
    SESSION_TTL,
    VISITOR_COOKIE,
    clear_cookie,
    client_ip,
    guard_write,
    require_origin,
    resolve_caller,
    set_cookie,
)
from bayram.webapi.telegram_login import LoginRejection, TelegramLogin, verify_telegram_login
from bayram.webapi.visitor import token_digest

__all__ = [
    "LOGIN_RETURN_PATH",
    "LOGIN_ROUTE",
    "LOGIN_START_ROUTE",
    "TELEGRAM_OAUTH_URL",
    "LOGOUT_ROUTE",
    "SESSION_ROUTE",
    "build_auth_router",
]

_LOGGER: Final = get_logger(__name__)

LOGIN_ROUTE: Final[str] = "/api/auth/telegram"
LOGIN_START_ROUTE: Final[str] = "/api/auth/telegram/start"
#: The SPA route Telegram sends the browser back to; it reads ``#tgAuthResult`` and posts it.
LOGIN_RETURN_PATH: Final[str] = "/kirish"
#: Telegram's hosted sign-in page (its origin is in the CSP's ``frame-src`` too).
TELEGRAM_OAUTH_URL: Final[str] = "https://oauth.telegram.org/auth"
LOGOUT_ROUTE: Final[str] = "/api/auth/logout"
SESSION_ROUTE: Final[str] = "/api/auth/session"

_SESSION_TOKEN_BYTES: Final[int] = 32
#: ``token_urlsafe(32)`` is 43 characters, within ``web_sessions.csrf_token``'s 64.
_CSRF_TOKEN_BYTES: Final[int] = 32
#: Bound on the user agent recorded against a session (``USER_AGENT_LENGTH``).
_MAX_USER_AGENT: Final[int] = 512


def _session_body(
    container: WebApiContainer, telegram_user_id: int | None, csrf: str | None
) -> dict[str, Any]:
    return {
        "isSignedIn": telegram_user_id is not None,
        "telegramUserId": telegram_user_id,
        "csrfToken": csrf,
        "telegramBotUsername": container.settings.webapi_telegram_bot_username or None,
    }


def login_start_url(container: WebApiContainer) -> str | None:
    """Telegram's sign-in page for this bot and origin, or ``None`` with no bot id configured."""
    settings = container.settings
    if settings.webapi_telegram_bot_id <= 0:
        return None
    origin = settings.webapi_public_origin
    query = urlencode(
        {
            "bot_id": str(settings.webapi_telegram_bot_id),
            "origin": origin,
            "request_access": "write",
            "return_to": f"{origin}{LOGIN_RETURN_PATH}",
        }
    )
    return f"{TELEGRAM_OAUTH_URL}?{query}"


def _verified(container: WebApiContainer, fields: dict[str, Any]) -> TelegramLogin:
    login_key = container.settings.secret("webapi_telegram_login_key")
    if not login_key:
        raise WebApiProblemError(
            WebApiErrorCode.SERVICE_UNAVAILABLE,
            "sign-in is unavailable right now",
            details={"reason": "login_unconfigured"},
        )
    verdict = verify_telegram_login(fields, login_key_hex=login_key, now=container.clock())
    if isinstance(verdict, TelegramLogin):
        return verdict
    _LOGGER.warning(
        "Telegram login refused",
        extra={"event": "webapi.auth.login_refused", "reason": verdict.value},
    )
    if verdict in (LoginRejection.EXPIRED, LoginRejection.FROM_THE_FUTURE):
        raise WebApiProblemError(
            WebApiErrorCode.LOGIN_EXPIRED, "the Telegram sign-in is too old; sign in again"
        )
    raise WebApiProblemError(WebApiErrorCode.LOGIN_INVALID, "the Telegram sign-in did not verify")


def build_auth_router() -> APIRouter:
    router = APIRouter(tags=["auth"])

    @router.get(SESSION_ROUTE)
    async def get_session(request: Request) -> dict[str, Any]:
        container: WebApiContainer = request.app.state.container
        caller = await resolve_caller(request, container)
        if caller.session is None:
            return _session_body(container, None, None)
        return _session_body(container, caller.session.telegram_user_id, caller.session.csrf_token)

    @router.get(LOGIN_START_ROUTE)
    async def get_login_start(request: Request) -> dict[str, Any]:
        container: WebApiContainer = request.app.state.container
        return {"url": login_start_url(container)}

    @router.post(LOGIN_ROUTE)
    async def sign_in(request: Request, fields: dict[str, Any] = Body(...)) -> JSONResponse:  # noqa: B008
        container: WebApiContainer = request.app.state.container
        require_origin(request, container)
        login = _verified(container, fields)
        caller = await resolve_caller(request, container)
        now = container.clock()
        token = secrets.token_urlsafe(_SESSION_TOKEN_BYTES)
        csrf = secrets.token_urlsafe(_CSRF_TOKEN_BYTES)
        ip = client_ip(request, container)
        user_agent = (request.headers.get("user-agent") or "")[:_MAX_USER_AGENT] or None
        async with container.session_factory.begin() as session:
            if caller.session is not None:
                await web_sessions.revoke(session, session_id=caller.session.session_id, now=now)
            await web_sessions.create(
                session,
                telegram_user_id=login.telegram_user_id,
                token_sha256=token_digest(token),
                csrf_token=csrf,
                created_ip=ip,
                user_agent=user_agent,
                now=now,
                expires_at=now + SESSION_TTL,
            )
            claimed = 0
            if caller.visitor_key_sha256 is not None:
                claimed = await claim_visitor_drafts(
                    session,
                    visitor_key_sha256=caller.visitor_key_sha256,
                    telegram_user_id=login.telegram_user_id,
                    now=now,
                )
            await ensure_user(
                session,
                telegram_user_id=login.telegram_user_id,
                ui_language=None,
                now=now,
                is_language_authoritative=False,
                is_bot_chat=False,
            )
        _LOGGER.info(
            "web sign-in",
            extra={
                "event": "webapi.auth.signed_in",
                "telegram_user_id": login.telegram_user_id,
                "claimed_drafts": claimed,
                "replaced_session": caller.session is not None,
            },
        )
        body = _session_body(container, login.telegram_user_id, csrf)
        body["claimedDrafts"] = claimed
        response = JSONResponse(content=body)
        set_cookie(response, SESSION_COOKIE, token, max_age=SESSION_TTL)
        if request.cookies.get(VISITOR_COOKIE) is not None:
            clear_cookie(response, VISITOR_COOKIE)
        return response

    @router.post(LOGOUT_ROUTE, status_code=204)
    async def sign_out(request: Request) -> Response:
        container: WebApiContainer = request.app.state.container
        caller = await guard_write(request, container)
        if caller.session is not None:
            async with container.session_factory.begin() as session:
                await web_sessions.revoke(
                    session, session_id=caller.session.session_id, now=container.clock()
                )
            _LOGGER.info(
                "web sign-out",
                extra={
                    "event": "webapi.auth.signed_out",
                    "telegram_user_id": caller.session.telegram_user_id,
                },
            )
        response = Response(status_code=204)
        clear_cookie(response, SESSION_COOKIE)
        return response

    return router
