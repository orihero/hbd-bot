"""The real encode path (NEW_YEAR_CARDS_SPEC §2.4, §7.1). INTEGRATION: needs ffmpeg + libx264.

Run by hand, once, on a machine with libx264 (it touches no database):

    .venv/bin/python -m pytest -m integration -k render_encode tests/test_cards
"""

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest
from PIL import Image

from bayram.cards import render
from bayram.cards.render_spec import CardSpec, encode_spec

pytestmark = pytest.mark.integration

RECIPIENT = "Gʻayrat Abdurahmonov aka"  # 24 code points
SENDER = "Dilnoza va Bobur"
assert len(RECIPIENT) == 24


def _ffmpeg() -> str:
    binary = shutil.which("ffmpeg")
    if binary is None:
        pytest.skip("no ffmpeg on PATH")
    encoders = subprocess.run(
        [binary, "-hide_banner", "-encoders"], capture_output=True, text=True, check=False
    ).stdout
    if "libx264" not in encoders:
        pytest.skip("ffmpeg has no libx264")
    return binary


def _probe(path: Path) -> list[dict[str, object]]:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(path)],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    streams: list[dict[str, object]] = json.loads(out)["streams"]
    return streams


@pytest.mark.parametrize("style_id", ["s05", "s16", "s29"])
def test_render_encode_full_size(style_id: str, tmp_path: Path) -> None:
    spec = CardSpec(style_id, "uz_latn", RECIPIENT, SENDER, False, _ffmpeg())
    paths = render.render(spec, tmp_path)
    streams = _probe(paths.mp4)
    assert [s["codec_type"] for s in streams] == ["video"]  # no audio stream
    video = streams[0]
    assert (video["codec_name"], video["pix_fmt"]) == ("h264", "yuv420p")
    assert (video["width"], video["height"]) == (1080, 1350)
    with Image.open(paths.jpg) as still:
        assert still.size == (1080, 1350)
    assert paths.gif is None
    assert paths.mp4.stat().st_size <= 8 * 1024 * 1024


def test_render_encode_preview_size(tmp_path: Path) -> None:
    spec = CardSpec("s05", "uz_latn", "Shahzoda", None, False, _ffmpeg())
    paths = render.render(spec, tmp_path, crf=28, preset="slow", out_size=(540, 675))
    video = _probe(paths.mp4)[0]
    # yuv420p needs even dimensions: the MP4 drops the odd last row; the JPG keeps it.
    assert (video["width"], video["height"]) == (540, 674)
    with Image.open(paths.jpg) as still:
        assert still.size == (540, 675)


def test_render_encode_gif_and_its_cap(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    spec = CardSpec("s29", "uz_latn", RECIPIENT, SENDER, True, _ffmpeg())
    paths = render.render(spec, tmp_path / "a")
    assert paths.gif is not None
    with Image.open(paths.gif) as gif:
        assert gif.size[0] == 540
    monkeypatch.setattr(render, "GIF_MAX_BYTES", 1024)
    dropped = render.render(spec, tmp_path / "b")
    assert dropped.gif is None
    assert not (tmp_path / "b" / "card.gif").exists()
    assert dropped.mp4.is_file()


def test_render_encode_killing_the_group_leaves_no_ffmpeg(tmp_path: Path) -> None:
    spec_file = tmp_path / "spec.json"
    spec_file.write_text(
        encode_spec(CardSpec("s03", "uz_latn", RECIPIENT, SENDER, True, _ffmpeg())),
        encoding="utf-8",
    )
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "bayram.cards.render",
            "--spec",
            str(spec_file),
            "--out",
            str(tmp_path / "out"),
        ],
        start_new_session=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        members = subprocess.run(
            ["pgrep", "-g", str(proc.pid)], capture_output=True, text=True, check=False
        ).stdout.split()
        if len(members) >= 2:  # the child and its ffmpeg
            break
        time.sleep(0.05)
    os.killpg(proc.pid, signal.SIGKILL)
    proc.wait(timeout=10)
    time.sleep(0.3)
    left = subprocess.run(
        ["pgrep", "-g", str(proc.pid)], capture_output=True, text=True, check=False
    ).stdout.split()
    assert left == []
