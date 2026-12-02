"""The bot's render job: generate the kit, then deliver it to the chat that asked for it.

``bayram.runtime.render.core.run_order`` owns the run; this module owns the Telegram end of it
(WEB_AND_MINI_APP_BUILD_PLAN §4.3 item 1). It is the only render module that imports
``aiogram``. The chat and the progress message travel *with the job*, not on the pipeline,
because the pipeline is shared across concurrent orders and a progress sink is aimed at
exactly one message.

What it owns, all moved here unchanged from ``runtime.jobs``:

* a terminal failure sends the error's ``user_message_key`` to the chat
  (:func:`_tell_the_customer_why`) — ``error.content_not_allowed`` is the one failure a
  customer can fix by rewording;
* the send window is a real stage. ``DELIVERING`` is announced before the first byte leaves
  and only marked succeeded once ``deliver_kit`` says everything landed (:func:`_send_kit`);
* the cancellation frame — drawn by :meth:`TelegramDeliverer.finish` with ``timed_out``;
* the wizard session is released here, and only here (:func:`_release_session`).
  ``handlers.confirm`` parks the FSM in ``Wizard.submitting`` while the song is made, so
  something has to un-park it when the run ends.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Final
from uuid import UUID

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.fsm.storage.base import BaseStorage, StorageKey
from arq.worker import Retry
from sqlalchemy.exc import SQLAlchemyError

from bayram.bot.cleanup import PROGRESS_MESSAGE_ID_KEY, SCREEN_MESSAGE_ID_KEY, TRACKING_KEYS
from bayram.bot.delivery import BLOCKED_BY_CUSTOMER_KEY, deliver_kit
from bayram.bot.fsm_keys import ORDER_ID_KEY
from bayram.bot.i18n import translate
from bayram.bot.keyboards import start_over_keyboard
from bayram.bot.progress import TelegramProgressSink
from bayram.contracts import BotBlockSource, Err, Order, is_ok
from bayram.db.repository import record_song_file_id
from bayram.errors import BayramError
from bayram.logging import get_logger
from bayram.pipeline.events import PipelineStage, ProgressReporter, ProgressStatus
from bayram.pipeline.outcome import PipelineOutcome
from bayram.runtime.container import AppContainer
from bayram.runtime.render.core import (
    CONTAINER_CTX_KEY,
    EndReason,
    attempt_number,
    defer_seconds,
    is_final_attempt,
    load_order,
    require,
    run_order,
    utc_now,
)
from bayram.runtime.render.progress_bus import FanoutSink, StreamEndingDeliverer, stream_sink_for

__all__ = [
    "BOT_CTX_KEY",
    "STORAGE_CTX_KEY",
    "TelegramDeliverer",
    "generate_and_deliver",
]

_LOG = get_logger("bayram.runtime.jobs")

BOT_CTX_KEY: Final[str] = "bot"

#: The wizard's FSM storage, so a finished run can un-park the session that is waiting on
#: it. OPTIONAL in the context: a worker wired without it still generates and delivers, it
#: only leaves the session parked, so a missing handle is logged rather than raised. Both
#: processes build it from the same Redis URL with aiogram's default key builder, which is
#: what makes the worker's key the same key the bot process writes.
STORAGE_CTX_KEY: Final[str] = "fsm_storage"


class TelegramDeliverer:
    """Sends the kit to one chat and un-parks the wizard waiting on it. A ``Deliverer``."""

    def __init__(
        self,
        *,
        ctx: Mapping[str, Any],
        container: AppContainer,
        bot: Bot,
        chat_id: int,
        sink: TelegramProgressSink,
    ) -> None:
        self._ctx = ctx
        self._container = container
        self._bot = bot
        self._chat_id = chat_id
        self._sink = sink

    @property
    def log_context(self) -> Mapping[str, object]:
        return {"chat_id": self._chat_id}

    async def deliver(
        self, order: Order, outcome: PipelineOutcome, *, reporter: ProgressReporter
    ) -> bool:
        return await _send_kit(
            self._bot,
            order,
            outcome,
            ctx=self._ctx,
            container=self._container,
            reporter=reporter,
            chat_id=self._chat_id,
            sink=self._sink,
        )

    async def explain_failure(self, order: Order, *, key: str) -> None:
        await _tell_the_customer_why(
            self._bot, order, key=key, chat_id=self._chat_id, sink=self._sink
        )

    async def finish(self, order: Order, *, reason: EndReason) -> None:
        if reason == "timed_out":
            # Cancellation emits no event, so the last frame is drawn here: the customer must
            # not be left watching a bar that stopped.
            await self._sink.emit_timed_out(markup=start_over_keyboard(order.brief.ui_language))
        elif reason == "delivered":
            # The song and its lyrics are the chat now; the 100% frame above them is not.
            await self._sink.delete()
        await _release_session(self._ctx, self._bot, order, chat_id=self._chat_id, reason=reason)


async def generate_and_deliver(
    ctx: Mapping[str, Any],
    order_id: str,
    chat_id: int,
    progress_message_id: int,
) -> dict[str, Any]:
    """Run one order end to end and send the kit. Returns a JSON-safe summary.

    Raises only ``arq.worker.Retry`` (deliberately, to defer a retryable failure),
    ``asyncio.CancelledError`` (the queue's job timeout, re-raised untouched) and
    ``PipelineError`` when the worker was wired up wrong — a startup bug, not a run-time one.
    """
    container = require(ctx, CONTAINER_CTX_KEY, AppContainer)
    bot = require(ctx, BOT_CTX_KEY, Bot)

    order = await load_order(container, order_id)
    if isinstance(order, dict):
        return order
    # The sink is built here, per job, because it is aimed at exactly one message — and
    # before the run, because the cancellation path needs it to draw the last frame.
    sink = TelegramProgressSink(
        bot,
        chat_id=chat_id,
        message_id=progress_message_id,
        language=order.brief.ui_language,
    )
    deliverer = TelegramDeliverer(ctx=ctx, container=container, bot=bot, chat_id=chat_id, sink=sink)
    # The same events also go to the order's Redis stream (§4.3 item 2), AFTER the chat: the
    # fan-out isolates the two, so the chat sees exactly the frames it saw before. A context
    # without Redis (tests, in-process runs) has no stream and runs exactly as it always did.
    stream = stream_sink_for(ctx, order.id)
    if stream is None:
        return await run_order(container, order, sink, deliverer, ctx=ctx)
    return await run_order(
        container,
        order,
        FanoutSink(sink, stream),
        StreamEndingDeliverer(deliverer, stream),
        ctx=ctx,
    )


async def _tell_the_customer_why(
    bot: Bot,
    order: Order,
    *,
    key: str,
    chat_id: int,
    sink: TelegramProgressSink | None = None,
) -> None:
    """Say the specific reason the run failed. Never raises.

    The progress frame says only that it failed, which is the same sentence for every
    cause. This is the sentence that differs — and for ``error.content_not_allowed`` it is
    the difference between a customer who reworded the note and one who gave up.

    With a ``sink`` the reason is drawn INTO the progress message (with the Start-over
    keyboard), so the chat holds one message about the failure rather than a dead "failed"
    frame plus a second message under it. A new message is sent only when that edit fails.
    """
    language = order.brief.ui_language
    if sink is not None and await sink.replace(
        translate(key, language), markup=start_over_keyboard(language)
    ):
        return
    try:
        await bot.send_message(
            chat_id=chat_id,
            text=translate(key, language),
            reply_markup=start_over_keyboard(language),
        )
    except TelegramAPIError as exc:
        _LOG.warning(
            "the failure reason could not be delivered",
            extra={
                "order_id": str(order.id),
                "chat_id": chat_id,
                "user_message_key": key,
                "failure": repr(exc),
            },
        )


async def _release_session(
    ctx: Mapping[str, Any], bot: Bot, order: Order, *, chat_id: int, reason: str
) -> None:
    """Un-park the wizard session waiting on this order. Never raises.

    ``handlers.confirm`` leaves the FSM in ``Wizard.submitting`` with the order id in its
    data precisely so the customer can be answered truthfully while the song is made. That
    is only true until the run ends: past that point the same state answers "your song is
    still in the studio" for a song that was delivered minutes ago, and every button the
    wizard draws is refused by ``navigation._refuse_while_running`` — the session becomes
    one the customer cannot use and cannot leave except by knowing to type ``/start``.

    Called on every TERMINAL end — delivered, failed for good, retries exhausted, cancelled
    at the timeout — and never on a retryable failure that is coming back, where the park is
    still telling the truth.

    **It releases only the session that is waiting on THIS order.** ``/start`` and the
    Start-over button deliberately do not refuse while an order is in flight, so by the time
    a run ends the customer may be halfway through a second wizard. Clearing the key blind
    wiped that new session's state and its draft — the customer's next button press landed
    on no state and was answered "that session expired" — and if they had reached Confirm
    again it un-parked the second order too, restoring the exact bug this function exists to
    prevent. So the stored order id is compared first, and anything else is left alone.

    A private chat gives ``chat_id == user_id``; the order's own ``telegram_user_id`` is
    used for the user half regardless, because that is the id the bot process keyed the
    state with and the one that stays right if a group chat ever reaches this path.
    """
    storage = ctx.get(STORAGE_CTX_KEY)
    if not isinstance(storage, BaseStorage):
        _LOG.warning(
            "no FSM storage in the worker context; the session stays parked",
            extra={"order_id": str(order.id), "chat_id": chat_id, "reason": reason},
        )
        return
    key = StorageKey(bot_id=bot.id, chat_id=chat_id, user_id=order.telegram_user_id)
    try:
        data = await storage.get_data(key)
        parked_on = data.get(ORDER_ID_KEY)
        if parked_on != str(order.id):
            _LOG.info(
                "session is not waiting on this order; leaving it alone",
                extra={
                    "order_id": str(order.id),
                    "parked_on": parked_on if isinstance(parked_on, str) else None,
                    "chat_id": chat_id,
                    "reason": reason,
                },
            )
            return
        await storage.set_state(key, None)
        # Everything goes but the chat-layout ids (``bot.cleanup.TRACKING_KEYS``): which
        # message carries the menu and which notices are still up. Dropping them here would
        # leave the next menu unable to retire the old one, and "still in the studio" notices
        # said during the run on the chat for good.
        layout = {k: data[k] for k in TRACKING_KEYS if k in data}
        progress = data.get(PROGRESS_MESSAGE_ID_KEY)
        if reason != "delivered" and isinstance(progress, int):
            # The progress message now carries the failure and a Start-over keyboard: it is the
            # live screen, so the next screen drawn retires it like any other.
            layout[SCREEN_MESSAGE_ID_KEY] = progress
        await storage.set_data(key, layout)
    except Exception as exc:
        # Storage is Redis in production. A release that fails must not take down a job
        # whose song has already been delivered.
        _LOG.warning(
            "could not release the wizard session",
            extra={"order_id": str(order.id), "reason": reason, "failure": repr(exc)},
        )
        return
    _LOG.info(
        "wizard session released",
        extra={"order_id": str(order.id), "chat_id": chat_id, "reason": reason},
    )


async def _record_file_id(container: AppContainer, *, order_id: UUID, file_id: str | None) -> None:
    """Store the song's Telegram handle, and never let that failure cost a delivered kit.

    ``deliver_kit`` reports the handle; this writes it down — the same division of labour
    the blocked-customer flag already uses. It runs only on the success path, because a
    handle is minted only by a send that landed.

    Every failure here is swallowed to a log line. The kit is ALREADY in the customer's
    chat by the time this runs, so raising would fail a job that succeeded, and the worst
    case of not writing it is a null column that costs a future re-send some bandwidth —
    which is exactly the state every row has been in since the column was created.
    """
    if file_id is None:
        return
    try:
        updated = await record_song_file_id(
            container.require_session_factory(), order_id=order_id, file_id=file_id
        )
    except SQLAlchemyError:
        _LOG.warning(
            "could not record the song's telegram file_id; the kit was delivered anyway",
            extra={"order_id": str(order_id)},
            exc_info=True,
        )
        return
    if updated == 0:
        _LOG.info(
            "no song asset row to carry the telegram file_id",
            extra={"order_id": str(order_id)},
        )


async def _send_kit(
    bot: Bot,
    order: Order,
    result: PipelineOutcome,
    *,
    ctx: Mapping[str, Any],
    container: AppContainer,
    reporter: ProgressReporter,
    chat_id: int,
    sink: TelegramProgressSink | None = None,
) -> bool:
    """Send the finished kit. ``False`` means it was not delivered but must not be retried.

    The DELIVERING frames bracket the send itself. "Done" is emitted *after* the last byte
    lands, never before: a kit that failed to send must not leave a tick on the screen.

    ``DeliveryError`` is retryable by default, so before this took the final attempt into
    account EVERY failed send raised ``Retry`` and the branch below it was dead code: the
    FAILED frame was never drawn, ``error.delivery_failed`` could never render, and a kit
    Telegram refused five times left the progress bar frozen on "Sending it over…" with
    the session still parked. On the last attempt the send failure is terminal, and it is
    said out loud like any other.

    ``container`` rather than ``settings`` alone, because this function now has a second job:
    a send refused because the customer BLOCKED the bot is the only churn source that
    survives a deploy window (``run_polling`` drops every pending ``my_chat_member`` update
    on start), and recording it needs ``container.bot_blocks``. The settings it already used
    for the retry ladder come off the same object, so there is one handle here and not two
    that could disagree.
    """
    settings = container.settings
    await reporter.emit(PipelineStage.DELIVERING, ProgressStatus.STARTED, now=utc_now())
    delivered = await deliver_kit(
        bot,
        chat_id=chat_id,
        kit=result.kit,
        language=order.brief.ui_language,
        gaps=result.gaps,
    )
    if not isinstance(delivered, Err):
        await _record_file_id(container, order_id=result.kit.order_id, file_id=delivered.value)
        await reporter.emit(PipelineStage.DELIVERING, ProgressStatus.SUCCEEDED, now=utc_now())
        return True
    # The kit exists and is persisted; only the send failed. Retryable failures get
    # another pass, and the replay short-circuit means that costs a read.
    _LOG.error(
        "kit could not be delivered",
        extra={
            **delivered.error.to_log_dict(),
            "attempt": attempt_number(ctx),
            "max_tries": settings.queue_max_tries,
        },
    )
    # BEFORE the Retry, and that ordering is load-bearing: a retryable delivery failure
    # raises out of this function, so a record placed after the branch would never run on any
    # attempt but the last — which is every attempt but one. Recording it changes neither
    # what this function returns nor what it raises; a blocked customer still burns the full
    # retry ladder on an undeliverable kit, which is existing behaviour and deliberately
    # unchanged here (short-circuiting the ladder touches settlement, and settlement's rule
    # that a kit Telegram refused must not be refunded is what stops a customer blocking the
    # bot mid-render for a free song).
    await _record_customer_block(container, order, delivered.error)
    if delivered.error.is_retryable and not is_final_attempt(ctx, settings):
        raise Retry(defer=defer_seconds(ctx, settings))
    await reporter.emit(
        PipelineStage.DELIVERING, ProgressStatus.FAILED, now=utc_now(), error=delivered.error
    )
    await _tell_the_customer_why(
        bot, order, key=delivered.error.user_message_key, chat_id=chat_id, sink=sink
    )
    return False


async def _record_customer_block(container: AppContainer, order: Order, error: BayramError) -> None:
    """Write down that this customer blocked the bot, if that is what the refusal said.

    THE SECOND CHURN SOURCE, and it is not redundant with the first. The bot's
    ``my_chat_member`` handler learns a block at the instant it happens — but ``run_polling``
    calls ``delete_webhook(drop_pending_updates=True)`` on every start, so every membership
    update that arrived while the bot was down is discarded permanently and Telegram never
    resends it. This arm is the only source that survives a deploy window. Anyone tempted to
    delete it as duplicated work should read that sentence twice: the transition guard makes
    a duplicate harmless, and removing this makes every block during a restart invisible.

    ``order.telegram_user_id`` and not ``chat_id``. They are the same number for a private
    chat today, but the ACCOUNT is what the ``users`` row and the event row are keyed on, and
    taking it from the order is the version that stays correct if a kit is ever delivered
    somewhere other than the customer's own chat.

    ``Ok(False)`` is the ORDINARY outcome in a healthy deployment — the membership update
    arrived first and the transition guard already claimed it — so it is DEBUG rather than a
    warning. Nothing here changes the caller's return value or its raise.
    """
    if not error.context.get(BLOCKED_BY_CUSTOMER_KEY):
        return
    recorder = container.bot_blocks
    if recorder is None:
        return
    recorded = await recorder.record_bot_blocked(
        order.telegram_user_id, at=utc_now(), source=BotBlockSource.DELIVERY_REFUSAL
    )
    context = {"order_id": str(order.id), "telegram_user_id": order.telegram_user_id}
    if not is_ok(recorded):
        _LOG.warning(
            "a delivery refusal could not be recorded as a block",
            extra={**context, **recorded.error.to_log_dict()},
        )
        return
    if recorded.value:
        _LOG.info("delivery refusal recorded a customer block", extra=context)
        return
    _LOG.debug("delivery refusal matched a block already recorded", extra=context)
