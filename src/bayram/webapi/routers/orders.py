"""``GET /api/orders``, ``GET /api/orders/{id}`` and ``GET /api/orders/{id}/events`` (SSE).

WEB_AND_MINI_APP_BUILD_PLAN §2 and §4.3 items 2 and 4.

**The library** is the signed-in account's paid-for orders, newest first
(:mod:`bayram.db.web_library` — ownership in the SQL, servable media only). Each servable asset
comes with two links into ``/m/`` minted by :class:`bayram.media_urls.HmacMediaSigner`: one to
play (``play``) and one to save (``download``, ``?dl=1``), each living
:data:`MEDIA_LINK_TTL_S`. A link is only as good as its expiry; the page re-reads the library
for fresh ones. Anonymous callers are 401; another account's order is a 404.

**Progress** is the worker's Redis stream ``bayram:progress:{order_id}``
(:mod:`bayram.progress_stream`), replayed as server-sent events:

* ``id:`` is the stream entry id, so a browser that reconnects sends ``Last-Event-ID`` and is
  replayed exactly what it missed (``XREAD`` from that id). No header — or a malformed one —
  replays the whole stream from its start;
* ``event: progress`` carries a projection of the pipeline's event (stage, status, step
  index and count, the locale ``detailKey`` and ``errorCode``) — never its free ``context``;
* ``event: end`` carries ``{reason, final, messageKey}``. A ``final`` end closes the response;
  a non-final one (``timed_out``: arq re-runs the job) keeps it open for the replay's events;
* a ``: ping`` comment every :attr:`SseTiming.heartbeat_s` of silence keeps proxies from
  closing an idle response, and the order's own state is re-read then: a stream that has
  already expired (an hour after its last write) for an order that is delivered or failed is
  answered with one synthesised ``end`` (``source: "order"``), so a late page still stops;
* a response lives at most :attr:`SseTiming.max_duration_s`; the browser's ``EventSource``
  reconnects with ``Last-Event-ID`` and loses nothing.
"""

from __future__ import annotations

import asyncio
import json
import re
import time
from collections.abc import AsyncIterator, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Final, Protocol
from uuid import UUID

from fastapi import APIRouter, Request
from starlette.responses import StreamingResponse

from bayram.contracts import AssetKind, OrderState
from bayram.db.web_library import LibraryMedia, LibraryOrder, get_owned_order, list_library
from bayram.logging import get_logger
from bayram.media_urls import HmacMediaSigner, MediaPurpose
from bayram.progress_stream import (
    ProgressEnd,
    RawProgressEvent,
    progress_stream_key,
    read_raw_entry,
)
from bayram.webapi.container import WebApiContainer
from bayram.webapi.errors import WebApiErrorCode, WebApiProblemError
from bayram.webapi.identity import resolve_caller

__all__ = [
    "EVENTS_ROUTE",
    "MEDIA_LINK_TTL_S",
    "ORDERS_ROUTE",
    "ORDER_ROUTE",
    "SSE_TIMING_STATE",
    "SseTiming",
    "build_orders_router",
    "order_view",
]

_LOGGER: Final = get_logger(__name__)

ORDERS_ROUTE: Final[str] = "/api/orders"
ORDER_ROUTE: Final[str] = "/api/orders/{order_id}"
EVENTS_ROUTE: Final[str] = "/api/orders/{order_id}/events"

#: How long a library media link lives. Long enough to listen to a song more than once; short
#: enough that a copied link is not a permanent public file (``media_urls.MAX_TTL_S`` caps it).
MEDIA_LINK_TTL_S: Final[int] = 3_600

#: ``app.state`` attribute a test may set to shorten the SSE clocks.
SSE_TIMING_STATE: Final[str] = "sse_timing"

#: A Redis stream entry id. Anything else in ``Last-Event-ID`` is ignored (replay from start).
_ENTRY_ID: Final[re.Pattern[str]] = re.compile(r"[0-9]{1,20}-[0-9]{1,20}")
_STREAM_START: Final[str] = "0-0"
#: Entries read per ``XREAD``. A whole run is about fifty (``STREAM_MAXLEN``).
_READ_COUNT: Final[int] = 50
#: Orders whose run is over: a page that finds no stream for one is told so and released.
#: Only states the library can read back (``LIBRARY_STATES``): a cancelled order is not in the
#: library, so ``get_owned_order`` answers ``None`` for it and listing it here would be dead.
_TERMINAL_STATES: Final[frozenset[OrderState]] = frozenset(
    {OrderState.DELIVERED, OrderState.FAILED}
)
_MEDIA_NAMES: Final[dict[AssetKind, str]] = {
    AssetKind.SONG: "song",
    AssetKind.LYRIC_CARD: "lyricCard",
}
#: The pipeline-event fields the browser may see. ``context`` is free-form and stays server-side.
_EVENT_FIELDS: Final[tuple[tuple[str, str], ...]] = (
    ("stage", "stage"),
    ("status", "status"),
    ("at", "at"),
    ("attempt", "attempt"),
    ("detail_key", "detailKey"),
    ("error_code", "errorCode"),
)


@dataclass(frozen=True, slots=True)
class SseTiming:
    """The SSE clocks, in seconds. Production uses :data:`_DEFAULT_TIMING`."""

    #: How long one ``XREAD`` blocks waiting for a new entry.
    block_s: float = 5.0
    #: Silence after which a ``: ping`` comment is sent and the order's state re-read.
    heartbeat_s: float = 15.0
    #: The longest one response lives before the browser is left to reconnect.
    max_duration_s: float = 600.0
    #: The ``retry:`` the browser is told to wait before reconnecting, in milliseconds.
    retry_ms: int = 3_000


_DEFAULT_TIMING: Final[SseTiming] = SseTiming()


class _StreamReader(Protocol):
    """The one Redis command the reader uses. ``redis.asyncio.Redis`` fits."""

    async def xread(
        self,
        streams: Mapping[str, str],
        count: int | None = ...,
        block: int | None = ...,
    ) -> Any: ...


def _signed_in(telegram_user_id: int | None) -> int:
    if telegram_user_id is None:
        raise WebApiProblemError(WebApiErrorCode.AUTH_REQUIRED, "sign in to see your songs")
    return telegram_user_id


def _unavailable() -> WebApiProblemError:
    return WebApiProblemError(
        WebApiErrorCode.SERVICE_UNAVAILABLE,
        "the library is unavailable right now",
        details={"reason": "library_unavailable"},
    )


def _media_view(media: LibraryMedia, signer: HmacMediaSigner, *, now: datetime) -> dict[str, Any]:
    play = signer.url_for(media.key, purpose=MediaPurpose.PLAY, ttl_s=MEDIA_LINK_TTL_S, now=now)
    download = signer.url_for(
        media.key, purpose=MediaPurpose.DOWNLOAD, ttl_s=MEDIA_LINK_TTL_S, now=now
    )
    view: dict[str, Any] = {
        "url": play,
        "downloadUrl": f"{download}?dl=1",
        "mime": media.mime,
        "expiresInS": MEDIA_LINK_TTL_S,
    }
    if media.kind is AssetKind.SONG:
        view["durationS"] = media.duration_s
    return view


def order_view(order: LibraryOrder, signer: HmacMediaSigner, *, now: datetime) -> dict[str, Any]:
    """One library entry as its owner's browser sees it."""
    media: dict[str, Any] = {}
    for item in order.media:
        name = _MEDIA_NAMES.get(item.kind)
        if name is not None and name not in media:
            media[name] = _media_view(item, signer, now=now)
    return {
        "id": str(order.order_id),
        "state": order.state.value,
        "channel": order.channel.value,
        "createdAt": order.created_at.isoformat(),
        "deliveredAt": None if order.delivered_at is None else order.delivered_at.isoformat(),
        "occasion": order.occasion.value,
        "genre": order.genre.value,
        "recipientName": order.recipient_display,
        "media": media,
        "eventsPath": EVENTS_ROUTE.format(order_id=order.order_id),
    }


async def _owned(container: WebApiContainer, order_id: UUID, tg: int) -> LibraryOrder:
    try:
        found = await get_owned_order(
            container.session_factory, order_id=order_id, telegram_user_id=tg, now=container.clock()
        )
    except Exception as exc:
        _LOGGER.warning(
            "an order could not be read",
            extra={"event": "webapi.orders.unreadable", "detail": repr(exc)},
        )
        raise _unavailable() from exc
    if found is None:
        raise WebApiProblemError(WebApiErrorCode.NOT_FOUND, "not found")
    return found


# ---------------------------------------------------------------------------
# SSE
# ---------------------------------------------------------------------------
def _frame(*, event: str, data: Mapping[str, Any], entry_id: str | None = None) -> str:
    lines = [] if entry_id is None else [f"id: {entry_id}"]
    lines.append(f"event: {event}")
    lines.append(f"data: {json.dumps(data, separators=(',', ':'), ensure_ascii=False)}")
    return "\n".join(lines) + "\n\n"


def _progress_data(body: Mapping[str, Any]) -> dict[str, Any]:
    data: dict[str, Any] = {out: body.get(src) for src, out in _EVENT_FIELDS}
    plan = body.get("stage_plan")
    stage = body.get("stage")
    if isinstance(plan, list) and plan and stage in plan:
        index = plan.index(stage)
        done = index + (1 if body.get("status") == "succeeded" else 0)
        data["stepIndex"] = index
        data["stepCount"] = len(plan)
        data["progress"] = round(min(1.0, done / len(plan)), 4)
    return data


def _end_data(end: ProgressEnd) -> dict[str, Any]:
    return {"reason": end.reason, "final": end.final, "messageKey": end.user_message_key}


def _entries(reply: Any) -> list[tuple[str, Mapping[str, str]]]:
    """``XREAD``'s reply for one stream as ``[(entry_id, fields)]``; ``[]`` for a timeout."""
    if not reply:
        return []
    found: list[tuple[str, Mapping[str, str]]] = []
    for _stream, entries in reply:
        for entry_id, fields in entries:
            found.append(
                (entry_id.decode() if isinstance(entry_id, bytes) else str(entry_id), fields)
            )
    return found


async def _terminal_state(container: WebApiContainer, order_id: UUID, tg: int) -> OrderState | None:
    """The order's state when its run is over, else ``None``. A read fault is ``None``."""
    try:
        order = await get_owned_order(
            container.session_factory, order_id=order_id, telegram_user_id=tg, now=container.clock()
        )
    except Exception:
        return None
    if order is None or order.state not in _TERMINAL_STATES:
        return None
    return order.state


async def _events(
    request: Request,
    container: WebApiContainer,
    *,
    order_id: UUID,
    telegram_user_id: int,
    last_event_id: str,
    timing: SseTiming,
) -> AsyncIterator[str]:
    redis: _StreamReader = container.redis
    key = progress_stream_key(order_id)
    cursor = last_event_id
    started = time.monotonic()
    last_sent = started
    last_check: float | None = None
    yield f"retry: {timing.retry_ms}\n\n"
    while time.monotonic() - started < timing.max_duration_s:
        if await request.is_disconnected():
            return
        try:
            reply = await redis.xread(
                {key: cursor}, count=_READ_COUNT, block=max(1, int(timing.block_s * 1000))
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            _LOGGER.warning(
                "the progress stream could not be read",
                extra={"event": "webapi.orders.stream_unreadable", "detail": repr(exc)},
            )
            yield ": unavailable\n\n"
            return
        entries = _entries(reply)
        for entry_id, fields in entries:
            cursor = entry_id
            decoded = read_raw_entry(fields)
            if isinstance(decoded, RawProgressEvent):
                yield _frame(event="progress", data=_progress_data(decoded.body), entry_id=entry_id)
            elif isinstance(decoded, ProgressEnd):
                yield _frame(event="end", data=_end_data(decoded), entry_id=entry_id)
                if decoded.final:
                    return
            last_sent = time.monotonic()
        if entries:
            continue
        # Nothing new. An order whose run is over will write nothing more: its end entry, if
        # the stream still held one past the cursor, would have been read just now. So a
        # finished order with nothing to read is told so — once on the first idle read, then
        # at most once per heartbeat — which also releases a page whose stream has expired.
        now = time.monotonic()
        if last_check is None or now - last_check >= timing.heartbeat_s:
            last_check = now
            state = await _terminal_state(container, order_id, telegram_user_id)
            if state is not None:
                yield _frame(
                    event="end",
                    data={
                        "reason": state.value,
                        "final": True,
                        "messageKey": None,
                        "source": "order",
                    },
                )
                return
        if now - last_sent >= timing.heartbeat_s:
            yield ": ping\n\n"
            last_sent = now


def build_orders_router() -> APIRouter:
    router = APIRouter(tags=["orders"])

    @router.get(ORDERS_ROUTE)
    async def list_orders(request: Request, before: datetime | None = None) -> dict[str, Any]:
        container: WebApiContainer = request.app.state.container
        caller = await resolve_caller(request, container)
        tg = _signed_in(caller.telegram_user_id)
        now = container.clock()
        try:
            orders = await list_library(
                container.session_factory, telegram_user_id=tg, now=now, before=before
            )
        except Exception as exc:
            _LOGGER.warning(
                "the library could not be read",
                extra={"event": "webapi.orders.unreadable", "detail": repr(exc)},
            )
            raise _unavailable() from exc
        items = [order_view(order, container.media_signer, now=now) for order in orders]
        return {
            "orders": items,
            "next": orders[-1].created_at.isoformat() if orders else None,
        }

    @router.get(ORDER_ROUTE)
    async def get_order(request: Request, order_id: UUID) -> dict[str, Any]:
        container: WebApiContainer = request.app.state.container
        caller = await resolve_caller(request, container)
        tg = _signed_in(caller.telegram_user_id)
        order = await _owned(container, order_id, tg)
        return order_view(order, container.media_signer, now=container.clock())

    @router.get(EVENTS_ROUTE)
    async def order_events(request: Request, order_id: UUID) -> StreamingResponse:
        container: WebApiContainer = request.app.state.container
        caller = await resolve_caller(request, container)
        tg = _signed_in(caller.telegram_user_id)
        await _owned(container, order_id, tg)
        presented = request.headers.get("last-event-id", "").strip()
        last_event_id = presented if _ENTRY_ID.fullmatch(presented) else _STREAM_START
        timing = getattr(request.app.state, SSE_TIMING_STATE, None)
        if not isinstance(timing, SseTiming):
            timing = _DEFAULT_TIMING
        return StreamingResponse(
            _events(
                request,
                container,
                order_id=order_id,
                telegram_user_id=tg,
                last_event_id=last_event_id,
                timing=timing,
            ),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
        )

    return router
