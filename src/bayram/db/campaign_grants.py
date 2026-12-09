"""One free credit for every reachable account, once per named campaign.

The session-level half of ``python -m bayram.tools.credits grant-campaign``. Every function
here takes the session first and ``now`` as an argument, lets exceptions propagate and never
commits — the :mod:`bayram.db.credits` idiom — so the caller decides where a batch ends.

**Who is eligible is not decided here.** :func:`campaign_audience` is assembled from the two
pieces the broadcast path already uses: the panel's own ``is_reachable`` segment field,
compiled through :func:`~bayram.db.admin.segment.compile_segment`, ANDed with
:func:`~bayram.db.broadcasts.has_bot_chat`, which ``expand_chunk`` applies to every campaign.
A broadcast whose segment is ``is_reachable is_true`` (or empty) therefore materialises
exactly this set as its PENDING recipients, and the grant list and the message list cannot
drift apart because nobody wrote the predicate a second time.

**Who has already been given it is the ledger, not a side table.** The key is
``grant:campaign:{campaign}:{telegram_user_id}`` and ``credit_ledger.idempotency_key`` is
unique, so a re-run is a database no-op per account and a crash half way through is resumed
by running the same command again. Every write goes through :func:`bayram.db.credits.grant`,
so this module introduces no second writer of a balance.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Final
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import ColumnElement

from bayram.contracts import is_err
from bayram.db.admin.page import Cursor, keyset_order, keyset_predicate
from bayram.db.admin.segment import (
    MatchMode,
    Segment,
    SegmentGroup,
    SegmentOp,
    SegmentRule,
    compile_segment,
    segment_capabilities,
)
from bayram.db.broadcasts import has_bot_chat
from bayram.db.credits import grant
from bayram.db.enums import CreditReason
from bayram.db.models.credit_ledger import CreditLedgerRow
from bayram.db.models.user import UserRow
from bayram.errors import ValidationError

__all__ = [
    "CAMPAIGN_KEY_PREFIX",
    "CAMPAIGN_NAME_PATTERN",
    "CampaignCounts",
    "AudiencePage",
    "audience_page",
    "campaign_audience",
    "campaign_grant_key",
    "campaign_key_prefix",
    "count_campaign",
    "grant_campaign_credit",
]

#: Every campaign key starts with this. Distinct from ``grant:admin:`` (the CLI and the panel)
#: and ``grant:period:`` (the rolling allowance), so no campaign can spend another writer's key.
CAMPAIGN_KEY_PREFIX: Final[str] = "grant:campaign:"

#: Lowercase letters, digits and dashes, 3 to 40 characters. No colon, so a campaign name can
#: never make its key collide with another key shape; no ``_`` or ``%``, so the name is safe
#: inside a ``LIKE`` prefix without escaping. The longest key is 15 + 40 + 1 + 19 = 75
#: characters, inside ``credit_ledger.idempotency_key``'s 128.
CAMPAIGN_NAME_PATTERN: Final[re.Pattern[str]] = re.compile(r"[a-z0-9-]{3,40}")


@dataclass(frozen=True, slots=True)
class CampaignCounts:
    """Where a campaign stands, read in one place so the dry run and the summary agree.

    ``eligible`` is the reachable audience right now. ``already_granted`` is how many of THOSE
    hold this campaign's credit. ``granted_total`` counts every ledger row the campaign wrote,
    including accounts that have since blocked the bot and so left ``eligible``.
    """

    eligible: int
    already_granted: int
    granted_total: int

    @property
    def would_grant(self) -> int:
        return self.eligible - self.already_granted


@dataclass(frozen=True, slots=True)
class AudiencePage:
    """One keyset page of eligible Telegram ids, newest account first."""

    telegram_user_ids: tuple[int, ...]
    next_cursor: Cursor | None


def _require_campaign(campaign: str) -> str:
    """Refuse a name that would not make a safe key. The CLI refuses first, in a sentence."""
    if CAMPAIGN_NAME_PATTERN.fullmatch(campaign) is None:
        raise ValidationError(
            "a campaign name is 3 to 40 lowercase letters, digits or dashes",
            context={"campaign": campaign},
        )
    return campaign


def campaign_key_prefix(campaign: str) -> str:
    """``grant:campaign:{campaign}:`` — what every key of one campaign starts with."""
    return f"{CAMPAIGN_KEY_PREFIX}{_require_campaign(campaign)}:"


def campaign_grant_key(campaign: str, telegram_user_id: int) -> str:
    """The one key an account's grant under ``campaign`` is written with."""
    return f"{campaign_key_prefix(campaign)}{telegram_user_id}"


def campaign_audience(*, now: datetime) -> ColumnElement[bool]:
    """The accounts a campaign may grant to: reachable, exactly as a broadcast means it.

    This is the predicate a broadcast with segment ``is_reachable is_true`` — or an empty
    "everyone" segment, whose blocked rows ``expand_chunk`` writes as SKIPPED_BLOCKED —
    materialises as PENDING recipients (BROADCAST_SPEC, ``expand_chunk``). It is compiled
    through the same function the broadcast router and job use, so a change to what
    ``is_reachable`` means reaches the grant list with no edit here.
    """
    segment = Segment(
        root=SegmentGroup(
            match=MatchMode.ALL,
            rules=(SegmentRule(field="is_reachable", op=SegmentOp.IS_TRUE),),
        )
    )
    compiled = compile_segment(segment, now=now, capabilities=segment_capabilities())
    if is_err(compiled):
        # A fixed one-rule document that stops compiling is a broken invariant, not input.
        raise compiled.error
    predicate = compiled.value.predicate
    if predicate is None:  # pragma: no cover - a non-empty root always compiles to a predicate
        raise ValidationError("the reachable segment compiled to 'everyone'")
    return sa.and_(has_bot_chat(), predicate)


def _has_campaign_row(campaign: str) -> ColumnElement[bool]:
    """``EXISTS`` this account's key, as an equality probe on the unique key index."""
    key = sa.literal(campaign_key_prefix(campaign), sa.String) + sa.cast(
        UserRow.telegram_user_id, sa.String
    )
    return sa.exists().where(CreditLedgerRow.idempotency_key == key)


async def count_campaign(session: AsyncSession, *, campaign: str, now: datetime) -> CampaignCounts:
    """Eligible accounts, how many of them already hold the credit, and the campaign's rows."""
    eligible, already = (
        await session.execute(
            sa.select(
                sa.func.count(),
                sa.func.count().filter(_has_campaign_row(campaign)),
            )
            .select_from(UserRow)
            .where(campaign_audience(now=now))
        )
    ).one()
    granted_total = await session.scalar(
        sa.select(sa.func.count())
        .select_from(CreditLedgerRow)
        .where(CreditLedgerRow.idempotency_key.startswith(campaign_key_prefix(campaign)))
    )
    return CampaignCounts(
        eligible=int(eligible or 0),
        already_granted=int(already or 0),
        granted_total=int(granted_total or 0),
    )


async def audience_page(
    session: AsyncSession, *, now: datetime, cursor: Cursor | None, limit: int
) -> AudiencePage:
    """One page of the audience, walked ``(created_at DESC, id DESC)`` like ``expand_chunk``.

    The probe row (``limit + 1``) detects a next page and is not returned. Granting writes
    nothing to ``users``, so the walk is stable while the pages are being granted.
    """
    statement = sa.select(UserRow.telegram_user_id, UserRow.id, UserRow.created_at).where(
        campaign_audience(now=now)
    )
    resume_at = keyset_predicate(UserRow.created_at, UserRow.id, cursor)
    if resume_at is not None:
        statement = statement.where(resume_at)
    rows = (
        await session.execute(
            statement.order_by(*keyset_order(UserRow.created_at, UserRow.id)).limit(limit + 1)
        )
    ).all()
    kept = rows[:limit]
    last_id: UUID | None = kept[-1].id if kept else None
    next_cursor = (
        Cursor(at=kept[-1].created_at, id=last_id)
        if len(rows) > limit and last_id is not None
        else None
    )
    return AudiencePage(
        telegram_user_ids=tuple(int(row.telegram_user_id) for row in kept),
        next_cursor=next_cursor,
    )


async def grant_campaign_credit(
    session: AsyncSession,
    *,
    campaign: str,
    telegram_user_id: int,
    credits: int,
    actor: str,
    now: datetime,
) -> bool:
    """Give one account this campaign's credit. ``False`` when it already had it.

    Nothing but :func:`bayram.db.credits.grant` with the campaign's key and
    :attr:`CreditReason.PROMO_GRANT`: the ledger row, the balance and ``lifetime_granted`` move
    exactly as an operator's comp does, and the allowance clock is not touched.
    """
    return await grant(
        session,
        telegram_user_id=telegram_user_id,
        credits=credits,
        idempotency_key=campaign_grant_key(campaign, telegram_user_id),
        actor=actor,
        now=now,
        reason=CreditReason.PROMO_GRANT,
    )
