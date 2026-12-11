"""The engine copy is never edited on this branch (NEW_YEAR_NAME_VIDEO_SPEC §2.2).

``src/bayram/newyear/**`` and ``tests/test_newyear/**`` are byte-exact copies of the
``feat/new-year`` commit recorded in ``ENGINE_PIN.json``, so merging that branch later is
conflict-free. The only sanctioned change is a re-sync: rerun the §2.2 copy procedure against
the new ``feat/new-year`` head and rewrite ``ENGINE_PIN.json``. Hashes are git blob ids,
computed here without calling git.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PIN = Path(__file__).with_name("ENGINE_PIN.json")
ENGINE_DIRS = ("src/bayram/newyear", "tests/test_newyear")


def _blob_sha1(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data, usedforsecurity=False).hexdigest()


def _pin() -> dict[str, str]:
    body = json.loads(PIN.read_text(encoding="utf-8"))
    assert len(body["commit"]) == 40
    files: dict[str, str] = body["files"]
    return files


def test_every_pinned_engine_file_is_byte_identical() -> None:
    changed = [
        path
        for path, blob in _pin().items()
        if not (REPO / path).is_file() or _blob_sha1((REPO / path).read_bytes()) != blob
    ]
    assert not changed, f"engine files edited or missing (re-sync instead, §2.2): {changed}"


def test_no_extra_file_in_the_engine() -> None:
    pinned = set(_pin())
    present = {
        path.relative_to(REPO).as_posix()
        for directory in ENGINE_DIRS
        for path in (REPO / directory).rglob("*")
        if path.is_file() and "__pycache__" not in path.parts
    }
    assert present - pinned == set(), "files added under the engine (re-sync instead, §2.2)"


def test_pin_covers_the_engine_and_its_tests() -> None:
    pinned = set(_pin())
    assert "src/bayram/newyear/render.py" in pinned
    assert "tests/test_newyear/test_newyear.py" in pinned
    assert all(path.startswith(ENGINE_DIRS) for path in pinned)
