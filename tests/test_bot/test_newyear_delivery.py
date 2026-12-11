"""``bayram.bot.newyear_delivery``: the worker-side delivery of a finished New Year card.

NEW_YEAR_CARDS_SPEC §4.6, §7.2. CORE wrote this first version in phase 0; BOT owns it from
phase 1. A recording Telegram session and a real ``LocalFileStorage`` — media must come from
``storage.get`` as an upload, never from a path.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.methods import (
    DeleteMessage,
    EditMessageText,
    SendAnimation,
    SendMessage,
    SendPhoto,
)
from aiogram.types import Animation, BufferedInputFile, Chat, Message, PhotoSize

from bayram.bot.i18n import translate
from bayram.bot.newyear_callbacks import NewYearAction, NewYearCB
from bayram.bot.newyear_delivery import deliver_card, deliver_failure, delivery_error_code
from bayram.cards.catalogue import style
from bayram.cards.ports import CardRow
from bayram.contracts import Language, is_ok
from bayram.storage import LocalFileStorage, card_key
from tests.test_bot.conftest import BOT_TOKEN, RecordingSession

NOW = datetime(2026, 12, 20, 10, 0, tzinfo=UTC)
USER = 1_000_777
MP4 = b"\x00\x00\x00 ftypisom-card-bytes"
JPG = b"\xff\xd8\xff-card-still"


@pytest.fixture
def session() -> RecordingSession:
    return RecordingSession()


@pytest.fixture
def bot(session: RecordingSession) -> Bot:
    return Bot(
        token=BOT_TOKEN, session=session, default=DefaultBotProperties(parse_mode=ParseMode.HTML)
    )


@pytest.fixture
async def storage(tmp_path: Path) -> LocalFileStorage:
    return LocalFileStorage(tmp_path / "archive")


def _message(**extra: Any) -> Message:
    return Message(
        message_id=500,
        date=NOW,
        chat=Chat(id=USER, type="private"),
        **extra,
    )


def _answers(session: RecordingSession) -> None:
    session.responses["SendAnimation"] = _message(
        animation=Animation(
            file_id="anim-id", file_unique_id="u1", width=1080, height=1350, duration=4
        )
    )
    session.responses["SendPhoto"] = _message(
        photo=[
            PhotoSize(file_id="small", file_unique_id="p0", width=90, height=112),
            PhotoSize(file_id="photo-id", file_unique_id="p1", width=1080, height=1350),
        ]
    )


async def _done_card(
    storage: LocalFileStorage,
    *,
    name: str = "Gʻayrat aka",
    language: Language = Language.UZ_LATN,
    **overrides: Any,
) -> CardRow:
    card_id = uuid4()
    mp4_key = card_key(card_id, "card.mp4")
    jpg_key = card_key(card_id, "card.jpg")
    assert is_ok(await storage.put(mp4_key, MP4, content_type="video/mp4"))
    assert is_ok(await storage.put(jpg_key, JPG, content_type="image/jpeg"))
    fields: dict[str, Any] = {
        "id": card_id,
        "owner_key": f"tg:{USER}",
        "telegram_user_id": USER,
        "channel": "bot",
        "style_id": "s07",
        "locale": "uz_latn",
        "ui_language": language,
        "recipient_name": name,
        "sender_name": None,
        "render_hash": "a" * 64,
        "renderer_version": 1,
        "status": "done",
        "failure_code": None,
        "budget_day_index": 1,
        "mp4_key": mp4_key,
        "jpg_key": jpg_key,
        "gif_key": None,
        "mp4_sha256": "b" * 64,
        "jpg_sha256": "c" * 64,
        "gif_sha256": None,
        "mp4_bytes": len(MP4),
        "jpg_bytes": len(JPG),
        "gif_bytes": None,
        "tg_animation_file_id": None,
        "tg_photo_file_id": None,
        "delivery_requested_at": None,
        "delivered_at": None,
        "delivery_error": None,
        "finished_at": NOW,
        "expires_at": NOW + timedelta(days=30),
        "created_at": NOW,
    }
    fields.update(overrides)
    return CardRow(**fields)


async def test_the_card_then_the_still_then_the_progress_is_retired_then_another_is_offered(
    bot: Bot, session: RecordingSession, storage: LocalFileStorage
) -> None:
    # Arrange
    _answers(session)
    card = await _done_card(storage)

    # Act
    result = await deliver_card(bot, card, storage=storage, progress_message_id=77)

    # Assert
    assert is_ok(result)
    assert (result.value.animation_file_id, result.value.photo_file_id) == ("anim-id", "photo-id")
    assert session.call_names == ("SendAnimation", "SendPhoto", "DeleteMessage", "SendMessage")
    animation = session.last_named("SendAnimation")
    assert isinstance(animation, SendAnimation)
    assert (animation.chat_id, animation.width, animation.height) == (USER, 1080, 1350)
    assert isinstance(animation.animation, BufferedInputFile)
    assert animation.animation.data == MP4
    assert animation.animation.filename == "bayram-yangi-yil.mp4"
    photo = session.last_named("SendPhoto")
    assert isinstance(photo, SendPhoto)
    assert isinstance(photo.photo, BufferedInputFile)
    assert photo.photo.data == JPG
    assert photo.caption is None
    deleted = session.last_named("DeleteMessage")
    assert isinstance(deleted, DeleteMessage)
    assert deleted.message_id == 77
    after = session.last_named("SendMessage")
    assert isinstance(after, SendMessage)
    assert after.text == translate("newyear.after", Language.UZ_LATN, name="Gʻayrat aka")
    buttons = [b for row in after.reply_markup.inline_keyboard for b in row]  # type: ignore[union-attr]
    assert [b.callback_data for b in buttons] == [
        NewYearCB(action=NewYearAction.AGAIN, style="s07").pack(),
        NewYearCB(action=NewYearAction.CLOSE, style="-").pack(),
    ]


async def test_a_resend_uses_the_cached_file_ids_and_uploads_nothing(
    bot: Bot, session: RecordingSession, storage: LocalFileStorage
) -> None:
    card = await _done_card(storage, tg_animation_file_id="A", tg_photo_file_id="P")

    result = await deliver_card(bot, card, storage=storage, progress_message_id=None)

    assert is_ok(result)
    assert session.call_names == ("SendAnimation", "SendPhoto", "SendMessage")
    animation = session.last_named("SendAnimation")
    photo = session.last_named("SendPhoto")
    assert isinstance(animation, SendAnimation)
    assert isinstance(photo, SendPhoto)
    assert (animation.animation, photo.photo) == ("A", "P")
    assert (result.value.animation_file_id, result.value.photo_file_id) == ("A", "P")


async def test_the_caption_is_escaped_and_in_the_customers_ui_language(
    bot: Bot, session: RecordingSession, storage: LocalFileStorage
) -> None:
    card = await _done_card(storage, name="<b>Ann</b>", language=Language.RU)

    assert is_ok(await deliver_card(bot, card, storage=storage, progress_message_id=None))

    animation = session.last_named("SendAnimation")
    assert isinstance(animation, SendAnimation)
    found = style("s07")
    assert found is not None
    assert animation.caption == translate(
        "newyear.ready_caption", Language.RU, title=found.titles["ru"], name="<b>Ann</b>"
    )
    assert "&lt;b&gt;Ann&lt;/b&gt;" in (animation.caption or "")
    assert found.titles["ru"] in (animation.caption or "")


async def test_a_blocked_bot_is_an_err_with_code_blocked(
    bot: Bot, session: RecordingSession, storage: LocalFileStorage
) -> None:
    session.failures["SendAnimation"] = TelegramForbiddenError(
        method=SendAnimation(chat_id=USER, animation="x"),
        message="Forbidden: bot was blocked by the user",
    )
    card = await _done_card(storage)

    result = await deliver_card(bot, card, storage=storage, progress_message_id=5)

    assert not is_ok(result)
    assert delivery_error_code(result.error) == "blocked"
    assert "SendPhoto" not in session.call_names


async def test_a_missing_chat_and_a_missing_file_have_their_own_codes(
    bot: Bot, session: RecordingSession, storage: LocalFileStorage
) -> None:
    session.failures["SendAnimation"] = TelegramBadRequest(
        method=SendAnimation(chat_id=USER, animation="x"), message="Bad Request: chat not found"
    )
    card = await _done_card(storage)
    chat_missing = await deliver_card(bot, card, storage=storage, progress_message_id=None)

    session.failures.clear()
    absent = await _done_card(storage, mp4_key=card_key(uuid4(), "card.mp4"))
    storage_missing = await deliver_card(bot, absent, storage=storage, progress_message_id=None)

    assert not is_ok(chat_missing)
    assert delivery_error_code(chat_missing.error) == "chat_not_found"
    assert not is_ok(storage_missing)
    assert delivery_error_code(storage_missing.error) == "storage"


async def test_failure_edits_the_progress_message_into_a_retry(
    bot: Bot, session: RecordingSession, storage: LocalFileStorage
) -> None:
    card = await _done_card(storage, status="failed", failure_code="render")

    await deliver_failure(bot, card, progress_message_id=9)

    edit = session.last_named("EditMessageText")
    assert isinstance(edit, EditMessageText)
    assert edit.message_id == 9
    assert edit.text == translate("newyear.failed", Language.UZ_LATN)
    buttons = [b for row in edit.reply_markup.inline_keyboard for b in row]  # type: ignore[union-attr]
    assert [b.callback_data for b in buttons] == [
        NewYearCB(action=NewYearAction.PICK, style="s07").pack()
    ]


async def test_disabled_failure_says_unavailable_with_no_button_and_never_raises(
    bot: Bot, session: RecordingSession, storage: LocalFileStorage
) -> None:
    card = await _done_card(storage, status="failed", failure_code="disabled")
    session.failures["EditMessageText"] = TelegramBadRequest(
        method=EditMessageText(text="x"), message="Bad Request: message to edit not found"
    )
    session.failures["SendMessage"] = TelegramForbiddenError(
        method=SendMessage(chat_id=USER, text="x"), message="Forbidden: bot was blocked by the user"
    )

    await deliver_failure(bot, card, progress_message_id=9)  # swallowed

    sent = session.named("SendMessage")
    assert len(sent) == 1
    assert isinstance(sent[0], SendMessage)
    assert sent[0].text == translate("newyear.unavailable", Language.UZ_LATN)
    assert sent[0].reply_markup is None


def test_every_packed_callback_fits_telegrams_64_bytes() -> None:
    for action in NewYearAction:
        for style_id in ("s07", "s29", "-"):
            assert len(NewYearCB(action=action, style=style_id).pack().encode()) <= 64
