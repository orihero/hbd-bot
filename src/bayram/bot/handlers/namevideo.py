"""New Year name videos in the bot: carousel, language, name, optional photo, submit.

NEW_YEAR_NAME_VIDEO_SPEC §4. The carousel is STATELESS: its buttons carry the template id
(never an index) and work from any state except ``Wizard.submitting``. Only the typed steps
borrow the FSM, as :class:`~bayram.bot.states.NameVideo`; the state the customer was in before
— possibly a parked song draft — is stored under ``NAMEVIDEO_PARKED_STATE_KEY`` and put back
the moment the video is submitted or abandoned.

**Photos never touch FSM data** (it is Redis): no bytes, no ``file_id``. The photo is the
last step, and the handler that receives it downloads it and submits it in the same frame.
**Names are never logged.**

Rendering and delivery happen in the worker (``bayram.runtime.namevideo_job``,
``bayram.bot.namevideo_delivery``). This module asks ``bayram.namevideo.service.request_video``
for a video and turns a refusal into copy on the progress message.
"""

from __future__ import annotations

import io
from dataclasses import dataclass, replace
from typing import Final
from uuid import UUID
from zoneinfo import ZoneInfo

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from bayram.app.checkout import (
    ChargeRefused,
    CheckoutUnavailable,
    NowhereToPay,
    PaidInline,
    PaymentStarted,
)
from bayram.app.identity import Account
from bayram.bot.callbacks import NameVideoAction, NameVideoCB, NameVideoPayCB
from bayram.bot.cleanup import (
    NAMEVIDEO_LANG_KEY,
    NAMEVIDEO_PARKED_STATE_KEY,
    NAMEVIDEO_RECIPIENT_KEY,
    NAMEVIDEO_TEMPLATE_KEY,
    note_sent,
    retire_message_id,
)
from bayram.bot.deps import BotDeps
from bayram.bot.handlers.common import (
    COMMAND_PREFIX,
    error_text,
    is_menu_label,
    present,
    retire_tracked_screen,
    say,
    ui_language,
)
from bayram.bot.handlers.newyear import restore_parked_state as restore_newyear_state
from bayram.bot.i18n import translate
from bayram.bot.keyboards import (
    namevideo_language_keyboard,
    namevideo_name_keyboard,
    namevideo_offer_keyboard,
    namevideo_photo_keyboard,
)
from bayram.bot.namevideo_callbacks import NAMEVIDEO_DEFAULT_RAIL
from bayram.bot.namevideo_screens import (
    edit_carousel,
    open_carousel_message,
    retire_preview,
    template_title,
)
from bayram.bot.pricing import format_amount
from bayram.bot.screens import Screen, checkout_link_screen, menu_screen
from bayram.bot.states import NameVideo, Wizard
from bayram.cards.text import CardName, NameRefusal, clean_name
from bayram.cards.wire import owner_key_for_telegram
from bayram.contracts import Err, Language
from bayram.logging import get_logger
from bayram.namevideo.offer import Offer, OfferedTemplate
from bayram.namevideo.paid import PaidStart, start_paid_video
from bayram.namevideo.photo_intake import MAX_PHOTO_BYTES, PHOTO_MIME_TYPES, PhotoProblem
from bayram.namevideo.policy import NameVideoPolicy
from bayram.namevideo.service import (
    PhotoUpload,
    VideoOffer,
    VideoPorts,
    VideoRefusal,
    VideoRefusalCode,
    VideoRequest,
    default_lang_for,
    request_video,
)
from bayram.namevideo.wire import purchase_key

__all__ = [
    "MIN_PHOTO_SIDE",
    "NAMEVIDEO_NAME_REFUSED_KEYS",
    "build_router",
    "is_namevideo_state",
    "open_video_carousel",
    "restore_parked_state",
]

_LOG = get_logger(__name__)

# -- Copy keys (§4.7). Every one ends in ``_KEY`` so ``test_locale_contract`` sees it. --------
ASK_LANG_KEY: Final[str] = "namevideo.ask_lang"
ASK_NAME_KEY: Final[str] = "namevideo.ask_name"
ASK_PHOTO_KEY: Final[str] = "namevideo.ask_photo"
SEND_PHOTO_OR_SKIP_KEY: Final[str] = "namevideo.send_photo_or_skip"
PHOTO_SEND_AS_PHOTO_KEY: Final[str] = "namevideo.photo_send_as_photo"
PHOTO_TOO_LARGE_KEY: Final[str] = "namevideo.photo_too_large"
PHOTO_FAILED_KEY: Final[str] = "namevideo.photo_failed"
TYPE_LETTERS_KEY: Final[str] = "namevideo.type_letters"
RENDERING_KEY: Final[str] = "namevideo.rendering"
CAP_REACHED_KEY: Final[str] = "namevideo.cap_reached"
BUSY_KEY: Final[str] = "namevideo.busy"
JUST_SENT_KEY: Final[str] = "namevideo.just_sent"
QUEUE_FULL_KEY: Final[str] = "namevideo.queue_full"
UNAVAILABLE_KEY: Final[str] = "namevideo.unavailable"
GONE_KEY: Final[str] = "namevideo.gone"
EXTRA_OFFER_KEY: Final[str] = "namevideo.extra_offer"
OFFER_EXPIRED_KEY: Final[str] = "namevideo.offer_expired"
PAID_STARTED_KEY: Final[str] = "namevideo.paid_started"
PAID_CREDIT_KEY: Final[str] = "namevideo.paid_credit"
CHECKOUT_UNAVAILABLE_KEY: Final[str] = "checkout.unavailable"
CHECKOUT_FAILED_KEY: Final[str] = "checkout.failed"

NAME_REFUSED_EMPTY_KEY: Final[str] = "namevideo.name_refused.empty"
NAME_REFUSED_TOO_SHORT_KEY: Final[str] = "namevideo.name_refused.too_short"
NAME_REFUSED_TOO_LONG_KEY: Final[str] = "namevideo.name_refused.too_long"
NAME_REFUSED_TOO_MANY_WORDS_KEY: Final[str] = "namevideo.name_refused.too_many_words"
NAME_REFUSED_BAD_CHARS_KEY: Final[str] = "namevideo.name_refused.bad_chars"
NAME_REFUSED_MIXED_SCRIPT_KEY: Final[str] = "namevideo.name_refused.mixed_script"
NAME_REFUSED_LINK_KEY: Final[str] = "namevideo.name_refused.link"
NAME_REFUSED_NOT_ALLOWED_KEY: Final[str] = "namevideo.name_refused.not_allowed"

#: Every name refusal to its copy, written out so the catalogue tests see every key (§4.5).
NAMEVIDEO_NAME_REFUSED_KEYS: Final[dict[NameRefusal, str]] = {
    NameRefusal.EMPTY: NAME_REFUSED_EMPTY_KEY,
    NameRefusal.TOO_SHORT: NAME_REFUSED_TOO_SHORT_KEY,
    NameRefusal.TOO_LONG: NAME_REFUSED_TOO_LONG_KEY,
    NameRefusal.TOO_MANY_WORDS: NAME_REFUSED_TOO_MANY_WORDS_KEY,
    NameRefusal.BAD_CHARS: NAME_REFUSED_BAD_CHARS_KEY,
    NameRefusal.MIXED_SCRIPT: NAME_REFUSED_MIXED_SCRIPT_KEY,
    NameRefusal.LINK: NAME_REFUSED_LINK_KEY,
    NameRefusal.NOT_ALLOWED: NAME_REFUSED_NOT_ALLOWED_KEY,
}

#: The engine's smallest usable photo side (§4.5; ``bayram.newyear.photo`` ``MIN_SIDE``).
MIN_PHOTO_SIDE: Final[int] = 160
#: What ``message.photo`` always is: Telegram recompresses photos to JPEG.
_TELEGRAM_PHOTO_MIME: Final[str] = "image/jpeg"
_DOWNLOAD_TIMEOUT_S: Final[int] = 30

_TASHKENT: Final[ZoneInfo] = ZoneInfo("Asia/Tashkent")

_NAMEVIDEO_STATES: Final[frozenset[str]] = frozenset(
    {
        state.state
        for state in (NameVideo.language, NameVideo.name, NameVideo.photo)
        if state.state is not None
    }
)
_FLOW_KEYS: Final[tuple[str, ...]] = (
    NAMEVIDEO_TEMPLATE_KEY,
    NAMEVIDEO_LANG_KEY,
    NAMEVIDEO_RECIPIENT_KEY,
    NAMEVIDEO_PARKED_STATE_KEY,
)


def is_namevideo_state(current: str | None) -> bool:
    """Whether ``current`` is one of the name-video steps."""
    return current in _NAMEVIDEO_STATES


async def restore_parked_state(state: FSMContext) -> None:
    """Leave the name-video steps: put the parked state back and drop the four flow keys.

    A no-op outside a ``NameVideo`` state. No other key is touched, so a parked song draft
    comes back exactly as it was (§4.3).
    """
    if not is_namevideo_state(await state.get_state()):
        return
    data = await state.get_data()
    parked = data.get(NAMEVIDEO_PARKED_STATE_KEY)
    await state.set_state(parked if isinstance(parked, str) else None)
    await state.set_data({key: value for key, value in data.items() if key not in _FLOW_KEYS})


async def _enter_step(
    state: FSMContext,
    step: object,
    *,
    template_id: str,
    lang: str | None,
    recipient: str | None = None,
) -> None:
    """Park the current state (unless already a name-video step) and enter ``step``.

    A New Year card step is LEFT first (its own parked state comes back), never parked: the
    two seasonal flows must not park each other, or finishing one would restore the other's
    stale step (§4.3).
    """
    await restore_newyear_state(state)
    current = await state.get_state()
    if not is_namevideo_state(current):
        await state.update_data({NAMEVIDEO_PARKED_STATE_KEY: current})
    await state.update_data(
        {
            NAMEVIDEO_TEMPLATE_KEY: template_id,
            NAMEVIDEO_LANG_KEY: lang,
            NAMEVIDEO_RECIPIENT_KEY: recipient,
        }
    )
    await state.set_state(step)  # type: ignore[arg-type]


def _offer(deps: BotDeps) -> Offer | None:
    """The current offer when name videos are available here, else ``None``."""
    if not deps.name_videos_available or deps.namevideo_ports is None:
        return None
    return deps.namevideo_ports.offer()


def _chat_of(event: Message | CallbackQuery) -> tuple[Bot, int] | None:
    message = event if isinstance(event, Message) else event.message
    bot = event.bot
    if bot is None or not isinstance(message, Message):
        return None
    return bot, message.chat.id


def _menu_after_close(language: Language, deps: BotDeps) -> Screen:
    return menu_screen(language, features=deps.menu_features)


async def open_video_carousel(
    event: Message | CallbackQuery, state: FSMContext, deps: BotDeps, *, start: str | None
) -> None:
    """Put a fresh carousel up at ``start`` (the first offered template when ``None``).

    The menu button, "another video" and "back to videos" land here. Not available →
    ``namevideo.unavailable``; an id that is not offered → ``namevideo.gone`` and the first.
    """
    language = await ui_language(state, deps)
    offer = _offer(deps)
    if offer is None or not offer or deps.namevideo_offer is None:
        await say(event, translate(UNAVAILABLE_KEY, language))
        return
    template = offer.get(start) if start is not None else offer.templates[0]
    if template is None:
        await say(event, translate(GONE_KEY, language))
        template = offer.templates[0]
    target = _chat_of(event)
    if target is None:
        return
    bot, chat_id = target
    await open_carousel_message(
        bot,
        state,
        chat_id=chat_id,
        offer=offer,
        template=template,
        language=language,
        previews_dir=deps.namevideo_offer.previews_dir,
        miniapp_url=deps.settings.miniapp_url,
    )


async def handle_show(
    callback: CallbackQuery, callback_data: NameVideoCB, state: FSMContext, deps: BotDeps
) -> None:
    """◀️ / ▶️: step the pressed carousel to the target template with ``editMessageMedia``."""
    await callback.answer()
    language = await ui_language(state, deps)
    offer = _offer(deps)
    if offer is None or not offer or deps.namevideo_offer is None:
        await say(callback, translate(UNAVAILABLE_KEY, language))
        return
    template = offer.get(callback_data.template)
    target = _chat_of(callback)
    if template is None or target is None or not isinstance(callback.message, Message):
        if template is None:
            await say(callback, translate(GONE_KEY, language))
        await open_video_carousel(callback, state, deps, start=None)
        return
    bot, chat_id = target
    await edit_carousel(
        bot,
        state,
        chat_id=chat_id,
        message_id=callback.message.message_id,
        offer=offer,
        template=template,
        language=language,
        previews_dir=deps.namevideo_offer.previews_dir,
        miniapp_url=deps.settings.miniapp_url,
    )


async def handle_again(
    callback: CallbackQuery, callback_data: NameVideoCB, state: FSMContext, deps: BotDeps
) -> None:
    """ "Another video" and "back to videos": a new carousel at the given template."""
    await callback.answer()
    await restore_parked_state(state)
    await open_video_carousel(callback, state, deps, start=callback_data.template)


async def handle_close(callback: CallbackQuery, state: FSMContext, deps: BotDeps) -> None:
    """⬅️ Menu: retire the carousel and show the menu. Nothing else in the session moves."""
    await callback.answer()
    await restore_parked_state(state)
    target = _chat_of(callback)
    if target is not None:
        bot, chat_id = target
        await retire_preview(bot, state, chat_id)
    await present(callback, _menu_after_close(await ui_language(state, deps), deps))


async def _offered_or_gone(
    event: Message | CallbackQuery, state: FSMContext, deps: BotDeps, template_id: object
) -> OfferedTemplate | None:
    """The offered template, or ``None`` after answering unavailable/gone (and redrawing)."""
    language = await ui_language(state, deps)
    offer = _offer(deps)
    if offer is None or not offer:
        await restore_parked_state(state)
        await say(event, translate(UNAVAILABLE_KEY, language))
        return None
    template = offer.get(template_id) if isinstance(template_id, str) else None
    if template is None:
        await restore_parked_state(state)
        await say(event, translate(GONE_KEY, language))
        await open_video_carousel(event, state, deps, start=None)
        return None
    return template


async def handle_pick(
    callback: CallbackQuery, callback_data: NameVideoCB, state: FSMContext, deps: BotDeps
) -> None:
    """✅ This one (also 🔁 Try again): park the state; ask the language or the name."""
    await callback.answer()
    template = await _offered_or_gone(callback, state, deps, callback_data.template)
    if template is None:
        return
    language = await ui_language(state, deps)
    target = _chat_of(callback)
    if target is not None:
        bot, chat_id = target
        await retire_preview(bot, state, chat_id)
    if len(template.languages) > 1:
        await _enter_step(state, NameVideo.language, template_id=template.id, lang=None)
        await present(callback, _ask_lang_screen(template, language))
        return
    await _enter_step(state, NameVideo.name, template_id=template.id, lang=template.languages[0])
    await present(callback, _ask_name_screen(template, language))


async def handle_lang(
    callback: CallbackQuery, callback_data: NameVideoCB, state: FSMContext, deps: BotDeps
) -> None:
    """A video language for the picked template: store it and ask the name."""
    await callback.answer()
    template = await _offered_or_gone(callback, state, deps, callback_data.template)
    if template is None:
        return
    language = await ui_language(state, deps)
    if callback_data.lang not in template.languages:
        await restore_parked_state(state)
        await say(callback, translate(GONE_KEY, language))
        await open_video_carousel(callback, state, deps, start=template.id)
        return
    await _enter_step(state, NameVideo.name, template_id=template.id, lang=callback_data.lang)
    await present(callback, _ask_name_screen(template, language))


def _ask_lang_screen(template: OfferedTemplate, language: Language) -> Screen:
    return Screen(
        translate(ASK_LANG_KEY, language, title=template_title(template, language)),
        namevideo_language_keyboard(
            template.id,
            template.languages,
            default_lang_for(language, template.languages),
            language,
        ),
    )


def _ask_name_screen(template: OfferedTemplate, language: Language) -> Screen:
    return Screen(
        translate(ASK_NAME_KEY, language, title=template_title(template, language)),
        namevideo_name_keyboard(template.id, language),
        is_text_expected=True,
    )


def _ask_photo_screen(name: str, language: Language) -> Screen:
    return Screen(
        translate(ASK_PHOTO_KEY, language, name=name),
        namevideo_photo_keyboard(language),
    )


@dataclass(frozen=True, slots=True)
class _Picked:
    template: OfferedTemplate
    lang: str
    recipient: str | None


async def _picked(state: FSMContext, deps: BotDeps) -> _Picked | None:
    """What the flow has stored, re-checked against the current offer."""
    data = await state.get_data()
    template_id = data.get(NAMEVIDEO_TEMPLATE_KEY)
    lang = data.get(NAMEVIDEO_LANG_KEY)
    recipient = data.get(NAMEVIDEO_RECIPIENT_KEY)
    offer = _offer(deps)
    if offer is None or not isinstance(template_id, str) or not isinstance(lang, str):
        return None
    template = offer.get(template_id)
    if template is None or lang not in template.languages:
        return None
    return _Picked(template, lang, recipient if isinstance(recipient, str) else None)


async def _lost_the_video(event: Message | CallbackQuery, state: FSMContext, deps: BotDeps) -> None:
    """The stored template is gone (no longer offered, or data lost): back to the carousel."""
    await restore_parked_state(state)
    language = await ui_language(state, deps)
    if _offer(deps) is None:
        await say(event, translate(UNAVAILABLE_KEY, language))
        return
    await say(event, translate(GONE_KEY, language))
    await open_video_carousel(event, state, deps, start=None)


def _is_not_an_answer(typed: str) -> bool:
    return typed.startswith(COMMAND_PREFIX) or is_menu_label(typed)


async def _moderator_allows(deps: BotDeps, name: CardName) -> bool:
    """Rule 6 at the step itself, so a refused word is answered where it can be retyped."""
    ports = deps.namevideo_ports
    if ports is None:
        return True
    try:
        return await ports.moderator.allows(name.text)
    except Exception as exc:
        _LOG.warning("the name-video moderator raised", extra={"detail": type(exc).__name__})
        return True


async def handle_name_typed(message: Message, state: FSMContext, deps: BotDeps) -> None:
    """The recipient's name. A command or a menu label is never stored (§4.5)."""
    language = await ui_language(state, deps)
    picked = await _picked(state, deps)
    if picked is None:
        await _lost_the_video(message, state, deps)
        return
    typed = (message.text or "").strip()
    if _is_not_an_answer(typed):
        _LOG.info("command- or menu-shaped text at the name-video name step; not stored")
        await present(message, _ask_name_screen(picked.template, language))
        return
    cleaned = clean_name(message.text or "", field="recipient")
    if isinstance(cleaned, NameRefusal) or not await _moderator_allows(deps, cleaned):
        reason = cleaned if isinstance(cleaned, NameRefusal) else NameRefusal.NOT_ALLOWED
        _LOG.info("name-video recipient name refused", extra={"reason": reason.value})
        await say(message, translate(NAMEVIDEO_NAME_REFUSED_KEYS[reason], language))
        return
    if picked.template.takes_photo:
        await state.update_data({NAMEVIDEO_RECIPIENT_KEY: cleaned.text})
        await state.set_state(NameVideo.photo)
        await present(message, _ask_photo_screen(cleaned.text, language))
        return
    await _submit(
        message,
        state,
        deps,
        picked=_Picked(picked.template, picked.lang, cleaned.text),
        photo=None,
        user_id=message.from_user.id if message.from_user else None,
    )


async def handle_name_not_typed(message: Message, state: FSMContext, deps: BotDeps) -> None:
    """A sticker, a voice note, a photo at the name step: we need letters."""
    await say(message, translate(TYPE_LETTERS_KEY, await ui_language(state, deps)))


async def handle_lang_step_message(message: Message, state: FSMContext, deps: BotDeps) -> None:
    """Anything typed while the language buttons are up: redraw the question."""
    picked_id = (await state.get_data()).get(NAMEVIDEO_TEMPLATE_KEY)
    template = await _offered_or_gone(message, state, deps, picked_id)
    if template is None:
        return
    await present(message, _ask_lang_screen(template, await ui_language(state, deps)))


async def handle_skip_photo(callback: CallbackQuery, state: FSMContext, deps: BotDeps) -> None:
    """⏭️ Skip: submit with no photo. Ignored outside the photo step (a stale button)."""
    await callback.answer()
    if await state.get_state() != NameVideo.photo.state:
        return
    if not isinstance(callback.message, Message):
        return
    picked = await _picked(state, deps)
    if picked is None or picked.recipient is None:
        await _lost_the_video(callback, state, deps)
        return
    await _submit(
        callback.message, state, deps, picked=picked, photo=None, user_id=callback.from_user.id
    )


async def handle_photo(message: Message, state: FSMContext, deps: BotDeps) -> None:
    """A photo (``message.photo``) or an image document of an allowed type at the photo step."""
    language = await ui_language(state, deps)
    file_id: str
    mime: str
    if message.photo:
        largest = max(message.photo, key=lambda size: size.width * size.height)
        if min(largest.width, largest.height) < MIN_PHOTO_SIDE:
            await say(message, translate(PHOTO_FAILED_KEY, language))
            return
        if largest.file_size is not None and largest.file_size > MAX_PHOTO_BYTES:
            await say(message, translate(PHOTO_TOO_LARGE_KEY, language))
            return
        file_id, mime = largest.file_id, _TELEGRAM_PHOTO_MIME
    else:
        document = message.document
        doc_mime = (document.mime_type or "").lower() if document is not None else ""
        if document is None or doc_mime not in PHOTO_MIME_TYPES:
            if doc_mime.startswith("image/"):
                # iPhone "send as file" gives HEIC/HEIF, which the engine cannot open.
                await say(message, translate(PHOTO_SEND_AS_PHOTO_KEY, language))
            else:
                await say(message, translate(SEND_PHOTO_OR_SKIP_KEY, language))
            return
        if document.file_size is not None and document.file_size > MAX_PHOTO_BYTES:
            await say(message, translate(PHOTO_TOO_LARGE_KEY, language))
            return
        file_id, mime = document.file_id, doc_mime
    picked = await _picked(state, deps)
    if picked is None or picked.recipient is None:
        await _lost_the_video(message, state, deps)
        return
    bot = message.bot
    if bot is None:
        return
    # Albums: leave the photo step BEFORE the download, so the album's other messages are not
    # taken as photos for this video (§4.5). The flow's data lives in ``picked`` from here.
    await restore_parked_state(state)
    buffer = io.BytesIO()
    try:
        downloaded = await bot.download(file_id, destination=buffer, timeout=_DOWNLOAD_TIMEOUT_S)
    except (TelegramAPIError, OSError, TimeoutError) as exc:
        _LOG.info(
            "a name-video photo could not be downloaded", extra={"failure": type(exc).__name__}
        )
        downloaded = None
    if downloaded is None:
        # Back to the photo step, so the customer can resend or press Skip.
        await _enter_step(
            state,
            NameVideo.photo,
            template_id=picked.template.id,
            lang=picked.lang,
            recipient=picked.recipient,
        )
        await say(message, translate(PHOTO_FAILED_KEY, language))
        return
    data = buffer.getvalue()
    await _submit(
        message,
        state,
        deps,
        picked=picked,
        photo=PhotoUpload(data=data, mime=mime),
        user_id=message.from_user.id if message.from_user else None,
    )


async def handle_photo_step_other(message: Message, state: FSMContext, deps: BotDeps) -> None:
    """Text, a sticker, anything else at the photo step."""
    typed = (message.text or "").strip()
    if typed and _is_not_an_answer(typed):
        _LOG.info("command- or menu-shaped text at the name-video photo step")
    await say(message, translate(SEND_PHOTO_OR_SKIP_KEY, await ui_language(state, deps)))


def _refusal_text(refusal: VideoRefusal, language: Language) -> str:
    match refusal.code:
        case VideoRefusalCode.DAILY_LIMIT:
            resets = (
                refusal.resets_at.astimezone(_TASHKENT).strftime("%H:%M")
                if refusal.resets_at is not None
                else "00:00"
            )
            return translate(CAP_REACHED_KEY, language, limit=refusal.limit or 0, time=resets)
        case VideoRefusalCode.BUSY:
            return translate(BUSY_KEY, language)
        case VideoRefusalCode.RESENT_RECENTLY:
            return translate(JUST_SENT_KEY, language)
        case VideoRefusalCode.QUEUE_FULL:
            return translate(QUEUE_FULL_KEY, language)
        case VideoRefusalCode.UNKNOWN_TEMPLATE | VideoRefusalCode.UNKNOWN_LANG:
            return translate(GONE_KEY, language)
        case VideoRefusalCode.NAME:
            try:
                reason = NameRefusal(refusal.reason or "")
            except ValueError:
                reason = NameRefusal.BAD_CHARS
            return translate(NAMEVIDEO_NAME_REFUSED_KEYS[reason], language)
        case VideoRefusalCode.PHOTO:
            if refusal.reason == PhotoProblem.TOO_LARGE.value:
                return translate(PHOTO_TOO_LARGE_KEY, language)
            return translate(PHOTO_FAILED_KEY, language)
        case _:
            return translate(UNAVAILABLE_KEY, language)


async def _submit(
    message: Message,
    state: FSMContext,
    deps: BotDeps,
    *,
    picked: _Picked,
    photo: PhotoUpload | None,
    user_id: int | None,
) -> None:
    """Progress line, ``request_video``, restore the parked state, explain a refusal.

    ``user_id`` is the customer: for Skip the message is the bot's own prompt, so the caller
    passes the presser's id.
    """
    language = await ui_language(state, deps)
    bot = message.bot
    ports = deps.namevideo_ports
    policy = deps.namevideo_policy
    recipient = picked.recipient
    if bot is None or user_id is None or recipient is None:
        await restore_parked_state(state)
        return
    chat_id = message.chat.id
    if ports is None or policy is None:
        await restore_parked_state(state)
        await say(message, translate(UNAVAILABLE_KEY, language))
        return
    rails = await _offer_rails(deps)
    policy = _selling_policy(policy, rails)
    await retire_tracked_screen(state, bot, chat_id)
    try:
        # Plain text and NOT tracked as a screen: the worker deletes or edits it (§4.6).
        progress = await bot.send_message(chat_id, translate(RENDERING_KEY, language))
    except TelegramAPIError as exc:
        _LOG.warning(
            "the name-video progress message could not be sent", extra={"failure": repr(exc)}
        )
        progress = None
    if progress is not None:
        note_sent(progress.message_id)
    outcome = await request_video(
        VideoRequest(
            owner_key=owner_key_for_telegram(user_id),
            telegram_user_id=user_id,
            channel="bot",
            template_id=picked.template.id,
            lang=picked.lang,
            recipient_raw=recipient,
            photo=photo,
            ui_language=language,
            deliver_chat_id=chat_id,
            progress_message_id=progress.message_id if progress is not None else None,
        ),
        ports,
        policy,
    )
    await restore_parked_state(state)
    if isinstance(outcome, VideoRefusal) and outcome.code is VideoRefusalCode.NAME:
        # The copy says "type another name": go back to the name step so the next text is
        # taken as that name and not as an answer to whatever state was parked.
        await _enter_step(state, NameVideo.name, template_id=picked.template.id, lang=picked.lang)
    elif isinstance(outcome, VideoRefusal) and outcome.code is VideoRefusalCode.PHOTO:
        # "Send another photo or press Skip": back on the photo step with the name kept.
        await _enter_step(
            state,
            NameVideo.photo,
            template_id=picked.template.id,
            lang=picked.lang,
            recipient=recipient,
        )
    if isinstance(outcome, VideoOffer):
        # The free video of the day is spent: the request is kept, and the price is shown on
        # the progress line's place (§10.6). Nothing renders until the payment settles.
        if progress is not None:
            await retire_message_id(bot, chat_id, progress.message_id)
        await present(message, _offer_screen(outcome, language, rails))
        return
    if not isinstance(outcome, VideoRefusal):
        _LOG.info(
            "name video requested",
            extra={"template_id": picked.template.id, "cached": outcome.cached},
        )
        return
    _LOG.info(
        "name video refused",
        extra={"code": outcome.code.value, "template_id": picked.template.id},
    )
    text = _refusal_text(outcome, language)
    if progress is not None:
        try:
            await bot.edit_message_text(text, chat_id=chat_id, message_id=progress.message_id)
        except TelegramAPIError as exc:
            _LOG.info("the name-video refusal could not be drawn", extra={"failure": repr(exc)})
        else:
            return
    await say(message, text)


async def _offer_rails(deps: BotDeps) -> tuple[str, ...]:
    """The pay buttons' rails (§10.6): the wired rails the owner's switch allows, in paywall
    order; the default (inline stub) rail on a deployment that wires none; ``()`` when this
    deployment cannot sell at all or every rail is switched off (extras are then off)."""
    if not deps.app_services.sells:
        return ()
    if not deps.checkout_rails:
        return (NAMEVIDEO_DEFAULT_RAIL,)
    return await deps.enabled_rails()


def _selling_policy(policy: NameVideoPolicy, rails: tuple[str, ...]) -> NameVideoPolicy:
    """No rail to pay on: no offer either — the plain cap message, as before §10."""
    return policy if rails else replace(policy, extra_price_minor=0)


def _offer_screen(offer: VideoOffer, language: Language, rails: tuple[str, ...]) -> Screen:
    resets = (
        offer.resets_at.astimezone(_TASHKENT).strftime("%H:%M")
        if offer.resets_at is not None
        else "00:00"
    )
    return Screen(
        text=translate(
            EXTRA_OFFER_KEY, language, amount=format_amount(offer.amount_minor), time=resets
        ),
        markup=namevideo_offer_keyboard(
            language, offer.purchase_id, amount_minor=offer.amount_minor, rails=rails
        ),
    )


async def handle_pay(
    callback: CallbackQuery, callback_data: NameVideoPayCB, state: FSMContext, deps: BotDeps
) -> None:
    """A pay button under the paid-extra offer (§10.6): the song's rails and link screen.

    The key is ``namevideo:{purchase}:{rail}``, so a double tap re-opens the SAME intent at
    the rail. An inline rail (the stub) settles here and starts the video at once.
    """
    language = await ui_language(state, deps)
    await callback.answer()
    ports = deps.namevideo_ports
    policy = deps.namevideo_policy
    store = None if ports is None else ports.purchases
    try:
        purchase_id = UUID(hex=callback_data.purchase)
    except ValueError:
        purchase_id = None
    if ports is None or policy is None or store is None or purchase_id is None:
        await say(callback, translate(UNAVAILABLE_KEY, language))
        return
    user_id = callback.from_user.id
    found = await store.get_owned(purchase_id, owner_key_for_telegram(user_id))
    if isinstance(found, Err):
        await say(callback, translate(UNAVAILABLE_KEY, language))
        return
    row = found.value
    now = deps.clock()
    if (
        row is None
        or row.state == "expired"
        or (row.state == "awaiting" and row.valid_until <= now)
    ):
        await present(callback, Screen(text=translate(OFFER_EXPIRED_KEY, language)))
        return
    if row.state != "awaiting":
        # Already paid (a late tap on the old offer): say where the money went.
        key = PAID_CREDIT_KEY if row.state == "credit" else PAID_STARTED_KEY
        await present(callback, Screen(text=translate(key, language)))
        return
    rail = None if callback_data.rail == NAMEVIDEO_DEFAULT_RAIL else callback_data.rail
    idem = purchase_key(purchase_id, rail)
    outcome = await deps.app_services.checkout_service().start_namevideo(
        Account(telegram_user_id=user_id, ui_language=language),
        amount_minor=row.amount_minor,
        rail=rail,
        idem_key=idem,
    )
    if isinstance(outcome, CheckoutUnavailable):
        await say(callback, translate(CHECKOUT_UNAVAILABLE_KEY, language))
        return
    if isinstance(outcome, ChargeRefused):
        await say(callback, error_text(outcome.error, language))
        return
    if isinstance(outcome, NowhereToPay):
        _LOG.error(
            "a rail returned an unpaid name-video purchase with nowhere to pay",
            extra={"provider": outcome.purchase.provider, "idempotency_key": idem},
        )
        await say(callback, translate(CHECKOUT_FAILED_KEY, language))
        return
    if isinstance(outcome, PaymentStarted):
        _LOG.info(
            "a name-video payment was started at a redirect rail",
            extra={"idempotency_key": idem, "provider": outcome.purchase.provider},
        )
        await present(
            callback,
            checkout_link_screen(
                language,
                url=outcome.checkout_url,
                amount_minor=outcome.amount_minor,
                provider=outcome.purchase.provider,
                pay_options=outcome.purchase.pay_options,
            ),
        )
        return
    await _paid_inline(callback, outcome, purchase_id, idem, language, ports, policy)


async def _paid_inline(
    callback: CallbackQuery,
    outcome: PaidInline,
    purchase_id: UUID,
    idem: str,
    language: Language,
    ports: VideoPorts,
    policy: NameVideoPolicy,
) -> None:
    """The stub answered paid: settle the row here and start the video (§10.6)."""
    store = ports.purchases
    assert store is not None
    now = ports.clock()
    settled = await store.settle_inline(
        purchase_id,
        paid_key=idem,
        provider=outcome.purchase.provider,
        reference=outcome.purchase.reference,
        amount_minor=outcome.purchase.amount_minor,
        now=now,
    )
    if isinstance(settled, Err):
        await say(callback, translate(UNAVAILABLE_KEY, language))
        return
    # The offer message becomes the progress line the worker edits or deletes (§4.6).
    shown = await present(callback, Screen(text=translate(RENDERING_KEY, language)))
    started = await start_paid_video(
        purchase_id,
        ports,
        policy,
        progress_message_id=None if shown is None else shown.message_id,
    )
    if started.outcome in (PaidStart.STARTED, PaidStart.ALREADY_STARTED):
        return
    if started.outcome is PaidStart.RETRY:
        # Nothing retries an inline payment: keep it as a credit the next request spends.
        await store.to_credit(purchase_id, now)
    await present(callback, Screen(text=translate(PAID_CREDIT_KEY, language)))


def build_router() -> Router:
    """Registered directly after ``newyear`` (§4.5): below ``menu``, so a pinned menu label
    wins; above the wizard's free-text steps, so a typed name is never a wizard answer. Every
    handler stands down for ``Wizard.submitting``.
    """
    router = Router(name="namevideo")
    router.message.filter(~StateFilter(Wizard.submitting))
    router.callback_query.filter(~StateFilter(Wizard.submitting))
    cb = NameVideoCB.filter
    router.callback_query.register(handle_show, cb(F.action == NameVideoAction.SHOW))
    router.callback_query.register(handle_pick, cb(F.action == NameVideoAction.PICK))
    router.callback_query.register(handle_lang, cb(F.action == NameVideoAction.LANG))
    router.callback_query.register(handle_skip_photo, cb(F.action == NameVideoAction.SKIP_PHOTO))
    router.callback_query.register(handle_again, cb(F.action == NameVideoAction.AGAIN))
    router.callback_query.register(handle_close, cb(F.action == NameVideoAction.CLOSE))
    router.callback_query.register(handle_pay, NameVideoPayCB.filter())
    router.message.register(handle_lang_step_message, StateFilter(NameVideo.language))
    router.message.register(handle_name_typed, StateFilter(NameVideo.name), F.text)
    router.message.register(handle_name_not_typed, StateFilter(NameVideo.name))
    router.message.register(handle_photo, StateFilter(NameVideo.photo), F.photo)
    router.message.register(handle_photo, StateFilter(NameVideo.photo), F.document)
    router.message.register(handle_photo_step_other, StateFilter(NameVideo.photo))
    return router
