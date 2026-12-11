"""The admin SPA shell: :func:`bayram.http.shell.render_shell` with the admin log event.

The nonce injection moved to :mod:`bayram.http.shell` (WEB_AND_MINI_APP_BUILD_PLAN §4.6) so the
web API serves its shell the same way. This module keeps the admin import path, re-exports the
placeholder constants, and binds the admin's own warning event and rebuild hint — a stale
admin bundle still logs ``admin.spa.nonce_placeholder_missing`` and says ``make ui-build``.
See :mod:`bayram.http.shell` for why the nonce reaches the bundle through a meta element.
"""

from __future__ import annotations

from typing import Final

from bayram.http import shell as _shared
from bayram.http.shell import CSP_NONCE_META_NAME, CSP_NONCE_PLACEHOLDER
from bayram.logging import get_logger

__all__ = [
    "CSP_NONCE_META_NAME",
    "CSP_NONCE_PLACEHOLDER",
    "MISSING_PLACEHOLDER_EVENT",
    "render_shell",
]

#: Logged when the served admin shell carries no placeholder.
MISSING_PLACEHOLDER_EVENT: Final[str] = "admin.spa.nonce_placeholder_missing"

_REBUILD_HINT: Final[str] = "Rebuild with `make ui-build`."

#: Kept on this module's own name so the warning's ``logger`` field is unchanged by the move.
_LOGGER: Final = get_logger(__name__)


def render_shell(html: str, nonce: str) -> str:
    """Return the admin shell with this response's style nonce in place of the placeholder."""
    return _shared.render_shell(
        html,
        nonce,
        missing_event=MISSING_PLACEHOLDER_EVENT,
        rebuild_hint=_REBUILD_HINT,
        logger=_LOGGER,
    )
