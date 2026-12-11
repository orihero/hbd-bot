"""``bayram.db.newyear_cards``: the card repository, the daily budget and the ``/forget`` arm.

NEW_YEAR_CARDS_SPEC §3.1, §3.2, §7.1. SQLite through ``tests/test_db/conftest.py``; the partial
unique index and the conditional updates are exercised for real.
"""

from __future__ import annotations

import dataclasses
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bayram.cards.catalogue import RENDERER_VERSION
from bayram.cards.ports import (
    CardBudgetStore,
    DeliveredIds,
    NewCard,
    NewYearCardRepo,
    StoredCardMedia,
)
from bayram.cards.wire import ERASED_OWNER_KEY, ERASED_RENDER_HASH, render_hash
from bayram.contracts import Err, Language, Result, is_ok
from bayram.db.models.newyear_card import NewYearCardRow
from bayram.db.models.newyear_card_budget import NewYearCardBudgetRow
from bayram.db.newyear_cards import (
    NewYearCardEraser,
    SqlCardBudget,
    SqlNewYearCardRepo,
    delete_stale_budgets,
)
from bayram.lyric_budget import day_index_for, day_resets_at

NOW = datetime(2026, 12, 20, 10, 0, tzinfo=UTC)
USER = 777_001
OWNER = f"tg:{USER}"
NAME = "Gʻayrat aka"
SENDER = "Aziz"


def _card(owner: str = OWNER, user: int = USER, *, budget_day: int | None = None) -> NewCard:
    return NewCard(
        owner_key=owner,
        telegram_user_id=user,
        channel="bot",
        style_id="s07",
        locale="uz_latn",
        ui_language=Language.UZ_LATN,
        recipient_name=NAME,
        sender_name=SENDER,
        render_hash=render_hash(style_id="s07", locale="uz_latn", recipient=NAME, sender=SENDER),
        renderer_version=RENDERER_VERSION,
        budget_day_index=budget_day,
    )


def _value[T](result: Result[T]) -> T:
    assert is_ok(result), result
    return result.value


def _media(card_id: UUID, ext: str) -> StoredCardMedia:
    return StoredCardMedia(key=f"cards/{card_id}/card.{ext}", sha256="a" * 64, size_bytes=10)


async def _insert(repo: SqlNewYearCardRepo, card: NewCard | None = None) -> UUID:
    inserted = await repo.insert(card or _card())
    assert is_ok(inserted)
    assert inserted.value is not None
    return inserted.value


async def _finish(repo: SqlNewYearCardRepo, card_id: UUID, *, expires_at: datetime) -> None:
    assert is_ok(await repo.mark_rendering(card_id, NOW))
    done = await repo.mark_done(
        card_id,
        mp4=_media(card_id, "mp4"),
        jpg=_media(card_id, "jpg"),
        gif=None,
        now=NOW,
        expires_at=expires_at,
    )
    assert is_ok(done)
    assert done.value is True


def test_the_sql_stores_satisfy_the_frozen_ports(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    assert isinstance(SqlNewYearCardRepo(sessions), NewYearCardRepo)
    assert isinstance(SqlCardBudget(sessions), CardBudgetStore)


# ---------------------------------------------------------------------------
# The budget
# ---------------------------------------------------------------------------
async def test_the_claim_is_charge_first_and_refused_past_the_limit(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    budget = SqlCardBudget(sessions)

    verdicts = [await budget.claim(OWNER, limit=2, now=NOW) for _ in range(3)]

    assert all(is_ok(v) for v in verdicts)
    values = [v.value for v in verdicts if is_ok(v)]
    assert [v.allowed for v in values] == [True, True, False]
    assert [v.used for v in values] == [1, 2, 3]
    assert values[-1].remaining == 0
    assert values[0].day_index == day_index_for(NOW)
    assert values[0].resets_at == day_resets_at(day_index_for(NOW))


async def test_the_refund_only_touches_the_matching_day_and_never_goes_negative(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    budget = SqlCardBudget(sessions)
    today = day_index_for(NOW)
    assert is_ok(await budget.claim(OWNER, limit=5, now=NOW))

    assert is_ok(await budget.refund(OWNER, day_index=today - 1))
    peeked = await budget.peek(OWNER, limit=5, now=NOW)
    assert is_ok(peeked)
    assert peeked.value.used == 1

    assert is_ok(await budget.refund(OWNER, day_index=today))
    assert is_ok(await budget.refund(OWNER, day_index=today))
    peeked = await budget.peek(OWNER, limit=5, now=NOW)
    assert is_ok(peeked)
    assert peeked.value.used == 0


async def test_the_day_rolls_over_and_peek_reads_zero_on_a_stale_day_without_writing(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    budget = SqlCardBudget(sessions)
    for _ in range(3):
        assert is_ok(await budget.claim(OWNER, limit=3, now=NOW))
    tomorrow = NOW + timedelta(days=1)

    peeked = await budget.peek(OWNER, limit=3, now=tomorrow)
    assert is_ok(peeked)
    assert peeked.value.used == 0
    assert peeked.value.allowed is True
    async with sessions() as session:
        stored = await session.scalar(
            sa.select(NewYearCardBudgetRow.day_index).where(NewYearCardBudgetRow.owner_key == OWNER)
        )
    assert stored == day_index_for(NOW)  # peek never wrote

    claimed = await budget.claim(OWNER, limit=3, now=tomorrow)
    assert is_ok(claimed)
    assert claimed.value.used == 1
    assert claimed.value.allowed is True


async def test_peek_on_an_unknown_owner_is_zero(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    peeked = await SqlCardBudget(sessions).peek("tg:5", limit=5, now=NOW)
    assert is_ok(peeked)
    assert (peeked.value.used, peeked.value.allowed, peeked.value.remaining) == (0, True, 5)


async def test_stale_budget_rows_are_deleted_after_two_days(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    budget = SqlCardBudget(sessions)
    assert is_ok(await budget.claim("tg:1", limit=5, now=NOW - timedelta(days=3)))
    assert is_ok(await budget.claim("tg:2", limit=5, now=NOW - timedelta(days=2)))

    deleted = await delete_stale_budgets(sessions, now=NOW)

    assert is_ok(deleted)
    assert deleted.value == 1
    async with sessions() as session:
        owners = set((await session.scalars(sa.select(NewYearCardBudgetRow.owner_key))).all())
    assert owners == {"tg:2"}


# ---------------------------------------------------------------------------
# The repository
# ---------------------------------------------------------------------------
async def test_the_partial_unique_index_allows_one_in_flight_card_per_owner(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    repo = SqlNewYearCardRepo(sessions)
    first = await _insert(repo)

    conflict = await repo.insert(_card())
    other_owner = await repo.insert(_card("tg:2", 2))

    assert is_ok(conflict)
    assert conflict.value is None
    assert is_ok(other_owner)
    assert other_owner.value is not None
    in_flight = await repo.in_flight(OWNER)
    assert is_ok(in_flight)
    assert in_flight.value == first
    backlog = await repo.backlog()
    assert is_ok(backlog)
    assert backlog.value == 2


async def test_a_second_card_is_allowed_once_the_first_is_done_or_failed(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    repo = SqlNewYearCardRepo(sessions)
    first = await _insert(repo)
    await _finish(repo, first, expires_at=NOW + timedelta(days=30))
    second = await _insert(repo)
    assert is_ok(await repo.mark_failed(second, "render", NOW))

    third = await repo.insert(_card())

    assert is_ok(third)
    assert third.value is not None


async def test_a_check_constraint_violation_is_an_err_not_a_conflict(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    repo = SqlNewYearCardRepo(sessions)
    bad = _card()
    object.__setattr__(bad, "owner_key", "vis:abc")

    inserted = await repo.insert(bad)

    assert not is_ok(inserted)


async def test_find_done_respects_owner_hash_and_expiry(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    repo = SqlNewYearCardRepo(sessions)
    card = _card()
    card_id = await _insert(repo, card)
    await _finish(repo, card_id, expires_at=NOW + timedelta(days=1))

    hit = await repo.find_done(OWNER, card.render_hash, NOW)
    other_owner = await repo.find_done("tg:2", card.render_hash, NOW)
    other_hash = await repo.find_done(OWNER, "b" * 64, NOW)
    expired = await repo.find_done(OWNER, card.render_hash, NOW + timedelta(days=2))

    assert is_ok(hit)
    assert hit.value is not None
    assert hit.value.id == card_id
    assert hit.value.status == "done"
    assert hit.value.mp4_key == f"cards/{card_id}/card.mp4"
    assert hit.value.ui_language is Language.UZ_LATN
    for miss in (other_owner, other_hash, expired):
        assert is_ok(miss)
        assert miss.value is None


async def test_get_owned_hides_another_owners_card(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    repo = SqlNewYearCardRepo(sessions)
    card_id = await _insert(repo)

    mine = await repo.get_owned(card_id, OWNER)
    theirs = await repo.get_owned(card_id, "tg:2")

    assert is_ok(mine)
    assert mine.value is not None
    assert is_ok(theirs)
    assert theirs.value is None


async def test_claim_resend_is_throttled_to_one_per_gap(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    repo = SqlNewYearCardRepo(sessions)
    card_id = await _insert(repo)

    first = await repo.claim_resend(card_id, NOW, min_gap_s=30)
    too_soon = await repo.claim_resend(card_id, NOW + timedelta(seconds=10), min_gap_s=30)
    later = await repo.claim_resend(card_id, NOW + timedelta(seconds=31), min_gap_s=30)

    assert [r.value for r in (first, too_soon, later) if is_ok(r)] == [True, False, True]


async def test_a_claimed_resend_clears_the_previous_delivery_outcome(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    """The Mini App polls ``delivery`` after "send": it must not read the LAST attempt's."""
    repo = SqlNewYearCardRepo(sessions)
    card_id = await _insert(repo)
    await _finish(repo, card_id, expires_at=NOW + timedelta(days=30))
    assert is_ok(await repo.set_delivered(card_id, DeliveredIds("anim", "photo"), NOW))
    assert is_ok(await repo.set_delivery_error(card_id, "blocked", NOW))

    claimed = await repo.claim_resend(card_id, NOW + timedelta(minutes=1), min_gap_s=30)

    assert _value(claimed) is True
    row = _value(await repo.get(card_id))
    assert row is not None
    assert (row.delivered_at, row.delivery_error) == (None, None)
    assert row.tg_animation_file_id == "anim"  # the cached file_id survives


async def test_mark_failed_sets_the_one_day_clock_and_never_touches_a_done_card(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    repo = SqlNewYearCardRepo(sessions)
    failing = await _insert(repo)
    assert is_ok(await repo.mark_failed(failing, "timeout", NOW))
    done = await _insert(repo)
    await _finish(repo, done, expires_at=NOW + timedelta(days=30))
    assert is_ok(await repo.mark_failed(done, "timeout", NOW))

    failed_row = _value(await repo.get(failing))
    done_row = _value(await repo.get(done))

    assert failed_row is not None
    assert (failed_row.status, failed_row.failure_code) == ("failed", "timeout")
    assert failed_row.expires_at == NOW + timedelta(days=1)
    assert done_row is not None
    assert done_row.status == "done"
    assert done_row.expires_at == NOW + timedelta(days=30)


async def test_set_delivered_keeps_file_ids_and_clears_the_delivery_error(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    repo = SqlNewYearCardRepo(sessions)
    card_id = await _insert(repo)
    await _finish(repo, card_id, expires_at=NOW + timedelta(days=30))
    assert is_ok(await repo.set_delivery_error(card_id, "blocked", NOW))

    assert is_ok(await repo.set_delivered(card_id, DeliveredIds("anim", "photo"), NOW))
    assert is_ok(await repo.set_delivered(card_id, DeliveredIds(None, None), NOW))

    row = _value(await repo.get(card_id))
    assert row is not None
    assert (row.tg_animation_file_id, row.tg_photo_file_id) == ("anim", "photo")
    assert row.delivery_error is None
    assert row.delivered_at == NOW
    assert row.status == "done"


async def test_stuck_and_expired_find_the_rows_the_retention_pass_needs(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    repo = SqlNewYearCardRepo(sessions)
    stuck_id = await _insert(repo)
    done_id = await _insert(repo, _card("tg:2", 2))
    await _finish(repo, done_id, expires_at=NOW + timedelta(days=1))
    null_clock = await _insert(repo, _card("tg:3", 3))
    async with sessions.begin() as session:
        await session.execute(
            sa.update(NewYearCardRow)
            .where(NewYearCardRow.id == null_clock)
            .values(status="failed", expires_at=None, created_at=NOW - timedelta(days=2))
        )

    later = max(NOW, datetime.now(UTC)) + timedelta(days=3)
    stuck = _value(await repo.stuck(later, 100))
    expired = _value(await repo.expired(later, 100))

    assert [row.id for row in stuck] == [stuck_id]
    # The NULL-clock safety net (§3.2 step 3) is literal: any row with no clock that is older
    # than a day — which includes a queued row the reaper (run first) would already have failed.
    assert {row.id for row in expired} == {done_id, null_clock, stuck_id}


# ---------------------------------------------------------------------------
# Erasure, and what it does to the conditional transitions
# ---------------------------------------------------------------------------
async def test_rendering_and_done_are_no_ops_on_an_erased_row(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    repo = SqlNewYearCardRepo(sessions)
    queued = await _insert(repo)
    rendering = await _insert(repo, _card("tg:2", 2))
    assert is_ok(await repo.mark_rendering(rendering, NOW))
    eraser = NewYearCardEraser(sessions, clock=lambda: NOW)
    assert is_ok(await eraser.erase(USER))
    assert is_ok(await eraser.erase(2))

    marked = await repo.mark_rendering(queued, NOW)
    done = await repo.mark_done(
        rendering,
        mp4=_media(rendering, "mp4"),
        jpg=_media(rendering, "jpg"),
        gif=None,
        now=NOW,
        expires_at=NOW + timedelta(days=30),
    )

    assert is_ok(marked)
    assert marked.value is False
    assert is_ok(done)
    assert done.value is False
    row = _value(await repo.get(rendering))
    assert row is not None
    assert (row.status, row.failure_code) == ("failed", "erased")


async def test_the_eraser_leaves_no_identifier_name_or_hash_and_keeps_the_budget(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    repo = SqlNewYearCardRepo(sessions)
    budget = SqlCardBudget(sessions)
    assert is_ok(await budget.claim(OWNER, limit=5, now=NOW))
    done_card = _card()
    done_id = await _insert(repo, done_card)
    await _finish(repo, done_id, expires_at=NOW + timedelta(days=30))
    queued_id = await _insert(repo)
    other = await _insert(repo, _card("tg:2", 2))

    eraser = NewYearCardEraser(sessions, clock=lambda: NOW)
    assert eraser.name == "newyear_cards"
    assert is_ok(await eraser.erase(USER))
    assert is_ok(await eraser.erase(USER))  # idempotent

    async with sessions() as session:
        rows = {
            row.id: row
            for row in (
                await session.scalars(
                    sa.select(NewYearCardRow).where(NewYearCardRow.id.in_([done_id, queued_id]))
                )
            ).all()
        }
        budget_rows = (await session.scalars(sa.select(NewYearCardBudgetRow.owner_key))).all()
    for row in rows.values():
        values: dict[str, Any] = {c.name: getattr(row, c.name) for c in NewYearCardRow.__table__.c}
        text = " ".join(str(v) for v in values.values())
        assert str(USER) not in text
        assert NAME not in text
        assert SENDER not in text
        assert done_card.render_hash not in text
        assert row.owner_key == ERASED_OWNER_KEY
        assert row.render_hash == ERASED_RENDER_HASH
        assert row.telegram_user_id is None
        assert row.expires_at == NOW
    assert rows[done_id].status == "done"
    assert rows[done_id].failure_code is None
    assert (rows[queued_id].status, rows[queued_id].failure_code) == ("failed", "erased")
    untouched = _value(await repo.get(other))
    assert untouched is not None
    assert untouched.recipient_name == NAME
    assert list(budget_rows) == [OWNER]


async def test_a_failed_insert_never_logs_the_names_it_was_binding(
    sessions: async_sessionmaker[AsyncSession], caplog: Any
) -> None:
    """§3.2 "logs never carry a name": SQLAlchemy errors stringify WITH their parameters."""
    import logging

    from bayram.errors import StorageError
    from bayram.logging import JsonFormatter

    caplog.set_level(logging.DEBUG, logger="bayram")
    repo = SqlNewYearCardRepo(sessions)
    bad_channel = dataclasses.replace(_card(), channel="nope")  # type: ignore[arg-type]  # CHECK
    async with sessions.begin() as session:
        await session.execute(sa.text("ALTER TABLE newyear_cards RENAME TO newyear_cards_gone"))

    missing_table = await repo.insert(_card())  # an OperationalError
    async with sessions.begin() as session:
        await session.execute(sa.text("ALTER TABLE newyear_cards_gone RENAME TO newyear_cards"))
    violated = await repo.insert(bad_channel)

    for outcome in (missing_table, violated):
        assert not is_ok(outcome)
        assert isinstance(outcome.error, StorageError)
        assert outcome.error.__cause__ is None
    formatter = JsonFormatter()
    rendered = " ".join(formatter.format(record) for record in caplog.records)
    assert caplog.records
    assert NAME not in rendered
    assert SENDER not in rendered
    assert isinstance(missing_table, Err)
    assert NAME not in str(missing_table.error.to_log_dict())
