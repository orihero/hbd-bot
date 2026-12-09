"""The welcome gift at web and Mini App sign-in (``DECISIONS.md D34``).

Who qualifies is ``tests/test_db/test_welcome_credits.py``. Here: both sign-ins answer
``welcomeCredits`` — N for the one sign-in that granted it, 0 otherwise — and a claim that
blows up still answers 200 with a working session.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

import pytest
import sqlalchemy as sa

from bayram.db.commerce_settings import append_version
from bayram.db.enums import AuditReasonCode, CreditReason
from bayram.db.models import CreditLedgerRow, WebSessionRow
from bayram.webapi.routers import auth
from tests.test_webapi.conftest import TELEGRAM_USER_ID, Wizard, sign_in
from tests.test_webapi.test_miniapp import init_data
from tests.test_webapi.test_miniapp import miniapp as miniapp

_MINIAPP_ROUTE = "/api/auth/miniapp"


async def _switch_on(wizard: Wizard, *, credits: int = 2, since: datetime | None = None) -> None:
    stamp = since if since is not None else wizard.clock.now - timedelta(hours=1)
    async with wizard.container.session_factory.begin() as session:
        await append_version(
            session,
            base_version=0,
            values={
                "welcome_credits_enabled": True,
                "welcome_credits": credits,
                "welcome_credits_since": stamp.isoformat(),
            },
            changed_keys=("welcome_credits_enabled", "welcome_credits"),
            actor_id=None,
            actor_username="owner",
            reason_code=next(iter(AuditReasonCode)),
            reason_ref=None,
            now=stamp,
        )


async def _miniapp_sign_in(wizard: Wizard, **kwargs: Any) -> dict[str, Any]:
    response = await wizard.client.post(
        _MINIAPP_ROUTE, json={"initData": init_data(auth_date=wizard.clock.now, **kwargs)}
    )
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


async def _welcome_rows(wizard: Wizard) -> list[CreditLedgerRow]:
    async with wizard.container.session_factory() as session:
        rows = await session.scalars(
            sa.select(CreditLedgerRow).where(CreditLedgerRow.reason == CreditReason.WELCOME_GRANT)
        )
        return list(rows.all())


async def test_web_sign_in_answers_zero_while_the_switch_is_off(wizard: Wizard) -> None:
    body = await sign_in(wizard)
    assert body["welcomeCredits"] == 0
    assert body["isSignedIn"] is True
    assert await _welcome_rows(wizard) == []


async def test_web_sign_in_grants_a_new_account_once(wizard: Wizard) -> None:
    await _switch_on(wizard, credits=2)

    first = await sign_in(wizard)
    second = await sign_in(wizard)

    assert first["welcomeCredits"] == 2
    assert second["welcomeCredits"] == 0
    # The existing body keys are untouched.
    assert {"isSignedIn", "telegramUserId", "csrfToken", "claimedDrafts", "channel"} <= set(first)
    (row,) = await _welcome_rows(wizard)
    assert row.telegram_user_id == TELEGRAM_USER_ID
    assert row.delta == 2


async def test_miniapp_sign_in_grants_a_new_account_once(miniapp: Wizard) -> None:  # noqa: F811
    await _switch_on(miniapp, credits=1)

    first = await _miniapp_sign_in(miniapp)
    second = await _miniapp_sign_in(miniapp)

    assert first["welcomeCredits"] == 1
    assert first["accessToken"]
    assert second["welcomeCredits"] == 0
    assert len(await _welcome_rows(miniapp)) == 1


async def test_miniapp_sign_in_answers_zero_when_off(miniapp: Wizard) -> None:  # noqa: F811
    assert (await _miniapp_sign_in(miniapp))["welcomeCredits"] == 0


async def test_an_account_older_than_the_switch_gets_nothing(wizard: Wizard) -> None:
    await sign_in(wizard)  # the users row is born now, with the switch off
    wizard.clock.now = wizard.clock.now + timedelta(minutes=5)
    await _switch_on(wizard, since=wizard.clock.now)

    assert (await sign_in(wizard))["welcomeCredits"] == 0


@pytest.mark.parametrize("route", ["web", "miniapp"])
async def test_a_claim_that_raises_still_signs_in(
    miniapp: Wizard,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    route: str,
) -> None:
    async def explode(*_: Any, **__: Any) -> Any:
        raise RuntimeError("database fell over")

    await _switch_on(miniapp)
    monkeypatch.setattr(auth, "claim_welcome_credit", explode)

    body = await (sign_in(miniapp) if route == "web" else _miniapp_sign_in(miniapp))

    assert body["welcomeCredits"] == 0
    assert body["isSignedIn"] is True
    async with miniapp.container.session_factory() as session:
        assert await session.scalar(sa.select(sa.func.count()).select_from(WebSessionRow)) == 1
