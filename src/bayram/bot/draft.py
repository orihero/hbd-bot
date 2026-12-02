"""How the wizard draft survives a round-trip through aiogram FSM storage.

The draft itself — :class:`WizardDraft`, :class:`LyricSource` and the answer lists — moved to
``bayram.app.drafts.model`` (WEB_AND_MINI_APP_BUILD_PLAN §4.1) so the web surface shares it;
they are re-exported here unchanged, so every existing import keeps working. What stays is
the FSM codec: the other keys of the FSM dict and :func:`load_draft`.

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

from typing import Any, Final

from pydantic import ValidationError as PydanticValidationError

from bayram.app.drafts.model import (
    DRAFT_KEY,
    LYRIC_INPUTS,
    MAX_NOTE_CHARS,
    OWN_LYRICS_REQUIRED_ANSWERS,
    REQUIRED_ANSWERS,
    LyricSource,
    WizardDraft,
    retired_session_id,
    without_retired_answers,
)
from bayram.contracts import Result, err, ok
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
    "LYRIC_INPUTS",
]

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

    The rule itself is ``app.drafts.model.without_retired_answers``; it is applied here, at
    the one door every handler reads a draft through, rather than in each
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
    return ok(without_retired_answers(draft))
