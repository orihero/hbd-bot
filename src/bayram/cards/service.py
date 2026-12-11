"""``request_card``: the ONE entry point bot and web use (NEW_YEAR_CARDS_SPEC §2.8).

So the cap, the cache and the in-flight guard exist once. The order of checks is the spec's,
and it matters:

1. enabled → 2. style known → 3. charge → 4. names (rules 1–5, then moderation) →
5. locale and hash → 6. in flight (BEFORE the cache, so a hit cannot bypass it) →
7. cache hit (no budget claim; a throttled delivery-only resend) → 8. global backlog →
9. budget claim (an ``Err`` fails OPEN) → 10. insert (the partial unique index is the atomic
in-flight guard) → 11. enqueue.

**Never raises.** Anything unexpected is logged and answered ``UNAVAILABLE``.

**Logs never carry a name** (§3.2): card id, style id, channel and lengths only.

**Light module** (§2.1): no PIL, numpy, aiogram, sqlalchemy or ``bayram.db``.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Final, Literal
from uuid import UUID

from bayram.cards.catalogue import CARD_LOCALES, RENDERER_VERSION, CardLocale, style
from bayram.cards.policy import CardCharge, NewYearCardPolicy, charge_for
from bayram.cards.ports import (
    BudgetVerdict,
    CardBudgetStore,
    CardChannel,
    CardQueue,
    CardStatus,
    NewCard,
    NewYearCardRepo,
)
from bayram.cards.text import (
    CardName,
    CardTextModerator,
    NameRefusal,
    card_locale_for,
    clean_name,
)
from bayram.cards.wire import render_hash
from bayram.contracts import Language, is_err
from bayram.logging import get_logger

__all__ = [
    "RESEND_MIN_GAP_S",
    "CardPorts",
    "CardRefusal",
    "CardRefusalCode",
    "CardRequest",
    "CardTicket",
    "request_card",
]

_LOGGER = get_logger(__name__)

#: One bot resend per card per 30 s (§2.8 step 7, §2.9).
RESEND_MIN_GAP_S: Final[int] = 30


@dataclass(frozen=True, slots=True)
class CardPorts:
    repo: NewYearCardRepo
    #: ``None`` means unwired (dev): no cap.
    budget: CardBudgetStore | None
    queue: CardQueue
    moderator: CardTextModerator
    #: Aware UTC.
    clock: Callable[[], datetime]


@dataclass(frozen=True, slots=True)
class CardRequest:
    #: ``"tg:<telegram_user_id>"`` (``wire.owner_key_for_telegram``).
    owner_key: str
    telegram_user_id: int
    channel: CardChannel
    style_id: str
    recipient_raw: str
    sender_raw: str | None
    #: Stored on the row: captions and failure copy are in the UI language.
    ui_language: Language
    #: One of the four card locales, or ``None`` for :func:`card_locale_for`'s choice.
    locale_override: str | None
    #: Bot: the private chat. Web: ``None``.
    deliver_chat_id: int | None
    progress_message_id: int | None


@dataclass(frozen=True, slots=True)
class CardTicket:
    card_id: UUID
    cached: bool
    status: CardStatus


class CardRefusalCode(StrEnum):
    DISABLED = "disabled"
    UNKNOWN_STYLE = "unknown_style"
    NAME = "name"
    DAILY_LIMIT = "daily_limit"
    BUSY = "busy"
    #: Bot only: the same card (a cache hit) was resent under ``RESEND_MIN_GAP_S`` ago. Not
    #: BUSY: nothing is being drawn, and the card is already in the chat.
    RESENT_RECENTLY = "resent_recently"
    QUEUE_FULL = "queue_full"
    UNAVAILABLE = "unavailable"
    PRICED = "priced"


@dataclass(frozen=True, slots=True)
class CardRefusal:
    code: CardRefusalCode
    #: ``NAME`` only: ``"recipient"`` or ``"sender"``.
    field: str | None = None
    #: ``NAME`` only.
    reason: NameRefusal | None = None
    #: ``DAILY_LIMIT`` only.
    limit: int | None = None
    resets_at: datetime | None = None
    #: ``BUSY``: the in-flight card. ``RESENT_RECENTLY``: the cached card whose resend was
    #: throttled.
    card_id: UUID | None = None


def _refuse(
    code: CardRefusalCode,
    req: CardRequest,
    *,
    field: str | None = None,
    reason: NameRefusal | None = None,
    limit: int | None = None,
    resets_at: datetime | None = None,
    card_id: UUID | None = None,
) -> CardRefusal:
    _LOGGER.info(
        "New Year card refused",
        extra={
            "event": "newyear.request.refused",
            "code": str(code),
            "style_id": req.style_id if style(req.style_id) is not None else None,
            "channel": req.channel,
        },
    )
    return CardRefusal(
        code, field=field, reason=reason, limit=limit, resets_at=resets_at, card_id=card_id
    )


def _blank(value: str | None) -> bool:
    return value is None or not value.strip()


_LOCALE_BY_VALUE: Final[dict[str, CardLocale]] = {locale: locale for locale in CARD_LOCALES}


def _pick_locale(req: CardRequest, recipient: CardName) -> CardLocale:
    """The explicit web override when it names a card locale (§5.4), else §2.5's choice."""
    override = _LOCALE_BY_VALUE.get(req.locale_override or "")
    return override if override is not None else card_locale_for(req.ui_language, recipient)


async def _refund(ports: CardPorts, owner_key: str, day_index: int | None, card: str) -> None:
    if ports.budget is None or day_index is None:
        return
    refunded = await ports.budget.refund(owner_key, day_index=day_index)
    if is_err(refunded):
        _LOGGER.error(
            "a New Year card budget refund failed",
            extra={"event": "newyear.refund_failed", "card_id": card, **refunded.error.context},
        )


async def request_card(
    req: CardRequest, ports: CardPorts, policy: NewYearCardPolicy
) -> CardTicket | CardRefusal:
    """Start (or reuse) one personalised card. Never raises; see the module docstring."""
    try:
        return await _request_card(req, ports, policy)
    except Exception as exc:
        # NOT ``_LOGGER.exception``: a traceback or exception message can carry the name it
        # was processing, and names never reach a log (§3.2). The type is enough to triage.
        _LOGGER.error(  # noqa: TRY400
            "request_card failed unexpectedly",
            extra={
                "event": "newyear.request.crashed",
                "channel": req.channel,
                "detail": type(exc).__name__,
            },
        )
        return CardRefusal(CardRefusalCode.UNAVAILABLE)


async def _request_card(
    req: CardRequest, ports: CardPorts, policy: NewYearCardPolicy
) -> CardTicket | CardRefusal:
    # 1. Enabled?
    if not policy.enabled:
        return _refuse(CardRefusalCode.DISABLED, req)

    # 2. Style known? (``style`` applies STYLE_ID_PATTERN.)
    card_style = style(req.style_id)
    if card_style is None:
        return _refuse(CardRefusalCode.UNKNOWN_STYLE, req)

    # 3. Charge: THE switch point (§2.10). Unreachable in v1 (a price forces enabled=False).
    if charge_for(policy) is CardCharge.PRICED:
        return _refuse(CardRefusalCode.PRICED, req)

    # 4. Names: rules 1–5, then rule 6 (moderation).
    recipient = clean_name(req.recipient_raw, field="recipient")
    if isinstance(recipient, NameRefusal):
        return _refuse(CardRefusalCode.NAME, req, field="recipient", reason=recipient)
    sender: CardName | None = None
    if req.sender_raw is not None and req.sender_raw.strip():
        cleaned = clean_name(req.sender_raw, field="sender")
        if isinstance(cleaned, NameRefusal):
            return _refuse(CardRefusalCode.NAME, req, field="sender", reason=cleaned)
        sender = cleaned
    named: tuple[tuple[Literal["recipient", "sender"], CardName | None], ...] = (
        ("recipient", recipient),
        ("sender", sender),
    )
    for field, name in named:
        if name is not None and not await ports.moderator.allows(name.text):
            return _refuse(CardRefusalCode.NAME, req, field=field, reason=NameRefusal.NOT_ALLOWED)

    # 5. Locale and hash.
    locale = _pick_locale(req, recipient)
    sender_text = sender.text if sender is not None else None
    card_hash = render_hash(
        style_id=card_style.id, locale=locale, recipient=recipient.text, sender=sender_text
    )

    # 6. In flight, BEFORE the cache.
    in_flight = await ports.repo.in_flight(req.owner_key)
    if is_err(in_flight):
        return _refuse(CardRefusalCode.UNAVAILABLE, req)
    if in_flight.value is not None:
        return _refuse(CardRefusalCode.BUSY, req, card_id=in_flight.value)

    now = ports.clock()

    # 7. Cache hit: no budget claim.
    found = await ports.repo.find_done(req.owner_key, card_hash, now)
    if is_err(found):
        return _refuse(CardRefusalCode.UNAVAILABLE, req)
    if found.value is not None:
        cached_id = found.value.id
        if req.deliver_chat_id is not None:
            claimed = await ports.repo.claim_resend(cached_id, now, min_gap_s=RESEND_MIN_GAP_S)
            if is_err(claimed):
                return _refuse(CardRefusalCode.UNAVAILABLE, req)
            if not claimed.value:
                return _refuse(CardRefusalCode.RESENT_RECENTLY, req, card_id=cached_id)
            queued = await ports.queue.enqueue(
                cached_id, req.deliver_chat_id, req.progress_message_id
            )
            if is_err(queued):
                return _refuse(CardRefusalCode.UNAVAILABLE, req)
        _log_ticket(req, cached_id, cached=True)
        return CardTicket(card_id=cached_id, cached=True, status="done")

    # 8. Global backlog (admission control).
    backlog = await ports.repo.backlog()
    if is_err(backlog):
        return _refuse(CardRefusalCode.UNAVAILABLE, req)
    if backlog.value >= policy.max_backlog:
        return _refuse(CardRefusalCode.QUEUE_FULL, req)

    # 9. Budget. An Err fails OPEN (as lyric_budget does); the webapi limiter is the backstop.
    day_index: int | None = None
    if ports.budget is not None:
        claim = await ports.budget.claim(req.owner_key, limit=policy.per_day, now=now)
        if is_err(claim):
            _LOGGER.warning(
                "the New Year card budget could not be read; failing open",
                extra={"event": "newyear.budget_unavailable", "channel": req.channel},
            )
        else:
            verdict: BudgetVerdict = claim.value
            if not verdict.allowed:
                return _refuse(
                    CardRefusalCode.DAILY_LIMIT,
                    req,
                    limit=verdict.limit,
                    resets_at=verdict.resets_at,
                )
            day_index = verdict.day_index

    # 10. Insert: the partial unique index is the atomic in-flight guard.
    inserted = await ports.repo.insert(
        NewCard(
            owner_key=req.owner_key,
            telegram_user_id=req.telegram_user_id,
            channel=req.channel,
            style_id=card_style.id,
            locale=locale,
            ui_language=req.ui_language,
            recipient_name=recipient.text,
            sender_name=sender_text,
            render_hash=card_hash,
            renderer_version=RENDERER_VERSION,
            budget_day_index=day_index,
        )
    )
    if is_err(inserted):
        await _refund(ports, req.owner_key, day_index, card="")
        return _refuse(CardRefusalCode.UNAVAILABLE, req)
    if inserted.value is None:
        await _refund(ports, req.owner_key, day_index, card="")
        winner = await ports.repo.in_flight(req.owner_key)
        winner_id = None if is_err(winner) else winner.value
        return _refuse(CardRefusalCode.BUSY, req, card_id=winner_id)
    card_id = inserted.value

    # 11. Enqueue.
    queued = await ports.queue.enqueue(card_id, req.deliver_chat_id, req.progress_message_id)
    if is_err(queued):
        failed = await ports.repo.mark_failed(card_id, "enqueue", now)
        if is_err(failed):
            # Still ``queued``: the reaper fails it AND refunds it, so no refund here.
            _LOGGER.error(
                "a card that could not be queued could not be marked failed either; the "
                "reaper will fail and refund it",
                extra={"event": "newyear.mark_failed_failed", "card_id": str(card_id)},
            )
        elif failed.value:
            # Refunded only by whoever moved the row to ``failed`` (§3.2): never twice.
            await _refund(ports, req.owner_key, day_index, card=str(card_id))
        return _refuse(CardRefusalCode.UNAVAILABLE, req)

    _log_ticket(req, card_id, cached=False)
    return CardTicket(card_id=card_id, cached=False, status="queued")


def _log_ticket(req: CardRequest, card_id: UUID, *, cached: bool) -> None:
    _LOGGER.info(
        "New Year card requested",
        extra={
            "event": "newyear.request.accepted",
            "card_id": str(card_id),
            "style_id": req.style_id,
            "channel": req.channel,
            "cached": cached,
            "recipient_chars": len(req.recipient_raw),
            "has_sender": not _blank(req.sender_raw),
        },
    )
