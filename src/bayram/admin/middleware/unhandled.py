"""Re-export shim: the in-stack catch-all lives in :mod:`bayram.http.unhandled`.

Moved by WEB_AND_MINI_APP_BUILD_PLAN §4.6 so the web API shares it. This import path is kept
because the admin application and its tests still read it. The admin renderer is
:func:`bayram.admin.errors.handle_unexpected`, injected by ``create_app``.
"""

from __future__ import annotations

from bayram.http.unhandled import (
    CORRELATION_STATE_KEY,
    ErrorRenderer,
    UnhandledErrorMiddleware,
)

__all__ = ["CORRELATION_STATE_KEY", "ErrorRenderer", "UnhandledErrorMiddleware"]
