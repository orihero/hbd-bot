"""Fixtures for the web API: settings with no dotenv, a production-valid baseline, a client.

Nothing here touches the network, Redis or Postgres: the database is a SQLite file in
``tmp_path`` built by the container's own schema shortcut, and Redis is a lazy client that is
only ever pinged by the one readiness test that wants it down.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Any, Final

import httpx
import pytest
from fastapi import FastAPI

from bayram.contracts import Brief, LyricDraft, Result, err, ok
from bayram.errors import BayramError
from bayram.rhmt.settings import RHMT_ENV_FILE_VAR, RhmtSettings
from bayram.webapi.app import create_app
from bayram.webapi.boot import FORBIDDEN_ENV_VARS
from bayram.webapi.container import WebApiContainer, build_webapi_container
from bayram.webapi.settings import WEBAPI_ENV_FILE_VAR, WebApiSettings, build_webapi_settings
from bayram.webapi.telegram_login import sign_login_fields
from bayram.webapi.turnstile import TurnstileOutcome
from tests.conftest import FIXED_NOW, make_lyrics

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


# ---------------------------------------------------------------------------
# M1: the wizard API (auth, catalog, drafts, lyrics)
# ---------------------------------------------------------------------------
#: Where the test client pretends to be. https, so the ``Secure`` cookies travel back.
WIZARD_BASE_URL: Final[str] = "https://app.test"
#: The dev settings' public origin — the ``Origin`` every accepted write carries.
ORIGIN: Final[str] = "http://127.0.0.1:8092"
TELEGRAM_USER_ID: Final[int] = 424242


class FakeCounters:
    """An in-memory :class:`bayram.webapi.limiter.CounterStore`; ``is_down`` raises like Redis."""

    def __init__(self) -> None:
        self.counts: dict[str, int] = {}
        self.is_down = False

    async def hit(self, key: str, *, ttl_s: int) -> int:
        if self.is_down:
            raise ConnectionError("redis is down")
        self.counts[key] = self.counts.get(key, 0) + 1
        return self.counts[key]


class FakeTurnstile:
    """Answers ``outcome`` and records each token it was shown."""

    def __init__(self, outcome: TurnstileOutcome = TurnstileOutcome.PASSED) -> None:
        self.outcome = outcome
        self.tokens: list[str | None] = []

    async def verify(self, token: str | None, *, remote_ip: str | None) -> TurnstileOutcome:
        self.tokens.append(token)
        if not token:
            return TurnstileOutcome.FAILED
        return self.outcome


class FakeWriter:
    """A lyric writer that writes ``make_lyrics()`` (or fails), counting its calls."""

    def __init__(self) -> None:
        self.calls: list[Brief] = []
        self.failure: BayramError | None = None
        #: Runs mid-write — a second tab writing the draft while the vendor thinks.
        self.during: Callable[[], Awaitable[None]] | None = None

    async def write_lyrics(self, brief: Brief) -> Result[LyricDraft]:
        self.calls.append(brief)
        if self.during is not None:
            await self.during()
        if self.failure is not None:
            return err(self.failure)
        name = brief.recipient.display if brief.recipient is not None else None
        return ok(make_lyrics(name_display=name, language=brief.output_language))


@dataclass
class Wizard:
    """Everything a wizard test drives: the client, the container and its fakes."""

    client: httpx.AsyncClient
    application: FastAPI
    container: WebApiContainer
    clock: Clock
    counters: FakeCounters
    turnstile: FakeTurnstile
    writer: FakeWriter


def signed_login(
    *, telegram_user_id: int = TELEGRAM_USER_ID, auth_date: datetime, **extra: str
) -> dict[str, Any]:
    """A Login Widget payload signed with the test login key, as Telegram would sign it."""
    fields: dict[str, Any] = {
        "id": telegram_user_id,
        "first_name": "Aziz",
        "auth_date": int(auth_date.timestamp()),
        **extra,
    }
    as_text = {key: str(value) for key, value in fields.items()}
    fields["hash"] = sign_login_fields(as_text, login_key_hex=LOGIN_KEY)
    return fields


@pytest.fixture
async def wizard(tmp_path: Path, clock: Clock) -> AsyncIterator[Wizard]:
    settings = make_settings(
        tmp_path,
        webapi_session_key=SESSION_KEY,
        webapi_telegram_login_key=LOGIN_KEY,
        webapi_telegram_bot_username="bayram_uzbot",
        webapi_turnstile_site_key="0x4AAAAAAAsitekey",
    )
    built = await build_webapi_container(settings, clock=clock)
    counters, turnstile, writer = FakeCounters(), FakeTurnstile(), FakeWriter()
    container = replace(built, counters=counters, turnstile=turnstile, lyric_writer=writer)
    try:
        application = create_app(container=container)
        async with application.router.lifespan_context(application):
            transport = httpx.ASGITransport(app=application, raise_app_exceptions=False)
            async with httpx.AsyncClient(
                transport=transport, base_url=WIZARD_BASE_URL, headers={"Origin": ORIGIN}
            ) as opened:
                yield Wizard(opened, application, container, clock, counters, turnstile, writer)
    finally:
        await built.aclose()


def use_container(wizard: Wizard, container: WebApiContainer) -> None:
    """Swap the container the running application reads (a fake, a broken setting)."""
    wizard.application.state.container = container
    wizard.container = container


def second_browser(wizard: Wizard) -> httpx.AsyncClient:
    """Another browser on the same application: its own cookie jar, the same origin."""
    transport = httpx.ASGITransport(app=wizard.application, raise_app_exceptions=False)
    return httpx.AsyncClient(
        transport=transport, base_url=WIZARD_BASE_URL, headers={"Origin": ORIGIN}
    )


async def sign_in(wizard: Wizard, **login: Any) -> dict[str, Any]:
    """Sign the test client in; returns the body (with ``csrfToken``)."""
    response = await wizard.client.post(
        "/api/auth/telegram", json=signed_login(auth_date=wizard.clock.now, **login)
    )
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body
