"""The name-video policy and THE price switch (NEW_YEAR_NAME_VIDEO_SPEC §2.4, §7.2)."""

from __future__ import annotations

import logging
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from bayram.config import Settings
from bayram.errors import ConfigError
from bayram.namevideo import policy as policy_module
from bayram.namevideo.policy import (
    DEFAULT_NAME_VIDEO_POLICY,
    NameVideoPolicy,
    VideoCharge,
    charge_for,
    name_video_job_timeout_s,
    namevideo_root,
    resolve_name_video_policy,
)


@pytest.fixture(autouse=True)
def _fresh_reasons(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(policy_module, "_LOGGED_REASONS", set())


def _settings(**values: object) -> SimpleNamespace:
    base: dict[str, object] = {
        "namevideo_enabled": True,
        "namevideo_per_day": 1,
        "namevideo_price_credits": 0,
        "namevideo_retention_days": 30,
        "namevideo_max_backlog": 4,
    }
    base.update(values)
    return SimpleNamespace(**base)


def test_off_by_default() -> None:
    assert DEFAULT_NAME_VIDEO_POLICY.enabled is False
    assert resolve_name_video_policy(None).enabled is False
    assert resolve_name_video_policy(_settings(namevideo_enabled=False)).enabled is False
    assert Settings.model_fields["namevideo_enabled"].default is False


def test_on_when_switched_on_free_and_host_ok() -> None:
    policy = resolve_name_video_policy(_settings())
    assert policy.enabled is True
    assert (policy.per_day, policy.retention_days, policy.max_backlog) == (1, 30, 4)
    assert charge_for(policy) is VideoCharge.FREE


def test_a_price_turns_it_off_with_an_error_and_never_raises(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.ERROR):
        policy = resolve_name_video_policy(_settings(namevideo_price_credits=1))
        resolve_name_video_policy(_settings(namevideo_price_credits=1))

    assert policy.enabled is False
    assert policy.price_credits == 1
    assert charge_for(policy) is VideoCharge.PRICED
    messages = [r.getMessage() for r in caplog.records if "pricing" in r.getMessage()]
    assert len(messages) == 1
    assert "NEW_YEAR_NAME_VIDEO_SPEC §2.4" in messages[0]


def test_a_price_does_not_stop_settings_from_building(settings: Settings) -> None:
    values: dict[str, Any] = {
        **settings.model_dump(),
        "namevideo_enabled": True,
        "namevideo_price_credits": 5,
    }
    priced = Settings(_env_file=None, **values)

    assert priced.namevideo_price_credits == 5
    assert resolve_name_video_policy(priced).enabled is False


def test_a_failed_host_probe_turns_it_off() -> None:
    assert resolve_name_video_policy(_settings(), host_ok=False).enabled is False


def test_nonsense_values_fall_back_to_defaults() -> None:
    policy = resolve_name_video_policy(
        _settings(namevideo_per_day=0, namevideo_max_backlog="x", namevideo_retention_days=True)
    )
    assert (policy.per_day, policy.max_backlog, policy.retention_days) == (1, 4, 30)


def test_a_hand_built_bad_policy_is_refused() -> None:
    with pytest.raises(ConfigError):
        NameVideoPolicy(per_day=0)


def test_the_job_timeout_is_derived() -> None:
    assert name_video_job_timeout_s(SimpleNamespace()) == 480
    assert (
        name_video_job_timeout_s(
            SimpleNamespace(namevideo_slot_wait_s=10, namevideo_render_timeout_s=100)
        )
        == 170
    )


def test_the_root_resolution_order(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("BAYRAM_NEWYEAR_ROOT", str(tmp_path / "env-root"))
    assert namevideo_root(SimpleNamespace(namevideo_root=str(tmp_path / "set"))) == (
        tmp_path / "set"
    )
    assert namevideo_root(SimpleNamespace(namevideo_root="  ")) == tmp_path / "env-root"
    monkeypatch.delenv("BAYRAM_NEWYEAR_ROOT")
    monkeypatch.chdir(tmp_path)
    assert namevideo_root(None) == tmp_path / "var" / "newyear"
