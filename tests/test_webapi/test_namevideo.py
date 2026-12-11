"""``/api/namevideo/*``: the New Year name videos on the web and in the Mini App.

NEW_YEAR_NAME_VIDEO_SPEC §5 and §7.4. The ports are the core's working fakes
(``tests/test_namevideo/fakes.py``) over a fake asset root (``fake_root.py``); identity, CSRF,
Origin, the limiter and the body cap are the real ones.
"""

from __future__ import annotations

import base64
import dataclasses
import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass, replace
from datetime import timedelta
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
import sqlalchemy as sa

from bayram.cards.wire import owner_key_for_telegram
from bayram.contracts import Result, err
from bayram.db.enums import IntentProduct
from bayram.db.models.name_video_purchase import NameVideoPurchaseRow
from bayram.db.models.payment_intent import PaymentIntentRow
from bayram.db.name_video_purchases import SqlNameVideoPurchases
from bayram.errors import StorageError
from bayram.media_urls import MEDIA_PATH_PREFIX, MediaPurpose, MediaVerdict
from bayram.namevideo.catalogue import CATALOGUE
from bayram.namevideo.offer import OfferReader
from bayram.namevideo.policy import OFFER_TTL, NameVideoPolicy
from bayram.namevideo.service import VideoPorts
from bayram.namevideo.wire import purchase_key
from bayram.webapi.container import NameVideoWebPorts
from bayram.webapi.identity import CSRF_HEADER, VISITOR_COOKIE
from bayram.webapi.routers.namevideo import MAX_BODY_BYTES
from tests.test_namevideo.fake_root import write_root
from tests.test_namevideo.fakes import (
    AllowAll,
    DenyWord,
    FakeBudget,
    FakeQueue,
    FakeRepo,
    new_video,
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
from tests.test_webapi.test_checkout import FakeRhmtClient, _never_paused_rail
from tests.test_webapi.test_miniapp import bearer

_TEMPLATES = "/api/namevideo/templates"
_PREVIEWS = "/api/namevideo/previews/"
_RENDERS = "/api/namevideo/renders"
_OWNER = owner_key_for_telegram(TELEGRAM_USER_ID)
_NAME = "Zulfiya"
_TEMPLATE = CATALOGUE[0].id
#: A minimal JPEG-looking payload over the intake's 1 KiB floor (the intake sniffs, the child
#: decodes; nothing here decodes).
_JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 2048
_PHOTO_B64 = base64.b64encode(_JPEG).decode("ascii")


class _PeekFails(FakeBudget):
    async def peek(self, owner_key: str, *, limit: int, now: Any) -> Result[Any]:
        return err(StorageError("peek down (fake)"))


@dataclass
class NameVideo:
    wizard: Wizard
    root: Path
    repo: FakeRepo
    budget: FakeBudget
    queue: FakeQueue
    moderator: Any

    def use(
        self,
        *,
        policy: NameVideoPolicy | None = None,
        budget: FakeBudget | None = None,
        root: Path | None = None,
        unwired: bool = False,
        purchases: Any = None,
    ) -> None:
        if budget is not None:
            self.budget = budget
        if root is not None:
            self.root = root
        reader = OfferReader(self.root)
        ports = VideoPorts(
            repo=self.repo,
            budget=self.budget,
            queue=self.queue,
            moderator=self.moderator,
            offer=reader.current,
            clock=self.wizard.clock,
            purchases=purchases,
        )
        web = (
            None
            if unwired
            else NameVideoWebPorts(
                ports=ports,
                policy=policy if policy is not None else NameVideoPolicy(enabled=True, per_day=1),
                offer=reader,
            )
        )
        use_container(self.wizard, replace(self.wizard.container, namevideo=web))


@pytest.fixture
def nv(wizard: Wizard, tmp_path: Path) -> NameVideo:
    settings = make_settings(
        tmp_path,
        webapi_session_key=SESSION_KEY,
        webapi_telegram_login_key=LOGIN_KEY,
        webapi_telegram_webapp_key=WEBAPP_KEY,
        webapi_telegram_bot_username="bayram_uzbot",
        webapi_turnstile_site_key="0x4AAAAAAAsitekey",
    )
    use_container(wizard, replace(wizard.container, settings=settings))
    root = write_root(tmp_path / "nvroot")
    state = NameVideo(wizard, root, FakeRepo(), FakeBudget(), FakeQueue(), AllowAll())
    state.use()
    return state


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _body(**overrides: Any) -> dict[str, Any]:
    return {"templateId": _TEMPLATE, "lang": "uz", "recipientName": _NAME, **overrides}


def _code(response: Any) -> str:
    code: str = response.json()["error"]["code"]
    return code


def _add_done(nv: NameVideo, *, owner: str = _OWNER, user: int = TELEGRAM_USER_ID) -> UUID:
    media = nv.repo.add_media(cache_key=None, expires_at=nv.wizard.clock.now + timedelta(days=30))
    video_id = nv.repo.add(new_video(owner=owner, user=user), status="done", media_id=media.id)
    nv.repo.rows[video_id] = dataclasses.replace(
        nv.repo.rows[video_id], expires_at=nv.wizard.clock.now + timedelta(days=30)
    )
    return video_id


def _add_in_flight(nv: NameVideo, *, owner: str = _OWNER, user: int = TELEGRAM_USER_ID) -> UUID:
    return nv.repo.add(new_video(owner=owner, user=user))


# ---------------------------------------------------------------------------
# Wiring
# ---------------------------------------------------------------------------
async def test_the_real_container_wires_name_videos_switched_off(wizard: Wizard) -> None:
    wired = wizard.container.namevideo
    assert wired is not None
    assert wired.policy.enabled is False  # off by default (§2.4)
    response = await wizard.client.get(_TEMPLATES)
    assert response.status_code == 200
    assert response.json()["enabled"] is False
    assert response.json()["templates"] == []


async def test_unwired_name_videos_answer_503_on_every_route(nv: NameVideo) -> None:
    nv.use(unwired=True)
    client = nv.wizard.client
    token = await bearer(nv.wizard)
    responses = [
        await client.get(_TEMPLATES),
        await client.get(_PREVIEWS + "qorbobo-v1-uz-12345678.jpg"),
        await client.post(_RENDERS, json=_body(), headers=_auth(token)),
        await client.get(f"{_RENDERS}/{uuid4()}", headers=_auth(token)),
        await client.post(f"{_RENDERS}/{uuid4()}/send", headers=_auth(token)),
    ]
    for response in responses:
        assert response.status_code == 503
        assert _code(response) == "video_unavailable"


# ---------------------------------------------------------------------------
# GET /api/namevideo/templates
# ---------------------------------------------------------------------------
async def test_the_gallery_lists_the_offer_for_an_anonymous_caller(nv: NameVideo) -> None:
    response = await nv.wizard.client.get(_TEMPLATES)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body["enabled"] is True
    assert body["free"] is True
    assert body["priceCredits"] == 0
    assert body["dailyLimit"] == 1
    assert body["remainingToday"] is None
    assert body["resetsAt"] is None
    assert body["signInRequired"] is True
    # slot wait 180 + render 240 + 60 (the job bound) + 120 headroom (§5.5)
    assert body["maxWaitS"] == 600
    assert body["limits"] == {
        "nameMaxChars": 24,
        "photoMaxBytes": 6 * 1024 * 1024,
        "photoTypes": ["image/jpeg", "image/png", "image/webp"],
    }
    assert [t["id"] for t in body["templates"]] == [e.id for e in CATALOGUE[:2]]
    first = body["templates"][0]
    assert set(first) == {
        "id",
        "order",
        "titles",
        "languages",
        "takesPhoto",
        "speaksName",
        "previews",
    }
    assert set(first["titles"]) == {"uz_latn", "uz_cyrl", "ru", "en"}
    assert first["languages"] == ["uz", "ru"]
    assert first["takesPhoto"] is True
    assert first["speaksName"] is True
    for lang in ("uz", "ru"):
        urls = first["previews"][lang]
        assert urls["videoUrl"].startswith(_PREVIEWS + f"{_TEMPLATE}-v1-{lang}-")
        assert urls["videoUrl"].endswith(".mp4")
        assert urls["posterUrl"].endswith(".jpg")


async def test_only_offered_templates_and_languages_are_listed(
    nv: NameVideo, tmp_path: Path
) -> None:
    second = CATALOGUE[1].id
    root = write_root(
        tmp_path / "partial",
        {
            _TEMPLATE: {"version": "v1", "languages": ["uz", "ru"], "speaksName": False},
            second: {"version": "v1", "languages": ["uz"]},
            "not_in_catalogue": {"version": "v1", "languages": ["uz"]},
        },
        skip_master=[(_TEMPLATE, "ru"), (second, "uz")],
    )
    nv.use(root=root)
    body = (await nv.wizard.client.get(_TEMPLATES)).json()
    (only,) = body["templates"]
    assert only["id"] == _TEMPLATE
    assert only["languages"] == ["uz"]
    assert set(only["previews"]) == {"uz"}
    assert only["speaksName"] is False


async def test_an_empty_offer_is_not_enabled(nv: NameVideo, tmp_path: Path) -> None:
    nv.use(root=tmp_path / "missing")
    body = (await nv.wizard.client.get(_TEMPLATES)).json()
    assert body["enabled"] is False
    assert body["templates"] == []


async def test_switched_off_lists_nothing(nv: NameVideo) -> None:
    nv.use(policy=NameVideoPolicy(enabled=False))
    body = (await nv.wizard.client.get(_TEMPLATES)).json()
    assert body["enabled"] is False
    assert body["templates"] == []


async def test_the_gallery_for_a_telegram_caller_counts_today(nv: NameVideo) -> None:
    nv.use(policy=NameVideoPolicy(enabled=True, per_day=3))
    nv.budget.used[_OWNER] = 1
    token = await bearer(nv.wizard)
    body = (await nv.wizard.client.get(_TEMPLATES, headers=_auth(token))).json()
    assert body["remainingToday"] == 2
    assert body["resetsAt"] is not None
    assert body["signInRequired"] is False


async def test_a_budget_fault_leaves_the_count_null_and_the_gallery_up(nv: NameVideo) -> None:
    nv.use(budget=_PeekFails())
    token = await bearer(nv.wizard)
    response = await nv.wizard.client.get(_TEMPLATES, headers=_auth(token))
    assert response.status_code == 200
    assert response.json()["remainingToday"] is None
    assert response.json()["signInRequired"] is False


# ---------------------------------------------------------------------------
# GET|HEAD /api/namevideo/previews/{file}
# ---------------------------------------------------------------------------
async def _preview_url(nv: NameVideo, kind: str = "videoUrl", lang: str = "uz") -> str:
    body = (await nv.wizard.client.get(_TEMPLATES)).json()
    url: str = body["templates"][0]["previews"][lang][kind]
    return url


async def test_a_preview_is_served_immutable_with_its_manifest_etag(nv: NameVideo) -> None:
    url = await _preview_url(nv)
    response = await nv.wizard.client.get(url)
    assert response.status_code == 200
    assert response.headers["content-type"] == "video/mp4"
    assert response.headers["cache-control"] == "public, max-age=31536000, immutable"
    expected = (nv.root / "previews" / url.rsplit("/", 1)[1]).read_bytes()
    assert response.content == expected
    sha = url.rsplit("-", 1)[1].split(".")[0]
    assert response.headers["etag"].startswith(f'"{sha}')


async def test_a_preview_range_is_a_206_and_head_has_no_body(nv: NameVideo) -> None:
    url = await _preview_url(nv, "posterUrl")
    part = await nv.wizard.client.get(url, headers={"Range": "bytes=0-3"})
    assert part.status_code == 206
    assert part.headers["content-type"] == "image/jpeg"
    assert len(part.content) == 4
    assert part.headers["cache-control"] == "public, max-age=31536000, immutable"
    head = await nv.wizard.client.head(url)
    assert head.status_code == 200
    assert head.content == b""


@pytest.mark.parametrize(
    "file",
    [
        "qorbobo-v1-uz-00000000.mp4",
        "PREVIEWS.json",
        "..%2FPREVIEWS.json",
        "..%2F..%2Fplates",
        "qorbobo-v1-uz-1234.mp4",
    ],
)
async def test_an_unknown_preview_or_a_traversal_is_a_404(nv: NameVideo, file: str) -> None:
    response = await nv.wizard.client.get(_PREVIEWS + file)
    assert response.status_code == 404
    assert response.headers["cache-control"] == "no-store"


async def test_a_preview_of_a_dropped_language_is_a_404(nv: NameVideo, tmp_path: Path) -> None:
    ru_url = await _preview_url(nv, lang="ru")
    # The same previews, but the ru master is gone on this host: ru is no longer offered.
    root = write_root(tmp_path / "rebuilt", skip_master=[(_TEMPLATE, "ru")])
    assert ru_url.rsplit("/", 1)[1] in {p.name for p in (root / "previews").iterdir()}
    nv.use(root=root)
    assert (await nv.wizard.client.get(ru_url)).status_code == 404


# ---------------------------------------------------------------------------
# POST /api/namevideo/renders: per caller kind
# ---------------------------------------------------------------------------
async def test_an_anonymous_render_is_401_and_mints_no_visitor_cookie(nv: NameVideo) -> None:
    response = await nv.wizard.client.post(_RENDERS, json=_body())
    assert response.status_code == 401
    assert _code(response) == "auth_required"
    assert VISITOR_COOKIE not in response.headers.get("set-cookie", "")
    assert nv.repo.rows == {}


async def test_a_signed_in_render_needs_its_csrf_token(nv: NameVideo) -> None:
    session = await sign_in(nv.wizard)
    refused = await nv.wizard.client.post(_RENDERS, json=_body())
    assert refused.status_code == 403
    accepted = await nv.wizard.client.post(
        _RENDERS, json=_body(), headers={CSRF_HEADER: session["csrfToken"]}
    )
    assert accepted.status_code == 202, accepted.text
    (row,) = nv.repo.rows.values()
    assert row.channel == "web"
    assert row.owner_key == _OWNER


async def test_a_bearer_render_needs_no_csrf_and_is_queued(nv: NameVideo) -> None:
    token = await bearer(nv.wizard)
    response = await nv.wizard.client.post(_RENDERS, json=_body(), headers=_auth(token))
    assert response.status_code == 202, response.text
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    video_id = UUID(body["id"])
    assert body == {
        "id": str(video_id),
        "status": "queued",
        "cached": False,
        "statusPath": f"/api/namevideo/renders/{video_id}",
    }
    row = nv.repo.rows[video_id]
    assert row.channel == "miniapp"
    assert row.lang == "uz"
    assert row.has_photo is False
    assert nv.queue.jobs == [(video_id, None, None)]


async def test_a_photo_is_decoded_and_stored_for_the_render(nv: NameVideo) -> None:
    token = await bearer(nv.wizard)
    response = await nv.wizard.client.post(
        _RENDERS,
        json=_body(photo={"mime": "image/jpeg", "data": _PHOTO_B64}),
        headers=_auth(token),
    )
    assert response.status_code == 202, response.text
    video_id = UUID(response.json()["id"])
    assert nv.repo.rows[video_id].has_photo is True
    assert nv.repo.rows[video_id].cache_key is None
    assert nv.repo.photos[video_id] == (_JPEG, "image/jpeg")


async def test_a_missing_lang_defaults_from_the_locale(nv: NameVideo) -> None:
    token = await bearer(nv.wizard)
    body = _body(locale="ru")
    del body["lang"]
    response = await nv.wizard.client.post(_RENDERS, json=body, headers=_auth(token))
    assert response.status_code == 202, response.text
    assert nv.repo.rows[UUID(response.json()["id"])].lang == "ru"


async def test_an_extra_body_field_is_refused_with_locations_only(nv: NameVideo) -> None:
    token = await bearer(nv.wizard)
    response = await nv.wizard.client.post(
        _RENDERS, json=_body(ownerKey="tg:1"), headers=_auth(token)
    )
    assert response.status_code == 422
    assert _code(response) == "validation_failed"
    assert _NAME not in response.text


async def test_a_body_that_is_not_json_is_validation_failed(nv: NameVideo) -> None:
    token = await bearer(nv.wizard)
    response = await nv.wizard.client.post(
        _RENDERS,
        content=b"not json",
        headers={**_auth(token), "Content-Type": "application/json"},
    )
    assert response.status_code == 422
    assert _code(response) == "validation_failed"


# ---------------------------------------------------------------------------
# POST: the body cap
# ---------------------------------------------------------------------------
async def test_a_declared_length_over_the_cap_is_413_without_reading_the_body(
    nv: NameVideo,
) -> None:
    token = await bearer(nv.wizard)
    read: list[int] = []

    async def body() -> AsyncIterator[bytes]:
        read.append(1)
        yield b"{}"

    response = await nv.wizard.client.post(
        _RENDERS,
        content=body(),
        headers={**_auth(token), "Content-Length": str(MAX_BODY_BYTES + 1)},
    )
    assert response.status_code == 413
    assert _code(response) == "payload_too_large"
    assert nv.repo.rows == {}
    assert read == []


async def test_a_body_over_the_cap_is_413_even_when_the_length_lies(nv: NameVideo) -> None:
    token = await bearer(nv.wizard)
    huge = b"x" * (MAX_BODY_BYTES + 10)

    async def body() -> AsyncIterator[bytes]:
        for start in range(0, len(huge), 1_000_000):
            yield huge[start : start + 1_000_000]

    response = await nv.wizard.client.post(
        _RENDERS, content=body(), headers={**_auth(token), "Content-Length": "100"}
    )
    assert response.status_code == 413
    assert nv.repo.rows == {}


async def test_a_chunked_body_with_no_length_is_413(nv: NameVideo) -> None:
    token = await bearer(nv.wizard)

    async def body() -> AsyncIterator[bytes]:
        yield b"{}"

    response = await nv.wizard.client.post(_RENDERS, content=body(), headers=_auth(token))
    assert response.status_code == 413


async def test_base64_that_does_not_decode_is_a_photo_refusal(nv: NameVideo) -> None:
    token = await bearer(nv.wizard)
    response = await nv.wizard.client.post(
        _RENDERS,
        json=_body(photo={"mime": "image/jpeg", "data": "@@not base64@@"}),
        headers=_auth(token),
    )
    assert response.status_code == 422
    assert _code(response) == "video_photo_refused"
    assert response.json()["error"]["details"] == {"reason": "not_an_image"}
    assert not any("namevideo" in key for key in nv.wizard.counters.counts)


# ---------------------------------------------------------------------------
# POST: each refusal of §5.4
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("overrides", "field"),
    [({"templateId": "nonexistent"}, "templateId"), ({"lang": "en"}, "lang")],
)
async def test_an_unknown_template_or_language_is_validation_failed(
    nv: NameVideo, overrides: dict[str, Any], field: str
) -> None:
    token = await bearer(nv.wizard)
    response = await nv.wizard.client.post(_RENDERS, json=_body(**overrides), headers=_auth(token))
    assert response.status_code == 422
    assert _code(response) == "validation_failed"
    assert response.json()["error"]["details"] == {"field": field}


async def test_a_refused_name_says_why(nv: NameVideo) -> None:
    token = await bearer(nv.wizard)
    response = await nv.wizard.client.post(
        _RENDERS, json=_body(recipientName="   "), headers=_auth(token)
    )
    assert response.status_code == 422
    assert _code(response) == "video_name_refused"
    assert response.json()["error"]["details"] == {"reason": "empty"}


async def test_a_moderated_name_is_not_allowed(nv: NameVideo) -> None:
    nv.moderator = DenyWord(_NAME)
    nv.use()
    token = await bearer(nv.wizard)
    response = await nv.wizard.client.post(_RENDERS, json=_body(), headers=_auth(token))
    assert response.status_code == 422
    assert response.json()["error"]["details"] == {"reason": "not_allowed"}


@pytest.mark.parametrize(
    ("photo", "reason"),
    [
        ({"mime": "image/gif", "data": _PHOTO_B64}, "unsupported_type"),
        ({"mime": "image/png", "data": _PHOTO_B64}, "not_an_image"),
        (
            {
                "mime": "image/jpeg",
                "data": base64.b64encode(b"\xff\xd8\xff" + b"0" * ((6 << 20) + 3000)),
            },
            "too_large",
        ),
    ],
)
async def test_a_refused_photo_says_why(nv: NameVideo, photo: dict[str, Any], reason: str) -> None:
    if isinstance(photo["data"], bytes):
        photo = {**photo, "data": photo["data"].decode("ascii")}
    token = await bearer(nv.wizard)
    response = await nv.wizard.client.post(_RENDERS, json=_body(photo=photo), headers=_auth(token))
    assert response.status_code == 422
    assert _code(response) == "video_photo_refused"
    assert response.json()["error"]["details"] == {"reason": reason}


async def test_the_daily_limit_is_429_with_retry_after_and_reset(nv: NameVideo) -> None:
    nv.budget.used[_OWNER] = 1
    token = await bearer(nv.wizard)
    response = await nv.wizard.client.post(_RENDERS, json=_body(), headers=_auth(token))
    assert response.status_code == 429
    assert _code(response) == "video_daily_limit"
    details = response.json()["error"]["details"]
    assert details["limit"] == 1
    assert details["resetsAt"]
    assert int(response.headers["retry-after"]) >= 1


async def test_a_video_in_flight_is_409_with_its_id(nv: NameVideo) -> None:
    in_flight = _add_in_flight(nv)
    token = await bearer(nv.wizard)
    response = await nv.wizard.client.post(_RENDERS, json=_body(), headers=_auth(token))
    assert response.status_code == 409
    assert _code(response) == "video_busy"
    assert response.json()["error"]["details"] == {"id": str(in_flight)}


async def test_a_full_backlog_is_503_retry_after_60(nv: NameVideo) -> None:
    for user in range(4):
        _add_in_flight(nv, owner=f"tg:{900 + user}", user=900 + user)
    nv.use(policy=NameVideoPolicy(enabled=True, max_backlog=4))
    token = await bearer(nv.wizard)
    response = await nv.wizard.client.post(_RENDERS, json=_body(), headers=_auth(token))
    assert response.status_code == 503
    assert _code(response) == "video_queue_full"
    assert response.headers["retry-after"] == "60"


async def test_switched_off_is_video_unavailable(nv: NameVideo) -> None:
    nv.use(policy=NameVideoPolicy(enabled=False))
    token = await bearer(nv.wizard)
    response = await nv.wizard.client.post(_RENDERS, json=_body(), headers=_auth(token))
    assert response.status_code == 503
    assert _code(response) == "video_unavailable"


async def test_a_failed_enqueue_is_unavailable_and_refunded(nv: NameVideo) -> None:
    nv.queue.fail = True
    token = await bearer(nv.wizard)
    response = await nv.wizard.client.post(_RENDERS, json=_body(), headers=_auth(token))
    assert response.status_code == 503
    assert _code(response) == "video_unavailable"
    assert nv.budget.refunds


async def test_a_second_request_for_the_same_name_is_the_owners_cached_video(
    nv: NameVideo,
) -> None:
    token = await bearer(nv.wizard)
    first = await nv.wizard.client.post(_RENDERS, json=_body(), headers=_auth(token))
    video_id = UUID(first.json()["id"])
    key = nv.repo.rows[video_id].cache_key
    # a SHAREABLE render (the media carries the key): only those are served again (§2.9)
    media = nv.repo.add_media(cache_key=key, expires_at=nv.wizard.clock.now + timedelta(days=30))
    nv.repo.rows[video_id] = dataclasses.replace(
        nv.repo.rows[video_id],
        status="done",
        media_id=media.id,
        expires_at=nv.wizard.clock.now + timedelta(days=1),
    )
    again = await nv.wizard.client.post(_RENDERS, json=_body(), headers=_auth(token))
    assert again.status_code == 202
    assert again.json()["cached"] is True
    assert again.json()["status"] == "done"
    assert again.json()["id"] == str(video_id)


# ---------------------------------------------------------------------------
# POST: the limiter
# ---------------------------------------------------------------------------
async def test_a_limiter_fault_refuses_closed(nv: NameVideo) -> None:
    token = await bearer(nv.wizard)
    nv.wizard.counters.is_down = True
    response = await nv.wizard.client.post(_RENDERS, json=_body(), headers=_auth(token))
    assert response.status_code == 503
    assert _code(response) == "service_unavailable"
    assert nv.repo.rows == {}
    assert nv.budget.used == {}


async def test_refused_names_do_not_spend_the_render_limiter(nv: NameVideo) -> None:
    token = await bearer(nv.wizard)
    for typo in ("Ali 2", "Ali_", "   ", "Ali#"):
        refused = await nv.wizard.client.post(
            _RENDERS, json=_body(recipientName=typo), headers=_auth(token)
        )
        assert refused.status_code == 422
        assert _code(refused) == "video_name_refused"
    accepted = await nv.wizard.client.post(_RENDERS, json=_body(), headers=_auth(token))
    assert accepted.status_code == 202


async def test_the_fourth_render_in_a_minute_is_rate_limited(nv: NameVideo) -> None:
    token = await bearer(nv.wizard)
    for _ in range(3):
        response = await nv.wizard.client.post(_RENDERS, json=_body(), headers=_auth(token))
        assert response.status_code in (202, 409)
    limited = await nv.wizard.client.post(_RENDERS, json=_body(), headers=_auth(token))
    assert limited.status_code == 429
    assert _code(limited) == "rate_limited"
    assert int(limited.headers["retry-after"]) >= 1


# ---------------------------------------------------------------------------
# GET /api/namevideo/renders/{id}
# ---------------------------------------------------------------------------
async def test_the_owner_polls_a_queued_video(nv: NameVideo) -> None:
    video_id = _add_in_flight(nv)
    token = await bearer(nv.wizard)
    response = await nv.wizard.client.get(f"{_RENDERS}/{video_id}", headers=_auth(token))
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body["status"] == "queued"
    assert body["templateId"] == "qorbobo"
    assert body["lang"] == "uz"
    assert body["media"] is None
    assert body["failure"] is None
    assert body["delivery"] == {"deliveredAt": None, "error": None}


@pytest.mark.parametrize("which", ["other_owner", "unknown", "malformed", "anonymous"])
async def test_a_video_the_caller_cannot_see_is_a_404(nv: NameVideo, which: str) -> None:
    other = _add_in_flight(nv, owner="tg:999", user=999)
    path = {
        "other_owner": f"{_RENDERS}/{other}",
        "unknown": f"{_RENDERS}/{uuid4()}",
        "malformed": f"{_RENDERS}/not-a-uuid",
        "anonymous": f"{_RENDERS}/{_add_in_flight(nv)}",
    }[which]
    headers = {} if which == "anonymous" else _auth(await bearer(nv.wizard))
    response = await nv.wizard.client.get(path, headers=headers)
    assert response.status_code == 404
    assert _code(response) == "not_found"


def _verify(nv: NameVideo, url: str, purpose: MediaPurpose) -> MediaVerdict:
    assert url.startswith(MEDIA_PATH_PREFIX + "/")
    expires, signature, key = url[len(MEDIA_PATH_PREFIX) + 1 :].split("/", 2)
    return nv.wizard.container.media_signer.verify(
        expires=expires, signature=signature, key=key, purpose=purpose, now=nv.wizard.clock.now
    )


async def test_a_done_video_carries_signed_media_links_that_verify(nv: NameVideo) -> None:
    video_id = _add_done(nv)
    media_id = nv.repo.rows[video_id].media_id
    token = await bearer(nv.wizard)
    body = (await nv.wizard.client.get(f"{_RENDERS}/{video_id}", headers=_auth(token))).json()
    assert body["status"] == "done"
    assert body["expiresAt"] is not None
    media = body["media"]
    assert media["durationS"] == 27
    assert (media["width"], media["height"]) == (720, 1280)
    for name, filename, mime in (
        ("video", "video.mp4", "video/mp4"),
        ("poster", "poster.jpg", "image/jpeg"),
    ):
        entry = media[name]
        assert entry["mime"] == mime
        assert entry["expiresInS"] == 3600
        assert entry["url"].endswith(f"/namevideos/{media_id}/{filename}")
        assert _verify(nv, entry["url"], MediaPurpose.PLAY) is MediaVerdict.VALID
        download = entry["downloadUrl"]
        assert download.endswith("?dl=1")
        assert _verify(nv, download.removesuffix("?dl=1"), MediaPurpose.DOWNLOAD) is (
            MediaVerdict.VALID
        )
    assert "thumb" not in str(media)


async def test_a_failed_video_reports_its_failure_object(nv: NameVideo) -> None:
    video_id = _add_in_flight(nv)
    nv.repo.rows[video_id] = dataclasses.replace(
        nv.repo.rows[video_id],
        status="failed",
        failure_code="name",
        failure_reason="too_long_for_template",
    )
    token = await bearer(nv.wizard)
    body = (await nv.wizard.client.get(f"{_RENDERS}/{video_id}", headers=_auth(token))).json()
    assert body["status"] == "failed"
    assert body["failure"] == {"code": "name", "reason": "too_long_for_template"}
    assert body["media"] is None


async def test_the_delivery_error_reflects_the_row(nv: NameVideo) -> None:
    video_id = _add_done(nv)
    nv.repo.rows[video_id] = dataclasses.replace(nv.repo.rows[video_id], delivery_error="blocked")
    token = await bearer(nv.wizard)
    body = (await nv.wizard.client.get(f"{_RENDERS}/{video_id}", headers=_auth(token))).json()
    assert body["delivery"] == {"deliveredAt": None, "error": "blocked"}


# ---------------------------------------------------------------------------
# POST /api/namevideo/renders/{id}/send
# ---------------------------------------------------------------------------
async def test_an_anonymous_send_is_401(nv: NameVideo) -> None:
    video_id = _add_done(nv)
    response = await nv.wizard.client.post(f"{_RENDERS}/{video_id}/send")
    assert response.status_code == 401
    assert _code(response) == "auth_required"


async def test_the_owner_sends_to_their_chat_once_per_30_s(nv: NameVideo) -> None:
    video_id = _add_done(nv)
    token = await bearer(nv.wizard)
    sent = await nv.wizard.client.post(f"{_RENDERS}/{video_id}/send", headers=_auth(token))
    assert sent.status_code == 202
    assert sent.json() == {"sent": True}
    assert nv.queue.jobs == [(video_id, TELEGRAM_USER_ID, None)]

    again = await nv.wizard.client.post(f"{_RENDERS}/{video_id}/send", headers=_auth(token))
    assert again.status_code == 429
    assert _code(again) == "rate_limited"
    assert again.headers["retry-after"] == "30"
    assert len(nv.queue.jobs) == 1

    nv.wizard.clock.now += timedelta(seconds=31)
    later = await nv.wizard.client.post(f"{_RENDERS}/{video_id}/send", headers=_auth(token))
    assert later.status_code == 202


async def test_sending_a_video_still_rendering_is_409(nv: NameVideo) -> None:
    video_id = _add_in_flight(nv)
    token = await bearer(nv.wizard)
    response = await nv.wizard.client.post(f"{_RENDERS}/{video_id}/send", headers=_auth(token))
    assert response.status_code == 409
    assert _code(response) == "video_busy"
    assert response.json()["error"]["details"] == {"id": str(video_id)}


async def test_sending_another_owners_video_is_404(nv: NameVideo) -> None:
    other = _add_done(nv, owner="tg:999", user=999)
    token = await bearer(nv.wizard)
    response = await nv.wizard.client.post(f"{_RENDERS}/{other}/send", headers=_auth(token))
    assert response.status_code == 404
    assert nv.queue.jobs == []


async def test_switched_off_the_send_and_preview_routes_are_inert(nv: NameVideo) -> None:
    """§2.13: off means no new Telegram upload and no preview stream, even for an owner."""
    url = await _preview_url(nv)
    video_id = _add_done(nv)
    token = await bearer(nv.wizard)
    nv.use(policy=NameVideoPolicy(enabled=False))

    sent = await nv.wizard.client.post(f"{_RENDERS}/{video_id}/send", headers=_auth(token))
    preview = await nv.wizard.client.get(url)

    assert (sent.status_code, _code(sent)) == (503, "video_unavailable")
    assert (preview.status_code, _code(preview)) == (503, "video_unavailable")
    assert nv.queue.jobs == []
    # the owner can still read their finished video's status
    status = await nv.wizard.client.get(f"{_RENDERS}/{video_id}", headers=_auth(token))
    assert status.status_code == 200


# ---------------------------------------------------------------------------
# GET /api/catalog features (§2.13)
# ---------------------------------------------------------------------------
async def test_the_catalog_features_reflect_the_switch_and_the_offer(
    nv: NameVideo, tmp_path: Path
) -> None:
    client: httpx.AsyncClient = nv.wizard.client
    features = (await client.get("/api/catalog")).json()["features"]
    assert features == {"newyearCards": False, "nameVideos": True}
    nv.use(root=tmp_path / "empty")
    assert (await client.get("/api/catalog")).json()["features"]["nameVideos"] is False
    nv.use(policy=NameVideoPolicy(enabled=False), root=nv.root)
    assert (await client.get("/api/catalog")).json()["features"]["nameVideos"] is False
    nv.use(unwired=True)
    assert (await client.get("/api/catalog")).json()["features"]["nameVideos"] is False


# ---------------------------------------------------------------------------
# Privacy
# ---------------------------------------------------------------------------
async def test_logs_never_carry_a_name_or_any_base64(
    nv: NameVideo, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    token = await bearer(nv.wizard)
    started = await nv.wizard.client.post(
        _RENDERS,
        json=_body(photo={"mime": "image/jpeg", "data": _PHOTO_B64}),
        headers=_auth(token),
    )
    assert started.status_code == 202
    video_id = started.json()["id"]
    await nv.wizard.client.get(f"{_RENDERS}/{video_id}", headers=_auth(token))
    await nv.wizard.client.post(
        _RENDERS,
        json=_body(photo={"mime": "image/jpeg", "data": "@@" + _PHOTO_B64[:40]}),
        headers=_auth(token),
    )
    await nv.wizard.client.post(_RENDERS, json=_body(extra=_PHOTO_B64[:40]), headers=_auth(token))

    assert any(
        getattr(record, "event", None) == "webapi.namevideo.requested" for record in caplog.records
    )
    for record in caplog.records:
        text = record.getMessage() + repr(record.__dict__)
        assert _NAME not in text
        assert _PHOTO_B64[:40] not in text


# ---------------------------------------------------------------------------
# Paid extra videos (NEW_YEAR_NAME_VIDEO_SPEC §10.6): 402 with the offer, the purchase route
# opening the SAME Rahmat checkout the songs use (keyed on the purchase), and the payment route
# telling the order page where to send the payer back. The purchase store is the real one.
# ---------------------------------------------------------------------------
_PRICE = 500_000
_POLICY = NameVideoPolicy(enabled=True, per_day=1, extra_price_minor=_PRICE)


def _purchase(purchase_id: object) -> str:
    return f"/api/namevideo/purchases/{purchase_id}"


@pytest.fixture
def selling(nv: NameVideo) -> FakeRhmtClient:
    """Name videos with extras on, the real purchase store, and the fake Rahmat rail."""
    client = FakeRhmtClient()
    wizard = nv.wizard
    nv.use(policy=_POLICY, purchases=SqlNameVideoPurchases(wizard.container.session_factory))
    use_container(
        wizard, replace(wizard.container, rahmat=_never_paused_rail(wizard.container, client))
    )
    return client


async def _offer(nv: NameVideo, token: str) -> dict[str, object]:
    nv.budget.used[_OWNER] = 1  # today's free video is spent
    response = await nv.wizard.client.post(_RENDERS, json=_body(), headers=_auth(token))
    assert response.status_code == 402, response.text
    assert _code(response) == "video_payment_required"
    details: dict[str, object] = response.json()["error"]["details"]
    return details


async def _intents(wizard: Wizard) -> list[PaymentIntentRow]:
    async with wizard.container.session_factory() as session:
        return list((await session.scalars(sa.select(PaymentIntentRow))).all())


async def test_over_the_cap_the_render_is_offered_for_its_price(
    nv: NameVideo, selling: FakeRhmtClient
) -> None:
    token = await bearer(nv.wizard)

    details = await _offer(nv, token)

    assert details["amountMinor"] == _PRICE
    assert details["amount"] == "5 000"
    assert details["currency"] == "UZS"
    assert details["resetsAt"] and details["validUntil"]
    assert nv.queue.jobs == []  # nothing renders until it is paid
    status = await nv.wizard.client.get(_purchase(details["purchaseId"]), headers=_auth(token))
    assert status.status_code == 200
    assert status.json()["state"] == "awaiting" and status.json()["videoId"] is None


async def test_without_a_web_rail_over_the_cap_is_still_the_daily_limit(nv: NameVideo) -> None:
    nv.use(policy=_POLICY, purchases=SqlNameVideoPurchases(nv.wizard.container.session_factory))
    assert nv.wizard.container.rahmat is None
    nv.budget.used[_OWNER] = 1
    token = await bearer(nv.wizard)

    response = await nv.wizard.client.post(_RENDERS, json=_body(), headers=_auth(token))

    assert response.status_code == 429 and _code(response) == "video_daily_limit"
    templates = await nv.wizard.client.get(_TEMPLATES, headers=_auth(token))
    assert templates.json()["extraPrice"] is None


async def test_the_gallery_shows_the_extra_price_and_the_paid_credits(
    nv: NameVideo, selling: FakeRhmtClient
) -> None:
    token = await bearer(nv.wizard)

    body = (await nv.wizard.client.get(_TEMPLATES, headers=_auth(token))).json()

    assert body["extraPrice"] == {"amountMinor": _PRICE, "amount": "5 000", "currency": "UZS"}
    assert body["paidCredits"] == 0


async def test_paying_opens_the_rahmat_page_keyed_on_the_purchase_once(
    nv: NameVideo, selling: FakeRhmtClient
) -> None:
    token = await bearer(nv.wizard)
    details = await _offer(nv, token)
    purchase_id = UUID(str(details["purchaseId"]))

    first = await nv.wizard.client.post(_purchase(purchase_id) + "/checkout", headers=_auth(token))
    again = await nv.wizard.client.post(_purchase(purchase_id) + "/checkout", headers=_auth(token))

    assert first.status_code == 200, first.text
    body = first.json()
    assert body["checkoutUrl"] == "https://checkout.rhmt.test/inv-1"
    assert body["amountMinor"] == _PRICE
    assert body["returnPath"] == f"/yangi-yil-tabriklari?p={purchase_id}"
    assert again.json()["intentRef"] == body["intentRef"]  # a double tap, one payment
    intents = await _intents(nv.wizard)
    assert len(intents) == 1
    assert intents[0].product is IntentProduct.NAMEVIDEO
    assert intents[0].idempotency_key == purchase_key(purchase_id, "rhmt")
    assert intents[0].amount_minor == _PRICE
    # The order page this payer returns to is told where the video is.
    payment = await nv.wizard.client.get(f"/api/payments/{body['intentRef']}", headers=_auth(token))
    assert payment.json()["nameVideoPurchaseId"] == str(purchase_id)


async def test_a_lapsed_offer_cannot_be_paid(nv: NameVideo, selling: FakeRhmtClient) -> None:
    token = await bearer(nv.wizard)
    details = await _offer(nv, token)
    # The offer's hour is up (moved on the row: moving the clock would expire the token too).
    lapsed = nv.wizard.clock.now - OFFER_TTL - timedelta(seconds=1)
    async with nv.wizard.container.session_factory.begin() as session:
        await session.execute(
            sa.update(NameVideoPurchaseRow)
            .where(NameVideoPurchaseRow.id == UUID(str(details["purchaseId"])))
            .values(valid_until=lapsed, expires_at=lapsed)
        )

    response = await nv.wizard.client.post(
        _purchase(details["purchaseId"]) + "/checkout", headers=_auth(token)
    )

    assert response.status_code == 410 and _code(response) == "video_offer_expired"
    assert await _intents(nv.wizard) == []


async def test_someone_elses_or_an_unknown_purchase_is_a_404(
    nv: NameVideo, selling: FakeRhmtClient
) -> None:
    token = await bearer(nv.wizard)
    for raw in (str(uuid4()), "not-a-uuid"):
        assert (await nv.wizard.client.get(_purchase(raw), headers=_auth(token))).status_code == 404
        paid = await nv.wizard.client.post(_purchase(raw) + "/checkout", headers=_auth(token))
        assert paid.status_code == 404


async def test_paying_on_the_website_needs_its_csrf_token(
    nv: NameVideo, selling: FakeRhmtClient
) -> None:
    session = await sign_in(nv.wizard)
    nv.budget.used[_OWNER] = 1
    refused = await nv.wizard.client.post(_RENDERS, json=_body())
    assert refused.status_code == 403
    offered = await nv.wizard.client.post(
        _RENDERS, json=_body(), headers={CSRF_HEADER: session["csrfToken"]}
    )
    purchase_id = offered.json()["error"]["details"]["purchaseId"]

    without = await nv.wizard.client.post(_purchase(purchase_id) + "/checkout")
    with_token = await nv.wizard.client.post(
        _purchase(purchase_id) + "/checkout", headers={CSRF_HEADER: session["csrfToken"]}
    )

    assert without.status_code == 403
    assert with_token.status_code == 200, with_token.text
