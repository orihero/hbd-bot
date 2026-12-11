"""Every boot refusal, driven through the real lifespan.

WEB_AND_MINI_APP_BUILD_PLAN §2 ("It must refuse to boot on…") and §4.0 F2. Each test starts
from :data:`PROD_VALUES` — a production configuration that boots — and breaks exactly one
thing, so a refusal that fires for the wrong reason fails the baseline test instead of passing
silently. Every message must name the variable and never carry a secret's value.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pydantic import SecretStr

from bayram.admin.settings import AdminSettings
from bayram.config import ENV_PREFIX, VENDOR_SECRET_FIELDS
from bayram.errors import ConfigError
from bayram.payme.settings import PAYME_SECRET_FIELDS
from bayram.rhmt.ports import RHMT_PROD_BASE_URL, RHMT_SANDBOX_BASE_URL
from bayram.rhmt.settings import RhmtSettings
from bayram.webapi import boot
from bayram.webapi.app import create_app
from bayram.webapi.boot import FORBIDDEN_ENV_VARS, refuse_foreign_credentials
from bayram.webapi.container import build_webapi_container
from bayram.webapi.settings import WEBAPI_ENV_FILE_VAR, WebApiSettings
from tests.test_webapi.conftest import (
    MEDIA_KEY,
    SESSION_KEY,
    make_prod_settings,
    make_rhmt,
    make_settings,
)


async def _boot(settings: WebApiSettings, rhmt: RhmtSettings | None = None) -> None:
    """Run the lifespan to completion, or raise what it refused with."""
    application = create_app(settings, rhmt_settings=rhmt or make_rhmt())
    async with application.router.lifespan_context(application):
        pass


async def _refusal(settings: WebApiSettings, rhmt: RhmtSettings | None = None) -> str:
    with pytest.raises(ConfigError) as caught:
        await _boot(settings, rhmt)
    message = caught.value.operator_message
    for secret in (SESSION_KEY, MEDIA_KEY, "issued-rahmat-secret-value"):
        assert secret not in message
    return message


# ---------------------------------------------------------------------------
# The baseline: a correct production configuration boots
# ---------------------------------------------------------------------------
async def test_a_correct_production_configuration_boots(tmp_path: Path) -> None:
    await _boot(make_prod_settings(tmp_path))


async def test_a_bare_development_configuration_boots(tmp_path: Path) -> None:
    """Dev needs no secret at all: the stub, the sandbox and blank keys are all fine there."""
    await _boot(make_settings(tmp_path, webapi_media_url_key=""), RhmtSettings(_env_file=None))


# ---------------------------------------------------------------------------
# The kill switch
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("environment", ["dev", "prod"])
async def test_a_disabled_webapi_refuses_in_every_environment(
    tmp_path: Path, environment: str
) -> None:
    settings = make_prod_settings(tmp_path, environment=environment, webapi_enabled=False)
    assert f"{ENV_PREFIX}WEBAPI_ENABLED" in await _refusal(settings)


# ---------------------------------------------------------------------------
# The rail and the meter
# ---------------------------------------------------------------------------
async def test_the_stub_rail_is_refused_in_prod(tmp_path: Path) -> None:
    message = await _refusal(make_prod_settings(tmp_path, checkout_provider="stub"))
    assert f"{ENV_PREFIX}CHECKOUT_PROVIDER" in message
    assert "stub" in message


async def test_a_payme_only_rail_is_refused_in_prod(tmp_path: Path) -> None:
    message = await _refusal(make_prod_settings(tmp_path, checkout_provider="payme"))
    assert "Rahmat only" in message


async def test_both_rails_boot_because_rahmat_is_among_them(tmp_path: Path) -> None:
    await _boot(make_prod_settings(tmp_path, checkout_provider="both"))


async def test_a_dark_credit_meter_is_refused_in_prod(tmp_path: Path) -> None:
    message = await _refusal(make_prod_settings(tmp_path, credits_enforced=False))
    assert f"{ENV_PREFIX}CREDITS_ENFORCED" in message


async def test_a_noop_render_gate_is_refused_in_prod(tmp_path: Path) -> None:
    # Arrange — a container with no credit ledger: its gate is the bare no-op provider.
    settings = make_prod_settings(tmp_path)
    container = await build_webapi_container(settings, with_credits=False)
    assert container.render_gate_is_free
    application = create_app(container=container, rhmt_settings=make_rhmt())

    # Act / Assert
    try:
        with pytest.raises(ConfigError) as caught:
            async with application.router.lifespan_context(application):
                pass
        assert "no-op payment provider" in caught.value.operator_message
    finally:
        await container.aclose()


async def test_the_wired_container_gate_is_not_free(tmp_path: Path) -> None:
    container = await build_webapi_container(make_prod_settings(tmp_path))
    try:
        assert not container.render_gate_is_free
    finally:
        await container.aclose()


# ---------------------------------------------------------------------------
# Rahmat
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("rhmt_overrides", "variable"),
    [
        ({"rhmt_application_id": ""}, "RHMT_APPLICATION_ID"),
        ({"rhmt_application_id": "placeholder_app_id"}, "RHMT_APPLICATION_ID"),
        ({"rhmt_secret": ""}, "RHMT_SECRET"),
        ({"rhmt_secret": "changeme"}, "RHMT_SECRET"),
        ({"rhmt_store_id": 0}, "RHMT_STORE_ID"),
    ],
)
async def test_placeholder_rahmat_credentials_are_refused_in_prod(
    tmp_path: Path, rhmt_overrides: dict[str, Any], variable: str
) -> None:
    message = await _refusal(make_prod_settings(tmp_path), make_rhmt(**rhmt_overrides))
    assert f"{ENV_PREFIX}{variable}" in message


async def test_the_webapi_dotenv_supplies_the_application_id_like_the_bots(tmp_path: Path) -> None:
    """``.env.rhmt`` first, then this process's own dotenv — the bot's precedence."""
    settings = make_prod_settings(tmp_path, rhmt_application_id="from-webapi-env", rhmt_store_id=7)
    await _boot(settings, make_rhmt(rhmt_application_id="", rhmt_store_id=0))


async def test_the_webapi_sandbox_flag_is_refused_in_prod(tmp_path: Path) -> None:
    message = await _refusal(make_prod_settings(tmp_path, rhmt_is_sandbox=True))
    assert f"{ENV_PREFIX}RHMT_IS_SANDBOX" in message


async def test_a_sandbox_rahmat_host_is_refused_in_prod(tmp_path: Path) -> None:
    """``.env.rhmt``'s own flag defaults to TRUE and selects the sandbox host."""
    message = await _refusal(make_prod_settings(tmp_path), make_rhmt(rhmt_is_sandbox=True))
    assert "sandbox" in message


async def test_an_explicit_sandbox_base_url_is_refused_in_prod(tmp_path: Path) -> None:
    settings = make_prod_settings(tmp_path, rhmt_checkout_base_url=RHMT_SANDBOX_BASE_URL)
    assert "sandbox" in await _refusal(settings)


async def test_an_explicit_production_base_url_wins_over_the_rahmat_files_flag(
    tmp_path: Path,
) -> None:
    """The bot's precedence: ``rhmt_checkout_base_url`` beats ``.env.rhmt``'s derived host."""
    settings = make_prod_settings(tmp_path, rhmt_checkout_base_url=RHMT_PROD_BASE_URL)
    await _boot(settings, make_rhmt(rhmt_is_sandbox=True))


# ---------------------------------------------------------------------------
# The web API's own secrets and origins
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "field",
    [
        "webapi_session_key",
        "webapi_media_url_key",
        "webapi_telegram_login_key",
        "webapi_telegram_webapp_key",
        "webapi_turnstile_secret",
    ],
)
async def test_a_blank_web_secret_is_refused_in_prod(tmp_path: Path, field: str) -> None:
    message = await _refusal(make_prod_settings(tmp_path, **{field: ""}))
    assert f"{ENV_PREFIX}{field.upper()}" in message


async def test_a_placeholder_turnstile_secret_is_refused_in_prod(tmp_path: Path) -> None:
    message = await _refusal(make_prod_settings(tmp_path, webapi_turnstile_secret="changeme"))
    assert f"{ENV_PREFIX}WEBAPI_TURNSTILE_SECRET" in message


@pytest.mark.parametrize(
    "secret",
    [
        "1x0000000000000000000000000000000AA",
        "2x0000000000000000000000000000000AA",
        "3x0000000000000000000000000000000AA",
    ],
)
async def test_cloudflares_test_turnstile_secrets_are_refused_in_prod(
    tmp_path: Path, secret: str
) -> None:
    message = await _refusal(make_prod_settings(tmp_path, webapi_turnstile_secret=secret))
    assert "TEST" in message


async def test_one_key_for_sessions_and_media_is_refused_in_prod(tmp_path: Path) -> None:
    message = await _refusal(make_prod_settings(tmp_path, webapi_media_url_key=SESSION_KEY))
    assert f"{ENV_PREFIX}WEBAPI_MEDIA_URL_KEY" in message


@pytest.mark.parametrize(
    "overrides",
    [
        {"webapi_public_origin": "http://app.bayrambot.uz"},
        {"webapi_share_origin": "http://bayrambot.uz"},
    ],
)
async def test_an_http_origin_is_refused_in_prod(tmp_path: Path, overrides: dict[str, Any]) -> None:
    assert "not https" in await _refusal(make_prod_settings(tmp_path, **overrides))


# ---------------------------------------------------------------------------
# Other processes' secrets
# ---------------------------------------------------------------------------
def test_the_forbidden_list_is_derived_and_complete() -> None:
    names = set(FORBIDDEN_ENV_VARS)
    assert {f"{ENV_PREFIX}{name.upper()}" for name in VENDOR_SECRET_FIELDS} <= names
    assert f"{ENV_PREFIX}TELEGRAM_BOT_TOKEN" in names
    assert f"{ENV_PREFIX}CHECKOUTUZ_API_KEY" in names
    assert {f"{ENV_PREFIX}{name.upper()}" for name in PAYME_SECRET_FIELDS} <= names
    admin_secrets = {
        f"{ENV_PREFIX}{name.upper()}"
        for name, field in AdminSettings.model_fields.items()
        if field.annotation is SecretStr
    }
    assert admin_secrets
    assert admin_secrets <= names
    # The one foreign secret this process holds on purpose (§7 Q2).
    assert f"{ENV_PREFIX}RHMT_SECRET" not in names


@pytest.mark.parametrize("variable", FORBIDDEN_ENV_VARS)
async def test_a_foreign_secret_in_the_environment_is_refused_in_prod(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, variable: str
) -> None:
    monkeypatch.setenv(variable, "a-value-that-must-not-be-here")
    message = await _refusal(make_prod_settings(tmp_path))
    assert variable in message
    assert "a-value-that-must-not-be-here" not in message


async def test_a_foreign_secret_in_the_webapi_env_file_is_refused_in_prod(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Arrange — the file the process actually reads, in lower case (read case-insensitively).
    dotenv = tmp_path / "webapi.env"
    dotenv.write_text("bayram_telegram_bot_token=123:abc\n", encoding="utf-8")
    monkeypatch.setenv(WEBAPI_ENV_FILE_VAR, str(dotenv))

    # Act
    message = await _refusal(make_prod_settings(tmp_path))

    # Assert
    assert f"{ENV_PREFIX}TELEGRAM_BOT_TOKEN" in message
    assert "123:abc" not in message


def test_a_foreign_secret_outside_prod_is_a_warning(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setenv(f"{ENV_PREFIX}ELEVENLABS_API_KEY", "dev-shared-dotenv")
    with caplog.at_level("WARNING"):
        refuse_foreign_credentials(make_settings(tmp_path))
    assert any(r.__dict__.get("event") == "webapi.boot.foreign_env_present" for r in caplog.records)


def test_the_rahmat_secret_is_not_a_foreign_secret_here(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(f"{ENV_PREFIX}RHMT_SECRET", "issued-rahmat-secret-value")
    assert boot.present_foreign_vars() == ()
