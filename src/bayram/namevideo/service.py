"""``request_video``: the ONE entry point bot and web use (NEW_YEAR_NAME_VIDEO_SPEC §2.8).

So the cap, the shared cache and the in-flight guard exist once. The order is the spec's:

1. enabled → 2. offered (template, then language) → 3. charge → 4. name (rules 1–5,
moderation, then the engine-display prediction) → 5. photo (dropped for a no-photo template,
else the light intake check) → 6. cache key (name-only) → 7. in flight (BEFORE any cache
path) → 8. own resend (no budget claim) → 9. shared cache hit (budget claim, ``insert_done``,
delivery-only enqueue) → 10. backlog → 11. budget (an ``Err`` fails OPEN) → 12. insert →
13. enqueue.

**Paid extras (§10.3).** When the budget denies and extras are on, the account's paid credit is
spent first (``claim_credit``); without one the request is stored as an offer and a
:class:`VideoOffer` is returned instead of the cap refusal. ``paid=PaidSlot(...)`` is the
settlement's call (``bayram.namevideo.paid``): no budget, no backlog, no offer.

**Never raises.** Anything unexpected is logged by type and answered ``UNAVAILABLE``.

**Logs never carry** the name, the cache key (a dictionary-recoverable hash of the name), the
photo bytes or their size (§2.8, §3.2).

**Light module** (§2.1).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Final
from uuid import UUID

from bayram.cards.text import CardTextModerator, NameRefusal, clean_name
from bayram.contracts import Language, is_err
from bayram.logging import get_logger
from bayram.namevideo.offer import Offer
from bayram.namevideo.photo_intake import PhotoProblem, check
from bayram.namevideo.policy import OFFER_TTL, NameVideoPolicy, VideoCharge, charge_for
from bayram.namevideo.ports import (
    NameVideoPurchaseStore,
    NameVideoRepo,
    NewPurchase,
    NewVideo,
    VideoBudgetStore,
    VideoChannel,
    VideoQueue,
    VideoStatus,
)
from bayram.namevideo.wire import cache_key, engine_display

__all__ = [
    "RESEND_MIN_GAP_S",
    "PaidSlot",
    "PhotoUpload",
    "VideoPorts",
    "VideoRefusal",
    "VideoRefusalCode",
    "VideoOffer",
    "VideoRequest",
    "VideoTicket",
    "default_lang_for",
    "request_video",
    "restore_paid_credit",
]

_LOGGER = get_logger(__name__)

#: One resend of the same video per 30 s (§2.8 step 8).
RESEND_MIN_GAP_S: Final[int] = 30


@dataclass(frozen=True, slots=True)
class VideoPorts:
    repo: NameVideoRepo
    #: ``None`` means unwired (dev): no cap.
    budget: VideoBudgetStore | None
    queue: VideoQueue
    #: The cards' ``DenylistModerator`` (one per process).
    moderator: CardTextModerator
    #: ``OfferReader(root).current``.
    offer: Callable[[], Offer]
    #: Aware UTC.
    clock: Callable[[], datetime]
    #: The paid-extras store (§10.2). ``None``: extras unwired, the cap refusal as before.
    purchases: NameVideoPurchaseStore | None = None


@dataclass(frozen=True, slots=True)
class PhotoUpload:
    """Already read into memory. **Never logged**, not even its size."""

    data: bytes
    mime: str

    def __repr__(self) -> str:  # a stray repr in a log line must not dump the bytes
        return "PhotoUpload(<redacted>)"


@dataclass(frozen=True, slots=True)
class VideoRequest:
    #: ``"tg:<id>"`` (``bayram.cards.wire.owner_key_for_telegram``).
    owner_key: str
    telegram_user_id: int
    channel: VideoChannel
    template_id: str
    #: ``None``: :func:`default_lang_for` the UI language over the offered languages.
    lang: str | None
    recipient_raw: str
    photo: PhotoUpload | None
    ui_language: Language
    #: Bot: the private chat. Web: ``None``.
    deliver_chat_id: int | None
    progress_message_id: int | None


@dataclass(frozen=True, slots=True)
class VideoTicket:
    video_id: UUID
    cached: bool
    status: VideoStatus


@dataclass(frozen=True, slots=True)
class VideoOffer:
    """The free video of the day is spent: this request is stored and may be BOUGHT (§10.3).

    The surface shows the price and a pay button for ``purchase_id``; nothing was rendered and
    nothing was charged.
    """

    purchase_id: UUID
    amount_minor: int
    currency: str
    #: When the next FREE video opens (``None`` when the budget is unwired).
    resets_at: datetime | None
    #: When this unpaid offer lapses and loses the name and the photo.
    valid_until: datetime


@dataclass(frozen=True, slots=True)
class PaidSlot:
    """``request_video``'s paid mode: the settled purchase this video is made from (§10.4)."""

    purchase_id: UUID


@dataclass(frozen=True, slots=True)
class _Admission:
    """Why this video may be made: today's free budget, or a payment (a credit or a slot)."""

    day_index: int | None = None
    purchase_id: UUID | None = None
    #: The purchase came from ``claim_credit`` here, so a failure here gives it back.
    from_credit: bool = False


class VideoRefusalCode(StrEnum):
    DISABLED = "disabled"
    UNKNOWN_TEMPLATE = "unknown_template"
    UNKNOWN_LANG = "unknown_lang"
    NAME = "name"
    PHOTO = "photo"
    DAILY_LIMIT = "daily_limit"
    BUSY = "busy"
    RESENT_RECENTLY = "resent_recently"
    QUEUE_FULL = "queue_full"
    UNAVAILABLE = "unavailable"
    PRICED = "priced"


@dataclass(frozen=True, slots=True)
class VideoRefusal:
    code: VideoRefusalCode
    #: ``NAME``: a ``NameRefusal`` value. ``PHOTO``: a ``PhotoProblem`` value.
    reason: str | None = None
    #: ``DAILY_LIMIT`` only.
    limit: int | None = None
    resets_at: datetime | None = None
    #: ``BUSY``: the in-flight video. ``RESENT_RECENTLY``: the video whose resend was throttled.
    video_id: UUID | None = None


def default_lang_for(ui_language: Language, languages: Sequence[str]) -> str:
    """RU → ``ru`` if offered; UZ_LATN/UZ_CYRL → ``uz`` if offered; else the first offered.

    ``""`` for an empty sequence (a template with no language is never offered, §2.5).
    """
    preferred = {
        Language.RU: "ru",
        Language.UZ_LATN: "uz",
        Language.UZ_CYRL: "uz",
    }.get(ui_language)
    if preferred is not None and preferred in languages:
        return preferred
    return languages[0] if languages else ""


def _refuse(
    code: VideoRefusalCode,
    req: VideoRequest,
    *,
    reason: str | None = None,
    limit: int | None = None,
    resets_at: datetime | None = None,
    video_id: UUID | None = None,
) -> VideoRefusal:
    _LOGGER.info(
        "name video refused",
        extra={
            "event": "namevideo.refused",
            "code": str(code),
            "reason": reason,
            "channel": req.channel,
        },
    )
    return VideoRefusal(code, reason=reason, limit=limit, resets_at=resets_at, video_id=video_id)


async def _refund(ports: VideoPorts, owner_key: str, day_index: int | None, video: str) -> None:
    if ports.budget is None or day_index is None:
        return
    refunded = await ports.budget.refund(owner_key, day_index=day_index)
    if is_err(refunded):
        _LOGGER.error(
            "a name-video budget refund failed",
            extra={"event": "namevideo.refund_failed", "video_id": video},
        )


async def request_video(
    req: VideoRequest,
    ports: VideoPorts,
    policy: NameVideoPolicy,
    *,
    paid: PaidSlot | None = None,
) -> VideoTicket | VideoRefusal | VideoOffer:
    """Start (or reuse) one name video. Never raises; see the module docstring."""
    try:
        return await _request_video(req, ports, policy, paid)
    except Exception as exc:
        # NOT ``_LOGGER.exception``: a traceback can carry the name being processed.
        _LOGGER.error(  # noqa: TRY400
            "request_video failed unexpectedly",
            extra={
                "event": "namevideo.request.crashed",
                "channel": req.channel,
                "detail": type(exc).__name__,
            },
        )
        return VideoRefusal(VideoRefusalCode.UNAVAILABLE)


async def _request_video(
    req: VideoRequest, ports: VideoPorts, policy: NameVideoPolicy, paid: PaidSlot | None
) -> VideoTicket | VideoRefusal | VideoOffer:
    # 1. Enabled?
    if not policy.enabled:
        return _refuse(VideoRefusalCode.DISABLED, req)

    # 2. Offered? The template, then the language (or the default for the UI language).
    offered = ports.offer().get(req.template_id)
    if offered is None:
        return _refuse(VideoRefusalCode.UNKNOWN_TEMPLATE, req)
    lang = (
        req.lang if req.lang is not None else default_lang_for(req.ui_language, offered.languages)
    )
    if lang not in offered.languages:
        return _refuse(VideoRefusalCode.UNKNOWN_LANG, req)

    # 3. Charge: THE switch point. Unreachable in v1 (a price forces enabled=False).
    if paid is None and charge_for(policy) is VideoCharge.PRICED:
        return _refuse(VideoRefusalCode.PRICED, req)

    # 4. Name: rules 1–5, moderation, then the engine's own spelling (§2.2 fact 7).
    cleaned = clean_name(req.recipient_raw, field="recipient")
    if isinstance(cleaned, NameRefusal):
        return _refuse(VideoRefusalCode.NAME, req, reason=str(cleaned))
    if not await ports.moderator.allows(cleaned.text):
        return _refuse(VideoRefusalCode.NAME, req, reason=str(NameRefusal.NOT_ALLOWED))
    display = engine_display(cleaned.text)
    if display is None:
        return _refuse(VideoRefusalCode.NAME, req, reason=str(NameRefusal.BAD_CHARS))

    # 5. Photo: dropped for a template without a photo slot, else the light intake check.
    photo = req.photo if offered.takes_photo else None
    if photo is not None:
        problem: PhotoProblem | None = check(photo.data, photo.mime)
        if problem is not None:
            return _refuse(VideoRefusalCode.PHOTO, req, reason=str(problem))

    # 6. Cache key: name-only renders only (a photo is never cached, owner decision 3).
    key = (
        cache_key(offered.entry.id, offered.version, lang, offered.entry.cta_position, display)
        if photo is None
        else None
    )

    # 7. In flight, BEFORE any cache path.
    in_flight = await ports.repo.in_flight(req.owner_key)
    if is_err(in_flight):
        return _refuse(VideoRefusalCode.UNAVAILABLE, req)
    if in_flight.value is not None:
        return _refuse(VideoRefusalCode.BUSY, req, video_id=in_flight.value)

    now = ports.clock()

    def new_video(day_index: int | None) -> NewVideo:
        return NewVideo(
            owner_key=req.owner_key,
            telegram_user_id=req.telegram_user_id,
            channel=req.channel,
            template_id=offered.entry.id,
            template_version=offered.version,
            lang=lang,
            ui_language=req.ui_language,
            recipient_name=display,
            cache_key=key,
            photo=None if photo is None else photo.data,
            photo_mime=None if photo is None else photo.mime.strip().lower(),
            budget_day_index=day_index,
        )

    def new_purchase() -> NewPurchase:
        return NewPurchase(
            owner_key=req.owner_key,
            telegram_user_id=req.telegram_user_id,
            channel=req.channel,
            template_id=offered.entry.id,
            template_version=offered.version,
            lang=lang,
            ui_language=req.ui_language,
            recipient_name=display,
            photo=None if photo is None else photo.data,
            photo_mime=None if photo is None else photo.mime.strip().lower(),
            amount_minor=policy.extra_price_minor,
            currency=policy.currency,
            valid_until=now + OFFER_TTL,
        )

    if key is not None:
        # 8. Own resend: this owner already has this exact video. No budget claim.
        owned = await ports.repo.find_owned_done(req.owner_key, key, now)
        if is_err(owned):
            return _refuse(VideoRefusalCode.UNAVAILABLE, req)
        if owned.value is not None:
            own_id = owned.value.id
            if req.deliver_chat_id is not None:
                claimed = await ports.repo.claim_resend(own_id, now, min_gap_s=RESEND_MIN_GAP_S)
                if is_err(claimed):
                    return _refuse(VideoRefusalCode.UNAVAILABLE, req)
                if not claimed.value:
                    return _refuse(VideoRefusalCode.RESENT_RECENTLY, req, video_id=own_id)
                queued = await ports.queue.enqueue(
                    own_id, req.deliver_chat_id, req.progress_message_id
                )
                if is_err(queued):
                    return _refuse(VideoRefusalCode.UNAVAILABLE, req)
            _log_ticket(req, own_id, lang, cached=True, has_photo=False)
            return VideoTicket(video_id=own_id, cached=True, status="done")

        # 9. Shared cache hit: a new video for THIS account, so it counts toward the cap.
        media = await ports.repo.find_media(key, now)
        if is_err(media):
            return _refuse(VideoRefusalCode.UNAVAILABLE, req)
        if media.value is not None:
            admitted = await _admit(req, ports, policy, now, paid, offer=new_purchase)
            if not isinstance(admitted, _Admission):
                return admitted
            expires_at = now + timedelta(days=policy.retention_days)
            inserted = await ports.repo.insert_done(
                new_video(admitted.day_index), media.value.id, now, expires_at
            )
            if is_err(inserted):
                await _give_back(ports, req.owner_key, admitted, now)
                return _refuse(VideoRefusalCode.UNAVAILABLE, req)
            if inserted.value is None:
                await _give_back(ports, req.owner_key, admitted, now)
                return await _busy(req, ports)
            video_id = inserted.value
            await _attach(ports, admitted, video_id, now)
            if req.deliver_chat_id is not None:
                await _deliver_cached(req, ports, video_id, now)
            _log_ticket(req, video_id, lang, cached=True, has_photo=False)
            return VideoTicket(video_id=video_id, cached=True, status="done")

    # 10. Global backlog (admission control). Nothing above renders, so it comes after. A PAID
    #     video is never refused for load (§10.3): the customer has already paid for it.
    if paid is None:
        backlog = await ports.repo.backlog()
        if is_err(backlog):
            return _refuse(VideoRefusalCode.UNAVAILABLE, req)
        if backlog.value >= policy.max_backlog:
            return _refuse(VideoRefusalCode.QUEUE_FULL, req)

    # 11. Budget, then (§10.3) a paid credit, then an offer. A budget Err fails OPEN (the cards'
    #     rule); the webapi limiter is the backstop.
    admitted = await _admit(req, ports, policy, now, paid, offer=new_purchase)
    if not isinstance(admitted, _Admission):
        return admitted

    # 12. Insert queued, with the photo bytes on the row until the render starts.
    inserted = await ports.repo.insert(new_video(admitted.day_index))
    if is_err(inserted):
        await _give_back(ports, req.owner_key, admitted, now)
        return _refuse(VideoRefusalCode.UNAVAILABLE, req)
    if inserted.value is None:
        await _give_back(ports, req.owner_key, admitted, now)
        return await _busy(req, ports)
    video_id = inserted.value
    await _attach(ports, admitted, video_id, now)

    # 13. Enqueue.
    queued = await ports.queue.enqueue(video_id, req.deliver_chat_id, req.progress_message_id)
    if is_err(queued):
        failed = await ports.repo.mark_failed(video_id, "enqueue", None, now)
        if is_err(failed):
            # Still ``queued``: the reaper fails AND refunds it, so no refund here.
            _LOGGER.error(
                "a name video that could not be queued could not be marked failed either; "
                "the reaper will fail and refund it",
                extra={"event": "namevideo.mark_failed_failed", "video_id": str(video_id)},
            )
        elif failed.value:
            await _refund(ports, req.owner_key, admitted.day_index, video=str(video_id))
            await restore_paid_credit(ports.purchases, video_id, now)
        return _refuse(VideoRefusalCode.UNAVAILABLE, req)

    _log_ticket(req, video_id, lang, cached=False, has_photo=photo is not None)
    return VideoTicket(video_id=video_id, cached=False, status="queued")


async def _admit(
    req: VideoRequest,
    ports: VideoPorts,
    policy: NameVideoPolicy,
    now: datetime,
    paid: PaidSlot | None,
    *,
    offer: Callable[[], NewPurchase],
) -> _Admission | VideoRefusal | VideoOffer:
    """Why this video may be made (§10.3), or the refusal/offer that says it may not.

    A paid slot needs nothing. Otherwise today's free budget (charge-first: of two racing claims
    exactly one is allowed); an ``Err`` fails open. Denied: with extras on, one of the account's
    paid credits, else the request is stored as an offer; with extras off, ``DAILY_LIMIT``.
    """
    if paid is not None:
        return _Admission(purchase_id=paid.purchase_id)
    if ports.budget is None:
        return _Admission()
    claim = await ports.budget.claim(req.owner_key, limit=policy.per_day, now=now)
    if is_err(claim):
        _LOGGER.warning(
            "the name-video budget could not be read; failing open",
            extra={"event": "namevideo.budget_unavailable", "channel": req.channel},
        )
        return _Admission()
    verdict = claim.value
    if verdict.allowed:
        return _Admission(day_index=verdict.day_index)
    store = ports.purchases
    if not policy.sells_extras or store is None:
        return _refuse(
            VideoRefusalCode.DAILY_LIMIT,
            req,
            limit=verdict.limit,
            resets_at=verdict.resets_at,
        )
    credit = await store.claim_credit(req.owner_key, now)
    if is_err(credit):
        return _refuse(VideoRefusalCode.UNAVAILABLE, req)
    if credit.value is not None:
        _LOGGER.info(
            "a paid name-video credit was spent",
            extra={"event": "namevideo.credit_spent", "channel": req.channel},
        )
        return _Admission(purchase_id=credit.value, from_credit=True)
    stored = offer()
    opened = await store.open_offer(stored, now)
    if is_err(opened):
        return _refuse(VideoRefusalCode.UNAVAILABLE, req)
    _LOGGER.info(
        "a paid name-video offer was made",
        extra={
            "event": "namevideo.offer_made",
            "purchase_id": str(opened.value),
            "template_id": req.template_id,
            "channel": req.channel,
            "has_photo": stored.photo is not None,
            "amount_minor": stored.amount_minor,
        },
    )
    return VideoOffer(
        purchase_id=opened.value,
        amount_minor=stored.amount_minor,
        currency=stored.currency,
        resets_at=verdict.resets_at,
        valid_until=stored.valid_until,
    )


async def _give_back(
    ports: VideoPorts, owner_key: str, admitted: _Admission, now: datetime
) -> None:
    """Undo an admission whose video was never inserted: the free budget, or a spent credit.
    A paid slot is the caller's to release (``bayram.namevideo.paid``)."""
    await _refund(ports, owner_key, admitted.day_index, video="")
    if admitted.from_credit and admitted.purchase_id is not None and ports.purchases is not None:
        returned = await ports.purchases.to_credit(admitted.purchase_id, now)
        if is_err(returned):
            _LOGGER.error(
                "a spent name-video credit could not be given back",
                extra={"event": "namevideo.credit_return_failed"},
            )


async def _attach(ports: VideoPorts, admitted: _Admission, video_id: UUID, now: datetime) -> None:
    """Record which video a payment bought, so its failure gives the payment back (§10.5)."""
    if admitted.purchase_id is None or ports.purchases is None:
        return
    attached = await ports.purchases.attach(admitted.purchase_id, video_id, now)
    if is_err(attached):
        _LOGGER.error(
            "a paid name video could not be linked to its payment",
            extra={"event": "namevideo.attach_failed", "video_id": str(video_id)},
        )


async def restore_paid_credit(
    purchases: NameVideoPurchaseStore | None, video_id: UUID, now: datetime
) -> None:
    """A video FAILED: if a payment bought it, that payment becomes a credit again (§10.5).
    A no-op for a free video. Never raises; a failure is logged (the money stays recorded on
    the intent and the purchase row, so an operator can still find it)."""
    if purchases is None:
        return
    restored = await purchases.restore_credit(video_id, now)
    if is_err(restored):
        _LOGGER.error(
            "a failed paid name video could not be turned back into a credit",
            extra={"event": "namevideo.credit_restore_failed", "video_id": str(video_id)},
        )
    elif restored.value:
        _LOGGER.info(
            "a failed paid name video was turned back into a credit",
            extra={"event": "namevideo.credit_restored", "video_id": str(video_id)},
        )


async def _busy(req: VideoRequest, ports: VideoPorts) -> VideoRefusal:
    winner = await ports.repo.in_flight(req.owner_key)
    winner_id = None if is_err(winner) else winner.value
    return _refuse(VideoRefusalCode.BUSY, req, video_id=winner_id)


async def _deliver_cached(
    req: VideoRequest, ports: VideoPorts, video_id: UUID, now: datetime
) -> None:
    """Delivery-only enqueue of a shared hit. An ``Err`` leaves the row ``done`` with
    ``delivery_error='network'``: the web can still show it (§2.8 step 9)."""
    claimed = await ports.repo.claim_resend(video_id, now, min_gap_s=RESEND_MIN_GAP_S)
    if is_err(claimed) or not claimed.value:
        await ports.repo.set_delivery_error(video_id, "network", now)
        return
    queued = await ports.queue.enqueue(video_id, req.deliver_chat_id, req.progress_message_id)
    if is_err(queued):
        await ports.repo.set_delivery_error(video_id, "network", now)


def _log_ticket(
    req: VideoRequest, video_id: UUID, lang: str, *, cached: bool, has_photo: bool
) -> None:
    _LOGGER.info(
        "name video requested",
        extra={
            "event": "namevideo.requested",
            "video_id": str(video_id),
            "template_id": req.template_id,
            "lang": lang,
            "channel": req.channel,
            "cached": cached,
            "has_photo": has_photo,
            "name_len": len(req.recipient_raw),
        },
    )
