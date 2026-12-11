"""The New Year cards leg of the hourly retention job (NEW_YEAR_CARDS_SPEC §3.2, §7.1).

A real container on SQLite with real local storage: the reaper fails and refunds stuck rows,
the purge deletes the files and only then the row, a failed file delete keeps the row, the
NULL-clock safety net works, stale budgets go, and old scratch directories are removed.
"""

from __future__ import annotations

import dataclasses
import os
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
import sqlalchemy as sa

from bayram.cards.catalogue import RENDERER_VERSION
from bayram.cards.ports import CardRow, NewCard, StoredCardMedia
from bayram.cards.wire import render_hash
from bayram.config import Settings
from bayram.contracts import Language, Result, err, is_ok
from bayram.db.models.newyear_card import NewYearCardRow
from bayram.errors import StorageError
from bayram.runtime.container import AppContainer, build_container
from bayram.runtime.retention_job import run_retention_sweep, sweep_newyear_cards
from bayram.storage import LocalFileStorage, card_key

USER = 555_001


def _settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        telegram_bot_token="123456:test-token-value-for-unit-tests-only",
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'retention-cards.db'}",
        elevenlabs_api_key="k",
        llm_api_key="k",
    )


@pytest.fixture
async def container(tmp_path: Path) -> AsyncIterator[AppContainer]:
    built = await build_container(
        _settings(tmp_path), data_root=tmp_path / "var", with_providers=False
    )
    yield built
    await built.aclose()


class UndeletableStorage(LocalFileStorage):
    """Local storage whose deletes always fail — the bytes stay, the row must too."""

    async def delete(self, key: str) -> Result[None]:
        return err(StorageError("delete refused", context={"key": key}))


async def _insert(container: AppContainer, user: int, *, budget_day: int | None = None) -> UUID:
    assert container.newyear_repo is not None
    inserted = await container.newyear_repo.insert(
        NewCard(
            owner_key=f"tg:{user}",
            telegram_user_id=user,
            channel="web",
            style_id="s05",
            locale="ru",
            ui_language=Language.RU,
            recipient_name="Анна",
            sender_name=None,
            render_hash=render_hash(style_id="s05", locale="ru", recipient="Анна", sender=None),
            renderer_version=RENDERER_VERSION,
            budget_day_index=budget_day,
        )
    )
    assert is_ok(inserted)
    assert inserted.value is not None
    return inserted.value


async def _done_with_files(container: AppContainer, user: int, *, expires_at: datetime) -> UUID:
    assert container.newyear_repo is not None
    card_id = await _insert(container, user)
    media: dict[str, StoredCardMedia] = {}
    for name, mime in (("card.mp4", "video/mp4"), ("card.jpg", "image/jpeg")):
        put = await container.storage.put(card_key(card_id, name), b"bytes", content_type=mime)  # type: ignore[arg-type]
        assert is_ok(put)
        media[name] = StoredCardMedia(put.value.key, put.value.sha256, put.value.size_bytes)
    assert is_ok(await container.newyear_repo.mark_rendering(card_id, expires_at))
    done = await container.newyear_repo.mark_done(
        card_id,
        mp4=media["card.mp4"],
        jpg=media["card.jpg"],
        gif=None,
        now=expires_at - timedelta(days=30),
        expires_at=expires_at,
    )
    assert is_ok(done) and done.value
    return card_id


async def _get(container: AppContainer, card_id: UUID) -> CardRow | None:
    assert container.newyear_repo is not None
    loaded = await container.newyear_repo.get(card_id)
    assert is_ok(loaded)
    return loaded.value


def _archive(container: AppContainer) -> Path:
    assert isinstance(container.storage, LocalFileStorage)
    return container.storage.root


async def test_the_reaper_fails_and_refunds_a_stuck_card(container: AppContainer) -> None:
    # Arrange
    assert container.newyear_budget is not None
    now = datetime.now(UTC)
    verdict = await container.newyear_budget.claim(f"tg:{USER}", limit=5, now=now)
    assert is_ok(verdict)
    card_id = await _insert(container, USER, budget_day=verdict.value.day_index)
    second = await _insert(container, USER + 1)

    # Act — 10 minutes on: past the derived 270 s job timeout + 60 s
    summary = await sweep_newyear_cards(container, now=now + timedelta(minutes=10))

    # Assert
    assert summary["reaped"] == 2
    row = await _get(container, card_id)
    assert row is not None
    assert (row.status, row.failure_code) == ("failed", "timeout")
    peeked = await container.newyear_budget.peek(f"tg:{USER}", limit=5, now=now)
    assert is_ok(peeked)
    assert peeked.value.used == 0
    # a card younger than the timeout is left alone
    young = await sweep_newyear_cards(container, now=now)
    assert young["reaped"] == 0
    second_row = await _get(container, second)
    assert second_row is not None and second_row.status == "failed"


async def test_an_expired_card_loses_its_files_then_its_row(container: AppContainer) -> None:
    # Arrange
    now = datetime.now(UTC)
    expired = await _done_with_files(container, USER, expires_at=now - timedelta(hours=1))
    live = await _done_with_files(container, USER + 1, expires_at=now + timedelta(days=1))

    # Act
    summary = await sweep_newyear_cards(container, now=now)

    # Assert
    assert summary["purged"] == 1
    assert summary["card_files_deleted"] == 2
    assert summary["card_files_pending"] == 0
    assert await _get(container, expired) is None
    assert not (_archive(container) / "cards" / str(expired)).exists()
    assert await _get(container, live) is not None
    assert (_archive(container) / "cards" / str(live) / "card.mp4").exists()


async def test_a_failed_file_delete_keeps_the_row_for_the_next_pass(
    container: AppContainer,
) -> None:
    now = datetime.now(UTC)
    card_id = await _done_with_files(container, USER, expires_at=now - timedelta(hours=1))
    stubborn = dataclasses.replace(container, storage=UndeletableStorage(_archive(container)))

    summary = await sweep_newyear_cards(stubborn, now=now)

    assert summary["purged"] == 0
    assert summary["card_files_pending"] == 1
    assert await _get(container, card_id) is not None
    assert (_archive(container) / "cards" / str(card_id) / "card.mp4").exists()

    retried = await sweep_newyear_cards(container, now=now)
    assert retried["purged"] == 1
    assert await _get(container, card_id) is None


async def test_a_card_with_no_clock_older_than_a_day_is_purged(container: AppContainer) -> None:
    now = datetime.now(UTC)
    card_id = await _insert(container, USER)
    assert container.session_factory is not None
    async with container.session_factory.begin() as session:
        await session.execute(
            sa.update(NewYearCardRow)
            .where(NewYearCardRow.id == card_id)
            .values(status="failed", expires_at=None, created_at=now - timedelta(days=2))
        )

    summary = await sweep_newyear_cards(container, now=now)

    assert summary["purged"] == 1
    assert await _get(container, card_id) is None


async def test_old_budgets_and_old_scratch_go_and_fresh_ones_stay(
    container: AppContainer,
) -> None:
    # Arrange
    assert container.newyear_budget is not None
    now = datetime.now(UTC)
    assert is_ok(await container.newyear_budget.claim("tg:1", limit=5, now=now - timedelta(days=4)))
    assert is_ok(await container.newyear_budget.claim("tg:2", limit=5, now=now))
    scratch = container.workspace_root / "newyear"
    old, fresh = scratch / "old", scratch / "fresh"
    for directory in (old, fresh):
        directory.mkdir(parents=True)
        (directory / "spec.json").write_text("{}")
    stale = (now - timedelta(hours=2)).timestamp()
    os.utime(old, (stale, stale))

    # Act
    summary = await sweep_newyear_cards(container, now=now)

    # Assert
    assert summary["budgets_deleted"] == 1
    assert summary["scratch_removed"] == 1
    assert not old.exists()
    assert fresh.exists()
    assert summary["error"] is None


async def test_the_hourly_job_runs_the_card_pass(container: AppContainer) -> None:
    ctx: dict[str, Any] = {"container": container}

    summary = await run_retention_sweep(ctx)

    assert "newyear" in summary
    assert summary["newyear"]["error"] is None


async def _insert_bot_card(container: AppContainer, *, budget_day: int | None) -> UUID:
    assert container.newyear_repo is not None
    inserted = await container.newyear_repo.insert(
        NewCard(
            owner_key=f"tg:{USER}",
            telegram_user_id=USER,
            channel="bot",
            style_id="s05",
            locale="uz_latn",
            ui_language=Language.UZ_LATN,
            recipient_name="Anvar",
            sender_name=None,
            render_hash=render_hash(
                style_id="s05", locale="uz_latn", recipient="Anvar", sender=None
            ),
            renderer_version=RENDERER_VERSION,
            budget_day_index=budget_day,
        )
    )
    assert is_ok(inserted) and inserted.value is not None
    return inserted.value


async def test_a_row_settled_between_the_read_and_the_write_is_not_refunded_twice(
    container: AppContainer,
) -> None:
    """``mark_failed`` → ``Ok(False)`` (the job got there first) means no refund, no count."""
    # Arrange — the card was claimed, then the job failed AND refunded it itself
    assert container.newyear_budget is not None and container.newyear_repo is not None
    now = datetime.now(UTC)
    verdict = await container.newyear_budget.claim(f"tg:{USER}", limit=5, now=now)
    assert is_ok(verdict)
    card_id = await _insert(container, USER, budget_day=verdict.value.day_index)
    real_repo = container.newyear_repo

    class RacingRepo:
        def __getattr__(self, name: str) -> Any:
            return getattr(real_repo, name)

        async def mark_failed(self, card_id: UUID, code: str, at: datetime) -> Result[bool]:
            # The job settles the row between ``stuck()`` and this write.
            assert is_ok(await real_repo.mark_failed(card_id, "render", at))
            return await real_repo.mark_failed(card_id, code, at)

    assert is_ok(
        await container.newyear_budget.refund(f"tg:{USER}", day_index=verdict.value.day_index)
    )
    assert is_ok(await container.newyear_budget.claim(f"tg:{USER}", limit=5, now=now))  # card B
    racing = dataclasses.replace(container, newyear_repo=RacingRepo())

    # Act
    summary = await sweep_newyear_cards(racing, now=now + timedelta(minutes=10))

    # Assert — card B's claim is untouched
    assert summary["reaped"] == 0
    peeked = await container.newyear_budget.peek(f"tg:{USER}", limit=5, now=now)
    assert is_ok(peeked)
    assert peeked.value.used == 1
    row = await _get(container, card_id)
    assert row is not None and row.failure_code == "render"


async def test_at_boot_a_rendering_row_is_reaped_at_once_and_its_bot_owner_told(
    container: AppContainer, bot: Any, session: Any
) -> None:
    from aiogram.methods import SendMessage

    from bayram.bot.i18n import translate
    from bayram.runtime.retention_job import reap_stuck_newyear_cards

    # Arrange — one row a killed worker left rendering, one freshly queued
    assert container.newyear_budget is not None and container.newyear_repo is not None
    now = datetime.now(UTC)
    verdict = await container.newyear_budget.claim(f"tg:{USER}", limit=5, now=now)
    assert is_ok(verdict)
    stranded = await _insert_bot_card(container, budget_day=verdict.value.day_index)
    assert is_ok(await container.newyear_repo.mark_rendering(stranded, now - timedelta(seconds=5)))
    queued = await _insert(container, USER + 1)

    # Act
    hourly = await reap_stuck_newyear_cards(container, now=now, bot=bot)
    booted = await reap_stuck_newyear_cards(container, now=now, bot=bot, at_boot=True)

    # Assert — the hourly clock would have waited; the boot pass does not
    assert (hourly, booted) == (0, 1)
    row = await _get(container, stranded)
    assert row is not None and (row.status, row.failure_code) == ("failed", "timeout")
    still_queued = await _get(container, queued)
    assert still_queued is not None and still_queued.status == "queued"
    peeked = await container.newyear_budget.peek(f"tg:{USER}", limit=5, now=now)
    assert is_ok(peeked) and peeked.value.used == 0
    notice = session.last_named("SendMessage")
    assert isinstance(notice, SendMessage)
    assert notice.chat_id == USER
    assert notice.text == translate("newyear.failed", Language.UZ_LATN)


async def test_the_purge_deletes_card_files_no_column_names(container: AppContainer) -> None:
    """A job cancelled after ``storage.put`` but before ``mark_done`` leaves keys on no row."""
    # Arrange
    assert container.newyear_repo is not None
    now = datetime.now(UTC)
    card_id = await _insert(container, USER)
    put = await container.storage.put(
        card_key(card_id, "card.mp4"), b"named", content_type="video/mp4"
    )
    assert is_ok(put)
    assert is_ok(
        await container.newyear_repo.mark_failed(card_id, "timeout", now - timedelta(days=2))
    )

    # Act
    summary = await sweep_newyear_cards(container, now=now)

    # Assert
    assert summary["purged"] == 1
    assert not (_archive(container) / "cards" / str(card_id)).exists()
    assert await _get(container, card_id) is None
