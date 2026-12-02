"""Re-export shim: the correlation middleware lives in :mod:`bayram.http.correlation`.

Moved by WEB_AND_MINI_APP_BUILD_PLAN §4.6 so the web API shares it. This import path is kept
because the admin application and its tests still read it.
"""

from __future__ import annotations

from bayram.http.correlation import (
    CORRELATION_HEADER,
    CORRELATION_PATTERN,
    CorrelationIdMiddleware,
    is_valid_correlation_id,
)

__all__ = [
    "CORRELATION_HEADER",
    "CORRELATION_PATTERN",
    "CorrelationIdMiddleware",
    "is_valid_correlation_id",
]
