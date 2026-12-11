"""The cross-process wire: job payload, owner keys, render hash (NEW_YEAR_CARDS_SPEC §2.8–§2.10)."""

from __future__ import annotations

import hashlib
import json
from typing import Any
from uuid import uuid4

import pytest

from bayram.cards.catalogue import RENDERER_VERSION
from bayram.cards.wire import (
    ERASED_OWNER_KEY,
    ERASED_RENDER_HASH,
    NEWYEAR_CARD_JOB_NAME,
    RENDER_HASH_PATTERN,
    CardJobPayload,
    decode_job_payload,
    encode_job_payload,
    is_owner_key,
    job_id_for,
    owner_key_for_telegram,
    render_hash,
    telegram_user_id_from_owner_key,
)


def test_the_job_name_is_pinned() -> None:
    assert NEWYEAR_CARD_JOB_NAME == "render_newyear_card"


def test_the_payload_round_trips_through_json() -> None:
    payload = CardJobPayload(card_id=uuid4(), deliver_chat_id=42, progress_message_id=7)
    wire = encode_job_payload(payload)
    assert set(wire) == {"cardId", "deliverChatId", "progressMessageId"}
    assert decode_job_payload(json.loads(json.dumps(wire))) == payload
    web = CardJobPayload(card_id=uuid4(), deliver_chat_id=None, progress_message_id=None)
    assert decode_job_payload(encode_job_payload(web)) == web


def test_the_payload_carries_no_name() -> None:
    wire = encode_job_payload(CardJobPayload(uuid4(), 1, None))
    assert all(isinstance(v, str | int | type(None)) for v in wire.values())
    assert not {"recipient", "sender", "name"} & {k.lower() for k in wire}


@pytest.mark.parametrize(
    "raw",
    [
        None,
        [],
        {},
        {"cardId": "x", "deliverChatId": None, "progressMessageId": None},
        {"cardId": 5, "deliverChatId": None, "progressMessageId": None},
        {"cardId": str(uuid4()), "deliverChatId": True, "progressMessageId": None},
        {"cardId": str(uuid4()), "deliverChatId": "1", "progressMessageId": None},
        {"cardId": str(uuid4()), "deliverChatId": None},
        {"cardId": str(uuid4()), "deliverChatId": None, "progressMessageId": None, "x": 1},
    ],
)
def test_a_malformed_payload_decodes_to_none(raw: Any) -> None:
    assert decode_job_payload(raw) is None


def test_job_ids_are_unique_per_enqueue() -> None:
    card_id = uuid4()
    first, second = job_id_for(card_id), job_id_for(card_id)
    assert first != second
    assert first.startswith(f"nycard:{card_id}:")
    assert len(first.rsplit(":", 1)[1]) == 8


def test_owner_keys() -> None:
    assert owner_key_for_telegram(123) == "tg:123"
    assert telegram_user_id_from_owner_key("tg:123") == 123
    assert is_owner_key("tg:123")
    assert not is_owner_key(ERASED_OWNER_KEY)
    assert telegram_user_id_from_owner_key(ERASED_OWNER_KEY) is None
    for bad in ("tg:", "tg:abc", "vis:1", "tg:-1", "tg:01", 5):
        assert not is_owner_key(bad)


@pytest.mark.parametrize("bad", [0, -5])
def test_owner_key_for_a_non_positive_id_is_a_bug(bad: int) -> None:
    with pytest.raises(ValueError):
        owner_key_for_telegram(bad)


@pytest.mark.parametrize("bad", [True, "5", 5.0])
def test_owner_key_for_a_non_int_id_is_a_bug(bad: object) -> None:
    with pytest.raises(TypeError):
        owner_key_for_telegram(bad)  # type: ignore[arg-type]


def test_render_hash_is_the_spec_formula() -> None:
    got = render_hash(style_id="s07", locale="uz_latn", recipient="Gʻayrat aka", sender=None)
    expected = hashlib.sha256(f"{RENDERER_VERSION}|s07|uz_latn|Gʻayrat aka|".encode()).hexdigest()
    assert got == expected
    assert RENDER_HASH_PATTERN.fullmatch(got)
    assert got != render_hash(style_id="s07", locale="uz_latn", recipient="Gʻayrat aka", sender="A")
    assert got != render_hash(
        style_id="s07", locale="uz_latn", recipient="Gʻayrat aka", sender=None, renderer_version=1
    )


def test_the_erased_hash_matches_the_format() -> None:
    assert RENDER_HASH_PATTERN.fullmatch(ERASED_RENDER_HASH)
