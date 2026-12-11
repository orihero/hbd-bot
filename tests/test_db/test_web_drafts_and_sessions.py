"""``web_drafts`` and ``web_sessions`` — the web surface's two stores (WEB_AND_MINI_APP_BUILD_PLAN §4.4)."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bayram.contracts import is_ok
from bayram.db import web_sessions
from bayram.db.models import WebDraftRow, WebSessionRow
from bayram.db.purge import purge_expired
from bayram.db.web_drafts import DraftOwner, SqlWebDrafts, WebDraftEraser
from bayram.db.web_erasure import web_erasure_arms
from bayram.db.web_sessions import WebSessionEraser
from tests.test_db.conftest import MovableClock

_USER: Final[int] = 5_300_000_000_001
_VISITOR: Final[str] = "a" * 64


@pytest.fixture
def drafts(sessions: async_sessionmaker[AsyncSession], clock: MovableClock) -> SqlWebDrafts:
    return SqlWebDrafts(sessions, clock=clock)


def test_a_draft_owner_is_an_account_or_a_visitor_never_both_or_neither() -> None:
    with pytest.raises(ValueError):
        DraftOwner()
    with pytest.raises(ValueError):
        DraftOwner(telegram_user_id=_USER, visitor_key_sha256=_VISITOR)


async def test_a_stale_version_loses_and_the_newer_answers_survive(drafts: SqlWebDrafts) -> None:
    # Arrange
    owner = DraftOwner(visitor_key_sha256=_VISITOR)
    created = await drafts.create(owner, {"recipient": "Dilnoza"})
    assert is_ok(created)
    draft = created.value

    # Act — two tabs both read version 1.
    first = await drafts.save(draft.id, owner, expected_version=1, payload={"recipient": "A"})
    second = await drafts.save(draft.id, owner, expected_version=1, payload={"recipient": "B"})
    stored = await drafts.get(draft.id, owner)

    # Assert
    assert is_ok(first) and first.value == 2
    assert is_ok(second) and second.value is None
    assert is_ok(stored) and stored.value is not None
    assert stored.value.payload == {"recipient": "A"}


async def test_someone_elses_draft_is_invisible(drafts: SqlWebDrafts) -> None:
    created = await drafts.create(DraftOwner(visitor_key_sha256=_VISITOR), {"k": 1})
    assert is_ok(created)

    other = await drafts.get(created.value.id, DraftOwner(visitor_key_sha256="b" * 64))
    account = await drafts.get(created.value.id, DraftOwner(telegram_user_id=_USER))

    assert is_ok(other) and other.value is None
    assert is_ok(account) and account.value is None


async def test_sign_in_claims_the_browsers_drafts_once(drafts: SqlWebDrafts) -> None:
    # Arrange
    created = await drafts.create(DraftOwner(visitor_key_sha256=_VISITOR), {"k": 1})
    assert is_ok(created)

    # Act
    claimed = await drafts.claim(visitor_key_sha256=_VISITOR, telegram_user_id=_USER)
    again = await drafts.claim(visitor_key_sha256=_VISITOR, telegram_user_id=_USER + 1)
    latest = await drafts.latest(_USER)

    # Assert
    assert is_ok(claimed) and claimed.value == 1
    assert is_ok(again) and again.value == 0
    assert is_ok(latest) and latest.value is not None
    assert latest.value.id == created.value.id
    assert latest.value.telegram_user_id == _USER


async def test_an_abandoned_draft_is_swept_and_a_live_one_is_not(
    sessions: async_sessionmaker[AsyncSession], drafts: SqlWebDrafts, clock: MovableClock
) -> None:
    # Arrange
    assert is_ok(await drafts.create(DraftOwner(telegram_user_id=_USER), {"k": 1}))
    clock.advance(days=8)
    assert is_ok(await drafts.create(DraftOwner(telegram_user_id=_USER), {"k": 2}))

    # Act
    report = await purge_expired(sessions, now=clock.now)

    # Assert
    assert is_ok(report) and report.value.web_drafts_deleted == 1
    async with sessions() as session:
        left = (await session.execute(sa.select(WebDraftRow.payload))).scalars().all()
    assert left == [{"k": 2}]


async def test_a_web_session_is_live_until_revoked_or_expired(
    sessions: async_sessionmaker[AsyncSession], clock: MovableClock
) -> None:
    # Arrange
    async with sessions.begin() as session:
        row = await web_sessions.create(
            session,
            telegram_user_id=_USER,
            token_sha256="c" * 64,
            csrf_token="d" * 64,
            created_ip="203.0.113.7",
            user_agent="test",
            now=clock.now,
            expires_at=clock.now + timedelta(days=30),
        )
        session_id = row.id

    # Act / Assert
    async with sessions.begin() as session:
        assert await web_sessions.get_live(session, token_sha256="c" * 64, now=clock.now)
        await web_sessions.revoke(session, session_id=session_id, now=clock.now)
    async with sessions() as session:
        assert await web_sessions.get_live(session, token_sha256="c" * 64, now=clock.now) is None


async def test_sign_out_everywhere_and_the_expiry_sweep(
    sessions: async_sessionmaker[AsyncSession], clock: MovableClock
) -> None:
    async with sessions.begin() as session:
        for index in range(2):
            await web_sessions.create(
                session,
                telegram_user_id=_USER,
                token_sha256=f"{index}" * 64,
                csrf_token="d" * 64,
                created_ip=None,
                user_agent=None,
                now=clock.now,
                expires_at=clock.now + timedelta(days=1),
            )
        assert (
            await web_sessions.revoke_all_for_account(
                session, telegram_user_id=_USER, now=clock.now
            )
            == 2
        )

    report = await purge_expired(sessions, now=clock.advance(days=2))

    assert is_ok(report) and report.value.web_sessions_deleted == 2


async def test_the_erasure_arms_delete_this_accounts_drafts_and_sessions(
    sessions: async_sessionmaker[AsyncSession], drafts: SqlWebDrafts, clock: MovableClock
) -> None:
    # Arrange
    assert is_ok(await drafts.create(DraftOwner(telegram_user_id=_USER), {"k": 1}))
    assert is_ok(await drafts.create(DraftOwner(telegram_user_id=_USER + 1), {"k": 2}))
    async with sessions.begin() as session:
        await web_sessions.create(
            session,
            telegram_user_id=_USER,
            token_sha256="e" * 64,
            csrf_token="d" * 64,
            created_ip=None,
            user_agent=None,
            now=clock.now,
            expires_at=clock.now + timedelta(days=1),
        )

    # Act
    for arm in web_erasure_arms(sessions):
        assert is_ok(await arm.erase(_USER))

    # Assert
    async with sessions() as session:
        draft_owners = (await session.execute(sa.select(WebDraftRow.telegram_user_id))).scalars()
        assert list(draft_owners) == [_USER + 1]
        assert (await session.scalar(sa.select(sa.func.count()).select_from(WebSessionRow))) == 0
    assert [arm.name for arm in web_erasure_arms(sessions)] == [
        "web_drafts",
        "web_sessions",
        "share_links",
        "newyear_cards",
        "name_videos",
    ]
    assert web_erasure_arms(None) == ()
    assert isinstance(web_erasure_arms(sessions)[0], WebDraftEraser)
    assert isinstance(web_erasure_arms(sessions)[1], WebSessionEraser)
