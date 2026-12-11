"""The aiogram FSM states that mirror the wizard's steps.

The steps themselves, their two orders and the navigation over them moved to
``bayram.app.drafts.flow`` (WEB_AND_MINI_APP_BUILD_PLAN §4.1) so the web surface walks the
same wizard; they are re-exported here unchanged, so every existing import keeps working.
That module's docstring is where the two orders and the parked-only steps are explained.
What stays here is the Telegram half: one ``State`` per step, the onboarding states, and
the two lookups between them.
"""

from __future__ import annotations

from typing import Final

from aiogram.fsm.state import State, StatesGroup

from bayram.app.drafts.flow import (
    OWN_LYRICS_ORDER,
    PARKED_ONLY_STEPS,
    WIZARD_ORDER,
    WizardStep,
    next_step,
    order_for,
    previous_step,
)

__all__ = [
    "WizardStep",
    "Wizard",
    "Onboarding",
    "NewYearCard",
    "NameVideo",
    "WIZARD_ORDER",
    "OWN_LYRICS_ORDER",
    "PARKED_ONLY_STEPS",
    "order_for",
    "previous_step",
    "next_step",
    "state_for",
    "step_for_state",
]


class Wizard(StatesGroup):
    """aiogram states, one per :class:`WizardStep`, plus a terminal submitting state."""

    ui_language = State()
    occasion = State()
    genre = State()
    vocal_gender = State()
    note = State()
    name = State()
    name_confirm = State()
    output_language = State()
    lyrics = State()
    confirm = State()
    submitting = State()


class Onboarding(StatesGroup):
    """First contact: which language to speak, and the phone number. NOT wizard steps.

    These two screens are deliberately a separate :class:`StatesGroup` rather than two more
    members of :class:`Wizard`, and the reason is that everything in this module treats a
    ``Wizard`` member as a step of an order. :data:`_STATE_BY_STEP` maps a step to a state
    and :func:`state_for` reads it as an UNDEFAULTED dict lookup, so a state with no step
    behind it is a ``KeyError`` in a handler rather than a screen; :func:`step_for_state`
    would answer ``None`` for these two and the navigation router would read that as "not in
    a wizard"; ``screens.render_step``'s ``match`` is total over :class:`WizardStep` and
    would need two arms for screens that have no draft to render from; and
    ``test_navigation`` pins the enum and the order against each other, so a member added
    here without a place in an order fails the build. Onboarding is not a step of the
    wizard. It is the thing that has to have happened before the wizard is offered at all,
    which is exactly why it is reached from its own router and its own catch-all.

    There is deliberately no ``Settings`` group beside it. The settings submenu is
    reachable from the persistent menu keyboard at any moment, including halfway through a
    wizard run, and a screen that set its own FSM state would overwrite the ``Wizard.*``
    state a half-finished draft is parked in — losing the draft to a customer who only
    wanted to change their language. Settings is therefore stateless callbacks, and which
    picker a ``LanguageCB`` came from is carried in its payload (``LanguageSlot.SETTINGS``)
    rather than inferred from the state.
    """

    language = State()
    contact = State()


class NewYearCard(StatesGroup):
    """The two typed steps of a New Year card: who it is for, and who it is from.

    NEW_YEAR_CARDS_SPEC §4.3. A separate group, never members of :class:`Wizard`, for the
    reasons :class:`Onboarding` gives: a ``Wizard`` member is read everywhere as a step of an
    order. The carousel itself carries no state at all (its buttons are stateless callbacks);
    these two states exist only while a name is being typed, and the state the customer was in
    before — possibly a parked song draft — is stored under ``NEWYEAR_PARKED_STATE_KEY`` and
    put back the moment the card is submitted or abandoned.
    """

    name = State()
    sender = State()


class NameVideo(StatesGroup):
    """The typed steps of a New Year name video: language, recipient name, optional photo.

    NEW_YEAR_NAME_VIDEO_SPEC §4.3. Like :class:`NewYearCard`: never members of ``Wizard``; the
    carousel is stateless, and the state the customer was in before is parked under
    ``NAMEVIDEO_PARKED_STATE_KEY`` and put back on submit or cancel.
    """

    language = State()
    name = State()
    photo = State()


_STATE_BY_STEP: Final[dict[WizardStep, State]] = {
    WizardStep.UI_LANGUAGE: Wizard.ui_language,
    WizardStep.OCCASION: Wizard.occasion,
    WizardStep.GENRE: Wizard.genre,
    WizardStep.VOCAL_GENDER: Wizard.vocal_gender,
    WizardStep.NOTE: Wizard.note,
    WizardStep.NAME: Wizard.name,
    WizardStep.NAME_CONFIRM: Wizard.name_confirm,
    WizardStep.OUTPUT_LANGUAGE: Wizard.output_language,
    WizardStep.LYRICS: Wizard.lyrics,
    WizardStep.CONFIRM: Wizard.confirm,
}

_STEP_BY_STATE_NAME: Final[dict[str, WizardStep]] = {
    state.state: step for step, state in _STATE_BY_STEP.items() if state.state is not None
}


def state_for(step: WizardStep) -> State:
    return _STATE_BY_STEP[step]


def step_for_state(state_name: str | None) -> WizardStep | None:
    """Map a raw aiogram state name back to a step. ``None`` when it is not a wizard step."""
    if state_name is None:
        return None
    return _STEP_BY_STATE_NAME.get(state_name)
