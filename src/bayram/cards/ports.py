"""The cross-team interfaces of the New Year cards feature (NEW_YEAR_CARDS_SPEC §2.11).

**A frozen contract** (§8): BOT, WEBAPI and the worker code against this module, and
``bayram.db.newyear_cards`` implements it. Changing a name or a signature here means stopping
and telling every team.

Every Protocol method returns a ``Result`` and never raises, like every other port in this
codebase, so callers need no ``try``. ``runtime_checkable`` verifies member PRESENCE only;
``mypy --strict`` over ``tests`` is what catches a fake whose signature drifted.

**Light module** (§2.1): stdlib and ``bayram.contracts`` only.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Final, Literal, Protocol, runtime_checkable
from uuid import UUID

from bayram.contracts import Language, Result

__all__ = [
    "CARD_CHANNELS",
    "CARD_FAILURE_CODES",
    "CARD_STATUSES",
    "DELIVERY_ERROR_CODES",
    "IN_FLIGHT_STATUSES",
    "BudgetVerdict",
    "CardBudgetStore",
    "CardChannel",
    "CardFailureCode",
    "CardQueue",
    "CardRow",
    "CardStatus",
    "DeliveredIds",
    "DeliveryErrorCode",
    "NewCard",
    "NewYearCardRepo",
    "StoredCardMedia",
]

type CardStatus = Literal["queued", "rendering", "done", "failed"]
type CardChannel = Literal["bot", "web", "miniapp"]
#: ``failure_code`` values (§2.8). Delivery errors are NOT failure codes.
type CardFailureCode = Literal["timeout", "render", "storage", "disabled", "enqueue", "erased"]
#: ``delivery_error`` values (§2.8 step 7). A delivery failure never changes ``status``.
type DeliveryErrorCode = Literal["blocked", "chat_not_found", "bad_request", "network", "storage"]

CARD_STATUSES: Final[tuple[CardStatus, ...]] = ("queued", "rendering", "done", "failed")
#: The statuses the partial unique index ``ux_newyear_cards_owner_in_flight`` covers (§3.1).
IN_FLIGHT_STATUSES: Final[tuple[CardStatus, ...]] = ("queued", "rendering")
CARD_CHANNELS: Final[tuple[CardChannel, ...]] = ("bot", "web", "miniapp")
CARD_FAILURE_CODES: Final[tuple[CardFailureCode, ...]] = (
    "timeout",
    "render",
    "storage",
    "disabled",
    "enqueue",
    "erased",
)
DELIVERY_ERROR_CODES: Final[tuple[DeliveryErrorCode, ...]] = (
    "blocked",
    "chat_not_found",
    "bad_request",
    "network",
    "storage",
)


@dataclass(frozen=True, slots=True)
class CardRow:
    """One ``newyear_cards`` row (§3.1), as every consumer reads it."""

    id: UUID
    owner_key: str
    telegram_user_id: int | None
    channel: CardChannel
    style_id: str
    #: The card locale: what the card is drawn in.
    locale: str
    #: The customer's UI language: captions and failure copy.
    ui_language: Language
    #: ``None`` once erased (§3.2).
    recipient_name: str | None
    sender_name: str | None
    render_hash: str
    renderer_version: int
    status: CardStatus
    failure_code: str | None
    #: The day the budget claim was made; ``None`` means there is nothing to refund.
    budget_day_index: int | None
    mp4_key: str | None
    jpg_key: str | None
    gif_key: str | None
    mp4_sha256: str | None
    jpg_sha256: str | None
    gif_sha256: str | None
    mp4_bytes: int | None
    jpg_bytes: int | None
    gif_bytes: int | None
    tg_animation_file_id: str | None
    tg_photo_file_id: str | None
    delivery_requested_at: datetime | None
    delivered_at: datetime | None
    delivery_error: str | None
    finished_at: datetime | None
    expires_at: datetime | None
    created_at: datetime


@dataclass(frozen=True, slots=True)
class NewCard:
    """What ``request_card`` inserts (status ``queued``)."""

    owner_key: str
    telegram_user_id: int
    channel: CardChannel
    style_id: str
    locale: str
    ui_language: Language
    recipient_name: str
    sender_name: str | None
    render_hash: str
    renderer_version: int
    budget_day_index: int | None


@dataclass(frozen=True, slots=True)
class StoredCardMedia:
    """What ``mark_done`` stores, one per produced file (from ``contracts.StoredObject``)."""

    key: str
    sha256: str
    size_bytes: int


@dataclass(frozen=True, slots=True)
class DeliveredIds:
    """The Telegram ``file_id``s a delivery returned; a resend reuses them with no upload."""

    animation_file_id: str | None
    photo_file_id: str | None


@runtime_checkable
class NewYearCardRepo(Protocol):
    """Persistence for ``newyear_cards``. Implemented by ``SqlNewYearCardRepo`` (§3.1)."""

    async def insert(self, card: NewCard) -> Result[UUID | None]:
        """Insert a ``queued`` row. ``Ok(None)`` is the in-flight conflict: the partial unique
        index refused a second ``queued``/``rendering`` row for this owner (§2.8 step 10)."""
        ...

    async def get(self, card_id: UUID) -> Result[CardRow | None]:
        """The row, or ``Ok(None)`` when there is none."""
        ...

    async def get_owned(self, card_id: UUID, owner_key: str) -> Result[CardRow | None]:
        """The row only when ``owner_key`` owns it; otherwise ``Ok(None)`` (no oracle, §5.5)."""
        ...

    async def find_done(
        self, owner_key: str, render_hash: str, now: datetime
    ) -> Result[CardRow | None]:
        """A ``done`` row of this owner with this hash and ``expires_at > now`` (§2.9)."""
        ...

    async def in_flight(self, owner_key: str) -> Result[UUID | None]:
        """The id of this owner's ``queued`` or ``rendering`` row, if any."""
        ...

    async def backlog(self) -> Result[int]:
        """How many rows are ``queued`` or ``rendering`` across all owners (§2.8 step 8)."""
        ...

    async def claim_resend(self, card_id: UUID, now: datetime, *, min_gap_s: int) -> Result[bool]:
        """Conditionally stamp ``delivery_requested_at = now`` when it is NULL or older than
        ``min_gap_s``, clearing ``delivered_at`` and ``delivery_error`` in the same write so a
        poll never reads the previous attempt's outcome. ``Ok(False)`` means a resend was
        requested too recently (§2.8 step 7)."""
        ...

    async def mark_rendering(self, card_id: UUID, now: datetime) -> Result[bool]:
        """``queued`` → ``rendering`` only when ``recipient_name IS NOT NULL``. ``Ok(False)``:
        the row was erased or reaped meanwhile (§2.8 step 5)."""
        ...

    async def mark_done(
        self,
        card_id: UUID,
        *,
        mp4: StoredCardMedia,
        jpg: StoredCardMedia,
        gif: StoredCardMedia | None,
        now: datetime,
        expires_at: datetime,
    ) -> Result[bool]:
        """``rendering`` → ``done`` with the media, only while ``recipient_name IS NOT NULL``.
        ``Ok(False)``: erased mid-render, so the caller deletes what it stored (§2.8 step 6)."""
        ...

    async def mark_failed(self, card_id: UUID, code: str, now: datetime) -> Result[bool]:
        """``queued``/``rendering`` → ``failed`` with ``failure_code=code`` and
        ``expires_at = now + 1 day`` (§2.8), only while ``recipient_name IS NOT NULL``.

        ``Ok(True)`` only when THIS call moved the row. ``Ok(False)``: it was already failed,
        done or erased — someone else settled it, so the caller must NOT refund the budget or
        tell the customer again. Refunding on ``Ok(None)`` was a double-refund (the reaper and
        the late job both refunding) and a refund of delivered cards.
        """
        ...

    async def set_delivered(self, card_id: UUID, ids: DeliveredIds, now: datetime) -> Result[None]:
        """Store the ``file_id``s and ``delivered_at``; clear ``delivery_error``."""
        ...

    async def set_delivery_error(self, card_id: UUID, code: str, now: datetime) -> Result[None]:
        """Record a delivery failure. Never changes ``status``."""
        ...

    async def expired(self, now: datetime, limit: int) -> Result[list[CardRow]]:
        """Rows due for purge: ``expires_at < now``, plus the ``expires_at IS NULL`` safety net
        older than a day (§3.2)."""
        ...

    async def stuck(
        self,
        older_than: datetime,
        limit: int,
        *,
        queued_older_than: datetime | None = None,
    ) -> Result[list[CardRow]]:
        """Rows the reaper fails (§3.2): ``rendering`` rows that ENTERED rendering (their
        ``updated_at``, stamped by ``mark_rendering``) before ``older_than``, and ``queued``
        rows created before ``queued_older_than`` (default ``older_than``).

        Not ``created_at`` for rendering rows: the arq job timeout counts from when the job
        STARTS, and a card can wait in the arq queue behind song jobs first. Queued rows get
        their own, larger bound for the same reason.
        """
        ...

    async def delete(self, card_id: UUID) -> Result[None]:
        """Delete the row. The caller has already deleted every stored file (§3.2)."""
        ...


@runtime_checkable
class CardQueue(Protocol):
    """Puts a card job on the worker queue. Implemented by ``bayram.cards.queue.ArqCardQueue``."""

    async def enqueue(
        self, card_id: UUID, deliver_chat_id: int | None, progress_message_id: int | None
    ) -> Result[None]: ...


@dataclass(frozen=True, slots=True)
class BudgetVerdict:
    """The daily cap's answer for one owner (§2.10).

    ``used`` can exceed ``limit``: the claim is charge-first, so a refused claim still counts,
    exactly as ``bayram.db.lyric_budget.claim_write`` behaves.
    """

    allowed: bool
    used: int
    limit: int
    day_index: int
    #: Aware UTC: when the count goes back to zero.
    resets_at: datetime

    @property
    def remaining(self) -> int:
        return max(0, self.limit - self.used)


@runtime_checkable
class CardBudgetStore(Protocol):
    """The persisted per-owner, per-UTC-day render counter. Implemented by ``SqlCardBudget``."""

    async def claim(self, owner_key: str, *, limit: int, now: datetime) -> Result[BudgetVerdict]:
        """Charge one render against today and say whether it may proceed (charge-first)."""
        ...

    async def refund(self, owner_key: str, *, day_index: int) -> Result[None]:
        """Give one back, only on ``day_index`` and only while ``used > 0``."""
        ...

    async def peek(self, owner_key: str, *, limit: int, now: datetime) -> Result[BudgetVerdict]:
        """Read-only. ``used = 0`` when the stored ``day_index`` is not today;
        ``allowed = used < limit``."""
        ...
