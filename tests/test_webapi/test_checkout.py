"""``POST /api/checkout``: Rahmat only, web idempotency keys, the intent's amount, the web channel.

WEB_AND_MINI_APP_BUILD_PLAN §2, §4.1 item 3 and §4.2; DECISIONS.md D30. Rahmat is a fake
subclass of the real client: nothing leaves the process.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, replace
from typing import Any
from uuid import UUID

import pytest
import sqlalchemy as sa

from bayram.app.drafts.flow import WizardStep
from bayram.app.drafts.model import WizardDraft
from bayram.app.drafts.web_document import WebDraftDocument
from bayram.app.ordering.ids import resumable_order_id
from bayram.checkout import PaymentIntentState
from bayram.config import DEFAULT_NAME_CANDIDATE_ORDER
from bayram.contracts import (
    Genre,
    Language,
    Occasion,
    Result,
    SaleChannel,
    VoiceGender,
    is_ok,
    ok,
)
from bayram.db.models import PaymentIntentRow
from bayram.db.payme import SqlPaymeLedger
from bayram.db.web_drafts import DraftOwner
from bayram.names.resolve import resolve_name
from bayram.payme.pause import PAYME_PAUSE_KEY
from bayram.rhmt.client import RhmtClient, RhmtInvoice
from bayram.rhmt.provider import SqlRhmtInvoiceStore
from bayram.webapi.checkout_rail import WebRahmatRail
from bayram.webapi.container import WebApiContainer
from bayram.webapi.identity import CSRF_HEADER
from bayram.webapi.routers import checkout as checkout_router
from bayram.webapi.routers import drafts as drafts_router
from tests.conftest import make_lyrics
from tests.test_webapi.conftest import TELEGRAM_USER_ID, Wizard, sign_in, use_container

_KEY = "press-0001-abcdef"
_STORE_ID = 42


@dataclass
class _Call:
    amount_minor: int
    invoice_id: str
    return_url: str
    language: str


class FakeRhmtClient(RhmtClient):
    """The real client's shape, answering invoices from memory. Never opens a socket."""

    def __init__(self) -> None:
        super().__init__(application_id="issued-app", secret="issued-secret")
        self.calls: list[_Call] = []

    async def create_invoice(
        self,
        *,
        store_id: int,
        amount_minor: int,
        invoice_id: str,
        callback_url: str,
        return_url: str,
        language: str = "uz",
        ofd: list[dict[str, Any]] | None = None,
        ttl_s: int | None = None,
    ) -> Result[RhmtInvoice]:
        self.calls.append(_Call(amount_minor, invoice_id, return_url, language))
        uuid = f"inv-{len(self.calls)}"
        return ok(
            RhmtInvoice(
                uuid=uuid,
                invoice_id=invoice_id,
                amount_minor=amount_minor,
                checkout_url=f"https://checkout.rhmt.test/{uuid}",
                status="draft",
                raw={},
            )
        )


class FakeRedis:
    """``GET`` only — what the pause switch and the Rahmat switch read."""

    def __init__(self) -> None:
        self.values: dict[str, str] = {}

    async def get(self, key: str) -> str | None:
        return self.values.get(key)


def _never_paused_rail(container: WebApiContainer, client: FakeRhmtClient) -> WebRahmatRail:
    async def open_() -> bool:
        return False

    return _rail(container, client, paused=open_)


def _rail(container: WebApiContainer, client: FakeRhmtClient, *, paused: Any) -> WebRahmatRail:
    factory = container.session_factory
    return WebRahmatRail(
        ledger=SqlPaymeLedger(factory, merchant_id=str(_STORE_ID)),
        client=client,
        invoices=SqlRhmtInvoiceStore(factory),
        store_id=_STORE_ID,
        callback_url="https://pay.test/rhmt/callback",
        fallback_return_url="https://t.me/the_bot",
        is_sandbox=False,
        plan_songs=5,
        plan_days=30,
        paused=paused,
    )


def complete_draft() -> WizardDraft:
    recipient = resolve_name(
        "Gulnora", candidate_order=DEFAULT_NAME_CANDIDATE_ORDER, ui_language=Language.UZ_LATN
    )
    assert is_ok(recipient)
    return WizardDraft(
        session_id="c" * 32,
        occasion=Occasion.BIRTHDAY,
        genre=Genre.POP,
        vocal_gender=VoiceGender.FEMALE,
        recipient=recipient.value,
        output_language=Language.UZ_LATN,
        lyrics=make_lyrics(),
    )


async def stored_draft(
    container: WebApiContainer,
    *,
    telegram_user_id: int = TELEGRAM_USER_ID,
    draft: WizardDraft | None = None,
    step: WizardStep = WizardStep.LYRICS,
) -> UUID:
    assert container.web_drafts is not None
    document = WebDraftDocument.new(draft or complete_draft(), step=step)
    created = await container.web_drafts.create(
        DraftOwner(telegram_user_id=telegram_user_id), document.to_payload()
    )
    assert is_ok(created)
    return created.value.id


async def _intents(container: WebApiContainer) -> list[PaymentIntentRow]:
    async with container.session_factory() as session:
        return list((await session.scalars(sa.select(PaymentIntentRow))).all())


@pytest.fixture
def rhmt() -> FakeRhmtClient:
    return FakeRhmtClient()


@pytest.fixture
async def paying(wizard: Wizard, rhmt: FakeRhmtClient) -> dict[str, str]:
    """The wizard's container with a fake Rahmat rail, signed in. Returns the CSRF header."""
    use_container(
        wizard, replace(wizard.container, rahmat=_never_paused_rail(wizard.container, rhmt))
    )
    session = await sign_in(wizard)
    return {CSRF_HEADER: session["csrfToken"], "Idempotency-Key": _KEY}


async def _pay(wizard: Wizard, headers: dict[str, str], draft_id: UUID) -> Any:
    return await wizard.client.post(
        "/api/checkout", json={"draftId": str(draft_id)}, headers=headers
    )


async def test_a_signed_in_buyer_gets_a_rahmat_page_for_their_draft(
    wizard: Wizard, paying: dict[str, str], rhmt: FakeRhmtClient
) -> None:
    # Arrange
    draft_id = await stored_draft(wizard.container)

    # Act
    response = await _pay(wizard, paying, draft_id)

    # Assert — the page, the price from DomainSettings, the web return URL derived from the ref.
    assert response.status_code == 200, response.text
    body = response.json()
    ref = body["intentRef"]
    assert body["checkoutUrl"] == "https://checkout.rhmt.test/inv-1"
    assert body["amountMinor"] == wizard.container.settings.single_song_price_minor
    assert body["currency"] == wizard.container.settings.kit_currency
    assert body["orderPath"] == f"/o/{ref}"
    assert body["willStartSong"] is True
    assert rhmt.calls[0].return_url == f"https://app.bayrambot.uz/o/{ref}"
    assert rhmt.calls[0].invoice_id == ref


async def test_the_intent_records_the_web_channel_the_draft_and_the_render(
    wizard: Wizard, paying: dict[str, str]
) -> None:
    draft_id = await stored_draft(wizard.container)

    await _pay(wizard, paying, draft_id)

    (intent,) = await _intents(wizard.container)
    assert intent.channel is SaleChannel.WEB
    assert intent.web_draft_id == draft_id
    assert intent.provider == "rhmt"
    assert intent.telegram_user_id == TELEGRAM_USER_ID
    assert intent.resume_order_id == resumable_order_id(TELEGRAM_USER_ID, complete_draft())
    assert intent.idempotency_key == f"web:{TELEGRAM_USER_ID}:{draft_id}:{_KEY}:topup:rhmt"


async def test_the_draft_is_parked_on_its_last_step_for_the_settlement(
    wizard: Wizard, paying: dict[str, str]
) -> None:
    draft_id = await stored_draft(wizard.container, step=WizardStep.LYRICS)

    await _pay(wizard, paying, draft_id)

    draft = (await wizard.client.get(f"/api/drafts/{draft_id}")).json()
    assert draft["step"] == "confirm"


async def test_a_double_press_opens_one_intent_and_answers_the_same_page(
    wizard: Wizard, paying: dict[str, str], rhmt: FakeRhmtClient
) -> None:
    draft_id = await stored_draft(wizard.container)

    first = (await _pay(wizard, paying, draft_id)).json()
    second = (await _pay(wizard, paying, draft_id)).json()

    assert first["intentRef"] == second["intentRef"]
    assert len(await _intents(wizard.container)) == 1
    # Rahmat is asked again for the same invoice id (§7 Q3); both point at the one intent.
    assert {call.invoice_id for call in rhmt.calls} == {first["intentRef"]}


async def test_two_presses_in_flight_at_once_answer_the_same_page(
    wizard: Wizard, paying: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # Arrange — the competing tap wins the park on CONFIRM; this one loses the compare-and-set.
    draft_id = await stored_draft(wizard.container, step=WizardStep.LYRICS)
    real_save = drafts_router.save_document

    async def competitor_wins(*args: Any) -> Any:
        await real_save(*args)
        return None

    monkeypatch.setattr(checkout_router, "save_document", competitor_wins)

    # Act
    first, second = await asyncio.gather(
        _pay(wizard, paying, draft_id), _pay(wizard, paying, draft_id)
    )

    # Assert — both are the one purchase, not a 200 and a 409.
    assert first.status_code == 200, first.text
    assert second.status_code == 200, second.text
    assert first.json()["intentRef"] == second.json()["intentRef"]
    assert len(await _intents(wizard.container)) == 1


async def test_a_lost_park_race_against_a_real_edit_is_still_a_conflict(
    wizard: Wizard, paying: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    draft_id = await stored_draft(wizard.container, step=WizardStep.LYRICS)

    async def lost(*args: Any) -> Any:
        return None

    monkeypatch.setattr(checkout_router, "save_document", lost)

    response = await _pay(wizard, paying, draft_id)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "version_conflict"
    assert await _intents(wizard.container) == []


async def test_a_new_key_while_a_payment_is_open_reanswers_that_payment(
    wizard: Wizard, paying: dict[str, str]
) -> None:
    draft_id = await stored_draft(wizard.container)

    first = (await _pay(wizard, paying, draft_id)).json()
    second = (
        await _pay(wizard, {**paying, "Idempotency-Key": "press-0002-abcdef"}, draft_id)
    ).json()

    assert first["intentRef"] == second["intentRef"]
    assert len(await _intents(wizard.container)) == 1


async def test_a_new_key_after_the_payment_closed_is_a_new_purchase(
    wizard: Wizard, paying: dict[str, str]
) -> None:
    draft_id = await stored_draft(wizard.container)
    first = (await _pay(wizard, paying, draft_id)).json()
    async with wizard.container.session_factory.begin() as session:
        await session.execute(
            sa.update(PaymentIntentRow).values(state=PaymentIntentState.CANCELLED)
        )

    second = (
        await _pay(wizard, {**paying, "Idempotency-Key": "press-0002-abcdef"}, draft_id)
    ).json()

    assert first["intentRef"] != second["intentRef"]
    assert len(await _intents(wizard.container)) == 2


async def test_a_replay_quotes_the_intents_amount_not_todays_price(
    wizard: Wizard, paying: dict[str, str], rhmt: FakeRhmtClient
) -> None:
    # Arrange — the first press opens the intent at the old price, then the operator raises it.
    draft_id = await stored_draft(wizard.container)
    first = (await _pay(wizard, paying, draft_id)).json()
    old_price = first["amountMinor"]
    raised = wizard.container.settings.model_copy(
        update={"single_song_price_minor": old_price + 100_000}
    )
    use_container(wizard, replace(wizard.container, settings=raised))

    # Act
    second = (await _pay(wizard, paying, draft_id)).json()

    # Assert — the answer AND the invoice are the intent's amount, which the callback checks.
    assert second["amountMinor"] == old_price
    assert rhmt.calls[-1].amount_minor == old_price


@pytest.mark.parametrize(
    "key", ["", "short", "has:colon-123", "x" * 41, "spaces are bad 12"], ids=repr
)
async def test_a_malformed_idempotency_key_is_refused_before_anything_opens(
    wizard: Wizard, paying: dict[str, str], key: str
) -> None:
    draft_id = await stored_draft(wizard.container)

    response = await _pay(wizard, {**paying, "Idempotency-Key": key}, draft_id)

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "idempotency_key_invalid"
    assert await _intents(wizard.container) == []


async def test_an_anonymous_caller_must_sign_in(wizard: Wizard, rhmt: FakeRhmtClient) -> None:
    use_container(
        wizard, replace(wizard.container, rahmat=_never_paused_rail(wizard.container, rhmt))
    )
    draft_id = await stored_draft(wizard.container)

    response = await _pay(wizard, {"Idempotency-Key": _KEY}, draft_id)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "auth_required"


async def test_another_accounts_draft_is_not_found(wizard: Wizard, paying: dict[str, str]) -> None:
    draft_id = await stored_draft(wizard.container, telegram_user_id=TELEGRAM_USER_ID + 1)

    response = await _pay(wizard, paying, draft_id)

    assert response.status_code == 404
    assert await _intents(wizard.container) == []


async def test_a_draft_without_an_approved_lyric_cannot_be_paid_for(
    wizard: Wizard, paying: dict[str, str]
) -> None:
    draft_id = await stored_draft(
        wizard.container, draft=complete_draft().model_copy(update={"lyrics": None})
    )

    response = await _pay(wizard, paying, draft_id)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "draft_incomplete"
    assert await _intents(wizard.container) == []


async def test_a_draft_whose_song_started_cannot_be_bought_again(
    wizard: Wizard, paying: dict[str, str]
) -> None:
    assert wizard.container.web_drafts is not None
    document = WebDraftDocument.new(complete_draft(), step=WizardStep.CONFIRM).parked_on("o-1")
    created = await wizard.container.web_drafts.create(
        DraftOwner(telegram_user_id=TELEGRAM_USER_ID), document.to_payload()
    )
    assert is_ok(created)

    response = await _pay(wizard, paying, created.value.id)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "already_ordered"


async def test_a_paused_rail_opens_nothing(
    wizard: Wizard, paying: dict[str, str], rhmt: FakeRhmtClient
) -> None:
    async def paused() -> bool:
        return True

    use_container(
        wizard, replace(wizard.container, rahmat=_rail(wizard.container, rhmt, paused=paused))
    )
    draft_id = await stored_draft(wizard.container)

    response = await _pay(wizard, paying, draft_id)

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "checkout_paused"
    assert rhmt.calls == []


async def test_the_operator_pause_key_pauses_the_web_rail(wizard: Wizard) -> None:
    from bayram.webapi.checkout_rail import _pause_reader

    redis = FakeRedis()
    read = _pause_reader(redis)  # type: ignore[arg-type]
    assert await read() is False
    redis.values[PAYME_PAUSE_KEY] = "1"
    assert await read() is True


async def test_no_rail_is_a_503_not_an_invented_invoice(wizard: Wizard) -> None:
    session = await sign_in(wizard)
    assert wizard.container.rahmat is None  # dev settings carry no Rahmat credentials
    draft_id = await stored_draft(wizard.container)

    response = await _pay(
        wizard, {CSRF_HEADER: session["csrfToken"], "Idempotency-Key": _KEY}, draft_id
    )

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "checkout_unavailable"


async def test_a_write_without_the_csrf_token_is_refused(
    wizard: Wizard, paying: dict[str, str]
) -> None:
    draft_id = await stored_draft(wizard.container)

    response = await _pay(wizard, {"Idempotency-Key": _KEY}, draft_id)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "csrf_failed"
