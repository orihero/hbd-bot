"""Progress on a Redis stream, and the fan-out that keeps the chat exactly as it was.

WEB_AND_MINI_APP_BUILD_PLAN §4.3 item 2. No Redis server and no fakeredis: the sink uses two
commands (``XADD`` and ``EXPIRE``), so the fake below records them.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from aiogram import Bot

from bayram.contracts import Kit, Order, ok
from bayram.pipeline.events import (
    STAGE_MESSAGE_KEYS,
    PipelineStage,
    ProgressEvent,
    ProgressStatus,
)
from bayram.runtime.jobs import CONTAINER_CTX_KEY, deliver_to_library, generate_and_deliver
from bayram.runtime.render.progress_bus import (
    END_FIELD,
    EVENT_FIELD,
    STREAM_MAXLEN,
    STREAM_TTL_S,
    FanoutSink,
    ProgressEnd,
    RedisProgressSink,
    StreamEndingDeliverer,
    decode_entry,
    progress_stream_key,
    stream_sink_for,
)
from tests.test_bot.conftest import CHAT_ID, RecordingSession
from tests.test_runtime.test_jobs import MESSAGE_ID, _Container, _ctx, _outcome

_AT = datetime(2026, 11, 27, 9, 0, tzinfo=UTC)


class _StreamRedis:
    """Records ``XADD`` and ``EXPIRE``; optionally fails or hangs on every write."""

    def __init__(self, *, fails: bool = False, hangs: bool = False) -> None:
        self.entries: list[tuple[str, dict[str, str], int | None, bool]] = []
        self.expiries: list[tuple[str, int]] = []
        self._fails = fails
        self._hangs = hangs

    async def xadd(
        self,
        name: str,
        fields: dict[str, str],
        *,
        maxlen: int | None = None,
        approximate: bool = True,
    ) -> str:
        if self._hangs:
            await asyncio.Event().wait()
        if self._fails:
            raise ConnectionError("redis is down")
        self.entries.append((name, dict(fields), maxlen, approximate))
        return f"{len(self.entries)}-0"

    async def expire(self, name: str, time: int) -> bool:
        self.expiries.append((name, time))
        return True

    def decoded(self) -> list[ProgressEvent | ProgressEnd | None]:
        return [decode_entry(fields) for _, fields, _, _ in self.entries]


def _event(order_id: UUID, stage: PipelineStage = PipelineStage.COMPOSING_SONG) -> ProgressEvent:
    return ProgressEvent(
        order_id=order_id,
        correlation_id="corr-1",
        stage=stage,
        status=ProgressStatus.STARTED,
        at=_AT,
        detail_key=STAGE_MESSAGE_KEYS[stage],
    )


# ---------------------------------------------------------------------------
# RedisProgressSink
# ---------------------------------------------------------------------------
async def test_an_event_is_appended_to_the_orders_capped_expiring_stream() -> None:
    # Arrange
    order_id = uuid4()
    redis = _StreamRedis()
    sink = RedisProgressSink(redis, order_id=order_id)
    event = _event(order_id)

    # Act
    await sink.emit(event)

    # Assert
    key = f"bayram:progress:{order_id}"
    assert progress_stream_key(order_id) == key == sink.key
    assert [(name, maxlen, approximate) for name, _, maxlen, approximate in redis.entries] == [
        (key, STREAM_MAXLEN, True)
    ]
    assert redis.expiries == [(key, STREAM_TTL_S)]
    assert redis.decoded() == [event]
    assert (STREAM_MAXLEN, STREAM_TTL_S) == (50, 3_600)


async def test_the_end_of_a_run_is_its_own_entry_with_the_failure_key() -> None:
    # Arrange
    redis = _StreamRedis()
    sink = RedisProgressSink(redis, order_id=uuid4())

    # Act
    await sink.end("failed", user_message_key="error.content_not_allowed")
    await sink.end("delivered")

    # Assert
    assert [set(fields) for _, fields, _, _ in redis.entries] == [{END_FIELD}, {END_FIELD}]
    assert redis.decoded() == [
        ProgressEnd(reason="failed", user_message_key="error.content_not_allowed"),
        ProgressEnd(reason="delivered"),
    ]


async def test_a_cancelled_run_ends_the_stream_but_not_for_good() -> None:
    # Arrange — arq re-runs a cancelled job, so its end must not tell a reader to stop
    redis = _StreamRedis()
    sink = RedisProgressSink(redis, order_id=uuid4())

    # Act
    await sink.end("timed_out")

    # Assert
    assert redis.decoded() == [ProgressEnd(reason="timed_out", final=False)]
    assert decode_entry({END_FIELD: '{"reason": "timed_out"}'}) == ProgressEnd(
        reason="timed_out", final=False
    )
    assert decode_entry({END_FIELD: '{"reason": "delivered"}'}) == ProgressEnd(
        reason="delivered", final=True
    )


class _RefusingDeliverer:
    """A deliverer whose hand-over fails and that explains it itself, as both real ones do."""

    log_context: dict[str, object] = {}

    async def deliver(self, order: Order, outcome: Any, *, reporter: Any) -> bool:
        return False

    async def explain_failure(self, order: Order, *, key: str) -> None:
        raise AssertionError("a failed hand-over is not explained through this")

    async def finish(self, order: Order, *, reason: Any) -> None:
        return None


async def test_a_failed_hand_over_ends_the_stream_with_the_delivery_failed_key(
    order: Order,
) -> None:
    # Arrange
    redis = _StreamRedis()
    deliverer = StreamEndingDeliverer(
        _RefusingDeliverer(), RedisProgressSink(redis, order_id=order.id)
    )

    # Act
    delivered = await deliverer.deliver(order, object(), reporter=object())  # type: ignore[arg-type]
    await deliverer.finish(order, reason="not_delivered")

    # Assert
    assert delivered is False
    assert redis.decoded() == [
        ProgressEnd(reason="not_delivered", user_message_key="error.delivery_failed")
    ]


async def test_a_redis_that_fails_or_hangs_never_raises_into_the_render() -> None:
    # Arrange
    order_id = uuid4()
    broken = RedisProgressSink(_StreamRedis(fails=True), order_id=order_id)
    hung = RedisProgressSink(_StreamRedis(hangs=True), order_id=order_id, timeout_s=0.01)

    # Act / Assert — both return, neither raises
    await broken.emit(_event(order_id))
    await broken.end("delivered")
    await hung.emit(_event(order_id))


def test_an_entry_this_cannot_read_decodes_to_none_and_bytes_are_accepted() -> None:
    # Arrange
    event = _event(uuid4())

    # Act / Assert
    assert decode_entry({b"event": event.model_dump_json().encode()}) == event
    assert decode_entry({EVENT_FIELD: "{not json"}) is None
    assert decode_entry({END_FIELD: '{"reason": 7}'}) is None
    assert decode_entry({"something": "else"}) is None


def test_a_context_without_a_usable_redis_has_no_stream() -> None:
    # Arrange
    order_id = uuid4()

    # Act / Assert — ARQ's pool is there in production; a test's recording queue is not one
    assert stream_sink_for({}, order_id) is None
    assert stream_sink_for({"redis": object()}, order_id) is None
    assert isinstance(stream_sink_for({"redis": _StreamRedis()}, order_id), RedisProgressSink)


# ---------------------------------------------------------------------------
# FanoutSink
# ---------------------------------------------------------------------------
class _Recording:
    def __init__(self) -> None:
        self.events: list[ProgressEvent] = []

    async def emit(self, event: ProgressEvent) -> None:
        self.events.append(event)


class _Raising:
    async def emit(self, event: ProgressEvent) -> None:
        raise RuntimeError("this sink is broken")


async def test_fanout_reaches_every_sink_in_order_and_isolates_a_failing_one() -> None:
    # Arrange
    first, last = _Recording(), _Recording()
    fanout = FanoutSink(first, _Raising(), last)
    event = _event(uuid4())

    # Act
    await fanout.emit(event)

    # Assert
    assert first.events == [event]
    assert last.events == [event]


# ---------------------------------------------------------------------------
# The Telegram job fans out; the chat is unchanged
# ---------------------------------------------------------------------------
async def _telegram_run(
    order: Order, kit: Kit, bot: Bot, tmp_path: Path, **ctx_extra: Any
) -> dict[str, Any]:
    container = _Container(order=order, outcome=ok(_outcome(kit)), root=tmp_path)
    return await generate_and_deliver(
        _ctx(container, bot, **ctx_extra), str(order.id), CHAT_ID, MESSAGE_ID
    )


async def test_a_telegram_job_writes_the_stream_and_sends_the_chat_what_it_always_did(
    order: Order, kit: Kit, bot: Bot, session: RecordingSession, tmp_path: Path
) -> None:
    # Arrange — the same run twice: once as before streams existed, once with Redis
    without = await _telegram_run(order, kit, bot, tmp_path / "a")
    chat_without = [(type(call).__name__, getattr(call, "text", None)) for call in session.calls]
    session.calls.clear()
    redis = _StreamRedis()

    # A second order, because delivery remembers what it already sent for an order id
    second_id = uuid4()
    second_order = order.model_copy(update={"id": second_id})
    second_kit = kit.model_copy(update={"order_id": second_id})

    # Act
    with_stream = await _telegram_run(second_order, second_kit, bot, tmp_path / "b", redis=redis)

    # Assert
    chat_with = [(type(call).__name__, getattr(call, "text", None)) for call in session.calls]
    assert chat_with == chat_without
    assert with_stream["is_delivered"] is without["is_delivered"] is True
    entries = redis.decoded()
    assert [(e.stage, e.status) for e in entries if isinstance(e, ProgressEvent)] == [
        (PipelineStage.DELIVERING, ProgressStatus.STARTED),
        (PipelineStage.DELIVERING, ProgressStatus.SUCCEEDED),
    ]
    assert entries[-1] == ProgressEnd(reason="delivered")


async def test_a_redis_outage_costs_the_telegram_job_nothing(
    order: Order, kit: Kit, bot: Bot, session: RecordingSession, tmp_path: Path
) -> None:
    # Arrange
    redis = _StreamRedis(fails=True)

    # Act
    summary = await _telegram_run(order, kit, bot, tmp_path, redis=redis)

    # Assert
    assert summary["is_delivered"] is True
    assert session.named("SendAudio")
    assert redis.entries == []


async def test_a_library_job_reports_to_the_stream_and_ends_it(
    order: Order, kit: Kit, tmp_path: Path
) -> None:
    # Arrange
    container = _Container(order=order, outcome=ok(_outcome(kit)), root=tmp_path)
    redis = _StreamRedis()

    # Act
    summary = await deliver_to_library(
        {CONTAINER_CTX_KEY: container, "redis": redis}, str(order.id)
    )

    # Assert
    assert summary["is_delivered"] is True
    assert {name for name, _, _, _ in redis.entries} == {progress_stream_key(order.id)}
    assert redis.decoded()[-1] == ProgressEnd(reason="delivered")
