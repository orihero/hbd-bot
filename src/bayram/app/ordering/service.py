"""``OrderingService.confirm``: the gates, then the progress frame, then the queue.

WEB_AND_MINI_APP_BUILD_PLAN §4.1, R1 item 2. The sequence that used to live inline in the
bot's Confirm handler, lifted out so the Telegram button and the web/Mini App submit run the
same steps in the same order. The service decides; it never talks to a customer. Every path
ends in a :data:`ConfirmOutcome` value, and the surface turns that into its own screen — the
bot into the very messages it sent before this module existed.

The order is load-bearing and must not change:

1. the draft gates (pure);
2. the order is built, its id DERIVED from the draft (``ids.order_id_for``), so a second tap
   that slips past a surface's own guard produces the same id and the queue refuses it;
3. the entitlement gate, then the second meter read (both read-only, see ``gates``);
4. ``payment.authorize``. **On a deployment with no meter, or that does not sell, this is the
   FIRST await of the whole call** — the bot's double-tap tests park a tap on it — so nothing
   that suspends may ever be inserted ahead of it;
5. the progress frame, through the :class:`ProgressTarget` port, BEFORE the submit, so the
   worker's events land in something that already exists instead of racing to create it;
6. the submit.

Nothing past step 3 can un-spend what a gate let through, and nothing needs to: the gates are
reads, and none of the early returns after them has created an ``orders`` row or a job.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol, runtime_checkable

from bayram.app.catalog.pricing import Pricing
from bayram.app.drafts.model import WizardDraft
from bayram.app.identity import Account
from bayram.app.ordering.gates import (
    BalanceReader,
    DraftIncomplete,
    DraftNeedsLyric,
    SecondLine,
    check_draft,
    entitlement_refusal,
    meter_unreadable,
    second_line,
)
from bayram.app.ordering.ids import order_id_for
from bayram.contracts import (
    Brief,
    Err,
    Language,
    Order,
    OrderState,
    PaymentProvider,
    Result,
    SaleChannel,
)
from bayram.errors import BayramError
from bayram.logging import current_correlation_id, get_logger, new_correlation_id

__all__ = [
    "ConfirmOutcome",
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
    "build_order",
]

_LOG = get_logger(__name__)


# ---------------------------------------------------------------------------
# Ports
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class ProgressAddress:
    """Where the worker's progress events for this order will be written.

    Telegram-shaped today — a chat and a message in it — because the render job still takes
    ``(chat_id, progress_message_id)`` (WEB_AND_MINI_APP_BUILD_PLAN §4.3 generalises it).
    """

    chat_id: int
    message_id: int


@runtime_checkable
class ProgressTarget(Protocol):
    """Creates the first progress frame for an order about to be queued.

    The bot's implementation edits the Confirm message into the frame (or posts a fresh one
    when it cannot), exactly as the handler did before. ``None`` means no frame could be
    created; the order is then NOT queued, because a job whose progress has nowhere to go
    would report into nothing.
    """

    async def start(
        self, *, language: Language, recipient_name: str | None
    ) -> ProgressAddress | None: ...


@runtime_checkable
class OrderQueue(Protocol):
    """Hands an authorised order to the job queue. ``bayram.bot.ports.OrderSubmitter``'s shape."""

    async def submit(
        self, order: Order, *, chat_id: int, progress_message_id: int
    ) -> Result[str]: ...


# ---------------------------------------------------------------------------
# Outcomes
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class Refused:
    """The entitlement gate said no: blocked, a render in flight, out of credits, or (on a
    selling deployment) a meter nobody could read. ``error`` says which."""

    order: Order
    error: BayramError


@dataclass(frozen=True, slots=True)
class Paywalled:
    """The account cannot afford this render on a selling deployment; show the price."""

    order: Order


@dataclass(frozen=True, slots=True)
class MeterUnreadable:
    """The second meter read failed on a selling deployment. Retryable; say so."""

    order: Order
    error: BayramError


@dataclass(frozen=True, slots=True)
class PaymentFailed:
    """``payment.authorize`` returned an error."""

    error: BayramError


@dataclass(frozen=True, slots=True)
class PaymentDeclined:
    """``payment.authorize`` answered, and the answer was no."""

    provider: str


@dataclass(frozen=True, slots=True)
class NoProgressTarget:
    """No progress frame could be created, so nothing was queued."""


@dataclass(frozen=True, slots=True)
class QueueFailed:
    """The progress frame exists, but the submit failed."""

    error: BayramError
    progress: ProgressAddress


@dataclass(frozen=True, slots=True)
class Queued:
    """The order is with the queue. ``order`` is in ``AUTHORIZED``."""

    order: Order
    job_id: str
    progress: ProgressAddress


type ConfirmOutcome = (
    DraftIncomplete
    | DraftNeedsLyric
    | Refused
    | Paywalled
    | MeterUnreadable
    | PaymentFailed
    | PaymentDeclined
    | NoProgressTarget
    | QueueFailed
    | Queued
)


def build_order(
    account: Account,
    draft: WizardDraft,
    brief: Brief,
    *,
    now: datetime,
    channel: SaleChannel = SaleChannel.BOT,
) -> Order:
    """The order a confirm press stands for, in ``DRAFT``, its id derived from the draft.

    ``channel`` is the surface the press was made on. The bot's default matters to the
    repository: only a BOT order marks its buyer as having a bot chat (and so as a broadcast
    recipient), so a web or Mini App order must say which it is.
    """
    return Order(
        id=order_id_for(account.telegram_user_id, draft),
        telegram_user_id=account.telegram_user_id,
        brief=brief,
        state=OrderState.DRAFT,
        correlation_id=current_correlation_id() or new_correlation_id(),
        created_at=now,
        updated_at=now,
        channel=channel,
    )


# ---------------------------------------------------------------------------
# The service
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class OrderingService:
    """Confirms an order: gates, payment authorisation, progress frame, queue.

    ``meter`` ``None`` means no entitlement meter is wired. ``sells`` is
    :func:`~bayram.app.ordering.gates.deployment_sells` for this deployment, and ``pricing``
    and ``wired_rails`` are what its checkout offer is built from; together they decide the
    fail-closed meter reads and the paywall second line.

    ``payment`` authorises a RENDER (per order), which is a different question from buying
    credits; ``amount_minor``/``currency`` are what it is quoted.
    """

    settings: object
    queue: OrderQueue
    payment: PaymentProvider
    clock: Callable[[], datetime]
    amount_minor: int
    currency: str
    meter: BalanceReader | None = None
    sells: bool = False
    pricing: Pricing | None = None
    wired_rails: tuple[str, ...] = ()

    async def confirm(
        self,
        account: Account,
        draft: WizardDraft,
        progress_target: ProgressTarget,
        *,
        channel: SaleChannel = SaleChannel.BOT,
    ) -> ConfirmOutcome:
        """Run the whole sequence (see the module docstring) and say how it ended.

        ``channel`` is recorded on the order (:func:`build_order`); the bot leaves the default.
        """
        checked = check_draft(draft)
        if isinstance(checked, DraftIncomplete | DraftNeedsLyric):
            return checked
        brief = checked.brief
        order = build_order(account, draft, brief, now=self.clock(), channel=channel)

        refusal = await entitlement_refusal(
            self.meter, order, sells=self.sells, settings=self.settings, clock=self.clock
        )
        if refusal is not None:
            return Refused(order, refusal)
        line = await second_line(
            self.meter, order, sells=self.sells, pricing=self.pricing, wired_rails=self.wired_rails
        )
        if line is SecondLine.PAYWALL:
            return Paywalled(order)
        if line is SecondLine.UNREADABLE:
            return MeterUnreadable(order, meter_unreadable(order))

        # The first await on a deployment with no meter or that does not sell. See above.
        authorization = await self.payment.authorize(
            order_id=order.id,
            amount_minor=self.amount_minor,
            currency=self.currency,
            telegram_user_id=order.telegram_user_id,
        )
        if isinstance(authorization, Err):
            _LOG.error("payment authorisation failed", extra=authorization.error.to_log_dict())
            return PaymentFailed(authorization.error)
        if not authorization.value.is_authorized:
            _LOG.info(
                "payment declined",
                extra={"order_id": str(order.id), "provider": authorization.value.provider},
            )
            return PaymentDeclined(authorization.value.provider)

        progress = await progress_target.start(
            language=account.ui_language,
            recipient_name=None if brief.recipient is None else brief.recipient.display,
        )
        if progress is None:
            return NoProgressTarget()

        authorized = order.with_state(OrderState.AUTHORIZED, now=self.clock())
        submitted = await self.queue.submit(
            authorized, chat_id=progress.chat_id, progress_message_id=progress.message_id
        )
        if isinstance(submitted, Err):
            _LOG.error("order could not be queued", extra=submitted.error.to_log_dict())
            return QueueFailed(submitted.error, progress)
        _LOG.info(
            "order queued",
            extra={
                "order_id": str(authorized.id),
                "job_id": submitted.value,
                "chat_id": progress.chat_id,
                "progress_message_id": progress.message_id,
            },
        )
        return Queued(authorized, submitted.value, progress)
