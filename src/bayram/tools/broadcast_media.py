"""``python -m bayram.tools.broadcast_media put <file>`` — a campaign's image or video, stored.

A broadcast body names its attachment by an object-store KEY (``BROADCAST_SPEC §2.4``), and
until this tool the only way to make such a key exist was to copy a file onto the host by hand
and guess the path. The panel cannot do it: the admin service runs with the archive mounted
read-only, by design, and an upload route there would mean widening that sandbox. So the file
goes in from the host, as the worker's own user, into the worker's own archive — the store the
send job reads — and this prints the key to paste into the wizard.

**Run it in the worker's working directory.** The storage root is ``<data root>/archive`` and
the data root defaults to ``./var``, the same expression the worker's container uses when it is
started without one; ``--data-root`` overrides it. A file written under any other root is a key
the panel will refuse as "names no stored file" and the worker would fail as unreadable.

**What it refuses, and why each is a refusal rather than a warning:**

* an extension other than ``.jpg``/``.jpeg``/``.png``/``.mp4`` — a ``.mov`` reaches the customer
  as a file attachment, not a playable video, and is never cached, so every recipient would pay
  the upload;
* a file over Telegram's ceiling for its kind — 10 MB for a photo, 50 MB for a bot's video
  upload — which Telegram would refuse for every recipient alike;
* an ``.mp4`` that is not an ISO media file (no ``ftyp`` box at offset 4) — a renamed file;
* an existing key. **Never overwrite:** a campaign that already cached Telegram's ``file_id``
  for that key would keep sending the OLD file while the panel shows the new one.

**What it only warns about**, because Telegram still accepts the file: an ``.mp4`` with no audio
track (Telegram may return it as an ``animation``: recipients then get a silent GIF-style clip
and its id is not persisted as a video, so every send chunk uploads it once more — the test
send reports this) and one whose ``moov`` box is
after its media data (no fast start; ``supports_streaming`` then has nothing to stream from).
Both are fixed with ``ffmpeg``, and the warning prints the command.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import struct
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Final
from uuid import uuid4

from bayram.contracts import is_err
from bayram.db.models.broadcast_body import MEDIA_STORAGE_KEY_LENGTH, TELEGRAM_BOT_UPLOAD_BYTES
from bayram.errors import NotFoundError
from bayram.logging import configure_logging
from bayram.storage import LocalFileStorage

__all__ = [
    "main",
    "put",
    "Upload",
    "Stored",
    "RefusedError",
    "mint_key",
    "inspect_mp4",
    "Mp4Facts",
    "EXIT_OK",
    "EXIT_REFUSED",
    "EXIT_FAILED",
    "PHOTO_MAX_BYTES",
]

EXIT_OK: Final[int] = 0
EXIT_REFUSED: Final[int] = 1
EXIT_FAILED: Final[int] = 2

#: Telegram's ceiling on a photo sent by a bot.
PHOTO_MAX_BYTES: Final[int] = 10 * 1024 * 1024
#: The worker's data root when it is started without one —
#: ``bayram.runtime.container.build_container``'s ``Path.cwd() / "var"``. Restated rather than
#: imported, like ``ARCHIVE_DIRNAME`` below: importing the runtime container would load every
#: vendor adapter to write one file.
_DEFAULT_DATA_DIRNAME: Final[str] = "var"
_ARCHIVE_DIRNAME: Final[str] = "archive"
#: Where minted keys live, under a year and month so a directory listing on the host is
#: readable when somebody has to find last December's promo.
_KEY_PREFIX: Final[str] = "broadcasts"
_CONTENT_TYPES: Final[dict[str, str]] = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".mp4": "video/mp4",
}
_VIDEO_EXTENSION: Final[str] = ".mp4"
#: ``admin.schemas.broadcasts._KEY_ALLOWED``, restated: this tool must not import the panel's
#: request schema, and a test pins that every key it mints passes the panel's validator.
_KEY_ALLOWED: Final[frozenset[str]] = frozenset(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-/"
)
_FASTSTART_FIX: Final[str] = "ffmpeg -i IN.mp4 -c copy -movflags +faststart OUT.mp4"


class RefusedError(Exception):
    """A refusal the operator can act on. The message is a sentence, never a traceback."""


@dataclass(frozen=True, slots=True)
class Upload:
    """One ``put``: the local file, an optional chosen key, and the data root."""

    source: Path
    data_root: Path
    key: str | None = None


@dataclass(frozen=True, slots=True)
class Mp4Facts:
    """What the box walk learned about an ``.mp4``. ``None`` when the box was not found."""

    is_iso_media: bool
    has_audio: bool
    is_faststart: bool | None


@dataclass(frozen=True, slots=True)
class Stored:
    """What was written: the key to paste, and enough to recognise the file again."""

    key: str
    size_bytes: int
    sha256: str
    warnings: tuple[str, ...]


def mint_key(extension: str, *, now: datetime) -> str:
    """``broadcasts/YYYY/MM/<random>.<ext>`` — unguessable, and never one that exists already."""
    return f"{_KEY_PREFIX}/{now:%Y}/{now:%m}/{uuid4().hex}{extension}"


def _is_storage_key(raw: str) -> bool:
    if not raw or len(raw) > MEDIA_STORAGE_KEY_LENGTH or raw.startswith("/") or raw.endswith("/"):
        return False
    return all(
        segment and segment != ".." and set(segment) <= _KEY_ALLOWED for segment in raw.split("/")
    )


def inspect_mp4(data: bytes) -> Mp4Facts:
    """Walk the top-level ISO boxes: is it one, is ``moov`` before ``mdat``, is there sound.

    Enough parsing to answer three questions and no more — no dependency, and no ``ffprobe`` on
    a host that may not have one. A sound track is a ``hdlr`` box whose handler type is
    ``soun``; it lives inside ``moov``, so only that box's bytes are searched.
    """
    if len(data) < 8 or data[4:8] != b"ftyp":
        return Mp4Facts(is_iso_media=False, has_audio=False, is_faststart=None)
    offset = 0
    order: list[bytes] = []
    moov = b""
    while offset + 8 <= len(data):
        size, kind = struct.unpack(">I4s", data[offset : offset + 8])
        header = 8
        if size == 1:
            if offset + 16 > len(data):
                break
            size = struct.unpack(">Q", data[offset + 8 : offset + 16])[0]
            header = 16
        elif size == 0:
            size = len(data) - offset
        if size < header:
            break
        if kind in (b"moov", b"mdat"):
            order.append(kind)
        if kind == b"moov":
            moov = data[offset : offset + size]
        offset += size
    faststart: bool | None = None
    if b"moov" in order and b"mdat" in order:
        faststart = order.index(b"moov") < order.index(b"mdat")
    has_audio = False
    search = 0
    while (at := moov.find(b"hdlr", search)) != -1:
        if moov[at + 12 : at + 16] == b"soun":
            has_audio = True
            break
        search = at + 4
    return Mp4Facts(is_iso_media=True, has_audio=has_audio, is_faststart=faststart)


def _checked(upload: Upload, data: bytes) -> tuple[str, str, tuple[str, ...]]:
    """The key, the content type and any warnings — or a :class:`RefusedError`."""
    extension = upload.source.suffix.lower()
    content_type = _CONTENT_TYPES.get(extension)
    if content_type is None:
        raise RefusedError(
            f"{upload.source.name}: only .jpg, .jpeg, .png and .mp4 can be broadcast "
            "(a .mov arrives as a file, not a video — convert it with ffmpeg first)"
        )
    is_video = extension == _VIDEO_EXTENSION
    ceiling = TELEGRAM_BOT_UPLOAD_BYTES if is_video else PHOTO_MAX_BYTES
    if len(data) > ceiling:
        raise RefusedError(
            f"{upload.source.name} is {len(data):,} bytes; Telegram accepts at most "
            f"{ceiling:,} for a {'video' if is_video else 'photo'} sent by a bot"
        )
    if not data:
        raise RefusedError(f"{upload.source.name} is empty")
    warnings: list[str] = []
    if is_video:
        facts = inspect_mp4(data)
        if not facts.is_iso_media:
            raise RefusedError(f"{upload.source.name} is not an MP4 file (no 'ftyp' box)")
        if not facts.has_audio:
            warnings.append(
                "WARNING: the video has no audio track; Telegram may treat it as an animation "
                "and the send would upload it once per chunk instead of once. Add a silent "
                "track or run a test send and check the detail screen says the video is cached."
            )
        if facts.is_faststart is False:
            warnings.append(
                "WARNING: the video is not fast-start (moov after mdat), so it cannot stream "
                f"before it has fully downloaded. Fix: {_FASTSTART_FIX}"
            )
    key = upload.key if upload.key is not None else mint_key(extension, now=datetime.now(UTC))
    if not _is_storage_key(key):
        raise RefusedError(f"{key!r} is not a storage key (ASCII segments, no '..', no '/' ends)")
    endings = (".jpg", ".jpeg") if content_type == "image/jpeg" else (extension,)
    if not key.lower().endswith(endings):
        raise RefusedError(f"the key {key!r} must end in the file's own extension {extension}")
    return key, content_type, tuple(warnings)


async def put(upload: Upload) -> Stored:
    """Write one file into ``<data root>/archive`` under a fresh key. Never overwrites."""
    try:
        if upload.source.stat().st_size > TELEGRAM_BOT_UPLOAD_BYTES:
            # Refused before reading: no reason to pull a 2 GB recording into memory to say no.
            raise RefusedError(
                f"{upload.source.name} is {upload.source.stat().st_size:,} bytes; Telegram "
                f"accepts at most {TELEGRAM_BOT_UPLOAD_BYTES:,} for a file sent by a bot"
            )
        data = upload.source.read_bytes()
    except OSError as exc:
        raise RefusedError(f"cannot read {upload.source}: {exc.strerror or exc}") from exc
    key, content_type, warnings = _checked(upload, data)
    storage = LocalFileStorage(upload.data_root / _ARCHIVE_DIRNAME)
    existing = await storage.size(key)
    if not is_err(existing):
        raise RefusedError(
            f"{key!r} already exists ({existing.value:,} bytes); a campaign may have cached "
            "Telegram's id for it, so it is never overwritten — choose another key"
        )
    if not isinstance(existing.error, NotFoundError):
        raise RefusedError(f"cannot check {key!r}: {existing.error.operator_message}")
    stored = await storage.put(key, data, content_type=content_type)
    if is_err(stored):
        raise RefusedError(f"cannot write {key!r}: {stored.error.operator_message}")
    return Stored(
        key=stored.value.key,
        size_bytes=stored.value.size_bytes,
        sha256=hashlib.sha256(data).hexdigest(),
        warnings=warnings,
    )


def _parse(argv: Sequence[str]) -> Upload:
    parser = argparse.ArgumentParser(
        prog="python -m bayram.tools.broadcast_media",
        description="Put a broadcast image or video into the worker's object store.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    put_parser = commands.add_parser("put", help="store one file and print its key")
    put_parser.add_argument("source", type=Path, help="the local .jpg/.jpeg/.png/.mp4")
    put_parser.add_argument("--key", default=None, help="the key to store under (minted if not)")
    put_parser.add_argument(
        "--data-root",
        type=Path,
        default=None,
        help="the worker's data root (default: ./var, as the worker resolves it)",
    )
    args = parser.parse_args(list(argv))
    data_root = args.data_root or Path.cwd() / _DEFAULT_DATA_DIRNAME
    return Upload(source=args.source, data_root=data_root.resolve(), key=args.key)


def main(argv: Sequence[str] | None = None) -> int:
    """Console entry point. Returns an exit code and never raises."""
    configure_logging()
    upload = _parse(sys.argv[1:] if argv is None else argv)
    try:
        stored = asyncio.run(put(upload))
    except RefusedError as exc:
        print(str(exc))
        return EXIT_REFUSED
    except OSError as exc:
        print(f"cannot write into {upload.data_root}: {exc}")
        return EXIT_FAILED
    for warning in stored.warnings:
        print(warning)
    print(f"key:    {stored.key}")
    print(f"size:   {stored.size_bytes:,} bytes")
    print(f"sha256: {stored.sha256}")
    return EXIT_OK


if __name__ == "__main__":  # pragma: no cover - process entry point
    raise SystemExit(main())
