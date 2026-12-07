"""``WebApiSettings``: its own env file, its secrets masked, its values validated.

WEB_AND_MINI_APP_BUILD_PLAN §4.5.
"""

from __future__ import annotations

import hashlib
import hmac
import re
from pathlib import Path

import pytest
from pydantic import SecretStr

from bayram.config import ENV_PREFIX, DomainSettings
from bayram.errors import ConfigError
from bayram.webapi.settings import (
    WEBAPI_ENV_FILE,
    WEBAPI_ENV_FILE_VAR,
    WEBAPI_SECRET_FIELDS,
    WebApiSettings,
    build_webapi_settings,
    derive_telegram_keys,
    webapi_env_file,
)
from tests.test_webapi.conftest import MEDIA_KEY, SESSION_KEY, make_settings

_REPO_ROOT = Path(__file__).resolve().parents[2]


def test_it_extends_the_domain_settings() -> None:
    assert issubclass(WebApiSettings, DomainSettings)


def test_the_env_file_is_its_own_and_comes_from_the_process_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(WEBAPI_ENV_FILE_VAR, raising=False)
    assert webapi_env_file() == WEBAPI_ENV_FILE == ".env.webapi"
    monkeypatch.setenv(WEBAPI_ENV_FILE_VAR, "/etc/bayram/webapi.env")
    assert webapi_env_file() == "/etc/bayram/webapi.env"


def test_the_env_file_is_read(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    # Arrange
    dotenv = tmp_path / "webapi.env"
    dotenv.write_text(
        "BAYRAM_DATABASE_URL=sqlite+aiosqlite:///x.db\nBAYRAM_WEBAPI_PROBE_TOKEN=from-the-file\n",
        encoding="utf-8",
    )
    monkeypatch.setenv(WEBAPI_ENV_FILE_VAR, str(dotenv))

    # Act
    settings = build_webapi_settings()

    # Assert
    assert settings.webapi_probe_token == "from-the-file"


def test_every_secret_is_a_secret_str_and_never_dumped(tmp_path: Path) -> None:
    settings = make_settings(tmp_path, webapi_session_key=SESSION_KEY)
    for name in WEBAPI_SECRET_FIELDS:
        assert WebApiSettings.model_fields[name].annotation is SecretStr, name
    dumped = settings.model_dump_json()
    assert SESSION_KEY not in dumped
    assert MEDIA_KEY not in dumped
    assert SESSION_KEY not in repr(settings)


def test_every_secret_shaped_field_is_on_the_secret_list() -> None:
    shaped = {
        name
        for name in WebApiSettings.model_fields
        if re.search(r"(key|secret|token)$", name) and name.startswith("webapi_")
    }
    # The probe token is a monitor's shared word, not a credential (as on admin and payme), and
    # the Turnstile SITE key is public by design.
    assert shaped - {"webapi_probe_token", "webapi_turnstile_site_key"} == set(WEBAPI_SECRET_FIELDS)


def test_a_short_signing_key_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ConfigError) as caught:
        make_settings(tmp_path, webapi_session_key="too-short")
    assert f"{ENV_PREFIX}WEBAPI_SESSION_KEY" in caught.value.operator_message
    assert "too-short" not in caught.value.operator_message


def test_a_bot_token_pasted_as_a_telegram_key_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ConfigError) as caught:
        make_settings(tmp_path, webapi_telegram_login_key="123456:AAE-the-raw-bot-token")
    assert f"{ENV_PREFIX}WEBAPI_TELEGRAM_LOGIN_KEY" in caught.value.operator_message
    assert "AAE-the-raw-bot-token" not in caught.value.operator_message


@pytest.mark.parametrize(
    "origin",
    ["https://app.bayrambot.uz/", "https://app.bayrambot.uz/m", "HTTPS://APP.X", "ftp://x"],
)
def test_an_origin_with_a_path_or_odd_scheme_is_refused(tmp_path: Path, origin: str) -> None:
    with pytest.raises(ConfigError):
        make_settings(tmp_path, webapi_public_origin=origin)


@pytest.mark.parametrize("override", [{"log_level": "DEBUG"}, {"is_debug": True}])
def test_debug_logging_is_refused_in_prod(tmp_path: Path, override: dict[str, object]) -> None:
    with pytest.raises(ConfigError) as caught:
        make_settings(tmp_path, environment="prod", **override)
    assert "DEBUG" in caught.value.operator_message


def test_debug_is_allowed_in_dev(tmp_path: Path) -> None:
    assert make_settings(tmp_path, log_level="DEBUG").log_level == "DEBUG"


def test_an_unknown_environment_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ConfigError):
        make_settings(tmp_path, environment="production")


def test_the_derived_telegram_keys_are_the_ones_telegram_documents() -> None:
    token = "123456:ABC-invented"
    login_key, webapp_key = derive_telegram_keys(token)
    assert login_key == hashlib.sha256(token.encode()).hexdigest()
    assert webapp_key == hmac.new(b"WebAppData", token.encode(), hashlib.sha256).hexdigest()
    assert token not in login_key + webapp_key


def test_derived_keys_are_accepted_by_the_settings(tmp_path: Path) -> None:
    login_key, webapp_key = derive_telegram_keys("123456:ABC-invented")
    settings = make_settings(
        tmp_path, webapi_telegram_login_key=login_key, webapi_telegram_webapp_key=webapp_key
    )
    assert settings.secret("webapi_telegram_webapp_key") == webapp_key


def test_the_share_origin_defaults_to_the_public_one(tmp_path: Path) -> None:
    settings = make_settings(tmp_path, webapi_public_origin="https://app.example.uz")
    assert settings.share_origin == "https://app.example.uz"


def test_every_variable_is_documented_in_the_env_example() -> None:
    """The ``.env.example`` web API section names every field this model declares itself."""
    text = (_REPO_ROOT / ".env.example").read_text(encoding="utf-8")
    section = text[text.index("Web + Mini App API (bayram-webapi)") :]
    own = set(WebApiSettings.model_fields) - set(DomainSettings.model_fields)
    # The three Rahmat mirrors are documented in the bot's Rahmat section above, under the
    # same names, and listed by name in this section's MIRROR paragraph.
    for name in own:
        assert f"{ENV_PREFIX}{name.upper()}" in section, name


def test_the_derive_keys_cli_prints_two_env_lines_and_never_the_token(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import io

    from bayram.webapi import derive_keys

    monkeypatch.setattr("sys.stdin", io.StringIO("123456:ABC-invented\n"))
    assert derive_keys.main() == 0
    out = capsys.readouterr().out
    login_key, webapp_key = derive_telegram_keys("123456:ABC-invented")
    assert out.splitlines() == [
        f"{ENV_PREFIX}WEBAPI_TELEGRAM_LOGIN_KEY={login_key}",
        f"{ENV_PREFIX}WEBAPI_TELEGRAM_WEBAPP_KEY={webapp_key}",
    ]
    assert "ABC-invented" not in out


def test_the_derive_keys_cli_refuses_an_empty_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import io

    from bayram.webapi import derive_keys

    monkeypatch.setattr("sys.stdin", io.StringIO("\n"))
    assert derive_keys.main() == 2
