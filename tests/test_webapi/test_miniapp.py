"""The Mini App's identity: ``POST /api/auth/miniapp``, the bearer, its scope and its uses.

WEB_AND_MINI_APP_PLAN §0 (Mini App identity = ``initData``); WEB_AND_MINI_APP_BUILD_PLAN §4.4
and §11. ``initData`` is signed here exactly as Telegram signs it, under the test webapp key.
"""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
import sqlalchemy as sa

from bayram.app.sharing.prepared import PreparedShare
from bayram.contracts import Language, Result, SaleChannel, err, ok
from bayram.db.models import PaymentIntentRow
from bayram.db.models.user import UserRow
from bayram.db.models.web_session import WebSessionRow
from bayram.db.users_sql import ensure_user
from bayram.errors import BayramError, ErrorCode
from bayram.webapi.identity import (
    CSRF_HEADER,
    MINIAPP_SESSION_TTL,
    SESSION_COOKIE,
    VISITOR_COOKIE,
)
from bayram.webapi.telegram_webapp import INIT_DATA_MAX_AGE, sign_init_data
from tests.test_webapi.conftest import (
    LOGIN_KEY,
    SESSION_KEY,
    TELEGRAM_USER_ID,
    WEBAPP_KEY,
    Wizard,
    make_settings,
    second_browser,
    sign_in,
    use_container,
)
from tests.test_webapi.test_checkout import (
    FakeRhmtClient,
    _never_paused_rail,
    stored_draft,
)
from tests.test_webapi.test_share import _order

_ROUTE = "/api/auth/miniapp"


def init_data(*, auth_date: datetime, telegram_user_id: int = TELEGRAM_USER_ID) -> str:
    user = {"id": telegram_user_id, "first_name": "Aziz", "allows_write_to_pm": True}
    return sign_init_data(
        {
            "query_id": "AAHdF6IQAAAAAN0XohDhrOrc",
            "user": json.dumps(user, separators=(",", ":")),
            "auth_date": str(int(auth_date.timestamp())),
            "start_param": "o_0123456789abcdef01234567",
        },
        webapp_key_hex=WEBAPP_KEY,
    )


@pytest.fixture
def miniapp(wizard: Wizard, tmp_path: Path) -> Wizard:
    """The wizard's application with the Mini App's derived key configured."""
    settings = make_settings(
        tmp_path,
        webapi_session_key=SESSION_KEY,
        webapi_telegram_login_key=LOGIN_KEY,
        webapi_telegram_webapp_key=WEBAPP_KEY,
        webapi_telegram_bot_username="bayram_uzbot",
        webapi_turnstile_site_key="0x4AAAAAAAsitekey",
    )
    use_container(wizard, replace(wizard.container, settings=settings))
    return wizard


async def bearer(wizard: Wizard, **kwargs: Any) -> str:
    response = await wizard.client.post(
        _ROUTE, json={"initData": init_data(auth_date=wizard.clock.now, **kwargs)}
    )
    assert response.status_code == 200, response.text
    token: str = response.json()["accessToken"]
    return token


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _sessions(wizard: Wizard) -> list[WebSessionRow]:
    async with wizard.container.session_factory() as session:
        return list((await session.scalars(sa.select(WebSessionRow))).all())


async def _user(wizard: Wizard) -> UserRow | None:
    async with wizard.container.session_factory() as session:
        found: UserRow | None = await session.scalar(
            sa.select(UserRow).where(UserRow.telegram_user_id == TELEGRAM_USER_ID)
        )
        return found


def _no_origin(wizard: Wizard) -> Any:
    """A client on the same application that sends no ``Origin`` (some Telegram webviews)."""
    client = second_browser(wizard)
    client.headers.pop("Origin")
    return client


# ---------------------------------------------------------------------------
# The exchange
# ---------------------------------------------------------------------------
async def test_genuine_init_data_opens_a_short_bearer_session_and_sets_no_cookie(
    miniapp: Wizard,
) -> None:
    response = await miniapp.client.post(
        _ROUTE, json={"initData": init_data(auth_date=miniapp.clock.now)}
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["tokenType"] == "Bearer"
    assert body["isSignedIn"] is True
    assert body["telegramUserId"] == TELEGRAM_USER_ID
    assert body["channel"] == "miniapp"
    assert body["csrfToken"] is None
    assert body["startParam"] == "o_0123456789abcdef01234567"
    assert datetime.fromisoformat(body["expiresAt"]) == miniapp.clock.now + MINIAPP_SESSION_TTL
    assert "set-cookie" not in response.headers
    (row,) = await _sessions(miniapp)
    assert row.channel is SaleChannel.MINIAPP
    assert row.expires_at == miniapp.clock.now + MINIAPP_SESSION_TTL
    assert row.token_sha256 != body["accessToken"]


async def test_a_mini_app_sign_in_is_not_a_bot_chat(miniapp: Wizard) -> None:
    # initData proves the account, never that the customer pressed Start: fail closed.
    await bearer(miniapp)

    user = await _user(miniapp)
    assert user is not None
    assert user.bot_chat_started_at is None


async def test_a_mini_app_sign_in_keeps_an_existing_bot_chat(miniapp: Wizard) -> None:
    started = miniapp.clock.now - timedelta(days=3)
    async with miniapp.container.session_factory.begin() as session:
        await ensure_user(
            session,
            telegram_user_id=TELEGRAM_USER_ID,
            ui_language=None,
            now=started,
            is_language_authoritative=False,
            is_bot_chat=True,
        )

    await bearer(miniapp)

    user = await _user(miniapp)
    assert user is not None
    assert user.bot_chat_started_at == started


@pytest.mark.parametrize(
    "body",
    [
        pytest.param(
            {"initData": "user=%7B%22id%22%3A1%7D&auth_date=1&hash=" + "0" * 64}, id="forged"
        ),
        pytest.param({"initData": 12345}, id="not-a-string"),
        pytest.param({}, id="absent"),
        pytest.param({"initData": "x", "id": 1}, id="extra-field"),
    ],
)
async def test_forged_or_malformed_init_data_is_refused_and_opens_nothing(
    miniapp: Wizard, body: dict[str, Any]
) -> None:
    response = await miniapp.client.post(_ROUTE, json=body)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "login_invalid"
    assert await _sessions(miniapp) == []
    assert await _user(miniapp) is None


async def test_a_duplicated_hash_is_refused(miniapp: Wizard) -> None:
    raw = init_data(auth_date=miniapp.clock.now) + "&hash=" + "0" * 64

    response = await miniapp.client.post(_ROUTE, json={"initData": raw})

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "login_invalid"


async def test_expired_init_data_is_refused_as_expired(miniapp: Wizard) -> None:
    stale = miniapp.clock.now - INIT_DATA_MAX_AGE - timedelta(minutes=1)

    response = await miniapp.client.post(_ROUTE, json={"initData": init_data(auth_date=stale)})

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "login_expired"
    assert await _sessions(miniapp) == []


async def test_replayed_init_data_renews_inside_its_window_and_dies_after_it(
    miniapp: Wizard,
) -> None:
    raw = init_data(auth_date=miniapp.clock.now)

    first = await miniapp.client.post(_ROUTE, json={"initData": raw})
    miniapp.clock.now += timedelta(hours=2)  # the first bearer is long dead
    renewed = await miniapp.client.post(_ROUTE, json={"initData": raw})
    miniapp.clock.now += INIT_DATA_MAX_AGE
    replayed = await miniapp.client.post(_ROUTE, json={"initData": raw})

    assert first.status_code == renewed.status_code == 200
    assert first.json()["accessToken"] != renewed.json()["accessToken"]
    assert replayed.status_code == 401
    assert replayed.json()["error"]["code"] == "login_expired"


async def test_a_foreign_origin_is_refused_and_an_absent_one_is_accepted(
    miniapp: Wizard,
) -> None:
    raw = init_data(auth_date=miniapp.clock.now)

    foreign = await miniapp.client.post(
        _ROUTE, json={"initData": raw}, headers={"Origin": "https://evil.example"}
    )
    async with _no_origin(miniapp) as client:
        absent = await client.post(_ROUTE, json={"initData": raw})

    assert foreign.status_code == 403
    assert foreign.json()["error"]["code"] == "origin_refused"
    assert absent.status_code == 200


async def test_without_a_webapp_key_the_exchange_is_unavailable(wizard: Wizard) -> None:
    response = await wizard.client.post(
        _ROUTE, json={"initData": init_data(auth_date=wizard.clock.now)}
    )

    assert response.status_code == 503
    assert response.json()["error"]["details"]["reason"] == "miniapp_unconfigured"


# ---------------------------------------------------------------------------
# The bearer
# ---------------------------------------------------------------------------
async def test_the_bearer_reports_a_mini_app_session_with_no_csrf_token(miniapp: Wizard) -> None:
    token = await bearer(miniapp)

    body = (await miniapp.client.get("/api/auth/session", headers=_auth(token))).json()

    assert body["isSignedIn"] is True
    assert body["telegramUserId"] == TELEGRAM_USER_ID
    assert body["channel"] == "miniapp"
    assert body["csrfToken"] is None


async def test_a_bearer_write_needs_no_csrf_token_and_no_origin(miniapp: Wizard) -> None:
    token = await bearer(miniapp)

    async with _no_origin(miniapp) as client:
        response = await client.post(
            "/api/drafts", json={"occasion": "birthday"}, headers=_auth(token)
        )

    assert response.status_code == 201, response.text
    assert "set-cookie" not in response.headers  # an account's draft: no visitor cookie


async def test_a_bearer_write_from_a_foreign_origin_is_refused(miniapp: Wizard) -> None:
    token = await bearer(miniapp)

    response = await miniapp.client.post(
        "/api/drafts",
        json={"occasion": "birthday"},
        headers={**_auth(token), "Origin": "https://evil.example"},
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "origin_refused"


async def test_an_expired_bearer_is_refused_never_treated_as_anonymous(miniapp: Wizard) -> None:
    token = await bearer(miniapp)
    miniapp.clock.now += MINIAPP_SESSION_TTL + timedelta(seconds=1)

    read = await miniapp.client.get("/api/auth/session", headers=_auth(token))
    async with _no_origin(miniapp) as client:
        write = await client.post(
            "/api/drafts", json={"occasion": "birthday"}, headers=_auth(token)
        )

    assert read.status_code == write.status_code == 401
    assert read.json()["error"]["code"] == write.json()["error"]["code"] == "session_expired"
    assert read.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize(
    "header",
    [
        "Bearer",
        "Bearer ",
        "Basic dXNlcjpwYXNz",
        "Bearer not-a-token-we-minted",
        "Bearer " + "a" * 300,
    ],
)
async def test_a_malformed_or_unknown_bearer_is_refused(miniapp: Wizard, header: str) -> None:
    response = await miniapp.client.get("/api/auth/session", headers={"Authorization": header})

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "session_expired"


async def test_a_dead_bearer_does_not_fall_back_to_the_cookie_beside_it(miniapp: Wizard) -> None:
    # A signed-in web cookie in the same jar must not rescue a request whose bearer is dead.
    await sign_in(miniapp)

    response = await miniapp.client.get(
        "/api/auth/session", headers={"Authorization": "Bearer stale"}
    )

    assert response.status_code == 401


async def test_a_bearer_token_presented_as_the_cookie_is_not_a_session(miniapp: Wizard) -> None:
    token = await bearer(miniapp)
    miniapp.client.cookies.set(SESSION_COOKIE, token)

    body = (await miniapp.client.get("/api/auth/session")).json()

    assert body["isSignedIn"] is False


async def test_a_web_cookie_token_presented_as_a_bearer_is_refused(miniapp: Wizard) -> None:
    await sign_in(miniapp)
    cookie = miniapp.client.cookies.get(SESSION_COOKIE)
    assert cookie is not None

    response = await miniapp.client.get("/api/auth/session", headers=_auth(cookie))

    assert response.status_code == 401


async def test_a_bearer_reaches_only_its_own_accounts_drafts(miniapp: Wizard) -> None:
    mine = await bearer(miniapp)
    theirs = await bearer(miniapp, telegram_user_id=TELEGRAM_USER_ID + 1)
    created = await miniapp.client.post(
        "/api/drafts", json={"occasion": "birthday"}, headers=_auth(mine)
    )
    draft_id = created.json()["id"]

    own = await miniapp.client.get(f"/api/drafts/{draft_id}", headers=_auth(mine))
    other = await miniapp.client.get(f"/api/drafts/{draft_id}", headers=_auth(theirs))

    assert own.status_code == 200
    assert other.status_code == 404


async def test_a_bearer_ignores_the_visitor_cookie(miniapp: Wizard) -> None:
    # An anonymous draft in this jar stays the visitor's: the bearer neither sees nor claims it.
    anonymous = await miniapp.client.post("/api/drafts", json={"occasion": "birthday"})
    assert miniapp.client.cookies.get(VISITOR_COOKIE) is not None
    token = await bearer(miniapp)

    response = await miniapp.client.get(
        f"/api/drafts/{anonymous.json()['id']}", headers=_auth(token)
    )

    assert response.status_code == 404


async def test_signing_out_revokes_the_bearer(miniapp: Wizard) -> None:
    token = await bearer(miniapp)

    out = await miniapp.client.post("/api/auth/logout", headers=_auth(token))
    after = await miniapp.client.get("/api/auth/session", headers=_auth(token))

    assert out.status_code == 204
    assert after.status_code == 401
    (row,) = await _sessions(miniapp)
    assert row.revoked_at is not None


async def test_a_web_session_still_needs_its_csrf_token(miniapp: Wizard) -> None:
    # The bearer's CSRF exemption must not leak to the cookie.
    await sign_in(miniapp)

    response = await miniapp.client.post("/api/drafts", json={"occasion": "birthday"})

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "csrf_failed"


# ---------------------------------------------------------------------------
# The checkout records the Mini App
# ---------------------------------------------------------------------------
async def test_a_mini_app_checkout_records_the_miniapp_channel_and_returns_into_the_mini_app(
    miniapp: Wizard,
) -> None:
    rhmt = FakeRhmtClient()
    use_container(
        miniapp, replace(miniapp.container, rahmat=_never_paused_rail(miniapp.container, rhmt))
    )
    token = await bearer(miniapp)
    draft_id = await stored_draft(miniapp.container)

    response = await miniapp.client.post(
        "/api/checkout",
        json={"draftId": str(draft_id)},
        headers={**_auth(token), "Idempotency-Key": "press-0001-abcdef"},
    )

    assert response.status_code == 200, response.text
    ref = response.json()["intentRef"]
    async with miniapp.container.session_factory() as session:
        (intent,) = (await session.scalars(sa.select(PaymentIntentRow))).all()
    assert intent.channel is SaleChannel.MINIAPP
    assert intent.web_draft_id == draft_id
    assert rhmt.calls[0].return_url == f"https://t.me/bayram_uzbot/app?startapp=o_{ref}"


async def test_a_web_checkout_still_records_the_web_channel(miniapp: Wizard) -> None:
    rhmt = FakeRhmtClient()
    use_container(
        miniapp, replace(miniapp.container, rahmat=_never_paused_rail(miniapp.container, rhmt))
    )
    csrf = (await sign_in(miniapp))["csrfToken"]
    draft_id = await stored_draft(miniapp.container)

    response = await miniapp.client.post(
        "/api/checkout",
        json={"draftId": str(draft_id)},
        headers={CSRF_HEADER: csrf, "Idempotency-Key": "press-0001-abcdef"},
    )

    assert response.status_code == 200, response.text
    async with miniapp.container.session_factory() as session:
        (intent,) = (await session.scalars(sa.select(PaymentIntentRow))).all()
    assert intent.channel is SaleChannel.WEB


# ---------------------------------------------------------------------------
# shareMessage: the prepared inline message
# ---------------------------------------------------------------------------
class FakePreparer:
    def __init__(self, failure: BayramError | None = None) -> None:
        self.calls: list[dict[str, Any]] = []
        self.failure = failure

    async def prepare(
        self, *, telegram_user_id: int, share_url: str, language: Language
    ) -> Result[PreparedShare]:
        self.calls.append(
            {"telegram_user_id": telegram_user_id, "share_url": share_url, "language": language}
        )
        if self.failure is not None:
            return err(self.failure)
        return ok(
            PreparedShare("prepared-123", datetime.fromisoformat("2026-03-22T09:00:00+00:00"))
        )


def _prepared_route(order_id: UUID) -> str:
    return f"/api/orders/{order_id}/share/prepared"


async def _with_preparer(wizard: Wizard, preparer: FakePreparer | None) -> None:
    use_container(wizard, replace(wizard.container, share_preparer=preparer))


async def test_a_mini_app_owner_gets_a_prepared_message_for_the_live_link(miniapp: Wizard) -> None:
    preparer = FakePreparer()
    await _with_preparer(miniapp, preparer)
    order_id = await _order(miniapp)
    token = await bearer(miniapp)
    link = await miniapp.client.post(f"/api/orders/{order_id}/share", headers=_auth(token))
    assert link.status_code == 200, link.text

    response = await miniapp.client.post(
        _prepared_route(order_id), json={"language": "ru"}, headers=_auth(token)
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["preparedMessageId"] == "prepared-123"
    assert body["url"] == link.json()["link"]["url"]
    assert preparer.calls == [
        {
            "telegram_user_id": TELEGRAM_USER_ID,
            "share_url": link.json()["link"]["url"],
            "language": Language.RU,
        }
    ]


async def test_a_prepared_message_needs_the_share_link_turned_on_first(miniapp: Wizard) -> None:
    preparer = FakePreparer()
    await _with_preparer(miniapp, preparer)
    order_id = await _order(miniapp)
    token = await bearer(miniapp)

    response = await miniapp.client.post(_prepared_route(order_id), headers=_auth(token))

    assert response.status_code == 409
    assert response.json()["error"]["details"]["reason"] == "no_share_link"
    assert preparer.calls == []


async def test_a_web_session_cannot_prepare_a_telegram_share(miniapp: Wizard) -> None:
    preparer = FakePreparer()
    await _with_preparer(miniapp, preparer)
    order_id = await _order(miniapp)
    csrf = (await sign_in(miniapp))["csrfToken"]

    response = await miniapp.client.post(_prepared_route(order_id), headers={CSRF_HEADER: csrf})

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "miniapp_required"
    assert preparer.calls == []


async def test_another_accounts_order_cannot_be_prepared(miniapp: Wizard) -> None:
    preparer = FakePreparer()
    await _with_preparer(miniapp, preparer)
    order_id = await _order(miniapp, telegram_user_id=TELEGRAM_USER_ID + 1)
    token = await bearer(miniapp)

    response = await miniapp.client.post(_prepared_route(order_id), headers=_auth(token))

    assert response.status_code == 404
    assert preparer.calls == []


async def test_a_worker_that_cannot_prepare_is_a_503(miniapp: Wizard) -> None:
    await _with_preparer(
        miniapp, FakePreparer(BayramError("down", code=ErrorCode.UPSTREAM_TIMEOUT))
    )
    order_id = await _order(miniapp)
    token = await bearer(miniapp)
    await miniapp.client.post(f"/api/orders/{order_id}/share", headers=_auth(token))

    response = await miniapp.client.post(_prepared_route(order_id), headers=_auth(token))

    assert response.status_code == 503
    assert response.json()["error"]["details"]["reason"] == "share_unavailable"


async def test_no_preparer_wired_is_a_503(miniapp: Wizard) -> None:
    await _with_preparer(miniapp, None)
    order_id = await _order(miniapp)
    token = await bearer(miniapp)
    await miniapp.client.post(f"/api/orders/{order_id}/share", headers=_auth(token))

    response = await miniapp.client.post(_prepared_route(order_id), headers=_auth(token))

    assert response.status_code == 503
