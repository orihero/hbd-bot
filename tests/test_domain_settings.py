"""``DomainSettings``: the channel-neutral half of ``Settings`` (WEB_AND_MINI_APP_BUILD_PLAN §4.5).

Two promises are pinned here. A process that sells but is neither the bot nor the worker can
load the domain half with NO vendor key and no database URL in its environment; and the bot's
and worker's ``Settings`` read every one of those fields from the identical variable, with the
identical default and validation, as before they moved.
"""

from __future__ import annotations

import os

import pytest

from bayram.config import (
    ENV_PREFIX,
    REQUIRED_VENDOR_SECRET_FIELDS,
    VENDOR_SECRET_FIELDS,
    DomainSettings,
    Settings,
    build_domain_settings,
    build_settings,
)
from bayram.entitlements import resolve_entitlement_policy
from bayram.errors import ConfigError
from bayram.lyric_budget import resolve_lyric_budget_policy

#: The groups §4.5 names. A field leaving this set is a change to what a selling surface may
#: be configured with, and should be a deliberate edit here.
_DOMAIN_FIELDS = {
    "environment",
    # pricing and currency
    "kit_price_amount_minor",
    "kit_currency",
    "single_song_price_minor",
    "starter_plan_price_minor",
    "is_starter_plan_offered",
    "starter_plan_songs",
    "starter_plan_days",
    # credit policy, and the queue ladder its settlement grace is derived from
    "credits_enforced",
    "free_allowance_credits",
    "settlement_grace_s",
    "queue_job_timeout_s",
    "queue_max_tries",
    "provider_backoff_base_s",
    # lyric budget
    "lyric_writes_per_day",
    # New Year cards (NEW_YEAR_CARDS_SPEC §2.6)
    "newyear_cards_enabled",
    "newyear_cards_per_day",
    "newyear_card_price_credits",
    "newyear_card_retention_days",
    "newyear_card_gif",
    "newyear_max_backlog",
    "namevideo_enabled",
    "namevideo_per_day",
    "namevideo_price_credits",
    "namevideo_extra_price_minor",
    "namevideo_retention_days",
    "namevideo_max_backlog",
    "namevideo_root",
    # rail switches
    "checkout_provider",
    "checkoutuz_enabled",
    "auto_render_on_payment",
}


@pytest.fixture
def bare_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """No ``BAYRAM_*`` variable at all: no vendor key, no database URL."""
    for name in tuple(os.environ):
        if name.startswith(ENV_PREFIX):
            monkeypatch.delenv(name, raising=False)


def test_the_domain_half_loads_with_no_vendor_key_and_no_database(bare_env: None) -> None:
    domain = build_domain_settings({"_env_file": None})

    assert domain.single_song_price_minor == 1_500_000
    assert domain.kit_currency == "UZS"
    assert domain.credits_enforced is False
    assert domain.lyric_writes_per_day == 20
    assert domain.checkout_provider == "stub"
    assert domain.is_production is False


def test_the_bot_settings_still_refuse_to_boot_without_their_vendor_keys(bare_env: None) -> None:
    """The extraction must not have relaxed the bot's and the worker's boot check."""
    with pytest.raises(ConfigError) as caught:
        build_settings({"_env_file": None, "database_url": "sqlite+aiosqlite:///x.db"})

    for field in REQUIRED_VENDOR_SECRET_FIELDS:
        assert f"{ENV_PREFIX}{field.upper()}" in str(caught.value)


def test_the_domain_half_declares_no_credential() -> None:
    assert not set(DomainSettings.model_fields) & set(VENDOR_SECRET_FIELDS)
    assert "database_url" not in DomainSettings.model_fields


def test_the_domain_half_is_exactly_the_groups_the_plan_names() -> None:
    assert set(DomainSettings.model_fields) == _DOMAIN_FIELDS


def test_settings_inherits_every_domain_field_unchanged() -> None:
    assert issubclass(Settings, DomainSettings)
    for name, field in DomainSettings.model_fields.items():
        inherited = Settings.model_fields[name]
        assert inherited.annotation == field.annotation, name
        assert inherited.default == field.default, name
        assert inherited.metadata == field.metadata, name


def test_both_read_the_same_environment_variable(
    bare_env: None, monkeypatch: pytest.MonkeyPatch, settings_env: dict[str, str]
) -> None:
    for name, value in settings_env.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv(f"{ENV_PREFIX}SINGLE_SONG_PRICE_MINOR", "700000")
    monkeypatch.setenv(f"{ENV_PREFIX}CREDITS_ENFORCED", "true")
    monkeypatch.setenv(f"{ENV_PREFIX}LYRIC_WRITES_PER_DAY", "7")
    monkeypatch.setenv(f"{ENV_PREFIX}CHECKOUT_PROVIDER", "rhmt")
    monkeypatch.setenv(f"{ENV_PREFIX}ENVIRONMENT", "prod")

    domain = build_domain_settings({"_env_file": None})
    full = build_settings({"_env_file": None})

    for name in DomainSettings.model_fields:
        assert getattr(domain, name) == getattr(full, name), name
    assert domain.single_song_price_minor == 700_000
    assert domain.checkout_provider == "rhmt"
    assert domain.is_production is True


def test_the_credit_and_lyric_policies_resolve_identically_from_either_half(
    bare_env: None, monkeypatch: pytest.MonkeyPatch, settings_env: dict[str, str]
) -> None:
    """The settlement grace is DERIVED from the queue ladder, so the ladder must travel too."""
    for name, value in settings_env.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv(f"{ENV_PREFIX}QUEUE_JOB_TIMEOUT_S", "1800")
    monkeypatch.setenv(f"{ENV_PREFIX}FREE_ALLOWANCE_CREDITS", "2")

    domain = build_domain_settings({"_env_file": None})
    full = build_settings({"_env_file": None})

    assert resolve_entitlement_policy(domain) == resolve_entitlement_policy(full)
    assert resolve_lyric_budget_policy(domain) == resolve_lyric_budget_policy(full)


def test_an_invalid_domain_value_is_a_config_error_naming_the_variable(bare_env: None) -> None:
    with pytest.raises(ConfigError) as caught:
        build_domain_settings({"_env_file": None, "kit_currency": "SOUM"})

    assert f"{ENV_PREFIX}KIT_CURRENCY" in str(caught.value)


def test_an_unknown_rail_is_refused_by_the_domain_half_too(bare_env: None) -> None:
    with pytest.raises(ConfigError) as caught:
        build_domain_settings({"_env_file": None, "checkout_provider": "stars"})

    assert f"{ENV_PREFIX}CHECKOUT_PROVIDER" in str(caught.value)


def test_vendor_variables_in_the_environment_are_ignored_not_loaded(
    bare_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(f"{ENV_PREFIX}ELEVENLABS_API_KEY", "should-not-be-held")

    domain = build_domain_settings({"_env_file": None})

    assert not hasattr(domain, "elevenlabs_api_key")
