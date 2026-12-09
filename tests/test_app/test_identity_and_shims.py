"""The application layer's identity value, and the shims that keep the bot's old imports alive.

WEB_AND_MINI_APP_BUILD_PLAN §4.1 moved the draft, the step orders, the typed-answer parsers and
the catalogue into ``bayram.app``. Every old ``bayram.bot.*`` path must hand back the SAME
object, not a copy: a second ``WizardDraft`` class would fail ``isinstance`` checks and, worse,
could drift from the one ``order_fingerprint`` hashes.
"""

from __future__ import annotations

import bayram.app.catalog as catalog
import bayram.app.drafts as drafts
import bayram.app.drafts.flow as flow
import bayram.app.drafts.model as model
import bayram.app.drafts.name as name
import bayram.app.drafts.own_lyrics as own_lyrics
import bayram.bot.draft as bot_draft
import bayram.bot.handlers.balance as bot_balance
import bayram.bot.lyrics_entry as bot_lyrics_entry
import bayram.bot.name_entry as bot_name_entry
import bayram.bot.pricing as bot_pricing
import bayram.bot.screens as bot_screens
import bayram.bot.states as bot_states
from bayram.app.identity import DEFAULT_UI_LANGUAGE, Account
from bayram.bot.i18n import FALLBACK_LANGUAGE
from bayram.contracts import Language


def test_an_account_defaults_to_the_bot_fallback_language() -> None:
    account = Account(telegram_user_id=42)

    assert account.telegram_user_id == 42
    assert account.ui_language is DEFAULT_UI_LANGUAGE
    assert DEFAULT_UI_LANGUAGE is FALLBACK_LANGUAGE
    assert Account(1, Language.RU).ui_language is Language.RU


def test_the_draft_default_language_is_the_shared_default() -> None:
    assert model.WizardDraft().ui_language is DEFAULT_UI_LANGUAGE


def test_bot_draft_reexports_the_same_objects() -> None:
    assert bot_draft.WizardDraft is model.WizardDraft is drafts.WizardDraft
    assert bot_draft.LyricSource is model.LyricSource
    assert bot_draft.DRAFT_KEY == model.DRAFT_KEY == "draft"
    assert bot_draft.MAX_NOTE_CHARS == model.MAX_NOTE_CHARS
    assert bot_draft.REQUIRED_ANSWERS is model.REQUIRED_ANSWERS
    assert bot_draft.retired_session_id is model.retired_session_id


def test_bot_states_reexports_the_same_steps_and_orders() -> None:
    assert bot_states.WizardStep is flow.WizardStep
    assert bot_states.WIZARD_ORDER is flow.WIZARD_ORDER
    assert bot_states.OWN_LYRICS_ORDER is flow.OWN_LYRICS_ORDER
    assert bot_states.PARKED_ONLY_STEPS is flow.PARKED_ONLY_STEPS
    assert bot_states.next_step is flow.next_step
    assert bot_states.previous_step is flow.previous_step
    assert bot_states.order_for is flow.order_for
    assert bot_screens.resolve_step is flow.resolve_step


def test_typed_answer_parsers_and_pricing_are_reexported() -> None:
    assert bot_name_entry.resolve_typed_name is name.resolve_typed_name
    assert bot_lyrics_entry.parse_typed_lyrics is own_lyrics.parse_typed_lyrics
    assert bot_pricing.Pricing is catalog.Pricing
    assert bot_pricing.CheckoutOffer is catalog.CheckoutOffer
    assert bot_pricing.format_amount is catalog.format_amount
    assert bot_balance.RENDER_COST == catalog.RENDER_COST


def test_without_retired_answers_leaves_a_live_draft_untouched() -> None:
    draft = model.WizardDraft(session_id="abc")

    assert model.without_retired_answers(draft) is draft


def test_without_retired_answers_clears_a_retired_occasion_as_a_new_sitting() -> None:
    from bayram.contracts import RETIRED_OCCASIONS

    retired = next(iter(RETIRED_OCCASIONS))
    draft = model.WizardDraft(session_id="abc", occasion=retired, lyric_writes=3)

    cleared = model.without_retired_answers(draft)

    assert cleared.occasion is None
    assert cleared.session_id == model.retired_session_id("abc") != "abc"
    assert cleared.lyric_writes == 0
