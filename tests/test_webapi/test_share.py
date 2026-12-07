"""Share links: the owner's switch, the public ``/g/`` page, its media, its limiter.

WEB_AND_MINI_APP_BUILD_PLAN §2 and §4.4 ("recipient name never public"), WEB_AND_MINI_APP_PLAN
§6, MOCKUP_SPEC MA-7 and W-3. The privacy test seeds an order whose recipient has a name that
appears nowhere else in the fixtures, then searches every byte and header the public side
answers with.
"""

from __future__ import annotations

import html
import json
import re
import shutil
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import Any, Final
from uuid import UUID, uuid4

import httpx
import pytest
import sqlalchemy as sa

from bayram.contracts import AssetKind, NameCandidate, NameStrategy, OrderState, SaleChannel, is_ok
from bayram.db.models import AssetRow, BriefRow, ShareLinkStatsRow
from bayram.db.models.share_link import ShareLinkRow
from bayram.db.repository import SqlKitRepository
from bayram.db.retention import DEFAULT_RETENTION_POLICY, RetentionClass
from bayram.webapi import app as webapi_app
from bayram.webapi.identity import CSRF_HEADER
from bayram.webapi.routers import share as share_router
from bayram.webapi.share_page import OG_DESCRIPTION, OG_IMAGE_PATH, OG_TITLE, SHARE_PLACEHOLDERS
from tests.conftest import make_brief, make_name
from tests.test_db.conftest import new_order
from tests.test_webapi.conftest import (
    TELEGRAM_USER_ID,
    Wizard,
    second_browser,
    sign_in,
    use_container,
)

#: A recipient whose name is in no other fixture, in every form the brief stores it.
_RECIPIENT_RAW: Final[str] = "zebiniso-xonim qizgʻaldoq"
_RECIPIENT_DISPLAY: Final[str] = "Zebinisoxonim Qizgʻaldoqova"
_RECIPIENT_LOOKUP: Final[str] = "zebinisoxonimqizgaldoqova"
_NEEDLES: Final[tuple[str, ...]] = ("zebiniso", "qizgʻaldoq", "qizg'aldoq", "qizgaldoq")

_SONG: Final[bytes] = bytes(range(256)) * 8  # 2048 bytes
_CARD: Final[bytes] = b"\x89PNG\r\n\x1a\n" + bytes(64)
_LIFE: Final[timedelta] = timedelta(days=365)
_WEBAPP_SHARE_HTML: Final[Path] = Path(__file__).resolve().parents[2] / "webapp" / "share.html"


def _distinctive_brief() -> Any:
    recipient = make_name(
        raw=_RECIPIENT_RAW,
        display=_RECIPIENT_DISPLAY,
        lookup_key=_RECIPIENT_LOOKUP,
        candidates=(
            NameCandidate(text=_RECIPIENT_DISPLAY, strategy=NameStrategy.STRIPPED, rank=0),
        ),
    )
    return make_brief(recipient=recipient, note=f"For {_RECIPIENT_DISPLAY}, with love.")


async def _order(
    wizard: Wizard,
    *,
    telegram_user_id: int = TELEGRAM_USER_ID,
    state: OrderState = OrderState.DELIVERED,
    with_song: bool = True,
) -> UUID:
    clock = wizard.clock
    repository = SqlKitRepository(
        wizard.container.session_factory, policy=DEFAULT_RETENTION_POLICY, clock=clock
    )
    order = new_order(state=state, brief=_distinctive_brief()).model_copy(
        update={"telegram_user_id": telegram_user_id, "channel": SaleChannel.WEB}
    )
    assert is_ok(await repository.create_order(order))
    if not with_song:
        return order.id
    archive = wizard.container.settings.archive_root
    async with wizard.container.session_factory.begin() as session:
        for kind, mime, name, body in (
            (AssetKind.SONG, "audio/mpeg", "song.mp3", _SONG),
            (AssetKind.LYRIC_CARD, "image/png", "lyrics.png", _CARD),
        ):
            key = f"orders/{order.id}/{name}"
            session.add(
                AssetRow(
                    id=uuid4(),
                    order_id=order.id,
                    kind=kind,
                    variant_index=0,
                    path=f"/srv/workspace/{order.id}/{name}",
                    storage_key=key,
                    mime=mime,
                    size_bytes=len(body),
                    duration_s=61.5 if kind is AssetKind.SONG else 0.0,
                    sha256="ab" * 32,
                    retention_class=RetentionClass.PAID_AUDIO,
                    expires_at=clock.now + _LIFE,
                    created_at=clock.now,
                )
            )
            target = archive / key
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(body)
    return order.id


@pytest.fixture
def built_share_page(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """A "built" bundle whose share.html is the real webapp/share.html, tokens and all."""
    static = tmp_path / "static"
    static.mkdir()
    shutil.copy(_WEBAPP_SHARE_HTML, static / "share.html")
    monkeypatch.setattr(webapi_app, "STATIC_DIR", static)
    return static


async def _share(wizard: Wizard, order_id: UUID, csrf: str, **options: Any) -> httpx.Response:
    return await wizard.client.post(
        f"/api/orders/{order_id}/share", json=options, headers={CSRF_HEADER: csrf}
    )


async def _shared(wizard: Wizard, **options: Any) -> tuple[UUID, str, str]:
    """Sign in, seed an order, share it; returns ``(order_id, code, csrf)``."""
    session = await sign_in(wizard)
    order_id = await _order(wizard)
    response = await _share(wizard, order_id, session["csrfToken"], **options)
    assert response.status_code == 200, response.text
    return order_id, response.json()["link"]["code"], session["csrfToken"]


async def _stats(wizard: Wizard, code: str) -> tuple[int, int]:
    async with wizard.container.session_factory() as session:
        row = (
            await session.execute(
                sa.select(ShareLinkStatsRow.views, ShareLinkStatsRow.plays)
                .join(ShareLinkRow, ShareLinkRow.id == ShareLinkStatsRow.share_link_id)
                .where(ShareLinkRow.short_code == code)
            )
        ).one()
    return row.views, row.plays


def _csp_nonce(response: httpx.Response) -> str:
    found = re.search(r"'nonce-([A-Za-z0-9_-]+)'", response.headers["content-security-policy"])
    assert found is not None
    return found.group(1)


def _island(text: str) -> dict[str, Any]:
    found = re.search(
        r'<script id="bayram-share" type="application/json">(.*?)</script>', text, re.S
    )
    assert found is not None
    parsed: dict[str, Any] = json.loads(found.group(1))
    return parsed


# ---------------------------------------------------------------------------
# The owner's switch
# ---------------------------------------------------------------------------
async def test_sharing_is_off_until_turned_on_and_then_answers_one_live_link(
    wizard: Wizard,
) -> None:
    # Arrange
    session = await sign_in(wizard)
    order_id = await _order(wizard)
    csrf = session["csrfToken"]

    # Act
    before = await wizard.client.get(f"/api/orders/{order_id}/share")
    first = await _share(wizard, order_id, csrf)
    again = await _share(wizard, order_id, csrf, showLyrics=True, senderDisplay="  Aziz   aka ")
    after = await wizard.client.get(f"/api/orders/{order_id}/share")

    # Assert — off by default; one code, kept across a change of options.
    assert before.json() == {"link": None}
    link = first.json()["link"]
    assert link["showLyrics"] is False and link["senderDisplay"] is None
    assert re.fullmatch(r"[0-9A-Za-z]{12}", link["code"])
    assert link["url"] == f"{wizard.container.settings.share_origin}/g/{link['code']}"
    updated = again.json()["link"]
    assert updated["code"] == link["code"]
    assert updated["showLyrics"] is True
    assert updated["senderDisplay"] == "Aziz aka"
    assert after.json()["link"]["code"] == link["code"]


async def test_turning_sharing_off_kills_the_code_and_turning_it_on_mints_a_new_one(
    wizard: Wizard,
) -> None:
    # Arrange
    order_id, code, csrf = await _shared(wizard)

    # Act
    revoked = await wizard.client.delete(
        f"/api/orders/{order_id}/share", headers={CSRF_HEADER: csrf}
    )
    again = await wizard.client.delete(f"/api/orders/{order_id}/share", headers={CSRF_HEADER: csrf})
    page = await wizard.client.get(f"/g/{code}")
    audio = await wizard.client.get(f"/g/{code}/audio")
    state = await wizard.client.get(f"/api/orders/{order_id}/share")
    reshared = await _share(wizard, order_id, csrf)

    # Assert
    assert revoked.status_code == 204 and again.status_code == 204
    assert page.status_code == 410
    assert "Bu havola endi ishlamaydi." in page.text
    assert audio.status_code == 410
    assert audio.json()["error"]["code"] == "share_gone"
    assert state.json() == {"link": None}
    assert reshared.json()["link"]["code"] != code


async def test_only_a_signed_in_owner_may_share_and_only_a_delivered_song(
    wizard: Wizard,
) -> None:
    # Arrange
    anonymous = await wizard.client.post(f"/api/orders/{uuid4()}/share", json={})
    session = await sign_in(wizard)
    csrf = session["csrfToken"]
    foreign = await _order(wizard, telegram_user_id=TELEGRAM_USER_ID + 1)
    generating = await _order(wizard, state=OrderState.GENERATING)
    no_song = await _order(wizard, with_song=False)

    # Act / Assert
    assert anonymous.status_code == 401
    assert (await _share(wizard, foreign, csrf)).status_code == 404
    assert (
        await wizard.client.delete(f"/api/orders/{foreign}/share", headers={CSRF_HEADER: csrf})
    ).status_code == 404
    refused = await _share(wizard, generating, csrf)
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "share_unavailable"
    assert (await _share(wizard, no_song, csrf)).status_code == 409


async def test_a_share_write_needs_our_origin_and_the_csrf_token(wizard: Wizard) -> None:
    # Arrange
    await sign_in(wizard)
    order_id = await _order(wizard)

    # Act
    no_csrf = await wizard.client.post(f"/api/orders/{order_id}/share", json={})
    foreign_origin = await wizard.client.delete(
        f"/api/orders/{order_id}/share", headers={"Origin": "https://evil.example"}
    )

    # Assert
    assert no_csrf.status_code == 403 and no_csrf.json()["error"]["code"] == "csrf_failed"
    assert foreign_origin.status_code == 403
    assert foreign_origin.json()["error"]["code"] == "origin_refused"


@pytest.mark.parametrize(
    ("sender", "reason"),
    [("A" * 65, "too_long"), ("Aziz‮kA", "character"), ("Aziz\x00", "character")],
)
async def test_an_unusable_sender_line_is_refused(wizard: Wizard, sender: str, reason: str) -> None:
    # Arrange
    session = await sign_in(wizard)
    order_id = await _order(wizard)

    # Act
    response = await _share(wizard, order_id, session["csrfToken"], senderDisplay=sender)

    # Assert
    assert response.status_code == 422
    assert response.json()["error"]["details"]["reason"] == reason


async def test_a_blank_sender_line_is_no_sender_line(wizard: Wizard) -> None:
    session = await sign_in(wizard)
    order_id = await _order(wizard)
    response = await _share(wizard, order_id, session["csrfToken"], senderDisplay=" \t ")
    assert response.json()["link"]["senderDisplay"] is None


# ---------------------------------------------------------------------------
# The public page
# ---------------------------------------------------------------------------
async def test_the_page_is_the_filled_share_html_with_constant_og_tags_and_the_nonce(
    wizard: Wizard, built_share_page: Path
) -> None:
    # Arrange
    _, code, _ = await _shared(wizard, senderDisplay='Aziz </script><b x="1">&amp;')
    stranger = second_browser(wizard)

    # Act
    async with stranger:
        response = await stranger.get(f"/g/{code}")

    # Assert — every token filled, OG constants, the CSP's own nonce in the meta element.
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert response.headers["x-robots-tag"] == "noindex, nofollow"
    assert response.headers["cache-control"] == "no-store"
    text = response.text
    for token in (*SHARE_PLACEHOLDERS, "__BAYRAM_CSP_NONCE__"):
        assert token not in text
    share_origin = wizard.container.settings.share_origin
    assert f'<meta property="og:title" content="{html.escape(OG_TITLE)}" />' in text
    assert f'<meta property="og:description" content="{html.escape(OG_DESCRIPTION)}" />' in text
    assert f'content="{share_origin}{OG_IMAGE_PATH}"' in text
    assert f'content="{share_origin}/g/{code}"' in text
    assert f'<meta name="csp-nonce" content="{_csp_nonce(response)}" />' in text
    # The sender's line is data, escaped so it cannot close the island or open markup.
    assert "</script><b" not in text
    island = _island(text)
    assert island["senderDisplay"] == 'Aziz </script><b x="1">&amp;'
    assert island["audioPath"] == f"/g/{code}/audio"
    assert island["lyricsPath"] is None
    assert island["createUrl"].endswith(f"/?ref={code}")
    assert await _stats(wizard, code) == (1, 0)


async def test_no_public_response_ever_carries_the_recipients_name(
    wizard: Wizard, built_share_page: Path
) -> None:
    # Arrange — lyrics shown and a sender line, so every optional part of the page is on.
    order_id, code, csrf = await _shared(wizard, showLyrics=True, senderDisplay="Aziz")
    async with wizard.container.session_factory() as session:
        stored = await session.scalar(
            sa.select(BriefRow.recipient_name_display).where(BriefRow.order_id == order_id)
        )
    assert stored == _RECIPIENT_DISPLAY  # the name really is in the database
    stranger = second_browser(wizard)

    # Act
    async with stranger:
        responses = [
            await stranger.get(f"/g/{code}"),
            await stranger.get(f"/g/{code}/audio"),
            await stranger.get(f"/g/{code}/audio", headers={"Range": "bytes=0-99"}),
            await stranger.head(f"/g/{code}/audio"),
            await stranger.get(f"/g/{code}/lyrics"),
        ]
        await wizard.client.delete(f"/api/orders/{order_id}/share", headers={CSRF_HEADER: csrf})
        responses.append(await stranger.get(f"/g/{code}"))
        responses.append(await stranger.get(f"/g/{code}/audio"))

    # Assert — not in any body, not in any header, in any case.
    assert [r.status_code for r in responses] == [200, 200, 206, 200, 200, 410, 410]
    assert _island(responses[0].text)["lyricsPath"] == f"/g/{code}/lyrics"
    for response in responses:
        haystack = (
            response.content.decode("utf-8", "replace")
            + "\n".join(f"{k}: {v}" for k, v in response.headers.items())
        ).casefold()
        for needle in _NEEDLES:
            assert needle.casefold() not in haystack, (response.request.url, needle)


async def test_an_unknown_expired_or_malformed_code_is_refused_without_a_hint(
    wizard: Wizard, built_share_page: Path
) -> None:
    # Arrange
    _, code, _ = await _shared(wizard)

    # Act
    unknown = await wizard.client.get("/g/ZZZZZZZZZZZZ")
    malformed = await wizard.client.get("/g/short")
    wizard.clock.now = wizard.clock.now + _LIFE + timedelta(seconds=1)
    expired = await wizard.client.get(f"/g/{code}")

    # Assert — gone and never-existed are one answer; a malformed code is a plain 404.
    assert unknown.status_code == 410 and expired.status_code == 410
    assert unknown.text.replace(_csp_nonce(unknown), "") == expired.text.replace(
        _csp_nonce(expired), ""
    )
    assert unknown.headers["x-robots-tag"] == "noindex, nofollow"
    assert malformed.status_code == 404
    assert malformed.json()["error"]["code"] == "not_found"


async def test_without_a_bundle_dev_serves_the_placeholder_and_prod_none(
    wizard: Wizard, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # Arrange
    empty = tmp_path / "no-bundle"
    empty.mkdir()
    monkeypatch.setattr(webapi_app, "STATIC_DIR", empty)
    _, code, _ = await _shared(wizard)

    # Act
    dev = await wizard.client.get(f"/g/{code}")
    prod_settings = wizard.container.settings.model_copy(update={"environment": "prod"})
    use_container(wizard, replace(wizard.container, settings=prod_settings))
    prod = await wizard.client.get(f"/g/{code}")

    # Assert
    assert dev.status_code == 200
    assert f'src="/g/{code}/audio"' in dev.text
    assert prod.status_code == 404


# ---------------------------------------------------------------------------
# The media
# ---------------------------------------------------------------------------
async def test_the_audio_streams_with_ranges_and_counts_one_play_per_listen(
    wizard: Wizard,
) -> None:
    # Arrange
    _, code, _ = await _shared(wizard)

    # Act
    whole = await wizard.client.get(f"/g/{code}/audio")
    first = await wizard.client.get(f"/g/{code}/audio", headers={"Range": "bytes=0-"})
    later = await wizard.client.get(f"/g/{code}/audio", headers={"Range": "bytes=1024-"})
    head = await wizard.client.head(f"/g/{code}/audio")
    cached = await wizard.client.get(
        f"/g/{code}/audio", headers={"If-None-Match": whole.headers["etag"]}
    )

    # Assert
    assert whole.status_code == 200 and whole.content == _SONG
    assert whole.headers["content-type"] == "audio/mpeg"
    assert whole.headers["content-disposition"] == 'inline; filename="bayram-song.mp3"'
    assert whole.headers["x-robots-tag"] == "noindex, nofollow"
    assert first.status_code == 206 and later.status_code == 206
    assert later.content == _SONG[1024:]
    assert head.status_code == 200 and head.content == b""
    assert cached.status_code == 304
    # whole + first-byte range = 2 plays; a seek, a HEAD and a 304 are not listens.
    assert await _stats(wizard, code) == (0, 2)


async def test_a_safari_style_probe_then_the_real_request_is_one_play(wizard: Wizard) -> None:
    # Arrange
    _, code, _ = await _shared(wizard)

    # Act — Safari/iOS probe with ``bytes=0-1`` and then ask for the whole range.
    probe = await wizard.client.get(f"/g/{code}/audio", headers={"Range": "bytes=0-1"})
    real = await wizard.client.get(
        f"/g/{code}/audio", headers={"Range": f"bytes=0-{len(_SONG) - 1}"}
    )

    # Assert
    assert probe.status_code == 206 and probe.content == _SONG[:2]
    assert real.status_code == 206 and real.content == _SONG
    assert await _stats(wizard, code) == (0, 1)


@pytest.mark.parametrize(
    "agent",
    [
        "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)",
        "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; GPTBot/1.2)",
        "TelegramBot (like TwitterBot)",
        "facebookexternalhit/1.1",
        "Mozilla/5.0 (Linux; Android 5.0) AppleWebKit/537.36 (compatible; Bytespider)",
    ],
)
async def test_a_crawler_is_served_but_counts_no_view_and_no_play(
    wizard: Wizard, agent: str
) -> None:
    # Arrange
    _, code, _ = await _shared(wizard)

    # Act
    page = await wizard.client.get(f"/g/{code}", headers={"User-Agent": agent})
    audio = await wizard.client.get(f"/g/{code}/audio", headers={"User-Agent": agent})

    # Assert
    assert page.status_code == 200
    assert page.headers["x-robots-tag"] == "noindex, nofollow"
    assert audio.status_code == 200
    assert await _stats(wizard, code) == (0, 0)


def test_a_browser_is_not_a_crawler() -> None:
    for agent in (
        None,
        "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 "
        "(KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36",
        "python-httpx/0.28.1",
    ):
        assert not share_router.is_crawler(agent), agent


async def test_a_media_store_fault_is_a_503_not_a_crash(
    wizard: Wizard, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Arrange
    _, code, _ = await _shared(wizard)

    async def _down(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("database is down")

    monkeypatch.setattr(share_router, "find_archived_media", _down)

    # Act
    response = await wizard.client.get(f"/g/{code}/audio")

    # Assert
    assert response.status_code == 503


async def test_the_lyric_card_is_served_only_when_the_sender_showed_it(wizard: Wizard) -> None:
    # Arrange
    order_id, code, csrf = await _shared(wizard)

    # Act
    hidden = await wizard.client.get(f"/g/{code}/lyrics")
    await _share(wizard, order_id, csrf, showLyrics=True)
    shown = await wizard.client.get(f"/g/{code}/lyrics")

    # Assert
    assert hidden.status_code == 404
    assert shown.status_code == 200 and shown.content == _CARD
    assert shown.headers["content-type"] == "image/png"


# ---------------------------------------------------------------------------
# The limiter
# ---------------------------------------------------------------------------
async def test_page_lookups_are_rate_limited_per_address(
    wizard: Wizard, built_share_page: Path
) -> None:
    # Arrange
    _, code, _ = await _shared(wizard)

    # Act
    statuses = [(await wizard.client.get(f"/g/{code}")).status_code for _ in range(61)]
    refused = await wizard.client.get("/g/ZZZZZZZZZZZZ")

    # Assert — 60 a minute, then 429 with Retry-After, before any lookup.
    assert statuses[:60] == [200] * 60
    assert statuses[60] == 429
    assert refused.status_code == 429
    assert int(refused.headers["retry-after"]) >= 1
    assert refused.headers["content-type"].startswith("text/html")
    assert await _stats(wizard, code) == (60, 0)


async def test_a_limiter_outage_does_not_take_shared_songs_offline(
    wizard: Wizard, built_share_page: Path, caplog: pytest.LogCaptureFixture
) -> None:
    # Arrange
    _, code, _ = await _shared(wizard)
    wizard.counters.is_down = True

    # Act
    page = await wizard.client.get(f"/g/{code}")
    audio = await wizard.client.get(f"/g/{code}/audio")

    # Assert — fails open, and says so.
    assert page.status_code == 200 and audio.status_code == 200
    assert any(
        getattr(record, "event", None) == "webapi.share.limiter_unavailable"
        for record in caplog.records
    )


async def test_the_share_routes_answer_from_the_share_origin_header_set(
    wizard: Wizard, built_share_page: Path
) -> None:
    """The page's CSP lets ``<audio>`` load ``/g/`` from the share origin."""
    _, code, _ = await _shared(wizard)
    response = await wizard.client.get(f"/g/{code}")
    assert (
        f"{wizard.container.settings.share_origin}/g/"
        in response.headers["content-security-policy"]
    )
