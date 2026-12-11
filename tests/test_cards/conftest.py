"""Fixtures and fakes for the New Year cards core (NEW_YEAR_CARDS_SPEC §7.1).

The fakes are *working* implementations of the §2.11 ports, not stubs: the repo keeps rows and
enforces the one-in-flight-per-owner rule the partial unique index enforces, the budget is
charge-first like ``SqlCardBudget``, and every call is recorded so a test can assert ORDER and
absence ("no budget claim on a cache hit").
"""

from __future__ import annotations

import dataclasses
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest

from bayram.cards import policy as policy_module
from bayram.cards.policy import NewYearCardPolicy
from bayram.cards.ports import (
    BudgetVerdict,
    CardRow,
    DeliveredIds,
    NewCard,
    StoredCardMedia,
)
from bayram.cards.service import CardPorts
from bayram.contracts import Result, err, ok
from bayram.errors import BayramError, ErrorCode
from bayram.lyric_budget import day_index_for, day_resets_at

#: 2026-12-20 10:00 UTC: inside the season, mid-day.
NOW = datetime(2026, 12, 20, 10, 0, tzinfo=UTC)


class FakeStoreError(BayramError):
    code = ErrorCode.UPSTREAM_TIMEOUT
    default_is_retryable = True


class FakeRepo:
    """An in-memory ``NewYearCardRepo``."""

    def __init__(self) -> None:
        self.rows: dict[UUID, CardRow] = {}
        self.calls: list[str] = []
        self.failed: list[tuple[UUID, str]] = []
        self.fail: set[str] = set()
        self.force_conflict = False
        self.backlog_value: int | None = None

    def _row(self, card: NewCard, card_id: UUID, now: datetime) -> CardRow:
        return CardRow(
            id=card_id,
            owner_key=card.owner_key,
            telegram_user_id=card.telegram_user_id,
            channel=card.channel,
            style_id=card.style_id,
            locale=card.locale,
            ui_language=card.ui_language,
            recipient_name=card.recipient_name,
            sender_name=card.sender_name,
            render_hash=card.render_hash,
            renderer_version=card.renderer_version,
            status="queued",
            failure_code=None,
            budget_day_index=card.budget_day_index,
            mp4_key=None,
            jpg_key=None,
            gif_key=None,
            mp4_sha256=None,
            jpg_sha256=None,
            gif_sha256=None,
            mp4_bytes=None,
            jpg_bytes=None,
            gif_bytes=None,
            tg_animation_file_id=None,
            tg_photo_file_id=None,
            delivery_requested_at=None,
            delivered_at=None,
            delivery_error=None,
            finished_at=None,
            expires_at=None,
            created_at=now,
        )

    def add_done(
        self, card: NewCard, *, expires_at: datetime, requested_at: datetime | None = None
    ) -> UUID:
        card_id = uuid4()
        row = self._row(card, card_id, NOW)
        self.rows[card_id] = dataclasses.replace(
            row, status="done", expires_at=expires_at, delivery_requested_at=requested_at
        )
        return card_id

    def add_in_flight(self, card: NewCard) -> UUID:
        card_id = uuid4()
        self.rows[card_id] = self._row(card, card_id, NOW)
        return card_id

    # -- the port ----------------------------------------------------------
    async def insert(self, card: NewCard) -> Result[UUID | None]:
        self.calls.append("insert")
        if "insert" in self.fail:
            return err(FakeStoreError("insert"))
        if self.force_conflict or any(
            r.owner_key == card.owner_key and r.status in ("queued", "rendering")
            for r in self.rows.values()
        ):
            return ok(None)
        card_id = uuid4()
        self.rows[card_id] = self._row(card, card_id, NOW)
        return ok(card_id)

    async def get(self, card_id: UUID) -> Result[CardRow | None]:
        return ok(self.rows.get(card_id))

    async def get_owned(self, card_id: UUID, owner_key: str) -> Result[CardRow | None]:
        row = self.rows.get(card_id)
        return ok(row if row is not None and row.owner_key == owner_key else None)

    async def find_done(
        self, owner_key: str, render_hash: str, now: datetime
    ) -> Result[CardRow | None]:
        self.calls.append("find_done")
        for row in self.rows.values():
            if (
                row.owner_key == owner_key
                and row.render_hash == render_hash
                and row.status == "done"
                and row.expires_at is not None
                and row.expires_at > now
            ):
                return ok(row)
        return ok(None)

    async def in_flight(self, owner_key: str) -> Result[UUID | None]:
        self.calls.append("in_flight")
        if "in_flight" in self.fail:
            return err(FakeStoreError("in_flight"))
        for row in self.rows.values():
            if row.owner_key == owner_key and row.status in ("queued", "rendering"):
                return ok(row.id)
        return ok(None)

    async def backlog(self) -> Result[int]:
        self.calls.append("backlog")
        if self.backlog_value is not None:
            return ok(self.backlog_value)
        return ok(sum(1 for r in self.rows.values() if r.status in ("queued", "rendering")))

    async def claim_resend(self, card_id: UUID, now: datetime, *, min_gap_s: int) -> Result[bool]:
        self.calls.append("claim_resend")
        row = self.rows[card_id]
        last = row.delivery_requested_at
        if last is not None and last >= now - timedelta(seconds=min_gap_s):
            return ok(False)
        self.rows[card_id] = dataclasses.replace(row, delivery_requested_at=now)
        return ok(True)

    async def mark_rendering(self, card_id: UUID, now: datetime) -> Result[bool]:
        return ok(False)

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
        return ok(False)

    async def mark_failed(self, card_id: UUID, code: str, now: datetime) -> Result[bool]:
        self.calls.append("mark_failed")
        self.failed.append((card_id, code))
        row = self.rows[card_id]
        if row.status not in ("queued", "rendering") or row.recipient_name is None:
            return ok(False)
        self.rows[card_id] = dataclasses.replace(
            row, status="failed", failure_code=code, expires_at=now + timedelta(days=1)
        )
        return ok(True)

    async def set_delivered(self, card_id: UUID, ids: DeliveredIds, now: datetime) -> Result[None]:
        return ok(None)

    async def set_delivery_error(self, card_id: UUID, code: str, now: datetime) -> Result[None]:
        return ok(None)

    async def expired(self, now: datetime, limit: int) -> Result[list[CardRow]]:
        return ok([])

    async def stuck(
        self,
        older_than: datetime,
        limit: int,
        *,
        queued_older_than: datetime | None = None,
    ) -> Result[list[CardRow]]:
        return ok([])

    async def delete(self, card_id: UUID) -> Result[None]:
        self.rows.pop(card_id, None)
        return ok(None)


class FakeBudget:
    """A charge-first ``CardBudgetStore`` keyed by owner."""

    def __init__(self) -> None:
        self.used: dict[str, tuple[int, int]] = {}
        self.claims: list[str] = []
        self.refunds: list[tuple[str, int]] = []
        self.fail_claim = False

    async def claim(self, owner_key: str, *, limit: int, now: datetime) -> Result[BudgetVerdict]:
        self.claims.append(owner_key)
        if self.fail_claim:
            return err(FakeStoreError("claim"))
        day = day_index_for(now)
        stored_day, used = self.used.get(owner_key, (day, 0))
        used = used + 1 if stored_day == day else 1
        self.used[owner_key] = (day, used)
        return ok(BudgetVerdict(used <= limit, used, limit, day, day_resets_at(day)))

    async def refund(self, owner_key: str, *, day_index: int) -> Result[None]:
        self.refunds.append((owner_key, day_index))
        stored_day, used = self.used.get(owner_key, (day_index, 0))
        if stored_day == day_index and used > 0:
            self.used[owner_key] = (stored_day, used - 1)
        return ok(None)

    async def peek(self, owner_key: str, *, limit: int, now: datetime) -> Result[BudgetVerdict]:
        day = day_index_for(now)
        stored_day, used = self.used.get(owner_key, (day, 0))
        used = used if stored_day == day else 0
        return ok(BudgetVerdict(used < limit, used, limit, day, day_resets_at(day)))


class FakeQueue:
    def __init__(self) -> None:
        self.enqueued: list[tuple[UUID, int | None, int | None]] = []
        self.fail = False

    async def enqueue(
        self, card_id: UUID, deliver_chat_id: int | None, progress_message_id: int | None
    ) -> Result[None]:
        if self.fail:
            return err(FakeStoreError("enqueue"))
        self.enqueued.append((card_id, deliver_chat_id, progress_message_id))
        return ok(None)


class FakeModerator:
    def __init__(self, denied: frozenset[str] = frozenset()) -> None:
        self.denied = denied
        self.seen: list[str] = []

    async def allows(self, text: str) -> bool:
        self.seen.append(text)
        return text not in self.denied


@dataclasses.dataclass
class Harness:
    repo: FakeRepo
    budget: FakeBudget
    queue: FakeQueue
    moderator: FakeModerator
    ports: CardPorts
    policy: NewYearCardPolicy


@pytest.fixture
def harness() -> Harness:
    repo, budget, queue, moderator = FakeRepo(), FakeBudget(), FakeQueue(), FakeModerator()
    ports = CardPorts(repo=repo, budget=budget, queue=queue, moderator=moderator, clock=lambda: NOW)
    return Harness(repo, budget, queue, moderator, ports, NewYearCardPolicy(enabled=True))


@pytest.fixture
def fresh_policy_log() -> Iterator[None]:
    """The policy logs each forced-off reason once per PROCESS; give each test a fresh one."""
    saved = set(policy_module._LOGGED_REASONS)
    policy_module._LOGGED_REASONS.clear()
    yield
    policy_module._LOGGED_REASONS.clear()
    policy_module._LOGGED_REASONS.update(saved)
