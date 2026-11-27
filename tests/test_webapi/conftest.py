"""Fixtures for the web API: settings with no dotenv, a production-valid baseline, a client.

Nothing here touches the network, Redis or Postgres: the database is a SQLite file in
``tmp_path`` built by the container's own schema shortcut, and Redis is a lazy client that is
only ever pinged by the one readiness test that wants it down.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import datetime
from pathlib import Path
from typing import Any, Final

import httpx
import pytest
from fastapi import FastAPI

from bayram.rhmt.settings import RHMT_ENV_FILE_VAR, RhmtSettings
from bayram.webapi.app import create_app
from bayram.webapi.boot import FORBIDDEN_ENV_VARS
from bayram.webapi.container import WebApiContainer, build_webapi_container
from bayram.webapi.settings import WEBAPI_ENV_FILE_VAR, WebApiSettings, build_webapi_settings
from tests.conftest import FIXED_NOW

#: Two different, invented, 64-character signing keys.
SESSION_KEY: Final[str] = "invented-session-signing-key-0123456789abcdefghij"
MEDIA_KEY: Final[str] = "invented-media-url-signing-key-9876543210zyxwvuts"
LOGIN_KEY: Final[str] = "a1" * 32
WEBAPP_KEY: Final[str] = "b2" * 32
TURNSTILE_SECRET: Final[str] = "0x4AAAAAAAinventedTurnstileSecretValue"

#: The production configuration every refusal test starts from and breaks ONE thing in.
PROD_VALUES: Final[dict[str, Any]] = {
    "environment": "prod",
    "checkout_provider": "rhmt",
    "credits_enforced": True,
    "rhmt_is_sandbox": False,
    "webapi_public_origin": "https://app.bayrambot.uz",
    "webapi_share_origin": "https://bayrambot.uz",
    "webapi_session_key": SESSION_KEY,
    "webapi_media_url_key": MEDIA_KEY,
    "webapi_telegram_login_key": LOGIN_KEY,
    "webapi_telegram_webapp_key": WEBAPP_KEY,
    "webapi_turnstile_secret": TURNSTILE_SECRET,
}


class Clock:
    """A settable clock the media route reads through the container."""

    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture(autouse=True)
def _isolated_environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """No dotenv on any machine, and no foreign secret exported by the developer's shell."""
    monkeypatch.setenv(WEBAPI_ENV_FILE_VAR, str(tmp_path / "absent-webapi.env"))
    monkeypatch.setenv(RHMT_ENV_FILE_VAR, str(tmp_path / "absent-rhmt.env"))
    for name in FORBIDDEN_ENV_VARS:
        monkeypatch.delenv(name, raising=False)


def make_settings(tmp_path: Path, **overrides: Any) -> WebApiSettings:
    values: dict[str, Any] = {
        "_env_file": None,
        "database_url": f"sqlite+aiosqlite:///{tmp_path / 'webapi.db'}",
        "webapi_enabled": True,
        "webapi_data_root": tmp_path / "var",
        "webapi_media_url_key": MEDIA_KEY,
    }
    values.update(overrides)
    return build_webapi_settings(values)


def make_prod_settings(tmp_path: Path, **overrides: Any) -> WebApiSettings:
    return make_settings(tmp_path, **{**PROD_VALUES, **overrides})


def make_rhmt(**overrides: Any) -> RhmtSettings:
    values: dict[str, Any] = {
        "_env_file": None,
        "rhmt_application_id": "issued-application-id",
        "rhmt_secret": "issued-rahmat-secret-value",
        "rhmt_store_id": 42,
        "rhmt_is_sandbox": False,
    }
    values.update(overrides)
    return RhmtSettings(**values)


@pytest.fixture
def clock() -> Clock:
    return Clock(FIXED_NOW)


@pytest.fixture
def settings(tmp_path: Path) -> WebApiSettings:
    return make_settings(tmp_path, webapi_probe_token="a-monitor-token")


@pytest.fixture
async def container(settings: WebApiSettings, clock: Clock) -> AsyncIterator[WebApiContainer]:
    built = await build_webapi_container(settings, clock=clock)
    yield built
    await built.aclose()


async def open_client(application: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    """Enter the lifespan in fixture setup (``configure_logging`` would eat caplog otherwise)."""
    async with application.router.lifespan_context(application):
        transport = httpx.ASGITransport(app=application, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url="http://webapi") as opened:
            yield opened


@pytest.fixture
async def client(container: WebApiContainer) -> AsyncIterator[httpx.AsyncClient]:
    async for opened in open_client(create_app(container=container)):
        yield opened
