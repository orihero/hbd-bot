"""The welcome-gift port, so composition roots can wire it without importing the database.

``DECISIONS.md D34``. The bot's first language choice, web sign-in and Mini App sign-in all
call ONE claimer, so "a new user" has a single definition. The SQL implementation is
``bayram.db.welcome_credits.SqlWelcomeCredits``.
"""

from __future__ import annotations

from typing import Protocol

from bayram.contracts import Result, SaleChannel

__all__ = ["WelcomeCreditClaimer"]


class WelcomeCreditClaimer(Protocol):
    """Claim the one-time welcome gift for an account."""

    async def claim(self, telegram_user_id: int, *, channel: SaleChannel) -> Result[int]:
        """``Ok(n)``: the credits granted by THIS call, 0 when none (off, not new, capped,
        already given, blocked). ``Err`` only for a storage failure — and a caller treats that
        as "no gift", never as a reason to fail the customer's own flow."""
        ...
