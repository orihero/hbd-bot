"""Preflight on a fake asset root (NEW_YEAR_NAME_VIDEO_SPEC §2.5, §7.1). No ffmpeg."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from bayram.namevideo import preflight
from bayram.namevideo.preflight import inspect
from bayram.namevideo.previews import preview_filename


class _Tpl:
    def __init__(self, tid: str, version: str = "v1") -> None:
        self.id, self.version, self.languages, self.takes_photo = tid, version, ("uz", "ru"), False


def _build(
    root: Path, tid: str, *, manifest_version: str = "v1", langs: tuple[str, ...] = ("uz", "ru")
) -> dict[str, Any]:
    (root / "plates" / tid).mkdir(parents=True, exist_ok=True)
    previews_dir = root / "previews"
    previews_dir.mkdir(exist_ok=True)
    files: dict[str, Any] = {}
    for lang in langs:
        master = root / "masters" / tid / manifest_version / lang
        master.mkdir(parents=True, exist_ok=True)
        (master / "hook.mp4").write_bytes(b"m")
        files[lang] = {}
        for ext in ("mp4", "jpg"):
            name = preview_filename(tid, manifest_version, lang, "ab" * 32, ext)
            (previews_dir / name).write_bytes(b"p")
            files[lang][ext] = {"file": name, "sha256": "ab" * 32, "bytes": 1}
    return {
        "version": manifest_version,
        "languages": list(langs),
        "takesPhoto": False,
        "speaksName": True,
        "previews": files,
    }


def _write(root: Path, templates: dict[str, Any]) -> None:
    (root / "previews").mkdir(exist_ok=True)
    body = {"schema": 1, "generatedAt": "2026-12-09T00:00:00Z", "templates": templates}
    (root / "previews" / "PREVIEWS.json").write_text(json.dumps(body))


def _by_id(report: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {item["id"]: item for item in report["templates"]}


def test_reports_offered_missing_master_version_and_non_catalogue(tmp_path: Path) -> None:
    templates = {"qorbobo": _build(tmp_path, "qorbobo"), "qorqiz": _build(tmp_path, "qorqiz")}
    templates["mahalla"] = _build(tmp_path, "mahalla", manifest_version="v1")
    # qorqiz: the ru master was never built
    for path in (tmp_path / "masters" / "qorqiz" / "v1" / "ru").iterdir():
        path.unlink()
    _write(tmp_path, templates)
    engine = {
        "qorbobo": _Tpl("qorbobo"),
        "qorqiz": _Tpl("qorqiz"),
        "mahalla": _Tpl("mahalla", version="v2"),
        "newone": _Tpl("newone"),
    }
    report = _by_id(inspect(tmp_path, engine))
    assert report["qorbobo"]["offered"] is True and report["qorbobo"]["problems"] == []
    assert report["qorbobo"]["languages"] == ["uz", "ru"]
    assert report["qorqiz"]["offered"] is True
    assert report["qorqiz"]["languages"] == ["uz"]
    assert "master missing: ru" in report["qorqiz"]["problems"]
    assert report["mahalla"]["offered"] is False
    assert "manifest version v1 != engine v2" in report["mahalla"]["problems"]
    assert report["newone"]["inCatalogue"] is False
    assert "not in catalogue" in report["newone"]["problems"]
    assert report["newone"]["offered"] is False
    # catalogue templates the engine lacks are reported too, never offered
    assert report["chaqqon"]["offered"] is False


def test_missing_preview_and_missing_root(tmp_path: Path) -> None:
    templates = {"qorbobo": _build(tmp_path, "qorbobo")}
    (tmp_path / "previews" / templates["qorbobo"]["previews"]["ru"]["jpg"]["file"]).unlink()
    _write(tmp_path, templates)
    report = _by_id(inspect(tmp_path, {"qorbobo": _Tpl("qorbobo")}))
    assert "preview missing: ru" in report["qorbobo"]["problems"]
    assert report["qorbobo"]["languages"] == ["uz"]
    nothing = _by_id(inspect(tmp_path / "absent", {"qorbobo": _Tpl("qorbobo")}))
    assert nothing["qorbobo"]["offered"] is False
    assert "PREVIEWS.json missing" in nothing["qorbobo"]["problems"]


def test_bad_json_is_a_problem_not_a_crash(tmp_path: Path) -> None:
    (tmp_path / "previews").mkdir()
    (tmp_path / "previews" / "PREVIEWS.json").write_text("{nope")
    report = _by_id(inspect(tmp_path, {"qorbobo": _Tpl("qorbobo")}))
    assert any("unreadable" in p for p in report["qorbobo"]["problems"])


def test_main_prints_json_and_exits_zero(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(preflight, "_engine_templates", lambda: {"qorbobo": _Tpl("qorbobo")})
    assert preflight.main(["--root", str(tmp_path), "--json"]) == 0
    body = json.loads(capsys.readouterr().out)
    assert {
        "id",
        "engineVersion",
        "manifestVersion",
        "languages",
        "takesPhoto",
        "inCatalogue",
        "offered",
        "problems",
    } <= set(body["templates"][0])
