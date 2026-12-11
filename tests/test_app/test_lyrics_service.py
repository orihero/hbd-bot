"""``bayram.app.lyrics``: ``LyricService.write`` under both caps, with the gap policy injected.

WEB_AND_MINI_APP_BUILD_PLAN §4.1 (R1 item 4). The bot's lyric suites (``test_lyrics_step``,
``test_lyric_writes``, ``test_lyric_budget_gate``) pin the behaviour through a press; these
drive the service with no aiogram in sight, the way the web API will, and pin the ORDER of
its steps and the difference between the fail-open and fail-closed policies directly.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

import bayram.bot.handlers.lyrics as bot_lyrics
from bayram.app.drafts.model import LyricSource, WizardDraft
from bayram.app.identity import Account
from bayram.app.lyrics import (
    FAIL_CLOSED,
    FAIL_OPEN,
    MAX_LYRIC_WRITES,
    Admitted,
    BudgetGap,
    BudgetGapPolicy,
    BudgetSpent,
    BudgetUnavailable,
    CapReached,
    FailClosed,
    FailOpen,
    LyricService,
    NoBrief,
    OwnLyricsDraft,
    Written,
)
from bayram.contracts import (
    Brief,
    Err,
    Genre,
    Language,
    LyricDraft,
    Occasion,
    Result,
    UsageTask,
    VoiceGender,
    err,
    ok,
)
from bayram.errors import ProviderUnavailableError, StorageError
from bayram.lyric_budget import LyricBudgetStore, LyricBudgetVerdict
from bayram.usage import current_usage_context
from tests.conftest import make_lyrics, make_name

pytestmark = pytest.mark.anyio

_NOW = datetime(2026, 3, 21, 9, 0, 0, tzinfo=UTC)
_RESETS = datetime(2026, 3, 22, 0, 0, 0, tzinfo=UTC)
_ACCOUNT = Account(telegram_user_id=7, ui_language=Language.EN)


def _draft(**changes: object) -> WizardDraft:
    return WizardDraft(
        ui_language=Language.EN,
        occasion=Occasion.BIRTHDAY,
        genre=Genre.POP,
        vocal_gender=VoiceGender.FEMALE,
        recipient=make_name(),
        output_language=Language.UZ_LATN,
    ).updated(**changes)


class _Writer:
    def __init__(self, log: list[str], answer: Result[LyricDraft] | None = None) -> None:
        self._log = log
        self._answer = answer
        self.briefs: list[Brief] = []
        self.tasks: list[UsageTask | None] = []

    async def write_lyrics(self, brief: Brief) -> Result[LyricDraft]:
        self._log.append("write")
        self.briefs.append(brief)
        self.tasks.append(current_usage_context().task)
        return self._answer if self._answer is not None else ok(make_lyrics())


class _Budget:
    def __init__(self, log: list[str], answer: Result[LyricBudgetVerdict]) -> None:
        self._log = log
        self._answer = answer
        self.claims: list[tuple[int, datetime]] = []

    async def claim_lyric_write(
        self, telegram_user_id: int, *, now: datetime
    ) -> Result[LyricBudgetVerdict]:
        self._log.append("claim")
        self.claims.append((telegram_user_id, now))
        return self._answer


def _verdict(*, allowed: bool, used: int = 1) -> LyricBudgetVerdict:
    return LyricBudgetVerdict(is_allowed=allowed, used=used, limit=20, resets_at=_RESETS)


def _service(
    writer: _Writer, budget: LyricBudgetStore | None, policy: BudgetGapPolicy = FAIL_OPEN
) -> LyricService:
    return LyricService(writer=writer, budget=budget, clock=lambda: _NOW, on_budget_gap=policy)


async def test_an_admitted_write_claims_then_runs_the_hook_then_calls_the_writer() -> None:
    log: list[str] = []
    writer = _Writer(log)
    budget = _Budget(log, ok(_verdict(allowed=True)))
    seen: list[Admitted] = []

    async def hook(admitted: Admitted) -> None:
        log.append("hook")
        seen.append(admitted)

    previous = make_lyrics(title="Old")
    outcome = await _service(writer, budget).write(
        _ACCOUNT, _draft(lyrics=previous, lyric_writes=2), on_admitted=hook
    )

    assert log == ["claim", "hook", "write"]
    assert budget.claims == [(7, _NOW)]
    assert isinstance(outcome, Written)
    assert outcome.draft.lyric_writes == 3
    assert outcome.draft.lyrics == previous  # the surface decides whether to apply the result
    assert seen[0].draft == outcome.draft
    # The brief must not carry the lyric being replaced, or the pipeline hands it back.
    assert writer.briefs[0].approved_lyrics is None
    assert writer.tasks == [UsageTask.LYRICS_PREVIEW]


async def test_a_failed_vendor_call_still_charges_the_draft() -> None:
    log: list[str] = []
    failure = ProviderUnavailableError("writer down")
    writer = _Writer(log, err(failure))
    outcome = await _service(writer, _Budget(log, ok(_verdict(allowed=True)))).write(
        _ACCOUNT, _draft()
    )
    assert isinstance(outcome, Written)
    assert outcome.draft.lyric_writes == 1
    assert isinstance(outcome.lyrics, Err)


async def test_own_lyrics_spends_nothing() -> None:
    log: list[str] = []
    outcome = await _service(_Writer(log), _Budget(log, ok(_verdict(allowed=True)))).write(
        _ACCOUNT, _draft(lyrics_source=LyricSource.OWN)
    )
    assert isinstance(outcome, OwnLyricsDraft)
    assert log == []


async def test_the_per_draft_cap_refuses_before_the_budget_is_charged() -> None:
    log: list[str] = []
    outcome = await _service(_Writer(log), _Budget(log, ok(_verdict(allowed=True)))).write(
        _ACCOUNT, _draft(lyric_writes=MAX_LYRIC_WRITES)
    )
    assert outcome == CapReached(writes=MAX_LYRIC_WRITES, limit=MAX_LYRIC_WRITES)
    assert log == []


async def test_an_incomplete_draft_refuses_before_the_budget_is_charged() -> None:
    log: list[str] = []
    outcome = await _service(_Writer(log), _Budget(log, ok(_verdict(allowed=True)))).write(
        _ACCOUNT, _draft(output_language=None)
    )
    assert isinstance(outcome, NoBrief)
    assert log == []


async def test_a_spent_day_refuses_after_the_claim_and_never_calls_the_writer() -> None:
    log: list[str] = []
    hooked: list[Admitted] = []

    async def hook(admitted: Admitted) -> None:
        hooked.append(admitted)

    verdict = _verdict(allowed=False, used=21)
    outcome = await _service(_Writer(log), _Budget(log, ok(verdict))).write(
        _ACCOUNT, _draft(), on_admitted=hook
    )
    assert outcome == BudgetSpent(verdict=verdict)
    assert log == ["claim"]
    assert hooked == []


@pytest.mark.parametrize("policy", [FAIL_OPEN, FailOpen()])
async def test_fail_open_writes_through_every_gap(policy: BudgetGapPolicy) -> None:
    unreadable = _Budget([], err(StorageError("db down")))
    for budget, account in ((None, _ACCOUNT), (unreadable, None), (unreadable, _ACCOUNT)):
        log: list[str] = []
        writer = _Writer(log)
        outcome = await _service(writer, budget, policy).write(account, _draft())
        assert isinstance(outcome, Written), (budget, account)
        assert log == ["write"]


async def test_fail_closed_refuses_an_unreadable_counter_without_calling_the_writer() -> None:
    log: list[str] = []
    failure = StorageError("db down")
    outcome = await _service(_Writer(log), _Budget(log, err(failure)), FAIL_CLOSED).write(
        _ACCOUNT, _draft()
    )
    assert outcome == BudgetUnavailable(BudgetGap.UNREADABLE, failure)
    assert log == ["claim"]


async def test_fail_closed_refuses_an_unwired_store_and_an_anonymous_request() -> None:
    log: list[str] = []
    writer = _Writer(log)
    unwired = await _service(writer, None, FailClosed()).write(_ACCOUNT, _draft())
    anonymous = await _service(writer, _Budget(log, ok(_verdict(allowed=True))), FAIL_CLOSED).write(
        None, _draft()
    )
    assert unwired == BudgetUnavailable(BudgetGap.UNWIRED)
    assert anonymous == BudgetUnavailable(BudgetGap.NO_ACCOUNT)
    assert log == []


async def test_fail_closed_still_writes_when_the_counter_admits() -> None:
    log: list[str] = []
    outcome = await _service(
        _Writer(log), _Budget(log, ok(_verdict(allowed=True))), FAIL_CLOSED
    ).write(_ACCOUNT, _draft())
    assert isinstance(outcome, Written)
    assert log == ["claim", "write"]


def test_the_policies_answer_every_gap() -> None:
    for gap in BudgetGap:
        assert FAIL_OPEN.admits(gap) is True
        assert FAIL_CLOSED.admits(gap) is False
    assert isinstance(FAIL_OPEN, BudgetGapPolicy)
    assert isinstance(FAIL_CLOSED, BudgetGapPolicy)


def test_the_bot_keeps_its_cap_name_and_value() -> None:
    assert bot_lyrics.MAX_LYRIC_WRITES == MAX_LYRIC_WRITES == 5


def test_own_module_reexports_the_one_parser() -> None:
    from bayram.app.drafts import own_lyrics
    from bayram.app.lyrics import own
    from bayram.bot import lyrics_entry

    assert own.parse_typed_lyrics is own_lyrics.parse_typed_lyrics
    assert lyrics_entry.parse_typed_lyrics is own_lyrics.parse_typed_lyrics
