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

**New Year cards** (NEW_YEAR_CARDS_SPEC §5.7) are a separate branch with their own reader,
:func:`find_card_media`, so the order-asset rules above (:data:`SERVABLE_KINDS`,
:data:`SERVABLE_MIMES`, :class:`ArchivedMedia`) stay exactly as they are. A card key is
``cards/{uuid}/card.(mp4|jpg|gif)``; it is served only while its ``newyear_cards`` row is
``done``, unexpired, still records that very key, and carries the file's sha256.

**New Year name videos** (NEW_YEAR_NAME_VIDEO_SPEC §5.7) have their own reader too,
:func:`find_namevideo_media`. A key is ``namevideos/{media_uuid}/(video.mp4|poster.jpg)`` (never
``thumb.jpg``, a Telegram-only file); it is served while its ``name_video_media`` row is
unexpired and records that very key. The media row may be shared by many requests (a cached
name-only render), so ownership is enforced where the link is MINTED (the status route), not
here: the signature is the authorisation, as for every ``/m/`` link.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Final
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bayram.contracts import AssetKind
from bayram.db.models.asset import AssetRow
from bayram.db.models.name_video_media import NameVideoMediaRow
from bayram.db.models.newyear_card import NewYearCardRow
from bayram.media_urls import is_archive_key
from bayram.storage import archive_key

__all__ = [
    "CARD_KEY_PREFIX",
    "CARD_MIMES",
    "LYRIC_CARD_MIME",
    "SERVABLE_KINDS",
    "SERVABLE_MIMES",
    "ArchivedMedia",
    "CardMedia",
    "NAMEVIDEO_KEY_PREFIX",
    "NameVideoMedia",
    "find_archived_media",
    "find_card_media",
    "find_namevideo_media",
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


#: Where every New Year card object lives (``bayram.storage.card_key``).
CARD_KEY_PREFIX: Final[str] = "cards/"

#: A card file's type by its extension. The three names ``card_key`` writes, and nothing else.
CARD_MIMES: Final[dict[str, str]] = {
    "mp4": "video/mp4",
    "jpg": "image/jpeg",
    "gif": "image/gif",
}

_CARD_KEY: Final[re.Pattern[str]] = re.compile(
    r"^cards/(?P<card_id>[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})/"
    r"card\.(?P<ext>mp4|jpg|gif)$"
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


@dataclass(frozen=True, slots=True)
class CardMedia:
    """What the media route needs from one ``newyear_cards`` file. Never serialised."""

    card_id: UUID
    key: str
    #: ``video/mp4`` | ``image/jpeg`` | ``image/gif``.
    mime: str
    #: From ``newyear_cards.{mp4,jpg,gif}_sha256``: the ETag.
    sha256: str
    size_bytes: int

    @property
    def extension(self) -> str:
        """``.mp4`` / ``.jpg`` / ``.gif``: the suffix of the constant download name."""
        return "." + self.key.rsplit(".", 1)[1]


def _stored_card_file(row: NewYearCardRow, ext: str) -> tuple[str | None, str | None, int | None]:
    if ext == "mp4":
        return row.mp4_key, row.mp4_sha256, row.mp4_bytes
    if ext == "jpg":
        return row.jpg_key, row.jpg_sha256, row.jpg_bytes
    return row.gif_key, row.gif_sha256, row.gif_bytes


async def find_card_media(
    session_factory: async_sessionmaker[AsyncSession], key: str, *, now: datetime
) -> CardMedia | None:
    """The servable card file ``key`` names, or ``None`` for the route to answer 404.

    Requires ``status = 'done'``, ``expires_at > now``, that ``key`` equals the stored key for
    its extension, and that the matching sha256 is set. A failed, erased, expired or rendering
    card is ``None``, as is any key that is not exactly a card key.
    """
    matched = _CARD_KEY.fullmatch(key)
    if matched is None or not is_archive_key(key):
        return None
    card_id = UUID(matched.group("card_id"))
    ext = matched.group("ext")
    async with session_factory() as session:
        row = await session.get(NewYearCardRow, card_id)
    if row is None or row.status != "done" or row.recipient_name is None:
        return None
    if row.expires_at is None or row.expires_at <= now:
        return None
    stored_key, sha256, size_bytes = _stored_card_file(row, ext)
    if stored_key != key or not sha256:
        return None
    return CardMedia(
        card_id=card_id,
        key=key,
        mime=CARD_MIMES[ext],
        sha256=sha256,
        size_bytes=size_bytes or 0,
    )


#: Where every name-video object lives (``bayram.storage.namevideo_key``).
NAMEVIDEO_KEY_PREFIX: Final[str] = "namevideos/"

_NAMEVIDEO_KEY: Final[re.Pattern[str]] = re.compile(
    r"^namevideos/(?P<media_id>[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})/"
    r"(?P<name>video\.mp4|poster\.jpg)$"
)


@dataclass(frozen=True, slots=True)
class NameVideoMedia:
    """What the media route needs from one ``name_video_media`` file. Never serialised."""

    media_id: UUID
    key: str
    #: ``video/mp4`` | ``image/jpeg``.
    mime: str
    sha256: str
    size_bytes: int

    @property
    def extension(self) -> str:
        """``.mp4`` / ``.jpg``: the suffix of the constant download name."""
        return "." + self.key.rsplit(".", 1)[1]


async def find_namevideo_media(
    session_factory: async_sessionmaker[AsyncSession], key: str, *, now: datetime
) -> NameVideoMedia | None:
    """The servable name-video file ``key`` names, or ``None`` for the route to answer 404.

    Requires ``expires_at > now``, that ``key`` equals the row's stored key for that file and
    that its sha256 is set. Anything that is not exactly a name-video key is ``None``.
    """
    matched = _NAMEVIDEO_KEY.fullmatch(key)
    if matched is None or not is_archive_key(key):
        return None
    media_id = UUID(matched.group("media_id"))
    async with session_factory() as session:
        row = await session.get(NameVideoMediaRow, media_id)
    if row is None or row.expires_at <= now:
        return None
    if matched.group("name") == "video.mp4":
        stored_key, sha256, size_bytes, mime = (
            row.video_key,
            row.video_sha256,
            row.video_bytes,
            "video/mp4",
        )
    else:
        stored_key, sha256, size_bytes, mime = (
            row.poster_key,
            row.poster_sha256,
            row.poster_bytes,
            "image/jpeg",
        )
    if stored_key != key or not sha256:
        return None
    return NameVideoMedia(
        media_id=media_id, key=key, mime=mime, sha256=sha256, size_bytes=size_bytes
    )
