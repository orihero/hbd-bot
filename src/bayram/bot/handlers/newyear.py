"""New Year 2027 cards in the bot: the carousel, the two name steps and the submit.

NEW_YEAR_CARDS_SPEC §4. The carousel is STATELESS: its buttons carry the style id (never an
index) and work from any state except ``Wizard.submitting``. Only the two typed steps borrow
the FSM, as :class:`~bayram.bot.states.NewYearCard`; the state the customer was in before —
possibly a parked song draft — is stored under ``NEWYEAR_PARKED_STATE_KEY`` and put back the
moment the card is submitted or abandoned. ``clear_keeping_identity`` and
``reset_to_welcome`` are never called from here, so a half-written song draft is never lost
to a card.

Rendering and delivery happen in the worker (``bayram.runtime.newyear_job``,
``bayram.bot.newyear_delivery``). This module only asks ``bayram.cards.service.request_card``
for a card and turns a refusal into copy on the progress message.
"""

from __future__ import annotations

from typing import Final
from zoneinfo import ZoneInfo

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from bayram.bot.callbacks import NewYearAction, NewYearCB
from bayram.bot.cleanup import (
    NEWYEAR_PARKED_STATE_KEY,
    NEWYEAR_RECIPIENT_KEY,
    NEWYEAR_STYLE_KEY,
    note_sent,
)
from bayram.bot.deps import BotDeps
from bayram.bot.handlers.common import (
    COMMAND_PREFIX,
    is_menu_label,
    present,
    retire_tracked_screen,
    say,
    ui_language,
)
from bayram.bot.i18n import translate
from bayram.bot.keyboards import newyear_name_keyboard, newyear_sender_keyboard
from bayram.bot.newyear_screens import edit_carousel, open_carousel_message, retire_preview
from bayram.bot.screens import Screen, menu_screen
from bayram.bot.states import NewYearCard, Wizard
from bayram.cards.catalogue import CATALOGUE, CardStyle, style
from bayram.cards.service import CardRefusal, CardRefusalCode, CardRequest, request_card
from bayram.cards.text import CardName, NameRefusal, clean_name
from bayram.cards.wire import owner_key_for_telegram
from bayram.contracts import Language
from bayram.logging import get_logger

__all__ = [
    "NEWYEAR_NAME_REFUSED_KEYS",
    "build_router",
    "is_newyear_state",
    "open_carousel",
    "restore_parked_state",
]

_LOG = get_logger(__name__)

# -- Copy keys (§4.7). Every one ends in ``_KEY`` so ``test_locale_contract`` sees it. --------
ASK_NAME_KEY: Final[str] = "newyear.ask_name"
ASK_SENDER_KEY: Final[str] = "newyear.ask_sender"
TYPE_LETTERS_KEY: Final[str] = "newyear.type_letters"
RENDERING_KEY: Final[str] = "newyear.rendering"
CAP_REACHED_KEY: Final[str] = "newyear.cap_reached"
BUSY_KEY: Final[str] = "newyear.busy"
JUST_SENT_KEY: Final[str] = "newyear.just_sent"
QUEUE_FULL_KEY: Final[str] = "newyear.queue_full"
UNAVAILABLE_KEY: Final[str] = "newyear.unavailable"
GONE_KEY: Final[str] = "newyear.gone"

NAME_REFUSED_EMPTY_KEY: Final[str] = "newyear.name_refused.empty"
NAME_REFUSED_TOO_SHORT_KEY: Final[str] = "newyear.name_refused.too_short"
NAME_REFUSED_TOO_LONG_KEY: Final[str] = "newyear.name_refused.too_long"
NAME_REFUSED_TOO_MANY_WORDS_KEY: Final[str] = "newyear.name_refused.too_many_words"
NAME_REFUSED_BAD_CHARS_KEY: Final[str] = "newyear.name_refused.bad_chars"
NAME_REFUSED_MIXED_SCRIPT_KEY: Final[str] = "newyear.name_refused.mixed_script"
NAME_REFUSED_LINK_KEY: Final[str] = "newyear.name_refused.link"
NAME_REFUSED_NOT_ALLOWED_KEY: Final[str] = "newyear.name_refused.not_allowed"

#: Every name refusal to its copy. Written out, never built from the reason at runtime, so
#: the catalogue tests see every key this module can render (§4.5).
NEWYEAR_NAME_REFUSED_KEYS: Final[dict[NameRefusal, str]] = {
    NameRefusal.EMPTY: NAME_REFUSED_EMPTY_KEY,
    NameRefusal.TOO_SHORT: NAME_REFUSED_TOO_SHORT_KEY,
    NameRefusal.TOO_LONG: NAME_REFUSED_TOO_LONG_KEY,
    NameRefusal.TOO_MANY_WORDS: NAME_REFUSED_TOO_MANY_WORDS_KEY,
    NameRefusal.BAD_CHARS: NAME_REFUSED_BAD_CHARS_KEY,
    NameRefusal.MIXED_SCRIPT: NAME_REFUSED_MIXED_SCRIPT_KEY,
    NameRefusal.LINK: NAME_REFUSED_LINK_KEY,
    NameRefusal.NOT_ALLOWED: NAME_REFUSED_NOT_ALLOWED_KEY,
}

#: The cap's reset time is shown in the customers' own clock (§4.5).
_TASHKENT: Final[ZoneInfo] = ZoneInfo("Asia/Tashkent")

_NEWYEAR_STATES: Final[frozenset[str]] = frozenset(
    {state.state for state in (NewYearCard.name, NewYearCard.sender) if state.state is not None}
)


def is_newyear_state(current: str | None) -> bool:
    """Whether ``current`` is one of the two card name steps."""
    return current in _NEWYEAR_STATES


async def restore_parked_state(state: FSMContext) -> None:
    """Leave the card name steps: put the parked state back and drop the three card keys.

    A no-op when the customer is not in a ``NewYearCard`` state. No other data key is
    touched, so a parked song draft comes back exactly as it was (§4.3).
    """
    if not is_newyear_state(await state.get_state()):
        return
    data = await state.get_data()
    parked = data.get(NEWYEAR_PARKED_STATE_KEY)
    await state.set_state(parked if isinstance(parked, str) else None)
    remaining = {
        key: value
        for key, value in data.items()
        if key not in (NEWYEAR_STYLE_KEY, NEWYEAR_RECIPIENT_KEY, NEWYEAR_PARKED_STATE_KEY)
    }
    await state.set_data(remaining)


def _is_available(deps: BotDeps) -> bool:
    return (
        deps.newyear_ports is not None
        and deps.newyear_policy is not None
        and deps.newyear_policy.enabled
    )


def _title(card: CardStyle, language: Language) -> str:
    return card.titles.get(language.value) or card.titles["en"]


def _chat_of(event: Message | CallbackQuery) -> tuple[Bot, int] | None:
    message = event if isinstance(event, Message) else event.message
    bot = event.bot
    if bot is None or not isinstance(message, Message):
        return None
    return bot, message.chat.id


async def open_carousel(
    event: Message | CallbackQuery, state: FSMContext, deps: BotDeps, *, start: str | None
) -> None:
    """Put a fresh carousel up at ``start`` (the first card when ``None``).

    The menu button, "make another" and "back to cards" all land here. Cards not wired or
    switched off answer ``newyear.unavailable``; an unknown or retired id answers
    ``newyear.gone`` and opens at the first card.
    """
    language = await ui_language(state, deps)
    if not _is_available(deps):
        await say(event, translate(UNAVAILABLE_KEY, language))
        return
    card = style(start) if start is not None else CATALOGUE[0]
    if card is None:
        await say(event, translate(GONE_KEY, language))
        card = CATALOGUE[0]
    target = _chat_of(event)
    if target is None:
        return
    bot, chat_id = target
    await open_carousel_message(
        bot,
        state,
        chat_id=chat_id,
        card=card,
        language=language,
        miniapp_url=deps.settings.miniapp_url,
    )


async def handle_show(
    callback: CallbackQuery, callback_data: NewYearCB, state: FSMContext, deps: BotDeps
) -> None:
    """◀️ / ▶️: step the pressed carousel to the target style with ``editMessageMedia``."""
    await callback.answer()
    language = await ui_language(state, deps)
    card = style(callback_data.style)
    target = _chat_of(callback)
    if card is None or target is None or not isinstance(callback.message, Message):
        if card is None:
            await say(callback, translate(GONE_KEY, language))
        await open_carousel(callback, state, deps, start=None)
        return
    bot, chat_id = target
    await edit_carousel(
        bot,
        state,
        chat_id=chat_id,
        message_id=callback.message.message_id,
        card=card,
        language=language,
        miniapp_url=deps.settings.miniapp_url,
    )


async def handle_again(
    callback: CallbackQuery, callback_data: NewYearCB, state: FSMContext, deps: BotDeps
) -> None:
    """ "Another card" and "back to cards": a new carousel at the given style.

    Pressed at a name step it abandons that card first, restoring the parked state.
    """
    await callback.answer()
    await restore_parked_state(state)
    await open_carousel(callback, state, deps, start=callback_data.style)


async def handle_close(callback: CallbackQuery, state: FSMContext, deps: BotDeps) -> None:
    """⬅️ Menu: retire the carousel and show the menu. Nothing else in the session moves."""
    await callback.answer()
    await restore_parked_state(state)
    target = _chat_of(callback)
    if target is not None:
        bot, chat_id = target
        await retire_preview(bot, state, chat_id)
    await present(
        callback, menu_screen(await ui_language(state, deps), features=deps.menu_features)
    )


async def handle_pick(
    callback: CallbackQuery, callback_data: NewYearCB, state: FSMContext, deps: BotDeps
) -> None:
    """✅ This one (also 🔁 Try again): park the current state and ask who the card is for."""
    await callback.answer()
    language = await ui_language(state, deps)
    if not _is_available(deps):
        await say(callback, translate(UNAVAILABLE_KEY, language))
        return
    card = style(callback_data.style)
    if card is None:
        await say(callback, translate(GONE_KEY, language))
        await open_carousel(callback, state, deps, start=None)
        return
    # A name-video step is LEFT first, never parked: the two seasonal flows must not park
    # each other (NEW_YEAR_NAME_VIDEO_SPEC §4.3).
    from bayram.bot.handlers.namevideo import restore_parked_state as restore_namevideo_state

    await restore_namevideo_state(state)
    current = await state.get_state()
    if not is_newyear_state(current):
        await state.update_data({NEWYEAR_PARKED_STATE_KEY: current})
    await state.update_data({NEWYEAR_STYLE_KEY: card.id, NEWYEAR_RECIPIENT_KEY: None})
    await state.set_state(NewYearCard.name)
    target = _chat_of(callback)
    if target is not None:
        bot, chat_id = target
        await retire_preview(bot, state, chat_id)
    await present(callback, _ask_name_screen(card, language))


def _ask_name_screen(card: CardStyle, language: Language) -> Screen:
    return Screen(
        translate(ASK_NAME_KEY, language, title=_title(card, language)),
        newyear_name_keyboard(card.id, language),
        is_text_expected=True,
    )


def _ask_sender_screen(language: Language) -> Screen:
    return Screen(
        translate(ASK_SENDER_KEY, language),
        newyear_sender_keyboard(language),
        is_text_expected=True,
    )


async def _picked_style(state: FSMContext) -> CardStyle | None:
    data = await state.get_data()
    stored = data.get(NEWYEAR_STYLE_KEY)
    return style(stored) if isinstance(stored, str) else None


async def _lost_the_card(message: Message, state: FSMContext, deps: BotDeps) -> None:
    """The stored style is gone (retired, or the data was lost): back to the carousel."""
    await restore_parked_state(state)
    await say(message, translate(GONE_KEY, await ui_language(state, deps)))
    await open_carousel(message, state, deps, start=None)


def _is_not_an_answer(typed: str) -> bool:
    return typed.startswith(COMMAND_PREFIX) or is_menu_label(typed)


async def handle_recipient_typed(message: Message, state: FSMContext, deps: BotDeps) -> None:
    """The recipient's name. A command or a menu label is never stored (§4.5)."""
    language = await ui_language(state, deps)
    card = await _picked_style(state)
    if card is None:
        await _lost_the_card(message, state, deps)
        return
    typed = (message.text or "").strip()
    if _is_not_an_answer(typed):
        _LOG.info("command- or menu-shaped text at the card name step; not stored")
        await present(message, _ask_name_screen(card, language))
        return
    cleaned = clean_name(message.text or "", field="recipient")
    if isinstance(cleaned, NameRefusal) or not await _moderator_allows(deps, cleaned):
        reason = cleaned if isinstance(cleaned, NameRefusal) else NameRefusal.NOT_ALLOWED
        _LOG.info("card recipient name refused", extra={"reason": reason.value})
        await say(message, translate(NEWYEAR_NAME_REFUSED_KEYS[reason], language))
        return
    await state.update_data({NEWYEAR_RECIPIENT_KEY: cleaned.text})
    await state.set_state(NewYearCard.sender)
    await present(message, _ask_sender_screen(language))


async def handle_sender_typed(message: Message, state: FSMContext, deps: BotDeps) -> None:
    """The optional signature. Same guard and rules as the recipient, then submit."""
    language = await ui_language(state, deps)
    typed = (message.text or "").strip()
    if _is_not_an_answer(typed):
        _LOG.info("command- or menu-shaped text at the card sender step; not stored")
        await present(message, _ask_sender_screen(language))
        return
    cleaned = clean_name(message.text or "", field="sender")
    if isinstance(cleaned, NameRefusal) or not await _moderator_allows(deps, cleaned):
        reason = cleaned if isinstance(cleaned, NameRefusal) else NameRefusal.NOT_ALLOWED
        _LOG.info("card sender name refused", extra={"reason": reason.value})
        await say(message, translate(NEWYEAR_NAME_REFUSED_KEYS[reason], language))
        return
    await _submit(message, state, deps, sender=cleaned)


async def _moderator_allows(deps: BotDeps, name: CardName) -> bool:
    """Rule 6 at the step itself, so a refused word is answered where it can be retyped.

    ``request_card`` checks it again; this copy exists because by the time ``_submit`` hears
    the refusal it has already left the name steps. Unwired cards, or a moderator that
    raises, defer to ``request_card``.
    """
    ports = deps.newyear_ports
    if ports is None:
        return True
    try:
        return await ports.moderator.allows(name.text)
    except Exception as exc:
        _LOG.warning("the card name moderator raised", extra={"detail": type(exc).__name__})
        return True


async def handle_skip_sender(callback: CallbackQuery, state: FSMContext, deps: BotDeps) -> None:
    """⏭️ Skip: submit with no signature. Ignored outside the sender step (a stale button)."""
    await callback.answer()
    if await state.get_state() != NewYearCard.sender.state:
        return
    if not isinstance(callback.message, Message):
        return
    await _submit(callback.message, state, deps, sender=None, user_id=callback.from_user.id)


async def handle_not_typed(message: Message, state: FSMContext, deps: BotDeps) -> None:
    """A sticker, a voice note, a photo at a name step: we need letters."""
    await say(message, translate(TYPE_LETTERS_KEY, await ui_language(state, deps)))


def _refusal_text(refusal: CardRefusal, language: Language) -> str:
    match refusal.code:
        case CardRefusalCode.DAILY_LIMIT:
            resets = (
                refusal.resets_at.astimezone(_TASHKENT).strftime("%H:%M")
                if refusal.resets_at is not None
                else "00:00"
            )
            return translate(CAP_REACHED_KEY, language, limit=refusal.limit or 0, time=resets)
        case CardRefusalCode.BUSY:
            return translate(BUSY_KEY, language)
        case CardRefusalCode.RESENT_RECENTLY:
            return translate(JUST_SENT_KEY, language)
        case CardRefusalCode.QUEUE_FULL:
            return translate(QUEUE_FULL_KEY, language)
        case CardRefusalCode.UNKNOWN_STYLE:
            return translate(GONE_KEY, language)
        case CardRefusalCode.NAME if refusal.reason is not None:
            return translate(NEWYEAR_NAME_REFUSED_KEYS[refusal.reason], language)
        case _:
            return translate(UNAVAILABLE_KEY, language)


async def _submit(
    message: Message,
    state: FSMContext,
    deps: BotDeps,
    *,
    sender: CardName | None,
    user_id: int | None = None,
) -> None:
    """Send the progress line, ask for the card, restore the parked state, explain a refusal.

    ``user_id`` is the customer: for a typed sender it is the message's author; for Skip the
    message is the bot's own prompt, so the caller passes the presser's id.
    """
    language = await ui_language(state, deps)
    bot = message.bot
    ports = deps.newyear_ports
    policy = deps.newyear_policy
    data = await state.get_data()
    card = await _picked_style(state)
    recipient = data.get(NEWYEAR_RECIPIENT_KEY)
    if card is None or not isinstance(recipient, str) or bot is None:
        await _lost_the_card(message, state, deps)
        return
    uid = user_id if user_id is not None else (message.from_user.id if message.from_user else None)
    if uid is None:
        return
    chat_id = message.chat.id
    if ports is None or policy is None:
        await restore_parked_state(state)
        await say(message, translate(UNAVAILABLE_KEY, language))
        return
    await retire_tracked_screen(state, bot, chat_id)
    try:
        # Plain text and NOT tracked as a screen: the worker deletes or edits it (§4.6).
        progress = await bot.send_message(chat_id, translate(RENDERING_KEY, language))
    except TelegramAPIError as exc:
        _LOG.warning("the card progress message could not be sent", extra={"failure": repr(exc)})
        progress = None
    if progress is not None:
        note_sent(progress.message_id)
    outcome = await request_card(
        CardRequest(
            owner_key=owner_key_for_telegram(uid),
            telegram_user_id=uid,
            channel="bot",
            style_id=card.id,
            recipient_raw=recipient,
            sender_raw=sender.text if sender is not None else None,
            ui_language=language,
            locale_override=None,
            deliver_chat_id=chat_id,
            progress_message_id=progress.message_id if progress is not None else None,
        ),
        ports,
        policy,
    )
    if isinstance(outcome, CardRefusal) and outcome.code is CardRefusalCode.NAME:
        # The copy says "type another name": stay on the step it names, so the next text is
        # taken as that name and not as an answer to whatever state was parked.
        await state.set_state(NewYearCard.sender if outcome.field == "sender" else NewYearCard.name)
    else:
        await restore_parked_state(state)
    if not isinstance(outcome, CardRefusal):
        _LOG.info("card requested", extra={"style_id": card.id, "cached": outcome.cached})
        return
    _LOG.info("card refused", extra={"code": outcome.code.value, "style_id": card.id})
    text = _refusal_text(outcome, language)
    if progress is not None:
        try:
            await bot.edit_message_text(text, chat_id=chat_id, message_id=progress.message_id)
        except TelegramAPIError as exc:
            _LOG.info("the card refusal could not be drawn", extra={"failure": repr(exc)})
        else:
            return
    await say(message, text)


def build_router() -> Router:
    """Registered between ``edit`` and ``navigation`` (§4.5).

    Below ``menu``, so a pinned menu label beats the name steps; above ``questions``,
    ``name`` and ``lyrics``, so a typed card name is never taken as a wizard answer. Every
    handler stands down for ``Wizard.submitting``, the ``edit`` router's rule.
    """
    router = Router(name="newyear")
    router.message.filter(~StateFilter(Wizard.submitting))
    router.callback_query.filter(~StateFilter(Wizard.submitting))
    router.callback_query.register(handle_show, NewYearCB.filter(F.action == NewYearAction.SHOW))
    router.callback_query.register(handle_pick, NewYearCB.filter(F.action == NewYearAction.PICK))
    router.callback_query.register(
        handle_skip_sender, NewYearCB.filter(F.action == NewYearAction.SKIP_SENDER)
    )
    router.callback_query.register(handle_again, NewYearCB.filter(F.action == NewYearAction.AGAIN))
    router.callback_query.register(handle_close, NewYearCB.filter(F.action == NewYearAction.CLOSE))
    router.message.register(handle_recipient_typed, StateFilter(NewYearCard.name), F.text)
    router.message.register(handle_sender_typed, StateFilter(NewYearCard.sender), F.text)
    router.message.register(handle_not_typed, StateFilter(NewYearCard.name, NewYearCard.sender))
    return router
