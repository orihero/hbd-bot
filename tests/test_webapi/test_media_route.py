"""``/m/{exp}/{sig}/{key}``: signature, expiry, archive keys only, Range/206, ETag/304, ``?dl=1``.

WEB_AND_MINI_APP_BUILD_PLAN §4.3 item 4.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Final
from uuid import UUID, uuid4

import httpx
import pytest

from bayram.audio.lyrics_image import LYRICS_IMAGE_MIME
from bayram.contracts import AssetKind, OrderState, is_ok
from bayram.db.models import AssetRow
from bayram.db.models.name_video_media import NameVideoMediaRow
from bayram.db.models.newyear_card import NewYearCardRow
from bayram.db.repository import SqlKitRepository
from bayram.db.retention import DEFAULT_RETENTION_POLICY, RetentionClass
from bayram.db.web_media import LYRIC_CARD_MIME
from bayram.media_urls import MediaPurpose
from bayram.storage import NameVideoFilename, card_key, namevideo_key
from bayram.webapi.container import WebApiContainer
from tests.test_db.conftest import new_order
from tests.test_webapi.conftest import Clock

_BODY: Final[bytes] = bytes(range(256)) * 4  # 1024 bytes
_SHA: Final[str] = "ab" * 32
_LIFE: Final[timedelta] = timedelta(days=365)


async def _archive(
    container: WebApiContainer,
    clock: Clock,
    *,
    kind: AssetKind = AssetKind.SONG,
    mime: str = "audio/mpeg",
    filename: str = "song.mp3",
    expires_in: timedelta = _LIFE,
    with_storage_key: bool = True,
    write_file: bool = True,
) -> str:
    """One order with one archived asset; returns its archive key."""
    repository = SqlKitRepository(
        container.session_factory, policy=DEFAULT_RETENTION_POLICY, clock=clock
    )
    order = new_order(state=OrderState.DELIVERED)
    assert is_ok(await repository.create_order(order))
    key = f"orders/{order.id}/{filename}"
    async with container.session_factory.begin() as session:
        session.add(
            AssetRow(
                id=uuid4(),
                order_id=order.id,
                kind=kind,
                variant_index=0,
                path=f"/srv/workspace/{order.id}/{filename}",
                storage_key=key if with_storage_key else None,
                mime=mime,
                size_bytes=0,
                duration_s=0.0,
                sha256=_SHA,
                retention_class=RetentionClass.PAID_AUDIO,
                expires_at=clock.now + expires_in,
                created_at=clock.now,
            )
        )
    if write_file:
        target = container.settings.archive_root / key
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(_BODY)
    return key


def _link(
    container: WebApiContainer,
    clock: Clock,
    key: str,
    *,
    purpose: MediaPurpose = MediaPurpose.PLAY,
    ttl_s: int = 600,
) -> str:
    return container.media_signer.url_for(key, purpose=purpose, ttl_s=ttl_s, now=clock.now)


# ---------------------------------------------------------------------------
# The whole object, ranges, validators
# ---------------------------------------------------------------------------
async def test_a_valid_link_streams_the_whole_object(
    container: WebApiContainer, clock: Clock, client: httpx.AsyncClient
) -> None:
    key = await _archive(container, clock)
    response = await client.get(_link(container, clock, key))
    assert response.status_code == 200
    assert response.content == _BODY
    assert response.headers["content-type"] == "audio/mpeg"
    assert response.headers["accept-ranges"] == "bytes"
    assert response.headers["content-length"] == str(len(_BODY))
    assert response.headers["etag"] == f'"{_SHA}"'
    assert response.headers["content-disposition"] == 'inline; filename="bayram-song.mp3"'
    assert response.headers["referrer-policy"] == "no-referrer"


async def test_a_range_is_a_206_with_content_range(
    container: WebApiContainer, clock: Clock, client: httpx.AsyncClient
) -> None:
    key = await _archive(container, clock)
    response = await client.get(_link(container, clock, key), headers={"Range": "bytes=10-19"})
    assert response.status_code == 206
    assert response.content == _BODY[10:20]
    assert response.headers["content-range"] == f"bytes 10-19/{len(_BODY)}"
    assert response.headers["content-length"] == "10"


async def test_a_suffix_range_is_served(
    container: WebApiContainer, clock: Clock, client: httpx.AsyncClient
) -> None:
    key = await _archive(container, clock)
    response = await client.get(_link(container, clock, key), headers={"Range": "bytes=-4"})
    assert response.status_code == 206
    assert response.content == _BODY[-4:]


async def test_a_range_past_the_end_is_a_416_naming_the_length(
    container: WebApiContainer, clock: Clock, client: httpx.AsyncClient
) -> None:
    key = await _archive(container, clock)
    response = await client.get(_link(container, clock, key), headers={"Range": "bytes=5000-"})
    assert response.status_code == 416
    assert response.headers["content-range"] == f"bytes */{len(_BODY)}"
    assert response.json()["error"]["code"] == "range_not_satisfiable"


async def test_a_matching_if_none_match_is_a_304_with_no_body(
    container: WebApiContainer, clock: Clock, client: httpx.AsyncClient
) -> None:
    key = await _archive(container, clock)
    response = await client.get(
        _link(container, clock, key), headers={"If-None-Match": f'W/"{_SHA}"'}
    )
    assert response.status_code == 304
    assert response.content == b""
    assert response.headers["etag"] == f'"{_SHA}"'


async def test_a_head_answers_headers_only(
    container: WebApiContainer, clock: Clock, client: httpx.AsyncClient
) -> None:
    key = await _archive(container, clock)
    response = await client.head(_link(container, clock, key))
    assert response.status_code == 200
    assert response.content == b""
    assert response.headers["content-length"] == str(len(_BODY))


async def test_a_row_without_a_storage_key_is_found_by_its_rebuilt_key(
    container: WebApiContainer, clock: Clock, client: httpx.AsyncClient
) -> None:
    key = await _archive(container, clock, with_storage_key=False)
    response = await client.get(_link(container, clock, key))
    assert response.status_code == 200


async def test_the_lyric_card_is_served_as_a_png(
    container: WebApiContainer, clock: Clock, client: httpx.AsyncClient
) -> None:
    key = await _archive(
        container, clock, kind=AssetKind.LYRIC_CARD, mime=LYRIC_CARD_MIME, filename="lyrics.png"
    )
    response = await client.get(_link(container, clock, key))
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"


def test_the_lyric_card_type_agrees_with_the_renderer() -> None:
    assert LYRIC_CARD_MIME == LYRICS_IMAGE_MIME


# ---------------------------------------------------------------------------
# ?dl=1
# ---------------------------------------------------------------------------
async def test_a_download_link_with_dl_is_an_attachment(
    container: WebApiContainer, clock: Clock, client: httpx.AsyncClient
) -> None:
    key = await _archive(container, clock)
    link = _link(container, clock, key, purpose=MediaPurpose.DOWNLOAD)
    response = await client.get(f"{link}?dl=1")
    assert response.status_code == 200
    assert response.headers["content-disposition"] == 'attachment; filename="bayram-song.mp3"'


async def test_a_play_link_cannot_be_turned_into_a_download(
    container: WebApiContainer, clock: Clock, client: httpx.AsyncClient
) -> None:
    """The purpose is signed: appending ``?dl=1`` to a play link is a forged link."""
    key = await _archive(container, clock)
    response = await client.get(f"{_link(container, clock, key)}?dl=1")
    assert response.status_code == 404


async def test_a_share_link_does_not_verify_on_the_media_route(
    container: WebApiContainer, clock: Clock, client: httpx.AsyncClient
) -> None:
    key = await _archive(container, clock)
    response = await client.get(_link(container, clock, key, purpose=MediaPurpose.SHARE))
    assert response.status_code == 404


# ---------------------------------------------------------------------------
# Refusals
# ---------------------------------------------------------------------------
async def test_an_expired_link_is_a_410(
    container: WebApiContainer, clock: Clock, client: httpx.AsyncClient
) -> None:
    key = await _archive(container, clock)
    link = _link(container, clock, key, ttl_s=60)
    clock.now = clock.now + timedelta(seconds=61)
    response = await client.get(link)
    assert response.status_code == 410
    assert response.json()["error"]["code"] == "link_expired"


async def test_a_tampered_signature_is_a_404(
    container: WebApiContainer, clock: Clock, client: httpx.AsyncClient
) -> None:
    key = await _archive(container, clock)
    _, prefix, expires, signature, *rest = _link(container, clock, key).split("/")
    forged = "A" * len(signature) if signature[0] != "A" else "B" * len(signature)
    response = await client.get("/".join(["", prefix, expires, forged, *rest]))
    assert response.status_code == 404


async def test_an_extended_expiry_is_a_404(
    container: WebApiContainer, clock: Clock, client: httpx.AsyncClient
) -> None:
    """The expiry is signed, so a client cannot lengthen its own link."""
    key = await _archive(container, clock)
    _, prefix, expires, *rest = _link(container, clock, key).split("/")
    response = await client.get("/".join(["", prefix, str(int(expires) + 3600), *rest]))
    assert response.status_code == 404


@pytest.mark.parametrize(
    "key",
    [
        "orders/../../etc/passwd",
        "workspace/00000000-0000-0000-0000-000000000000/song.mp3",
        "orders/not-a-uuid/song.mp3",
    ],
)
async def test_a_non_archive_key_is_a_404(
    container: WebApiContainer, clock: Clock, client: httpx.AsyncClient, key: str
) -> None:
    signature = "A" * 43
    expires = int(clock.now.timestamp()) + 600
    response = await client.get(f"/m/{expires}/{signature}/{key}")
    assert response.status_code == 404


async def test_a_signed_key_with_no_asset_row_is_a_404(
    container: WebApiContainer, clock: Clock, client: httpx.AsyncClient
) -> None:
    key = f"orders/{uuid4()}/song.mp3"
    response = await client.get(_link(container, clock, key))
    assert response.status_code == 404


@pytest.mark.parametrize(
    ("kind", "mime", "filename"),
    [
        (AssetKind.GREETING, "audio/ogg", "greeting-1.ogg"),
        (AssetKind.LYRIC_SHEET, "text/plain; charset=utf-8", "lyrics.txt"),
        (AssetKind.SONG, "audio/mpeg; codecs=mp3", "song.mp3"),
        (AssetKind.SONG, "text/html", "song.mp3"),
    ],
)
async def test_an_unservable_kind_or_type_is_a_404(
    container: WebApiContainer,
    clock: Clock,
    client: httpx.AsyncClient,
    kind: AssetKind,
    mime: str,
    filename: str,
) -> None:
    key = await _archive(container, clock, kind=kind, mime=mime, filename=filename)
    response = await client.get(_link(container, clock, key))
    assert response.status_code == 404


async def test_an_asset_past_its_retention_is_a_404(
    container: WebApiContainer, clock: Clock, client: httpx.AsyncClient
) -> None:
    key = await _archive(container, clock, expires_in=timedelta(seconds=-1))
    response = await client.get(_link(container, clock, key))
    assert response.status_code == 404


async def test_a_row_whose_object_is_gone_is_a_404_with_no_path_in_it(
    container: WebApiContainer, clock: Clock, client: httpx.AsyncClient
) -> None:
    key = await _archive(container, clock, write_file=False)
    response = await client.get(_link(container, clock, key))
    assert response.status_code == 404
    assert str(container.settings.archive_root) not in response.text


async def test_a_404_never_says_whether_the_order_exists(
    container: WebApiContainer, clock: Clock, client: httpx.AsyncClient
) -> None:
    """A forged link to a real asset and a valid link to nothing answer identically."""
    key = await _archive(container, clock)
    forged = f"/m/{int(clock.now.timestamp()) + 600}/{'A' * 43}/{key}"
    missing = _link(container, clock, f"orders/{UUID(int=1)}/song.mp3")
    first, second = await client.get(forged), await client.get(missing)
    assert first.status_code == second.status_code == 404
    assert first.json()["error"]["code"] == second.json()["error"]["code"]


# ---------------------------------------------------------------------------
# New Year cards under cards/ (NEW_YEAR_CARDS_SPEC §5.7)
# ---------------------------------------------------------------------------
_CARD_SHA: Final[str] = "cd" * 32


async def _card(
    container: WebApiContainer,
    clock: Clock,
    *,
    status: str = "done",
    expires_in: timedelta = timedelta(days=30),
    with_gif: bool = False,
    erased: bool = False,
) -> UUID:
    """One ``newyear_cards`` row with its files written; returns the card id."""
    card_id = uuid4()
    keys = {
        "mp4": card_key(card_id, "card.mp4"),
        "jpg": card_key(card_id, "card.jpg"),
        "gif": card_key(card_id, "card.gif"),
    }
    is_done = status == "done"
    async with container.session_factory.begin() as session:
        session.add(
            NewYearCardRow(
                id=card_id,
                owner_key="tg:424242",
                telegram_user_id=424242,
                channel="miniapp",
                style_id="s07",
                locale="uz_latn",
                ui_language="uz_latn",
                recipient_name=None if erased else "Zulfiya",
                sender_name=None,
                render_hash="ef" * 32,
                renderer_version=1,
                status=status,
                failure_code=None if status != "failed" else "render",
                budget_day_index=None,
                mp4_key=keys["mp4"] if is_done else None,
                jpg_key=keys["jpg"] if is_done else None,
                gif_key=keys["gif"] if is_done and with_gif else None,
                mp4_sha256=_CARD_SHA if is_done else None,
                jpg_sha256=_CARD_SHA if is_done else None,
                gif_sha256=_CARD_SHA if is_done and with_gif else None,
                mp4_bytes=len(_BODY) if is_done else None,
                jpg_bytes=len(_BODY) if is_done else None,
                gif_bytes=len(_BODY) if is_done and with_gif else None,
                finished_at=clock.now if is_done else None,
                expires_at=clock.now + expires_in,
            )
        )
    for key in keys.values():
        target = container.settings.archive_root / key
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(_BODY)
    return card_id


@pytest.mark.parametrize(("ext", "mime"), [("mp4", "video/mp4"), ("jpg", "image/jpeg")])
async def test_a_card_file_is_served_with_range_and_its_stored_etag(
    container: WebApiContainer, clock: Clock, client: httpx.AsyncClient, ext: str, mime: str
) -> None:
    card_id = await _card(container, clock)
    link = _link(container, clock, f"cards/{card_id}/card.{ext}")
    whole = await client.get(link)
    assert whole.status_code == 200
    assert whole.content == _BODY
    assert whole.headers["content-type"] == mime
    assert whole.headers["etag"] == f'"{_CARD_SHA}"'
    assert whole.headers["content-disposition"] == f'inline; filename="bayram-yangi-yil.{ext}"'
    part = await client.get(link, headers={"Range": "bytes=10-19"})
    assert part.status_code == 206
    assert part.content == _BODY[10:20]
    unchanged = await client.get(link, headers={"If-None-Match": f'"{_CARD_SHA}"'})
    assert unchanged.status_code == 304


async def test_a_card_download_is_named_bayram_yangi_yil_never_the_name(
    container: WebApiContainer, clock: Clock, client: httpx.AsyncClient
) -> None:
    card_id = await _card(container, clock)
    link = _link(container, clock, f"cards/{card_id}/card.mp4", purpose=MediaPurpose.DOWNLOAD)
    response = await client.get(f"{link}?dl=1")
    assert response.status_code == 200
    assert response.headers["content-disposition"] == (
        'attachment; filename="bayram-yangi-yil.mp4"'
    )
    assert "Zulfiya" not in str(response.headers)


async def test_a_card_gif_is_served_only_when_the_row_records_it(
    container: WebApiContainer, clock: Clock, client: httpx.AsyncClient
) -> None:
    with_gif = await _card(container, clock, with_gif=True)
    without = await _card(container, clock)
    served = await client.get(_link(container, clock, f"cards/{with_gif}/card.gif"))
    assert served.status_code == 200
    assert served.headers["content-type"] == "image/gif"
    missing = await client.get(_link(container, clock, f"cards/{without}/card.gif"))
    assert missing.status_code == 404


@pytest.mark.parametrize(
    "state",
    ["expired", "failed", "rendering", "erased", "no_row"],
)
async def test_a_card_that_is_not_servable_is_a_404(
    container: WebApiContainer, clock: Clock, client: httpx.AsyncClient, state: str
) -> None:
    if state == "no_row":
        card_id = uuid4()
    else:
        card_id = await _card(
            container,
            clock,
            status={"failed": "failed", "rendering": "rendering"}.get(state, "done"),
            expires_in=timedelta(seconds=-1) if state == "expired" else timedelta(days=30),
            erased=state == "erased",
        )
    response = await client.get(_link(container, clock, f"cards/{card_id}/card.mp4"))
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


# ---------------------------------------------------------------------------
# New Year name videos under namevideos/ (NEW_YEAR_NAME_VIDEO_SPEC §5.7)
# ---------------------------------------------------------------------------
_VIDEO_SHA: Final[str] = "9e" * 32
_POSTER_SHA: Final[str] = "8f" * 32


async def _name_video(
    container: WebApiContainer,
    clock: Clock,
    *,
    expires_in: timedelta = timedelta(days=30),
    write_files: bool = True,
) -> UUID:
    """One ``name_video_media`` row with its files written; returns the media id."""
    media_id = uuid4()
    async with container.session_factory.begin() as session:
        session.add(
            NameVideoMediaRow(
                id=media_id,
                cache_key=None,
                template_id="qorbobo",
                template_version="v1",
                lang="uz",
                photo_used=False,
                video_key=namevideo_key(media_id, "video.mp4"),
                poster_key=namevideo_key(media_id, "poster.jpg"),
                thumb_key=namevideo_key(media_id, "thumb.jpg"),
                video_sha256=_VIDEO_SHA,
                poster_sha256=_POSTER_SHA,
                thumb_sha256="7a" * 32,
                video_bytes=len(_BODY),
                poster_bytes=len(_BODY),
                thumb_bytes=len(_BODY),
                duration_ms=27_000,
                width=720,
                height=1280,
                expires_at=clock.now + expires_in,
            )
        )
    if write_files:
        names: tuple[NameVideoFilename, ...] = ("video.mp4", "poster.jpg", "thumb.jpg")
        for name in names:
            target = container.settings.archive_root / namevideo_key(media_id, name)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(_BODY)
    return media_id


@pytest.mark.parametrize(
    ("name", "mime", "sha"),
    [("video.mp4", "video/mp4", _VIDEO_SHA), ("poster.jpg", "image/jpeg", _POSTER_SHA)],
)
async def test_a_name_video_file_is_served_with_range_and_its_stored_etag(
    container: WebApiContainer,
    clock: Clock,
    client: httpx.AsyncClient,
    name: str,
    mime: str,
    sha: str,
) -> None:
    media_id = await _name_video(container, clock)
    link = _link(container, clock, f"namevideos/{media_id}/{name}")
    whole = await client.get(link)
    assert whole.status_code == 200
    assert whole.content == _BODY
    assert whole.headers["content-type"] == mime
    assert whole.headers["etag"] == f'"{sha}"'
    ext = name.rsplit(".", 1)[1]
    assert (
        whole.headers["content-disposition"] == f'inline; filename="bayram-yangi-yil-tabrik.{ext}"'
    )
    part = await client.get(link, headers={"Range": "bytes=10-19"})
    assert part.status_code == 206
    assert part.content == _BODY[10:20]
    unchanged = await client.get(link, headers={"If-None-Match": f'"{sha}"'})
    assert unchanged.status_code == 304


async def test_a_name_video_download_is_named_bayram_yangi_yil_tabrik(
    container: WebApiContainer, clock: Clock, client: httpx.AsyncClient
) -> None:
    media_id = await _name_video(container, clock)
    link = _link(
        container, clock, f"namevideos/{media_id}/video.mp4", purpose=MediaPurpose.DOWNLOAD
    )
    response = await client.get(f"{link}?dl=1")
    assert response.status_code == 200
    assert response.headers["content-disposition"] == (
        'attachment; filename="bayram-yangi-yil-tabrik.mp4"'
    )


@pytest.mark.parametrize("state", ["expired", "no_row", "missing_file"])
async def test_a_name_video_that_is_not_servable_is_a_404(
    container: WebApiContainer, clock: Clock, client: httpx.AsyncClient, state: str
) -> None:
    if state == "no_row":
        media_id = uuid4()
    else:
        media_id = await _name_video(
            container,
            clock,
            expires_in=timedelta(seconds=-1) if state == "expired" else timedelta(days=30),
            write_files=state != "missing_file",
        )
    response = await client.get(_link(container, clock, f"namevideos/{media_id}/video.mp4"))
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


async def test_a_name_video_thumb_is_never_signable(
    container: WebApiContainer, clock: Clock
) -> None:
    media_id = await _name_video(container, clock)
    with pytest.raises(ValueError):
        _link(container, clock, f"namevideos/{media_id}/thumb.jpg")
