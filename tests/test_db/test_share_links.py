"""``share_links``: the public page's narrow query, one live link per order, refund and erasure.

WEB_AND_MINI_APP_BUILD_PLAN §4.4 (R4). The recipient's name is never public, and the first two
tests are what keep that structural rather than intended: the only query the ``/g/`` page may
run is compiled here and searched for any ``recipient_`` column and for the ``briefs`` table.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Final
from uuid import UUID, uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bayram.contracts import AssetKind, OrderState, is_ok
from bayram.db import share_links as share_links_module
from bayram.db.credit_settlement import refund
from bayram.db.credits import SqlCreditLedger
from bayram.db.enums import CreditReason, ShareLinkRevokeReason
from bayram.db.models import AssetRow, ShareLinkRow, ShareLinkStatsRow
from bayram.db.repository import SqlKitRepository
from bayram.db.retention import RetentionClass
from bayram.db.share_links import (
    ShareLinkEraser,
    SqlShareLinks,
    create_link,
    mint_short_code,
    public_share_statement,
)
from tests.test_db.conftest import MovableClock, new_order

_USER: Final[int] = 5_200_000_000_001
_SONG_LIFE: Final[timedelta] = timedelta(days=365)


async def _order_with_song(
    repository: SqlKitRepository,
    sessions: async_sessionmaker[AsyncSession],
    clock: MovableClock,
    *,
    telegram_user_id: int = _USER,
    with_card: bool = True,
) -> UUID:
    order = new_order(state=OrderState.DELIVERED, telegram_user_id=telegram_user_id)
    created = await repository.create_order(order)
    assert is_ok(created), created
    kinds = [AssetKind.SONG] + ([AssetKind.LYRIC_CARD] if with_card else [])
    async with sessions.begin() as session:
        for kind in kinds:
            session.add(
                AssetRow(
                    id=uuid4(),
                    order_id=order.id,
                    kind=kind,
                    variant_index=0,
                    path=f"{order.id}/{kind.value}",
                    storage_key=f"orders/{order.id}/{kind.value}",
                    mime="audio/mpeg" if kind is AssetKind.SONG else "image/png",
                    size_bytes=1,
                    duration_s=90.0 if kind is AssetKind.SONG else 0.0,
                    sha256="0" * 64,
                    retention_class=RetentionClass.PAID_AUDIO,
                    expires_at=clock.now + _SONG_LIFE,
                    created_at=clock.now,
                )
            )
    return order.id


# ---------------------------------------------------------------------------
# The structural privacy guarantee
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("dialect_name", ["postgresql", "sqlite"])
def test_the_public_query_never_names_a_recipient_column(dialect_name: str) -> None:
    # Arrange
    statement = public_share_statement("abcdefghij12", now=datetime(2026, 11, 27))

    # Act
    dialect = postgresql.dialect() if dialect_name == "postgresql" else sqlite.dialect()  # type: ignore[no-untyped-call]
    compiled = str(statement.compile(dialect=dialect)).lower()

    # Assert — no recipient column, and not even the table that holds them.
    assert "recipient_" not in compiled
    assert "briefs" not in compiled


def test_the_public_query_selects_only_the_narrow_dto() -> None:
    # Arrange / Act
    names = [
        column.name
        for column in public_share_statement("x" * 12, now=datetime(2026, 1, 1)).selected_columns
    ]

    # Assert — widening this list is a privacy change and must be made here, on purpose.
    assert names == [
        "short_code",
        "sender_display",
        "show_lyrics",
        "expires_at",
        "song_key",
        "song_mime",
        "song_duration_s",
        "lyric_card_key",
    ]


def test_a_minted_code_is_base62_and_never_shorter_than_ten() -> None:
    code = mint_short_code()
    assert len(code) >= 10 and code.isalnum() and code.isascii()
    with pytest.raises(ValueError):
        mint_short_code(9)


# ---------------------------------------------------------------------------
# Behaviour
# ---------------------------------------------------------------------------
async def test_a_link_resolves_to_the_song_and_hides_the_card_unless_lyrics_are_shown(
    repository: SqlKitRepository, sessions: async_sessionmaker[AsyncSession], clock: MovableClock
) -> None:
    # Arrange
    order_id = await _order_with_song(repository, sessions, clock)
    store = SqlShareLinks(sessions, clock=clock)

    # Act
    hidden = await store.create(
        order_id=order_id, telegram_user_id=_USER, show_lyrics=False, sender_display="Aziz"
    )
    assert is_ok(hidden) and hidden.value is not None
    first = await store.public(hidden.value.short_code)
    shown = await store.create(
        order_id=order_id, telegram_user_id=_USER, show_lyrics=True, sender_display=None
    )
    assert is_ok(shown) and shown.value is not None
    stale = await store.public(hidden.value.short_code)
    second = await store.public(shown.value.short_code)

    # Assert — the link inherits the song's clock; re-sharing kills the old code.
    assert hidden.value.expires_at == clock.now + _SONG_LIFE
    assert is_ok(first) and first.value is not None
    assert first.value.song_key == f"orders/{order_id}/song"
    assert first.value.lyric_card_key is None
    assert first.value.sender_display == "Aziz"
    assert is_ok(stale) and stale.value is None
    assert is_ok(second) and second.value is not None
    assert second.value.lyric_card_key == f"orders/{order_id}/lyric_card"


async def test_an_order_without_a_song_cannot_be_shared(
    repository: SqlKitRepository, sessions: async_sessionmaker[AsyncSession], clock: MovableClock
) -> None:
    order = new_order(state=OrderState.FAILED, telegram_user_id=_USER)
    assert is_ok(await repository.create_order(order))

    minted = await SqlShareLinks(sessions, clock=clock).create(
        order_id=order.id, telegram_user_id=_USER, show_lyrics=False, sender_display=None
    )

    assert is_ok(minted) and minted.value is None


async def test_the_database_refuses_two_live_links_for_one_order(
    repository: SqlKitRepository, sessions: async_sessionmaker[AsyncSession], clock: MovableClock
) -> None:
    # Arrange
    order_id = await _order_with_song(repository, sessions, clock)
    async with sessions.begin() as session:
        await create_link(
            session,
            order_id=order_id,
            telegram_user_id=_USER,
            show_lyrics=False,
            sender_display=None,
            now=clock.now,
        )

    # Act / Assert — a writer that skipped the revoke is stopped by the partial index.
    with pytest.raises(IntegrityError):
        async with sessions.begin() as session:
            session.add(
                ShareLinkRow(
                    short_code=mint_short_code(),
                    order_id=order_id,
                    telegram_user_id=_USER,
                    show_lyrics=False,
                    expires_at=clock.now + _SONG_LIFE,
                    created_at=clock.now,
                )
            )


async def test_an_expired_link_resolves_to_nothing(
    repository: SqlKitRepository, sessions: async_sessionmaker[AsyncSession], clock: MovableClock
) -> None:
    order_id = await _order_with_song(repository, sessions, clock)
    store = SqlShareLinks(sessions, clock=clock)
    minted = await store.create(
        order_id=order_id, telegram_user_id=_USER, show_lyrics=False, sender_display=None
    )
    assert is_ok(minted) and minted.value is not None

    clock.advance(days=366)
    answer = await store.public(minted.value.short_code)

    assert is_ok(answer) and answer.value is None


async def test_a_view_is_counted_against_a_live_link(
    repository: SqlKitRepository, sessions: async_sessionmaker[AsyncSession], clock: MovableClock
) -> None:
    order_id = await _order_with_song(repository, sessions, clock)
    store = SqlShareLinks(sessions, clock=clock)
    minted = await store.create(
        order_id=order_id, telegram_user_id=_USER, show_lyrics=False, sender_display=None
    )
    assert is_ok(minted) and minted.value is not None

    assert is_ok(await store.record_view(minted.value.short_code))
    assert is_ok(await store.record_view(minted.value.short_code, played=True))

    async with sessions() as session:
        stats = (await session.execute(sa.select(ShareLinkStatsRow))).scalar_one()
    assert (stats.views, stats.plays, stats.last_viewed_at) == (1, 1, clock.now)


async def test_ensure_keeps_the_live_code_and_updates_its_options_in_place(
    repository: SqlKitRepository, sessions: async_sessionmaker[AsyncSession], clock: MovableClock
) -> None:
    # Arrange
    order_id = await _order_with_song(repository, sessions, clock)
    store = SqlShareLinks(sessions, clock=clock)

    # Act
    first = await store.ensure(
        order_id=order_id, telegram_user_id=_USER, show_lyrics=False, sender_display=None
    )
    second = await store.ensure(
        order_id=order_id, telegram_user_id=_USER, show_lyrics=True, sender_display="Aziz"
    )
    foreign = await store.for_owner(order_id=order_id, telegram_user_id=_USER + 1)

    # Assert — one code, the new options, and nothing for another account.
    assert is_ok(first) and first.value is not None
    assert is_ok(second) and second.value is not None
    assert second.value.short_code == first.value.short_code
    assert (second.value.show_lyrics, second.value.sender_display) == (True, "Aziz")
    assert (second.value.views, second.value.plays) == (0, 0)
    assert is_ok(foreign) and foreign.value is None
    async with sessions() as session:
        rows = (await session.scalars(sa.select(ShareLinkRow))).all()
    assert len(rows) == 1


async def test_ensure_mints_a_new_code_once_the_old_link_has_expired(
    repository: SqlKitRepository, sessions: async_sessionmaker[AsyncSession], clock: MovableClock
) -> None:
    # Arrange — a link minted a year ago whose clock ran out, while the song was re-archived.
    order_id = await _order_with_song(repository, sessions, clock)
    store = SqlShareLinks(sessions, clock=clock)
    old = await store.ensure(
        order_id=order_id, telegram_user_id=_USER, show_lyrics=False, sender_display=None
    )
    assert is_ok(old) and old.value is not None
    async with sessions.begin() as session:
        await session.execute(
            sa.update(ShareLinkRow).values(expires_at=clock.now + timedelta(seconds=1))
        )
    clock.advance(seconds=2)

    # Act
    new = await store.ensure(
        order_id=order_id, telegram_user_id=_USER, show_lyrics=False, sender_display=None
    )

    # Assert — the stale row is revoked, not reused; one live row remains.
    assert is_ok(new) and new.value is not None
    assert new.value.short_code != old.value.short_code
    async with sessions() as session:
        live = (
            await session.scalars(sa.select(ShareLinkRow).where(ShareLinkRow.revoked_at.is_(None)))
        ).all()
    assert [row.short_code for row in live] == [new.value.short_code]


async def test_ensure_retries_once_when_it_loses_the_insert_race(
    repository: SqlKitRepository,
    sessions: async_sessionmaker[AsyncSession],
    clock: MovableClock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange — the first insert is refused by the live-link index, as a concurrent press's is.
    order_id = await _order_with_song(repository, sessions, clock)
    store = SqlShareLinks(sessions, clock=clock)
    real = share_links_module.create_link
    calls: list[int] = []

    async def racing(*args: object, **kwargs: object) -> object:
        calls.append(1)
        if len(calls) == 1:
            raise IntegrityError("INSERT INTO share_links", None, Exception("unique"))
        return await real(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(share_links_module, "create_link", racing)

    # Act
    answer = await store.ensure(
        order_id=order_id, telegram_user_id=_USER, show_lyrics=False, sender_display=None
    )

    # Assert
    assert is_ok(answer) and answer.value is not None
    assert len(calls) == 2


async def test_ensure_refuses_an_order_without_a_song(
    repository: SqlKitRepository, sessions: async_sessionmaker[AsyncSession], clock: MovableClock
) -> None:
    order = new_order(state=OrderState.DELIVERED, telegram_user_id=_USER)
    assert is_ok(await repository.create_order(order))
    answer = await SqlShareLinks(sessions, clock=clock).ensure(
        order_id=order.id, telegram_user_id=_USER, show_lyrics=False, sender_display=None
    )
    assert is_ok(answer) and answer.value is None


async def test_a_refund_revokes_the_link_in_the_same_transaction(
    repository: SqlKitRepository, sessions: async_sessionmaker[AsyncSession], clock: MovableClock
) -> None:
    # Arrange — a charged order with a live link (FR-104).
    order_id = await _order_with_song(repository, sessions, clock)
    ledger = SqlCreditLedger(sessions, clock=clock)
    assert is_ok(await ledger.charge(telegram_user_id=_USER, order_id=order_id, actor="test"))
    store = SqlShareLinks(sessions, clock=clock)
    minted = await store.create(
        order_id=order_id, telegram_user_id=_USER, show_lyrics=False, sender_display=None
    )
    assert is_ok(minted) and minted.value is not None

    # Act — a refund whose transaction rolls back leaves the link alone ...
    with pytest.raises(RuntimeError):
        async with sessions.begin() as session:
            assert await refund(
                session,
                telegram_user_id=_USER,
                order_id=order_id,
                reason=CreditReason.STALE_SETTLEMENT,
                actor="test",
                now=clock.now,
            )
            raise RuntimeError("roll the refund back")
    after_rollback = await store.public(minted.value.short_code)
    # ... and one that commits takes it down with it.
    async with sessions.begin() as session:
        assert await refund(
            session,
            telegram_user_id=_USER,
            order_id=order_id,
            reason=CreditReason.STALE_SETTLEMENT,
            actor="test",
            now=clock.now,
        )
    after_refund = await store.public(minted.value.short_code)

    # Assert
    assert is_ok(after_rollback) and after_rollback.value is not None
    assert is_ok(after_refund) and after_refund.value is None
    async with sessions() as session:
        row = (await session.execute(sa.select(ShareLinkRow))).scalar_one()
    assert row.revoke_reason is ShareLinkRevokeReason.REFUND


async def test_erasure_deletes_only_this_accounts_links(
    repository: SqlKitRepository, sessions: async_sessionmaker[AsyncSession], clock: MovableClock
) -> None:
    other = _USER + 1
    mine = await _order_with_song(repository, sessions, clock)
    theirs = await _order_with_song(repository, sessions, clock, telegram_user_id=other)
    store = SqlShareLinks(sessions, clock=clock)
    for order_id, user in ((mine, _USER), (theirs, other)):
        assert is_ok(
            await store.create(
                order_id=order_id, telegram_user_id=user, show_lyrics=False, sender_display=None
            )
        )

    eraser = ShareLinkEraser(sessions)
    assert is_ok(await eraser.erase(_USER))
    assert is_ok(await eraser.erase(_USER))  # idempotent

    async with sessions() as session:
        owners = (await session.execute(sa.select(ShareLinkRow.telegram_user_id))).scalars()
        assert list(owners) == [other]
    assert eraser.name == "share_links"
