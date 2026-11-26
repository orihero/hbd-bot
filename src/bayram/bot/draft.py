"""The wizard's accumulated answers, and how they survive a round-trip through FSM storage.

aiogram's storage holds plain JSON, so the draft is serialised with ``mode="json"`` and
validated on the way back in. Nothing here trusts what came out of Redis: a draft written
by an older build, or hand-edited, fails validation and is reported as an expired session
rather than crashing a handler.

The draft is frozen. Every step returns a NEW draft via :meth:`WizardDraft.updated`.

FSM data holds TWELVE keys, and they are listed here because this is where "what may live in
that dict" is documented and because the list has been wrong in a comment before — it went
wrong three times while the checkout was landing, at five, then six, then eight, which is the
whole argument for keeping the list in one place and counting it out loud:

* :data:`DRAFT_KEY` — the whole draft, one key so nothing can collide with it;
* ``ORDER_ID_KEY`` and ``PROGRESS_MESSAGE_ID_KEY`` (both ``handlers.submitting``) — the
  in-flight order and the message its progress is being edited into;
* ``PURCHASE_SEQ_KEY``, ``PURCHASE_SETTLED_UPDATES_KEY``, ``PURCHASE_SETTLED_AT_KEY`` and
  ``PURCHASE_SETTLED_PRODUCT_KEY`` (all four ``handlers.checkout``) — how many purchases this
  scope has already fulfilled and therefore which idempotency key the next one mints; the
  ``update_id`` of the last few that settled; and when the last one settled together with
  WHICH button settled it. Four keys and not one because they defend three different failures
  — a retry, a redelivery, a bounced thumb — and that module's docstring is where the argument
  for each lives. The last two are one marker in two keys and are always written together:
  a timestamp found without a product beside it is read as "assume this press is a double
  tap", so splitting the write would refuse the other button for five seconds;
* ``SCREEN_MESSAGE_ID_KEY``, ``MENU_MESSAGE_ID_KEY`` and ``NOTICE_MESSAGE_IDS_KEY`` (all
  three ``bot.cleanup``) — which of the bot's own messages are still on the chat: the live
  inline screen, the message carrying the reply keyboard, and one-sentence notices waiting to
  be retired. Chat layout rather than session state, so they survive
  ``handlers.common.clear_keeping_identity`` and the worker's post-delivery wipe; the
  ``PROGRESS_MESSAGE_ID_KEY`` above is now declared in ``bot.cleanup`` too;
* :data:`UI_LANGUAGE_KEY` and :data:`ONBOARDED_KEY` — the two caches below, and, with the
  three layout ids above, the only keys that survive ``handlers.common.clear_keeping_identity``.

That last distinction is the point of putting the two caches here. ``state.clear()`` wipes
the dict, and it is called at the end of every run and at every refusal; clearing a
customer's language and their onboarded flag along with a cancelled draft would re-ask a
question they have already answered, in a language we were told not to speak.

The four checkout keys are on the OTHER side of that line and must stay there:
``clear_keeping_identity`` keeps exactly ``UI_LANGUAGE_KEY``, ``ONBOARDED_KEY`` and the three
layout ids, so all four are dropped with the draft and the next run starts the counter at
zero again. That is correct rather than merely tolerable, because the key the counter feeds is
``{product}:{tg}:{scope}:{seq}`` and the same clear is what makes ``reset_to_welcome`` mint
a fresh ``session_id`` — a restarted counter can only collide with an old purchase if the
scope it is qualified by came back too, which it cannot. (The scope is that ``session_id``
only inside the wizard; a purchase made from ``/balance`` has no draft and is qualified by
the message the button was drawn on instead — see ``handlers.checkout._idempotency_key``.
Neither scope survives a clear either.) Adding these to the kept set would buy nothing the
scope does not already buy, and would leave a settled-purchase memory on the dict belonging
to a run that is over.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any, Final
from uuid import NAMESPACE_URL, uuid5

from pydantic import BaseModel, ConfigDict, Field
from pydantic import ValidationError as PydanticValidationError

from bayram.bot.i18n import FALLBACK_LANGUAGE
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
    "load_draft",
    "retired_session_id",
    "DRAFT_KEY",
    "UI_LANGUAGE_KEY",
    "ONBOARDED_KEY",
    "MAX_NOTE_CHARS",
    "REQUIRED_ANSWERS",
    "OWN_LYRICS_REQUIRED_ANSWERS",
]

#: Single FSM-data key holding the whole draft, so no other key can collide with it.
DRAFT_KEY: Final[str] = "draft"

#: The interface language, cached in FSM data. The ``users`` row is the truth; this is a
#: copy, and it is here because the truth is not always reachable in time. A draft is
#: minted when a wizard RUN starts, so before that there is nowhere on the draft to keep
#: the language — and the first thing a returning customer can meet is not a wizard screen
#: but a refusal: the inbound gate's block notice, the error guard's apology, the
#: onboarding screens themselves. Every one of those has to pick a language before any
#: draft exists, and a cache is the difference between asking the store on every update
#: inside aiogram's FSM isolation lock and not.
UI_LANGUAGE_KEY: Final[str] = "ui_language"

#: Whether onboarding is finished, cached in FSM data, so the not-onboarded filter is not a
#: database round trip on every inbound update inside aiogram's FSM isolation lock.
#:
#: A cache ONLY, and the asymmetry matters: ``None`` means "ask the store", never "not
#: onboarded". Reading a missing key as a negative would put a customer who finished
#: onboarding months ago — and whose Redis data has since expired — back on the phone-number
#: screen, which is the one question this product promises to ask exactly once.
ONBOARDED_KEY: Final[str] = "onboarded"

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

    #: Which run through the wizard this draft belongs to. Minted once per clean slate by
    #: ``handlers.common.reset_to_welcome`` and carried unchanged through every step, so it
    #: is constant for a double tap on one Confirm screen and different for the next run.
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
    ui_language: Language = FALLBACK_LANGUAGE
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

        Read by ``screens.resolve_step`` — which must NOT downgrade a lyric-less preview to
        the language question on this path, because the preview is where the words are
        asked for — and by ``handlers.lyrics``, which uses it to skip the writer entirely.
        """
        return self.lyrics_source is LyricSource.OWN

    @property
    def is_complete(self) -> bool:
        """Ready to confirm: every required answer given AND a lyric approved."""
        return not self.missing_answers and self.lyrics is not None

    def to_state_data(self) -> dict[str, Any]:
        """The dict handed to ``FSMContext.update_data``."""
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


def load_draft(state_data: dict[str, Any]) -> Result[WizardDraft]:
    """Read a draft out of raw FSM data. Never raises; never trusts the payload.

    **A draft parked on a retired occasion comes back with no occasion at all**
    (``contracts.RETIRED_OCCASIONS``). FSM drafts survive restarts and deploys and are never
    swept, so a customer who started a song on an occasion that has since been retired can
    still press a button on it today. That draft is treated exactly like a stale button: no
    special path, no special price, just the occasion question again —
    ``screens.resolve_step`` sends any occasion-less draft there — with every other answer
    kept. Clearing it through
    :meth:`WizardDraft.updated` drops a machine-written lyric along with it, because that
    lyric was written for the occasion that no longer exists; a customer's own words are
    kept, as they are for any occasion change.

    Done here, at the one door every handler reads a draft through, rather than in each
    handler: a check in some handlers is a retired occasion that leaks through the others.
    No field of the draft changes shape, so ``order_id.order_fingerprint`` is untouched for
    every draft that is not on a retired occasion.

    **The cleared draft is also a new sitting**, which is two more fields:

    * ``session_id`` becomes :func:`retired_session_id` of the old one. The session id is
      the scope of the checkout idempotency key (``handlers.checkout._idempotency_key``), and
      a redirect rail never bumps the purchase counter, so under the OLD id the next press
      would re-open whatever intent the retired path had opened — at the retired path's
      price (the Teachers' Day promo charged 30 % less), because every rail charges the
      intent's amount, not the request's. A new scope mints a new intent at today's price.
      Derived rather than random because this function is pure and may run several times
      before the draft is written back: every read must agree on the same id.
    * ``lyric_writes`` goes back to zero. The lyric those writes bought is the one being
      dropped, and the customer did not choose to drop it; keeping the count would leave a
      draft that had rerolled to ``MAX_LYRIC_WRITES`` unable to get any lyric at all for the
      occasion it is now asked to pick. The per-account daily budget still bounds spend.
    """
    raw = state_data.get(DRAFT_KEY)
    if raw is None:
        return err(ValidationError("no wizard draft in FSM data", context={"key": DRAFT_KEY}))
    if not isinstance(raw, dict):
        return err(
            ValidationError(
                "wizard draft in FSM data is not an object",
                context={"key": DRAFT_KEY, "actual_type": type(raw).__name__},
            )
        )
    try:
        draft = WizardDraft.model_validate(raw)
    except PydanticValidationError as exc:
        return err(
            ValidationError(
                "wizard draft in FSM data failed validation",
                context={"key": DRAFT_KEY, "issue_count": len(exc.errors())},
                cause=exc,
            )
        )
    if draft.occasion is not None and draft.occasion in RETIRED_OCCASIONS:
        return ok(
            draft.updated(
                occasion=None,
                session_id=retired_session_id(draft.session_id),
                lyric_writes=0,
            )
        )
    return ok(draft)


def retired_session_id(session_id: str) -> str:
    """The session id a draft cleared of a retired occasion continues under. See :func:`load_draft`.

    A UUID5 over the old id, in the same 32-hex shape ``uuid4().hex`` mints, so nothing that
    reads the id can tell it apart from a fresh one — and the same old id always yields the
    same new one.
    """
    return uuid5(NAMESPACE_URL, f"bayram:retired-occasion:{session_id}").hex
