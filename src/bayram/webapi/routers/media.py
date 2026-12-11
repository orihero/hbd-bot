"""``GET|HEAD /m/{exp}/{sig}/{key}`` — signed, range-capable archive media.

WEB_AND_MINI_APP_BUILD_PLAN §4.3 item 4. A link minted by
:class:`bayram.media_urls.HmacMediaSigner` carries its own authorisation, so an ``<audio>``
element's many range requests cost no session lookup. The order of checks, each decided before
a byte moves:

1. **The signature** — constant-time, through ``HmacMediaSigner.verify``: shape, then MAC, then
   expiry. A malformed or forged link is **404** (a probe learns nothing); a genuine link past
   its expiry is **410** ``link_expired``, so the page knows to ask for a fresh one. ``?dl=1``
   verifies the link as a ``download`` link — the purpose is signed, so a play link cannot be
   turned into a download by appending the parameter — and answers it as an attachment.
2. **The asset** — :func:`bayram.db.web_media.find_archived_media`: archive keys only, the song
   or the lyric card only, an allow-listed type only, within retention. Otherwise 404. A
   ``cards/`` key is a New Year card (NEW_YEAR_CARDS_SPEC §5.7) and is looked up by
   :func:`bayram.db.web_media.find_card_media` instead: a ``done``, unexpired card whose row
   still records that key. Its attachment is ``bayram-yangi-yil.mp4`` / ``.jpg`` / ``.gif``.
   A ``namevideos/`` key is a New Year name video (NEW_YEAR_NAME_VIDEO_SPEC §5.7), looked up
   by :func:`bayram.db.web_media.find_namevideo_media`: an unexpired media row that still
   records that key. Its attachment is ``bayram-yangi-yil-tabrik.mp4`` / ``.jpg``.
3. **The ETag** — the asset's sha256 — and ``If-None-Match`` → **304** with no body.
4. **The range** — :func:`bayram.http.range.parse_range` against ``Storage.size``, never
   ``assets.size_bytes``: **206** with ``Content-Range``, **416** past the end, **200** whole.

Never in a response: the key's order id beyond the path the client already sent, a filesystem
path, or the recipient's name — the attachment is named ``bayram-song.mp3`` /
``bayram-lyrics.png`` whatever the order.

``Cache-Control`` stays the security-headers middleware's ``no-store``; ``Referrer-Policy:
no-referrer`` keeps a bearer link out of every Referer header.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Final

from fastapi import APIRouter, Request
from starlette.responses import Response, StreamingResponse

from bayram.contracts import AssetKind, Storage, is_err
from bayram.db.web_media import (
    CARD_KEY_PREFIX,
    NAMEVIDEO_KEY_PREFIX,
    ArchivedMedia,
    CardMedia,
    NameVideoMedia,
    find_archived_media,
    find_card_media,
    find_namevideo_media,
)
from bayram.http.range import RangeOutcome, etag_for, etag_matches, parse_range
from bayram.logging import get_logger
from bayram.media_urls import MEDIA_PATH_PREFIX, MediaPurpose, MediaVerdict
from bayram.webapi.container import WebApiContainer
from bayram.webapi.errors import WebApiErrorCode, WebApiProblemError

__all__ = [
    "CARD_STEM",
    "DOWNLOAD_QUERY",
    "MEDIA_ROUTE",
    "NAMEVIDEO_STEM",
    "build_media_router",
    "card_filename",
    "download_filename",
    "namevideo_filename",
    "serve_archived_media",
    "serve_stored",
]

_LOGGER: Final = get_logger(__name__)

#: The route template. ``key`` is ``:path`` because an archive key has two slashes in it.
MEDIA_ROUTE: Final[str] = f"{MEDIA_PATH_PREFIX}/{{expires}}/{{signature}}/{{key:path}}"

#: ``?dl=1`` asks for the bytes as an attachment, verified as a ``download`` link.
DOWNLOAD_QUERY: Final[str] = "dl"

_EXTENSIONS: Final[dict[str, str]] = {
    "audio/mpeg": ".mp3",
    "audio/ogg": ".ogg",
    "audio/mp4": ".m4a",
    "image/png": ".png",
    "video/mp4": ".mp4",
    "image/jpeg": ".jpg",
    "image/gif": ".gif",
}
_STEMS: Final[dict[AssetKind, str]] = {
    AssetKind.SONG: "bayram-song",
    AssetKind.LYRIC_CARD: "bayram-lyrics",
}

#: A New Year card's attachment stem (NEW_YEAR_CARDS_SPEC §5.7). Separate from :data:`_STEMS`,
#: which is keyed by the ORDER asset kind.
CARD_STEM: Final[str] = "bayram-yangi-yil"
#: A name video's attachment stem (NEW_YEAR_NAME_VIDEO_SPEC §5.7).
NAMEVIDEO_STEM: Final[str] = "bayram-yangi-yil-tabrik"


def download_filename(media: ArchivedMedia) -> str:
    """A constant, PII-free attachment name per kind and type."""
    return f"{_STEMS.get(media.kind, 'bayram')}{_EXTENSIONS.get(media.mime, '')}"


def _not_found() -> WebApiProblemError:
    return WebApiProblemError(WebApiErrorCode.NOT_FOUND, "not found")


async def serve_stored(
    request: Request,
    container: WebApiContainer,
    *,
    key: str,
    mime: str,
    sha256: str,
    filename: str,
    is_download: bool,
    storage: Storage | None = None,
    log_context: Mapping[str, str] | None = None,
) -> Response:
    """Steps 3 and 4 above for an object already authorised and found: ETag, then the range.

    The one place that owns ``ETag``/``If-None-Match``, ``Range`` and ``Content-Disposition``,
    shared by order assets (:func:`serve_archived_media`), New Year card files (the ``cards/``
    branch) and the New Year previews (``storage`` = a file-backed reader over the package's
    preview folder). ``filename`` must be constant and PII-free; ``log_context`` carries ids
    only.
    """
    store = container.storage if storage is None else storage
    context = dict(log_context or {})
    headers: dict[str, str] = {"Accept-Ranges": "bytes"}
    try:
        etag: str | None = etag_for(sha256)
    except ValueError:
        # A stored digest that is not one. Served without a validator rather than refused:
        # the bytes are fine, only the cache key is unusable.
        _LOGGER.warning(
            "an archived asset carries a sha256 that is not a digest",
            extra={"event": "webapi.media.bad_digest", **context},
        )
        etag = None
    if etag is not None:
        headers["ETag"] = etag
        if etag_matches(request.headers.get("if-none-match"), etag):
            return Response(status_code=304, headers=headers)

    disposition = "attachment" if is_download else "inline"
    headers["Content-Disposition"] = f'{disposition}; filename="{filename}"'

    size = await store.size(key)
    if is_err(size):
        # The row exists and the object does not (swept, or never archived). 404, and the
        # storage layer's message — which may carry a path — goes to the log only.
        _LOGGER.warning(
            "an archived asset's object is missing",
            extra={"event": "webapi.media.object_missing", **context},
        )
        raise _not_found()
    total = size.value

    wanted = parse_range(request.headers.get("range"), total=total)
    if wanted.outcome is RangeOutcome.UNSATISFIABLE:
        raise WebApiProblemError(
            WebApiErrorCode.RANGE_NOT_SATISFIABLE,
            "that byte range is past the end of this object",
            headers={"Content-Range": f"bytes */{total}", "Accept-Ranges": "bytes"},
        )
    is_partial = wanted.outcome is RangeOutcome.SATISFIABLE
    if not is_partial and total == 0:
        headers["Content-Length"] = "0"
        return Response(content=b"", media_type=mime, headers=headers)
    served = wanted if is_partial else parse_range(f"bytes=0-{total - 1}", total=total)
    headers["Content-Length"] = str(served.length)
    if is_partial:
        headers["Content-Range"] = served.content_range(total=total)
    status = 206 if is_partial else 200
    if request.method == "HEAD":
        return Response(status_code=status, media_type=mime, headers=headers)

    chunks = await store.open_range(key, start=served.start, end=served.last)
    if is_err(chunks):
        _LOGGER.warning(
            "an archived asset could not be opened",
            extra={"event": "webapi.media.open_failed", **context},
        )
        raise WebApiProblemError(
            WebApiErrorCode.SERVICE_UNAVAILABLE, "the media store is unavailable"
        )
    return StreamingResponse(chunks.value, status_code=status, media_type=mime, headers=headers)


async def serve_archived_media(
    request: Request, container: WebApiContainer, media: ArchivedMedia, *, is_download: bool
) -> Response:
    """An order asset, through :func:`serve_stored` under its constant download name.

    Shared with the public share page's ``/g/{code}/audio`` (:mod:`.share`), whose
    authorisation is the live link rather than a signature — the bytes are served identically.
    """
    return await serve_stored(
        request,
        container,
        key=media.key,
        mime=media.mime,
        sha256=media.sha256,
        filename=download_filename(media),
        is_download=is_download,
        log_context={"asset_id": str(media.asset_id)},
    )


def card_filename(media: CardMedia) -> str:
    """``bayram-yangi-yil.mp4`` / ``.jpg`` / ``.gif`` — never the recipient's name."""
    return f"{CARD_STEM}{media.extension}"


def namevideo_filename(media: NameVideoMedia) -> str:
    """``bayram-yangi-yil-tabrik.mp4`` / ``.jpg`` — never the recipient's name."""
    return f"{NAMEVIDEO_STEM}{media.extension}"


def build_media_router() -> APIRouter:
    router = APIRouter(tags=["media"])

    @router.api_route(MEDIA_ROUTE, methods=["GET", "HEAD"], include_in_schema=False)
    async def serve_media(request: Request, expires: str, signature: str, key: str) -> Response:
        container: WebApiContainer = request.app.state.container
        now = container.clock()
        is_download = request.query_params.get(DOWNLOAD_QUERY) == "1"
        purpose = MediaPurpose.DOWNLOAD if is_download else MediaPurpose.PLAY
        verdict = container.media_signer.verify(
            expires=expires, signature=signature, key=key, purpose=purpose, now=now
        )
        if verdict is MediaVerdict.INVALID:
            raise _not_found()
        if verdict is MediaVerdict.EXPIRED:
            raise WebApiProblemError(WebApiErrorCode.LINK_EXPIRED, "this link has expired")

        if key.startswith(CARD_KEY_PREFIX):
            card = await find_card_media(container.session_factory, key, now=now)
            if card is None:
                raise _not_found()
            return await serve_stored(
                request,
                container,
                key=card.key,
                mime=card.mime,
                sha256=card.sha256,
                filename=card_filename(card),
                is_download=is_download,
                log_context={"card_id": str(card.card_id)},
            )

        if key.startswith(NAMEVIDEO_KEY_PREFIX):
            video = await find_namevideo_media(container.session_factory, key, now=now)
            if video is None:
                raise _not_found()
            return await serve_stored(
                request,
                container,
                key=video.key,
                mime=video.mime,
                sha256=video.sha256,
                filename=namevideo_filename(video),
                is_download=is_download,
                log_context={"media_id": str(video.media_id)},
            )

        media = await find_archived_media(container.session_factory, key, now=now)
        if media is None:
            raise _not_found()

        return await serve_archived_media(request, container, media, is_download=is_download)

    return router
