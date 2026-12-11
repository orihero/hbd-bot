"""The committed previews match their manifest and budget (NEW_YEAR_CARDS_SPEC §2.7, §7.1).

Runs ``python -m bayram.cards.previews --check``, which hashes and never encodes. A drift
means somebody changed a recipe without regenerating (``python -m bayram.cards.previews``)
or bumping ``PREVIEW_VERSION``.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

from bayram.cards import previews
from bayram.cards.catalogue import CATALOGUE, preview_filename


def test_the_check_cli_passes() -> None:
    completed = subprocess.run(
        [sys.executable, "-m", "bayram.cards.previews", "--check"],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert "previews: OK" in completed.stdout


def test_every_style_has_both_files_within_budget() -> None:
    root = previews.previews_dir()
    total = 0
    for card in CATALOGUE:
        mp4 = root / preview_filename(card.id, "mp4")
        jpg = root / preview_filename(card.id, "jpg")
        assert jpg.is_file(), card.id
        assert mp4.stat().st_size <= previews.MP4_BUDGET_BYTES, card.id
        total += mp4.stat().st_size
    assert total <= previews.TOTAL_MP4_BUDGET_BYTES


def test_check_does_not_import_the_renderer() -> None:
    probe = (
        "import sys, json; from bayram.cards import previews; previews.check(); "
        "print(json.dumps(sorted(m for m in sys.modules if m.split('.')[0] in ('PIL','numpy'))))"
    )
    out = subprocess.run(
        [sys.executable, "-c", probe], capture_output=True, text=True, check=True, timeout=60
    ).stdout
    assert json.loads(out) == []


def _copy(tmp_path: Path) -> Path:
    root = tmp_path / "previews"
    shutil.copytree(previews.previews_dir(), root)
    return root


def test_check_catches_a_changed_file(tmp_path: Path) -> None:
    root = _copy(tmp_path)
    target = root / preview_filename(CATALOGUE[0].id, "jpg")
    target.write_bytes(target.read_bytes() + b"\0")
    assert any("does not match" in p for p in previews.check(root))


def test_check_catches_a_missing_and_a_stray_file(tmp_path: Path) -> None:
    root = _copy(tmp_path)
    (root / preview_filename(CATALOGUE[0].id, "mp4")).unlink()
    (root / "s12-v1.mp4").write_bytes(b"x")
    problems = previews.check(root)
    assert any("is missing" in p for p in problems)
    assert any("s12-v1.mp4" in p for p in problems)


def test_check_catches_an_mp4_over_budget(tmp_path: Path) -> None:
    root = _copy(tmp_path)
    name = preview_filename(CATALOGUE[0].id, "mp4")
    (root / name).write_bytes(b"\0" * (previews.MP4_BUDGET_BYTES + 1))
    document = json.loads((root / previews.MANIFEST_NAME).read_text(encoding="utf-8"))
    for entry in document["files"]:
        if entry["file"] == name:
            entry.update(previews._entry(root / name))
    (root / previews.MANIFEST_NAME).write_text(json.dumps(document), encoding="utf-8")
    assert any("over" in p for p in previews.check(root))
