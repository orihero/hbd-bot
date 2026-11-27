"""``rhmt_sql`` — the statements the Rahmat rail's invoice record and reconcile poll are made of.

``WEB_AND_MINI_APP_BUILD_PLAN §4.0 F5``. Rahmat settles on a callback, and until revision 0040
nothing else: a callback that never arrived was a customer charged with nothing credited, and
no record of which Multicard invoice to ask about. These are the statements that close that —
record EVERY invoice uuid when its link is built (``rhmt_invoices``, one row per press of the
pay button), select the open invoices worth asking about, stamp what an answer taught, and
close an invoice once its intent has left the polled window. The policy that sequences them
lives in :mod:`bayram.rhmt.jobs`; the settlement itself is NOT here and never will be: it is
:func:`bayram.rhmt.service.settle_rhmt_payment`, the one path the callback also takes, so a
poll and a late callback can only ever claim the intent once. Only the rail's claim statement
(:func:`claim_intent_for_rhmt`) lives here, beside Payme's and checkout.uz's in their own
``*_sql`` modules, for the shared :func:`bayram.db.intent_settlement.settle_intent`.

Every write is conditional on the invoice still being open (``closed_at IS NULL``), for
``payme_sql``'s reason: three processes share these rows, and a write that lost a race must
touch nothing rather than overwrite a row that has moved on.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from bayram.db.credit_sql import rowcount_of
from bayram.db.enums import PaymentIntentState
from bayram.db.models.payment_intent import PaymentIntentRow
from bayram.db.models.rhmt_invoice import RhmtInvoiceRow

__all__ = [
    "RHMT_INTENT_PROVIDER",
    "PollableRhmtInvoice",
    "claim_intent_for_rhmt",
    "close_rhmt_invoice",
    "pollable_rhmt_invoices",
    "record_rhmt_invoice",
    "stamp_rhmt_checked",
]

#: The ``payment_intents.provider`` value of an intent opened for Rahmat. Spelled here rather
#: than imported from :mod:`bayram.rhmt.ports` (``RHMT_PROVIDER_NAME``) because persistence
#: sits below the rail packages — ``payme_sql.PAYME_INTENT_PROVIDER``'s reason;
#: ``tests/test_rhmt/test_jobs.py`` pins the two together.
RHMT_INTENT_PROVIDER: Final[str] = "rhmt"

#: The intent states an invoice is asked about while its intent is inside the window; see
#: :func:`pollable_rhmt_invoices` for why ``expired`` is one.
_POLLED_STATES: Final[tuple[PaymentIntentState, ...]] = (
    PaymentIntentState.PENDING,
    PaymentIntentState.EXPIRED,
)
#: The states an invoice can be RECORDED against: a link is only handed out for an open intent.
_OPEN_STATES: Final[tuple[PaymentIntentState, ...]] = (
    PaymentIntentState.PENDING,
    PaymentIntentState.AWAITING,
)


@dataclass(frozen=True, slots=True)
class PollableRhmtInvoice:
    """One invoice of the poll's batch, with the intent facts the poll decides on. Never a
    ``*Row``: the batch is read in one short session and acted on outside it."""

    rhmt_uuid: str
    public_ref: str
    intent_state: PaymentIntentState
    valid_until: datetime
    success_seen_at: datetime | None


async def record_rhmt_invoice(
    session: AsyncSession, *, public_ref: str, rhmt_uuid: str, now: datetime
) -> tuple[bool, int]:
    """Record an invoice Multicard minted for ``public_ref``'s intent.

    ``(recorded, earlier)``. ``recorded`` is ``False`` when no OPEN Rahmat intent carries that
    reference (it settled, lapsed or was never Rahmat's — the caller then refuses to hand the
    link out). ``earlier`` is how many OTHER invoices the intent already had: a re-pressed pay
    button reuses the intent and mints another invoice, and every one of them stays askable,
    because the customer can pay any link still in the chat.

    Idempotent on the uuid: recording the same invoice twice is one row and ``recorded``.
    The intent row is locked ``FOR UPDATE`` so a settlement cannot slip between the "is it
    open?" read and the insert.
    """
    intent_id = (
        await session.execute(
            sa.select(PaymentIntentRow.id)
            .where(
                PaymentIntentRow.public_ref == public_ref,
                PaymentIntentRow.provider == RHMT_INTENT_PROVIDER,
                PaymentIntentRow.state.in_(_OPEN_STATES),
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if intent_id is None:
        return False, 0
    known = (
        (
            await session.execute(
                sa.select(RhmtInvoiceRow.rhmt_uuid).where(RhmtInvoiceRow.intent_id == intent_id)
            )
        )
        .scalars()
        .all()
    )
    earlier = sum(1 for uuid in known if uuid != rhmt_uuid)
    if rhmt_uuid in known:
        return True, earlier
    session.add(RhmtInvoiceRow(rhmt_uuid=rhmt_uuid, intent_id=intent_id, created_at=now))
    await session.flush()
    return True, earlier


async def pollable_rhmt_invoices(
    session: AsyncSession,
    *,
    now: datetime,
    min_age_s: int,
    grace_s: int,
    limit: int,
) -> Sequence[PollableRhmtInvoice]:
    """Open Rahmat invoices worth asking Rahmat about, or due their final pass — the batch.

    * ``closed_at IS NULL``: a closed invoice is finished with, whatever happened.
    * minted at least ``min_age_s`` ago, on the INVOICE's clock: a re-press mints a fresh
      invoice on an old intent, and asking about a page the customer is still typing a card
      number into would only race its callback.
    * and EITHER the intent is ``pending``/``expired`` and ``valid_until`` is later than
      ``now - grace_s`` — inside the window, asked every run; an ``expired`` one because the
      Payme sweep can expire an intent whose last-instant payment's callback was lost before
      the poll reached it — OR ``valid_until`` is at or before ``now - grace_s``, whatever the
      state: the invoice's FINAL pass, after which the poll closes it. Multicard's ``ttl`` is
      the intent's ``valid_until`` (``bayram.rhmt.provider._seconds_left``), so no payment can
      start after it; the final pass is where an answer still unknown is escalated rather than
      silently dropped.

    Ordered ``checked_at NULLS FIRST, created_at``, ``checkoutuz_sql.pollable_payments``'s
    rotation, so a long tail of abandoned invoices cannot starve a fresh, paid one out of a
    bounded batch.
    """
    horizon = now - timedelta(seconds=grace_s)
    minted_before = now - timedelta(seconds=min_age_s)
    rows = (
        await session.execute(
            sa.select(
                RhmtInvoiceRow.rhmt_uuid,
                PaymentIntentRow.public_ref,
                PaymentIntentRow.state,
                PaymentIntentRow.valid_until,
                RhmtInvoiceRow.success_seen_at,
            )
            .join(PaymentIntentRow, PaymentIntentRow.id == RhmtInvoiceRow.intent_id)
            .where(
                RhmtInvoiceRow.closed_at.is_(None),
                RhmtInvoiceRow.created_at <= minted_before,
                PaymentIntentRow.provider == RHMT_INTENT_PROVIDER,
                sa.or_(
                    sa.and_(
                        PaymentIntentRow.state.in_(_POLLED_STATES),
                        PaymentIntentRow.valid_until > horizon,
                    ),
                    PaymentIntentRow.valid_until <= horizon,
                ),
            )
            .order_by(
                RhmtInvoiceRow.checked_at.asc().nulls_first(),
                RhmtInvoiceRow.created_at.asc(),
                RhmtInvoiceRow.rhmt_uuid.asc(),
            )
            .limit(limit)
        )
    ).all()
    return [
        PollableRhmtInvoice(
            rhmt_uuid=row.rhmt_uuid,
            public_ref=row.public_ref,
            intent_state=row.state,
            valid_until=row.valid_until,
            success_seen_at=row.success_seen_at,
        )
        for row in rows
    ]


async def stamp_rhmt_checked(
    session: AsyncSession,
    *,
    rhmt_uuid: str,
    now: datetime,
    success_seen_at: datetime | None,
) -> bool:
    """Record that Rahmat was asked about ``rhmt_uuid`` and nothing was settled here.

    ``success_seen_at`` is written as given: the instant ``success`` was first seen while the
    poll waits out the settle delay, or ``None`` to clear it because the latest answer was not
    ``success`` (a payment Multicard reversed must start its wait again if it ever reappears).
    Conditional on the invoice being open; ``False`` is not an error.
    """
    result = await session.execute(
        sa.update(RhmtInvoiceRow)
        .where(RhmtInvoiceRow.rhmt_uuid == rhmt_uuid, RhmtInvoiceRow.closed_at.is_(None))
        .values(checked_at=now, success_seen_at=success_seen_at, updated_at=now)
    )
    return rowcount_of(result) == 1


async def close_rhmt_invoice(session: AsyncSession, *, rhmt_uuid: str, now: datetime) -> bool:
    """Stop asking about ``rhmt_uuid`` — its intent has left the polled window. Idempotent."""
    result = await session.execute(
        sa.update(RhmtInvoiceRow)
        .where(RhmtInvoiceRow.rhmt_uuid == rhmt_uuid, RhmtInvoiceRow.closed_at.is_(None))
        .values(checked_at=now, closed_at=now, updated_at=now)
    )
    return rowcount_of(result) == 1


async def claim_intent_for_rhmt(
    session: AsyncSession, *, intent_id: UUID, now: datetime, note: str
) -> bool:
    """A Rahmat payment landed: claim the intent ``pending | awaiting -> paid``.

    The rail's claim for :func:`bayram.db.intent_settlement.settle_intent`
    (WEB_AND_MINI_APP_BUILD_PLAN §4.2), moved here verbatim from the inline statement in
    :func:`bayram.rhmt.service.settle_rhmt_payment`. The rowcount is the lock: ``False`` means
    another caller claimed it first, or the intent is no longer payable, and the caller reads
    the state back to tell which. It names no holder and no provider — exactly the terms the
    inline statement had. ``note`` arrives already shaped as ``rhmt:<uuid>``.
    """
    result = await session.execute(
        sa.update(PaymentIntentRow)
        .where(
            PaymentIntentRow.id == intent_id,
            PaymentIntentRow.state.in_((PaymentIntentState.PENDING, PaymentIntentState.AWAITING)),
        )
        .values(
            state=PaymentIntentState.PAID,
            settled_at=now,
            settle_note=note,
            updated_at=now,
        )
    )
    return rowcount_of(result) == 1
