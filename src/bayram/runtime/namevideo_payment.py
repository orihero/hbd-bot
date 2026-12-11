"""A settled name-video payment starts its video (NEW_YEAR_NAME_VIDEO_SPEC §10.4) — worker side.

Called by ``bayram.runtime.payme_jobs.notify_payment_settled`` for a ``namevideo`` intent,
BEFORE the song resume (a name video has no draft). It finds the purchase the payment settled
(``paid_key`` = the intent's idempotency key), builds the worker's own ``VideoPorts`` and hands
the rest to :func:`bayram.namevideo.paid.start_paid_video`, which the bot's inline rail shares.

A worker that is not wired for name videos keeps the payment as a credit rather than losing it.
Never raises.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Final

from bayram.checkout import PaymentIntent
from bayram.contracts import Language, is_err
from bayram.db.base import utc_now
from bayram.logging import get_logger
from bayram.namevideo.paid import PaidStart, PaidStartResult, start_paid_video
from bayram.namevideo.policy import resolve_name_video_policy
from bayram.namevideo.queue import ArqNameVideoQueue
from bayram.namevideo.service import VideoPorts
from bayram.runtime.container import AppContainer
from bayram.runtime.newyear_job import NEWYEAR_HOST_OK_CTX_KEY

__all__ = ["PaidVideoSettlement", "start_paid_name_video"]

_LOG = get_logger(__name__)
_REDIS_CTX_KEY: Final[str] = "redis"


@dataclass(frozen=True, slots=True)
class PaidVideoSettlement:
    result: PaidStartResult
    #: The buyer's interface language from the purchase, when it recorded one.
    language: Language | None = None


async def start_paid_name_video(
    ctx: Mapping[str, Any], container: AppContainer, intent: PaymentIntent
) -> PaidVideoSettlement:
    """Start the video ``intent`` paid for. See the module docstring. Never raises."""
    try:
        return await _start(ctx, container, intent)
    except Exception as exc:
        _LOG.error(
            "a settled name-video payment could not be processed",
            extra={
                "event": "namevideo.payment.crashed",
                "public_ref": intent.public_ref,
                "detail": type(exc).__name__,
            },
        )
        return PaidVideoSettlement(PaidStartResult(PaidStart.RETRY))


async def _start(
    ctx: Mapping[str, Any], container: AppContainer, intent: PaymentIntent
) -> PaidVideoSettlement:
    store = container.namevideo_purchases
    if store is None:
        _LOG.error(
            "a name-video payment settled on a worker with no purchase store",
            extra={"event": "namevideo.payment.unwired", "public_ref": intent.public_ref},
        )
        return PaidVideoSettlement(PaidStartResult(PaidStart.RETRY))
    found = await store.by_paid_key(intent.idempotency_key)
    if is_err(found):
        return PaidVideoSettlement(PaidStartResult(PaidStart.RETRY))
    row = found.value
    if row is None:
        _LOG.error(
            "a settled name-video payment has no purchase row",
            extra={"event": "namevideo.payment.no_purchase", "public_ref": intent.public_ref},
        )
        return PaidVideoSettlement(PaidStartResult(PaidStart.GONE))
    language = row.ui_language
    repo, offer, moderator = (
        container.namevideo_repo,
        container.namevideo_offer,
        container.newyear_moderator,
    )
    redis = ctx.get(_REDIS_CTX_KEY)
    if repo is None or offer is None or moderator is None or redis is None:
        if row.state == "paid":
            await store.to_credit(row.id, utc_now())
        _LOG.error(
            "a name-video payment settled on a worker that cannot make videos; kept as a credit",
            extra={"event": "namevideo.payment.cannot_render", "public_ref": intent.public_ref},
        )
        return PaidVideoSettlement(PaidStartResult(PaidStart.CREDIT), language)
    ports = VideoPorts(
        repo=repo,
        budget=container.namevideo_budget,
        queue=ArqNameVideoQueue(redis),
        moderator=moderator,
        offer=offer.current,
        clock=utc_now,
        purchases=store,
    )
    policy = resolve_name_video_policy(
        container.settings, host_ok=ctx.get(NEWYEAR_HOST_OK_CTX_KEY) is True
    )
    result = await start_paid_video(row.id, ports, policy)
    _LOG.info(
        "a settled name-video payment was considered",
        extra={
            "event": "namevideo.payment.considered",
            "public_ref": intent.public_ref,
            "purchase_id": str(row.id),
            "outcome": str(result.outcome),
        },
    )
    return PaidVideoSettlement(result, language)
