"""In-memory fakes of the name-video ports (NEW_YEAR_NAME_VIDEO_SPEC §2.11).

Shared by the service, job, retention and delivery tests. They implement the frozen Protocols
with plain dicts and record what was asked of them; ``fail`` makes a named method answer
``Err``.
"""

from __future__ import annotations

import dataclasses
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from bayram.cards.ports import BudgetVerdict
from bayram.contracts import Language, Result, err, ok
from bayram.errors import StorageError
from bayram.lyric_budget import day_index_for, day_resets_at
from bayram.namevideo.ports import (
    MediaRow,
    NewMedia,
    NewPurchase,
    NewVideo,
    PurchaseRow,
    VideoRow,
)
from bayram.namevideo.wire import parse_purchase_key

NOW = datetime(2026, 12, 20, 10, 0, tzinfo=UTC)


def _boom(operation: str) -> Result[object]:
    return err(StorageError(f"{operation} failed (fake)"))


class FakeRepo:
    """:class:`bayram.namevideo.ports.NameVideoRepo` over dicts."""

    def __init__(self) -> None:
        self.rows: dict[UUID, VideoRow] = {}
        self.photos: dict[UUID, tuple[bytes, str]] = {}
        self.media: dict[UUID, MediaRow] = {}
        self.calls: list[str] = []
        self.fail: set[str] = set()
        self.complete_answer: bool | None = None
        self.mark_failed_answer: bool | None = None

    # helpers -------------------------------------------------------------------
    def _err(self, name: str) -> bool:
        self.calls.append(name)
        return name in self.fail

    def add(self, video: NewVideo, *, status: str = "queued", media_id: UUID | None = None) -> UUID:
        video_id = uuid4()
        self.rows[video_id] = VideoRow(
            id=video_id,
            owner_key=video.owner_key,
            telegram_user_id=video.telegram_user_id,
            channel=video.channel,
            template_id=video.template_id,
            template_version=video.template_version,
            lang=video.lang,
            ui_language=video.ui_language,
            recipient_name=video.recipient_name,
            cache_key=video.cache_key,
            has_photo=video.photo is not None,
            status=status,  # type: ignore[arg-type]
            failure_code=None,
            failure_reason=None,
            budget_day_index=video.budget_day_index,
            media_id=media_id,
            delivery_requested_at=None,
            delivered_at=None,
            delivery_error=None,
            finished_at=None,
            expires_at=NOW + timedelta(days=30) if status == "done" else None,
            created_at=NOW,
        )
        if video.photo is not None and video.photo_mime is not None:
            self.photos[video_id] = (video.photo, video.photo_mime)
        return video_id

    def add_media(self, *, cache_key: str | None, expires_at: datetime | None = None) -> MediaRow:
        media_id = uuid4()
        row = MediaRow(
            id=media_id,
            cache_key=cache_key,
            template_id="qorbobo",
            template_version="v1",
            lang="uz",
            photo_used=False,
            video_key=f"namevideos/{media_id}/video.mp4",
            poster_key=f"namevideos/{media_id}/poster.jpg",
            thumb_key=f"namevideos/{media_id}/thumb.jpg",
            video_sha256="a" * 64,
            poster_sha256="b" * 64,
            thumb_sha256="c" * 64,
            video_bytes=10,
            poster_bytes=10,
            thumb_bytes=10,
            duration_ms=27_400,
            width=720,
            height=1280,
            tg_video_file_id=None,
            expires_at=expires_at or NOW + timedelta(days=30),
            created_at=NOW,
        )
        self.media[media_id] = row
        return row

    def _replace(self, video_id: UUID, **changes: object) -> None:
        self.rows[video_id] = dataclasses.replace(self.rows[video_id], **changes)  # type: ignore[arg-type]

    # the port --------------------------------------------------------------------
    async def insert(self, video: NewVideo) -> Result[UUID | None]:
        if self._err("insert"):
            return _boom("insert")  # type: ignore[return-value]
        if any(
            r.owner_key == video.owner_key and r.status in ("queued", "rendering")
            for r in self.rows.values()
        ):
            return ok(None)
        return ok(self.add(video))

    async def insert_done(
        self, video: NewVideo, media_id: UUID, now: datetime, expires_at: datetime
    ) -> Result[UUID | None]:
        if self._err("insert_done"):
            return _boom("insert_done")  # type: ignore[return-value]
        video_id = self.add(video, status="done", media_id=media_id)
        self._replace(video_id, expires_at=expires_at, finished_at=now, has_photo=False)
        media = self.media[media_id]
        if media.expires_at < expires_at:
            self.media[media_id] = dataclasses.replace(media, expires_at=expires_at)
        return ok(video_id)

    async def get(self, video_id: UUID) -> Result[VideoRow | None]:
        if self._err("get"):
            return _boom("get")  # type: ignore[return-value]
        return ok(self.rows.get(video_id))

    async def get_owned(self, video_id: UUID, owner_key: str) -> Result[VideoRow | None]:
        row = self.rows.get(video_id)
        return ok(row if row is not None and row.owner_key == owner_key else None)

    async def get_media(self, media_id: UUID) -> Result[MediaRow | None]:
        self.calls.append("get_media")
        return ok(self.media.get(media_id))

    async def get_photo(self, video_id: UUID) -> Result[tuple[bytes, str] | None]:
        if self._err("get_photo"):
            return _boom("get_photo")  # type: ignore[return-value]
        return ok(self.photos.get(video_id))

    async def clear_photo(self, video_id: UUID) -> Result[None]:
        self.calls.append("clear_photo")
        self.photos.pop(video_id, None)
        return ok(None)

    async def find_owned_done(
        self, owner_key: str, cache_key: str, now: datetime
    ) -> Result[VideoRow | None]:
        if self._err("find_owned_done"):
            return _boom("find_owned_done")  # type: ignore[return-value]
        for row in self.rows.values():
            if (
                row.owner_key == owner_key
                and row.cache_key == cache_key
                and row.status == "done"
                and row.expires_at is not None
                and row.expires_at > now
                and row.media_id is not None
                and (media := self.media.get(row.media_id)) is not None
                and media.cache_key == cache_key  # only a shareable render (SqlNameVideoRepo)
            ):
                return ok(row)
        return ok(None)

    async def find_media(self, cache_key: str, now: datetime) -> Result[MediaRow | None]:
        if self._err("find_media"):
            return _boom("find_media")  # type: ignore[return-value]
        for media in self.media.values():
            if media.cache_key == cache_key and media.expires_at > now:
                return ok(media)
        return ok(None)

    async def in_flight(self, owner_key: str) -> Result[UUID | None]:
        if self._err("in_flight"):
            return _boom("in_flight")  # type: ignore[return-value]
        for row in self.rows.values():
            if row.owner_key == owner_key and row.status in ("queued", "rendering"):
                return ok(row.id)
        return ok(None)

    async def backlog(self) -> Result[int]:
        self.calls.append("backlog")
        return ok(sum(1 for r in self.rows.values() if r.status in ("queued", "rendering")))

    async def claim_resend(self, video_id: UUID, now: datetime, *, min_gap_s: int) -> Result[bool]:
        self.calls.append("claim_resend")
        row = self.rows[video_id]
        last = row.delivery_requested_at
        if last is not None and last >= now - timedelta(seconds=min_gap_s):
            return ok(False)
        self._replace(video_id, delivery_requested_at=now, delivered_at=None, delivery_error=None)
        return ok(True)

    async def mark_rendering(self, video_id: UUID, now: datetime) -> Result[bool]:
        if self._err("mark_rendering"):
            return _boom("mark_rendering")  # type: ignore[return-value]
        row = self.rows[video_id]
        if row.status != "queued" or row.recipient_name is None:
            return ok(False)
        self._replace(video_id, status="rendering")
        return ok(True)

    async def complete(
        self, video_id: UUID, media: NewMedia, now: datetime, expires_at: datetime
    ) -> Result[bool]:
        if self._err("complete"):
            return _boom("complete")  # type: ignore[return-value]
        if self.complete_answer is not None:
            return ok(self.complete_answer)
        row = self.rows[video_id]
        if row.status != "rendering" or row.recipient_name is None:
            return ok(False)
        self.media[media.media_id] = MediaRow(
            id=media.media_id,
            cache_key=media.cache_key,
            template_id=media.template_id,
            template_version=media.template_version,
            lang=media.lang,
            photo_used=media.photo_used,
            video_key=media.video.key,
            poster_key=media.poster.key,
            thumb_key=media.thumb.key,
            video_sha256=media.video.sha256,
            poster_sha256=media.poster.sha256,
            thumb_sha256=media.thumb.sha256,
            video_bytes=media.video.size_bytes,
            poster_bytes=media.poster.size_bytes,
            thumb_bytes=media.thumb.size_bytes,
            duration_ms=media.duration_ms,
            width=media.width,
            height=media.height,
            tg_video_file_id=None,
            expires_at=expires_at,
            created_at=now,
        )
        self._replace(
            video_id, status="done", media_id=media.media_id, expires_at=expires_at, finished_at=now
        )
        self.photos.pop(video_id, None)
        return ok(True)

    async def mark_failed(
        self, video_id: UUID, code: str, reason: str | None, now: datetime
    ) -> Result[bool]:
        if self._err("mark_failed"):
            return _boom("mark_failed")  # type: ignore[return-value]
        self.photos.pop(video_id, None)
        if self.mark_failed_answer is not None:
            return ok(self.mark_failed_answer)
        row = self.rows.get(video_id)
        if row is None or row.status not in ("queued", "rendering") or row.recipient_name is None:
            return ok(False)
        self._replace(
            video_id,
            status="failed",
            failure_code=code,
            failure_reason=reason,
            finished_at=now,
            expires_at=now + timedelta(days=1),
        )
        return ok(True)

    async def set_delivered(
        self, video_id: UUID, media_id: UUID, file_id: str | None, now: datetime
    ) -> Result[None]:
        self.calls.append("set_delivered")
        self._replace(video_id, delivered_at=now, delivery_error=None)
        if file_id is not None:
            self.media[media_id] = dataclasses.replace(
                self.media[media_id], tg_video_file_id=file_id
            )
        return ok(None)

    async def set_delivery_error(self, video_id: UUID, code: str, now: datetime) -> Result[None]:
        self.calls.append("set_delivery_error")
        self._replace(video_id, delivery_error=code)
        return ok(None)

    async def stuck(
        self,
        older_than: datetime,
        limit: int,
        *,
        queued_older_than: datetime | None = None,
    ) -> Result[list[VideoRow]]:
        self.calls.append("stuck")
        queued_before = older_than if queued_older_than is None else queued_older_than
        found = [
            r
            for r in self.rows.values()
            if (r.status == "rendering" and r.created_at < older_than)
            or (r.status == "queued" and r.created_at < queued_before)
        ]
        return ok(found[:limit])

    async def clear_media_file_id(self, media_id: UUID) -> Result[None]:
        self.calls.append("clear_media_file_id")
        self.media[media_id] = dataclasses.replace(self.media[media_id], tg_video_file_id=None)
        return ok(None)

    async def expired_videos(self, now: datetime, limit: int) -> Result[list[VideoRow]]:
        return ok(
            [r for r in self.rows.values() if r.expires_at is not None and r.expires_at < now][
                :limit
            ]
        )

    async def expired_media(self, now: datetime, limit: int) -> Result[list[MediaRow]]:
        live = {
            r.media_id
            for r in self.rows.values()
            if r.media_id is not None and (r.expires_at is None or r.expires_at > now)
        }
        return ok(
            [m for m in self.media.values() if m.expires_at < now and m.id not in live][:limit]
        )

    async def delete_video(self, video_id: UUID) -> Result[None]:
        self.rows.pop(video_id, None)
        return ok(None)

    async def delete_media(self, media_id: UUID) -> Result[None]:
        if self._err("delete_media"):
            return _boom("delete_media")  # type: ignore[return-value]
        self.media.pop(media_id, None)
        return ok(None)


class FakeBudget:
    """:class:`bayram.namevideo.ports.VideoBudgetStore`: a counter per owner for today."""

    def __init__(self, *, fail: bool = False) -> None:
        self.used: dict[str, int] = {}
        self.refunds: list[tuple[str, int]] = []
        self.fail = fail

    async def claim(self, owner_key: str, *, limit: int, now: datetime) -> Result[BudgetVerdict]:
        if self.fail:
            return err(StorageError("budget down (fake)"))
        self.used[owner_key] = self.used.get(owner_key, 0) + 1
        used = self.used[owner_key]
        day = day_index_for(now)
        return ok(BudgetVerdict(used <= limit, used, limit, day, day_resets_at(day)))

    async def refund(self, owner_key: str, *, day_index: int) -> Result[None]:
        self.refunds.append((owner_key, day_index))
        self.used[owner_key] = max(0, self.used.get(owner_key, 0) - 1)
        return ok(None)

    async def peek(self, owner_key: str, *, limit: int, now: datetime) -> Result[BudgetVerdict]:
        used = self.used.get(owner_key, 0)
        day = day_index_for(now)
        return ok(BudgetVerdict(used < limit, used, limit, day, day_resets_at(day)))


class FakeQueue:
    """:class:`bayram.namevideo.ports.VideoQueue`: records enqueues."""

    def __init__(self, *, fail: bool = False) -> None:
        self.jobs: list[tuple[UUID, int | None, int | None]] = []
        self.fail = fail

    async def enqueue(
        self, video_id: UUID, deliver_chat_id: int | None, progress_message_id: int | None
    ) -> Result[None]:
        if self.fail:
            return err(StorageError("queue down (fake)"))
        self.jobs.append((video_id, deliver_chat_id, progress_message_id))
        return ok(None)


class AllowAll:
    async def allows(self, text: str) -> bool:
        return True


class DenyWord:
    def __init__(self, word: str) -> None:
        self.word = word

    async def allows(self, text: str) -> bool:
        return self.word not in text


def new_video(
    *,
    owner: str = "tg:1001",
    user: int = 1001,
    name: str = "Gʻuncha",
    cache_key: str | None = None,
    photo: bytes | None = None,
    day: int | None = None,
    template_id: str = "qorbobo",
    lang: str = "uz",
) -> NewVideo:
    return NewVideo(
        owner_key=owner,
        telegram_user_id=user,
        channel="bot",
        template_id=template_id,
        template_version="v1",
        lang=lang,
        ui_language=Language.UZ_LATN,
        recipient_name=name,
        cache_key=cache_key,
        photo=photo,
        photo_mime="image/jpeg" if photo is not None else None,
        budget_day_index=day,
    )


class FakePurchases:
    """:class:`bayram.namevideo.ports.NameVideoPurchaseStore` over a dict (§10.2's states)."""

    def __init__(self) -> None:
        self.rows: dict[UUID, PurchaseRow] = {}
        self.photos: dict[UUID, tuple[bytes, str]] = {}

    def _set(self, purchase_id: UUID, **changes: object) -> None:
        self.rows[purchase_id] = dataclasses.replace(self.rows[purchase_id], **changes)  # type: ignore[arg-type]

    def _purge(self, purchase_id: UUID) -> None:
        self._set(purchase_id, recipient_name=None)
        self.photos.pop(purchase_id, None)

    async def open_offer(self, purchase: NewPurchase, now: datetime) -> Result[UUID]:
        for row in list(self.rows.values()):
            if row.owner_key == purchase.owner_key and row.state == "awaiting":
                self._set(row.id, state="expired")
                self._purge(row.id)
        purchase_id = uuid4()
        self.rows[purchase_id] = PurchaseRow(
            id=purchase_id,
            owner_key=purchase.owner_key,
            telegram_user_id=purchase.telegram_user_id,
            channel=purchase.channel,
            template_id=purchase.template_id,
            template_version=purchase.template_version,
            lang=purchase.lang,
            ui_language=purchase.ui_language,
            recipient_name=purchase.recipient_name,
            has_photo=purchase.photo is not None,
            state="awaiting",
            amount_minor=purchase.amount_minor,
            currency=purchase.currency,
            valid_until=purchase.valid_until,
            paid_key=None,
            paid_at=None,
            video_id=None,
            created_at=now,
        )
        if purchase.photo is not None and purchase.photo_mime is not None:
            self.photos[purchase_id] = (purchase.photo, purchase.photo_mime)
        return ok(purchase_id)

    async def get(self, purchase_id: UUID) -> Result[PurchaseRow | None]:
        return ok(self.rows.get(purchase_id))

    async def get_owned(self, purchase_id: UUID, owner_key: str) -> Result[PurchaseRow | None]:
        row = self.rows.get(purchase_id)
        return ok(row if row is not None and row.owner_key == owner_key else None)

    async def get_photo(self, purchase_id: UUID) -> Result[tuple[bytes, str] | None]:
        return ok(self.photos.get(purchase_id))

    async def by_paid_key(self, paid_key: str) -> Result[PurchaseRow | None]:
        return ok(next((r for r in self.rows.values() if r.paid_key == paid_key), None))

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
        if any(r.paid_key == paid_key for r in self.rows.values()):
            return ok(False)
        row = self.rows.get(purchase_id)
        target = parse_purchase_key(paid_key)
        if row is None or target != purchase_id or row.state not in ("awaiting", "expired"):
            return ok(False)
        is_paid = row.state == "awaiting" and row.recipient_name is not None
        self._set(purchase_id, state="paid" if is_paid else "credit", paid_key=paid_key, paid_at=now)
        return ok(True)

    async def claim_paid(self, purchase_id: UUID, now: datetime) -> Result[bool]:
        row = self.rows.get(purchase_id)
        if row is None or row.state != "paid":
            return ok(False)
        self._set(purchase_id, state="used", video_id=None)
        return ok(True)

    async def release_paid(self, purchase_id: UUID, now: datetime) -> Result[None]:
        row = self.rows.get(purchase_id)
        if row is not None and row.state == "used" and row.video_id is None:
            self._set(purchase_id, state="paid")
        return ok(None)

    async def attach(self, purchase_id: UUID, video_id: UUID, now: datetime) -> Result[None]:
        row = self.rows.get(purchase_id)
        if row is not None and row.state == "used":
            self._set(purchase_id, video_id=video_id)
            self._purge(purchase_id)
        return ok(None)

    async def to_credit(self, purchase_id: UUID, now: datetime) -> Result[None]:
        row = self.rows.get(purchase_id)
        if row is not None and (
            row.state == "paid" or (row.state == "used" and row.video_id is None)
        ):
            self._set(purchase_id, state="credit")
            self._purge(purchase_id)
        return ok(None)

    async def claim_credit(self, owner_key: str, now: datetime) -> Result[UUID | None]:
        for row in self.rows.values():
            if row.owner_key == owner_key and row.state == "credit":
                self._set(row.id, state="used", video_id=None)
                return ok(row.id)
        return ok(None)

    async def restore_credit(self, video_id: UUID, now: datetime) -> Result[bool]:
        for row in self.rows.values():
            if row.video_id == video_id and row.state == "used":
                self._set(row.id, state="credit", video_id=None)
                return ok(True)
        return ok(False)

    async def credits(self, owner_key: str) -> Result[int]:
        return ok(
            sum(1 for r in self.rows.values() if r.owner_key == owner_key and r.state == "credit")
        )
