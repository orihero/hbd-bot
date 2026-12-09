"""The production refusals on free-song wiring (``WEB_AND_MINI_APP_BUILD_PLAN §4.0 F2``).

Three configurations render a song for a customer who paid nothing: the stub as the rail, a Rahmat
rail built on placeholder credentials, and a render gate that is the bare no-op provider (or a
credit-gated one over a dark meter). Each is refused at boot in production — in the bot, in the
worker, and, for the Rahmat callback secret, in the Payme gateway — and each must stay exactly as
permissive as it was everywhere else. Every test below is one of those three halves: it refuses
in prod, a correctly configured prod host boots, and dev does not notice.
"""

from __future__ import annotations

import dataclasses
import importlib
from collections.abc import Mapping
from pathlib import Path
from types import ModuleType
from typing import Any, Final

import pytest
from pydantic import SecretStr

from bayram.config import ENV_FILE_VAR, ENV_PREFIX, Settings
from bayram.errors import ConfigError
from bayram.free_song_guard import (
    RhmtCredentials,
    is_placeholder_credential,
    refuse_a_free_rail,
    refuse_a_free_render_gate,
    refuse_a_placeholder_rhmt_secret,
    refuse_placeholder_rhmt_credentials,
    resolve_rhmt_credentials,
)
from bayram.main import refuse_an_unsafe_checkout_rail
from bayram.payme.app import create_app
from bayram.payme.settings import PAYME_ENV_FILE_VAR, build_payme_settings
from bayram.rhmt.settings import RHMT_ENV_FILE_VAR, RhmtSettings
from bayram.runtime.container import build_container

_APP_ID: Final[str] = "a1b2c3d4-real-application-id"
_SECRET: Final[str] = "s3cr3t-issued-by-rahmat-do-not-log"
_STORE_ID: Final[int] = 4021
_CHECKOUTUZ_KEY: Final[str] = "cuz-live-key-for-tests"


def _rhmt(**values: Any) -> RhmtSettings:
    """A Rahmat settings model that reads no dotenv and no environment beyond ``values``."""
    return RhmtSettings(_env_file=None, **values)


def _real_rhmt() -> RhmtSettings:
    return _rhmt(
        rhmt_application_id=_APP_ID, rhmt_secret=SecretStr(_SECRET), rhmt_store_id=_STORE_ID
    )


def _prod(settings: Settings, **extra: object) -> Settings:
    """``settings`` as a correctly configured production BOT: Rahmat, an enforced meter."""
    values: dict[str, object] = {
        "environment": "prod",
        "checkout_provider": "rhmt",
        "credits_enforced": True,
        # Already required of any Payme-or-Rahmat rail in prod by the sandbox-link refusal.
        "payme_is_sandbox": False,
    }
    values.update(extra)
    return settings.model_copy(update=values)


@pytest.fixture
def isolated_env_files(settings: Settings, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Point every dotenv this code could read at nothing, so a developer's files decide no test.

    Takes ``settings`` so it runs AFTER that fixture strips the ``BAYRAM_`` variables.
    """
    monkeypatch.setenv(ENV_FILE_VAR, str(tmp_path / "no-bot.env"))
    monkeypatch.setenv(RHMT_ENV_FILE_VAR, str(tmp_path / "no-rhmt.env"))
    monkeypatch.setenv(PAYME_ENV_FILE_VAR, str(tmp_path / "no-payme.env"))


# ---------------------------------------------------------------------------
# The predicate
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "value",
    ["", "   ", None, "placeholder_secret", "placeholder_app_id", "PLACEHOLDER", "changeme"],
)
def test_blank_and_invented_values_are_placeholders(value: str | None) -> None:
    assert is_placeholder_credential(value)


@pytest.mark.parametrize("value", [_APP_ID, _SECRET, "0f9e8d7c6b5a"])
def test_an_issued_value_is_not_a_placeholder(value: str) -> None:
    assert not is_placeholder_credential(value)


def test_the_credentials_repr_never_carries_the_secret() -> None:
    credentials = RhmtCredentials(application_id=_APP_ID, secret=_SECRET, store_id=_STORE_ID)
    assert _SECRET not in repr(credentials)


def test_resolution_falls_back_to_the_bot_dotenv_exactly_as_the_builder_always_did(
    settings: Settings,
) -> None:
    """``.env.rhmt`` first, then ``Settings``, for the id and store; the secret from one place."""
    # Arrange
    in_bot_env = settings.model_copy(
        update={"rhmt_application_id": _APP_ID, "rhmt_store_id": _STORE_ID}
    )

    # Act
    credentials = resolve_rhmt_credentials(in_bot_env, _rhmt(rhmt_secret=SecretStr(_SECRET)))

    # Assert
    assert credentials == RhmtCredentials(
        application_id=_APP_ID, secret=_SECRET, store_id=_STORE_ID
    )
    assert credentials.missing() == ()


# ---------------------------------------------------------------------------
# 1. The stub as the rail, and the dark meter
# ---------------------------------------------------------------------------
def test_the_stub_rail_refuses_to_boot_in_production(settings: Settings) -> None:
    """The shipped default reports every purchase paid and takes nothing."""
    stub_in_prod = _prod(settings, checkout_provider="stub")

    with pytest.raises(ConfigError, match=f"{ENV_PREFIX}CHECKOUT_PROVIDER") as raised:
        refuse_a_free_rail(stub_in_prod)
    assert "STUB" in str(raised.value)


def test_stub_plus_checkoutuz_is_not_the_stub_and_boots_in_production(settings: Settings) -> None:
    """checkout.uz is the rail there, and it charges real cards (DECISIONS.md D28)."""
    checkoutuz_only = _prod(
        settings,
        checkout_provider="stub",
        checkoutuz_enabled=True,
        checkoutuz_api_key=_CHECKOUTUZ_KEY,
    )

    refuse_a_free_rail(checkoutuz_only)  # no raise


def test_checkoutuz_switched_on_without_its_key_is_still_the_stub(settings: Settings) -> None:
    """``wired_rails`` drops an unkeyed checkout.uz, so the stub is what would sell."""
    unkeyed = _prod(settings, checkout_provider="stub", checkoutuz_enabled=True)

    with pytest.raises(ConfigError, match="STUB"):
        refuse_a_free_rail(unkeyed)


def test_a_dark_credit_meter_refuses_to_boot_in_production(settings: Settings) -> None:
    """The worker covers every short balance with an UNENFORCED_RENDER grant."""
    dark = _prod(settings, credits_enforced=False)

    with pytest.raises(ConfigError, match=f"{ENV_PREFIX}CREDITS_ENFORCED"):
        refuse_a_free_rail(dark)


@pytest.mark.parametrize("rail", ["rhmt", "payme", "both"])
def test_every_real_rail_with_an_enforced_meter_boots_in_production(
    settings: Settings, rail: str
) -> None:
    refuse_a_free_rail(_prod(settings, checkout_provider=rail))  # no raise


@pytest.mark.parametrize("environment", ["dev", "staging"])
def test_the_stub_over_a_dark_meter_is_untouched_outside_production(
    settings: Settings, environment: str
) -> None:
    """The shipped development shape: a fresh clone sells songs end to end with no merchant."""
    shipped = settings.model_copy(
        update={"environment": environment, "checkout_provider": "stub", "credits_enforced": False}
    )

    refuse_a_free_rail(shipped)  # no raise


# ---------------------------------------------------------------------------
# 2. Placeholder Rahmat credentials
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("rail", ["rhmt", "both"])
def test_blank_rahmat_credentials_refuse_to_boot_in_production(
    settings: Settings, rail: str
) -> None:
    """Every missing value is named — all three, so the operator fixes them in one edit."""
    with pytest.raises(ConfigError) as raised:
        refuse_placeholder_rhmt_credentials(
            _prod(settings, checkout_provider=rail), rhmt_settings=_rhmt()
        )

    assert raised.value.context["variables"] == [
        f"{ENV_PREFIX}RHMT_APPLICATION_ID",
        f"{ENV_PREFIX}RHMT_SECRET",
        f"{ENV_PREFIX}RHMT_STORE_ID",
    ]


def test_the_containers_own_placeholder_strings_are_refused_too(settings: Settings) -> None:
    """A dotenv carrying the builder's fallback literally is as unissued as a blank one."""
    copied = _rhmt(
        rhmt_application_id="placeholder_app_id",
        rhmt_secret=SecretStr("placeholder_secret"),
        rhmt_store_id=_STORE_ID,
    )

    with pytest.raises(ConfigError, match=f"{ENV_PREFIX}RHMT_SECRET") as raised:
        refuse_placeholder_rhmt_credentials(_prod(settings), rhmt_settings=copied)
    assert f"{ENV_PREFIX}RHMT_STORE_ID" not in raised.value.context["variables"]


def test_the_refusal_names_variables_and_never_the_secret(settings: Settings) -> None:
    half = _rhmt(rhmt_secret=SecretStr(_SECRET), rhmt_store_id=_STORE_ID)

    with pytest.raises(ConfigError) as raised:
        refuse_placeholder_rhmt_credentials(_prod(settings), rhmt_settings=half)

    assert raised.value.context["variables"] == [f"{ENV_PREFIX}RHMT_APPLICATION_ID"]
    assert _SECRET not in str(raised.value)
    assert _SECRET not in str(raised.value.context)


def test_real_rahmat_credentials_boot_in_production(settings: Settings) -> None:
    refuse_placeholder_rhmt_credentials(_prod(settings), rhmt_settings=_real_rhmt())  # no raise


def test_a_production_host_not_selling_on_rahmat_needs_no_rahmat_file(settings: Settings) -> None:
    """Payme alone has, rightly, no ``.env.rhmt``; refusing it would tax every rail but one."""
    payme_only = _prod(settings, checkout_provider="payme", payme_merchant_id="587f72c72cac0d16")

    refuse_placeholder_rhmt_credentials(payme_only, rhmt_settings=_rhmt())  # no raise


def test_blank_rahmat_credentials_are_untouched_outside_production(settings: Settings) -> None:
    """A dev box with no ``.env.rhmt`` boots on the builder's placeholders, as it always did."""
    dev = settings.model_copy(update={"checkout_provider": "rhmt", "credits_enforced": True})

    refuse_placeholder_rhmt_credentials(dev, rhmt_settings=_rhmt())  # no raise


# ---------------------------------------------------------------------------
# 3. The no-op render gate
# ---------------------------------------------------------------------------
@dataclasses.dataclass
class _Holder:
    settings: Settings
    render_gate_is_free: bool


def test_a_no_op_render_gate_refuses_to_boot_in_production(settings: Settings) -> None:
    with pytest.raises(ConfigError, match="no-op payment provider"):
        refuse_a_free_render_gate(_Holder(_prod(settings), render_gate_is_free=True))


def test_a_credit_gated_render_gate_boots_in_production(settings: Settings) -> None:
    refuse_a_free_render_gate(_Holder(_prod(settings), render_gate_is_free=False))  # no raise


def test_a_no_op_render_gate_is_untouched_outside_production(settings: Settings) -> None:
    refuse_a_free_render_gate(_Holder(settings, render_gate_is_free=True))  # no raise


async def test_the_container_reports_its_real_render_gate(
    settings: Settings, tmp_path: Path
) -> None:
    """The property reads the gate ``_render_gate`` actually returns, not a parallel flag.

    ``build_container`` always wires the credit store, so what it builds is metered; the same
    container with the store removed is the ``credits is None`` branch, and is free.
    """
    # Arrange
    sqlite = settings.model_copy(
        update={"database_url": f"sqlite+aiosqlite:///{tmp_path / 'guard.sqlite3'}"}
    )
    container = await build_container(sqlite, data_root=tmp_path, with_providers=False)
    try:
        # Act / Assert
        assert container.render_gate_is_free is False
        assert dataclasses.replace(container, credits=None).render_gate_is_free is True
    finally:
        await container.aclose()


# ---------------------------------------------------------------------------
# The bot: the refusals ride the existing boot check
# ---------------------------------------------------------------------------
@pytest.mark.usefixtures("isolated_env_files")
def test_the_bot_boot_check_refuses_the_stub_in_production(settings: Settings) -> None:
    with pytest.raises(ConfigError, match="STUB"):
        refuse_an_unsafe_checkout_rail(_prod(settings, checkout_provider="stub"))


@pytest.mark.usefixtures("isolated_env_files")
def test_the_bot_boot_check_refuses_rahmat_with_no_rhmt_file_in_production(
    settings: Settings,
) -> None:
    """``.env.rhmt`` is read exactly as the builder reads it — here, from a path that is empty."""
    with pytest.raises(ConfigError, match=f"{ENV_PREFIX}RHMT_SECRET"):
        refuse_an_unsafe_checkout_rail(_prod(settings))


@pytest.mark.usefixtures("isolated_env_files")
def test_the_bot_boot_check_passes_a_correct_production_rahmat_host(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The shape a production host needs: Rahmat wired, its three values issued, meter on."""
    # Arrange — a real .env.rhmt, read through BAYRAM_RHMT_ENV_FILE like the host's.
    rhmt_env = tmp_path / "rhmt.env"
    rhmt_env.write_text(
        f"BAYRAM_RHMT_APPLICATION_ID={_APP_ID}\n"
        f"BAYRAM_RHMT_SECRET={_SECRET}\n"
        f"BAYRAM_RHMT_STORE_ID={_STORE_ID}\n",
        encoding="utf-8",
    )
    monkeypatch.setenv(RHMT_ENV_FILE_VAR, str(rhmt_env))

    # Act / Assert — no raise.
    refuse_an_unsafe_checkout_rail(_prod(settings))


@pytest.mark.usefixtures("isolated_env_files")
def test_the_bot_boot_check_is_unchanged_in_development(settings: Settings) -> None:
    """The shipped dev shape — stub, dark meter, no ``.env.rhmt`` — still boots."""
    refuse_an_unsafe_checkout_rail(settings.model_copy(update={"credits_enforced": False}))


# ---------------------------------------------------------------------------
# The worker
# ---------------------------------------------------------------------------
@pytest.fixture
def worker_module(
    settings: Settings,
    settings_env: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> ModuleType:
    """``bayram.worker``, imported under a valid environment.

    It reads its settings at IMPORT time (that is how ARQ's CLI finds ``WorkerSettings``), so a
    module-level import would make this whole file depend on the developer's shell. Each test
    then replaces ``_SETTINGS`` with the configuration it is about.
    """
    for name, value in settings_env.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv(ENV_FILE_VAR, str(tmp_path / "no-bot.env"))
    return importlib.import_module("bayram.worker")


async def test_the_worker_refuses_the_stub_in_production_before_opening_anything(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, worker_module: ModuleType
) -> None:
    """The refusal runs before ``verify_host`` and before any pool: nothing is left to close."""
    # Arrange
    monkeypatch.setattr(worker_module, "_SETTINGS", _prod(settings, checkout_provider="stub"))

    def _must_not_run(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("the worker opened something before refusing")

    monkeypatch.setattr(worker_module, "verify_host", _must_not_run)
    monkeypatch.setattr(worker_module, "build_container", _must_not_run)

    # Act / Assert
    with pytest.raises(ConfigError, match="STUB"):
        await worker_module.build_dependencies()


async def test_the_worker_refuses_a_dark_meter_in_production(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, worker_module: ModuleType
) -> None:
    """The WORKER reads ``credits_enforced``; the bot's refusal of it never ran here."""
    monkeypatch.setattr(worker_module, "_SETTINGS", _prod(settings, credits_enforced=False))

    with pytest.raises(ConfigError, match=f"{ENV_PREFIX}CREDITS_ENFORCED"):
        await worker_module.build_dependencies()


class _FakeContainer:
    def __init__(self, settings: Settings, *, is_free: bool) -> None:
        self.settings = settings
        self.render_gate_is_free = is_free
        self.closed = False

    async def aclose(self) -> None:
        self.closed = True


def _worker_with(
    worker_module: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    settings: Settings,
    container: _FakeContainer,
) -> None:
    """The worker's boot with the host check and the container stubbed out. No Redis is opened:
    ``use_fake_providers`` is what skips the pool, and nothing else reads it here."""
    monkeypatch.setattr(
        worker_module, "_SETTINGS", settings.model_copy(update={"use_fake_providers": True})
    )
    monkeypatch.setattr(worker_module, "verify_host", lambda _settings: None)

    async def _build(*_args: object, **_kwargs: object) -> _FakeContainer:
        return container

    monkeypatch.setattr(worker_module, "build_container", _build)


async def test_the_worker_refuses_a_no_op_render_gate_in_production_and_closes_it(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, worker_module: ModuleType
) -> None:
    # Arrange
    prod = _prod(settings)
    container = _FakeContainer(prod, is_free=True)
    _worker_with(worker_module, monkeypatch, prod, container)

    # Act / Assert
    with pytest.raises(ConfigError, match="no-op payment provider"):
        await worker_module.build_dependencies()
    assert container.closed


async def test_a_correct_production_worker_boots_without_reading_rahmat(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, worker_module: ModuleType
) -> None:
    """Rahmat wired, NO ``.env.rhmt`` reachable: the worker never sells, so it does not care."""
    # Arrange
    monkeypatch.setenv(RHMT_ENV_FILE_VAR, str(tmp_path / "no-rhmt.env"))
    prod = _prod(settings)
    container = _FakeContainer(prod, is_free=False)
    _worker_with(worker_module, monkeypatch, prod, container)

    # Act
    built: Mapping[str, Any] = await worker_module.build_dependencies()

    # Assert
    assert built["container"] is container
    assert not container.closed
    await built["bot"].session.close()


# ---------------------------------------------------------------------------
# The Payme gateway — its half is the Rahmat CALLBACK secret
# ---------------------------------------------------------------------------
def test_a_placeholder_callback_secret_refuses_in_production() -> None:
    with pytest.raises(ConfigError, match=f"{ENV_PREFIX}RHMT_SECRET"):
        refuse_a_placeholder_rhmt_secret("placeholder_secret", is_production=True)


@pytest.mark.parametrize("secret", ["", _SECRET])
def test_a_blank_or_issued_callback_secret_boots_in_production(secret: str) -> None:
    """Blank leaves the route unmounted (a lost payment, F5) — it cannot grant a song."""
    refuse_a_placeholder_rhmt_secret(secret, is_production=True)  # no raise


def test_a_placeholder_callback_secret_is_untouched_outside_production() -> None:
    refuse_a_placeholder_rhmt_secret("placeholder_secret", is_production=False)  # no raise


def _gateway_settings(environment: str) -> Any:
    return build_payme_settings(
        {
            "_env_file": None,
            "environment": environment,
            "database_url": "sqlite+aiosqlite:///:memory:",
            "payme_enabled": True,
            "payme_merchant_id": "587f72c72cac0d162c722ae2",
            "payme_merchant_key": "d4f1a9c07b2e46d8ab53c1e90f7a2b6c5d3e",
        }
    )


@pytest.mark.usefixtures("isolated_env_files")
async def test_the_gateway_lifespan_refuses_a_placeholder_rahmat_secret_in_production(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Refused before the container is built, so a refusing gateway opens no pool."""
    # Arrange
    monkeypatch.setenv(f"{ENV_PREFIX}RHMT_SECRET", "placeholder_secret")
    application = create_app(_gateway_settings("prod"))

    # Act / Assert
    with pytest.raises(ConfigError, match=f"{ENV_PREFIX}RHMT_SECRET"):
        async with application.router.lifespan_context(application):
            pass  # pragma: no cover - the refusal is the assertion
