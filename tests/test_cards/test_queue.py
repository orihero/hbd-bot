"""``ArqCardQueue`` (NEW_YEAR_CARDS_SPEC §2.8 "Queue port")."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

from bayram.cards.ports import CardQueue
from bayram.cards.queue import ArqCardQueue, CardQueueUnavailableError
from bayram.cards.wire import NEWYEAR_CARD_JOB_NAME, decode_job_payload
from bayram.contracts import is_err, is_ok


class _Redis:
    def __init__(self, *, fail: bool = False) -> None:
        self.calls: list[tuple[str, tuple[Any, ...], str | None]] = []
        self.fail = fail

    async def enqueue_job(self, function: str, *args: Any, _job_id: str | None = None) -> Any:
        if self.fail:
            raise ConnectionError("redis is down")
        self.calls.append((function, args, _job_id))
        return object()


async def test_enqueue_sends_the_job_name_the_payload_and_a_fresh_id() -> None:
    redis = _Redis()
    queue = ArqCardQueue(redis)
    card_id = uuid4()

    first = await queue.enqueue(card_id, 42, 7)
    second = await queue.enqueue(card_id, None, None)

    assert is_ok(first) and is_ok(second)
    (name, args, job_id), (_, args2, job_id2) = redis.calls
    assert name == NEWYEAR_CARD_JOB_NAME
    assert len(args) == 1
    decoded = decode_job_payload(args[0])
    assert decoded is not None
    assert (decoded.card_id, decoded.deliver_chat_id, decoded.progress_message_id) == (
        card_id,
        42,
        7,
    )
    assert args2[0]["deliverChatId"] is None
    assert job_id is not None and job_id2 is not None
    assert job_id != job_id2
    assert job_id.startswith(f"nycard:{card_id}:")


async def test_a_redis_fault_is_an_err_never_an_exception() -> None:
    result = await ArqCardQueue(_Redis(fail=True)).enqueue(uuid4(), None, None)
    assert is_err(result)
    assert isinstance(result.error, CardQueueUnavailableError)
    assert result.error.is_retryable


def test_it_satisfies_the_port() -> None:
    assert isinstance(ArqCardQueue(_Redis()), CardQueue)
