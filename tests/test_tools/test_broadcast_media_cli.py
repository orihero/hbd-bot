"""``python -m bayram.tools.broadcast_media put`` — the operator's one way to store a campaign file.

What is asserted is what the panel and the worker later depend on (BROADCAST_SPEC §2.4): the
key it prints is one the panel's own validator accepts, the bytes under it are the bytes that
were given, and a key that already exists is never overwritten — a campaign that cached
Telegram's id for it would otherwise keep sending the old file. The refusals are each a
campaign that would have failed for every recipient: a ``.mov``, a file past Telegram's bot
upload ceiling, and an ``.mp4`` that is not one.
"""

from __future__ import annotations

import struct
from pathlib import Path
from typing import Final

import pytest

from bayram.admin.schemas.broadcasts import BroadcastBodyInput
from bayram.db.models.broadcast_body import TELEGRAM_BOT_UPLOAD_BYTES
from bayram.tools.broadcast_media import (
    EXIT_OK,
    EXIT_REFUSED,
    PHOTO_MAX_BYTES,
    inspect_mp4,
    main,
)

_ARCHIVE: Final[str] = "archive"


def _box(kind: bytes, payload: bytes = b"") -> bytes:
    return struct.pack(">I4s", 8 + len(payload), kind) + payload


def _hdlr(handler: bytes) -> bytes:
    # version/flags, pre_defined, handler_type, reserved x3, empty name.
    return _box(b"hdlr", b"\x00" * 8 + handler + b"\x00" * 12 + b"\x00")


def _mp4(*, audio: bool = True, faststart: bool = True) -> bytes:
    """A structurally honest MP4 skeleton: ``ftyp``, ``moov`` with handlers, ``mdat``."""
    handlers = _hdlr(b"vide") + (_hdlr(b"soun") if audio else b"")
    moov = _box(b"moov", _box(b"trak", _box(b"mdia", handlers)))
    mdat = _box(b"mdat", b"\x11" * 512)
    ftyp = _box(b"ftyp", b"isom\x00\x00\x02\x00isomiso2mp41")
    return ftyp + (moov + mdat if faststart else mdat + moov)


def _write(tmp_path: Path, name: str, data: bytes) -> Path:
    path = tmp_path / "in" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def _key_from(output: str) -> str:
    [line] = [line for line in output.splitlines() if line.startswith("key:")]
    return line.split(":", 1)[1].strip()


def test_a_video_is_stored_under_a_minted_key_the_panel_accepts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Arrange
    data = _mp4()
    source = _write(tmp_path, "promo.mp4", data)
    root = tmp_path / "var"

    # Act
    code = main(["put", str(source), "--data-root", str(root)])
    output = capsys.readouterr().out

    # Assert
    assert code == EXIT_OK
    key = _key_from(output)
    assert key.startswith("broadcasts/")
    assert key.endswith(".mp4")
    assert (root / _ARCHIVE / key).read_bytes() == data
    assert "WARNING" not in output
    body = BroadcastBodyInput.model_validate(
        {"language": "ru", "text": "Salom!", "videoStorageKey": key}
    )
    assert body.video_storage_key == key


def test_an_image_is_stored_under_a_minted_key_the_panel_accepts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = _write(tmp_path, "poster.JPG", b"\xff\xd8\xff\xe0jpeg")

    code = main(["put", str(source), "--data-root", str(tmp_path / "var")])
    key = _key_from(capsys.readouterr().out)

    assert code == EXIT_OK
    assert key.endswith(".jpg")
    body = BroadcastBodyInput.model_validate(
        {"language": "ru", "text": "Salom!", "mediaStorageKey": key}
    )
    assert body.media_storage_key == key


def test_an_existing_key_is_never_overwritten(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Arrange
    root = tmp_path / "var"
    key = "broadcasts/2026/12/promo.mp4"
    first = _write(tmp_path, "first.mp4", _mp4())
    second = _write(tmp_path, "second.mp4", _mp4(audio=False))
    assert main(["put", str(first), "--key", key, "--data-root", str(root)]) == EXIT_OK

    # Act
    code = main(["put", str(second), "--key", key, "--data-root", str(root)])

    # Assert
    assert code == EXIT_REFUSED
    assert "already exists" in capsys.readouterr().out
    assert (root / _ARCHIVE / key).read_bytes() == first.read_bytes()


@pytest.mark.parametrize(
    ("name", "data", "expected"),
    [
        pytest.param("promo.mov", b"\x00\x00\x00\x14ftypqt  ", "only .jpg", id="a-mov"),
        pytest.param("promo.mp4", b"not a video at all", "not an MP4", id="a-renamed-file"),
        pytest.param("promo.mp4", b"", "is empty", id="an-empty-file"),
        pytest.param(
            "poster.png", b"\x89PNG" + b"\x00" * PHOTO_MAX_BYTES, "at most", id="a-huge-photo"
        ),
    ],
)
def test_a_file_telegram_would_refuse_is_refused_here(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], name: str, data: bytes, expected: str
) -> None:
    source = _write(tmp_path, name, data)

    code = main(["put", str(source), "--data-root", str(tmp_path / "var")])

    assert code == EXIT_REFUSED
    assert expected in capsys.readouterr().out
    assert not (tmp_path / "var" / _ARCHIVE).exists() or not any(
        path.is_file() for path in (tmp_path / "var" / _ARCHIVE).rglob("*")
    )


def test_a_video_over_the_bot_upload_ceiling_is_refused_before_it_is_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Arrange — a sparse file: the size is real, the bytes are not.
    source = tmp_path / "in" / "huge.mp4"
    source.parent.mkdir()
    with source.open("wb") as handle:
        handle.truncate(TELEGRAM_BOT_UPLOAD_BYTES + 1)

    # Act
    code = main(["put", str(source), "--data-root", str(tmp_path / "var")])

    # Assert
    assert code == EXIT_REFUSED
    assert "at most" in capsys.readouterr().out


@pytest.mark.parametrize(
    "key",
    [
        pytest.param("../escape.mp4", id="traversal"),
        pytest.param("/abs/promo.mp4", id="absolute"),
        pytest.param("broadcasts/promo.jpg", id="the-wrong-extension"),
    ],
)
def test_a_chosen_key_that_is_not_a_storage_key_for_this_file_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], key: str
) -> None:
    source = _write(tmp_path, "promo.mp4", _mp4())

    code = main(["put", str(source), "--key", key, "--data-root", str(tmp_path / "var")])

    assert code == EXIT_REFUSED
    assert capsys.readouterr().out.strip()


def test_a_silent_or_slow_start_video_is_stored_with_a_warning(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = _write(tmp_path, "silent.mp4", _mp4(audio=False, faststart=False))

    code = main(["put", str(source), "--data-root", str(tmp_path / "var")])
    output = capsys.readouterr().out

    assert code == EXIT_OK
    assert "no audio track" in output
    assert "faststart" in output


def test_the_box_walk_reads_the_three_facts() -> None:
    assert inspect_mp4(_mp4()).has_audio is True
    assert inspect_mp4(_mp4()).is_faststart is True
    assert inspect_mp4(_mp4(audio=False)).has_audio is False
    assert inspect_mp4(_mp4(faststart=False)).is_faststart is False
    assert inspect_mp4(b"garbage").is_iso_media is False
