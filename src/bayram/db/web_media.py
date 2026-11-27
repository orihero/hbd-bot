"""The one read behind ``/m/``: which archived asset a signed archive key names.

WEB_AND_MINI_APP_BUILD_PLAN §4.3 item 4. The signature already proves this server minted the
link for that key; this read proves the key still names a servable asset, and returns the two
facts the response needs that the key does not carry — its type and its sha256 (the ETag).

* **Archive keys only.** The key is matched against ``orders/{uuid}/{filename}``
  (:func:`bayram.media_urls.is_archive_key`) before anything is read, and the row is found by
  its ``order_id`` and then by key equality — the stored ``storage_key``, or, for a row written
  before that column existed, the key rebuilt through :func:`bayram.storage.archive_key` from
  the filename (the admin stream's rule, ``bayram.admin.services.assets.object_key``).
* **Servable kinds only**: the song and the lyric card. Greetings, the cover and the lyric
  sheet are not served to the web (the sheet is text the API returns as JSON).
* **Servable types only**, compared whole, so a stored ``audio/mpeg; codecs=…`` variant nobody
  reviewed is not widened in by a ``split(";")``.
* **Retention**: an asset past its ``expires_at`` is not served even if the purge has not
  reached it yet.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Final
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bayram.contracts import AssetKind
from bayram.db.models.asset import AssetRow
from bayram.media_urls import is_archive_key
from bayram.storage import archive_key

__all__ = [
    "LYRIC_CARD_MIME",
    "SERVABLE_KINDS",
    "SERVABLE_MIMES",
    "ArchivedMedia",
    "find_archived_media",
]

#: What the web may stream: the song a buyer paid for, and the card drawn from its lyric.
SERVABLE_KINDS: Final[frozenset[AssetKind]] = frozenset({AssetKind.SONG, AssetKind.LYRIC_CARD})

#: The lyric card's type. Spelled here rather than imported from ``bayram.audio.lyrics_image``,
#: which loads Pillow — the web API must not pay for an image library to compare one string.
#: ``tests/test_webapi/test_media_route.py`` pins that the two agree.
LYRIC_CARD_MIME: Final[str] = "image/png"

#: Exact-match, for the reason in the module docstring.
SERVABLE_MIMES: Final[frozenset[str]] = frozenset(
    {"audio/mpeg", "audio/ogg", "audio/mp4", LYRIC_CARD_MIME}
)


@dataclass(frozen=True, slots=True)
class ArchivedMedia:
    """What the media route needs from one ``assets`` row. Never serialised."""

    asset_id: UUID
    order_id: UUID
    kind: AssetKind
    mime: str
    sha256: str
    key: str


def _row_key(row: AssetRow) -> str:
    return row.storage_key or archive_key(row.order_id, Path(row.path).name)


async def find_archived_media(
    session_factory: async_sessionmaker[AsyncSession], key: str, *, now: datetime
) -> ArchivedMedia | None:
    """The servable, unexpired asset ``key`` names, or ``None`` for the route to answer 404."""
    if not is_archive_key(key):
        return None
    try:
        order_id = UUID(key.split("/", 2)[1])
    except ValueError:
        return None
    async with session_factory() as session:
        rows = (
            await session.scalars(
                sa.select(AssetRow).where(
                    AssetRow.order_id == order_id,
                    AssetRow.kind.in_(SERVABLE_KINDS),
                )
            )
        ).all()
    for row in rows:
        if _row_key(row) != key:
            continue
        if row.mime not in SERVABLE_MIMES or row.expires_at <= now:
            return None
        return ArchivedMedia(
            asset_id=row.id,
            order_id=row.order_id,
            kind=row.kind,
            mime=row.mime,
            sha256=row.sha256,
            key=key,
        )
    return None
