"""The previews manifest and ``--check`` (NEW_YEAR_NAME_VIDEO_SPEC §2.7, §7.1).

Generation itself needs masters and ffmpeg: it is the ``integration`` test at the bottom (or
the manual run of §7.1). Here the encode step is faked.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

import pytest

from bayram.namevideo import previews
from bayram.namevideo.previews import (
    MANIFEST_NAME,
    MP4_BUDGET_BYTES,
    PREVIEW_FILE_PATTERN,
    TTS_ENV_VARS,
    check,
    generate,
    preview_filename,
    read_manifest,
)


class _Tpl:
    def __init__(self, tid: str, version: str = "v1", languages: tuple[str, ...] = ("uz", "ru")):
        self.id, self.version, self.languages, self.takes_photo = tid, version, languages, True


def _root(tmp_path: Path, ids: tuple[str, ...] = ("qorbobo", "yarim_tun")) -> Path:
    for tid in ids:
        for lang in ("uz", "ru"):
            master = tmp_path / "masters" / tid / "v1" / lang
            master.mkdir(parents=True)
            (master / "hook.mp4").write_bytes(b"m")
        (tmp_path / "plates" / tid).mkdir(parents=True)
    return tmp_path


@pytest.fixture
def fake_build(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str]]:
    built: list[tuple[str, str]] = []
    from bayram.newyear import templates

    monkeypatch.setattr(
        templates,
        "TEMPLATES",
        {"qorbobo": _Tpl("qorbobo"), "yarim_tun": _Tpl("yarim_tun"), "extra": _Tpl("extra")},
    )

    def fake(root: Path, entry: Any, version: str, lang: str, out: Path, ffmpeg: str, sheet: Any):  # type: ignore[no-untyped-def]
        built.append((entry.id, lang))
        names = []
        for ext in ("mp4", "jpg"):
            data = f"{entry.id}{lang}{ext}{len(built)}".encode()
            name = preview_filename(entry.id, version, lang, hashlib.sha256(data).hexdigest(), ext)
            (out / name).write_bytes(data)
            names.append(name)
        return previews._Built(mp4=names[0], jpg=names[1], speaks=entry.id != "yarim_tun")

    monkeypatch.setattr(previews, "_build_one", fake)
    return built


@pytest.mark.parametrize(
    ("duration_ms", "poster_at", "expected"),
    [(16_000, 0.25, 4.0), (16_000, 0.0, 0.0), (16_000, 1.0, 15.9), (0, 0.25, 0.0)],
)
def test_the_gallery_poster_is_a_main_scene_frame_not_the_end_card(
    duration_ms: int, poster_at: float, expected: float
) -> None:
    assert previews.poster_time_s(duration_ms, poster_at) == pytest.approx(expected)


def test_every_catalogue_poster_is_inside_the_video() -> None:
    from bayram.namevideo.catalogue import CATALOGUE

    assert all(0.0 < entry.poster_at < 0.9 for entry in CATALOGUE)


def test_file_name_shape() -> None:
    name = preview_filename("yarim_tun", "v1", "uz", "0123456789abcdef" * 4, "mp4")
    assert name == "yarim_tun-v1-uz-01234567.mp4"
    assert PREVIEW_FILE_PATTERN.fullmatch(name)
    assert PREVIEW_FILE_PATTERN.fullmatch("qorbobo-2024.1-ru-deadbeef.jpg")
    for bad in ("qorbobo-v1-uz-0123.mp4", "qorbobo-v-1-uz-01234567.mp4", "../x-v1-uz-01234567.mp4"):
        assert not PREVIEW_FILE_PATTERN.fullmatch(bad)


def test_generate_writes_the_manifest_schema(
    tmp_path: Path, fake_build: list[tuple[str, str]]
) -> None:
    root = _root(tmp_path)
    assert generate(root, log=lambda _line: None) == 0
    # only catalogue ∩ engine ∩ built masters; "extra" is not in the catalogue
    assert sorted(fake_build) == [
        ("qorbobo", "ru"),
        ("qorbobo", "uz"),
        ("yarim_tun", "ru"),
        ("yarim_tun", "uz"),
    ]
    body = json.loads((root / "previews" / MANIFEST_NAME).read_text())
    assert body["schema"] == 1 and body["generatedAt"].endswith("Z")
    qorbobo = body["templates"]["qorbobo"]
    assert qorbobo["version"] == "v1"
    assert qorbobo["languages"] == ["uz", "ru"]
    assert qorbobo["takesPhoto"] is True
    assert qorbobo["speaksName"] is True
    assert body["templates"]["yarim_tun"]["speaksName"] is False
    item = qorbobo["previews"]["uz"]["mp4"]
    path = root / "previews" / item["file"]
    assert item["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert item["bytes"] == path.stat().st_size
    assert item["file"].startswith("qorbobo-v1-uz-")
    assert check(root) == []


def test_regenerating_one_language_keeps_the_other_and_prunes_old_files(
    tmp_path: Path, fake_build: list[tuple[str, str]]
) -> None:
    root = _root(tmp_path)
    generate(root, log=lambda _line: None)
    before = read_manifest(root / "previews")["templates"]["qorbobo"]["previews"]
    generate(root, template_ids=["qorbobo"], langs=["uz"], log=lambda _line: None)
    after = read_manifest(root / "previews")["templates"]["qorbobo"]["previews"]
    assert after["ru"] == before["ru"]
    assert after["uz"] != before["uz"]
    assert not (root / "previews" / before["uz"]["mp4"]["file"]).exists()
    assert (root / "previews" / before["ru"]["mp4"]["file"]).exists()
    assert check(root) == []


def test_a_missing_master_language_is_skipped(
    tmp_path: Path, fake_build: list[tuple[str, str]]
) -> None:
    root = _root(tmp_path)
    for path in (root / "masters" / "qorbobo" / "v1" / "ru").iterdir():
        path.unlink()
    generate(root, template_ids=["qorbobo"], log=lambda _line: None)
    assert fake_build == [("qorbobo", "uz")]
    assert read_manifest(root / "previews")["templates"]["qorbobo"]["languages"] == ["uz"]


def test_tts_keys_are_dropped_unless_speak(
    tmp_path: Path, fake_build: list[tuple[str, str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in TTS_ENV_VARS:
        monkeypatch.setenv(name, "secret")
    generate(_root(tmp_path), log=lambda _line: None)
    assert not any(name in os.environ for name in TTS_ENV_VARS)


def test_check_detects_drift_missing_and_budget(
    tmp_path: Path, fake_build: list[tuple[str, str]]
) -> None:
    root = _root(tmp_path)
    generate(root, log=lambda _line: None)
    listed = read_manifest(root / "previews")["templates"]
    drifted = root / "previews" / listed["qorbobo"]["previews"]["uz"]["jpg"]["file"]
    drifted.write_bytes(b"changed")
    missing = root / "previews" / listed["yarim_tun"]["previews"]["ru"]["mp4"]["file"]
    missing.unlink()
    big = root / "previews" / listed["qorbobo"]["previews"]["ru"]["mp4"]["file"]
    data = b"x" * (MP4_BUDGET_BYTES + 1)
    big.write_bytes(data)
    body = json.loads((root / "previews" / MANIFEST_NAME).read_text())
    body["templates"]["qorbobo"]["previews"]["ru"]["mp4"]["sha256"] = hashlib.sha256(
        data
    ).hexdigest()
    (root / "previews" / MANIFEST_NAME).write_text(json.dumps(body))
    problems = check(root)
    assert any("does not match its sha256" in p for p in problems)
    assert any("missing" in p and "yarim_tun/ru" in p for p in problems)
    assert any("over the size budget" in p for p in problems)
    assert previews.main(["--root", str(root), "--check"]) == 1


def test_check_without_a_manifest(tmp_path: Path) -> None:
    assert check(tmp_path) == [f"{MANIFEST_NAME} missing"]


@pytest.mark.integration
def test_generation_against_real_masters(tmp_path: Path) -> None:  # pragma: no cover - manual
    root = os.environ.get("BAYRAM_NAMEVIDEO_ROOT")
    if not root:
        pytest.skip("set BAYRAM_NAMEVIDEO_ROOT to a built asset root")
    assert check(Path(root)) == []
