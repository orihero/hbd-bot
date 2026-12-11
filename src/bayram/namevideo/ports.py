"""The cross-team interfaces of the New Year name videos (NEW_YEAR_NAME_VIDEO_SPEC §2.11).

**A frozen contract** (§8): BOT, WEBAPI and the worker code against this module, and
``bayram.db.name_videos`` implements it. Changing a name or a signature here means stopping
and telling every team.

Two tables stand behind it (§3.1): ``name_videos`` (one REQUEST — who asked, for which name,
the status) and ``name_video_media`` (one RENDERED FILE SET, shareable across requests when it
was rendered from a name alone, §2.9). A request row points at its media row once ``done``.

**Photo bytes are deliberately NOT on** :class:`VideoRow`: only :meth:`NameVideoRepo.get_photo`
returns them, so no code that merely reads a row (a status poll, a log line, a delivery) can
ever hold a customer's photo by accident.

Every Protocol method returns a ``Result`` and never raises, like every other port here.

**Light module** (§2.1): stdlib, ``bayram.contracts`` and ``bayram.cards.ports``
(``BudgetVerdict``, the same semantics, not duplicated).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Final, Literal, Protocol, runtime_checkable
from uuid import UUID

from bayram.cards.ports import BudgetVerdict
from bayram.contracts import Language, Result

__all__ = [
    "IN_FLIGHT_STATUSES",
    "VIDEO_CHANNELS",
    "VIDEO_DELIVERY_ERRORS",
    "VIDEO_FAILURE_CODES",
    "VIDEO_STATUSES",
    "BudgetVerdict",
    "PURCHASE_STATES",
    "MediaRow",
    "NameVideoPurchaseStore",
    "NameVideoRepo",
    "NewPurchase",
    "PurchaseRow",
    "PurchaseState",
    "NewMedia",
    "NewVideo",
    "StoredFile",
    "VideoBudgetStore",
    "VideoChannel",
    "VideoDeliveryError",
    "VideoFailureCode",
    "VideoQueue",
    "VideoRow",
    "VideoStatus",
]

type VideoStatus = Literal["queued", "rendering", "done", "failed"]
type VideoChannel = Literal["bot", "web", "miniapp"]
#: ``failure_code`` values (§3.1). Delivery errors are NOT failure codes.
type VideoFailureCode = Literal[
    "timeout",
    "render",
    "storage",
    "disabled",
    "enqueue",
    "unavailable",
    "name",
    "photo",
    "erased",
]
#: ``delivery_error`` values (§2.12). A delivery failure never changes ``status``.
type VideoDeliveryError = Literal["blocked", "chat_not_found", "bad_request", "network", "storage"]

VIDEO_STATUSES: Final[tuple[VideoStatus, ...]] = ("queued", "rendering", "done", "failed")
#: The statuses the partial unique index ``ux_name_videos_owner_in_flight`` covers (§3.1).
IN_FLIGHT_STATUSES: Final[tuple[VideoStatus, ...]] = ("queued", "rendering")
VIDEO_CHANNELS: Final[tuple[VideoChannel, ...]] = ("bot", "web", "miniapp")
VIDEO_FAILURE_CODES: Final[tuple[VideoFailureCode, ...]] = (
    "timeout",
    "render",
    "storage",
    "disabled",
    "enqueue",
    "unavailable",
    "name",
    "photo",
    "erased",
)
VIDEO_DELIVERY_ERRORS: Final[tuple[VideoDeliveryError, ...]] = (
    "blocked",
    "chat_not_found",
    "bad_request",
    "network",
    "storage",
)


@dataclass(frozen=True, slots=True)
class VideoRow:
    """One ``name_videos`` row (§3.1), as every consumer reads it. Never the photo bytes."""

    id: UUID
    owner_key: str
    telegram_user_id: int | None
    channel: VideoChannel
    template_id: str
    template_version: str
    #: The VIDEO language (engine code, ``uz``/``ru``).
    lang: str
    #: The customer's UI language: captions of the bot messages and failure copy.
    ui_language: Language
    #: The predicted engine display (§2.8 step 4). ``None`` once erased.
    recipient_name: str | None
    #: The shared-cache key (§2.9); ``None`` with a photo and once erased.
    cache_key: str | None
    has_photo: bool
    status: VideoStatus
    failure_code: str | None
    #: The engine/intake refusal slug for ``name``/``photo`` failures.
    failure_reason: str | None
    #: The day the budget claim was made; ``None`` means there is nothing to refund.
    budget_day_index: int | None
    media_id: UUID | None
    delivery_requested_at: datetime | None
    delivered_at: datetime | None
    delivery_error: str | None
    finished_at: datetime | None
    expires_at: datetime | None
    created_at: datetime


@dataclass(frozen=True, slots=True)
class MediaRow:
    """One ``name_video_media`` row: the files of one render."""

    id: UUID
    #: Set only for a shareable name-only render (§2.9); ``None`` otherwise.
    cache_key: str | None
    template_id: str
    template_version: str
    lang: str
    photo_used: bool
    video_key: str
    poster_key: str
    thumb_key: str
    video_sha256: str
    poster_sha256: str
    thumb_sha256: str
    video_bytes: int
    poster_bytes: int
    thumb_bytes: int
    duration_ms: int
    width: int
    height: int
    #: Valid for the bot that received it only (§2.9); cleared when Telegram rejects it.
    tg_video_file_id: str | None
    expires_at: datetime
    created_at: datetime


@dataclass(frozen=True, slots=True)
class NewVideo:
    """What ``request_video`` inserts."""

    owner_key: str
    telegram_user_id: int
    channel: VideoChannel
    template_id: str
    template_version: str
    lang: str
    ui_language: Language
    recipient_name: str
    cache_key: str | None
    #: The photo bytes; ``None`` for a name-only video. Never logged.
    photo: bytes | None
    photo_mime: str | None
    budget_day_index: int | None


@dataclass(frozen=True, slots=True)
class StoredFile:
    """One stored object (from ``contracts.StoredObject``)."""

    key: str
    sha256: str
    size_bytes: int


@dataclass(frozen=True, slots=True)
class NewMedia:
    """What :meth:`NameVideoRepo.complete` inserts; one :class:`StoredFile` per file."""

    media_id: UUID
    cache_key: str | None
    template_id: str
    template_version: str
    lang: str
    photo_used: bool
    video: StoredFile
    poster: StoredFile
    thumb: StoredFile
    duration_ms: int
    width: int
    height: int


@runtime_checkable
class NameVideoRepo(Protocol):
    """Persistence for ``name_videos`` and ``name_video_media`` (``SqlNameVideoRepo``)."""

    async def insert(self, video: NewVideo) -> Result[UUID | None]:
        """Insert a ``queued`` row. ``Ok(None)``: the in-flight conflict (partial index)."""
        ...

    async def insert_done(
        self, video: NewVideo, media_id: UUID, now: datetime, expires_at: datetime
    ) -> Result[UUID | None]:
        """Insert a row directly as ``done`` on an existing (shared) media row, and extend that
        media row's ``expires_at`` to at least ``expires_at`` (§2.8 step 9). ``Ok(None)``: the
        in-flight conflict."""
        ...

    async def get(self, video_id: UUID) -> Result[VideoRow | None]: ...

    async def get_owned(self, video_id: UUID, owner_key: str) -> Result[VideoRow | None]:
        """The row only when ``owner_key`` owns it; otherwise ``Ok(None)`` (no oracle)."""
        ...

    async def get_media(self, media_id: UUID) -> Result[MediaRow | None]: ...

    async def get_photo(self, video_id: UUID) -> Result[tuple[bytes, str] | None]:
        """``(bytes, mime)`` while the row still holds the photo, else ``Ok(None)``."""
        ...

    async def clear_photo(self, video_id: UUID) -> Result[None]:
        """``photo_bytes = NULL`` (``has_photo`` stays). Idempotent."""
        ...

    async def find_owned_done(
        self, owner_key: str, cache_key: str, now: datetime
    ) -> Result[VideoRow | None]:
        """This owner's unexpired ``done`` row for the same name-only video (§2.8 step 8)."""
        ...

    async def find_media(self, cache_key: str, now: datetime) -> Result[MediaRow | None]:
        """An unexpired shared media row with this key (§2.8 step 9)."""
        ...

    async def in_flight(self, owner_key: str) -> Result[UUID | None]: ...

    async def backlog(self) -> Result[int]:
        """``queued`` + ``rendering`` rows across all owners (§2.8 step 10)."""
        ...

    async def claim_resend(self, video_id: UUID, now: datetime, *, min_gap_s: int) -> Result[bool]:
        """Stamp ``delivery_requested_at = now`` (clearing the previous outcome) when it is
        NULL or older than ``min_gap_s``. ``Ok(False)``: requested too recently."""
        ...

    async def mark_rendering(self, video_id: UUID, now: datetime) -> Result[bool]:
        """``queued`` → ``rendering`` only while ``recipient_name IS NOT NULL``."""
        ...

    async def complete(
        self, video_id: UUID, media: NewMedia, now: datetime, expires_at: datetime
    ) -> Result[bool]:
        """Insert the media row and move ``rendering`` → ``done`` in ONE transaction (§2.8
        step 6). A ``cache_key`` unique conflict stores the media unshared (key NULL).
        ``Ok(False)``: erased (or reaped) mid-render — rolled back; the caller deletes files."""
        ...

    async def mark_failed(
        self, video_id: UUID, code: str, reason: str | None, now: datetime
    ) -> Result[bool]:
        """In-flight → ``failed`` (``expires_at = now + 1 day``, photo bytes NULLed), only
        while not erased. ``Ok(True)`` only if THIS call settled it: only then refund."""
        ...

    async def set_delivered(
        self, video_id: UUID, media_id: UUID, file_id: str | None, now: datetime
    ) -> Result[None]:
        """``delivered_at`` on the request row; ``tg_video_file_id`` on the MEDIA row when
        ``file_id`` is set."""
        ...

    async def set_delivery_error(self, video_id: UUID, code: str, now: datetime) -> Result[None]:
        """Record a delivery failure. Never changes ``status``."""
        ...

    async def stuck(
        self,
        older_than: datetime,
        limit: int,
        *,
        queued_older_than: datetime | None = None,
    ) -> Result[list[VideoRow]]:
        """``rendering`` rows with ``updated_at < older_than`` OR ``queued`` rows with
        ``created_at < (queued_older_than or older_than)`` (§3.2 step 1)."""
        ...

    async def clear_media_file_id(self, media_id: UUID) -> Result[None]:
        """Forget a ``file_id`` Telegram rejected (§2.12)."""
        ...

    async def expired_videos(self, now: datetime, limit: int) -> Result[list[VideoRow]]:
        """Request rows due for deletion (§3.2 step 2)."""
        ...

    async def expired_media(self, now: datetime, limit: int) -> Result[list[MediaRow]]:
        """Media rows past ``expires_at`` that no live request row (``expires_at > now``)
        references (§3.2 step 3)."""
        ...

    async def delete_video(self, video_id: UUID) -> Result[None]: ...

    async def delete_media(self, media_id: UUID) -> Result[None]: ...


@runtime_checkable
class VideoQueue(Protocol):
    """Puts a name-video job on the worker queue (``ArqNameVideoQueue``)."""

    async def enqueue(
        self, video_id: UUID, deliver_chat_id: int | None, progress_message_id: int | None
    ) -> Result[None]: ...


@runtime_checkable
class VideoBudgetStore(Protocol):
    """Identical in shape to ``bayram.cards.ports.CardBudgetStore`` (``SqlVideoBudget``)."""

    async def claim(self, owner_key: str, *, limit: int, now: datetime) -> Result[BudgetVerdict]:
        """Charge one video against today (charge-first) and say whether it may proceed."""
        ...

    async def refund(self, owner_key: str, *, day_index: int) -> Result[None]:
        """Give one back, only on ``day_index`` and only while ``used > 0``."""
        ...

    async def peek(self, owner_key: str, *, limit: int, now: datetime) -> Result[BudgetVerdict]:
        """Read-only."""
        ...


# ---------------------------------------------------------------------------
# Paid extra videos (NEW_YEAR_NAME_VIDEO_SPEC §10): ``name_video_purchases``
# ---------------------------------------------------------------------------
#: ``awaiting`` (offer shown, request held) → ``paid`` (settled; ``expired`` + paid ⇒ ``credit``)
#: → ``used`` (a video was made from it) → back to ``credit`` when that video failed (§10.2).
type PurchaseState = Literal["awaiting", "expired", "paid", "used", "credit"]
PURCHASE_STATES: Final[tuple[PurchaseState, ...]] = (
    "awaiting",
    "expired",
    "paid",
    "used",
    "credit",
)


@dataclass(frozen=True, slots=True)
class NewPurchase:
    """What ``request_video`` stores when the free video is spent (§10.3 b). The request is
    the already-cleaned one: ``recipient_name`` is the predicted engine display."""

    owner_key: str
    telegram_user_id: int
    channel: VideoChannel
    template_id: str
    template_version: str
    lang: str
    ui_language: Language
    recipient_name: str
    #: Never logged.
    photo: bytes | None
    photo_mime: str | None
    amount_minor: int
    currency: str
    valid_until: datetime

    def __repr__(self) -> str:  # never the name or the photo
        return f"NewPurchase(template_id={self.template_id!r}, has_photo={self.photo is not None})"


@dataclass(frozen=True, slots=True)
class PurchaseRow:
    """One ``name_video_purchases`` row. Never the photo bytes (only ``get_photo`` has them)."""

    id: UUID
    owner_key: str
    telegram_user_id: int | None
    channel: VideoChannel
    #: ``None`` only on a credit row minted at settlement for a payment with no request.
    template_id: str | None
    template_version: str | None
    lang: str | None
    ui_language: Language | None
    #: ``None`` once purged (expired offer), converted, or erased.
    recipient_name: str | None
    has_photo: bool
    state: PurchaseState
    amount_minor: int
    currency: str
    valid_until: datetime
    paid_key: str | None
    paid_at: datetime | None
    video_id: UUID | None
    created_at: datetime

    def __repr__(self) -> str:  # never the name
        return f"PurchaseRow(id={self.id}, state={self.state!r})"


@runtime_checkable
class NameVideoPurchaseStore(Protocol):
    """The paid-extras port (§10.2): ``bayram.db.name_video_purchases.SqlNameVideoPurchases``.

    Every transition is a conditional UPDATE whose ``bool`` says whether THIS call made it, so
    a retried job, a double tap or two racing requests move a row once. Never raises.
    """

    async def open_offer(self, purchase: NewPurchase, now: datetime) -> Result[UUID]:
        """Expire (and purge) the account's previous open offer, then store this one."""
        ...

    async def get(self, purchase_id: UUID) -> Result[PurchaseRow | None]: ...

    async def get_owned(self, purchase_id: UUID, owner_key: str) -> Result[PurchaseRow | None]:
        ...

    async def get_photo(self, purchase_id: UUID) -> Result[tuple[bytes, str] | None]:
        """The held photo of a paid or awaiting request, or ``None``."""
        ...

    async def by_paid_key(self, paid_key: str) -> Result[PurchaseRow | None]:
        """The row a payment settled (the intent's idempotency key), or ``None``."""
        ...

    async def settle_inline(
        self,
        purchase_id: UUID,
        *,
        paid_key: str,
        provider: str,
        reference: str,
        amount_minor: int,
        now: datetime,
    ) -> Result[bool]:
        """The INLINE rail's settlement (the stub): the same SQL the redirect rails run inside
        their own transaction (``settle_purchase``). ``True`` when this call settled it."""
        ...

    async def claim_paid(self, purchase_id: UUID, now: datetime) -> Result[bool]:
        """``paid → used`` (no video yet). ``True`` when THIS call claimed it."""
        ...

    async def release_paid(self, purchase_id: UUID, now: datetime) -> Result[None]:
        """``used → paid`` while no video is attached (the buyer was BUSY; try later)."""
        ...

    async def attach(self, purchase_id: UUID, video_id: UUID, now: datetime) -> Result[None]:
        """Record the video a ``used`` purchase bought; its held name and photo are dropped."""
        ...

    async def to_credit(self, purchase_id: UUID, now: datetime) -> Result[None]:
        """``used``/``paid`` → ``credit``: the paid request cannot be made; the money is kept."""
        ...

    async def claim_credit(self, owner_key: str, now: datetime) -> Result[UUID | None]:
        """Spend one of the account's credits (``credit → used``), or ``None`` when it has none."""
        ...

    async def restore_credit(self, video_id: UUID, now: datetime) -> Result[bool]:
        """The video a payment bought FAILED: ``used → credit`` (§10.5). ``False`` for a video
        no payment bought, which is every free one."""
        ...

    async def credits(self, owner_key: str) -> Result[int]:
        """How many unused paid videos the account holds."""
        ...
