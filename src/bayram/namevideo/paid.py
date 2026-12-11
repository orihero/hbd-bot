"""Start the video a settled payment bought (NEW_YEAR_NAME_VIDEO_SPEC §10.4) — D17 for name videos.

One function, :func:`start_paid_video`, shared by the worker's settlement job
(``bayram.runtime.namevideo_payment``) and the bot's inline (stub) rail, so "a payment landed,
make the video" exists once:

1. ``claim_paid`` (``paid → used``, conditional): a retried job or a racing second caller finds
   the row already claimed and starts nothing (claim before act, the D17 ordering);
2. the stored request goes through :func:`bayram.namevideo.service.request_video` in PAID mode
   (no budget, no backlog, no offer; the offer re-check, the name rules, the cache and the
   in-flight guard as usual), which links the purchase to the new video;
3. ``BUSY`` (the buyer has another video in flight) releases the claim (``used → paid``) and
   answers :attr:`PaidStart.RETRY`; any other refusal keeps the money as a credit
   (:attr:`PaidStart.CREDIT`) that the buyer's next request spends.

**Never raises. Never logs the name.** **Light module** (§2.1).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Final
from uuid import UUID

from bayram.contracts import Language, is_err
from bayram.logging import get_logger
from bayram.namevideo.policy import NameVideoPolicy
from bayram.namevideo.service import (
    PaidSlot,
    PhotoUpload,
    VideoOffer,
    VideoPorts,
    VideoRefusal,
    VideoRefusalCode,
    VideoRequest,
    request_video,
)

__all__ = ["PaidStart", "PaidStartResult", "start_paid_video"]

_LOGGER = get_logger(__name__)
_DEFAULT_UI: Final[Language] = Language.UZ_LATN


class PaidStart(StrEnum):
    #: The paid video was started now (``video_id`` is set).
    STARTED = "started"
    #: An earlier call already started it (a retried job); nothing was done.
    ALREADY_STARTED = "already_started"
    #: The paid request cannot be made (withdrawn template, switched off, name refused, photo
    #: purged, …): the payment is kept as a credit for the buyer's next request.
    CREDIT = "credit"
    #: Not now (the buyer has another video in flight, or the database answered Err): try again.
    RETRY = "retry"
    #: No such purchase, or not a paid one.
    GONE = "gone"


@dataclass(frozen=True, slots=True)
class PaidStartResult:
    outcome: PaidStart
    video_id: UUID | None = None
    #: The request's refusal, for a ``CREDIT``/``RETRY`` that came from ``request_video``.
    refusal: VideoRefusal | None = None


async def start_paid_video(
    purchase_id: UUID,
    ports: VideoPorts,
    policy: NameVideoPolicy,
    *,
    progress_message_id: int | None = None,
) -> PaidStartResult:
    """Make the video ``purchase_id`` paid for. See the module docstring. Never raises."""
    try:
        return await _start(purchase_id, ports, policy, progress_message_id)
    except Exception as exc:
        _LOGGER.error(  # noqa: TRY400 -- the type name only; a traceback could carry the name
            "starting a paid name video failed unexpectedly",
            extra={
                "event": "namevideo.paid.crashed",
                "purchase_id": str(purchase_id),
                "detail": type(exc).__name__,
            },
        )
        return PaidStartResult(PaidStart.RETRY)


async def _start(
    purchase_id: UUID,
    ports: VideoPorts,
    policy: NameVideoPolicy,
    progress_message_id: int | None,
) -> PaidStartResult:
    store = ports.purchases
    if store is None:
        _LOGGER.error(
            "a paid name video cannot be started: the purchase store is not wired",
            extra={"event": "namevideo.paid.unwired", "purchase_id": str(purchase_id)},
        )
        return PaidStartResult(PaidStart.RETRY)
    found = await store.get(purchase_id)
    if is_err(found):
        return PaidStartResult(PaidStart.RETRY)
    row = found.value
    if row is None:
        return PaidStartResult(PaidStart.GONE)
    if row.state == "used":
        return PaidStartResult(PaidStart.ALREADY_STARTED, video_id=row.video_id)
    if row.state == "credit":
        return PaidStartResult(PaidStart.CREDIT)
    if row.state != "paid":
        # ``awaiting``/``expired``: the settlement that would have paid it has not committed.
        return PaidStartResult(PaidStart.RETRY)
    now = ports.clock()
    claimed = await store.claim_paid(purchase_id, now)
    if is_err(claimed):
        return PaidStartResult(PaidStart.RETRY)
    if not claimed.value:
        return PaidStartResult(PaidStart.ALREADY_STARTED)

    async def keep_as_credit(refusal: VideoRefusal | None = None) -> PaidStartResult:
        await store.to_credit(purchase_id, now)
        _LOGGER.info(
            "a paid name video could not be made; the payment is kept as a credit",
            extra={
                "event": "namevideo.paid.credited",
                "purchase_id": str(purchase_id),
                "code": None if refusal is None else str(refusal.code),
            },
        )
        return PaidStartResult(PaidStart.CREDIT, refusal=refusal)

    if (
        row.recipient_name is None
        or row.template_id is None
        or row.lang is None
        or row.telegram_user_id is None
    ):
        return await keep_as_credit()
    photo: PhotoUpload | None = None
    if row.has_photo:
        held = await store.get_photo(purchase_id)
        if is_err(held):
            await store.release_paid(purchase_id, now)
            return PaidStartResult(PaidStart.RETRY)
        if held.value is None:
            # The face is gone (safety net, erasure): never render it without the face.
            return await keep_as_credit()
        data, mime = held.value
        photo = PhotoUpload(data=data, mime=mime)
    outcome = await request_video(
        VideoRequest(
            owner_key=row.owner_key,
            telegram_user_id=row.telegram_user_id,
            channel=row.channel,
            template_id=row.template_id,
            lang=row.lang,
            recipient_raw=row.recipient_name,
            photo=photo,
            ui_language=row.ui_language or _DEFAULT_UI,
            # The bot's buyer gets the video in the chat; a web buyer's page polls it.
            deliver_chat_id=row.telegram_user_id if row.channel == "bot" else None,
            progress_message_id=progress_message_id if row.channel == "bot" else None,
        ),
        ports,
        policy,
        paid=PaidSlot(purchase_id),
    )
    if isinstance(outcome, VideoRefusal):
        if outcome.code is VideoRefusalCode.BUSY:
            await store.release_paid(purchase_id, now)
            return PaidStartResult(PaidStart.RETRY, refusal=outcome)
        return await keep_as_credit(outcome)
    if isinstance(outcome, VideoOffer):  # unreachable in paid mode; never lose the money
        return await keep_as_credit()
    # Idempotent: ``request_video`` links a new video already; an own-resend ticket is linked here.
    await store.attach(purchase_id, outcome.video_id, now)
    _LOGGER.info(
        "a paid name video was started",
        extra={
            "event": "namevideo.paid.started",
            "purchase_id": str(purchase_id),
            "video_id": str(outcome.video_id),
            "cached": outcome.cached,
            "channel": row.channel,
        },
    )
    return PaidStartResult(PaidStart.STARTED, video_id=outcome.video_id)
