"""``/api/newyear/*``: the New Year 2027 cards on the website and in the Mini App.

NEW_YEAR_CARDS_SPEC §5. Five routes:

* ``GET /api/newyear/cards`` — the public catalogue (§5.2). The caller is resolved, not
  required; a Telegram caller also gets today's remaining free renders. ``no-store``.
* ``GET|HEAD /api/newyear/previews/{file}`` — the static gallery previews shipped in the wheel
  (§5.3): a file named in ``PREVIEWS.json`` only, ``public, max-age=31536000, immutable``, a
  strong ETag from the manifest's sha256, Range through
  :func:`bayram.webapi.routers.media.serve_stored`.
* ``POST /api/newyear/renders`` — start a render (§5.4). A Telegram identity is required (the
  Mini App bearer, or a website session signed in with Telegram); an anonymous visitor is 401
  ``auth_required`` and no visitor cookie is minted. The Redis limiter runs first and refuses
  CLOSED, then :func:`bayram.cards.service.request_card` — the one entry point the bot uses too.
* ``GET /api/newyear/renders/{id}`` — the owner's status poll (§5.5). Any other caller, an
  unknown id and a malformed id are all 404: no existence oracle.
* ``POST /api/newyear/renders/{id}/send`` — the Mini App's "send to my chat" (§5.6).

When :attr:`bayram.webapi.container.WebApiContainer.newyear` is ``None`` (unwired, or its build
failed) every route answers 503 ``card_unavailable``: cards go dark, songs keep running (§1).

**Logs never carry a name** (§3.2): card id, style id, channel and ``cached`` only.

**Imports** (§5.8): only the light ``bayram.cards`` modules — no PIL, no numpy.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from datetime import datetime, timedelta
from functools import lru_cache
from importlib.resources import files
from pathlib import Path
from typing import Any, Final, Literal
from uuid import UUID

from fastapi import APIRouter, Request
from pydantic import Field
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from bayram.cards.catalogue import CATALOGUE, PREVIEW_VERSION, preview_filename
from bayram.cards.policy import CardCharge, charge_for
from bayram.cards.ports import CardRow
from bayram.cards.service import (
    CardRefusal,
    CardRefusalCode,
    CardRequest,
    CardTicket,
    request_card,
)
from bayram.cards.text import NameRefusal, clean_name
from bayram.cards.wire import owner_key_for_telegram
from bayram.contracts import Language, is_err
from bayram.logging import get_logger
from bayram.media_urls import MediaPurpose
from bayram.storage import CardFilename, LocalFileStorage, card_key
from bayram.webapi.container import NewYearWebPorts, WebApiContainer
from bayram.webapi.errors import WebApiErrorCode, WebApiProblemError
from bayram.webapi.identity import Caller, client_ip, guard_write, resolve_caller
from bayram.webapi.limiter import LimitRule, newyear_send_subjects, newyear_subjects
from bayram.webapi.routers.drafts import ApiBody
from bayram.webapi.routers.media import serve_stored

__all__ = [
    "CARDS_ROUTE",
    "MEDIA_LINK_TTL_S",
    "PREVIEWS_PREFIX",
    "PREVIEWS_ROUTE",
    "PREVIEW_CACHE_CONTROL",
    "RENDERS_ROUTE",
    "RENDER_ROUTE",
    "SEND_MIN_GAP_S",
    "SEND_ROUTE",
    "PreviewCacheHeaders",
    "RenderBody",
    "build_newyear_router",
    "preview_manifest",
]

_LOGGER: Final = get_logger(__name__)

CARDS_ROUTE: Final[str] = "/api/newyear/cards"
PREVIEWS_PREFIX: Final[str] = "/api/newyear/previews/"
PREVIEWS_ROUTE: Final[str] = PREVIEWS_PREFIX + "{file}"
RENDERS_ROUTE: Final[str] = "/api/newyear/renders"
RENDER_ROUTE: Final[str] = RENDERS_ROUTE + "/{card_id}"
SEND_ROUTE: Final[str] = RENDER_ROUTE + "/send"

#: How long a minted ``/m/`` link for a card file lives (§5.5), as for order media.
MEDIA_LINK_TTL_S: Final[int] = 3_600
#: One Mini App "send to my chat" per card per 30 s (§5.6).
SEND_MIN_GAP_S: Final[int] = 30
#: ``Retry-After`` for ``card_queue_full`` (§5.4).
_QUEUE_FULL_RETRY_S: Final[int] = 60

#: Previews are named by version, so their URLs never change content (§5.3).
PREVIEW_CACHE_CONTROL: Final[bytes] = b"public, max-age=31536000, immutable"
_PREVIEW_FILE: Final = re.compile(r"^s[0-9]{2}-v[0-9]+\.(mp4|jpg)$")
_PREVIEW_MIMES: Final[dict[str, str]] = {"mp4": "video/mp4", "jpg": "image/jpeg"}
_PREVIEWS_PACKAGE: Final[str] = "bayram.cards"
_PREVIEWS_SUBDIR: Final[str] = "assets/previews"
_MANIFEST_NAME: Final[str] = "PREVIEWS.json"

_NO_STORE: Final[dict[str, str]] = {"Cache-Control": "no-store"}

_FIELD_NAMES: Final[dict[str, str]] = {"recipient": "recipientName", "sender": "senderName"}

#: The card files a done row exposes, by response name (§5.5).
_MEDIA_FILES: Final[tuple[tuple[str, CardFilename, str], ...]] = (
    ("video", "card.mp4", "video/mp4"),
    ("still", "card.jpg", "image/jpeg"),
    ("gif", "card.gif", "image/gif"),
)


class RenderBody(ApiBody):
    """``POST /api/newyear/renders`` (camelCase, ``extra=forbid``). Raw bounds only: the real
    name rules are ``bayram.cards.text.clean_name``'s (§2.5)."""

    style_id: str = Field(min_length=1, max_length=8)
    recipient_name: str = Field(max_length=64)
    sender_name: str | None = Field(default=None, max_length=64)
    locale: Literal["uz_latn", "uz_cyrl", "ru", "en"] | None = None


# ---------------------------------------------------------------------------
# Previews
# ---------------------------------------------------------------------------
def _previews_root() -> Path | None:
    """The shipped previews folder on disk, or ``None`` when the package is not a directory."""
    traversable = files(_PREVIEWS_PACKAGE).joinpath(_PREVIEWS_SUBDIR)
    return traversable if isinstance(traversable, Path) and traversable.is_dir() else None


@lru_cache(maxsize=1)
def preview_manifest() -> Mapping[str, str]:
    """``{file: sha256}`` from ``PREVIEWS.json``; empty (logged) when it cannot be read."""
    root = _previews_root()
    try:
        if root is None:
            raise FileNotFoundError(_MANIFEST_NAME)
        raw = json.loads((root / _MANIFEST_NAME).read_text(encoding="utf-8"))
        entries = raw["files"]
        manifest = {
            str(entry["file"]): str(entry["sha256"])
            for entry in entries
            if _PREVIEW_FILE.fullmatch(str(entry["file"]))
        }
    except (OSError, ValueError, KeyError, TypeError) as exc:
        _LOGGER.error(  # noqa: TRY400 -- the type is enough; no traceback for a packaging fault
            "the New Year previews manifest could not be read; previews answer 404",
            extra={"event": "webapi.newyear.previews_unreadable", "detail": type(exc).__name__},
        )
        return {}
    return manifest


@lru_cache(maxsize=1)
def _preview_storage() -> LocalFileStorage | None:
    root = _previews_root()
    return None if root is None else LocalFileStorage(root)


class PreviewCacheHeaders:
    """Mark a SUCCESSFUL preview response immutable, outside the security-headers middleware.

    The shared security headers stamp ``no-store`` on every path but ``/assets/``; the previews
    are versioned by file name (§5.3), so their 200/206/304 answers may be cached for a year.
    A 404 or a 503 under the prefix keeps ``no-store``. Mount it OUTSIDE the security headers.
    """

    __slots__ = ("_app",)

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        path = scope.get("path", "")
        if (
            scope["type"] != "http"
            or not isinstance(path, str)
            or not path.startswith(PREVIEWS_PREFIX)
        ):
            await self._app(scope, receive, send)
            return

        async def send_cached(message: Message) -> None:
            if message["type"] == "http.response.start" and message.get("status") in (
                200,
                206,
                304,
            ):
                headers = [
                    (name, value)
                    for name, value in message.get("headers", [])
                    if name.lower() != b"cache-control"
                ]
                headers.append((b"cache-control", PREVIEW_CACHE_CONTROL))
                message = {**message, "headers": headers}
            await send(message)

        await self._app(scope, receive, send_cached)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _problem(
    code: WebApiErrorCode,
    message: str,
    *,
    details: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
) -> WebApiProblemError:
    return WebApiProblemError(code, message, details=details, headers=headers)


def _card_unavailable() -> WebApiProblemError:
    return _problem(WebApiErrorCode.CARD_UNAVAILABLE, "New Year cards are unavailable right now")


def _not_found() -> WebApiProblemError:
    return _problem(WebApiErrorCode.NOT_FOUND, "not found")


def _auth_required() -> WebApiProblemError:
    return _problem(WebApiErrorCode.AUTH_REQUIRED, "sign in with Telegram to make a card")


def _ports(container: WebApiContainer) -> NewYearWebPorts:
    ports = container.newyear
    if ports is None:
        raise _card_unavailable()
    return ports


def _telegram_id(caller: Caller) -> int:
    telegram_user_id = caller.telegram_user_id
    if telegram_user_id is None or telegram_user_id <= 0:
        raise _auth_required()
    return telegram_user_id


def _parse_card_id(raw: str) -> UUID:
    """A malformed id is 404, not 422: one answer for every id the caller cannot see."""
    try:
        return UUID(raw)
    except ValueError:
        raise _not_found() from None


def _retry_after(until: datetime, now: datetime) -> str:
    return str(max(1, int((until - now).total_seconds())))


def _iso(value: datetime | None) -> str | None:
    return None if value is None else value.isoformat()


async def _check_limits(
    container: WebApiContainer, subjects: tuple[tuple[str, LimitRule], ...], *, route: str
) -> None:
    """The Redis rules; refused CLOSED (503) on a fault or an unwired limiter (§5.4)."""
    limiter = container.limiter
    if limiter is None:
        raise _problem(
            WebApiErrorCode.SERVICE_UNAVAILABLE,
            "New Year cards cannot be made right now",
            details={"reason": "limiter_unavailable"},
        )
    now = container.clock()
    checked = await limiter.check(subjects, now=now)
    if is_err(checked):
        _LOGGER.error(
            "a New Year card request was refused: the limiter could not be counted",
            extra={"event": "webapi.newyear.limiter_unavailable", "route": route},
        )
        raise _problem(
            WebApiErrorCode.SERVICE_UNAVAILABLE,
            "New Year cards cannot be made right now",
            details={"reason": "limiter_unavailable"},
        )
    verdict = checked.value
    if not verdict.is_allowed:
        _LOGGER.warning(
            "a New Year card request was refused by the limiter",
            extra={"event": "webapi.newyear.limited", "route": route, "rule": verdict.rule},
        )
        raise _problem(
            WebApiErrorCode.RATE_LIMITED,
            "too many cards; try again later",
            details={"resetsAt": verdict.resets_at.isoformat()},
            headers={"Retry-After": str(verdict.retry_after_s(now))},
        )


def _refuse_a_bad_name(body: RenderBody, now: datetime) -> None:
    """Raise ``request_card``'s own 422 when a name breaks the synchronous rules (§2.5)."""
    named: tuple[tuple[Literal["recipient", "sender"], str | None], ...] = (
        ("recipient", body.recipient_name),
        ("sender", body.sender_name),
    )
    for field, raw in named:
        if raw is None or (field == "sender" and not raw.strip()):
            continue
        cleaned = clean_name(raw, field=field)
        if isinstance(cleaned, NameRefusal):
            raise _refusal_problem(
                CardRefusal(CardRefusalCode.NAME, field=field, reason=cleaned), now
            )


def _refusal_problem(refusal: CardRefusal, now: datetime) -> WebApiProblemError:
    """§5.4's mapping table."""
    match refusal.code:
        case CardRefusalCode.UNKNOWN_STYLE:
            return _problem(
                WebApiErrorCode.VALIDATION_FAILED,
                "there is no such card style",
                details={"field": "styleId"},
            )
        case CardRefusalCode.NAME:
            return _problem(
                WebApiErrorCode.CARD_NAME_REFUSED,
                "this name cannot be written on a card",
                details={
                    "field": _FIELD_NAMES.get(refusal.field or "", "recipientName"),
                    "reason": None if refusal.reason is None else str(refusal.reason),
                },
            )
        case CardRefusalCode.DAILY_LIMIT:
            resets_at = refusal.resets_at
            return _problem(
                WebApiErrorCode.CARD_DAILY_LIMIT,
                "today's free cards are used up",
                details={"limit": refusal.limit, "resetsAt": _iso(resets_at)},
                headers=None
                if resets_at is None
                else {"Retry-After": _retry_after(resets_at, now)},
            )
        case CardRefusalCode.BUSY:
            return _problem(
                WebApiErrorCode.CARD_BUSY,
                "a card is already being made",
                details={"id": None if refusal.card_id is None else str(refusal.card_id)},
            )
        case CardRefusalCode.QUEUE_FULL:
            return _problem(
                WebApiErrorCode.CARD_QUEUE_FULL,
                "many cards are being made right now; try again in a minute",
                headers={"Retry-After": str(_QUEUE_FULL_RETRY_S)},
            )
        case _:  # DISABLED, UNAVAILABLE, PRICED; RESENT_RECENTLY is bot-only (no chat here)
            return _card_unavailable()


def _media_view(container: WebApiContainer, row: CardRow, now: datetime) -> dict[str, Any]:
    stored: dict[CardFilename, str | None] = {
        "card.mp4": row.mp4_key,
        "card.jpg": row.jpg_key,
        "card.gif": row.gif_key,
    }
    media: dict[str, Any] = {}
    signer = container.media_signer
    for name, filename, mime in _MEDIA_FILES:
        if stored[filename] is None:
            media[name] = None
            continue
        key = card_key(row.id, filename)
        play = signer.url_for(key, purpose=MediaPurpose.PLAY, ttl_s=MEDIA_LINK_TTL_S, now=now)
        download = signer.url_for(
            key, purpose=MediaPurpose.DOWNLOAD, ttl_s=MEDIA_LINK_TTL_S, now=now
        )
        media[name] = {
            "url": play,
            "downloadUrl": f"{download}?dl=1",
            "mime": mime,
            "expiresInS": MEDIA_LINK_TTL_S,
        }
    return media


def _render_view(container: WebApiContainer, row: CardRow, now: datetime) -> dict[str, Any]:
    is_done = row.status == "done"
    return {
        "id": str(row.id),
        "styleId": row.style_id,
        "status": row.status,
        "failure": row.failure_code if row.status == "failed" else None,
        "media": _media_view(container, row, now) if is_done else None,
        "delivery": {"deliveredAt": _iso(row.delivered_at), "error": row.delivery_error},
        "expiresAt": _iso(row.expires_at),
    }


async def _owned_row(ports: NewYearWebPorts, card_id: UUID, telegram_user_id: int) -> CardRow:
    found = await ports.ports.repo.get_owned(card_id, owner_key_for_telegram(telegram_user_id))
    if is_err(found):
        _LOGGER.warning(
            "a New Year card could not be read",
            extra={"event": "webapi.newyear.unreadable", "card_id": str(card_id)},
        )
        raise _card_unavailable()
    if found.value is None:
        raise _not_found()
    return found.value


# ---------------------------------------------------------------------------
# The router
# ---------------------------------------------------------------------------
def build_newyear_router() -> APIRouter:
    router = APIRouter(tags=["newyear"])

    @router.get(CARDS_ROUTE)
    async def catalogue(request: Request) -> Response:
        container: WebApiContainer = request.app.state.container
        ports = _ports(container)
        caller = await resolve_caller(request, container)
        policy = ports.policy
        remaining: int | None = None
        resets_at: str | None = None
        telegram_user_id = caller.telegram_user_id
        if telegram_user_id is not None and telegram_user_id > 0:
            budget = ports.ports.budget
            if budget is None:
                remaining = policy.per_day
            else:
                peeked = await budget.peek(
                    owner_key_for_telegram(telegram_user_id),
                    limit=policy.per_day,
                    now=container.clock(),
                )
                if is_err(peeked):
                    _LOGGER.warning(
                        "the New Year card budget could not be read for the gallery",
                        extra={"event": "webapi.newyear.peek_failed"},
                    )
                else:
                    remaining = peeked.value.remaining
                    resets_at = peeked.value.resets_at.isoformat()
        body = {
            "enabled": policy.enabled,
            "free": charge_for(policy) is CardCharge.FREE,
            "priceCredits": policy.price_credits,
            "dailyLimit": policy.per_day,
            "remainingToday": remaining,
            "resetsAt": resets_at,
            "signInRequired": telegram_user_id is None,
            "previewVersion": PREVIEW_VERSION,
            "styles": [
                {
                    "id": card_style.id,
                    "order": card_style.order,
                    "titles": dict(card_style.titles),
                    "previewUrl": PREVIEWS_PREFIX + preview_filename(card_style.id, "mp4"),
                    "posterUrl": PREVIEWS_PREFIX + preview_filename(card_style.id, "jpg"),
                }
                for card_style in CATALOGUE
            ],
        }
        return _json(body)

    @router.api_route(PREVIEWS_ROUTE, methods=["GET", "HEAD"])
    async def preview(request: Request, file: str) -> Response:
        container: WebApiContainer = request.app.state.container
        if not _ports(container).policy.enabled:
            raise _card_unavailable()  # switched off means hidden (§2.6), previews included
        matched = _PREVIEW_FILE.fullmatch(file)
        sha256 = preview_manifest().get(file) if matched is not None else None
        storage = _preview_storage()
        if matched is None or sha256 is None or storage is None:
            raise _not_found()
        return await serve_stored(
            request,
            container,
            key=file,
            mime=_PREVIEW_MIMES[matched.group(1)],
            sha256=sha256,
            filename=file,
            is_download=False,
            storage=storage,
            log_context={"preview": file},
        )

    @router.post(RENDERS_ROUTE)
    async def start_render(request: Request, body: RenderBody) -> Response:
        container: WebApiContainer = request.app.state.container
        caller = await guard_write(request, container)
        ports = _ports(container)
        telegram_user_id = _telegram_id(caller)
        owner_key = owner_key_for_telegram(telegram_user_id)
        # Rules 1-5 BEFORE the limiter: a typo answered 422 must not spend the caller's burst
        # or the shared per-IP day bucket (a CGNAT address is many customers). ``request_card``
        # checks them again; rule 6 (moderation) stays there.
        if ports.policy.enabled:
            _refuse_a_bad_name(body, container.clock())
        await _check_limits(
            container,
            newyear_subjects(
                caller_key=f"acct:{telegram_user_id}", ip=client_ip(request, container)
            ),
            route="render",
        )
        channel: Literal["web", "miniapp"] = "miniapp" if caller.is_bearer else "web"
        # The web has no server-side UI language for a caller: the SPA's card locale (its
        # interface language) stands in for it, uz_latn when it sends none.
        ui_language = Language(body.locale) if body.locale is not None else Language.UZ_LATN
        outcome = await request_card(
            CardRequest(
                owner_key=owner_key,
                telegram_user_id=telegram_user_id,
                channel=channel,
                style_id=body.style_id,
                recipient_raw=body.recipient_name,
                sender_raw=body.sender_name,
                ui_language=ui_language,
                locale_override=body.locale,
                deliver_chat_id=None,
                progress_message_id=None,
            ),
            ports.ports,
            ports.policy,
        )
        if isinstance(outcome, CardRefusal):
            raise _refusal_problem(outcome, container.clock())
        ticket: CardTicket = outcome
        _LOGGER.info(
            "a New Year card was requested from the web",
            extra={
                "event": "webapi.newyear.requested",
                "card_id": str(ticket.card_id),
                "style_id": body.style_id,
                "channel": channel,
                "cached": ticket.cached,
            },
        )
        return _json(
            {
                "id": str(ticket.card_id),
                "status": ticket.status,
                "cached": ticket.cached,
                "statusPath": RENDER_ROUTE.format(card_id=ticket.card_id),
            },
            status_code=202,
        )

    @router.get(RENDER_ROUTE)
    async def render_status(request: Request, card_id: str) -> Response:
        container: WebApiContainer = request.app.state.container
        ports = _ports(container)
        caller = await resolve_caller(request, container)
        telegram_user_id = caller.telegram_user_id
        parsed = _parse_card_id(card_id)
        if telegram_user_id is None or telegram_user_id <= 0:
            raise _not_found()
        row = await _owned_row(ports, parsed, telegram_user_id)
        return _json(_render_view(container, row, container.clock()))

    @router.post(SEND_ROUTE)
    async def send_to_chat(request: Request, card_id: str) -> Response:
        container: WebApiContainer = request.app.state.container
        caller = await guard_write(request, container)
        ports = _ports(container)
        if not ports.policy.enabled:
            raise _card_unavailable()  # switched off: no new Telegram upload is started (§2.6)
        telegram_user_id = _telegram_id(caller)
        parsed = _parse_card_id(card_id)
        row = await _owned_row(ports, parsed, telegram_user_id)
        if row.status in ("queued", "rendering"):
            raise _problem(
                WebApiErrorCode.CARD_BUSY,
                "this card is still being made",
                details={"id": str(row.id)},
            )
        if row.status != "done":
            raise _not_found()
        await _check_limits(
            container, newyear_send_subjects(caller_key=f"acct:{telegram_user_id}"), route="send"
        )
        now = container.clock()
        claimed = await ports.ports.repo.claim_resend(row.id, now, min_gap_s=SEND_MIN_GAP_S)
        if is_err(claimed):
            raise _card_unavailable()
        if not claimed.value:
            raise _problem(
                WebApiErrorCode.RATE_LIMITED,
                "this card was sent a moment ago",
                details={"resetsAt": (now + timedelta(seconds=SEND_MIN_GAP_S)).isoformat()},
                headers={"Retry-After": str(SEND_MIN_GAP_S)},
            )
        queued = await ports.ports.queue.enqueue(row.id, telegram_user_id, None)
        if is_err(queued):
            raise _card_unavailable()
        _LOGGER.info(
            "a New Year card was sent to its owner's chat from the Mini App",
            extra={"event": "webapi.newyear.send_requested", "card_id": str(row.id)},
        )
        return _json({"sent": True}, status_code=202)

    return router


def _json(body: Mapping[str, Any], *, status_code: int = 200) -> Response:
    return JSONResponse(dict(body), status_code=status_code, headers=_NO_STORE)
