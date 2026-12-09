"""Which checkout face a balance earns: what this account may buy, and through which rails.

Moved out of the bot's balance handler (``bayram.bot.handlers.balance.build_offer``,
WEB_AND_MINI_APP_BUILD_PLAN §4.1) so the Confirm screen in Telegram and the checkout step on
the web make the same decision from the same read. The bot keeps a thin adapter with its old
signature that reads these inputs off ``BotDeps``.

Pure and synchronous: every input is a value the caller has already read, so the decision
cannot differ between a test and production, and the bot's Confirm gate can call it without
a single await.
"""

from __future__ import annotations

from typing import Final

from bayram.app.catalog.pricing import CheckoutOffer, Pricing
from bayram.contracts import Err, Result
from bayram.entitlements import CreditBalance

__all__ = ["build_offer", "offered_rails", "RENDER_COST", "STUB_RAIL"]

#: What one render costs, restated on the read-only side of the seam: the only method that
#: knows the real number — ``EntitlementStore.charge`` — is a WRITE. Mirrors
#: ``bayram.db.credits.DEFAULT_COST``.
RENDER_COST: Final[int] = 1

#: What ``CheckoutOffer.rails`` holds on a deployment that wires no real rail. Named, not
#: matched on: no keyboard branch reads it, it only has to be non-empty and first.
STUB_RAIL: Final[str] = "stub"


def build_offer(
    balance: Result[CreditBalance] | None,
    pricing: Pricing | None,
    *,
    wired_rails: tuple[str, ...] = (),
    enabled_rails: tuple[str, ...] | None = None,
) -> CheckoutOffer | None:
    """What this account may buy, or ``None`` for "this surface does not sell right now".

    ``None`` has three causes, only one of which is a configuration:

    * ``pricing`` is ``None`` — this deployment does not sell (the bot passes ``None`` unless
      BOTH its purchase store and its pricing are wired);
    * ``balance`` is ``None`` — there is no meter to read at all;
    * the read FAILED. The SCREEN fails open — no price is put in front of somebody whose
      balance nobody could check — while the bot's Confirm gate refuses the ACT on an
      unreadable meter (``app.ordering.gates.entitlement_refusal``), so an unknown balance
      shows no price and queues no render either.

    It deliberately does NOT consult ``EntitlementPolicy.is_balance_enforced``: that flag
    governs whether the worker refuses a render it cannot pay for; the paywall is the product.

    ``is_blocked`` suppresses the paywall: a blocked account is not a customer who needs to
    pay, and selling them a song they will then be refused is worse than the refusal.

    ``wired_rails`` are the rails this deployment wired, in order (``()`` on a stub
    deployment); ``enabled_rails`` is what the owner's per-rail switch currently allows,
    ``None`` meaning "every wired rail". See :func:`offered_rails`. A ``pricing`` whose single
    song is not for sale offers no rail at all.
    """
    if pricing is None or balance is None or isinstance(balance, Err):
        return None
    state = balance.value
    ends_at = state.plan_ends_at
    return CheckoutOffer(
        is_paywalled=not state.is_blocked and state.credits < RENDER_COST,
        credits=state.credits,
        plan_songs_left=state.plan_songs_left,
        plan_ends_on=None if ends_at is None else ends_at.date().isoformat(),
        # TWO reasons the button is not drawn, ANDed and kept apart on purpose.
        # `is_plan_sold` is the deployment's catalogue — False since the plan was withdrawn
        # on 2026-09-14 — and `ends_at is None` is this customer: `plan_ends_at` is set for a
        # SPENT-but-unexpired plan too, which is exactly the case the fulfiller refuses to
        # sell a second plan for, so the button that would take that money is not drawn
        # either way. A customer whose plan is still running keeps minting from it; nothing
        # here revokes what was already bought.
        is_plan_offered=pricing.is_plan_sold and ends_at is None,
        pricing=pricing,
        # The song switched off for sale (``Pricing.is_single_sold``, DECISIONS.md D34) reads
        # exactly like every rail switched off: the price stays on the screen, no button is
        # drawn for it, and the paywall says ``checkout.unavailable`` (D28). Nothing about
        # the customer changes — ``is_paywalled`` is still the balance alone.
        rails=offered_rails(wired_rails, enabled_rails) if pricing.is_single_sold else (),
        primary_rail=wired_rails[0] if wired_rails else STUB_RAIL,
    )


def offered_rails(wired: tuple[str, ...], enabled: tuple[str, ...] | None) -> tuple[str, ...]:
    """The wired rails, in wired order, that ``enabled`` allows. See :func:`build_offer`.

    The stub is never filtered: it is not a rail the owner's switch knows about, and a stub
    deployment with no price button would be a paywall nobody can pass. An EMPTY result is a
    real answer — every rail switched off — and the paywall then draws no price button.
    """
    if not wired:
        return (STUB_RAIL,)
    if enabled is None:
        return wired
    return tuple(rail for rail in wired if rail in enabled)
