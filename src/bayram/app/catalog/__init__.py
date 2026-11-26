"""What is sold, at what price, and which checkout face a balance earns.

WEB_AND_MINI_APP_BUILD_PLAN §4.1. Pure values and pure decisions; no I/O.
"""

from __future__ import annotations

from bayram.app.catalog.catalog import RENDER_COST, STUB_RAIL, build_offer, offered_rails
from bayram.app.catalog.pricing import (
    GROUPING_SPACE,
    CheckoutOffer,
    Pricing,
    effective_price,
    format_amount,
)

__all__ = [
    "GROUPING_SPACE",
    "RENDER_COST",
    "STUB_RAIL",
    "CheckoutOffer",
    "Pricing",
    "build_offer",
    "effective_price",
    "format_amount",
    "offered_rails",
]
