"""Share links: the owner's switch (``/api/orders/{id}/share``) and the public ``/g/`` page.

WEB_AND_MINI_APP_BUILD_PLAN §2 and §4.4, WEB_AND_MINI_APP_PLAN §6 (FR-59/60/61), MOCKUP_SPEC
MA-7 "share-page sheet" and W-3.

**The owner's side** (signed in; every write behind :func:`bayram.webapi.identity.guard_write`):

* ``GET`` — the order's live link, or ``{"link": null}`` when sharing is off;
* ``POST {showLyrics, senderDisplay}`` — turn sharing on. The live link is answered when there
  is one, with the options updated IN PLACE, so a code already sent to someone keeps working;
  otherwise one is minted (:func:`bayram.db.share_links.ensure_link`). Only a DELIVERED order
  whose song is still archived can be shared (409 ``share_unavailable``). Lyrics are off and
  the sender line is empty unless chosen;
* ``DELETE`` — revoke (204, idempotent). The code is dead at once: the public query cannot
  return a revoked row.
* ``POST /api/orders/{id}/share/prepared {language?}`` — **the Mini App's** ``shareMessage``
  (WEB_AND_MINI_APP_BUILD_PLAN §11): a Telegram-prepared inline message carrying the LIVE
  link, answered as ``{preparedMessageId, expiresAt, url}``. Only a Mini App bearer may ask
  (403 ``miniapp_required``): the id is usable only inside Telegram by the account it was
  prepared for. It never turns sharing on — no live link is 409 ``share_unavailable`` with
  ``reason: no_share_link`` — so the owner's choices stay the share sheet's. The Bot API call
  is made by the WORKER (``prepare_share_message``), because this process holds no bot token;
  a slow or absent worker is 503. The message names nobody (``bayram.runtime.share_job``).

Another account's order is the unknown order's 404, as in the library.

**The public side** (no auth, the apex ``bayrambot.uz`` serves only ``/g/*`` and ``/assets/*``):

* ``GET /g/{code}`` — ``share.html`` filled server-side (:mod:`bayram.webapi.share_page`):
  constant OG tags, a generic ``og:image``, the escaped data island and the CSP nonce. It reads
  :func:`bayram.db.share_links.public_share` — the narrow, recipient-free DTO — and nothing
  else, so the recipient's name is not in this module's reach. One view is counted;
* ``GET|HEAD /g/{code}/audio`` and ``GET /g/{code}/lyrics`` — the song and (only if the sender
  showed it) the lyric card, served by the signed media route's own code path
  (:func:`bayram.webapi.routers.media.serve_archived_media`: archive keys, ETag/304,
  Range/206). The live link is the authorisation; the bytes are on the share origin because
  ``media-src`` allows ``/g/`` there and the apex proxies nothing else. A first-byte ``GET``
  counts one play.

A code that is not 10-24 base62 characters is a JSON 404 without a database read. A
well-formed code with no live link — revoked, expired, refunded, purged or never minted — is
**410** with one generic page: telling those apart would tell a stranger which codes existed.

**Rate limit.** Every well-formed lookup is charged per IP address
(:data:`bayram.webapi.limiter.SHARE_PAGE_RULES_BY_IP` / ``SHARE_MEDIA_RULES_BY_IP``) before
the database is read; over the ceiling is 429 with ``Retry-After``. **It fails OPEN** — unlike
the lyric limiter, which guards vendor spend: a share lookup spends nothing, codes are not
enumerable at any rate the limiter would allow, and a Redis outage must not take every shared
song offline. The fault is logged (``webapi.share.limiter_unavailable``).

Every ``/g/`` response carries ``X-Robots-Tag: noindex, nofollow`` and the process-wide
``no-store`` and ``no-referrer``. ``robots.txt`` (:func:`bayram.webapi.site.robots_txt`)
deliberately does NOT disallow ``/g/`` for ``*``: a disallowed page's noindex is never read, and
the URL could still be listed from a link (SEO_AND_LLM_SEO_RESEARCH §5.2). It DOES disallow it
for the training-only crawlers (:data:`bayram.webapi.site.TRAINING_CRAWLERS`), because noindex
does not stop a song, its sung name or its lyric card being kept as training data.

A fetch whose ``User-Agent`` names a crawler (:func:`is_crawler`) — a search bot reading the
noindex, a link-preview bot — is served but not counted as a view or a play, so the owner's
counts are people.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any, Final
from uuid import UUID

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel
from starlette.responses import HTMLResponse, Response

from bayram.contracts import AssetKind, Err, Language, OrderState
from bayram.db.models.share_link import SENDER_DISPLAY_LENGTH, SHORT_CODE_LENGTH
from bayram.db.share_links import OwnerShareLink, PublicShare, SqlShareLinks
from bayram.db.web_library import LibraryOrder, get_owned_order
from bayram.db.web_media import ArchivedMedia, find_archived_media
from bayram.http.security_headers import STYLE_NONCE_STATE_KEY
from bayram.logging import get_logger
from bayram.webapi.container import WebApiContainer
from bayram.webapi.errors import WebApiErrorCode, WebApiProblemError
from bayram.webapi.identity import client_ip, guard_write, resolve_caller
from bayram.webapi.limiter import (
    SHARE_MEDIA_RULES_BY_IP,
    SHARE_PAGE_RULES_BY_IP,
    LimitRule,
    LimitVerdict,
    share_subjects,
)
from bayram.webapi.routers.media import serve_archived_media
from bayram.webapi.settings import WebApiSettings
from bayram.webapi.share_page import (
    SharePageUrls,
    fill_share_page,
    gone_page,
    rate_limited_page,
    share_path,
    unavailable_page,
)

__all__ = [
    "OWNER_SHARE_ROUTE",
    "PREPARED_SHARE_ROUTE",
    "ROBOTS_HEADER",
    "SHARE_AUDIO_ROUTE",
    "SHARE_CODE",
    "SHARE_LYRICS_ROUTE",
    "SHARE_PAGE_ROUTE",
    "build_share_router",
    "is_crawler",
    "normalise_sender_display",
]

_LOGGER: Final = get_logger(__name__)

OWNER_SHARE_ROUTE: Final[str] = "/api/orders/{order_id}/share"
PREPARED_SHARE_ROUTE: Final[str] = "/api/orders/{order_id}/share/prepared"
SHARE_PAGE_ROUTE: Final[str] = "/g/{code}"
SHARE_AUDIO_ROUTE: Final[str] = "/g/{code}/audio"
SHARE_LYRICS_ROUTE: Final[str] = "/g/{code}/lyrics"

#: A share code's shape: base62, from the schema's 10-character floor to the column's width.
SHARE_CODE: Final[re.Pattern[str]] = re.compile(rf"[0-9A-Za-z]{{10,{SHORT_CODE_LENGTH}}}")

ROBOTS_HEADER: Final[tuple[str, str]] = ("X-Robots-Tag", "noindex, nofollow")

#: Unicode categories a sender line may not carry: controls, format characters (bidi
#: overrides, zero-width joiners used to spoof), unassigned and private-use code points.
_REFUSED_CATEGORIES: Final[frozenset[str]] = frozenset({"Cc", "Cf", "Cn", "Co", "Cs"})
_WHITESPACE: Final[re.Pattern[str]] = re.compile(r"\s+")


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid", alias_generator=to_camel, populate_by_name=True)


class ShareOptions(_Body):
    """The share sheet's two choices. Both off unless chosen (MOCKUP_SPEC MA-7)."""

    show_lyrics: bool = False
    #: Checked against :data:`SENDER_DISPLAY_LENGTH` after normalising, not here.
    sender_display: str | None = Field(default=None, max_length=4 * SENDER_DISPLAY_LENGTH)


class PreparedShareBody(_Body):
    """The language the prepared message is written in (the Mini App's interface language)."""

    language: Language = Language.UZ_LATN


def _invalid_sender(reason: str) -> WebApiProblemError:
    return WebApiProblemError(
        WebApiErrorCode.VALIDATION_FAILED,
        "the sender's name cannot be used on a share page",
        details={
            "field": "senderDisplay",
            "reason": reason,
            "limit": SENDER_DISPLAY_LENGTH,
        },
    )


def normalise_sender_display(value: str | None) -> str | None:
    """The sender line as it will be shown: NFC, whitespace collapsed, ``None`` when blank.

    Refused (422): a control, format, private-use or unassigned character, or more than
    :data:`SENDER_DISPLAY_LENGTH` characters. Markup characters are NOT refused — every value
    is escaped where it is printed — so "Aziz & Malika" stays what the sender typed.
    """
    if value is None:
        return None
    text = unicodedata.normalize("NFC", value)
    if any(
        unicodedata.category(char) in _REFUSED_CATEGORIES for char in text if not char.isspace()
    ):
        raise _invalid_sender("character")
    text = _WHITESPACE.sub(" ", text).strip()
    if not text:
        return None
    if len(text) > SENDER_DISPLAY_LENGTH:
        raise _invalid_sender("too_long")
    return text


def _share_links(container: WebApiContainer) -> SqlShareLinks:
    return SqlShareLinks(container.session_factory, clock=container.clock)


def _unavailable() -> WebApiProblemError:
    return WebApiProblemError(
        WebApiErrorCode.SERVICE_UNAVAILABLE,
        "sharing is unavailable right now",
        details={"reason": "share_unavailable"},
    )


def _link_view(link: OwnerShareLink, settings: WebApiSettings) -> dict[str, Any]:
    return {
        "code": link.short_code,
        "url": f"{settings.share_origin}{share_path(link.short_code)}",
        "showLyrics": link.show_lyrics,
        "senderDisplay": link.sender_display,
        "expiresAt": link.expires_at.isoformat(),
        "createdAt": link.created_at.isoformat(),
        "views": link.views,
        "plays": link.plays,
    }


async def _owned(container: WebApiContainer, order_id: UUID, tg: int) -> LibraryOrder:
    try:
        found = await get_owned_order(
            container.session_factory, order_id=order_id, telegram_user_id=tg, now=container.clock()
        )
    except Exception as exc:
        _LOGGER.warning(
            "an order could not be read for sharing",
            extra={"event": "webapi.share.order_unreadable", "detail": repr(exc)},
        )
        raise _unavailable() from exc
    if found is None:
        raise WebApiProblemError(WebApiErrorCode.NOT_FOUND, "not found")
    return found


def _signed_in(telegram_user_id: int | None) -> int:
    if telegram_user_id is None:
        raise WebApiProblemError(WebApiErrorCode.AUTH_REQUIRED, "sign in to share your song")
    return telegram_user_id


def _not_shareable() -> WebApiProblemError:
    return WebApiProblemError(
        WebApiErrorCode.SHARE_UNAVAILABLE, "this song cannot be shared (not delivered or expired)"
    )


# ---------------------------------------------------------------------------
# Public side helpers
# ---------------------------------------------------------------------------
def _nonce(request: Request) -> str:
    state: dict[str, object] = request.scope.get("state") or {}
    return str(state.get(STYLE_NONCE_STATE_KEY, ""))


def _robots(headers: dict[str, str] | None = None) -> dict[str, str]:
    name, value = ROBOTS_HEADER
    return {**(headers or {}), name: value}


def _well_formed(code: str) -> str:
    if SHARE_CODE.fullmatch(code) is None:
        raise WebApiProblemError(WebApiErrorCode.NOT_FOUND, "not found", headers=_robots())
    return code


async def _charge(
    request: Request, container: WebApiContainer, rules: Sequence[LimitRule], *, now: datetime
) -> LimitVerdict | None:
    """The refusing verdict when the caller is over a ceiling, else ``None`` (fails open)."""
    limiter = container.limiter
    if limiter is None:
        return None
    checked = await limiter.check(share_subjects(rules, ip=client_ip(request, container)), now=now)
    if isinstance(checked, Err):
        _LOGGER.warning(
            "the share lookup limiter could not be reached; serving unlimited",
            extra={"event": "webapi.share.limiter_unavailable"},
        )
        return None
    return None if checked.value.is_allowed else checked.value


async def _public(container: WebApiContainer, code: str) -> PublicShare | None:
    """The live link's DTO, ``None`` for no live link. Raises ``_StoreDown`` on a fault."""
    found = await _share_links(container).public(code)
    if isinstance(found, Err):
        raise _StoreDownError
    return found.value


class _StoreDownError(Exception):
    """The share store could not answer."""


# A first-byte range shorter than this is a player's probe (Safari/iOS send ``bytes=0-1``
# and then the real ``bytes=0-`` / ``bytes=0-N``), not a listen of its own.
_PROBE_BYTES: Final[int] = 1024
_FIRST_BYTE_RANGE: Final[re.Pattern[str]] = re.compile(r"bytes=0-(\d*)")


def _starts_a_listen(range_header: str | None) -> bool:
    """Whether a GET of the song is the start of one listen (counted once as a play).

    No Range, an open ``bytes=0-``, or a first-byte range of at least ``_PROBE_BYTES``
    counts; a seek (a range not starting at 0) and a short probe such as ``bytes=0-1`` do not.
    """
    if range_header is None:
        return True
    matched = _FIRST_BYTE_RANGE.fullmatch(range_header.replace(" ", ""))
    if matched is None:
        return False
    end = matched.group(1)
    return end == "" or int(end) + 1 >= _PROBE_BYTES


# A User-Agent that names a robot: search and AI crawlers (``Googlebot``, ``GPTBot``,
# ``Bytespider`` …) and link-preview fetchers (``TelegramBot``, ``facebookexternalhit``,
# ``WhatsApp``). Deliberately broad: a missed person is one uncounted view, a counted bot is a
# number the owner reads as a listener.
_CRAWLER_AGENT: Final[re.Pattern[str]] = re.compile(
    r"bot\b|crawl|spider|slurp|facebookexternalhit|meta-externalagent|whatsapp|preview",
    re.IGNORECASE,
)


def is_crawler(user_agent: str | None) -> bool:
    """Whether a ``/g/`` fetch is a robot's, which is served but not counted (views, plays)."""
    return user_agent is not None and _CRAWLER_AGENT.search(user_agent) is not None


def _gone_problem() -> WebApiProblemError:
    return WebApiProblemError(
        WebApiErrorCode.SHARE_GONE, "this link no longer works", headers=_robots()
    )


def build_share_router(*, template: Callable[[WebApiSettings], Path | None]) -> APIRouter:
    """``template`` resolves ``share.html`` per request (the built bundle, a dev placeholder,
    or ``None`` — then the page is 404, as the SPA shell is without a bundle)."""
    router = APIRouter(tags=["share"])

    # -- the owner --------------------------------------------------------
    @router.get(OWNER_SHARE_ROUTE)
    async def get_share(request: Request, order_id: UUID) -> dict[str, Any]:
        container: WebApiContainer = request.app.state.container
        tg = _signed_in((await resolve_caller(request, container)).telegram_user_id)
        await _owned(container, order_id, tg)
        found = await _share_links(container).for_owner(order_id=order_id, telegram_user_id=tg)
        if isinstance(found, Err):
            raise _unavailable()
        link = found.value
        return {"link": None if link is None else _link_view(link, container.settings)}

    @router.post(OWNER_SHARE_ROUTE)
    async def create_share(
        request: Request, order_id: UUID, options: ShareOptions | None = None
    ) -> dict[str, Any]:
        container: WebApiContainer = request.app.state.container
        caller = await guard_write(request, container)
        tg = _signed_in(caller.telegram_user_id)
        chosen = options or ShareOptions()
        sender = normalise_sender_display(chosen.sender_display)
        order = await _owned(container, order_id, tg)
        if order.state is not OrderState.DELIVERED or not any(
            item.kind is AssetKind.SONG for item in order.media
        ):
            raise _not_shareable()
        ensured = await _share_links(container).ensure(
            order_id=order_id,
            telegram_user_id=tg,
            show_lyrics=chosen.show_lyrics,
            sender_display=sender,
        )
        if isinstance(ensured, Err):
            raise _unavailable()
        if ensured.value is None:
            raise _not_shareable()
        _LOGGER.info(
            "a share link is on",
            extra={
                "event": "webapi.share.enabled",
                "order_id": str(order_id),
                "show_lyrics": chosen.show_lyrics,
                "has_sender": sender is not None,
            },
        )
        return {"link": _link_view(ensured.value, container.settings)}

    @router.post(PREPARED_SHARE_ROUTE)
    async def prepare_share(
        request: Request, order_id: UUID, body: PreparedShareBody | None = None
    ) -> dict[str, Any]:
        container: WebApiContainer = request.app.state.container
        caller = await guard_write(request, container)
        tg = _signed_in(caller.telegram_user_id)
        if not caller.is_bearer:
            raise WebApiProblemError(
                WebApiErrorCode.MINIAPP_REQUIRED, "sharing into Telegram needs the Mini App"
            )
        order = await _owned(container, order_id, tg)
        if order.state is not OrderState.DELIVERED or not any(
            item.kind is AssetKind.SONG for item in order.media
        ):
            raise _not_shareable()
        found = await _share_links(container).for_owner(order_id=order_id, telegram_user_id=tg)
        if isinstance(found, Err):
            raise _unavailable()
        if found.value is None:
            raise WebApiProblemError(
                WebApiErrorCode.SHARE_UNAVAILABLE,
                "turn the share link on first",
                details={"reason": "no_share_link"},
            )
        preparer = container.share_preparer
        if preparer is None:
            raise _unavailable()
        url = _link_view(found.value, container.settings)["url"]
        prepared = await preparer.prepare(
            telegram_user_id=tg,
            share_url=url,
            language=(body or PreparedShareBody()).language,
        )
        if isinstance(prepared, Err):
            _LOGGER.warning(
                "a Mini App share message could not be prepared",
                extra={"event": "webapi.share.prepare_failed", **prepared.error.to_log_dict()},
            )
            raise _unavailable()
        _LOGGER.info(
            "a Mini App share message was prepared",
            extra={"event": "webapi.share.prepared", "order_id": str(order_id)},
        )
        return {
            "preparedMessageId": prepared.value.prepared_message_id,
            "expiresAt": prepared.value.expires_at.isoformat(),
            "url": url,
        }

    @router.delete(OWNER_SHARE_ROUTE, status_code=204)
    async def revoke_share(request: Request, order_id: UUID) -> Response:
        container: WebApiContainer = request.app.state.container
        caller = await guard_write(request, container)
        tg = _signed_in(caller.telegram_user_id)
        await _owned(container, order_id, tg)
        revoked = await _share_links(container).revoke(order_id=order_id, telegram_user_id=tg)
        if isinstance(revoked, Err):
            raise _unavailable()
        if revoked.value:
            _LOGGER.info(
                "a share link was turned off",
                extra={"event": "webapi.share.revoked", "order_id": str(order_id)},
            )
        return Response(status_code=204)

    # -- the public page --------------------------------------------------
    @router.get(SHARE_PAGE_ROUTE, include_in_schema=False)
    async def share_page(request: Request, code: str) -> Response:
        container: WebApiContainer = request.app.state.container
        settings = container.settings
        _well_formed(code)
        nonce = _nonce(request)
        origin = settings.webapi_public_origin
        refused = await _charge(request, container, SHARE_PAGE_RULES_BY_IP, now=container.clock())
        if refused is not None:
            return HTMLResponse(
                rate_limited_page(public_origin=origin, nonce=nonce),
                status_code=429,
                headers=_robots({"Retry-After": str(refused.retry_after_s(container.clock()))}),
            )
        try:
            share = await _public(container, code)
        except _StoreDownError:
            return HTMLResponse(
                unavailable_page(public_origin=origin, nonce=nonce),
                status_code=503,
                headers=_robots(),
            )
        if share is None:
            return HTMLResponse(
                gone_page(public_origin=origin, nonce=nonce), status_code=410, headers=_robots()
            )
        path = template(settings)
        if path is None or not path.is_file():
            raise WebApiProblemError(WebApiErrorCode.NOT_FOUND, "not found", headers=_robots())
        body = fill_share_page(
            path.read_text(encoding="utf-8"),
            share,
            SharePageUrls(share_origin=settings.share_origin, public_origin=origin),
            nonce,
        )
        if is_crawler(request.headers.get("user-agent")):
            return HTMLResponse(body, headers=_robots())
        counted = await _share_links(container).record_view(code)
        if isinstance(counted, Err):
            _LOGGER.warning(
                "a share view could not be counted", extra={"event": "webapi.share.view_uncounted"}
            )
        return HTMLResponse(body, headers=_robots())

    async def _media(request: Request, code: str, kind: AssetKind) -> Response:
        container: WebApiContainer = request.app.state.container
        _well_formed(code)
        now = container.clock()
        refused = await _charge(request, container, SHARE_MEDIA_RULES_BY_IP, now=now)
        if refused is not None:
            raise WebApiProblemError(
                WebApiErrorCode.RATE_LIMITED,
                "too many requests",
                headers=_robots({"Retry-After": str(refused.retry_after_s(now))}),
            )
        try:
            share = await _public(container, code)
        except _StoreDownError as exc:
            raise _unavailable() from exc
        if share is None:
            raise _gone_problem()
        key = share.song_key if kind is AssetKind.SONG else share.lyric_card_key
        if key is None:
            # The sender hid the lyric (or there is no card): nothing at this path.
            raise WebApiProblemError(WebApiErrorCode.NOT_FOUND, "not found", headers=_robots())
        try:
            media: ArchivedMedia | None = await find_archived_media(
                container.session_factory, key, now=now
            )
        except Exception as exc:
            _LOGGER.warning(
                "a shared asset could not be read",
                extra={"event": "webapi.share.media_unreadable", "detail": repr(exc)},
            )
            raise _unavailable() from exc
        if media is None:
            raise _gone_problem()
        response = await serve_archived_media(request, container, media, is_download=False)
        response.headers[ROBOTS_HEADER[0]] = ROBOTS_HEADER[1]
        if (
            kind is AssetKind.SONG
            and request.method == "GET"
            and _starts_a_listen(request.headers.get("range"))
            and response.status_code in (200, 206)
            and not is_crawler(request.headers.get("user-agent"))
        ):
            counted = await _share_links(container).record_view(code, played=True)
            if isinstance(counted, Err):
                _LOGGER.warning(
                    "a share play could not be counted",
                    extra={"event": "webapi.share.play_uncounted"},
                )
        return response

    @router.api_route(SHARE_AUDIO_ROUTE, methods=["GET", "HEAD"], include_in_schema=False)
    async def share_audio(request: Request, code: str) -> Response:
        return await _media(request, code, AssetKind.SONG)

    @router.get(SHARE_LYRICS_ROUTE, include_in_schema=False)
    async def share_lyrics(request: Request, code: str) -> Response:
        return await _media(request, code, AssetKind.LYRIC_CARD)

    return router
