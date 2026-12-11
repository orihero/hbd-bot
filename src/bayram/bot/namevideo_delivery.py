"""Delivering a finished name video into the customer's bot chat (NEW_YEAR_NAME_VIDEO_SPEC
§2.12, §4.6).

**Runs in the WORKER**, called by ``bayram.runtime.namevideo_job``. It must never import
``bayram.bot.handlers``; its bot-side imports are the catalogue (``translate``) and the
callback contract (:mod:`bayram.bot.namevideo_callbacks`), and it builds its own buttons.

**``sendVideo``, never ``sendAnimation``**: the video has music and a spoken name. The chat is
``video.telegram_user_id`` (a private chat's id is the user id). Bot lines are in
``video.ui_language``; the caption is in the VIDEO's language (``catalogue.caption_for``).

**Media comes from** a cached Telegram ``file_id`` on the media row, else ``storage.get``,
never a path. A ``file_id`` is valid only for the bot that received it: when Telegram rejects
one (wrong identifier, expired reference, a changed bot token), ``forget_file_id`` clears it
and the video is uploaded once from storage (§2.9).

**Nothing delivered is tracked** under any FSM key.

**Handoff.** CORE-PLATFORM wrote this in phase 0; BOT owns it from phase 1 and may polish copy
and layout but not the two signatures (§8).
"""

from __future__ import annotations

import html
from collections.abc import Awaitable, Callable
from typing import Final
from uuid import UUID

from aiogram import Bot
from aiogram.exceptions import (
    TelegramAPIError,
    TelegramBadRequest,
    TelegramForbiddenError,
)
from aiogram.types import (
    BufferedInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InputFile,
    Message,
)

from bayram.bot.i18n import translate
from bayram.bot.namevideo_callbacks import NAMEVIDEO_NO_TEMPLATE, NameVideoAction, NameVideoCB
from bayram.contracts import Err, Language, Result, Storage, err, ok
from bayram.errors import DeliveryError
from bayram.logging import get_logger
from bayram.namevideo.catalogue import DEFAULT_CAPTIONS, caption_for
from bayram.namevideo.catalogue import entry as catalogue_entry
from bayram.namevideo.ports import MediaRow, VideoDeliveryError, VideoRow

__all__ = [
    "VIDEO_DOWNLOAD_NAME",
    "VideoDeliveryFailedError",
    "caption",
    "deliver_failure",
    "deliver_video",
    "delivery_error_code",
    "failure_copy",
]

_LOG = get_logger(__name__)

#: The file name Telegram shows for an uploaded video — never the recipient's name.
VIDEO_DOWNLOAD_NAME: Final[str] = "bayram-yangi-yil-tabrik.mp4"
_THUMB_NAME: Final[str] = "thumb.jpg"
_MAX_CAPTION_CHARS: Final[int] = 1_024
_HTML: Final[str] = "HTML"

_AFTER_KEY: Final[str] = "namevideo.after"
_FAILED_KEY: Final[str] = "namevideo.failed"
_FAILED_NAME_KEY: Final[str] = "namevideo.failed.name"
_FAILED_PHOTO_KEY: Final[str] = "namevideo.failed.photo"
_UNAVAILABLE_KEY: Final[str] = "namevideo.unavailable"
_RETRY_BUTTON_KEY: Final[str] = "button.namevideo_retry"
_ANOTHER_BUTTON_KEY: Final[str] = "button.namevideo_another"
_CLOSE_BUTTON_KEY: Final[str] = "button.namevideo_close"

_CHAT_NOT_FOUND: Final[str] = "chat not found"
_NOTHING_TO_DELETE: Final[tuple[str, ...]] = (
    "message to delete not found",
    "message can't be deleted",
)
_UNAVAILABLE_CODES: Final[frozenset[str]] = frozenset({"disabled", "unavailable"})

type ForgetFileId = Callable[[UUID], Awaitable[object]]


class VideoDeliveryFailedError(DeliveryError):
    """A delivery that did not reach the chat. ``delivery_code`` is the §2.12 code."""

    def __init__(self, delivery_code: VideoDeliveryError, *, cause: BaseException | None = None):
        super().__init__(
            "a name video could not be delivered",
            context={"delivery_error": delivery_code},
            cause=cause,
        )
        self.delivery_code: VideoDeliveryError = delivery_code


def delivery_error_code(error: BaseException) -> VideoDeliveryError:
    """The ``delivery_error`` code an ``Err`` from :func:`deliver_video` carries."""
    if isinstance(error, VideoDeliveryFailedError):
        return error.delivery_code
    return "network"


def _classify(exc: TelegramAPIError) -> VideoDeliveryError:
    if isinstance(exc, TelegramForbiddenError):
        return "blocked"
    if isinstance(exc, TelegramBadRequest):
        if _CHAT_NOT_FOUND in (exc.message or "").casefold():
            return "chat_not_found"
        return "bad_request"
    return "network"


def _log_context(video: VideoRow) -> dict[str, object]:
    """What a delivery log line may carry. Never a name, never a cache key (§3.2)."""
    return {
        "video_id": str(video.id),
        "template_id": video.template_id,
        "lang": video.lang,
        "channel": video.channel,
    }


def caption(video: VideoRow) -> str:
    """The ``sendVideo`` caption: the template's caption in the VIDEO language, the name
    HTML-escaped (it is shown with ``parse_mode=HTML``)."""
    template = catalogue_entry(video.template_id)
    text = (
        caption_for(template, video.lang)
        if template is not None
        else DEFAULT_CAPTIONS.get(video.lang, DEFAULT_CAPTIONS["uz"])
    )
    return text.format(name=html.escape(video.recipient_name or ""))[:_MAX_CAPTION_CHARS]


def _after_keyboard(video: VideoRow, language: Language) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=translate(_ANOTHER_BUTTON_KEY, language),
                    callback_data=NameVideoCB(
                        action=NameVideoAction.AGAIN, template=video.template_id
                    ).pack(),
                ),
                InlineKeyboardButton(
                    text=translate(_CLOSE_BUTTON_KEY, language),
                    callback_data=NameVideoCB(
                        action=NameVideoAction.CLOSE, template=NAMEVIDEO_NO_TEMPLATE
                    ).pack(),
                ),
            ]
        ]
    )


def _retry_keyboard(video: VideoRow, language: Language) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=translate(_RETRY_BUTTON_KEY, language),
                    callback_data=NameVideoCB(
                        action=NameVideoAction.PICK, template=video.template_id
                    ).pack(),
                )
            ]
        ]
    )


async def _upload(
    storage: Storage, key: str, filename: str
) -> BufferedInputFile | VideoDeliveryFailedError:
    fetched = await storage.get(key)
    if isinstance(fetched, Err):
        return VideoDeliveryFailedError("storage", cause=fetched.error)
    return BufferedInputFile(fetched.value, filename=filename)


def _video_file_id(message: Message) -> str | None:
    if message.video is not None:
        return message.video.file_id
    if message.document is not None:
        return message.document.file_id
    return None


async def _send(
    bot: Bot,
    chat_id: int,
    video: VideoRow,
    media: MediaRow,
    payload: InputFile | str,
    thumbnail: InputFile | None,
) -> Message:
    return await bot.send_video(
        chat_id,
        video=payload,
        width=media.width,
        height=media.height,
        duration=round(media.duration_ms / 1000),
        thumbnail=thumbnail,
        supports_streaming=True,
        caption=caption(video),
        parse_mode=_HTML,
    )


async def _send_by_upload(
    bot: Bot, chat_id: int, video: VideoRow, media: MediaRow, storage: Storage
) -> Message | VideoDeliveryFailedError:
    payload = await _upload(storage, media.video_key, VIDEO_DOWNLOAD_NAME)
    if isinstance(payload, VideoDeliveryFailedError):
        return payload
    thumb = await _upload(storage, media.thumb_key, _THUMB_NAME)
    thumbnail = None if isinstance(thumb, VideoDeliveryFailedError) else thumb
    try:
        return await _send(bot, chat_id, video, media, payload, thumbnail)
    except TelegramAPIError as exc:
        code = _classify(exc)
        _LOG.warning(
            "a name video could not be sent",
            extra={**_log_context(video), "delivery_error": code, "detail": type(exc).__name__},
        )
        return VideoDeliveryFailedError(code, cause=exc)


async def deliver_video(
    bot: Bot,
    video: VideoRow,
    media: MediaRow,
    *,
    storage: Storage,
    progress_message_id: int | None,
    forget_file_id: ForgetFileId | None = None,
) -> Result[str | None]:
    """Send the video, retire the progress message, offer another one (§2.12).

    Returns the Telegram ``file_id`` of the sent video (for the media row). A Telegram or
    storage error on the send is an ``Err`` carrying :class:`VideoDeliveryFailedError` (read it
    with :func:`delivery_error_code`); the job records it and never changes the status.
    """
    chat_id = video.telegram_user_id
    if chat_id is None or video.recipient_name is None:
        return err(VideoDeliveryFailedError("chat_not_found"))
    language = video.ui_language

    sent: Message | VideoDeliveryFailedError | None = None
    if media.tg_video_file_id:
        try:
            sent = await _send(bot, chat_id, video, media, media.tg_video_file_id, None)
        except TelegramBadRequest as exc:
            if _CHAT_NOT_FOUND in (exc.message or "").casefold():
                return err(VideoDeliveryFailedError("chat_not_found", cause=exc))
            # A stale or foreign file_id: forget it and upload once from storage.
            _LOG.info(
                "a cached name-video file_id was rejected; uploading again",
                extra={**_log_context(video), "detail": type(exc).__name__},
            )
            if forget_file_id is not None:
                try:
                    await forget_file_id(media.id)
                except Exception as forget_exc:  # never let the bookkeeping stop the send
                    _LOG.warning(
                        "a rejected name-video file_id could not be forgotten",
                        extra={**_log_context(video), "detail": type(forget_exc).__name__},
                    )
            sent = None
        except TelegramAPIError as exc:
            code = _classify(exc)
            _LOG.warning(
                "a name video could not be sent",
                extra={
                    **_log_context(video),
                    "delivery_error": code,
                    "detail": type(exc).__name__,
                },
            )
            return err(VideoDeliveryFailedError(code, cause=exc))
    if sent is None:
        sent = await _send_by_upload(bot, chat_id, video, media, storage)
    if isinstance(sent, VideoDeliveryFailedError):
        return err(sent)
    file_id = _video_file_id(sent) or media.tg_video_file_id

    if progress_message_id is not None:
        await _delete_quietly(bot, chat_id, progress_message_id, video)
    try:
        await bot.send_message(
            chat_id,
            translate(_AFTER_KEY, language, name=html.escape(video.recipient_name)),
            parse_mode=_HTML,
            reply_markup=_after_keyboard(video, language),
        )
    except TelegramAPIError as exc:
        _LOG.warning(
            "the line after a delivered name video could not be sent",
            extra={**_log_context(video), "detail": type(exc).__name__},
        )
    return ok(file_id)


async def _delete_quietly(bot: Bot, chat_id: int, message_id: int, video: VideoRow) -> None:
    try:
        await bot.delete_message(chat_id, message_id)
    except TelegramBadRequest as exc:
        if not any(text in (exc.message or "").casefold() for text in _NOTHING_TO_DELETE):
            _LOG.info(
                "the name video's progress message could not be deleted",
                extra={**_log_context(video), "detail": type(exc).__name__},
            )
    except TelegramAPIError as exc:
        _LOG.info(
            "the name video's progress message could not be deleted",
            extra={**_log_context(video), "detail": type(exc).__name__},
        )


async def _edit_progress(
    bot: Bot, chat_id: int, message_id: int, text: str, markup: InlineKeyboardMarkup | None
) -> bool:
    try:
        await bot.edit_message_text(
            text, chat_id=chat_id, message_id=message_id, parse_mode=_HTML, reply_markup=markup
        )
    except TelegramBadRequest:
        return False
    return True


def failure_copy(video: VideoRow) -> tuple[str, bool]:
    """``(locale key, offer a retry button)`` for ``video.failure_code`` (§2.12)."""
    code = video.failure_code or ""
    if code in _UNAVAILABLE_CODES:
        return _UNAVAILABLE_KEY, False
    if code == "name":
        return _FAILED_NAME_KEY, True
    if code == "photo":
        return _FAILED_PHOTO_KEY, True
    return _FAILED_KEY, True


async def deliver_failure(bot: Bot, video: VideoRow, *, progress_message_id: int | None) -> None:
    """Tell the customer the video failed. Never raises.

    Edits the progress message (or sends a new one when there is none, or it can no longer be
    edited) into the copy for ``failure_code``: ``name`` / ``photo`` / anything else with a
    "try again" button (PICK on the same template); ``disabled`` / ``unavailable`` with none.
    """
    chat_id = video.telegram_user_id
    if chat_id is None:
        return
    language = video.ui_language
    key, retry = failure_copy(video)
    text = translate(key, language)
    markup = _retry_keyboard(video, language) if retry else None
    try:
        if progress_message_id is not None and await _edit_progress(
            bot, chat_id, progress_message_id, text, markup
        ):
            return
        await bot.send_message(chat_id, text, parse_mode=_HTML, reply_markup=markup)
    except Exception as exc:  # the job's failure path must never be broken by a notice
        _LOG.warning(
            "the name-video failure notice could not be sent",
            extra={**_log_context(video), "detail": type(exc).__name__},
        )
