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
from bayram.storage import archive_key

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
