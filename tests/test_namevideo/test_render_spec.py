"""The render child's spec, result and failure line (NEW_YEAR_NAME_VIDEO_SPEC §2.10, §7.1)."""

from __future__ import annotations

import json
from typing import Any

import pytest

from bayram.namevideo.render_spec import (
    RenderResult,
    VideoSpec,
    decode_result,
    decode_spec,
    encode_result,
    encode_spec,
    parse_failure_line,
)

NAME = "Gʻuncha"
SPEC = VideoSpec(
    template_id="qorbobo",
    template_version="v1",
    lang="uz",
    name=NAME,
    photo_file="photo.jpg",
    cta_position="bottom",
    cta_locale="uz_latn",
    ffmpeg_binary="/usr/bin/ffmpeg",
    root="/srv/bayram/var/newyear",
)
RESULT = RenderResult(
    photo_used=True,
    duration_ms=30867,
    width=720,
    height=1280,
    engine_key=None,
    display_matches=True,
    tts_probe=True,
    tts_calls=1,
    tts_fallbacks=0,
)


def test_spec_round_trip_keeps_the_turned_comma() -> None:
    text = encode_spec(SPEC)
    assert NAME in text
    assert decode_spec(text) == SPEC
    no_photo = VideoSpec(**{**_fields(SPEC), "photo_file": None, "cta_position": "top"})
    assert decode_spec(encode_spec(no_photo)) == no_photo


def _fields(spec: VideoSpec) -> dict[str, Any]:
    return {key: getattr(spec, key) for key in VideoSpec.__slots__}


def test_spec_exact_key_set() -> None:
    body = json.loads(encode_spec(SPEC))
    assert set(body) == {
        "template_id", "template_version", "lang", "name", "photo_file",
        "cta_position", "cta_locale", "ffmpeg_binary", "root",
    }  # fmt: skip
    with pytest.raises(ValueError, match="spec keys"):
        decode_spec(json.dumps({**body, "extra": 1}))
    del body["root"]
    with pytest.raises(ValueError, match="spec keys"):
        decode_spec(json.dumps(body))


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("template_id", "Qorbobo"),
        ("template_id", "../x"),
        ("template_version", "v1/../"),
        ("template_version", "v-1"),
        ("lang", "uzb"),
        ("name", ""),
        ("name", 5),
        ("photo_file", "../photo.jpg"),
        ("photo_file", "/tmp/photo.jpg"),
        ("photo_file", "photo.heic"),
        ("cta_position", "middle"),
        ("cta_locale", "es"),
        ("ffmpeg_binary", ""),
        ("root", None),
    ],
)
def test_a_bad_spec_field_is_refused_without_echoing_the_name(key: str, value: object) -> None:
    body = json.loads(encode_spec(SPEC))
    body[key] = value
    with pytest.raises(ValueError) as caught:
        decode_spec(json.dumps(body))
    assert NAME not in str(caught.value)


def test_result_round_trip_and_exact_keys() -> None:
    assert decode_result(encode_result(RESULT)) == RESULT
    body = json.loads(encode_result(RESULT))
    assert NAME not in json.dumps(body)
    with pytest.raises(ValueError):
        decode_result(json.dumps({**body, "name": NAME}))
    for key, bad in [("tts_calls", -1), ("tts_calls", True), ("photo_used", 1), ("engine_key", 3)]:
        with pytest.raises(ValueError):
            decode_result(json.dumps({**body, key: bad}))


def test_generic_failure_line() -> None:
    failure = parse_failure_line(b"render qorbobo FileNotFoundError\n")
    assert failure is not None
    assert (failure.stage, failure.template_id, failure.detail) == (
        "render",
        "qorbobo",
        "FileNotFoundError",
    )
    assert failure.refusal is None
    other = parse_failure_line("spec - JSONDecodeError")
    assert other is not None and other.template_id == "-"


def test_refused_name_is_a_refusal_not_a_template_called_name() -> None:
    failure = parse_failure_line("refused name too_long_for_template\n")
    assert failure is not None
    assert failure.refusal == "name"
    assert failure.detail == "too_long_for_template"
    photo = parse_failure_line("refused photo not_an_image")
    assert photo is not None and photo.refusal == "photo" and photo.detail == "not_an_image"


@pytest.mark.parametrize(
    "text",
    [
        "",
        "Traceback (most recent call last):",
        "render qorbobo ValueError\nmore",
        "a b c d",
        "render Gʻuncha ValueError",
        "refused name Too-Long",
        "refused name 'x'",
        "refused face too_small",
        'render qorbobo "ValueError"',
        "render  qorbobo ValueError",
    ],
)
def test_anything_else_is_not_a_failure_line(text: str) -> None:
    assert parse_failure_line(text) is None
