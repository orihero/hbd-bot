"""Delivering a finished New Year card into the customer's bot chat (NEW_YEAR_CARDS_SPEC §4.6).

**Runs in the WORKER**, called by ``bayram.runtime.newyear_job`` after a render (or on a resend
of a cached card). It must therefore never import ``bayram.bot.handlers``: the worker loads
this module, not the bot's router. Its only bot-side imports are the catalogue
(``translate``) and the callback contract (:mod:`bayram.bot.newyear_callbacks`); the buttons
are built here rather than in ``keyboards.py`` for the same reason.

The chat is ``card.telegram_user_id`` (a private chat's id equals the user id) and every line
is in ``card.ui_language`` — the customer's interface language, not the card's.

**Media always comes from** ``storage.get`` (or a cached Telegram ``file_id``), never from a
path: the job's scratch directory is gone by the time this runs, and ``Storage`` exposes no
path, which also keeps this correct for a future S3 backend.

**Nothing delivered is tracked** under any FSM key, so no later ``present()`` can delete the
customer's card, and the "make another" buttons are stateless.

**Handoff.** CORE wrote this in phase 0; it is BOT-owned from phase 1, which may polish copy
and layout but not the two signatures (§8).
"""

from __future__ import annotations

from typing import Final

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
from bayram.bot.newyear_callbacks import NEWYEAR_NO_STYLE, NewYearAction, NewYearCB
from bayram.cards.catalogue import style as catalogue_style
from bayram.cards.ports import CardRow, DeliveredIds, DeliveryErrorCode
from bayram.contracts import Err, Language, Result, Storage, err, ok
from bayram.errors import DeliveryError
from bayram.logging import get_logger

__all__ = [
    "CARD_DOWNLOAD_STEM",
    "CardDeliveryError",
    "deliver_card",
    "deliver_failure",
    "delivery_error_code",
]

_LOG = get_logger(__name__)

#: The file name Telegram shows for an uploaded card — never the recipient's name.
CARD_DOWNLOAD_STEM: Final[str] = "bayram-yangi-yil"
#: The card's drawn size (§2.4); passed so Telegram reserves the right aspect before loading.
_CARD_WIDTH: Final[int] = 1080
_CARD_HEIGHT: Final[int] = 1350
#: Telegram's caption ceiling.
_MAX_CAPTION_CHARS: Final[int] = 1_024
_HTML: Final[str] = "HTML"

_READY_CAPTION_KEY: Final[str] = "newyear.ready_caption"
_AFTER_KEY: Final[str] = "newyear.after"
_FAILED_KEY: Final[str] = "newyear.failed"
_UNAVAILABLE_KEY: Final[str] = "newyear.unavailable"
_RETRY_BUTTON_KEY: Final[str] = "button.newyear_retry"
_ANOTHER_BUTTON_KEY: Final[str] = "button.newyear_another"
_CLOSE_BUTTON_KEY: Final[str] = "button.newyear_close"

_CHAT_NOT_FOUND: Final[str] = "chat not found"
_NOTHING_TO_DELETE: Final[tuple[str, ...]] = (
    "message to delete not found",
    "message can't be deleted",
)


class CardDeliveryError(DeliveryError):
    """A delivery that did not reach the chat. ``delivery_code`` is the §2.8 step 7 code."""

    def __init__(self, delivery_code: DeliveryErrorCode, *, cause: BaseException | None = None):
        super().__init__(
            "a New Year card could not be delivered",
            context={"delivery_error": delivery_code},
            cause=cause,
        )
        self.delivery_code: DeliveryErrorCode = delivery_code


def delivery_error_code(error: BaseException) -> DeliveryErrorCode:
    """The ``delivery_error`` code an ``Err`` from :func:`deliver_card` carries."""
    if isinstance(error, CardDeliveryError):
        return error.delivery_code
    return "network"


def _classify(exc: TelegramAPIError) -> DeliveryErrorCode:
    if isinstance(exc, TelegramForbiddenError):
        return "blocked"
    if isinstance(exc, TelegramBadRequest):
        if _CHAT_NOT_FOUND in (exc.message or "").casefold():
            return "chat_not_found"
        return "bad_request"
    return "network"


def _title(card: CardRow, language: Language) -> str:
    found = catalogue_style(card.style_id)
    if found is None:
        return card.style_id
    return found.titles.get(str(language), found.titles.get("en", card.style_id))


def _after_keyboard(card: CardRow, language: Language) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=translate(_ANOTHER_BUTTON_KEY, language),
                    callback_data=NewYearCB(action=NewYearAction.AGAIN, style=card.style_id).pack(),
                ),
                InlineKeyboardButton(
                    text=translate(_CLOSE_BUTTON_KEY, language),
                    callback_data=NewYearCB(
                        action=NewYearAction.CLOSE, style=NEWYEAR_NO_STYLE
                    ).pack(),
                ),
            ]
        ]
    )


def _retry_keyboard(card: CardRow, language: Language) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=translate(_RETRY_BUTTON_KEY, language),
                    callback_data=NewYearCB(action=NewYearAction.PICK, style=card.style_id).pack(),
                )
            ]
        ]
    )


async def _media(
    storage: Storage, key: str | None, file_id: str | None, filename: str
) -> InputFile | str | CardDeliveryError:
    """The cached ``file_id``, or the stored bytes as an upload, or why neither exists."""
    if file_id:
        return file_id
    if not key:
        return CardDeliveryError("storage")
    fetched = await storage.get(key)
    if isinstance(fetched, Err):
        return CardDeliveryError("storage", cause=fetched.error)
    return BufferedInputFile(fetched.value, filename=filename)


def _animation_file_id(message: Message) -> str | None:
    if message.animation is not None:
        return message.animation.file_id
    if message.document is not None:
        return message.document.file_id
    return None


def _photo_file_id(message: Message) -> str | None:
    return message.photo[-1].file_id if message.photo else None


def _log_context(card: CardRow) -> dict[str, object]:
    """What a delivery log line may carry. Never a name (§3.2)."""
    return {"card_id": str(card.id), "style_id": card.style_id, "channel": card.channel}


async def deliver_card(
    bot: Bot,
    card: CardRow,
    *,
    storage: Storage,
    progress_message_id: int | None,
) -> Result[DeliveredIds]:
    """Send the card, then the still, retire the progress message, then offer another (§4.6).

    Any Telegram or storage error on the two sends is an ``Err`` carrying a
    :class:`CardDeliveryError` (read it with :func:`delivery_error_code`); the job records it
    and never changes the card's status. Retiring the progress message and the closing
    "make another" line are best effort once the card itself has arrived: their failure is
    logged and the card's ``file_id``s are still returned, so a resend needs no upload.
    """
    chat_id = card.telegram_user_id
    if chat_id is None or card.recipient_name is None:
        return err(CardDeliveryError("chat_not_found"))
    language = card.ui_language
    title = _title(card, language)
    caption = translate(_READY_CAPTION_KEY, language, title=title, name=card.recipient_name)

    animation = await _media(
        storage, card.mp4_key, card.tg_animation_file_id, f"{CARD_DOWNLOAD_STEM}.mp4"
    )
    if isinstance(animation, CardDeliveryError):
        return err(animation)
    try:
        sent_animation = await bot.send_animation(
            chat_id,
            animation=animation,
            width=_CARD_WIDTH,
            height=_CARD_HEIGHT,
            caption=caption[:_MAX_CAPTION_CHARS],
            parse_mode=_HTML,
        )
    except TelegramAPIError as exc:
        code = _classify(exc)
        _LOG.warning(
            "a New Year card could not be sent",
            extra={**_log_context(card), "delivery_error": code, "detail": type(exc).__name__},
        )
        return err(CardDeliveryError(code, cause=exc))
    animation_id = _animation_file_id(sent_animation) or card.tg_animation_file_id

    photo = await _media(storage, card.jpg_key, card.tg_photo_file_id, f"{CARD_DOWNLOAD_STEM}.jpg")
    if isinstance(photo, CardDeliveryError):
        return err(photo)
    try:
        sent_photo = await bot.send_photo(chat_id, photo=photo)
    except TelegramAPIError as exc:
        code = _classify(exc)
        _LOG.warning(
            "a New Year card's still could not be sent",
            extra={**_log_context(card), "delivery_error": code, "detail": type(exc).__name__},
        )
        return err(CardDeliveryError(code, cause=exc))
    photo_id = _photo_file_id(sent_photo) or card.tg_photo_file_id

    if progress_message_id is not None:
        await _delete_quietly(bot, chat_id, progress_message_id, card)
    try:
        await bot.send_message(
            chat_id,
            translate(_AFTER_KEY, language, name=card.recipient_name),
            parse_mode=_HTML,
            reply_markup=_after_keyboard(card, language),
        )
    except TelegramAPIError as exc:
        _LOG.warning(
            "the line after a delivered New Year card could not be sent",
            extra={**_log_context(card), "detail": type(exc).__name__},
        )
    return ok(DeliveredIds(animation_file_id=animation_id, photo_file_id=photo_id))


async def _delete_quietly(bot: Bot, chat_id: int, message_id: int, card: CardRow) -> None:
    try:
        await bot.delete_message(chat_id, message_id)
    except TelegramBadRequest as exc:
        if not any(text in (exc.message or "").casefold() for text in _NOTHING_TO_DELETE):
            _LOG.info(
                "the card's progress message could not be deleted",
                extra={**_log_context(card), "detail": type(exc).__name__},
            )
    except TelegramAPIError as exc:
        _LOG.info(
            "the card's progress message could not be deleted",
            extra={**_log_context(card), "detail": type(exc).__name__},
        )


async def _edit_progress(
    bot: Bot, chat_id: int, message_id: int, text: str, markup: InlineKeyboardMarkup | None
) -> bool:
    """Edit the progress message in place; ``False`` when it is gone or no longer editable."""
    try:
        await bot.edit_message_text(
            text, chat_id=chat_id, message_id=message_id, parse_mode=_HTML, reply_markup=markup
        )
    except TelegramBadRequest:
        return False
    return True


async def deliver_failure(bot: Bot, card: CardRow, *, progress_message_id: int | None) -> None:
    """Tell the customer the card failed (§4.6). Never raises.

    Edits the progress message into ``newyear.failed`` with a "try again" button (PICK on the
    same style), or sends it when there is no progress message (or it can no longer be
    edited). For ``failure_code='disabled'`` the copy is ``newyear.unavailable`` and there is
    no button: trying again would meet the same switch.
    """
    chat_id = card.telegram_user_id
    if chat_id is None:
        return
    language = card.ui_language
    if card.failure_code == "disabled":
        text = translate(_UNAVAILABLE_KEY, language)
        markup: InlineKeyboardMarkup | None = None
    else:
        text = translate(_FAILED_KEY, language)
        markup = _retry_keyboard(card, language)
    try:
        if progress_message_id is not None and await _edit_progress(
            bot, chat_id, progress_message_id, text, markup
        ):
            return
        await bot.send_message(chat_id, text, parse_mode=_HTML, reply_markup=markup)
    except Exception as exc:  # the job's failure path must never be broken by a notice
        _LOG.warning(
            "the New Year card failure notice could not be sent",
            extra={**_log_context(card), "detail": type(exc).__name__},
        )
