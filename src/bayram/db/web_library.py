"""The reads behind the web library: one account's orders, and the media each one may serve.

WEB_AND_MINI_APP_BUILD_PLAN §2 (``/api/orders``, ``/api/orders/{id}/events``) and §4.3 item 4.

**Ownership is in the SQL.** Every read takes the caller's ``telegram_user_id`` and filters on
``orders.telegram_user_id`` in the same statement, so another account's order id answers
exactly like an unknown one (``None``) — the route cannot forget the check, because there is
no read here without it. The library is the ACCOUNT's, across surfaces: a song bought in the
bot is the same customer's song on the web (WEB_AND_MINI_APP_PLAN §5.3, identity table).

**Only orders that were paid for are listed** — authorised, generating, delivered or failed.
A draft, a cancelled run or a brief that never reached the queue is not a song.

**Media are the servable kinds only** (:data:`bayram.db.web_media.SERVABLE_KINDS`: the song and
the lyric card), unexpired, with an exact-match type — the same rules ``/m/`` serves by, so a
link this read hands out is a link the media route will honour. Keys are archive keys
(``orders/{uuid}/{filename}``); the route signs them, this module never does.

The recipient's display name is returned to the OWNER only, and only until the identity purge
nulls it; the share page has its own query that never touches it (§4.4).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Final
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bayram.contracts import AssetKind, Genre, Occasion, OrderState, SaleChannel
from bayram.db.models.asset import AssetRow
from bayram.db.models.brief import BriefRow
from bayram.db.models.order import OrderRow
from bayram.db.web_media import SERVABLE_KINDS, SERVABLE_MIMES
from bayram.storage import archive_key

__all__ = [
    "LIBRARY_STATES",
    "MAX_LIBRARY_PAGE",
    "LibraryMedia",
    "LibraryOrder",
    "get_owned_order",
    "list_library",
]

#: The states of an order somebody paid for. Anything earlier never reached the queue.
LIBRARY_STATES: Final[frozenset[OrderState]] = frozenset(
    {OrderState.AUTHORIZED, OrderState.GENERATING, OrderState.DELIVERED, OrderState.FAILED}
)

#: The most orders one page returns, whatever the caller asks for.
MAX_LIBRARY_PAGE: Final[int] = 50


@dataclass(frozen=True, slots=True)
class LibraryMedia:
    """One servable archived asset of an order: what the route signs a link for."""

    kind: AssetKind
    key: str
    mime: str
    duration_s: float


@dataclass(frozen=True, slots=True)
class LibraryOrder:
    """One order as its owner's library shows it. Never serialised as is."""

    order_id: UUID
    state: OrderState
    channel: SaleChannel
    created_at: datetime
    delivered_at: datetime | None
    occasion: Occasion
    genre: Genre
    #: ``None`` once the identity purge has run.
    recipient_display: str | None
    media: tuple[LibraryMedia, ...]


def _key_of(row: AssetRow) -> str:
    return row.storage_key or archive_key(row.order_id, Path(row.path).name)


async def _media_by_order(
    session: AsyncSession, order_ids: Sequence[UUID], *, now: datetime
) -> dict[UUID, tuple[LibraryMedia, ...]]:
    if not order_ids:
        return {}
    rows = (
        await session.scalars(
            sa.select(AssetRow)
            .where(
                AssetRow.order_id.in_(order_ids),
                AssetRow.kind.in_(SERVABLE_KINDS),
                AssetRow.expires_at > now,
            )
            .order_by(AssetRow.order_id, AssetRow.kind, AssetRow.variant_index)
        )
    ).all()
    found: dict[UUID, list[LibraryMedia]] = {}
    for row in rows:
        if row.mime not in SERVABLE_MIMES:
            continue
        found.setdefault(row.order_id, []).append(
            LibraryMedia(kind=row.kind, key=_key_of(row), mime=row.mime, duration_s=row.duration_s)
        )
    return {order_id: tuple(media) for order_id, media in found.items()}


def _library_order(
    order: OrderRow, brief: BriefRow, media: tuple[LibraryMedia, ...]
) -> LibraryOrder:
    return LibraryOrder(
        order_id=order.id,
        state=order.state,
        channel=order.channel,
        created_at=order.created_at,
        delivered_at=order.delivered_at,
        occasion=brief.occasion,
        genre=brief.genre,
        recipient_display=brief.recipient_name_display,
        media=media,
    )


async def list_library(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    telegram_user_id: int,
    now: datetime,
    limit: int = MAX_LIBRARY_PAGE,
    before: datetime | None = None,
) -> tuple[LibraryOrder, ...]:
    """The account's paid-for orders, newest first, at most :data:`MAX_LIBRARY_PAGE`.

    ``before`` pages backwards by ``created_at``. Raises on a storage fault; the route
    answers 503.
    """
    capped = max(1, min(limit, MAX_LIBRARY_PAGE))
    statement = (
        sa.select(OrderRow, BriefRow)
        .join(BriefRow, BriefRow.order_id == OrderRow.id)
        .where(
            OrderRow.telegram_user_id == telegram_user_id,
            OrderRow.state.in_(LIBRARY_STATES),
        )
        .order_by(OrderRow.created_at.desc(), OrderRow.id)
        .limit(capped)
    )
    if before is not None:
        statement = statement.where(OrderRow.created_at < before)
    async with session_factory() as session:
        rows = (await session.execute(statement)).all()
        media = await _media_by_order(session, [order.id for order, _ in rows], now=now)
    return tuple(_library_order(order, brief, media.get(order.id, ())) for order, brief in rows)


async def get_owned_order(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    order_id: UUID,
    telegram_user_id: int,
    now: datetime,
) -> LibraryOrder | None:
    """``order_id`` if it is this account's and paid for, else ``None``. Raises on a fault."""
    async with session_factory() as session:
        row = (
            await session.execute(
                sa.select(OrderRow, BriefRow)
                .join(BriefRow, BriefRow.order_id == OrderRow.id)
                .where(
                    OrderRow.id == order_id,
                    OrderRow.telegram_user_id == telegram_user_id,
                    OrderRow.state.in_(LIBRARY_STATES),
                )
            )
        ).first()
        if row is None:
            return None
        order, brief = row
        media = await _media_by_order(session, [order.id], now=now)
    return _library_order(order, brief, media.get(order.id, ()))
