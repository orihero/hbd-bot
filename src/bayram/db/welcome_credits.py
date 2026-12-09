"""The welcome gift: N free songs for an account that arrives while the switch is on.

``DECISIONS.md D34``. Three places call this — the bot's first language choice, web sign-in
and Mini App sign-in — and all of them go through :func:`claim_welcome_credit`, so "a new
user" has exactly one definition, written here in seven ordered steps:

1. read the commerce settings FRESH (``load_commerce``, not the 10-second cache): this writes
   money-equivalent value, and a switch an operator has just turned off must stop the gift;
2. switch off, ``N < 1`` or no ``welcome_credits_since`` stamp → ``DISABLED``, and NOTHING is
   written — not even a ``users`` row;
3. ``ensure_user`` (``is_language_authoritative=False``): it only guarantees the row exists.
   It never writes ``user_profiles`` — a profile row's existence reads as a language choice in
   the bot's onboarding, and a gift must not skip the language screen;
4. a blocked account → ``BLOCKED``; a ``users`` row born before the switch was last turned on
   → ``NOT_NEW``, so turning the feature on never gifts the existing base;
5. this account's welcome key already in the ledger → ``ALREADY``; any OTHER ledger row for
   this account → ``NOT_NEW`` (a returning customer whose ``users`` row is younger than their
   history). The key is looked up by itself, not by account: ``/forget`` nulls the ledger's
   ``telegram_user_id`` but keeps ``idempotency_key``, so an erased-and-returned account still
   reads ``ALREADY``;
6. welcome grants since the start of this UTC day at or over the daily cap → ``CAPPED``. The
   cap is SOFT: claims in flight at the same moment can overshoot it by their number. That is
   stated rather than locked, because the cap bounds farming, not accounting;
7. :func:`bayram.db.credits.grant` under the key ``grant:welcome:{telegram_user_id}`` with
   :attr:`CreditReason.WELCOME_GRANT` → ``GRANTED``, or ``ALREADY`` when a concurrent claim
   wrote the key first.

The key is one per Telegram account FOREVER: toggling the switch off and on, or changing N,
never gifts an account twice. Finance reads the reason as promotional liability, never revenue.

:func:`claim_welcome_credit` follows the :mod:`bayram.db` rules — session first, ``now`` a
parameter, exceptions propagate, never commits. :class:`SqlWelcomeCredits` is the never-raising
facade (``bayram.commerce.ports.WelcomeCreditClaimer``) the bot holds: one transaction per
claim inside :func:`~bayram.db.guard.run_guarded`.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from typing import Final

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bayram.commerce.settings import CommerceSettings
from bayram.contracts import Result, SaleChannel
from bayram.db.base import utc_now
from bayram.db.commerce_settings import count_welcome_grants, load_commerce
from bayram.db.credits import grant
from bayram.db.enums import CreditReason
from bayram.db.guard import run_guarded
from bayram.db.models.credit_ledger import CreditLedgerRow
from bayram.db.models.user import UserRow
from bayram.db.users_sql import ensure_user
from bayram.logging import get_logger

__all__ = [
    "WELCOME_ACTOR",
    "WELCOME_KEY_PREFIX",
    "SqlWelcomeCredits",
    "WelcomeOutcome",
    "WelcomeStatus",
    "claim_welcome_credit",
    "log_claim",
    "welcome_grant_key",
]

_LOG: Final = get_logger(__name__)

#: Every welcome key starts with this. Distinct from ``grant:admin:``, ``grant:period:`` and
#: ``grant:campaign:``, so no other writer can spend this key. The longest key is 14 + 19 = 33
#: characters, inside ``credit_ledger.idempotency_key``'s 128.
WELCOME_KEY_PREFIX: Final[str] = "grant:welcome:"

#: ``credit_ledger.actor`` on a welcome grant.
WELCOME_ACTOR: Final[str] = "welcome"


def welcome_grant_key(telegram_user_id: int) -> str:
    """The one ledger key this account's welcome gift can ever be written under."""
    return f"{WELCOME_KEY_PREFIX}{telegram_user_id}"


class WelcomeStatus(StrEnum):
    """Why a claim did or did not give credits. Logged; only ``GRANTED`` is ever shown."""

    GRANTED = "granted"
    DISABLED = "disabled"
    NOT_NEW = "not_new"
    BLOCKED = "blocked"
    CAPPED = "capped"
    ALREADY = "already"


@dataclass(frozen=True, slots=True)
class WelcomeOutcome:
    """One claim's answer. ``credits`` is what THIS call granted: above 0 only on ``GRANTED``."""

    status: WelcomeStatus
    credits: int = 0


def _start_of_utc_day(now: datetime) -> datetime:
    return now.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)


async def claim_welcome_credit(
    session: AsyncSession,
    *,
    telegram_user_id: int,
    now: datetime,
    defaults: CommerceSettings,
    is_bot_chat: bool,
) -> WelcomeOutcome:
    """Give this account its welcome credits if it qualifies. The seven steps of the module
    docstring, in that order. Never commits; raises on a database error."""
    commerce = await load_commerce(session, defaults)
    since = commerce.welcome_credits_since
    if not commerce.welcome_credits_enabled or commerce.welcome_credits < 1 or since is None:
        return WelcomeOutcome(WelcomeStatus.DISABLED)

    await ensure_user(
        session,
        telegram_user_id=telegram_user_id,
        ui_language=None,
        now=now,
        is_language_authoritative=False,
        is_bot_chat=is_bot_chat,
    )
    user = (
        await session.execute(
            sa.select(UserRow.created_at, UserRow.is_blocked).where(
                UserRow.telegram_user_id == telegram_user_id
            )
        )
    ).one()
    if user.is_blocked:
        return WelcomeOutcome(WelcomeStatus.BLOCKED)
    if user.created_at < since:
        return WelcomeOutcome(WelcomeStatus.NOT_NEW)

    key = welcome_grant_key(telegram_user_id)
    already = await session.scalar(
        sa.select(sa.literal(True)).where(CreditLedgerRow.idempotency_key == key).limit(1)
    )
    if already:
        return WelcomeOutcome(WelcomeStatus.ALREADY)
    has_history = await session.scalar(
        sa.select(sa.literal(True))
        .where(CreditLedgerRow.telegram_user_id == telegram_user_id)
        .limit(1)
    )
    if has_history:
        return WelcomeOutcome(WelcomeStatus.NOT_NEW)

    granted_today = await count_welcome_grants(session, since=_start_of_utc_day(now))
    if granted_today >= commerce.welcome_daily_cap:
        _LOG.warning(
            "the welcome-credit daily cap is reached",
            extra={
                "event": "welcome.capped",
                "telegram_user_id": telegram_user_id,
                "granted_today": granted_today,
                "daily_cap": commerce.welcome_daily_cap,
            },
        )
        return WelcomeOutcome(WelcomeStatus.CAPPED)

    if await grant(
        session,
        telegram_user_id=telegram_user_id,
        credits=commerce.welcome_credits,
        idempotency_key=key,
        actor=WELCOME_ACTOR,
        now=now,
        reason=CreditReason.WELCOME_GRANT,
    ):
        return WelcomeOutcome(WelcomeStatus.GRANTED, commerce.welcome_credits)
    return WelcomeOutcome(WelcomeStatus.ALREADY)


def log_claim(outcome: WelcomeOutcome, *, telegram_user_id: int, channel: SaleChannel) -> None:
    """The one ``welcome.claim`` line every caller writes, whatever the outcome."""
    _LOG.info(
        "welcome-credit claim",
        extra={
            "event": "welcome.claim",
            "status": outcome.status.value,
            "credits": outcome.credits,
            "telegram_user_id": telegram_user_id,
            "channel": channel.value,
        },
    )


class SqlWelcomeCredits:
    """:class:`bayram.commerce.ports.WelcomeCreditClaimer` over the ledger. Never raises.

    One transaction per claim. ``defaults`` is the process's env view
    (``commerce_defaults(settings)``): the claim reads the stored overrides fresh on top of it.
    """

    __slots__ = ("_clock", "_defaults", "_sessions")

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        *,
        defaults: CommerceSettings,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self._sessions = session_factory
        self._defaults = defaults
        self._clock = clock

    async def claim(self, telegram_user_id: int, *, channel: SaleChannel) -> Result[int]:
        """``Ok(n)``: the credits this call granted, 0 when none. ``Err`` on a storage failure."""

        async def run() -> int:
            async with self._sessions.begin() as session:
                outcome = await claim_welcome_credit(
                    session,
                    telegram_user_id=telegram_user_id,
                    now=self._clock(),
                    defaults=self._defaults,
                    is_bot_chat=channel is SaleChannel.BOT,
                )
            log_claim(outcome, telegram_user_id=telegram_user_id, channel=channel)
            return outcome.credits

        return await run_guarded("welcome_credits.claim", run, telegram_user_id=telegram_user_id)
