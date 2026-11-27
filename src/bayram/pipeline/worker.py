"""The ARQ seam's shared vocabulary — and a TEST-ONLY job that skips settlement.

**:func:`generate_kit` and :func:`build_worker_settings` are test-only**
(WEB_AND_MINI_APP_BUILD_PLAN §4.3 item 1). No process registers them: production runs
``bayram.runtime.render.core.run_order`` through ``generate_and_deliver`` (the bot) or
``deliver_to_library`` (web and Mini App). :func:`generate_kit` never settles the order's
credit, so a failed run never refunds; building on it would sell songs that cost nothing when
they fail and nothing when they succeed. Both refuse to run with ``environment=prod``. What the
rest of the system imports from here is the vocabulary: :data:`KIT_JOB_NAME`,
:data:`LIBRARY_JOB_NAME` and :func:`job_id_for`.

The job itself is thin on purpose. It looks the order up, hands it to ``KitPipeline`` and
translates the ``Result`` into something ARQ understands. All the judgement lives in the
orchestrator, so the queue can be swapped without touching a decision.

Job-level retry is reserved for *retryable* failures only, and it is safe precisely because
the pipeline replays a finished kit instead of rebuilding one: a deferred re-run of a job
whose song already landed costs a database read.

Enqueue with ``job_id_for(order_id)``. ARQ refuses to queue a job whose id is already
present, which makes double-tapping the button in Telegram a no-op rather than two songs.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from typing import Any, Final
from uuid import UUID

from arq.connections import RedisSettings
from arq.worker import Retry

from bayram.config import Settings
from bayram.contracts import Err, KitRepository
from bayram.errors import ConfigError, PipelineError
from bayram.logging import get_logger
from bayram.pipeline.orchestrator import KitPipeline

__all__ = [
    "JOB_NAME",
    "KIT_JOB_NAME",
    "LIBRARY_JOB_NAME",
    "job_id_for",
    "generate_kit",
    "build_worker_settings",
    "PIPELINE_CTX_KEY",
    "REPOSITORY_CTX_KEY",
]

_LOGGER = get_logger(__name__)

JOB_NAME: Final[str] = "generate_kit"

#: The name of the RUNTIME job that renders a kit and delivers it — ``runtime.jobs``'s
#: ``generate_and_deliver``, which wraps :func:`generate_kit` with delivery and the session
#: un-park. ARQ dispatches by function NAME, so every process that enqueues one and the
#: process that runs them must agree on this exact string, and ``runtime.jobs`` asserts it
#: against the function itself at import.
#:
#: **It lives HERE, in a module that imports nothing from ``bayram.runtime``, to keep an
#: import cycle from existing.** It was defined in ``runtime.jobs`` while that module was the
#: only producer. ``runtime.submitter`` imports it at module scope; ``runtime.jobs`` imports
#: ``runtime.payme_jobs``, which imports ``runtime.render_resume``, which needs the submitter
#: — so with the constant still in ``jobs``, the submitter's import would run while ``jobs``
#: was half-executed and had not yet reached the assignment. The alternative to moving it was
#: for ``render_resume`` to restate the name and hand-roll persist-then-enqueue, which is
#: exactly what ``runtime.submitter``'s docstring forbids: an enqueue that races the write
#: produces a job that cannot find its own order. **The constant moves so that the SEQUENCE
#: is not duplicated.**
KIT_JOB_NAME: Final[str] = "generate_and_deliver"

#: The name of the RUNTIME job that renders a web or Mini App order into the buyer's library
#: — ``runtime.render.library.deliver_to_library``. Here, beside :data:`KIT_JOB_NAME`, for the
#: same import-cycle reason. It is enqueued under the SAME :func:`job_id_for` id as the bot's
#: job, so a bot job and a library job for one order collapse into one (§4.3 item 1).
LIBRARY_JOB_NAME: Final[str] = "deliver_to_library"
PIPELINE_CTX_KEY: Final[str] = "pipeline"
REPOSITORY_CTX_KEY: Final[str] = "repository"
SETTINGS_CTX_KEY: Final[str] = "settings"


def job_id_for(order_id: UUID | str) -> str:
    """Deterministic ARQ job id, so one order can only ever be queued once."""
    return f"{JOB_NAME}:{order_id}"


def _require[T](ctx: Mapping[str, Any], key: str, expected: type[T]) -> T:
    value = ctx.get(key)
    if not isinstance(value, expected):
        raise PipelineError(
            f"worker context is missing a usable '{key}'",
            context={"key": key, "found": type(value).__name__},
        )
    return value


def _defer_seconds(ctx: Mapping[str, Any], settings: Settings) -> float:
    attempt = ctx.get("job_try", 1)
    tries = attempt if isinstance(attempt, int) and attempt > 0 else 1
    return settings.provider_backoff_base_s * tries


def _refuse_in_production(settings: Settings) -> None:
    """The guard on the test-only seam: it settles nothing, so it must never run for real."""
    if settings.is_production:
        raise ConfigError(
            "pipeline.worker.generate_kit is test-only: it never settles the credit, so a "
            "failed run never refunds; production runs runtime.render.core.run_order",
            context={"environment": settings.environment},
        )


async def generate_kit(ctx: Mapping[str, Any], order_id: str) -> dict[str, Any]:
    """TEST-ONLY. Build the celebration kit for one order. Returns a JSON-safe summary.

    **Do not build on this** (WEB_AND_MINI_APP_BUILD_PLAN §4.3 item 1): it skips settlement,
    so a failed run never refunds. Refuses to run with ``environment=prod``.

    Raises only ``arq.worker.Retry`` (deliberately, to defer a retryable failure) and
    ``PipelineError`` when the worker was wired up wrong — a startup bug, not a run-time one.
    """
    settings = _require(ctx, SETTINGS_CTX_KEY, Settings)
    _refuse_in_production(settings)
    pipeline = _require(ctx, PIPELINE_CTX_KEY, KitPipeline)
    repository = ctx.get(REPOSITORY_CTX_KEY)
    if not isinstance(repository, KitRepository):
        raise PipelineError(
            "worker context is missing a usable 'repository'",
            context={"found": type(repository).__name__},
        )

    try:
        identifier = UUID(order_id)
    except ValueError as exc:
        raise PipelineError(
            "job was queued with an order id that is not a UUID",
            context={"order_id": order_id},
            cause=exc,
        ) from exc

    found = await repository.get_order(identifier)
    if isinstance(found, Err):
        _LOGGER.error("order not found for job", extra=found.error.to_log_dict())
        return {"order_id": order_id, "is_delivered": False, "error": found.error.error_code}

    outcome = await pipeline.run(found.value)
    if isinstance(outcome, Err):
        if outcome.error.is_retryable:
            raise Retry(defer=_defer_seconds(ctx, settings))
        return {
            "order_id": order_id,
            "is_delivered": False,
            "error": outcome.error.error_code,
            "user_message_key": outcome.error.user_message_key,
        }

    result = outcome.value
    return {
        "order_id": order_id,
        "is_delivered": True,
        "gaps": len(result.gaps),
        "total_duration_ms": result.total_duration_ms,
        "total_cost_usd": round(result.total_cost_usd, 6),
        "is_name_verified": all(verdict.is_match for verdict in result.name_verdicts),
    }


def build_worker_settings(
    *,
    settings: Settings,
    build_dependencies: Callable[[], Awaitable[Mapping[str, Any]]],
) -> type[Any]:
    """TEST-ONLY. An ARQ ``WorkerSettings`` hosting :func:`generate_kit` and nothing else.

    The real worker is ``bayram.runtime.jobs.build_kit_worker_settings``. Refuses to build
    with ``environment=prod``.

    ``build_dependencies`` returns the providers, repository and pipeline; it is awaited
    once at worker startup so no connection is opened at import time.
    """

    _refuse_in_production(settings)

    async def startup(ctx: dict[str, Any]) -> None:
        ctx.update(await build_dependencies())
        ctx.setdefault(SETTINGS_CTX_KEY, settings)
        _LOGGER.info("worker started", extra={"concurrency": settings.worker_concurrency})

    class WorkerSettings:
        functions = [generate_kit]
        redis_settings = RedisSettings.from_dsn(settings.redis_url)
        max_jobs = settings.worker_concurrency
        job_timeout = settings.queue_job_timeout_s
        keep_result = settings.queue_result_ttl_s
        on_startup = staticmethod(startup)

    return WorkerSettings
