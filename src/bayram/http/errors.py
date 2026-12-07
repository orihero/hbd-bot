"""The JSON error envelope every HTTP process answers a failure in.

One body shape, ``{"error": {"code", "message", "correlationId", "details"?}}``
(ADMIN_PANEL_PLAN §6.2), shared by the admin panel and the web API
(WEB_AND_MINI_APP_BUILD_PLAN §4.6). The **taxonomy** is not shared: each process keeps its own
closed set of codes and its own code→status table (``bayram.admin.errors.AdminErrorCode`` for
the panel), and hands this module a code string that is already decided. That split is what
keeps an operator-only concept out of the customer-facing API and vice versa.

What this module guarantees for every process:

* the message is passed through ``bayram.logging.redact`` and then capped at
  :data:`MAX_MESSAGE_CHARS` — in that order, because a truncated secret is still a secret
  prefix — so a message built by interpolating a submitted value cannot become a body of its
  own;
* ``details`` are redacted too;
* ``correlationId`` is read from the context variable the correlation middleware bound, so
  the id in the body, in the response header and in the log line are the same string without
  any route passing it around;
* a body-validation failure is summarised to the field **locations** only
  (:func:`validation_fields`): pydantic's messages are built from the submitted document, and
  echoing an attacker-chosen value back is the reflection the redaction exists to prevent.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Final

from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from bayram.logging import current_correlation_id, redact

__all__ = [
    "MAX_MESSAGE_CHARS",
    "clean_message",
    "error_envelope",
    "validation_fields",
]

#: Long enough for a real explanation, short enough that a message built by interpolating a
#: submitted value cannot become a body of its own.
MAX_MESSAGE_CHARS: Final[int] = 300


def clean_message(message: str) -> str:
    """Redact, then cap. In that order — a truncated secret is still a secret prefix."""
    redacted = redact(message)
    text = redacted if isinstance(redacted, str) else str(redacted)
    if len(text) <= MAX_MESSAGE_CHARS:
        return text
    return text[:MAX_MESSAGE_CHARS]


def error_envelope(
    *,
    code: str,
    message: str,
    status: int,
    details: Mapping[str, Any] | None = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    """The one body shape every failure comes back as.

    ``code`` must already be a member of the caller's closed taxonomy, as a string. ``headers``
    is for what the failure itself needs to carry (``Retry-After`` on a 429); the security
    headers are the middleware's job.
    """
    body: dict[str, Any] = {
        "code": code,
        "message": clean_message(message),
        "correlationId": current_correlation_id(),
    }
    if details:
        body["details"] = redact(dict(details))
    return JSONResponse(
        status_code=status, content={"error": body}, headers=dict(headers) if headers else None
    )


def validation_fields(exc: Exception) -> list[str]:
    """The dotted locations of a request-validation failure, and nothing it carried."""
    if not isinstance(exc, RequestValidationError):
        return []
    return [".".join(str(part) for part in issue["loc"]) for issue in exc.errors()]
