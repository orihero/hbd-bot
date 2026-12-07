"""Cloudflare Turnstile: the bot check on an anonymous lyric write. Unreachable means REFUSED.

WEB_AND_MINI_APP_BUILD_PLAN §2 and WEB_AND_MINI_APP_PLAN §5 M0 item 6. The free lyric write is
the one vendor spend a stranger can reach without paying, so an anonymous caller proves a human
is at the keyboard first. The token the widget minted is checked server-side against
``siteverify`` with ``BAYRAM_WEBAPI_TURNSTILE_SECRET``.

Three outcomes, kept apart because the page answers them differently:

* ``PASSED`` — Cloudflare said ``success: true``;
* ``FAILED`` — a missing, oversized, spent or forged token: ask the widget for a new one;
* ``UNAVAILABLE`` — Cloudflare could not be asked, answered with an error of its own, or
  refused our secret (``invalid-input-secret`` / ``missing-input-secret``). The
  write is **refused** (closed), never waved through: an outage must not turn the lyric writer
  into an unmetered endpoint.

Verification is free (it is not a paid vendor call). Tests inject a fake verifier.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Final, Protocol

import httpx

from bayram.logging import get_logger

__all__ = [
    "SITEVERIFY_URL",
    "HttpTurnstileVerifier",
    "TurnstileOutcome",
    "TurnstileVerifier",
]

_LOGGER: Final = get_logger(__name__)

SITEVERIFY_URL: Final[str] = "https://challenges.cloudflare.com/turnstile/v0/siteverify"
#: Cloudflare documents a token as at most 2048 characters.
MAX_TOKEN_CHARS: Final[int] = 2048
#: ``error-codes`` that mean Cloudflare's side failed, not the token.
_CLOUDFLARE_FAULTS: Final[frozenset[str]] = frozenset({"internal-error"})
#: ``error-codes`` that mean OUR secret is wrong. Not the visitor's fault either: reporting them
#: as a failed bot check would have the page ask every guest to solve the widget again, forever.
#: They are an outage (503 ``turnstile_unavailable``) and are logged at ERROR for the operator.
_SECRET_FAULTS: Final[frozenset[str]] = frozenset({"invalid-input-secret", "missing-input-secret"})


class TurnstileOutcome(StrEnum):
    PASSED = "passed"
    FAILED = "failed"
    UNAVAILABLE = "unavailable"


class TurnstileVerifier(Protocol):
    """Check one widget token. Never raises."""

    async def verify(self, token: str | None, *, remote_ip: str | None) -> TurnstileOutcome: ...


class HttpTurnstileVerifier:
    """:class:`TurnstileVerifier` over ``siteverify``, on a client the container owns."""

    __slots__ = ("_client", "_secret", "_url")

    def __init__(
        self, client: httpx.AsyncClient, *, secret: str, url: str = SITEVERIFY_URL
    ) -> None:
        if not secret:
            raise ValueError("a Turnstile verifier needs the widget's secret")
        self._client = client
        self._secret = secret
        self._url = url

    async def verify(self, token: str | None, *, remote_ip: str | None) -> TurnstileOutcome:
        if not token or len(token) > MAX_TOKEN_CHARS:
            return TurnstileOutcome.FAILED
        form = {"secret": self._secret, "response": token}
        if remote_ip:
            form["remoteip"] = remote_ip
        try:
            response = await self._client.post(self._url, data=form)
            response.raise_for_status()
            body = response.json()
        except Exception as exc:
            _LOGGER.warning(
                "Turnstile could not be asked; the anonymous write is refused",
                extra={"event": "webapi.turnstile.unavailable", "detail": type(exc).__name__},
            )
            return TurnstileOutcome.UNAVAILABLE
        if not isinstance(body, dict):
            return TurnstileOutcome.UNAVAILABLE
        if body.get("success") is True:
            return TurnstileOutcome.PASSED
        codes = body.get("error-codes")
        codes = [str(code) for code in codes] if isinstance(codes, list) else []
        if any(code in _SECRET_FAULTS for code in codes):
            _LOGGER.error(
                "Turnstile refused our secret; every anonymous write is refused until "
                "BAYRAM_WEBAPI_TURNSTILE_SECRET is fixed",
                extra={"event": "webapi.turnstile.bad_secret", "error_codes": codes[:5]},
            )
            return TurnstileOutcome.UNAVAILABLE
        if any(code in _CLOUDFLARE_FAULTS for code in codes):
            return TurnstileOutcome.UNAVAILABLE
        _LOGGER.info(
            "Turnstile rejected a token",
            extra={"event": "webapi.turnstile.failed", "error_codes": codes[:5]},
        )
        return TurnstileOutcome.FAILED
