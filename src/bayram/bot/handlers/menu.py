"""The persistent menu and the settings submenu behind ⚙️.

**Four buttons, and each one earns its slot on a keyboard the customer cannot dismiss.**
🎵 Make a song is the product. 🎫 My balance is the question a returning customer asks most
often and the one they used to have to know a command to ask. ⚙️ Settings is where the
interface language lives now that it is no longer the first screen of every wizard run. ❓ Help
is the thing a stuck person reaches for before they abandon a chat.

**``/forget`` is deliberately NOT one of them.** It erases a phone number, a name and a face,
and it cannot be undone. A pinned reply keyboard is one mis-tap away at all times — including
while a phone is in a pocket — and an irreversible operation may not live there. The privacy
screen names the command instead, which costs a customer who genuinely wants it one deliberate
act and costs everybody else nothing.

**``/privacy`` and ``/support`` sit one level down, inside Settings**, because they are read
once and not weekly, and because six buttons on a two-column reply keyboard truncate on a
360dp phone — the exact failure ``MAX_REPLY_ROW_LABEL_CHARS`` exists to keep out of the four
that remain.

**The settings screen carries NO FSM state, and that is the whole reason
``LanguageSlot`` needed a third member.** ⚙️ is reachable at any moment, including halfway
through a wizard run, so a screen that set its own state would overwrite the ``Wizard.*``
state a half-finished draft is parked in and lose the draft to somebody who only wanted to
change their language. It is therefore built the way ``handlers.navigation`` is built —
stateless callbacks dispatched purely on payload — and which picker a ``LanguageCB`` came from
is carried in ``LanguageSlot.SETTINGS`` rather than inferred from a state that is not there.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Final

from aiogram import F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from bayram.bot.callbacks import LanguageCB, LanguageSlot, NavAction, NavCB
from bayram.bot.deps import BotDeps
from bayram.bot.draft import UI_LANGUAGE_KEY
from bayram.bot.handlers.balance import handle_balance
from bayram.bot.handlers.common import (
    present,
    privacy_text,
    read_draft,
    reset_to_welcome,
    say,
    support_text,
    ui_language,
    write_draft,
)
from bayram.bot.handlers.namevideo import open_video_carousel
from bayram.bot.handlers.namevideo import restore_parked_state as restore_namevideo_state
from bayram.bot.handlers.newyear import open_carousel, restore_parked_state
from bayram.bot.i18n import SUPPORTED_LANGUAGES, translate
from bayram.bot.keyboards import (
    MENU_BUTTON_KEYS,
    MENU_LABELS,
    RETIRED_MENU_LABELS,
    back_to_settings_keyboard,
)
from bayram.bot.miniapp_menu import relabel_menu_button_for_chat
from bayram.bot.screens import Screen, menu_screen, settings_language_screen, settings_screen
from bayram.bot.states import Wizard
from bayram.contracts import Err
from bayram.db.retention import DEFAULT_RETENTION_POLICY
from bayram.logging import get_logger

__all__ = ["build_router"]

_LOG = get_logger(__name__)

#: Label → catalogue key, over every supported language, computed once at import.
#:
#: A customer who changes language keeps the OLD keyboard pinned client-side until the next
#: message carries a new one, so a press can arrive in a language the account no longer reads.
#: Sixteen entries, and they must all be distinct — the locales package owns the test that
#: proves it, because a collision here would silently drop one button's dispatch and the
#: customer would press a button that does nothing at all.
#:
#: ``menu.prompt`` is absent on purpose: it is a MESSAGE BODY, not a button. Including it
#: would mean a customer who typed "Что делаем?" — or, far likelier, a note at the note step
#: that happened to equal a prompt in a locale they do not read — reached a dispatcher with no
#: button to dispatch to. The set is built from ``MENU_BUTTON_KEYS``, which is the same tuple
#: ``main_menu_keyboard`` draws from and ``MENU_LABELS`` is computed over, so the keyboard,
#: the router filter and this map cannot disagree about what the menu is.
_KEY_BY_LABEL: Final[Mapping[str, str]] = {
    translate(key, language): key for key in MENU_BUTTON_KEYS for language in SUPPORTED_LANGUAGES
}


async def _hidden_feature_pressed(
    message: Message, state: FSMContext, deps: BotDeps, unavailable_key: str
) -> None:
    """A seasonal button pressed while its feature is off (NEW_YEAR_NAME_VIDEO_SPEC §2.13).

    The label is still pinned in the customer's client from an older menu. Say why nothing
    opens, then draw the CURRENT menu: a reply keyboard is replaced only by a message carrying
    a new one, so this is what takes the stale button away.
    """
    language = await ui_language(state, deps)
    await say(message, translate(unavailable_key, language))
    await present(message, menu_screen(language, features=deps.menu_features))


async def handle_menu_label(message: Message, state: FSMContext, deps: BotDeps) -> None:
    """One of the pinned buttons, pressed in any of the four languages.

    The dispatch is a map lookup rather than four ``F.text ==`` registrations because the
    labels are catalogue strings: four registrations would be sixteen filters, and a locale
    edit would silently unregister one of them.

    **Each arm delegates to the existing implementation rather than re-implementing it.** 🎵 is
    ``common.reset_to_welcome``, which is also what the ↩️ Start-over button and 🎂 Make another
    call; 🎫 is ``handlers.balance.handle_balance``, which ``/balance`` calls; ❓ renders the
    same ``help.text`` ``commands.handle_help`` renders. A button and a command that describe
    the same thing must not become two implementations of it — the rule ``common.support_text``
    was extracted to enforce.

    ``commands.handle_help`` itself is deliberately not called: its signature is
    ``(message, state)`` and it resolves the language through ``middleware.resolve_language``,
    whose last resort is the module constant. This handler holds ``deps`` and can fall back to
    the operator's configured default instead, which is the right answer on a deployment with
    no profile store. Rendering the same key is what keeps the two honest.
    """
    text = (message.text or "").strip()
    # A menu press at a New Year card name step abandons that card: the parked state (and with
    # it any parked song draft) comes back first, so the customer is never stuck in the name
    # step behind a button that went somewhere else (NEW_YEAR_CARDS_SPEC §4.1).
    await restore_parked_state(state)
    # The same for a name-video step (NEW_YEAR_NAME_VIDEO_SPEC §4.1).
    await restore_namevideo_state(state)
    if text in RETIRED_MENU_LABELS:
        # A button from a retired feature, still pinned in the customer's client. Answering
        # with the current menu is what takes it away: a reply keyboard is replaced only by a
        # message carrying a new one. A parked draft is left exactly where it was.
        _LOG.info("a retired menu button was pressed")
        await present(
            message, menu_screen(await ui_language(state, deps), features=deps.menu_features)
        )
        return
    key = _KEY_BY_LABEL.get(text)
    _LOG.info("a menu button was pressed", extra={"key": key})
    match key:
        case "menu.namevideo":
            if deps.name_videos_available:
                await open_video_carousel(message, state, deps, start=None)
            else:
                await _hidden_feature_pressed(message, state, deps, "namevideo.unavailable")
        case "menu.newyear":
            if deps.newyear_cards_available:
                await open_carousel(message, state, deps, start=None)
            else:
                await _hidden_feature_pressed(message, state, deps, "newyear.unavailable")
        case "menu.generate":
            await reset_to_welcome(message, state, deps)
        case "menu.balance":
            await handle_balance(message, state, deps)
        case "menu.help":
            await say(message, translate("help.text", await ui_language(state, deps)))
        case "menu.settings":
            await present(message, settings_screen(await ui_language(state, deps)))
        case _:
            # Unreachable: the registration filter is ``F.text.in_(MENU_LABELS)`` and that set
            # is computed from the same ``MENU_BUTTON_KEYS`` this map is. Logged at ERROR
            # rather than ignored, because arriving here means the two have drifted and a
            # customer is pressing a button that does nothing.
            _LOG.error(
                "a menu label matched the filter but not the map",
                extra={"text": (message.text or "")[:64]},
            )


async def handle_set_language(callback: CallbackQuery, state: FSMContext, deps: BotDeps) -> None:
    """Open the language picker. Edits the settings screen in place; sets no state."""
    await callback.answer()
    await present(callback, settings_language_screen(await ui_language(state, deps)))


async def handle_show_privacy(callback: CallbackQuery, state: FSMContext, deps: BotDeps) -> None:
    """The retention notice, rendered by the same helper ``/privacy`` uses.

    Drawn OVER the Settings screen with a ⬅️ back to it, rather than as a new message under
    it: a notice per tap stacked up under Settings and never went away, and the chat is meant
    to keep nothing of ours that has been read and moved past.
    """
    await callback.answer()
    language = await ui_language(state, deps)
    await present(
        callback,
        Screen(
            privacy_text(language, DEFAULT_RETENTION_POLICY), back_to_settings_keyboard(language)
        ),
    )


async def handle_show_support(callback: CallbackQuery, state: FSMContext, deps: BotDeps) -> None:
    """Where to write when something is wrong, from the same helper ``/support`` uses."""
    await callback.answer()
    language = await ui_language(state, deps)
    await present(
        callback,
        Screen(
            support_text(language, deps.settings.support_contact),
            back_to_settings_keyboard(language),
        ),
    )


async def handle_to_settings(callback: CallbackQuery, state: FSMContext, deps: BotDeps) -> None:
    """Up one level, out of the language picker. The picker's only exit — see its screen."""
    await callback.answer()
    await present(callback, settings_screen(await ui_language(state, deps)))


async def handle_to_menu(callback: CallbackQuery, state: FSMContext, deps: BotDeps) -> None:
    """🏠 Back to menu, from Settings and from the two dead-end keyboards.

    This necessarily arrives as a NEW message: an inline screen cannot become a
    reply-keyboard screen by editing, because ``editMessageText`` accepts inline markup only.
    ``common.present`` makes that decision once, from the markup type, and then retires the
    inline screen the button was on — unless that was the delivered song, which stays.
    """
    await callback.answer()
    await present(
        callback,
        menu_screen(
            await ui_language(state, deps),
            features=deps.menu_features,
        ),
    )


async def handle_settings_language_chosen(
    callback: CallbackQuery, callback_data: LanguageCB, state: FSMContext, deps: BotDeps
) -> None:
    """Change the interface language. Three writes, then the two screens that show it took.

    **The confirmation is the TOAST**, not a message. One tap then costs one send and one
    delete instead of three messages stacking up in the chat, and Telegram truncates a callback
    answer at 200 characters, which ``settings.language.saved`` is far inside.

    **The FSM cache is written ALWAYS, even with no store wired.** This is the whole of the
    fail-open answer: with ``deps.profiles is None`` the cache is the only thing that remembers
    the choice, it survives ``common.clear_keeping_identity``, and without this line a
    deployment with no persistence would be permanently ``uz_latn`` with a language picker that
    visibly did nothing.

    **The live draft is written too, when there is one.**
    ``middleware.resolve_language_or_none`` reads the DRAFT first, so if the two disagree the
    error guard, the gate's refusals, the fallback and every ``submitting`` message keep
    speaking the old language while the wizard screens speak the new one — one customer, two
    languages, in the same conversation.

    **An ``Err`` from ``record_language`` is logged and swallowed**, because the two writes
    above have already made the change real for this session and a failed persistence must not
    undo something the customer can see happening. That claim is only true because
    ``onboarding.load_identity``'s write-back is NON-CLOBBERING: it writes
    ``UI_LANGUAGE_KEY`` only when the key is absent. Without that guard, the next cold read —
    after ``bayram.runtime.jobs`` wipes the FSM dict on delivery, or after the fourteen-day TTL —
    would overwrite the customer's visible choice from the stale row with no signal anywhere.
    This is the swallowing site and the guard is two files away, so it is written down here.
    """
    language = callback_data.code
    await callback.answer(translate("settings.language.saved", language))
    await state.update_data({UI_LANGUAGE_KEY: language.value})
    draft = await read_draft(state)
    if draft is not None:
        await write_draft(state, draft.updated(ui_language=language))
    if deps.profiles is not None:
        recorded = await deps.profiles.record_language(callback.from_user.id, ui_language=language)
        if isinstance(recorded, Err):
            _LOG.error(
                "the interface language could not be persisted",
                extra=recorded.error.to_log_dict(),
            )
    # No redraw of Settings first: the menu below replaces the picker outright (``present``
    # retires it once the menu is up), so editing it into Settings would be an edit nobody
    # sees. The toast above is the confirmation.
    # THE ONE AND ONLY PLACE THE REPLY KEYBOARD IS RE-SENT. ``is_persistent=True`` makes it
    # chat-level state that survives on its own, so a re-send is needed exactly where the
    # LABELS changed and nowhere else; every other flow end is served by the 🏠 row on
    # ``start_over_keyboard`` and ``post_delivery_keyboard``. Re-sending it "whenever a flow
    # ends" would put a duplicate keyboard message after every cancellation and delivery.
    await present(
        callback,
        menu_screen(
            language,
            features=deps.menu_features,
        ),
    )
    # A no-op with no Telegram call unless BAYRAM_MINIAPP_URL is set (bot.miniapp_menu).
    await relabel_menu_button_for_chat(
        callback.bot,
        chat_id=callback.message.chat.id if callback.message is not None else None,
        url=deps.settings.miniapp_url,
        language=language,
        default_language=deps.settings.default_ui_language,
    )


def build_router() -> Router:
    """Registered FOURTH. Both observers stand down for ``Wizard.submitting``.

    Fourth because a label on a keyboard the customer cannot dismiss must beat every free-text
    step: the note and the pasted lyric accept ANY text, so a 🎵 pressed at either would
    otherwise be stored as the answer and sung. It sits below ``onboarding`` because a customer
    who has not given us a number must not be able to start a wizard from a keyboard left
    pinned by an earlier session.

    The ``Wizard.submitting`` stand-down is the same one declarative filter
    ``handlers.onboarding.build_router`` explains, for the same reason: ``handlers.submitting``
    claims every update in that state and its claim is load-bearing for ``/forget``'s re-park.
    The accepted cost is that 🎫 pressed while a song is rendering answers ``wizard.queued``
    rather than the balance; ``/balance`` still works, because ``commands`` is above
    everything.
    """
    router = Router(name="menu")
    router.message.filter(~StateFilter(Wizard.submitting))
    router.callback_query.filter(~StateFilter(Wizard.submitting))
    router.message.register(handle_menu_label, F.text.in_(MENU_LABELS))
    router.callback_query.register(
        handle_set_language, NavCB.filter(F.action == NavAction.SET_LANGUAGE)
    )
    router.callback_query.register(
        handle_show_privacy, NavCB.filter(F.action == NavAction.SHOW_PRIVACY)
    )
    router.callback_query.register(
        handle_show_support, NavCB.filter(F.action == NavAction.SHOW_SUPPORT)
    )
    router.callback_query.register(
        handle_to_settings, NavCB.filter(F.action == NavAction.TO_SETTINGS)
    )
    router.callback_query.register(handle_to_menu, NavCB.filter(F.action == NavAction.TO_MENU))
    router.callback_query.register(
        handle_settings_language_chosen, LanguageCB.filter(F.slot == LanguageSlot.SETTINGS)
    )
    return router
