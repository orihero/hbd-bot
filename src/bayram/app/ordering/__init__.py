"""Ordering: the order id, the submit gates, and ``OrderingService.confirm``.

WEB_AND_MINI_APP_BUILD_PLAN §4.1, R1 item 2. Channel-neutral: no aiogram, nothing under
``bayram.bot``. The bot's Confirm handler calls :class:`OrderingService` and passes a Telegram
:class:`ProgressTarget`; the web/Mini App API will pass its own.
"""

from __future__ import annotations

from bayram.app.ordering.gates import (
    DraftIncomplete,
    DraftNeedsLyric,
    DraftReady,
    SecondLine,
    check_draft,
    deployment_sells,
    refusal_for,
)
from bayram.app.ordering.ids import (
    ORDER_NAMESPACE,
    order_fingerprint,
    order_id_for,
    resumable_order_id,
)
from bayram.app.ordering.service import (
    ConfirmOutcome,
    MeterUnreadable,
    NoProgressTarget,
    OrderingService,
    OrderQueue,
    PaymentDeclined,
    PaymentFailed,
    Paywalled,
    ProgressAddress,
    ProgressTarget,
    Queued,
    QueueFailed,
    Refused,
)

__all__ = [
    "ORDER_NAMESPACE",
    "ConfirmOutcome",
    "DraftIncomplete",
    "DraftNeedsLyric",
    "DraftReady",
    "MeterUnreadable",
    "NoProgressTarget",
    "OrderQueue",
    "OrderingService",
    "Paywalled",
    "PaymentDeclined",
    "PaymentFailed",
    "ProgressAddress",
    "ProgressTarget",
    "QueueFailed",
    "Queued",
    "Refused",
    "SecondLine",
    "check_draft",
    "deployment_sells",
    "order_fingerprint",
    "order_id_for",
    "refusal_for",
    "resumable_order_id",
]
