"""Confirmation, the payment gate, and handing the order to the queue.

The payment gate is a real call to a real ``PaymentProvider`` that happens to be a no-op in
this build. It is written the way a paid flow is written — authorise, branch on the result,
only then spend money — so switching to a live rail is a wiring change in the composition
root and not a rewrite of this file.

Ahead of the payment gate sits the entitlement gate, and it is READ-ONLY by construction:
it calls ``EntitlementStore.balance_for`` and nothing else, so the customer is told they
are out of credits, blocked or already rendering while they are still on the Confirm
screen — and no failure on this side of the seam can consume a credit, because nothing
here can write one. The single debit lives in the worker, which is the only process whose
terminal paths can refund. See ``bayram.app.ordering.gates.entitlement_refusal``.

**On a deployment that SELLS, both reads of that meter fail CLOSED.** They used to fail
open, and the reasoning for that is preserved in ``app.ordering.gates`` because it is
still correct for a deployment that sells nothing. It stopped being correct the day a
render cost 7 000 UZS: the shipped configuration leaves ``credits_enforced`` false, so the
worker covers a shortfall rather than refusing it, and the bot's read is then the only
thing between an unreadable database and a paid song given away. A customer who meets that
failure is told the service is temporarily unavailable and left on the Confirm screen to
press again — never that they are out of songs, which is a claim about a number nobody
could read.

The message the user is looking at when they press Confirm becomes the progress message:
it is edited into the first frame and its id travels with the job, so the worker's events
land in a message that already exists instead of racing to create one.

Four things here are load-bearing against a double tap, and none of them may be reordered:

* the dispatcher holds a per-chat lock for the whole update. That lock is what makes the
  state filter on the Confirm registration a real gate: aiogram reads ``raw_state`` once
  per update, inside the lock, and hands it to every filter — so without the lock two taps
  arriving in one ``getUpdates`` batch both read ``Wizard:confirm`` before either handler
  runs, and no ordering of awaits in this file can close that window. It is wired in
  ``bot.app.build_dispatcher``; this handler cannot defend itself without it;
* the FSM is flipped to ``Wizard.submitting`` as the FIRST await of the handler, before the
  draft is read and long before the payment round-trip. Each early return that leaves the
  user on the confirm screen has to put the state back, which ``show_confirm`` already
  does through ``show_step`` — the paths that route through it need nothing extra;
* ``callback.answer()`` comes after the flip, so Telegram keeps the button's spinner up for
  the length of the authorisation instead of clearing it and inviting a second press;
* the order id is DERIVED from the draft rather than minted fresh. A tap that still slips
  through — two bot processes, a state write that lost a race — produces the same id, which
  becomes the same ``job_id_for`` in the submitter, and ARQ refuses to queue an id it is
  already running. The collision is the design, not an accident. It is scoped to one run
  through the wizard by ``WizardDraft.session_id``: see ``app.ordering.ids.order_id_for``.

The FSM is NOT cleared once the order is queued. It stays parked in ``Wizard.submitting``
with the order id and the progress message id in its data, so ``handlers.submitting`` can
answer "still being made" for the whole generation window. Clearing here is what used to
make the bot tell a customer their session had expired while it was singing for them.

Since WEB_AND_MINI_APP_BUILD_PLAN §4.1 (R1 item 2) the gates, the payment authorisation, the
progress frame and the submit run inside ``bayram.app.ordering.OrderingService.confirm``,
shared with the web surface; this handler keeps the double-tap guards above and every screen
a customer sees, and gives the service a :class:`TelegramProgressTarget`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import assert_never

from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from bayram.app.identity import Account
from bayram.app.ordering.gates import (
    RENDER_COST,
    DraftIncomplete,
    DraftNeedsLyric,
    SecondLine,
    insufficient_credits,
    meter_unreadable,
    refusal_for,
)
from bayram.app.ordering.ids import order_fingerprint, order_id_for
from bayram.app.ordering.service import (
    MeterUnreadable,
    NoProgressTarget,
    OrderingService,
    PaymentDeclined,
    PaymentFailed,
    Paywalled,
    ProgressAddress,
    Queued,
    QueueFailed,
    Refused,
)
from bayram.bot.callbacks import NavAction, NavCB
from bayram.bot.cleanup import current_state, retire_message
from bayram.bot.deps import BotDeps
from bayram.bot.draft import WizardDraft
from bayram.bot.handlers.balance import show_confirm
from bayram.bot.handlers.common import (
    clear_keeping_identity,
    error_text,
    expire,
    present,
    read_draft,
    retire_tracked_screen,
    say,
    support_text,
)
from bayram.bot.handlers.lyrics import enter_lyrics_step
from bayram.bot.handlers.submitting import remember_submission
from bayram.bot.i18n import translate
from bayram.bot.keyboards import start_over_keyboard
from bayram.bot.pricing import Pricing
from bayram.bot.progress import queued_text
from bayram.bot.screens import Screen
from bayram.bot.states import Wizard
from bayram.contracts import Language, Order
from bayram.entitlements import InsufficientCreditsError, TooManyOrdersInFlightError
from bayram.errors import BayramError, StorageError
from bayram.logging import get_logger

__all__ = ["build_router"]

_LOG = get_logger(__name__)


async def handle_confirm(callback: CallbackQuery, state: FSMContext, deps: BotDeps) -> None:
    # The gate against a double tap. Nothing may be awaited before it: see the module
    # docstring. ``show_confirm`` restores ``Wizard.confirm`` on every path that comes back.
    await state.set_state(Wizard.submitting)
    await callback.answer()
    draft = await read_draft(state)
    if draft is None:
        await expire(callback, state)
        return
    await _authorize_and_submit(callback, state, deps, draft)


async def _authorize_and_submit(
    callback: CallbackQuery, state: FSMContext, deps: BotDeps, draft: WizardDraft
) -> None:
    """Run ``OrderingService.confirm`` and turn its outcome into the screen this bot draws.

    The gates, the payment authorisation, the progress frame and the submit — and their
    order, which is load-bearing — live in :mod:`bayram.app.ordering.service`
    (WEB_AND_MINI_APP_BUILD_PLAN §4.1). What stays here is everything a customer SEES.

    The FSM is already in ``Wizard.submitting`` when this is called, so the rollback on a
    failure is ``show_confirm``'s doing rather than an explicit flip: it sets the state for
    the step it renders, and every outcome that comes BACK renders CONFIRM. The entitlement
    refusals that do not come back — no credits, blocked — are the one exception, and
    :func:`_refuse` owns that decision.

    Every gate is a read. The entitlement gate cannot write by construction and the payment
    gate is handed the plain no-op provider from ``bayram.main``, never the credit-gated
    decorator, so none of the early outcomes has anything to compensate for.
    """
    language = draft.ui_language
    # The live catalogue (``DECISIONS.md D34``). It feeds only the paywall second line, which
    # reads the balance alone, so a price change cannot move a confirm outcome; it is read
    # so the one ordering service is built from the price every other screen quotes.
    pricing = await deps.live_pricing()
    outcome = await ordering_service(deps, pricing=pricing).confirm(
        Account(telegram_user_id=callback.from_user.id, ui_language=language),
        draft,
        TelegramProgressTarget(callback),
    )
    if isinstance(outcome, Queued):
        # NOT ``state.clear()``. The session stays parked so the customer can be answered
        # truthfully for the several minutes this takes; the delivery path is what clears it.
        await remember_submission(
            state, order_id=outcome.order.id, progress_message_id=outcome.progress.message_id
        )
        return
    if isinstance(outcome, DraftIncomplete):
        _LOG.info("confirm pressed on an incomplete draft", extra=outcome.error.to_log_dict())
        await say(callback, error_text(outcome.error, language))
        await show_confirm(callback, state, deps, draft)
        return
    if isinstance(outcome, DraftNeedsLyric):
        # The last gate before money and vendors: this order must carry the words the
        # customer read. FSM storage outlives a deploy, so a session parked on this screen by
        # an older build arrives here with ``lyrics=None``. Write one and put it in front of
        # them instead of queueing a song nobody approved.
        _LOG.info("confirm pressed before a lyric was approved; showing the preview first")
        await enter_lyrics_step(callback, state, deps, draft)
        return
    if isinstance(outcome, Refused):
        await _refuse(callback, state, deps, draft, outcome.order, outcome.error)
        return
    if isinstance(outcome, Paywalled):
        # A customer can be holding a keyboard drawn BEFORE they spent their last credit —
        # a stale message, a second tab, a redelivered update — and that keyboard still
        # carries 🎬 Record it. ``show_confirm`` redraws the very same screen wearing the
        # paywall, so the customer sees the price instead of a progress bar, and the button
        # that should not have been there is gone from the message they are looking at.
        await show_confirm(callback, state, deps, draft)
        return
    if isinstance(outcome, MeterUnreadable | PaymentFailed):
        # Said out loud rather than redrawn in silence: the screen comes back unchanged, so a
        # customer given no message would press the same button again and watch nothing
        # happen.
        await say(callback, error_text(outcome.error, language))
    elif isinstance(outcome, PaymentDeclined):
        await say(callback, translate("wizard.payment_declined", language))
    elif isinstance(outcome, NoProgressTarget | QueueFailed):
        await say(callback, translate("wizard.enqueue_failed", language))
    else:
        assert_never(outcome)
    await show_confirm(callback, state, deps, draft)


def ordering_service(deps: BotDeps, *, pricing: Pricing | None = None) -> OrderingService:
    """The application-layer ordering service, wired from this bot's dependencies.

    ``deps.payment`` is the plain no-op provider and ``deps.entitlements`` the read-only
    meter (see ``bayram.main``): the bot reads and refuses, the worker DEBITS. ``pricing`` is
    passed only when the deployment sells, mirroring ``handlers.balance.build_offer``.
    Assembled by :meth:`bayram.app.services.AppServices.ordering`, the one builder the web
    surface uses too (WEB_AND_MINI_APP_BUILD_PLAN §4.5). ``pricing`` is the live catalogue
    (``BotDeps.live_pricing``); ``None`` is the boot-time one.
    """
    return deps.app_services.ordering(queue=deps.submitter, clock=deps.clock, pricing=pricing)


def _sells(deps: BotDeps) -> bool:
    """Does this deployment take money for a render? ``app.ordering.gates.deployment_sells``.

    Both ports, not either — the same first condition as ``handlers.balance.build_offer``.
    Kept for its direct tests; the ordering service reads :attr:`AppServices.sells`.
    """
    return deps.app_services.sells


@dataclass(frozen=True, slots=True)
class TelegramProgressTarget:
    """The bot's :class:`~bayram.app.ordering.service.ProgressTarget`: the Confirm message.

    The message the customer pressed Confirm on becomes the first progress frame (or a fresh
    message is posted when it cannot be edited), and its id travels with the job, so the
    worker's events land in a message that already exists. Exactly what the handler did
    before the sequence moved into the service.
    """

    callback: CallbackQuery

    async def start(
        self, *, language: Language, recipient_name: str | None
    ) -> ProgressAddress | None:
        posted = await _start_progress(self.callback, language, name=recipient_name)
        if posted is None:
            return None
        chat_id, message_id = posted
        return ProgressAddress(chat_id=chat_id, message_id=message_id)


async def _refuse(
    callback: CallbackQuery,
    state: FSMContext,
    deps: BotDeps,
    draft: WizardDraft,
    order: Order,
    error: BayramError,
) -> None:
    """Say no in the shape the refusal actually has. Two shapes, and the split is the point.

    A render already in flight is a WAIT, not a refusal: the song this account is holding a
    credit for is being made right now, and pressing Confirm again once it lands genuinely
    works. So that one is said as a sentence and the customer is put back on the Confirm
    screen, exactly as a declined payment is — ``show_confirm`` restores ``Wizard.confirm``,
    which the handler's own state filter needs to match the next tap.

    A block and a spent allowance are neither. Nothing the customer can do inside this
    wizard changes either answer — only an operator or the calendar does — so re-arming a
    Confirm button that cannot succeed would be a dead end dressed as a working screen,
    which this codebase designs against everywhere else (see the ``NavAction`` docstring).
    The session is cleared and the confirm screen is replaced by the reason, a route to a
    human, and the one button that still leads somewhere.

    **On a SELLING deployment, out-of-credits stops being terminal**, and that is the third
    shape. There is now something the customer can do inside this wizard about it: buy a
    song. ``show_confirm`` redraws the same screen as the paywall, so a stale message still
    carrying ``nav:confirm`` — one drawn before the last credit was spent, pressed a minute
    later — is self-healing: the read-only gate refuses it and the customer lands on the buy
    screen rather than in a dead end with their lyric cleared away. The branch is keyed on
    ``deps.purchases`` and not on the error, so a deployment with no purchase store keeps the
    clear-and-start-over behaviour exactly as it was; a BLOCK stays terminal in both, because
    money does not lift an operator's block.

    **A ``StorageError`` is the fourth shape and it is retryable**, which is why the branch
    below tests for it by type rather than folding it in with the business refusals. It is
    what ``app.ordering.gates.entitlement_refusal`` answers when a selling deployment cannot
    read the meter, and nothing about it is the customer's fault or the customer's to fix: clearing
    their session and throwing away a lyric they have just approved because a database was
    briefly down would turn a blip into a lost sale. They stay on the Confirm screen and can
    press again in a moment, exactly as the in-flight wait does.
    """
    _LOG.info(
        "the confirm screen refused the order",
        extra={"order_id": str(order.id), **error.to_log_dict()},
    )
    language = draft.ui_language
    if isinstance(error, TooManyOrdersInFlightError | StorageError) or (
        isinstance(error, InsufficientCreditsError) and deps.purchases is not None
    ):
        await say(callback, error_text(error, language))
        await show_confirm(callback, state, deps, draft)
        return
    # ``clear_keeping_identity``, not a bare clear. A block or a spent allowance ends the
    # session, but it does not end the relationship: the calendar or an operator lifts it and
    # the customer comes back. Their language and the fact that they have already given us a
    # phone number are not part of the session that just failed, and a bare clear threw both
    # away — which on a deployment with no profile store loses the language for good, and on
    # one with a store buys a database read inside the FSM isolation lock on their very next
    # message. The other five sites, so the list stays derivable with
    # ``grep -rn "state.clear()" src``: ``common.finish_with``, ``common.reset_to_welcome``,
    # the lyric-budget exhaustion in ``handlers.lyrics``, the end of onboarding, and
    # ``commands.handle_forget`` — the deliberate bare one, because a data-subject request
    # is precisely the case where the identity must go too.
    await clear_keeping_identity(state)
    await present(
        callback,
        Screen(text=_refusal_text(error, deps, language), markup=start_over_keyboard(language)),
    )


def _refusal_text(error: BayramError, deps: BotDeps, language: Language) -> str:
    """The reason, the date it lifts if it lifts on its own, and where to write if it does not.

    ``next_grant_at`` is a SEPARATE line rather than a placeholder inside
    ``error.credits_exhausted``, because the worker renders that same key with no parameters
    at all (``runtime.jobs._tell_the_customer_why``) — a placeholder in it would reach a
    customer as the literal ``{next_grant_at}`` on the path this gate exists to pre-empt but
    can never fully replace.
    """
    lines = [error_text(error, language)]
    opens = error.context.get("next_grant_at")
    if isinstance(opens, str):
        lines.append(translate("credits.next_opens", language, next_grant_at=opens))
    lines.append(support_text(language, deps.settings.support_contact))
    return "\n\n".join(lines)


#: The names this module used to define, now in the channel-neutral application layer
#: (WEB_AND_MINI_APP_BUILD_PLAN §4.1). Aliased rather than dropped so every cross-reference —
#: and ``tests/test_bot/test_submitting.py``'s double-tap tests, which name ``_order_id_for`` —
#: keeps resolving to the same object. The entitlement gate (``_entitlement_refusal``), the
#: second meter read (``_second_line``), the order builder (``_build_order``) and the payment
#: gate (``_is_authorized``) are now ``gates.entitlement_refusal``, ``gates.second_line``,
#: ``service.build_order`` and the ``payment.authorize`` step of ``OrderingService.confirm``.
_order_fingerprint = order_fingerprint
_order_id_for = order_id_for
_refusal_for = refusal_for
_insufficient_credits = insufficient_credits
_meter_unreadable = meter_unreadable
_SecondLine = SecondLine
_RENDER_COST = RENDER_COST


async def _start_progress(
    callback: CallbackQuery, language: Language, *, name: str | None
) -> tuple[int, int] | None:
    """Turn the confirm screen into the first progress frame. ``None`` if we cannot post.

    Either way nothing with a live button is left above the run: whatever screen was tracked
    before this one (a payment-link screen, when the press came from the "payment landed"
    announcement) is retired, and a Confirm screen that could not be edited is retired once
    the fresh progress message is up.
    """
    text = queued_text(language, name=name)
    message = callback.message
    state = current_state()
    if isinstance(message, Message):
        try:
            await message.edit_text(text, reply_markup=None)
        except TelegramAPIError as exc:
            _LOG.info("could not reuse the confirm message", extra={"failure": repr(exc)})
        else:
            if state is not None and callback.bot is not None:
                await retire_tracked_screen(
                    state, callback.bot, message.chat.id, spare=message.message_id
                )
            return message.chat.id, message.message_id
    posted = await _post_progress(callback, text)
    if posted is not None:
        if isinstance(message, Message):
            await retire_message(message)
        if state is not None and callback.bot is not None:
            await retire_tracked_screen(state, callback.bot, posted[0], spare=posted[1])
    return posted


async def _post_progress(callback: CallbackQuery, text: str) -> tuple[int, int] | None:
    bot = callback.bot
    if bot is None:
        _LOG.error("no bot on the callback; cannot post a progress message")
        return None
    try:
        sent = await bot.send_message(chat_id=callback.from_user.id, text=text)
    except TelegramAPIError as exc:
        _LOG.error("could not post a progress message", extra={"failure": repr(exc)})
        return None
    return sent.chat.id, sent.message_id


def build_router() -> Router:
    router = Router(name="confirm")
    router.callback_query.register(
        handle_confirm, Wizard.confirm, NavCB.filter(F.action == NavAction.CONFIRM)
    )
    return router
