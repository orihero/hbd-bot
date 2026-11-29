"""The web and Mini App render job: generate the kit and keep it in the buyer's library.

WEB_AND_MINI_APP_BUILD_PLAN §4.3 item 1. The same :func:`~bayram.runtime.render.core.run_order`
as the bot's job — the same retry ladder, settlement, scopes and cancellation path — with a
deliverer that sends nothing. A web buyer reads their song from the archive (``/api/orders``,
``/m/…``), so for this job **the archive is the delivery**:

* the pipeline already copies every finished asset into object storage, but as an ARCHIVAL
  step whose failure is a logged gap — the Telegram send reads the local workspace and does not
  care. Here it is the only copy the buyer will ever be served, so :class:`LibraryDeliverer`
  checks each asset is in the archive and re-archives any that is not, from the workspace;
* the song and the lyric sheet are REQUIRED. A library entry without either is not a
  delivered kit: the failure is retryable like a refused send, and on the last attempt it is
  terminal with ``error.delivery_failed``. A missing greeting or cover is logged and tolerated,
  exactly as a gap is in the chat;
* settlement follows the Telegram rule unchanged: delivered and not-delivered both CONSUME,
  a failed render REFUNDS, a cancelled run settles nothing (see ``core.settle``).

It enqueues under the SAME deterministic ``job_id_for(order.id)`` as the bot's job, so two
submits for one order — from any surface — collapse into one job.

**A Mini App order is also copied into the bot chat** — afterwards, as its own best-effort job
(:mod:`bayram.runtime.render.chat_copy`), queued only once this run has returned delivered, so
nothing about that send can delay, fail or un-settle the library delivery.

**No aiogram, no Telegram call.** Progress goes to the order's Redis stream
(``render.progress_bus``, §4.3 item 2), end entry included, which the web process replays over
SSE; a context without Redis reports to a :class:`NullProgressSink`.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from arq.worker import Retry

from bayram.contracts import Err, GeneratedAsset, Kit, Order
from bayram.errors import StorageError
from bayram.logging import get_logger
from bayram.pipeline.assets import archive_assets, storage_key
from bayram.pipeline.events import NullProgressSink, PipelineStage, ProgressReporter, ProgressStatus
from bayram.pipeline.outcome import PipelineOutcome
from bayram.pipeline.worker import LIBRARY_JOB_NAME
from bayram.runtime.container import AppContainer
from bayram.runtime.render.chat_copy import enqueue_chat_copy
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
from bayram.runtime.render.progress_bus import StreamEndingDeliverer, stream_sink_for

__all__ = ["LIBRARY_JOB_NAME", "LibraryDeliverer", "deliver_to_library"]

_LOG = get_logger(__name__)

#: The locale key a buyer sees when their kit could not be kept. The same sentence a refused
#: Telegram send carries: from the buyer's side both mean "made, but not handed over".
_NOT_KEPT_KEY = "error.delivery_failed"


class LibraryDeliverer:
    """Keeps the finished kit in the archive. Sends nothing. A ``Deliverer``."""

    def __init__(self, *, ctx: Mapping[str, Any], container: AppContainer) -> None:
        self._ctx = ctx
        self._container = container

    @property
    def log_context(self) -> Mapping[str, object]:
        return {"target": "library"}

    async def deliver(
        self, order: Order, outcome: PipelineOutcome, *, reporter: ProgressReporter
    ) -> bool:
        settings = self._container.settings
        await reporter.emit(PipelineStage.DELIVERING, ProgressStatus.STARTED, now=utc_now())
        missing = await self._keep(outcome.kit)
        if not missing:
            await reporter.emit(PipelineStage.DELIVERING, ProgressStatus.SUCCEEDED, now=utc_now())
            _LOG.info("kit kept in the library", extra={"order_id": str(order.id)})
            return True
        error = StorageError(
            "the kit could not be kept in the library",
            context={"order_id": str(order.id), "missing": list(missing)},
            user_message_key=_NOT_KEPT_KEY,
        )
        _LOG.error(
            "kit could not be kept in the library",
            extra={
                **error.to_log_dict(),
                "attempt": attempt_number(self._ctx),
                "max_tries": settings.queue_max_tries,
            },
        )
        if error.is_retryable and not is_final_attempt(self._ctx, settings):
            raise Retry(defer=defer_seconds(self._ctx, settings))
        await reporter.emit(
            PipelineStage.DELIVERING, ProgressStatus.FAILED, now=utc_now(), error=error
        )
        return False

    async def explain_failure(self, order: Order, *, key: str) -> None:
        # Nothing to send: the buyer reads the failure from the order's state and its last
        # progress frame. Logged so the reason a library order ended is on record.
        _LOG.info(
            "library order ended without a kit",
            extra={"order_id": str(order.id), "user_message_key": key},
        )

    async def finish(self, order: Order, *, reason: EndReason) -> None:
        # No session to release: a web draft is not parked in an FSM.
        _LOG.info("library order finished", extra={"order_id": str(order.id), "reason": reason})

    async def _keep(self, kit: Kit) -> tuple[str, ...]:
        """Archive whatever is not archived yet. Returns the REQUIRED assets still missing."""
        storage = self._container.storage
        absent: list[GeneratedAsset] = []
        for asset in kit.all_assets:
            if isinstance(await storage.size(storage_key(kit.order_id, asset)), Err):
                absent.append(asset)
        if absent:
            await archive_assets(tuple(absent), order_id=kit.order_id, storage=storage)
        required = (kit.song, kit.lyric_sheet)
        still_missing: list[str] = []
        for asset in absent:
            if isinstance(await storage.size(storage_key(kit.order_id, asset)), Err):
                if asset in required:
                    still_missing.append(asset.kind.value)
                else:
                    _LOG.warning(
                        "an optional asset is not in the library",
                        extra={"order_id": str(kit.order_id), "kind": asset.kind.value},
                    )
        return tuple(still_missing)


async def deliver_to_library(ctx: Mapping[str, Any], order_id: str) -> dict[str, Any]:
    """Run one order end to end into the buyer's library. Returns a JSON-safe summary.

    Raises only ``arq.worker.Retry``, ``asyncio.CancelledError`` (re-raised untouched) and
    ``PipelineError`` when the worker was wired up wrong.
    """
    container = require(ctx, CONTAINER_CTX_KEY, AppContainer)
    order = await load_order(container, order_id)
    if isinstance(order, dict):
        return order
    deliverer = LibraryDeliverer(ctx=ctx, container=container)
    stream = stream_sink_for(ctx, order.id)
    if stream is None:
        summary = await run_order(container, order, NullProgressSink(), deliverer, ctx=ctx)
    else:
        summary = await run_order(
            container, order, stream, StreamEndingDeliverer(deliverer, stream), ctx=ctx
        )
    if summary.get("is_delivered") is True:
        # AFTER the run: settled, stream ended, kit archived. Never raises.
        await enqueue_chat_copy(ctx, order)
    return summary


assert deliver_to_library.__name__ == LIBRARY_JOB_NAME, (
    "the enqueue name and the job function have drifted apart; ARQ would never dispatch"
)
