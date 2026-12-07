"""The wizard's steps, their two orders, and which step a draft can actually be shown.

Moved here from ``bayram.bot.states`` and ``bayram.bot.screens`` (WEB_AND_MINI_APP_BUILD_PLAN
§4.1) so the bot and the web surface walk one wizard. The aiogram FSM states that mirror
these steps stay in ``bayram.bot.states``, which re-exports everything below.

The ORDER is the single source of truth for "what comes before this" and "what comes
next". Back is implemented from it, and so is every handler's forward move, so a step
inserted here gets working navigation in both directions for free and there is no second
list to keep in sync.

There are two orders, because there are two products behind one wizard.

:data:`WIZARD_ORDER` is the bot writing a song for a named person: three structured
questions, their name, a note about them, and the language it is sung in — and the name is
asked for because the name being pronounced correctly IS the product. The name comes BEFORE
the note so the note can be asked about somebody by name ("tell me about Gulnora") rather
than about an anonymous "them". It is not confirmed on a screen of its own any more: see
:data:`PARKED_ONLY_STEPS` for what happened to :attr:`WizardStep.NAME_CONFIRM`.

:data:`OWN_LYRICS_ORDER` is the customer writing the song. It asks for the words
immediately, second screen, and then asks only what is still genuinely unanswered: the
genre and the voice, which shape the music rather than the text, and the language. The
three steps it drops are dropped because they have stopped meaning anything:

* **NOTE** existed to feed the lyric writer ("tell me one thing about them — I write it
  into the words"). Nothing writes the words now, so the question is a promise the bot
  cannot keep.
* **NAME** existed to put the recipient's name into a hook section and
  verify its pronunciation acoustically. A customer who wrote their own lyric already put
  whatever name they wanted where they wanted it, and a name we asked for separately would
  be woven into their words on top of that — so the whole name subsystem is skipped for
  these orders, all the way down to ``Brief.recipient`` being ``None``.

Both orders start at OCCASION and end at CONFIRM, and every step in the shorter one
appears in the longer one, which is what lets one set of handlers serve both.

The interface language used to be the first step of both. It is not a step any more: it is
asked once, at first contact, by :class:`Onboarding`, because a customer who has already
told us which language to speak should not be asked again at the top of every wizard run.
:data:`WizardStep.UI_LANGUAGE` survives that move — see :data:`PARKED_ONLY_STEPS` for the
only two things it still buys and for why deleting it would be worse than keeping it.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Final

from bayram.app.drafts.model import WizardDraft

__all__ = [
    "WizardStep",
    "WIZARD_ORDER",
    "OWN_LYRICS_ORDER",
    "PARKED_ONLY_STEPS",
    "order_for",
    "previous_step",
    "next_step",
    "resolve_step",
]


class WizardStep(StrEnum):
    """One screen of the intake wizard."""

    #: No longer a screen of any run. It is in neither order and it is kept for the two
    #: reasons :data:`PARKED_ONLY_STEPS` sets out — do not delete it, and do not read it as
    #: evidence that a customer is ever sent here.
    UI_LANGUAGE = "ui_language"
    OCCASION = "occasion"
    GENRE = "genre"
    VOCAL_GENDER = "vocal_gender"
    NOTE = "note"
    NAME = "name"
    #: No longer a screen of any run either — the typed name is accepted without an echo to
    #: confirm. Kept for the same stale-Redis reason as UI_LANGUAGE; see PARKED_ONLY_STEPS.
    NAME_CONFIRM = "name_confirm"
    OUTPUT_LANGUAGE = "output_language"
    LYRICS = "lyrics"
    CONFIRM = "confirm"


WIZARD_ORDER: Final[tuple[WizardStep, ...]] = (
    WizardStep.OCCASION,
    WizardStep.GENRE,
    WizardStep.VOCAL_GENDER,
    WizardStep.NAME,
    WizardStep.NOTE,
    WizardStep.OUTPUT_LANGUAGE,
    WizardStep.LYRICS,
    WizardStep.CONFIRM,
)

#: The bring-your-own-lyrics order. See the module docstring for what it drops and why.
#:
#: LYRICS sits SECOND, before the genre and before the language, which is the point: the
#: customer said they had the words, so the very next thing asked for is the words. The
#: lyric is built with the interface language as a provisional tag and re-tagged when the
#: output language is finally chosen — see ``handlers.lyrics._relabelled_for`` — because the
#: alternative is to hold raw text on the draft and delay the preview to the end of the
#: wizard, which would put the one screen the customer came for last.
OWN_LYRICS_ORDER: Final[tuple[WizardStep, ...]] = (
    WizardStep.OCCASION,
    WizardStep.LYRICS,
    WizardStep.GENRE,
    WizardStep.VOCAL_GENDER,
    WizardStep.OUTPUT_LANGUAGE,
    WizardStep.CONFIRM,
)

#: Steps that no longer belong to either order but whose STATE must still resolve.
#:
#: There are two. The first is :attr:`WizardStep.UI_LANGUAGE`. The interface language is
#: asked once, at first contact, by :class:`Onboarding`; it stopped being a wizard step and
#: left both orders above. The enum member, ``Wizard.ui_language``, its
#: :data:`_STATE_BY_STEP` entry and ``screens.render_step``'s arm for it all survive anyway,
#: and it is worth being precise about what that buys, because it is NOT a live screen.
#:
#: It buys two things, both true. ``bayram.bot.app`` gives the Redis storage
#: ``state_ttl=data_ttl=WIZARD_STATE_TTL`` — fourteen days, sized to
#: ``RetentionPolicy.abandoned_draft_days`` — so for two weeks after this deploys Redis
#: keeps handing back the state name ``Wizard:ui_language``, and :func:`step_for_state` must
#: resolve it to something rather than answering ``None`` and reporting an expired session
#: for a state the bot itself wrote. And ``render_step`` stays TOTAL over
#: :class:`WizardStep`, which is what mypy's exhaustive ``match`` checks and what stops a
#: forgotten arm becoming a runtime hole.
#:
#: It does NOT buy a customer a screen. There is no backfill of ``user_profiles``, so
#: everyone parked in ``Wizard:ui_language`` on deploy day has no profile row: their next
#: tap is claimed by the onboarding router's not-onboarded catch-all, which sits above
#: ``questions`` in the router order, and they are re-asked their language by
#: ``screens.onboarding_language_screen``. The parked draft — a session id and a default,
#: since UI_LANGUAGE was the FIRST step and nothing after it had been answered — is
#: discarded when onboarding ends. The one live reader of the arm is an already-onboarded
#: customer holding a stale Redis state.
#:
#: The second is :attr:`WizardStep.NAME_CONFIRM`, for the same fourteen-day reason. The
#: confirmation screen echoed the display spelling and asked "is this right?"; the owner
#: removed it, and the typed name now advances the wizard directly. Nothing it guarded is
#: lost: every vendor-facing candidate was built by ``name_entry.resolve_typed_name`` when
#: the name was TYPED, never on the confirm tap, so the recipient the pipeline reads is the
#: same object it always was. A customer parked in ``Wizard:name_confirm`` is mapped
#: FORWARD — ``screens.resolve_step`` sends that state to the language question (or back to
#: NAME when the draft lost its recipient), and a stale ✅ tap on an old confirm message is
#: still answered by ``handlers.name.handle_name_confirmed``, which does the same.
#:
#: This constant exists so the exception is WRITTEN DOWN in the source rather than
#: subtracted inside a test: ``test_every_step_has_a_state_and_a_place_in_the_order``
#: asserts ``set(WIZARD_ORDER) | PARKED_ONLY_STEPS == set(WizardStep)``, which still fails
#: when a NEW step is forgotten from the order by accident — which a subset check, or a test
#: that simply subtracted this member, would quietly allow. No special case is needed in
#: :func:`previous_step` or :func:`next_step`, and a reader will look for one: both already
#: answer ``None`` for a step that is not in the order they were handed.
PARKED_ONLY_STEPS: Final[frozenset[WizardStep]] = frozenset(
    {WizardStep.UI_LANGUAGE, WizardStep.NAME_CONFIRM}
)


def order_for(*, is_own_lyrics: bool = False) -> tuple[WizardStep, ...]:
    """Which of the orders this draft is walking.

    Takes bools rather than the draft itself so a caller that only wants to know what
    follows what does not need a draft in hand.
    """
    if is_own_lyrics:
        return OWN_LYRICS_ORDER
    return WIZARD_ORDER


def previous_step(step: WizardStep, *, is_own_lyrics: bool = False) -> WizardStep | None:
    """The step Back returns to, or ``None`` at the first screen.

    A step that is not in this draft's order has no predecessor in it, and answering with
    one from the other order would send the customer to a screen their path never shows.
    ``None`` is the honest answer, and callers already treat it as "stay here" — which is
    what Back on the first screen has always done.
    """
    order = order_for(is_own_lyrics=is_own_lyrics)
    if step not in order:
        return None
    index = order.index(step)
    return order[index - 1] if index > 0 else None


def next_step(step: WizardStep, *, is_own_lyrics: bool = False) -> WizardStep | None:
    """The step that follows, or ``None`` at the last screen (or off this path)."""
    order = order_for(is_own_lyrics=is_own_lyrics)
    if step not in order:
        return None
    index = order.index(step)
    return order[index + 1] if index + 1 < len(order) else None


def resolve_step(step: WizardStep, draft: WizardDraft) -> WizardStep:
    """Downgrade ``step`` to one this draft can actually render.

    LYRICS is checked before CONFIRM because it is now the only route to it: a draft that
    has every answer but no approved lyric belongs on the preview screen, not on a summary
    of a song whose words have not been written yet.

    A lyric-less LYRICS is downgraded ONLY on the writer's path. On the bring-your-own path
    an empty lyric is not a hole in the draft, it is the question the screen is asking —
    the step prompts for the customer's words — so downgrading it would bounce them back to
    a step that comes AFTER it in that order, and the pair would loop.

    Every downgrade below must land on a step that exists in this draft's order, or the FSM
    is parked in a state whose screen the path never draws and whose buttons are filtered to
    a different one. That is why the own-lyrics path resolves to LYRICS and never to NAME:
    it has no NAME.
    """
    if draft.occasion is None and step not in (WizardStep.UI_LANGUAGE, WizardStep.OCCASION):
        # Every order starts at the occasion and every path needs one, so a draft without
        # one can render nothing past it. This is how a draft parked on a RETIRED occasion
        # gets back to the question: ``model.without_retired_answers`` clears it, and this sends the
        # customer to choose again from whatever step they pressed on (see
        # ``contracts.RETIRED_OCCASIONS``).
        return WizardStep.OCCASION
    if step is WizardStep.NAME_CONFIRM:
        # No longer a screen: a customer parked here by a release that still had it is
        # moved FORWARD, to where ✅ would have taken them. See ``states.PARKED_ONLY_STEPS``.
        # Checked before the per-path branches below, which return a step they do not know
        # unchanged — and an unchanged NAME_CONFIRM would never stop resolving.
        if draft.recipient is None and not draft.is_own_lyrics:
            return WizardStep.NAME
        return WizardStep.OUTPUT_LANGUAGE
    if draft.is_own_lyrics:
        if step is WizardStep.CONFIRM and not draft.is_complete:
            # LYRICS is second in this order, so it is the earliest thing that can be
            # missing and the only one the customer can act on from a stale Confirm.
            return WizardStep.LYRICS if draft.lyrics is None else WizardStep.OUTPUT_LANGUAGE
        return step
    if step is WizardStep.NOTE and draft.recipient is None:
        # The name comes before the note now, and the note is asked about the person by
        # name. A draft parked at the note by the old order (note first) has no name yet.
        return WizardStep.NAME
    if step is WizardStep.LYRICS and draft.lyrics is None:
        return WizardStep.OUTPUT_LANGUAGE
    if step is WizardStep.CONFIRM and not draft.is_complete:
        if draft.recipient is None:
            return WizardStep.NAME
        if draft.missing_answers:
            return WizardStep.OUTPUT_LANGUAGE
        return WizardStep.LYRICS
    return step
