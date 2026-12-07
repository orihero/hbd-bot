"""The submit gates: everything that must say yes before a render is handed to the queue.

Moved out of the bot's Confirm handler (WEB_AND_MINI_APP_BUILD_PLAN §4.1, R1 item 2) so the
Telegram Confirm button and the web/Mini App submit apply one set of rules. The bot module
keeps its old private names as aliases of these.

Three kinds of gate, in the order :class:`~bayram.app.ordering.service.OrderingService`
applies them:

1. **The draft** (:func:`check_draft`) — pure. Incomplete answers, or no approved lyric.
2. **The entitlement meter** (:func:`entitlement_refusal`, then :func:`second_line`) — READ-ONLY
   by construction: the only call either makes is ``balance_for``, the one method on
   :class:`~bayram.entitlements.EntitlementStore` that does not write. The single debit lives
   in the worker, the only process whose terminal paths can refund it, so no failure on this
   side of the seam can consume a credit.
3. **The payment gate** — ``PaymentProvider.authorize``, called by the service itself.

**On a deployment that SELLS, both reads of the meter fail CLOSED.** The shipped configuration
leaves ``credits_enforced`` false, so the worker covers a shortfall rather than refusing it,
and this read is then the only thing between an unreadable database and a paid song given
away. A customer who meets that failure is told the service is temporarily unavailable
(:func:`meter_unreadable`, a ``StorageError``) — never that they are out of songs, which would
be a claim about a number nobody could read. A deployment that sells nothing keeps the old
fail-open, because there the worker gate really is the defence and nothing has been paid for.

**Neither meter read awaits anything on a deployment with no meter, or that does not sell.**
That is load-bearing, not tidiness: the bot's double-tap tests park the first of two taps on
``payment.authorize`` and feed the second while it waits, so an await ahead of it would move
the suspension point they measure and quietly stop them testing a double tap at all.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Protocol
from uuid import UUID

from bayram.app.catalog.catalog import RENDER_COST, build_offer
from bayram.app.catalog.pricing import Pricing
from bayram.contracts import Brief, Err, Order, Result
from bayram.entitlements import (
    CreditBalance,
    EntitlementError,
    EntitlementPolicy,
    InsufficientCreditsError,
    TooManyOrdersInFlightError,
    period_index_for,
    period_start,
    resolve_entitlement_policy,
)
from bayram.errors import BayramError, StorageError
from bayram.logging import get_logger

if TYPE_CHECKING:
    from bayram.app.drafts.model import WizardDraft

__all__ = [
    "RENDER_COST",
    "BalanceReader",
    "DraftCheck",
    "DraftIncomplete",
    "DraftNeedsLyric",
    "DraftReady",
    "SecondLine",
    "check_draft",
    "deployment_sells",
    "entitlement_refusal",
    "insufficient_credits",
    "meter_unreadable",
    "refusal_for",
    "second_line",
]

_LOG = get_logger(__name__)


class BalanceReader(Protocol):
    """The read half of :class:`~bayram.entitlements.EntitlementStore` — all a gate may hold."""

    async def balance_for(
        self, telegram_user_id: int, *, exclude_order_id: UUID | None = None
    ) -> Result[CreditBalance]: ...


# ---------------------------------------------------------------------------
# 1. The draft
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class DraftReady:
    """Every answer is in and a lyric was approved; ``brief`` is what will be rendered."""

    brief: Brief


@dataclass(frozen=True, slots=True)
class DraftIncomplete:
    """A required answer is missing. ``error`` is ``to_brief()``'s, ready to be shown."""

    error: BayramError


@dataclass(frozen=True, slots=True)
class DraftNeedsLyric:
    """Every answer is in but no lyric was approved. Show the lyric preview, never queue.

    ``REQUIRED_ANSWERS`` deliberately excludes the lyric, so ``to_brief()`` succeeds without
    one — and a session parked on the Confirm screen by an older build can arrive here with
    ``lyrics=None``. Queueing it would hand the worker a brief to write from and deliver a
    song nobody approved, with no error to show for it.
    """


type DraftCheck = DraftReady | DraftIncomplete | DraftNeedsLyric


def check_draft(draft: WizardDraft) -> DraftCheck:
    """The two draft gates, in Confirm's order: completeness first, then the approved lyric."""
    brief = draft.to_brief()
    if isinstance(brief, Err):
        return DraftIncomplete(brief.error)
    if draft.lyrics is None:
        return DraftNeedsLyric()
    return DraftReady(brief.value)


# ---------------------------------------------------------------------------
# 2. The entitlement meter
# ---------------------------------------------------------------------------
def deployment_sells(*, purchases: object | None, pricing: Pricing | None) -> bool:
    """Does this deployment take money for a render? The one test both meter reads branch on.

    Written once because the two reads must never disagree: a build where the first thought
    it was selling and the second did not would fail closed on one and open on the next. It
    mirrors ``build_offer``'s first condition — both ports, not either.
    """
    return purchases is not None and pricing is not None


def meter_unreadable(order: Order) -> StorageError:
    """The refusal an unreadable meter earns on a SELLING deployment.

    A ``StorageError`` deliberately, so a surface renders its generic "something went wrong
    on our side, please try again" copy. Every ``EntitlementError`` says something about the
    ACCOUNT ("you have used every song", "you are blocked"), and saying any of them here
    would be a claim about a balance nobody could read.
    """
    return StorageError(
        "the entitlement meter could not be read on a selling deployment",
        context={"order_id": str(order.id), "telegram_user_id": order.telegram_user_id},
    )


def refusal_for(
    state: CreditBalance, *, settings: object, now: datetime
) -> EntitlementError | None:
    """Which refusal this account has earned, if any. Pure — no I/O, no clock of its own.

    The order of the three is the order of severity, and only the last is behind a flag. A
    block and the in-flight cap refuse ABUSE and always enforce; the balance check refuses a
    paying-intent CUSTOMER, so it stays dark until ``BAYRAM_CREDITS_ENFORCED=true``.

    That flag is read off the RESOLVED policy rather than off ``Settings`` directly, so this
    gate and ``bayram.db.credits.charge`` consult the same field, filled in one place.
    """
    policy = resolve_entitlement_policy(settings)
    if state.is_blocked:
        return EntitlementError(
            "a blocked account reached the confirm screen",
            context={"telegram_user_id": state.telegram_user_id},
        )
    if state.in_flight >= policy.max_orders_in_flight:
        return TooManyOrdersInFlightError(
            "the account already has an unsettled render",
            context={"in_flight": state.in_flight, "limit": policy.max_orders_in_flight},
        )
    if policy.is_balance_enforced and state.credits < RENDER_COST:
        return insufficient_credits(state, policy=policy, now=now)
    return None


def insufficient_credits(
    state: CreditBalance, *, policy: EntitlementPolicy, now: datetime
) -> InsufficientCreditsError:
    """The out-of-credits refusal, carrying the date that makes it actionable.

    The allowance is ROLLING and anchored to a fixed epoch (see
    :func:`bayram.entitlements.period_index_for`), so the next one opens at the start of the
    window after the one ``now`` falls in. A plain ``YYYY-MM-DD`` date, not the instant: the
    window opens at midnight UTC and is only ever accurate to the day.
    """
    index = period_index_for(now, period_days=policy.allowance_period_days)
    opens = period_start(index + 1, period_days=policy.allowance_period_days)
    return InsufficientCreditsError(
        "the account cannot afford this render",
        context={
            "balance": state.credits,
            "needed": RENDER_COST,
            "next_grant_at": opens.date().isoformat(),
        },
    )


async def entitlement_refusal(
    meter: BalanceReader | None,
    order: Order,
    *,
    sells: bool,
    settings: object,
    clock: Callable[[], datetime],
) -> BayramError | None:
    """Read the meter and decide. **This gate writes nothing**, and that is its whole point.

    ``exclude_order_id`` leaves this order out of the in-flight count, so a customer who
    re-confirms the same draft after a queue failure is never refused by their own debit.

    A failed read fails CLOSED on a selling deployment (:func:`meter_unreadable`) and OPEN on
    one that sells nothing; see the module docstring. ``meter`` ``None`` means no meter is
    wired at all and returns without awaiting anything. ``clock`` is read only once the
    balance is in hand, so the refusal's date is taken after the read it describes.
    """
    if meter is None:
        return None
    balance = await meter.balance_for(order.telegram_user_id, exclude_order_id=order.id)
    if isinstance(balance, Err):
        _LOG.error("the entitlement meter could not be read", extra=balance.error.to_log_dict())
        return meter_unreadable(order) if sells else None
    return refusal_for(balance.value, settings=settings, now=clock())


class SecondLine(StrEnum):
    """What the second read of the meter decided. Three answers, three different screens.

    A tri-state rather than a boolean, because "not paywalled" and "we could not tell" used
    to be the same ``False`` and that collapse let a render through on an account with no
    credits when the second read failed.
    """

    #: Nothing here refuses the order; go on to the payment gate.
    ALLOW = "allow"
    #: The account cannot afford this render. Redraw the screen wearing the paywall.
    PAYWALL = "paywall"
    #: The meter could not be read at all on a deployment that sells. Refuse and say why.
    UNREADABLE = "unreadable"


async def second_line(
    meter: BalanceReader | None,
    order: Order,
    *,
    sells: bool,
    pricing: Pricing | None,
    wired_rails: tuple[str, ...] = (),
) -> SecondLine:
    """Would the submit screen be drawn as a CHECKOUT right now? A read; writes nothing.

    The second line of the "no render is queued unpaid" defence. The first is structural —
    the paywall face carries no Record button at all. This one covers a screen that was drawn
    before the last credit was spent and is still being pressed.

    **It short-circuits before awaiting anything when the deployment does not sell** (see the
    module docstring on the double-tap tests). It reads the meter a second time, after
    :func:`entitlement_refusal`, a cost paid only on a selling deployment. A failed read is
    UNREADABLE and not ALLOW: two reads are two chances to fail, and both stop the order.

    ``pricing`` and ``wired_rails`` feed ``build_offer``; only ``is_paywalled`` is consulted,
    and that depends on the balance alone. No rail switch is read here.
    """
    if not sells or meter is None:
        return SecondLine.ALLOW
    balance = await meter.balance_for(order.telegram_user_id, exclude_order_id=order.id)
    if isinstance(balance, Err):
        _LOG.error("the entitlement meter could not be re-read", extra=balance.error.to_log_dict())
        return SecondLine.UNREADABLE
    offer = build_offer(balance, pricing, wired_rails=wired_rails)
    if offer is not None and offer.is_paywalled:
        return SecondLine.PAYWALL
    return SecondLine.ALLOW
