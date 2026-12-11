"""The New Year card carousel: the bot's one ANIMATION screen (NEW_YEAR_CARDS_SPEC §4.4).

Adapted from the feat/postcards carousel pattern (``present_photo`` / ``_edit`` /
``retire_preview``), photo changed to animation; that branch is not imported.

The text-screen machinery cannot draw or retire media (``common._edit_or_send`` answers a
press on media with a NEW text message; ``cleanup.retire_message`` never deletes media), so
the preview is tracked under its own FSM key, :data:`NEWYEAR_PREVIEW_MESSAGE_ID_KEY`:

* **open** (menu button, "make another", "back to cards"): retire any old carousel and the
  tracked text screen, ``sendAnimation``, track the new message;
* **step** (◀️ ▶️): ``editMessageMedia`` on the pressed message, swallowing "message is not
  modified", falling back to open when the message cannot be edited, waiting out one short
  flood-control pause;
* **leave** (Pick, Close): :func:`retire_preview` deletes it by id and forgets it.

Previews are the committed ``bayram.cards`` package files. The first upload of each is cached
in-process by Telegram ``file_id`` (keyed by bot id, style and ``PREVIEW_VERSION``), so after a
restart each of the 26 is uploaded once. A delivered card is sent by the worker and is never
tracked here, so it is never retired.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from contextlib import contextmanager
from importlib.resources import as_file, files
from pathlib import Path
from typing import Final

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest, TelegramRetryAfter
from aiogram.fsm.context import FSMContext
from aiogram.types import FSInputFile, InputMediaAnimation, Message

from bayram.bot.cleanup import NEWYEAR_PREVIEW_MESSAGE_ID_KEY, note_sent, retire_message_id
from bayram.bot.handlers.common import retire_tracked_screen
from bayram.bot.i18n import translate
from bayram.bot.keyboards import newyear_carousel_keyboard
from bayram.cards.catalogue import CATALOGUE, PREVIEW_VERSION, CardStyle, preview_filename
from bayram.contracts import Language
from bayram.logging import get_logger

__all__ = [
    "CAROUSEL_CAPTION_KEY",
    "CAROUSEL_HINT_KEY",
    "PREVIEW_HEIGHT",
    "PREVIEW_WIDTH",
    "carousel_caption",
    "clear_preview_cache",
    "edit_carousel",
    "open_carousel_message",
    "preview_file_id",
    "retire_preview",
]

_LOG = get_logger(__name__)

CAROUSEL_CAPTION_KEY: Final[str] = "newyear.carousel.caption"
CAROUSEL_HINT_KEY: Final[str] = "newyear.carousel.hint"

#: The preview's drawn size (§2.7). Passed so Telegram reserves the 4:5 frame before loading.
PREVIEW_WIDTH: Final[int] = 540
PREVIEW_HEIGHT: Final[int] = 675

_HTML: Final[str] = "HTML"
_NOT_MODIFIED: Final[str] = "message is not modified"
#: Telegram's words for "this message can no longer be edited": open a fresh carousel instead.
_CANNOT_EDIT: Final[tuple[str, ...]] = (
    "message to edit not found",
    "message can't be edited",
    "message can not be edited",
)
#: A flood-control pause at most this long is waited out once; a longer one drops the tap.
_MAX_RETRY_WAIT_S: Final[int] = 5

#: ``(bot id, style id, PREVIEW_VERSION) -> Telegram file_id``. In-process by design (§4.4).
_PREVIEW_FILE_IDS: dict[tuple[int, str, int], str] = {}


def clear_preview_cache() -> None:
    """Forget every cached preview ``file_id`` (tests; a bot never needs to)."""
    _PREVIEW_FILE_IDS.clear()


def preview_file_id(bot: Bot, style_id: str) -> str | None:
    """The cached ``file_id`` of this style's preview for this bot, if it was uploaded."""
    return _PREVIEW_FILE_IDS.get((bot.id, style_id, PREVIEW_VERSION))


def _remember(bot: Bot, style_id: str, message: Message | bool | None) -> None:
    if isinstance(message, Message) and message.animation is not None:
        _PREVIEW_FILE_IDS[(bot.id, style_id, PREVIEW_VERSION)] = message.animation.file_id


def _forget(bot: Bot, style_id: str) -> None:
    _PREVIEW_FILE_IDS.pop((bot.id, style_id, PREVIEW_VERSION), None)


@contextmanager
def _preview_media(bot: Bot, style_id: str) -> Iterator[str | FSInputFile]:
    """The cached ``file_id``, or the packaged preview MP4 as an upload."""
    cached = preview_file_id(bot, style_id)
    if cached is not None:
        yield cached
        return
    resource = files("bayram.cards") / "assets" / "previews" / preview_filename(style_id, "mp4")  # type: ignore[arg-type]
    with as_file(resource) as path:
        yield FSInputFile(Path(path), filename=preview_filename(style_id, "mp4"))  # type: ignore[arg-type]


def carousel_caption(card: CardStyle, language: Language) -> str:
    """``<b>title</b> · n/26`` and the hint. The title comes from the catalogue, not a locale."""
    title = card.titles.get(language.value) or card.titles["en"]
    return translate(
        CAROUSEL_CAPTION_KEY,
        language,
        title=title,
        position=card.order,
        total=len(CATALOGUE),
        hint=translate(CAROUSEL_HINT_KEY, language),
    )


async def retire_preview(bot: Bot, state: FSMContext, chat_id: int) -> None:
    """Delete the tracked carousel (falls back to stripping its keyboard) and forget it."""
    data = await state.get_data()
    tracked = data.get(NEWYEAR_PREVIEW_MESSAGE_ID_KEY)
    if isinstance(tracked, int) and not isinstance(tracked, bool):
        await retire_message_id(bot, chat_id, tracked)
    if data.get(NEWYEAR_PREVIEW_MESSAGE_ID_KEY) is not None:
        await state.update_data({NEWYEAR_PREVIEW_MESSAGE_ID_KEY: None})


async def open_carousel_message(
    bot: Bot,
    state: FSMContext,
    *,
    chat_id: int,
    card: CardStyle,
    language: Language,
    miniapp_url: str,
) -> Message | None:
    """Put a NEW carousel up at ``card``, retiring the old one and the tracked text screen.

    Never raises: a refused send is logged and the customer can press the menu button again.
    """
    await retire_preview(bot, state, chat_id)
    await retire_tracked_screen(state, bot, chat_id)
    caption = carousel_caption(card, language)
    markup = newyear_carousel_keyboard(card.id, language, miniapp_url)
    sent: Message | None = None
    for _ in range(2):
        with _preview_media(bot, card.id) as media:
            is_cached = isinstance(media, str)
            try:
                sent = await bot.send_animation(
                    chat_id,
                    animation=media,
                    width=PREVIEW_WIDTH,
                    height=PREVIEW_HEIGHT,
                    caption=caption,
                    parse_mode=_HTML,
                    reply_markup=markup,
                )
            except TelegramRetryAfter as exc:
                _LOG.warning(
                    "the card carousel was rate limited; dropped",
                    extra={"retry_after": exc.retry_after, "style_id": card.id},
                )
                return None
            except TelegramBadRequest as exc:
                if is_cached:
                    # A stale file_id (another bot token, a purged file): upload once instead.
                    _forget(bot, card.id)
                    continue
                _LOG.warning(
                    "the card carousel could not be sent",
                    extra={"failure": repr(exc), "style_id": card.id},
                )
                return None
            except (TelegramAPIError, OSError) as exc:
                _LOG.warning(
                    "the card carousel could not be sent",
                    extra={"failure": repr(exc), "style_id": card.id},
                )
                return None
        break
    if sent is None:
        return None
    _remember(bot, card.id, sent)
    note_sent(sent.message_id)
    await state.update_data({NEWYEAR_PREVIEW_MESSAGE_ID_KEY: sent.message_id})
    return sent


async def edit_carousel(
    bot: Bot,
    state: FSMContext,
    *,
    chat_id: int,
    message_id: int,
    card: CardStyle,
    language: Language,
    miniapp_url: str,
) -> Message | None:
    """Step the carousel shown in ``message_id`` to ``card`` with ``editMessageMedia``.

    Falls back to :func:`open_carousel_message` when Telegram says the message can no longer
    be edited. Never raises; ``None`` means nothing was drawn (a dropped tap).
    """
    caption = carousel_caption(card, language)
    markup = newyear_carousel_keyboard(card.id, language, miniapp_url)
    attempts = 0
    while attempts < 3:
        attempts += 1
        with _preview_media(bot, card.id) as media:
            is_cached = isinstance(media, str)
            try:
                edited = await bot.edit_message_media(
                    chat_id=chat_id,
                    message_id=message_id,
                    media=InputMediaAnimation(
                        media=media,
                        caption=caption,
                        parse_mode=_HTML,
                        width=PREVIEW_WIDTH,
                        height=PREVIEW_HEIGHT,
                    ),
                    reply_markup=markup,
                )
            except TelegramRetryAfter as exc:
                if exc.retry_after > _MAX_RETRY_WAIT_S or attempts > 1:
                    _LOG.info(
                        "a carousel step was rate limited; dropped",
                        extra={"retry_after": exc.retry_after, "style_id": card.id},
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
                        card=card,
                        language=language,
                        miniapp_url=miniapp_url,
                    )
                if is_cached:
                    _forget(bot, card.id)
                    continue
                _LOG.info(
                    "a carousel step could not be drawn",
                    extra={"failure": repr(exc), "style_id": card.id},
                )
                return None
            except (TelegramAPIError, OSError) as exc:
                _LOG.info(
                    "a carousel step could not be drawn",
                    extra={"failure": repr(exc), "style_id": card.id},
                )
                return None
        _remember(bot, card.id, edited)
        note_sent(message_id)
        await state.update_data({NEWYEAR_PREVIEW_MESSAGE_ID_KEY: message_id})
        return edited if isinstance(edited, Message) else None
    return None
