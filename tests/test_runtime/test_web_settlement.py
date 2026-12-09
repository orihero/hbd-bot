"""A paid web order renders into the library for a buyer the bot has never spoken to.

WEB_AND_MINI_APP_BUILD_PLAN §4.2 item 3 (settle → render → notify) and §4.3. Real pieces
throughout: the container, the ledger, ``web_drafts``, the settlement job, the library job.
The vendors are the scripted pipeline the render tests use; nothing leaves the process.

What is pinned:

* the settlement finds the draft through the intent's ``web_draft_id`` (no FSM, no chat) and
  queues ``deliver_to_library`` under the order's deterministic job id;
* the order is recorded as a WEB order and does NOT mark the buyer as having a bot chat
  (``users.bot_chat_started_at`` stays NULL, so no broadcast reaches them);
* the web draft is parked on the order;
* Telegram's "chat not found" (a 400, not a 403) for that buyer is a skipped courtesy
  message — stamped, never retried — and it does not stop the song;
* the library job then delivers the kit with no bot in its context, and writes the run's end
  to the order's progress stream for the web API's SSE.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final
from uuid import UUID

import pytest
import sqlalchemy as sa
from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import SendMessage

from bayram.app.drafts.flow import WizardStep
from bayram.app.drafts.model import WizardDraft
from bayram.app.drafts.web_document import WebDraftDocument
from bayram.app.ordering.ids import resumable_order_id
from bayram.checkout import Product
from bayram.config import Settings
from bayram.contracts import (
    Genre,
    Kit,
    Language,
    Occasion,
    OrderState,
    SaleChannel,
    VoiceGender,
    is_ok,
)
from bayram.db.models import OrderRow, PaymentIntentRow, UserRow
from bayram.db.payme import SqlPaymeLedger
from bayram.db.web_drafts import DraftOwner, SqlWebDrafts
from bayram.pipeline.worker import LIBRARY_JOB_NAME, job_id_for
from bayram.progress_stream import END_FIELD, progress_stream_key
from bayram.runtime.container import AppContainer, build_container
from bayram.runtime.jobs import CONTAINER_CTX_KEY, deliver_to_library
from bayram.runtime.payme_jobs import notify_payment_settled
from tests.conftest import make_name
from tests.test_bot.conftest import RecordingSession, canned_lyrics
from tests.test_runtime.conftest import RecordingEntitlementStore
from tests.test_runtime.test_jobs import _Container
from tests.test_runtime.test_render_split import ok_outcome

_BUYER: Final[int] = 8_100_000_000_123
_MERCHANT: Final[str] = "42"
_NOW: Final[datetime] = datetime(2026, 11, 28, 9, 0, tzinfo=UTC)


@pytest.fixture
async def container(tmp_path: Path) -> AsyncIterator[AppContainer]:
    settings = Settings(
        _env_file=None,
        telegram_bot_token="t",
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'web_settlement.db'}",
        elevenlabs_api_key="k",
        llm_api_key="k",
    )
    built = await build_container(settings, data_root=tmp_path / "var", with_providers=False)
    yield built
    await built.aclose()


@dataclass(frozen=True)
class _Job:
    job_id: str


class _Queue:
    """ARQ's pool as the settlement sees it: records enqueues."""

    def __init__(self) -> None:
        self.jobs: list[tuple[str, tuple[Any, ...], str | None]] = []

    async def enqueue_job(self, name: str, *args: Any, _job_id: str | None = None) -> Any:
        self.jobs.append((name, args, _job_id))
        return _Job(_job_id or "")


class _Stream:
    """``XADD`` / ``EXPIRE`` into memory, as the library job's progress sink writes them."""

    def __init__(self) -> None:
        self.entries: dict[str, list[dict[str, str]]] = {}

    async def xadd(
        self,
        name: str,
        fields: dict[str, str],
        *,
        maxlen: int | None = None,
        approximate: bool = True,
    ) -> str:
        self.entries.setdefault(name, []).append(fields)
        return f"{len(self.entries[name])}-0"

    async def expire(self, name: str, time: int) -> bool:
        return True


def _draft() -> WizardDraft:
    draft = WizardDraft(
        ui_language=Language.UZ_LATN,
        occasion=Occasion.BIRTHDAY,
        genre=Genre.POP,
        vocal_gender=VoiceGender.FEMALE,
        recipient=make_name(),
        output_language=Language.UZ_LATN,
        session_id="web-session-under-test",
    )
    brief = draft.to_brief()
    assert is_ok(brief)
    return draft.model_copy(update={"lyrics": canned_lyrics(brief.value, take=1)})


async def _paid_web_intent(container: AppContainer, draft: WizardDraft) -> tuple[str, UUID, UUID]:
    """What ``POST /api/checkout`` leaves behind, then the gateway's settlement of it."""
    factory = container.require_session_factory()
    created = await SqlWebDrafts(factory).create(
        DraftOwner(telegram_user_id=_BUYER),
        WebDraftDocument.new(draft, step=WizardStep.CONFIRM).to_payload(),
    )
    assert is_ok(created)
    draft_id = created.value.id
    order_id = resumable_order_id(_BUYER, draft)
    assert order_id is not None
    ledger = SqlPaymeLedger(factory, merchant_id=_MERCHANT)
    opened = await ledger.open_intent(
        telegram_user_id=_BUYER,
        product=Product.SINGLE,
        amount_minor=700_000,
        currency="UZS",
        idempotency_key=f"web:{_BUYER}:{draft_id}:press-0001:topup:rhmt",
        language="uz_latn",
        merchant_id=_MERCHANT,
        is_sandbox=False,
        resume_order_id=order_id,
        channel=SaleChannel.WEB,
        web_draft_id=draft_id,
    )
    assert is_ok(opened)
    settled = await ledger.force_settle(
        public_ref=opened.value.public_ref, now=_NOW, note="fixture"
    )
    assert is_ok(settled)
    return opened.value.public_ref, order_id, draft_id


def _chat_not_found() -> TelegramBadRequest:
    return TelegramBadRequest(
        method=SendMessage(chat_id=_BUYER, text="x"), message="Bad Request: chat not found"
    )


async def test_a_paid_web_order_renders_to_the_library_without_any_telegram_chat(
    container: AppContainer, bot: Bot, session: RecordingSession, tmp_path: Path, kit: Kit
) -> None:
    # Arrange — a buyer who signed in on the web and never started the bot.
    draft = _draft()
    public_ref, order_id, draft_id = await _paid_web_intent(container, draft)
    session.failures["SendMessage"] = _chat_not_found()
    queue = _Queue()
    ctx: dict[str, Any] = {CONTAINER_CTX_KEY: container, "bot": bot, "redis": queue}

    # Act — SETTLE happened above; RENDER then NOTIFY. No FSM storage in the context at all.
    await notify_payment_settled(ctx, public_ref)

    # Assert — the library job was queued under the order's one job id.
    assert queue.jobs == [(LIBRARY_JOB_NAME, (str(order_id),), job_id_for(order_id))]
    factory = container.require_session_factory()
    async with factory() as db:
        order_row = await db.get(OrderRow, order_id)
        user = (
            await db.scalars(sa.select(UserRow).where(UserRow.telegram_user_id == _BUYER))
        ).one()
        intent = (
            await db.scalars(
                sa.select(PaymentIntentRow).where(PaymentIntentRow.public_ref == public_ref)
            )
        ).one()
    assert order_row is not None
    assert order_row.channel is SaleChannel.WEB
    assert order_row.state is OrderState.AUTHORIZED
    # A web order never makes its buyer reachable by a broadcast.
    assert user.bot_chat_started_at is None
    # The skipped courtesy message is stamped, so the sweep will not re-enqueue it forever.
    assert intent.notified_at is not None
    assert intent.resumed_at is not None
    # The web draft is parked on the order: it cannot start a second render.
    stored = await SqlWebDrafts(factory).get_for_account(draft_id, _BUYER)
    assert is_ok(stored) and stored.value is not None
    document = WebDraftDocument.from_payload(stored.value.payload)
    assert is_ok(document)
    assert document.value.render_order_id == str(order_id)

    # Act — the worker runs the library job it was handed: no bot in its context.
    loaded = await container.repository.get_order(order_id)
    assert is_ok(loaded)
    web_order = loaded.value
    assert web_order.channel is SaleChannel.WEB
    store = RecordingEntitlementStore()
    charged = await store.charge(telegram_user_id=_BUYER, order_id=order_id, actor="pipeline")
    assert is_ok(charged)
    worker = _Container(
        order=web_order,
        outcome=ok_outcome(kit.model_copy(update={"order_id": order_id})),
        root=tmp_path / "library",
        credits=store,
    )
    stream = _Stream()
    summary = await deliver_to_library({CONTAINER_CTX_KEY: worker, "redis": stream}, str(order_id))

    # Assert — delivered to the library, the credit consumed, and the SSE end entry written.
    assert summary["is_delivered"] is True
    assert store.kinds_for(order_id) == ["debit", "consume"]
    entries = stream.entries[progress_stream_key(order_id)]
    end = json.loads(entries[-1][END_FIELD])
    assert end == {"reason": "delivered", "final": True}


async def test_a_retried_web_settlement_queues_nothing_twice(
    container: AppContainer, bot: Bot, session: RecordingSession
) -> None:
    draft = _draft()
    public_ref, order_id, _ = await _paid_web_intent(container, draft)
    session.failures["SendMessage"] = _chat_not_found()
    queue = _Queue()
    ctx: dict[str, Any] = {CONTAINER_CTX_KEY: container, "bot": bot, "redis": queue}

    await notify_payment_settled(ctx, public_ref)
    await notify_payment_settled(ctx, public_ref)

    assert [job[2] for job in queue.jobs] == [job_id_for(order_id)]


async def test_a_web_intent_whose_draft_is_gone_renders_nothing(
    container: AppContainer, bot: Bot, session: RecordingSession
) -> None:
    # Arrange — the draft purge ran (``web_draft_id`` SET NULL).
    draft = _draft()
    public_ref, _, _ = await _paid_web_intent(container, draft)
    async with container.require_session_factory().begin() as db:
        await db.execute(
            sa.update(PaymentIntentRow)
            .where(PaymentIntentRow.public_ref == public_ref)
            .values(web_draft_id=None)
        )
    session.failures["SendMessage"] = _chat_not_found()
    queue = _Queue()

    # Act
    await notify_payment_settled(
        {CONTAINER_CTX_KEY: container, "bot": bot, "redis": queue}, public_ref
    )

    # Assert — nothing queued; the credit the settlement granted stays on the balance.
    assert queue.jobs == []
