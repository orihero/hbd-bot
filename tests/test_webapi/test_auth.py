"""``/api/auth/*``: Telegram sign-in at the pay step, the session cookie, CSRF and sign-out.

WEB_AND_MINI_APP_PLAN §0 and §7; WEB_AND_MINI_APP_BUILD_PLAN §2 and §4.4.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta
from uuid import UUID, uuid4

import httpx
import pytest
import sqlalchemy as sa
from pydantic import SecretStr

from bayram.db.models import UserRow, WebDraftRow, WebSessionRow
from bayram.webapi.identity import CSRF_HEADER, SESSION_COOKIE, VISITOR_COOKIE
from bayram.webapi.telegram_login import LOGIN_MAX_AGE
from bayram.webapi.visitor import token_digest
from tests.conftest import FIXED_NOW
from tests.test_webapi.conftest import (
    TELEGRAM_USER_ID,
    Wizard,
    second_browser,
    sign_in,
    signed_login,
    use_container,
)


def _set_cookie(response: httpx.Response, name: str) -> str:
    for header in response.headers.get_list("set-cookie"):
        if header.startswith(f"{name}="):
            return header
    raise AssertionError(f"no Set-Cookie for {name}")


async def _sessions(wizard: Wizard) -> list[WebSessionRow]:
    async with wizard.container.session_factory() as session:
        return list((await session.scalars(sa.select(WebSessionRow))).all())


async def test_an_anonymous_browser_is_not_signed_in(wizard: Wizard) -> None:
    body = (await wizard.client.get("/api/auth/session")).json()
    assert body == {
        "isSignedIn": False,
        "telegramUserId": None,
        "csrfToken": None,
        "telegramBotUsername": "bayram_uzbot",
    }


async def test_a_verified_login_opens_a_session_behind_a_host_only_cookie(wizard: Wizard) -> None:
    # Act
    response = await wizard.client.post(
        "/api/auth/telegram", json=signed_login(auth_date=FIXED_NOW, username="aziz")
    )

    # Assert — the cookie's flags, and only a digest at rest.
    assert response.status_code == 200
    body = response.json()
    assert body["isSignedIn"] is True
    assert body["telegramUserId"] == TELEGRAM_USER_ID
    assert body["csrfToken"]
    cookie = _set_cookie(response, SESSION_COOKIE).lower()
    for flag in ("httponly", "secure", "samesite=lax", "path=/"):
        assert flag in cookie
    assert "domain=" not in cookie
    token = response.cookies[SESSION_COOKIE]
    [row] = await _sessions(wizard)
    assert row.telegram_user_id == TELEGRAM_USER_ID
    assert row.token_sha256 == token_digest(token)
    assert token not in {row.token_sha256, row.csrf_token}
    assert row.expires_at > FIXED_NOW + timedelta(days=29)

    session = (await wizard.client.get("/api/auth/session")).json()
    assert session["isSignedIn"] is True
    assert session["csrfToken"] == body["csrfToken"]


async def test_a_web_sign_in_never_makes_the_account_a_broadcast_audience(wizard: Wizard) -> None:
    await sign_in(wizard)

    async with wizard.container.session_factory() as session:
        user = await session.scalar(
            sa.select(UserRow).where(UserRow.telegram_user_id == TELEGRAM_USER_ID)
        )
    assert user is not None
    assert user.bot_chat_started_at is None


async def test_a_web_sign_in_keeps_an_existing_bot_chat(wizard: Wizard) -> None:
    # Arrange — an account that already talks to the bot.
    started = FIXED_NOW - timedelta(days=40)
    async with wizard.container.session_factory.begin() as session:
        session.add(
            UserRow(
                id=uuid4(),
                telegram_user_id=TELEGRAM_USER_ID,
                ui_language="ru",
                is_blocked=False,
                last_seen_at=started,
                created_at=started,
                updated_at=started,
                bot_chat_started_at=started,
            )
        )

    # Act
    await sign_in(wizard)

    # Assert
    async with wizard.container.session_factory() as session:
        user = await session.scalar(
            sa.select(UserRow).where(UserRow.telegram_user_id == TELEGRAM_USER_ID)
        )
    assert user is not None
    assert user.bot_chat_started_at == started
    assert user.ui_language == "ru"


@pytest.mark.parametrize(
    "mutate",
    [
        pytest.param(lambda f: {**f, "id": 999}, id="another-account"),
        pytest.param(lambda f: {**f, "hash": "f" * 64}, id="forged-hash"),
        pytest.param(lambda f: {"id": f["id"]}, id="no-hash"),
    ],
)
async def test_a_forged_login_is_refused_and_opens_nothing(wizard: Wizard, mutate: object) -> None:
    fields = mutate(signed_login(auth_date=FIXED_NOW))  # type: ignore[operator]

    response = await wizard.client.post("/api/auth/telegram", json=fields)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "login_invalid"
    assert SESSION_COOKIE not in response.cookies
    assert await _sessions(wizard) == []


async def test_an_expired_login_is_refused_as_expired(wizard: Wizard) -> None:
    stale = signed_login(auth_date=FIXED_NOW - LOGIN_MAX_AGE - timedelta(minutes=1))

    response = await wizard.client.post("/api/auth/telegram", json=stale)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "login_expired"
    assert await _sessions(wizard) == []


@pytest.mark.parametrize("origin", [None, "https://evil.example", "http://127.0.0.1:8092.evil"])
async def test_sign_in_from_a_foreign_origin_is_refused(wizard: Wizard, origin: str | None) -> None:
    headers = {} if origin is None else {"Origin": origin}
    wizard.client.headers.pop("Origin", None)

    response = await wizard.client.post(
        "/api/auth/telegram", json=signed_login(auth_date=FIXED_NOW), headers=headers
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "origin_refused"
    assert await _sessions(wizard) == []


async def test_sign_in_claims_the_anonymous_draft_atomically(wizard: Wizard) -> None:
    # Arrange — a guest fills in the wizard.
    created = await wizard.client.post("/api/drafts", json={"occasion": "birthday"})
    assert created.status_code == 201
    draft_id = created.json()["id"]

    # Act
    body = await sign_in(wizard)

    # Assert — the draft is the account's now, and the visitor key is gone from it.
    assert body["claimedDrafts"] == 1
    async with wizard.container.session_factory() as session:
        row = await session.get(WebDraftRow, UUID(draft_id))
    assert row is not None
    assert row.telegram_user_id == TELEGRAM_USER_ID
    assert row.visitor_key_sha256 is None
    assert wizard.client.cookies.get(VISITOR_COOKIE) is None
    assert (await wizard.client.get(f"/api/drafts/{draft_id}")).status_code == 200


async def test_a_claimed_draft_reaches_the_account_from_another_browser(wizard: Wizard) -> None:
    draft_id = (await wizard.client.post("/api/drafts", json={})).json()["id"]
    await sign_in(wizard)

    async with second_browser(wizard) as phone:
        assert (await phone.get(f"/api/drafts/{draft_id}")).status_code == 404
        login = await phone.post(
            "/api/auth/telegram", json=signed_login(auth_date=wizard.clock.now)
        )
        assert login.json()["claimedDrafts"] == 0
        assert (await phone.get(f"/api/drafts/{draft_id}")).status_code == 200


async def test_signing_in_again_revokes_the_previous_session(wizard: Wizard) -> None:
    await sign_in(wizard)
    first_token = wizard.client.cookies[SESSION_COOKIE]

    await sign_in(wizard)

    rows = {row.token_sha256: row for row in await _sessions(wizard)}
    assert rows[token_digest(first_token)].revoked_at == FIXED_NOW
    assert rows[token_digest(wizard.client.cookies[SESSION_COOKIE])].revoked_at is None


async def test_sign_out_needs_the_csrf_token(wizard: Wizard) -> None:
    await sign_in(wizard)

    response = await wizard.client.post("/api/auth/logout")

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "csrf_failed"
    assert (await wizard.client.get("/api/auth/session")).json()["isSignedIn"] is True


async def test_sign_out_with_a_stale_csrf_token_is_refused(wizard: Wizard) -> None:
    await sign_in(wizard)

    response = await wizard.client.post("/api/auth/logout", headers={CSRF_HEADER: "x" * 43})

    assert response.status_code == 403


async def test_sign_out_revokes_the_session_for_good(wizard: Wizard) -> None:
    body = await sign_in(wizard)
    token = wizard.client.cookies[SESSION_COOKIE]

    response = await wizard.client.post(
        "/api/auth/logout", headers={CSRF_HEADER: body["csrfToken"]}
    )

    assert response.status_code == 204
    assert "max-age=0" in _set_cookie(response, SESSION_COOKIE).lower()
    [row] = await _sessions(wizard)
    assert row.revoked_at == FIXED_NOW
    # Replaying the old cookie is anonymous now.
    async with second_browser(wizard) as replayer:
        replay = await replayer.get(
            "/api/auth/session", headers={"Cookie": f"{SESSION_COOKIE}={token}"}
        )
    assert replay.json()["isSignedIn"] is False


async def test_an_expired_session_is_anonymous(wizard: Wizard) -> None:
    await sign_in(wizard)
    wizard.clock.now = FIXED_NOW + timedelta(days=31)

    assert (await wizard.client.get("/api/auth/session")).json()["isSignedIn"] is False


async def test_sign_in_without_a_login_key_is_unavailable(wizard: Wizard) -> None:
    settings = wizard.container.settings.model_copy(
        update={"webapi_telegram_login_key": SecretStr("")}
    )
    use_container(wizard, replace(wizard.container, settings=settings))

    response = await wizard.client.post(
        "/api/auth/telegram", json=signed_login(auth_date=FIXED_NOW)
    )

    assert response.status_code == 503
    assert response.json()["error"]["details"]["reason"] == "login_unconfigured"


async def test_the_sign_in_start_names_telegrams_page_for_our_bot_and_origin(
    wizard: Wizard,
) -> None:
    from urllib.parse import parse_qs, urlsplit

    settings = wizard.container.settings.model_copy(update={"webapi_telegram_bot_id": 123456789})
    use_container(wizard, replace(wizard.container, settings=settings))

    body = (await wizard.client.get("/api/auth/telegram/start")).json()

    parts = urlsplit(body["url"])
    assert (parts.scheme, parts.netloc, parts.path) == ("https", "oauth.telegram.org", "/auth")
    origin = settings.webapi_public_origin
    assert parse_qs(parts.query) == {
        "bot_id": ["123456789"],
        "origin": [origin],
        "request_access": ["write"],
        "return_to": [f"{origin}/kirish"],
    }


async def test_the_sign_in_start_is_null_without_a_bot_id(wizard: Wizard) -> None:
    body = (await wizard.client.get("/api/auth/telegram/start")).json()

    assert body == {"url": None}
