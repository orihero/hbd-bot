"""The admin panel's security policy, bound to the shared headers middleware.

The middleware moved to :mod:`bayram.http.security_headers` and became a factory taking a
policy (WEB_AND_MINI_APP_BUILD_PLAN §4.6), because the web API needs a different CSP. What
stays here is the admin's **policy** — ADMIN_PANEL_PLAN §12.1 T7's CSP, verbatim — and the
admin-bound :class:`SecurityHeadersMiddleware` that ``create_app`` mounts. The other names are
re-exported so this import path keeps working.

``X-Content-Type-Options: nosniff`` and ``Cache-Control: no-store`` go on every response
(§12.1 T7, T10), except the hashed SPA bundle under :data:`IMMUTABLE_PATH_PREFIX`;
``Referrer-Policy: no-referrer`` because a panel URL carries order and user ids in its path.
The style nonce is fresh per response and published under :data:`STYLE_NONCE_STATE_KEY` for
:func:`bayram.admin.shell.render_shell` alone.
"""

from __future__ import annotations

from typing import Final

from starlette.types import Scope

from bayram.http.security_headers import (
    IMMUTABLE_CACHE_CONTROL,
    IMMUTABLE_PATH_PREFIX,
    NO_STORE,
    NONCE_BYTES,
    STYLE_NONCE_STATE_KEY,
    SecurityPolicy,
    security_headers_middleware,
)
from bayram.http.security_headers import cache_control_for as _cache_control_for

__all__ = [
    "ADMIN_SECURITY_POLICY",
    "CSP_TEMPLATE",
    "NONCE_BYTES",
    "STYLE_NONCE_STATE_KEY",
    "SECURITY_HEADERS",
    "IMMUTABLE_PATH_PREFIX",
    "IMMUTABLE_CACHE_CONTROL",
    "NO_STORE",
    "SecurityHeadersMiddleware",
    "build_csp",
    "cache_control_for",
]

#: §12.1 T7, verbatim. ``object-src``, ``base-uri``, ``frame-ancestors``, ``form-action`` and
#: ``worker-src`` are all ``'none'`` rather than omitted: each defaults to something
#: permissive, and this panel needs none of them.
CSP_TEMPLATE: Final[str] = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'nonce-{nonce}'; "
    "img-src 'self' data:; "
    "media-src 'self'; "
    "connect-src 'self'; "
    "object-src 'none'; "
    "base-uri 'none'; "
    "frame-ancestors 'none'; "
    "form-action 'none'; "
    "worker-src 'none'"
)

#: The admin panel's whole policy.
ADMIN_SECURITY_POLICY: Final[SecurityPolicy] = SecurityPolicy(
    csp_template=CSP_TEMPLATE,
    referrer_policy="no-referrer",
    immutable_path_prefix=IMMUTABLE_PATH_PREFIX,
)

#: The three constants. The CSP is per-response and is added alongside them.
SECURITY_HEADERS: Final[tuple[tuple[bytes, bytes], ...]] = (
    *ADMIN_SECURITY_POLICY.constant_headers(),
    (b"cache-control", NO_STORE),
)

#: What ``create_app`` mounts: the shared middleware bound to :data:`ADMIN_SECURITY_POLICY`.
SecurityHeadersMiddleware = security_headers_middleware(ADMIN_SECURITY_POLICY)


def build_csp(nonce: str) -> str:
    """The admin policy for one response, carrying that response's style nonce."""
    return ADMIN_SECURITY_POLICY.build_csp(nonce)


def cache_control_for(scope: Scope) -> bytes:
    """``no-store``, unless this is the SPA bundle under :data:`IMMUTABLE_PATH_PREFIX`."""
    return _cache_control_for(scope, IMMUTABLE_PATH_PREFIX)
