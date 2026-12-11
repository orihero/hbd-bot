"""The batch loop behind ``python -m bayram.tools.credits grant-campaign``.

:mod:`bayram.tools.credits` parses and refuses; this module runs an already-validated
:class:`CampaignGrant` against a session factory and prints as it goes. The SQL lives in
:mod:`bayram.db.campaign_grants`; nothing here writes a row except through it and through
:func:`bayram.db.admin.audit.append`.

**A dry run is the default and writes nothing** — not a ledger row, not an account, not an
audit row. It reads the counts in one transaction and stops.

**An apply is a keyset walk with one transaction per page.** A page that fails as a whole is
rolled back and retried one account per transaction, so one bad account costs one credit's
worth of work and is counted as ``failed`` instead of sinking the run. The keys make all of
it safe to repeat: a crash, a ``failed`` count or a Ctrl-C is answered by running the same
command again, which grants only the accounts that do not hold the credit yet.

**One audit row per run, never one per recipient** (the reason BROADCAST_SPEC §6.4 gives for
broadcasts holds here too: the 730-day table must not accumulate an audience). It is written
only when this process holds the panel's chain key; without it the ledger rows — actor and
key on each — are the record, and the run says so rather than pretending.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Final

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bayram.admin.settings import ADMIN_ENV_FILE_VAR
from bayram.config import ENV_PREFIX, env_file
from bayram.db.admin.audit import AuditEntry, AuditValueRejectedError, append
from bayram.db.admin.page import Cursor
from bayram.db.base import utc_now
from bayram.db.campaign_grants import (
    CampaignCounts,
    audience_page,
    count_campaign,
    grant_campaign_credit,
)
from bayram.db.enums import AdminRole, AuditAction, AuditReasonCode
from bayram.db.models.admin_audit import ACTOR_USERNAME_LENGTH, AuditOutcome
from bayram.errors import BayramError
from bayram.logging import get_logger

__all__ = [
    "CampaignGrant",
    "CampaignSummary",
    "DEFAULT_BATCH_SIZE",
    "audit_chain_key",
    "run_campaign",
]

_LOG = get_logger(__name__)

#: Accounts per transaction. Each grant is three short statements on the live primary while
#: the bot and the worker run; 500 keeps a transaction well under a second.
DEFAULT_BATCH_SIZE: Final[int] = 500

#: Who the audit row names. Never ``system:`` — a person typed this command.
_AUDIT_ACTOR_PREFIX: Final[str] = "cli:"

type Clock = Callable[[], datetime]
type Out = Callable[[str], None]


@dataclass(frozen=True, slots=True)
class CampaignGrant:
    """A validated ``grant-campaign``. Every refusal happened before this was built.

    ``actor`` is the finished ``admin:{name}`` the ledger stores. ``limit`` stops an apply
    after that many NEW grants — the canary run. The two ``expect_*`` fields are what the
    operator typed, compared against the loaded settings before an apply may start.
    """

    campaign: str
    credits: int
    actor: str
    is_apply: bool
    expect_environment: str | None = None
    expect_database: str | None = None
    batch_size: int = DEFAULT_BATCH_SIZE
    limit: int | None = None


@dataclass(frozen=True, slots=True)
class CampaignSummary:
    """What one run did. ``failed > 0`` means run the same command again."""

    eligible: int
    granted_now: int
    already_granted: int
    failed: int
    granted_total_after: int
    is_apply: bool


class _AuditKeySettings(BaseSettings):
    """The panel's audit chain key, read on its own and never through ``Settings``.

    The same shape and the same reason as ``bayram.runtime.broadcast_job``'s reader (a field
    named ``…_key`` on ``Settings`` would make the variable one the panel refuses at boot);
    restated rather than imported so this CLI does not pull the worker runtime in. The files
    are passed per call: the bot env file always, and the admin env file only when
    ``BAYRAM_ADMIN_ENV_FILE`` names one explicitly — that file is where the panel's key lives
    on the host, and a row chained under any other key would break the chain.
    """

    model_config = SettingsConfigDict(
        env_prefix=ENV_PREFIX,
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True,
    )

    admin_audit_hmac_key: SecretStr | None = None


def audit_chain_key() -> str | None:
    """The audit chain key, or ``None`` when neither env file holds one."""
    files = [env_file()]
    admin_file = os.environ.get(ADMIN_ENV_FILE_VAR, "").strip()
    if admin_file:
        files.append(admin_file)
    key = _AuditKeySettings(_env_file=tuple(files)).admin_audit_hmac_key
    return None if key is None else key.get_secret_value() or None


@dataclass(slots=True)
class _Tally:
    granted: int = 0
    already: int = 0
    failed: int = 0


async def run_campaign(
    sessions: async_sessionmaker[AsyncSession],
    request: CampaignGrant,
    *,
    environment: str,
    database_label: str,
    out: Out = print,
    clock: Clock = utc_now,
) -> CampaignSummary:
    """Count, and on ``--apply`` grant, then count again. Never prints a Telegram id."""
    mode = "APPLY" if request.is_apply else "DRY RUN"
    out(
        f"Database: {database_label} | environment: {environment} | "
        f"campaign: {request.campaign} | credits each: {request.credits} | mode: {mode}"
    )
    started = clock()
    async with sessions.begin() as session:
        before = await count_campaign(session, campaign=request.campaign, now=started)
    out(
        f"eligible={before.eligible}, already granted this campaign={before.already_granted}, "
        f"would grant={before.would_grant} "
        f"(x{request.credits} = {before.would_grant * request.credits} credits); "
        f"campaign rows so far={before.granted_total}"
    )
    if not request.is_apply:
        out("Dry run: nothing was written. Add --apply (with the --expect-* flags) to grant.")
        return _summary(before, _Tally(already=before.already_granted), is_apply=False)

    tally = await _walk(sessions, request, started=started, clock=clock, out=out)
    async with sessions.begin() as session:
        after = await count_campaign(session, campaign=request.campaign, now=clock())
    summary = _summary(after, tally, is_apply=True)
    out(
        f"Summary: eligible={summary.eligible} | granted now={summary.granted_now} | "
        f"already granted={summary.already_granted} | failed={summary.failed} | "
        f"campaign rows total={summary.granted_total_after}"
    )
    if summary.failed:
        out("Some accounts failed. Re-run the identical command: it grants only the rest.")
    if summary.granted_now or summary.failed:
        await _write_audit(sessions, request, summary, now=clock(), out=out)
    return summary


def _summary(counts: CampaignCounts, tally: _Tally, *, is_apply: bool) -> CampaignSummary:
    return CampaignSummary(
        eligible=counts.eligible,
        granted_now=tally.granted,
        already_granted=tally.already,
        failed=tally.failed,
        granted_total_after=counts.granted_total,
        is_apply=is_apply,
    )


async def _walk(
    sessions: async_sessionmaker[AsyncSession],
    request: CampaignGrant,
    *,
    started: datetime,
    clock: Clock,
    out: Out,
) -> _Tally:
    """Grant page by page. The audience is read against ``started`` for the whole walk.

    Accounts that press Start during the run sit before the first cursor and are not visited;
    a re-run picks them up, which is why the runbook repeats the apply before the broadcast.
    """
    tally = _Tally()
    cursor: Cursor | None = None
    batch = 0
    while True:
        async with sessions.begin() as session:
            page = await audience_page(
                session, now=started, cursor=cursor, limit=request.batch_size
            )
        ids = page.telegram_user_ids
        if not ids:
            break
        batch += 1
        page_tally = await _grant_page(sessions, request, ids, now=clock(), tally=tally)
        out(
            f"batch {batch}: scanned={len(ids)}, granted={page_tally.granted}, "
            f"already={page_tally.already}, failed={page_tally.failed} "
            f"(running: granted={tally.granted}, already={tally.already}, "
            f"failed={tally.failed})"
        )
        if _limit_reached(request, tally):
            out(f"Stopped at --limit {request.limit} new grants.")
            break
        cursor = page.next_cursor
        if cursor is None:
            break
    return tally


def _limit_reached(request: CampaignGrant, tally: _Tally) -> bool:
    return request.limit is not None and tally.granted >= request.limit


async def _grant_page(
    sessions: async_sessionmaker[AsyncSession],
    request: CampaignGrant,
    ids: tuple[int, ...],
    *,
    now: datetime,
    tally: _Tally,
) -> _Tally:
    """One page in one transaction; on failure, the same page one account at a time."""
    page = _Tally()
    try:
        async with sessions.begin() as session:
            for telegram_user_id in ids:
                if request.limit is not None and tally.granted + page.granted >= request.limit:
                    break
                if await _grant_one(session, request, telegram_user_id, now=now):
                    page.granted += 1
                else:
                    page.already += 1
    except (SQLAlchemyError, BayramError):
        _LOG.exception(
            "a campaign grant batch failed; retrying it one account at a time",
            extra={"campaign": request.campaign, "batch_accounts": len(ids)},
        )
        page = await _grant_singly(sessions, request, ids, now=now, tally=tally)
    tally.granted += page.granted
    tally.already += page.already
    tally.failed += page.failed
    return page


async def _grant_singly(
    sessions: async_sessionmaker[AsyncSession],
    request: CampaignGrant,
    ids: tuple[int, ...],
    *,
    now: datetime,
    tally: _Tally,
) -> _Tally:
    page = _Tally()
    for telegram_user_id in ids:
        if request.limit is not None and tally.granted + page.granted >= request.limit:
            break
        try:
            async with sessions.begin() as session:
                written = await _grant_one(session, request, telegram_user_id, now=now)
        except (SQLAlchemyError, BayramError):
            # The id goes to the JSON log, which is where an operator investigates; it is
            # never printed, so a terminal scrollback is not a list of customers.
            _LOG.exception(
                "a campaign grant failed for one account",
                extra={"campaign": request.campaign, "telegram_user_id": telegram_user_id},
            )
            page.failed += 1
            continue
        if written:
            page.granted += 1
        else:
            page.already += 1
    return page


async def _grant_one(
    session: AsyncSession, request: CampaignGrant, telegram_user_id: int, *, now: datetime
) -> bool:
    return await grant_campaign_credit(
        session,
        campaign=request.campaign,
        telegram_user_id=telegram_user_id,
        credits=request.credits,
        actor=request.actor,
        now=now,
    )


async def _write_audit(
    sessions: async_sessionmaker[AsyncSession],
    request: CampaignGrant,
    summary: CampaignSummary,
    *,
    now: datetime,
    out: Out,
) -> None:
    """One ``credit.grant`` row for the whole run. Its failure never undoes a grant."""
    key = audit_chain_key()
    if key is None:
        out(
            "No audit row: BAYRAM_ADMIN_AUDIT_HMAC_KEY is in neither env file (set "
            "BAYRAM_ADMIN_ENV_FILE to the panel's). The credit_ledger rows (actor + key) are "
            "the record."
        )
        return
    name = request.actor.split(":", 1)[-1]
    entry = AuditEntry(
        action=AuditAction.CREDIT_GRANT,
        actor_id=None,
        actor_username=f"{_AUDIT_ACTOR_PREFIX}{name}"[:ACTOR_USERNAME_LENGTH],
        actor_role=AdminRole.OWNER,
        subject_type="system",
        subject_id=f"campaign:{request.campaign}",
        field_names=("credit_accounts.balance", "credit_accounts.lifetime_granted"),
        record_count=summary.granted_now * request.credits,
        reason_code=AuditReasonCode.ROUTINE_OPS,
        reason_ref=request.campaign,
        outcome=AuditOutcome.OK if summary.failed == 0 else AuditOutcome.ERROR,
        error_code=None if summary.failed == 0 else "partial",
    )
    try:
        async with sessions.begin() as session:
            await append(session, entry, key=key, now=now)
    except (SQLAlchemyError, BayramError, AuditValueRejectedError):
        _LOG.exception("the campaign audit row failed", extra={"campaign": request.campaign})
        out("Grants landed; the audit row failed (see the log). The ledger rows are the record.")
        return
    out("Audit row written: credit.grant, subject campaign:" + request.campaign)
