"""``rhmt_intent_ttl_s`` is gone, and a leftover variable for it costs nothing.

WEB_AND_MINI_APP_BUILD_PLAN §4.2 item 4: the field was defined on both ``Settings`` and
``RhmtSettings`` and read by nothing — a Rahmat intent lives ``payme_intent_ttl_s``, like every
redirect rail's. Hosts will still carry ``BAYRAM_RHMT_INTENT_TTL_S`` in their env files, so
both models must ignore it rather than refuse to boot, and it must not come back as an
attribute somebody then believes is honoured.
"""

from __future__ import annotations

import pytest

from bayram.config import Settings, build_settings
from bayram.rhmt.settings import RhmtSettings


def test_neither_settings_model_declares_the_rhmt_intent_ttl() -> None:
    # Assert
    assert "rhmt_intent_ttl_s" not in Settings.model_fields
    assert "rhmt_intent_ttl_s" not in RhmtSettings.model_fields


def test_a_leftover_rhmt_intent_ttl_variable_is_ignored_not_fatal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange — the value exactly as .env.example used to ship it.
    monkeypatch.setenv("BAYRAM_RHMT_INTENT_TTL_S", "43200")

    # Act
    settings = build_settings(
        {"database_url": "postgresql+asyncpg://hbd:hbd@localhost:5432/hbd_test", "_env_file": None},
        require_vendor_secrets=False,
    )
    rhmt = RhmtSettings(_env_file=None)

    # Assert
    assert not hasattr(settings, "rhmt_intent_ttl_s")
    assert not hasattr(rhmt, "rhmt_intent_ttl_s")
