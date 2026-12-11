"""``settle_intent`` — the ONE way a paid ``payment_intents`` row becomes a sale, for every rail.

WEB_AND_MINI_APP_BUILD_PLAN §4.2 (R2 item 2). Rahmat (``bayram.rhmt.service``), Payme
(``bayram.db.payme.SqlPaymeLedger``) and checkout.uz (``bayram.checkoutuz.settle``) each used
to carry their own copy of "claim the intent, then write the receipt and the grant". Three
copies of the money path are three places for it to drift, so the shared part lives here and
each rail keeps only what is genuinely its own:

* **what it believes** — a verified signature, Payme's transaction flip, checkout.uz's
  ``status_payment`` answer — and everything it answers its rail. Those answers are unchanged
  byte for byte; this module never builds one.
* **its claim**: the rail's conditional ``UPDATE ... -> paid``, whose rowcount is the lock.
  The terms differ on purpose (Payme claims only for its holder, checkout.uz also claims an
  ``expired`` intent, Rahmat claims ``pending | awaiting``), so the claim stays the rail's own
  proven statement and is passed in. What the loser of a claim does also stays with the rail.

**What is shared, in order, inside the caller's transaction** (:func:`settle_intent`):

1. the rail's claim. ``False`` returns at once: nothing was written and nothing will be.
2. a re-read of the intent with ``populate_existing`` — the claim is a Core ``UPDATE`` that
   identity-mapped copies know nothing about, and ``/forget`` may have erased the buyer since
   the caller first read the row.
3. the receipt and the credit (or the plan), through the shared write primitives
   (:mod:`bayram.db.fulfilment`), under the intent's OWN ``idempotency_key`` — the unique
   indexes a replay, a double tap or an operator's force-settle all land on. The product on
   the INTENT decides which. An erased buyer gets no sale; the money is claimed so the rail
   stops retrying, and the caller logs it.

Nothing here opens, commits or rolls back a transaction; an exception unwinds the caller's.

**After the commit** — never before, or a job could read a settlement that never happened —
the caller passes the returned :class:`PaymentSettled` to :func:`emit_payment_settled`: one
structured ``payment.settled`` line, then the rail's notifier, whose failure is swallowed
because the sweep re-enqueues every settled, unannounced intent of any rail.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Final
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from bayram.checkout import Product, Purchase
from bayram.db.enums import IntentProduct
from bayram.db.fulfilment import write_plan_sale, write_single_sale
from bayram.db.models.payment_intent import PaymentIntentRow
from bayram.db.name_video_purchases import settle_purchase
from bayram.errors import StorageError
from bayram.logging import get_logger

__all__ = [
    "PAYMENT_SETTLED_EVENT",
    "IntentClaim",
    "IntentSettlement",
    "PaymentSettled",
    "SaleOutcome",
    "SettledNotifier",
    "emit_payment_settled",
    "settle_intent",
    "write_intent_sale",
]

_LOG = get_logger(__name__)

#: The structured event every rail's settlement emits once, after its commit.
PAYMENT_SETTLED_EVENT: Final[str] = "payment.settled"

#: The rail's own conditional ``UPDATE ... -> paid`` for one intent, bound to the caller's
#: session. ``True`` when THIS call claimed it.
type IntentClaim = Callable[[], Awaitable[bool]]

#: "Tell the buyer of ``public_ref`` their payment landed" — the worker's queued notifier.
type SettledNotifier = Callable[[str], Awaitable[None]]


class SaleOutcome(StrEnum):
    """What :func:`write_intent_sale` did."""

    #: The receipt and the grant were written (or already existed under the intent's key).
    WRITTEN = "written"
    #: The buyer was erased before the money landed: claimed, nothing granted.
    BUYER_ERASED = "buyer_erased"


@dataclass(frozen=True, slots=True)
class PaymentSettled:
    """The ``payment.settled`` event: facts about a settlement this call made. Never a row, and
    never a Telegram id — the line it becomes is kept where personal data is not."""

    public_ref: str
    #: The rail that moved the money (``rhmt``, ``payme``, ``checkoutuz``).
    rail: str
    product: str
    amount_minor: int
    currency: str
    #: The rail's own id for the charge, as written on the receipt.
    reference: str
    #: ``False`` when the buyer had been erased and no sale was written.
    granted: bool


@dataclass(frozen=True, slots=True)
class IntentSettlement:
    """What :func:`settle_intent` did. ``intent`` and ``event`` are set only when it claimed."""

    claimed: bool
    intent: PaymentIntentRow | None = None
    sale: SaleOutcome | None = None
    event: PaymentSettled | None = None


async def settle_intent(
    session: AsyncSession,
    *,
    intent_id: UUID,
    claim: IntentClaim,
    reference: str,
    provider: str | None,
    rail: str,
    now: datetime,
) -> IntentSettlement:
    """Claim ``intent_id`` with the rail's ``claim`` and, if this call won, write its sale.

    ``reference`` is the rail's id for the charge and ``provider`` the receipt's provider
    column (``None`` = the intent's own ``provider``). Runs in the caller's transaction and
    commits nothing; see the module docstring for the order and why it is the order.
    """
    if not await claim():
        return IntentSettlement(claimed=False)
    intent = await _reread(session, intent_id)
    if intent is None:
        raise StorageError(
            "an intent disappeared inside its own settlement",
            context={"intent_id": str(intent_id)},
        )
    sale = await write_intent_sale(
        session, intent=intent, reference=reference, provider=provider, now=now
    )
    event = PaymentSettled(
        public_ref=intent.public_ref,
        rail=rail,
        product=intent.product.value,
        amount_minor=intent.amount_minor,
        currency=intent.currency,
        reference=reference,
        granted=sale is SaleOutcome.WRITTEN,
    )
    return IntentSettlement(claimed=True, intent=intent, sale=sale, event=event)


async def write_intent_sale(
    session: AsyncSession,
    *,
    intent: PaymentIntentRow,
    reference: str,
    provider: str | None,
    now: datetime,
) -> SaleOutcome:
    """The receipt and the grant for a CLAIMED intent, routed by the intent's product.

    Public for the one caller that settles without winning a claim: Payme's late genuine
    ``PerformTransaction`` after an operator's force-settle, which writes under the same key
    and so lands on the same unique indexes (``SqlPaymeLedger._already_settled_by_this_...``).

    ``provider`` ``None`` stamps the intent's own rail. The ``Purchase`` is built here so
    ``is_paid=True`` is asserted in exactly one place, next to the money that justifies it.
    """
    if intent.telegram_user_id is None:
        return SaleOutcome.BUYER_ERASED
    purchase = Purchase(
        product=Product(intent.product.value),
        provider=intent.provider if provider is None else provider,
        reference=reference,
        amount_minor=intent.amount_minor,
        currency=intent.currency,
        is_paid=True,
    )
    if intent.product is IntentProduct.NAMEVIDEO:
        # A name video is not a song credit (NEW_YEAR_NAME_VIDEO_SPEC §10.1): no receipt row and
        # no credit; the purchase row becomes paid (or a credit) under the intent's own key.
        await settle_purchase(
            session,
            paid_key=intent.idempotency_key,
            telegram_user_id=intent.telegram_user_id,
            amount_minor=intent.amount_minor,
            currency=intent.currency,
            provider=purchase.provider,
            reference=reference,
            channel=str(getattr(intent.channel, "value", intent.channel)),
            now=now,
        )
        return SaleOutcome.WRITTEN
    if intent.product is IntentProduct.SINGLE:
        await write_single_sale(
            session,
            telegram_user_id=intent.telegram_user_id,
            purchase=purchase,
            idempotency_key=intent.idempotency_key,
            now=now,
        )
        return SaleOutcome.WRITTEN
    if intent.plan_songs is None or intent.plan_days is None:
        # ``ck_payment_intents_plan_fields_present`` makes this unreachable. Raised rather than
        # defaulted so the transaction unwinds the claim with it, naming the intent rather
        # than a NOT NULL constraint on ``plan_purchases``.
        raise StorageError(
            "a plan intent reached settlement without its plan snapshot",
            context={
                "public_ref": intent.public_ref,
                "plan_songs": intent.plan_songs,
                "plan_days": intent.plan_days,
            },
        )
    await write_plan_sale(
        session,
        telegram_user_id=intent.telegram_user_id,
        purchase=purchase,
        songs=intent.plan_songs,
        days=intent.plan_days,
        idempotency_key=intent.idempotency_key,
        now=now,
    )
    return SaleOutcome.WRITTEN


async def emit_payment_settled(
    event: PaymentSettled,
    *,
    notifier: SettledNotifier | None,
    source: str | None = None,
) -> bool:
    """Emit ``payment.settled`` AFTER the commit, then enqueue the announcement. Never raises.

    ``False`` when the notifier failed; that is logged and swallowed, because the money is
    recorded and the sweep re-enqueues every settled, unannounced intent of any rail.
    ``source`` (``callback``/``poll``/``operator``…) is for the log only.
    """
    context = {
        "event": PAYMENT_SETTLED_EVENT,
        "public_ref": event.public_ref,
        "rail": event.rail,
        "product": event.product,
        "amount_minor": event.amount_minor,
        "currency": event.currency,
        "reference": event.reference,
        "granted": event.granted,
        "source": source,
    }
    _LOG.info("a payment was settled", extra=context)
    if notifier is None:
        return True
    try:
        await notifier(event.public_ref)
    except Exception as exc:
        _LOG.error(
            "a settled payment could not be queued for announcement; the sweep will re-enqueue it",
            extra={
                **context,
                "event": f"{PAYMENT_SETTLED_EVENT}.enqueue_failed",
                "failure": repr(exc),
            },
        )
        return False
    return True


async def _reread(session: AsyncSession, intent_id: UUID) -> PaymentIntentRow | None:
    """The intent as the claim left it. ``populate_existing`` because the claim was a Core
    ``UPDATE``: an identity-mapped copy read before it would come back stale."""
    return (
        await session.execute(
            sa.select(PaymentIntentRow)
            .where(PaymentIntentRow.id == intent_id)
            .execution_options(populate_existing=True)
        )
    ).scalar_one_or_none()
