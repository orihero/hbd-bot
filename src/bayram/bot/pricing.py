"""Re-export shim. The catalogue and its formatting moved to ``bayram.app.catalog.pricing``.

WEB_AND_MINI_APP_BUILD_PLAN §4.1: prices are channel-neutral, so they live in the application
layer where the web checkout can quote them. This module keeps the old import path working;
new code imports from ``bayram.app.catalog``.
"""

from __future__ import annotations

from bayram.app.catalog.pricing import (
    GROUPING_SPACE,
    CheckoutOffer,
    Pricing,
    effective_price,
    format_amount,
)

__all__ = [
    "GROUPING_SPACE",
    "format_amount",
    "Pricing",
    "CheckoutOffer",
    "effective_price",
]
