"""Re-export shim: client-IP resolution lives in :mod:`bayram.http.clientip`.

Moved by WEB_AND_MINI_APP_BUILD_PLAN §4.6 so every HTTP process shares one implementation.
This path is kept for the admin settings, dependencies and tests; the one admin-specific
binding is the setting name a malformed CIDR is reported under.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Final

from bayram.http import clientip as _shared
from bayram.http.clientip import (
    MAX_FORWARDED_ENTRIES,
    IpNetwork,
    is_trusted_peer,
    resolve_client_ip,
)

__all__ = [
    "IpNetwork",
    "MAX_FORWARDED_ENTRIES",
    "TRUSTED_PROXY_SETTING",
    "parse_trusted_proxies",
    "is_trusted_peer",
    "resolve_client_ip",
]

#: The variable a malformed entry is reported against.
TRUSTED_PROXY_SETTING: Final[str] = "BAYRAM_ADMIN_TRUSTED_PROXY_CIDRS"


def parse_trusted_proxies(cidrs: Sequence[str]) -> tuple[IpNetwork, ...]:
    """Parse the admin's configured CIDRs. Raises ``ConfigError`` naming the variable."""
    return _shared.parse_trusted_proxies(cidrs, setting=TRUSTED_PROXY_SETTING)
