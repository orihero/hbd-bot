"""``bayram.bot.namevideo_delivery``: the worker-side delivery of a finished name video.

NEW_YEAR_NAME_VIDEO_SPEC §2.12, §7.2. A recording Telegram session and a real
``LocalFileStorage``: the video comes from ``storage.get`` as an upload, or from the cached
``file_id``; a rejected ``file_id`` is forgotten and the upload retried once.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.methods import EditMessageText, SendMessage, SendVideo
from aiogram.types import BufferedInputFile, Chat, Message, Video

from bayram.bot.i18n import translate
from bayram.bot.namevideo_callbacks import NameVideoAction, NameVideoCB
from bayram.bot.namevideo_delivery import (
    caption,
    deliver_failure,
    deliver_video,
    delivery_error_code,
    failure_copy,
)
from bayram.contracts import Language, is_err, is_ok
from bayram.namevideo.catalogue import CATALOGUE, caption_for
from bayram.namevideo.ports import MediaRow, VideoRow
from bayram.storage import LocalFileStorage, namevideo_key
from tests.test_bot.conftest import BOT_TOKEN, RecordingSession

NOW = datetime(2026, 12, 20, 10, 0, tzinfo=UTC)
USER = 1_000_999
TEMPLATE = CATALOGUE[0]
MP4 = b"\x00\x00\x00 ftypisom-video-bytes"
THUMB = b"\xff\xd8\xff-thumb"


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


def _video(**overrides: Any) -> VideoRow:
    values: dict[str, Any] = {
        "id": uuid4(),
        "owner_key": f"tg:{USER}",
        "telegram_user_id": USER,
        "channel": "bot",
        "template_id": TEMPLATE.id,
        "template_version": "v1",
        "lang": "uz",
        "ui_language": Language.UZ_LATN,
        "recipient_name": "Gʻuncha <b>",
        "cache_key": None,
        "has_photo": False,
        "status": "done",
        "failure_code": None,
        "failure_reason": None,
        "budget_day_index": None,
        "media_id": None,
        "delivery_requested_at": None,
        "delivered_at": None,
        "delivery_error": None,
        "finished_at": NOW,
        "expires_at": NOW + timedelta(days=30),
        "created_at": NOW,
    }
    values.update(overrides)
    return VideoRow(**values)


async def _media(storage: LocalFileStorage, *, file_id: str | None = None) -> MediaRow:
    media_id = uuid4()
    assert is_ok(
        await storage.put(namevideo_key(media_id, "video.mp4"), MP4, content_type="video/mp4")
    )
    assert is_ok(
        await storage.put(namevideo_key(media_id, "thumb.jpg"), THUMB, content_type="image/jpeg")
    )
    return MediaRow(
        id=media_id,
        cache_key=None,
        template_id=TEMPLATE.id,
        template_version="v1",
        lang="uz",
        photo_used=False,
        video_key=namevideo_key(media_id, "video.mp4"),
        poster_key=namevideo_key(media_id, "poster.jpg"),
        thumb_key=namevideo_key(media_id, "thumb.jpg"),
        video_sha256="a" * 64,
        poster_sha256="b" * 64,
        thumb_sha256="c" * 64,
        video_bytes=len(MP4),
        poster_bytes=1,
        thumb_bytes=len(THUMB),
        duration_ms=27_600,
        width=720,
        height=1280,
        tg_video_file_id=file_id,
        expires_at=NOW + timedelta(days=30),
        created_at=NOW,
    )


def _sent_video_answer(session: RecordingSession) -> None:
    session.responses["SendVideo"] = Message(
        message_id=500,
        date=NOW,
        chat=Chat(id=USER, type="private"),
        video=Video(file_id="video-id", file_unique_id="u1", width=720, height=1280, duration=28),
    )


async def test_an_upload_sends_the_video_with_thumbnail_and_returns_its_file_id(
    bot: Bot, session: RecordingSession, storage: LocalFileStorage
) -> None:
    _sent_video_answer(session)
    video = _video()
    media = await _media(storage)

    delivered = await deliver_video(bot, video, media, storage=storage, progress_message_id=41)

    assert is_ok(delivered)
    assert delivered.value == "video-id"
    sent = session.last_named("SendVideo")
    assert isinstance(sent, SendVideo)
    assert isinstance(sent.video, BufferedInputFile)
    assert sent.video.data == MP4
    assert isinstance(sent.thumbnail, BufferedInputFile)
    assert sent.thumbnail.data == THUMB
    assert (sent.width, sent.height, sent.duration, sent.supports_streaming) == (
        720,
        1280,
        28,
        True,
    )
    assert sent.caption == caption(video)
    assert "&lt;b&gt;" in (sent.caption or "")
    assert session.call_names == ("SendVideo", "DeleteMessage", "SendMessage")
    after = session.last_named("SendMessage")
    assert isinstance(after, SendMessage)
    assert after.text == translate("namevideo.after", Language.UZ_LATN, name="Gʻuncha &lt;b&gt;")
    buttons = [b.callback_data for row in after.reply_markup.inline_keyboard for b in row]  # type: ignore[union-attr]
    assert NameVideoCB(action=NameVideoAction.AGAIN, template=TEMPLATE.id).pack() in buttons


async def test_a_cached_file_id_is_sent_without_touching_storage(
    bot: Bot, session: RecordingSession, storage: LocalFileStorage
) -> None:
    media = await _media(storage, file_id="cached-id")

    delivered = await deliver_video(bot, _video(), media, storage=storage, progress_message_id=None)

    assert is_ok(delivered)
    sent = session.last_named("SendVideo")
    assert sent.video == "cached-id"
    assert sent.thumbnail is None
    assert "DeleteMessage" not in session.call_names


async def test_a_rejected_file_id_is_forgotten_and_uploaded_once(
    bot: Bot, session: RecordingSession, storage: LocalFileStorage
) -> None:
    media = await _media(storage, file_id="stale-id")
    session.failures_once["SendVideo"] = TelegramBadRequest(
        method=SendVideo(chat_id=USER, video="x"), message="Bad Request: wrong file identifier"
    )
    forgotten: list[UUID] = []

    async def forget(media_id: UUID) -> Any:
        forgotten.append(media_id)

    delivered = await deliver_video(
        bot, _video(), media, storage=storage, progress_message_id=None, forget_file_id=forget
    )

    assert is_ok(delivered)
    assert forgotten == [media.id]
    sends = session.named("SendVideo")
    assert len(sends) == 2
    last = sends[-1]
    assert isinstance(last, SendVideo)
    assert isinstance(last.video, BufferedInputFile)


@pytest.mark.parametrize(
    ("failure", "code"),
    [
        (
            TelegramForbiddenError(
                method=SendVideo(chat_id=USER, video="x"),
                message="Forbidden: bot was blocked by the user",
            ),
            "blocked",
        ),
        (
            TelegramBadRequest(
                method=SendVideo(chat_id=USER, video="x"), message="Bad Request: chat not found"
            ),
            "chat_not_found",
        ),
    ],
)
async def test_send_failures_are_classified(
    bot: Bot,
    session: RecordingSession,
    storage: LocalFileStorage,
    failure: Exception,
    code: str,
) -> None:
    session.failures["SendVideo"] = failure
    media = await _media(storage)

    delivered = await deliver_video(bot, _video(), media, storage=storage, progress_message_id=41)

    assert is_err(delivered)
    assert delivery_error_code(delivered.error) == code
    assert "DeleteMessage" not in session.call_names


async def test_missing_media_is_a_storage_error(
    bot: Bot, session: RecordingSession, storage: LocalFileStorage
) -> None:
    media = await _media(storage)
    assert is_ok(await storage.delete(media.video_key))

    delivered = await deliver_video(bot, _video(), media, storage=storage, progress_message_id=41)

    assert is_err(delivered)
    assert delivery_error_code(delivered.error) == "storage"
    assert session.named("SendVideo") == ()


def test_the_caption_uses_the_video_language_and_escapes_the_name() -> None:
    video = _video(recipient_name="A&B")
    assert caption(video) == caption_for(TEMPLATE, "uz").format(name="A&amp;B")


@pytest.mark.parametrize(
    ("code", "key", "retry"),
    [
        ("name", "namevideo.failed.name", True),
        ("photo", "namevideo.failed.photo", True),
        ("timeout", "namevideo.failed", True),
        ("render", "namevideo.failed", True),
        ("disabled", "namevideo.unavailable", False),
        ("unavailable", "namevideo.unavailable", False),
    ],
)
def test_failure_copy(code: str, key: str, retry: bool) -> None:
    assert failure_copy(_video(status="failed", failure_code=code)) == (key, retry)


async def test_a_failure_edits_the_progress_message_with_a_retry_button(
    bot: Bot, session: RecordingSession
) -> None:
    await deliver_failure(
        bot, _video(status="failed", failure_code="timeout"), progress_message_id=41
    )

    edit = session.last_named("EditMessageText")
    assert isinstance(edit, EditMessageText)
    assert edit.text == translate("namevideo.failed", Language.UZ_LATN)
    (row,) = edit.reply_markup.inline_keyboard  # type: ignore[union-attr]
    assert (
        row[0].callback_data
        == NameVideoCB(action=NameVideoAction.PICK, template=TEMPLATE.id).pack()
    )


async def test_a_failure_falls_back_to_a_new_message_and_never_raises(
    bot: Bot, session: RecordingSession
) -> None:
    session.failures["EditMessageText"] = TelegramBadRequest(
        method=EditMessageText(text="x"), message="Bad Request: message to edit not found"
    )

    await deliver_failure(
        bot, _video(status="failed", failure_code="disabled"), progress_message_id=41
    )

    sent = session.last_named("SendMessage")
    assert sent.text == translate("namevideo.unavailable", Language.UZ_LATN)
    assert sent.reply_markup is None
    session.failures["SendMessage"] = TelegramForbiddenError(
        method=SendMessage(chat_id=USER, text="x"), message="Forbidden: bot was blocked"
    )
    await deliver_failure(
        bot, _video(status="failed", failure_code="render"), progress_message_id=None
    )
