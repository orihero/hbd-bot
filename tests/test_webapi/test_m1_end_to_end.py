"""M1 end to end: a web buyer from an anonymous draft to a public ``/g/`` page.

WEB_AND_MINI_APP_BUILD_PLAN §5 (M1) and its "M1 status" section. Every other web API test
mocks the seam next to the thing it tests; this one wires the REAL processes' code together
over ONE Postgres database, ONE archive directory and ONE Redis, the way the host does:

* the **web API** — the real ASGI app (``create_app``), its container built by
  ``build_webapi_container`` against Postgres, its real Rahmat rail with only the HTTP client
  faked (no socket is opened), Turnstile and the request counters faked;
* the **payme gateway** — the real ASGI app (``bayram.payme.app.create_app``) whose
  ``/rhmt/callback`` verifies a legacy ``success``-scheme md5 signature and settles the
  intent; its queue handle records the notify job instead of sending it;
* the **worker** — ``build_container`` with ``use_fake_providers=True`` (no vendor contacted,
  nothing spent; real orchestrator, real ffmpeg), running ``notify_payment_settled`` and then
  the ``deliver_to_library`` job it queued, with the real Redis as the job's ``ctx["redis"]``
  so the progress stream the web API's SSE replays is a real one.

The lyric is written the production way (WEB_AND_MINI_APP_BUILD_PLAN §10, go-live item 1): the
web API's ``QueuedLyricWriter`` enqueues ``write_web_lyrics`` on the real Redis and a real arq
``Worker`` — running the very entry ``build_kit_worker_settings`` registers, over the worker
container and its fake LLM — writes it and hands the answer back. The queue is one of this
test's own (``_LYRIC_QUEUE``), so nothing else in database 14 is picked up or left behind.

Marked ``integration``: it needs Postgres (``BAYRAM_TEST_POSTGRES_URL``), Redis
(``BAYRAM_TEST_REDIS_URL``, default database 14 of a local server; only this order's own
stream key is written and it is deleted afterwards) and ffmpeg. Missing Postgres or Redis
skips it.
"""

from __future__ import annotations

import asyncio
import hashlib
import html
import json
import os
from collections.abc import AsyncIterator
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Final
from uuid import UUID

import httpx
import pytest
import sqlalchemy as sa
from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import SendMessage
from arq import ArqRedis
from arq.worker import Worker
from fastapi import FastAPI
from redis.asyncio import ConnectionPool, Redis

from bayram.app.lyrics.queued import WEB_LYRICS_JOB_NAME, QueuedLyricWriter
from bayram.config import Settings
from bayram.contracts import Ok, OrderState, SaleChannel
from bayram.db.base import utc_now
from bayram.db.engine import create_engine, ping
from bayram.db.models import Base, OrderRow, PaymentIntentRow, UserRow
from bayram.payme.app import create_app as create_payme_app
from bayram.payme.container import (
    PAYMENT_NOTIFY_JOB_NAME,
    PaymeContainer,
    build_payme_container,
    notify_job_id,
)
from bayram.payme.settings import build_payme_settings
from bayram.pipeline.worker import LIBRARY_JOB_NAME, job_id_for
from bayram.progress_stream import progress_stream_key
from bayram.rhmt.settings import RHMT_ENV_FILE_VAR
from bayram.runtime.container import AppContainer, build_container
from bayram.runtime.jobs import CONTAINER_CTX_KEY, build_kit_worker_settings, deliver_to_library
from bayram.runtime.payme_jobs import notify_payment_settled
from bayram.webapi.app import create_app
from bayram.webapi.container import WebApiContainer, build_webapi_container
from bayram.webapi.identity import CSRF_HEADER
from bayram.webapi.routers.orders import SSE_TIMING_STATE, SseTiming
from tests.test_bot.conftest import BOT_TOKEN, RecordingSession
from tests.test_db.conftest import refuse_a_foreign_database
from tests.test_runtime.conftest import RecordingQueue
from tests.test_webapi.conftest import (
    LOGIN_KEY,
    ORIGIN,
    SESSION_KEY,
    TELEGRAM_USER_ID,
    WIZARD_BASE_URL,
    FakeCounters,
    FakeTurnstile,
    make_rhmt,
    make_settings,
    signed_login,
)
from tests.test_webapi.test_checkout import FakeRhmtClient

pytestmark = pytest.mark.integration

_POSTGRES_URL: Final[str] = os.environ.get(
    "BAYRAM_TEST_POSTGRES_URL", "postgresql+asyncpg://hbd:hbd@localhost:5432/hbd_test"
)
_REDIS_URL: Final[str] = os.environ.get("BAYRAM_TEST_REDIS_URL", "redis://localhost:6379/14")

#: The recipient. A name in no other fixture, so finding it on a public page is unambiguous.
_RECIPIENT: Final[str] = "Zebiniso"
_NOTE: Final[str] = "Choyni yaxshi koʻradi"
_SENDER: Final[str] = "Aziz"
#: The store the gateway pins legacy callbacks to, and the web rail opens intents for.
_STORE_ID: Final[int] = 42
_RHMT_SECRET: Final[str] = "issued-rahmat-secret-value"
_KEY: Final[str] = "press-e2e-0001"
#: This test's own arq queue for the lyric job, so its worker picks up nothing else.
_LYRIC_QUEUE: Final[str] = f"arq:test-web-lyrics:{os.getpid()}"
_FAST_SSE: Final[SseTiming] = SseTiming(
    block_s=0.05, heartbeat_s=0.2, max_duration_s=5.0, retry_ms=1000
)


@dataclass
class World:
    """The three processes' entry points over one database, one archive and one Redis."""

    web: httpx.AsyncClient
    web_app: FastAPI
    web_container: WebApiContainer
    gateway: httpx.AsyncClient
    gateway_queue: RecordingQueue
    worker: AppContainer
    redis: Redis[bytes]
    rhmt: FakeRhmtClient


def _worker_settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        telegram_bot_token="123456:test-token-value-for-unit-tests-only",
        database_url=_POSTGRES_URL,
        redis_url=_REDIS_URL,
        elevenlabs_api_key="test-elevenlabs-key",
        llm_api_key="test-llm-key",
        use_fake_providers=True,
        # Real ffmpeg runs per asset; the test is about wiring, not length.
        song_length_ms=30_000,
        greetings_per_kit=1,
        credits_enforced=True,
        free_allowance_credits=0,
        checkout_provider="rhmt",
    )


@pytest.fixture
def session() -> RecordingSession:
    return RecordingSession()


@pytest.fixture
def bot(session: RecordingSession) -> Bot:
    """The worker's bot: every call recorded, none sent (``tests/test_runtime/conftest.py``)."""
    return Bot(
        token=BOT_TOKEN, session=session, default=DefaultBotProperties(parse_mode=ParseMode.HTML)
    )


@pytest.fixture
async def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[World]:
    # -- the shared database -------------------------------------------------
    engine = create_engine(_POSTGRES_URL)
    if not await ping(engine):
        await engine.dispose()
        pytest.skip(f"no Postgres at {_POSTGRES_URL}")
    await refuse_a_foreign_database(engine)
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
        await connection.run_sync(Base.metadata.create_all)
    await engine.dispose()

    # -- the shared Redis (bytes, as ARQ's pool is) ----------------------------
    redis: Redis[bytes] = Redis.from_url(_REDIS_URL)
    try:
        await redis.ping()
    except Exception:
        await redis.aclose()  # type: ignore[attr-defined]
        pytest.skip(f"no Redis at {_REDIS_URL}")

    data_root = tmp_path / "var"

    # -- the worker -------------------------------------------------------------
    worker = await build_container(_worker_settings(tmp_path), data_root=data_root)

    # -- the worker's lyric job, on a real arq Worker over its own queue ---------
    async def _no_dependencies() -> dict[str, Any]:
        return {}

    registered = build_kit_worker_settings(
        settings=worker.settings, build_dependencies=_no_dependencies
    )
    [lyric_entry] = [
        entry
        for entry in registered.functions
        if getattr(entry, "name", None) == WEB_LYRICS_JOB_NAME
    ]
    lyric_worker = Worker(
        functions=[lyric_entry],
        queue_name=_LYRIC_QUEUE,
        redis_pool=ArqRedis(ConnectionPool.from_url(_REDIS_URL), default_queue_name=_LYRIC_QUEUE),
        ctx={CONTAINER_CTX_KEY: worker},
        handle_signals=False,
        poll_delay=0.05,
    )
    lyric_worker_task = asyncio.create_task(lyric_worker.async_run())
    lyric_queue = ArqRedis(ConnectionPool.from_url(_REDIS_URL), default_queue_name=_LYRIC_QUEUE)

    # -- the web API ----------------------------------------------------------
    web_settings = make_settings(
        tmp_path,
        database_url=_POSTGRES_URL,
        redis_url=_REDIS_URL,
        webapi_data_root=data_root,
        webapi_session_key=SESSION_KEY,
        webapi_telegram_login_key=LOGIN_KEY,
        webapi_telegram_bot_username="bayram_uzbot",
        webapi_turnstile_site_key="0x4AAAAAAAsitekey",
        rhmt_callback_url="https://pay.bayrambot.uz/rhmt/callback",
    )
    built = await build_webapi_container(
        web_settings, clock=utc_now, rhmt_settings=make_rhmt(rhmt_store_id=_STORE_ID)
    )
    real_rail = built.rahmat
    assert real_rail is not None, "the web API must build its Rahmat rail from .env.rhmt values"
    await real_rail.aclose()
    rhmt = FakeRhmtClient()
    web_container = replace(
        built,
        counters=FakeCounters(),
        turnstile=FakeTurnstile(),
        lyric_writer=QueuedLyricWriter(lyric_queue, wait_s=30.0, poll_delay_s=0.05),
        rahmat=replace(real_rail, client=rhmt),
    )
    web_app = create_app(container=web_container)
    web_app.state.__setattr__(SSE_TIMING_STATE, _FAST_SSE)

    # -- the payme gateway, which owns /rhmt/callback --------------------------
    monkeypatch.setenv(RHMT_ENV_FILE_VAR, str(tmp_path / "absent-rhmt.env"))
    monkeypatch.setenv("BAYRAM_RHMT_SECRET", _RHMT_SECRET)
    monkeypatch.setenv("BAYRAM_RHMT_CALLBACK_SCHEME", "success")
    monkeypatch.setenv("BAYRAM_RHMT_STORE_ID", str(_STORE_ID))
    payme_settings = build_payme_settings(
        {
            "_env_file": None,
            "database_url": _POSTGRES_URL,
            "redis_url": _REDIS_URL,
            "payme_enabled": True,
            "payme_merchant_id": "587f72c72cac0d162c722ae2",
            "payme_merchant_key": "d4f1a9c07b2e46d8ab53c1e90f7a2b6c5d3e",
            "payme_basic_login": "Paycom",
        }
    )
    gateway_built = await build_payme_container(payme_settings)
    await gateway_built.redis.aclose()  # type: ignore[attr-defined]
    gateway_queue = RecordingQueue()
    gateway_container: PaymeContainer = replace(gateway_built, redis=gateway_queue)  # type: ignore[arg-type]
    gateway_app = create_payme_app(container=gateway_container)

    try:
        async with (
            web_app.router.lifespan_context(web_app),
            gateway_app.router.lifespan_context(gateway_app),
        ):
            web_transport = httpx.ASGITransport(app=web_app, raise_app_exceptions=False)
            gateway_transport = httpx.ASGITransport(app=gateway_app, raise_app_exceptions=False)
            async with (
                httpx.AsyncClient(
                    transport=web_transport, base_url=WIZARD_BASE_URL, headers={"Origin": ORIGIN}
                ) as web,
                httpx.AsyncClient(
                    transport=gateway_transport, base_url="https://pay.bayrambot.uz"
                ) as gateway,
            ):
                yield World(
                    web=web,
                    web_app=web_app,
                    web_container=web_container,
                    gateway=gateway,
                    gateway_queue=gateway_queue,
                    worker=worker,
                    redis=redis,
                    rhmt=rhmt,
                )
    finally:
        await lyric_worker.close()
        lyric_worker_task.cancel()
        await asyncio.gather(lyric_worker_task, return_exceptions=True)
        await lyric_queue.delete(_LYRIC_QUEUE)
        await lyric_queue.aclose()  # type: ignore[attr-defined]
        await gateway_container.engine.dispose()
        await built.aclose()
        await worker.aclose()
        await redis.aclose()  # type: ignore[attr-defined]
        cleanup = create_engine(_POSTGRES_URL)
        async with cleanup.begin() as connection:
            await connection.run_sync(Base.metadata.drop_all)
        await cleanup.dispose()


def _legacy_callback(*, invoice_id: str, amount_minor: int) -> dict[str, Any]:
    """What Rahmat posts to ``callback_url``: md5(store_id + invoice_id + amount + secret).

    The legacy ``success`` shape (captured 2026-09-30): no ``status`` field — its arrival IS
    the success.
    """
    sign = hashlib.md5(f"{_STORE_ID}{invoice_id}{amount_minor}{_RHMT_SECRET}".encode()).hexdigest()
    return {
        "store_id": _STORE_ID,
        "invoice_id": invoice_id,
        "amount": amount_minor,
        "uuid": "multicard-e2e-uuid-1",
        "sign": sign,
    }


def _sse_events(body: str) -> list[tuple[str, dict[str, Any]]]:
    """``(event, data)`` for every event frame of an SSE body; comments and ``retry`` skipped."""
    found: list[tuple[str, dict[str, Any]]] = []
    for frame in body.split("\n\n"):
        event, data = None, None
        for line in frame.splitlines():
            if line.startswith("event: "):
                event = line.removeprefix("event: ")
            elif line.startswith("data: "):
                data = json.loads(line.removeprefix("data: "))
        if event is not None and data is not None:
            found.append((event, data))
    return found


def _chat_not_found() -> TelegramBadRequest:
    return TelegramBadRequest(
        method=SendMessage(chat_id=TELEGRAM_USER_ID, text="x"),
        message="Bad Request: chat not found",
    )


async def test_a_web_buyer_goes_from_an_anonymous_draft_to_a_public_share_page(
    world: World, bot: Bot, session: RecordingSession
) -> None:
    web = world.web

    # -- 1. Anonymous draft --------------------------------------------------------------------
    created = await web.post(
        "/api/drafts",
        json={
            "occasion": "birthday",
            "genre": "pop",
            "vocalGender": "female",
            "recipientName": _RECIPIENT,
            "note": _NOTE,
            "outputLanguage": "uz_latn",
        },
    )
    assert created.status_code == 201, created.text
    draft_id = created.json()["id"]

    # -- 2. Lyric (guest, Turnstile) then approval --------------------------------------------
    written = await web.post(
        f"/api/drafts/{draft_id}/lyrics",
        json={"version": created.json()["version"], "turnstileToken": "widget-token"},
    )
    assert written.status_code == 200, written.text
    assert written.json()["lyrics"]["sections"]
    # Written by the worker's job, whose answer (a lyric with a name in it) was deleted on read.
    assert [key async for key in world.redis.scan_iter(match="arq:result:weblyr:*")] == []
    approved = await web.patch(
        f"/api/drafts/{draft_id}", json={"version": written.json()["version"], "step": "confirm"}
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["isComplete"] is True
    approved_lyrics = approved.json()["lyrics"]

    # -- 3. Telegram login at the pay step: the anonymous draft is claimed --------------------
    login = await web.post("/api/auth/telegram", json=signed_login(auth_date=utc_now()))
    assert login.status_code == 200, login.text
    assert login.json()["claimedDrafts"] == 1
    csrf = {CSRF_HEADER: login.json()["csrfToken"]}

    # -- 4. Checkout on Rahmat ----------------------------------------------------------------
    paid = await web.post(
        "/api/checkout",
        json={"draftId": draft_id},
        headers={**csrf, "Idempotency-Key": _KEY},
    )
    assert paid.status_code == 200, paid.text
    checkout = paid.json()
    ref = checkout["intentRef"]
    amount = checkout["amountMinor"]
    assert checkout["checkoutUrl"].startswith("https://checkout.rhmt.test/")
    assert world.rhmt.calls[0].return_url == f"https://app.bayrambot.uz/o/{ref}"
    before = (await web.get(f"/api/payments/{ref}")).json()
    assert before["isPaid"] is False
    # The buyer's browser comes back to /o/<ref>, which the SPA shell serves.
    returned = await web.get(f"/o/{ref}")
    assert returned.status_code == 200
    assert returned.headers["content-type"].startswith("text/html")

    # -- 5. Rahmat's callback reaches the GATEWAY, which settles the intent -------------------
    callback = await world.gateway.post(
        "/rhmt/callback", json=_legacy_callback(invoice_id=ref, amount_minor=amount)
    )
    assert callback.status_code == 200, callback.text
    assert callback.json() == {"success": True}
    assert [(job.name, job.arguments, job.job_id) for job in world.gateway_queue.jobs] == [
        (PAYMENT_NOTIFY_JOB_NAME, (ref,), notify_job_id(ref))
    ]
    # A replayed callback writes nothing new and queues nothing new.
    replay = await world.gateway.post(
        "/rhmt/callback", json=_legacy_callback(invoice_id=ref, amount_minor=amount)
    )
    assert replay.status_code == 200
    assert len(world.gateway_queue.jobs) == 1

    polled = (await web.get(f"/api/payments/{ref}")).json()
    assert polled["isPaid"] is True
    order_id = UUID(polled["orderId"])

    # -- 6. The worker: settle-notify queues the library render (the buyer has no bot chat) ---
    session.failures["SendMessage"] = _chat_not_found()
    worker_queue = RecordingQueue()
    await notify_payment_settled(
        {CONTAINER_CTX_KEY: world.worker, "bot": bot, "redis": worker_queue}, ref
    )
    assert [(job.name, job.arguments, job.job_id) for job in worker_queue.jobs] == [
        (LIBRARY_JOB_NAME, (str(order_id),), job_id_for(order_id))
    ]
    started = (await web.get(f"/api/payments/{ref}")).json()
    assert started["isOrderStarted"] is True

    # -- 7. The worker renders it into the library, writing the real progress stream ----------
    stream_key = progress_stream_key(order_id)
    try:
        summary = await deliver_to_library(
            {CONTAINER_CTX_KEY: world.worker, "redis": world.redis, "job_try": 1},
            str(order_id),
        )
        assert summary["is_delivered"] is True, summary

        # -- 8. SSE replays the run from the start and ends on the terminal event ------------
        events = await web.get(f"/api/orders/{order_id}/events")
        assert events.status_code == 200, events.text
        assert events.headers["content-type"].startswith("text/event-stream")
        frames = _sse_events(events.text)
        assert any(name == "progress" for name, _ in frames), frames
        assert frames[-1] == (
            "end",
            {"reason": "delivered", "final": True, "messageKey": None},
        )
        # A page that reconnects mid-run resumes after the last entry it saw, never before it.
        ids = [
            line.removeprefix("id: ")
            for line in events.text.splitlines()
            if line.startswith("id: ")
        ]
        resumed = await web.get(
            f"/api/orders/{order_id}/events", headers={"Last-Event-ID": ids[-2]}
        )
        assert _sse_events(resumed.text) == frames[-1:]
    finally:
        await world.redis.delete(stream_key)

    # The database agrees: a WEB order, delivered, and its buyer is not a broadcast recipient.
    factory = world.web_container.session_factory
    async with factory() as db:
        order_row = await db.get(OrderRow, order_id)
        user = (
            await db.scalars(sa.select(UserRow).where(UserRow.telegram_user_id == TELEGRAM_USER_ID))
        ).one()
        intent = (
            await db.scalars(sa.select(PaymentIntentRow).where(PaymentIntentRow.public_ref == ref))
        ).one()
    assert order_row is not None
    assert order_row.channel is SaleChannel.WEB
    assert order_row.state is OrderState.DELIVERED
    assert intent.channel is SaleChannel.WEB
    # Telegram's "chat not found" was a skipped courtesy message, stamped so it is not retried.
    assert intent.notified_at is not None
    assert user.bot_chat_started_at is None
    # The one paid credit was spent on this song, and nothing else is left on the balance.
    assert world.worker.credits is not None
    balance = await world.worker.credits.balance_for(TELEGRAM_USER_ID)
    assert isinstance(balance, Ok), balance
    assert balance.value.credits == 0, balance.value

    # The song was made from the lyric the buyer approved on the web, not a fresh one.
    kit = await world.worker.repository.get_kit(order_id)
    assert isinstance(kit, Ok), kit
    assert kit.value.lyrics.title == approved_lyrics["title"]
    assert [list(section.lines) for section in kit.value.lyrics.sections] == [
        section["lines"] for section in approved_lyrics["sections"]
    ]

    # -- 9. The library: the song plays from a signed /m/ link -------------------------------
    listing = (await web.get("/api/orders")).json()
    assert [item["id"] for item in listing["orders"]] == [str(order_id)]
    entry = (await web.get(f"/api/orders/{order_id}")).json()
    song_url = entry["media"]["song"]["url"]
    played = await web.get(song_url, headers={"Range": "bytes=0-15"})
    assert played.status_code == 206, played.text
    assert len(played.content) == 16

    # -- 10. Share link, then the public /g/ page — with no recipient name anywhere -----------
    shared = await web.post(
        f"/api/orders/{order_id}/share",
        json={"showLyrics": False, "senderDisplay": _SENDER},
        headers=csrf,
    )
    assert shared.status_code == 200, shared.text
    code = shared.json()["link"]["code"]

    stranger = httpx.AsyncClient(
        transport=httpx.ASGITransport(app=world.web_app, raise_app_exceptions=False),
        base_url="https://bayrambot.uz",
    )
    async with stranger:
        page = await stranger.get(f"/g/{code}")
        audio = await stranger.get(f"/g/{code}/audio", headers={"Range": "bytes=0-15"})
        lyrics = await stranger.get(f"/g/{code}/lyrics")
    assert page.status_code == 200, page.text
    assert page.headers["x-robots-tag"] == "noindex, nofollow"
    assert html.escape(_SENDER) in page.text
    assert audio.status_code == 206
    assert audio.content == played.content
    # The sender kept the lyric private, so its card is not public either.
    assert lyrics.status_code == 404
    for response in (page, audio, lyrics):
        searched = (response.text + json.dumps(dict(response.headers))).casefold()
        assert _RECIPIENT.casefold() not in searched, response.request.url

    # -- 11. The sender then shows the lyric: the SAME code now serves the lyric card --------
    reshared = await web.post(
        f"/api/orders/{order_id}/share",
        json={"showLyrics": True, "senderDisplay": _SENDER},
        headers=csrf,
    )
    assert reshared.status_code == 200, reshared.text
    assert reshared.json()["link"]["code"] == code
    stranger = httpx.AsyncClient(
        transport=httpx.ASGITransport(app=world.web_app, raise_app_exceptions=False),
        base_url="https://bayrambot.uz",
    )
    async with stranger:
        card = await stranger.get(f"/g/{code}/lyrics")
        # -- 12. Revoked: every public URL of it is gone ----------------------------------
        revoked = await web.delete(f"/api/orders/{order_id}/share", headers=csrf)
        gone = await stranger.get(f"/g/{code}")
    assert card.status_code == 200
    assert card.headers["content-type"] == "image/png"
    assert card.content.startswith(b"\x89PNG")
    assert revoked.status_code == 204
    assert gone.status_code == 410
    assert _RECIPIENT.casefold() not in gone.text.casefold()
