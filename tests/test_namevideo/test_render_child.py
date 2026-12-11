"""The name-video render child, with the engine faked (NEW_YEAR_NAME_VIDEO_SPEC §2.10, §7.1).

``render_video`` imports the engine at call time and calls ``bayram.newyear.render.render``
through the module, so monkeypatching that attribute replaces the engine for one test. Nothing
under ``src/bayram/newyear/`` is touched on disk (the last test re-checks the pin).
"""

from __future__ import annotations

import sys
import types
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from bayram.namevideo import render_child
from bayram.namevideo.render_child import install_tts_observer, main
from bayram.namevideo.render_spec import (
    EXIT_FAILED,
    EXIT_OK,
    RESULT_FILE_NAME,
    VideoSpec,
    decode_result,
    encode_spec,
    parse_failure_line,
)
from bayram.newyear import render as engine
from bayram.newyear import tts as engine_tts
from bayram.newyear.photo import PhotoRefused
from tests.test_namevideo import test_engine_pristine

CANARY = "Zzcanaryname"


@dataclass(frozen=True)
class _FakeTemplate:
    id: str = "qorbobo"
    version: str = "v1"
    languages: tuple[str, ...] = ("uz", "ru")
    takes_photo: bool = True


@pytest.fixture(autouse=True)
def _child_env(monkeypatch: pytest.MonkeyPatch) -> None:
    # never renice or rlimit the test process; keep the real excepthook
    monkeypatch.setattr(render_child, "_harden_process", lambda: None)
    monkeypatch.setattr(sys, "excepthook", sys.excepthook)
    from bayram.newyear import templates

    monkeypatch.setitem(templates.TEMPLATES, "qorbobo", _FakeTemplate())


def _write_spec(tmp_path: Path, **overrides: Any) -> tuple[Path, Path]:
    fields: dict[str, Any] = {
        "template_id": "qorbobo",
        "template_version": "v1",
        "lang": "uz",
        "name": CANARY,
        "photo_file": None,
        "cta_position": "bottom",
        "cta_locale": "uz_latn",
        "ffmpeg_binary": "ffmpeg",
        "root": str(tmp_path / "root"),
    }
    fields.update(overrides)
    spec = tmp_path / "job" / "spec.json"
    spec.parent.mkdir(parents=True, exist_ok=True)
    spec.write_text(encode_spec(VideoSpec(**fields)), encoding="utf-8")
    return spec, tmp_path / "job" / "out"


def _run(spec: Path, out: Path, capsys: pytest.CaptureFixture[str]) -> tuple[int, str]:
    code = main(["--spec", str(spec), "--out", str(out)])
    captured = capsys.readouterr()
    assert CANARY not in captured.err
    assert CANARY not in captured.out
    return code, captured.err


def _fake_success(monkeypatch: pytest.MonkeyPatch, *, display: str = CANARY) -> list[Any]:
    calls: list[Any] = []

    def fake_render(root: Path, tid: str, lang: str, raw: str, out: Path, *, photo: Any = None):  # type: ignore[no-untyped-def]
        calls.append((tid, lang, raw, photo))
        engine_tts.speak_name(raw, None, root)  # type: ignore[arg-type]
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"raw")
        return engine.Rendered(
            path=out, display=display, key=None if photo else "k", photo_used=bool(photo)
        )

    def fake_band(src: Path, out: Path, **_kw: Any) -> None:
        out.write_bytes(src.read_bytes() + b"+band")

    def fake_probe(video: Path, ffmpeg: str) -> tuple[int, int, int]:
        return 30_000, 720, 1280

    def fake_stills(video: Path, out_dir: Path, **_kw: Any) -> None:
        (out_dir / "poster.jpg").write_bytes(b"p")
        (out_dir / "thumb.jpg").write_bytes(b"t")

    monkeypatch.setattr(engine, "render", fake_render)
    monkeypatch.setattr("bayram.cta.overlay.apply_band", fake_band)
    monkeypatch.setattr(render_child, "probe_video", fake_probe)
    monkeypatch.setattr(render_child, "write_stills", fake_stills)
    return calls


def test_success_writes_result_and_counts_tts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _fake_success(monkeypatch)
    monkeypatch.setattr(engine_tts, "speak_name", lambda *a, **k: Path("/x.wav"))
    spec, out = _write_spec(tmp_path)
    code, err = _run(spec, out, capsys)
    assert (code, err) == (EXIT_OK, "")
    result = decode_result((out / RESULT_FILE_NAME).read_text())
    assert result.tts_probe and result.tts_calls == 1 and result.tts_fallbacks == 0
    assert result.display_matches and not result.photo_used
    assert (result.duration_ms, result.width, result.height) == (30_000, 720, 1280)
    assert (out / "video.mp4").read_bytes() == b"raw+band"
    assert not (out / "raw.mp4").exists()
    # the observer is removed afterwards
    assert engine_tts.speak_name(CANARY, None, tmp_path) == Path("/x.wav")  # type: ignore[arg-type]


def test_a_fallback_is_counted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _fake_success(monkeypatch)
    monkeypatch.setattr(engine_tts, "speak_name", lambda *a, **k: None)
    spec, out = _write_spec(tmp_path)
    assert _run(spec, out, capsys)[0] == EXIT_OK
    result = decode_result((out / RESULT_FILE_NAME).read_text())
    assert (result.tts_calls, result.tts_fallbacks) == (1, 1)


def test_display_mismatch_is_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _fake_success(monkeypatch, display="Other")
    monkeypatch.setattr(engine_tts, "speak_name", lambda *a, **k: Path("/x.wav"))
    spec, out = _write_spec(tmp_path)
    assert _run(spec, out, capsys)[0] == EXIT_OK
    assert decode_result((out / RESULT_FILE_NAME).read_text()).display_matches is False


def test_photo_is_passed_as_a_file_in_the_spec_dir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    calls = _fake_success(monkeypatch)
    monkeypatch.setattr(engine_tts, "speak_name", lambda *a, **k: Path("/x.wav"))
    spec, out = _write_spec(tmp_path, photo_file="photo.jpg")
    assert _run(spec, out, capsys)[0] == EXIT_OK
    assert calls[0][3] == spec.parent / "photo.jpg"
    assert decode_result((out / RESULT_FILE_NAME).read_text()).photo_used is True


@pytest.mark.parametrize(
    ("exc", "line"),
    [
        (engine.NameRefused("too_long_for_template", CANARY), "refused name too_long_for_template"),
        (engine.NameRefused("Bad Reason", CANARY), "refused name invalid"),
        (PhotoRefused("not_an_image"), "refused photo not_an_image"),
    ],
)
def test_refusals_write_exactly_the_refused_line(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    exc: Exception,
    line: str,
) -> None:
    def fake_render(*_a: Any, **_k: Any) -> None:
        raise exc

    monkeypatch.setattr(engine, "render", fake_render)
    spec, out = _write_spec(tmp_path)
    code, err = _run(spec, out, capsys)
    assert code == EXIT_FAILED
    assert err == line + "\n"
    parsed = parse_failure_line(err)
    assert parsed is not None and parsed.refusal is not None


@pytest.mark.parametrize(
    "overrides", [{"template_version": "v2"}, {"lang": "en"}, {"template_id": "nosuch"}]
)
def test_version_mismatch_is_stage_version(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    overrides: dict[str, str],
) -> None:
    calls = _fake_success(monkeypatch)
    spec, out = _write_spec(tmp_path, **overrides)
    code, err = _run(spec, out, capsys)
    assert code == EXIT_FAILED
    parsed = parse_failure_line(err)
    assert parsed is not None
    assert (parsed.stage, parsed.detail) == ("version", "VersionMismatchError")
    assert calls == []


def test_any_other_exception_is_one_line_without_the_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fake_render(*_a: Any, **_k: Any) -> None:
        raise RuntimeError(f"ffmpeg said {CANARY}")

    monkeypatch.setattr(engine, "render", fake_render)
    spec, out = _write_spec(tmp_path)
    code, err = _run(spec, out, capsys)
    assert code == EXIT_FAILED
    assert err == "render qorbobo RuntimeError\n"


def test_a_band_failure_is_stage_cta(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from bayram.cta.overlay import OverlayError

    _fake_success(monkeypatch)
    monkeypatch.setattr(engine_tts, "speak_name", lambda *a, **k: Path("/x.wav"))

    def broken_band(*_a: Any, **_k: Any) -> None:
        raise OverlayError("ffmpeg exited 1")

    monkeypatch.setattr("bayram.cta.overlay.apply_band", broken_band)
    spec, out = _write_spec(tmp_path)
    code, err = _run(spec, out, capsys)
    assert (code, err) == (EXIT_FAILED, "cta qorbobo OverlayError\n")


def test_bad_argv_and_bad_spec(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--spec"]) == EXIT_FAILED
    assert capsys.readouterr().err == "args - ValueError\n"
    bad = tmp_path / "spec.json"
    bad.write_text("{}", encoding="utf-8")
    assert main(["--spec", str(bad), "--out", str(tmp_path / "o")]) == EXIT_FAILED
    assert capsys.readouterr().err == "spec - ValueError\n"


def test_observer_on_a_module_without_speak_name() -> None:
    module = types.ModuleType("fake_tts")
    observer = install_tts_observer(module)
    assert observer.probe is False
    observer.uninstall()


def test_observer_counts_none_returns_and_restores() -> None:
    module = types.ModuleType("fake_tts")
    answers = iter([None, Path("/a.wav")])

    def speak_name(*_a: Any, **_k: Any) -> Path | None:
        return next(answers)

    module.speak_name = speak_name  # type: ignore[attr-defined]
    observer = install_tts_observer(module)
    assert observer.probe
    assert module.speak_name("x") is None
    assert module.speak_name("y") == Path("/a.wav")
    assert (observer.calls, observer.fallbacks) == (2, 1)
    observer.uninstall()
    assert module.speak_name is speak_name


def test_ffprobe_is_found_beside_ffmpeg() -> None:
    assert render_child.ffprobe_for("ffmpeg") == "ffprobe"
    assert render_child.ffprobe_for("/opt/bin/ffmpeg") == "/opt/bin/ffprobe"


def test_engine_still_pristine_after_the_child_ran() -> None:
    test_engine_pristine.test_every_pinned_engine_file_is_byte_identical()
    test_engine_pristine.test_no_extra_file_in_the_engine()
