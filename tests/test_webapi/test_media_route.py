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
from bayram.db.repository import SqlKitRepository
from bayram.db.retention import DEFAULT_RETENTION_POLICY, RetentionClass
from bayram.db.web_media import LYRIC_CARD_MIME
from bayram.media_urls import MediaPurpose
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
