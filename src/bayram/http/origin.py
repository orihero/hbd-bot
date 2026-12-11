"""The ``Origin`` check: exact match against the accepted origins, and absent is a refusal.

Shared by the admin panel and the web API (WEB_AND_MINI_APP_BUILD_PLAN §4.6); moved here from
``bayram.admin.csrf``, which keeps its CSRF token layer and maps this decision onto its own
:class:`~bayram.admin.csrf.CsrfDecision`. A pure function over primitives: the caller reads the
header and its settings, and decides what a refusal looks like.

Every browser that can reach either surface sends ``Origin`` on a non-GET request, so a
missing one on a state-changing request means "not a browser we recognise". This is the only
cross-site layer a request has before a session exists (a login, a Telegram-login exchange),
so it is exact-match: no prefix, suffix or subdomain matching.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Final

__all__ = ["ANY_ORIGIN", "OriginDecision", "verify_origin"]

#: Accept every ``Origin``, and accept a request that carries none. This turns the
#: pre-session cross-site check OFF, so each process must refuse it outside ``dev`` (admin:
#: ``AdminSettings.accepted_origins``). It exists so a developer running an SPA on whatever
#: port Vite picked today does not have to restart the API to change one string.
ANY_ORIGIN: Final[str] = "*"


class OriginDecision(StrEnum):
    """Why an ``Origin`` was accepted or refused. Values match ``CsrfDecision``'s spelling."""

    ALLOWED = "allowed"
    ORIGIN_MISSING = "origin_missing"
    ORIGIN_MISMATCH = "origin_mismatch"


def verify_origin(origin: str | None, *, accepted_origins: frozenset[str]) -> OriginDecision:
    """Exact string match against the accepted origins. Absent is a refusal.

    A set rather than one string only so that ``dev`` can accept ``localhost`` and
    ``127.0.0.1`` as the one machine they are. Membership is still exact, and outside ``dev``
    the set holds the configured public origin(s) only.

    :data:`ANY_ORIGIN` in the set is the one exception, and it is a hole rather than a wider
    match: it allows every origin AND the absent one, because a check that waves through
    anything a browser sends but still refuses a request that sends nothing would keep
    blocking the ``curl`` and the alternate dev port this setting is reached for.
    """
    if ANY_ORIGIN in accepted_origins:
        return OriginDecision.ALLOWED
    if not origin:
        return OriginDecision.ORIGIN_MISSING
    if origin not in accepted_origins:
        return OriginDecision.ORIGIN_MISMATCH
    return OriginDecision.ALLOWED
