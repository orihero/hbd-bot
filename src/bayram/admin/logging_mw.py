"""The admin panel's request log: :mod:`bayram.http.request_log` bound to ``admin.request``.

The middleware moved to :mod:`bayram.http.request_log` (WEB_AND_MINI_APP_BUILD_PLAN §4.6),
where the event name is a parameter. This module keeps the admin import path and binds the
admin event and this module's logger, so ``add_middleware(RequestLogMiddleware)`` and every
line it writes are unchanged.
"""

from __future__ import annotations

from typing import Final

from starlette.types import ASGIApp

from bayram.http.request_log import UNMATCHED_ROUTE
from bayram.http.request_log import RequestLogMiddleware as _SharedRequestLogMiddleware
from bayram.logging import get_logger

__all__ = ["REQUEST_EVENT", "UNMATCHED_ROUTE", "RequestLogMiddleware"]

_LOGGER: Final = get_logger(__name__)

#: The event every admin request line carries.
REQUEST_EVENT: Final[str] = "admin.request"


class RequestLogMiddleware(_SharedRequestLogMiddleware):
    """Log method, route template, status and duration once per admin request."""

    __slots__ = ()

    def __init__(self, app: ASGIApp) -> None:
        super().__init__(app, event=REQUEST_EVENT, logger=_LOGGER)
