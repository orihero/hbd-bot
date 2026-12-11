"""``/api/newyear/*``: the New Year 2027 cards on the web and in the Mini App.

NEW_YEAR_CARDS_SPEC §5 and §7.3. The card ports are the working fakes of the core's own tests
(``tests/test_cards/conftest.py``); identity, CSRF, Origin and the limiter are the real ones.
"""

from __future__ import annotations

import dataclasses
import logging
from dataclasses import dataclass, replace
from datetime import timedelta
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest

from bayram.cards.catalogue import CATALOGUE
from bayram.cards.policy import NewYearCardPolicy
from bayram.cards.ports import BudgetVerdict, NewCard
from bayram.cards.service import CardPorts
from bayram.cards.wire import owner_key_for_telegram
from bayram.contracts import Language, Result, err
from bayram.lyric_budget import day_index_for
from bayram.media_urls import MEDIA_PATH_PREFIX, MediaPurpose, MediaVerdict
from bayram.storage import card_key
from bayram.webapi.container import NewYearWebPorts
from bayram.webapi.identity import CSRF_HEADER, VISITOR_COOKIE
from bayram.webapi.routers.newyear import preview_manifest
from tests.test_cards.conftest import (
    FakeBudget,
    FakeModerator,
    FakeQueue,
    FakeRepo,
    FakeStoreError,
)
from tests.test_webapi.conftest import (
    LOGIN_KEY,
    SESSION_KEY,
    TELEGRAM_USER_ID,
    WEBAPP_KEY,
    Wizard,
    make_settings,
    sign_in,
    use_container,
)
from tests.test_webapi.test_miniapp import bearer

_RENDERS = "/api/newyear/renders"
_CARDS = "/api/newyear/cards"
_OWNER = owner_key_for_telegram(TELEGRAM_USER_ID)
_NAME = "Zulfiyaxon"


class _PeekFails(FakeBudget):
    async def peek(self, owner_key: str, *, limit: int, now: Any) -> Result[BudgetVerdict]:
        return err(FakeStoreError("peek"))


@dataclass
class NewYear:
    wizard: Wizard
    repo: FakeRepo
    budget: FakeBudget
    queue: FakeQueue
    moderator: FakeModerator

    def use(
        self,
        *,
        policy: NewYearCardPolicy | None = None,
        budget: FakeBudget | None = None,
        unwired: bool = False,
    ) -> None:
        """Re-wire the card ports (a different policy, budget, or none at all)."""
        if budget is not None:
            self.budget = budget
        current = self.wizard.container.newyear
        assert current is not None or unwired
        ports = CardPorts(
            repo=self.repo,
            budget=self.budget,
            queue=self.queue,
            moderator=self.moderator,
            clock=self.wizard.clock,
        )
        web = (
            None
            if unwired
            else NewYearWebPorts(
                ports=ports,
                policy=policy if policy is not None else NewYearCardPolicy(enabled=True, per_day=5),
            )
        )
        use_container(self.wizard, replace(self.wizard.container, newyear=web))


@pytest.fixture
def ny(wizard: Wizard, tmp_path: Path) -> NewYear:
    settings = make_settings(
        tmp_path,
        webapi_session_key=SESSION_KEY,
        webapi_telegram_login_key=LOGIN_KEY,
        webapi_telegram_webapp_key=WEBAPP_KEY,
        webapi_telegram_bot_username="bayram_uzbot",
        webapi_turnstile_site_key="0x4AAAAAAAsitekey",
    )
    use_container(wizard, replace(wizard.container, settings=settings))
    state = NewYear(wizard, FakeRepo(), FakeBudget(), FakeQueue(), FakeModerator())
    state.use()
    return state


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _body(**overrides: Any) -> dict[str, Any]:
    return {"styleId": "s07", "recipientName": _NAME, "locale": "uz_latn", **overrides}


def _card(owner_key: str = _OWNER, telegram_user_id: int = TELEGRAM_USER_ID) -> NewCard:
    return NewCard(
        owner_key=owner_key,
        telegram_user_id=telegram_user_id,
        channel="miniapp",
        style_id="s07",
        locale="uz_latn",
        ui_language=Language.UZ_LATN,
        recipient_name=_NAME,
        sender_name=None,
        render_hash="ab" * 32,
        renderer_version=1,
        budget_day_index=None,
    )


def _code(response: Any) -> str:
    code: str = response.json()["error"]["code"]
    return code


def _add_done(ny: NewYear, **changes: Any) -> UUID:
    card_id = ny.repo.add_done(_card(), expires_at=ny.wizard.clock.now + timedelta(days=30))
    row = ny.repo.rows[card_id]
    ny.repo.rows[card_id] = dataclasses.replace(
        row,
        mp4_key=card_key(card_id, "card.mp4"),
        jpg_key=card_key(card_id, "card.jpg"),
        mp4_sha256="11" * 32,
        jpg_sha256="22" * 32,
        **changes,
    )
    return card_id


# ---------------------------------------------------------------------------
# Wiring
# ---------------------------------------------------------------------------
async def test_the_real_container_wires_the_card_ports_switched_off(wizard: Wizard) -> None:
    wired = wizard.container.newyear
    assert wired is not None
    assert wired.policy.enabled is False  # cards ship disabled (§9 R1)
    response = await wizard.client.get(_CARDS)
    assert response.status_code == 200
    assert response.json()["enabled"] is False


async def test_unwired_cards_answer_503_on_every_route(ny: NewYear) -> None:
    ny.use(unwired=True)
    client = ny.wizard.client
    assert (await client.get(_CARDS)).status_code == 503
    assert (await client.get("/api/newyear/previews/s01-v1.jpg")).status_code == 503
    token = await bearer(ny.wizard)
    response = await client.post(_RENDERS, json=_body(), headers=_auth(token))
    assert response.status_code == 503
    assert _code(response) == "card_unavailable"


# ---------------------------------------------------------------------------
# GET /api/newyear/cards
# ---------------------------------------------------------------------------
async def test_the_catalogue_for_an_anonymous_caller_asks_for_sign_in(ny: NewYear) -> None:
    response = await ny.wizard.client.get(_CARDS)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body["enabled"] is True
    assert body["free"] is True
    assert body["priceCredits"] == 0
    assert body["dailyLimit"] == 5
    assert body["remainingToday"] is None
    assert body["resetsAt"] is None
    assert body["signInRequired"] is True
    assert body["previewVersion"] == 1
    assert len(body["styles"]) == 26 == len(CATALOGUE)
    first = body["styles"][0]
    assert set(first) == {"id", "order", "titles", "previewUrl", "posterUrl"}
    assert set(first["titles"]) == {"uz_latn", "uz_cyrl", "ru", "en"}
    assert first["previewUrl"] == f"/api/newyear/previews/{first['id']}-v1.mp4"
    assert first["posterUrl"] == f"/api/newyear/previews/{first['id']}-v1.jpg"
    assert not {"s12", "s22", "s26"} & {style["id"] for style in body["styles"]}


async def test_the_catalogue_for_a_telegram_caller_counts_today(ny: NewYear) -> None:
    ny.budget.used[_OWNER] = (day_index_for(ny.wizard.clock.now), 2)
    token = await bearer(ny.wizard)
    response = await ny.wizard.client.get(_CARDS, headers=_auth(token))
    body = response.json()
    assert body["remainingToday"] == 3
    assert body["resetsAt"] is not None
    assert body["signInRequired"] is False


async def test_a_budget_fault_leaves_the_count_null_and_the_gallery_up(ny: NewYear) -> None:
    ny.use(budget=_PeekFails())
    token = await bearer(ny.wizard)
    response = await ny.wizard.client.get(_CARDS, headers=_auth(token))
    assert response.status_code == 200
    assert response.json()["remainingToday"] is None
    assert response.json()["signInRequired"] is False


# ---------------------------------------------------------------------------
# GET|HEAD /api/newyear/previews/{file}
# ---------------------------------------------------------------------------
async def test_a_preview_is_served_immutable_with_its_manifest_etag(ny: NewYear) -> None:
    response = await ny.wizard.client.get("/api/newyear/previews/s01-v1.mp4")
    assert response.status_code == 200
    assert response.headers["content-type"] == "video/mp4"
    assert response.headers["cache-control"] == "public, max-age=31536000, immutable"
    assert response.headers["etag"] == f'"{preview_manifest()["s01-v1.mp4"]}"'
    assert response.content[4:8] == b"ftyp"


async def test_a_preview_range_is_a_206(ny: NewYear) -> None:
    response = await ny.wizard.client.get(
        "/api/newyear/previews/s01-v1.jpg", headers={"Range": "bytes=0-9"}
    )
    assert response.status_code == 206
    assert response.headers["content-type"] == "image/jpeg"
    assert len(response.content) == 10
    assert response.headers["cache-control"] == "public, max-age=31536000, immutable"


async def test_a_preview_head_answers_headers_only(ny: NewYear) -> None:
    response = await ny.wizard.client.head("/api/newyear/previews/s01-v1.jpg")
    assert response.status_code == 200
    assert response.content == b""


@pytest.mark.parametrize(
    "file",
    [
        "s99-v1.mp4",
        "s12-v1.mp4",
        "s01-v2.mp4",
        "PREVIEWS.json",
        "s01-v1.gif",
        "..%2F..%2F__init__.py",
        "..%2FPREVIEWS.json",
    ],
)
async def test_an_unknown_preview_or_a_traversal_is_a_404(ny: NewYear, file: str) -> None:
    response = await ny.wizard.client.get(f"/api/newyear/previews/{file}")
    assert response.status_code == 404
    assert response.headers["cache-control"] == "no-store"


# ---------------------------------------------------------------------------
# POST /api/newyear/renders: per caller kind
# ---------------------------------------------------------------------------
async def test_an_anonymous_render_is_401_and_mints_no_visitor_cookie(ny: NewYear) -> None:
    response = await ny.wizard.client.post(_RENDERS, json=_body())
    assert response.status_code == 401
    assert _code(response) == "auth_required"
    assert VISITOR_COOKIE not in response.headers.get("set-cookie", "")
    assert ny.repo.rows == {}


async def test_a_signed_in_render_needs_its_csrf_token(ny: NewYear) -> None:
    session = await sign_in(ny.wizard)
    refused = await ny.wizard.client.post(_RENDERS, json=_body())
    assert refused.status_code == 403
    accepted = await ny.wizard.client.post(
        _RENDERS, json=_body(), headers={CSRF_HEADER: session["csrfToken"]}
    )
    assert accepted.status_code == 202, accepted.text
    (row,) = ny.repo.rows.values()
    assert row.channel == "web"
    assert row.owner_key == _OWNER


async def test_a_bearer_render_needs_no_csrf_and_is_queued(ny: NewYear) -> None:
    token = await bearer(ny.wizard)
    response = await ny.wizard.client.post(_RENDERS, json=_body(), headers=_auth(token))
    assert response.status_code == 202, response.text
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    card_id = UUID(body["id"])
    assert body == {
        "id": str(card_id),
        "status": "queued",
        "cached": False,
        "statusPath": f"/api/newyear/renders/{card_id}",
    }
    assert ny.repo.rows[card_id].channel == "miniapp"
    assert ny.queue.enqueued == [(card_id, None, None)]


async def test_a_cache_hit_is_202_done_and_cached(ny: NewYear) -> None:
    token = await bearer(ny.wizard)
    first = await ny.wizard.client.post(_RENDERS, json=_body(), headers=_auth(token))
    card_id = UUID(first.json()["id"])
    ny.repo.rows[card_id] = dataclasses.replace(
        ny.repo.rows[card_id], status="done", expires_at=ny.wizard.clock.now + timedelta(days=1)
    )
    again = await ny.wizard.client.post(_RENDERS, json=_body(), headers=_auth(token))
    assert again.status_code == 202
    assert again.json()["cached"] is True
    assert again.json()["status"] == "done"
    assert again.json()["id"] == str(card_id)


async def test_an_extra_body_field_is_refused(ny: NewYear) -> None:
    token = await bearer(ny.wizard)
    response = await ny.wizard.client.post(
        _RENDERS, json=_body(ownerKey="tg:1"), headers=_auth(token)
    )
    assert response.status_code == 422


# ---------------------------------------------------------------------------
# POST: each refusal of §5.4
# ---------------------------------------------------------------------------
async def test_an_unknown_or_excluded_style_is_validation_failed(ny: NewYear) -> None:
    token = await bearer(ny.wizard)
    response = await ny.wizard.client.post(
        _RENDERS, json=_body(styleId="s12"), headers=_auth(token)
    )
    assert response.status_code == 422
    assert _code(response) == "validation_failed"
    assert response.json()["error"]["details"] == {"field": "styleId"}


async def test_a_refused_recipient_name_says_which_field_and_why(ny: NewYear) -> None:
    token = await bearer(ny.wizard)
    response = await ny.wizard.client.post(
        _RENDERS, json=_body(recipientName="   "), headers=_auth(token)
    )
    assert response.status_code == 422
    assert _code(response) == "card_name_refused"
    assert response.json()["error"]["details"] == {"field": "recipientName", "reason": "empty"}


async def test_a_moderated_sender_name_is_refused_as_not_allowed(ny: NewYear) -> None:
    ny.moderator.denied = frozenset({"Badname"})
    token = await bearer(ny.wizard)
    response = await ny.wizard.client.post(
        _RENDERS, json=_body(senderName="Badname"), headers=_auth(token)
    )
    assert response.status_code == 422
    assert response.json()["error"]["details"] == {
        "field": "senderName",
        "reason": "not_allowed",
    }


async def test_the_daily_limit_is_429_with_retry_after_and_reset(ny: NewYear) -> None:
    ny.budget.used[_OWNER] = (day_index_for(ny.wizard.clock.now), 5)
    token = await bearer(ny.wizard)
    response = await ny.wizard.client.post(_RENDERS, json=_body(), headers=_auth(token))
    assert response.status_code == 429
    assert _code(response) == "card_daily_limit"
    details = response.json()["error"]["details"]
    assert details["limit"] == 5
    assert details["resetsAt"]
    assert int(response.headers["retry-after"]) >= 1


async def test_a_card_in_flight_is_409_with_its_id(ny: NewYear) -> None:
    in_flight = ny.repo.add_in_flight(_card())
    token = await bearer(ny.wizard)
    response = await ny.wizard.client.post(_RENDERS, json=_body(), headers=_auth(token))
    assert response.status_code == 409
    assert _code(response) == "card_busy"
    assert response.json()["error"]["details"] == {"id": str(in_flight)}


async def test_a_full_backlog_is_503_retry_after_60(ny: NewYear) -> None:
    ny.repo.backlog_value = 4
    ny.use(policy=NewYearCardPolicy(enabled=True, per_day=5, max_backlog=4))
    token = await bearer(ny.wizard)
    response = await ny.wizard.client.post(_RENDERS, json=_body(), headers=_auth(token))
    assert response.status_code == 503
    assert _code(response) == "card_queue_full"
    assert response.headers["retry-after"] == "60"


async def test_switched_off_cards_are_card_unavailable(ny: NewYear) -> None:
    ny.use(policy=NewYearCardPolicy(enabled=False))
    token = await bearer(ny.wizard)
    response = await ny.wizard.client.post(_RENDERS, json=_body(), headers=_auth(token))
    assert response.status_code == 503
    assert _code(response) == "card_unavailable"


async def test_a_failed_enqueue_is_card_unavailable_and_refunded(ny: NewYear) -> None:
    ny.queue.fail = True
    token = await bearer(ny.wizard)
    response = await ny.wizard.client.post(_RENDERS, json=_body(), headers=_auth(token))
    assert response.status_code == 503
    assert _code(response) == "card_unavailable"
    assert ny.budget.refunds


# ---------------------------------------------------------------------------
# POST: the limiter
# ---------------------------------------------------------------------------
async def test_a_limiter_fault_refuses_closed(ny: NewYear) -> None:
    token = await bearer(ny.wizard)
    ny.wizard.counters.is_down = True
    response = await ny.wizard.client.post(_RENDERS, json=_body(), headers=_auth(token))
    assert response.status_code == 503
    assert ny.repo.rows == {}
    assert ny.budget.claims == []


async def test_refused_names_do_not_spend_the_render_limiter(ny: NewYear) -> None:
    """A typo answered 422 must not use up the burst (3/min) or the shared per-IP bucket."""
    token = await bearer(ny.wizard)
    for typo in ("Ali 2", "Ali_", "   ", "Ali#"):
        refused = await ny.wizard.client.post(
            _RENDERS, json=_body(recipientName=typo), headers=_auth(token)
        )
        assert refused.status_code == 422
        assert _code(refused) == "card_name_refused"
    bad_sender = await ny.wizard.client.post(
        _RENDERS, json=_body(senderName="A1"), headers=_auth(token)
    )
    assert bad_sender.json()["error"]["details"]["field"] == "senderName"

    accepted = await ny.wizard.client.post(_RENDERS, json=_body(), headers=_auth(token))

    assert accepted.status_code == 202


async def test_the_fourth_render_in_a_minute_is_rate_limited(ny: NewYear) -> None:
    token = await bearer(ny.wizard)
    for _ in range(3):
        response = await ny.wizard.client.post(_RENDERS, json=_body(), headers=_auth(token))
        assert response.status_code in (202, 409)
    limited = await ny.wizard.client.post(_RENDERS, json=_body(), headers=_auth(token))
    assert limited.status_code == 429
    assert _code(limited) == "rate_limited"
    assert int(limited.headers["retry-after"]) >= 1
    assert limited.json()["error"]["details"]["resetsAt"]


# ---------------------------------------------------------------------------
# GET /api/newyear/renders/{id}
# ---------------------------------------------------------------------------
async def test_the_owner_polls_a_queued_card(ny: NewYear) -> None:
    card_id = ny.repo.add_in_flight(_card())
    token = await bearer(ny.wizard)
    response = await ny.wizard.client.get(f"{_RENDERS}/{card_id}", headers=_auth(token))
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body["status"] == "queued"
    assert body["styleId"] == "s07"
    assert body["media"] is None
    assert body["failure"] is None
    assert body["delivery"] == {"deliveredAt": None, "error": None}


@pytest.mark.parametrize("which", ["other_owner", "unknown", "malformed", "anonymous"])
async def test_a_card_the_caller_cannot_see_is_a_404(ny: NewYear, which: str) -> None:
    other = ny.repo.add_in_flight(_card(owner_key="tg:999", telegram_user_id=999))
    path = {
        "other_owner": f"{_RENDERS}/{other}",
        "unknown": f"{_RENDERS}/{uuid4()}",
        "malformed": f"{_RENDERS}/not-a-uuid",
        "anonymous": f"{_RENDERS}/{ny.repo.add_in_flight(_card())}",
    }[which]
    headers = {} if which == "anonymous" else _auth(await bearer(ny.wizard))
    response = await ny.wizard.client.get(path, headers=headers)
    assert response.status_code == 404
    assert _code(response) == "not_found"


def _verify(ny: NewYear, url: str, purpose: MediaPurpose) -> MediaVerdict:
    assert url.startswith(MEDIA_PATH_PREFIX + "/")
    expires, signature, key = url[len(MEDIA_PATH_PREFIX) + 1 :].split("/", 2)
    return ny.wizard.container.media_signer.verify(
        expires=expires, signature=signature, key=key, purpose=purpose, now=ny.wizard.clock.now
    )


async def test_a_done_card_carries_signed_media_links_that_verify(ny: NewYear) -> None:
    card_id = _add_done(ny)
    token = await bearer(ny.wizard)
    response = await ny.wizard.client.get(f"{_RENDERS}/{card_id}", headers=_auth(token))
    body = response.json()
    assert body["status"] == "done"
    assert body["expiresAt"] is not None
    media = body["media"]
    assert media["gif"] is None
    for name, filename, mime in (
        ("video", "card.mp4", "video/mp4"),
        ("still", "card.jpg", "image/jpeg"),
    ):
        entry = media[name]
        assert entry["mime"] == mime
        assert entry["expiresInS"] == 3600
        assert entry["url"].endswith(f"/cards/{card_id}/{filename}")
        assert _verify(ny, entry["url"], MediaPurpose.PLAY) is MediaVerdict.VALID
        download = entry["downloadUrl"]
        assert download.endswith("?dl=1")
        assert _verify(ny, download.removesuffix("?dl=1"), MediaPurpose.DOWNLOAD) is (
            MediaVerdict.VALID
        )


async def test_a_failed_card_reports_its_failure_and_no_media(ny: NewYear) -> None:
    card_id = ny.repo.add_in_flight(_card())
    ny.repo.rows[card_id] = dataclasses.replace(
        ny.repo.rows[card_id], status="failed", failure_code="render"
    )
    token = await bearer(ny.wizard)
    body = (await ny.wizard.client.get(f"{_RENDERS}/{card_id}", headers=_auth(token))).json()
    assert body["status"] == "failed"
    assert body["failure"] == "render"
    assert body["media"] is None


async def test_the_delivery_error_reflects_the_row(ny: NewYear) -> None:
    card_id = _add_done(ny, delivery_error="blocked")
    token = await bearer(ny.wizard)
    body = (await ny.wizard.client.get(f"{_RENDERS}/{card_id}", headers=_auth(token))).json()
    assert body["delivery"] == {"deliveredAt": None, "error": "blocked"}
    assert body["status"] == "done"


# ---------------------------------------------------------------------------
# POST /api/newyear/renders/{id}/send
# ---------------------------------------------------------------------------
async def test_an_anonymous_send_is_401(ny: NewYear) -> None:
    card_id = _add_done(ny)
    response = await ny.wizard.client.post(f"{_RENDERS}/{card_id}/send")
    assert response.status_code == 401
    assert _code(response) == "auth_required"


async def test_the_owner_sends_to_their_chat_once_per_30_s(ny: NewYear) -> None:
    card_id = _add_done(ny)
    token = await bearer(ny.wizard)
    sent = await ny.wizard.client.post(f"{_RENDERS}/{card_id}/send", headers=_auth(token))
    assert sent.status_code == 202
    assert sent.json() == {"sent": True}
    assert ny.queue.enqueued == [(card_id, TELEGRAM_USER_ID, None)]

    again = await ny.wizard.client.post(f"{_RENDERS}/{card_id}/send", headers=_auth(token))
    assert again.status_code == 429
    assert _code(again) == "rate_limited"
    assert again.headers["retry-after"] == "30"
    assert len(ny.queue.enqueued) == 1

    ny.wizard.clock.now += timedelta(seconds=31)
    later = await ny.wizard.client.post(f"{_RENDERS}/{card_id}/send", headers=_auth(token))
    assert later.status_code == 202


async def test_switched_off_the_send_and_preview_routes_are_hidden(ny: NewYear) -> None:
    """§2.6 (hidden for now): off means no new Telegram upload and no preview stream."""
    card_id = _add_done(ny)
    token = await bearer(ny.wizard)
    ny.use(policy=NewYearCardPolicy(enabled=False))

    sent = await ny.wizard.client.post(f"{_RENDERS}/{card_id}/send", headers=_auth(token))
    preview = await ny.wizard.client.get("/api/newyear/previews/s01-v1.mp4")

    assert (sent.status_code, _code(sent)) == (503, "card_unavailable")
    assert (preview.status_code, _code(preview)) == (503, "card_unavailable")
    assert ny.queue.enqueued == []


async def test_sending_a_card_still_rendering_is_409(ny: NewYear) -> None:
    card_id = ny.repo.add_in_flight(_card())
    token = await bearer(ny.wizard)
    response = await ny.wizard.client.post(f"{_RENDERS}/{card_id}/send", headers=_auth(token))
    assert response.status_code == 409
    assert _code(response) == "card_busy"
    assert response.json()["error"]["details"] == {"id": str(card_id)}


async def test_sending_another_owners_card_is_404(ny: NewYear) -> None:
    other = _add_done(ny)
    ny.repo.rows[other] = dataclasses.replace(ny.repo.rows[other], owner_key="tg:999")
    token = await bearer(ny.wizard)
    response = await ny.wizard.client.post(f"{_RENDERS}/{other}/send", headers=_auth(token))
    assert response.status_code == 404
    assert ny.queue.enqueued == []


# ---------------------------------------------------------------------------
# Privacy
# ---------------------------------------------------------------------------
async def test_logs_never_carry_a_name(ny: NewYear, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    token = await bearer(ny.wizard)
    started = await ny.wizard.client.post(
        _RENDERS, json=_body(senderName="Shahnozaxon"), headers=_auth(token)
    )
    assert started.status_code == 202
    card_id = started.json()["id"]
    await ny.wizard.client.get(f"{_RENDERS}/{card_id}", headers=_auth(token))
    ny.moderator.denied = frozenset({_NAME})
    await ny.wizard.client.post(_RENDERS, json=_body(styleId="s08"), headers=_auth(token))

    assert any(
        getattr(record, "event", None) == "webapi.newyear.requested" for record in caplog.records
    )
    for record in caplog.records:
        text = record.getMessage() + repr(record.__dict__)
        assert _NAME not in text
        assert "Shahnozaxon" not in text
