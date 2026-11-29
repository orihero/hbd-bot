"""``POST /api/drafts/{id}/lyrics``: FAIL_CLOSED, the Redis limiter per caller + IP, Turnstile.

WEB_AND_MINI_APP_BUILD_PLAN §2 and §4.1 R1 item 4; WEB_AND_MINI_APP_PLAN §7.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta
from typing import Any

import pytest
import sqlalchemy as sa

from bayram.app.lyrics.queued import LyricQueueUnavailableError, QueuedLyricWriter
from bayram.db.models import LyricBudgetRow
from bayram.errors import ProviderUnavailableError
from bayram.webapi.container import build_webapi_container
from bayram.webapi.identity import CSRF_HEADER
from bayram.webapi.routers import lyrics as lyrics_router
from bayram.webapi.turnstile import TurnstileOutcome
from tests.test_webapi.conftest import Wizard, sign_in, use_container

_COMPLETE: dict[str, Any] = {
    "occasion": "birthday",
    "genre": "pop",
    "vocalGender": "female",
    "recipientName": "Gulnora",
    "note": "She loves tea",
    "outputLanguage": "uz_latn",
}


async def _draft(wizard: Wizard, headers: dict[str, str] | None = None, **answers: Any) -> str:
    response = await wizard.client.post(
        "/api/drafts", json=answers or _COMPLETE, headers=headers or {}
    )
    assert response.status_code == 201, response.text
    draft_id: str = response.json()["id"]
    return draft_id


async def _write(
    wizard: Wizard,
    draft_id: str,
    *,
    version: int | None = None,
    token: str | None = "widget-token",
    headers: dict[str, str] | None = None,
) -> Any:
    if version is None:
        version = (await wizard.client.get(f"/api/drafts/{draft_id}")).json()["version"]
    body: dict[str, Any] = {"version": version}
    if token is not None:
        body["turnstileToken"] = token
    return await wizard.client.post(
        f"/api/drafts/{draft_id}/lyrics", json=body, headers=headers or {}
    )


async def test_a_guest_writes_a_lyric_after_the_bot_check(wizard: Wizard) -> None:
    draft_id = await _draft(wizard)

    response = await _write(wizard, draft_id, version=1)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["step"] == "lyrics"
    assert body["lyrics"]["sections"]
    assert body["lyricWritesLeft"] == 4
    # Two saves: the per-draft charge before the writer is called, then the lyric.
    assert body["version"] == 3
    assert wizard.turnstile.tokens == ["widget-token"]
    assert len(wizard.writer.calls) == 1
    assert wizard.writer.calls[0].approved_lyrics is None


async def test_the_written_lyric_can_be_approved_onto_confirm(wizard: Wizard) -> None:
    draft_id = await _draft(wizard)
    written = (await _write(wizard, draft_id, version=1)).json()

    response = await wizard.client.patch(
        f"/api/drafts/{draft_id}", json={"version": written["version"], "step": "confirm"}
    )

    assert response.json()["step"] == "confirm"
    assert response.json()["isComplete"] is True


async def test_a_guest_without_a_token_is_refused_before_any_spend(wizard: Wizard) -> None:
    draft_id = await _draft(wizard)

    response = await _write(wizard, draft_id, token=None)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "turnstile_failed"
    assert wizard.writer.calls == []
    assert wizard.counters.counts == {}


async def test_a_rejected_token_is_refused(wizard: Wizard) -> None:
    wizard.turnstile.outcome = TurnstileOutcome.FAILED
    draft_id = await _draft(wizard)

    response = await _write(wizard, draft_id)

    assert response.status_code == 403
    assert wizard.writer.calls == []


async def test_turnstile_unreachable_refuses_closed(wizard: Wizard) -> None:
    wizard.turnstile.outcome = TurnstileOutcome.UNAVAILABLE
    draft_id = await _draft(wizard)

    response = await _write(wizard, draft_id)

    assert response.status_code == 503
    assert response.json()["error"]["details"]["reason"] == "turnstile_unavailable"
    assert wizard.writer.calls == []


async def test_no_turnstile_configured_refuses_every_guest(wizard: Wizard) -> None:
    use_container(wizard, replace(wizard.container, turnstile=None))
    draft_id = await _draft(wizard)

    response = await _write(wizard, draft_id)

    assert response.status_code == 503
    assert wizard.writer.calls == []


async def test_no_writer_wired_is_unavailable_and_spends_no_token(wizard: Wizard) -> None:
    use_container(wizard, replace(wizard.container, lyric_writer=None))
    draft_id = await _draft(wizard)

    response = await _write(wizard, draft_id)

    assert response.status_code == 503
    assert response.json()["error"]["details"]["reason"] == "lyrics_unavailable"
    assert wizard.turnstile.tokens == []


async def test_redis_down_refuses_closed(wizard: Wizard) -> None:
    wizard.counters.is_down = True
    draft_id = await _draft(wizard)

    response = await _write(wizard, draft_id)

    assert response.status_code == 503
    assert response.json()["error"]["details"]["reason"] == "limiter_unavailable"
    assert wizard.writer.calls == []


async def test_the_per_caller_burst_ceiling_answers_429_with_retry_after(wizard: Wizard) -> None:
    draft_id = await _draft(wizard)
    for _ in range(4):
        assert (await _write(wizard, draft_id)).status_code == 200

    refused = await _write(wizard, draft_id)

    assert refused.status_code == 429
    assert refused.json()["error"]["code"] == "rate_limited"
    assert 1 <= int(refused.headers["retry-after"]) <= 60
    assert len(wizard.writer.calls) == 4


async def test_the_per_draft_cap_holds_after_the_burst_window(wizard: Wizard) -> None:
    draft_id = await _draft(wizard)
    for _ in range(4):
        assert (await _write(wizard, draft_id)).status_code == 200
    wizard.clock.now += timedelta(minutes=1)
    assert (await _write(wizard, draft_id)).status_code == 200

    capped = await _write(wizard, draft_id)

    assert capped.status_code == 429
    assert capped.json()["error"]["code"] == "lyric_cap_reached"
    assert len(wizard.writer.calls) == 5


async def test_the_per_ip_ceiling_binds_many_visitor_cookies(wizard: Wizard) -> None:
    # Arrange — the per-IP minute bucket is already full from other cookies on this address.
    draft_id = await _draft(wizard)
    index = int(wizard.clock.now.timestamp()) // 60
    wizard.counters.counts[f"bayram:webapi:limit:lyrics-ip-min:ip:127.0.0.1:{index}"] = 20

    response = await _write(wizard, draft_id)

    assert response.status_code == 429
    assert wizard.writer.calls == []


async def test_an_incomplete_draft_is_refused_without_spending(wizard: Wizard) -> None:
    draft_id = await _draft(wizard, occasion="birthday")

    response = await _write(wizard, draft_id)

    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "draft_incomplete"
    assert "recipient" in error["details"]["missing"]
    assert wizard.writer.calls == []
    assert wizard.counters.counts == {}


async def test_a_failed_write_still_counts_against_the_draft(wizard: Wizard) -> None:
    wizard.writer.failure = ProviderUnavailableError("vendor down")
    draft_id = await _draft(wizard)

    response = await _write(wizard, draft_id, version=1)

    assert response.status_code == 502
    assert response.json()["error"]["code"] == "lyrics_failed"
    after = (await wizard.client.get(f"/api/drafts/{draft_id}")).json()
    assert after["lyricWritesLeft"] == 4
    assert after["lyrics"] is None


async def test_a_stale_version_is_refused_before_any_spend(wizard: Wizard) -> None:
    draft_id = await _draft(wizard)

    response = await _write(wizard, draft_id, version=7)

    assert response.status_code == 409
    assert wizard.turnstile.tokens == []
    assert wizard.writer.calls == []


async def test_a_signed_in_write_skips_turnstile_and_charges_the_account_budget(
    wizard: Wizard,
) -> None:
    session = await sign_in(wizard)
    csrf = {CSRF_HEADER: session["csrfToken"]}
    draft_id = await _draft(wizard, headers=csrf)

    response = await _write(wizard, draft_id, token=None, headers=csrf)

    assert response.status_code == 200, response.text
    assert wizard.turnstile.tokens == []
    async with wizard.container.session_factory() as db:
        budget = await db.scalar(
            sa.select(LyricBudgetRow).where(
                LyricBudgetRow.telegram_user_id == session["telegramUserId"]
            )
        )
    assert budget is not None
    assert budget.writes == 1


async def test_a_signed_in_write_needs_the_csrf_token(wizard: Wizard) -> None:
    session = await sign_in(wizard)
    draft_id = await _draft(wizard, headers={CSRF_HEADER: session["csrfToken"]})

    response = await _write(wizard, draft_id, token=None)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "csrf_failed"
    assert wizard.writer.calls == []


async def test_a_racing_edit_keeps_the_charge_and_drops_a_stale_lyric(wizard: Wizard) -> None:
    draft_id = await _draft(wizard)

    async def rename() -> None:
        current = (await wizard.client.get(f"/api/drafts/{draft_id}")).json()
        await wizard.client.patch(
            f"/api/drafts/{draft_id}", json={"version": current["version"], "genre": "rock"}
        )

    wizard.writer.during = rename

    response = await _write(wizard, draft_id, version=1)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["answers"]["genre"] == "rock"
    assert body["lyrics"] is None
    assert body["lyricWritesLeft"] == 4


async def test_a_racing_step_change_keeps_the_lyric(wizard: Wizard) -> None:
    draft_id = await _draft(wizard)

    async def touch() -> None:
        current = (await wizard.client.get(f"/api/drafts/{draft_id}")).json()
        await wizard.client.patch(
            f"/api/drafts/{draft_id}", json={"version": current["version"], "note": "She loves tea"}
        )

    wizard.writer.during = touch

    response = await _write(wizard, draft_id, version=1)

    assert response.status_code == 200
    assert response.json()["lyrics"] is not None
    assert response.json()["step"] == "lyrics"


async def test_the_charge_is_stored_before_the_writer_is_called(wizard: Wizard) -> None:
    draft_id = await _draft(wizard)
    seen: list[dict[str, Any]] = []

    async def look() -> None:
        seen.append((await wizard.client.get(f"/api/drafts/{draft_id}")).json())

    wizard.writer.during = look

    response = await _write(wizard, draft_id, version=1)

    assert response.status_code == 200
    assert seen[0]["lyricWritesLeft"] == 4
    assert seen[0]["version"] == 2
    assert seen[0]["lyrics"] is None


async def test_parallel_writes_on_one_draft_spend_the_writer_once(wizard: Wizard) -> None:
    # Arrange — a second write at the SAME version the first one read, sent while the first
    # is still with the writer: the per-draft charge race the reservation exists for.
    draft_id = await _draft(wizard)
    racing: list[Any] = []

    async def race() -> None:
        wizard.writer.during = None
        racing.append(await _write(wizard, draft_id, version=1))

    wizard.writer.during = race

    first = await _write(wizard, draft_id, version=1)

    assert first.status_code == 200, first.text
    assert racing[0].status_code == 409
    assert racing[0].json()["error"]["code"] == "version_conflict"
    assert len(wizard.writer.calls) == 1
    assert first.json()["lyricWritesLeft"] == 4


async def test_a_lost_charge_race_after_the_cap_check_calls_no_writer(
    wizard: Wizard, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Arrange — a write that passed the cap check against a count another request has since
    # moved: its compare-and-set loses and the vendor is never reached.
    draft_id = await _draft(wizard)
    real_reserve = lyrics_router._reserve

    async def moved_first(container: Any, row: Any, *args: Any) -> Any:
        await wizard.client.patch(
            f"/api/drafts/{draft_id}", json={"version": row.version, "note": "She loves tea"}
        )
        return await real_reserve(container, row, *args)

    monkeypatch.setattr(lyrics_router, "_reserve", moved_first)

    response = await _write(wizard, draft_id, version=1)

    assert response.status_code == 409
    assert wizard.writer.calls == []
    after = (await wizard.client.get(f"/api/drafts/{draft_id}")).json()
    assert after["lyricWritesLeft"] == 5


async def test_a_queue_timeout_is_503_and_keeps_the_charge(wizard: Wizard) -> None:
    # The worker did not answer in time (or Redis refused the enqueue): the per-draft charge was
    # stored before the writer ran, so it stays spent — never an uncharged write — and the
    # caller is told the service is unavailable, not that the vendor failed.
    wizard.writer.failure = LyricQueueUnavailableError("the worker did not answer in time")
    draft_id = await _draft(wizard)

    response = await _write(wizard, draft_id, version=1)

    assert response.status_code == 503
    error = response.json()["error"]
    assert error["details"]["reason"] == "lyrics_unavailable"
    after = (await wizard.client.get(f"/api/drafts/{draft_id}")).json()
    assert error["details"]["version"] == after["version"]
    assert after["lyricWritesLeft"] == 4
    assert after["lyrics"] is None


async def test_the_production_container_wires_the_queued_writer(wizard: Wizard) -> None:
    # ``wizard.container`` replaced the writer with a fake; ``build_webapi_container`` itself
    # wires the queued one over its own bytes Redis client.
    built = await build_webapi_container(wizard.container.settings, clock=wizard.clock)
    try:
        assert isinstance(built.lyric_writer, QueuedLyricWriter)
        assert built.lyric_writer.wait_s == wizard.container.settings.webapi_lyric_wait_s
        assert built.queue is not None
    finally:
        await built.aclose()
