"""Two ways to hand a finished order to the generator, behind one protocol.

Both do the same two things, in the same order, and the order matters: **persist, then
enqueue.** The job receives an order *id*, and its first act is to read that order back
out of the database. An enqueue that races the write produces a job that cannot find its
own order — which is exactly the failure the bot layer could not see, because it holds no
repository by design.

* :class:`ArqOrderSubmitter` is production: Redis, a deterministic job id, and ARQ's own
  refusal to queue a duplicate id, so double-tapping Confirm costs nothing.
* :class:`InProcessOrderSubmitter` runs the job as a background task in the bot process.
  It exists so the whole product can be demonstrated with no Redis and no worker — one
  command, one terminal — and it is refused outright in production.

**Where the kit goes is the target** (WEB_AND_MINI_APP_BUILD_PLAN §4.3 item 5):
``submit(order, target=TelegramTarget(chat_id, progress_message_id))`` queues the bot's
``generate_and_deliver``; ``submit(order, target=LibraryTarget())`` queues
``deliver_to_library``. Both use the same ``job_id_for(order.id)``, so two submits for one
order collapse into one job whichever surface made them. The bot's original call shape,
``submit(order, chat_id=…, progress_message_id=…)``, still works and means a
:class:`TelegramTarget` — the ``bayram.bot.ports.OrderSubmitter`` protocol is unchanged.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Final
from uuid import UUID

from arq import ArqRedis

from bayram.contracts import Err, KitRepository, Order, Result, err, ok
from bayram.errors import ConfigError, StorageError
from bayram.logging import get_logger
from bayram.pipeline.worker import KIT_JOB_NAME, LIBRARY_JOB_NAME, job_id_for
from bayram.runtime.render.targets import LibraryTarget, RenderTarget, TelegramTarget

__all__ = [
    "ArqOrderSubmitter",
    "InProcessOrderSubmitter",
    "JobRunner",
    "LibraryJobRunner",
    "LibraryTarget",
    "RenderTarget",
    "TelegramTarget",
    "resolve_target",
]

_LOG = get_logger(__name__)

#: What an in-process run is handed back instead of an ARQ job handle.
_INLINE_HANDLE: Final[str] = "inline"

#: ``(order_id, chat_id, progress_message_id) -> None``. What the queue would have called.
type JobRunner = Callable[[str, int, int], Awaitable[None]]

#: ``(order_id) -> None``. What the queue would have called for a :class:`LibraryTarget`.
type LibraryJobRunner = Callable[[str], Awaitable[None]]


def resolve_target(
    *,
    target: RenderTarget | None,
    chat_id: int | None,
    progress_message_id: int | None,
) -> RenderTarget:
    """One target from either call shape. Mixing the two, or half of the old one, is a bug.

    Raises ``TypeError`` — a programming error at the call site, like a wrong keyword, and not
    a run-time failure a customer could cause.
    """
    legacy = (chat_id, progress_message_id)
    if target is not None:
        if legacy != (None, None):
            raise TypeError("submit() takes either target= or chat_id/progress_message_id")
        return target
    if chat_id is None or progress_message_id is None:
        raise TypeError("submit() needs target=, or both chat_id and progress_message_id")
    return TelegramTarget(chat_id=chat_id, progress_message_id=progress_message_id)


async def _persist(repository: KitRepository, order: Order) -> Result[Order]:
    """Write the order before anyone can be asked to read it."""
    created = await repository.create_order(order)
    if isinstance(created, Err):
        _LOG.error("order could not be persisted", extra=created.error.to_log_dict())
    return created


class ArqOrderSubmitter:
    """Persists the order, then enqueues it. Satisfies ``bayram.bot.ports.OrderSubmitter``."""

    def __init__(self, redis: ArqRedis, repository: KitRepository) -> None:
        self._redis = redis
        self._repository = repository

    async def submit(
        self,
        order: Order,
        *,
        target: RenderTarget | None = None,
        chat_id: int | None = None,
        progress_message_id: int | None = None,
    ) -> Result[str]:
        resolved = resolve_target(
            target=target, chat_id=chat_id, progress_message_id=progress_message_id
        )
        created = await _persist(self._repository, order)
        if isinstance(created, Err):
            return created

        # ONE job id for every target, so a bot job and a library job for the same order
        # collapse into whichever was queued first (WEB_AND_MINI_APP_BUILD_PLAN §4.3 item 1).
        job_id = job_id_for(order.id)
        try:
            if isinstance(resolved, TelegramTarget):
                job = await self._redis.enqueue_job(
                    KIT_JOB_NAME,
                    str(order.id),
                    resolved.chat_id,
                    resolved.progress_message_id,
                    _job_id=job_id,
                )
            else:
                job = await self._redis.enqueue_job(LIBRARY_JOB_NAME, str(order.id), _job_id=job_id)
        except (TimeoutError, OSError) as exc:
            return err(
                StorageError(
                    "could not reach Redis to enqueue the order",
                    context={"order_id": str(order.id), "job_id": job_id},
                    cause=exc,
                )
            )
        if job is None:
            # ARQ returns None when the id is already queued. That is the idempotency
            # guarantee doing its job, not a failure: the first press is already running.
            _LOG.info(
                "order was already queued; ignoring the duplicate",
                extra={"order_id": str(order.id), "job_id": job_id},
            )
            return ok(job_id)
        return ok(job.job_id)


class InProcessOrderSubmitter:
    """Runs the job inline, in a background task. Demo and local development only."""

    def __init__(
        self,
        repository: KitRepository,
        runner: JobRunner,
        *,
        is_production: bool = False,
        library_runner: LibraryJobRunner | None = None,
    ) -> None:
        if is_production:
            raise ConfigError(
                "the in-process submitter cannot run in production; configure Redis and "
                "run the ARQ worker instead",
                context={"submitter": type(self).__name__},
            )
        self._repository = repository
        self._runner = runner
        self._library_runner = library_runner
        self._tasks: set[asyncio.Task[None]] = set()

    @property
    def in_flight(self) -> int:
        return len(self._tasks)

    async def submit(
        self,
        order: Order,
        *,
        target: RenderTarget | None = None,
        chat_id: int | None = None,
        progress_message_id: int | None = None,
    ) -> Result[str]:
        resolved = resolve_target(
            target=target, chat_id=chat_id, progress_message_id=progress_message_id
        )
        if isinstance(resolved, LibraryTarget) and self._library_runner is None:
            # Refused BEFORE the write: a persisted order nobody will ever run is worse than
            # an honest refusal the caller can report.
            return err(
                ConfigError(
                    "the in-process submitter was built without a library runner",
                    context={"order_id": str(order.id)},
                )
            )
        created = await _persist(self._repository, order)
        if isinstance(created, Err):
            return created

        if isinstance(resolved, TelegramTarget):
            run = self._run(order.id, resolved.chat_id, resolved.progress_message_id)
            name = f"{KIT_JOB_NAME}:{order.id}"
        else:
            run = self._run_library(order.id)
            name = f"{LIBRARY_JOB_NAME}:{order.id}"
        task = asyncio.create_task(run, name=name)
        # Held so the loop cannot garbage-collect a running task mid-flight, and
        # discarded on completion so the set does not grow for the life of the process.
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return ok(_INLINE_HANDLE)

    async def drain(self) -> None:
        """Wait for every in-flight job. Used by the demo; harmless anywhere else."""
        if self._tasks:
            await asyncio.gather(*tuple(self._tasks), return_exceptions=True)

    async def _run(self, order_id: UUID, chat_id: int, progress_message_id: int) -> None:
        """A background task must never die silently, so its failure is logged in full."""
        try:
            await self._runner(str(order_id), chat_id, progress_message_id)
        except Exception:
            _LOG.exception(
                "in-process job failed",
                extra={"order_id": str(order_id), "chat_id": chat_id},
            )

    async def _run_library(self, order_id: UUID) -> None:
        """:meth:`_run`'s twin for a :class:`LibraryTarget`. Logs every failure in full."""
        runner = self._library_runner
        if runner is None:  # refused in ``submit``; kept so the type checker can see it
            return
        try:
            await runner(str(order_id))
        except Exception:
            _LOG.exception("in-process library job failed", extra={"order_id": str(order_id)})
