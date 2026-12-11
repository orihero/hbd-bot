"""The response headers that make a stored free-text value un-executable in a browser.

A factory, not one middleware (WEB_AND_MINI_APP_BUILD_PLAN §4.6): the admin panel and the web
API stamp the same constant headers and the same per-response style nonce, but under
**different CSPs** — admin's ``frame-ancestors 'none'`` would blank the Mini App, which Telegram
Web and Desktop run inside an iframe. So the policy is data (:class:`SecurityPolicy`) and
:func:`security_headers_middleware` binds one to a middleware class each process mounts with a
plain ``add_middleware(cls)``.

What every policy gets, and why (ADMIN_PANEL_PLAN §12.1 T7, T10):

* ``X-Content-Type-Options: nosniff`` on **every** response. The bodies include
  customer-written free text served same-origin, and a body the browser is allowed to sniff as
  HTML runs at the origin under the viewer's session. ``script-src 'self'`` does not stop an
  inline event handler inside such a document, so the sniff is refused rather than survived.
* ``Cache-Control: no-store`` on every response except under the policy's
  ``immutable_path_prefix`` — the SPA bundle, whose filenames carry a content hash, so a
  year-long immutable cache can never serve a stale file — and the policy's exact
  ``cacheable_paths`` (the web API's ``/robots.txt``, ``/sitemap.xml``, ``/favicon.ico``…),
  which may be kept for an hour. Both carve-outs match the raw request path and nothing else:
  a handler cannot opt a data-bearing path in.
* ``Referrer-Policy`` (``no-referrer`` unless the policy says otherwise) because a URL carries
  order and user ids in its path.
* The policy's CSP, with a **fresh style nonce per response**, published on the request
  state under :data:`STYLE_NONCE_STATE_KEY` for exactly one consumer:
  :func:`bayram.http.shell.render_shell`.

Raw ASGI rather than ``BaseHTTPMiddleware``: the headers are applied to the
``http.response.start`` message, so a handler's body, a router 404 and a streamed range
response are all covered by the same code and no body is buffered.
"""

from __future__ import annotations

import secrets
from collections.abc import Callable
from dataclasses import dataclass
from typing import Final

from starlette.types import ASGIApp, Message, Receive, Scope, Send

__all__ = [
    "CACHEABLE_CACHE_CONTROL",
    "IMMUTABLE_CACHE_CONTROL",
    "IMMUTABLE_PATH_PREFIX",
    "NONCE_BYTES",
    "NONCE_PLACEHOLDER",
    "NO_STORE",
    "STYLE_NONCE_STATE_KEY",
    "SecurityHeadersMiddleware",
    "SecurityPolicy",
    "cache_control_for",
    "security_headers_middleware",
]

#: 128 bits of CSPRNG output, base64url-encoded. The spec asks for at least 128.
NONCE_BYTES: Final[int] = 16

#: Where the per-response nonce is published for a template to read.
STYLE_NONCE_STATE_KEY: Final[str] = "style_nonce"

#: The ``str.format`` field a policy's CSP template carries for the nonce.
NONCE_PLACEHOLDER: Final[str] = "{nonce}"

#: The SPA bundle's own prefix, and the only path under which a response may be cached.
#: Matched with a trailing slash so a future ``/assets-of-customers`` route cannot inherit
#: the exemption by sharing a prefix.
IMMUTABLE_PATH_PREFIX: Final[str] = "/assets/"

#: One year, immutable. Safe only because every filename under the prefix carries a content
#: hash: a changed file is a changed URL, so there is nothing for a cache to hold stale.
IMMUTABLE_CACHE_CONTROL: Final[bytes] = b"public, max-age=31536000, immutable"

#: A policy's exact ``cacheable_paths``: public, short, and revalidated by the hour — a file the
#: next release changes is stale for at most that long.
CACHEABLE_CACHE_CONTROL: Final[bytes] = b"public, max-age=3600"

#: What everything else gets, whatever produced it.
NO_STORE: Final[bytes] = b"no-store"

_RESPONSE_START: Final[str] = "http.response.start"
_HTTP: Final[str] = "http"
_CSP_HEADER: Final[bytes] = b"content-security-policy"
_CACHE_CONTROL_HEADER: Final[bytes] = b"cache-control"
_NOSNIFF_HEADER: Final[bytes] = b"x-content-type-options"
_REFERRER_HEADER: Final[bytes] = b"referrer-policy"


@dataclass(frozen=True, slots=True)
class SecurityPolicy:
    """What one process stamps on every response.

    ``csp_template`` must carry :data:`NONCE_PLACEHOLDER` exactly where the style nonce goes;
    a policy without it is refused at construction, because a nonce nobody can read is the
    silent failure :mod:`bayram.http.shell` exists to end. ``immutable_path_prefix`` set to
    ``None`` makes every response ``no-store``. ``cacheable_paths`` are exact paths (no
    prefixes) that get :data:`CACHEABLE_CACHE_CONTROL`.
    """

    csp_template: str
    referrer_policy: str = "no-referrer"
    immutable_path_prefix: str | None = IMMUTABLE_PATH_PREFIX
    cacheable_paths: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if NONCE_PLACEHOLDER not in self.csp_template:
            raise ValueError(f"a CSP template must carry the {NONCE_PLACEHOLDER} placeholder")
        # The substring check alone passes '{{nonce}}' (renders a literal) and templates with
        # other fields (KeyError per request, outside the error middleware). Render once here.
        probe = "probe0nonce"
        try:
            rendered = self.csp_template.format(nonce=probe)
        except (KeyError, IndexError, ValueError) as exc:
            raise ValueError(f"the CSP template cannot be rendered: {exc!r}") from exc
        if probe not in rendered:
            raise ValueError(f"the CSP template's {NONCE_PLACEHOLDER} slot is escaped, not a field")
        prefix = self.immutable_path_prefix
        if prefix is not None and not (prefix.startswith("/") and prefix.endswith("/")):
            raise ValueError("the immutable path prefix must start and end with '/'")
        if any(not path.startswith("/") or path.endswith("/") for path in self.cacheable_paths):
            raise ValueError("a cacheable path is one exact file path: '/name', not a folder")

    def build_csp(self, nonce: str) -> str:
        """The policy for one response, carrying that response's style nonce."""
        return self.csp_template.format(nonce=nonce)

    def constant_headers(self) -> tuple[tuple[bytes, bytes], ...]:
        """The headers that never vary per response (Cache-Control varies by path)."""
        return (
            (_NOSNIFF_HEADER, b"nosniff"),
            (_REFERRER_HEADER, self.referrer_policy.encode("latin-1")),
        )


def cache_control_for(
    scope: Scope,
    immutable_prefix: str | None = IMMUTABLE_PATH_PREFIX,
    cacheable_paths: tuple[str, ...] = (),
) -> bytes:
    """``no-store``, unless this is the SPA bundle or one of the policy's public files.

    Read off the raw request path rather than off a matched route, because the decision must
    not depend on which handler answered — a 404 for a missing chunk under the prefix is as
    cacheable as the chunk would have been, and a handler cannot opt a data-bearing path in.
    """
    path = scope.get("path", "")
    if not isinstance(path, str):
        return NO_STORE
    if immutable_prefix is not None and path.startswith(immutable_prefix):
        return IMMUTABLE_CACHE_CONTROL
    if path in cacheable_paths:
        return CACHEABLE_CACHE_CONTROL
    return NO_STORE


#: The header names this middleware owns outright. Anything already carrying one of these is
#: replaced, never duplicated.
_MANAGED_HEADERS: Final[frozenset[bytes]] = frozenset(
    {_NOSNIFF_HEADER, _REFERRER_HEADER, _CACHE_CONTROL_HEADER, _CSP_HEADER}
)


class SecurityHeadersMiddleware:
    """Stamp a :class:`SecurityPolicy`'s headers onto every response the application produces.

    Mount it through :func:`security_headers_middleware` (``add_middleware(cls)``) or directly
    with ``add_middleware(SecurityHeadersMiddleware, policy=...)``.
    """

    __slots__ = ("_app", "_constant", "_policy")

    def __init__(self, app: ASGIApp, *, policy: SecurityPolicy) -> None:
        self._app = app
        self._policy = policy
        self._constant = policy.constant_headers()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != _HTTP:
            await self._app(scope, receive, send)
            return
        nonce = secrets.token_urlsafe(NONCE_BYTES)
        scope.setdefault("state", {})[STYLE_NONCE_STATE_KEY] = nonce
        cache_control = cache_control_for(
            scope, self._policy.immutable_path_prefix, self._policy.cacheable_paths
        )
        csp = self._policy.build_csp(nonce).encode("latin-1")
        await self._app(scope, receive, _hardening(send, self._constant, csp, cache_control))


def security_headers_middleware(
    policy: SecurityPolicy,
) -> Callable[[ASGIApp], SecurityHeadersMiddleware]:
    """A middleware class bound to ``policy``, mountable as ``add_middleware(cls)``.

    Typed as a one-argument constructor (which is what Starlette's ``add_middleware`` checks);
    at runtime it is a real subclass of :class:`SecurityHeadersMiddleware`.
    """

    class BoundSecurityHeadersMiddleware(SecurityHeadersMiddleware):
        __slots__ = ()

        def __init__(self, app: ASGIApp) -> None:
            super().__init__(app, policy=policy)

    return BoundSecurityHeadersMiddleware


def _hardening(
    send: Send,
    constant: tuple[tuple[bytes, bytes], ...],
    csp: bytes,
    cache_control: bytes,
) -> Send:
    """Wrap ``send`` so the response start carries the headers, whatever produced it."""

    async def send_hardened(message: Message) -> None:
        if message["type"] == _RESPONSE_START:
            # Replace rather than append: two Cache-Control headers is one header a proxy
            # may resolve either way, and the way that loses is the one that caches.
            kept = [
                (name, value)
                for name, value in message.get("headers", [])
                if name.lower() not in _MANAGED_HEADERS
            ]
            kept.extend(constant)
            kept.append((_CACHE_CONTROL_HEADER, cache_control))
            kept.append((_CSP_HEADER, csp))
            message = {**message, "headers": kept}
        await send(message)

    return send_hardened
