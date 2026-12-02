"""The anonymous visitor cookie: ``<token>.<mac>``, and the digest ``web_drafts`` stores.

WEB_AND_MINI_APP_BUILD_PLAN §4.4. See :mod:`bayram.webapi.identity` for how the cookie is used.
A leaf: no container, no request — the container builds the signer, the routes use it.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from typing import Final

__all__ = ["VisitorSigner", "token_digest"]

_VISITOR_DOMAIN: Final[bytes] = b"bayram-webapi:visitor:"
_TOKEN_BYTES: Final[int] = 32
_MAX_COOKIE_CHARS: Final[int] = 200


def token_digest(token: str) -> str:
    """``sha256(token)`` in hex — what ``web_sessions`` and ``web_drafts`` store."""
    return hashlib.sha256(token.encode("ascii", "replace")).hexdigest()


class VisitorSigner:
    """Mints and checks the anonymous visitor cookie. The key is the session signing key."""

    __slots__ = ("_key",)

    def __init__(self, key: bytes) -> None:
        if len(key) < _TOKEN_BYTES:
            raise ValueError("the visitor cookie key must be at least 32 bytes")
        self._key = key

    def _mac(self, token: str) -> str:
        digest = hmac.new(self._key, _VISITOR_DOMAIN + token.encode(), hashlib.sha256).digest()
        return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()

    def mint(self) -> tuple[str, str]:
        """A fresh ``(cookie_value, visitor_key_sha256)``."""
        token = secrets.token_urlsafe(_TOKEN_BYTES)
        return f"{token}.{self._mac(token)}", token_digest(token)

    def verify(self, cookie_value: str | None) -> str | None:
        """The visitor key digest for a genuine cookie, ``None`` for anything else."""
        if not cookie_value or len(cookie_value) > _MAX_COOKIE_CHARS:
            return None
        token, separator, mac = cookie_value.partition(".")
        if not separator or not token or not mac.isascii():
            return None
        if not hmac.compare_digest(self._mac(token), mac):
            return None
        return token_digest(token)
