"""The wizard's accumulated answers: one frozen value, the same on every surface.

Moved here from ``bayram.bot.draft`` (WEB_AND_MINI_APP_BUILD_PLAN §4.1); that module keeps
the aiogram FSM codec — the other keys of the FSM dict and ``load_draft`` — and re-exports
everything below.

**The serialised fields of :class:`WizardDraft` are frozen in a second sense.**
``bayram.bot.order_id.order_fingerprint`` hashes the WHOLE draft, so adding, removing or
renaming any field changes every order id and breaks resume for intents already open.
Anything a new surface needs to keep beside a draft (a web draft id, a channel) lives
OUTSIDE this model.

The draft is frozen. Every step returns a NEW draft via :meth:`WizardDraft.updated`.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any, Final
from uuid import NAMESPACE_URL, uuid5

from pydantic import BaseModel, ConfigDict, Field

from bayram.app.identity import DEFAULT_UI_LANGUAGE
from bayram.contracts import (
    RETIRED_OCCASIONS,
    Brief,
    Genre,
    Language,
    LyricDraft,
    Occasion,
    RecipientName,
    Result,
    VoiceGender,
    err,
    ok,
)
from bayram.errors import ValidationError

__all__ = [
    "WizardDraft",
    "LyricSource",
    "DRAFT_KEY",
    "MAX_NOTE_CHARS",
    "REQUIRED_ANSWERS",
    "LYRIC_INPUTS",
    "OWN_LYRICS_REQUIRED_ANSWERS",
    "retired_session_id",
    "without_retired_answers",
]

#: The key a flat key/value store keeps the whole draft under — one key, so nothing else
#: stored beside it can collide with it. Read by :meth:`WizardDraft.to_state_data`, which is
#: what the bot's FSM codec (``bayram.bot.draft``) writes; the bot re-exports it unchanged.
DRAFT_KEY: Final[str] = "draft"

#: Mirrors ``Brief.note``'s bound. ``test_draft.py`` asserts the two stay in step.
MAX_NOTE_CHARS: Final[int] = 600

#: Answers without which no :class:`Brief` can exist. ``note`` is deliberately absent, and
#: so is ``lyrics``: the wizard has to hand the lyric writer a finished :class:`Brief` in
#: order to GET a lyric, so ``to_brief()`` must keep succeeding while the lyric is still
#: being written. Completeness for the purposes of *submitting* is :attr:`is_complete`,
#: which requires the lyric on top of these.
REQUIRED_ANSWERS: Final[tuple[str, ...]] = (
    "occasion",
    "genre",
    "vocal_gender",
    "recipient",
    "output_language",
)

#: The answers a written lyric is derived from. Changing one makes the lyric in hand stale.
LYRIC_INPUTS: Final[tuple[str, ...]] = (
    "occasion",
    "genre",
    "vocal_gender",
    "note",
    "recipient",
    "output_language",
)

#: The same list for the bring-your-own-lyrics path, minus the recipient.
#:
#: That path never asks who the song is for — the customer wrote the words and put whatever
#: name they wanted in them — so ``Brief.recipient`` is ``None`` for these orders and the
#: whole name subsystem is skipped downstream: no hook section, no name chunk, no acoustic
#: verification. Requiring a recipient here would make every one of those drafts permanently
#: incomplete, and ``resolve_step`` would bounce the customer back to a NAME step their path
#: does not contain.
OWN_LYRICS_REQUIRED_ANSWERS: Final[tuple[str, ...]] = (
    "occasion",
    "genre",
    "vocal_gender",
    "output_language",
)


class LyricSource(StrEnum):
    """Who writes the words. Chosen at the occasion step, before any vendor is billed.

    This is the whole of the bring-your-own feature's state, and it lives on the draft
    rather than in the FSM state name because it has to survive Back: a customer who steps
    back to change the genre must not silently be handed the machine's lyric on the way
    forward again.

    ``WRITER`` is the default and must stay the default — a draft written by a build that
    predates this field deserialises into the behaviour it was created under, which is the
    same rule ``session_id`` follows below.
    """

    #: The bot writes the lyric and shows it for approval. One live LLM call per attempt.
    WRITER = "writer"
    #: The customer sends their own words. Costs nothing and calls nobody: the lyric step
    #: prompts instead of writing, so neither ``MAX_LYRIC_WRITES`` nor the per-account daily
    #: budget is touched. Somebody who arrived with a poem already written should not have
    #: to buy a machine's attempt at one in order to reach the screen that accepts theirs.
    OWN = "own"


class WizardDraft(BaseModel):
    """Partial intake. Every field except the interface language may still be unanswered."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    #: Which run through the wizard this draft belongs to. Minted once per clean slate (in the
    #: bot, by ``handlers.common.reset_to_welcome``) and carried unchanged through every step, so
    #: it is constant for a double tap on one Confirm screen and different for the next run.
    #:
    #: It exists because the order id is a UUID5 over the draft (see
    #: ``handlers.confirm._order_id_for``): without it, two runs that answer identically —
    #: same recipient, same four answers, same pasted lyric — mint the same order id
    #: forever, the second one dies on the ``orders`` primary key, and a customer who
    #: genuinely wants a second copy of the same song is told "I could not hand this to the
    #: studio" with no reason and no way out.
    #:
    #: Defaults to empty rather than to a fresh value: a draft written by a build that
    #: predates this field must keep hashing to the id its order was already queued under.
    session_id: str = ""
    ui_language: Language = DEFAULT_UI_LANGUAGE
    occasion: Occasion | None = None
    genre: Genre | None = None
    vocal_gender: VoiceGender | None = None
    note: str = Field(default="", max_length=MAX_NOTE_CHARS)
    recipient: RecipientName | None = None
    output_language: Language | None = None
    #: The lyric the user previewed and approved. ``None`` while it is being written, or
    #: after a regenerate has thrown the previous one away.
    lyrics: LyricDraft | None = None
    #: Who is writing the words. Set at the occasion step and honoured by the lyric step;
    #: see :class:`LyricSource` for why it lives here rather than in the FSM state.
    lyrics_source: LyricSource = LyricSource.WRITER
    #: How many times this session has asked the writer for a lyric. The preview step is
    #: the first place a vendor is billed and it sits BEFORE the payment gate, so without
    #: a number here a stranger who never pays can hold the regenerate button down and
    #: spend the operator's LLM budget. Counted here rather than in the handler because the
    #: draft is the only per-session state that survives a restart.
    lyric_writes: int = Field(default=0, ge=0)

    def updated(self, **changes: Any) -> WizardDraft:
        """Return a NEW draft with ``changes`` applied and revalidated. Never mutates.

        Changing an answer the writer wrote the lyric FROM throws that lyric away, unless
        the same call supplies one. Without this a customer who went back and renamed the
        recipient was shown — and sold — the song written for the previous name, because
        re-picking an unchanged language deliberately keeps the lyric in hand. A typed lyric
        is never discarded: on the own-lyrics path these answers only describe it.
        """
        candidate = WizardDraft.model_validate({**self.model_dump(), **changes})
        is_stale = any(getattr(candidate, name) != getattr(self, name) for name in LYRIC_INPUTS)
        if is_stale and "lyrics" not in changes and not candidate.is_own_lyrics:
            return candidate.model_copy(update={"lyrics": None})
        return candidate

    @property
    def required_answers(self) -> tuple[str, ...]:
        """Which answers this draft's path actually needs. See the constants above."""
        if self.is_own_lyrics:
            return OWN_LYRICS_REQUIRED_ANSWERS
        return REQUIRED_ANSWERS

    @property
    def missing_answers(self) -> tuple[str, ...]:
        """Names of the answers still required before a :class:`Brief` can be built."""
        return tuple(name for name in self.required_answers if getattr(self, name) is None)

    @property
    def is_own_lyrics(self) -> bool:
        """True when the customer is supplying the words themselves.

        Read by ``flow.resolve_step`` — which must NOT downgrade a lyric-less preview to
        the language question on this path, because the preview is where the words are
        asked for — and by ``handlers.lyrics``, which uses it to skip the writer entirely.
        """
        return self.lyrics_source is LyricSource.OWN

    @property
    def is_complete(self) -> bool:
        """Ready to confirm: every required answer given AND a lyric approved."""
        return not self.missing_answers and self.lyrics is not None

    def to_state_data(self) -> dict[str, Any]:
        """The dict handed to ``FSMContext.update_data``: the JSON draft under :data:`DRAFT_KEY`."""
        return {DRAFT_KEY: self.model_dump(mode="json")}

    def to_brief(self) -> Result[Brief]:
        """Build the finished brief, or explain exactly what is still missing.

        The recipient is required on the writer's path and optional on the customer's, which
        is the asymmetry here — ``missing_answers`` owns that rule, and
        this method only has to agree with it. A ``None`` recipient reaching ``Brief`` is not
        a hole: it is how the pipeline is told this song names nobody.
        """
        occasion, genre, vocal_gender = self.occasion, self.genre, self.vocal_gender
        recipient, output_language = self.recipient, self.output_language
        if (
            occasion is None
            or genre is None
            or vocal_gender is None
            or (recipient is None and not self.is_own_lyrics)
            or output_language is None
        ):
            return err(
                ValidationError(
                    "wizard draft is incomplete",
                    context={"missing_answers": list(self.missing_answers)},
                )
            )
        return ok(
            Brief(
                recipient=recipient,
                occasion=occasion,
                genre=genre,
                vocal_gender=vocal_gender,
                note=self.note,
                ui_language=self.ui_language,
                output_language=output_language,
                approved_lyrics=self.lyrics,
            )
        )


def retired_session_id(session_id: str) -> str:
    """The session id a draft cleared of a retired occasion continues under.

    See :func:`without_retired_answers`.

    A UUID5 over the old id, in the same 32-hex shape ``uuid4().hex`` mints, so nothing that
    reads the id can tell it apart from a fresh one — and the same old id always yields the
    same new one.
    """
    return uuid5(NAMESPACE_URL, f"bayram:retired-occasion:{session_id}").hex


def without_retired_answers(draft: WizardDraft) -> WizardDraft:
    """The draft as it may be continued today: a retired occasion cleared, as a new sitting.

    Drafts outlive releases (FSM drafts survive restarts and deploys and are never swept),
    so a draft can carry an occasion that has since been retired
    (``contracts.RETIRED_OCCASIONS``). Such a draft comes back with no occasion at all,
    exactly like a stale button: ``flow.resolve_step`` sends any occasion-less draft to the
    occasion question, with every other answer kept. Clearing it through
    :meth:`WizardDraft.updated` drops a machine-written lyric along with it, because that
    lyric was written for the occasion that no longer exists; a customer's own words are kept.

    **The cleared draft is also a new sitting**, which is two more fields:

    * ``session_id`` becomes :func:`retired_session_id` of the old one. The session id scopes
      the checkout idempotency key, and a redirect rail never bumps the purchase counter, so
      under the OLD id the next press would re-open whatever intent the retired path had
      opened at the retired path's price. A new scope mints a new intent at today's price.
      Derived rather than random because this is pure and may run several times before the
      draft is written back: every read must agree on the same id.
    * ``lyric_writes`` goes back to zero. The lyric those writes bought is the one being
      dropped, and the customer did not choose to drop it.

    A draft on a live occasion is returned unchanged (the same object), so
    ``order_id.order_fingerprint`` is untouched for it.
    """
    if draft.occasion is not None and draft.occasion in RETIRED_OCCASIONS:
        return draft.updated(
            occasion=None,
            session_id=retired_session_id(draft.session_id),
            lyric_writes=0,
        )
    return draft
