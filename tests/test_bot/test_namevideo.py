"""New Year name videos in the bot, end to end through the real dispatcher
(NEW_YEAR_NAME_VIDEO_SPEC §4, §7.3).

The carousel, the language, name and photo steps, the submit and every refusal are driven the
way a customer drives them and asserted on what reached Telegram. ``request_video`` is
CORE-PLATFORM's and tested there; it is replaced by a recorder here so each refusal can be
returned on demand, except in one test that runs the real service over the CORE fakes.

The asset root is a fake one in ``tmp_path`` (``tests.test_namevideo.fake_root``): three
templates offered (``qorbobo`` uz+ru with a photo slot, ``qorqiz`` uz only and no photo,
``yarim_tun`` uz+ru, no photo, name not spoken) and ``bughujon`` in the manifest but with no
master built, so it must never be shown.
"""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from aiogram import Bot, Dispatcher
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.methods import EditMessageMedia, EditMessageText, SendVideo
from aiogram.types import (
    Chat,
    Document,
    File,
    FSInputFile,
    InlineKeyboardMarkup,
    InputMediaVideo,
    Message,
    PhotoSize,
    Update,
    User,
    Video,
)

from bayram.bot.app import build_dispatcher
from bayram.bot.callbacks import NameVideoAction, NameVideoCB, NameVideoPayCB
from bayram.bot.deps import BotDeps
from bayram.bot.draft import DRAFT_KEY
from bayram.bot.fsm_keys import (
    NAMEVIDEO_LANG_KEY,
    NAMEVIDEO_PARKED_STATE_KEY,
    NAMEVIDEO_PREVIEW_MESSAGE_ID_KEY,
    NAMEVIDEO_RECIPIENT_KEY,
    NAMEVIDEO_TEMPLATE_KEY,
    ORDER_ID_KEY,
    TRACKING_KEYS,
)
from bayram.bot.handlers import namevideo as namevideo_handlers
from bayram.bot.handlers.namevideo import NAMEVIDEO_NAME_REFUSED_KEYS
from bayram.bot.i18n import translate
from bayram.bot.namevideo_callbacks import NAMEVIDEO_NO_TEMPLATE
from bayram.bot.namevideo_screens import clear_preview_cache
from bayram.bot.states import NameVideo, Wizard
from bayram.cards.text import NameRefusal
from bayram.contracts import Language
from bayram.namevideo.catalogue import entry
from bayram.namevideo.offer import OfferReader
from bayram.namevideo.policy import NameVideoPolicy
from bayram.namevideo.service import (
    PhotoUpload,
    VideoPorts,
    VideoRefusal,
    VideoRefusalCode,
    VideoRequest,
    VideoTicket,
)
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
from tests.test_namevideo.fake_root import write_root
from tests.test_namevideo.fakes import AllowAll, DenyWord, FakeBudget, FakeQueue, FakeRepo
from tests.test_namevideo.fakes import FakePurchases as FakeNameVideoPurchases

VIDEO_FILE_ID = "video-file-id-1"
MINIAPP_URL = "https://app.example/"
PHOTO_PATH = "photos/recipient.jpg"
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 4096
OFFERED = ("qorbobo", "qorqiz", "yarim_tun")


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------
@pytest.fixture(autouse=True)
def _fresh_preview_cache() -> Iterator[None]:
    clear_preview_cache()
    yield
    clear_preview_cache()


@pytest.fixture
def asset_root(tmp_path: Path) -> Path:
    return write_root(
        tmp_path / "newyear",
        {
            "qorbobo": {"version": "v1", "languages": ["uz", "ru"], "takesPhoto": True},
            "qorqiz": {"version": "v1", "languages": ["uz"], "takesPhoto": False},
            "bughujon": {"version": "v1", "languages": ["uz"], "takesPhoto": True},
            "yarim_tun": {
                "version": "v1",
                "languages": ["uz", "ru"],
                "takesPhoto": False,
                "speaksName": False,
            },
        },
        skip_master=[("bughujon", "uz")],
    )


@pytest.fixture
def video_fakes() -> tuple[FakeRepo, FakeQueue]:
    return FakeRepo(), FakeQueue()


@pytest.fixture
def deps(deps: BotDeps, video_fakes: tuple[FakeRepo, FakeQueue], asset_root: Path) -> BotDeps:
    """The shared deps with name videos wired, switched on, and a Mini App URL with a /."""
    repo, queue = video_fakes
    reader = OfferReader(asset_root, ttl_s=0.0)
    ports = VideoPorts(
        repo=repo,
        budget=FakeBudget(),
        queue=queue,
        moderator=AllowAll(),
        offer=reader.current,
        clock=lambda: FIXED_MOMENT,
    )
    return dataclasses.replace(
        deps,
        settings=deps.settings.model_copy(update={"miniapp_url": MINIAPP_URL}),
        namevideo_ports=ports,
        namevideo_policy=NameVideoPolicy(enabled=True),
        namevideo_offer=reader,
    )


@pytest.fixture
def videoed(session: RecordingSession) -> RecordingSession:
    """Telegram answers a send/edit of a video with a message carrying its file_id."""
    message = Message(
        message_id=500,
        date=FIXED_MOMENT,
        chat=Chat(id=CHAT_ID, type="private"),
        from_user=User(id=BOT_ID, is_bot=True, first_name="Bayram"),
        video=Video(
            file_id=VIDEO_FILE_ID, file_unique_id="uniq", width=360, height=640, duration=20
        ),
    )
    session.responses["SendVideo"] = message
    session.responses["EditMessageMedia"] = message
    session.responses["GetFile"] = File(
        file_id="photo-file", file_unique_id="photo-uniq", file_path=PHOTO_PATH
    )
    session.files[PHOTO_PATH] = JPEG
    return session


class RequestRecorder:
    """Stands in for ``request_video``: records the request, answers what it is told to."""

    def __init__(self) -> None:
        self.requests: list[VideoRequest] = []
        self.answer: VideoTicket | VideoRefusal = VideoTicket(
            uuid4(), cached=False, status="queued"
        )

    async def __call__(
        self, req: VideoRequest, ports: VideoPorts, policy: NameVideoPolicy
    ) -> VideoTicket | VideoRefusal:
        self.requests.append(req)
        return self.answer


@pytest.fixture
def recorder(monkeypatch: pytest.MonkeyPatch) -> RequestRecorder:
    rec = RequestRecorder()
    monkeypatch.setattr(namevideo_handlers, "request_video", rec)
    return rec


def _named(session: RecordingSession, name: str) -> list[Any]:
    return list(session.named(name))


def _nv(action: NameVideoAction, template: str, lang: str = "-") -> str:
    return NameVideoCB(action=action, template=template, lang=lang).pack()


def _in(markup: Any, action: NameVideoAction) -> list[NameVideoCB]:
    assert isinstance(markup, InlineKeyboardMarkup)
    found = []
    for row in markup.inline_keyboard:
        for button in row:
            data = button.callback_data or ""
            if data.startswith("nv:"):
                unpacked = NameVideoCB.unpack(data)
                if unpacked.action is action:
                    found.append(unpacked)
    return found


def _templates_in(markup: Any, action: NameVideoAction) -> list[str]:
    return [cb.template for cb in _in(markup, action)]


def _photo_update(
    *, width: int = 800, height: int = 1000, file_size: int | None = 50_000
) -> Update:
    return Update(
        update_id=9_200 + width,
        message=Message(
            message_id=30,
            date=FIXED_MOMENT,
            chat=Chat(id=CHAT_ID, type="private"),
            from_user=User(id=USER_ID, is_bot=False, first_name="Dilnoza"),
            photo=[
                PhotoSize(file_id="small", file_unique_id="s", width=90, height=110),
                PhotoSize(
                    file_id="photo-file",
                    file_unique_id="p",
                    width=width,
                    height=height,
                    file_size=file_size,
                ),
            ],
        ),
    )


def _document_update(mime: str, *, file_size: int = 50_000) -> Update:
    return Update(
        update_id=9_300,
        message=Message(
            message_id=31,
            date=FIXED_MOMENT,
            chat=Chat(id=CHAT_ID, type="private"),
            from_user=User(id=USER_ID, is_bot=False, first_name="Dilnoza"),
            document=Document(
                file_id="photo-file", file_unique_id="d", mime_type=mime, file_size=file_size
            ),
        ),
    )


async def _open(dispatcher: Dispatcher, bot: Bot) -> None:
    await complete_onboarding(dispatcher, bot, language=Language.EN)
    await tap(dispatcher, bot, "menu.namevideo", Language.EN)


async def _to_photo_step(dispatcher: Dispatcher, bot: Bot) -> None:
    await _open(dispatcher, bot)
    await press(dispatcher, bot, _nv(NameVideoAction.PICK, "qorbobo"))
    await press(dispatcher, bot, _nv(NameVideoAction.LANG, "qorbobo", "uz"))
    await send(dispatcher, bot, "Kamola")


async def _assert_no_bytes_in_fsm(state: FSMContext) -> None:
    """§4.3: FSM data (Redis) never holds photo bytes or a photo file_id."""
    data = await state.get_data()
    blob = json.dumps(data, default=str)
    assert "photo-file" not in blob
    assert not any(isinstance(value, bytes | bytearray) for value in data.values())


# ---------------------------------------------------------------------------
# The carousel
# ---------------------------------------------------------------------------
async def test_the_menu_button_sends_a_video_with_the_carousel_keyboard(
    dispatcher: Dispatcher, bot: Bot, videoed: RecordingSession, state: FSMContext
) -> None:
    await _open(dispatcher, bot)

    sent = videoed.last_named("SendVideo")
    assert isinstance(sent, SendVideo)
    assert isinstance(sent.video, FSInputFile)
    assert Path(str(sent.video.path)).name.startswith("qorbobo-v1-uz-")
    assert (sent.width, sent.height) == (360, 640)
    assert sent.supports_streaming is True
    title = entry("qorbobo").titles["en"]  # type: ignore[union-attr]
    assert title in (sent.caption or "")
    assert f"1/{len(OFFERED)}" in (sent.caption or "")
    assert translate("namevideo.carousel.hint_photo", Language.EN) in (sent.caption or "")
    assert _templates_in(sent.reply_markup, NameVideoAction.PICK) == ["qorbobo"]
    assert (await state.get_data())[NAMEVIDEO_PREVIEW_MESSAGE_ID_KEY] == 500


async def test_a_russian_customer_sees_the_russian_preview(
    dispatcher: Dispatcher, bot: Bot, videoed: RecordingSession
) -> None:
    await complete_onboarding(dispatcher, bot, language=Language.RU)
    await tap(dispatcher, bot, "menu.namevideo", Language.RU)

    sent = videoed.last_named("SendVideo")
    assert Path(str(sent.video.path)).name.startswith("qorbobo-v1-ru-")


async def test_the_web_app_button_has_no_double_slash(
    dispatcher: Dispatcher, bot: Bot, videoed: RecordingSession
) -> None:
    await _open(dispatcher, bot)

    markup = videoed.last_named("SendVideo").reply_markup
    urls = [b.web_app.url for row in markup.inline_keyboard for b in row if b.web_app]
    assert urls == ["https://app.example/yangi-yil-tabriklari"]


async def test_next_and_prev_wrap_over_the_offered_templates_only(
    dispatcher: Dispatcher, bot: Bot, videoed: RecordingSession
) -> None:
    await _open(dispatcher, bot)
    first = videoed.last_named("SendVideo")
    assert _templates_in(first.reply_markup, NameVideoAction.SHOW) == ["yarim_tun", "qorqiz"]

    await press(dispatcher, bot, _nv(NameVideoAction.SHOW, "qorqiz"))
    edit = videoed.last_named("EditMessageMedia")
    assert isinstance(edit, EditMessageMedia)
    # bughujon has no master on this host: qorqiz steps straight to yarim_tun.
    assert _templates_in(edit.reply_markup, NameVideoAction.SHOW) == ["qorbobo", "yarim_tun"]
    assert isinstance(edit.media, InputMediaVideo)
    assert (edit.media.width, edit.media.height) == (360, 640)
    assert f"2/{len(OFFERED)}" in (edit.media.caption or "")

    await press(dispatcher, bot, _nv(NameVideoAction.SHOW, "yarim_tun"))
    edit = videoed.last_named("EditMessageMedia")
    assert _templates_in(edit.reply_markup, NameVideoAction.SHOW) == ["qorqiz", "qorbobo"]
    # yarim_tun draws the name but does not speak it, and takes no photo.
    assert translate("namevideo.carousel.hint_drawn", Language.EN) in (edit.media.caption or "")
    assert translate("namevideo.carousel.hint_photo", Language.EN) not in (edit.media.caption or "")


async def test_a_second_visit_reuses_the_cached_file_id(
    dispatcher: Dispatcher, bot: Bot, videoed: RecordingSession
) -> None:
    await _open(dispatcher, bot)
    await press(dispatcher, bot, _nv(NameVideoAction.SHOW, "qorqiz"))
    assert isinstance(videoed.last_named("EditMessageMedia").media.media, FSInputFile)

    await press(dispatcher, bot, _nv(NameVideoAction.SHOW, "qorqiz"))
    assert videoed.last_named("EditMessageMedia").media.media == VIDEO_FILE_ID


async def test_a_message_that_cannot_be_edited_falls_back_to_a_new_carousel(
    dispatcher: Dispatcher, bot: Bot, videoed: RecordingSession
) -> None:
    await _open(dispatcher, bot)
    sends_before = len(_named(videoed, "SendVideo"))
    videoed.failures_once["EditMessageMedia"] = TelegramBadRequest(
        method=EditMessageText(chat_id=CHAT_ID, text="x"),
        message="Bad Request: message to edit not found",
    )

    await press(dispatcher, bot, _nv(NameVideoAction.SHOW, "yarim_tun"))

    sends = _named(videoed, "SendVideo")
    assert len(sends) == sends_before + 1
    assert _templates_in(sends[-1].reply_markup, NameVideoAction.PICK) == ["yarim_tun"]


async def test_message_is_not_modified_is_swallowed(
    dispatcher: Dispatcher, bot: Bot, videoed: RecordingSession
) -> None:
    await _open(dispatcher, bot)
    sends_before = len(_named(videoed, "SendVideo"))
    messages_before = len(_named(videoed, "SendMessage"))
    videoed.failures_once["EditMessageMedia"] = TelegramBadRequest(
        method=EditMessageText(chat_id=CHAT_ID, text="x"),
        message="Bad Request: message is not modified",
    )

    await press(dispatcher, bot, _nv(NameVideoAction.SHOW, "qorbobo"))

    assert len(_named(videoed, "SendVideo")) == sends_before
    assert len(_named(videoed, "SendMessage")) == messages_before


@pytest.mark.parametrize("template", ["bughujon", "nosuch"])
async def test_a_template_not_offered_says_gone_and_redraws_the_first(
    dispatcher: Dispatcher, bot: Bot, videoed: RecordingSession, template: str
) -> None:
    await _open(dispatcher, bot)

    await press(dispatcher, bot, _nv(NameVideoAction.PICK, template))

    texts = [call.text for call in _named(videoed, "SendMessage")]
    assert translate("namevideo.gone", Language.EN) in texts
    assert _templates_in(videoed.last_named("SendVideo").reply_markup, NameVideoAction.PICK) == [
        "qorbobo"
    ]


async def test_close_retires_the_carousel_and_shows_the_menu(
    dispatcher: Dispatcher, bot: Bot, videoed: RecordingSession, state: FSMContext
) -> None:
    await _open(dispatcher, bot)

    await press(dispatcher, bot, _nv(NameVideoAction.CLOSE, NAMEVIDEO_NO_TEMPLATE))

    assert 500 in [call.message_id for call in _named(videoed, "DeleteMessage")]
    assert (await state.get_data()).get(NAMEVIDEO_PREVIEW_MESSAGE_ID_KEY) is None
    menu = videoed.last_named("SendMessage")
    labels = [b.text for row in menu.reply_markup.keyboard for b in row]
    assert translate("menu.namevideo", Language.EN) in labels


def test_the_preview_message_is_a_tracking_key() -> None:
    assert NAMEVIDEO_PREVIEW_MESSAGE_ID_KEY in TRACKING_KEYS


# ---------------------------------------------------------------------------
# Language and name
# ---------------------------------------------------------------------------
async def test_pick_of_a_two_language_template_asks_the_language_default_first(
    dispatcher: Dispatcher, bot: Bot, videoed: RecordingSession, state: FSMContext
) -> None:
    await complete_onboarding(dispatcher, bot, language=Language.RU)
    await tap(dispatcher, bot, "menu.namevideo", Language.RU)

    await press(dispatcher, bot, _nv(NameVideoAction.PICK, "qorbobo"))

    assert 500 in [call.message_id for call in _named(videoed, "DeleteMessage")]
    title = entry("qorbobo").titles["ru"]  # type: ignore[union-attr]
    assert videoed.last_screen.text == translate("namevideo.ask_lang", Language.RU, title=title)
    langs = _in(videoed.last_screen.reply_markup, NameVideoAction.LANG)
    assert [cb.lang for cb in langs] == ["ru", "uz"]
    assert await state.get_state() == NameVideo.language.state
    assert (await state.get_data())[NAMEVIDEO_TEMPLATE_KEY] == "qorbobo"


async def test_a_one_language_template_skips_the_language_step(
    dispatcher: Dispatcher, bot: Bot, videoed: RecordingSession, state: FSMContext
) -> None:
    await _open(dispatcher, bot)

    await press(dispatcher, bot, _nv(NameVideoAction.PICK, "qorqiz"))

    title = entry("qorqiz").titles["en"]  # type: ignore[union-attr]
    assert videoed.last_screen.text == translate("namevideo.ask_name", Language.EN, title=title)
    assert _templates_in(videoed.last_screen.reply_markup, NameVideoAction.AGAIN) == ["qorqiz"]
    assert await state.get_state() == NameVideo.name.state
    assert (await state.get_data())[NAMEVIDEO_LANG_KEY] == "uz"


async def test_choosing_a_language_asks_the_name(
    dispatcher: Dispatcher, bot: Bot, videoed: RecordingSession, state: FSMContext
) -> None:
    await _open(dispatcher, bot)
    await press(dispatcher, bot, _nv(NameVideoAction.PICK, "qorbobo"))

    await press(dispatcher, bot, _nv(NameVideoAction.LANG, "qorbobo", "ru"))

    assert await state.get_state() == NameVideo.name.state
    assert (await state.get_data())[NAMEVIDEO_LANG_KEY] == "ru"


def test_the_refusal_keys_cover_every_reason() -> None:
    assert set(NAMEVIDEO_NAME_REFUSED_KEYS) == set(NameRefusal)
    for reason, key in NAMEVIDEO_NAME_REFUSED_KEYS.items():
        assert key == f"namevideo.name_refused.{reason.value}"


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
    videoed: RecordingSession,
    state: FSMContext,
    typed: str,
    reason: NameRefusal,
) -> None:
    await _open(dispatcher, bot)
    await press(dispatcher, bot, _nv(NameVideoAction.PICK, "qorqiz"))

    await send(dispatcher, bot, typed)

    assert videoed.last_named("SendMessage").text == translate(
        NAMEVIDEO_NAME_REFUSED_KEYS[reason], Language.EN
    )
    assert await state.get_state() == NameVideo.name.state


async def test_a_denylisted_name_is_refused_at_the_step(
    dispatcher: Dispatcher,
    bot: Bot,
    deps: BotDeps,
    session: RecordingSession,
    state: FSMContext,
    recorder: RequestRecorder,
) -> None:
    assert deps.namevideo_ports is not None
    denying = dataclasses.replace(
        deps,
        namevideo_ports=dataclasses.replace(deps.namevideo_ports, moderator=DenyWord("Badword")),
    )
    dispatcher = build_dispatcher(denying, storage=MemoryStorage())
    await _open(dispatcher, bot)
    await press(dispatcher, bot, _nv(NameVideoAction.PICK, "qorqiz"))

    await send(dispatcher, bot, "Badword")

    assert session.last_named("SendMessage").text == translate(
        "namevideo.name_refused.not_allowed", Language.EN
    )
    assert recorder.requests == []


@pytest.mark.parametrize("typed", ["/whatever", "menu.balance"])
async def test_a_command_or_menu_label_at_the_name_step_is_not_stored(
    dispatcher: Dispatcher,
    bot: Bot,
    videoed: RecordingSession,
    state: FSMContext,
    recorder: RequestRecorder,
    typed: str,
) -> None:
    await _open(dispatcher, bot)
    await press(dispatcher, bot, _nv(NameVideoAction.PICK, "qorqiz"))

    if typed.startswith("menu."):
        await tap(dispatcher, bot, typed, Language.EN)
    else:
        await send(dispatcher, bot, typed)

    assert (await state.get_data()).get(NAMEVIDEO_RECIPIENT_KEY) is None
    assert recorder.requests == []


async def test_a_non_text_message_at_the_name_step_asks_for_letters(
    dispatcher: Dispatcher, bot: Bot, videoed: RecordingSession
) -> None:
    await _open(dispatcher, bot)
    await press(dispatcher, bot, _nv(NameVideoAction.PICK, "qorqiz"))

    await dispatcher.feed_update(bot, Update(update_id=9_100, message=make_non_text_message()))

    assert videoed.last_named("SendMessage").text == translate(
        "namevideo.type_letters", Language.EN
    )


async def test_a_no_photo_template_submits_right_after_the_name(
    dispatcher: Dispatcher,
    bot: Bot,
    videoed: RecordingSession,
    state: FSMContext,
    recorder: RequestRecorder,
) -> None:
    await _open(dispatcher, bot)
    await press(dispatcher, bot, _nv(NameVideoAction.PICK, "qorqiz"))

    await send(dispatcher, bot, "Kamola")

    [req] = recorder.requests
    assert (req.template_id, req.lang, req.recipient_raw, req.photo) == (
        "qorqiz",
        "uz",
        "Kamola",
        None,
    )
    assert req.channel == "bot"
    assert req.owner_key == f"tg:{USER_ID}"
    assert req.deliver_chat_id == CHAT_ID
    progress = [
        c
        for c in _named(videoed, "SendMessage")
        if c.text == translate("namevideo.rendering", Language.EN)
    ]
    assert progress and req.progress_message_id is not None
    assert await state.get_state() is None
    data = await state.get_data()
    for key in (
        NAMEVIDEO_TEMPLATE_KEY,
        NAMEVIDEO_LANG_KEY,
        NAMEVIDEO_RECIPIENT_KEY,
        NAMEVIDEO_PARKED_STATE_KEY,
    ):
        assert key not in data


# ---------------------------------------------------------------------------
# The photo step
# ---------------------------------------------------------------------------
async def test_a_photo_taking_template_asks_for_the_photo(
    dispatcher: Dispatcher, bot: Bot, videoed: RecordingSession, state: FSMContext
) -> None:
    await _to_photo_step(dispatcher, bot)

    assert await state.get_state() == NameVideo.photo.state
    assert videoed.last_screen.text == translate("namevideo.ask_photo", Language.EN, name="Kamola")
    assert _in(videoed.last_screen.reply_markup, NameVideoAction.SKIP_PHOTO)


async def test_skip_submits_with_no_photo(
    dispatcher: Dispatcher,
    bot: Bot,
    videoed: RecordingSession,
    state: FSMContext,
    recorder: RequestRecorder,
) -> None:
    await _to_photo_step(dispatcher, bot)

    await press(dispatcher, bot, _nv(NameVideoAction.SKIP_PHOTO, NAMEVIDEO_NO_TEMPLATE))

    [req] = recorder.requests
    assert req.photo is None
    assert (req.template_id, req.lang, req.recipient_raw) == ("qorbobo", "uz", "Kamola")
    assert await state.get_state() is None


async def test_a_stale_skip_outside_the_photo_step_does_nothing(
    dispatcher: Dispatcher, bot: Bot, videoed: RecordingSession, recorder: RequestRecorder
) -> None:
    await _open(dispatcher, bot)

    await press(dispatcher, bot, _nv(NameVideoAction.SKIP_PHOTO, NAMEVIDEO_NO_TEMPLATE))

    assert recorder.requests == []


async def test_a_photo_submits_the_downloaded_bytes_as_jpeg(
    dispatcher: Dispatcher,
    bot: Bot,
    videoed: RecordingSession,
    state: FSMContext,
    recorder: RequestRecorder,
) -> None:
    await _to_photo_step(dispatcher, bot)

    await dispatcher.feed_update(bot, _photo_update())

    [req] = recorder.requests
    assert isinstance(req.photo, PhotoUpload)
    assert req.photo.data == JPEG
    assert req.photo.mime == "image/jpeg"
    get_file = videoed.last_named("GetFile")
    assert get_file.file_id == "photo-file"  # the LARGEST size, not the thumbnail
    assert await state.get_state() is None
    await _assert_no_bytes_in_fsm(state)


async def test_an_allowed_image_document_is_accepted(
    dispatcher: Dispatcher, bot: Bot, videoed: RecordingSession, recorder: RequestRecorder
) -> None:
    await _to_photo_step(dispatcher, bot)

    await dispatcher.feed_update(bot, _document_update("image/png"))

    [req] = recorder.requests
    assert req.photo is not None and req.photo.mime == "image/png"


async def test_an_oversize_document_is_refused_before_download(
    dispatcher: Dispatcher,
    bot: Bot,
    videoed: RecordingSession,
    state: FSMContext,
    recorder: RequestRecorder,
) -> None:
    await _to_photo_step(dispatcher, bot)

    await dispatcher.feed_update(bot, _document_update("image/jpeg", file_size=7 * 1024 * 1024))

    assert videoed.last_named("SendMessage").text == translate(
        "namevideo.photo_too_large", Language.EN
    )
    assert not _named(videoed, "GetFile")
    assert recorder.requests == []
    assert await state.get_state() == NameVideo.photo.state


async def test_a_heic_file_is_asked_to_be_sent_as_a_photo(
    dispatcher: Dispatcher,
    bot: Bot,
    videoed: RecordingSession,
    state: FSMContext,
    recorder: RequestRecorder,
) -> None:
    await _to_photo_step(dispatcher, bot)

    await dispatcher.feed_update(bot, _document_update("image/heic"))

    assert videoed.last_named("SendMessage").text == translate(
        "namevideo.photo_send_as_photo", Language.EN
    )
    assert not _named(videoed, "GetFile")
    assert await state.get_state() == NameVideo.photo.state


async def test_a_tiny_photo_is_refused_before_download(
    dispatcher: Dispatcher, bot: Bot, videoed: RecordingSession, state: FSMContext
) -> None:
    await _to_photo_step(dispatcher, bot)

    await dispatcher.feed_update(bot, _photo_update(width=120, height=150))

    assert videoed.last_named("SendMessage").text == translate(
        "namevideo.photo_failed", Language.EN
    )
    assert not _named(videoed, "GetFile")
    assert await state.get_state() == NameVideo.photo.state


async def test_a_failed_download_keeps_the_photo_step(
    dispatcher: Dispatcher,
    bot: Bot,
    videoed: RecordingSession,
    state: FSMContext,
    recorder: RequestRecorder,
) -> None:
    await _to_photo_step(dispatcher, bot)
    videoed.failures_once["GetFile"] = TelegramBadRequest(
        method=EditMessageText(chat_id=CHAT_ID, text="x"), message="Bad Request: file is too big"
    )

    await dispatcher.feed_update(bot, _photo_update())

    assert videoed.last_named("SendMessage").text == translate(
        "namevideo.photo_failed", Language.EN
    )
    assert recorder.requests == []
    assert await state.get_state() == NameVideo.photo.state
    assert (await state.get_data())[NAMEVIDEO_RECIPIENT_KEY] == "Kamola"
    await _assert_no_bytes_in_fsm(state)


async def test_text_at_the_photo_step_asks_for_a_photo_or_skip(
    dispatcher: Dispatcher,
    bot: Bot,
    videoed: RecordingSession,
    state: FSMContext,
    recorder: RequestRecorder,
) -> None:
    await _to_photo_step(dispatcher, bot)

    await send(dispatcher, bot, "here you go")

    assert videoed.last_named("SendMessage").text == translate(
        "namevideo.send_photo_or_skip", Language.EN
    )
    assert recorder.requests == []
    assert await state.get_state() == NameVideo.photo.state


# ---------------------------------------------------------------------------
# Refusals
# ---------------------------------------------------------------------------
_RESETS = datetime(2026, 12, 20, 19, 0, tzinfo=UTC)  # 00:00 in Tashkent


@pytest.mark.parametrize(
    ("refusal", "expected"),
    [
        (
            VideoRefusal(VideoRefusalCode.DAILY_LIMIT, limit=1, resets_at=_RESETS),
            ("namevideo.cap_reached", {"time": "00:00"}),
        ),
        (VideoRefusal(VideoRefusalCode.BUSY), ("namevideo.busy", {})),
        (VideoRefusal(VideoRefusalCode.RESENT_RECENTLY), ("namevideo.just_sent", {})),
        (VideoRefusal(VideoRefusalCode.QUEUE_FULL), ("namevideo.queue_full", {})),
        (VideoRefusal(VideoRefusalCode.UNKNOWN_TEMPLATE), ("namevideo.gone", {})),
        (VideoRefusal(VideoRefusalCode.UNKNOWN_LANG), ("namevideo.gone", {})),
        (VideoRefusal(VideoRefusalCode.DISABLED), ("namevideo.unavailable", {})),
        (VideoRefusal(VideoRefusalCode.UNAVAILABLE), ("namevideo.unavailable", {})),
        (VideoRefusal(VideoRefusalCode.PRICED), ("namevideo.unavailable", {})),
        (
            VideoRefusal(VideoRefusalCode.NAME, reason=NameRefusal.BAD_CHARS.value),
            ("namevideo.name_refused.bad_chars", {}),
        ),
        (
            VideoRefusal(VideoRefusalCode.PHOTO, reason="too_large"),
            ("namevideo.photo_too_large", {}),
        ),
        (
            VideoRefusal(VideoRefusalCode.PHOTO, reason="not_an_image"),
            ("namevideo.photo_failed", {}),
        ),
    ],
)
async def test_a_refusal_edits_the_progress_message(
    dispatcher: Dispatcher,
    bot: Bot,
    videoed: RecordingSession,
    recorder: RequestRecorder,
    refusal: VideoRefusal,
    expected: tuple[str, dict[str, Any]],
) -> None:
    recorder.answer = refusal
    await _to_photo_step(dispatcher, bot)

    await press(dispatcher, bot, _nv(NameVideoAction.SKIP_PHOTO, NAMEVIDEO_NO_TEMPLATE))

    edit = videoed.last_named("EditMessageText")
    assert isinstance(edit, EditMessageText)
    assert edit.message_id == recorder.requests[0].progress_message_id
    key, kwargs = expected
    assert edit.text == translate(key, Language.EN, **kwargs)


async def test_a_name_refused_by_the_service_returns_to_the_name_step(
    dispatcher: Dispatcher,
    bot: Bot,
    videoed: RecordingSession,
    state: FSMContext,
    recorder: RequestRecorder,
) -> None:
    recorder.answer = VideoRefusal(VideoRefusalCode.NAME, reason="bad_chars")
    await _open(dispatcher, bot)
    await press(dispatcher, bot, _nv(NameVideoAction.PICK, "qorqiz"))

    await send(dispatcher, bot, "Kamola")

    assert await state.get_state() == NameVideo.name.state
    recorder.answer = VideoTicket(uuid4(), cached=False, status="queued")
    await send(dispatcher, bot, "Dilnoza")
    assert [r.recipient_raw for r in recorder.requests] == ["Kamola", "Dilnoza"]
    assert await state.get_state() is None


async def test_a_photo_refused_by_the_service_returns_to_the_photo_step(
    dispatcher: Dispatcher,
    bot: Bot,
    videoed: RecordingSession,
    state: FSMContext,
    recorder: RequestRecorder,
) -> None:
    recorder.answer = VideoRefusal(VideoRefusalCode.PHOTO, reason="not_an_image")
    await _to_photo_step(dispatcher, bot)

    await dispatcher.feed_update(bot, _photo_update())

    assert await state.get_state() == NameVideo.photo.state
    assert (await state.get_data())[NAMEVIDEO_RECIPIENT_KEY] == "Kamola"
    await _assert_no_bytes_in_fsm(state)


async def test_the_real_service_queues_the_video_for_this_chat(
    dispatcher: Dispatcher,
    bot: Bot,
    videoed: RecordingSession,
    video_fakes: tuple[FakeRepo, FakeQueue],
) -> None:
    """No recorder: ``request_video`` over CORE's fakes inserts one row and enqueues it."""
    repo, queue = video_fakes
    await _to_photo_step(dispatcher, bot)

    await dispatcher.feed_update(bot, _photo_update())

    [(video_id, chat_id, progress_id)] = queue.jobs
    assert chat_id == CHAT_ID
    assert progress_id is not None
    row = repo.rows[video_id]
    assert row.recipient_name == "Kamola"
    assert row.has_photo is True
    assert repo.photos[video_id] == (JPEG, "image/jpeg")
    assert row.owner_key == f"tg:{USER_ID}"
    assert (row.template_id, row.lang) == ("qorbobo", "uz")


# ---------------------------------------------------------------------------
# A parked song draft is never touched; Wizard.submitting is never handled
# ---------------------------------------------------------------------------
async def test_a_parked_wizard_draft_survives_a_whole_video(
    dispatcher: Dispatcher,
    bot: Bot,
    videoed: RecordingSession,
    state: FSMContext,
    recorder: RequestRecorder,
) -> None:
    await walk_to_name(dispatcher, bot)
    parked_state = await state.get_state()
    draft = (await state.get_data())[DRAFT_KEY]

    await tap(dispatcher, bot, "menu.namevideo", Language.EN)
    await press(dispatcher, bot, _nv(NameVideoAction.PICK, "qorbobo"))
    await press(dispatcher, bot, _nv(NameVideoAction.LANG, "qorbobo", "uz"))
    await send(dispatcher, bot, "Kamola")
    await dispatcher.feed_update(bot, _photo_update())

    assert len(recorder.requests) == 1
    assert await state.get_state() == parked_state
    assert (await state.get_data())[DRAFT_KEY] == draft
    await _assert_no_bytes_in_fsm(state)


@pytest.mark.parametrize("leave", ["close", "back", "menu_label"])
async def test_a_parked_wizard_draft_survives_a_cancelled_video(
    dispatcher: Dispatcher,
    bot: Bot,
    videoed: RecordingSession,
    state: FSMContext,
    leave: str,
) -> None:
    await walk_to_name(dispatcher, bot)
    draft = (await state.get_data())[DRAFT_KEY]
    await tap(dispatcher, bot, "menu.namevideo", Language.EN)
    await press(dispatcher, bot, _nv(NameVideoAction.PICK, "qorbobo"))
    await press(dispatcher, bot, _nv(NameVideoAction.LANG, "qorbobo", "uz"))
    assert await state.get_state() == NameVideo.name.state

    if leave == "close":
        await press(dispatcher, bot, _nv(NameVideoAction.CLOSE, NAMEVIDEO_NO_TEMPLATE))
    elif leave == "back":
        await press(dispatcher, bot, _nv(NameVideoAction.AGAIN, "qorbobo"))
    else:
        await tap(dispatcher, bot, "menu.help", Language.EN)

    assert await state.get_state() == Wizard.name.state
    data = await state.get_data()
    assert data[DRAFT_KEY] == draft
    assert NAMEVIDEO_PARKED_STATE_KEY not in data


@pytest.mark.parametrize("first", ["card", "video"])
async def test_the_two_seasonal_flows_never_park_each_other(
    deps: BotDeps,
    storage: MemoryStorage,
    bot: Bot,
    videoed: RecordingSession,
    state: FSMContext,
    first: str,
) -> None:
    """§4.3: entering one seasonal flow at the other's name step LEAVES that step (its own
    parked state comes back) instead of parking it, so finishing or abandoning the second
    flow restores the song draft, never a stale card/video step."""
    from bayram.bot.callbacks import NewYearAction, NewYearCB
    from bayram.bot.fsm_keys import NEWYEAR_PARKED_STATE_KEY
    from bayram.bot.states import NewYearCard
    from bayram.cards.catalogue import CATALOGUE as CARD_CATALOGUE
    from bayram.cards.policy import NewYearCardPolicy
    from bayram.cards.service import CardPorts
    from tests.test_cards.conftest import FakeBudget as CardBudget
    from tests.test_cards.conftest import FakeModerator as CardModerator
    from tests.test_cards.conftest import FakeQueue as CardQueue
    from tests.test_cards.conftest import FakeRepo as CardRepo

    both = dataclasses.replace(
        deps,
        newyear_ports=CardPorts(
            repo=CardRepo(),
            budget=CardBudget(),
            queue=CardQueue(),
            moderator=CardModerator(),
            clock=lambda: FIXED_MOMENT,
        ),
        newyear_policy=NewYearCardPolicy(enabled=True),
    )
    dispatcher = build_dispatcher(both, storage=storage)
    card_id = CARD_CATALOGUE[0].id
    card_pick = NewYearCB(action=NewYearAction.PICK, style=card_id).pack()
    card_close = NewYearCB(action=NewYearAction.CLOSE, style=card_id).pack()
    video_pick = _nv(NameVideoAction.PICK, "qorqiz")  # one language: straight to the name
    video_close = _nv(NameVideoAction.CLOSE, NAMEVIDEO_NO_TEMPLATE)

    await walk_to_name(dispatcher, bot)
    draft = (await state.get_data())[DRAFT_KEY]
    assert await state.get_state() == Wizard.name.state

    if first == "card":
        await press(dispatcher, bot, card_pick)
        assert await state.get_state() == NewYearCard.name.state
        await press(dispatcher, bot, video_pick)
        assert await state.get_state() == NameVideo.name.state
        assert NEWYEAR_PARKED_STATE_KEY not in await state.get_data()
        await press(dispatcher, bot, video_close)
    else:
        await press(dispatcher, bot, video_pick)
        assert await state.get_state() == NameVideo.name.state
        await press(dispatcher, bot, card_pick)
        assert await state.get_state() == NewYearCard.name.state
        assert NAMEVIDEO_PARKED_STATE_KEY not in await state.get_data()
        assert NAMEVIDEO_TEMPLATE_KEY not in await state.get_data()
        await press(dispatcher, bot, card_close)

    assert await state.get_state() == Wizard.name.state
    data = await state.get_data()
    assert data[DRAFT_KEY] == draft
    assert NAMEVIDEO_PARKED_STATE_KEY not in data
    assert NEWYEAR_PARKED_STATE_KEY not in data


async def test_a_submitting_customer_gets_no_video_handling(
    dispatcher: Dispatcher, bot: Bot, videoed: RecordingSession, state: FSMContext
) -> None:
    await complete_onboarding(dispatcher, bot, language=Language.EN)
    await state.set_state(Wizard.submitting)
    await state.update_data({ORDER_ID_KEY: str(uuid4())})
    videoed.clear()

    await dispatcher.feed_update(bot, callback_update(_nv(NameVideoAction.SHOW, "qorqiz")))
    await dispatcher.feed_update(bot, callback_update(_nv(NameVideoAction.PICK, "qorqiz")))

    assert not _named(videoed, "SendVideo")
    assert not _named(videoed, "EditMessageMedia")
    assert await state.get_state() == Wizard.submitting.state


# ---------------------------------------------------------------------------
# Hide when off (NEW_YEAR_NAME_VIDEO_SPEC §2.13)
# ---------------------------------------------------------------------------
def _menu_labels(session: RecordingSession) -> list[str]:
    menu = session.last_named("SendMessage")
    return [b.text for row in menu.reply_markup.keyboard for b in row]


async def test_the_menu_draws_the_video_button_when_on(
    dispatcher: Dispatcher, bot: Bot, session: RecordingSession
) -> None:
    await complete_onboarding(dispatcher, bot, language=Language.EN)
    await send(dispatcher, bot, "/start")

    labels = _menu_labels(session)
    assert labels[0] == translate("menu.namevideo", Language.EN)
    assert translate("menu.newyear", Language.EN) not in labels  # cards are off here


@pytest.mark.parametrize(
    "switch_off",
    ["policy_off", "unwired", "empty_offer"],
)
async def test_a_pinned_video_button_while_off_says_unavailable_and_redraws_the_menu(
    deps: BotDeps, session: RecordingSession, bot: Bot, tmp_path: Path, switch_off: str
) -> None:
    if switch_off == "policy_off":
        off = dataclasses.replace(deps, namevideo_policy=NameVideoPolicy(enabled=False))
    elif switch_off == "unwired":
        off = dataclasses.replace(deps, namevideo_ports=None)
    else:
        assert deps.namevideo_ports is not None
        empty = OfferReader(tmp_path / "nothing-here")
        off = dataclasses.replace(
            deps,
            namevideo_ports=dataclasses.replace(deps.namevideo_ports, offer=empty.current),
            namevideo_offer=empty,
        )
    dispatcher = build_dispatcher(off, storage=MemoryStorage())

    await _open(dispatcher, bot)

    assert not _named(session, "SendVideo")
    texts = [call.text for call in _named(session, "SendMessage")]
    assert translate("namevideo.unavailable", Language.EN) in texts
    assert translate("menu.namevideo", Language.EN) not in _menu_labels(session)


# ---------------------------------------------------------------------------
# Paid extra videos (NEW_YEAR_NAME_VIDEO_SPEC §10.6): the offer, the pay button, the stub rail
# ---------------------------------------------------------------------------
_EXTRA_PRICE = 500_000


def _selling(deps: BotDeps, purchases: FakeNameVideoPurchases) -> BotDeps:
    """A stub deployment that sells, today's free video spent, extras on."""
    from bayram.bot.pricing import Pricing
    from bayram.checkout import StubCheckoutProvider
    from tests.test_bot.conftest import FakePurchases as FakeSongPurchases

    ports = deps.namevideo_ports
    assert ports is not None
    budget = FakeBudget()
    budget.used[f"tg:{USER_ID}"] = 1
    return dataclasses.replace(
        deps,
        namevideo_ports=dataclasses.replace(ports, budget=budget, purchases=purchases),
        namevideo_policy=NameVideoPolicy(enabled=True, extra_price_minor=_EXTRA_PRICE),
        checkout=StubCheckoutProvider(),
        purchases=FakeSongPurchases(),
        pricing=Pricing.from_settings(deps.settings),
    )


def _pay_buttons(markup: Any) -> list[NameVideoPayCB]:
    assert isinstance(markup, InlineKeyboardMarkup)
    return [
        NameVideoPayCB.unpack(button.callback_data or "")
        for row in markup.inline_keyboard
        for button in row
        if (button.callback_data or "").startswith("nvp:")
    ]


async def _offered(
    deps: BotDeps, storage: MemoryStorage, bot: Bot, session: RecordingSession
) -> tuple[Dispatcher, FakeNameVideoPurchases, NameVideoPayCB]:
    purchases = FakeNameVideoPurchases()
    dispatcher = build_dispatcher(_selling(deps, purchases), storage=storage)
    await _open(dispatcher, bot)
    await press(dispatcher, bot, _nv(NameVideoAction.PICK, "qorqiz"))
    await send(dispatcher, bot, "Kamola")
    offer = session.last_named("SendMessage")
    assert offer.text == translate(
        "namevideo.extra_offer", Language.EN, amount="5 000", time="05:00"
    )
    [button] = _pay_buttons(offer.reply_markup)
    return dispatcher, purchases, button


async def test_over_the_cap_the_bot_offers_the_next_video_for_its_price(
    deps: BotDeps,
    storage: MemoryStorage,
    bot: Bot,
    videoed: RecordingSession,
    video_fakes: tuple[FakeRepo, FakeQueue],
) -> None:
    _, purchases, button = await _offered(deps, storage, bot, videoed)

    # The request is kept, nothing renders, and the progress line made way for the offer.
    [row] = purchases.rows.values()
    assert (row.state, row.recipient_name, row.template_id) == ("awaiting", "Kamola", "qorqiz")
    assert button.purchase == row.id.hex and button.rail == "-"
    assert video_fakes[1].jobs == []
    assert _named(videoed, "DeleteMessage")


async def test_paying_on_the_stub_rail_settles_and_starts_the_video_at_once(
    deps: BotDeps,
    storage: MemoryStorage,
    bot: Bot,
    videoed: RecordingSession,
    video_fakes: tuple[FakeRepo, FakeQueue],
) -> None:
    dispatcher, purchases, button = await _offered(deps, storage, bot, videoed)

    await press(dispatcher, bot, button.pack())
    await press(dispatcher, bot, button.pack())  # a late second tap buys nothing more

    repo, queue = video_fakes
    [(video_id, chat_id, _)] = queue.jobs
    assert chat_id == CHAT_ID
    assert repo.rows[video_id].recipient_name == "Kamola"
    [row] = purchases.rows.values()
    assert (row.state, row.video_id) == ("used", video_id)
    texts = [c.text for c in _named(videoed, "EditMessageText")]
    assert translate("namevideo.rendering", Language.EN) in texts


async def test_a_lapsed_offer_says_so_and_charges_nothing(
    deps: BotDeps,
    storage: MemoryStorage,
    bot: Bot,
    videoed: RecordingSession,
    video_fakes: tuple[FakeRepo, FakeQueue],
) -> None:
    dispatcher, purchases, button = await _offered(deps, storage, bot, videoed)
    [row] = purchases.rows.values()
    purchases.rows[row.id] = dataclasses.replace(
        row, valid_until=FIXED_MOMENT - timedelta(seconds=1)
    )

    await press(dispatcher, bot, button.pack())

    assert videoed.last_named("EditMessageText").text == translate(
        "namevideo.offer_expired", Language.EN
    )
    assert purchases.rows[row.id].state == "awaiting"
    assert video_fakes[1].jobs == []


async def test_a_deployment_that_cannot_sell_keeps_the_plain_cap_message(
    deps: BotDeps,
    storage: MemoryStorage,
    bot: Bot,
    videoed: RecordingSession,
) -> None:
    purchases = FakeNameVideoPurchases()
    cannot_sell = dataclasses.replace(_selling(deps, purchases), purchases=None)
    dispatcher = build_dispatcher(cannot_sell, storage=storage)
    await _open(dispatcher, bot)
    await press(dispatcher, bot, _nv(NameVideoAction.PICK, "qorqiz"))

    await send(dispatcher, bot, "Kamola")

    assert purchases.rows == {}
    edit = videoed.last_named("EditMessageText")
    assert edit.text == translate("namevideo.cap_reached", Language.EN, limit=1, time="05:00")
