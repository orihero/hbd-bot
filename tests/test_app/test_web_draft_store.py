"""The web draft document and the ``WebDraftStore`` the settlement reads and parks.

WEB_AND_MINI_APP_BUILD_PLAN §4.1 (the fingerprint trap) and §4.2 item 3 (``DraftStore``).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest

from bayram.app.drafts.flow import WizardStep
from bayram.app.drafts.model import WizardDraft
from bayram.app.drafts.store import DraftStore, WebDraftStore
from bayram.app.drafts.web_document import WEB_DRAFT_SCHEMA, WebDraftDocument
from bayram.app.drafts.web_store import SqlBackedWebDraftStore, WebDraftRecords
from bayram.config import DEFAULT_NAME_CANDIDATE_ORDER
from bayram.contracts import (
    Genre,
    Language,
    Occasion,
    Result,
    SaleChannel,
    VoiceGender,
    err,
    is_err,
    is_ok,
    ok,
)
from bayram.db.engine import create_engine, create_session_factory
from bayram.db.models import Base
from bayram.db.web_drafts import DraftOwner, SqlWebDrafts, WebDraft
from bayram.errors import BayramError
from bayram.names.resolve import resolve_name
from tests.conftest import make_lyrics

_USER = 77


def _complete_draft() -> WizardDraft:
    recipient = resolve_name(
        "Gulnora", candidate_order=DEFAULT_NAME_CANDIDATE_ORDER, ui_language=Language.UZ_LATN
    )
    assert is_ok(recipient)
    return WizardDraft(
        session_id="a" * 32,
        occasion=Occasion.BIRTHDAY,
        genre=Genre.POP,
        vocal_gender=VoiceGender.FEMALE,
        recipient=recipient.value,
        output_language=Language.UZ_LATN,
        lyrics=make_lyrics(),
    )


@dataclass
class _Row:
    payload: Mapping[str, Any]
    version: int


@dataclass
class _Records:
    """An in-memory ``WebDraftRecords`` keyed like the SQL store, with fault switches."""

    rows: dict[UUID, _Row] = field(default_factory=dict)
    owner: int = _USER
    read_fault: BayramError | None = None
    bump_before_save: int = 0

    async def get_for_account(self, draft_id: UUID, telegram_user_id: int) -> Result[_Row | None]:
        if self.read_fault is not None:
            return err(self.read_fault)
        if telegram_user_id != self.owner:
            return ok(None)
        return ok(self.rows.get(draft_id))

    async def save_for_account(
        self,
        draft_id: UUID,
        telegram_user_id: int,
        *,
        expected_version: int,
        payload: Mapping[str, Any],
    ) -> Result[int | None]:
        row = self.rows[draft_id]
        if self.bump_before_save:
            self.bump_before_save -= 1
            row.version += 1
        if row.version != expected_version:
            return ok(None)
        self.rows[draft_id] = _Row(payload=dict(payload), version=expected_version + 1)
        return ok(expected_version + 1)


def _store(records: _Records, draft_id: UUID) -> SqlBackedWebDraftStore:
    return SqlBackedWebDraftStore(records, draft_id=draft_id, telegram_user_id=_USER)


def _seed(document: WebDraftDocument) -> tuple[_Records, UUID]:
    draft_id = uuid4()
    return _Records(rows={draft_id: _Row(document.to_payload(), 3)}), draft_id


# -- the document -----------------------------------------------------------
def test_the_document_round_trips_and_keeps_the_draft_fields_unchanged() -> None:
    document = WebDraftDocument.new(_complete_draft(), step=WizardStep.CONFIRM)

    payload = document.to_payload()
    decoded = WebDraftDocument.from_payload(payload)

    assert payload["schema"] == WEB_DRAFT_SCHEMA
    assert set(payload["draft"]) == set(WizardDraft.model_fields)
    assert is_ok(decoded)
    assert decoded.value == document
    assert decoded.value.is_awaiting_render


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"schema": 99, "draft": {}},
        {"schema": WEB_DRAFT_SCHEMA},
        {"schema": WEB_DRAFT_SCHEMA, "draft": {"lyric_writes": -1}},
        {"schema": WEB_DRAFT_SCHEMA, "draft": {"unknown": 1}},
        {"schema": WEB_DRAFT_SCHEMA, "draft": {}, "renderOrderId": 5},
    ],
)
def test_anything_this_module_did_not_write_is_an_err(payload: dict[str, Any]) -> None:
    assert is_err(WebDraftDocument.from_payload(payload))


def test_a_retired_occasion_is_cleared_and_the_step_falls_back() -> None:
    payload = WebDraftDocument.new(_complete_draft(), step=WizardStep.CONFIRM).to_payload()
    payload["draft"]["occasion"] = Occasion.TEACHERS_DAY.value

    decoded = WebDraftDocument.from_payload(payload)

    assert is_ok(decoded)
    assert decoded.value.draft.occasion is None
    assert decoded.value.step is WizardStep.OCCASION


def test_an_incomplete_draft_cannot_sit_on_confirm() -> None:
    document = WebDraftDocument.new(
        WizardDraft(occasion=Occasion.BIRTHDAY), step=WizardStep.CONFIRM
    )
    assert document.step is WizardStep.NAME
    assert not document.is_awaiting_render


# -- the store ---------------------------------------------------------------
def test_the_store_satisfies_the_web_draft_store_port() -> None:
    records, draft_id = _seed(WebDraftDocument.new(_complete_draft()))
    store = _store(records, draft_id)
    assert isinstance(store, DraftStore)
    assert isinstance(store, WebDraftStore)
    assert store.channel is SaleChannel.WEB
    assert store.draft_id == str(draft_id)


def test_the_store_refuses_the_bot_channel() -> None:
    with pytest.raises(ValueError, match="web"):
        SqlBackedWebDraftStore(
            _Records(), draft_id=uuid4(), telegram_user_id=1, channel=SaleChannel.BOT
        )


async def test_read_reports_a_draft_waiting_on_confirm() -> None:
    records, draft_id = _seed(WebDraftDocument.new(_complete_draft(), step=WizardStep.CONFIRM))

    parked = await _store(records, draft_id).read()

    assert parked.draft == _complete_draft()
    assert parked.is_awaiting_render
    assert not parked.is_render_in_flight


async def test_read_of_someone_elses_or_a_missing_draft_is_no_draft() -> None:
    records, draft_id = _seed(WebDraftDocument.new(_complete_draft()))
    records.owner = 1

    parked = await _store(records, draft_id).read()

    assert parked.draft is None
    assert not parked.is_awaiting_render


async def test_read_raises_on_a_storage_fault() -> None:
    records, draft_id = _seed(WebDraftDocument.new(_complete_draft()))
    records.read_fault = BayramError("db down")

    with pytest.raises(BayramError):
        await _store(records, draft_id).read()


async def test_park_marks_the_draft_in_flight_on_the_order() -> None:
    records, draft_id = _seed(WebDraftDocument.new(_complete_draft(), step=WizardStep.CONFIRM))
    store = _store(records, draft_id)

    await store.park(order_id="order-1", progress_message_id=0)

    parked = await store.read()
    assert parked.is_render_in_flight
    assert parked.in_flight_order_id == "order-1"
    assert not parked.is_awaiting_render
    assert records.rows[draft_id].version == 4


async def test_park_leaves_a_draft_that_left_confirm() -> None:
    records, draft_id = _seed(WebDraftDocument.new(_complete_draft(), step=WizardStep.GENRE))

    await _store(records, draft_id).park(order_id="order-1", progress_message_id=0)

    assert records.rows[draft_id].version == 3


async def test_park_leaves_a_draft_parked_on_another_order() -> None:
    document = WebDraftDocument.new(_complete_draft(), step=WizardStep.CONFIRM).parked_on("other")
    records, draft_id = _seed(document)

    await _store(records, draft_id).park(order_id="order-1", progress_message_id=0)

    assert records.rows[draft_id].payload["renderOrderId"] == "other"


async def test_park_retries_once_after_losing_a_version_race() -> None:
    records, draft_id = _seed(WebDraftDocument.new(_complete_draft(), step=WizardStep.CONFIRM))
    records.bump_before_save = 1

    await _store(records, draft_id).park(order_id="order-1", progress_message_id=0)

    assert records.rows[draft_id].payload["renderOrderId"] == "order-1"


async def test_park_never_raises() -> None:
    records, draft_id = _seed(WebDraftDocument.new(_complete_draft(), step=WizardStep.CONFIRM))
    records.read_fault = BayramError("db down")

    await _store(records, draft_id).park(order_id="order-1", progress_message_id=0)


async def test_the_sql_store_backs_the_port_end_to_end(tmp_path: Path) -> None:
    # Arrange — the real ``SqlWebDrafts`` over SQLite, a draft claimed by the account.
    engine = create_engine(f"sqlite+aiosqlite:///{tmp_path / 'drafts.db'}")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    try:
        sql = SqlWebDrafts(create_session_factory(engine))
        document = WebDraftDocument.new(_complete_draft(), step=WizardStep.CONFIRM)
        created = await sql.create(DraftOwner(telegram_user_id=_USER), document.to_payload())
        assert is_ok(created)
        records: WebDraftRecords[WebDraft] = sql
        store = SqlBackedWebDraftStore(records, draft_id=created.value.id, telegram_user_id=_USER)

        # Act
        before = await store.read()
        await store.park(order_id="order-9", progress_message_id=0)
        after = await store.read()

        # Assert
        assert before.is_awaiting_render
        assert after.in_flight_order_id == "order-9"
        stranger = SqlBackedWebDraftStore(sql, draft_id=created.value.id, telegram_user_id=1)
        assert (await stranger.read()).draft is None
    finally:
        await engine.dispose()
