"""The cards policy and the price switch (NEW_YEAR_CARDS_SPEC §2.6, §2.10, §7.1)."""

from __future__ import annotations

import logging
from types import SimpleNamespace
from typing import Any

import pydantic
import pytest

from bayram.cards.policy import (
    DEFAULT_NEWYEAR_CARD_POLICY,
    CardCharge,
    NewYearCardPolicy,
    charge_for,
    newyear_job_timeout_s,
    resolve_newyear_card_policy,
)
from bayram.config import DomainSettings, Settings
from bayram.errors import ConfigError

pytestmark = pytest.mark.usefixtures("fresh_policy_log")

_LOGGER = "bayram.cards.policy"


def _settings_with(base: Settings, **overrides: object) -> Settings:
    """A freshly VALIDATED ``Settings`` (``model_copy`` would skip validation), with no dotenv."""
    values: dict[str, Any] = {**base.model_dump(), **overrides}
    return Settings(_env_file=None, **values)


@pytest.mark.parametrize(
    "bad",
    [
        {"per_day": 0},
        {"price_credits": -1},
        {"retention_days": 0},
        {"max_backlog": 0},
    ],
)
def test_the_policy_rejects_bad_values(bad: dict[str, int]) -> None:
    with pytest.raises(ConfigError):
        NewYearCardPolicy(**bad)  # type: ignore[arg-type]


def test_charge_for_is_free_at_price_zero_and_priced_above() -> None:
    assert charge_for(NewYearCardPolicy(price_credits=0)) is CardCharge.FREE
    assert charge_for(NewYearCardPolicy(price_credits=1)) is CardCharge.PRICED


def test_cards_are_off_by_default(settings: Settings) -> None:
    assert DomainSettings.model_fields["newyear_cards_enabled"].default is False
    assert settings.newyear_cards_enabled is False
    assert resolve_newyear_card_policy(settings).enabled is False
    assert resolve_newyear_card_policy(None) == DEFAULT_NEWYEAR_CARD_POLICY
    assert DEFAULT_NEWYEAR_CARD_POLICY.enabled is False


def test_the_shipped_defaults(settings: Settings) -> None:
    policy = resolve_newyear_card_policy(settings)
    assert policy == NewYearCardPolicy(
        enabled=False, per_day=5, price_credits=0, retention_days=30, gif=False, max_backlog=4
    )


def test_switched_on_resolves_enabled(settings: Settings) -> None:
    on = settings.model_copy(update={"newyear_cards_enabled": True, "newyear_cards_per_day": 7})
    policy = resolve_newyear_card_policy(on)
    assert policy.enabled is True
    assert policy.per_day == 7


def test_a_price_still_builds_settings_and_turns_cards_off_with_an_error(
    settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    priced = _settings_with(settings, newyear_cards_enabled=True, newyear_card_price_credits=1)
    assert priced.newyear_card_price_credits == 1  # no boot refusal

    with caplog.at_level(logging.ERROR, logger=_LOGGER):
        policy = resolve_newyear_card_policy(priced)

    assert policy.enabled is False
    assert policy.price_credits == 1
    messages = [r.getMessage() for r in caplog.records if r.levelno == logging.ERROR]
    assert any("card pricing is not implemented" in m for m in messages)


def test_a_failed_host_probe_turns_cards_off_with_an_error(
    settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    on = settings.model_copy(update={"newyear_cards_enabled": True})
    with caplog.at_level(logging.ERROR, logger=_LOGGER):
        policy = resolve_newyear_card_policy(on, host_ok=False)
    assert policy.enabled is False
    assert any(r.levelno == logging.ERROR for r in caplog.records)


def test_each_reason_is_logged_once_per_process(
    settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    on = settings.model_copy(update={"newyear_cards_enabled": True})
    with caplog.at_level(logging.ERROR, logger=_LOGGER):
        for _ in range(3):
            resolve_newyear_card_policy(on, host_ok=False)
    assert len([r for r in caplog.records if r.name == _LOGGER]) == 1


def test_a_switched_off_host_failure_is_not_logged(
    settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.ERROR, logger=_LOGGER):
        assert resolve_newyear_card_policy(settings, host_ok=False).enabled is False
    assert [r for r in caplog.records if r.name == _LOGGER] == []


def test_nonsense_values_fall_back_rather_than_raise() -> None:
    weird = SimpleNamespace(
        newyear_cards_enabled="yes",
        newyear_cards_per_day=0,
        newyear_card_price_credits=-3,
        newyear_card_retention_days=True,
        newyear_card_gif=1,
        newyear_max_backlog="4",
    )
    assert resolve_newyear_card_policy(weird) == DEFAULT_NEWYEAR_CARD_POLICY


def test_job_timeout_is_derived(settings: Settings) -> None:
    assert newyear_job_timeout_s(settings) == 60 + 150 + 60 == 270
    custom = settings.model_copy(
        update={"newyear_slot_wait_s": 10, "newyear_render_timeout_s": 300}
    )
    assert newyear_job_timeout_s(custom) == 10 + 300 + 60
    assert newyear_job_timeout_s(object()) == 270


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("newyear_cards_per_day", 0),
        ("newyear_cards_per_day", 101),
        ("newyear_card_price_credits", -1),
        ("newyear_card_retention_days", 366),
        ("newyear_max_backlog", 51),
        ("newyear_render_timeout_s", 29),
        ("newyear_render_concurrency", 3),
        ("newyear_slot_wait_s", 4),
    ],
)
def test_settings_bounds(settings: Settings, field: str, value: int) -> None:
    with pytest.raises(pydantic.ValidationError):
        _settings_with(settings, **{field: value})
