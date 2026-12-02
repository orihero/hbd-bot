"""``/api/drafts``: anonymous drafts, validation through the app layer, optimistic versions.

WEB_AND_MINI_APP_BUILD_PLAN §4.1 and §4.4.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

import httpx
import pytest
import sqlalchemy as sa

from bayram.app.drafts.web_document import WebDraftDocument
from bayram.contracts import is_ok
from bayram.db.models import WebDraftRow
from bayram.webapi.identity import CSRF_HEADER, VISITOR_COOKIE, VISITOR_TTL
from tests.test_webapi.conftest import Wizard, second_browser, sign_in

_COMPLETE: dict[str, Any] = {
    "occasion": "birthday",
    "genre": "pop",
    "vocalGender": "female",
    "recipientName": "Gulnora",
    "note": "She loves tea",
    "outputLanguage": "uz_latn",
}


async def _create(wizard: Wizard, **answers: Any) -> dict[str, Any]:
    response = await wizard.client.post("/api/drafts", json=answers)
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


async def _row(wizard: Wizard, draft_id: str) -> WebDraftRow:
    async with wizard.container.session_factory() as session:
        row = await session.get(WebDraftRow, UUID(draft_id))
    assert row is not None
    return row


async def test_a_guest_draft_is_owned_by_a_signed_visitor_cookie(wizard: Wizard) -> None:
    response = await wizard.client.post("/api/drafts", json={"occasion": "birthday"})

    assert response.status_code == 201
    body = response.json()
    assert body["version"] == 1
    assert body["step"] == "occasion"
    assert body["answers"]["occasion"] == "birthday"
    cookie = wizard.client.cookies[VISITOR_COOKIE]
    row = await _row(wizard, body["id"])
    assert row.telegram_user_id is None
    assert row.visitor_key_sha256 is not None
    assert cookie.split(".")[0] not in row.visitor_key_sha256


async def test_the_payload_is_the_document_not_new_draft_fields(wizard: Wizard) -> None:
    body = await _create(wizard, **_COMPLETE)

    row = await _row(wizard, body["id"])

    assert set(row.payload) == {"schema", "draft", "step", "renderOrderId"}
    decoded = WebDraftDocument.from_payload(row.payload)
    assert is_ok(decoded)
    assert decoded.value.draft.recipient is not None
    assert decoded.value.draft.recipient.display == "Gulnora"
    assert len(decoded.value.draft.session_id) == 32


async def test_a_second_draft_reuses_the_visitor_cookie(wizard: Wizard) -> None:
    await _create(wizard)
    cookie = wizard.client.cookies[VISITOR_COOKIE]

    response = await wizard.client.post("/api/drafts", json={})

    # Re-issued with the SAME value (a fresh lifetime, not a new identity).
    assert response.cookies.get(VISITOR_COOKIE) == cookie
    assert wizard.client.cookies[VISITOR_COOKIE] == cookie


def _visitor_set_cookie(response: httpx.Response) -> str:
    headers = [h for h in response.headers.get_list("set-cookie") if h.startswith(VISITOR_COOKIE)]
    assert len(headers) == 1, response.headers
    header: str = headers[0]
    return header


async def test_every_guest_write_restarts_the_visitor_cookie_lifetime(wizard: Wizard) -> None:
    # Arrange — the draft's own expiry restarts on every save; the cookie must keep pace.
    draft = await _create(wizard)
    cookie = wizard.client.cookies[VISITOR_COOKIE]

    response = await wizard.client.patch(
        f"/api/drafts/{draft['id']}", json={"version": 1, "occasion": "birthday"}
    )

    assert response.status_code == 200
    header = _visitor_set_cookie(response)
    assert f"{VISITOR_COOKIE}={cookie}" in header
    assert f"Max-Age={int(VISITOR_TTL.total_seconds())}" in header
    assert "HttpOnly" in header
    assert "Secure" in header


async def test_a_refused_or_forged_write_does_not_reissue_the_cookie(wizard: Wizard) -> None:
    draft = await _create(wizard)

    stale = await wizard.client.patch(
        f"/api/drafts/{draft['id']}", json={"version": 9, "occasion": "birthday"}
    )
    async with second_browser(wizard) as other:
        forged = await other.post(
            "/api/drafts", json={}, headers={"Cookie": f"{VISITOR_COOKIE}=abc.forged"}
        )

    assert stale.status_code == 409
    assert VISITOR_COOKIE not in stale.cookies
    # A forged cookie is not echoed back: the caller is minted a new identity instead.
    assert forged.status_code == 201
    assert forged.cookies.get(VISITOR_COOKIE) not in (None, "abc.forged")


async def test_a_forged_visitor_cookie_owns_nothing(wizard: Wizard) -> None:
    draft_id = (await _create(wizard))["id"]
    token = wizard.client.cookies[VISITOR_COOKIE].split(".")[0]

    async with second_browser(wizard) as other:
        forged = await other.get(
            f"/api/drafts/{draft_id}", headers={"Cookie": f"{VISITOR_COOKIE}={token}.forged"}
        )
        stranger = await other.get(f"/api/drafts/{draft_id}")

    assert forged.status_code == 404
    assert stranger.status_code == 404


async def test_an_unknown_draft_is_404(wizard: Wizard) -> None:
    await _create(wizard)
    response = await wizard.client.get("/api/drafts/00000000-0000-0000-0000-000000000000")
    assert response.status_code == 404


async def test_patch_walks_the_wizard_and_bumps_the_version(wizard: Wizard) -> None:
    draft = await _create(wizard, occasion="birthday")

    response = await wizard.client.patch(
        f"/api/drafts/{draft['id']}", json={"version": 1, **_COMPLETE, "step": "lyrics"}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["version"] == 2
    assert body["answers"]["recipientName"] == "Gulnora"
    assert body["missing"] == []
    # No lyric yet: resolve_step sends LYRICS back to the language question, as the bot does.
    assert body["step"] == "output_language"
    assert body["isComplete"] is False


async def test_a_stale_version_is_a_conflict_and_writes_nothing(wizard: Wizard) -> None:
    draft = await _create(wizard)
    url = f"/api/drafts/{draft['id']}"
    assert (await wizard.client.patch(url, json={"version": 1, "genre": "rock"})).status_code == 200

    response = await wizard.client.patch(url, json={"version": 1, "genre": "pop"})

    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "version_conflict"
    assert error["details"]["version"] == 2
    assert (await wizard.client.get(url)).json()["answers"]["genre"] == "rock"


@pytest.mark.parametrize(
    ("answers", "field", "reason"),
    [
        ({"occasion": "teachers_day"}, "occasion", "not_offered"),
        ({"note": "/start"}, "note", "not_an_answer"),
        ({"note": "x" * 601}, "note", "too_long"),
        ({"recipientName": "Bekzod123"}, "recipientName", None),
        ({"recipientName": "a b c d e f"}, "recipientName", "too_many_words"),
        ({"step": "name_confirm"}, "step", "not_a_step"),
    ],
)
async def test_an_answer_the_bot_refuses_is_refused_here(
    wizard: Wizard, answers: dict[str, Any], field: str, reason: str | None
) -> None:
    draft = await _create(wizard)

    response = await wizard.client.patch(
        f"/api/drafts/{draft['id']}", json={"version": 1, **answers}
    )

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "draft_invalid"
    assert error["details"]["field"] == field
    if reason is not None:
        assert error["details"]["reason"] == reason
    assert (await _row(wizard, draft["id"])).version == 1


async def test_a_too_long_note_carries_the_bots_message_key_and_limit(wizard: Wizard) -> None:
    draft = await _create(wizard)

    response = await wizard.client.patch(
        f"/api/drafts/{draft['id']}", json={"version": 1, "note": "x" * 601}
    )

    details = response.json()["error"]["details"]
    assert details["messageKey"] == "wizard.note.too_long"
    assert details["limit"] == 600


async def test_a_create_with_a_retired_occasion_is_refused(wizard: Wizard) -> None:
    response = await wizard.client.post("/api/drafts", json={"occasion": "teachers_day"})
    assert response.status_code == 422


async def test_an_unknown_field_is_a_validation_failure(wizard: Wizard) -> None:
    response = await wizard.client.post("/api/drafts", json={"lyricWrites": 0})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_failed"


async def test_changing_an_answer_drops_a_written_lyric(wizard: Wizard) -> None:
    draft = await _create(wizard, **_COMPLETE)
    written = await wizard.client.post(
        f"/api/drafts/{draft['id']}/lyrics", json={"version": 1, "turnstileToken": "ok"}
    )
    assert written.json()["lyrics"] is not None

    response = await wizard.client.patch(
        f"/api/drafts/{draft['id']}", json={"version": written.json()["version"], "genre": "rock"}
    )

    assert response.json()["lyrics"] is None


async def test_writes_need_our_origin(wizard: Wizard) -> None:
    draft = await _create(wizard)
    wizard.client.headers.pop("Origin")

    created = await wizard.client.post("/api/drafts", json={})
    patched = await wizard.client.patch(
        f"/api/drafts/{draft['id']}",
        json={"version": 1, "genre": "pop"},
        headers={"Origin": "https://evil.example"},
    )

    assert created.status_code == 403
    assert patched.status_code == 403
    assert patched.json()["error"]["code"] == "origin_refused"


async def test_a_signed_in_write_needs_the_csrf_token(wizard: Wizard) -> None:
    session = await sign_in(wizard)
    draft = await wizard.client.post(
        "/api/drafts", json={}, headers={CSRF_HEADER: session["csrfToken"]}
    )
    assert draft.status_code == 201
    assert draft.json()["id"]

    without = await wizard.client.patch(
        f"/api/drafts/{draft.json()['id']}", json={"version": 1, "genre": "pop"}
    )

    assert without.status_code == 403
    assert without.json()["error"]["code"] == "csrf_failed"


async def test_a_signed_in_draft_is_the_accounts(wizard: Wizard) -> None:
    session = await sign_in(wizard)

    created = await wizard.client.post(
        "/api/drafts", json={}, headers={CSRF_HEADER: session["csrfToken"]}
    )

    row = await _row(wizard, created.json()["id"])
    assert row.telegram_user_id == session["telegramUserId"]
    assert row.visitor_key_sha256 is None
    async with wizard.container.session_factory() as db:
        assert await db.scalar(sa.select(sa.func.count()).select_from(WebDraftRow)) == 1
