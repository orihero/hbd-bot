"""Rahmat's callback scheme is enforced in production (``WEB_AND_MINI_APP_BUILD_PLAN §4.0 F4``).

Rahmat posts the LEGACY md5 ``success`` callback with no ``status`` field. The code default is
``webhooks`` (sha1 over ``uuid``), under which every real callback fails verification and the
customer pays for nothing. In production the predicate refuses anything but ``success``; the
gateway turns that refusal into "Rahmat's callback is not attached" plus a CRITICAL line,
never into a dead gateway, because the same process serves Payme. The md5 path additionally
pins the callback to our own store. Each test below is one of: the predicate refuses in prod,
a wrong prod scheme detaches Rahmat while Payme keeps serving, a correctly configured prod
gateway attaches it, dev does not notice, and the gateway really hands the store id over.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any, Final
from uuid import uuid4

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import StaticPool

from bayram.checkout import PaymentIntent, Product
from bayram.config import ENV_PREFIX
from bayram.contracts import is_ok
from bayram.db.base import Base
from bayram.db.engine import create_session_factory
from bayram.db.payme import SqlPaymeLedger
from bayram.errors import ConfigError
from bayram.payme.app import PAYME_PATH, create_app
from bayram.payme.container import PaymeContainer, SqlRpcJournal, build_payme_container
from bayram.payme.service import PaymeService
from bayram.payme.settings import PAYME_ENV_FILE_VAR, PaymeSettings, build_payme_settings
from bayram.rhmt.ports import DEFAULT_CALLBACK_SCHEME, RHMT_PROVIDER_NAME
from bayram.rhmt.settings import (
    RHMT_ENV_FILE_VAR,
    RhmtSettings,
    refuse_an_unverifiable_callback_scheme,
)

_SECRET: Final[str] = "s3cr3t-issued-by-rahmat-do-not-log"
_STORE_ID: Final[int] = 1001
_PRICE: Final[int] = 700_000
_SCHEME_VAR: Final[str] = f"{ENV_PREFIX}RHMT_CALLBACK_SCHEME"


@pytest.fixture(autouse=True)
def _isolated_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """No developer's ``.env.rhmt``/``.env.payme`` and no exported Rahmat value decides a test."""
    monkeypatch.setenv(RHMT_ENV_FILE_VAR, str(tmp_path / "no-rhmt.env"))
    monkeypatch.setenv(PAYME_ENV_FILE_VAR, str(tmp_path / "no-payme.env"))
    for name in ("SECRET", "STORE_ID", "CALLBACK_SCHEME", "IS_SANDBOX", "ENVIRONMENT"):
        monkeypatch.delenv(f"{ENV_PREFIX}RHMT_{name}", raising=False)


# ---------------------------------------------------------------------------
# The predicate
# ---------------------------------------------------------------------------
def test_the_default_scheme_is_unchanged_for_development() -> None:
    """Changing it would re-hash every dev box's and test's callbacks; prod is guarded instead."""
    assert DEFAULT_CALLBACK_SCHEME == "webhooks"
    assert RhmtSettings(_env_file=None).rhmt_callback_scheme == "webhooks"


def test_the_webhooks_scheme_refuses_in_production() -> None:
    with pytest.raises(ConfigError, match=_SCHEME_VAR) as raised:
        refuse_an_unverifiable_callback_scheme("webhooks", is_production=True)
    assert "success" in str(raised.value)


@pytest.mark.parametrize("scheme", ["success", "SUCCESS", " success "])
def test_the_success_scheme_boots_in_production(scheme: str) -> None:
    refuse_an_unverifiable_callback_scheme(scheme, is_production=True)  # no raise


@pytest.mark.parametrize("scheme", ["webhooks", "success"])
def test_any_scheme_is_untouched_outside_production(scheme: str) -> None:
    refuse_an_unverifiable_callback_scheme(scheme, is_production=False)  # no raise


def test_the_refusal_never_carries_the_secret() -> None:
    """It names variables. A message that a journal keeps must not hold what verifies money."""
    with pytest.raises(ConfigError) as raised:
        refuse_an_unverifiable_callback_scheme("webhooks", is_production=True)
    assert _SECRET not in str(raised.value)
    assert _SECRET not in repr(raised.value.context)


# ---------------------------------------------------------------------------
# The gateway lifespan
# ---------------------------------------------------------------------------
def _gateway_settings(environment: str) -> PaymeSettings:
    return build_payme_settings(
        {
            "_env_file": None,
            "environment": environment,
            "database_url": "sqlite+aiosqlite:///:memory:",
            "payme_enabled": True,
            "payme_merchant_id": "587f72c72cac0d162c722ae2",
            "payme_merchant_key": "d4f1a9c07b2e46d8ab53c1e90f7a2b6c5d3e",
            "payme_basic_login": "Paycom",
        }
    )


@pytest.fixture
async def engine() -> AsyncIterator[AsyncEngine]:
    built = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    async with built.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    yield built
    await built.dispose()


async def _container(settings: PaymeSettings, engine: AsyncEngine) -> PaymeContainer:
    """The gateway's container over in-memory SQLite, as ``test_app`` builds it."""
    built = await build_payme_container(settings)
    sessions = create_session_factory(engine)
    ledger = SqlPaymeLedger(sessions, merchant_id=settings.payme_merchant_id)
    return PaymeContainer(
        settings=settings,
        engine=engine,
        session_factory=sessions,
        redis=built.redis,
        ledger=ledger,
        service=PaymeService(
            ledger,
            clock=built.clock,
            journal=SqlRpcJournal(sessions),
            notify=lambda _ref: asyncio.sleep(0),
            account_field=settings.payme_account_field,
            duplicate_code=settings.payme_duplicate_transaction_code,
        ),
        clock=built.clock,
    )


def _basic(login: str, key: str) -> str:
    return "Basic " + base64.b64encode(f"{login}:{key}".encode()).decode()


@pytest.mark.parametrize("scheme", ["webhooks", None], ids=["explicit-webhooks", "line-absent"])
async def test_a_wrong_scheme_in_production_detaches_rahmat_and_keeps_payme_serving(
    monkeypatch: pytest.MonkeyPatch,
    engine: AsyncEngine,
    capsys: pytest.CaptureFixture[str],
    scheme: str | None,
) -> None:
    """The blast radius is Rahmat's, not the gateway's (reviewer finding on §4.0 F4).

    ``line-absent`` is the real hazard: a host ``.env.rhmt`` that simply omits the line
    inherits ``webhooks``. Refusing the lifespan there would take the Payme Merchant API down
    with it on the next release, so instead the gateway boots, the Rahmat service is not
    attached (the callback answers 503, the F5 poll still settles), one CRITICAL line names
    the variable, and a Payme call is still answered.
    """
    # Arrange
    monkeypatch.setenv(f"{ENV_PREFIX}RHMT_SECRET", _SECRET)
    if scheme is not None:
        monkeypatch.setenv(_SCHEME_VAR, scheme)
    settings = _gateway_settings("prod")
    container = await _container(settings, engine)
    application = create_app(container=container)

    # Act
    # The lifespan configures JSON logging to stdout itself, so the journal line is read there.
    async with application.router.lifespan_context(application):
        transport = httpx.ASGITransport(app=application)
        async with httpx.AsyncClient(transport=transport, base_url="http://gw") as client:
            rhmt = await client.post("/rhmt/callback", json={"store_id": _STORE_ID})
            payme = await client.post(
                PAYME_PATH,
                content=b'{"jsonrpc":"2.0","id":7,"method":"CheckPerformTransaction",'
                b'"params":{"amount":1,"account":{}}}',
                headers={
                    "Authorization": _basic(settings.payme_basic_login, settings.merchant_key),
                    "Content-Type": "text/json; charset=UTF-8",
                },
            )
        assert getattr(application.state, "rhmt_service", None) is None

    # Assert
    assert rhmt.status_code == 503
    assert rhmt.json() == {"success": False, "error": "rhmt service not configured"}
    assert payme.status_code == 200
    assert payme.json()["id"] == 7  # answered by the Merchant API, not a transport error
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines() if line]
    critical = [line for line in lines if line.get("level") == "CRITICAL"]
    assert [line["context"]["event"] for line in critical] == [
        "rhmt.boot.callback_scheme_unverifiable"
    ]
    assert critical[0]["context"]["variables"] == [_SCHEME_VAR]
    assert _SECRET not in json.dumps(lines)
    await container.aclose()


async def test_a_gateway_without_a_rahmat_secret_is_not_asked_for_a_scheme(
    engine: AsyncEngine,
) -> None:
    """Payme alone has no Rahmat callback mounted, and so no scheme to get wrong."""
    container = await _container(_gateway_settings("prod"), engine)
    application = create_app(container=container)

    async with application.router.lifespan_context(application):
        assert getattr(application.state, "rhmt_service", None) is None

    await container.aclose()


async def test_a_correctly_configured_production_gateway_boots(
    monkeypatch: pytest.MonkeyPatch, engine: AsyncEngine
) -> None:
    monkeypatch.setenv(f"{ENV_PREFIX}RHMT_SECRET", _SECRET)
    monkeypatch.setenv(_SCHEME_VAR, "success")
    monkeypatch.setenv(f"{ENV_PREFIX}RHMT_STORE_ID", str(_STORE_ID))
    container = await _container(_gateway_settings("prod"), engine)
    application = create_app(container=container)

    async with application.router.lifespan_context(application):
        assert application.state.rhmt_service is not None

    await container.aclose()


async def test_a_development_gateway_keeps_the_webhooks_scheme(
    monkeypatch: pytest.MonkeyPatch, engine: AsyncEngine
) -> None:
    monkeypatch.setenv(f"{ENV_PREFIX}RHMT_SECRET", _SECRET)
    monkeypatch.setenv(_SCHEME_VAR, "webhooks")
    container = await _container(_gateway_settings("dev"), engine)
    application = create_app(container=container)

    async with application.router.lifespan_context(application):
        assert application.state.rhmt_service is not None

    await container.aclose()


# ---------------------------------------------------------------------------
# The gateway hands the configured store to the service
# ---------------------------------------------------------------------------
async def _open_intent(container: PaymeContainer) -> PaymentIntent:
    res = await container.ledger.open_intent(
        telegram_user_id=123456789,
        product=Product.SINGLE,
        amount_minor=_PRICE,
        currency="UZS",
        idempotency_key=f"topup:123456789:single:{uuid4().hex[:8]}",
        language="uz_latn",
        merchant_id=container.settings.payme_merchant_id,
        is_sandbox=True,
        provider=RHMT_PROVIDER_NAME,
    )
    assert is_ok(res)
    return res.value


def _legacy_callback(public_ref: str, store_id: int) -> dict[str, Any]:
    """The captured legacy shape — no ``status`` — validly signed for ``store_id``."""
    sign = hashlib.md5(f"{store_id}{public_ref}{_PRICE}{_SECRET}".encode()).hexdigest()
    return {
        "store_id": store_id,
        "amount": _PRICE,
        "invoice_id": public_ref,
        "uuid": "multicard-gw-uuid-f4",
        "sign": sign,
    }


@pytest.mark.parametrize(
    ("sent_store", "expected"),
    [
        (_STORE_ID, (200, {"success": True})),
        (2002, (400, {"success": False, "error": "invalid signature"})),
    ],
)
async def test_the_gateway_pins_legacy_callbacks_to_the_configured_store(
    monkeypatch: pytest.MonkeyPatch,
    engine: AsyncEngine,
    sent_store: int,
    expected: tuple[int, dict[str, Any]],
) -> None:
    # Arrange
    monkeypatch.setenv(f"{ENV_PREFIX}RHMT_SECRET", _SECRET)
    monkeypatch.setenv(_SCHEME_VAR, "success")
    monkeypatch.setenv(f"{ENV_PREFIX}RHMT_STORE_ID", str(_STORE_ID))
    container = await _container(_gateway_settings("dev"), engine)
    intent = await _open_intent(container)
    application = create_app(container=container)

    # Act
    async with application.router.lifespan_context(application):
        transport = httpx.ASGITransport(app=application)
        async with httpx.AsyncClient(transport=transport, base_url="http://gateway") as client:
            resp = await client.post(
                "/rhmt/callback", json=_legacy_callback(intent.public_ref, sent_store)
            )

    # Assert
    assert (resp.status_code, resp.json()) == expected
    await container.aclose()
