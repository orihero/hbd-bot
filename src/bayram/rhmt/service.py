"""The inbound webhook handler and settlement service for Rahmat (rhmt.uz).

Processes callbacks sent by Rahmat:
  - Verifies HMAC / hash signature
  - Idempotently handles duplicate webhooks
  - Atomically claims the PaymentIntent, writes the receipt, and grants entitlement
  - Enqueues Telegram notification and render-resume background jobs

The settlement itself is :func:`settle_rhmt_payment`, shared with the worker's reconcile poll
(:mod:`bayram.rhmt.jobs`, ``WEB_AND_MINI_APP_BUILD_PLAN §4.0 F5``): a callback that never
arrived is recovered by the poll through this same path, so the two can only claim an intent
once between them.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Final

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bayram.checkout import Product, Purchase
from bayram.db.credit_sql import rowcount_of
from bayram.db.enums import PaymentIntentState
from bayram.db.fulfilment import write_plan_sale, write_single_sale
from bayram.db.models.payment_intent import PaymentIntentRow
from bayram.db.payme_sql import intent_by_ref
from bayram.logging import get_logger
from bayram.rhmt.ports import (
    DEFAULT_CALLBACK_SCHEME,
    RHMT_PROVIDER_NAME,
    RhmtCallbackScheme,
    RhmtInvoiceStatus,
)
from bayram.rhmt.verify import rhmt_store_matches, verify_rhmt_webhook

#: Shown to the payer by Multicard on the failed-payment receipt. Uzbek and Russian, because
#: the intent's language is not threaded this far and these are the two the bot sells in most.
_NOT_PAYABLE_MESSAGE = (
    "Toʻlov havolasining muddati tugagan, pul kartangizga qaytariladi. / "
    "Срок ссылки на оплату истёк, деньги вернутся на карту."
)


def utc_now() -> datetime:
    return datetime.now(UTC)


__all__ = [
    "RhmtSettleOutcome",
    "RhmtSettleStatus",
    "RhmtWebhookService",
    "settle_rhmt_payment",
]

_LOG = get_logger(__name__)

type NotifyEnqueue = Callable[[str], Awaitable[None]]


class RhmtWebhookService:
    """Processes Rahmat payment callbacks and settles intents atomically."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        *,
        secret: str,
        scheme: str = DEFAULT_CALLBACK_SCHEME,
        store_id: int | None = None,
        notify_enqueue: NotifyEnqueue | None = None,
        notifier: NotifyEnqueue | None = None,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self._sessions = session_factory
        self._secret = secret
        self._scheme = scheme
        # The store this gateway settles for. Checked only under the legacy ``success`` scheme,
        # whose callbacks carry it (``bayram.rhmt.verify``, §4.0 F4); ``None`` or ``0`` means
        # unconfigured and checks nothing, which is how every caller behaved before.
        self._store_id = store_id
        self._notify_enqueue = notifier if notifier is not None else notify_enqueue
        self._clock = clock

    async def handle_callback(self, payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        """Verify and settle an inbound Rahmat payment webhook.

        Returns (HTTP status code, response body dict).
        """
        # 1. Verify signature
        if not verify_rhmt_webhook(
            payload, secret=self._secret, scheme=self._scheme, store_id=self._store_id
        ):
            # One answer for both causes, so a prober learns nothing; the LOG says which, so an
            # operator who mistyped BAYRAM_RHMT_STORE_ID is not left hunting a secret that is
            # right. The configured id is logged because it is not a secret and is the half of
            # the comparison the payload cannot show.
            store_mismatch = self._scheme == RhmtCallbackScheme.SUCCESS.value and not (
                rhmt_store_matches(payload, self._store_id)
            )
            _LOG.warning(
                "rhmt webhook store_id does not match the configured store"
                if store_mismatch
                else "rhmt webhook signature verification failed",
                extra={"payload": payload, "configured_store_id": self._store_id},
            )
            return 400, {"success": False, "error": "invalid signature"}

        invoice_id = str(payload.get("invoice_id") or "").strip()
        uuid = str(payload.get("uuid") or "").strip()
        status_str = str(payload.get("status") or "").lower().strip()
        # The legacy 'success' callback carries no status field: Rahmat sends it only once a
        # payment has succeeded, so its arrival IS the success. Without this, a verified
        # payment fell through to the draft/progress no-op and was acknowledged unsettled.
        if not status_str and self._scheme == RhmtCallbackScheme.SUCCESS.value:
            status_str = RhmtInvoiceStatus.SUCCESS.value
        raw_amount = payload.get("amount")

        if not invoice_id:
            return 400, {"success": False, "error": "missing invoice_id"}

        try:
            amount_minor = int(raw_amount)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            return 400, {"success": False, "error": "invalid amount"}

        outcome = await settle_rhmt_payment(
            self._sessions,
            invoice_id=invoice_id,
            uuid=uuid,
            status=status_str,
            amount_minor=amount_minor,
            now=self._clock(),
            notifier=self._notify_enqueue,
            source="callback",
        )
        code, body = _CALLBACK_ANSWERS[outcome.status]
        return code, dict(body)


# ---------------------------------------------------------------------------
# The one settlement — the callback's and the poll's
# ---------------------------------------------------------------------------
class RhmtSettleStatus(StrEnum):
    """Every way :func:`settle_rhmt_payment` can end. The callback maps each to an HTTP answer
    (:data:`_CALLBACK_ANSWERS`); the worker's poll (:mod:`bayram.rhmt.jobs`) counts them."""

    #: This call claimed the intent and wrote the receipt and the grant.
    SETTLED = "settled"
    #: The intent was already ``paid`` when read — a replayed callback, or the poll and the
    #: callback both reporting one payment. Nothing was written.
    ALREADY_SETTLED = "already_settled"
    #: The intent was payable when read and another caller claimed it first, inside the same
    #: instant. Nothing was written: the claim is the lock.
    ALREADY_CLAIMED = "already_claimed"
    #: The payment succeeded at Rahmat, but the intent is ``expired`` or ``cancelled``. Nothing
    #: was granted; the callback answers non-success so Multicard refunds the card.
    NOT_PAYABLE = "not_payable"
    #: Rahmat's amount is not the intent's. Nothing was written: a mismatch is a refusal, never
    #: a re-price.
    AMOUNT_MISMATCH = "amount_mismatch"
    #: No intent carries this ``invoice_id``.
    UNKNOWN_INTENT = "unknown_intent"
    #: ``error``/``revert``: the intent was cancelled (callback only; the poll never passes one).
    CANCELLED = "cancelled"
    #: ``draft``/``progress``/``billing``/``hold``/anything else: not an outcome yet.
    IGNORED = "ignored"


@dataclass(frozen=True, slots=True)
class RhmtSettleOutcome:
    """What :func:`settle_rhmt_payment` did. Never a ``*Row``."""

    status: RhmtSettleStatus
    invoice_id: str


#: The callback's answer for each outcome — exactly the (status code, body) pairs the inline
#: settlement returned before it was shared with the poll, so Multicard sees no change.
_CALLBACK_ANSWERS: Final[dict[RhmtSettleStatus, tuple[int, dict[str, Any]]]] = {
    RhmtSettleStatus.SETTLED: (200, {"success": True}),
    RhmtSettleStatus.ALREADY_SETTLED: (200, {"success": True, "message": "already settled"}),
    RhmtSettleStatus.ALREADY_CLAIMED: (200, {"success": True, "message": "already claimed"}),
    RhmtSettleStatus.NOT_PAYABLE: (409, {"success": False, "message": _NOT_PAYABLE_MESSAGE}),
    RhmtSettleStatus.AMOUNT_MISMATCH: (400, {"success": False, "error": "amount mismatch"}),
    RhmtSettleStatus.UNKNOWN_INTENT: (404, {"success": False, "error": "intent not found"}),
    RhmtSettleStatus.CANCELLED: (200, {"success": True}),
    RhmtSettleStatus.IGNORED: (200, {"success": True}),
}


async def settle_rhmt_payment(
    sessions: async_sessionmaker[AsyncSession],
    *,
    invoice_id: str,
    uuid: str,
    status: str,
    amount_minor: int,
    now: datetime,
    notifier: NotifyEnqueue | None,
    source: str,
) -> RhmtSettleOutcome:
    """Settle one Rahmat payment the caller has already authenticated. Raises only on a
    database failure.

    **The ONE settlement for this rail** (``WEB_AND_MINI_APP_BUILD_PLAN §4.0 F5``). The gateway's
    callback reaches it after verifying the signature; the worker's poll reaches it after
    ``GET /payment/invoice/{uuid}`` — an authenticated call to Rahmat — said ``success`` and
    kept saying it for the settle delay. Two callers,
    one path, so a lost callback recovered by the poll and the late callback arriving after it
    can only ever claim the intent once:

    1. A ``paid`` intent is acknowledged and nothing is written (``ALREADY_SETTLED``).
    2. Otherwise the claim is one conditional ``UPDATE`` ``pending|awaiting -> paid`` whose
       rowcount is the lock. The loser of a true race reads ``paid`` back and writes nothing
       (``ALREADY_CLAIMED``).
    3. The receipt and the grant are written under the intent's own ``idempotency_key``, the
       unique index a double settlement would land on — the last line, should 1 and 2 ever be
       bypassed.

    ``source`` (``"callback"``/``"poll"``) is for the log only; it changes nothing. The
    notification is enqueued after the commit and only on ``SETTLED``: a replay that wrote
    nothing has nothing new to announce, and the Payme sweep re-enqueues any settled intent
    that was never announced, whatever its rail.
    """
    async with sessions.begin() as session:
        row = await intent_by_ref(session, invoice_id)
        if row is None:
            _LOG.error(
                "rhmt payment reported for unknown invoice_id",
                extra={"invoice_id": invoice_id, "source": source},
            )
            return RhmtSettleOutcome(RhmtSettleStatus.UNKNOWN_INTENT, invoice_id)

        # Idempotency check: already paid?
        if row.state == PaymentIntentState.PAID:
            if status in (RhmtInvoiceStatus.ERROR.value, RhmtInvoiceStatus.REVERT.value):
                # Multicard took back money we already granted a song for: it reverses a
                # payment whose callback got a non-200, and the poll may have settled that
                # payment before the reversal reached it (§4.0 F5 review). Nothing is undone
                # automatically — a grant may already be a song — but this must reach a human,
                # never pass as a quiet replay. The answer to Multicard is unchanged.
                _LOG.error(
                    "rhmt reports a settled payment as reversed; the grant was NOT taken back — "
                    "check this payment in the Rahmat cabinet and reconcile it by hand",
                    extra={
                        "event": "rhmt.revert_after_settlement",
                        "invoice_id": invoice_id,
                        "uuid": uuid,
                        "status": status,
                        "settle_note": row.settle_note,
                        "source": source,
                    },
                )
                return RhmtSettleOutcome(RhmtSettleStatus.ALREADY_SETTLED, invoice_id)
            _LOG.info(
                "rhmt payment reported for an already-paid intent; acknowledging replay",
                extra={"invoice_id": invoice_id, "source": source},
            )
            return RhmtSettleOutcome(RhmtSettleStatus.ALREADY_SETTLED, invoice_id)

        if status == RhmtInvoiceStatus.SUCCESS.value:
            if row.amount_minor != amount_minor:
                _LOG.error(
                    "rhmt payment amount mismatch",
                    extra={
                        "expected": row.amount_minor,
                        "received": amount_minor,
                        "invoice_id": invoice_id,
                        "source": source,
                    },
                )
                return RhmtSettleOutcome(RhmtSettleStatus.AMOUNT_MISMATCH, invoice_id)

            # Atomic settlement: update intent state
            res = await session.execute(
                sa.update(PaymentIntentRow)
                .where(
                    PaymentIntentRow.id == row.id,
                    PaymentIntentRow.state.in_(
                        (PaymentIntentState.PENDING, PaymentIntentState.AWAITING)
                    ),
                )
                .values(
                    state=PaymentIntentState.PAID,
                    settled_at=now,
                    settle_note=f"rhmt:{uuid}",
                    updated_at=now,
                )
            )
            if rowcount_of(res) != 1:
                state = await session.scalar(
                    sa.select(PaymentIntentRow.state).where(PaymentIntentRow.id == row.id)
                )
                if state == PaymentIntentState.PAID:
                    _LOG.info(
                        "rhmt intent was claimed by a concurrent settlement; acknowledging",
                        extra={"invoice_id": invoice_id, "source": source},
                    )
                    return RhmtSettleOutcome(RhmtSettleStatus.ALREADY_CLAIMED, invoice_id)
                # Expired or cancelled: nothing will be granted for this money. Answering
                # success would let Multicard keep it; anything but success makes it
                # refund the card, and ``message`` is shown to the payer on the receipt.
                _LOG.error(
                    "rhmt payment arrived for an intent that is no longer payable; "
                    "refusing so Multicard refunds the card",
                    extra={
                        "invoice_id": invoice_id,
                        "state": str(state),
                        "uuid": uuid,
                        "source": source,
                    },
                )
                return RhmtSettleOutcome(RhmtSettleStatus.NOT_PAYABLE, invoice_id)

            # Write receipt & entitlement grant under the intent's idempotency key
            purchase = Purchase(
                product=Product(row.product.value),
                provider=RHMT_PROVIDER_NAME,
                reference=uuid or invoice_id,
                amount_minor=amount_minor,
                currency=row.currency,
                is_paid=True,
            )

            if row.telegram_user_id is not None:
                if row.product.value == Product.STARTER.value and row.plan_songs and row.plan_days:
                    await write_plan_sale(
                        session,
                        telegram_user_id=row.telegram_user_id,
                        purchase=purchase,
                        songs=row.plan_songs,
                        days=row.plan_days,
                        idempotency_key=row.idempotency_key,
                        now=now,
                    )
                else:
                    await write_single_sale(
                        session,
                        telegram_user_id=row.telegram_user_id,
                        purchase=purchase,
                        idempotency_key=row.idempotency_key,
                        now=now,
                    )

            _LOG.info(
                "rhmt payment settled successfully",
                extra={
                    "invoice_id": invoice_id,
                    "uuid": uuid,
                    "amount_minor": amount_minor,
                    "telegram_user_id": row.telegram_user_id,
                    "source": source,
                },
            )
        elif status in (RhmtInvoiceStatus.ERROR.value, RhmtInvoiceStatus.REVERT.value):
            await session.execute(
                sa.update(PaymentIntentRow)
                .where(
                    PaymentIntentRow.id == row.id,
                    PaymentIntentRow.state.in_(
                        (PaymentIntentState.PENDING, PaymentIntentState.AWAITING)
                    ),
                )
                .values(
                    state=PaymentIntentState.CANCELLED,
                    updated_at=now,
                )
            )
            _LOG.info(
                "rhmt payment cancelled or reverted",
                extra={"invoice_id": invoice_id, "status": status, "source": source},
            )
            return RhmtSettleOutcome(RhmtSettleStatus.CANCELLED, invoice_id)
        else:
            # Draft / progress / billing
            return RhmtSettleOutcome(RhmtSettleStatus.IGNORED, invoice_id)

    # After commit: enqueue notification and render resume
    if notifier is not None:
        try:
            await notifier(invoice_id)
        except Exception as exc:
            _LOG.error(
                "failed to enqueue rhmt notification job",
                extra={"invoice_id": invoice_id, "error": str(exc), "source": source},
            )

    return RhmtSettleOutcome(RhmtSettleStatus.SETTLED, invoice_id)
