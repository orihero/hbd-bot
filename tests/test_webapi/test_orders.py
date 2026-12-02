"""``/api/orders`` (the library), ``/api/orders/{id}`` and its SSE progress replay.

WEB_AND_MINI_APP_BUILD_PLAN §2 and §4.3 items 2 and 4. The Redis stream is an in-memory fake
with ``XREAD`` semantics; entries are written exactly as the worker's sink writes them.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Mapping
from dataclasses import replace
from datetime import timedelta
from typing import Any, Final
from uuid import UUID, uuid4

import pytest

from bayram.contracts import AssetKind, OrderState, SaleChannel, is_ok
from bayram.db.models import AssetRow
from bayram.db.repository import SqlKitRepository
from bayram.db.retention import DEFAULT_RETENTION_POLICY, RetentionClass
from bayram.media_urls import MediaPurpose, MediaVerdict
from bayram.progress_stream import END_FIELD, EVENT_FIELD, progress_stream_key
from bayram.webapi.routers.orders import SSE_TIMING_STATE, SseTiming
from tests.test_db.conftest import new_order
from tests.test_webapi.conftest import TELEGRAM_USER_ID, Wizard, sign_in, use_container

_LIFE: Final[timedelta] = timedelta(days=365)
_FAST: Final[SseTiming] = SseTiming(
    block_s=0.01, heartbeat_s=0.05, max_duration_s=0.5, retry_ms=1000
)


class FakeStreams:
    """``XADD``/``XREAD`` over memory: ids ``n-0``, ``XREAD`` returns entries after the cursor."""

    def __init__(self) -> None:
        self.streams: dict[str, list[tuple[str, dict[str, str]]]] = {}
        self.cursors: list[str] = []

    def add(self, key: str, fields: dict[str, str]) -> str:
        entries = self.streams.setdefault(key, [])
        entry_id = f"{len(entries) + 1}-0"
        entries.append((entry_id, fields))
        return entry_id

    async def xread(
        self, streams: Mapping[str, str], count: int | None = None, block: int | None = None
    ) -> Any:
        ((key, cursor),) = streams.items()
        self.cursors.append(cursor)
        after = int(cursor.split("-")[0])
        found = [e for e in self.streams.get(key, []) if int(e[0].split("-")[0]) > after]
        if not found:
            await asyncio.sleep((block or 0) / 1000)
            return []
        return [[key, found[: count or len(found)]]]


def _event(order_id: UUID, stage: str, status: str) -> dict[str, str]:
    body = {
        "order_id": str(order_id),
        "correlation_id": "c-1",
        "stage": stage,
        "status": status,
        "at": "2026-11-28T10:00:00Z",
        "attempt": 1,
        "detail_key": f"progress.{stage}.{status}",
        "error_code": None,
        "context": {"secret": "never shown"},
        "stage_plan": ["lyrics", "music", "delivering"],
    }
    return {EVENT_FIELD: json.dumps(body)}


def _end(reason: str, *, final: bool = True) -> dict[str, str]:
    return {END_FIELD: json.dumps({"reason": reason, "final": final})}


async def _order(
    wizard: Wizard,
    *,
    telegram_user_id: int = TELEGRAM_USER_ID,
    state: OrderState = OrderState.DELIVERED,
    with_media: bool = True,
) -> UUID:
    clock = wizard.clock
    repository = SqlKitRepository(
        wizard.container.session_factory, policy=DEFAULT_RETENTION_POLICY, clock=clock
    )
    order = new_order(state=state).model_copy(
        update={"telegram_user_id": telegram_user_id, "channel": SaleChannel.WEB}
    )
    assert is_ok(await repository.create_order(order))
    if with_media:
        async with wizard.container.session_factory.begin() as session:
            for kind, mime, name in (
                (AssetKind.SONG, "audio/mpeg", "song.mp3"),
                (AssetKind.LYRIC_CARD, "image/png", "lyrics.png"),
                (AssetKind.GREETING, "audio/mpeg", "greeting.mp3"),
            ):
                session.add(
                    AssetRow(
                        id=uuid4(),
                        order_id=order.id,
                        kind=kind,
                        variant_index=0,
                        path=f"/srv/workspace/{order.id}/{name}",
                        storage_key=f"orders/{order.id}/{name}",
                        mime=mime,
                        size_bytes=10,
                        duration_s=61.5,
                        sha256="ab" * 32,
                        retention_class=RetentionClass.PAID_AUDIO,
                        expires_at=clock.now + _LIFE,
                        created_at=clock.now,
                    )
                )
    return order.id


@pytest.fixture
def streams(wizard: Wizard) -> FakeStreams:
    fake = FakeStreams()
    use_container(wizard, replace(wizard.container, redis=fake))  # type: ignore[arg-type]
    wizard.application.state.__setattr__(SSE_TIMING_STATE, _FAST)
    return fake


def _frames(text: str) -> list[dict[str, Any]]:
    frames: list[dict[str, Any]] = []
    for block in text.split("\n\n"):
        fields: dict[str, Any] = {}
        for line in block.splitlines():
            name, _, value = line.partition(": ")
            if name in {"id", "event"}:
                fields[name] = value
            elif name == "data":
                fields["data"] = json.loads(value)
        if "event" in fields:
            frames.append(fields)
    return frames


# ---------------------------------------------------------------------------
# The library
# ---------------------------------------------------------------------------
async def test_the_library_lists_the_accounts_songs_with_signed_media(wizard: Wizard) -> None:
    # Arrange
    await sign_in(wizard)
    mine = await _order(wizard)
    await _order(wizard, telegram_user_id=TELEGRAM_USER_ID + 1)
    await _order(wizard, state=OrderState.BRIEF_READY)  # never paid for: not a song

    # Act
    body = (await wizard.client.get("/api/orders")).json()

    # Assert — only this account's paid-for order, with the song and the card, not the greeting.
    (entry,) = body["orders"]
    assert entry["id"] == str(mine)
    assert entry["channel"] == "web"
    assert set(entry["media"]) == {"song", "lyricCard"}
    assert entry["media"]["song"]["durationS"] == 61.5
    assert entry["eventsPath"] == f"/api/orders/{mine}/events"


async def test_a_library_link_verifies_on_the_media_route(wizard: Wizard) -> None:
    await sign_in(wizard)
    order_id = await _order(wizard)

    song = (await wizard.client.get("/api/orders")).json()["orders"][0]["media"]["song"]

    _, _, expires, signature, *key = song["url"].split("/")
    verdict = wizard.container.media_signer.verify(
        expires=expires,
        signature=signature,
        key="/".join(key),
        purpose=MediaPurpose.PLAY,
        now=wizard.clock.now,
    )
    assert verdict is MediaVerdict.VALID
    assert "/".join(key) == f"orders/{order_id}/song.mp3"
    assert song["downloadUrl"].endswith("?dl=1")


async def test_the_library_needs_a_signed_in_account(wizard: Wizard) -> None:
    response = await wizard.client.get("/api/orders")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "auth_required"


async def test_another_accounts_order_is_not_found(wizard: Wizard) -> None:
    await sign_in(wizard)
    theirs = await _order(wizard, telegram_user_id=TELEGRAM_USER_ID + 1)

    assert (await wizard.client.get(f"/api/orders/{theirs}")).status_code == 404
    assert (await wizard.client.get(f"/api/orders/{uuid4()}")).status_code == 404
    assert (await wizard.client.get(f"/api/orders/{theirs}/events")).status_code == 404


# ---------------------------------------------------------------------------
# SSE
# ---------------------------------------------------------------------------
async def test_the_stream_is_replayed_and_a_final_end_closes_it(
    wizard: Wizard, streams: FakeStreams
) -> None:
    # Arrange
    await sign_in(wizard)
    order_id = await _order(wizard, state=OrderState.GENERATING)
    key = progress_stream_key(order_id)
    streams.add(key, _event(order_id, "lyrics", "started"))
    streams.add(key, _event(order_id, "lyrics", "succeeded"))
    streams.add(key, _end("delivered"))

    # Act
    response = await wizard.client.get(f"/api/orders/{order_id}/events")

    # Assert
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.text.startswith("retry: 1000")
    frames = _frames(response.text)
    assert [(f["id"], f["event"]) for f in frames] == [
        ("1-0", "progress"),
        ("2-0", "progress"),
        ("3-0", "end"),
    ]
    first = frames[0]["data"]
    assert first["stage"] == "lyrics"
    assert first["detailKey"] == "progress.lyrics.started"
    assert (first["stepIndex"], first["stepCount"]) == (0, 3)
    assert frames[1]["data"]["progress"] == pytest.approx(1 / 3, abs=1e-3)
    assert "context" not in first and "secret" not in response.text
    assert frames[2]["data"] == {"reason": "delivered", "final": True, "messageKey": None}


async def test_a_reconnect_with_last_event_id_replays_only_what_it_missed(
    wizard: Wizard, streams: FakeStreams
) -> None:
    await sign_in(wizard)
    order_id = await _order(wizard, state=OrderState.GENERATING)
    key = progress_stream_key(order_id)
    for stage in ("lyrics", "music"):
        streams.add(key, _event(order_id, stage, "started"))
    streams.add(key, _end("delivered"))

    response = await wizard.client.get(
        f"/api/orders/{order_id}/events", headers={"Last-Event-ID": "2-0"}
    )

    assert [f["id"] for f in _frames(response.text)] == ["3-0"]
    assert streams.cursors[0] == "2-0"


async def test_a_malformed_last_event_id_replays_from_the_start(
    wizard: Wizard, streams: FakeStreams
) -> None:
    await sign_in(wizard)
    order_id = await _order(wizard, state=OrderState.GENERATING)
    streams.add(progress_stream_key(order_id), _end("delivered"))

    await wizard.client.get(f"/api/orders/{order_id}/events", headers={"Last-Event-ID": "$; DROP"})

    assert streams.cursors[0] == "0-0"


async def test_a_non_final_end_keeps_the_stream_open_for_the_replay(
    wizard: Wizard, streams: FakeStreams
) -> None:
    await sign_in(wizard)
    order_id = await _order(wizard, state=OrderState.GENERATING)
    key = progress_stream_key(order_id)
    streams.add(key, _end("timed_out", final=False))
    streams.add(key, _event(order_id, "music", "started"))
    streams.add(key, _end("delivered"))

    frames = _frames((await wizard.client.get(f"/api/orders/{order_id}/events")).text)

    assert [f["event"] for f in frames] == ["end", "progress", "end"]
    assert frames[0]["data"]["final"] is False


async def test_a_quiet_stream_sends_heartbeats_until_it_is_released(
    wizard: Wizard, streams: FakeStreams
) -> None:
    await sign_in(wizard)
    order_id = await _order(wizard, state=OrderState.GENERATING)

    response = await wizard.client.get(f"/api/orders/{order_id}/events")

    assert ": ping" in response.text
    assert _frames(response.text) == []


async def test_a_finished_order_whose_stream_expired_is_told_it_is_over(
    wizard: Wizard, streams: FakeStreams
) -> None:
    await sign_in(wizard)
    order_id = await _order(wizard, state=OrderState.DELIVERED)

    frames = _frames((await wizard.client.get(f"/api/orders/{order_id}/events")).text)

    assert frames == [
        {
            "event": "end",
            "data": {"reason": "delivered", "final": True, "messageKey": None, "source": "order"},
        }
    ]
