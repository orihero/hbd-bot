"""``GET /api/balance`` and ``POST /api/checkout/credit``: start a song from the balance.

The web API never writes a credit or an order here: it checks the draft and the balance (both
read-only), parks the draft on ``CONFIRM`` and asks the worker to start the song through a
``SongStarter`` — a fake in these tests, recording what it was asked. The worker side is
``tests/test_runtime/test_web_song_job.py``.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import replace
from typing import Any
from uuid import UUID, uuid4

import pytest

from bayram.app.drafts.flow import WizardStep
from bayram.app.drafts.web_document import WebDraftDocument
from bayram.app.ordering.ids import resumable_order_id
from bayram.app.ordering.queued import (
    SongStartOutcome,
    SongStartReason,
    SongStartRequest,
    SongStartUnavailableError,
    SongStillStartingError,
)
from bayram.contracts import Result, SaleChannel, err, is_ok, ok
from bayram.db.web_drafts import DraftOwner
from bayram.webapi.identity import CSRF_HEADER
from tests.test_webapi.conftest import TELEGRAM_USER_ID, Wizard, sign_in, use_container
from tests.test_webapi.test_checkout import complete_draft, stored_draft

type Answer = Callable[[SongStartRequest], Result[SongStartOutcome]]


def _started(request: SongStartRequest) -> Result[SongStartOutcome]:
    return ok(SongStartOutcome(SongStartReason.STARTED, request.order_id))


class FakeStarter:
    """Records every start; answers with ``answer``, after ``during`` (a park, a race)."""

    def __init__(self, answer: Answer = _started) -> None:
        self.answer = answer
        self.calls: list[SongStartRequest] = []
        self.during: Callable[[SongStartRequest], Any] | None = None

    async def start(self, request: SongStartRequest) -> Result[SongStartOutcome]:
        self.calls.append(request)
        if self.during is not None:
            await self.during(request)
        await asyncio.sleep(0)
        return self.answer(request)


def _refused(reason: SongStartReason) -> Answer:
    return lambda request: ok(SongStartOutcome(reason))


@pytest.fixture
def starter(wizard: Wizard) -> FakeStarter:
    fake = FakeStarter()
    use_container(wizard, replace(wizard.container, song_starter=fake))
    return fake


@pytest.fixture
async def headers(wizard: Wizard, starter: FakeStarter) -> dict[str, str]:
    session = await sign_in(wizard)
    return {CSRF_HEADER: session["csrfToken"]}


async def _grant(wizard: Wizard, credits: int = 1, *, tg: int = TELEGRAM_USER_ID) -> None:
    ledger = wizard.container.credits
    assert ledger is not None
    granted = await ledger.grant(
        telegram_user_id=tg, credits=credits, idempotency_key=f"promo:{tg}:{credits}", actor="t"
    )
    assert is_ok(granted)


async def _spend(wizard: Wizard, headers: dict[str, str], draft_id: UUID) -> Any:
    return await wizard.client.post(
        "/api/checkout/credit", json={"draftId": str(draft_id)}, headers=headers
    )


def _order_id() -> UUID:
    order_id = resumable_order_id(TELEGRAM_USER_ID, complete_draft())
    assert order_id is not None
    return order_id


async def _park(wizard: Wizard, draft_id: UUID, order_id: str) -> None:
    """What the worker's park does: the draft now waits on ``order_id``."""
    drafts = wizard.container.web_drafts
    assert drafts is not None
    owner = DraftOwner(telegram_user_id=TELEGRAM_USER_ID)
    read = await drafts.get(draft_id, owner)
    assert is_ok(read) and read.value is not None
    document = WebDraftDocument.from_payload(read.value.payload)
    assert is_ok(document)
    saved = await drafts.save(
        draft_id,
        owner,
        expected_version=read.value.version,
        payload=document.value.parked_on(order_id).to_payload(),
    )
    assert is_ok(saved)


# ---------------------------------------------------------------------------
# GET /api/balance
# ---------------------------------------------------------------------------
async def test_the_balance_needs_a_signed_in_account(wizard: Wizard, starter: FakeStarter) -> None:
    response = await wizard.client.get("/api/balance")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "auth_required"


async def test_the_balance_is_the_callers_own(wizard: Wizard, headers: dict[str, str]) -> None:
    # Arrange — this account has 2; somebody else has 5.
    await _grant(wizard, 2)
    await _grant(wizard, 5, tg=TELEGRAM_USER_ID + 1)

    # Act
    response = await wizard.client.get("/api/balance")

    # Assert
    assert response.status_code == 200, response.text
    assert response.json() == {"songs": 2, "planSongsLeft": 0, "canSpend": True}


async def test_an_empty_or_blocked_balance_cannot_spend(
    wizard: Wizard, headers: dict[str, str]
) -> None:
    empty = (await wizard.client.get("/api/balance")).json()
    await _grant(wizard, 1)
    ledger = wizard.container.credits
    assert ledger is not None
    assert is_ok(await ledger.set_blocked(TELEGRAM_USER_ID, is_blocked=True))
    blocked = (await wizard.client.get("/api/balance")).json()

    assert empty == {"songs": 0, "planSongsLeft": 0, "canSpend": False}
    assert blocked["canSpend"] is False


async def test_no_starter_means_nothing_to_spend_with(wizard: Wizard) -> None:
    use_container(wizard, replace(wizard.container, song_starter=None))
    await sign_in(wizard)
    await _grant(wizard, 1)

    body = (await wizard.client.get("/api/balance")).json()

    assert body["songs"] == 1
    assert body["canSpend"] is False


# ---------------------------------------------------------------------------
# POST /api/checkout/credit
# ---------------------------------------------------------------------------
async def test_a_credit_starts_the_song_and_answers_its_page(
    wizard: Wizard, headers: dict[str, str], starter: FakeStarter
) -> None:
    # Arrange
    await _grant(wizard)
    draft_id = await stored_draft(wizard.container, step=WizardStep.LYRICS)

    # Act
    response = await _spend(wizard, headers, draft_id)

    # Assert — the worker was asked for the draft's own order, on the web channel.
    assert response.status_code == 200, response.text
    order_id = str(_order_id())
    assert response.json() == {
        "orderId": order_id,
        "songPath": f"/qoshiq/{order_id}",
        "isReplay": False,
    }
    (call,) = starter.calls
    assert call == SongStartRequest(
        draft_id=draft_id,
        telegram_user_id=TELEGRAM_USER_ID,
        channel=SaleChannel.WEB,
        order_id=_order_id(),
    )
    # Parked on its last step, which is the step the worker starts from.
    draft = (await wizard.client.get(f"/api/drafts/{draft_id}")).json()
    assert draft["step"] == "confirm"
    # The web API wrote nothing to the balance.
    assert (await wizard.client.get("/api/balance")).json()["songs"] == 1


async def test_a_zero_balance_is_refused_without_asking_the_worker(
    wizard: Wizard, headers: dict[str, str], starter: FakeStarter
) -> None:
    draft_id = await stored_draft(wizard.container)

    response = await _spend(wizard, headers, draft_id)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "no_balance"
    assert starter.calls == []


async def test_an_unsettled_render_is_refused_without_asking_the_worker(
    wizard: Wizard, headers: dict[str, str], starter: FakeStarter
) -> None:
    await _grant(wizard, 2)
    ledger = wizard.container.credits
    assert ledger is not None
    charged = await ledger.charge(
        telegram_user_id=TELEGRAM_USER_ID, order_id=uuid4(), actor="pipeline"
    )
    assert is_ok(charged)
    draft_id = await stored_draft(wizard.container)

    response = await _spend(wizard, headers, draft_id)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "render_in_flight"
    assert starter.calls == []


async def test_a_draft_without_approved_lyrics_is_incomplete(
    wizard: Wizard, headers: dict[str, str], starter: FakeStarter
) -> None:
    await _grant(wizard)
    draft_id = await stored_draft(
        wizard.container, draft=complete_draft().model_copy(update={"lyrics": None})
    )

    response = await _spend(wizard, headers, draft_id)

    assert response.status_code == 409
    body = response.json()["error"]
    assert body["code"] == "draft_incomplete"
    assert body["details"]["hasLyrics"] is False
    assert starter.calls == []


async def test_an_already_started_draft_answers_its_song(
    wizard: Wizard, headers: dict[str, str], starter: FakeStarter
) -> None:
    # A retry after a timeout, or a draft already paid for by card: the song, not an error.
    draft_id = await stored_draft(wizard.container)
    parked = str(uuid4())
    await _park(wizard, draft_id, parked)

    response = await _spend(wizard, headers, draft_id)

    assert response.status_code == 200, response.text
    assert response.json() == {
        "orderId": parked,
        "songPath": f"/qoshiq/{parked}",
        "isReplay": True,
    }
    assert starter.calls == []


async def test_another_accounts_draft_is_not_found(
    wizard: Wizard, headers: dict[str, str], starter: FakeStarter
) -> None:
    await _grant(wizard)
    draft_id = await stored_draft(wizard.container, telegram_user_id=TELEGRAM_USER_ID + 1)

    response = await _spend(wizard, headers, draft_id)

    assert response.status_code == 404
    assert starter.calls == []


async def test_a_press_without_the_csrf_token_is_refused(
    wizard: Wizard, headers: dict[str, str], starter: FakeStarter
) -> None:
    await _grant(wizard)
    draft_id = await stored_draft(wizard.container)

    response = await _spend(wizard, {}, draft_id)

    assert response.status_code == 403
    assert starter.calls == []


async def test_an_anonymous_press_must_sign_in(wizard: Wizard, starter: FakeStarter) -> None:
    response = await wizard.client.post("/api/checkout/credit", json={"draftId": str(uuid4())})

    assert response.status_code == 401
    assert starter.calls == []


async def test_a_worker_that_does_not_answer_is_503(
    wizard: Wizard, headers: dict[str, str], starter: FakeStarter
) -> None:
    await _grant(wizard)
    draft_id = await stored_draft(wizard.container)
    starter.answer = lambda request: err(SongStartUnavailableError("no answer"))

    response = await _spend(wizard, headers, draft_id)

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "service_unavailable"


async def test_a_start_still_in_the_queue_is_still_starting_and_a_repress_joins_it(
    wizard: Wizard, headers: dict[str, str], starter: FakeStarter
) -> None:
    # The campaign rush: the job waits behind renders past the web API's wait.
    await _grant(wizard)
    draft_id = await stored_draft(wizard.container)
    starter.answer = lambda request: err(SongStillStartingError("still queued"))

    response = await _spend(wizard, headers, draft_id)

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "still_starting"
    assert response.json()["error"]["details"] == {"retryAfterS": 5}
    assert response.headers["Retry-After"] == "5"
    balance = await wizard.client.get("/api/balance")
    assert balance.json()["songs"] == 1  # nothing was taken

    # The re-press names the SAME order (the same job id), and the job's answer is the song.
    starter.answer = _started
    again = await _spend(wizard, headers, draft_id)

    assert again.status_code == 200, again.text
    assert again.json()["orderId"] == str(_order_id())
    assert [call.order_id for call in starter.calls] == [_order_id(), _order_id()]


async def test_a_worker_that_finished_after_the_wait_still_answers_the_song(
    wizard: Wizard, headers: dict[str, str], starter: FakeStarter
) -> None:
    # The wait ended, but the job ran and parked the draft: the answer is the song.
    await _grant(wizard)
    draft_id = await stored_draft(wizard.container)
    starter.answer = lambda request: err(SongStartUnavailableError("no answer"))

    async def worker_parks(request: SongStartRequest) -> None:
        await _park(wizard, draft_id, str(request.order_id))

    starter.during = worker_parks

    response = await _spend(wizard, headers, draft_id)

    assert response.status_code == 200, response.text
    assert response.json()["orderId"] == str(_order_id())
    assert response.json()["isReplay"] is True


@pytest.mark.parametrize(
    ("reason", "code"),
    [
        (SongStartReason.NO_BALANCE, "no_balance"),
        (SongStartReason.BLOCKED, "no_balance"),
        (SongStartReason.RENDER_IN_FLIGHT, "render_in_flight"),
        (SongStartReason.ALREADY_ORDERED, "already_ordered"),
        (SongStartReason.DRAFT_INCOMPLETE, "draft_incomplete"),
        (SongStartReason.DRAFT_MOVED, "version_conflict"),
        (SongStartReason.NO_DRAFT, "not_found"),
        (SongStartReason.QUEUE_FAILED, "service_unavailable"),
        (SongStartReason.UNAVAILABLE, "service_unavailable"),
    ],
)
async def test_the_workers_refusal_is_the_answer(
    wizard: Wizard,
    headers: dict[str, str],
    starter: FakeStarter,
    reason: SongStartReason,
    code: str,
) -> None:
    await _grant(wizard)
    draft_id = await stored_draft(wizard.container)
    starter.answer = _refused(reason)

    response = await _spend(wizard, headers, draft_id)

    assert response.json()["error"]["code"] == code
    assert response.status_code in (404, 409, 503)


async def test_a_replay_from_the_worker_is_the_same_song(
    wizard: Wizard, headers: dict[str, str], starter: FakeStarter
) -> None:
    await _grant(wizard)
    draft_id = await stored_draft(wizard.container)
    starter.answer = lambda request: ok(SongStartOutcome(SongStartReason.REPLAY, request.order_id))

    response = await _spend(wizard, headers, draft_id)

    assert response.status_code == 200
    assert response.json()["isReplay"] is True
    assert response.json()["orderId"] == str(_order_id())


async def test_two_presses_at_once_name_one_order(
    wizard: Wizard, headers: dict[str, str], starter: FakeStarter
) -> None:
    await _grant(wizard)
    draft_id = await stored_draft(wizard.container, step=WizardStep.LYRICS)

    first, second = await asyncio.gather(
        _spend(wizard, headers, draft_id), _spend(wizard, headers, draft_id)
    )

    assert first.status_code == 200, first.text
    assert second.status_code == 200, second.text
    assert first.json()["orderId"] == second.json()["orderId"] == str(_order_id())
    # Whatever reached the worker named the one order (the worker's job id merges them).
    assert {call.order_id for call in starter.calls} == {_order_id()}
