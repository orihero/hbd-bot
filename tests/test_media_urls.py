"""``bayram.media_urls``: HMAC-signed ``/m/{exp}/{sig}/{key}`` links over archive keys.

WEB_AND_MINI_APP_BUILD_PLAN §4.3 item 4.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from bayram.media_urls import (
    MAX_TTL_S,
    HmacMediaSigner,
    MediaPurpose,
    MediaVerdict,
    UrlSigner,
    is_archive_key,
)
from bayram.storage import archive_key, card_key, namevideo_key

_SECRET = b"s" * 32
_NOW = datetime(2026, 11, 27, 9, 0, tzinfo=UTC)


def _key() -> str:
    return archive_key(uuid4(), "song.mp3")


def _split(path: str) -> tuple[str, str, str]:
    # "/m/{exp}/{sig}/{key...}" — the key itself contains slashes
    _, m, expires, signature, key = path.split("/", 4)
    assert m == "m"
    return expires, signature, key


def test_a_minted_link_verifies_for_its_purpose_until_it_expires() -> None:
    # Arrange
    signer = HmacMediaSigner(_SECRET)
    key = _key()

    # Act
    path = signer.url_for(key, purpose=MediaPurpose.PLAY, ttl_s=600, now=_NOW)
    expires, signature, served_key = _split(path)

    # Assert
    assert served_key == key
    assert int(expires) == int(_NOW.timestamp()) + 600
    assert isinstance(signer, UrlSigner)
    verdict = signer.verify(
        expires=expires, signature=signature, key=key, purpose=MediaPurpose.PLAY, now=_NOW
    )
    assert verdict is MediaVerdict.VALID
    later = _NOW + timedelta(seconds=600)
    assert (
        signer.verify(
            expires=expires, signature=signature, key=key, purpose=MediaPurpose.PLAY, now=later
        )
        is MediaVerdict.EXPIRED
    )


def test_a_link_for_one_purpose_key_or_expiry_does_not_open_another() -> None:
    # Arrange
    signer = HmacMediaSigner(_SECRET)
    key = _key()
    expires, signature, _ = _split(
        signer.url_for(key, purpose=MediaPurpose.PLAY, ttl_s=600, now=_NOW)
    )

    # Act / Assert — every tampered part is INVALID, never EXPIRED
    def verdict(**changes: object) -> MediaVerdict:
        parts: dict[str, object] = {
            "expires": expires,
            "signature": signature,
            "key": key,
            "purpose": MediaPurpose.PLAY,
            "now": _NOW,
        }
        parts.update(changes)
        return signer.verify(**parts)  # type: ignore[arg-type]

    assert verdict(purpose=MediaPurpose.SHARE) is MediaVerdict.INVALID
    assert verdict(key=_key()) is MediaVerdict.INVALID
    assert verdict(expires=str(int(expires) + 3_600)) is MediaVerdict.INVALID
    assert verdict(signature=("A" if signature[0] != "A" else "B") + signature[1:]) is (
        MediaVerdict.INVALID
    )
    other = HmacMediaSigner(b"t" * 32)
    assert (
        other.verify(
            expires=expires, signature=signature, key=key, purpose=MediaPurpose.PLAY, now=_NOW
        )
        is MediaVerdict.INVALID
    )


@pytest.mark.parametrize(
    ("expires", "signature", "key"),
    [
        ("0", "A" * 43, "orders/00000000-0000-0000-0000-000000000000/song.mp3"),
        ("-5", "A" * 43, "orders/00000000-0000-0000-0000-000000000000/song.mp3"),
        ("123", "A" * 42, "orders/00000000-0000-0000-0000-000000000000/song.mp3"),
        ("123", "A" * 43, "orders/00000000-0000-0000-0000-000000000000/../x"),
        ("123", "A" * 43, "/etc/passwd"),
    ],
)
def test_a_malformed_part_is_invalid_before_any_crypto(
    expires: str, signature: str, key: str
) -> None:
    # Act / Assert
    assert (
        HmacMediaSigner(_SECRET).verify(
            expires=expires, signature=signature, key=key, purpose=MediaPurpose.PLAY, now=_NOW
        )
        is MediaVerdict.INVALID
    )


def test_only_archive_keys_short_lived_links_and_long_secrets_are_accepted() -> None:
    # Arrange
    signer = HmacMediaSigner(_SECRET)

    # Act / Assert
    assert is_archive_key(archive_key(uuid4(), "lyrics.png"))
    assert not is_archive_key("var/workspace/song.mp3")
    with pytest.raises(ValueError):
        signer.url_for("var/workspace/song.mp3", purpose=MediaPurpose.PLAY, ttl_s=60, now=_NOW)
    with pytest.raises(ValueError):
        signer.url_for(_key(), purpose=MediaPurpose.PLAY, ttl_s=MAX_TTL_S + 1, now=_NOW)
    with pytest.raises(ValueError):
        signer.url_for(_key(), purpose=MediaPurpose.PLAY, ttl_s=0, now=_NOW)
    with pytest.raises(ValueError):
        HmacMediaSigner(b"short")


def test_card_keys_are_signable_and_nothing_else_under_cards_is() -> None:
    """NEW_YEAR_CARDS_SPEC §3.1: exactly ``cards/<uuid>/card.(mp4|jpg|gif)``."""
    # Arrange
    signer = HmacMediaSigner(_SECRET)
    card_id = uuid4()

    # Act / Assert
    keys = (
        card_key(card_id, "card.mp4"),
        card_key(card_id, "card.jpg"),
        card_key(card_id, "card.gif"),
    )
    assert keys[0] == f"cards/{card_id}/card.mp4"
    assert all(is_archive_key(key) for key in keys)
    path = signer.url_for(keys[0], purpose=MediaPurpose.PLAY, ttl_s=60, now=_NOW)
    expires, signature, key = _split(path)
    assert key == keys[0]
    verdict = signer.verify(
        expires=expires, signature=signature, key=key, purpose=MediaPurpose.PLAY, now=_NOW
    )
    assert verdict is MediaVerdict.VALID
    for refused in (
        f"cards/{card_id}/x.mp4",
        f"cards/{card_id}/card.png",
        f"cards/{card_id}/card.mp4/extra",
        f"cards/{card_id}/sub/card.mp4",
        f"cards/../orders/{card_id}/card.mp4",
        "cards/not-a-uuid/card.mp4",
        f"cards/{str(card_id).upper()}/card.mp4",
    ):
        assert not is_archive_key(refused), refused
        with pytest.raises(ValueError):
            signer.url_for(refused, purpose=MediaPurpose.PLAY, ttl_s=60, now=_NOW)


def test_name_video_keys_are_signable_but_not_the_thumbnail() -> None:
    """NEW_YEAR_NAME_VIDEO_SPEC §3.1: exactly ``namevideos/<uuid>/(video.mp4|poster.jpg)``."""
    # Arrange
    signer = HmacMediaSigner(_SECRET)
    media_id = uuid4()

    # Act / Assert
    video = namevideo_key(media_id, "video.mp4")
    poster = namevideo_key(media_id, "poster.jpg")
    assert video == f"namevideos/{media_id}/video.mp4"
    assert is_archive_key(video)
    assert is_archive_key(poster)
    path = signer.url_for(video, purpose=MediaPurpose.DOWNLOAD, ttl_s=60, now=_NOW)
    expires, signature, key = _split(path)
    assert key == video
    verdict = signer.verify(
        expires=expires, signature=signature, key=key, purpose=MediaPurpose.DOWNLOAD, now=_NOW
    )
    assert verdict is MediaVerdict.VALID
    for refused in (
        namevideo_key(media_id, "thumb.jpg"),
        f"namevideos/{media_id}/card.mp4",
        f"namevideos/{media_id}/video.mp4/extra",
        f"namevideos/{media_id}/sub/video.mp4",
        f"namevideos/../orders/{media_id}/video.mp4",
        "namevideos/not-a-uuid/video.mp4",
        f"namevideos/{str(media_id).upper()}/video.mp4",
    ):
        assert not is_archive_key(refused), refused
        with pytest.raises(ValueError):
            signer.url_for(refused, purpose=MediaPurpose.PLAY, ttl_s=60, now=_NOW)
