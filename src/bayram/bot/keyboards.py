"""Keyboards, one builder per screen.

Almost all of them are inline — markup that rides on a single message. Two are REPLY
keyboards, which are a different physical thing: they are chat-level state that sits under
the composer, survives between messages and is cached in the customer's client. That
difference is why they have their own width budget (:data:`MAX_REPLY_ROW_LABEL_CHARS`), why
:data:`MENU_LABELS` is computed over all four languages, and why ``Screen.markup`` carrying
one can only ever be SENT and never edited in place.

Three rules hold everywhere:

* Every keyboard is built from the enum it offers, so a new :class:`Genre` appears as a
  button without anyone editing this file — only its label has to exist in the catalogues.
* Every screen of a wizard RUN carries Cancel, and every one past the first carries a
  working Back. A screen OUTSIDE a run — the language question at first contact, the
  language picker inside Settings — carries neither, because there is no run to leave: a
  Cancel there reaches ``navigation.handle_cancel``, which is stateless by design and
  answers "Cancelled — nothing was made, and nothing was kept" to somebody who was only
  changing their language. The Back button's *behaviour* comes from ``WIZARD_ORDER``; this
  module only draws it, so the two can never disagree.
* No row is wider than :data:`MAX_ROW_LABEL_CHARS`. The column constants below used to be
  the whole of that rule and they only covered the *generated* rows, so the hand-built
  navigation row quietly broke it: Back / Skip / Cancel in the default locale is
  ``⬅️ Orqaga``, ``Oʻtkazib yuborish`` and ``Bekor qilish`` — thirty-eight characters that
  wrap on a phone. Skip is on its own row now, and ``test_keyboards.py`` measures every
  keyboard in every locale so the next long translation fails a test instead of a screen.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Final
from uuid import UUID

from aiogram.enums import ButtonStyle
from aiogram.types import (
    CopyTextButton,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    WebAppInfo,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder

from bayram.app.catalog.choices import VOCAL_GENDER_CHOICES
from bayram.bot.callbacks import (
    EditAction,
    EditSongCB,
    GenreCB,
    LanguageCB,
    LanguageSlot,
    NavAction,
    NavCB,
    NewYearAction,
    NewYearCB,
    OccasionCB,
    SupportAction,
    SupportCB,
    SupportReason,
    SupportReasonCB,
    VocalGenderCB,
    pack_reference,
)
from bayram.bot.i18n import (
    SUPPORTED_LANGUAGES,
    genre_label,
    language_label,
    occasion_label,
    translate,
    vocal_gender_label,
)
from bayram.bot.namevideo_callbacks import (
    NAMEVIDEO_NO_TEMPLATE,
    NameVideoAction,
    NameVideoCB,
    NameVideoPayCB,
)
from bayram.bot.newyear_callbacks import NEWYEAR_NO_STYLE
from bayram.bot.pricing import CheckoutOffer, format_amount
from bayram.cards.catalogue import StyleId, neighbours
from bayram.contracts import OFFERED_OCCASIONS, Genre, Language, Occasion

__all__ = [
    "language_keyboard",
    "occasion_keyboard",
    "genre_keyboard",
    "vocal_gender_keyboard",
    "note_keyboard",
    "name_prompt_keyboard",
    "lyrics_keyboard",
    "own_lyrics_keyboard",
    "lyrics_writing_keyboard",
    "lyrics_failed_keyboard",
    "confirm_keyboard",
    "checkout_keyboard",
    "checkout_link_keyboard",
    "start_over_keyboard",
    "paid_late_keyboard",
    "post_delivery_keyboard",
    "edit_options_keyboard",
    "copy_lyrics_keyboard",
    "support_reasons_keyboard",
    "main_menu_keyboard",
    "contact_request_keyboard",
    "settings_keyboard",
    "back_to_settings_keyboard",
    "newyear_carousel_keyboard",
    "newyear_name_keyboard",
    "newyear_sender_keyboard",
    "NEWYEAR_MINIAPP_PATH",
    "NEWYEAR_BUTTON_STYLES",
    "MenuFeatures",
    "NO_SEASONAL_FEATURES",
    "namevideo_carousel_keyboard",
    "namevideo_language_keyboard",
    "namevideo_name_keyboard",
    "namevideo_photo_keyboard",
    "namevideo_offer_keyboard",
    "NAMEVIDEO_MINIAPP_PATH",
    "NAMEVIDEO_BUTTON_STYLES",
    "NAMEVIDEO_LANG_LABEL_KEYS",
    "LANGUAGE_COLUMNS",
    "GENRE_COLUMNS",
    "OCCASION_COLUMNS",
    "VOCAL_GENDER_COLUMNS",
    "VOCAL_GENDER_CHOICES",
    "MAX_ROW_BUTTONS",
    "MAX_ROW_LABEL_CHARS",
    "MAX_REPLY_ROW_LABEL_CHARS",
    "MENU_BUTTON_KEYS",
    "MENU_LABELS",
    "RETIRED_MENU_LABELS",
    "MENU_NEWYEAR_LABEL_KEY",
    "MENU_NAMEVIDEO_LABEL_KEY",
    "MENU_GENERATE_LABEL_KEY",
    "MENU_BALANCE_LABEL_KEY",
    "MENU_SETTINGS_LABEL_KEY",
    "MENU_HELP_LABEL_KEY",
    "REGENERATE_LABEL_KEY",
    "OWN_LYRICS_LABEL_KEY",
    "SKIP_LABEL_KEY",
    "KEEP_NOTE_LABEL_KEY",
    "SHARE_CONTACT_LABEL_KEY",
    "PAY_NOW_LABEL_KEY",
    "ALL_PAY_METHODS_LABEL_KEY",
    "PAY_METHOD_LABELS",
    "pay_method_label",
    "GO_STYLE",
    "PAY_STYLE",
    "LEAVE_STYLE",
    "NAV_BUTTON_STYLES",
]

#: Layout widths. Telegram truncates a row that is too wide on a narrow phone, and Uzbek
#: labels are long.
#:
#: One column, not two, and this is the same defect ``GENRE_COLUMNS`` was created to fix,
#: found on the one screen it mattered most. At two columns the language row was
#: ``Oʻzbekcha (lotin)``(17) + ``Ўзбекча (кирилл)``(16) = 33 characters in EVERY locale —
#: over the 30-character budget, on the first screen a customer ever sees, and measured by
#: nothing: the nav-row rule skips enum rows and the enum-row rule only ever inspected the
#: genre keyboard. With the flags now on these labels the two become 20 and 19, so a
#: two-column row is 39. One column makes the widest language row 20, and it has to stay
#: that way: both Uzbek buttons now carry the SAME 🇺🇿, so the endonym is the only thing
#: telling them apart and it may not be truncated.
LANGUAGE_COLUMNS: Final[int] = 1
#: One per row. The genre labels are the longest translated content this wizard shows, and
#: at two columns the widest rows blew straight through the width physics described under
#: ``MAX_ROW_LABEL_CHARS``: ``Акустическая баллада | Танцевальная / электронная`` is 46
#: characters and ``Oʻzbek estradasi | Oʻzbek xalq qoʻshigʻi`` is 37, so the second button
#: of each got about half the row and truncated mid-word. Shortening the labels was the
#: alternative and it is the wrong lever — a genre is called what it is called in each
#: language. One column gives every label the full width and cannot be broken by a longer
#: translation later.
GENRE_COLUMNS: Final[int] = 1
#: Two per row, unlike its two neighbours above, and the difference is arithmetic rather
#: than taste. The occasion list is now TEN entries plus the bring-your-own-lyrics offer,
#: and at one column that is eleven rows of keyboard above the composer — a screen a
#: customer has to scroll before they can see the option they came for. The labels afford
#: it where the genre labels did not: the widest pair in any locale is
#: ``🎂 День рождения`` + ``❤️ Признание`` at 27 characters and ``🎂 Tugʻilgan kun`` +
#: ``❤️ Sevgi izhori`` at exactly 30, so every row still fits inside the
#: ``MAX_ROW_LABEL_CHARS`` physics even though enum rows are formally exempt from it.
#: A translation that needs more room than that shortens the label or makes this 1 again.
OCCASION_COLUMNS: Final[int] = 2
VOCAL_GENDER_COLUMNS: Final[int] = 2

#: The two-column rule at the top of this docstring, as a number a test can read. Applies
#: to EVERY row of every keyboard here, whether it was built from an enum or by hand: the
#: column constants above only constrain the former, which is how the hand-built navigation
#: row came to carry three.
MAX_ROW_BUTTONS: Final[int] = 2

#: How wide a hand-built row may be, measured as the sum of its labels' characters.
#:
#: Telegram splits a row's width evenly between its buttons and truncates whatever does not
#: fit, so what breaks a row is not one long label but the total — which is why the budget
#: lives on the row rather than on the button. It is a ratchet, and a translation that needs
#: more than this needs a shorter word rather than a bigger budget. Back / Skip / Cancel in
#: the default locale was thirty-eight.
#:
#: Measured, and it is EQUAL to the widest row this build draws rather than above it:
#: uz_latn ``🔄 Qayta urinish``(15) + ``✖️ Bekor qilish``(15) and ru
#: ``🔄 Попробовать ещё раз``(21) + ``✖️ Отмена``(9) are both exactly thirty. The ratchet is
#: therefore AT its stop, and that changes what a future author may do: a new navigation
#: button gets a row of its own rather than a seat in a pair — which is what ``_with_nav``
#: already does for Skip, and what the two ``TO_MENU`` rows below do.
#:
#: It is NOT applied to the rows built from an enum. Those carry translated CONTENT — nine
#: genres, four voices — whose length is a fact about the world rather than a layout choice
#: this module gets to make; ``GENRE_COLUMNS`` and its siblings are the lever there, and a
#: shared cap would only make this one fail for the wrong reason. ``test_keyboards.py``
#: tells the two kinds apart by callback prefix, which is exactly the distinction: a row of
#: ``nav:`` buttons is one this module composed.
MAX_ROW_LABEL_CHARS: Final[int] = 30

#: The same rule for a REPLY keyboard row, which is a different physical thing and needs its
#: own number. An inline row is laid out inside the message bubble; a reply row is laid out
#: below the composer at full viewport width, so it has materially more room and sharing one
#: budget would either truncate the inline rows or waste the reply ones. The widest row the
#: main menu draws is ru ``🎵 Сделать песню``(15) + ``🎫 Мой лимит``(11) = 26, then uz_latn and
#: en at 25 and uz_cyrl at 21. Thirty-four is the ratchet stop above those: a translation
#: that needs more than this makes the keyboard ONE column, it does not make the number
#: bigger.
MAX_REPLY_ROW_LABEL_CHARS: Final[int] = 34

#: The four keys the main menu draws, each named so ``test_locale_contract``'s key scan can
#: see it. That scan only collects a dotted string literal assigned to a name ending in
#: ``KEY``; a tuple of bare literals is invisible to it and ``menu.`` is not one of its
#: computed prefixes, so without these four names a typo would ship as a reply button
#: reading ``menu.generat`` with the whole suite green — the ``support.no_contact`` failure,
#: on the one surface a customer cannot avoid.
#: The New Year cards button (NEW_YEAR_CARDS_SPEC §4.1): FIRST in the tuple below and
#: full-width on top of the menu. When the season ends, its four labels move to
#: :data:`RETIRED_MENU_LABELS` rather than vanishing from a keyboard customers keep pinned.
MENU_NEWYEAR_LABEL_KEY: Final[str] = "menu.newyear"
#: The New Year name videos button (NEW_YEAR_NAME_VIDEO_SPEC §4.1): full-width, drawn ABOVE
#: the cards button when both features are on, and not drawn at all when off (§2.13).
MENU_NAMEVIDEO_LABEL_KEY: Final[str] = "menu.namevideo"
MENU_GENERATE_LABEL_KEY: Final[str] = "menu.generate"
MENU_BALANCE_LABEL_KEY: Final[str] = "menu.balance"
MENU_SETTINGS_LABEL_KEY: Final[str] = "menu.settings"
MENU_HELP_LABEL_KEY: Final[str] = "menu.help"

#: ``menu.prompt`` is a MESSAGE BODY and is deliberately absent. The menu router's filter is
#: ``F.text.in_(MENU_LABELS)`` and ``common.is_menu_label`` reads the same set, so a customer
#: who types "Что делаем?" — or, far likelier, a note at the note step that happens to equal
#: a prompt in a locale they do not read — would be routed into a dispatcher with no button
#: to dispatch to, or have their note silently refused.
MENU_BUTTON_KEYS: Final[tuple[str, ...]] = (
    MENU_NAMEVIDEO_LABEL_KEY,
    MENU_NEWYEAR_LABEL_KEY,
    MENU_GENERATE_LABEL_KEY,
    MENU_BALANCE_LABEL_KEY,
    MENU_SETTINGS_LABEL_KEY,
    MENU_HELP_LABEL_KEY,
)

#: Every menu label in every language, computed once at import.
#:
#: All four languages, not just the current one: ``is_persistent=True`` makes the keyboard
#: chat-level state that survives in the customer's client, so somebody who changes their
#: language still has yesterday's labels pinned and will press one. A set built per-request
#: from the current language would route those presses to the fallback handler and answer
#: "that session expired" to a button the bot itself drew.
#: Labels of menu buttons the product no longer draws but a customer may still have PINNED.
#:
#: Literal strings rather than catalogue keys, because their keys were deleted with the
#: feature: these are the four renderings of the retired Teachers' Day promo button
#: (``menu.teachers_day``, removed 2026-11-26). A persistent reply keyboard stays under the
#: composer until a message carries a new one, so a customer whose last menu was drawn while
#: the promo was on can still press it. Without this set that press is ordinary text again —
#: and the name, the note and the pasted lyric all accept ordinary text, so the button's label
#: would be stored as a fact about the recipient and sung. Folded into :data:`MENU_LABELS`
#: so the menu router claims the press (and redraws the current menu, replacing the stale
#: keyboard) and ``common.is_menu_label`` refuses it at every free-text step.
RETIRED_MENU_LABELS: Final[frozenset[str]] = frozenset(
    {
        "👩‍🏫 Teachers' Day (-30%)",
        "👩‍🏫 День учителя (-30%)",
        "👩‍🏫 Ustozlar kuni (-30%)",
        "👩‍🏫 Устозлар куни (-30%)",
    }
)

MENU_LABELS: Final[frozenset[str]] = (
    frozenset(
        translate(key, language) for key in MENU_BUTTON_KEYS for language in SUPPORTED_LANGUAGES
    )
    | RETIRED_MENU_LABELS
)

#: Label keys that do NOT follow the ``button.{action.value}`` convention, named here so
#: each exception stays visible instead of being buried in a call:
#:
#: * ``REGENERATE_LABEL_KEY`` — the callback value is abbreviated to ``regen`` to stay small
#:   on the wire, while the catalogue spells the key out;
#: * ``KEEP_NOTE_LABEL_KEY`` — the note step's Skip keeps an existing note rather than
#:   erasing it, so when there is one to keep the button says so. Same action, same
#:   handler, honest promise;
#: * ``OWN_LYRICS_LABEL_KEY`` — a nav button drawn among the OCCASION buttons, so it has no
#:   occasion label to borrow and cannot follow the convention either;
#: * ``SHARE_CONTACT_LABEL_KEY`` — the odd one out, and for a stronger reason than the rest:
#:   a ``request_contact`` button carries no callback data AT ALL. Telegram gives it its own
#:   button type, so there is no :class:`NavAction` behind it to borrow a label from and the
#:   convention has nothing to be applied to. That is also why it can never appear in a nav
#:   row and why the settings submenu's five new actions, which do all follow the
#:   convention, are deliberately NOT listed here;
#: * ``PAY_NOW_LABEL_KEY`` — the same shape as the one above, arrived at from the other
#:   direction. It labels a ``url=`` button, which carries no callback data either, so there
#:   is again no :class:`NavAction` to derive a key from. See :func:`checkout_link_keyboard`
#:   for why the product now has a button that leaves Telegram at all.
#:
#: The five settings and dead-end actions — ``set_language``, ``show_privacy``,
#: ``show_support``, ``to_menu``, ``to_settings`` — follow ``button.{action.value}`` exactly,
#: so their absence from this block is the statement that nothing was hand-picked for them.
#:
#: ``button.pay`` and ``button.subscribe`` are absent for the same reason and are noted here
#: only because they are an exception of a DIFFERENT kind: they are the first labels in this
#: product that INTERPOLATE. Every other button in the bot is a constant string per locale;
#: those two carry the price, which is why ``_nav_button`` grew ``label_params``. The number
#: comes from ``Settings`` through :class:`~bayram.bot.pricing.Pricing` rather than from the
#: catalogues, because a price written into four catalogues would silently disagree with
#: ``BAYRAM_SINGLE_SONG_PRICE_MINOR`` the day an operator changed it — the customer would be
#: quoted one number on a button and charged another by the rail — while a price
#: interpolated from configuration cannot. The currency WORD still comes from the template,
#: since it differs per language and is the translators' to own.
REGENERATE_LABEL_KEY: Final[str] = "button.regenerate"
OWN_LYRICS_LABEL_KEY: Final[str] = "button.own_lyrics"
SKIP_LABEL_KEY: Final[str] = "button.skip"
KEEP_NOTE_LABEL_KEY: Final[str] = "button.keep_note"
SHARE_CONTACT_LABEL_KEY: Final[str] = "button.share_contact"
PAY_NOW_LABEL_KEY: Final[str] = "button.pay_now"
#: The row under the per-method buttons that opens the rail's general page. Same footing as
#: ``PAY_NOW_LABEL_KEY``: a ``url=`` button, so no :class:`NavAction` to derive a key from.
ALL_PAY_METHODS_LABEL_KEY: Final[str] = "button.checkoutuz_all_methods"

#: The per-method buttons on checkout.uz's link screen, by ``_pay_via`` key. BRAND NAMES, so
#: one spelling for every locale and no catalogue entry, and — the one exception to "every
#: button leads with an emoji" — no emoji: a brand's name is how a customer recognises the
#: way they pay, and seven invented pictographs for seven wallets would be noise.
#: ``test_locale_contract``'s duplicate-emoji rule exempts exactly these labels (Payme, Plum
#: and Paylov would otherwise collide on "P"). An unknown key is drawn as ``key.capitalize()``.
PAY_METHOD_LABELS: Final[Mapping[str, str]] = {
    "click": "Click",
    "payme": "Payme",
    "card": "Uzcard / Humo",
    "plum": "Plum",
    "paylov": "Paylov",
    "xazna": "Xazna",
    "oson": "OSON",
}


def pay_method_label(method: str) -> str:
    """The button label for one ``_pay_via`` key: its brand name, or the key capitalised."""
    return PAY_METHOD_LABELS.get(method, method.capitalize())


#: The occasion the "I will write the words myself" button is drawn directly ABOVE.
#:
#: It goes next to the occasions because that is the first screen with a question on it,
#: which makes it the last moment the choice is free: every step after it — the genre, the
#: voice, the note, the name — is answered the same way whoever writes the lyric, and the
#: note is the one question that stops being worth asking, so offering the choice here
#: costs the customer nothing and saves them a vendor call they never wanted.
#:
#: Above ``CUSTOM`` and not at the end, because ``CUSTOM`` is the list's escape hatch
#: ("something else") and a button placed under an escape hatch reads as a kind of it.
OWN_LYRICS_SITS_ABOVE: Final[Occasion] = Occasion.CUSTOM

#: Vocal options offered in the wizard (``bayram.app.catalog.choices``, shared with the web
#: catalog): imported above and re-exported under this name.


#: Button colour (Bot API 9.4 ``style``), as three ROLES rather than per-screen taste, so a
#: keyboard can never turn into a rainbow: green moves the customer forward or takes their
#: money, red abandons, and everything else — the options of a question, Back, Skip, menu
#: rows — stays the client's default. A client older than 9.4 ignores the field and draws
#: the button as it always did, so there is no fallback to write.
#:
#: * ``GO_STYLE`` (success) — the one button per screen that advances the order: 🎬 Record
#:   it, approve the lyric, and the "next song" / "start again" / "try again" exits;
#: * ``PAY_STYLE`` (success) — every button that buys: the price rows and the rail links.
#:   The same green as ``GO_STYLE`` on purpose; on the checkout screen paying IS the way on;
#: * ``LEAVE_STYLE`` (danger) — Cancel, the only control that throws a run away.
#:
#: ``primary`` (blue) is left unused by the customer keyboards; the staff support card is
#: the one place that draws it.
GO_STYLE: Final[ButtonStyle] = ButtonStyle.SUCCESS
PAY_STYLE: Final[ButtonStyle] = ButtonStyle.SUCCESS
LEAVE_STYLE: Final[ButtonStyle] = ButtonStyle.DANGER

#: The policy above, keyed by the action a nav button carries. An action that is absent is
#: drawn unstyled, and that is the default for a reason: a new button is neutral until
#: somebody decides it is the way forward.
NAV_BUTTON_STYLES: Final[Mapping[NavAction, ButtonStyle]] = {
    NavAction.CONFIRM: GO_STYLE,
    NavAction.LYRICS_OK: GO_STYLE,
    NavAction.MAKE_ANOTHER: GO_STYLE,
    NavAction.START_OVER: GO_STYLE,
    NavAction.TRY_AGAIN: GO_STYLE,
    NavAction.PAY: PAY_STYLE,
    NavAction.PAY_PAYME: PAY_STYLE,
    NavAction.PAY_CHECKOUTUZ: PAY_STYLE,
    NavAction.SUBSCRIBE: PAY_STYLE,
    NavAction.SUBSCRIBE_PAYME: PAY_STYLE,
    NavAction.SUBSCRIBE_CHECKOUTUZ: PAY_STYLE,
    NavAction.CANCEL: LEAVE_STYLE,
}


def _nav_button(
    action: NavAction,
    language: Language,
    *,
    label_key: str | None = None,
    label_params: Mapping[str, object] | None = None,
) -> InlineKeyboardButton:
    """One navigation button. ``label_key`` overrides the ``button.{action.value}`` default.

    The override exists for the two documented exceptions above and nothing else; passing
    a key that is not in the catalogues would ship a button reading ``button.something``,
    because ``translate`` returns the key rather than raising.

    ``label_params`` is the interpolation channel, and it is empty for every button but the
    two price ones — see the exception block above for why those two need it. A key whose
    template has no matching placeholder silently drops the value (``i18n._SafeParams``),
    so a params dict handed to the wrong button is invisible rather than loud; that is the
    reason this stays keyword-only and is passed at exactly two call sites.

    The colour comes from :data:`NAV_BUTTON_STYLES` and is not a parameter, so the same
    action is the same colour on every screen that draws it.
    """
    return InlineKeyboardButton(
        text=translate(label_key or f"button.{action.value}", language, **(label_params or {})),
        callback_data=NavCB(action=action).pack(),
        style=NAV_BUTTON_STYLES.get(action),
    )


def _nav_row(
    language: Language, *, is_back_enabled: bool, is_cancel_enabled: bool = True
) -> tuple[InlineKeyboardButton, ...]:
    """Back and Cancel — the two buttons every screen of a wizard RUN ends with.

    Cancel used to be unconditional, and that was the defect: it is not furniture, it is an
    offer to abandon a run. With both switches off this returns EMPTY, which is a real
    answer for the screens outside a run — see :func:`_with_nav` for who they are.

    Skip used to ride along here and no longer does; see :func:`_with_nav`.
    """
    buttons: list[InlineKeyboardButton] = []
    if is_back_enabled:
        buttons.append(_nav_button(NavAction.BACK, language))
    if is_cancel_enabled:
        buttons.append(_nav_button(NavAction.CANCEL, language))
    return tuple(buttons)


def _with_nav(
    builder: InlineKeyboardBuilder,
    language: Language,
    *,
    is_back_enabled: bool,
    is_cancel_enabled: bool = True,
    is_skip_enabled: bool = False,
    skip_label_key: str = SKIP_LABEL_KEY,
) -> InlineKeyboardMarkup:
    """Close a keyboard with its navigation: Skip on its own row, then Back and Cancel.

    Skip gets a row to itself because it is a third button on a row this module's own rule
    caps at two, and because it is not navigation — it is an answer to the question on
    screen ("no note", "keep the one I wrote"), so it reads as one of the step's options
    rather than as part of the Back/Cancel furniture.

    ``is_cancel_enabled`` exists because Cancel is not furniture either: it is an offer to
    abandon a wizard run. A screen that is not part of one — the language question at first
    contact, the language picker inside Settings — has nothing to cancel, and drawing the
    button there is not harmless. ``navigation.handle_cancel`` is stateless by design, so a
    customer who came to change their language would be answered "Cancelled — nothing was
    made, and nothing was kept" about a run they never started.

    Hence also the ``if nav:`` guard: with both switches off there is no navigation at all,
    and the guard says so where a reader will look. It prevents nothing today —
    ``builder.row()`` with no buttons is already a no-op in aiogram, because ``row`` extends
    by ``range(0, 0, width)``, which is empty — and it exists to be explicit. Do NOT write
    "Telegram rejects an empty row" here; that is not what happens, and a false argument in
    a docstring outlives the code it was written about.
    """
    if is_skip_enabled:
        builder.row(_nav_button(NavAction.SKIP, language, label_key=skip_label_key))
    nav = _nav_row(language, is_back_enabled=is_back_enabled, is_cancel_enabled=is_cancel_enabled)
    if nav:
        builder.row(*nav)
    return builder.as_markup()


def language_keyboard(
    slot: LanguageSlot,
    language: Language,
    *,
    is_back_enabled: bool,
    is_cancel_enabled: bool = True,
    tail_action: NavAction | None = None,
    offered: tuple[Language, ...] = SUPPORTED_LANGUAGES,
) -> InlineKeyboardMarkup:
    """The same widget serves every slot; ``slot`` is what tells the handlers apart.

    On the very first screen the interface language is not chosen yet, so labels are drawn
    in each language's own name — which is why ``language_label`` is asked for the label of
    ``value`` rather than a translation of the current locale's word for it.

    FOUR screens ask this question and they differ only in what is drawn around the buttons,
    so they are one widget with switches rather than four builders: the wizard's OUTPUT step
    (Back and Cancel), a draft parked at ``Wizard:ui_language`` from before onboarding
    existed (Cancel only — it IS a wizard run, so this module's own rule gives it one), the
    first screen a new customer sees (neither), and the Settings picker (neither, plus a
    ``TO_SETTINGS`` row instead of a way out of a run there is none of). ``tail_action`` is
    that last row, appended after the navigation so it reads as the exit rather than as a
    fifth language.

    One builder rather than four because every name ending in ``_keyboard`` that enters
    ``__all__`` costs a line in ``test_keyboards.every_keyboard`` and a red coverage test
    until somebody writes it — the test that exists so a keyboard cannot ship unmeasured.
    This module adds exactly three new builders and no more.
    """
    builder = InlineKeyboardBuilder()
    for value in offered:
        builder.button(
            text=language_label(value, language),
            callback_data=LanguageCB(slot=slot, code=value),
        )
    builder.adjust(LANGUAGE_COLUMNS)
    markup = _with_nav(
        builder, language, is_back_enabled=is_back_enabled, is_cancel_enabled=is_cancel_enabled
    )
    if tail_action is not None:
        markup.inline_keyboard.append([_nav_button(tail_action, language)])
    return markup


def occasion_keyboard(language: Language) -> InlineKeyboardMarkup:
    """The occasions, with the bring-your-own-lyrics offer sitting among them.

    That button is the one row here this module composes out of its own label rather than
    generating from the enum, so — unlike every occasion beside it — it is measured against
    ``MAX_ROW_LABEL_CHARS`` by ``test_keyboards.py``, which tells the two kinds apart by
    callback prefix. That is the right budget for it: its label is a phrase this codebase
    chose and can shorten, not the name of a thing in the world.

    It draws NO Back. The occasion is the FIRST step of both orders now that the interface
    language is asked once at first contact instead of at the top of every run, so
    ``previous_step(OCCASION)`` is ``None`` and a Back here would re-render the screen it is
    already on — a button that looks broken because it is. Cancel stays: this is a wizard
    run, and leaving it is exactly what Cancel is for.
    """
    builder = InlineKeyboardBuilder()
    #: Row sizes, accumulated as the buttons are added rather than handed to ``adjust`` as
    #: one repeated number. At two columns a bare ``adjust(OCCASION_COLUMNS)`` would seat
    #: the own-lyrics button beside whichever occasion happened to precede it, and that row
    #: would then be neither a nav row nor an enum row — which is exactly the distinction
    #: ``test_keyboards.py`` uses to decide what to measure, so the one button here whose
    #: label this codebase chose would stop being measured at all. It gets a row of its own,
    #: and the partial row before it is flushed so it stays directly above ``CUSTOM``.
    sizes: list[int] = []
    pending = 0
    for value in OFFERED_OCCASIONS:
        if value is OWN_LYRICS_SITS_ABOVE:
            if pending:
                sizes.append(pending)
                pending = 0
            builder.button(
                text=translate(OWN_LYRICS_LABEL_KEY, language),
                callback_data=NavCB(action=NavAction.OWN_LYRICS),
            )
            sizes.append(1)
        builder.button(text=occasion_label(value, language), callback_data=OccasionCB(value=value))
        pending += 1
        if pending == OCCASION_COLUMNS:
            sizes.append(pending)
            pending = 0
    if pending:
        sizes.append(pending)
    builder.adjust(*sizes)
    return _with_nav(builder, language, is_back_enabled=False)


def genre_keyboard(language: Language) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for value in Genre:
        builder.button(text=genre_label(value, language), callback_data=GenreCB(value=value))
    builder.adjust(GENRE_COLUMNS)
    return _with_nav(builder, language, is_back_enabled=True)


def vocal_gender_keyboard(language: Language) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for value in VOCAL_GENDER_CHOICES:
        builder.button(
            text=vocal_gender_label(value, language), callback_data=VocalGenderCB(value=value)
        )
    builder.adjust(VOCAL_GENDER_COLUMNS)
    return _with_nav(builder, language, is_back_enabled=True)


def note_keyboard(language: Language, *, is_note_present: bool = False) -> InlineKeyboardMarkup:
    """The note is typed, so this screen offers only navigation — plus the optional exit.

    That exit is labelled for what it will actually do. On the way in there is no note and
    it is Skip. Reached again through Back there IS one, and the same button now promises
    to keep it — because it does: the Skip handler leaves an existing note alone instead of
    writing an empty string over six hundred characters the user would have to retype from
    memory. Same action and same callback, because the handler's job did not change; only
    the promise the label makes did, and it had been the wrong one.
    """
    return _with_nav(
        InlineKeyboardBuilder(),
        language,
        is_back_enabled=True,
        is_skip_enabled=True,
        skip_label_key=KEEP_NOTE_LABEL_KEY if is_note_present else SKIP_LABEL_KEY,
    )


def name_prompt_keyboard(language: Language) -> InlineKeyboardMarkup:
    """The name is TYPED. There is no Skip: a kit without a name is not a product."""
    return _with_nav(InlineKeyboardBuilder(), language, is_back_enabled=True)


def lyrics_keyboard(language: Language, *, is_own_lyrics: bool = False) -> InlineKeyboardMarkup:
    """Approve, ask for a different lyric, or ignore both and type your own.

    There is no Skip: past this screen the lyric is decided, and a kit whose words nobody
    ever looked at is exactly the outcome this step exists to prevent. Typing is the third,
    unlabelled option — the step accepts a pasted lyric as a plain message.

    ``is_own_lyrics`` drops the regenerate button, because on that path there is nothing for
    it to do. Asking the writer for a lyric needs a recipient, and the own-lyrics order never
    collects one — it has no NAME step — so a button offering to write would be offering
    something the draft cannot supply. The way out is Back, which on that order returns to
    the occasion list where the choice was made and where picking any real occasion un-makes
    it.
    """
    builder = InlineKeyboardBuilder()
    builder.row(_nav_button(NavAction.LYRICS_OK, language))
    if not is_own_lyrics:
        builder.row(_nav_button(NavAction.REGENERATE, language, label_key=REGENERATE_LABEL_KEY))
    return _with_nav(builder, language, is_back_enabled=True)


def own_lyrics_keyboard(language: Language) -> InlineKeyboardMarkup:
    """Waiting for the customer's words. Back and Cancel, and nothing else.

    There is deliberately no ``LYRICS_OK``: the draft holds no lyric at this point, so an
    approve button would approve nothing, and this codebase does not draw buttons that lead
    nowhere. There is no writer button either, for the reason ``lyrics_keyboard`` gives.

    Back is the escape, and it is a real one — on this order the previous step is the
    occasion list, which is where the path was chosen and where choosing an occasion instead
    hands the writing back to the bot.
    """
    return _with_nav(InlineKeyboardBuilder(), language, is_back_enabled=True)


def lyrics_writing_keyboard(language: Language) -> InlineKeyboardMarkup:
    """Cancel, and nothing else, while the writer is working.

    The writing frame used to carry no keyboard at all, on a screen that can sit still for
    the whole of ``llm_timeout_s``. A wait with no way out is indistinguishable from a
    hung bot, and the fallback's "use the buttons above" was a lie about a screen that had
    none. There is no Back: the draft is mid-flight, and the one thing a waiting customer
    is entitled to is the exit.
    """
    builder = InlineKeyboardBuilder()
    builder.row(_nav_button(NavAction.CANCEL, language))
    return builder.as_markup()


def lyrics_failed_keyboard(language: Language) -> InlineKeyboardMarkup:
    """The writer fell over: retry is one press, and the way out sits next to it.

    A vendor failure used to drop the customer back on the language picker with a sentence
    above it, leaving "press the button that is already ticked" as the undocumented retry.
    Naming the retry is the whole of the fix.
    """
    builder = InlineKeyboardBuilder()
    builder.row(
        _nav_button(NavAction.TRY_AGAIN, language),
        _nav_button(NavAction.CANCEL, language),
    )
    return builder.as_markup()


def confirm_keyboard(language: Language) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(_nav_button(NavAction.CONFIRM, language))
    return _with_nav(builder, language, is_back_enabled=True)


def checkout_keyboard(language: Language, offer: CheckoutOffer) -> InlineKeyboardMarkup:
    """The Confirm screen wearing its unpaid face: buy one song, or take the plan.

    The words above this keyboard are already written and already free — that is the half of
    the product the customer keeps whatever they do next — and these buttons are the only
    thing between them and a recording. Back therefore still leads to the lyric rather than
    out of the flow, which is what makes the free half a promise rather than a teaser.

    **There is no 🎬 Record it button here, and its absence is the enforcement.** A screen
    that offered both would leave "no render is queued unpaid" resting on a check somebody
    could reorder; leaving the button off makes it structural. ``handlers.confirm`` still
    re-checks, because a customer can be holding a keyboard drawn before they spent their
    last credit, but that check is the second line and not the first.

    ONE button per row, deliberately. ``MAX_ROW_LABEL_CHARS`` is documented as already at
    its ratchet stop, and these two labels carry a price as well as a noun — "🌟 49 000 soʻm
    — 12 ta" is 20 characters before any locale gets long — so pairing them would be a row
    over budget in at least one language on the day a price grew a digit. A single-button
    row satisfies the width rule by construction rather than by measurement.

    ``is_plan_offered`` is decided by the caller and not here: a plan that is already
    running, spent or not, must not be sold a second time, and this module has no clock and
    no ledger with which to know. See :class:`~bayram.bot.pricing.CheckoutOffer`.

    **One price button per product per rail that may sell**, read off ``offer.rails`` — the
    wired rails the owner's per-rail switch has on — and never off ``Settings``: see
    :func:`_rail_actions` for which button stands for which rail. With every rail switched
    off there is no price row at all, only the way back (``DECISIONS.md D28``).
    """
    builder = InlineKeyboardBuilder()
    single = {"amount": offer.pricing.single_amount}
    plan = {"amount": offer.pricing.plan_amount, "songs": offer.pricing.plan_songs}
    for action in _rail_actions(offer, generic=NavAction.PAY, named=_PAY_BY_RAIL):
        builder.row(_nav_button(action, language, label_params=single))
    if offer.is_plan_offered:
        for action in _rail_actions(offer, generic=NavAction.SUBSCRIBE, named=_SUBSCRIBE_BY_RAIL):
            builder.row(_nav_button(action, language, label_params=plan))
    return _with_nav(builder, language, is_back_enabled=True)


#: The NAMED button each non-generic rail is drawn under. Rahmat has none: it is only ever
#: wired first (``bayram.checkout_rails.wired_rails``), so it is only ever reached through
#: the generic pair, and a switched-off Rahmat simply loses its buttons.
_PAY_BY_RAIL: Final[dict[str, NavAction]] = {
    "payme": NavAction.PAY_PAYME,
    "checkoutuz": NavAction.PAY_CHECKOUTUZ,
}
_SUBSCRIBE_BY_RAIL: Final[dict[str, NavAction]] = {
    "payme": NavAction.SUBSCRIBE_PAYME,
    "checkoutuz": NavAction.SUBSCRIBE_CHECKOUTUZ,
}


def _rail_actions(
    offer: CheckoutOffer, *, generic: NavAction, named: dict[str, NavAction]
) -> list[NavAction]:
    """One product's price buttons, one per rail that may sell, in ``offer.rails`` order.

    The GENERIC button stands for the first wired rail and is drawn only while that rail is
    on (:attr:`~bayram.bot.pricing.CheckoutOffer.generic_rail`); every other enabled rail gets
    its NAMED button. So with Rahmat switched off under ``both`` + checkout.uz, the screen
    shows the Payme and checkout.uz buttons and no 💳 — a 💳 would route to Rahmat, which
    would only refuse. An empty ``offer.rails`` draws nothing (``DECISIONS.md D28``).
    """
    generic_rail = offer.generic_rail
    actions = [] if generic_rail is None else [generic]
    actions.extend(named[rail] for rail in offer.rails if rail != generic_rail and rail in named)
    return actions


def checkout_link_keyboard(
    language: Language, url: str, *, options: Sequence[tuple[str, str]] = ()
) -> InlineKeyboardMarkup:
    """The redirect rail's screen: pay over there, or go home. **The first ``url=`` button.**

    Every other button in this product carries ``NavCB`` data and comes back to this process.
    This one leaves Telegram entirely — the customer taps it, pays on the rail's own page and
    settlement arrives later, inbound, at a different process (``PAYME_INTEGRATION §1``). It is
    the first of its kind here: before this builder, ``grep -rn "url=" src/bayram/bot/`` returned
    nothing at all.

    **Two rows, and the second one is not decoration.** A screen whose only control leaves
    Telegram is a stranded customer: they tap 🔗, decide against paying, come back to a
    message with nothing on it but the link they just refused, and the only way out is a typed
    command or a persistent reply keyboard they are free to have collapsed. That is the dead
    end :func:`start_over_keyboard` and :func:`post_delivery_keyboard` were given 🏠 for, met
    on a third screen.

    **``TO_MENU`` rather than ``BACK``, and rather than ``CANCEL``.** Back's destination is a
    function of the FSM, and this keyboard is drawn on BOTH checkout surfaces — the wizard's
    Confirm screen and the ``/balance`` answer, which has no wizard state behind it at all — so
    on the second one a Back would fall through every router to ``fallback.handle_stale_callback``
    and answer "your session expired" to a customer with a live payment open. That is the exact
    defect ``handlers.checkout``'s four registrations exist to keep fixed, and it is not worth
    re-introducing one screen later. Cancel is worse than useless here: it is stateless by
    design, so it would clear a wizard run while a payment against it is still live at the rail,
    cancel NOTHING at the rail (the intent is a row in another process's table and no method we
    may call retracts it), and greet somebody returning from a successful payment with
    "Cancelled — nothing was made, and nothing was kept". ``TO_MENU`` is registered with no
    state filter at all (``handlers.menu``), so it is the one exit that works from either
    surface.

    **🔗 is chosen, not defaulted.** 💳 is ``button.pay`` and 🌟 is ``button.subscribe``, and
    ``test_no_two_buttons_on_one_screen_lead_with_the_same_emoji`` runs per screen per
    language; 🔗 is also the honest picture of what the button does, which is hand the customer
    off to somewhere else.

    **The cost, named rather than discovered later.** ``test_keyboards.is_nav_row`` classifies
    a row by ``button.callback_data or ""``, and a URL button has none — so the first row here
    is silently NOT a nav row and is exempt from the nav-row width budget. That exemption is
    now deliberate: the label is a constant per locale (no price, no name, no interpolation)
    sitting alone on its row, so the budget would be measuring a string that cannot grow
    without a translator's edit, and ``test_checkout_redirect.py`` asserts the row's width
    explicitly instead. The 🏠 row underneath IS a nav row and is measured by the existing
    rule, which is where a long translation would actually bite.

    :func:`_nav_button` is untouched and is not used for the first row: it packs a ``NavCB``
    into ``callback_data``, and a button carrying both a URL and callback data is not a thing
    Telegram has.

    **``options`` — one button per payment method, when the rail offers them.** checkout.uz
    returns a page per enabled method (``_pay_via``: Click, Payme, Uzcard/Humo…), and opening
    the method's own page saves the customer the general page's picker. They are drawn two
    per row under their brand names (:data:`PAY_METHOD_LABELS`), then the general page as
    🌐 "All payment methods" in place of 🔗, then 🏠. With no options — every other rail, or a
    checkout.uz reply that carried none — the keyboard is exactly the two rows above.
    """
    builder = InlineKeyboardBuilder()
    if not options:
        builder.row(
            InlineKeyboardButton(
                text=translate(PAY_NOW_LABEL_KEY, language), url=url, style=PAY_STYLE
            )
        )
    else:
        methods = [
            InlineKeyboardButton(text=pay_method_label(method), url=page, style=PAY_STYLE)
            for method, page in options
        ]
        for start in range(0, len(methods), MAX_ROW_BUTTONS):
            builder.row(*methods[start : start + MAX_ROW_BUTTONS])
        builder.row(
            InlineKeyboardButton(
                text=translate(ALL_PAY_METHODS_LABEL_KEY, language), url=url, style=PAY_STYLE
            )
        )
    builder.row(_nav_button(NavAction.TO_MENU, language))
    return builder.as_markup()


def start_over_keyboard(language: Language) -> InlineKeyboardMarkup:
    """The two buttons a dead end owes the user: start again, or go home.

    Every message that ends a flow — an expired session, a cancellation, a job the queue
    timed out, a completed /forget — otherwise leaves the reader with nothing to press and
    a typed command as the only exit. On a phone that is not an exit. There is no Back and
    no Cancel around them: there is no state left to go back to and no run left to abandon.

    The second row is 🏠 Back to menu, and it exists because "start another wizard run" is
    not the only thing somebody wants after a cancellation, an expiry or a credit refusal —
    just as often they want their balance, their settings or the help text, and until this
    row the only route to any of those was a tap on a persistent reply keyboard they may
    have collapsed. That is what made this builder and :func:`post_delivery_keyboard` the
    last two dead ends in the product.

    Its own row rather than a seat beside Start over, because :data:`MAX_ROW_LABEL_CHARS` is
    at its stop; single-button rows satisfy the width rule by construction, and the widest
    of them is ``🏠 Menyuga qaytish``(17).
    """
    builder = InlineKeyboardBuilder()
    builder.row(_nav_button(NavAction.START_OVER, language))
    builder.row(_nav_button(NavAction.TO_MENU, language))
    return builder.as_markup()


def paid_late_keyboard(language: Language) -> InlineKeyboardMarkup:
    """Under "your payment landed", when a finished draft is still waiting: 🎬 and 🏠.

    **This builder exists because the obvious keyboard was actively destructive.** The cold
    settlement message used ``start_over_keyboard``, whose ↩️ routes ``NavAction.START_OVER``
    to ``navigation.handle_start_over`` and then to ``common.reset_to_welcome`` — documented
    there as "a clean slate, every time". So the only prominent button under "your payment
    went through" threw away the draft the customer had just paid 15 000 soʻm to record. That
    was true before any auto-render existed, and it stays true for every settlement the
    resume declines and for every settlement at all when ``BAYRAM_AUTO_RENDER_ON_PAYMENT`` is
    false — which is to say the rollback lever would have shipped customers straight onto it.

    **Row 0 is the SAME ``NavCB(CONFIRM)`` the Confirm screen draws, byte for byte, and that
    is the whole design.** It is not a second route to a render: it is the customer's own 🎬
    press, reached from a different message. ``handlers.confirm.handle_confirm`` is registered
    on ``Wizard.confirm`` plus that filter, and the checkout handler's ``finally`` restored
    exactly that state when it handed the link over, so the press lands in the ordinary
    handler, inside the dispatcher's per-chat lock, with all four ordered double-tap defences
    intact. A button of this module's own invention would have had none of that.

    **Not ``confirm_keyboard``**, which ``_with_nav`` gives ⬅️ Back and ✖️ Cancel: Back's
    destination is a function of the FSM and this is not a wizard screen, and Cancel would
    clear the very session holding the draft the payment was made for — the same defect as
    Start over, wearing a politer label.

    Both labels already exist in all four catalogues (``button.confirm``, ``button.to_menu``),
    so this adds no copy and no placeholder-parity risk. One button per row satisfies
    :data:`MAX_ROW_LABEL_CHARS` by construction, and 🎬 and 🏠 differ, which is what the
    per-screen emoji-uniqueness sweep checks.
    """
    builder = InlineKeyboardBuilder()
    builder.row(_nav_button(NavAction.CONFIRM, language))
    builder.row(_nav_button(NavAction.TO_MENU, language))
    return builder.as_markup()


def post_delivery_keyboard(
    language: Language, *, order_id: UUID | None = None
) -> InlineKeyboardMarkup:
    """After the song lands: the next order, the complaint, and the way home.

    One button per row rather than the two the row budget would allow. The first two are not
    a pair — one is a delighted customer's next purchase and the other is a complaint — and
    setting them side by side sizes them as alternatives of equal weight while making the
    complaint the easier mis-tap on a moving thumb.

    🏠 Back to menu is last for the same reason it is on :func:`start_over_keyboard`: a
    delivered song is a dead end unless the customer still has the reply keyboard on screen,
    and it is chat-level state they are free to collapse. It sits below the complaint rather
    than between the two, so the order reads as "again / something was wrong / done".

    **``order_id`` is what turns the middle button into a support ticket**, and it is here
    rather than anywhere else because this is the one moment the order and the button exist
    together. The only caller is ``bayram.bot.delivery._send_closing``, which runs inside the
    ARQ WORKER; by the time the customer taps, their FSM has been cleared by the delivery job
    and they may be several screens into a new wizard, so the id cannot be recovered from
    session state and has to travel in the payload. With it the button packs a
    :class:`~bayram.bot.callbacks.SupportCB` and the ticket is filed against the song that was
    wrong; without it the button stays exactly what it was — a ``NavCB`` carrying
    ``REPORT_PROBLEM`` — which is what the degraded and legacy screens still draw.

    **Both spellings are live, and that is deliberate rather than a migration left half
    done.** ``NavAction.REPORT_PROBLEM`` keeps its member, its label key and its registration
    (``test_every_nav_action_is_registered_to_a_handler`` AST-walks ``.register(`` calls, and
    a drawn-but-unregistered button is exactly how ``TRY_AGAIN`` once shipped): it is the
    order-less door, pressed from a screen that never knew an order id and from every closing
    message Telegram is still holding from before this release. Both doors open the same
    flow, so a customer cannot tell them apart; only the ticket can, and it records which by
    whether ``order_id`` is set.

    The LABEL is one key either way. Two spellings of the same button with two labels would
    be two buttons as far as the catalogues, the width budget and the duplicate-emoji rule
    are concerned, and they are one button as far as the customer is concerned.
    """
    builder = InlineKeyboardBuilder()
    builder.row(_nav_button(NavAction.MAKE_ANOTHER, language))
    builder.row(_edit_song_button(language, order_id=order_id))
    builder.row(_report_problem_button(language, order_id=order_id))
    builder.row(_nav_button(NavAction.TO_MENU, language))
    return builder.as_markup()


def _edit_song_button(language: Language, *, order_id: UUID | None) -> InlineKeyboardButton:
    """✏️ Edit song, carrying the order reference when known."""
    return InlineKeyboardButton(
        text=translate("button.edit_song", language),
        callback_data=EditSongCB(action=EditAction.MENU, ref=pack_reference(order_id)).pack(),
    )


def _report_problem_button(language: Language, *, order_id: UUID | None) -> InlineKeyboardButton:
    """⚠️ Something is wrong, addressed at an order when we know which one.

    Kept beside :func:`post_delivery_keyboard` rather than inlined into it because the label
    key is shared with the ``NavCB`` form and the two must not drift: a reader changing the
    copy has one string to change, and ``button.report_problem`` is what both branches ask
    ``translate`` for.
    """
    if order_id is None:
        return _nav_button(NavAction.REPORT_PROBLEM, language)
    return InlineKeyboardButton(
        text=translate(f"button.{NavAction.REPORT_PROBLEM.value}", language),
        callback_data=SupportCB(action=SupportAction.OPEN, ref=pack_reference(order_id)).pack(),
    )


def edit_options_keyboard(
    language: Language, *, order_id: UUID | None = None
) -> InlineKeyboardMarkup:
    """The menu for editing a finished song."""
    ref = pack_reference(order_id)
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(
            text=translate("button.edit_lyrics", language),
            callback_data=EditSongCB(action=EditAction.LYRICS, ref=ref).pack(),
        )
    )
    builder.row(
        InlineKeyboardButton(
            text=translate("button.edit_music", language),
            callback_data=EditSongCB(action=EditAction.MUSIC, ref=ref).pack(),
        )
    )
    builder.row(
        InlineKeyboardButton(
            text=translate("button.edit_name", language),
            callback_data=EditSongCB(action=EditAction.NAME, ref=ref).pack(),
        )
    )
    builder.row(
        InlineKeyboardButton(
            text=translate("button.edit_voice", language),
            callback_data=EditSongCB(action=EditAction.VOICE, ref=ref).pack(),
        )
    )
    builder.row(
        InlineKeyboardButton(
            text=translate("button.edit_regenerate", language),
            callback_data=EditSongCB(action=EditAction.REGENERATE, ref=ref).pack(),
        )
    )
    builder.row(_nav_button(NavAction.TO_MENU, language))
    return builder.as_markup()


def copy_lyrics_keyboard(language: Language, lyric_text: str = "") -> InlineKeyboardMarkup:
    """Offers 1-tap copy of the lyrics for editing, or keep / back."""
    builder = InlineKeyboardBuilder()
    if lyric_text:
        builder.row(
            InlineKeyboardButton(
                text=translate("button.copy_lyrics", language),
                copy_text=CopyTextButton(text=lyric_text),
            )
        )
    else:
        builder.row(
            InlineKeyboardButton(
                text=translate("button.copy_lyrics", language),
                callback_data=EditSongCB(action=EditAction.LYRICS).pack(),
            )
        )
    builder.row(
        InlineKeyboardButton(
            text=translate("button.keep_lyrics", language),
            callback_data=NavCB(action=NavAction.CONFIRM).pack(),
            style=NAV_BUTTON_STYLES[NavAction.CONFIRM],
        )
    )
    builder.row(_nav_button(NavAction.TO_MENU, language))
    return builder.as_markup()


def support_reasons_keyboard(
    language: Language, *, order_id: UUID | None = None
) -> InlineKeyboardMarkup:
    """The four reasons why something went wrong with a delivered song."""
    ref = pack_reference(order_id)
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(
            text=translate("button.support_reason_name", language),
            callback_data=SupportReasonCB(reason=SupportReason.NAME_WRONG, ref=ref).pack(),
        )
    )
    builder.row(
        InlineKeyboardButton(
            text=translate("button.support_reason_disliked", language),
            callback_data=SupportReasonCB(reason=SupportReason.DISLIKED, ref=ref).pack(),
        )
    )
    builder.row(
        InlineKeyboardButton(
            text=translate("button.support_reason_not_received", language),
            callback_data=SupportReasonCB(reason=SupportReason.NOT_RECEIVED, ref=ref).pack(),
        )
    )
    builder.row(
        InlineKeyboardButton(
            text=translate("button.support_reason_other", language),
            callback_data=SupportReasonCB(reason=SupportReason.OTHER, ref=ref).pack(),
        )
    )
    builder.row(_nav_button(NavAction.TO_MENU, language))
    return builder.as_markup()


@dataclass(frozen=True, slots=True)
class MenuFeatures:
    """Which seasonal buttons the persistent menu draws (NEW_YEAR_NAME_VIDEO_SPEC §2.13).

    "Hide it for now": a feature that is off is not drawn. Built per menu draw by
    ``BotDeps.menu_features``; the default is both off, the pre-cards two-row menu.
    """

    newyear_cards: bool = False
    name_videos: bool = False


#: Both seasonal features off: the menu is the two rows of the song product.
NO_SEASONAL_FEATURES: Final[MenuFeatures] = MenuFeatures()


def main_menu_keyboard(
    language: Language, features: MenuFeatures = NO_SEASONAL_FEATURES
) -> ReplyKeyboardMarkup:
    """The persistent menu. Two rows, plus one full-width row per seasonal feature that is on.

    ``is_persistent=True`` is what makes this a MENU rather than a prompt: the keyboard is
    chat-level state that stays on screen between messages and survives a restart of the
    bot, so the customer always has somewhere to go and no message is a dead end. The
    consequence is that its labels are cached in the customer's client, which is why
    :data:`MENU_LABELS` is computed over all four languages AND all buttons, drawn or not, and
    why the menu is re-sent after a language change and when a hidden seasonal label is
    pressed — those are the same fact seen from two sides.

    ``one_time_keyboard=False`` for the same reason; ``resize_keyboard=True`` because the
    default height is sized for a keyboard of five rows and this one has two to four.

    Top to bottom: 🎬 name videos (only when ``features.name_videos``), 🎄 cards (only when
    ``features.newyear_cards``) — each full-width, so its label never shares a row — then
    Generate and Balance, then Settings and Help (NEW_YEAR_NAME_VIDEO_SPEC §2.13). With both
    off this is exactly the pre-cards menu.

    The button that starts a song is green (:data:`GO_STYLE`) and it is the only one: the
    seasonal buttons, Balance, Settings and Help stay the default colour, so green keeps
    meaning "the song".
    """
    rows: list[list[KeyboardButton]] = []
    if features.name_videos:
        rows.append([KeyboardButton(text=translate(MENU_NAMEVIDEO_LABEL_KEY, language))])
    if features.newyear_cards:
        rows.append([KeyboardButton(text=translate(MENU_NEWYEAR_LABEL_KEY, language))])
    rows.extend(
        [
            [
                KeyboardButton(text=translate(MENU_GENERATE_LABEL_KEY, language), style=GO_STYLE),
                KeyboardButton(text=translate(MENU_BALANCE_LABEL_KEY, language)),
            ],
            [
                KeyboardButton(text=translate(MENU_SETTINGS_LABEL_KEY, language)),
                KeyboardButton(text=translate(MENU_HELP_LABEL_KEY, language)),
            ],
        ]
    )
    return ReplyKeyboardMarkup(
        keyboard=rows, resize_keyboard=True, is_persistent=True, one_time_keyboard=False
    )


def contact_request_keyboard(language: Language) -> ReplyKeyboardMarkup:
    """One button, and it is the only way to answer the question above it.

    ``request_contact=True`` is what makes the answer trustworthy: Telegram sends the number
    attached to THIS account, with ``Contact.user_id`` set, rather than whatever the customer
    typed. A typed number is somebody else's as often as it is a typo, and the number exists
    so a song can be delivered when Telegram cannot — so a number we cannot attribute is
    worse than no number at all, because it makes a delivery promise to a stranger.

    It is a reply keyboard because ``request_contact`` has no inline equivalent: sharing a
    contact is a client-side action Telegram only offers under the composer. That is also
    why it temporarily replaces the main menu — two reply keyboards cannot both be on
    screen — and why the menu is re-sent the moment the number lands.

    Its label key is :data:`SHARE_CONTACT_LABEL_KEY` rather than a ``button.{action}``
    lookup, because this button carries no callback data and therefore has no
    :class:`NavAction` to derive one from.
    """
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(
                    text=translate(SHARE_CONTACT_LABEL_KEY, language), request_contact=True
                )
            ]
        ],
        resize_keyboard=True,
    )


def settings_keyboard(language: Language) -> InlineKeyboardMarkup:
    """Settings, inline and one column, with no FSM state behind it.

    Inline rather than a second reply keyboard because the main menu is persistent: two
    reply keyboards cannot both be on screen, so a reply submenu would have to remove the
    menu to draw itself and put it back afterwards, and any dropped update in between leaves
    the customer with no keyboard at all.

    One column is required, not preferred: ``🌐 Tilni oʻzgartirish``(20) +
    ``🔒 Maʼlumotlarim``(15) is 35 in uz_latn, over the inline budget of 30 and over the
    reply budget of 34 as well.

    Stateless on purpose. Settings is reachable mid-wizard from the persistent keyboard, and
    a screen that set its own FSM state would clobber the ``Wizard.*`` state a half-finished
    draft is parked in. Which picker a ``LanguageCB`` came from is therefore carried in the
    payload (``LanguageSlot.SETTINGS``) rather than inferred from the state.

    ``TO_MENU`` is the last row and not a Cancel: there is no run here to abandon, so the
    only honest exit is upwards.
    """
    builder = InlineKeyboardBuilder()
    for action in (
        NavAction.SET_LANGUAGE,
        NavAction.SHOW_PRIVACY,
        NavAction.SHOW_SUPPORT,
        NavAction.TO_MENU,
    ):
        builder.row(_nav_button(action, language))
    return builder.as_markup()


def back_to_settings_keyboard(language: Language) -> InlineKeyboardMarkup:
    """One ⬅️ row under a Settings sub-page (privacy, support) drawn over the Settings screen.

    Those pages used to arrive as new messages under Settings and stay there; drawn in place
    instead, they need the way back up that the screen they replaced had.
    """
    builder = InlineKeyboardBuilder()
    builder.row(_nav_button(NavAction.TO_SETTINGS, language))
    return builder.as_markup()


# ---------------------------------------------------------------------------
# New Year cards (NEW_YEAR_CARDS_SPEC §4.4, §4.5)
# ---------------------------------------------------------------------------
#: Where the Mini App draws the whole gallery (§6.1), appended to ``BAYRAM_MINIAPP_URL``.
NEWYEAR_MINIAPP_PATH: Final[str] = "/tabriknomalar"

#: The card buttons' label keys, named so ``test_locale_contract``'s key scan sees each one.
NEWYEAR_PREV_LABEL_KEY: Final[str] = "button.newyear_prev"
NEWYEAR_NEXT_LABEL_KEY: Final[str] = "button.newyear_next"
NEWYEAR_PICK_LABEL_KEY: Final[str] = "button.newyear_pick"
NEWYEAR_ALL_LABEL_KEY: Final[str] = "button.newyear_all"
NEWYEAR_CLOSE_LABEL_KEY: Final[str] = "button.newyear_close"
NEWYEAR_BACK_TO_CARDS_LABEL_KEY: Final[str] = "button.newyear_back_to_cards"
NEWYEAR_SKIP_SENDER_LABEL_KEY: Final[str] = "button.newyear_skip_sender"

#: The colour policy for the card buttons, the same way :data:`NAV_BUTTON_STYLES` is for nav
#: buttons: Pick is the one button on the carousel that moves the customer forward, so it is
#: green; everything else, Close included, stays the default (red is Cancel's alone).
NEWYEAR_BUTTON_STYLES: Final[Mapping[NewYearAction, ButtonStyle]] = {
    NewYearAction.PICK: GO_STYLE,
}


def _newyear_button(
    key: str, language: Language, action: NewYearAction, style_id: str
) -> InlineKeyboardButton:
    return InlineKeyboardButton(
        text=translate(key, language),
        callback_data=NewYearCB(action=action, style=style_id).pack(),
        style=NEWYEAR_BUTTON_STYLES.get(action),
    )


def newyear_carousel_keyboard(
    style_id: StyleId, language: Language, miniapp_url: str = ""
) -> InlineKeyboardMarkup:
    """The carousel under one animated preview: ◀️ ▶️, then Pick, then all cards, then Close.

    Prev and next carry the TARGET style id, never an index, so a catalogue reorder can never
    make a press land on a different card than the one it was drawn for (§4.2). The web_app
    row is drawn only when ``BAYRAM_MINIAPP_URL`` is set; the validator allows a trailing
    slash, so it is stripped before the path is appended.
    """
    previous, following = neighbours(style_id)
    builder = InlineKeyboardBuilder()
    builder.row(
        _newyear_button(NEWYEAR_PREV_LABEL_KEY, language, NewYearAction.SHOW, previous),
        _newyear_button(NEWYEAR_NEXT_LABEL_KEY, language, NewYearAction.SHOW, following),
    )
    builder.row(_newyear_button(NEWYEAR_PICK_LABEL_KEY, language, NewYearAction.PICK, style_id))
    if miniapp_url:
        builder.row(
            InlineKeyboardButton(
                text=translate(NEWYEAR_ALL_LABEL_KEY, language),
                web_app=WebAppInfo(url=miniapp_url.rstrip("/") + NEWYEAR_MINIAPP_PATH),
            )
        )
    builder.row(
        _newyear_button(NEWYEAR_CLOSE_LABEL_KEY, language, NewYearAction.CLOSE, NEWYEAR_NO_STYLE)
    )
    return builder.as_markup()


def newyear_name_keyboard(style_id: StyleId, language: Language) -> InlineKeyboardMarkup:
    """Under "who is the card for?": the way back to the carousel, at the card picked."""
    builder = InlineKeyboardBuilder()
    builder.row(
        _newyear_button(NEWYEAR_BACK_TO_CARDS_LABEL_KEY, language, NewYearAction.AGAIN, style_id)
    )
    return builder.as_markup()


def newyear_sender_keyboard(language: Language) -> InlineKeyboardMarkup:
    """Under "sign the card?": Skip submits the card with no signature."""
    builder = InlineKeyboardBuilder()
    builder.row(
        _newyear_button(
            NEWYEAR_SKIP_SENDER_LABEL_KEY, language, NewYearAction.SKIP_SENDER, NEWYEAR_NO_STYLE
        )
    )
    return builder.as_markup()


# ---------------------------------------------------------------------------
# New Year name videos (NEW_YEAR_NAME_VIDEO_SPEC §4.4, §4.5)
# ---------------------------------------------------------------------------
#: Where the Mini App draws every template (§6.1), appended to ``BAYRAM_MINIAPP_URL``.
NAMEVIDEO_MINIAPP_PATH: Final[str] = "/yangi-yil-tabriklari"

NAMEVIDEO_PREV_LABEL_KEY: Final[str] = "button.namevideo_prev"
NAMEVIDEO_NEXT_LABEL_KEY: Final[str] = "button.namevideo_next"
NAMEVIDEO_PICK_LABEL_KEY: Final[str] = "button.namevideo_pick"
NAMEVIDEO_ALL_LABEL_KEY: Final[str] = "button.namevideo_all"
NAMEVIDEO_CLOSE_LABEL_KEY: Final[str] = "button.namevideo_close"
NAMEVIDEO_BACK_LABEL_KEY: Final[str] = "button.namevideo_back"
NAMEVIDEO_SKIP_PHOTO_LABEL_KEY: Final[str] = "button.namevideo_skip_photo"
NAMEVIDEO_LANG_UZ_LABEL_KEY: Final[str] = "button.namevideo_lang_uz"
NAMEVIDEO_LANG_RU_LABEL_KEY: Final[str] = "button.namevideo_lang_ru"
#: The paid-extra offer's buttons (§10.6). The default rail gets its own label; a NAMED rail
#: reuses the song paywall's product-neutral "Pay via Payme: {amount}" labels.
NAMEVIDEO_PAY_LABEL_KEY: Final[str] = "button.namevideo_pay"
NAMEVIDEO_PAY_PAYME_LABEL_KEY: Final[str] = "button.pay_payme"
NAMEVIDEO_PAY_CHECKOUTUZ_LABEL_KEY: Final[str] = "button.pay_checkoutuz"
_NAMEVIDEO_PAY_LABEL_BY_RAIL: Final[Mapping[str, str]] = {
    "payme": NAMEVIDEO_PAY_PAYME_LABEL_KEY,
    "checkoutuz": NAMEVIDEO_PAY_CHECKOUTUZ_LABEL_KEY,
}

#: Video language -> its button label key. Written out (no runtime key building), so the
#: locale-contract scan sees every key; a language without an entry is drawn as its code.
NAMEVIDEO_LANG_LABEL_KEYS: Final[Mapping[str, str]] = {
    "uz": NAMEVIDEO_LANG_UZ_LABEL_KEY,
    "ru": NAMEVIDEO_LANG_RU_LABEL_KEY,
}

#: Pick is the one forward move on the carousel, so it is green; everything else stays the
#: default colour. The default language button is green too (drawn explicitly below).
NAMEVIDEO_BUTTON_STYLES: Final[Mapping[NameVideoAction, ButtonStyle]] = {
    NameVideoAction.PICK: GO_STYLE,
}


def _namevideo_button(
    key: str,
    language: Language,
    action: NameVideoAction,
    template_id: str,
    *,
    lang: str | None = None,
    style: ButtonStyle | None = None,
) -> InlineKeyboardButton:
    data = NameVideoCB(action=action, template=template_id)
    if lang is not None:
        data = NameVideoCB(action=action, template=template_id, lang=lang)
    return InlineKeyboardButton(
        text=translate(key, language),
        callback_data=data.pack(),
        style=style if style is not None else NAMEVIDEO_BUTTON_STYLES.get(action),
    )


def namevideo_carousel_keyboard(
    template_id: str,
    language: Language,
    miniapp_url: str = "",
    *,
    neighbours: tuple[str, str],
) -> InlineKeyboardMarkup:
    """The carousel under one preview video: ◀️ ▶️, Pick, all videos (Mini App), Close.

    ``neighbours`` is ``Offer.neighbours(template_id)`` — over the OFFERED templates only, so
    a template not built on this host is never a step target. The buttons carry template ids,
    never indexes (§4.2). With a single offered template the arrows point at itself.
    """
    previous, following = neighbours
    builder = InlineKeyboardBuilder()
    builder.row(
        _namevideo_button(
            NAMEVIDEO_PREV_LABEL_KEY, language, NameVideoAction.SHOW, previous or template_id
        ),
        _namevideo_button(
            NAMEVIDEO_NEXT_LABEL_KEY, language, NameVideoAction.SHOW, following or template_id
        ),
    )
    builder.row(
        _namevideo_button(NAMEVIDEO_PICK_LABEL_KEY, language, NameVideoAction.PICK, template_id)
    )
    if miniapp_url:
        builder.row(
            InlineKeyboardButton(
                text=translate(NAMEVIDEO_ALL_LABEL_KEY, language),
                web_app=WebAppInfo(url=miniapp_url.rstrip("/") + NAMEVIDEO_MINIAPP_PATH),
            )
        )
    builder.row(
        _namevideo_button(
            NAMEVIDEO_CLOSE_LABEL_KEY, language, NameVideoAction.CLOSE, NAMEVIDEO_NO_TEMPLATE
        )
    )
    return builder.as_markup()


def namevideo_language_keyboard(
    template_id: str, languages: Sequence[str], default: str, language: Language
) -> InlineKeyboardMarkup:
    """One button per offered video language, the default FIRST and green, then Back."""
    ordered = [default, *(lang for lang in languages if lang != default)]
    builder = InlineKeyboardBuilder()
    for lang in ordered:
        key = NAMEVIDEO_LANG_LABEL_KEYS.get(lang)
        builder.row(
            InlineKeyboardButton(
                text=translate(key, language) if key is not None else lang,
                callback_data=NameVideoCB(
                    action=NameVideoAction.LANG, template=template_id, lang=lang
                ).pack(),
                style=GO_STYLE if lang == default else None,
            )
        )
    builder.row(
        _namevideo_button(NAMEVIDEO_BACK_LABEL_KEY, language, NameVideoAction.AGAIN, template_id)
    )
    return builder.as_markup()


def namevideo_name_keyboard(template_id: str, language: Language) -> InlineKeyboardMarkup:
    """Under "who is the video for?": the way back to the carousel, at the template picked."""
    builder = InlineKeyboardBuilder()
    builder.row(
        _namevideo_button(NAMEVIDEO_BACK_LABEL_KEY, language, NameVideoAction.AGAIN, template_id)
    )
    return builder.as_markup()


def namevideo_offer_keyboard(
    language: Language,
    purchase_id: UUID,
    *,
    amount_minor: int,
    rails: Sequence[str],
) -> InlineKeyboardMarkup:
    """Under "the free video of the day is used; the next one costs …" (§10.6).

    One pay button per rail that may sell, in ``rails`` order: the FIRST is the generic 💳
    button (the stub's :data:`NAMEVIDEO_DEFAULT_RAIL`, or Rahmat/Payme/checkout.uz when it is
    wired first), every later one its named label — the song paywall's rule
    (:func:`_rail_actions`). One button per row, for the width budget. Then the way out.
    """
    builder = InlineKeyboardBuilder()
    amount = format_amount(amount_minor)
    for index, rail in enumerate(rails):
        key = (
            NAMEVIDEO_PAY_LABEL_KEY
            if index == 0
            else _NAMEVIDEO_PAY_LABEL_BY_RAIL.get(rail, NAMEVIDEO_PAY_LABEL_KEY)
        )
        builder.row(
            InlineKeyboardButton(
                text=translate(key, language, amount=amount),
                callback_data=NameVideoPayCB(purchase=purchase_id.hex, rail=rail).pack(),
                style=PAY_STYLE,
            )
        )
    builder.row(
        _namevideo_button(
            NAMEVIDEO_CLOSE_LABEL_KEY, language, NameVideoAction.CLOSE, NAMEVIDEO_NO_TEMPLATE
        )
    )
    return builder.as_markup()


def namevideo_photo_keyboard(language: Language) -> InlineKeyboardMarkup:
    """Under "add a photo?": Skip submits the video with no photo."""
    builder = InlineKeyboardBuilder()
    builder.row(
        _namevideo_button(
            NAMEVIDEO_SKIP_PHOTO_LABEL_KEY,
            language,
            NameVideoAction.SKIP_PHOTO,
            NAMEVIDEO_NO_TEMPLATE,
        )
    )
    return builder.as_markup()
