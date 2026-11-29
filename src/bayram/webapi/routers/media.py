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
   or the lyric card only, an allow-listed type only, within retention. Otherwise 404.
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

from typing import Final

from fastapi import APIRouter, Request
from starlette.responses import Response, StreamingResponse

from bayram.contracts import AssetKind, is_err
from bayram.db.web_media import ArchivedMedia, find_archived_media
from bayram.http.range import RangeOutcome, etag_for, etag_matches, parse_range
from bayram.logging import get_logger
from bayram.media_urls import MEDIA_PATH_PREFIX, MediaPurpose, MediaVerdict
from bayram.webapi.container import WebApiContainer
from bayram.webapi.errors import WebApiErrorCode, WebApiProblemError

__all__ = [
    "DOWNLOAD_QUERY",
    "MEDIA_ROUTE",
    "build_media_router",
    "download_filename",
    "serve_archived_media",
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
}
_STEMS: Final[dict[AssetKind, str]] = {
    AssetKind.SONG: "bayram-song",
    AssetKind.LYRIC_CARD: "bayram-lyrics",
}


def download_filename(media: ArchivedMedia) -> str:
    """A constant, PII-free attachment name per kind and type."""
    return f"{_STEMS.get(media.kind, 'bayram')}{_EXTENSIONS.get(media.mime, '')}"


def _not_found() -> WebApiProblemError:
    return WebApiProblemError(WebApiErrorCode.NOT_FOUND, "not found")


async def serve_archived_media(
    request: Request, container: WebApiContainer, media: ArchivedMedia, *, is_download: bool
) -> Response:
    """Steps 3 and 4 above for an asset already authorised and found: ETag, then the range.

    Shared with the public share page's ``/g/{code}/audio`` (:mod:`.share`), whose
    authorisation is the live link rather than a signature — the bytes are served identically.
    """
    headers: dict[str, str] = {"Accept-Ranges": "bytes"}
    try:
        etag: str | None = etag_for(media.sha256)
    except ValueError:
        # A stored digest that is not one. Served without a validator rather than refused:
        # the bytes are fine, only the cache key is unusable.
        _LOGGER.warning(
            "an archived asset carries a sha256 that is not a digest",
            extra={"event": "webapi.media.bad_digest", "asset_id": str(media.asset_id)},
        )
        etag = None
    if etag is not None:
        headers["ETag"] = etag
        if etag_matches(request.headers.get("if-none-match"), etag):
            return Response(status_code=304, headers=headers)

    disposition = "attachment" if is_download else "inline"
    headers["Content-Disposition"] = f'{disposition}; filename="{download_filename(media)}"'

    size = await container.storage.size(media.key)
    if is_err(size):
        # The row exists and the object does not (swept, or never archived). 404, and the
        # storage layer's message — which may carry a path — goes to the log only.
        _LOGGER.warning(
            "an archived asset's object is missing",
            extra={"event": "webapi.media.object_missing", "asset_id": str(media.asset_id)},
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
        return Response(content=b"", media_type=media.mime, headers=headers)
    served = wanted if is_partial else parse_range(f"bytes=0-{total - 1}", total=total)
    headers["Content-Length"] = str(served.length)
    if is_partial:
        headers["Content-Range"] = served.content_range(total=total)
    status = 206 if is_partial else 200
    if request.method == "HEAD":
        return Response(status_code=status, media_type=media.mime, headers=headers)

    chunks = await container.storage.open_range(media.key, start=served.start, end=served.last)
    if is_err(chunks):
        _LOGGER.warning(
            "an archived asset could not be opened",
            extra={"event": "webapi.media.open_failed", "asset_id": str(media.asset_id)},
        )
        raise WebApiProblemError(
            WebApiErrorCode.SERVICE_UNAVAILABLE, "the media store is unavailable"
        )
    return StreamingResponse(
        chunks.value, status_code=status, media_type=media.mime, headers=headers
    )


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

        media = await find_archived_media(container.session_factory, key, now=now)
        if media is None:
            raise _not_found()

        return await serve_archived_media(request, container, media, is_download=is_download)

    return router
