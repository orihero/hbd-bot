"""The commerce settings leaf: bounds, the per-key read fallback and the settings overlay."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any, Final

import pytest
from pydantic import BaseModel, ConfigDict

from bayram.commerce.settings import (
    DEFAULT_SONG_PRICE_MINOR,
    KEY_SPECS,
    WELCOME_SINCE_KEY,
    CommerceKey,
    CommerceSettings,
    apply_changes,
    commerce_defaults,
    overlay_settings,
    parse_payload,
    validate_changes,
)
from bayram.config import DomainSettings
from bayram.contracts import is_ok
from bayram.errors import ValidationError

_SINCE: Final[datetime] = datetime(2026, 12, 9, 10, 0, tzinfo=UTC)


class _BotSettings(BaseModel):
    """Today's shape: only the song price."""

    model_config = ConfigDict(frozen=True)
    single_song_price_minor: int = 1_200_000


class _MergedSettings(BaseModel):
    """The shape after feat/postcards and the name-video work merge."""

    model_config = ConfigDict(frozen=True)
    single_song_price_minor: int = 1_200_000
    postcard_price_minor: int = 900_000
    postcard_standalone_enabled: bool = True
    namevideo_enabled: bool = True
    namevideo_price_credits: int = 0


def _defaults() -> CommerceSettings:
    return commerce_defaults(_MergedSettings())


def _refusal(changes: dict[str, Any], current: CommerceSettings | None = None) -> ValidationError:
    result = validate_changes(changes, current or _defaults())
    assert not is_ok(result), changes
    assert isinstance(result.error, ValidationError)
    return result.error


# ---------------------------------------------------------------------------
# defaults
# ---------------------------------------------------------------------------
def test_defaults_equal_the_env_values() -> None:
    # Act
    defaults = commerce_defaults(_MergedSettings())

    # Assert
    assert defaults.song_price_minor == 1_200_000
    assert defaults.postcard_price_minor == 900_000
    assert defaults.postcard_sale_enabled is True
    assert defaults.namevideo_enabled is True
    assert defaults.namevideo_price_credits == 0
    assert defaults.song_sale_enabled is True
    assert defaults.welcome_credits_enabled is False
    assert defaults.welcome_credits == 1
    assert defaults.welcome_daily_cap == 300
    assert defaults.welcome_credits_since is None
    assert defaults.version == 0
    assert defaults.is_fallback is False


def test_defaults_read_the_real_settings_model_and_tolerate_missing_fields() -> None:
    # Arrange — today's DomainSettings has no postcard or name-video fields.
    price = DomainSettings.model_fields["single_song_price_minor"].default

    # Act
    defaults = commerce_defaults(_BotSettings(single_song_price_minor=price))
    bare = commerce_defaults(object())

    # Assert
    assert defaults.song_price_minor == price
    assert defaults.postcard_sale_enabled is False
    assert defaults.namevideo_enabled is False
    assert bare.song_price_minor == DEFAULT_SONG_PRICE_MINOR


# ---------------------------------------------------------------------------
# validate_changes
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("key", "low", "high"),
    [
        (CommerceKey.SONG_PRICE_MINOR, 100_000, 100_000_000),
        (CommerceKey.POSTCARD_PRICE_MINOR, 100_000, 100_000_000),
        (CommerceKey.NAMEVIDEO_PRICE_CREDITS, 0, 5),
        (CommerceKey.WELCOME_CREDITS, 0, 5),
        (CommerceKey.WELCOME_DAILY_CAP, 1, 10_000),
    ],
)
def test_each_numeric_key_accepts_its_bounds_and_refuses_one_past(
    key: CommerceKey, low: int, high: int
) -> None:
    # Arrange — the step of a price is 100, so "one past" is one step past.
    step = KEY_SPECS[key].step or 1

    # Act / Assert
    assert is_ok(validate_changes({key.value: low}, _defaults()))
    assert is_ok(validate_changes({key.value: high}, _defaults()))
    assert _refusal({key.value: low - step}).context["key"] == key.value
    assert _refusal({key.value: high + step}).context["key"] == key.value


@pytest.mark.parametrize("price", [1_500_050, 100_001, 1_234_567])
def test_a_price_must_be_whole_som(price: int) -> None:
    assert _refusal({"song_price_minor": price}).context["key"] == "song_price_minor"
    assert _refusal({"postcard_price_minor": price}).context["key"] == "postcard_price_minor"


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("song_price_minor", True),
        ("song_price_minor", "1500000"),
        ("song_price_minor", 1_500_000.0),
        ("song_sale_enabled", 1),
        ("welcome_credits_enabled", "true"),
        ("welcome_credits", False),
    ],
)
def test_a_wrong_type_is_refused(key: str, value: object) -> None:
    assert _refusal({key: value}).context["key"] == key


@pytest.mark.parametrize("key", ["no_such_key", WELCOME_SINCE_KEY, "single_song_price_minor"])
def test_an_unknown_or_server_managed_key_is_refused(key: str) -> None:
    assert _refusal({key: 1}).context["key"] == key


def test_switching_the_welcome_gift_on_with_zero_credits_is_refused() -> None:
    # Act / Assert — in one write, and against a stored 0.
    assert (
        _refusal({"welcome_credits_enabled": True, "welcome_credits": 0}).context["key"]
        == "welcome_credits"
    )
    stored_zero = parse_payload({"welcome_credits": 0}, _defaults(), version=1)
    assert _refusal({"welcome_credits_enabled": True}, stored_zero).context["key"] == (
        "welcome_credits"
    )


def test_zeroing_credits_while_the_gift_is_on_is_refused() -> None:
    current = parse_payload({"welcome_credits_enabled": True}, _defaults(), version=1)
    assert _refusal({"welcome_credits": 0}, current).context["key"] == "welcome_credits"


def test_zero_credits_with_the_gift_off_is_allowed() -> None:
    assert is_ok(validate_changes({"welcome_credits": 0}, _defaults()))


def test_null_reverts_and_passes_validation() -> None:
    # Act
    result = validate_changes({"song_price_minor": None}, _defaults())

    # Assert
    assert is_ok(result)
    assert result.value == {"song_price_minor": None}


def test_apply_changes_sets_and_removes_keys() -> None:
    merged = apply_changes(
        {"song_price_minor": 2_000_000, "song_sale_enabled": False},
        {"song_price_minor": None, "welcome_credits": 2},
    )
    assert merged == {"song_sale_enabled": False, "welcome_credits": 2}


# ---------------------------------------------------------------------------
# parse_payload
# ---------------------------------------------------------------------------
def test_parse_payload_applies_valid_overrides() -> None:
    # Act
    parsed = parse_payload(
        {
            "song_price_minor": 2_000_000,
            "song_sale_enabled": False,
            "welcome_credits_enabled": True,
            "welcome_credits": 2,
            WELCOME_SINCE_KEY: _SINCE.isoformat(),
        },
        _defaults(),
        version=7,
    )

    # Assert
    assert parsed.song_price_minor == 2_000_000
    assert parsed.song_sale_enabled is False
    assert parsed.welcome_credits_enabled is True
    assert parsed.welcome_credits == 2
    assert parsed.welcome_credits_since == _SINCE
    assert parsed.postcard_price_minor == 900_000
    assert parsed.version == 7
    assert parsed.is_fallback is False


_BAD_PRICES: Final[tuple[object, ...]] = (0, -1, 99_999, 1_500_050, "2000000", True, None, 3.5, [1])


@pytest.mark.parametrize(("index", "bad"), list(enumerate(_BAD_PRICES)))
def test_parse_payload_falls_back_per_key_on_a_bad_value(
    index: int, bad: object, caplog: pytest.LogCaptureFixture
) -> None:
    # Arrange — a unique version per case, since a bad value is reported once per version.
    version = 1000 + index

    # Act
    with caplog.at_level(logging.ERROR, logger="bayram.commerce.settings"):
        parsed = parse_payload(
            {"song_price_minor": bad, "welcome_daily_cap": 50}, _defaults(), version=version
        )
        parse_payload({"song_price_minor": bad}, _defaults(), version=version)

    # Assert — the bad key is at its env default, never at 0; the good key still applies;
    # and the ERROR is logged once for the version, not once per read.
    assert parsed.song_price_minor == 1_200_000
    assert parsed.welcome_daily_cap == 50
    reports = [r for r in caplog.records if getattr(r, "key", None) == "song_price_minor"]
    assert len(reports) == 1


def test_parse_payload_ignores_unknown_keys_and_a_bad_since() -> None:
    parsed = parse_payload(
        {"from_a_newer_release": 1, WELCOME_SINCE_KEY: "not a date"}, _defaults(), version=3
    )
    assert parsed.welcome_credits_since is None
    assert parsed.song_price_minor == 1_200_000


# ---------------------------------------------------------------------------
# overlay_settings
# ---------------------------------------------------------------------------
def test_overlay_touches_only_fields_the_model_has() -> None:
    # Arrange
    commerce = parse_payload(
        {"song_price_minor": 2_000_000, "postcard_price_minor": 500_000}, _defaults(), version=1
    )

    # Act
    overlaid = overlay_settings(_BotSettings(), commerce)

    # Assert
    assert overlaid.single_song_price_minor == 2_000_000
    assert set(type(overlaid).model_fields) == {"single_song_price_minor"}


def test_overlay_sets_prices_on_the_merged_model() -> None:
    commerce = parse_payload(
        {
            "song_price_minor": 2_000_000,
            "postcard_price_minor": 500_000,
            "namevideo_price_credits": 1,
        },
        _defaults(),
        version=1,
    )
    overlaid = overlay_settings(_MergedSettings(), commerce)
    assert overlaid.single_song_price_minor == 2_000_000
    assert overlaid.postcard_price_minor == 500_000
    assert overlaid.namevideo_price_credits == 1


@pytest.mark.parametrize(
    ("env", "override", "expected"),
    [(True, True, True), (True, False, False), (False, True, False), (False, False, False)],
)
def test_overlay_and_gates_the_feature_switches(env: bool, override: bool, expected: bool) -> None:
    # Arrange — an override can switch a wired feature off, never turn on an unwired one.
    settings = _MergedSettings(postcard_standalone_enabled=env, namevideo_enabled=env)
    commerce = parse_payload(
        {"postcard_sale_enabled": override, "namevideo_enabled": override},
        commerce_defaults(settings),
        version=1,
    )

    # Act
    overlaid = overlay_settings(settings, commerce)

    # Assert
    assert overlaid.postcard_standalone_enabled is expected
    assert overlaid.namevideo_enabled is expected


def test_overlay_of_the_defaults_changes_nothing() -> None:
    settings = _MergedSettings()
    assert overlay_settings(settings, commerce_defaults(settings)) == settings
