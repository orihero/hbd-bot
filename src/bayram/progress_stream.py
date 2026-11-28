"""The progress stream's wire format: its key, its two entry types, and a reader for each.

WEB_AND_MINI_APP_BUILD_PLAN §4.3 item 2. The worker writes an order's progress to a Redis
stream (``bayram.runtime.render.progress_bus``) and the web API replays it over SSE
(``bayram.webapi.routers.orders``). The web API may load neither ``bayram.runtime`` nor
``bayram.pipeline`` (its import-boundary test), so everything both sides must agree on lives
here, in a leaf that imports nothing from ``bayram``:

* the key, ``bayram:progress:{order_id}``, and its trim and expiry;
* the two fields an entry can carry — ``event`` (a ``pipeline.events.ProgressEvent`` as JSON)
  or ``end`` (``{"reason", "final"[, "user_message_key"]}``);
* :class:`ProgressEnd`, and :func:`read_raw_entry`, which decodes either entry WITHOUT the
  pipeline's model: an event comes back as its JSON object, for the reader to project.

``progress_bus`` re-exports every name it used to define, so its importers are unchanged.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Final
from uuid import UUID

__all__ = [
    "END_FIELD",
    "EVENT_FIELD",
    "NON_FINAL_END_REASONS",
    "STREAM_MAXLEN",
    "STREAM_TTL_S",
    "ProgressEnd",
    "RawProgressEvent",
    "decode_end",
    "progress_stream_key",
    "read_raw_entry",
]

#: Roughly how many entries a stream keeps. A run emits two frames for each of about eleven
#: stages plus retries, so fifty holds a whole run with room for a few retried stages; trimming
#: is approximate (``MAXLEN ~``), which lets Redis trim whole macro-nodes cheaply.
STREAM_MAXLEN: Final[int] = 50

#: Seconds a stream lives after its last write. Long enough for a buyer to reopen the page
#: after the song lands; short enough that progress is not an archive of anything.
STREAM_TTL_S: Final[int] = 3_600

#: The one field an event entry carries.
EVENT_FIELD: Final[str] = "event"

#: The one field an end entry carries.
END_FIELD: Final[str] = "end"

_KEY_PREFIX: Final[str] = "bayram:progress:"

#: End reasons after which the run carries on in a fresh attempt (see ``core.run_order``).
NON_FINAL_END_REASONS: Final[frozenset[str]] = frozenset({"timed_out"})


def progress_stream_key(order_id: UUID) -> str:
    """The stream an order's progress is written to. One stream per order."""
    return f"{_KEY_PREFIX}{order_id}"


@dataclass(frozen=True, slots=True)
class ProgressEnd:
    """How a run ended, as written to the stream. ``reason`` is ``core.EndReason``.

    ``final`` is ``False`` only for ``timed_out``: arq re-runs a cancelled job, so a reader
    that sees a non-final end keeps waiting for the replay's events and its own end.
    """

    reason: str
    user_message_key: str | None = None
    final: bool = True


@dataclass(frozen=True, slots=True)
class RawProgressEvent:
    """An ``event`` entry, decoded as JSON but not validated against the pipeline's model."""

    body: Mapping[str, Any]


def _as_text(fields: Mapping[str, str] | Mapping[bytes, bytes]) -> dict[str, str]:
    return {
        (k.decode() if isinstance(k, bytes) else k): (v.decode() if isinstance(v, bytes) else v)
        for k, v in fields.items()
    }


def decode_end(raw: str) -> ProgressEnd | None:
    """An ``end`` entry's value back as a :class:`ProgressEnd`, or ``None`` if unreadable."""
    try:
        body = json.loads(raw)
    except ValueError:
        return None
    if not isinstance(body, dict):
        return None
    reason = body.get("reason")
    key = body.get("user_message_key")
    final = body.get("final")
    if not isinstance(reason, str):
        return None
    if not isinstance(key, str):
        key = None
    if not isinstance(final, bool):
        final = reason not in NON_FINAL_END_REASONS
    return ProgressEnd(reason=reason, user_message_key=key, final=final)


def read_raw_entry(
    fields: Mapping[str, str] | Mapping[bytes, bytes],
) -> RawProgressEvent | ProgressEnd | None:
    """One stream entry, without the pipeline's model. ``None`` for an unreadable entry."""
    decoded = _as_text(fields)
    if EVENT_FIELD in decoded:
        try:
            body = json.loads(decoded[EVENT_FIELD])
        except ValueError:
            return None
        return RawProgressEvent(body) if isinstance(body, dict) else None
    if END_FIELD in decoded:
        return decode_end(decoded[END_FIELD])
    return None
