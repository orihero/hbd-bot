"""New Year name-videos: name rules, fitting, determinism, and one real end-to-end render."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
from PIL import Image

from bayram.newyear import fx
from bayram.newyear.render import NameRefused, build_master, cache_key, prepare_name, render
from bayram.newyear.templates.yarim_tun import TEMPLATE
from bayram.newyear.typeset import FONT_DISPLAY, FONT_SERIF, covers, fit_text, text_mask

UZBEK_LETTERS = "OʻoʻGʻgʻЎўҚқҒғҲҳЁё"


@pytest.mark.parametrize("face", [FONT_DISPLAY, FONT_SERIF])
def test_bundled_fonts_cover_uzbek_latin_and_cyrillic(face: str) -> None:
    assert covers(face, UZBEK_LETTERS)


def test_covers_detects_a_missing_glyph() -> None:
    assert not covers(FONT_DISPLAY, "Ali 漢")


def test_prepare_name_reuses_bot_normalisation() -> None:
    assert prepare_name("  aziza ") == "Aziza"
    assert prepare_name("G'uncha") == "Gʻuncha"


@pytest.mark.parametrize(
    ("raw", "reason"),
    [
        ("Alisher Навоий", "mixed_script"),
        ("", "empty"),
        ("Ali2024", "unsupported_character"),
        ("@handle", "unsupported_character"),
    ],
)
def test_prepare_name_refuses(raw: str, reason: str) -> None:
    with pytest.raises(NameRefused) as caught:
        prepare_name(raw)
    assert caught.value.reason == reason


def test_long_two_word_name_splits_onto_two_lines() -> None:
    layout = TEMPLATE.layout("Oʻktamjon Abdurahmonov")
    assert layout is not None
    assert len(layout.window.lines) == 2


def test_fit_returns_none_when_nothing_fits() -> None:
    assert (
        fit_text(
            "W" * 40, font_name=FONT_DISPLAY, weight=800, box=(200, 50), max_size=80, min_size=60
        )
        is None
    )


def test_name_firework_is_deterministic_per_seed() -> None:
    fitted = TEMPLATE.layout("Gʻuncha")
    assert fitted is not None
    mask = text_mask(
        fitted.window, font_name=FONT_DISPLAY, weight=850, canvas=(720, 1280), center=(360, 430)
    )
    plate = Image.new("RGB", (720, 1280), (10, 20, 40))
    first = fx.NameFirework(mask, seed=7, origin=(360, 1180)).frame(plate, 1.4)
    second = fx.NameFirework(mask, seed=7, origin=(360, 1180)).frame(plate, 1.4)
    assert first.tobytes() == second.tobytes()


def test_cache_key_separates_template_version_and_language() -> None:
    keys = {
        cache_key("yarim_tun", "v1", "uz", "Ali"),
        cache_key("yarim_tun", "v1", "ru", "Ali"),
        cache_key("yarim_tun", "v2", "uz", "Ali"),
        cache_key("yarim_tun", "v1", "uz", "Aли"),
    }
    assert len(keys) == 4


@pytest.mark.integration
@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_end_to_end_render_is_22_seconds_with_audio(tmp_path: Path) -> None:
    plates = tmp_path / "plates" / "yarim_tun"
    plates.mkdir(parents=True)
    for stem, color in (("windows", (60, 40, 30)), ("sky", (10, 20, 50)), ("city", (30, 30, 40))):
        Image.new("RGB", (576, 1024), color).save(plates / f"{stem}.png")
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=440:d=30",
         str(plates / "music.mp3")],
        check=True,
    )  # fmt: skip

    build_master(tmp_path, "yarim_tun")
    out = tmp_path / "out.mp4"
    done = render(tmp_path, "yarim_tun", "uz", "gʻuncha", out)

    assert done.display == "Gʻuncha"
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type",
         "-of", "csv=p=0", str(out)],
        check=True, capture_output=True, text=True,
    ).stdout  # fmt: skip
    assert "video" in probe and "audio" in probe
    duration = float([line for line in probe.splitlines() if line.replace(".", "").isdigit()][-1])
    assert abs(duration - 22.0) < 0.1


def test_speak_name_sends_ascii_apostrophe(tmp_path, monkeypatch):
    from bayram.newyear import tts

    seen = []

    def fake_speak(text, voice, cache):
        seen.append(text)
        path = tmp_path / "n.wav"
        path.write_bytes(b"")
        return path

    monkeypatch.setattr(tts, "speak", fake_speak)
    monkeypatch.setattr(tts, "duration_s", lambda p: 1.0)
    assert tts.speak_name("Gʻuncha Oʻktamova", tts.Voice("v", "s"), tmp_path) is not None
    assert seen == ["G'uncha O'ktamova!"]


def test_templates_registered():
    from bayram.newyear.templates import TEMPLATES

    assert {"yarim_tun", "qorbobo", "qorqiz", "chaqqon", "bughujon", "mahalla"} <= set(TEMPLATES)
    for tpl in TEMPLATES.values():
        assert tpl.layout("Oʻktamjon Abdurahmonov") is not None
        assert tpl.layout("Екатерина") is not None


def _png(size, color=(200, 120, 90)):
    import io

    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, "PNG")
    return buf.getvalue()


def test_photo_refuses_garbage_and_tiny():
    import pytest

    from bayram.newyear.photo import PhotoRefused, load_portrait

    with pytest.raises(PhotoRefused) as bad:
        load_portrait(b"not an image")
    assert bad.value.reason == "not_an_image"
    with pytest.raises(PhotoRefused) as tiny:
        load_portrait(_png((100, 100)))
    assert tiny.value.reason == "too_small"


def test_photo_without_face_falls_back_to_upper_centre():
    from bayram.newyear.photo import ASPECT, OUT_HEIGHT, load_portrait, oval_frame

    portrait = load_portrait(_png((1200, 800)))
    assert not portrait.face_found
    assert portrait.image.size == (round(OUT_HEIGHT * ASPECT), OUT_HEIGHT)
    sprite = oval_frame(portrait.image, 300)
    assert sprite.mode == "RGBA"
    assert sprite.getpixel((0, 0))[3] == 0  # outside the oval is transparent


def test_photo_templates_declare_support():
    from bayram.newyear.templates import TEMPLATES

    assert TEMPLATES["qorbobo"].takes_photo
    assert TEMPLATES["qorqiz"].takes_photo
    assert TEMPLATES["chaqqon"].takes_photo
    assert TEMPLATES["bughujon"].takes_photo
    assert TEMPLATES["mahalla"].takes_photo
    assert not TEMPLATES["yarim_tun"].takes_photo


def test_tts_rate_limit_delay_is_parsed():
    from bayram.newyear import tts

    body = '{"error": {"details": [{"retryDelay": "12.5s"}]}}'
    assert tts._retry_delay(body) == 12.5
    assert tts._retry_delay("no hint") == 5.0


def test_long_single_word_fits_every_template():
    from bayram.newyear.templates import TEMPLATES

    for tpl in TEMPLATES.values():
        assert tpl.layout("Muhammadyusufjon") is not None, tpl.id


def test_tts_rotates_to_next_key_on_daily_cap(tmp_path, monkeypatch):
    from bayram.newyear import tts

    monkeypatch.setenv("BAYRAM_GEMINI_TTS_API_KEYS", "k1,k2")
    monkeypatch.setenv("BAYRAM_GEMINI_API_KEY", "k1")
    monkeypatch.setattr(tts, "_EXHAUSTED", {})
    used = []

    def fake_once(text, voice, path, *, client, key):
        used.append(key)
        if key == "k1":
            error = tts.TtsError("HTTP 429")
            error.retry_after = 72000.0
            raise error
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"ok")
        return path

    monkeypatch.setattr(tts, "_speak_once", fake_once)
    tts.speak("Salom", tts.Voice("v", "s"), tmp_path)
    tts.speak("Xayr", tts.Voice("v", "s"), tmp_path)
    assert used == ["k1", "k2", "k2"]  # k1 is parked after its daily cap


def test_uzbek_voice_is_directed_native_and_tagged():
    from bayram.newyear import tts

    base = tts.Voice("Orus", "Say in Uzbek, as an announcer")
    uz = tts.native(base, "uz")
    assert uz.language == "uz-UZ"
    assert uz.style.startswith(tts.UZBEK_NATIVE) and uz.style.endswith("as an announcer")
    assert tts.native(base, "ru") is base
    cache = __import__("pathlib").Path("/tmp/x")
    assert tts._cache_path(cache, base, "a") != tts._cache_path(cache, uz, "a")
