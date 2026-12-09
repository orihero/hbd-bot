"""M2 end to end: a Mini App buyer from ``initData`` to the song in the chat and a share link.

WEB_AND_MINI_APP_BUILD_PLAN §5 (M2) and its "M2 status" sections (§11, §12). The M1 test
(``test_m1_end_to_end.py``) proves the website's path; this one proves the Mini App's, over the
same three processes' REAL code, one Postgres database, one archive directory and one Redis:

* **identity** — ``initData`` signed exactly as Telegram signs it, under the key DERIVED from the
  test bot token (``derive_telegram_keys``, as the operator derives it for ``webapi.env``), so
  the web API's verification key and the worker's ``Bot`` agree the way they must on the host.
  ``POST /api/auth/miniapp`` answers a bearer; every later call carries only that header — no
  cookie, no CSRF token;
* the **web API** — the real ASGI app over ``build_webapi_container`` on Postgres; its real
  Rahmat rail with only the HTTP client faked; its lyric writer and share preparer are the
  production ``QueuedLyricWriter`` / ``QueuedSharePreparer`` over a real ``ArqRedis``;
* the **payme gateway** — the real ASGI app; ``/rhmt/callback`` verifies the legacy md5
  signature and settles the intent; its queue handle records the notify job;
* the **worker** — ``build_container`` with fake providers (real orchestrator, real ffmpeg, no
  vendor, nothing spent). ``notify_payment_settled`` and ``deliver_to_library`` run inline; the
  three jobs production queues BY NAME across a process boundary — ``write_web_lyrics``,
  ``send_library_kit_to_chat`` and ``prepare_share_message`` — run on a real arq ``Worker``
  built from the entries ``build_kit_worker_settings`` registers, with a recording ``Bot``.

The queue is this test's own (``_QUEUE``), so nothing else in Redis database 14 is picked up
or left behind; every key it writes is deleted afterwards.

The buyer pressed Start in the bot before (``users.bot_chat_started_at`` is set the way the
bot's gate sets it), so the delivered order is ALSO sent into the chat — the M2 promise "the
order arrives in the chat too". The Mini App sign-in itself never sets that column.

Marked ``integration``: it needs Postgres (``BAYRAM_TEST_POSTGRES_URL``), Redis
(``BAYRAM_TEST_REDIS_URL``, default database 14) and ffmpeg. Missing Postgres or Redis skips it.
"""

from __future__ import annotations

import asyncio
import html
import json
import os
from collections.abc import AsyncIterator
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Final
from uuid import UUID

import httpx
import pytest
import sqlalchemy as sa
from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.methods import SavePreparedInlineMessage, SendAudio, SendMessage
from aiogram.types import PreparedInlineMessage
from arq import ArqRedis
from arq.jobs import Job
from arq.worker import Worker
from fastapi import FastAPI
from redis.asyncio import ConnectionPool, Redis

from bayram.app.checkout.return_urls import MINIAPP_RETURN_TEMPLATE
from bayram.app.lyrics.queued import WEB_LYRICS_JOB_NAME, QueuedLyricWriter
from bayram.app.sharing.prepared import PREPARE_SHARE_JOB_NAME, QueuedSharePreparer
from bayram.config import Settings
from bayram.contracts import Language, Ok, OrderState, SaleChannel
from bayram.db.base import utc_now
from bayram.db.engine import create_engine, ping
from bayram.db.models import Base, OrderRow, PaymentIntentRow, UserRow
from bayram.db.models.web_session import WebSessionRow
from bayram.db.users_sql import ensure_user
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
from bayram.runtime.render.chat_copy import (
    CHAT_COPY_CLAIM_PREFIX,
    CHAT_COPY_JOB_NAME,
    CHAT_COPY_JOB_PREFIX,
)
from bayram.webapi.app import create_app
from bayram.webapi.container import WebApiContainer, build_webapi_container
from bayram.webapi.identity import SESSION_COOKIE
from bayram.webapi.routers.orders import SSE_TIMING_STATE, SseTiming
from bayram.webapi.settings import derive_telegram_keys
from bayram.webapi.telegram_webapp import sign_init_data
from tests.test_bot.conftest import BOT_TOKEN, RecordingSession
from tests.test_db.conftest import refuse_a_foreign_database
from tests.test_runtime.conftest import RecordingQueue
from tests.test_webapi.conftest import (
    ORIGIN,
    SESSION_KEY,
    TELEGRAM_USER_ID,
    WIZARD_BASE_URL,
    FakeCounters,
    FakeTurnstile,
    make_rhmt,
    make_settings,
)
from tests.test_webapi.test_checkout import FakeRhmtClient
from tests.test_webapi.test_m1_end_to_end import _legacy_callback, _sse_events

pytestmark = pytest.mark.integration

_POSTGRES_URL: Final[str] = os.environ.get(
    "BAYRAM_TEST_POSTGRES_URL", "postgresql+asyncpg://hbd:hbd@localhost:5432/hbd_test"
)
_REDIS_URL: Final[str] = os.environ.get("BAYRAM_TEST_REDIS_URL", "redis://localhost:6379/14")

#: The verification keys the operator would derive from the bot token for ``webapi.env``.
_LOGIN_KEY, _WEBAPP_KEY = derive_telegram_keys(BOT_TOKEN)

_RECIPIENT: Final[str] = "Gulnoza"
_NOTE: Final[str] = "Gullarni yaxshi koʻradi"
_SENDER: Final[str] = "Aziz"
_STORE_ID: Final[int] = 42
_RHMT_SECRET: Final[str] = "issued-rahmat-secret-value"
_KEY: Final[str] = "press-m2-e2e-0001"
#: This test's own arq queue: its worker picks up nothing else, and it is deleted afterwards.
_QUEUE: Final[str] = f"arq:test-miniapp:{os.getpid()}"
_PREPARED_ID: Final[str] = "prepared-m2-0001"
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
    #: The worker's own ``ctx["redis"]`` for the inline jobs: arq's bytes pool on ``_QUEUE``.
    worker_pool: ArqRedis
    rhmt: FakeRhmtClient
    session: RecordingSession
    bot: Bot
    #: Per-order keys the test names once it knows the order (deleted afterwards).
    order_keys: list[str]


def _worker_settings() -> Settings:
    return Settings(
        _env_file=None,
        # The SAME token the web API's keys were derived from (``_WEBAPP_KEY``).
        telegram_bot_token=BOT_TOKEN,
        database_url=_POSTGRES_URL,
        redis_url=_REDIS_URL,
        elevenlabs_api_key="test-elevenlabs-key",
        llm_api_key="test-llm-key",
        use_fake_providers=True,
        song_length_ms=30_000,
        greetings_per_kit=1,
        credits_enforced=True,
        free_allowance_credits=0,
        checkout_provider="rhmt",
    )


def _init_data(*, auth_date: datetime, start_param: str = "new_birthday") -> str:
    """What the Telegram client hands the Mini App in ``Telegram.WebApp.initData``."""
    user = {
        "id": TELEGRAM_USER_ID,
        "first_name": "Aziz",
        "language_code": "uz",
        "allows_write_to_pm": True,
    }
    return sign_init_data(
        {
            "query_id": "AAHdF6IQAAAAAN0XohDhrOrc",
            "user": json.dumps(user, separators=(",", ":")),
            "auth_date": str(int(auth_date.timestamp())),
            "start_param": start_param,
        },
        webapp_key_hex=_WEBAPP_KEY,
    )


async def _cleanup_redis(redis: Redis[bytes], order_keys: list[str]) -> None:
    """Every key this test (or its worker) wrote in database 14: its queue, its jobs' keys."""
    keys = list(order_keys)
    for pattern in (f"{_QUEUE}*", "arq:*:weblyr:*", "arq:*:shareprep:*"):
        keys.extend([key.decode() async for key in redis.scan_iter(match=pattern)])
    if keys:
        await redis.delete(*keys)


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

    # -- the shared Redis (bytes, as arq's pool is) ----------------------------
    redis: Redis[bytes] = Redis.from_url(_REDIS_URL)
    try:
        await redis.ping()
    except Exception:
        await redis.aclose()  # type: ignore[attr-defined]
        pytest.skip(f"no Redis at {_REDIS_URL}")

    data_root = tmp_path / "var"
    session = RecordingSession()
    bot = Bot(
        token=BOT_TOKEN, session=session, default=DefaultBotProperties(parse_mode=ParseMode.HTML)
    )

    # -- the worker, and its queue-borne jobs on a real arq Worker --------------
    worker = await build_container(_worker_settings(), data_root=data_root)

    async def _no_dependencies() -> dict[str, Any]:
        return {}

    registered = build_kit_worker_settings(
        settings=worker.settings, build_dependencies=_no_dependencies
    )
    wanted = {WEB_LYRICS_JOB_NAME, CHAT_COPY_JOB_NAME, PREPARE_SHARE_JOB_NAME}
    entries = [e for e in registered.functions if getattr(e, "name", None) in wanted]
    assert {getattr(e, "name", None) for e in entries} == wanted, entries
    arq_worker = Worker(
        functions=entries,
        queue_name=_QUEUE,
        redis_pool=ArqRedis(ConnectionPool.from_url(_REDIS_URL), default_queue_name=_QUEUE),
        ctx={CONTAINER_CTX_KEY: worker, "bot": bot},
        handle_signals=False,
        poll_delay=0.05,
    )
    worker_task = asyncio.create_task(arq_worker.async_run())
    worker_pool = ArqRedis(ConnectionPool.from_url(_REDIS_URL), default_queue_name=_QUEUE)
    web_queue = ArqRedis(ConnectionPool.from_url(_REDIS_URL), default_queue_name=_QUEUE)

    # -- the web API: keys derived from the bot token, never the token itself ---
    web_settings = make_settings(
        tmp_path,
        database_url=_POSTGRES_URL,
        redis_url=_REDIS_URL,
        webapi_data_root=data_root,
        webapi_session_key=SESSION_KEY,
        webapi_telegram_login_key=_LOGIN_KEY,
        webapi_telegram_webapp_key=_WEBAPP_KEY,
        webapi_telegram_bot_username="bayram_uzbot",
        webapi_turnstile_site_key="0x4AAAAAAAsitekey",
        rhmt_callback_url="https://pay.bayrambot.uz/rhmt/callback",
    )
    built = await build_webapi_container(
        web_settings, clock=utc_now, rhmt_settings=make_rhmt(rhmt_store_id=_STORE_ID)
    )
    real_rail = built.rahmat
    assert real_rail is not None
    await real_rail.aclose()
    rhmt = FakeRhmtClient()
    web_container = replace(
        built,
        counters=FakeCounters(),
        turnstile=FakeTurnstile(),
        lyric_writer=QueuedLyricWriter(web_queue, wait_s=30.0, poll_delay_s=0.05),
        share_preparer=QueuedSharePreparer(web_queue, wait_s=10.0, poll_delay_s=0.05),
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
    order_keys: list[str] = []

    try:
        async with (
            web_app.router.lifespan_context(web_app),
            gateway_app.router.lifespan_context(gateway_app),
        ):
            web_transport = httpx.ASGITransport(app=web_app, raise_app_exceptions=False)
            gateway_transport = httpx.ASGITransport(app=gateway_app, raise_app_exceptions=False)
            async with (
                # The Mini App's webview: the app's own origin, and (from step 1) a bearer.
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
                    worker_pool=worker_pool,
                    rhmt=rhmt,
                    session=session,
                    bot=bot,
                    order_keys=order_keys,
                )
    finally:
        await arq_worker.close()
        worker_task.cancel()
        await asyncio.gather(worker_task, return_exceptions=True)
        await _cleanup_redis(redis, order_keys)
        await web_queue.aclose()  # type: ignore[attr-defined]
        await worker_pool.aclose()  # type: ignore[attr-defined]
        await gateway_container.engine.dispose()
        await built.aclose()
        await worker.aclose()
        await bot.session.close()
        await redis.aclose()  # type: ignore[attr-defined]
        cleanup = create_engine(_POSTGRES_URL)
        async with cleanup.begin() as connection:
            await connection.run_sync(Base.metadata.drop_all)
        await cleanup.dispose()


async def _press_start_in_the_bot(world: World) -> datetime:
    """What the bot's gate writes when this account presses Start: a users row with a chat."""
    assert world.worker.session_factory is not None
    pressed = utc_now() - timedelta(days=3)
    async with world.worker.session_factory() as db, db.begin():
        await ensure_user(
            db,
            telegram_user_id=TELEGRAM_USER_ID,
            ui_language=Language.UZ_LATN,
            now=pressed,
            is_language_authoritative=True,
            is_bot_chat=True,
        )
    return pressed


async def test_a_mini_app_buyer_goes_from_init_data_to_the_chat_and_a_share_link(
    world: World,
) -> None:
    web = world.web
    session = world.session
    await _press_start_in_the_bot(world)

    # -- 1. initData -> bearer. No cookie is set; every later call carries only the header ----
    exchanged = await web.post(
        "/api/auth/miniapp", json={"initData": _init_data(auth_date=utc_now())}
    )
    assert exchanged.status_code == 200, exchanged.text
    token = exchanged.json()["accessToken"]
    assert SESSION_COOKIE not in exchanged.cookies
    web.headers["Authorization"] = f"Bearer {token}"
    me = await web.get("/api/auth/session")
    assert me.status_code == 200, me.text
    # A forged initData (signed under some other bot's key) opens nothing.
    forged = sign_init_data(
        {
            "user": json.dumps({"id": TELEGRAM_USER_ID, "first_name": "Aziz"}),
            "auth_date": str(int(utc_now().timestamp())),
        },
        webapp_key_hex=derive_telegram_keys("99:another-bot-token-value")[1],
    )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=world.web_app, raise_app_exceptions=False),
        base_url=WIZARD_BASE_URL,
        headers={"Origin": ORIGIN},
    ) as other:
        refused = await other.post("/api/auth/miniapp", json={"initData": forged})
    assert refused.status_code == 401, refused.text

    # -- 2. Draft, owned by the account from the start (no anonymous claim step) --------------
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

    # -- 3. Lyric, written by the worker's queued job (no Turnstile for a signed-in caller) ---
    written = await web.post(
        f"/api/drafts/{draft_id}/lyrics", json={"version": created.json()["version"]}
    )
    assert written.status_code == 200, written.text
    assert written.json()["lyrics"]["sections"]
    assert world.web_container.turnstile is not None
    assert world.web_container.turnstile.tokens == []  # type: ignore[attr-defined]
    approved = await web.patch(
        f"/api/drafts/{draft_id}", json={"version": written.json()["version"], "step": "confirm"}
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["isComplete"] is True
    approved_lyrics = approved.json()["lyrics"]

    # -- 4. Checkout on Rahmat: a bearer write, no CSRF token; returns INTO the Mini App ------
    paid = await web.post(
        "/api/checkout", json={"draftId": draft_id}, headers={"Idempotency-Key": _KEY}
    )
    assert paid.status_code == 200, paid.text
    ref = paid.json()["intentRef"]
    amount = paid.json()["amountMinor"]
    assert world.rhmt.calls[0].return_url == MINIAPP_RETURN_TEMPLATE.format(ref=ref)
    assert (await web.get(f"/api/payments/{ref}")).json()["isPaid"] is False

    # -- 5. Rahmat's callback reaches the gateway, which settles the intent -------------------
    callback = await world.gateway.post(
        "/rhmt/callback", json=_legacy_callback(invoice_id=ref, amount_minor=amount)
    )
    assert callback.status_code == 200, callback.text
    assert callback.json() == {"success": True}
    assert [(job.name, job.arguments, job.job_id) for job in world.gateway_queue.jobs] == [
        (PAYMENT_NOTIFY_JOB_NAME, (ref,), notify_job_id(ref))
    ]
    polled = (await web.get(f"/api/payments/{ref}")).json()
    assert polled["isPaid"] is True
    order_id = UUID(polled["orderId"])
    world.order_keys.extend(
        [
            progress_stream_key(order_id),
            f"{CHAT_COPY_CLAIM_PREFIX}{order_id}",
            *(
                f"arq:{kind}:{CHAT_COPY_JOB_PREFIX}{order_id}"
                for kind in ("job", "result", "in-progress", "retry")
            ),
        ]
    )

    # -- 6. Settlement: the library render is queued first, then the chat is told -------------
    settle_queue = RecordingQueue()
    await notify_payment_settled(
        {CONTAINER_CTX_KEY: world.worker, "bot": world.bot, "redis": settle_queue}, ref
    )
    assert [(job.name, job.arguments, job.job_id) for job in settle_queue.jobs] == [
        (LIBRARY_JOB_NAME, (str(order_id),), job_id_for(order_id))
    ]
    announced = [call for call in session.delivered if isinstance(call, SendMessage)]
    assert [call.chat_id for call in announced] == [TELEGRAM_USER_ID]

    # -- 7. Library render, on the worker's real pool (progress stream + the chat copy job) ---
    summary = await deliver_to_library(
        {CONTAINER_CTX_KEY: world.worker, "redis": world.worker_pool, "job_try": 1},
        str(order_id),
    )
    assert summary["is_delivered"] is True, summary

    # -- 8. The chat copy: queued by the render, run by the arq Worker, sent once -------------
    copy_job = Job(f"{CHAT_COPY_JOB_PREFIX}{order_id}", world.worker_pool, _queue_name=_QUEUE)
    copied = await copy_job.result(timeout=60, poll_delay=0.05)
    assert copied == {"order_id": str(order_id), "is_sent": True, "reason": "sent"}, copied
    audio = [call for call in session.delivered if isinstance(call, SendAudio)]
    assert [call.chat_id for call in audio] == [TELEGRAM_USER_ID]
    # A replay of the delivered order (a late resume) still answers delivered; its chat-copy
    # enqueue is dropped by arq, because the first job's result still holds the fixed job id.
    # To reach the second guard, expire that result by hand and enqueue again: the
    # kitchat:sent claim then answers already_sent and nothing is sent.
    again = await deliver_to_library(
        {CONTAINER_CTX_KEY: world.worker, "redis": world.worker_pool, "job_try": 1},
        str(order_id),
    )
    assert again["is_delivered"] is True, again
    await world.worker_pool.delete(f"arq:result:{CHAT_COPY_JOB_PREFIX}{order_id}")
    replayed = await world.worker_pool.enqueue_job(
        CHAT_COPY_JOB_NAME, str(order_id), _job_id=f"{CHAT_COPY_JOB_PREFIX}{order_id}"
    )
    assert replayed is not None
    assert await replayed.result(timeout=30, poll_delay=0.05) == {
        "order_id": str(order_id),
        "is_sent": False,
        "reason": "already_sent",
    }
    assert len([call for call in session.delivered if isinstance(call, SendAudio)]) == 1

    # -- 9. SSE, read with the bearer header (EventSource cannot send it; the SPA fetches) ----
    events = await web.get(f"/api/orders/{order_id}/events")
    assert events.status_code == 200, events.text
    assert events.headers["content-type"].startswith("text/event-stream")
    frames = _sse_events(events.text)
    assert any(name == "progress" for name, _ in frames), frames
    assert frames[-1] == ("end", {"reason": "delivered", "final": True, "messageKey": None})

    # -- 10. The database agrees ---------------------------------------------------------------
    factory = world.web_container.session_factory
    async with factory() as db:
        order_row = await db.get(OrderRow, order_id)
        user = (
            await db.scalars(sa.select(UserRow).where(UserRow.telegram_user_id == TELEGRAM_USER_ID))
        ).one()
        intent = (
            await db.scalars(sa.select(PaymentIntentRow).where(PaymentIntentRow.public_ref == ref))
        ).one()
        sessions = (await db.scalars(sa.select(WebSessionRow))).all()
    assert order_row is not None
    assert order_row.channel is SaleChannel.MINIAPP
    assert order_row.state is OrderState.DELIVERED
    assert intent.channel is SaleChannel.MINIAPP
    assert intent.notified_at is not None
    # The bot chat the account had is kept; the Mini App sign-in neither set nor cleared it.
    assert user.bot_chat_started_at is not None
    assert [row.channel for row in sessions] == [SaleChannel.MINIAPP.value]
    assert world.worker.credits is not None
    balance = await world.worker.credits.balance_for(TELEGRAM_USER_ID)
    assert isinstance(balance, Ok), balance
    assert balance.value.credits == 0, balance.value
    kit = await world.worker.repository.get_kit(order_id)
    assert isinstance(kit, Ok), kit
    assert kit.value.lyrics.title == approved_lyrics["title"]

    # -- 11. Library, signed /m/ link ----------------------------------------------------------
    listing = (await web.get("/api/orders")).json()
    assert [item["id"] for item in listing["orders"]] == [str(order_id)]
    entry = (await web.get(f"/api/orders/{order_id}")).json()
    played = await web.get(entry["media"]["song"]["url"], headers={"Range": "bytes=0-15"})
    assert played.status_code == 206, played.text

    # -- 12. Share link, then shareMessage prepared by the worker's bot ------------------------
    shared = await web.post(
        f"/api/orders/{order_id}/share", json={"showLyrics": False, "senderDisplay": _SENDER}
    )
    assert shared.status_code == 200, shared.text
    link = shared.json()["link"]
    expires = datetime.now(UTC).replace(microsecond=0) + timedelta(hours=24)
    session.responses["SavePreparedInlineMessage"] = PreparedInlineMessage(
        id=_PREPARED_ID, expiration_date=expires
    )
    prepared = await web.post(
        f"/api/orders/{order_id}/share/prepared", json={"language": "uz_latn"}
    )
    assert prepared.status_code == 200, prepared.text
    assert prepared.json()["preparedMessageId"] == _PREPARED_ID
    assert prepared.json()["url"] == link["url"]
    (save,) = [call for call in session.calls if isinstance(call, SavePreparedInlineMessage)]
    assert save.user_id == TELEGRAM_USER_ID
    article_text = save.result.input_message_content.message_text  # type: ignore[union-attr]
    assert link["url"] in article_text
    assert save.result.reply_markup.inline_keyboard[0][0].url == link["url"]  # type: ignore[union-attr]
    assert _RECIPIENT.casefold() not in article_text.casefold()
    # The answer, which a stranger's job could not read anyway, is gone once read.
    assert [key async for key in world.worker_pool.scan_iter(match="arq:result:shareprep:*")] == []

    # -- 13. The public /g/ page names nobody --------------------------------------------------
    stranger = httpx.AsyncClient(
        transport=httpx.ASGITransport(app=world.web_app, raise_app_exceptions=False),
        base_url="https://bayrambot.uz",
    )
    async with stranger:
        page = await stranger.get(f"/g/{link['code']}")
        song = await stranger.get(f"/g/{link['code']}/audio", headers={"Range": "bytes=0-15"})
    assert page.status_code == 200, page.text
    assert html.escape(_SENDER) in page.text
    assert song.status_code == 206
    assert song.content == played.content
    for response in (page, song):
        searched = (response.text + json.dumps(dict(response.headers))).casefold()
        assert _RECIPIENT.casefold() not in searched

    # -- 14. Signing out revokes the bearer -----------------------------------------------------
    signed_out = await web.post("/api/auth/logout")
    assert signed_out.status_code == 204, signed_out.text
    dead = await web.get("/api/orders")
    assert dead.status_code == 401, dead.text
