"""``rhmt_invoices`` — every Rahmat (Multicard) invoice minted for an intent, and what the
worker's reconcile poll has learned about it (``WEB_AND_MINI_APP_BUILD_PLAN §4.0 F5``).

**Why a table and not a column on ``payment_intents``.** A redirect rail reuses its
idempotency key for a second press on the same Confirm screen (``bayram.bot.handlers.checkout``
— "a redirect rail never bumps seq"), so a re-pressed pay button reopens the SAME intent and
mints a SECOND Multicard invoice for it. The first link is still in the chat and payable until
its ``ttl`` — which is the intent's own ``valid_until`` — runs out. A single column could hold
only the latest uuid, so a customer who paid through the earlier message and whose callback
was lost was exactly the charged-and-not-credited customer F5 exists to recover, unreachable
by the poll. One row per invoice keeps every link a customer was ever handed askable.

**What the row holds.** The invoice uuid ``POST /payment/invoice`` returned — the key
``GET /payment/invoice/{uuid}`` is asked with — the intent it pays, and three clocks the poll
writes; no amount, no URL, no name. Every value is Multicard's opaque id, a foreign key or an
instant, so the table holds no personal data, on ``checkoutuz_payments``' argument
(``tests/test_db/test_privacy_constraints.py`` states it): a person is reachable from it only
through ``payment_intents``, the join ``/forget`` breaks there.

**Bounded by its parent.** ``ON DELETE CASCADE`` from ``payment_intents``, and the 400-day
sweep of terminal unpaid intents deletes these rows explicitly first (``bayram.db.purge``), so
the two engines agree — SQLite never enforces the cascade in this codebase. Every row is also
``closed_at`` by the poll once its intent has lapsed past the grace, so the OPEN set the poll
reads stays as small as the set of live checkouts.
"""

from __future__ import annotations

from datetime import datetime
from typing import Final
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from bayram.db.base import Base, TimestampMixin, UtcDateTime

__all__ = ["RhmtInvoiceRow", "RHMT_UUID_LENGTH"]

#: Multicard's invoice uuids are 36 characters; 64 for ``MERCHANT_ID_LENGTH``'s reason — a
#: vendor's id format is not ours to fix, and widening a ``VARCHAR`` later is a migration.
RHMT_UUID_LENGTH: Final[int] = 64


class RhmtInvoiceRow(Base, TimestampMixin):
    """One Multicard invoice. ``TimestampMixin`` on ``checkoutuz_payments``' footing: the
    row is UPDATEd by the poll, and ``created_at`` is the invoice's own age, which is what the
    poll's minimum age is measured from (a re-press mints a fresh invoice on an old intent)."""

    __tablename__ = "rhmt_invoices"

    #: The invoice uuid Multicard returned. The primary key because it is globally unique at
    #: Multicard and is the only thing an operator holding a Multicard receipt can look up by.
    rhmt_uuid: Mapped[str] = mapped_column(sa.String(RHMT_UUID_LENGTH), primary_key=True)
    #: The intent this invoice is a way of paying. Indexed: the poll joins through it and the
    #: recorder looks up an intent's invoices by it. NOT unique — one intent, one invoice per
    #: press of the pay button.
    intent_id: Mapped[UUID] = mapped_column(
        sa.Uuid,
        sa.ForeignKey("payment_intents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    #: When the poll last asked about this invoice. Rotates the bounded batch, as
    #: ``checkoutuz_payments.last_polled_at`` does, so abandoned invoices cannot starve a fresh
    #: one. NULL until first asked; NULLs go first.
    checked_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    #: When the poll FIRST saw Multicard report this invoice's payment as ``success``. The
    #: poll does not settle on a single sighting: Multicard reverses a payment whose callback
    #: was answered with anything but 200, and freezes one whose callback timed out, so a
    #: ``success`` read moments after the payment may still be undone. The poll settles only
    #: once the payment has been ``success`` for ``RHMT_POLL_SETTLE_DELAY_S`` — by Multicard's
    #: own ``payment_time`` or, failing that, by this sighting — and clears this column if a
    #: later answer is anything but ``success``.
    success_seen_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    #: When the poll stopped asking: the intent lapsed past the grace. On that final pass the
    #: poll asks one last time (unless the intent is already paid or cancelled, which closes
    #: without a call) and escalates an invoice whose outcome it still could not learn, so
    #: leaving the window is never silent. NULL while open.
    closed_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True, index=True)
