"""``write_web_lyrics``: the worker writes one lyric for a web brief and never raises.

WEB_AND_MINI_APP_BUILD_PLAN §10, go-live item 1. A fake LLM throughout — no vendor is called.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel

from bayram.app.lyrics.queued import (
    WEB_LYRICS_JOB_NAME,
    QueuedLyricWriter,
    decode_outcome,
    encode_brief,
)
from bayram.config import Settings
from bayram.contracts import LlmRequest, Ok, Result, UsageTask, err
from bayram.errors import ErrorCode, ProviderUnavailableError
from bayram.providers.llm.fake import FakeLlmProvider
from bayram.runtime.container import AppContainer, build_container
from bayram.runtime.jobs import build_kit_worker_settings
from bayram.runtime.lyric_job import web_lyrics_job_timeout_s, write_web_lyrics
from bayram.usage import UsageContext, current_usage_context
from tests.conftest import make_brief, make_lyrics


class _RecordingLlm:
    """The fake LLM, recording the usage scope each call ran under; can be made to fail."""

    name = "recording-fake"

    def __init__(self) -> None:
        self._inner = FakeLlmProvider()
        self.contexts: list[UsageContext] = []
        self.failure: ProviderUnavailableError | None = None
        self.raises: Exception | None = None

    async def generate_json[M: BaseModel](
        self, request: LlmRequest, response_model: type[M], *, timeout_s: float
    ) -> Result[M]:
        self.contexts.append(current_usage_context())
        if self.raises is not None:
            raise self.raises
        if self.failure is not None:
            return err(self.failure)
        return await self._inner.generate_json(request, response_model, timeout_s=timeout_s)

    async def health(self) -> Any:
        return await self._inner.health()


@pytest.fixture
async def worker(settings: Settings, tmp_path: Path) -> AsyncIterator[tuple[AppContainer, Any]]:
    offline = Settings(
        _env_file=None,
        **{
            **settings.model_dump(),
            "use_fake_providers": True,
            "database_url": f"sqlite+aiosqlite:///{tmp_path / 'lyric-job.db'}",
        },
    )
    built = await build_container(offline, data_root=tmp_path)
    llm = _RecordingLlm()
    assert built.providers is not None
    container = replace(built, providers=replace(built.providers, llm=llm))
    try:
        yield container, llm
    finally:
        await built.aclose()


async def test_the_job_writes_a_lyric_under_the_preview_usage_scope(
    worker: tuple[AppContainer, _RecordingLlm],
) -> None:
    container, llm = worker

    answer = await write_web_lyrics({"container": container}, encode_brief(make_brief()))

    decoded = decode_outcome(answer)
    assert isinstance(decoded, Ok), answer
    assert decoded.value.sections
    assert llm.contexts and all(c.task is UsageTask.LYRICS_PREVIEW for c in llm.contexts)
    assert all(c.order_id is None for c in llm.contexts)


async def test_a_vendor_failure_comes_back_as_its_code(
    worker: tuple[AppContainer, _RecordingLlm],
) -> None:
    container, llm = worker
    llm.failure = ProviderUnavailableError("vendor 503", provider="x")

    answer = await write_web_lyrics({"container": container}, encode_brief(make_brief()))

    assert answer["ok"] is False
    assert answer["error"]["code"] == str(ErrorCode.UPSTREAM_5XX)


async def test_a_writer_that_raises_does_not_raise_out_of_the_job(
    worker: tuple[AppContainer, _RecordingLlm],
) -> None:
    container, llm = worker
    llm.raises = RuntimeError("boom")

    answer = await write_web_lyrics({"container": container}, encode_brief(make_brief()))

    assert answer["ok"] is False


@pytest.mark.parametrize(
    "payload",
    [
        {"occasion": "nonsense"},
        encode_brief(make_brief(recipient=None)),
        encode_brief(make_brief(approved_lyrics=make_lyrics())),
    ],
)
async def test_a_brief_the_writer_must_not_see_spends_nothing(
    worker: tuple[AppContainer, _RecordingLlm], payload: Any
) -> None:
    container, llm = worker

    answer = await write_web_lyrics({"container": container}, payload)

    assert answer["ok"] is False
    assert answer["error"]["code"] == str(ErrorCode.INVALID_INPUT)
    assert llm.contexts == []


async def test_a_worker_with_no_container_answers_rather_than_raises() -> None:
    answer = await write_web_lyrics({}, encode_brief(make_brief()))

    assert answer["ok"] is False
    assert answer["error"]["code"] == str(ErrorCode.CONFIG_INVALID)


async def test_the_web_writer_and_the_job_agree_end_to_end(
    worker: tuple[AppContainer, _RecordingLlm],
) -> None:
    # The queued writer's enqueue runs the real job in process: the wire format both ways.
    container, _ = worker

    class _InlineJob:
        def __init__(self, job_id: str, answer: Any) -> None:
            self.job_id, self._answer = job_id, answer

        async def result(self, *, poll_delay: float = 0.5) -> Any:
            return self._answer

    class _InlineQueue:
        async def enqueue_job(
            self,
            function: str,
            *args: Any,
            _job_id: str | None = None,
            _expires: float | None = None,
        ) -> _InlineJob:
            assert function == WEB_LYRICS_JOB_NAME
            assert _job_id is not None
            return _InlineJob(_job_id, await write_web_lyrics({"container": container}, *args))

        async def delete(self, *names: str) -> int:
            return len(names)

    result = await QueuedLyricWriter(_InlineQueue(), wait_s=5.0).write_lyrics(make_brief())

    assert isinstance(result, Ok)
    assert result.value.sections


def test_the_job_is_registered_once_with_no_retry_and_a_short_kept_result(
    settings: Settings,
) -> None:
    async def dependencies() -> dict[str, Any]:
        return {}

    worker_settings = build_kit_worker_settings(settings=settings, build_dependencies=dependencies)
    [entry] = [
        fn for fn in worker_settings.functions if getattr(fn, "name", "") == "write_web_lyrics"
    ]

    assert entry.max_tries == 1
    assert entry.timeout_s == web_lyrics_job_timeout_s(settings)
    assert entry.timeout_s < settings.queue_job_timeout_s
    assert 0 < (entry.keep_result_s or 0) <= 300
