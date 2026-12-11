"""One structured log line per request — of the route **template**, never the raw path.

ADMIN_PANEL_PLAN §12.1 T6 is the whole design here. ``JsonFormatter`` escapes newlines because
it serialises one object per record, but that only protects the *shape* of a line; it does not
stop a URL from carrying data into it. A path carries order ids, Telegram user ids and query
strings, and the redaction layer matches on the **extra key**, not on URL substrings, so a
``?token=…`` in a logged path would sail straight through unmasked.

So the logged path is ``scope["route"].path`` — ``/api/auth/login``, ``/orders/{order_id}``
— which is a compile-time constant of this codebase, and an unmatched request is logged as a
single constant rather than as whatever was asked for. The status, the duration and the
correlation id are what make the line useful; the raw target is what makes it a liability.

Nothing here logs a body, a header or a cookie.

**The event name is a parameter** (WEB_AND_MINI_APP_BUILD_PLAN §4.6): the admin panel logs
``admin.request`` and the web API its own, so one log search never mixes the two processes.
The human-readable message is the event with its dots as spaces (``admin request``), and a
5xx is the same message with ``failed`` appended at ERROR.
"""

from __future__ import annotations

import logging
import time
from typing import Final

from starlette.routing import Route
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from bayram.logging import get_logger

__all__ = ["UNMATCHED_ROUTE", "RequestLogMiddleware"]

_DEFAULT_LOGGER: Final = get_logger(__name__)

#: What an unrouted request is logged as. A constant, so a 404 sweep cannot write the
#: attacker's chosen paths into the log for someone to read back later.
UNMATCHED_ROUTE: Final[str] = "<unmatched>"

_RESPONSE_START: Final[str] = "http.response.start"
_HTTP: Final[str] = "http"
_MS_PER_S: Final[int] = 1_000
_SERVER_ERROR: Final[int] = 500


class RequestLogMiddleware:
    """Log method, route template, status and duration once per request, under ``event``."""

    __slots__ = ("_app", "_event", "_failed_message", "_logger", "_message")

    def __init__(self, app: ASGIApp, *, event: str, logger: logging.Logger | None = None) -> None:
        if not event:
            raise ValueError("a request-log middleware needs a non-empty event name")
        self._app = app
        self._event = event
        self._message = event.replace(".", " ")
        self._failed_message = f"{self._message} failed"
        self._logger = logger if logger is not None else _DEFAULT_LOGGER

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != _HTTP:
            await self._app(scope, receive, send)
            return
        started = time.perf_counter()
        seen: list[int] = []

        async def send_watching_status(message: Message) -> None:
            if message["type"] == _RESPONSE_START:
                seen.append(int(message["status"]))
            await send(message)

        try:
            await self._app(scope, receive, send_watching_status)
        finally:
            # In a ``finally`` so a request that dies mid-stream is still accounted for; an
            # unfinished response is the one that most needs a line.
            self._log(scope, status=seen[0] if seen else None, started=started)

    def _log(self, scope: Scope, *, status: int | None, started: float) -> None:
        duration_ms = round((time.perf_counter() - started) * _MS_PER_S, 2)
        payload = {
            "event": self._event,
            "method": scope.get("method", ""),
            "route": _route_template(scope),
            "status": status,
            "duration_ms": duration_ms,
        }
        # A 500 reaches here only because ``UnhandledErrorMiddleware`` sits INSIDE this one;
        # Starlette's own ``ServerErrorMiddleware`` answers outside every ``add_middleware``
        # layer, so without it every real 500 would be logged by the INFO line below with
        # ``status: null``. Assert that with a route that raises, never with an app that sends.
        if status is not None and status >= _SERVER_ERROR:
            self._logger.error(self._failed_message, extra=payload)
            return
        self._logger.info(self._message, extra=payload)


def _route_template(scope: Scope) -> str:
    route = scope.get("route")
    return route.path if isinstance(route, Route) else UNMATCHED_ROUTE
