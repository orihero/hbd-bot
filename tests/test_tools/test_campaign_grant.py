"""``credits grant-campaign`` — one free credit for every reachable account, once.

Three properties carry the whole feature, and each has its own group below.

**The grant list IS the broadcast audience.** The owner grants first and broadcasts second,
and a person who is messaged "you have a free song" without one — or granted one and never
told — is the failure. So the parity test compares :func:`campaign_audience` against what
``expand_chunk`` actually writes as PENDING, rather than against a predicate restated here.

**Nothing is granted twice.** The second apply, the resumed apply and the different-campaign
apply are all asserted on ledger rows and balances, not on the returned counters alone.

**A dry run writes nothing at all** — not a ledger row, not an account, not an audit row.
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any, Final
from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from bayram.contracts import BroadcastKind, BroadcastRecipientState, BroadcastState, Language
from bayram.db.broadcasts import expand_chunk
from bayram.db.campaign_grants import (
    campaign_audience,
    campaign_grant_key,
    grant_campaign_credit,
)
from bayram.db.credit_sql import verify_balances
from bayram.db.credits import grant
from bayram.db.engine import create_engine, create_session_factory, ping
from bayram.db.enums import CreditReason
from bayram.db.models import Base
from bayram.db.models.admin_audit import AdminAuditRow
from bayram.db.models.broadcast import BroadcastRow
from bayram.db.models.broadcast_recipient import BroadcastRecipientRow
from bayram.db.models.credit_account import CreditAccountRow
from bayram.db.models.credit_ledger import CreditLedgerRow
from bayram.db.models.user import UserRow
from bayram.errors import StorageError
from bayram.tools import campaign_grant as campaign_module
from bayram.tools import credits as credits_module
from bayram.tools.campaign_grant import CampaignGrant, CampaignSummary, run_campaign
from bayram.tools.credits import (
    EXIT_OK,
    EXIT_PARTIAL,
    EXIT_REFUSED,
    RefusedError,
    check_target,
    database_label,
    main,
    plan,
)
from tests.test_db.conftest import MovableClock, refuse_a_foreign_database

_NOON: Final[datetime] = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
_JOINED: Final[datetime] = datetime(2026, 11, 1, 9, 0, tzinfo=UTC)
_CAMPAIGN: Final[str] = "promo-2026-12"
_ACTOR: Final[str] = "admin:dilnoza"

#: Ids by role, so every assertion can name the population it is about.
_REACHABLE: Final[tuple[int, ...]] = (70_001, 70_002, 70_003, 70_004, 70_005)
_HAS_COMP: Final[int] = 70_006  # reachable, and already holds an unrelated operator comp
_OPERATOR_BLOCKED: Final[int] = 70_101
_BOT_BLOCKED: Final[int] = 70_102
_WEB_ONLY: Final[int] = 70_103
_ELIGIBLE: Final[frozenset[int]] = frozenset((*_REACHABLE, _HAS_COMP))


def _request(**overrides: Any) -> CampaignGrant:
    values: dict[str, Any] = {
        "campaign": _CAMPAIGN,
        "credits": 1,
        "actor": _ACTOR,
        "is_apply": True,
        "expect_environment": "prod",
        "expect_database": "hbd",
        "batch_size": 500,
        "limit": None,
    }
    values.update(overrides)
    return CampaignGrant(**values)


async def _seed_population(sessions: async_sessionmaker[AsyncSession]) -> None:
    """Six eligible accounts and three that must never be granted, all with distinct joins."""
    population: list[tuple[int, bool, datetime | None, datetime | None]] = [
        *((tg, False, None, _NOON) for tg in (*_REACHABLE, _HAS_COMP)),
        (_OPERATOR_BLOCKED, True, None, _NOON),
        (_BOT_BLOCKED, False, _NOON, _NOON),
        (_WEB_ONLY, False, None, None),
    ]
    async with sessions.begin() as session:
        for offset, (tg, is_blocked, blocked_bot_at, chat_started) in enumerate(population):
            session.add(
                UserRow(
                    id=uuid4(),
                    telegram_user_id=tg,
                    ui_language=Language.UZ_LATN,
                    is_blocked=is_blocked,
                    last_seen_at=_NOON,
                    bot_chat_started_at=chat_started,
                    blocked_bot_at=blocked_bot_at,
                    created_at=_JOINED - timedelta(days=offset),
                    updated_at=_NOON,
                )
            )
        await grant(
            session,
            telegram_user_id=_HAS_COMP,
            credits=2,
            idempotency_key="grant:admin:ticket-1",
            actor="admin:rustam",
            now=_NOON,
        )


async def _scalar(sessions: async_sessionmaker[AsyncSession], statement: Any) -> int:
    async with sessions() as session:
        return int(await session.scalar(statement) or 0)


async def _campaign_rows(
    sessions: async_sessionmaker[AsyncSession], campaign: str = _CAMPAIGN
) -> list[CreditLedgerRow]:
    async with sessions() as session:
        rows = await session.scalars(
            sa.select(CreditLedgerRow).where(
                CreditLedgerRow.idempotency_key.startswith(f"grant:campaign:{campaign}:")
            )
        )
        return list(rows)


async def _balances(sessions: async_sessionmaker[AsyncSession]) -> dict[int, tuple[int, int]]:
    async with sessions() as session:
        rows = await session.execute(
            sa.select(
                CreditAccountRow.telegram_user_id,
                CreditAccountRow.balance,
                CreditAccountRow.lifetime_granted,
            )
        )
        return {int(tg): (int(balance), int(lifetime)) for tg, balance, lifetime in rows}


async def _snapshot(sessions: async_sessionmaker[AsyncSession]) -> tuple[int, ...]:
    return (
        await _scalar(sessions, sa.select(sa.func.count()).select_from(CreditLedgerRow)),
        await _scalar(sessions, sa.select(sa.func.count()).select_from(CreditAccountRow)),
        await _scalar(sessions, sa.select(sa.func.count()).select_from(AdminAuditRow)),
        await _scalar(
            sessions, sa.select(sa.func.coalesce(sa.func.sum(CreditAccountRow.balance), 0))
        ),
    )


async def _run(
    sessions: async_sessionmaker[AsyncSession],
    clock: MovableClock,
    request: CampaignGrant,
    lines: list[str] | None = None,
) -> CampaignSummary:
    sink = [] if lines is None else lines
    return await run_campaign(
        sessions,
        request,
        environment="prod",
        database_label="127.0.0.1:5432/hbd",
        out=sink.append,
        clock=clock,
    )


@pytest.fixture(autouse=True)
def _no_audit_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """No test reads a developer's real env file for a chain key unless it asks for one."""
    monkeypatch.setattr(campaign_module, "audit_chain_key", lambda: None)


# ---------------------------------------------------------------------------
# Refusals — every one an exit code and a sentence, never a traceback
# ---------------------------------------------------------------------------
_BASE: Final[list[str]] = ["grant-campaign", "--actor", "dilnoza"]


@pytest.mark.parametrize(
    "extra",
    [
        ["--campaign", "AB", "--credits", "1"],
        ["--campaign", "ab", "--credits", "1"],
        ["--campaign", "a:b-c", "--credits", "1"],
        ["--campaign", "Promo-2026", "--credits", "1"],
        ["--campaign", "a" * 41, "--credits", "1"],
        ["--campaign", _CAMPAIGN, "--credits", "0"],
        ["--campaign", _CAMPAIGN, "--credits", "6"],
        ["--campaign", _CAMPAIGN, "--credits", "x"],
        ["--campaign", _CAMPAIGN, "--credits", "-1"],
        ["--campaign", _CAMPAIGN, "--credits", "1", "--apply"],
        ["--campaign", _CAMPAIGN, "--credits", "1", "--apply", "--expect-environment", "prod"],
        ["--campaign", _CAMPAIGN, "--credits", "1", "--apply", "--expect-database", "hbd"],
        ["--campaign", _CAMPAIGN, "--credits", "1", "--expect-environment", "production"],
        ["--campaign", _CAMPAIGN, "--credits", "1", "--batch-size", "10"],
        ["--campaign", _CAMPAIGN, "--credits", "1", "--batch-size", "5000"],
        ["--campaign", _CAMPAIGN, "--credits", "1", "--limit", "0"],
    ],
)
def test_bad_input_is_refused_with_an_exit_code(
    extra: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(RefusedError):
        plan([*_BASE, *extra])

    assert main([*_BASE, *extra]) == EXIT_REFUSED
    out = capsys.readouterr().out
    assert "Refusing" in out
    assert "Traceback" not in out


def test_a_valid_command_plans_a_dry_run_by_default() -> None:
    request = plan([*_BASE, "--campaign", _CAMPAIGN, "--credits", "2"])

    assert request == CampaignGrant(
        campaign=_CAMPAIGN, credits=2, actor=_ACTOR, is_apply=False, batch_size=500
    )


def test_an_apply_carries_its_target_and_canary() -> None:
    request = plan(
        [
            *_BASE,
            *("--campaign", _CAMPAIGN, "--credits", "1", "--apply"),
            *("--expect-environment", "prod", "--expect-database", "hbd", "--limit", "20"),
        ]
    )

    assert isinstance(request, CampaignGrant)
    assert (request.is_apply, request.expect_environment, request.expect_database) == (
        True,
        "prod",
        "hbd",
    )
    assert request.limit == 20


def test_campaign_keys_cannot_collide_with_other_key_shapes() -> None:
    assert campaign_grant_key(_CAMPAIGN, 123) == "grant:campaign:promo-2026-12:123"
    assert len(campaign_grant_key("a" * 40, 2**63 - 1)) <= 128


# ---------------------------------------------------------------------------
# The environment guard
# ---------------------------------------------------------------------------
def test_check_target_refuses_a_mismatched_environment_or_database() -> None:
    with pytest.raises(RefusedError, match="'dev'"):
        check_target(_request(), environment="dev", database_name="hbd")
    with pytest.raises(RefusedError, match="'hbd_copy'"):
        check_target(_request(), environment="prod", database_name="hbd_copy")
    check_target(_request(), environment="prod", database_name="hbd")
    check_target(_request(is_apply=False), environment="dev", database_name="other")


def test_main_refuses_the_wrong_database_before_opening_it(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    settings = SimpleNamespace(
        environment="dev",
        database_url="postgresql+asyncpg://hbd:sekretpw@127.0.0.1:5432/hbd",
    )
    monkeypatch.setattr(credits_module, "build_settings", lambda **_: settings)

    def _no_engine(*_: object, **__: object) -> None:
        raise AssertionError("an engine was created for a refused apply")

    monkeypatch.setattr(credits_module, "create_engine", _no_engine)
    argv = [
        *_BASE,
        *("--campaign", _CAMPAIGN, "--credits", "1", "--apply"),
        *("--expect-environment", "prod", "--expect-database", "hbd"),
    ]

    assert main(argv) == EXIT_REFUSED
    out = capsys.readouterr().out
    assert "'dev'" in out
    assert "sekretpw" not in out


def test_the_database_label_never_carries_credentials() -> None:
    assert database_label("postgresql+asyncpg://hbd:pw@127.0.0.1:5432/hbd") == "127.0.0.1:5432/hbd"


def test_main_exits_partial_when_some_accounts_failed(monkeypatch: pytest.MonkeyPatch) -> None:
    summary = CampaignSummary(
        eligible=6, granted_now=5, already_granted=0, failed=1, granted_total_after=5, is_apply=True
    )

    async def _fake(_: CampaignGrant) -> CampaignSummary:
        return summary

    monkeypatch.setattr(credits_module, "_run_campaign", _fake)

    assert main([*_BASE, "--campaign", _CAMPAIGN, "--credits", "1"]) == EXIT_PARTIAL
    monkeypatch.setattr(credits_module, "_run_campaign", lambda _: _fake_ok())
    assert main([*_BASE, "--campaign", _CAMPAIGN, "--credits", "1"]) == EXIT_OK


async def _fake_ok() -> CampaignSummary:
    return CampaignSummary(
        eligible=6, granted_now=6, already_granted=0, failed=0, granted_total_after=6, is_apply=True
    )


# ---------------------------------------------------------------------------
# Dry run
# ---------------------------------------------------------------------------
async def test_a_dry_run_changes_nothing(
    sessions: async_sessionmaker[AsyncSession], clock: MovableClock
) -> None:
    await _seed_population(sessions)
    before = await _snapshot(sessions)
    lines: list[str] = []

    summary = await _run(sessions, clock, _request(is_apply=False), lines)

    assert await _snapshot(sessions) == before
    assert (summary.eligible, summary.granted_now, summary.already_granted) == (6, 0, 0)
    assert lines[0].startswith("Database: 127.0.0.1:5432/hbd | environment: prod")
    assert "mode: DRY RUN" in lines[0]
    assert "eligible=6, already granted this campaign=0, would grant=6" in lines[1]
    assert not any(str(tg) in "\n".join(lines) for tg in _ELIGIBLE)


# ---------------------------------------------------------------------------
# Apply
# ---------------------------------------------------------------------------
async def test_apply_grants_exactly_the_reachable_set(
    sessions: async_sessionmaker[AsyncSession], clock: MovableClock
) -> None:
    await _seed_population(sessions)
    before = await _balances(sessions)

    summary = await _run(sessions, clock, _request(credits=2))

    rows = await _campaign_rows(sessions)
    assert {row.telegram_user_id for row in rows} == _ELIGIBLE
    assert len(rows) == len(_ELIGIBLE)
    for row in rows:
        assert row.reason == CreditReason.PROMO_GRANT
        assert row.delta == 2
        assert row.actor == _ACTOR
        assert row.telegram_user_id is not None
        assert row.idempotency_key == campaign_grant_key(_CAMPAIGN, row.telegram_user_id)
    after = await _balances(sessions)
    for tg in _ELIGIBLE:
        old_balance, old_lifetime = before.get(tg, (0, 0))
        assert after[tg] == (old_balance + 2, old_lifetime + 2)
    assert (summary.granted_now, summary.already_granted, summary.failed) == (6, 0, 0)
    assert summary.granted_total_after == 6
    async with sessions() as session:
        assert await verify_balances(session) == ()


async def test_blocked_and_web_only_accounts_get_nothing(
    sessions: async_sessionmaker[AsyncSession], clock: MovableClock
) -> None:
    await _seed_population(sessions)

    await _run(sessions, clock, _request())

    excluded = {_OPERATOR_BLOCKED, _BOT_BLOCKED, _WEB_ONLY}
    async with sessions() as session:
        ledger = await session.scalar(
            sa.select(sa.func.count())
            .select_from(CreditLedgerRow)
            .where(CreditLedgerRow.telegram_user_id.in_(excluded))
        )
        accounts = await session.scalar(
            sa.select(sa.func.count())
            .select_from(CreditAccountRow)
            .where(CreditAccountRow.telegram_user_id.in_(excluded))
        )
    assert (ledger, accounts) == (0, 0)


async def test_a_second_apply_grants_nobody(
    sessions: async_sessionmaker[AsyncSession], clock: MovableClock
) -> None:
    await _seed_population(sessions)
    await _run(sessions, clock, _request())
    balances = await _balances(sessions)

    summary = await _run(sessions, clock, _request())

    assert (summary.granted_now, summary.already_granted, summary.failed) == (0, 6, 0)
    assert len(await _campaign_rows(sessions)) == 6
    assert await _balances(sessions) == balances


async def test_a_partial_previous_run_is_completed(
    sessions: async_sessionmaker[AsyncSession], clock: MovableClock
) -> None:
    await _seed_population(sessions)
    async with sessions.begin() as session:
        for tg in _REACHABLE[:2]:
            await grant_campaign_credit(
                session, campaign=_CAMPAIGN, telegram_user_id=tg, credits=1, actor=_ACTOR, now=_NOON
            )

    summary = await _run(sessions, clock, _request())

    assert (summary.granted_now, summary.already_granted) == (4, 2)
    assert {row.telegram_user_id for row in await _campaign_rows(sessions)} == _ELIGIBLE


async def test_small_batches_walk_every_page_and_report_progress(
    sessions: async_sessionmaker[AsyncSession], clock: MovableClock
) -> None:
    await _seed_population(sessions)
    lines: list[str] = []

    summary = await _run(sessions, clock, _request(batch_size=2), lines)

    assert summary.granted_now == 6
    assert [line.split(":")[0] for line in lines if line.startswith("batch ")] == [
        "batch 1",
        "batch 2",
        "batch 3",
    ]
    assert any(line.startswith("Summary: eligible=6 | granted now=6") for line in lines)


async def test_a_limit_is_a_canary_and_the_rest_follows_on_rerun(
    sessions: async_sessionmaker[AsyncSession], clock: MovableClock
) -> None:
    await _seed_population(sessions)

    canary = await _run(sessions, clock, _request(batch_size=2, limit=3))
    rest = await _run(sessions, clock, _request(batch_size=2))

    assert canary.granted_now == 3
    assert (rest.granted_now, rest.already_granted) == (3, 3)


async def test_a_different_campaign_grants_again(
    sessions: async_sessionmaker[AsyncSession], clock: MovableClock
) -> None:
    await _seed_population(sessions)
    await _run(sessions, clock, _request())

    summary = await _run(sessions, clock, _request(campaign="promo-2027-01"))

    assert summary.granted_now == 6
    assert len(await _campaign_rows(sessions, "promo-2027-01")) == 6


async def test_one_failing_account_is_isolated_and_a_rerun_finishes_it(
    sessions: async_sessionmaker[AsyncSession],
    clock: MovableClock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await _seed_population(sessions)
    real = grant_campaign_credit
    poisoned = _REACHABLE[2]

    async def _flaky(session: AsyncSession, **kwargs: Any) -> bool:
        if kwargs["telegram_user_id"] == poisoned:
            raise StorageError("simulated failure", context={})
        return await real(session, **kwargs)

    monkeypatch.setattr(f"{campaign_module.__name__}.grant_campaign_credit", _flaky)
    first = await _run(sessions, clock, _request(batch_size=4))

    assert (first.granted_now, first.failed) == (5, 1)
    assert poisoned not in {row.telegram_user_id for row in await _campaign_rows(sessions)}

    monkeypatch.setattr(f"{campaign_module.__name__}.grant_campaign_credit", real)
    second = await _run(sessions, clock, _request(batch_size=4))

    assert (second.granted_now, second.already_granted, second.failed) == (1, 5, 0)


# ---------------------------------------------------------------------------
# Audit
# ---------------------------------------------------------------------------
async def test_one_audit_row_is_written_when_the_chain_key_is_held(
    sessions: async_sessionmaker[AsyncSession],
    clock: MovableClock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await _seed_population(sessions)
    monkeypatch.setattr(campaign_module, "audit_chain_key", lambda: "k" * 32)

    await _run(sessions, clock, _request(credits=2))
    await _run(sessions, clock, _request(credits=2))  # granted nothing: no second row

    async with sessions() as session:
        rows = list(await session.scalars(sa.select(AdminAuditRow)))
    assert len(rows) == 1
    assert rows[0].record_count == 12
    assert rows[0].subject_id == f"campaign:{_CAMPAIGN}"
    assert rows[0].actor_username == "cli:dilnoza"


async def test_no_audit_row_without_a_key_and_the_run_says_so(
    sessions: async_sessionmaker[AsyncSession], clock: MovableClock
) -> None:
    await _seed_population(sessions)
    lines: list[str] = []

    await _run(sessions, clock, _request(), lines)

    assert await _scalar(sessions, sa.select(sa.func.count()).select_from(AdminAuditRow)) == 0
    assert any(line.startswith("No audit row") for line in lines)


# ---------------------------------------------------------------------------
# Parity with the broadcast audience
# ---------------------------------------------------------------------------
async def test_the_grant_list_is_exactly_the_broadcasts_pending_recipients(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    await _seed_population(sessions)
    broadcast_id = uuid4()
    async with sessions.begin() as session:
        session.add(
            BroadcastRow(
                id=broadcast_id,
                title="Free song",
                kind=BroadcastKind.SERVICE,
                state=BroadcastState.EXPANDING,
                segment={"root": {"match": "all", "rules": []}},
                segment_hash="a" * 64,
                audience_size=0,
                audience_evaluated_at=_NOON,
                recipient_count=0,
                sent_count=0,
                failed_count=0,
                skipped_count=0,
                undeliverable_count=0,
                unknown_count=0,
                created_at=_NOON,
                updated_at=_NOON,
            )
        )
    async with sessions.begin() as session:
        await expand_chunk(
            session, broadcast_id=broadcast_id, predicate=None, cursor=None, at=_NOON, limit=100
        )

    async with sessions() as session:
        pending = set(
            await session.scalars(
                sa.select(BroadcastRecipientRow.telegram_user_id).where(
                    BroadcastRecipientRow.broadcast_id == broadcast_id,
                    BroadcastRecipientRow.state == BroadcastRecipientState.PENDING,
                )
            )
        )
        audience = set(
            await session.scalars(
                sa.select(UserRow.telegram_user_id).where(campaign_audience(now=_NOON))
            )
        )
    assert audience == pending == _ELIGIBLE


# ---------------------------------------------------------------------------
# Postgres: the ON CONFLICT path and the String-cast key probe on the real dialect
# ---------------------------------------------------------------------------
_POSTGRES_URL: Final[str] = os.environ.get(
    "BAYRAM_TEST_POSTGRES_URL", "postgresql+asyncpg://hbd:hbd@localhost:5432/hbd_test"
)


@pytest.fixture
async def pg_sessions() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine: AsyncEngine = create_engine(_POSTGRES_URL)
    if not await ping(engine):
        await engine.dispose()
        pytest.skip(f"no Postgres at {_POSTGRES_URL}")
    await refuse_a_foreign_database(engine)
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
        await connection.run_sync(Base.metadata.create_all)
    yield create_session_factory(engine)
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest.mark.integration
async def test_apply_then_reapply_on_postgres(
    pg_sessions: async_sessionmaker[AsyncSession], clock: MovableClock
) -> None:
    await _seed_population(pg_sessions)

    dry = await _run(pg_sessions, clock, _request(is_apply=False))
    first = await _run(pg_sessions, clock, _request(batch_size=4))
    second = await _run(pg_sessions, clock, _request(batch_size=4))
    after = await _run(pg_sessions, clock, _request(is_apply=False))

    assert (dry.eligible, dry.granted_total_after) == (6, 0)
    assert (first.granted_now, first.already_granted, first.failed) == (6, 0, 0)
    assert (second.granted_now, second.already_granted) == (0, 6)
    assert after.granted_total_after == 6
    assert {row.telegram_user_id for row in await _campaign_rows(pg_sessions)} == _ELIGIBLE
