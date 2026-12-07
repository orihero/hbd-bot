"""Who is calling: the web session cookie, the Mini App bearer, the visitor cookie, the guards.

WEB_AND_MINI_APP_PLAN §7 (web sessions: an ``HttpOnly; Secure; SameSite=Lax`` ``__Host-`` cookie
plus a CSRF token, admin's model in a separate process with separate secrets) and
WEB_AND_MINI_APP_BUILD_PLAN §4.4 (``web_sessions``, ``web_drafts``).

Two cookies, never both meaningful at once for the same draft:

* **the session** (:data:`SESSION_COOKIE`) — a random token whose ``sha256`` is a
  ``web_sessions`` row. Liveness is decided in SQL (``bayram.db.web_sessions.get_live``), so
  sign-out and ``/forget`` revoke it at once. Minted only by a verified Telegram login.
* **the visitor** (:data:`VISITOR_COOKIE`) — the anonymous browser that is filling in the wizard
  before signing in. ``<token>.<mac>``: the MAC (HMAC-SHA256 under the session key) lets a forged
  or mangled cookie be refused without a database read, and ``web_drafts`` stores only
  ``sha256(token)``, never the cookie.

**Every state-changing route calls :func:`guard_write`**, which is the ``Origin`` check
(:func:`bayram.http.origin.verify_origin`, exact match, absent refused) for everyone and, for a
signed-in caller, the session's CSRF token in :data:`CSRF_HEADER`, compared in constant time.
The ``Origin`` check is the only cross-site layer an anonymous request has, and it is enough:
``SameSite=Lax`` keeps the cookies off a cross-site POST, and a page on another origin cannot
read any response (CORS stays closed).

**The Mini App's bearer** (WEB_AND_MINI_APP_PLAN §0, Mini App identity = ``initData``). A Mini
App exchanges its verified ``initData`` at ``POST /api/auth/miniapp`` for a short-lived
(:data:`MINIAPP_SESSION_TTL`) token it sends as ``Authorization: Bearer <token>``. It is a
``web_sessions`` row like the cookie's, marked ``channel = miniapp``, so sign-out and
``/forget`` revoke it the same way. Three rules:

* **a request that carries ``Authorization`` is judged by the bearer alone.** Cookies are not
  read at all, and a bearer that is malformed, unknown, revoked, expired or a *cookie's*
  token is 401 ``session_expired`` — never a silent fall back to "anonymous", which would turn
  a dead bearer into an anonymous write with no ``Origin`` requirement;
* **a bearer write needs no CSRF token**: a browser never attaches an ``Authorization`` header
  to a cross-site request on its own, so there is no ambient credential to forge with;
* **the ``Origin`` check still runs whenever an ``Origin`` is present** — a bearer write from a
  page that is not ours is refused like any other. An absent ``Origin`` is accepted for a
  bearer only (the Telegram clients' webviews do not all send one).

A bearer row and a cookie row never stand in for each other (``web_sessions.get_live`` reads
one ``channel``), and the session's channel is the sale channel a checkout records
(:attr:`Caller.sale_channel`).
"""

from __future__ import annotations

import hmac
from dataclasses import dataclass
from datetime import timedelta
from typing import Final
from uuid import UUID

from starlette.requests import Request
from starlette.responses import Response

from bayram.contracts import SaleChannel
from bayram.db import web_sessions
from bayram.db.web_drafts import DEFAULT_DRAFT_TTL, DraftOwner
from bayram.http.clientip import forwarded_client_ip
from bayram.http.origin import OriginDecision, verify_origin
from bayram.logging import get_logger
from bayram.webapi.container import WebApiContainer
from bayram.webapi.errors import WebApiErrorCode, WebApiProblemError
from bayram.webapi.visitor import VisitorSigner, token_digest

__all__ = [
    "BEARER_SCHEME",
    "CSRF_HEADER",
    "MINIAPP_SESSION_TTL",
    "SESSION_COOKIE",
    "SESSION_TOUCH_INTERVAL",
    "SESSION_TTL",
    "VISITOR_COOKIE",
    "VISITOR_TTL",
    "Caller",
    "SignedInSession",
    "VisitorSigner",
    "clear_cookie",
    "client_ip",
    "refresh_visitor_cookie",
    "guard_write",
    "has_bearer",
    "require_origin",
    "require_origin_if_present",
    "resolve_caller",
    "set_cookie",
    "token_digest",
]

_LOGGER: Final = get_logger(__name__)

#: ``__Host-``: the browser refuses it unless it is ``Secure``, ``Path=/`` and has no
#: ``Domain`` — so no sibling host (the apex share page) can set or shadow it.
SESSION_COOKIE: Final[str] = "__Host-bayram_session"
VISITOR_COOKIE: Final[str] = "__Host-bayram_visitor"
#: The header a signed-in state-changing request carries the session's CSRF token in.
CSRF_HEADER: Final[str] = "X-CSRF-Token"

#: The ``Authorization`` scheme a Mini App sends its session token under.
BEARER_SCHEME: Final[str] = "Bearer"
#: A Mini App bearer's absolute lifetime (WEB_AND_MINI_APP_BUILD_PLAN §4.4: at most an hour).
#: Short because it lives in the page's memory, not an ``HttpOnly`` cookie; the SPA re-exchanges
#: the same ``initData`` for a fresh one while that ``initData`` is still fresh.
MINIAPP_SESSION_TTL: Final[timedelta] = timedelta(hours=1)

#: A web session's absolute lifetime. ``expires_at`` is the cap the purge sweeps.
SESSION_TTL: Final[timedelta] = timedelta(days=30)
#: ``last_seen_at`` is advanced at most this often, so a page making ten calls is one write.
SESSION_TOUCH_INTERVAL: Final[timedelta] = timedelta(minutes=5)
#: The visitor cookie lives as long as an untouched draft does — and, like the draft's own
#: ``expires_at``, its clock restarts on every write (:func:`refresh_visitor_cookie`), so a draft
#: that is still being edited never outlives the cookie that owns it.
VISITOR_TTL: Final[timedelta] = DEFAULT_DRAFT_TTL

_MAX_COOKIE_CHARS: Final[int] = 200


@dataclass(frozen=True, slots=True)
class SignedInSession:
    """A live ``web_sessions`` row, as a request sees it."""

    session_id: UUID
    telegram_user_id: int
    csrf_token: str
    #: ``web`` for the Login Widget's cookie, ``miniapp`` for an ``initData`` bearer.
    channel: SaleChannel = SaleChannel.WEB


@dataclass(frozen=True, slots=True)
class Caller:
    """The request's identity: a live session, an anonymous visitor, both, or neither."""

    session: SignedInSession | None = None
    visitor_key_sha256: str | None = None

    @property
    def telegram_user_id(self) -> int | None:
        return None if self.session is None else self.session.telegram_user_id

    @property
    def is_bearer(self) -> bool:
        """Whether the caller is a Mini App signed in with an ``initData`` bearer."""
        return self.session is not None and self.session.channel is SaleChannel.MINIAPP

    @property
    def sale_channel(self) -> SaleChannel:
        """The surface a purchase by this caller is made on: the Mini App's or the website's."""
        return SaleChannel.MINIAPP if self.is_bearer else SaleChannel.WEB

    @property
    def draft_owner(self) -> DraftOwner | None:
        """Whose drafts this caller may address. A signed-in account wins over its cookie."""
        if self.session is not None:
            return DraftOwner(telegram_user_id=self.session.telegram_user_id)
        if self.visitor_key_sha256 is not None:
            return DraftOwner(visitor_key_sha256=self.visitor_key_sha256)
        return None


def client_ip(request: Request, container: WebApiContainer) -> str | None:
    """The caller's address, by the configured proxy hop count (:mod:`bayram.http.clientip`)."""
    peer = request.client.host if request.client is not None else None
    return forwarded_client_ip(
        peer_ip=peer,
        forwarded_for=request.headers.get("x-forwarded-for"),
        hops=container.settings.webapi_trusted_proxy_hops,
    )


async def _live_session(
    request: Request,
    container: WebApiContainer,
    token: str,
    *,
    channel: SaleChannel = SaleChannel.WEB,
) -> SignedInSession | None:
    now = container.clock()
    async with container.session_factory() as session:
        row = await web_sessions.get_live(
            session, token_sha256=token_digest(token), now=now, channel=channel
        )
        if row is None:
            return None
        found = SignedInSession(
            session_id=row.id,
            telegram_user_id=row.telegram_user_id,
            csrf_token=row.csrf_token,
            channel=channel,
        )
        if now - row.last_seen_at >= SESSION_TOUCH_INTERVAL:
            await web_sessions.touch(
                session, session_id=row.id, now=now, ip=client_ip(request, container)
            )
            await session.commit()
        return found


def _bearer_expired() -> WebApiProblemError:
    return WebApiProblemError(
        WebApiErrorCode.SESSION_EXPIRED,
        "the Mini App session is missing or has expired; sign in again",
        headers={"WWW-Authenticate": BEARER_SCHEME},
    )


def has_bearer(request: Request) -> bool:
    """Whether the request carries an ``Authorization`` header at all (then only it counts)."""
    return "authorization" in request.headers


async def _resolve_bearer(request: Request, container: WebApiContainer) -> Caller:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    token = token.strip()
    if scheme.lower() != BEARER_SCHEME.lower() or not token or len(token) > _MAX_COOKIE_CHARS:
        raise _bearer_expired()
    signed_in = await _live_session(request, container, token, channel=SaleChannel.MINIAPP)
    if signed_in is None:
        _LOGGER.info(
            "a Mini App bearer was refused",
            extra={"event": "webapi.auth.bearer_refused"},
        )
        raise _bearer_expired()
    return Caller(session=signed_in)


async def resolve_caller(request: Request, container: WebApiContainer) -> Caller:
    """The bearer when ``Authorization`` is sent (401 when it is dead), else both cookies.

    A dead or forged COOKIE is simply absent; only a dead bearer refuses (module docstring).
    """
    if has_bearer(request):
        return await _resolve_bearer(request, container)
    session_token = request.cookies.get(SESSION_COOKIE)
    signed_in = None
    if session_token and len(session_token) <= _MAX_COOKIE_CHARS:
        signed_in = await _live_session(request, container, session_token)
    signer = container.visitor_signer
    visitor = None if signer is None else signer.verify(request.cookies.get(VISITOR_COOKIE))
    return Caller(session=signed_in, visitor_key_sha256=visitor)


def require_origin(request: Request, container: WebApiContainer) -> None:
    """Refuse a state-changing request whose ``Origin`` is absent or not ours (403)."""
    decision = verify_origin(
        request.headers.get("origin"), accepted_origins=container.settings.accepted_origins
    )
    if decision is not OriginDecision.ALLOWED:
        _LOGGER.warning(
            "state-changing request refused on its Origin",
            extra={"event": "webapi.origin_refused", "decision": decision.value},
        )
        raise WebApiProblemError(
            WebApiErrorCode.ORIGIN_REFUSED, "this request must come from the Bayram web app"
        )


def _require_csrf(request: Request, caller: Caller) -> None:
    if caller.session is None:
        return
    presented = request.headers.get(CSRF_HEADER, "")
    if not presented or not hmac.compare_digest(
        presented.encode("ascii", "replace"), caller.session.csrf_token.encode("ascii")
    ):
        _LOGGER.warning(
            "signed-in state-changing request refused without its CSRF token",
            extra={"event": "webapi.csrf_refused", "is_present": bool(presented)},
        )
        raise WebApiProblemError(WebApiErrorCode.CSRF_FAILED, "the CSRF token is missing or stale")


def require_origin_if_present(request: Request, container: WebApiContainer) -> None:
    """The ``Origin`` check for a caller with no ambient credential: run it when one is sent."""
    if request.headers.get("origin") is not None:
        require_origin(request, container)


async def guard_write(request: Request, container: WebApiContainer) -> Caller:
    """The check every state-changing route starts with.

    Cookie or anonymous: ``Origin`` (required), then — signed in — the CSRF token. Bearer:
    ``Origin`` when present, then the bearer; no CSRF token (module docstring).
    """
    if has_bearer(request):
        require_origin_if_present(request, container)
        return await _resolve_bearer(request, container)
    require_origin(request, container)
    caller = await resolve_caller(request, container)
    _require_csrf(request, caller)
    return caller


def set_cookie(response: Response, name: str, value: str, *, max_age: timedelta) -> None:
    """``HttpOnly; Secure; SameSite=Lax; Path=/`` — and no ``Domain``, as ``__Host-`` requires."""
    response.set_cookie(
        name,
        value,
        max_age=int(max_age.total_seconds()),
        path="/",
        secure=True,
        httponly=True,
        samesite="lax",
    )


def clear_cookie(response: Response, name: str) -> None:
    response.delete_cookie(name, path="/", secure=True, httponly=True, samesite="lax")


def refresh_visitor_cookie(request: Request, response: Response, caller: Caller) -> None:
    """Re-issue a genuine anonymous visitor cookie with a fresh :data:`VISITOR_TTL`.

    Every successful draft write pushes the row's ``expires_at`` a full TTL out; a cookie set
    once at the first create would expire first and orphan a draft edited the day before. Only
    an anonymous caller whose cookie verified is refreshed: a signed-in caller's drafts are
    owned by the account, and a forged cookie is never echoed back.
    """
    if caller.session is not None or caller.visitor_key_sha256 is None:
        return
    value = request.cookies.get(VISITOR_COOKIE)
    if value:
        set_cookie(response, VISITOR_COOKIE, value, max_age=VISITOR_TTL)
