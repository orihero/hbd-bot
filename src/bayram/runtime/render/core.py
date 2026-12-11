"""Run one order: the part of the render job that does not care where the kit goes.

Split out of ``runtime.jobs`` (WEB_AND_MINI_APP_BUILD_PLAN §4.3 item 1). Everything here was
true of the Telegram job before the split and stays true of every job after it:

* **the retry ladder.** A retryable failure raises ``arq.worker.Retry`` — except on the LAST
  attempt, which takes the terminal path instead. ARQ compares ``job_try`` to ``max_tries``
  *before* it calls the job function, so the attempt that would have been the sixth never
  runs: no frame is drawn, nobody is told, nothing is settled. See :func:`is_final_attempt`;
* **the credit is settled here, and only here.** Which of the three settlements a run gets is
  a policy with an exploit either side of it — see :func:`settle`;
* **both scopes.** Every log line and every ``vendor_usage`` row the job writes names the
  order it was for, delivery and failure paths included;
* **the cancellation path.** The queue's job timeout cancels the coroutine. Nothing is
  settled (a refund there is one free song per deploy), the deliverer draws its terminal end,
  and the cancellation is re-raised for ARQ.

What differs per destination is a :class:`Deliverer`: :class:`~bayram.runtime.render.telegram.
TelegramDeliverer` sends the kit to a chat and un-parks the wizard; :class:`~bayram.runtime.
render.library.LibraryDeliverer` makes sure the kit is in the archive and sends nothing.

**No aiogram here**, so the web process can import the job's vocabulary without a bot.
"""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any, Final, Literal, Protocol
from uuid import UUID

from arq.worker import Retry

from bayram.config import Settings
from bayram.contracts import Err, Order
from bayram.entitlements import SettlementOutcome
from bayram.errors import PipelineError
from bayram.logging import correlation_scope, get_logger
from bayram.payments import PIPELINE_ACTOR
from bayram.pipeline.events import ProgressReporter, ProgressSink, scheduled_stages
from bayram.pipeline.outcome import PipelineOutcome
from bayram.runtime.container import AppContainer
from bayram.usage import usage_scope

__all__ = [
    "CONTAINER_CTX_KEY",
    "Deliverer",
    "EndReason",
    "attempt_number",
    "defer_seconds",
    "delivery_reporter",
    "is_final_attempt",
    "load_order",
    "order_uuid",
    "require",
    "run_order",
    "settle",
    "utc_now",
]

#: The logger keeps the name it had before the split, so an operator's log query for
#: ``bayram.runtime.jobs`` still finds the settlement and failure lines.
_LOG = get_logger("bayram.runtime.jobs")

CONTAINER_CTX_KEY: Final[str] = "container"

#: Job-level retry backoff. Multiplied by the attempt number, as ARQ counts them from 1.
_DEFAULT_JOB_TRY: Final[int] = 1

#: How a run ended, as the deliverer is told it. ``delivered`` and ``not_delivered`` follow a
#: finished render; ``failed`` is a terminal pipeline failure (retries exhausted included);
#: ``timed_out`` is the queue cancelling the job.
type EndReason = Literal["delivered", "not_delivered", "failed", "timed_out"]


class Deliverer(Protocol):
    """Where a finished kit goes, and how the customer hears that the run ended.

    ``deliver`` may raise ``Retry`` (a retryable failure with attempts left); it returns
    ``False`` for a kit that was not delivered and must not be retried — the deliverer has
    already drawn the FAILED frame and explained why. ``explain_failure`` and ``finish`` never
    raise.
    """

    @property
    def log_context(self) -> Mapping[str, object]:
        """Extra fields for the job's own log lines (the chat, for Telegram)."""
        ...

    async def deliver(
        self, order: Order, outcome: PipelineOutcome, *, reporter: ProgressReporter
    ) -> bool: ...

    async def explain_failure(self, order: Order, *, key: str) -> None: ...

    async def finish(self, order: Order, *, reason: EndReason) -> None: ...


def require[T](ctx: Mapping[str, Any], key: str, expected: type[T]) -> T:
    value = ctx.get(key)
    if not isinstance(value, expected):
        raise PipelineError(
            f"worker context is missing a usable '{key}'",
            context={"key": key, "found": type(value).__name__},
        )
    return value


def attempt_number(ctx: Mapping[str, Any]) -> int:
    """Which attempt this is, counting from 1 the way ARQ does."""
    attempt = ctx.get("job_try", _DEFAULT_JOB_TRY)
    return attempt if isinstance(attempt, int) and attempt > 0 else _DEFAULT_JOB_TRY


def defer_seconds(ctx: Mapping[str, Any], settings: Settings) -> float:
    return settings.provider_backoff_base_s * attempt_number(ctx)


def is_final_attempt(ctx: Mapping[str, Any], settings: Settings) -> bool:
    """``True`` when raising ``Retry`` would hand the order to nobody.

    ARQ checks ``job_try > max_tries`` at the top of its own runner, so the retry queued by
    the last permitted attempt is discarded before the job function is entered again. From
    inside the job, that discard is invisible and unrecoverable: no progress frame, no
    message, no session release. The only place the difference can be observed is here,
    before the ``Retry`` is raised, which is why this reads the setting rather than trusting
    the queue to come back.
    """
    return attempt_number(ctx) >= settings.queue_max_tries


def utc_now() -> datetime:
    return datetime.now(UTC)


def order_uuid(order_id: str) -> UUID:
    """Parse the queued id. A non-UUID means the enqueue side is broken, so it raises."""
    try:
        return UUID(order_id)
    except ValueError as exc:
        raise PipelineError(
            "job was queued with an order id that is not a UUID",
            context={"order_id": order_id},
            cause=exc,
        ) from exc


async def load_order(container: AppContainer, order_id: str) -> Order | dict[str, Any]:
    """The queued order, or the JSON summary a job returns when it is not there."""
    found = await container.repository.get_order(order_uuid(order_id))
    if isinstance(found, Err):
        _LOG.error("order not found for job", extra=found.error.to_log_dict())
        return {"order_id": order_id, "is_delivered": False, "error": found.error.error_code}
    return found.value


async def settle(container: AppContainer, order: Order, *, outcome: SettlementOutcome) -> None:
    """Close this order's debit in the ledger. Never raises, whatever the store does.

    Called on exactly the ends that are final, and deliberately NOT on the ones that are
    coming back. Each half of that is a separate exploit:

    * ``DELIVERED`` and ``NOT_DELIVERED`` both CONSUME — delta 0, the debit marked spent,
      the in-flight slot freed. Refunding a failed *send* would be an exploit rather than a
      kindness: ``DeliveryError`` is retryable and by the time the deliverer gives up the kit
      is fully rendered and persisted (``orders``/``kits``, so it is redeliverable), which
      means someone who blocks the bot the moment they tap Confirm would collect a full LLM +
      ElevenLabs render, five refused sends and their credit back — unlimited renders for one
      credit.
    * ``FAILED`` REFUNDS, moderation rejection included. The FAILED progress frame already
      tells the customer "you have not lost anything" (``progress.failed``), and this call
      is the only thing that makes that sentence true. Retry exhaustion arrives here too and
      is the same fact: nothing was delivered.
    * The ``asyncio.CancelledError`` path in :func:`run_order` settles NOTHING.
      ``build_kit_worker_settings`` never sets ``retry_jobs``, so arq's default ``True``
      applies and ``Worker.handle_sig`` cancels running tasks on SIGTERM — a refund there
      would be a refund plus a requeue plus a replay that finds the order unpaid and charges
      nothing back, i.e. one free song per deploy. The two ``Retry`` paths raise out above
      this call for the same reason: the run is not over.

    ``Ok(False)`` is a normal answer, not a failure. It means the order was never debited
    (no store wired, or an account erased mid-render) or that a redelivered job already
    settled it. It is no longer the ordinary answer under ``credits_enforced=False``: the
    gate charges whatever that flag says, because the in-flight cap counts the rows it
    writes — the flag now only decides whether an empty balance REFUSES.
    """
    store = container.credits
    if store is None:
        # Only a hand-built container reaches this. ``build_container`` always wires
        # ``SqlCreditLedger``, whatever the enforcement flag says.
        _LOG.warning(
            "no entitlement store in the worker context; the debit stays open",
            extra={"order_id": str(order.id), "outcome": str(outcome)},
        )
        return
    try:
        settled = await store.settle(
            telegram_user_id=order.telegram_user_id,
            order_id=order.id,
            outcome=outcome,
            actor=PIPELINE_ACTOR,
        )
    except Exception:
        # ``run_guarded`` already turns every expected database failure into an ``Err``, so
        # anything raising here is the store itself being broken. The kit has already been
        # sent, or the failure already explained; losing that message over bookkeeping is
        # strictly worse, and an unsettled debit is the case WU6's sweep exists to close.
        _LOG.exception(
            "settling the credit raised; the debit stays open",
            extra={"order_id": str(order.id), "outcome": str(outcome)},
        )
        return
    if isinstance(settled, Err):
        _LOG.error(
            "the credit could not be settled; the debit stays open",
            extra={
                **settled.error.to_log_dict(),
                "order_id": str(order.id),
                "outcome": str(outcome),
            },
        )
        return
    if not settled.value and outcome is SettlementOutcome.DELIVERED:
        # A kit reached a customer and the ledger had nothing to close. That is either an
        # ordinary redelivery (the first run already consumed it) or a SONG THAT WAS FREE:
        # the debit was refunded out from under a live job — by the sweep, or by a
        # settlement written on a retry — so ``consume`` found ``net_position == 0``. There
        # is no other externally visible trace of the second case, so it is not allowed to
        # share the INFO line with every dark-meter no-op.
        _LOG.warning(
            "a delivered order settled nothing; its debit was already closed",
            extra={"order_id": str(order.id), "telegram_user_id": order.telegram_user_id},
        )
        return
    _LOG.info(
        "credit settled",
        extra={
            "order_id": str(order.id),
            "outcome": str(outcome),
            # False is the redelivery case and the never-charged case, not a problem.
            "is_written": settled.value,
        },
    )


def delivery_reporter(sink: ProgressSink, order: Order, *, settings: Settings) -> ProgressReporter:
    """A reporter for the send window, measured against the same plan the pipeline used.

    The stage plan has to match the orchestrator's or the last two frames would be scored
    against a different denominator than the forty before them.
    """
    return ProgressReporter(
        sink,
        order_id=order.id,
        correlation_id=order.correlation_id,
        stage_plan=scheduled_stages(has_greetings=settings.greetings_per_kit > 0),
    )


async def run_order(
    container: AppContainer,
    order: Order,
    sink: ProgressSink,
    deliverer: Deliverer,
    *,
    ctx: Mapping[str, Any],
) -> dict[str, Any]:
    """Generate, deliver, settle and end. Returns the JSON-safe summary ARQ stores.

    Raises only ``arq.worker.Retry`` (deliberately, to defer a retryable failure) and
    ``asyncio.CancelledError`` (the queue's job timeout, re-raised untouched).

    ``ctx`` is the ARQ job context; only its ``job_try`` is read here, for the retry ladder.
    """
    # Both scopes, for the same reason and at the same width: every log line and every
    # vendor_usage row this job writes names the order it was for. Bound HERE as well as in
    # the orchestrator because the job does more than run the pipeline — delivery, the
    # settlement legs and the failure paths are all inside it, and a vendor call made on any
    # of them would otherwise land unattributed. The scopes nest harmlessly when the
    # orchestrator binds the same id again.
    with correlation_scope(order.correlation_id), usage_scope(order_id=order.id):
        try:
            return await _generate_then_deliver(container, order, sink, deliverer, ctx=ctx)
        except asyncio.CancelledError:
            _LOG.error(
                "job cancelled; the queue timeout most likely killed the run",
                extra={
                    "order_id": str(order.id),
                    **deliverer.log_context,
                    "job_timeout_s": container.settings.queue_job_timeout_s,
                },
            )
            # Deliberately NO settle call. arq re-runs a cancelled job (retry_jobs
            # defaults True and handle_sig cancels on SIGTERM), and the replay finds the
            # order still paid for and renders it again — refunding here would hand out one
            # free song per deploy. WU6's sweep closes a debit whose job never came back.
            await deliverer.finish(order, reason="timed_out")
            raise


async def _run_pipeline(
    container: AppContainer,
    order: Order,
    sink: ProgressSink,
    deliverer: Deliverer,
    *,
    ctx: Mapping[str, Any],
) -> PipelineOutcome | dict[str, Any]:
    """The outcome, or the JSON summary to return when the run failed terminally.

    A retryable failure on the last permitted attempt is treated exactly like a terminal
    one. The queue has nowhere left to put it, and "retryable" describes the vendor, not
    the customer: they are owed the reason and their session back either way. The
    orchestrator has already drawn the FAILED frame for the stage that fell over.
    """
    outcome = await container.pipeline(sink=sink).run(order)
    if not isinstance(outcome, Err):
        return outcome.value
    if outcome.error.is_retryable and not is_final_attempt(ctx, container.settings):
        raise Retry(defer=defer_seconds(ctx, container.settings))
    _LOG.error(
        "order failed terminally",
        extra={
            **outcome.error.to_log_dict(),
            "attempt": attempt_number(ctx),
            "max_tries": container.settings.queue_max_tries,
            "is_retries_exhausted": outcome.error.is_retryable,
        },
    )
    # Refund BEFORE the customer is told, so that the sentence they read ("you have not
    # lost anything") is already true when it arrives rather than eventually true. settle
    # never raises, so ordering it first cannot cost them the explanation.
    await settle(container, order, outcome=SettlementOutcome.FAILED)
    await deliverer.explain_failure(order, key=outcome.error.user_message_key)
    await deliverer.finish(order, reason="failed")
    return {
        "order_id": str(order.id),
        "is_delivered": False,
        "error": outcome.error.error_code,
        "user_message_key": outcome.error.user_message_key,
        "attempts": attempt_number(ctx),
    }


async def _generate_then_deliver(
    container: AppContainer,
    order: Order,
    sink: ProgressSink,
    deliverer: Deliverer,
    *,
    ctx: Mapping[str, Any],
) -> dict[str, Any]:
    """Generate, then deliver. The summary ARQ stores is built from what actually happened."""
    outcome = await _run_pipeline(container, order, sink, deliverer, ctx=ctx)
    if isinstance(outcome, dict):
        return outcome

    is_delivered = await deliverer.deliver(
        order, outcome, reporter=delivery_reporter(sink, order, settings=container.settings)
    )
    # Settled on BOTH outcomes, and CONSUMED on both — see settle for why a kit that could
    # not be delivered must not be refunded. This is reached only once the deliverer has
    # stopped asking for a retry, so a send that is coming back around raises past here and
    # settles nothing.
    await settle(
        container,
        order,
        outcome=SettlementOutcome.DELIVERED if is_delivered else SettlementOutcome.NOT_DELIVERED,
    )
    # Ended on BOTH outcomes. A non-retryable delivery failure is as terminal as a delivery:
    # the customer has been told, and leaving the session parked would answer their next
    # message with "still in the studio" about a run that has stopped.
    await deliverer.finish(order, reason="delivered" if is_delivered else "not_delivered")
    return {
        "order_id": str(order.id),
        "is_delivered": is_delivered,
        "gaps": len(outcome.gaps),
        "total_duration_ms": outcome.total_duration_ms,
        "total_cost_usd": round(outcome.total_cost_usd, 6),
        "is_name_verified": all(verdict.is_match for verdict in outcome.name_verdicts),
    }
