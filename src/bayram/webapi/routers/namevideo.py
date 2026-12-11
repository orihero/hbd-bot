"""``/api/namevideo/*``: the New Year name videos on the website and in the Mini App.

NEW_YEAR_NAME_VIDEO_SPEC §5. Five routes:

* ``GET /api/namevideo/templates`` — the gallery (§5.2): the host's **offer** (§2.5) in
  catalogue order, empty while the feature is switched off. The caller is resolved, not
  required; a Telegram caller also gets today's remaining free videos. ``no-store``.
* ``GET|HEAD /api/namevideo/previews/{file}`` — a preview the current ``PREVIEWS.json`` names
  for an offered template language (§5.3), served from ``<root>/previews/`` (read-only) with
  ``public, max-age=31536000, immutable`` (file names carry their sha256) and Range through
  :func:`bayram.webapi.routers.media.serve_stored`. The name is matched against the manifest
  BEFORE it is joined to a path, so traversal is impossible by construction.
* ``POST /api/namevideo/renders`` — start a video (§5.4). A Telegram identity is required; the
  body is read by hand under a 9 000 000-byte cap (``Content-Length`` first, then a running
  count) because a declared pydantic body would be buffered before any check ran. Then the
  synchronous name rules, the Redis limiter (refused CLOSED), and
  :func:`bayram.namevideo.service.request_video` — the one entry point the bot uses too.
* ``GET /api/namevideo/renders/{id}`` — the owner's status poll (§5.5); signed ``/m/`` links are
  minted here, so ownership is enforced at minting. Anything else is 404.
* ``POST /api/namevideo/renders/{id}/send`` — "send to my Telegram chat" (§5.6).

When :attr:`bayram.webapi.container.WebApiContainer.namevideo` is ``None`` every route answers
503 ``video_unavailable``.

**Logs never carry** the name, the photo, its size or any base64 (§3.2): video id, template,
language, channel, ``cached`` and ``has_photo`` only.

**Imports** (§5.1): the light ``bayram.namevideo`` modules and ``bayram.cards.{text,wire}`` —
never the engine (``bayram.newyear``), cv2, PIL or the render child.
"""

from __future__ import annotations

import base64
import binascii
from collections.abc import Mapping
from dataclasses import replace
from datetime import datetime, timedelta
from typing import Any, Final, Literal
from uuid import UUID

from fastapi import APIRouter, Request
from fastapi.exceptions import RequestValidationError
from pydantic import Field, ValidationError
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from bayram.app.catalog.pricing import Pricing, format_amount
from bayram.app.checkout import (
    ChargeRefused,
    CheckoutUnavailable,
    PaymentStarted,
)
from bayram.app.identity import Account
from bayram.cards.text import MAX_NAME_CHARS, NameRefusal, clean_name
from bayram.cards.wire import owner_key_for_telegram
from bayram.contracts import Language, is_err
from bayram.logging import get_logger
from bayram.media_urls import MediaPurpose
from bayram.namevideo.offer import OfferedTemplate
from bayram.namevideo.photo_intake import MAX_PHOTO_BYTES, PHOTO_MIME_TYPES, PhotoProblem
from bayram.namevideo.policy import (
    NameVideoPolicy,
    VideoCharge,
    charge_for,
    name_video_job_timeout_s,
)
from bayram.namevideo.ports import MediaRow, PurchaseRow, VideoRow
from bayram.namevideo.service import (
    PhotoUpload,
    VideoOffer,
    VideoRefusal,
    VideoRefusalCode,
    VideoRequest,
    VideoTicket,
    request_video,
)
from bayram.namevideo.wire import purchase_key
from bayram.storage import LocalFileStorage, NameVideoFilename, namevideo_key
from bayram.webapi.checkout_rail import WEB_RAIL
from bayram.webapi.container import NameVideoWebPorts, WebApiContainer
from bayram.webapi.errors import WebApiErrorCode, WebApiProblemError
from bayram.webapi.identity import Caller, client_ip, guard_write, resolve_caller
from bayram.webapi.limiter import LimitRule, namevideo_send_subjects, namevideo_subjects
from bayram.webapi.routers.checkout import dev_settle_intent
from bayram.webapi.routers.drafts import ApiBody
from bayram.webapi.routers.media import serve_stored

__all__ = [
    "CLIENT_WAIT_HEADROOM_S",
    "MAX_BODY_BYTES",
    "MAX_PHOTO_BASE64_CHARS",
    "MEDIA_LINK_TTL_S",
    "NameVideoPreviewCacheHeaders",
    "PURCHASE_CHECKOUT_ROUTE",
    "PURCHASE_ROUTE",
    "PREVIEWS_PREFIX",
    "PREVIEWS_ROUTE",
    "PREVIEW_CACHE_CONTROL",
    "RENDERS_ROUTE",
    "RENDER_ROUTE",
    "SEND_MIN_GAP_S",
    "SEND_ROUTE",
    "TEMPLATES_ROUTE",
    "PhotoBody",
    "RenderBody",
    "build_namevideo_router",
]

_LOGGER: Final = get_logger(__name__)

TEMPLATES_ROUTE: Final[str] = "/api/namevideo/templates"
PREVIEWS_PREFIX: Final[str] = "/api/namevideo/previews/"
PREVIEWS_ROUTE: Final[str] = PREVIEWS_PREFIX + "{file}"
RENDERS_ROUTE: Final[str] = "/api/namevideo/renders"
RENDER_ROUTE: Final[str] = RENDERS_ROUTE + "/{video_id}"
SEND_ROUTE: Final[str] = RENDER_ROUTE + "/send"
#: A paid-extra purchase (NEW_YEAR_NAME_VIDEO_SPEC §10.6): read it, or open its payment.
PURCHASE_ROUTE: Final[str] = "/api/namevideo/purchases/{purchase_id}"
PURCHASE_CHECKOUT_ROUTE: Final[str] = PURCHASE_ROUTE + "/checkout"
#: Where a payer of a name video lands after Rahmat (the SPA polls the purchase there).
_NAMEVIDEO_PAGE: Final[str] = "/yangi-yil-tabriklari?p={purchase_id}"

#: The body cap of ``POST /api/namevideo/renders`` (§5.4): base64 of a 6 MiB photo plus slack.
#: The webapi has no global body limit, so this per-route cap is the only one.
MAX_BODY_BYTES: Final[int] = 9_000_000
#: ``photo.data``'s own bound (base64 of 6 MiB plus slack).
MAX_PHOTO_BASE64_CHARS: Final[int] = 8_400_000
#: How long a minted ``/m/`` link for a name video lives (§5.5).
MEDIA_LINK_TTL_S: Final[int] = 3_600
#: One "send to my chat" per video per 30 s (§5.6).
SEND_MIN_GAP_S: Final[int] = 30
#: How long past the worker's job bound a client keeps polling (§5.5): the reaper's margin plus
#: time queued in arq. The poll stops earlier the moment the row is ``done`` or ``failed``.
CLIENT_WAIT_HEADROOM_S: Final[int] = 120
#: ``Retry-After`` for ``video_queue_full`` (§5.4).
_QUEUE_FULL_RETRY_S: Final[int] = 60

#: Preview file names carry their sha256, so their URLs never change content (§5.3).
PREVIEW_CACHE_CONTROL: Final[bytes] = b"public, max-age=31536000, immutable"

_NO_STORE: Final[dict[str, str]] = {"Cache-Control": "no-store"}

#: The files a done video exposes to a browser, by response name (§5.5). Never ``thumb.jpg``.
_MEDIA_FILES: Final[tuple[tuple[str, NameVideoFilename, str], ...]] = (
    ("video", "video.mp4", "video/mp4"),
    ("poster", "poster.jpg", "image/jpeg"),
)


class PhotoBody(ApiBody):
    """The optional photo, base64 in JSON (the API is JSON-only on purpose, §5.4)."""

    mime: str = Field(min_length=1, max_length=64)
    data: str = Field(max_length=MAX_PHOTO_BASE64_CHARS)

    def __repr__(self) -> str:  # a stray repr must never dump the photo
        return "PhotoBody(<redacted>)"


class RenderBody(ApiBody):
    """``POST /api/namevideo/renders`` (camelCase, ``extra=forbid``). Raw bounds only: the real
    name rule is ``bayram.cards.text.clean_name``'s, the real photo rule is
    ``bayram.namevideo.photo_intake.check``'s.

    ``locale`` is optional and not in §5.4's example: the SPA's interface language, used for
    the default video language and the copy of a later "send to my chat" (``uz_latn`` when
    absent), as the cards route does.
    """

    template_id: str = Field(min_length=1, max_length=32)
    lang: str | None = Field(default=None, min_length=2, max_length=2)
    recipient_name: str = Field(max_length=64)
    photo: PhotoBody | None = None
    locale: Literal["uz_latn", "uz_cyrl", "ru", "en"] | None = None


class NameVideoPreviewCacheHeaders:
    """Mark a SUCCESSFUL name-video preview response immutable, outside the security headers.

    The shared security headers stamp ``no-store`` on every path but ``/assets/``; the previews
    are named by their digest (§2.5), so their 200/206/304 answers may be cached for a year. A
    404 or a 503 under the prefix keeps ``no-store``. Mount it OUTSIDE the security headers.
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


def _unavailable() -> WebApiProblemError:
    return _problem(WebApiErrorCode.VIDEO_UNAVAILABLE, "name videos are unavailable right now")


def _not_found() -> WebApiProblemError:
    return _problem(WebApiErrorCode.NOT_FOUND, "not found")


def _too_large() -> WebApiProblemError:
    return _problem(WebApiErrorCode.PAYLOAD_TOO_LARGE, "the request body is too large")


def _ports(container: WebApiContainer) -> NameVideoWebPorts:
    ports = container.namevideo
    if ports is None:
        raise _unavailable()
    return ports


def _telegram_id(caller: Caller) -> int:
    telegram_user_id = caller.telegram_user_id
    if telegram_user_id is None or telegram_user_id <= 0:
        raise _problem(WebApiErrorCode.AUTH_REQUIRED, "sign in with Telegram to make a video")
    return telegram_user_id


def _parse_video_id(raw: str) -> UUID:
    """A malformed id is 404, not 422: one answer for every id the caller cannot see."""
    try:
        return UUID(raw)
    except ValueError:
        raise _not_found() from None


def _retry_after(until: datetime, now: datetime) -> str:
    return str(max(1, int((until - now).total_seconds())))


def _iso(value: datetime | None) -> str | None:
    return None if value is None else value.isoformat()


def _refuse_an_oversized_declaration(request: Request) -> None:
    """413 from the headers alone, before a byte of the body is read (§5.4)."""
    declared = request.headers.get("content-length")
    if declared is None:
        # A body with no declared length (chunked): refused rather than buffered.
        if request.headers.get("transfer-encoding") is not None:
            raise _too_large()
        return
    try:
        length = int(declared)
    except ValueError:
        raise _too_large() from None
    if length < 0 or length > MAX_BODY_BYTES:
        raise _too_large()


async def _read_capped(request: Request) -> bytes:
    """The body under a running cap, which also covers a lying ``Content-Length``."""
    received = bytearray()
    async for chunk in request.stream():
        received.extend(chunk)
        if len(received) > MAX_BODY_BYTES:
            raise _too_large()
    return bytes(received)


def _parse_body(raw: bytes) -> RenderBody:
    try:
        return RenderBody.model_validate_json(raw)
    except ValidationError as exc:
        # Locations only (the shared handler), never the values: they carry a name and a photo.
        raise RequestValidationError(exc.errors(include_input=False, include_url=False)) from None


def _decode_photo(photo: PhotoBody | None) -> PhotoUpload | None:
    if photo is None:
        return None
    try:
        data = base64.b64decode(photo.data, validate=True)
    except (binascii.Error, ValueError):
        raise _problem(
            WebApiErrorCode.VIDEO_PHOTO_REFUSED,
            "this photo cannot be used",
            details={"reason": str(PhotoProblem.NOT_AN_IMAGE)},
        ) from None
    return PhotoUpload(data=data, mime=photo.mime)


async def _check_limits(
    container: WebApiContainer, subjects: tuple[tuple[str, LimitRule], ...], *, route: str
) -> None:
    """The Redis rules; refused CLOSED (503) on a fault or an unwired limiter (§5.4)."""
    limiter = container.limiter
    refused_closed = _problem(
        WebApiErrorCode.SERVICE_UNAVAILABLE,
        "name videos cannot be made right now",
        details={"reason": "limiter_unavailable"},
    )
    if limiter is None:
        raise refused_closed
    now = container.clock()
    checked = await limiter.check(subjects, now=now)
    if is_err(checked):
        _LOGGER.error(
            "a name-video request was refused: the limiter could not be counted",
            extra={"event": "webapi.namevideo.limiter_unavailable", "route": route},
        )
        raise refused_closed
    verdict = checked.value
    if not verdict.is_allowed:
        _LOGGER.warning(
            "a name-video request was refused by the limiter",
            extra={"event": "webapi.namevideo.limited", "route": route, "rule": verdict.rule},
        )
        raise _problem(
            WebApiErrorCode.RATE_LIMITED,
            "too many videos; try again later",
            details={"resetsAt": verdict.resets_at.isoformat()},
            headers={"Retry-After": str(verdict.retry_after_s(now))},
        )


def _refusal_problem(refusal: VideoRefusal, now: datetime) -> WebApiProblemError:
    """§5.4's mapping table."""
    match refusal.code:
        case VideoRefusalCode.UNKNOWN_TEMPLATE:
            return _problem(
                WebApiErrorCode.VALIDATION_FAILED,
                "there is no such video template",
                details={"field": "templateId"},
            )
        case VideoRefusalCode.UNKNOWN_LANG:
            return _problem(
                WebApiErrorCode.VALIDATION_FAILED,
                "this template is not made in that language",
                details={"field": "lang"},
            )
        case VideoRefusalCode.NAME:
            return _problem(
                WebApiErrorCode.VIDEO_NAME_REFUSED,
                "this name cannot be used in a video",
                details={"reason": refusal.reason},
            )
        case VideoRefusalCode.PHOTO:
            return _problem(
                WebApiErrorCode.VIDEO_PHOTO_REFUSED,
                "this photo cannot be used",
                details={"reason": refusal.reason},
            )
        case VideoRefusalCode.DAILY_LIMIT:
            resets_at = refusal.resets_at
            return _problem(
                WebApiErrorCode.VIDEO_DAILY_LIMIT,
                "today's free videos are used up",
                details={"limit": refusal.limit, "resetsAt": _iso(resets_at)},
                headers=None
                if resets_at is None
                else {"Retry-After": _retry_after(resets_at, now)},
            )
        case VideoRefusalCode.BUSY | VideoRefusalCode.RESENT_RECENTLY:
            return _problem(
                WebApiErrorCode.VIDEO_BUSY,
                "a video is already being made",
                details={"id": None if refusal.video_id is None else str(refusal.video_id)},
            )
        case VideoRefusalCode.QUEUE_FULL:
            return _problem(
                WebApiErrorCode.VIDEO_QUEUE_FULL,
                "many videos are being made right now; try again in a minute",
                headers={"Retry-After": str(_QUEUE_FULL_RETRY_S)},
            )
        case _:  # DISABLED, UNAVAILABLE, PRICED
            return _unavailable()


def _template_view(template: OfferedTemplate) -> dict[str, Any]:
    entry = template.entry
    return {
        "id": entry.id,
        "order": entry.order,
        "titles": dict(entry.titles),
        "languages": list(template.languages),
        "takesPhoto": template.takes_photo,
        "speaksName": template.speaks_name,
        "previews": {
            lang: {
                "videoUrl": PREVIEWS_PREFIX + files.mp4,
                "posterUrl": PREVIEWS_PREFIX + files.jpg,
            }
            for lang, files in template.previews.items()
        },
    }


def _media_view(container: WebApiContainer, media: MediaRow, now: datetime) -> dict[str, Any]:
    view: dict[str, Any] = {}
    signer = container.media_signer
    for name, filename, mime in _MEDIA_FILES:
        key = namevideo_key(media.id, filename)
        play = signer.url_for(key, purpose=MediaPurpose.PLAY, ttl_s=MEDIA_LINK_TTL_S, now=now)
        download = signer.url_for(
            key, purpose=MediaPurpose.DOWNLOAD, ttl_s=MEDIA_LINK_TTL_S, now=now
        )
        view[name] = {
            "url": play,
            "downloadUrl": f"{download}?dl=1",
            "mime": mime,
            "expiresInS": MEDIA_LINK_TTL_S,
        }
    view["durationS"] = round(media.duration_ms / 1000)
    view["width"] = media.width
    view["height"] = media.height
    return view


async def _render_view(
    container: WebApiContainer, ports: NameVideoWebPorts, row: VideoRow
) -> dict[str, Any]:
    now = container.clock()
    media: dict[str, Any] | None = None
    if row.status == "done" and row.media_id is not None:
        found = await ports.ports.repo.get_media(row.media_id)
        if is_err(found):
            _LOGGER.warning(
                "a name video's media could not be read",
                extra={"event": "webapi.namevideo.media_unreadable", "video_id": str(row.id)},
            )
            raise _unavailable()
        if found.value is not None and found.value.expires_at > now:
            media = _media_view(container, found.value, now)
    failure = (
        {"code": row.failure_code, "reason": row.failure_reason} if row.status == "failed" else None
    )
    return {
        "id": str(row.id),
        "templateId": row.template_id,
        "lang": row.lang,
        "status": row.status,
        "failure": failure,
        "media": media,
        "delivery": {"deliveredAt": _iso(row.delivered_at), "error": row.delivery_error},
        "expiresAt": _iso(row.expires_at),
    }


async def _owned_row(ports: NameVideoWebPorts, video_id: UUID, telegram_user_id: int) -> VideoRow:
    found = await ports.ports.repo.get_owned(video_id, owner_key_for_telegram(telegram_user_id))
    if is_err(found):
        _LOGGER.warning(
            "a name video could not be read",
            extra={"event": "webapi.namevideo.unreadable", "video_id": str(video_id)},
        )
        raise _unavailable()
    if found.value is None:
        raise _not_found()
    return found.value


# ---------------------------------------------------------------------------
# The router
# ---------------------------------------------------------------------------
def _selling_policy(container: WebApiContainer, policy: NameVideoPolicy) -> NameVideoPolicy:
    """Extras need a rail to pay on: the web's is Rahmat only (D30). Without it, the cap
    refusal as before §10."""
    if container.rahmat is None or not policy.sells_extras:
        return replace(policy, extra_price_minor=0)
    return policy


def _offer_problem(offer: VideoOffer) -> WebApiProblemError:
    return _problem(
        WebApiErrorCode.VIDEO_PAYMENT_REQUIRED,
        "today's free video is used; the next one can be bought",
        details={
            "purchaseId": str(offer.purchase_id),
            "amountMinor": offer.amount_minor,
            "amount": format_amount(offer.amount_minor),
            "currency": offer.currency,
            "resetsAt": _iso(offer.resets_at),
            "validUntil": offer.valid_until.isoformat(),
        },
    )


def _purchase_view(row: PurchaseRow, now: datetime) -> dict[str, Any]:
    state: str = row.state
    if state == "awaiting" and row.valid_until <= now:
        state = "expired"  # the sweep has not run yet; the caller sees the truth
    return {
        "id": str(row.id),
        "state": state,
        "videoId": None if row.video_id is None else str(row.video_id),
        "amountMinor": row.amount_minor,
        "amount": format_amount(row.amount_minor),
        "currency": row.currency,
        "validUntil": row.valid_until.isoformat(),
    }


async def _owned_purchase(
    ports: NameVideoWebPorts, raw_id: str, telegram_user_id: int
) -> PurchaseRow:
    store = ports.ports.purchases
    if store is None:
        raise _unavailable()
    found = await store.get_owned(_parse_video_id(raw_id), owner_key_for_telegram(telegram_user_id))
    if is_err(found):
        raise _unavailable()
    if found.value is None:
        raise _not_found()
    return found.value


def build_namevideo_router() -> APIRouter:
    router = APIRouter(tags=["namevideo"])

    @router.get(TEMPLATES_ROUTE)
    async def templates(request: Request) -> Response:
        container: WebApiContainer = request.app.state.container
        ports = _ports(container)
        caller = await resolve_caller(request, container)
        policy = ports.policy
        offer = ports.offer.current()
        enabled = policy.enabled and bool(offer)
        remaining: int | None = None
        resets_at: str | None = None
        telegram_user_id = caller.telegram_user_id
        has_identity = telegram_user_id is not None and telegram_user_id > 0
        if enabled and telegram_user_id is not None and telegram_user_id > 0:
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
                        "the name-video budget could not be read for the gallery",
                        extra={"event": "webapi.namevideo.peek_failed"},
                    )
                else:
                    remaining = peeked.value.remaining
                    resets_at = peeked.value.resets_at.isoformat()
        selling = _selling_policy(container, policy)
        paid_credits = 0
        store = ports.ports.purchases
        if enabled and has_identity and store is not None and telegram_user_id is not None:
            counted = await store.credits(owner_key_for_telegram(telegram_user_id))
            if not is_err(counted):
                paid_credits = counted.value
        body = {
            "enabled": enabled,
            "free": charge_for(policy) is VideoCharge.FREE,
            # The price of one more video once today's free one is used; ``null`` when extras
            # are off (NEW_YEAR_NAME_VIDEO_SPEC §10.6).
            "extraPrice": (
                {
                    "amountMinor": selling.extra_price_minor,
                    "amount": format_amount(selling.extra_price_minor),
                    "currency": selling.currency,
                }
                if selling.sells_extras
                else None
            ),
            # Paid videos not yet made (a failed paid render gives its payment back here).
            "paidCredits": paid_credits,
            "priceCredits": policy.price_credits,
            "dailyLimit": policy.per_day,
            "remainingToday": remaining,
            "resetsAt": resets_at,
            "signInRequired": not has_identity,
            # The poll bound (§5.5), derived from the job's own: a healthy render that waited
            # for the shared slot must never be shown as a timeout.
            "maxWaitS": name_video_job_timeout_s(container.settings) + CLIENT_WAIT_HEADROOM_S,
            "limits": {
                "nameMaxChars": MAX_NAME_CHARS,
                "photoMaxBytes": MAX_PHOTO_BYTES,
                "photoTypes": list(PHOTO_MIME_TYPES),
            },
            # Switched off means invisible (§2.13): the gallery lists nothing.
            "templates": [_template_view(t) for t in offer.templates] if enabled else [],
        }
        return _json(body)

    @router.api_route(PREVIEWS_ROUTE, methods=["GET", "HEAD"])
    async def preview(request: Request, file: str) -> Response:
        container: WebApiContainer = request.app.state.container
        ports = _ports(container)
        if not ports.policy.enabled:
            raise _unavailable()  # switched off means inert (§2.13), previews included
        # Matched against the CURRENT manifest's offered files first, joined to a path after.
        found = ports.offer.current().preview(file)
        if found is None:
            raise _not_found()
        return await serve_stored(
            request,
            container,
            key=found.file,
            mime=found.mime,
            sha256=found.sha256,
            filename=found.file,
            is_download=False,
            storage=LocalFileStorage(ports.offer.previews_dir),
            log_context={"preview": found.file},
        )

    @router.post(RENDERS_ROUTE)
    async def start_render(request: Request) -> Response:
        container: WebApiContainer = request.app.state.container
        ports = _ports(container)
        # The declared length first: a huge body is refused before a byte of it is read.
        _refuse_an_oversized_declaration(request)
        caller = await guard_write(request, container)
        telegram_user_id = _telegram_id(caller)
        body = _parse_body(await _read_capped(request))
        now = container.clock()
        # The cheap client mistakes BEFORE the limiter: a typo or a broken upload answered 422
        # must not spend the caller's burst or the shared per-IP day bucket. ``request_video``
        # checks the name again; moderation and the engine's spelling stay there.
        if ports.policy.enabled:
            cleaned = clean_name(body.recipient_name, field="recipient")
            if isinstance(cleaned, NameRefusal):
                raise _refusal_problem(
                    VideoRefusal(VideoRefusalCode.NAME, reason=str(cleaned)), now
                )
        photo = _decode_photo(body.photo)
        await _check_limits(
            container,
            namevideo_subjects(
                caller_key=f"acct:{telegram_user_id}", ip=client_ip(request, container)
            ),
            route="render",
        )
        channel: Literal["web", "miniapp"] = "miniapp" if caller.is_bearer else "web"
        ui_language = Language(body.locale) if body.locale is not None else Language.UZ_LATN
        outcome = await request_video(
            VideoRequest(
                owner_key=owner_key_for_telegram(telegram_user_id),
                telegram_user_id=telegram_user_id,
                channel=channel,
                template_id=body.template_id,
                lang=body.lang,
                recipient_raw=body.recipient_name,
                photo=photo,
                ui_language=ui_language,
                deliver_chat_id=None,
                progress_message_id=None,
            ),
            ports.ports,
            _selling_policy(container, ports.policy),
        )
        if isinstance(outcome, VideoRefusal):
            raise _refusal_problem(outcome, container.clock())
        if isinstance(outcome, VideoOffer):
            raise _offer_problem(outcome)
        ticket: VideoTicket = outcome
        _LOGGER.info(
            "a name video was requested from the web",
            extra={
                "event": "webapi.namevideo.requested",
                "video_id": str(ticket.video_id),
                "template_id": body.template_id,
                "lang": body.lang,
                "channel": channel,
                "cached": ticket.cached,
                "has_photo": photo is not None,
            },
        )
        return _json(
            {
                "id": str(ticket.video_id),
                "status": ticket.status,
                "cached": ticket.cached,
                "statusPath": RENDER_ROUTE.format(video_id=ticket.video_id),
            },
            status_code=202,
        )

    @router.get(RENDER_ROUTE)
    async def render_status(request: Request, video_id: str) -> Response:
        container: WebApiContainer = request.app.state.container
        ports = _ports(container)
        caller = await resolve_caller(request, container)
        telegram_user_id = caller.telegram_user_id
        parsed = _parse_video_id(video_id)
        if telegram_user_id is None or telegram_user_id <= 0:
            raise _not_found()
        row = await _owned_row(ports, parsed, telegram_user_id)
        return _json(await _render_view(container, ports, row))

    @router.post(SEND_ROUTE)
    async def send_to_chat(request: Request, video_id: str) -> Response:
        container: WebApiContainer = request.app.state.container
        caller = await guard_write(request, container)
        ports = _ports(container)
        if not ports.policy.enabled:
            raise _unavailable()  # switched off: no new Telegram upload is started (§2.13)
        telegram_user_id = _telegram_id(caller)
        parsed = _parse_video_id(video_id)
        row = await _owned_row(ports, parsed, telegram_user_id)
        if row.status in ("queued", "rendering"):
            raise _problem(
                WebApiErrorCode.VIDEO_BUSY,
                "this video is still being made",
                details={"id": str(row.id)},
            )
        if row.status != "done":
            raise _not_found()
        await _check_limits(
            container,
            namevideo_send_subjects(caller_key=f"acct:{telegram_user_id}"),
            route="send",
        )
        now = container.clock()
        claimed = await ports.ports.repo.claim_resend(row.id, now, min_gap_s=SEND_MIN_GAP_S)
        if is_err(claimed):
            raise _unavailable()
        if not claimed.value:
            raise _problem(
                WebApiErrorCode.RATE_LIMITED,
                "this video was sent a moment ago",
                details={"resetsAt": (now + timedelta(seconds=SEND_MIN_GAP_S)).isoformat()},
                headers={"Retry-After": str(SEND_MIN_GAP_S)},
            )
        queued = await ports.ports.queue.enqueue(row.id, telegram_user_id, None)
        if is_err(queued):
            raise _unavailable()
        _LOGGER.info(
            "a name video was sent to its owner's chat from the web",
            extra={"event": "webapi.namevideo.send_requested", "video_id": str(row.id)},
        )
        return _json({"sent": True}, status_code=202)

    @router.get(PURCHASE_ROUTE)
    async def purchase_status(request: Request, purchase_id: str) -> Response:
        container: WebApiContainer = request.app.state.container
        ports = _ports(container)
        caller = await resolve_caller(request, container)
        telegram_user_id = caller.telegram_user_id
        if telegram_user_id is None or telegram_user_id <= 0:
            raise _not_found()
        row = await _owned_purchase(ports, purchase_id, telegram_user_id)
        return _json(_purchase_view(row, container.clock()))

    @router.post(PURCHASE_CHECKOUT_ROUTE)
    async def purchase_checkout(request: Request, purchase_id: str) -> Response:
        """Open the Rahmat payment for one paid-extra offer (§10.6). Idempotent: the key is the
        purchase's own, so a retry or a double tap answers the SAME payment page."""
        container: WebApiContainer = request.app.state.container
        caller = await guard_write(request, container)
        ports = _ports(container)
        telegram_user_id = _telegram_id(caller)
        row = await _owned_purchase(ports, purchase_id, telegram_user_id)
        now = container.clock()
        view = _purchase_view(row, now)
        if view["state"] == "expired":
            raise _problem(
                WebApiErrorCode.VIDEO_OFFER_EXPIRED, "this offer has expired; make the video again"
            )
        if view["state"] != "awaiting":
            return _json({**view, "checkoutUrl": None})
        rail = container.rahmat
        if rail is None:
            raise _problem(
                WebApiErrorCode.CHECKOUT_UNAVAILABLE,
                "the web checkout is unavailable right now",
                details={"reason": "no_rail"},
            )
        language = row.ui_language or Language.UZ_LATN
        service = rail.service(language, Pricing.from_settings(container.settings))
        outcome = await service.start_namevideo(
            Account(telegram_user_id=telegram_user_id, ui_language=language),
            amount_minor=row.amount_minor,
            rail=WEB_RAIL,
            idem_key=purchase_key(row.id, WEB_RAIL),
            channel=caller.sale_channel,
        )
        if isinstance(outcome, CheckoutUnavailable):
            raise _problem(
                WebApiErrorCode.CHECKOUT_UNAVAILABLE,
                "the web checkout is unavailable right now",
                details={"reason": outcome.reason},
            )
        if isinstance(outcome, ChargeRefused):
            _LOGGER.warning(
                "a name-video payment was refused by the rail",
                extra={"event": "webapi.namevideo.pay_refused", **outcome.error.to_log_dict()},
            )
            raise _problem(WebApiErrorCode.CHECKOUT_FAILED, "the payment page could not be opened")
        if not isinstance(outcome, PaymentStarted):
            _LOGGER.error(
                "a name-video payment ended without a payment page",
                extra={"event": "webapi.namevideo.pay_no_page", "outcome": type(outcome).__name__},
            )
            raise _problem(WebApiErrorCode.CHECKOUT_FAILED, "the payment page could not be opened")
        purchase = outcome.purchase
        answer: dict[str, Any] = {
            **view,
            "intentRef": purchase.reference,
            "checkoutUrl": outcome.checkout_url,
            "amountMinor": purchase.amount_minor,
            "amount": format_amount(purchase.amount_minor),
            "currency": purchase.currency,
            "returnPath": _NAMEVIDEO_PAGE.format(purchase_id=row.id),
            "devPaid": False,
        }
        if container.settings.webapi_dev_free_checkout:
            answer["devPaid"] = await dev_settle_intent(
                container, purchase.reference, purchase.amount_minor
            )
        _LOGGER.info(
            "a name-video payment page was opened",
            extra={
                "event": "webapi.namevideo.pay_started",
                "purchase_id": str(row.id),
                "public_ref": purchase.reference,
                "channel": caller.sale_channel.value,
            },
        )
        return _json(answer)

    return router


def _json(body: Mapping[str, Any], *, status_code: int = 200) -> Response:
    return JSONResponse(dict(body), status_code=status_code, headers=_NO_STORE)
