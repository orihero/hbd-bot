"""What crosses a process boundary for New Year cards (NEW_YEAR_CARDS_SPEC §2.8, §2.9, §2.10).

* the arq job name and its payload, encoded and decoded in one place for both sides;
* the owner key (``tg:<telegram_user_id>``) and its helpers;
* the render hash and its strict format (§3.1 keeps the database CHECK to ``length()``).

**The payload carries no name.** arq payloads and results sit in Redis; the job reads the
names from the database row, which ``/forget`` can erase.

**Light module** (§2.1): stdlib and ``bayram.cards.catalogue`` only.
"""

from __future__ import annotations

import hashlib
import re
import uuid
from dataclasses import dataclass
from typing import Any, Final
from uuid import UUID

from bayram.cards.catalogue import RENDERER_VERSION

__all__ = [
    "ERASED_OWNER_KEY",
    "ERASED_RENDER_HASH",
    "NEWYEAR_CARD_JOB_ID_PREFIX",
    "NEWYEAR_CARD_JOB_NAME",
    "OWNER_KEY_PREFIX_TELEGRAM",
    "RENDER_HASH_PATTERN",
    "CardJobPayload",
    "decode_job_payload",
    "encode_job_payload",
    "is_owner_key",
    "job_id_for",
    "owner_key_for_telegram",
    "render_hash",
    "telegram_user_id_from_owner_key",
]

#: The arq function name, imported by the enqueuer and by the worker registration.
NEWYEAR_CARD_JOB_NAME: Final[str] = "render_newyear_card"
#: Job ids are ``nycard:<card_id>:<8 hex>``: unique per enqueue, because the database status,
#: not the job id, is the idempotency guard (§2.8).
NEWYEAR_CARD_JOB_ID_PREFIX: Final[str] = "nycard:"

OWNER_KEY_PREFIX_TELEGRAM: Final[str] = "tg:"
#: What ``/forget`` rewrites an erased row's owner to (§3.2): findable by no account.
ERASED_OWNER_KEY: Final[str] = "tg:0"
#: What ``/forget`` overwrites the dictionary-recoverable hash with (§2.9, §3.2).
ERASED_RENDER_HASH: Final[str] = "0" * 64

RENDER_HASH_PATTERN: Final = re.compile(r"^[0-9a-f]{64}$")
_OWNER_KEY_PATTERN: Final = re.compile(r"^tg:[1-9][0-9]{0,19}$")

_KEY_CARD_ID: Final[str] = "cardId"
_KEY_CHAT_ID: Final[str] = "deliverChatId"
_KEY_PROGRESS_ID: Final[str] = "progressMessageId"


# ---------------------------------------------------------------------------
# Owner keys
# ---------------------------------------------------------------------------
def owner_key_for_telegram(telegram_user_id: int) -> str:
    """``tg:<id>``: the one owner key in v1, shared by bot, website and Mini App (§2.10).

    A non-int id raises ``TypeError`` and a non-positive one ``ValueError``: both are a bug in
    the caller, never user input.
    """
    if isinstance(telegram_user_id, bool) or not isinstance(telegram_user_id, int):
        raise TypeError("a Telegram user id must be an int")
    if telegram_user_id <= 0:
        raise ValueError("a Telegram user id must be positive")
    return f"{OWNER_KEY_PREFIX_TELEGRAM}{telegram_user_id}"


def is_owner_key(value: object) -> bool:
    """True for a well-formed, live (not erased) owner key."""
    return isinstance(value, str) and _OWNER_KEY_PATTERN.fullmatch(value) is not None


def telegram_user_id_from_owner_key(owner_key: str) -> int | None:
    """The id inside a ``tg:`` key; ``None`` for anything else, including the erased key."""
    if not is_owner_key(owner_key):
        return None
    return int(owner_key.removeprefix(OWNER_KEY_PREFIX_TELEGRAM))


# ---------------------------------------------------------------------------
# The render hash (§2.9)
# ---------------------------------------------------------------------------
def render_hash(
    *,
    style_id: str,
    locale: str,
    recipient: str,
    sender: str | None,
    renderer_version: int = RENDERER_VERSION,
) -> str:
    """``sha256("{RENDERER_VERSION}|{style_id}|{locale}|{recipient}|{sender or ''}")``.

    Computed over the NORMALISED names (``text.clean_name``). The cache key per owner.
    """
    material = f"{renderer_version}|{style_id}|{locale}|{recipient}|{sender or ''}"
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# The job payload (§2.8)
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class CardJobPayload:
    card_id: UUID
    #: Bot: the private chat to deliver into. Web: ``None``, unless "send to my chat" (§5.6).
    deliver_chat_id: int | None
    progress_message_id: int | None


def encode_job_payload(payload: CardJobPayload) -> dict[str, Any]:
    """``{"cardId": str, "deliverChatId": int|None, "progressMessageId": int|None}``."""
    return {
        _KEY_CARD_ID: str(payload.card_id),
        _KEY_CHAT_ID: payload.deliver_chat_id,
        _KEY_PROGRESS_ID: payload.progress_message_id,
    }


def _optional_int(value: object) -> tuple[bool, int | None]:
    if value is None:
        return True, None
    if isinstance(value, bool) or not isinstance(value, int):
        return False, None
    return True, value


def decode_job_payload(raw: object) -> CardJobPayload | None:
    """The payload, or ``None`` when ``raw`` is not exactly the shape above. Never raises."""
    if not isinstance(raw, dict) or set(raw) != {_KEY_CARD_ID, _KEY_CHAT_ID, _KEY_PROGRESS_ID}:
        return None
    card_id_raw = raw[_KEY_CARD_ID]
    if not isinstance(card_id_raw, str):
        return None
    try:
        card_id = UUID(card_id_raw)
    except ValueError:
        return None
    chat_ok, chat_id = _optional_int(raw[_KEY_CHAT_ID])
    progress_ok, progress_id = _optional_int(raw[_KEY_PROGRESS_ID])
    if not (chat_ok and progress_ok):
        return None
    return CardJobPayload(card_id=card_id, deliver_chat_id=chat_id, progress_message_id=progress_id)


def job_id_for(card_id: UUID) -> str:
    """``nycard:<card_id>:<8 hex>``, fresh on every call."""
    return f"{NEWYEAR_CARD_JOB_ID_PREFIX}{card_id}:{uuid.uuid4().hex[:8]}"
