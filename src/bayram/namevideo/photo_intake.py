"""The light checks an uploaded photo passes before it is stored (NEW_YEAR_NAME_VIDEO_SPEC §2.8
step 5).

Size bounds, an allowed MIME type, and magic bytes that agree with it. **No decoding here**
(no Pillow in the bot or the webapi): a photo that sniffs right but does not decode fails later,
in the render child, as a refunded ``photo`` failure.

**Light module** (§2.1): stdlib only. Never logs anything about the photo.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Final

__all__ = [
    "MAX_PHOTO_BYTES",
    "MIN_PHOTO_BYTES",
    "PHOTO_EXTENSIONS",
    "PHOTO_MIME_TYPES",
    "PhotoProblem",
    "check",
    "extension_for",
]

#: The largest photo the product stores (the row CHECK says the same, §3.1).
MAX_PHOTO_BYTES: Final[int] = 6 * 1024 * 1024
#: Anything smaller cannot be a usable portrait.
MIN_PHOTO_BYTES: Final[int] = 1024

#: Allowed types, and the file extension the render child expects (``render_spec``'s
#: ``photo.(jpg|png|webp)``).
PHOTO_EXTENSIONS: Final[dict[str, str]] = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
}
PHOTO_MIME_TYPES: Final[tuple[str, ...]] = tuple(PHOTO_EXTENSIONS)

_PNG_MAGIC: Final[bytes] = b"\x89PNG\r\n\x1a\n"
_JPEG_MAGIC: Final[bytes] = b"\xff\xd8\xff"


class PhotoProblem(StrEnum):
    TOO_LARGE = "too_large"
    NOT_AN_IMAGE = "not_an_image"
    UNSUPPORTED_TYPE = "unsupported_type"


def _sniff(data: bytes) -> str | None:
    if data.startswith(_JPEG_MAGIC):
        return "image/jpeg"
    if data.startswith(_PNG_MAGIC):
        return "image/png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def check(data: bytes, mime: str) -> PhotoProblem | None:
    """``None`` when the photo may be stored; otherwise why not. Pure, never raises."""
    normalised = mime.strip().lower()
    if normalised not in PHOTO_EXTENSIONS:
        return PhotoProblem.UNSUPPORTED_TYPE
    if len(data) > MAX_PHOTO_BYTES:
        return PhotoProblem.TOO_LARGE
    if len(data) < MIN_PHOTO_BYTES:
        return PhotoProblem.NOT_AN_IMAGE
    sniffed = _sniff(bytes(data[:16]))
    if sniffed is None or sniffed != normalised:
        return PhotoProblem.NOT_AN_IMAGE
    return None


def extension_for(mime: str) -> str:
    """``jpg``/``png``/``webp`` for an allowed type; ``jpg`` for anything else (never reached
    for a stored photo, which passed :func:`check`)."""
    return PHOTO_EXTENSIONS.get(mime.strip().lower(), "jpg")
