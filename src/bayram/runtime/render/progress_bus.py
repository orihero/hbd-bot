"""Progress on a Redis stream, so a page that is not a Telegram chat can watch a render.

WEB_AND_MINI_APP_BUILD_PLAN §4.3 item 2. The pipeline already reports through a
:class:`~bayram.pipeline.events.ProgressSink`; this module adds two:

* :class:`RedisProgressSink` appends every event to ``bayram:progress:{order_id}``, a Redis
  **stream** (not pub/sub). An SSE client that reconnects sends ``Last-Event-ID`` — the stream
  entry id — and is replayed what it missed; a subscriber that arrives late reads the run so
  far. The stream is trimmed to roughly :data:`STREAM_MAXLEN` entries and expires
  :data:`STREAM_TTL_S` after its last write, so a finished render leaves nothing behind for
  long and a long one cannot grow it without bound.
* :class:`FanoutSink` hands one event to several sinks in order and isolates them: a sink that
  raises is logged and the next one still runs. The bot's render job fans out to its Telegram
  sink FIRST and the stream second, so the chat sees exactly what it saw before.

The run's END is written too (:meth:`RedisProgressSink.end`), as a separate entry type, because
the pipeline emits no event for a cancelled run or for "the kit is in your library now" — and a
page waiting on a stream has to be told to stop waiting.

Stream entries have one field per entry: ``event`` (a :class:`ProgressEvent` as JSON) or
``end`` (a JSON object with ``reason``, ``final`` and, on a failure, ``user_message_key``).
:func:`decode_entry` reads either back.

An end is not always the end. ``timed_out`` is the queue cancelling the job, and arq runs a
cancelled job again: that entry is written with ``final: false``, the replay then appends new
``event`` entries after it, and a reader must keep waiting until it sees an end with
``final: true``.

**No aiogram, no FastAPI.** The worker writes the stream and the web process reads it. The
wire format — key, fields, :class:`ProgressEnd` — lives in the leaf ``bayram.progress_stream``
so the web API can read it without loading this package; every name is re-exported here.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Mapping, Sequence
from typing import Any, Final, Protocol
from uuid import UUID

from bayram.contracts import Order
from bayram.errors import DeliveryError
from bayram.logging import get_logger
from bayram.pipeline.events import ProgressEvent, ProgressReporter, ProgressSink
from bayram.pipeline.outcome import PipelineOutcome
from bayram.progress_stream import (
    END_FIELD,
    EVENT_FIELD,
    NON_FINAL_END_REASONS,
    STREAM_MAXLEN,
    STREAM_TTL_S,
    ProgressEnd,
    decode_end,
    progress_stream_key,
)
from bayram.runtime.render.core import Deliverer, EndReason

__all__ = [
    "EVENT_FIELD",
    "END_FIELD",
    "NON_FINAL_END_REASONS",
    "STREAM_MAXLEN",
    "STREAM_TTL_S",
    "FanoutSink",
    "ProgressEnd",
    "ProgressStreamClient",
    "REDIS_CTX_KEY",
    "RedisProgressSink",
    "StreamEndingDeliverer",
    "decode_entry",
    "progress_stream_key",
    "stream_sink_for",
]

_LOG = get_logger(__name__)

#: How long one write may take before it is abandoned. Progress is decoration: a Redis that
#: hangs must not hold up a paid render.
WRITE_TIMEOUT_S: Final[float] = 2.0

#: Where ARQ puts its Redis connection in every job context.
REDIS_CTX_KEY: Final[str] = "redis"


class ProgressStreamClient(Protocol):
    """The two Redis commands the sink uses. ``redis.asyncio.Redis`` and ``ArqRedis`` fit."""

    async def xadd(
        self,
        name: str,
        fields: dict[str, str],
        *,
        maxlen: int | None = ...,
        approximate: bool = ...,
    ) -> Any: ...

    async def expire(self, name: str, time: int) -> Any: ...


class RedisProgressSink:
    """Appends one order's progress to its Redis stream. A ``ProgressSink``.

    Never raises from :meth:`emit` or :meth:`end`: a failed write is a warning, because the
    render it describes is worth more than the frame.
    """

    def __init__(
        self,
        redis: ProgressStreamClient,
        *,
        order_id: UUID,
        maxlen: int = STREAM_MAXLEN,
        ttl_s: int = STREAM_TTL_S,
        timeout_s: float = WRITE_TIMEOUT_S,
    ) -> None:
        self._redis = redis
        self._order_id = order_id
        self._key = progress_stream_key(order_id)
        self._maxlen = maxlen
        self._ttl_s = ttl_s
        self._timeout_s = timeout_s

    @property
    def key(self) -> str:
        return self._key

    async def emit(self, event: ProgressEvent) -> None:
        await self._append(EVENT_FIELD, event.model_dump_json())

    async def end(self, reason: str, *, user_message_key: str | None = None) -> None:
        """Write the run's end, so a page waiting on the stream stops waiting."""
        body: dict[str, str | bool] = {
            "reason": reason,
            "final": reason not in NON_FINAL_END_REASONS,
        }
        if user_message_key is not None:
            body["user_message_key"] = user_message_key
        await self._append(END_FIELD, json.dumps(body, separators=(",", ":")))

    async def _append(self, field: str, value: str) -> None:
        try:
            async with asyncio.timeout(self._timeout_s):
                await self._redis.xadd(
                    self._key, {field: value}, maxlen=self._maxlen, approximate=True
                )
                await self._redis.expire(self._key, self._ttl_s)
        except Exception as exc:
            _LOG.warning(
                "a progress entry could not be written to the stream",
                extra={"order_id": str(self._order_id), "field": field, "failure": repr(exc)},
            )


class FanoutSink:
    """Hands each event to every sink, in order. A ``ProgressSink``.

    One sink's failure never stops the next: each ``emit`` is isolated and logged, so a stream
    write that fails cannot cost the chat its frame, nor the other way round.
    """

    def __init__(self, *sinks: ProgressSink) -> None:
        self._sinks: tuple[ProgressSink, ...] = sinks

    @property
    def sinks(self) -> Sequence[ProgressSink]:
        return self._sinks

    async def emit(self, event: ProgressEvent) -> None:
        for sink in self._sinks:
            try:
                await sink.emit(event)
            except Exception as exc:
                _LOG.warning(
                    "a progress sink rejected an event",
                    extra={
                        "order_id": str(event.order_id),
                        "stage": event.stage.value,
                        "status": event.status.value,
                        "sink": type(sink).__name__,
                        "failure": repr(exc),
                    },
                )


def stream_sink_for(ctx: Mapping[str, Any], order_id: UUID) -> RedisProgressSink | None:
    """The order's stream sink, from the job's Redis connection; ``None`` without one.

    ARQ always puts ``ctx["redis"]`` there. A context without it (a unit test, an in-process
    run) simply has no stream, and the job behaves exactly as it did before streams existed.
    """
    redis = ctx.get(REDIS_CTX_KEY)
    if redis is None or not (hasattr(redis, "xadd") and hasattr(redis, "expire")):
        return None
    return RedisProgressSink(redis, order_id=order_id)


class StreamEndingDeliverer:
    """Wraps a ``Deliverer`` so the run's end is written to the progress stream as well.

    Delegates every call unchanged and in the same order; only after the inner ``finish``
    has run does it append the end entry, carrying the failure's locale key if the inner
    deliverer was asked to explain one. Never raises beyond what the inner deliverer raises.
    """

    def __init__(self, inner: Deliverer, stream: RedisProgressSink) -> None:
        self._inner = inner
        self._stream = stream
        self._failure_key: str | None = None

    @property
    def log_context(self) -> Mapping[str, object]:
        return self._inner.log_context

    async def deliver(
        self, order: Order, outcome: PipelineOutcome, *, reporter: ProgressReporter
    ) -> bool:
        delivered = await self._inner.deliver(order, outcome, reporter=reporter)
        if not delivered and self._failure_key is None:
            # Both deliverers explain a failed hand-over themselves rather than through
            # ``explain_failure``; the sentence they send is always this one (a Telegram
            # ``DeliveryError``'s default, and the library's "made, but not kept").
            self._failure_key = DeliveryError.default_user_message_key
        return delivered

    async def explain_failure(self, order: Order, *, key: str) -> None:
        self._failure_key = key
        await self._inner.explain_failure(order, key=key)

    async def finish(self, order: Order, *, reason: EndReason) -> None:
        await self._inner.finish(order, reason=reason)
        await self._stream.end(reason, user_message_key=self._failure_key)


def decode_entry(
    fields: Mapping[str, str] | Mapping[bytes, bytes],
) -> ProgressEvent | ProgressEnd | None:
    """One stream entry back as what was written, or ``None`` for an entry this cannot read.

    Accepts bytes or str keys and values, because a Redis client may or may not decode.
    """
    decoded: dict[str, str] = {
        (k.decode() if isinstance(k, bytes) else k): (v.decode() if isinstance(v, bytes) else v)
        for k, v in fields.items()
    }
    try:
        if EVENT_FIELD in decoded:
            return ProgressEvent.model_validate_json(decoded[EVENT_FIELD])
        if END_FIELD in decoded:
            return decode_end(decoded[END_FIELD])
    except ValueError:
        return None
    return None
