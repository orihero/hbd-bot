"""``AppServices``: the domain ports every selling surface holds, and the services built on them.

WEB_AND_MINI_APP_BUILD_PLAN §4.5 (R5). The application layer's services (§4.1) are cheap,
stateless dataclasses over a handful of ports: the render gate, the credit meter, the lyric
budget, the profile store, the checkout rail and the purchase ledger. Before this bundle each
surface picked those ports off its own container one keyword at a time — the bot through
``BotDeps`` — and a second surface would have repeated the picking and, sooner or later,
picked differently. ``AppServices`` is that set of ports held once, built from
:func:`bayram.runtime.container.build_container`'s container
(:meth:`bayram.runtime.container.AppContainer.services`), and the four builders below are the
ONE place each service is assembled from them.

What is NOT here, on purpose: the things that belong to a channel rather than to the domain.
The queue an order is submitted to, the lyric writer, the clock and the budget-gap policy (the
bot fails OPEN, the web fails CLOSED) are passed to the builders by the surface that owns them,
and the ticket eraser is the bot's alone today.

Channel-neutral like the rest of :mod:`bayram.app`: no ``aiogram``, no ``fastapi``, nothing
under ``bayram.bot`` (``tests/test_app/test_import_boundary.py``).
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING

from bayram.app.catalog.pricing import Pricing
from bayram.app.checkout.service import CheckoutService
from bayram.app.erasure import ErasureArm, ErasurePorts, SupportTicketEraser
from bayram.app.lyrics.service import MAX_LYRIC_WRITES, BudgetGapPolicy, LyricService, LyricWriter
from bayram.app.ordering.gates import deployment_sells
from bayram.app.ordering.service import OrderingService, OrderQueue
from bayram.cards.ports import CardBudgetStore, NewYearCardRepo
from bayram.cards.text import CardTextModerator
from bayram.checkout import CheckoutProvider, PaymentIntentOpener, PurchaseFulfiller
from bayram.config import DomainSettings
from bayram.contracts import PaymentProvider
from bayram.entitlements import EntitlementStore
from bayram.lyric_budget import LyricBudgetStore
from bayram.namevideo.offer import OfferReader
from bayram.namevideo.ports import NameVideoPurchaseStore, NameVideoRepo, VideoBudgetStore
from bayram.user_profiles import UserProfileStore

if TYPE_CHECKING:
    from bayram.commerce.reader import CommerceSettingsReader

__all__ = ["AppServices"]


@dataclass(frozen=True, slots=True)
class AppServices:
    """The domain half of a surface's dependencies. Immutable; construction does no I/O.

    ``payment`` authorises a RENDER and is the plain no-op provider on every surface that is
    not the worker — the credit-gated decorator is the worker's alone, because only the worker
    may DEBIT (see ``bayram.bot.deps.BotDeps.entitlements``). ``amount_minor``/``currency`` are
    what that gate is quoted; ``pricing`` is what a checkout quotes. ``None`` on ``purchases``
    or ``pricing`` means "this deployment does not sell".
    """

    settings: DomainSettings
    payment: PaymentProvider
    checkout: CheckoutProvider
    amount_minor: int
    currency: str
    pricing: Pricing | None = None
    credits: EntitlementStore | None = None
    lyric_budget: LyricBudgetStore | None = None
    profiles: UserProfileStore | None = None
    purchases: PurchaseFulfiller | None = None
    intents: PaymentIntentOpener | None = None
    #: The rails this deployment wired, in routing order (``bayram.checkout_rails.wired_rails``).
    checkout_rails: tuple[str, ...] = ()
    #: The owner's per-rail sale switch (``bayram.runtime.flags.rail_switch_reader``).
    rail_enabled: Callable[[str], Awaitable[bool]] | None = None
    #: The New Year cards ports (NEW_YEAR_CARDS_SPEC §2.8, §4.8). The surface adds its own
    #: queue and clock to build ``bayram.cards.service.CardPorts``; ``None`` means unwired and
    #: the surface answers "cards unavailable".
    newyear_repo: NewYearCardRepo | None = None
    newyear_budget: CardBudgetStore | None = None
    newyear_moderator: CardTextModerator | None = None
    #: The New Year name-video ports (NEW_YEAR_NAME_VIDEO_SPEC §2.8, §4.8). The surface adds
    #: its own queue, clock and the cards' moderator to build ``VideoPorts``; ``None`` means
    #: unwired and the surface keeps the feature invisible.
    namevideo_repo: NameVideoRepo | None = None
    namevideo_budget: VideoBudgetStore | None = None
    namevideo_offer: OfferReader | None = None
    #: The paid-extra purchases (NEW_YEAR_NAME_VIDEO_SPEC §10.2); ``None``: extras unwired.
    namevideo_purchases: NameVideoPurchaseStore | None = None
    #: The operator's live commerce settings behind this process's TTL cache
    #: (``DECISIONS.md D34``). ``None`` prices every press from the boot-time ``pricing``.
    commerce: CommerceSettingsReader | None = None

    @property
    def sells(self) -> bool:
        """``app.ordering.gates.deployment_sells`` — both ports, not either."""
        return deployment_sells(purchases=self.purchases, pricing=self.pricing)

    async def live_pricing(self) -> Pricing | None:
        """The catalogue a press is quoted RIGHT NOW, or ``None`` when this deployment cannot sell.

        Read once per request by every surface that draws a price or takes money — the bot's
        paywall and ``/balance``, its checkout press, the web catalogue and checkout, the
        worker's web-song gate — so an operator's price change reaches all of them within the
        reader's TTL and no restart (``DECISIONS.md D34``). ``None`` exactly when
        :attr:`sells` is False, so it never turns a non-selling deployment into a selling one.

        With no reader wired it is the boot-time ``pricing``, byte for byte. The reader never
        raises: an unreadable store is its last good snapshot, then env — never a price of 0.
        """
        if not self.sells:
            return None
        if self.commerce is None:
            return self.pricing
        return Pricing.from_commerce(self.settings, await self.commerce.current())

    def ordering(
        self,
        *,
        queue: OrderQueue,
        clock: Callable[[], datetime],
        pricing: Pricing | None = None,
    ) -> OrderingService:
        """The ordering service over these ports and the surface's own queue and clock.

        ``pricing`` is passed only when the deployment can grant a purchase, mirroring
        ``build_offer``: a price list with nothing to fulfil it draws no paywall.

        ``pricing`` given is the LIVE catalogue (:meth:`live_pricing`); ``None`` falls back to
        the boot-time one. The two agree on ``None``: ``live_pricing`` answers ``None`` only
        on a deployment that does not sell, where the boot-time price is not passed either.
        """
        catalogue = self.pricing if pricing is None else pricing
        return OrderingService(
            settings=self.settings,
            queue=queue,
            payment=self.payment,
            clock=clock,
            amount_minor=self.amount_minor,
            currency=self.currency,
            meter=self.credits,
            sells=self.sells,
            pricing=catalogue if self.purchases is not None else None,
            wired_rails=self.checkout_rails,
        )

    def checkout_service(self, *, pricing: Pricing | None = None) -> CheckoutService:
        """The purchase sequence over this deployment's rail, ledger and price list.

        ``pricing`` is the LIVE catalogue read at press time (:meth:`live_pricing`), which is
        the price the payment intent is opened at; ``None`` falls back to the boot-time one,
        for the reason :meth:`ordering` gives.
        """
        return CheckoutService(
            checkout=self.checkout,
            purchases=self.purchases,
            pricing=self.pricing if pricing is None else pricing,
            wired_rails=self.checkout_rails,
        )

    def lyrics(
        self,
        *,
        writer: LyricWriter,
        clock: Callable[[], datetime],
        on_budget_gap: BudgetGapPolicy,
        max_writes: int = MAX_LYRIC_WRITES,
    ) -> LyricService:
        """The lyric service over this deployment's daily budget and the surface's policy."""
        return LyricService(
            writer=writer,
            budget=self.lyric_budget,
            clock=clock,
            on_budget_gap=on_budget_gap,
            max_writes=max_writes,
        )

    def erasure_ports(
        self,
        *,
        tickets: SupportTicketEraser | None = None,
        extra_arms: Sequence[ErasureArm] = (),
    ) -> ErasurePorts:
        """What ``bayram.app.erasure.forget_account`` reaches: profile, credits, + the surface's."""
        return ErasurePorts(
            profiles=self.profiles,
            credits=self.credits,
            tickets=tickets,
            extra_arms=extra_arms,
        )
