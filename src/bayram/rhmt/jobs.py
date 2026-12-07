"""The worker's Rahmat reconcile poll: ask Rahmat about open invoices, settle the paid ones.

``WEB_AND_MINI_APP_BUILD_PLAN §4.0 F5``. Rahmat settles on a callback to the payment gateway,
and until this poll existed nothing else: a callback lost to a gateway restart, an edge
misroute or a signature scheme set wrong was a customer charged with nothing credited, and
the first anyone heard of it was the customer. checkout.uz already had the answer
(:mod:`bayram.checkoutuz.jobs`, ``DECISIONS.md D28``) and this module is that shape, smaller:

* **Every invoice, not the latest.** A re-pressed pay button mints another invoice on the same
  intent while the earlier link stays payable in the chat, so the poll walks ``rhmt_invoices``
  — one row per link handed out — and asks ``GET /payment/invoice/{uuid}`` about each. That is
  the endpoint keyed by the INVOICE uuid we hold; ``GET /payment/{uuid}`` wants the payment's.
* **The callback stays the fast path; the poll is the backstop.** It only asks about invoices
  minted at least :data:`~bayram.rhmt.ports.RHMT_POLL_MIN_AGE_S` ago.
* **It settles only a CONFIRMED success.** Multicard reverses a payment whose callback got
  anything but a 200 and freezes one whose callback timed out — and a lost callback is exactly
  that — so a ``success`` read moments after the payment can still be undone, and a ``revert``
  callback for an intent already settled takes nothing back. The poll therefore settles only
  on ``success`` seen on two runs :data:`~bayram.rhmt.ports.RHMT_POLL_SETTLE_DELAY_S` apart
  (and that long after Multicard's own ``payment_time`` when it states one); any other answer
  in between resets the wait.
* **It settles through the callback's own settlement**,
  :func:`bayram.rhmt.service.settle_rhmt_payment` — the same conditional claim, the same
  receipt and grant under the intent's ``idempotency_key``. A late callback after the poll, or
  the poll after a late callback, finds ``paid`` and writes nothing; two at the same instant
  are serialised by the claim's ``UPDATE``. A double settlement is not prevented by care here,
  it is impossible by construction there.
* **It only ever SETTLES.** A ``draft``/``progress``/``billing``/``error``/``revert`` answer
  leaves the intent exactly as it was: an ``error`` on one card attempt is not the end of an
  invoice the customer can still pay, and the intent's own clock (the Payme sweep) closes
  what nobody pays. Cancelling on a poll would turn a declined card into a refused refund.
* **Nothing leaves the window silently.** A paid answer it cannot settle — the intent expired,
  Rahmat's amount or reference disagrees with ours — is an ERROR for a human,
  ``rhmt.poll_paid_unsettled``. Once an intent has lapsed past
  :data:`~bayram.rhmt.ports.RHMT_POLL_GRACE_S`, each of its invoices gets one FINAL pass and is
  closed; an invoice whose answer is still unknown then (every call failed, or a success not
  yet confirmed) is an ERROR too, ``rhmt.poll_gave_up``, instead of a stream of retry warnings
  that simply stops. No HTTP answer goes back to Multicard from here, so — unlike the
  callback's 409 — nothing makes Multicard refund the card on its own; the log line is the
  refund's only cue.

**Runs whenever the switch is on and credentials resolve, whatever ``checkout_provider``
says.** A payment already started must still settle after the rail is switched off,
checkout.uz's argument. ``BAYRAM_RHMT_POLL_ENABLED=false`` is the kill switch: it removes the
cron (``bayram.runtime.jobs``). Credentials are the bot's own — ``.env.rhmt`` first, then the
bot's dotenv (``bayram.free_song_guard.resolve_rhmt_credentials``) — read once per run that
has something to ask; with none, the run is skipped with a WARNING naming how many invoices
went unasked, so a host that cannot read ``.env.rhmt`` is visible rather than silent.

The batch is read in one short session and each invoice is then handled in its own
transaction, so no database connection is held across a Rahmat call; invoices are asked one
at a time, never concurrently, so Rahmat's rate limit stays Rahmat's problem.
"""

from __future__ import annotations

import time
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any, Final, Protocol, cast

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bayram.contracts import Err
from bayram.db.base import utc_now
from bayram.db.enums import PaymentIntentState
from bayram.db.rhmt_sql import (
    PollableRhmtInvoice,
    close_rhmt_invoice,
    pollable_rhmt_invoices,
    stamp_rhmt_checked,
)
from bayram.errors import PipelineError
from bayram.free_song_guard import is_placeholder_credential, resolve_rhmt_credentials
from bayram.logging import get_logger
from bayram.payme.container import QueuedNotifier
from bayram.rhmt.client import RhmtClient, RhmtInvoiceState, RhmtStatusApi
from bayram.rhmt.ports import (
    RHMT_POLL_GRACE_S,
    RHMT_POLL_MIN_AGE_S,
    RHMT_POLL_SETTLE_DELAY_S,
    RhmtInvoiceStatus,
)
from bayram.rhmt.service import (
    NotifyEnqueue,
    RhmtSettleStatus,
    settle_rhmt_payment,
)
from bayram.rhmt.settings import build_rhmt_settings

if TYPE_CHECKING:
    from bayram.config import Settings

__all__ = ["RHMT_POLL_JOB_NAME", "run_rhmt_poll"]

_LOG = get_logger(__name__)

#: The ARQ function name. Registered in ``bayram.runtime.jobs``.
RHMT_POLL_JOB_NAME: Final[str] = "run_rhmt_poll"

#: Worker context keys, restated rather than imported from ``bayram.runtime`` for the cycle
#: ``bayram.checkoutuz.jobs`` describes: ``bayram.runtime.jobs`` registers this function.
_CONTAINER_CTX_KEY: Final[str] = "container"
_REDIS_CTX_KEY: Final[str] = "redis"

#: Statuses Rahmat reports for a payment that FAILED, counted apart from the still-open ones
#: so the summary shows declines. Neither changes the intent; see the module docstring.
_FAILED_STATUSES: Final[frozenset[str]] = frozenset(
    {RhmtInvoiceStatus.ERROR.value, RhmtInvoiceStatus.REVERT.value}
)

#: Settlement outcomes that mean "Rahmat says paid and we granted nothing" — a human's job.
_UNSETTLED_PAID: Final[frozenset[RhmtSettleStatus]] = frozenset(
    {
        RhmtSettleStatus.NOT_PAYABLE,
        RhmtSettleStatus.AMOUNT_MISMATCH,
        RhmtSettleStatus.UNKNOWN_INTENT,
    }
)

#: Intent states whose invoices are closed on their final pass WITHOUT asking Rahmat: the
#: intent was settled (by one of its invoices) or cancelled by a callback, so the window for a
#: lost callback on it has been decided by something better than a poll.
_DECIDED_STATES: Final[frozenset[PaymentIntentState]] = frozenset(
    {PaymentIntentState.PAID, PaymentIntentState.CANCELLED, PaymentIntentState.AWAITING}
)

_SETTLE_DELAY: Final[timedelta] = timedelta(seconds=RHMT_POLL_SETTLE_DELAY_S)


class _WorkerContainer(Protocol):
    """The two things this job takes off ``bayram.runtime.container.AppContainer``."""

    @property
    def settings(self) -> Settings: ...

    def require_session_factory(self) -> async_sessionmaker[AsyncSession]: ...


@dataclass(frozen=True, slots=True)
class _Pending:
    """One invoice from the batch, and whether this is its final pass."""

    invoice: PollableRhmtInvoice
    final: bool

    @property
    def rhmt_uuid(self) -> str:
        return self.invoice.rhmt_uuid

    @property
    def public_ref(self) -> str:
        return self.invoice.public_ref


async def run_rhmt_poll(
    ctx: Mapping[str, Any],
    *,
    now: datetime | None = None,
    client: RhmtStatusApi | None = None,
) -> dict[str, Any]:
    """The cron. ``max_tries=1``; the next run is the retry. Returns a JSON-safe summary.

    ``now`` and ``client`` are injectable for tests; ARQ never passes them, and no test ever
    reaches the real Rahmat API.
    """
    container = _require_container(ctx)
    settings = container.settings
    sessions = container.require_session_factory()
    at = now or utc_now()
    started = time.monotonic()
    counts: Counter[str] = Counter()
    horizon = at - timedelta(seconds=RHMT_POLL_GRACE_S)

    try:
        async with sessions() as session:
            rows = await pollable_rhmt_invoices(
                session,
                now=at,
                min_age_s=RHMT_POLL_MIN_AGE_S,
                grace_s=RHMT_POLL_GRACE_S,
                limit=settings.rhmt_poll_batch,
            )
    except Exception as exc:
        _LOG.error(
            "the rahmat poll batch could not be read",
            extra={"event": "rhmt.poll_read_failed"},
            exc_info=exc,
        )
        return _summary(counts, faults=1, started=started)

    batch = [_Pending(invoice=row, final=row.valid_until <= horizon) for row in rows]
    faults = 0
    # Invoices of an intent already settled or cancelled, now past the window: closed without a
    # vendor call — and before any credential is read, so the commonest run stays free.
    to_ask: list[_Pending] = []
    for pending in batch:
        if pending.final and pending.invoice.intent_state in _DECIDED_STATES:
            faults += await _close(sessions, pending, now=at, counts=counts)
        else:
            to_ask.append(pending)

    if not to_ask:
        return _summary(counts, faults=faults, started=started)

    owned: RhmtClient | None = None
    api: RhmtStatusApi | None = client
    if api is None:
        owned = _build_client(settings)
        if owned is None:
            _LOG.warning(
                "the rahmat poll found open invoices but no Rahmat credentials to ask with; "
                "set BAYRAM_RHMT_APPLICATION_ID and BAYRAM_RHMT_SECRET where the worker can "
                "read them (.env.rhmt or BAYRAM_RHMT_ENV_FILE)",
                extra={"event": "rhmt.poll_skipped", "unasked": len(to_ask)},
            )
            summary = _summary(counts, faults=faults, started=started)
            summary["skipped"] = "no credentials"
            summary["unasked"] = len(to_ask)
            return summary
        api = owned

    notifier = _notifier(ctx)
    try:
        for pending in to_ask:
            faults += await _reconcile(
                sessions, api, pending, notifier=notifier, now=at, counts=counts
            )
    finally:
        if owned is not None:
            await owned.aclose()

    summary = _summary(counts, faults=faults, started=started)
    _LOG.info("rahmat poll finished", extra={"event": "rhmt.poll_finished", **summary})
    return summary


async def _reconcile(
    sessions: async_sessionmaker[AsyncSession],
    api: RhmtStatusApi,
    pending: _Pending,
    *,
    notifier: NotifyEnqueue | None,
    now: datetime,
    counts: Counter[str],
) -> int:
    """Ask about one invoice and act on the answer. Returns the faults it caused (0 or more)."""
    counts["polled"] += 1
    seen = pending.invoice.success_seen_at
    extra = {"public_ref": pending.public_ref, "rhmt_uuid": pending.rhmt_uuid}
    try:
        answer = await api.invoice_status(pending.rhmt_uuid)
    except Exception as exc:  # a client is meant to return Err, but a bug must not stop the run
        _LOG.error(
            "the rahmat status call raised",
            extra={"event": "rhmt.poll_call_failed", **extra},
            exc_info=exc,
        )
        counts["retry_later"] += 1
        if pending.final:
            _give_up("every attempt to read it failed", pending, None)
            counts["unresolved"] += 1
        return await _finish(sessions, pending, now=now, success_seen_at=seen, counts=counts) + 1
    if isinstance(answer, Err):
        # An unknown uuid, a cancelled invoice, a network failure and a 5xx all land here, and
        # all mean the same thing inside the window: nothing is known, ask again next run. On
        # the final pass it means we never learned, and that is a human's to check.
        _LOG.warning(
            "rahmat could not say what happened to an invoice; asking again next run",
            extra={"event": "rhmt.poll_retry_later", **extra, "error": answer.error.to_log_dict()},
        )
        counts["retry_later"] += 1
        if pending.final:
            _give_up("rahmat never answered for it", pending, None)
            counts["unresolved"] += 1
        return await _finish(sessions, pending, now=now, success_seen_at=seen, counts=counts)

    state = answer.value
    if state.status != RhmtInvoiceStatus.SUCCESS.value:
        if seen is not None:
            # Exactly the case the settle delay exists for: a success that did not last.
            _LOG.warning(
                "a rahmat payment the poll saw succeed is no longer a success; not settled",
                extra={"event": "rhmt.poll_success_reversed", **extra, "status": state.status},
            )
        counts["failed" if state.status in _FAILED_STATUSES else "not_paid"] += 1
        return await _finish(sessions, pending, now=now, success_seen_at=None, counts=counts)

    # Paid, by Rahmat's word — but not yet for long enough to be sure it stays paid.
    first_seen = seen or now
    if not _confirmed(state, first_seen=first_seen, now=now):
        if pending.final:
            _give_up("its payment succeeded too late to be confirmed", pending, state.invoice_id)
            counts["unresolved"] += 1
        else:
            counts["awaiting_confirmation"] += 1
        return await _finish(sessions, pending, now=now, success_seen_at=first_seen, counts=counts)

    # Two checks the callback's signature gives it for free and this answer does not: that
    # Rahmat is talking about OUR intent, and that it stated an amount the settlement can
    # compare against ours. Either missing is a human's call, never a grant.
    if state.invoice_id is not None and state.invoice_id != pending.public_ref:
        _escalate(
            "rahmat reported a paid invoice for a different reference", pending, state.invoice_id
        )
        counts["unresolved"] += 1
        return await _finish(sessions, pending, now=now, success_seen_at=first_seen, counts=counts)
    if state.amount_minor is None:
        _escalate("rahmat reported a paid invoice with no readable amount", pending, None)
        counts["unresolved"] += 1
        return await _finish(sessions, pending, now=now, success_seen_at=first_seen, counts=counts)

    try:
        outcome = await settle_rhmt_payment(
            sessions,
            invoice_id=pending.public_ref,
            # The PAYMENT's uuid when Rahmat states it — what a callback for the same payment
            # carries as ``uuid``, so the settle note reads the same whoever settled.
            uuid=state.payment_uuid or pending.rhmt_uuid,
            status=RhmtInvoiceStatus.SUCCESS.value,
            amount_minor=state.amount_minor,
            now=now,
            notifier=notifier,
            source="poll",
        )
    except Exception as exc:
        _LOG.error(
            "a paid rahmat intent could not be settled; the next run tries again",
            extra={"event": "rhmt.poll_settle_failed", **extra},
            exc_info=exc,
        )
        counts["retry_later"] += 1
        return 1

    if outcome.status is RhmtSettleStatus.SETTLED:
        # A payment the callback never delivered. Worth a WARNING of its own: one is a blip,
        # a run of them is a gateway or an edge route that is losing every callback.
        _LOG.warning(
            "a rahmat payment was settled by the poll; its callback never arrived",
            extra={"event": "rhmt.poll_settled", **extra, "amount_minor": state.amount_minor},
        )
        counts["settled"] += 1
        return await _finish(sessions, pending, now=now, success_seen_at=first_seen, counts=counts)
    if outcome.status in (RhmtSettleStatus.ALREADY_SETTLED, RhmtSettleStatus.ALREADY_CLAIMED):
        # The callback got there first, between the batch read and now. Nothing was written.
        counts["already_settled"] += 1
        return await _finish(sessions, pending, now=now, success_seen_at=first_seen, counts=counts)
    if outcome.status in _UNSETTLED_PAID:
        _escalate(
            f"rahmat reported a payment the settlement refused ({outcome.status.value})",
            pending,
            state.invoice_id,
        )
        counts["unresolved"] += 1
        return await _finish(sessions, pending, now=now, success_seen_at=first_seen, counts=counts)
    # Unreachable with a ``success`` status; counted rather than asserted so a future outcome
    # cannot take the whole run down.
    counts["not_paid"] += 1
    return await _finish(sessions, pending, now=now, success_seen_at=first_seen, counts=counts)


def _confirmed(state: RhmtInvoiceState, *, first_seen: datetime, now: datetime) -> bool:
    """Has this ``success`` lasted :data:`RHMT_POLL_SETTLE_DELAY_S`? Both clocks must agree:
    our own first sighting (always), and Multicard's ``payment_time`` (when it states one)."""
    if now - first_seen < _SETTLE_DELAY:
        return False
    return state.paid_at is None or now - state.paid_at >= _SETTLE_DELAY


def _escalate(reason: str, pending: _Pending, reported_invoice_id: str | None) -> None:
    _LOG.error(
        f"{reason}; nothing was granted and Multicard was not told to refund — check this "
        "payment in the Rahmat cabinet and refund or settle it by hand",
        extra={
            "event": "rhmt.poll_paid_unsettled",
            "public_ref": pending.public_ref,
            "rhmt_uuid": pending.rhmt_uuid,
            "intent_state": pending.invoice.intent_state.value,
            "reported_invoice_id": reported_invoice_id,
        },
    )


def _give_up(reason: str, pending: _Pending, reported_invoice_id: str | None) -> None:
    """The final pass ended without a definite answer. The invoice is closed after this, so
    this line is the last thing the poll will ever say about it."""
    _LOG.error(
        f"the rahmat poll stopped asking about an invoice because {reason}; whether the "
        "customer paid is UNKNOWN — check this invoice in the Rahmat cabinet",
        extra={
            "event": "rhmt.poll_gave_up",
            "public_ref": pending.public_ref,
            "rhmt_uuid": pending.rhmt_uuid,
            "intent_state": pending.invoice.intent_state.value,
            "reported_invoice_id": reported_invoice_id,
        },
    )


async def _finish(
    sessions: async_sessionmaker[AsyncSession],
    pending: _Pending,
    *,
    now: datetime,
    success_seen_at: datetime | None,
    counts: Counter[str],
) -> int:
    """Close the invoice on its final pass, or stamp it to the back of the next batch."""
    if pending.final:
        return await _close(sessions, pending, now=now, counts=counts)
    return await _stamp(sessions, pending, now=now, success_seen_at=success_seen_at)


async def _stamp(
    sessions: async_sessionmaker[AsyncSession],
    pending: _Pending,
    *,
    now: datetime,
    success_seen_at: datetime | None,
) -> int:
    """Rotate an invoice to the back of the next batch. Returns the faults it caused (0 or 1)."""
    try:
        async with sessions.begin() as session:
            await stamp_rhmt_checked(
                session, rhmt_uuid=pending.rhmt_uuid, now=now, success_seen_at=success_seen_at
            )
    except Exception as exc:
        _LOG.error(
            "a polled rahmat invoice could not be stamped",
            extra={"event": "rhmt.poll_stamp_failed", "rhmt_uuid": pending.rhmt_uuid},
            exc_info=exc,
        )
        return 1
    return 0


async def _close(
    sessions: async_sessionmaker[AsyncSession],
    pending: _Pending,
    *,
    now: datetime,
    counts: Counter[str],
) -> int:
    """Stop asking about an invoice. Returns the faults it caused (0 or 1)."""
    try:
        async with sessions.begin() as session:
            await close_rhmt_invoice(session, rhmt_uuid=pending.rhmt_uuid, now=now)
    except Exception as exc:
        _LOG.error(
            "a rahmat invoice could not be closed; it is asked about again next run",
            extra={"event": "rhmt.poll_close_failed", "rhmt_uuid": pending.rhmt_uuid},
            exc_info=exc,
        )
        return 1
    counts["closed"] += 1
    return 0


def _summary(counts: Counter[str], *, faults: int, started: float) -> dict[str, Any]:
    return {
        "polled": counts["polled"],
        "settled": counts["settled"],
        "already_settled": counts["already_settled"],
        "not_paid": counts["not_paid"],
        "failed": counts["failed"],
        "retry_later": counts["retry_later"],
        "unresolved": counts["unresolved"],
        "awaiting_confirmation": counts["awaiting_confirmation"],
        "closed": counts["closed"],
        "faults": faults,
        "duration_ms": int((time.monotonic() - started) * 1000),
    }


# ---------------------------------------------------------------------------
# Plumbing
# ---------------------------------------------------------------------------
def _require_container(ctx: Mapping[str, Any]) -> _WorkerContainer:
    container = ctx.get(_CONTAINER_CTX_KEY)
    if not hasattr(container, "settings") or not hasattr(container, "require_session_factory"):
        raise PipelineError(
            "worker context is missing a usable 'container'",
            context={"key": _CONTAINER_CTX_KEY, "found": type(container).__name__},
        )
    return cast("_WorkerContainer", container)


def _build_client(settings: Settings) -> RhmtClient | None:
    """A client built exactly as ``bayram.runtime.container._build_rhmt_provider`` builds the
    bot's — same credential precedence, same base URL — or ``None`` with no real credentials.

    The bot's placeholder fallbacks are deliberately NOT reproduced: a status call made with
    ``placeholder_secret`` can only fail, so "no credentials" is reported as such instead.
    """
    rhmt_settings = build_rhmt_settings()
    credentials = resolve_rhmt_credentials(settings, rhmt_settings)
    if is_placeholder_credential(credentials.application_id) or is_placeholder_credential(
        credentials.secret
    ):
        return None
    return RhmtClient(
        application_id=credentials.application_id,
        secret=credentials.secret,
        base_url=settings.rhmt_checkout_base_url or rhmt_settings.resolved_base_url,
        is_sandbox=settings.rhmt_is_sandbox,
    )


def _notifier(ctx: Mapping[str, Any]) -> NotifyEnqueue | None:
    """The queued "your payment landed" enqueue, or ``None`` with no queue handle.

    ``None`` is survivable by design: the Payme sweep's notification arm re-enqueues every
    settled, unannounced intent, whatever its rail.
    """
    redis = ctx.get(_REDIS_CTX_KEY)
    if redis is None or not hasattr(redis, "enqueue_job"):
        return None
    return QueuedNotifier(redis)
