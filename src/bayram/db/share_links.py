"""Reads and writes against ``share_links`` — the public ``/g/<code>`` link to one song.

WEB_AND_MINI_APP_BUILD_PLAN §4.4 (R4). The table's argument is in
:mod:`bayram.db.models.share_link`; this module holds the three things that make its promises
true in code:

* :func:`public_share_statement` — **the only query the public page may run.** It selects a
  narrow DTO from ``share_links`` and ``assets`` and never touches ``briefs``, so no
  ``recipient_*`` column can reach a stranger's browser. ``tests/test_db/test_share_links.py``
  asserts the compiled SQL names no ``recipient_`` column and no ``briefs`` table. Widening it
  is a privacy change, not a refactor.
* :func:`revoke_for_order` — called by ``bayram.db.credit_settlement.refund`` inside the
  refund's own session, so a refunded song stops being public in the same transaction
  (FR-104).
* :class:`ShareLinkEraser` — the ``/forget`` arm (``bayram.app.erasure.ErasurePorts.extra_arms``).
* :func:`ensure_link` / :func:`owner_link` — the OWNER's side (M1, ``POST|GET
  /api/orders/{id}/share``): "turn sharing on" answers the live link when there is one (its
  options updated in place, so the code already sent to someone keeps working) and mints one
  only when there is none.

Liveness is decided in SQL, as in ``bayram.db.admin.sessions``: a revoked or expired link is a
row the public query cannot return, not a row a caller must remember to check. ``now`` is
always the caller's.
"""

from __future__ import annotations

import secrets
import string
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Final
from uuid import UUID, uuid4

import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bayram.contracts import AssetKind, Result
from bayram.db.base import utc_now
from bayram.db.credit_sql import rowcount_of
from bayram.db.enums import ShareLinkRevokeReason
from bayram.db.guard import run_guarded
from bayram.db.models.asset import AssetRow
from bayram.db.models.share_link import (
    SENDER_DISPLAY_LENGTH,
    SHORT_CODE_MIN_LENGTH,
    ShareLinkRow,
    ShareLinkStatsRow,
)
from bayram.errors import ValidationError

__all__ = [
    "SHARE_LINKS_ARM",
    "MintedShareLink",
    "OwnerShareLink",
    "PublicShare",
    "ShareLinkEraser",
    "SqlShareLinks",
    "create_link",
    "ensure_link",
    "mint_short_code",
    "owner_link",
    "public_share",
    "public_share_statement",
    "revoke_for_order",
]

#: The arm's name in erasure logs.
SHARE_LINKS_ARM: Final[str] = "share_links"
#: Minted length. 12 base62 characters ≈ 71 bits, above the 10-character floor.
_MINTED_CODE_LENGTH: Final[int] = 12
_BASE62: Final[str] = string.digits + string.ascii_letters


def mint_short_code(length: int = _MINTED_CODE_LENGTH) -> str:
    """A fresh base62 code from the OS CSPRNG. Never shorter than the schema's floor."""
    if length < SHORT_CODE_MIN_LENGTH:
        raise ValueError(f"a share code must be at least {SHORT_CODE_MIN_LENGTH} characters")
    return "".join(secrets.choice(_BASE62) for _ in range(length))


@dataclass(frozen=True, slots=True)
class PublicShare:
    """Everything the public ``/g/<code>`` page may know. Nothing about the recipient.

    ``lyric_card_key`` is ``None`` unless the sender chose to show the lyric AND the order has
    an archived card; the choice is applied in SQL, so a hidden lyric never leaves the database.
    """

    short_code: str
    sender_display: str | None
    show_lyrics: bool
    expires_at: datetime
    song_key: str
    song_mime: str
    song_duration_s: float
    lyric_card_key: str | None


@dataclass(frozen=True, slots=True)
class MintedShareLink:
    """What minting a link answers: the code to hand out and the instant it stops working."""

    short_code: str
    expires_at: datetime


@dataclass(frozen=True, slots=True)
class OwnerShareLink:
    """The owner's view of their live link: the code, the options and the counters."""

    short_code: str
    show_lyrics: bool
    sender_display: str | None
    expires_at: datetime
    created_at: datetime
    views: int
    plays: int


def public_share_statement(short_code: str, *, now: datetime) -> sa.Select[Any]:
    """The public page's query. ``share_links`` ⋈ ``assets`` only — never ``briefs``.

    The song is an INNER join: a link to an order whose song has been purged resolves to
    nothing. The lyric card is an OUTER join conditioned on ``show_lyrics``, so a link whose
    sender hid the lyric cannot return the card's key at all.
    """
    song = sa.orm.aliased(AssetRow, name="song")
    card = sa.orm.aliased(AssetRow, name="card")
    return (
        sa.select(
            ShareLinkRow.short_code,
            ShareLinkRow.sender_display,
            ShareLinkRow.show_lyrics,
            ShareLinkRow.expires_at,
            song.storage_key.label("song_key"),
            song.mime.label("song_mime"),
            song.duration_s.label("song_duration_s"),
            card.storage_key.label("lyric_card_key"),
        )
        .select_from(ShareLinkRow)
        .join(
            song,
            sa.and_(
                song.order_id == ShareLinkRow.order_id,
                song.kind == AssetKind.SONG,
                song.variant_index == 0,
                song.storage_key.is_not(None),
                song.expires_at > now,
            ),
        )
        .outerjoin(
            card,
            sa.and_(
                ShareLinkRow.show_lyrics.is_(True),
                card.order_id == ShareLinkRow.order_id,
                card.kind == AssetKind.LYRIC_CARD,
                card.variant_index == 0,
                card.expires_at > now,
            ),
        )
        .where(
            ShareLinkRow.short_code == short_code,
            ShareLinkRow.revoked_at.is_(None),
            ShareLinkRow.expires_at > now,
        )
    )


async def public_share(
    session: AsyncSession, *, short_code: str, now: datetime
) -> PublicShare | None:
    """The live link behind ``short_code``, or ``None`` — unknown, revoked, expired or purged.

    The four cases are one answer on purpose: telling them apart would tell a stranger which
    codes once existed.
    """
    row = (await session.execute(public_share_statement(short_code, now=now))).first()
    if row is None:
        return None
    return PublicShare(
        short_code=row.short_code,
        sender_display=row.sender_display,
        show_lyrics=row.show_lyrics,
        expires_at=row.expires_at,
        song_key=row.song_key,
        song_mime=row.song_mime,
        song_duration_s=row.song_duration_s,
        lyric_card_key=row.lyric_card_key,
    )


async def revoke_for_order(
    session: AsyncSession, *, order_id: UUID, reason: ShareLinkRevokeReason, now: datetime
) -> int:
    """Revoke ``order_id``'s live link, if it has one. Returns how many rows were revoked.

    Runs in the CALLER's session and opens no transaction, so a refund revokes in the same
    transaction it writes in. Idempotent: a revoked row keeps its first instant and reason.
    """
    result = await session.execute(
        sa.update(ShareLinkRow)
        .where(ShareLinkRow.order_id == order_id, ShareLinkRow.revoked_at.is_(None))
        .values(revoked_at=now, revoke_reason=reason)
    )
    return rowcount_of(result)


async def create_link(
    session: AsyncSession,
    *,
    order_id: UUID,
    telegram_user_id: int,
    show_lyrics: bool,
    sender_display: str | None,
    now: datetime,
    short_code: str | None = None,
) -> MintedShareLink | None:
    """Mint ``order_id``'s link, replacing any live one. ``None`` when there is no song to share.

    The link inherits the song asset's ``expires_at``: it must never outlive the bytes it
    plays. A previous live link is revoked first (``OWNER``) so the partial unique index never
    sees two. Ownership is the caller's check — this writes what it is told.
    """
    if sender_display is not None and len(sender_display) > SENDER_DISPLAY_LENGTH:
        raise ValidationError(
            "the sender's display name is too long for a share link",
            context={"length": len(sender_display), "limit": SENDER_DISPLAY_LENGTH},
        )
    song_expires_at = await session.scalar(
        sa.select(AssetRow.expires_at).where(
            AssetRow.order_id == order_id,
            AssetRow.kind == AssetKind.SONG,
            AssetRow.variant_index == 0,
            AssetRow.storage_key.is_not(None),
        )
    )
    if song_expires_at is None or song_expires_at <= now:
        return None
    await revoke_for_order(session, order_id=order_id, reason=ShareLinkRevokeReason.OWNER, now=now)
    code = short_code if short_code is not None else mint_short_code()
    link_id = uuid4()
    session.add(
        ShareLinkRow(
            id=link_id,
            short_code=code,
            order_id=order_id,
            telegram_user_id=telegram_user_id,
            show_lyrics=show_lyrics,
            sender_display=sender_display,
            expires_at=song_expires_at,
            created_at=now,
        )
    )
    await session.flush()
    session.add(ShareLinkStatsRow(share_link_id=link_id, views=0, plays=0))
    await session.flush()
    return MintedShareLink(short_code=code, expires_at=song_expires_at)


async def owner_link(
    session: AsyncSession, *, order_id: UUID, telegram_user_id: int, now: datetime
) -> OwnerShareLink | None:
    """``order_id``'s live link if ``telegram_user_id`` owns it, else ``None``.

    Live means what the public query means — not revoked and not expired — so the owner is
    never shown a code that a stranger would be refused.
    """
    row = (
        await session.execute(
            sa.select(
                ShareLinkRow.short_code,
                ShareLinkRow.show_lyrics,
                ShareLinkRow.sender_display,
                ShareLinkRow.expires_at,
                ShareLinkRow.created_at,
                ShareLinkStatsRow.views,
                ShareLinkStatsRow.plays,
            )
            .select_from(ShareLinkRow)
            .outerjoin(ShareLinkStatsRow, ShareLinkStatsRow.share_link_id == ShareLinkRow.id)
            .where(
                ShareLinkRow.order_id == order_id,
                ShareLinkRow.telegram_user_id == telegram_user_id,
                ShareLinkRow.revoked_at.is_(None),
                ShareLinkRow.expires_at > now,
            )
        )
    ).first()
    if row is None:
        return None
    return OwnerShareLink(
        short_code=row.short_code,
        show_lyrics=row.show_lyrics,
        sender_display=row.sender_display,
        expires_at=row.expires_at,
        created_at=row.created_at,
        views=row.views or 0,
        plays=row.plays or 0,
    )


async def ensure_link(
    session: AsyncSession,
    *,
    order_id: UUID,
    telegram_user_id: int,
    show_lyrics: bool,
    sender_display: str | None,
    now: datetime,
) -> OwnerShareLink | None:
    """Turn sharing on: the live link with these options, minting one only if there is none.

    A live link keeps its code — the sender may already have sent it — and takes the new
    options in place. A row that is unrevoked but past its clock is not live; :func:`create_link`
    revokes it before minting. ``None`` when the order has no song left to share. Ownership is
    the caller's check, as for :func:`create_link`.
    """
    if sender_display is not None and len(sender_display) > SENDER_DISPLAY_LENGTH:
        raise ValidationError(
            "the sender's display name is too long for a share link",
            context={"length": len(sender_display), "limit": SENDER_DISPLAY_LENGTH},
        )
    updated = await session.execute(
        sa.update(ShareLinkRow)
        .where(
            ShareLinkRow.order_id == order_id,
            ShareLinkRow.telegram_user_id == telegram_user_id,
            ShareLinkRow.revoked_at.is_(None),
            ShareLinkRow.expires_at > now,
        )
        .values(show_lyrics=show_lyrics, sender_display=sender_display)
    )
    if rowcount_of(updated) == 0:
        minted = await create_link(
            session,
            order_id=order_id,
            telegram_user_id=telegram_user_id,
            show_lyrics=show_lyrics,
            sender_display=sender_display,
            now=now,
        )
        if minted is None:
            return None
    return await owner_link(session, order_id=order_id, telegram_user_id=telegram_user_id, now=now)


class SqlShareLinks:
    """The share-link store over a session factory. One transaction per method; never raises."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        *,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self._sessions = session_factory
        self._clock = clock

    async def create(
        self,
        *,
        order_id: UUID,
        telegram_user_id: int,
        show_lyrics: bool,
        sender_display: str | None,
    ) -> Result[MintedShareLink | None]:
        async def _run() -> MintedShareLink | None:
            async with self._sessions.begin() as session:
                return await create_link(
                    session,
                    order_id=order_id,
                    telegram_user_id=telegram_user_id,
                    show_lyrics=show_lyrics,
                    sender_display=sender_display,
                    now=self._clock(),
                )

        return await run_guarded("share_links.create", _run, order_id=str(order_id))

    async def ensure(
        self,
        *,
        order_id: UUID,
        telegram_user_id: int,
        show_lyrics: bool,
        sender_display: str | None,
    ) -> Result[OwnerShareLink | None]:
        """:func:`ensure_link` in its own transaction, retried once on a lost race.

        Two "share" presses at once both find no live link and both insert; the partial unique
        index refuses the second. Its transaction is gone, so the retry runs in a fresh one,
        finds the winner's link and answers it — one link, whichever press won.
        """

        async def _attempt() -> OwnerShareLink | None:
            async with self._sessions.begin() as session:
                return await ensure_link(
                    session,
                    order_id=order_id,
                    telegram_user_id=telegram_user_id,
                    show_lyrics=show_lyrics,
                    sender_display=sender_display,
                    now=self._clock(),
                )

        async def _run() -> OwnerShareLink | None:
            try:
                return await _attempt()
            except IntegrityError:
                return await _attempt()

        return await run_guarded("share_links.ensure", _run, order_id=str(order_id))

    async def for_owner(
        self, *, order_id: UUID, telegram_user_id: int
    ) -> Result[OwnerShareLink | None]:
        async def _run() -> OwnerShareLink | None:
            async with self._sessions() as session:
                return await owner_link(
                    session,
                    order_id=order_id,
                    telegram_user_id=telegram_user_id,
                    now=self._clock(),
                )

        return await run_guarded("share_links.for_owner", _run, order_id=str(order_id))

    async def public(self, short_code: str) -> Result[PublicShare | None]:
        async def _run() -> PublicShare | None:
            async with self._sessions() as session:
                return await public_share(session, short_code=short_code, now=self._clock())

        return await run_guarded("share_links.public", _run)

    async def revoke(self, *, order_id: UUID, telegram_user_id: int) -> Result[int]:
        """The OWNER turning their link off. Touches only a link this account owns."""

        async def _run() -> int:
            async with self._sessions.begin() as session:
                result = await session.execute(
                    sa.update(ShareLinkRow)
                    .where(
                        ShareLinkRow.order_id == order_id,
                        ShareLinkRow.telegram_user_id == telegram_user_id,
                        ShareLinkRow.revoked_at.is_(None),
                    )
                    .values(revoked_at=self._clock(), revoke_reason=ShareLinkRevokeReason.OWNER)
                )
                return rowcount_of(result)

        return await run_guarded("share_links.revoke", _run, order_id=str(order_id))

    async def record_view(self, short_code: str, *, played: bool = False) -> Result[None]:
        """Count one view (or play) against a live link. A dead code counts nothing."""

        async def _run() -> None:
            now = self._clock()
            async with self._sessions.begin() as session:
                live_id = (
                    sa.select(ShareLinkRow.id)
                    .where(
                        ShareLinkRow.short_code == short_code,
                        ShareLinkRow.revoked_at.is_(None),
                        ShareLinkRow.expires_at > now,
                    )
                    .scalar_subquery()
                )
                values: dict[str, object] = {"last_viewed_at": now}
                if played:
                    values["plays"] = ShareLinkStatsRow.plays + 1
                else:
                    values["views"] = ShareLinkStatsRow.views + 1
                await session.execute(
                    sa.update(ShareLinkStatsRow)
                    .where(ShareLinkStatsRow.share_link_id == live_id)
                    .values(**values)
                )

        return await run_guarded("share_links.record_view", _run)


class ShareLinkEraser:
    """``/forget``'s share-link arm: DELETE every link the account owns (stats cascade).

    Delete rather than revoke: the absence of the row is the erasure record, and a revoked row
    would keep the account id and the sender's display name.
    """

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = session_factory

    @property
    def name(self) -> str:
        return SHARE_LINKS_ARM

    async def erase(self, telegram_user_id: int) -> Result[None]:
        async def _run() -> None:
            async with self._sessions.begin() as session:
                await session.execute(
                    sa.delete(ShareLinkRow).where(ShareLinkRow.telegram_user_id == telegram_user_id)
                )

        return await run_guarded("share_links.erase", _run, telegram_user_id=telegram_user_id)
