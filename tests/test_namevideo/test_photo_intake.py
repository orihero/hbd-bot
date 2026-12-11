"""The light photo checks (NEW_YEAR_NAME_VIDEO_SPEC §2.8 step 5, §7.2)."""

from __future__ import annotations

import pytest

from bayram.namevideo.photo_intake import (
    MAX_PHOTO_BYTES,
    PhotoProblem,
    check,
    extension_for,
)

_JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 2000
_PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 2000
_WEBP = b"RIFF\x00\x00\x00\x00WEBPVP8 " + b"\x00" * 2000


@pytest.mark.parametrize(
    ("data", "mime"),
    [(_JPEG, "image/jpeg"), (_PNG, "image/png"), (_WEBP, "image/webp"), (_JPEG, " IMAGE/JPEG ")],
)
def test_each_allowed_type_passes_when_its_magic_agrees(data: bytes, mime: str) -> None:
    assert check(data, mime) is None


def test_a_mismatched_mime_is_not_an_image() -> None:
    assert check(_PNG, "image/jpeg") is PhotoProblem.NOT_AN_IMAGE
    assert check(b"GIF89a" + b"\x00" * 2000, "image/jpeg") is PhotoProblem.NOT_AN_IMAGE


def test_unsupported_types_are_refused_before_anything_else() -> None:
    assert check(_JPEG, "image/heic") is PhotoProblem.UNSUPPORTED_TYPE
    assert check(_JPEG, "image/gif") is PhotoProblem.UNSUPPORTED_TYPE


def test_size_bounds() -> None:
    assert check(b"\xff\xd8\xff" + b"\x00" * 100, "image/jpeg") is PhotoProblem.NOT_AN_IMAGE
    big = b"\xff\xd8\xff" + b"\x00" * MAX_PHOTO_BYTES
    assert check(big, "image/jpeg") is PhotoProblem.TOO_LARGE
    exact = b"\xff\xd8\xff" + b"\x00" * (MAX_PHOTO_BYTES - 3)
    assert check(exact, "image/jpeg") is None


def test_extensions_match_the_render_spec_photo_names() -> None:
    assert [extension_for(m) for m in ("image/jpeg", "image/png", "image/webp")] == [
        "jpg",
        "png",
        "webp",
    ]
