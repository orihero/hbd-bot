"""``CheckoutService.start``: charge, then fulfil — or hand back a link and grant nothing.

WEB_AND_MINI_APP_BUILD_PLAN §4.1 (R1 item 3). The purchase sequence that used to live inline
in the bot's ``handlers.checkout._settle``, lifted out so the Telegram buttons and the
web/Mini App ``/api/checkout`` run the same steps in the same order. Like
``OrderingService.confirm``, the service DECIDES and never talks to a customer: every path
ends in a :data:`CheckoutOutcome`, and the surface turns that into its own screen — the bot
into the very messages, logs and redraws it produced before this module existed.

**What stays in the surface, and why.** The three replay guards — the settled ``update_id``
list, the double-tap window and the per-scope counter — are Telegram facts kept in FSM data,
so they remain a bot adapter. The service takes a key that is already minted
(:mod:`bayram.app.checkout.keys`) and never reads a counter. A surface runs its own guards
BEFORE calling :meth:`CheckoutService.start`, and records its own markers after.

The order is load-bearing:

1. :meth:`CheckoutService.unavailable` — a deployment that cannot sell, or a named rail this
   deployment does not wire. Pure; a surface that must refuse BEFORE its own guards (the bot
   does) calls it first, and :meth:`start` checks it again so no caller can skip it;
2. the render marker (``ordering.ids.resumable_order_id``) — only when a draft is given;
3. ``checkout.charge`` — the first and only await before the answer is known;
4. on a PAID answer only, the fulfiller (``fulfil_single`` / ``start_plan``), under the SAME
   key, so a retry lands on the same unique index.

An unpaid answer with a link is a payment that has STARTED (:class:`PaymentStarted`), never a
failure, and never reaches the fulfiller — reaching it would give away a song for every
abandoned checkout.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from bayram.app.catalog.pricing import Pricing, effective_price
from bayram.app.checkout.return_urls import SaleChannel, return_url_resolver
from bayram.app.drafts.model import WizardDraft
from bayram.app.identity import Account
from bayram.app.ordering.ids import resumable_order_id
from bayram.checkout import (
    CheckoutProvider,
    PlanState,
    Product,
    Purchase,
    PurchaseFulfiller,
    PurchaseRequest,
)
from bayram.contracts import Err
from bayram.entitlements import CreditBalance
from bayram.errors import BayramError

__all__ = [
    "ChargeRefused",
    "CheckoutOutcome",
    "CheckoutService",
    "CheckoutUnavailable",
    "FulfilmentFailed",
    "NameVideoOutcome",
    "NowhereToPay",
    "PaidInline",
    "PaymentStarted",
    "PlanStarted",
    "SingleFulfilled",
]


# ---------------------------------------------------------------------------
# Outcomes
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class CheckoutUnavailable:
    """Nothing was charged: this deployment cannot sell, or does not wire the named rail.

    ``cannot_sell`` — no fulfiller or no pricing (a stale button on a deployment that stopped
    selling). ``rail_not_wired`` — a named-rail button pressed after a restart that dropped
    that rail; a bare provider would ignore ``preferred_provider`` and open a payment on a
    rail the customer never chose, so it is refused before anything is charged.
    ``not_for_sale`` — the operator switched the single song off for sale in the admin panel
    (``Pricing.is_single_sold``, DECISIONS.md D34); a surface words it as ``cannot_sell``.
    """

    reason: Literal["cannot_sell", "rail_not_wired", "not_for_sale"]


@dataclass(frozen=True, slots=True)
class ChargeRefused:
    """The rail answered ``Err`` — paused, unreachable, declined. ``error`` says which."""

    error: BayramError


@dataclass(frozen=True, slots=True)
class PaymentStarted:
    """A redirect rail OPENED a payment. Nothing is granted; send the customer to the link."""

    purchase: Purchase
    checkout_url: str
    amount_minor: int
    #: Whether the intent carries a render marker (D17 auto-render). Whether, never which:
    #: the marker is a fingerprint of the customer's own words.
    has_resume_marker: bool


@dataclass(frozen=True, slots=True)
class NowhereToPay:
    """Unpaid and no link. An inline decline — or, on a redirect rail, a defect in the rail."""

    purchase: Purchase


@dataclass(frozen=True, slots=True)
class FulfilmentFailed:
    """The rail said PAID and the grant could not be written. Money moved; say so honestly.

    A retry with the SAME key is the remedy, so a surface must not advance its counter.
    """

    purchase: Purchase
    error: BayramError


@dataclass(frozen=True, slots=True)
class SingleFulfilled:
    """One paid song, granted. ``balance`` is the account after the grant."""

    purchase: Purchase
    balance: CreditBalance


@dataclass(frozen=True, slots=True)
class PlanStarted:
    """The plan, opened (or the running one returned unchanged by the fulfiller)."""

    purchase: Purchase
    plan: PlanState


@dataclass(frozen=True, slots=True)
class PaidInline:
    """An INLINE rail (the stub) answered paid for a name video. Nothing was fulfilled here:
    the caller settles the purchase row and starts the video (NEW_YEAR_NAME_VIDEO_SPEC §10.6)."""

    purchase: Purchase


type NameVideoOutcome = (
    CheckoutUnavailable | ChargeRefused | PaymentStarted | NowhereToPay | PaidInline
)


type CheckoutOutcome = (
    CheckoutUnavailable
    | ChargeRefused
    | PaymentStarted
    | NowhereToPay
    | FulfilmentFailed
    | SingleFulfilled
    | PlanStarted
)


# ---------------------------------------------------------------------------
# Service
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class CheckoutService:
    """The purchase sequence, over three ports and the deployment's price list.

    Cheap to build — the bot builds one per press from ``BotDeps`` — and stateless.
    ``purchases`` or ``pricing`` being ``None`` is how a deployment says it does not sell.
    """

    checkout: CheckoutProvider
    purchases: PurchaseFulfiller | None
    pricing: Pricing | None
    #: The rails this deployment wired (``bayram.checkout_rails.wired_rails``).
    wired_rails: tuple[str, ...] = ()

    def unavailable(
        self, rail: str | None, product: Product | None = None
    ) -> CheckoutUnavailable | None:
        """Why nothing may be charged here, or ``None``. Pure; awaits nothing.

        ``product`` is checked against the sale switch only when given: ``None`` asks about
        the deployment and the rail alone, which is what a caller that has not decided the
        product yet can ask.
        """
        if self.purchases is None or self.pricing is None:
            return CheckoutUnavailable("cannot_sell")
        if rail is not None and rail not in self.wired_rails:
            return CheckoutUnavailable("rail_not_wired")
        if product is Product.SINGLE and not self.pricing.is_single_sold:
            return CheckoutUnavailable("not_for_sale")
        return None

    async def start(
        self,
        account: Account,
        product: Product,
        draft: WizardDraft | None,
        rail: str | None,
        idem_key: str,
        channel: SaleChannel = SaleChannel.BOT,
        web_draft_id: UUID | None = None,
    ) -> CheckoutOutcome:
        """Charge ``product`` for ``account`` under ``idem_key`` on ``rail`` (``None`` = default).

        ``draft`` is the wizard answers this money is for, when there are any: it becomes the
        intent's render marker (D17) through the very gates the Confirm press runs, so a
        payment never records a render the 🎬 button would refuse. ``None`` — a purchase from
        ``/balance``, or one not attached to a draft — records no marker, and that omission is
        the decision (see the bot's ``_buy_from_balance``).

        ``channel`` decides where a redirect rail sends the payer afterwards
        (WEB_AND_MINI_APP_BUILD_PLAN §4.2 item 1). The URL is derived server-side from the
        channel and the intent's own ``public_ref`` (:mod:`bayram.app.checkout.return_urls`);
        this method takes no URL, so no client string can ever become one. The bot's default
        puts nothing on the request, which keeps its return URL exactly as it was.

        ``channel`` and ``web_draft_id`` are also recorded on the intent, so the settlement
        renders a web or Mini App order into the buyer's library from that draft
        (WEB_AND_MINI_APP_BUILD_PLAN §4.2 item 3). The bot passes neither.
        """
        refusal = self.unavailable(rail, product)
        if refusal is not None:
            return refusal
        if product is Product.NAMEVIDEO:
            # Not a song: it has no credit to grant and is sold by :meth:`start_namevideo`.
            return CheckoutUnavailable("cannot_sell")
        # ``unavailable`` returned None, so both are set; spelled out for the type checker.
        store, pricing = self.purchases, self.pricing
        assert store is not None and pricing is not None
        user_id = account.telegram_user_id
        resume = None if draft is None else resumable_order_id(user_id, draft)
        # The ONE point a price becomes money: ``pricing`` is the live catalogue the caller
        # read at press time (``AppServices.live_pricing``), and the rail opens the intent at
        # this amount and charges the INTENT from then on (DECISIONS.md D34).
        amount = effective_price(pricing, product)
        charged = await self.checkout.charge(
            PurchaseRequest(
                telegram_user_id=user_id,
                product=product,
                amount_minor=amount,
                currency=pricing.currency,
                idempotency_key=idem_key,
                preferred_provider=rail,
                # Meaningful only to a REDIRECT rail: which render this money buys, so the
                # settlement in another process can start it. An inline rail ignores it.
                resume_order_id=resume,
                return_url=return_url_resolver(channel),
                channel=SaleChannel(channel),
                web_draft_id=web_draft_id,
            )
        )
        if isinstance(charged, Err):
            return ChargeRefused(charged.error)
        purchase = charged.value
        if not purchase.is_paid and purchase.checkout_url is not None:
            return PaymentStarted(
                purchase=purchase,
                checkout_url=purchase.checkout_url,
                # The INTENT's amount, never ``amount`` above. ``open_intent`` is
                # insert-or-ignore on the idempotency key, so a replayed press after an
                # operator changed the price gets the ORIGINAL intent back at the amount it was
                # opened at — and that is what the rail's page will collect. Quoting the fresh
                # price here would put one number on the link screen and charge another.
                amount_minor=purchase.amount_minor,
                has_resume_marker=resume is not None,
            )
        if not purchase.is_paid:
            return NowhereToPay(purchase)
        if product is Product.SINGLE:
            single = await store.fulfil_single(
                telegram_user_id=user_id, purchase=purchase, idempotency_key=idem_key
            )
            if isinstance(single, Err):
                return FulfilmentFailed(purchase, single.error)
            return SingleFulfilled(purchase, single.value)
        plan = await store.start_plan(
            telegram_user_id=user_id,
            purchase=purchase,
            songs=pricing.plan_songs,
            days=pricing.plan_days,
            idempotency_key=idem_key,
        )
        if isinstance(plan, Err):
            return FulfilmentFailed(purchase, plan.error)
        return PlanStarted(purchase, plan.value)

    async def start_namevideo(
        self,
        account: Account,
        *,
        amount_minor: int,
        rail: str | None,
        idem_key: str,
        channel: SaleChannel = SaleChannel.BOT,
    ) -> NameVideoOutcome:
        """Charge one extra name video (NEW_YEAR_NAME_VIDEO_SPEC §10.1). **Charge only.**

        The same rails, the same refusals and the same link as a song, and no fulfiller: a
        name video is not a credit. The amount is the purchase row's, quoted when the offer was
        made; the key is ``namevideo:{purchase_id}[:{rail}]``. A redirect rail answers
        :class:`PaymentStarted` (the settlement marks the purchase paid in the rail's process);
        an inline rail (the stub) answers :class:`PaidInline` and the CALLER settles the row.
        """
        refusal = self.unavailable(rail)
        if refusal is not None:
            return refusal
        pricing = self.pricing
        assert pricing is not None
        charged = await self.checkout.charge(
            PurchaseRequest(
                telegram_user_id=account.telegram_user_id,
                product=Product.NAMEVIDEO,
                amount_minor=amount_minor,
                currency=pricing.currency,
                idempotency_key=idem_key,
                preferred_provider=rail,
                return_url=return_url_resolver(channel),
                channel=SaleChannel(channel),
            )
        )
        if isinstance(charged, Err):
            return ChargeRefused(charged.error)
        purchase = charged.value
        if not purchase.is_paid and purchase.checkout_url is not None:
            return PaymentStarted(
                purchase=purchase,
                checkout_url=purchase.checkout_url,
                amount_minor=purchase.amount_minor,
                has_resume_marker=False,
            )
        if not purchase.is_paid:
            return NowhereToPay(purchase)
        return PaidInline(purchase)
