"""``start_web_song``: a web or Mini App song started from the balance, in the worker.

Real pieces throughout — the container, the credit ledger, ``web_drafts``, the submitter — on
SQLite, with ARQ's pool replaced by a recorder. What is pinned:

* the job runs the bot's own Confirm sequence and queues ``deliver_to_library`` under the
  order's one job id; it writes the order on the session's channel (never marking the buyer as
  having a bot chat) and parks the draft; it takes NO debit — the render job does;
* one draft is one order and one job, however many times the job runs;
* a balance that cannot pay is refused whatever ``credits_enforced`` says (``sells=True``);
* a draft that moved, is parked elsewhere, is incomplete or gone is refused and nothing written;
* an order whose enqueue failed is re-enqueued by the next press, and only from ``AUTHORIZED``;
* the render job then consumes the debit on delivery and refunds it on a terminal failure.
"""

from __future__ import annotations

import dataclasses
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final
from uuid import UUID, uuid4

import pytest
import sqlalchemy as sa

from bayram.app.drafts.flow import WizardStep
from bayram.app.drafts.model import WizardDraft
from bayram.app.drafts.web_document import WebDraftDocument
from bayram.app.ordering.ids import order_id_for
from bayram.app.ordering.queued import (
    SongStartReason,
    SongStartRequest,
    decode_outcome,
    encode_request,
)
from bayram.commerce.reader import CommerceSettingsReader
from bayram.commerce.settings import CommerceSettings, commerce_defaults
from bayram.config import Settings
from bayram.contracts import (
    Genre,
    Kit,
    Language,
    Occasion,
    OrderState,
    Result,
    SaleChannel,
    VoiceGender,
    err,
    is_ok,
)
from bayram.db.base import utc_now
from bayram.db.models import CreditLedgerRow, OrderRow, UserRow
from bayram.db.web_drafts import DraftOwner, SqlWebDrafts
from bayram.errors import PipelineError
from bayram.pipeline.events import ProgressSink
from bayram.pipeline.outcome import PipelineOutcome
from bayram.pipeline.worker import LIBRARY_JOB_NAME, job_id_for
from bayram.runtime.container import AppContainer, build_container
from bayram.runtime.jobs import deliver_to_library
from bayram.runtime.web_song_job import start_web_song
from tests.conftest import make_lyrics, make_name
from tests.test_runtime.test_jobs import _Pipeline
from tests.test_runtime.test_render_split import ok_outcome

_BUYER: Final[int] = 8_100_000_000_456


def _settings(tmp_path: Path, **overrides: Any) -> Settings:
    return Settings(
        _env_file=None,
        telegram_bot_token="t",
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'web_song.db'}",
        elevenlabs_api_key="k",
        llm_api_key="k",
        **overrides,
    )


async def _built(tmp_path: Path, **overrides: Any) -> AppContainer:
    return await build_container(
        _settings(tmp_path, **overrides), data_root=tmp_path / "var", with_providers=False
    )


@pytest.fixture
async def container(tmp_path: Path) -> AsyncIterator[AppContainer]:
    """The SHIPPED posture: ``credits_enforced`` false. The spend must refuse regardless."""
    built = await _built(tmp_path)
    yield built
    await built.aclose()


@dataclass(frozen=True)
class _Job:
    job_id: str


class _Queue:
    """ARQ's pool as the job sees it: records enqueues, refuses a live duplicate id."""

    def __init__(self, *, fails: bool = False) -> None:
        self.fails = fails
        self.jobs: list[tuple[str, tuple[Any, ...], str | None]] = []

    async def enqueue_job(self, name: str, *args: Any, _job_id: str | None = None) -> Any:
        if self.fails:
            raise OSError("redis is down")
        if any(job[2] == _job_id for job in self.jobs):
            return None
        self.jobs.append((name, args, _job_id))
        return _Job(_job_id or "")


def _draft() -> WizardDraft:
    return WizardDraft(
        ui_language=Language.UZ_LATN,
        occasion=Occasion.BIRTHDAY,
        genre=Genre.POP,
        vocal_gender=VoiceGender.FEMALE,
        recipient=make_name(),
        output_language=Language.UZ_LATN,
        session_id="web-spend-under-test",
        lyrics=make_lyrics(),
    )


async def _stored(
    container: AppContainer,
    draft: WizardDraft | None = None,
    *,
    step: WizardStep = WizardStep.CONFIRM,
    parked_on: str | None = None,
) -> UUID:
    document = WebDraftDocument.new(draft or _draft(), step=step)
    if parked_on is not None:
        document = document.parked_on(parked_on)
    created = await SqlWebDrafts(container.require_session_factory()).create(
        DraftOwner(telegram_user_id=_BUYER), document.to_payload()
    )
    assert is_ok(created)
    return created.value.id


async def _grant(container: AppContainer, credits: int = 1, *, key: str = "promo:test") -> None:
    assert container.credits is not None
    granted = await container.credits.grant(
        telegram_user_id=_BUYER, credits=credits, idempotency_key=key, actor="test"
    )
    assert is_ok(granted)


async def _songs(container: AppContainer) -> int:
    assert container.credits is not None
    balance = await container.credits.balance_for(_BUYER)
    assert is_ok(balance)
    return balance.value.credits


def _payload(draft_id: UUID, order_id: UUID | None = None, **changes: Any) -> dict[str, Any]:
    fields: dict[str, Any] = {
        "draft_id": draft_id,
        "telegram_user_id": _BUYER,
        "channel": SaleChannel.MINIAPP,
        "order_id": order_id or order_id_for(_BUYER, _draft()),
    }
    fields.update(changes)
    return encode_request(SongStartRequest(**fields))


async def _run(container: AppContainer, queue: _Queue, payload: object) -> tuple[str, Any]:
    answer = await start_web_song({"container": container, "redis": queue}, payload)
    decoded = decode_outcome(answer)
    assert is_ok(decoded), answer
    return decoded.value.reason.value, decoded.value.order_id


async def _orders(container: AppContainer) -> list[OrderRow]:
    async with container.require_session_factory()() as db:
        return list((await db.scalars(sa.select(OrderRow))).all())


async def _ledger_kinds(container: AppContainer) -> list[str]:
    async with container.require_session_factory()() as db:
        rows = (await db.scalars(sa.select(CreditLedgerRow))).all()
    return [str(row.reason) for row in rows]


async def _parked_on(container: AppContainer, draft_id: UUID) -> str | None:
    stored = await SqlWebDrafts(container.require_session_factory()).get_for_account(
        draft_id, _BUYER
    )
    assert is_ok(stored) and stored.value is not None
    document = WebDraftDocument.from_payload(stored.value.payload)
    assert is_ok(document)
    return document.value.render_order_id


# ---------------------------------------------------------------------------
# The happy path
# ---------------------------------------------------------------------------
async def test_a_credit_starts_the_song_into_the_library_without_a_debit(
    container: AppContainer,
) -> None:
    # Arrange — a Mini App buyer with the promo credit and a draft on its last step.
    await _grant(container)
    draft_id = await _stored(container)
    order_id = order_id_for(_BUYER, _draft())
    ledger_before = await _ledger_kinds(container)
    queue = _Queue()

    # Act
    reason, answered = await _run(container, queue, _payload(draft_id))

    # Assert — started, under the draft's own order id, into the library.
    assert (reason, answered) == ("started", order_id)
    assert queue.jobs == [(LIBRARY_JOB_NAME, (str(order_id),), job_id_for(order_id))]
    (row,) = await _orders(container)
    assert row.id == order_id
    assert row.channel is SaleChannel.MINIAPP
    assert row.state is OrderState.AUTHORIZED
    assert await _parked_on(container, draft_id) == str(order_id)
    # No debit yet: the render job takes it. The balance is still there.
    assert await _ledger_kinds(container) == ledger_before
    assert await _songs(container) == 1
    # A Mini App order never makes its buyer a broadcast recipient through this path.
    async with container.require_session_factory()() as db:
        user = (
            await db.scalars(sa.select(UserRow).where(UserRow.telegram_user_id == _BUYER))
        ).one()
    assert user.bot_chat_started_at is None


async def test_the_job_run_twice_is_one_order_one_job_and_a_replay(
    container: AppContainer,
) -> None:
    await _grant(container)
    draft_id = await _stored(container)
    queue = _Queue()

    first = await _run(container, queue, _payload(draft_id))
    second = await _run(container, queue, _payload(draft_id))

    assert first[0] == "started"
    assert second == ("replay", first[1])
    assert len(await _orders(container)) == 1
    assert len(queue.jobs) == 1


# ---------------------------------------------------------------------------
# Refusals: nothing written
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("enforced", [False, True])
async def test_a_zero_balance_is_refused_whatever_the_enforcement_flag(
    tmp_path: Path, enforced: bool
) -> None:
    container = await _built(tmp_path, credits_enforced=enforced)
    try:
        draft_id = await _stored(container)
        queue = _Queue()

        reason, _ = await _run(container, queue, _payload(draft_id))

        assert reason == SongStartReason.NO_BALANCE.value
        assert await _orders(container) == []
        assert queue.jobs == []
        assert await _ledger_kinds(container) == []
        assert await _parked_on(container, draft_id) is None
    finally:
        await container.aclose()


async def test_a_draft_parked_on_another_order_is_already_ordered(
    container: AppContainer,
) -> None:
    await _grant(container)
    draft_id = await _stored(container, parked_on=str(uuid4()))
    queue = _Queue()

    reason, _ = await _run(container, queue, _payload(draft_id))

    assert reason == "already_ordered"
    assert queue.jobs == []
    assert await _orders(container) == []


async def test_a_draft_edited_after_the_press_is_draft_moved(container: AppContainer) -> None:
    await _grant(container)
    draft_id = await _stored(container)
    queue = _Queue()

    reason, _ = await _run(container, queue, _payload(draft_id, order_id=uuid4()))

    assert reason == "draft_moved"
    assert queue.jobs == []
    assert await _orders(container) == []


async def test_a_draft_off_its_last_step_is_incomplete(container: AppContainer) -> None:
    await _grant(container)
    draft_id = await _stored(container, step=WizardStep.LYRICS)

    reason, _ = await _run(container, _Queue(), _payload(draft_id))

    assert reason == "draft_incomplete"
    assert await _orders(container) == []


async def test_another_accounts_or_a_missing_draft_is_no_draft(container: AppContainer) -> None:
    await _grant(container)
    draft_id = await _stored(container)

    foreign = await _run(container, _Queue(), _payload(draft_id, telegram_user_id=_BUYER + 1))
    missing = await _run(container, _Queue(), _payload(uuid4()))

    assert foreign[0] == missing[0] == "no_draft"
    assert await _orders(container) == []


async def test_a_blocked_account_is_refused(container: AppContainer) -> None:
    await _grant(container)
    assert container.credits is not None
    assert is_ok(await container.credits.set_blocked(_BUYER, is_blocked=True))
    draft_id = await _stored(container)
    queue = _Queue()

    reason, _ = await _run(container, queue, _payload(draft_id))

    assert reason == "blocked"
    assert queue.jobs == []


async def test_an_unsettled_render_is_render_in_flight(container: AppContainer) -> None:
    # Arrange — two songs on the balance, one of them already debited by a running render.
    await _grant(container, 2)
    assert container.credits is not None
    running = await container.credits.charge(
        telegram_user_id=_BUYER, order_id=uuid4(), actor="pipeline"
    )
    assert is_ok(running)
    draft_id = await _stored(container)
    queue = _Queue()

    reason, _ = await _run(container, queue, _payload(draft_id))

    assert reason == "render_in_flight"
    assert queue.jobs == []


async def test_an_unwired_worker_or_a_bad_payload_is_unavailable(
    container: AppContainer,
) -> None:
    draft_id = await _stored(container)

    no_container = decode_outcome(await start_web_song({"redis": _Queue()}, _payload(draft_id)))
    no_redis = decode_outcome(await start_web_song({"container": container}, _payload(draft_id)))
    bad = await _run(container, _Queue(), {"draftId": "x"})

    assert is_ok(no_container) and no_container.value.reason is SongStartReason.UNAVAILABLE
    assert is_ok(no_redis) and no_redis.value.reason is SongStartReason.UNAVAILABLE
    assert bad[0] == "unavailable"


# ---------------------------------------------------------------------------
# A lost enqueue, then the next press
# ---------------------------------------------------------------------------
async def test_a_lost_enqueue_is_re_enqueued_by_the_next_press_and_never_doubled(
    container: AppContainer,
) -> None:
    # Arrange
    await _grant(container)
    draft_id = await _stored(container)
    order_id = order_id_for(_BUYER, _draft())

    # Act — Redis is down: the order is written, the job is not.
    failed = await _run(container, _Queue(fails=True), _payload(draft_id))

    # Assert — nothing debited, nothing parked, the order waiting in AUTHORIZED.
    assert failed[0] == "queue_failed"
    (row,) = await _orders(container)
    assert row.state is OrderState.AUTHORIZED
    assert await _parked_on(container, draft_id) is None
    assert await _songs(container) == 1

    # Act — the customer presses again with Redis back.
    queue = _Queue()
    again = await _run(container, queue, _payload(draft_id))

    # Assert — one order, one job, the draft parked.
    assert again == ("replay", order_id)
    assert queue.jobs == [(LIBRARY_JOB_NAME, (str(order_id),), job_id_for(order_id))]
    assert len(await _orders(container)) == 1
    assert await _parked_on(container, draft_id) == str(order_id)


async def test_an_order_past_authorized_is_never_re_enqueued(container: AppContainer) -> None:
    # Arrange — an earlier run wrote the order and its render already ran (DELIVERED), but the
    # park was lost: the draft still looks unspent.
    await _grant(container)
    draft_id = await _stored(container)
    order_id = order_id_for(_BUYER, _draft())
    await _run(container, _Queue(fails=True), _payload(draft_id))
    moved = await container.repository.set_order_state(
        order_id, OrderState.DELIVERED, now=utc_now()
    )
    assert is_ok(moved)
    queue = _Queue()

    # Act
    reason, answered = await _run(container, queue, _payload(draft_id))

    # Assert — the song is answered, and no second render (a second vendor bill) is queued.
    assert (reason, answered) == ("replay", order_id)
    assert queue.jobs == []


# ---------------------------------------------------------------------------
# The render job settles the one debit
# ---------------------------------------------------------------------------
class _Scripted(AppContainer):
    """The real container with a scripted pipeline: the real ledger settles what it returns."""

    def pipeline(self, *, sink: ProgressSink | None = None) -> Any:
        return _Pipeline(self._outcome, sink)  # type: ignore[attr-defined]


def _scripted(container: AppContainer, outcome: Result[PipelineOutcome]) -> AppContainer:
    fields = {field.name: getattr(container, field.name) for field in dataclasses.fields(container)}
    scripted = _Scripted(**fields)
    object.__setattr__(scripted, "_outcome", outcome)
    return scripted


async def _started_and_debited(container: AppContainer) -> UUID:
    """Spend the credit, then take the debit the render's credit gate takes first."""
    await _grant(container)
    draft_id = await _stored(container)
    reason, order_id = await _run(container, _Queue(), _payload(draft_id))
    assert reason == "started" and order_id is not None
    assert container.credits is not None
    charged = await container.credits.charge(
        telegram_user_id=_BUYER, order_id=order_id, actor="pipeline"
    )
    assert is_ok(charged)
    assert await _songs(container) == 0
    return UUID(str(order_id))


async def test_a_delivered_render_consumes_the_credit(container: AppContainer, kit: Kit) -> None:
    order_id = await _started_and_debited(container)
    worker = _scripted(container, ok_outcome(kit.model_copy(update={"order_id": order_id})))

    summary = await deliver_to_library({"container": worker}, str(order_id))

    assert summary["is_delivered"] is True
    assert await _songs(container) == 0


async def test_a_failed_render_gives_the_credit_back(container: AppContainer) -> None:
    order_id = await _started_and_debited(container)
    failure = PipelineError("moderator refused", user_message_key="error.content_not_allowed")
    worker = _scripted(container, err(failure))

    summary = await deliver_to_library({"container": worker}, str(order_id))

    assert summary.get("is_delivered") is not True
    assert await _songs(container) == 1


# ---------------------------------------------------------------------------
# Live commerce settings (DECISIONS.md D34)
# ---------------------------------------------------------------------------
class _Reader:
    """A ``CommerceSettingsReader`` stand-in: one snapshot, and a count of the reads."""

    def __init__(self, snapshot: CommerceSettings) -> None:
        self.snapshot = snapshot
        self.reads = 0

    async def current(self) -> CommerceSettings:
        self.reads += 1
        return self.snapshot


def _live(container: AppContainer, **changes: Any) -> tuple[AppContainer, _Reader]:
    snapshot = dataclasses.replace(commerce_defaults(container.settings), version=1, **changes)
    reader = _Reader(snapshot)
    return dataclasses.replace(container, commerce=reader), reader  # type: ignore[arg-type]


async def test_the_build_wires_one_live_reader(container: AppContainer) -> None:
    assert isinstance(container.commerce, CommerceSettingsReader)
    assert container.services().commerce is container.commerce


async def test_the_paywall_gate_reads_the_live_settings_once(container: AppContainer) -> None:
    live, reader = _live(container, song_price_minor=2_000_000)
    draft_id = await _stored(live)
    queue = _Queue()

    reason, _ = await _run(live, queue, _payload(draft_id))

    assert reason == SongStartReason.NO_BALANCE.value
    assert reader.reads == 1
    assert queue.jobs == []


async def test_a_song_off_for_sale_still_renders_a_credit_already_held(
    container: AppContainer,
) -> None:
    """The sale switch stops SELLING; it never takes away a song somebody already holds."""
    live, reader = _live(container, song_sale_enabled=False)
    await _grant(live)
    draft_id = await _stored(live)
    queue = _Queue()

    reason, _ = await _run(live, queue, _payload(draft_id))

    assert reason == SongStartReason.STARTED.value
    assert reader.reads == 1
    assert len(queue.jobs) == 1
