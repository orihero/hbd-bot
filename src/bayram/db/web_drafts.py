"""Reads and writes against ``web_drafts`` — wizard answers parked for the web and Mini App.

WEB_AND_MINI_APP_BUILD_PLAN §4.4 (SHOULD, needed by M1). The table's argument is in
:mod:`bayram.db.models.web_draft`. Three rules hold throughout:

* **Every write is version-checked.** :meth:`SqlWebDrafts.save` names the version it read and
  bumps it in the same conditional ``UPDATE``; ``None`` back means another tab won, and the
  caller re-reads rather than overwriting newer answers.
* **Ownership is in the ``WHERE`` clause**, never checked in Python after a read: a draft is
  addressed by ``(id, owner)``, where the owner is either the signed-in account or the
  anonymous browser's key digest.
* **Claiming is one ``UPDATE``.** At sign-in, every unexpired anonymous draft under the
  browser's key becomes the account's, and the key is cleared, atomically.

The payload is opaque here: the API validates it before it arrives. It is the document
``bayram.app.drafts.web_document.WebDraftDocument`` writes — the wizard draft under ``draft``,
and the web-only state (the step, the order a render is parked on) BESIDE it, never as new
``WizardDraft`` fields (that model's fields hash into every order id).

:meth:`SqlWebDrafts.get_for_account` and :meth:`SqlWebDrafts.save_for_account` are the
account-scoped pair ``bayram.app.drafts.web_store.SqlBackedWebDraftStore`` (the settlement's
``WebDraftStore``) is written against. :func:`claim_visitor_drafts` takes the caller's session,
so the sign-in route claims the drafts in the same transaction that opens the web session.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Final
from uuid import UUID, uuid4

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bayram.contracts import Result
from bayram.db.base import utc_now
from bayram.db.credit_sql import rowcount_of
from bayram.db.guard import run_guarded
from bayram.db.models.web_draft import WebDraftRow

__all__ = [
    "DEFAULT_DRAFT_TTL",
    "WEB_DRAFTS_ARM",
    "DraftOwner",
    "SqlWebDrafts",
    "WebDraft",
    "WebDraftEraser",
    "claim_visitor_drafts",
]

WEB_DRAFTS_ARM: Final[str] = "web_drafts"
#: How long an untouched draft is kept. Every write pushes the clock forward.
DEFAULT_DRAFT_TTL: Final[timedelta] = timedelta(days=7)


@dataclass(frozen=True, slots=True)
class DraftOwner:
    """Who may address a draft: a signed-in account, or an anonymous browser — exactly one."""

    telegram_user_id: int | None = None
    visitor_key_sha256: str | None = None

    def __post_init__(self) -> None:
        if (self.telegram_user_id is None) == (self.visitor_key_sha256 is None):
            raise ValueError("a draft owner is an account or a visitor key, exactly one")

    def predicate(self) -> sa.ColumnElement[bool]:
        if self.telegram_user_id is not None:
            return WebDraftRow.telegram_user_id == self.telegram_user_id
        return sa.and_(
            WebDraftRow.telegram_user_id.is_(None),
            WebDraftRow.visitor_key_sha256 == self.visitor_key_sha256,
        )


@dataclass(frozen=True, slots=True)
class WebDraft:
    """One draft as everything outside ``bayram.db`` sees it."""

    id: UUID
    telegram_user_id: int | None
    payload: Mapping[str, Any]
    version: int
    updated_at: datetime
    expires_at: datetime


def _view(row: WebDraftRow) -> WebDraft:
    return WebDraft(
        id=row.id,
        telegram_user_id=row.telegram_user_id,
        payload=dict(row.payload),
        version=row.version,
        updated_at=row.updated_at,
        expires_at=row.expires_at,
    )


async def claim_visitor_drafts(
    session: AsyncSession, *, visitor_key_sha256: str, telegram_user_id: int, now: datetime
) -> int:
    """Hand every live anonymous draft under this browser key to ``telegram_user_id``.

    One ``UPDATE`` in the caller's transaction: a draft is never half-claimed, and a second
    claim finds nothing. Returns how many drafts moved.
    """
    result = await session.execute(
        sa.update(WebDraftRow)
        .where(
            WebDraftRow.telegram_user_id.is_(None),
            WebDraftRow.visitor_key_sha256 == visitor_key_sha256,
            WebDraftRow.expires_at > now,
        )
        .values(
            telegram_user_id=telegram_user_id,
            visitor_key_sha256=None,
            version=WebDraftRow.version + 1,
            updated_at=now,
        )
    )
    return rowcount_of(result)


class SqlWebDrafts:
    """The draft store. One transaction per method; never raises — every method is a ``Result``."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        *,
        clock: Callable[[], datetime] = utc_now,
        ttl: timedelta = DEFAULT_DRAFT_TTL,
    ) -> None:
        self._sessions = session_factory
        self._clock = clock
        self._ttl = ttl

    async def create(self, owner: DraftOwner, payload: Mapping[str, Any]) -> Result[WebDraft]:
        async def _run() -> WebDraft:
            now = self._clock()
            row = WebDraftRow(
                id=uuid4(),
                telegram_user_id=owner.telegram_user_id,
                visitor_key_sha256=owner.visitor_key_sha256,
                payload=dict(payload),
                version=1,
                created_at=now,
                updated_at=now,
                expires_at=now + self._ttl,
            )
            async with self._sessions.begin() as session:
                session.add(row)
                await session.flush()
                return _view(row)

        return await run_guarded("web_drafts.create", _run)

    async def get(self, draft_id: UUID, owner: DraftOwner) -> Result[WebDraft | None]:
        """The owner's live draft, or ``None`` — unknown, someone else's, or expired."""

        async def _run() -> WebDraft | None:
            async with self._sessions() as session:
                row = await session.scalar(
                    sa.select(WebDraftRow).where(
                        WebDraftRow.id == draft_id,
                        owner.predicate(),
                        WebDraftRow.expires_at > self._clock(),
                    )
                )
                return None if row is None else _view(row)

        return await run_guarded("web_drafts.get", _run, draft_id=str(draft_id))

    async def latest(self, telegram_user_id: int) -> Result[WebDraft | None]:
        """The account's most recently written live draft.

        Served by ``ix_web_drafts_telegram_user_id_updated_at``.
        """

        async def _run() -> WebDraft | None:
            async with self._sessions() as session:
                row = await session.scalar(
                    sa.select(WebDraftRow)
                    .where(
                        WebDraftRow.telegram_user_id == telegram_user_id,
                        WebDraftRow.expires_at > self._clock(),
                    )
                    .order_by(WebDraftRow.updated_at.desc())
                    .limit(1)
                )
                return None if row is None else _view(row)

        return await run_guarded("web_drafts.latest", _run)

    async def save(
        self,
        draft_id: UUID,
        owner: DraftOwner,
        *,
        expected_version: int,
        payload: Mapping[str, Any],
    ) -> Result[int | None]:
        """Replace the payload if it is still at ``expected_version``. The new version, or ``None``.

        ``None`` covers a lost race, a draft that is not this owner's and one that expired —
        the caller re-reads in every case.
        """

        async def _run() -> int | None:
            now = self._clock()
            async with self._sessions.begin() as session:
                result = await session.execute(
                    sa.update(WebDraftRow)
                    .where(
                        WebDraftRow.id == draft_id,
                        owner.predicate(),
                        WebDraftRow.version == expected_version,
                        WebDraftRow.expires_at > now,
                    )
                    .values(
                        payload=dict(payload),
                        version=expected_version + 1,
                        updated_at=now,
                        expires_at=now + self._ttl,
                    )
                )
                return expected_version + 1 if rowcount_of(result) == 1 else None

        return await run_guarded("web_drafts.save", _run, draft_id=str(draft_id))

    async def claim(self, *, visitor_key_sha256: str, telegram_user_id: int) -> Result[int]:
        """Hand every live anonymous draft under this browser key to the account that signed in.

        One ``UPDATE``: a draft is never half-claimed, and a second claim finds nothing.
        """

        async def _run() -> int:
            async with self._sessions.begin() as session:
                return await claim_visitor_drafts(
                    session,
                    visitor_key_sha256=visitor_key_sha256,
                    telegram_user_id=telegram_user_id,
                    now=self._clock(),
                )

        return await run_guarded("web_drafts.claim", _run, telegram_user_id=telegram_user_id)

    async def get_for_account(
        self, draft_id: UUID, telegram_user_id: int
    ) -> Result[WebDraft | None]:
        """:meth:`get` for a signed-in owner — the settlement's read (``WebDraftRecords``)."""
        return await self.get(draft_id, DraftOwner(telegram_user_id=telegram_user_id))

    async def save_for_account(
        self,
        draft_id: UUID,
        telegram_user_id: int,
        *,
        expected_version: int,
        payload: Mapping[str, Any],
    ) -> Result[int | None]:
        """:meth:`save` for a signed-in owner — the settlement's park (``WebDraftRecords``)."""
        return await self.save(
            draft_id,
            DraftOwner(telegram_user_id=telegram_user_id),
            expected_version=expected_version,
            payload=payload,
        )

    async def delete(self, draft_id: UUID, owner: DraftOwner) -> Result[bool]:
        """Drop a draft once its order is placed (or the owner discards it)."""

        async def _run() -> bool:
            async with self._sessions.begin() as session:
                result = await session.execute(
                    sa.delete(WebDraftRow).where(WebDraftRow.id == draft_id, owner.predicate())
                )
                return rowcount_of(result) == 1

        return await run_guarded("web_drafts.delete", _run, draft_id=str(draft_id))


class WebDraftEraser:
    """``/forget``'s draft arm: DELETE every draft the account owns. Anonymous drafts expire."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = session_factory

    @property
    def name(self) -> str:
        return WEB_DRAFTS_ARM

    async def erase(self, telegram_user_id: int) -> Result[None]:
        async def _run() -> None:
            async with self._sessions.begin() as session:
                await session.execute(
                    sa.delete(WebDraftRow).where(WebDraftRow.telegram_user_id == telegram_user_id)
                )

        return await run_guarded("web_drafts.erase", _run, telegram_user_id=telegram_user_id)
