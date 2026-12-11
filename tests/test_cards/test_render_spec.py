"""The render child's spec file and failure line (NEW_YEAR_CARDS_SPEC §2.4)."""

from __future__ import annotations

import json

import pytest

from bayram.cards.render_spec import CardSpec, decode_spec, encode_spec, parse_failure_line

SPEC = CardSpec("s07", "uz_latn", "Gʻayrat aka", "Dilnoza", True, "/usr/bin/ffmpeg")


def test_round_trip_keeps_the_turned_comma() -> None:
    text = encode_spec(SPEC)
    assert "Gʻayrat" in text  # not \\u02bb-escaped
    assert decode_spec(text) == SPEC


def test_no_sender_round_trips() -> None:
    spec = CardSpec("s29", "ru", "Анна", None, False, "ffmpeg")
    assert decode_spec(encode_spec(spec)) == spec


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("style_id", "s12x"),
        ("style_id", "Dilnoza"),
        ("locale", "es"),
        ("recipient", ""),
        ("recipient", 5),
        ("sender", ""),
        ("gif", "yes"),
        ("ffmpeg_binary", ""),
    ],
)
def test_a_bad_field_is_refused_without_echoing_it(key: str, value: object) -> None:
    body = json.loads(encode_spec(SPEC))
    body[key] = value
    with pytest.raises(ValueError) as caught:
        decode_spec(json.dumps(body))
    assert "Gʻayrat" not in str(caught.value)
    assert "Dilnoza" not in str(caught.value)


def test_an_extra_or_missing_key_is_refused() -> None:
    body = json.loads(encode_spec(SPEC))
    with pytest.raises(ValueError):
        decode_spec(json.dumps({**body, "extra": 1}))
    del body["gif"]
    with pytest.raises(ValueError):
        decode_spec(json.dumps(body))


def test_parse_failure_line() -> None:
    failure = parse_failure_line(b"frames s07 ValueError\n")
    assert failure is not None
    assert failure.stage == "frames"
    assert failure.style_id == "s07"
    assert failure.exception_type == "ValueError"
    assert parse_failure_line("spec - JSONDecodeError") is not None


@pytest.mark.parametrize(
    "text",
    [
        "",
        "Traceback (most recent call last):",
        "frames s07 ValueError\nmore",
        "a b c d",
        "x Dilnoza E",
    ],
)
def test_anything_else_is_not_a_failure_line(text: str) -> None:
    assert parse_failure_line(text) is None


# ------------------------------------------------------------------ the CTA band flag
# NEW_YEAR_NAME_VIDEO_SPEC §2.6: ``cta`` is the last field, defaults to False, is always
# written, and decoding refuses a missing key or a non-bool.


def test_cta_defaults_to_false_and_round_trips() -> None:
    assert SPEC.cta is False
    assert json.loads(encode_spec(SPEC))["cta"] is False
    branded = CardSpec("s07", "uz_latn", "Gʻayrat aka", None, False, "ffmpeg", cta=True)
    assert decode_spec(encode_spec(branded)) == branded


@pytest.mark.parametrize("value", ["yes", 1, None])
def test_a_non_bool_cta_is_refused(value: object) -> None:
    body = json.loads(encode_spec(SPEC))
    body["cta"] = value
    with pytest.raises(ValueError, match="spec cta"):
        decode_spec(json.dumps(body))


def test_a_missing_cta_key_is_refused() -> None:
    body = json.loads(encode_spec(SPEC))
    del body["cta"]
    with pytest.raises(ValueError, match="spec keys"):
        decode_spec(json.dumps(body))
