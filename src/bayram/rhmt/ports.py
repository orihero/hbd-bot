"""Constants, protocols and enums for the Rahmat (rhmt.uz / MultiCard) acquiring rail.

Rahmat is operated by AO "MULTICARD PAYMENT".
Endpoints:
  Production: https://mesh.multicard.uz
  Sandbox:    https://dev-mesh.multicard.uz
  Checkout:   https://app.rhmt.uz/{uuid}
"""

from __future__ import annotations

from enum import StrEnum
from typing import Final

__all__ = [
    "RHMT_PROVIDER_NAME",
    "RHMT_PROD_BASE_URL",
    "RHMT_SANDBOX_BASE_URL",
    "DEFAULT_RHMT_RETURN_URL",
    "DEFAULT_CALLBACK_SCHEME",
    "RHMT_POLL_GRACE_S",
    "RHMT_POLL_MIN_AGE_S",
    "RHMT_POLL_SETTLE_DELAY_S",
    "RhmtCallbackScheme",
    "RhmtInvoiceStatus",
]

#: The provider identifier stored on payment_intents, topup_purchases and receipts.
RHMT_PROVIDER_NAME: Final[str] = "rhmt"

#: Base URLs for Multicard / Rahmat API.
RHMT_PROD_BASE_URL: Final[str] = "https://mesh.multicard.uz"
RHMT_SANDBOX_BASE_URL: Final[str] = "https://dev-mesh.multicard.uz"

#: Default return URL after customer completes payment on Rahmat checkout.
#: Blank: the bot fills in ``https://t.me/<its own username>`` at boot, so a dev bot never sends
#: its testers to the production bot (``bayram.main.resolve_return_urls``).
DEFAULT_RHMT_RETURN_URL: Final[str] = ""

#: How old an INVOICE must be before the reconcile poll asks Rahmat about it (seconds). The
#: callback normally lands within seconds of a payment; the poll is the backstop for the one
#: that did not, and asking sooner would only race a customer still on the checkout page.
RHMT_POLL_MIN_AGE_S: Final[int] = 180

#: How long a payment must have been ``success`` before the poll settles it (seconds). Multicard
#: REVERSES a payment whose callback was answered with anything but 200 and FREEZES one whose
#: callback timed out or got a 500, then may resend it (docs.multicard.uz, "Callback (success)").
#: A lost callback is exactly such an answer, so a ``success`` read moments after the payment
#: may still be undone — and a ``revert`` callback for an intent the poll already settled
#: would take nothing back. The poll therefore settles only on ``success`` seen on two runs at
#: least this far apart AND, when Multicard states ``payment_time``, at least this long after
#: the payment. Multicard publishes no retry window; ten minutes is our assumption, chosen to
#: be several callback retries long while still crediting a customer whose callback was truly
#: lost within a quarter of an hour.
RHMT_POLL_SETTLE_DELAY_S: Final[int] = 600

#: How long past ``valid_until`` an invoice is still polled (seconds). Multicard's invoice lives
#: exactly as long as the intent, so a payment can complete at the last instant and its callback
#: be lost a moment later — and the Payme sweep may expire the intent before the poll gets to
#: it. The grace has to cover that payment's settle delay as well as a poll interval or two, so
#: it is three settle delays. Within it the poll still asks, and a paid answer for an intent
#: the sweep already expired is escalated as an ERROR for a manual refund or settlement rather
#: than missed; past it, every invoice gets one final pass and is closed (``bayram.rhmt.jobs``).
RHMT_POLL_GRACE_S: Final[int] = 1800

#: Default webhook signature verification scheme.
DEFAULT_CALLBACK_SCHEME: Final[str] = "webhooks"


class RhmtCallbackScheme(StrEnum):
    """The two signature schemes supported by Multicard/Rahmat:

    - WEBHOOKS (default): sha1(uuid + invoice_id + amount + secret)
    - SUCCESS (legacy):   md5(store_id + invoice_id + amount + secret)
    """

    WEBHOOKS = "webhooks"
    SUCCESS = "success"


class RhmtInvoiceStatus(StrEnum):
    """Rahmat transaction / invoice statuses."""

    DRAFT = "draft"
    PROGRESS = "progress"
    BILLING = "billing"
    HOLD = "hold"
    SUCCESS = "success"
    ERROR = "error"
    REVERT = "revert"
