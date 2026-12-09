"""``LyricService.write``: one lyric write for a draft, under both spend caps.

WEB_AND_MINI_APP_BUILD_PLAN §4.1, R1 item 4. The sequence that used to live inline in the
bot's lyric step (``bayram.bot.handlers.lyrics.enter_lyrics_step``), lifted out so the
Telegram wizard and the web/Mini App ``/api/lyrics`` spend the writer under the same two
ceilings in the same order. The service decides and spends; it never talks to a customer.
Every path ends in a :data:`LyricWriteOutcome` value and the surface turns that into its own
screen — the bot into the very messages it sent before this module existed.

**The two caps, and why both.**

* :data:`MAX_LYRIC_WRITES` counts writes on the DRAFT (``WizardDraft.lyric_writes``), so it
  bounds one sitting's rerolls. A fresh start mints a fresh draft and gives it back, by design.
* The per-account DAILY budget (``bayram.lyric_budget``) is a database row no fresh start and
  no process restart resets, so it bounds what one person can drive however many sittings
  they open.

**The order is load-bearing and must not change:**

1. a draft on the bring-your-own path spends nothing and returns at once;
2. the per-draft cap (pure, no await) — a capped draft costs nobody a budget charge;
3. the brief (pure) — a draft that cannot produce one costs nobody a write;
4. the daily budget claim (the first await). A refused write still counts, see
   :meth:`bayram.lyric_budget.LyricBudgetStore.claim_lyric_write`;
5. the surface's ``on_admitted`` hook — the bot parks the session and puts the "writing…"
   frame up here, BEFORE the vendor call, so nothing typed mid-write can race the result;
6. the vendor call, inside a ``LYRICS_PREVIEW`` usage scope with no order id (the order does
   not exist yet). The per-draft count is charged on the ATTEMPT: :attr:`Written.draft`
   carries ``lyric_writes + 1`` whether or not the vendor succeeded.

**Where the counter cannot be consulted, the injected :class:`BudgetGapPolicy` decides.**
Three gaps exist (:class:`BudgetGap`): no store wired, no account to charge, and a store that
answered ``Err``. The bot runs :data:`FAIL_OPEN` — exactly its behaviour before this module:
the per-draft cap and the inbound throttle still bound the exposure, and failing closed would
stop every customer at the one step the wizard cannot skip during a blip that has already
broken ordering. The web runs :data:`FAIL_CLOSED`: a browser has no inbound throttle in front
of it and an anonymous visitor can open sittings without limit, so an uncounted write there is
unbounded spend (WEB_AND_MINI_APP_BUILD_PLAN §2, "fail-closed limiter on web").
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Final, Protocol, runtime_checkable

from bayram.app.drafts.model import WizardDraft
from bayram.app.identity import Account
from bayram.contracts import Brief, Err, LyricDraft, Result, UsageTask
from bayram.errors import BayramError
from bayram.logging import get_logger
from bayram.lyric_budget import LyricBudgetStore, LyricBudgetVerdict
from bayram.usage import usage_scope

__all__ = [
    "FAIL_CLOSED",
    "FAIL_OPEN",
    "MAX_LYRIC_WRITES",
    "Admitted",
    "BudgetGap",
    "BudgetGapPolicy",
    "BudgetSpent",
    "BudgetUnavailable",
    "CapReached",
    "FailClosed",
    "FailOpen",
    "LyricService",
    "LyricWriteOutcome",
    "LyricWriter",
    "NoBrief",
    "NoRecipient",
    "OwnLyricsDraft",
    "Written",
]

_LOG = get_logger(__name__)

#: How many times one wizard draft may ask the writer for a lyric.
#:
#: Five is chosen to be invisible to a real customer — one automatic write plus four rerolls
#: is more than anybody rewrites a birthday song — while turning "hold the button down" from
#: unbounded spend into a bounded one. It is a cap on ONE SITTING: a fresh draft resets it by
#: design, and the per-person ceiling a restart must NOT reset is the daily budget.
#: ``bayram.bot.handlers.lyrics.MAX_LYRIC_WRITES`` is this value.
MAX_LYRIC_WRITES: Final[int] = 5


# ---------------------------------------------------------------------------
# Ports
# ---------------------------------------------------------------------------
@runtime_checkable
class LyricWriter(Protocol):
    """The one method of ``bayram.pipeline.ports.ContentWriter`` this service calls.

    Declared here rather than imported so this module does not load ``bayram.pipeline``
    (whose package ``__init__`` brings the worker, audio and DB stack). Any ``ContentWriter``
    satisfies it structurally.
    """

    async def write_lyrics(self, brief: Brief) -> Result[LyricDraft]: ...


class BudgetGap(StrEnum):
    """Why the daily budget could not be consulted for this write."""

    #: No ``LyricBudgetStore`` is wired on this deployment.
    UNWIRED = "unwired"
    #: The request names nobody to charge (the bot's update with no ``from_user``).
    NO_ACCOUNT = "no_account"
    #: The store answered ``Err`` — the counter is unreadable right now.
    UNREADABLE = "unreadable"


@runtime_checkable
class BudgetGapPolicy(Protocol):
    """Whether a write may proceed when the daily budget could not be consulted."""

    def admits(self, gap: BudgetGap) -> bool: ...


@dataclass(frozen=True, slots=True)
class FailOpen:
    """Let the write through on every gap. The bot's policy, unchanged from before R1."""

    def admits(self, gap: BudgetGap) -> bool:
        return True


@dataclass(frozen=True, slots=True)
class FailClosed:
    """Refuse the write on every gap. The web/Mini App API's policy.

    An unwired store refuses too: a web deployment that forgot to wire the budget must not
    quietly become an unmetered free LLM endpoint.
    """

    def admits(self, gap: BudgetGap) -> bool:
        return False


FAIL_OPEN: Final[FailOpen] = FailOpen()
FAIL_CLOSED: Final[FailClosed] = FailClosed()


# ---------------------------------------------------------------------------
# Outcomes
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class OwnLyricsDraft:
    """The draft is on the bring-your-own path: nothing was written, nothing was spent."""


@dataclass(frozen=True, slots=True)
class CapReached:
    """The per-draft ceiling is spent. No budget charge, no vendor call."""

    writes: int
    limit: int


@dataclass(frozen=True, slots=True)
class NoBrief:
    """The draft cannot produce a brief yet. Nothing was spent."""

    error: BayramError


@dataclass(frozen=True, slots=True)
class NoRecipient:
    """The brief has no recipient on the writer's path. Unreachable by ``to_brief``'s rules."""


@dataclass(frozen=True, slots=True)
class BudgetSpent:
    """Today's budget for this account is spent. The claim still counted; no vendor call."""

    verdict: LyricBudgetVerdict


@dataclass(frozen=True, slots=True)
class BudgetUnavailable:
    """The budget could not be consulted and the policy refused. No vendor call.

    Never returned under :data:`FAIL_OPEN`. ``error`` is the store's error for an
    :attr:`BudgetGap.UNREADABLE` gap and ``None`` for the other two.
    """

    gap: BudgetGap
    error: BayramError | None = None


@dataclass(frozen=True, slots=True)
class Admitted:
    """Both caps passed: the write is about to happen. Handed to ``on_admitted``.

    ``draft`` already carries the charged attempt (``lyric_writes + 1``) and still holds the
    previous lyric, if any; ``brief`` is what the writer will be sent.
    """

    draft: WizardDraft
    brief: Brief


@dataclass(frozen=True, slots=True)
class Written:
    """The writer was called. ``lyrics`` is its answer, success or failure.

    ``draft`` is the charged draft WITHOUT the new lyric on it — the surface decides whether
    the result still applies (the bot drops it when the session moved on mid-write).
    """

    draft: WizardDraft
    lyrics: Result[LyricDraft]


type LyricWriteOutcome = (
    OwnLyricsDraft | CapReached | NoBrief | NoRecipient | BudgetSpent | BudgetUnavailable | Written
)

#: The surface's hook between admission and the vendor call. See the module docstring, step 5.
type OnAdmitted = Callable[[Admitted], Awaitable[None]]


# ---------------------------------------------------------------------------
# Service
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class LyricService:
    """Writes one lyric for a draft, holding the per-draft cap and the daily budget.

    Cheap to build; the bot builds one per write from its ``BotDeps`` so a test that swaps a
    port on the deps is honoured.
    """

    writer: LyricWriter
    budget: LyricBudgetStore | None
    clock: Callable[[], datetime]
    on_budget_gap: BudgetGapPolicy
    max_writes: int = MAX_LYRIC_WRITES

    async def write(
        self,
        account: Account | None,
        draft: WizardDraft,
        *,
        on_admitted: OnAdmitted | None = None,
    ) -> LyricWriteOutcome:
        """Run the sequence in the module docstring. Never raises on a port's ``Err``."""
        if draft.is_own_lyrics:
            return OwnLyricsDraft()

        if draft.lyric_writes >= self.max_writes:
            _LOG.warning(
                "lyric write cap reached; refusing to call the writer again",
                extra={"writes": draft.lyric_writes, "limit": self.max_writes},
            )
            return CapReached(writes=draft.lyric_writes, limit=self.max_writes)

        # ``lyrics=None`` on purpose: on a regenerate the draft still holds the lyric being
        # replaced, and a brief carrying it would make the pipeline's approved-lyric short
        # circuit hand the same words straight back.
        brief_result = draft.updated(lyrics=None).to_brief()
        if isinstance(brief_result, Err):
            _LOG.info("cannot write lyrics yet", extra=brief_result.error.to_log_dict())
            return NoBrief(error=brief_result.error)
        brief = brief_result.value
        if brief.recipient is None:  # pragma: no cover - ``to_brief`` requires one here
            _LOG.error("the writer was reached with no recipient; refusing to call it")
            return NoRecipient()

        refused = await self._claim_daily(account)
        if refused is not None:
            return refused

        spent = draft.updated(lyric_writes=draft.lyric_writes + 1)
        if on_admitted is not None:
            await on_admitted(Admitted(draft=spent, brief=brief))
        # The only vendor spend in the product with no order to charge it to: the order row
        # does not exist yet, so ``order_id`` is deliberately left None, and LYRICS_PREVIEW
        # keeps that spend visible as its own line instead of inside the worker's total.
        with usage_scope(task=UsageTask.LYRICS_PREVIEW):
            written = await self.writer.write_lyrics(brief)
        return Written(draft=spent, lyrics=written)

    async def _claim_daily(self, account: Account | None) -> BudgetSpent | BudgetUnavailable | None:
        """Charge one write against the account's day. ``None`` means the write may proceed."""
        if self.budget is None:
            return self._gap(BudgetGap.UNWIRED)
        if account is None:
            return self._gap(BudgetGap.NO_ACCOUNT)
        claimed = await self.budget.claim_lyric_write(account.telegram_user_id, now=self.clock())
        if isinstance(claimed, Err):
            admitted = self.on_budget_gap.admits(BudgetGap.UNREADABLE)
            _LOG.error(
                "the daily lyric budget could not be counted; the write is "
                + ("allowed through" if admitted else "refused"),
                extra=claimed.error.to_log_dict(),
            )
            return None if admitted else BudgetUnavailable(BudgetGap.UNREADABLE, claimed.error)
        verdict = claimed.value
        if verdict.is_allowed:
            return None
        _LOG.warning(
            "daily lyric budget spent; the writer is not called",
            extra={
                "telegram_user_id": account.telegram_user_id,
                "writes_today": verdict.used,
                "limit": verdict.limit,
                "resets_at": verdict.resets_at.isoformat(),
            },
        )
        return BudgetSpent(verdict=verdict)

    def _gap(self, gap: BudgetGap) -> BudgetUnavailable | None:
        if self.on_budget_gap.admits(gap):
            return None
        _LOG.warning(
            "the daily lyric budget cannot be consulted; the write is refused",
            extra={"gap": str(gap)},
        )
        return BudgetUnavailable(gap)
