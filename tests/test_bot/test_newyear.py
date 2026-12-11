"""New Year cards in the bot, end to end through the real dispatcher (NEW_YEAR_CARDS_SPEC §4).

The carousel, the two name steps, the submit and every refusal are driven the way a customer
drives them — a reply-menu tap, inline presses carrying the data the bot drew, typed text —
and asserted on what reached Telegram. ``request_card`` itself is CORE's and tested there; it
is replaced by a recorder here so each refusal can be returned on demand, except in one test
that runs the real service over the CORE fakes.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
from aiogram import Bot, Dispatcher
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.methods import EditMessageMedia, EditMessageText, SendAnimation, SendMessage
from aiogram.types import Animation, Chat, FSInputFile, InlineKeyboardMarkup, Message, Update, User

from bayram.bot.app import build_dispatcher
from bayram.bot.callbacks import NewYearAction, NewYearCB
from bayram.bot.deps import BotDeps
from bayram.bot.draft import DRAFT_KEY
from bayram.bot.fsm_keys import (
    NEWYEAR_PARKED_STATE_KEY,
    NEWYEAR_PREVIEW_MESSAGE_ID_KEY,
    NEWYEAR_RECIPIENT_KEY,
    NEWYEAR_STYLE_KEY,
    ORDER_ID_KEY,
)
from bayram.bot.handlers import newyear as newyear_handlers
from bayram.bot.handlers.newyear import NEWYEAR_NAME_REFUSED_KEYS
from bayram.bot.i18n import translate
from bayram.bot.newyear_callbacks import NEWYEAR_NO_STYLE
from bayram.bot.newyear_screens import clear_preview_cache
from bayram.bot.states import NewYearCard, Wizard
from bayram.cards.catalogue import CATALOGUE, STYLE_IDS
from bayram.cards.policy import NewYearCardPolicy
from bayram.cards.service import (
    CardPorts,
    CardRefusal,
    CardRefusalCode,
    CardRequest,
    CardTicket,
)
from bayram.cards.text import NameRefusal
from bayram.contracts import Language
from tests.test_bot.conftest import (
    BOT_ID,
    CHAT_ID,
    FIXED_MOMENT,
    USER_ID,
    RecordingSession,
    callback_update,
    make_non_text_message,
)
from tests.test_bot.test_wizard_flow import (
    complete_onboarding,
    press,
    send,
    tap,
    walk_to_name,
)
from tests.test_cards.conftest import FakeBudget, FakeModerator, FakeQueue, FakeRepo

ANIMATION_FILE_ID = "anim-file-id-1"
MINIAPP_URL = "https://app.example/"


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------
@pytest.fixture(autouse=True)
def _fresh_preview_cache() -> Iterator[None]:
    clear_preview_cache()
    yield
    clear_preview_cache()


@pytest.fixture
def card_fakes() -> tuple[FakeRepo, FakeQueue]:
    return FakeRepo(), FakeQueue()


@pytest.fixture
def deps(deps: BotDeps, card_fakes: tuple[FakeRepo, FakeQueue]) -> BotDeps:
    """The shared deps with cards wired, switched on, and a Mini App URL with a trailing /."""
    repo, queue = card_fakes
    ports = CardPorts(
        repo=repo,
        budget=FakeBudget(),
        queue=queue,
        moderator=FakeModerator(),
        clock=lambda: FIXED_MOMENT,
    )
    return dataclasses.replace(
        deps,
        settings=deps.settings.model_copy(update={"miniapp_url": MINIAPP_URL}),
        newyear_ports=ports,
        newyear_policy=NewYearCardPolicy(enabled=True),
    )


@pytest.fixture
def animated(session: RecordingSession) -> RecordingSession:
    """Telegram answers a send/edit of an animation with a message carrying its file_id."""
    message = Message(
        message_id=500,
        date=FIXED_MOMENT,
        chat=Chat(id=CHAT_ID, type="private"),
        from_user=User(id=BOT_ID, is_bot=True, first_name="Bayram"),
        animation=Animation(
            file_id=ANIMATION_FILE_ID,
            file_unique_id="uniq",
            width=540,
            height=675,
            duration=4,
        ),
    )
    session.responses["SendAnimation"] = message
    session.responses["EditMessageMedia"] = message
    return session


class RequestRecorder:
    """Stands in for ``request_card``: records the request, answers what it is told to."""

    def __init__(self) -> None:
        self.requests: list[CardRequest] = []
        self.answer: CardTicket | CardRefusal = CardRefusal(CardRefusalCode.UNAVAILABLE)

    async def __call__(
        self, req: CardRequest, ports: CardPorts, policy: NewYearCardPolicy
    ) -> CardTicket | CardRefusal:
        self.requests.append(req)
        return self.answer


@pytest.fixture
def recorder(monkeypatch: pytest.MonkeyPatch) -> RequestRecorder:
    rec = RequestRecorder()
    monkeypatch.setattr(newyear_handlers, "request_card", rec)
    return rec


def _named(session: RecordingSession, name: str) -> list[Any]:
    """The recorded calls of one method, typed loosely so their fields can be read."""
    return list(session.named(name))


def _ny(action: NewYearAction, style_id: str) -> str:
    return NewYearCB(action=action, style=style_id).pack()


def _styles_in(markup: Any, action: NewYearAction) -> list[str]:
    assert isinstance(markup, InlineKeyboardMarkup)
    found = []
    for row in markup.inline_keyboard:
        for button in row:
            data = button.callback_data or ""
            if data.startswith("ny:"):
                unpacked = NewYearCB.unpack(data)
                if unpacked.action is action:
                    found.append(unpacked.style)
    return found


async def _open(dispatcher: Dispatcher, bot: Bot) -> None:
    await complete_onboarding(dispatcher, bot, language=Language.EN)
    await tap(dispatcher, bot, "menu.newyear", Language.EN)


async def _to_sender_step(dispatcher: Dispatcher, bot: Bot, style_id: str = "s07") -> None:
    await _open(dispatcher, bot)
    await press(dispatcher, bot, _ny(NewYearAction.PICK, style_id))
    await send(dispatcher, bot, "Kamola")


# ---------------------------------------------------------------------------
# The carousel
# ---------------------------------------------------------------------------
async def test_the_menu_button_sends_an_animation_with_the_carousel_keyboard(
    dispatcher: Dispatcher, bot: Bot, animated: RecordingSession, state: FSMContext
) -> None:
    await _open(dispatcher, bot)

    sent = animated.last_named("SendAnimation")
    assert isinstance(sent, SendAnimation)
    assert isinstance(sent.animation, FSInputFile)
    assert (sent.width, sent.height) == (540, 675)
    first = CATALOGUE[0]
    assert first.titles["en"] in (sent.caption or "")
    assert f"1/{len(CATALOGUE)}" in (sent.caption or "")
    assert _styles_in(sent.reply_markup, NewYearAction.PICK) == [first.id]
    assert (await state.get_data())[NEWYEAR_PREVIEW_MESSAGE_ID_KEY] == 500


async def test_the_web_app_button_has_no_double_slash(
    dispatcher: Dispatcher, bot: Bot, animated: RecordingSession
) -> None:
    await _open(dispatcher, bot)

    markup = animated.last_named("SendAnimation").reply_markup
    urls = [b.web_app.url for row in markup.inline_keyboard for b in row if b.web_app]
    assert urls == ["https://app.example/tabriknomalar"]


async def test_next_and_prev_edit_the_media_and_wrap_around(
    dispatcher: Dispatcher, bot: Bot, animated: RecordingSession
) -> None:
    await _open(dispatcher, bot)

    await press(dispatcher, bot, _ny(NewYearAction.SHOW, STYLE_IDS[1]))
    edit = animated.last_named("EditMessageMedia")
    assert isinstance(edit, EditMessageMedia)
    assert _styles_in(edit.reply_markup, NewYearAction.PICK) == [STYLE_IDS[1]]
    assert _styles_in(edit.reply_markup, NewYearAction.SHOW) == [STYLE_IDS[0], STYLE_IDS[2]]

    # ◀️ from the first card lands on the last, whose ▶️ is the first again.
    await press(dispatcher, bot, _ny(NewYearAction.SHOW, STYLE_IDS[-1]))
    edit = animated.last_named("EditMessageMedia")
    assert _styles_in(edit.reply_markup, NewYearAction.SHOW) == [STYLE_IDS[-2], STYLE_IDS[0]]
    assert (edit.media.width, edit.media.height) == (540, 675)


async def test_a_second_visit_reuses_the_cached_file_id(
    dispatcher: Dispatcher, bot: Bot, animated: RecordingSession
) -> None:
    await _open(dispatcher, bot)
    await press(dispatcher, bot, _ny(NewYearAction.SHOW, STYLE_IDS[1]))
    assert isinstance(animated.last_named("EditMessageMedia").media.media, FSInputFile)

    await press(dispatcher, bot, _ny(NewYearAction.SHOW, STYLE_IDS[1]))
    assert animated.last_named("EditMessageMedia").media.media == ANIMATION_FILE_ID

    await press(dispatcher, bot, _ny(NewYearAction.SHOW, STYLE_IDS[0]))
    assert animated.last_named("EditMessageMedia").media.media == ANIMATION_FILE_ID


async def test_a_message_that_cannot_be_edited_falls_back_to_a_new_carousel(
    dispatcher: Dispatcher, bot: Bot, animated: RecordingSession
) -> None:
    await _open(dispatcher, bot)
    sends_before = len(_named(animated, "SendAnimation"))
    animated.failures_once["EditMessageMedia"] = TelegramBadRequest(
        method=EditMessageText(chat_id=CHAT_ID, text="x"),
        message="Bad Request: message to edit not found",
    )

    await press(dispatcher, bot, _ny(NewYearAction.SHOW, STYLE_IDS[3]))

    sends = _named(animated, "SendAnimation")
    assert len(sends) == sends_before + 1
    assert _styles_in(sends[-1].reply_markup, NewYearAction.PICK) == [STYLE_IDS[3]]


async def test_message_is_not_modified_is_swallowed(
    dispatcher: Dispatcher, bot: Bot, animated: RecordingSession
) -> None:
    await _open(dispatcher, bot)
    sends_before = len(_named(animated, "SendAnimation"))
    messages_before = len(_named(animated, "SendMessage"))
    animated.failures_once["EditMessageMedia"] = TelegramBadRequest(
        method=EditMessageText(chat_id=CHAT_ID, text="x"),
        message="Bad Request: message is not modified",
    )

    await press(dispatcher, bot, _ny(NewYearAction.SHOW, STYLE_IDS[0]))

    assert len(_named(animated, "SendAnimation")) == sends_before
    assert len(_named(animated, "SendMessage")) == messages_before


async def test_an_unknown_style_says_gone_and_redraws_the_first_card(
    dispatcher: Dispatcher, bot: Bot, animated: RecordingSession
) -> None:
    await _open(dispatcher, bot)

    await press(dispatcher, bot, _ny(NewYearAction.PICK, "s22"))

    texts = [call.text for call in _named(animated, "SendMessage")]
    assert translate("newyear.gone", Language.EN) in texts
    assert _styles_in(animated.last_named("SendAnimation").reply_markup, NewYearAction.PICK) == [
        STYLE_IDS[0]
    ]


async def test_cards_not_wired_answer_unavailable(
    deps: BotDeps, session: RecordingSession, bot: Bot
) -> None:
    dispatcher = build_dispatcher(
        dataclasses.replace(deps, newyear_ports=None), storage=MemoryStorage()
    )

    await _open(dispatcher, bot)

    assert not _named(session, "SendAnimation")
    texts = [call.text for call in _named(session, "SendMessage")]
    assert translate("newyear.unavailable", Language.EN) in texts
    # ... and a fresh menu WITHOUT the 🎄 button replaces the stale pinned one (§2.13).
    menu = session.last_named("SendMessage")
    labels = [b.text for row in menu.reply_markup.keyboard for b in row]
    assert translate("menu.newyear", Language.EN) not in labels


async def test_close_retires_the_carousel_and_shows_the_menu(
    dispatcher: Dispatcher, bot: Bot, animated: RecordingSession, state: FSMContext
) -> None:
    await _open(dispatcher, bot)

    await press(dispatcher, bot, _ny(NewYearAction.CLOSE, NEWYEAR_NO_STYLE))

    deleted = [call.message_id for call in _named(animated, "DeleteMessage")]
    assert 500 in deleted
    assert (await state.get_data()).get(NEWYEAR_PREVIEW_MESSAGE_ID_KEY) is None
    assert animated.last_named("SendMessage").reply_markup is not None


# ---------------------------------------------------------------------------
# Name entry
# ---------------------------------------------------------------------------
async def test_pick_deletes_the_carousel_and_asks_for_the_name(
    dispatcher: Dispatcher, bot: Bot, animated: RecordingSession, state: FSMContext
) -> None:
    await _open(dispatcher, bot)

    await press(dispatcher, bot, _ny(NewYearAction.PICK, "s07"))

    assert 500 in [call.message_id for call in _named(animated, "DeleteMessage")]
    title = next(c for c in CATALOGUE if c.id == "s07").titles["en"]
    assert animated.last_screen.text == translate("newyear.ask_name", Language.EN, title=title)
    assert _styles_in(animated.last_screen.reply_markup, NewYearAction.AGAIN) == ["s07"]
    assert await state.get_state() == NewYearCard.name.state
    assert (await state.get_data())[NEWYEAR_STYLE_KEY] == "s07"


@pytest.mark.parametrize("typed", ["/whatever", "menu.balance"])
async def test_a_command_or_menu_label_at_the_name_step_is_not_stored(
    dispatcher: Dispatcher, bot: Bot, animated: RecordingSession, state: FSMContext, typed: str
) -> None:
    await _open(dispatcher, bot)
    await press(dispatcher, bot, _ny(NewYearAction.PICK, "s07"))

    if typed.startswith("menu."):
        await tap(dispatcher, bot, typed, Language.EN)
    else:
        await send(dispatcher, bot, typed)

    data = await state.get_data()
    assert data.get(NEWYEAR_RECIPIENT_KEY) is None
    assert await state.get_state() != NewYearCard.sender.state


async def test_a_non_text_message_asks_for_letters(
    dispatcher: Dispatcher, bot: Bot, animated: RecordingSession
) -> None:
    await _open(dispatcher, bot)
    await press(dispatcher, bot, _ny(NewYearAction.PICK, "s07"))

    await dispatcher.feed_update(bot, Update(update_id=9_100, message=make_non_text_message()))

    assert animated.last_named("SendMessage").text == translate("newyear.type_letters", Language.EN)


def test_the_refusal_keys_cover_every_reason() -> None:
    assert set(NEWYEAR_NAME_REFUSED_KEYS) == set(NameRefusal)
    for reason, key in NEWYEAR_NAME_REFUSED_KEYS.items():
        assert key == f"newyear.name_refused.{reason.value}"


@pytest.mark.parametrize(
    ("typed", "reason"),
    [
        ("   ", NameRefusal.EMPTY),
        ("A", NameRefusal.TOO_SHORT),
        ("Abcdefghijklmnopqrstuvwxyz", NameRefusal.TOO_LONG),
        ("Anna Bob Cid Dan Eve", NameRefusal.TOO_MANY_WORDS),
        ("Anna2", NameRefusal.BAD_CHARS),
        ("Аnna", NameRefusal.MIXED_SCRIPT),  # Cyrillic А
        ("t.me/abc", NameRefusal.LINK),
    ],
)
async def test_a_refused_name_is_said_and_the_step_stays(
    dispatcher: Dispatcher,
    bot: Bot,
    animated: RecordingSession,
    state: FSMContext,
    typed: str,
    reason: NameRefusal,
) -> None:
    await _open(dispatcher, bot)
    await press(dispatcher, bot, _ny(NewYearAction.PICK, "s07"))

    await send(dispatcher, bot, typed)

    assert animated.last_named("SendMessage").text == translate(
        NEWYEAR_NAME_REFUSED_KEYS[reason], Language.EN
    )
    assert await state.get_state() == NewYearCard.name.state


async def test_a_good_name_moves_to_the_sender_step(
    dispatcher: Dispatcher, bot: Bot, animated: RecordingSession, state: FSMContext
) -> None:
    await _to_sender_step(dispatcher, bot)

    assert await state.get_state() == NewYearCard.sender.state
    assert (await state.get_data())[NEWYEAR_RECIPIENT_KEY] == "Kamola"
    assert animated.last_screen.text == translate("newyear.ask_sender", Language.EN)


# ---------------------------------------------------------------------------
# Submit
# ---------------------------------------------------------------------------
async def test_skip_sender_requests_the_card_with_no_signature(
    dispatcher: Dispatcher,
    bot: Bot,
    animated: RecordingSession,
    state: FSMContext,
    recorder: RequestRecorder,
) -> None:
    await _to_sender_step(dispatcher, bot)

    await press(dispatcher, bot, _ny(NewYearAction.SKIP_SENDER, NEWYEAR_NO_STYLE))

    [req] = recorder.requests
    progress = next(
        call
        for call in _named(animated, "SendMessage")
        if call.text == translate("newyear.rendering", Language.EN)
    )
    assert req.sender_raw is None
    assert req.owner_key == f"tg:{USER_ID}"
    assert req.telegram_user_id == USER_ID
    assert req.ui_language is Language.EN
    assert req.channel == "bot"
    assert req.style_id == "s07"
    assert req.recipient_raw == "Kamola"
    assert req.deliver_chat_id == CHAT_ID
    assert req.progress_message_id is not None
    assert isinstance(progress, SendMessage)
    assert await state.get_state() is None
    data = await state.get_data()
    for key in (NEWYEAR_STYLE_KEY, NEWYEAR_RECIPIENT_KEY, NEWYEAR_PARKED_STATE_KEY):
        assert key not in data


async def test_a_typed_signature_is_passed_on(
    dispatcher: Dispatcher, bot: Bot, animated: RecordingSession, recorder: RequestRecorder
) -> None:
    await _to_sender_step(dispatcher, bot)

    await send(dispatcher, bot, "Aziz")

    [req] = recorder.requests
    assert req.sender_raw == "Aziz"


_RESETS = datetime(2026, 3, 21, 19, 0, tzinfo=UTC)  # 00:00 in Tashkent


@pytest.mark.parametrize(
    ("refusal", "expected"),
    [
        (
            CardRefusal(CardRefusalCode.DAILY_LIMIT, limit=5, resets_at=_RESETS),
            ("newyear.cap_reached", {"limit": 5, "time": "00:00"}),
        ),
        (CardRefusal(CardRefusalCode.BUSY), ("newyear.busy", {})),
        (CardRefusal(CardRefusalCode.RESENT_RECENTLY), ("newyear.just_sent", {})),
        (CardRefusal(CardRefusalCode.QUEUE_FULL), ("newyear.queue_full", {})),
        (CardRefusal(CardRefusalCode.DISABLED), ("newyear.unavailable", {})),
        (CardRefusal(CardRefusalCode.PRICED), ("newyear.unavailable", {})),
        (
            CardRefusal(CardRefusalCode.NAME, field="recipient", reason=NameRefusal.NOT_ALLOWED),
            ("newyear.name_refused.not_allowed", {}),
        ),
    ],
)
async def test_a_refusal_edits_the_progress_message(
    dispatcher: Dispatcher,
    bot: Bot,
    animated: RecordingSession,
    recorder: RequestRecorder,
    refusal: CardRefusal,
    expected: tuple[str, dict[str, Any]],
) -> None:
    recorder.answer = refusal
    await _to_sender_step(dispatcher, bot)

    await press(dispatcher, bot, _ny(NewYearAction.SKIP_SENDER, NEWYEAR_NO_STYLE))

    edit = animated.last_named("EditMessageText")
    assert isinstance(edit, EditMessageText)
    assert edit.message_id == recorder.requests[0].progress_message_id
    key, kwargs = expected
    assert edit.text == translate(key, Language.EN, **kwargs)


async def test_the_real_service_queues_the_card_for_this_chat(
    dispatcher: Dispatcher,
    bot: Bot,
    animated: RecordingSession,
    card_fakes: tuple[FakeRepo, FakeQueue],
) -> None:
    """No recorder: ``request_card`` over CORE's fakes inserts one row and enqueues it."""
    repo, queue = card_fakes
    await _to_sender_step(dispatcher, bot)

    await press(dispatcher, bot, _ny(NewYearAction.SKIP_SENDER, NEWYEAR_NO_STYLE))

    [(card_id, chat_id, progress_id)] = queue.enqueued
    assert chat_id == CHAT_ID
    assert progress_id is not None
    row = repo.rows[card_id]
    assert row.recipient_name == "Kamola"
    assert row.sender_name is None
    assert row.owner_key == f"tg:{USER_ID}"


# ---------------------------------------------------------------------------
# A parked song draft is never touched
# ---------------------------------------------------------------------------
async def test_a_parked_wizard_draft_survives_a_whole_card(
    dispatcher: Dispatcher,
    bot: Bot,
    animated: RecordingSession,
    state: FSMContext,
    recorder: RequestRecorder,
) -> None:
    await walk_to_name(dispatcher, bot)
    parked_state = await state.get_state()
    draft = (await state.get_data())[DRAFT_KEY]
    assert parked_state == Wizard.name.state

    await tap(dispatcher, bot, "menu.newyear", Language.EN)
    await press(dispatcher, bot, _ny(NewYearAction.PICK, "s07"))
    await send(dispatcher, bot, "Kamola")
    await press(dispatcher, bot, _ny(NewYearAction.SKIP_SENDER, NEWYEAR_NO_STYLE))

    assert len(recorder.requests) == 1
    assert await state.get_state() == parked_state
    assert (await state.get_data())[DRAFT_KEY] == draft


@pytest.mark.parametrize("leave", ["close", "back_to_cards", "menu_label"])
async def test_a_parked_wizard_draft_survives_a_cancelled_card(
    dispatcher: Dispatcher,
    bot: Bot,
    animated: RecordingSession,
    state: FSMContext,
    leave: str,
) -> None:
    await walk_to_name(dispatcher, bot)
    draft = (await state.get_data())[DRAFT_KEY]
    await tap(dispatcher, bot, "menu.newyear", Language.EN)
    await press(dispatcher, bot, _ny(NewYearAction.PICK, "s07"))
    assert await state.get_state() == NewYearCard.name.state

    if leave == "close":
        await press(dispatcher, bot, _ny(NewYearAction.CLOSE, NEWYEAR_NO_STYLE))
    elif leave == "back_to_cards":
        await press(dispatcher, bot, _ny(NewYearAction.AGAIN, "s07"))
    else:
        await tap(dispatcher, bot, "menu.help", Language.EN)

    assert await state.get_state() == Wizard.name.state
    data = await state.get_data()
    assert data[DRAFT_KEY] == draft
    assert NEWYEAR_PARKED_STATE_KEY not in data


async def test_a_submitting_customer_gets_no_card_handling(
    dispatcher: Dispatcher, bot: Bot, animated: RecordingSession, state: FSMContext
) -> None:
    await complete_onboarding(dispatcher, bot, language=Language.EN)
    # A song genuinely in flight: ``handlers.submitting`` tells that apart by the order id.
    await state.set_state(Wizard.submitting)
    await state.update_data({ORDER_ID_KEY: str(uuid4())})
    animated.clear()

    await dispatcher.feed_update(bot, callback_update(_ny(NewYearAction.SHOW, STYLE_IDS[1])))
    await dispatcher.feed_update(bot, callback_update(_ny(NewYearAction.PICK, "s07")))

    assert not _named(animated, "SendAnimation")
    assert not _named(animated, "EditMessageMedia")
    assert await state.get_state() == Wizard.submitting.state


# ---------------------------------------------------------------------------
# Rule 6 (the denylist) is answered at the step that can be retyped
# ---------------------------------------------------------------------------
def _deny(deps: BotDeps, *words: str) -> None:
    assert deps.newyear_ports is not None
    moderator = deps.newyear_ports.moderator
    assert isinstance(moderator, FakeModerator)
    moderator.denied = frozenset(words)


async def test_a_denylisted_recipient_is_refused_at_the_name_step(
    dispatcher: Dispatcher,
    bot: Bot,
    deps: BotDeps,
    animated: RecordingSession,
    state: FSMContext,
    recorder: RequestRecorder,
) -> None:
    _deny(deps, "Badword")
    await walk_to_name(dispatcher, bot)
    await tap(dispatcher, bot, "menu.newyear", Language.EN)
    await press(dispatcher, bot, _ny(NewYearAction.PICK, "s07"))

    await send(dispatcher, bot, "Badword")

    assert animated.last_named("SendMessage").text == translate(
        "newyear.name_refused.not_allowed", Language.EN
    )
    assert await state.get_state() == NewYearCard.name.state
    assert recorder.requests == []
    # the retyped name is taken as the card's, not as the parked wizard's answer
    await send(dispatcher, bot, "Kamola")
    assert await state.get_state() == NewYearCard.sender.state


async def test_a_denylisted_sender_is_refused_at_the_sender_step(
    dispatcher: Dispatcher,
    bot: Bot,
    deps: BotDeps,
    animated: RecordingSession,
    state: FSMContext,
    recorder: RequestRecorder,
) -> None:
    _deny(deps, "Badword")
    await _to_sender_step(dispatcher, bot)

    await send(dispatcher, bot, "Badword")

    assert animated.last_named("SendMessage").text == translate(
        "newyear.name_refused.not_allowed", Language.EN
    )
    assert await state.get_state() == NewYearCard.sender.state
    assert recorder.requests == []


@pytest.mark.parametrize(
    ("field", "step"), [("recipient", NewYearCard.name), ("sender", NewYearCard.sender)]
)
async def test_a_name_refused_by_the_service_keeps_the_customer_on_that_step(
    dispatcher: Dispatcher,
    bot: Bot,
    animated: RecordingSession,
    state: FSMContext,
    recorder: RequestRecorder,
    field: str,
    step: Any,
) -> None:
    recorder.answer = CardRefusal(CardRefusalCode.NAME, field=field, reason=NameRefusal.NOT_ALLOWED)
    await walk_to_name(dispatcher, bot)
    await tap(dispatcher, bot, "menu.newyear", Language.EN)
    await press(dispatcher, bot, _ny(NewYearAction.PICK, "s07"))
    await send(dispatcher, bot, "Kamola")

    await send(dispatcher, bot, "Aziz")

    assert await state.get_state() == step.state
    assert (await state.get_data())[NEWYEAR_STYLE_KEY] == "s07"
