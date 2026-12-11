"""The name-video carousel: a VIDEO screen with sound (NEW_YEAR_NAME_VIDEO_SPEC §4.4).

Adapted from :mod:`bayram.bot.newyear_screens` (open / step / retire / file_id cache), with
these differences:

* the media is a **video** (``sendVideo`` / ``InputMediaVideo``, ``supports_streaming``), the
  preview of the customer's default video language, read from ``<root>/previews/`` on the host
  (the files live outside git, written by ``python -m bayram.namevideo.previews``);
* the ``file_id`` cache is keyed ``(bot id, preview file name)``: the content hash in the file
  name makes a regenerated preview a new key;
* positions and neighbours are over the OFFERED templates only (``Offer``), so a template
  whose master is not built on this host is never shown.

The preview message is tracked under :data:`NAMEVIDEO_PREVIEW_MESSAGE_ID_KEY` and retired by
:func:`retire_preview`. Delivered videos are sent by the worker and never tracked here.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Final

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest, TelegramRetryAfter
from aiogram.fsm.context import FSMContext
from aiogram.types import FSInputFile, InputMediaVideo, Message

from bayram.bot.cleanup import NAMEVIDEO_PREVIEW_MESSAGE_ID_KEY, note_sent, retire_message_id
from bayram.bot.handlers.common import retire_tracked_screen
from bayram.bot.i18n import translate
from bayram.bot.keyboards import namevideo_carousel_keyboard
from bayram.contracts import Language
from bayram.logging import get_logger
from bayram.namevideo.offer import Offer, OfferedTemplate
from bayram.namevideo.service import default_lang_for

__all__ = [
    "CAROUSEL_CAPTION_KEY",
    "CAROUSEL_HINT_DRAWN_KEY",
    "CAROUSEL_HINT_KEY",
    "CAROUSEL_HINT_PHOTO_KEY",
    "PREVIEW_HEIGHT",
    "PREVIEW_WIDTH",
    "carousel_caption",
    "clear_preview_cache",
    "edit_carousel",
    "open_carousel_message",
    "preview_file_id",
    "preview_file_name",
    "retire_preview",
    "template_title",
]

_LOG = get_logger(__name__)

CAROUSEL_CAPTION_KEY: Final[str] = "namevideo.carousel.caption"
CAROUSEL_HINT_KEY: Final[str] = "namevideo.carousel.hint"
CAROUSEL_HINT_DRAWN_KEY: Final[str] = "namevideo.carousel.hint_drawn"
CAROUSEL_HINT_PHOTO_KEY: Final[str] = "namevideo.carousel.hint_photo"

#: Passed so Telegram reserves the 9:16 frame before the video loads (§4.4).
PREVIEW_WIDTH: Final[int] = 360
PREVIEW_HEIGHT: Final[int] = 640

_HTML: Final[str] = "HTML"
_NOT_MODIFIED: Final[str] = "message is not modified"
_CANNOT_EDIT: Final[tuple[str, ...]] = (
    "message to edit not found",
    "message can't be edited",
    "message can not be edited",
)
_MAX_RETRY_WAIT_S: Final[int] = 5

#: ``(bot id, preview file name) -> Telegram file_id``. In-process by design (§4.4).
_PREVIEW_FILE_IDS: dict[tuple[int, str], str] = {}


def clear_preview_cache() -> None:
    """Forget every cached preview ``file_id`` (tests; a bot never needs to)."""
    _PREVIEW_FILE_IDS.clear()


def preview_file_name(template: OfferedTemplate, language: Language) -> str:
    """The preview MP4 of this user's default video language for ``template``."""
    lang = default_lang_for(language, template.languages)
    return template.previews[lang].mp4


def preview_file_id(bot: Bot, file_name: str) -> str | None:
    return _PREVIEW_FILE_IDS.get((bot.id, file_name))


def _remember(bot: Bot, file_name: str, message: Message | bool | None) -> None:
    if isinstance(message, Message) and message.video is not None:
        _PREVIEW_FILE_IDS[(bot.id, file_name)] = message.video.file_id


def _forget(bot: Bot, file_name: str) -> None:
    _PREVIEW_FILE_IDS.pop((bot.id, file_name), None)


def _media(bot: Bot, previews_dir: Path, file_name: str) -> str | FSInputFile:
    cached = preview_file_id(bot, file_name)
    if cached is not None:
        return cached
    return FSInputFile(previews_dir / file_name, filename=file_name)


def template_title(template: OfferedTemplate, language: Language) -> str:
    titles = template.entry.titles
    return titles.get(language.value) or titles.get("en") or template.id


def carousel_caption(offer: Offer, template: OfferedTemplate, language: Language) -> str:
    """``<b>title</b> · n/N`` and the hint; ``n/N`` over the offered templates only."""
    hint = translate(
        CAROUSEL_HINT_KEY if template.speaks_name else CAROUSEL_HINT_DRAWN_KEY, language
    )
    if template.takes_photo:
        hint = f"{hint}\n{translate(CAROUSEL_HINT_PHOTO_KEY, language)}"
    return translate(
        CAROUSEL_CAPTION_KEY,
        language,
        title=template_title(template, language),
        position=offer.position(template.id),
        total=len(offer.templates),
        hint=hint,
    )


async def retire_preview(bot: Bot, state: FSMContext, chat_id: int) -> None:
    """Delete the tracked carousel (falls back to stripping its keyboard) and forget it."""
    data = await state.get_data()
    tracked = data.get(NAMEVIDEO_PREVIEW_MESSAGE_ID_KEY)
    if isinstance(tracked, int) and not isinstance(tracked, bool):
        await retire_message_id(bot, chat_id, tracked)
    if data.get(NAMEVIDEO_PREVIEW_MESSAGE_ID_KEY) is not None:
        await state.update_data({NAMEVIDEO_PREVIEW_MESSAGE_ID_KEY: None})


async def open_carousel_message(
    bot: Bot,
    state: FSMContext,
    *,
    chat_id: int,
    offer: Offer,
    template: OfferedTemplate,
    language: Language,
    previews_dir: Path,
    miniapp_url: str,
) -> Message | None:
    """Put a NEW carousel up at ``template``, retiring the old one and the tracked screen.

    Never raises: a refused send is logged and the customer can press the menu button again.
    """
    await retire_preview(bot, state, chat_id)
    await retire_tracked_screen(state, bot, chat_id)
    caption = carousel_caption(offer, template, language)
    markup = namevideo_carousel_keyboard(
        template.id, language, miniapp_url, neighbours=offer.neighbours(template.id)
    )
    file_name = preview_file_name(template, language)
    sent: Message | None = None
    for _ in range(2):
        media = _media(bot, previews_dir, file_name)
        is_cached = isinstance(media, str)
        try:
            sent = await bot.send_video(
                chat_id,
                video=media,
                width=PREVIEW_WIDTH,
                height=PREVIEW_HEIGHT,
                supports_streaming=True,
                caption=caption,
                parse_mode=_HTML,
                reply_markup=markup,
            )
        except TelegramRetryAfter as exc:
            _LOG.warning(
                "the name-video carousel was rate limited; dropped",
                extra={"retry_after": exc.retry_after, "template_id": template.id},
            )
            return None
        except TelegramBadRequest as exc:
            if is_cached:
                # A stale file_id (another bot token): upload once instead.
                _forget(bot, file_name)
                continue
            _LOG.warning(
                "the name-video carousel could not be sent",
                extra={"failure": repr(exc), "template_id": template.id},
            )
            return None
        except (TelegramAPIError, OSError) as exc:
            _LOG.warning(
                "the name-video carousel could not be sent",
                extra={"failure": repr(exc), "template_id": template.id},
            )
            return None
        break
    if sent is None:
        return None
    _remember(bot, file_name, sent)
    note_sent(sent.message_id)
    await state.update_data({NAMEVIDEO_PREVIEW_MESSAGE_ID_KEY: sent.message_id})
    return sent


async def edit_carousel(
    bot: Bot,
    state: FSMContext,
    *,
    chat_id: int,
    message_id: int,
    offer: Offer,
    template: OfferedTemplate,
    language: Language,
    previews_dir: Path,
    miniapp_url: str,
) -> Message | None:
    """Step the carousel in ``message_id`` to ``template`` with ``editMessageMedia``.

    Falls back to :func:`open_carousel_message` when the message can no longer be edited.
    Never raises; ``None`` means nothing was drawn (a dropped tap).
    """
    caption = carousel_caption(offer, template, language)
    markup = namevideo_carousel_keyboard(
        template.id, language, miniapp_url, neighbours=offer.neighbours(template.id)
    )
    file_name = preview_file_name(template, language)
    attempts = 0
    while attempts < 3:
        attempts += 1
        media = _media(bot, previews_dir, file_name)
        is_cached = isinstance(media, str)
        try:
            edited = await bot.edit_message_media(
                chat_id=chat_id,
                message_id=message_id,
                media=InputMediaVideo(
                    media=media,
                    caption=caption,
                    parse_mode=_HTML,
                    width=PREVIEW_WIDTH,
                    height=PREVIEW_HEIGHT,
                    supports_streaming=True,
                ),
                reply_markup=markup,
            )
        except TelegramRetryAfter as exc:
            if exc.retry_after > _MAX_RETRY_WAIT_S or attempts > 1:
                _LOG.info(
                    "a name-video carousel step was rate limited; dropped",
                    extra={"retry_after": exc.retry_after, "template_id": template.id},
                )
                return None
            await asyncio.sleep(exc.retry_after)
            continue
        except TelegramBadRequest as exc:
            text = (exc.message or "").lower()
            if _NOT_MODIFIED in text:
                return None
            if any(phrase in text for phrase in _CANNOT_EDIT):
                return await open_carousel_message(
                    bot,
                    state,
                    chat_id=chat_id,
                    offer=offer,
                    template=template,
                    language=language,
                    previews_dir=previews_dir,
                    miniapp_url=miniapp_url,
                )
            if is_cached:
                _forget(bot, file_name)
                continue
            _LOG.info(
                "a name-video carousel step could not be drawn",
                extra={"failure": repr(exc), "template_id": template.id},
            )
            return None
        except (TelegramAPIError, OSError) as exc:
            _LOG.info(
                "a name-video carousel step could not be drawn",
                extra={"failure": repr(exc), "template_id": template.id},
            )
            return None
        _remember(bot, file_name, edited)
        note_sent(message_id)
        await state.update_data({NAMEVIDEO_PREVIEW_MESSAGE_ID_KEY: message_id})
        return edited if isinstance(edited, Message) else None
    return None
