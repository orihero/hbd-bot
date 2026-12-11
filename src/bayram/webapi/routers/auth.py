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

``POST /api/auth/miniapp`` takes ``{"initData": "<Telegram.WebApp.initData>"}`` and:

1. refuses a foreign ``Origin`` when one is sent (403). An absent one is accepted: the answer is
   a token in the BODY, not a cookie, so a cross-site post cannot sign anyone in to anything;
2. verifies it (:func:`bayram.webapi.telegram_webapp.verify_init_data`): the hash under the
   DERIVED key ``HMAC_SHA256("WebAppData", bot_token)``, constant-time, a repeated field
   refused, then ``auth_date`` freshness (24 h). Forged or malformed is 401 ``login_invalid``;
   genuine but stale is 401 ``login_expired`` (the Mini App must be reopened);
3. in one transaction: opens a ``web_sessions`` row with ``channel = miniapp`` that lives
   :data:`~bayram.webapi.identity.MINIAPP_SESSION_TTL` (an hour), and finds-or-creates the
   account's ``users`` row with ``is_bot_chat=False``. **That is a decision, not an
   omission:** ``initData`` proves the Telegram account and that the Mini App was opened for
   our bot; it never proves the customer pressed Start in the bot's chat (a direct link or the
   menu button opens the Mini App without one, and ``allows_write_to_pm`` is a permission,
   not a conversation). ``users.bot_chat_started_at`` therefore stays fail-closed — NULL until
   the bot itself sees the customer — and an existing bot chat is kept as it was. No visitor
   cookie is read or claimed: a Mini App has ``initData`` from its first screen and never
   writes an anonymous draft;
4. answers ``{"accessToken", "tokenType": "Bearer", "expiresAt", ...session}``. No cookie.

A second exchange of the same ``initData`` while it is fresh opens another short session — it
is how the SPA renews an expired bearer — so ``initData`` itself is a credential for its 24
hours, exactly as Telegram designed it; it is never logged.

``GET /api/auth/session`` reports the sign-in state (and the CSRF token, readable only by our own
origin — CORS is closed). ``POST /api/auth/logout`` revokes the row and clears the cookie.

Both sign-ins then claim the **welcome gift** (``DECISIONS.md D34``) in their OWN short
transaction, after the sign-in's has committed, and answer ``welcomeCredits`` — the credits that
claim granted, 0 for every other outcome. A claim that fails is logged and answers 0: a gift
must never cost a customer their sign-in. This is the web half of the one definition of "a new
user" (``bayram.db.welcome_credits``); the bot's half is its first language choice.

Nothing here writes ``user_profiles`` (§4.4: a row's existence still reads as a language choice
in the bot's onboarding).
"""

from __future__ import annotations

import secrets
from typing import Any, Final
from urllib.parse import urlencode

from fastapi import APIRouter, Body, Request
from starlette.responses import JSONResponse, Response

from bayram.commerce.settings import commerce_defaults
from bayram.contracts import SaleChannel
from bayram.db import web_sessions
from bayram.db.users_sql import ensure_user
from bayram.db.web_drafts import claim_visitor_drafts
from bayram.db.welcome_credits import claim_welcome_credit, log_claim
from bayram.logging import get_logger
from bayram.webapi.container import WebApiContainer
from bayram.webapi.errors import WebApiErrorCode, WebApiProblemError
from bayram.webapi.identity import (
    BEARER_SCHEME,
    MINIAPP_SESSION_TTL,
    SESSION_COOKIE,
    SESSION_TTL,
    VISITOR_COOKIE,
    clear_cookie,
    client_ip,
    guard_write,
    require_origin,
    require_origin_if_present,
    resolve_caller,
    set_cookie,
)
from bayram.webapi.telegram_login import LoginRejection, TelegramLogin, verify_telegram_login
from bayram.webapi.telegram_webapp import InitDataRejection, MiniAppInitData, verify_init_data
from bayram.webapi.visitor import token_digest

__all__ = [
    "LOGIN_RETURN_PATH",
    "LOGIN_ROUTE",
    "LOGIN_START_ROUTE",
    "MINIAPP_LOGIN_ROUTE",
    "TELEGRAM_OAUTH_URL",
    "LOGOUT_ROUTE",
    "SESSION_ROUTE",
    "build_auth_router",
]

_LOGGER: Final = get_logger(__name__)

LOGIN_ROUTE: Final[str] = "/api/auth/telegram"
LOGIN_START_ROUTE: Final[str] = "/api/auth/telegram/start"
MINIAPP_LOGIN_ROUTE: Final[str] = "/api/auth/miniapp"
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
    container: WebApiContainer,
    telegram_user_id: int | None,
    csrf: str | None,
    *,
    channel: SaleChannel | None = None,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "isSignedIn": telegram_user_id is not None,
        "telegramUserId": telegram_user_id,
        "csrfToken": csrf,
        "telegramBotUsername": container.settings.webapi_telegram_bot_username or None,
    }
    if channel is not None:
        # Signed in only: ``web`` (the cookie) or ``miniapp`` (the bearer).
        body["channel"] = channel.value
    return body


async def _claim_welcome(
    container: WebApiContainer, telegram_user_id: int, channel: SaleChannel
) -> int:
    """The welcome credits this sign-in granted, 0 for any other outcome. Never raises.

    Its own transaction, run after the sign-in's has committed: a failed claim rolls back
    alone and the session the customer was just given stands.
    """
    try:
        async with container.session_factory.begin() as session:
            outcome = await claim_welcome_credit(
                session,
                telegram_user_id=telegram_user_id,
                now=container.clock(),
                defaults=commerce_defaults(container.settings),
                # A web or Mini App sign-in never proves a bot chat (module docstring).
                is_bot_chat=False,
            )
    except Exception:  # a gift must never fail a sign-in
        _LOGGER.exception(
            "the welcome-credit claim failed at sign-in",
            extra={
                "event": "welcome.claim_failed",
                "telegram_user_id": telegram_user_id,
                "channel": channel.value,
            },
        )
        return 0
    log_claim(outcome, telegram_user_id=telegram_user_id, channel=channel)
    return outcome.credits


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


def _verified_init_data(container: WebApiContainer, fields: dict[str, Any]) -> MiniAppInitData:
    webapp_key = container.settings.secret("webapi_telegram_webapp_key")
    if not webapp_key:
        raise WebApiProblemError(
            WebApiErrorCode.SERVICE_UNAVAILABLE,
            "Mini App sign-in is unavailable right now",
            details={"reason": "miniapp_unconfigured"},
        )
    raw = fields.get("initData")
    verdict: MiniAppInitData | InitDataRejection = (
        verify_init_data(raw, webapp_key_hex=webapp_key, now=container.clock())
        if isinstance(raw, str) and len(fields) == 1
        else InitDataRejection.MALFORMED
    )
    if isinstance(verdict, MiniAppInitData):
        return verdict
    _LOGGER.warning(
        "Mini App initData refused",
        extra={"event": "webapi.auth.miniapp_refused", "reason": verdict.value},
    )
    if verdict in (InitDataRejection.EXPIRED, InitDataRejection.FROM_THE_FUTURE):
        raise WebApiProblemError(
            WebApiErrorCode.LOGIN_EXPIRED, "the Mini App sign-in is too old; reopen the Mini App"
        )
    raise WebApiProblemError(WebApiErrorCode.LOGIN_INVALID, "the Mini App sign-in did not verify")


def build_auth_router() -> APIRouter:
    router = APIRouter(tags=["auth"])

    @router.get(SESSION_ROUTE)
    async def get_session(request: Request) -> dict[str, Any]:
        container: WebApiContainer = request.app.state.container
        caller = await resolve_caller(request, container)
        if caller.session is None:
            return _session_body(container, None, None)
        return _session_body(
            container,
            caller.session.telegram_user_id,
            # A bearer needs no CSRF token, and its row's is never handed out.
            None if caller.is_bearer else caller.session.csrf_token,
            channel=caller.session.channel,
        )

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
        body = _session_body(container, login.telegram_user_id, csrf, channel=SaleChannel.WEB)
        body["claimedDrafts"] = claimed
        body["welcomeCredits"] = await _claim_welcome(
            container, login.telegram_user_id, SaleChannel.WEB
        )
        response = JSONResponse(content=body)
        set_cookie(response, SESSION_COOKIE, token, max_age=SESSION_TTL)
        if request.cookies.get(VISITOR_COOKIE) is not None:
            clear_cookie(response, VISITOR_COOKIE)
        return response

    @router.post(MINIAPP_LOGIN_ROUTE)
    async def sign_in_miniapp(
        request: Request,
        fields: dict[str, Any] = Body(...),  # noqa: B008
    ) -> dict[str, Any]:
        container: WebApiContainer = request.app.state.container
        require_origin_if_present(request, container)
        init_data = _verified_init_data(container, fields)
        now = container.clock()
        token = secrets.token_urlsafe(_SESSION_TOKEN_BYTES)
        expires_at = now + MINIAPP_SESSION_TTL
        user_agent = (request.headers.get("user-agent") or "")[:_MAX_USER_AGENT] or None
        async with container.session_factory.begin() as session:
            await web_sessions.create(
                session,
                telegram_user_id=init_data.telegram_user_id,
                token_sha256=token_digest(token),
                # NOT NULL in the table; a bearer never presents it and it is never answered.
                csrf_token=secrets.token_urlsafe(_CSRF_TOKEN_BYTES),
                created_ip=client_ip(request, container),
                user_agent=user_agent,
                now=now,
                expires_at=expires_at,
                channel=SaleChannel.MINIAPP,
            )
            await ensure_user(
                session,
                telegram_user_id=init_data.telegram_user_id,
                ui_language=None,
                now=now,
                is_language_authoritative=False,
                # Fail-closed: initData never proves a bot chat (module docstring, step 3).
                is_bot_chat=False,
            )
        _LOGGER.info(
            "Mini App sign-in",
            extra={
                "event": "webapi.auth.miniapp_signed_in",
                "telegram_user_id": init_data.telegram_user_id,
                "allows_write_to_pm": init_data.allows_write_to_pm,
                "has_start_param": init_data.start_param is not None,
            },
        )
        body = _session_body(
            container, init_data.telegram_user_id, None, channel=SaleChannel.MINIAPP
        )
        body.update(
            {
                "accessToken": token,
                "tokenType": BEARER_SCHEME,
                "expiresAt": expires_at.isoformat(),
                "startParam": init_data.start_param,
                "welcomeCredits": await _claim_welcome(
                    container, init_data.telegram_user_id, SaleChannel.MINIAPP
                ),
            }
        )
        return body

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
