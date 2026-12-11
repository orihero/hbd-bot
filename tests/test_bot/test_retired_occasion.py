"""A retired occasion: never offered, never orderable, and still readable.

Teachers' Day was a one-off promo, removed completely by the owner on 2026-11-26. Its
``Occasion`` member was KEPT, because ``briefs.occasion`` is a plain ``VARCHAR`` read back
through the enum and production holds rows written while it ran
(``contracts.RETIRED_OCCASIONS``). These tests pin both halves of that decision:

* nothing offers it — the occasion keyboard, and the handler behind a press of an old button;
* nothing breaks on it — a historical brief still maps back from its row and still builds a
  prompt, and a wizard draft parked on it is sent back to the occasion question like any
  other stale session, with no special path and no special price.
"""

from __future__ import annotations

from typing import Any
from uuid import uuid4

import pytest
from aiogram import Bot, Dispatcher
from aiogram.fsm.context import FSMContext
from sqlalchemy.dialects.postgresql.base import PGDialect

from bayram.bot.callbacks import NavAction, NavCB, OccasionCB, VocalGenderCB
from bayram.bot.draft import DRAFT_KEY, WizardDraft, load_draft, retired_session_id
from bayram.bot.handlers import checkout as checkout_handlers
from bayram.bot.handlers.common import is_menu_label, read_draft
from bayram.bot.handlers.lyrics import MAX_LYRIC_WRITES
from bayram.bot.i18n import translate
from bayram.bot.keyboards import MENU_BUTTON_KEYS, RETIRED_MENU_LABELS, occasion_keyboard
from bayram.bot.states import Wizard
from bayram.checkout import Product
from bayram.contracts import (
    OFFERED_OCCASIONS,
    RETIRED_OCCASIONS,
    Brief,
    Genre,
    Language,
    Occasion,
    VoiceGender,
    is_ok,
)
from bayram.db.mapping import to_brief
from bayram.db.models import BriefRow
from bayram.pipeline.prompts import (
    OCCASION_BRIEFS,
    lyrics_user_prompt,
    occasion_brief,
    scripts_user_prompt,
)
from tests.conftest import make_lyrics
from tests.test_bot.conftest import (
    RecordingSession,
    RecordingSubmitter,
    buttons,
    last_reply_keyboard,
    reply_buttons,
)
from tests.test_bot.test_menu import walk_to_note
from tests.test_bot.test_wizard_flow import (
    complete_onboarding,
    press,
    send,
    tap,
    walk_to_confirm,
)

LEGACY = Occasion.TEACHERS_DAY
LEGACY_PRESS = OccasionCB(value=LEGACY).pack()


def _toasts(session: RecordingSession) -> list[str | None]:
    return [getattr(call, "text", None) for call in session.named("AnswerCallbackQuery")]


def _offered(markup: Any) -> set[str]:
    return {data for _text, data in buttons(markup)}


# -- never offered ---------------------------------------------------------------------------


def test_the_legacy_member_is_kept_with_its_stored_value() -> None:
    """Renaming or deleting it would orphan every historical row; see ``contracts.Occasion``."""
    assert Occasion("teachers_day") is LEGACY
    assert LEGACY in RETIRED_OCCASIONS


def test_the_wizard_offers_every_occasion_except_the_retired_ones() -> None:
    # Assert — the offer is the enum minus the retired members, in declaration order.
    assert LEGACY not in OFFERED_OCCASIONS
    assert tuple(o for o in Occasion if o not in RETIRED_OCCASIONS) == OFFERED_OCCASIONS
    assert OFFERED_OCCASIONS[-1] is Occasion.CUSTOM
    for retired, successor in RETIRED_OCCASIONS.items():
        assert retired not in OFFERED_OCCASIONS
        assert successor in OFFERED_OCCASIONS


def test_the_occasion_keyboard_draws_no_retired_button() -> None:
    for language in Language:
        offered = _offered(occasion_keyboard(language))
        assert LEGACY_PRESS not in offered
        for occasion in OFFERED_OCCASIONS:
            assert OccasionCB(value=occasion).pack() in offered


async def test_an_old_press_on_the_retired_occasion_is_answered_as_a_stale_button(
    dispatcher: Dispatcher,
    bot: Bot,
    session: RecordingSession,
    state: FSMContext,
) -> None:
    """The keyboard leaves it out; the handler must refuse a press of an old one anyway."""
    # Arrange
    await complete_onboarding(dispatcher, bot, language=Language.EN)
    await tap(dispatcher, bot, "menu.generate", Language.EN)
    assert await state.get_state() == Wizard.occasion.state
    session.clear()

    # Act — a button from a keyboard drawn while the promo ran, or a crafted callback.
    await press(dispatcher, bot, LEGACY_PRESS)

    # Assert — still on the question, nothing recorded, the expired toast, a clean redraw.
    assert await state.get_state() == Wizard.occasion.state
    draft = await read_draft(state)
    assert draft is not None
    assert draft.occasion is None
    assert translate("wizard.expired", Language.EN) in _toasts(session)
    offered = _offered(session.last_screen.reply_markup)
    assert LEGACY_PRESS not in offered
    assert OccasionCB(value=Occasion.BIRTHDAY).pack() in offered


async def test_a_refused_press_leaves_the_customer_able_to_pick_a_real_occasion(
    dispatcher: Dispatcher, bot: Bot, state: FSMContext
) -> None:
    # Arrange
    await complete_onboarding(dispatcher, bot, language=Language.EN)
    await tap(dispatcher, bot, "menu.generate", Language.EN)
    await press(dispatcher, bot, LEGACY_PRESS)

    # Act
    await press(dispatcher, bot, OccasionCB(value=Occasion.BIRTHDAY).pack())

    # Assert
    assert await state.get_state() == Wizard.genre.state
    draft = await read_draft(state)
    assert draft is not None
    assert draft.occasion is Occasion.BIRTHDAY


# -- a parked draft ---------------------------------------------------------------------------


def test_a_parked_draft_on_the_retired_occasion_loads_without_it() -> None:
    """Loads, rather than failing validation — and comes back with the occasion to re-ask."""
    # Arrange — a writer-path draft as the promo left it: no recipient, a machine lyric.
    parked = WizardDraft(
        session_id="parked",
        occasion=LEGACY,
        genre=Genre.POP,
        vocal_gender=VoiceGender.FEMALE,
        output_language=Language.UZ_LATN,
        note="Class of 2013",
        lyrics=make_lyrics(),
    )

    # Act
    loaded = load_draft(parked.to_state_data())

    # Assert — the occasion and the lyric written for it are gone; every other answer stays.
    assert is_ok(loaded)
    draft = loaded.value
    assert draft.occasion is None
    assert draft.lyrics is None
    assert draft.missing_answers[0] == "occasion"
    assert (draft.session_id, draft.genre, draft.vocal_gender, draft.note) == (
        retired_session_id("parked"),
        Genre.POP,
        VoiceGender.FEMALE,
        "Class of 2013",
    )


def test_a_draft_on_an_offered_occasion_loads_unchanged() -> None:
    """The normalisation must not touch anything else: ``order_fingerprint`` hashes drafts."""
    draft = WizardDraft(session_id="s", occasion=Occasion.HOLIDAY, lyrics=make_lyrics())
    loaded = load_draft(draft.to_state_data())
    assert is_ok(loaded)
    assert loaded.value == draft


def test_a_cleared_draft_continues_under_a_new_session_so_no_retired_intent_is_reused() -> None:
    """The session id scopes the checkout key; under the old one a retired-price intent returns.

    A redirect rail never bumps the purchase counter and every rail charges the INTENT's
    amount, so a Teachers' Day draft that pressed Pay at -30 % and then picked Birthday would
    otherwise be handed the discounted intent back. The new id is derived, so every read of
    the same parked draft agrees on it, and a draft already cleared is not rotated again.
    """
    # Arrange
    parked = WizardDraft(session_id="0" * 32, occasion=LEGACY, genre=Genre.POP)

    # Act
    first = load_draft(parked.to_state_data())
    again = load_draft(parked.to_state_data())
    assert is_ok(first) and is_ok(again)
    reread = load_draft(first.value.to_state_data())
    assert is_ok(reread)

    # Assert
    new_id = first.value.session_id
    assert new_id != parked.session_id
    assert len(new_id) == 32 and int(new_id, 16) >= 0
    assert again.value.session_id == new_id
    assert reread.value == first.value
    for rail in (None, "payme", "checkoutuz"):
        before = checkout_handlers._idempotency_key(
            7, parked.session_id, product=Product.SINGLE, seq=0, rail=rail
        )
        after = checkout_handlers._idempotency_key(
            7, new_id, product=Product.SINGLE, seq=0, rail=rail
        )
        assert before != after


def test_a_cleared_draft_gets_its_lyric_writes_back() -> None:
    """The lyric those writes bought is dropped, and the customer did not choose to drop it."""
    # Arrange — a writer-path draft that rerolled to the cap before it was parked.
    parked = WizardDraft(
        session_id="parked",
        occasion=LEGACY,
        lyrics=make_lyrics(),
        lyric_writes=MAX_LYRIC_WRITES,
    )

    # Act
    loaded = load_draft(parked.to_state_data())

    # Assert
    assert is_ok(loaded)
    assert loaded.value.lyrics is None
    assert loaded.value.lyric_writes == 0


def test_an_offered_draft_keeps_its_lyric_writes() -> None:
    draft = WizardDraft(session_id="s", occasion=Occasion.BIRTHDAY, lyric_writes=3)
    loaded = load_draft(draft.to_state_data())
    assert is_ok(loaded)
    assert loaded.value.lyric_writes == 3


async def _park(state: FSMContext, draft: WizardDraft, wizard_state: Any) -> None:
    """Write a draft into FSM storage RAW, the way a build that still offered it left it."""
    await state.update_data({DRAFT_KEY: draft.model_dump(mode="json")})
    await state.set_state(wizard_state)


async def test_a_parked_draft_answering_a_later_step_is_sent_back_to_the_occasion(
    dispatcher: Dispatcher, bot: Bot, state: FSMContext
) -> None:
    # Arrange — onboarded, then a draft parked on the voice question by the old build.
    await complete_onboarding(dispatcher, bot, language=Language.EN)
    current = await read_draft(state)
    session_id = current.session_id if current is not None else "parked"
    await _park(
        state,
        WizardDraft(session_id=session_id, occasion=LEGACY, genre=Genre.POP),
        Wizard.vocal_gender,
    )

    # Act
    await press(dispatcher, bot, VocalGenderCB(value=VoiceGender.MALE).pack())

    # Assert — the answer is kept, but the next screen is the occasion question.
    assert await state.get_state() == Wizard.occasion.state
    draft = await read_draft(state)
    assert draft is not None
    assert draft.occasion is None
    assert draft.genre is Genre.POP
    assert draft.vocal_gender is VoiceGender.MALE


async def test_a_parked_draft_on_confirm_is_not_submitted_and_goes_back_to_the_occasion(
    dispatcher: Dispatcher,
    bot: Bot,
    state: FSMContext,
    submitter: RecordingSubmitter,
) -> None:
    """The one that matters: a finished promo draft must not reach the queue as one."""
    # Arrange — a complete draft at Confirm, then rewritten as the promo would have left it.
    await complete_onboarding(dispatcher, bot, language=Language.EN)
    await walk_to_confirm(dispatcher, bot)
    finished = await read_draft(state)
    assert finished is not None and finished.lyrics is not None
    legacy = finished.model_copy(update={"occasion": LEGACY, "recipient": None})
    await _park(state, legacy, Wizard.confirm)

    # Act
    await press(dispatcher, bot, NavCB(action=NavAction.CONFIRM).pack())

    # Assert
    assert submitter.submitted == []
    assert await state.get_state() == Wizard.occasion.state
    draft = await read_draft(state)
    assert draft is not None
    assert draft.occasion is None
    assert draft.lyrics is None


# -- a historical brief ------------------------------------------------------------------------


def _legacy_brief_row(**overrides: Any) -> BriefRow:
    """A brief row as the promo wrote it: the retired occasion, no recipient, a lyric."""
    values: dict[str, Any] = {
        "id": uuid4(),
        "order_id": uuid4(),
        "occasion": LEGACY,
        "genre": Genre.UZBEK_POP,
        "vocal_gender": VoiceGender.FEMALE,
        "ui_language": Language.UZ_LATN,
        "output_language": Language.UZ_LATN,
        "note": "Class of 2013",
        "approved_lyrics": None,
        "recipient_name_raw": None,
        "recipient_name_display": None,
        "recipient_lookup_key": None,
        "recipient_script": None,
        "recipient_language": None,
        "identity_purged_at": None,
    }
    return BriefRow(**{**values, **overrides})


def test_the_stored_value_still_round_trips_through_the_brief_column() -> None:
    """``briefs.occasion`` is a non-native enum: the string in the row must map back."""
    # Arrange
    column_type = BriefRow.__table__.c.occasion.type
    dialect = PGDialect()  # type: ignore[no-untyped-call]  # SQLAlchemy leaves it unannotated
    bind = column_type.bind_processor(dialect)
    result = column_type.result_processor(dialect, None)

    # Act
    stored = bind(LEGACY) if bind is not None else LEGACY.value
    restored = result(stored) if result is not None else stored

    # Assert
    assert stored == "teachers_day"
    assert restored is LEGACY


def test_a_historical_brief_row_still_maps_back_to_a_brief() -> None:
    # Act
    brief = to_brief(_legacy_brief_row())

    # Assert — admin views, purge and replay all read rows through this.
    assert brief.occasion is LEGACY
    assert brief.recipient is None


def test_a_historical_brief_takes_the_generic_lyric_path() -> None:
    """A replay or a regenerate must not crash and must get no special instructions."""
    # Arrange
    brief = to_brief(_legacy_brief_row())
    successor = RETIRED_OCCASIONS[LEGACY]
    generic = Brief(
        recipient=None,
        occasion=successor,
        genre=brief.genre,
        vocal_gender=brief.vocal_gender,
        note=brief.note,
        ui_language=brief.ui_language,
        output_language=brief.output_language,
    )

    # Act
    prompt = lyrics_user_prompt(brief)
    greeting = scripts_user_prompt(brief, make_lyrics(), voices=(), target_duration_s=8.0)

    # Assert — byte-identical to the same brief on the occasion it is read as.
    assert occasion_brief(LEGACY) == OCCASION_BRIEFS[successor]
    assert prompt == lyrics_user_prompt(generic)
    assert OCCASION_BRIEFS[successor] in greeting
    assert "teacher" not in prompt.lower()


# -- the retired menu button --------------------------------------------------------------------


def test_every_retired_menu_label_is_still_a_menu_label() -> None:
    """A pinned reply keyboard outlives the feature; its press must not become free text."""
    assert len(RETIRED_MENU_LABELS) == 4
    for label in RETIRED_MENU_LABELS:
        assert is_menu_label(label)


@pytest.mark.parametrize("label", sorted(RETIRED_MENU_LABELS))
async def test_a_retired_menu_button_pressed_at_the_note_is_not_stored_and_redraws_the_menu(
    dispatcher: Dispatcher,
    bot: Bot,
    session: RecordingSession,
    state: FSMContext,
    label: str,
) -> None:
    """The note is sung. A stale promo button pressed there must not become a line of a song."""
    # Arrange — a run parked on the free-text note.
    await walk_to_note(dispatcher, bot)
    assert await state.get_state() == Wizard.note.state
    session.clear()

    # Act — the still-pinned button, which arrives as plain text.
    await send(dispatcher, bot, label)

    # Assert — nothing stored, the draft still parked, and a current menu sent, which is the
    # only thing that replaces the stale keyboard in the customer's client.
    draft = await read_draft(state)
    assert draft is not None
    assert draft.note == ""
    assert await state.get_state() == Wizard.note.state
    keyboard = last_reply_keyboard(session)
    assert keyboard is not None
    drawn = {text for row in reply_buttons(keyboard) for text in row}
    # The seasonal buttons are switched off in these deps, so they are not drawn (§2.13).
    seasonal = {"menu.newyear", "menu.namevideo"}
    assert drawn == {translate(key, Language.EN) for key in MENU_BUTTON_KEYS if key not in seasonal}
    assert not drawn & RETIRED_MENU_LABELS
