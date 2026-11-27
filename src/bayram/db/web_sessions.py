"""Reads and writes against ``web_sessions`` — customer sign-ins on the website.

WEB_AND_MINI_APP_BUILD_PLAN §4.4 (SHOULD, needed by M1). A deliberate copy of
:mod:`bayram.db.admin.sessions`, with its two rules: **liveness is decided in SQL** (a revoked
or expired session is a row :func:`get_live` cannot return), and **``now`` is always the
caller's**. The functions take a session and open no transaction; :class:`WebSessionEraser`
is the ``/forget`` arm, which deletes — signing the customer out everywhere and removing the
IPs and user agents recorded against them in one statement.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Final
from uuid import UUID, uuid4

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bayram.contracts import Result
from bayram.db.credit_sql import rowcount_of
from bayram.db.guard import run_guarded
from bayram.db.models.web_session import WebSessionRow

__all__ = [
    "WEB_SESSIONS_ARM",
    "WebSessionEraser",
    "create",
    "get_live",
    "revoke",
    "revoke_all_for_account",
    "touch",
]

WEB_SESSIONS_ARM: Final[str] = "web_sessions"


async def create(
    session: AsyncSession,
    *,
    telegram_user_id: int,
    token_sha256: str,
    csrf_token: str,
    created_ip: str | None,
    user_agent: str | None,
    now: datetime,
    expires_at: datetime,
) -> WebSessionRow:
    """Open a session for a proven Telegram account and return the flushed row."""
    row = WebSessionRow(
        id=uuid4(),
        telegram_user_id=telegram_user_id,
        token_sha256=token_sha256,
        csrf_token=csrf_token,
        created_at=now,
        last_seen_at=now,
        expires_at=expires_at,
        created_ip=created_ip,
        last_ip=created_ip,
        user_agent=user_agent,
    )
    session.add(row)
    await session.flush()
    return row


async def get_live(
    session: AsyncSession, *, token_sha256: str, now: datetime
) -> WebSessionRow | None:
    """The session behind this digest, or ``None`` — unknown, revoked and expired alike."""
    return (
        await session.execute(
            sa.select(WebSessionRow).where(
                WebSessionRow.token_sha256 == token_sha256,
                WebSessionRow.revoked_at.is_(None),
                WebSessionRow.expires_at > now,
            )
        )
    ).scalar_one_or_none()


async def touch(session: AsyncSession, *, session_id: UUID, now: datetime, ip: str | None) -> None:
    """Advance ``last_seen_at``; a missing ``ip`` leaves ``last_ip`` as it was."""
    values: dict[str, Any] = {"last_seen_at": now}
    if ip is not None:
        values["last_ip"] = ip
    await session.execute(
        sa.update(WebSessionRow).where(WebSessionRow.id == session_id).values(**values)
    )


async def revoke(session: AsyncSession, *, session_id: UUID, now: datetime) -> None:
    """Sign one browser out. Idempotent — keeps the first revocation's instant."""
    await session.execute(
        sa.update(WebSessionRow)
        .where(WebSessionRow.id == session_id, WebSessionRow.revoked_at.is_(None))
        .values(revoked_at=now)
    )


async def revoke_all_for_account(
    session: AsyncSession, *, telegram_user_id: int, now: datetime
) -> int:
    """Sign the account out everywhere. Returns how many sessions were still unrevoked."""
    result = await session.execute(
        sa.update(WebSessionRow)
        .where(
            WebSessionRow.telegram_user_id == telegram_user_id,
            WebSessionRow.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    return rowcount_of(result)


class WebSessionEraser:
    """``/forget``'s session arm: DELETE every session the account holds."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = session_factory

    @property
    def name(self) -> str:
        return WEB_SESSIONS_ARM

    async def erase(self, telegram_user_id: int) -> Result[None]:
        async def _run() -> None:
            async with self._sessions.begin() as session:
                await session.execute(
                    sa.delete(WebSessionRow).where(
                        WebSessionRow.telegram_user_id == telegram_user_id
                    )
                )

        return await run_guarded("web_sessions.erase", _run, telegram_user_id=telegram_user_id)
