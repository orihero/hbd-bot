"""What crosses a process boundary for name videos (NEW_YEAR_NAME_VIDEO_SPEC §2.8, §2.9).

* the arq job name and its payload — **no name, no photo** (arq payloads sit in Redis);
* the shared-cache key and the light prediction of the engine's display spelling;
* the owner-key helpers, reused from ``bayram.cards.wire`` (one owner key across features).

**Light module** (§2.1): stdlib, ``bayram.contracts``, ``bayram.names``, ``bayram.cta.copy``
and ``bayram.cards.wire``. The engine package is fingerprinted from its FILES (located with
``importlib.util.find_spec``), never imported.
"""

from __future__ import annotations

import functools
import hashlib
import importlib.util
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final
from uuid import UUID

from bayram.cards.wire import (
    ERASED_OWNER_KEY,
    is_owner_key,
    owner_key_for_telegram,
    telegram_user_id_from_owner_key,
)
from bayram.contracts import Language, NameStrategy, is_ok
from bayram.cta.copy import CTA_REVISION, CtaPosition
from bayram.names.resolve import resolve_name

__all__ = [
    "CACHE_KEY_SCHEME",
    "ERASED_OWNER_KEY",
    "NAME_VIDEO_JOB_ID_PREFIX",
    "NAME_VIDEO_JOB_NAME",
    "PURCHASE_KEY_PREFIX",
    "VideoJobPayload",
    "cache_key",
    "decode_job_payload",
    "engine_fingerprint",
    "fingerprint_tree",
    "encode_job_payload",
    "engine_display",
    "is_owner_key",
    "job_id_for",
    "owner_key_for_telegram",
    "parse_purchase_key",
    "purchase_key",
    "telegram_user_id_from_owner_key",
]

#: The arq function name, imported by the enqueuer and by the worker registration.
NAME_VIDEO_JOB_NAME: Final[str] = "render_name_video"
#: ``nvideo:<video_id>:<8 hex>``: unique per enqueue; the row status is the idempotency guard.
NAME_VIDEO_JOB_ID_PREFIX: Final[str] = "nvideo:"
#: The namespace of a paid-extra purchase's idempotency key (NEW_YEAR_NAME_VIDEO_SPEC §10.1):
#: ``namevideo:{purchase_id}`` (the generic button) or ``namevideo:{purchase_id}:{rail}``. No bot
#: song key (``topup:``/``plan:``) and no web key (``web:``) starts with it.
PURCHASE_KEY_PREFIX: Final[str] = "namevideo"
_RAIL_SUFFIX_CHARS: Final[frozenset[str]] = frozenset("abcdefghijklmnopqrstuvwxyz0123456789_")
#: The first field of the cache-key material; bump to invalidate every shared video at once.
CACHE_KEY_SCHEME: Final[str] = "nv1"

_KEY_VIDEO_ID: Final[str] = "videoId"
_KEY_CHAT_ID: Final[str] = "deliverChatId"
_KEY_PROGRESS_ID: Final[str] = "progressMessageId"


def engine_display(text: str) -> str | None:
    """The spelling the engine will draw for ``text`` (§2.2 fact 7), or ``None`` when the
    engine's own name rules would refuse it.

    The engine's ``prepare_name`` runs exactly this ``resolve_name`` call and draws
    ``.value.display`` (which title-cases: ``aziza`` → ``Aziza``). Predicting it in light code
    makes ``aziza`` and ``Aziza`` one cache entry and keeps the caption equal to the video.
    The engine's extra checks (font coverage, per-template fit) still run only in the child.
    Never raises.
    """
    try:
        result = resolve_name(
            text, candidate_order=(NameStrategy.CANONICAL,), ui_language=Language.UZ_LATN
        )
    except Exception:  # a name rule bug must answer "refuse", never crash a request
        return None
    if not is_ok(result):
        return None
    display = result.value.display
    return display if isinstance(display, str) and display else None


#: The engine package, located WITHOUT importing it (light code never loads cv2/PIL/the engine).
_ENGINE_PACKAGE: Final[str] = "bayram.newyear"
_SKIPPED_PARTS: Final[frozenset[str]] = frozenset({"__pycache__"})


def fingerprint_tree(root: Path) -> str:
    """sha256 hex over every file under ``root`` (relative path + bytes, sorted), skipping
    ``__pycache__`` and ``*.pyc``. Any change to a template, the TTS module, the mixer or a font
    changes it. Raises ``OSError`` on an unreadable tree (the caller decides)."""
    digest = hashlib.sha256()
    files = sorted(
        path
        for path in root.rglob("*")
        if path.is_file()
        and path.suffix != ".pyc"
        and not _SKIPPED_PARTS.intersection(path.relative_to(root).parts)
    )
    for path in files:
        relative = path.relative_to(root).as_posix().encode("utf-8")
        digest.update(len(relative).to_bytes(4, "big"))
        digest.update(relative)
        data = path.read_bytes()
        digest.update(len(data).to_bytes(8, "big"))
        digest.update(data)
    return digest.hexdigest()


@functools.cache
def engine_fingerprint() -> str:
    """The installed engine's :func:`fingerprint_tree`, first 16 hex; ``"none"`` without one.

    In the cache-key material (§2.9) because ``Template.version`` alone does not move when the
    engine's output does (feat/new-year changed loudness, a line and the Uzbek voice while every
    template stayed ``v1``): a shared video rendered by another engine build is never served.
    The bot, the webapi and the worker run one wheel, so they agree. Cached per process.
    """
    try:
        spec = importlib.util.find_spec(_ENGINE_PACKAGE)
        locations = None if spec is None else spec.submodule_search_locations
        if not locations:
            return "none"
        return fingerprint_tree(Path(next(iter(locations))))[:16]
    except (ImportError, OSError, ValueError):
        return "none"


def cache_key(
    template_id: str, version: str, lang: str, cta_position: CtaPosition, display: str
) -> str:
    """``sha256("nv1|{id}|{version}|{lang}|cta{CTA_REVISION}-{position}|e{engine}|{display}")``.

    ``display`` is the :func:`engine_display` prediction. The CTA revision and position are in
    the material, so a changed band never serves an old band from the shared cache (§2.6); the
    :func:`engine_fingerprint` is too, so a changed engine never serves an old render (§2.9).
    **A dictionary-recoverable hash of the name: never log it.**
    """
    material = (
        f"{CACHE_KEY_SCHEME}|{template_id}|{version}|{lang}|"
        f"cta{CTA_REVISION}-{cta_position}|e{engine_fingerprint()}|{display}"
    )
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class VideoJobPayload:
    video_id: UUID
    #: Bot: the private chat to deliver into. Web: ``None``, unless "send to my chat".
    deliver_chat_id: int | None
    progress_message_id: int | None


def encode_job_payload(payload: VideoJobPayload) -> dict[str, Any]:
    """``{"videoId": str, "deliverChatId": int|None, "progressMessageId": int|None}``."""
    return {
        _KEY_VIDEO_ID: str(payload.video_id),
        _KEY_CHAT_ID: payload.deliver_chat_id,
        _KEY_PROGRESS_ID: payload.progress_message_id,
    }


def _optional_int(value: object) -> tuple[bool, int | None]:
    if value is None:
        return True, None
    if isinstance(value, bool) or not isinstance(value, int):
        return False, None
    return True, value


def decode_job_payload(raw: object) -> VideoJobPayload | None:
    """The payload, or ``None`` when ``raw`` is not exactly the shape above. Never raises."""
    if not isinstance(raw, dict) or set(raw) != {_KEY_VIDEO_ID, _KEY_CHAT_ID, _KEY_PROGRESS_ID}:
        return None
    video_id_raw = raw[_KEY_VIDEO_ID]
    if not isinstance(video_id_raw, str):
        return None
    try:
        video_id = UUID(video_id_raw)
    except ValueError:
        return None
    chat_ok, chat_id = _optional_int(raw[_KEY_CHAT_ID])
    progress_ok, progress_id = _optional_int(raw[_KEY_PROGRESS_ID])
    if not (chat_ok and progress_ok):
        return None
    return VideoJobPayload(
        video_id=video_id, deliver_chat_id=chat_id, progress_message_id=progress_id
    )


def job_id_for(video_id: UUID) -> str:
    """``nvideo:<video_id>:<8 hex>``, fresh on every call."""
    return f"{NAME_VIDEO_JOB_ID_PREFIX}{video_id}:{uuid.uuid4().hex[:8]}"


def purchase_key(purchase_id: UUID, rail: str | None = None) -> str:
    """The idempotency key a paid-extra purchase opens its intent under (§10.1).

    One purchase is one key per rail: a double tap, a redelivered update or a retried web press
    re-opens the SAME intent; a second rail gets its own intent, and a second payment of one
    purchase is settled as a credit rather than lost (§10.2).
    """
    if rail is None:
        return f"{PURCHASE_KEY_PREFIX}:{purchase_id}"
    if not rail or len(rail) > 16 or not set(rail) <= _RAIL_SUFFIX_CHARS:
        raise ValueError("a rail name is a short lowercase token")
    return f"{PURCHASE_KEY_PREFIX}:{purchase_id}:{rail}"


def parse_purchase_key(key: str) -> UUID | None:
    """The purchase id inside a key :func:`purchase_key` minted, or ``None`` for any other key."""
    parts = key.split(":")
    if len(parts) not in (2, 3) or parts[0] != PURCHASE_KEY_PREFIX:
        return None
    if len(parts) == 3 and (not parts[2] or not set(parts[2]) <= _RAIL_SUFFIX_CHARS):
        return None
    try:
        return UUID(parts[1])
    except ValueError:
        return None
