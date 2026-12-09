"""The document a web or Mini App draft is parked as: the wizard draft plus what sits BESIDE it.

WEB_AND_MINI_APP_BUILD_PLAN §4.1 (the ``order_fingerprint`` trap) and §4.4 (``web_drafts``).
``web_drafts.payload`` is this document, never a bare ``WizardDraft`` dump:

* ``draft`` is the :class:`~bayram.app.drafts.model.WizardDraft`, serialised exactly as the bot's
  FSM codec serialises it, so the order id a web draft mints is the id the same answers mint in
  the bot. Its fields are frozen — the fingerprint hashes all of them.
* everything the web needs on top — the step the customer is on, and the order a paid render is
  parked on — lives NEXT to it, in this document, and never on the model.

``schema`` versions the document so a later shape can be read alongside this one. Decoding is
total: anything this module did not write comes back as an ``Err``, never as an exception, and
a draft on a retired occasion is cleared the way the bot clears one
(:func:`~bayram.app.drafts.model.without_retired_answers`).

Pure: no I/O, no logging.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Any, Final

from pydantic import ValidationError as PydanticValidationError

from bayram.app.drafts.flow import WizardStep, resolve_step
from bayram.app.drafts.model import WizardDraft, without_retired_answers
from bayram.contracts import Result, err, ok
from bayram.errors import ValidationError

__all__ = ["WEB_DRAFT_SCHEMA", "WebDraftDocument", "settled_step"]

#: The document version :meth:`WebDraftDocument.to_payload` writes.
WEB_DRAFT_SCHEMA: Final[int] = 1

_SCHEMA_KEY: Final[str] = "schema"
_DRAFT_KEY: Final[str] = "draft"
_STEP_KEY: Final[str] = "step"
_RENDER_KEY: Final[str] = "renderOrderId"


@dataclass(frozen=True, slots=True)
class WebDraftDocument:
    """One parked web draft. Immutable; every change is a new document."""

    draft: WizardDraft
    #: The screen the customer is on, always one this draft can render (:func:`resolve_step`).
    step: WizardStep = WizardStep.OCCASION
    #: The order a paid render was started for from this draft, once one has been. While it is
    #: set the draft is spent: the settlement will not start a second render from it.
    render_order_id: str | None = None

    @classmethod
    def new(cls, draft: WizardDraft, *, step: WizardStep = WizardStep.OCCASION) -> WebDraftDocument:
        """A fresh document, its step resolved against the draft."""
        return cls(draft=draft, step=settled_step(step, draft))

    def with_draft(self, draft: WizardDraft, *, step: WizardStep | None = None) -> WebDraftDocument:
        """The document with ``draft`` in place and the step re-resolved against it."""
        return replace(self, draft=draft, step=settled_step(step or self.step, draft))

    def parked_on(self, order_id: str) -> WebDraftDocument:
        """The document waiting on ``order_id``'s render."""
        return replace(self, render_order_id=order_id)

    @property
    def is_awaiting_render(self) -> bool:
        """On the last step with every answer given, and no render started from it yet."""
        return (
            self.step is WizardStep.CONFIRM
            and self.draft.is_complete
            and self.render_order_id is None
        )

    def to_payload(self) -> dict[str, Any]:
        """The JSON object stored in ``web_drafts.payload``."""
        return {
            _SCHEMA_KEY: WEB_DRAFT_SCHEMA,
            _DRAFT_KEY: self.draft.model_dump(mode="json"),
            _STEP_KEY: self.step.value,
            _RENDER_KEY: self.render_order_id,
        }

    @classmethod
    def from_payload(cls, payload: Mapping[str, Any]) -> Result[WebDraftDocument]:
        """Decode a stored payload. ``Err`` for anything this module did not write."""
        if payload.get(_SCHEMA_KEY) != WEB_DRAFT_SCHEMA:
            return _undecodable("unknown web draft schema", schema=payload.get(_SCHEMA_KEY))
        raw_draft = payload.get(_DRAFT_KEY)
        if not isinstance(raw_draft, Mapping):
            return _undecodable("web draft has no draft object")
        try:
            draft = without_retired_answers(WizardDraft.model_validate(dict(raw_draft)))
        except PydanticValidationError as exc:
            return _undecodable("web draft does not validate", issues=exc.error_count())
        try:
            step = WizardStep(str(payload.get(_STEP_KEY, WizardStep.OCCASION.value)))
        except ValueError:
            step = WizardStep.OCCASION
        render = payload.get(_RENDER_KEY)
        if render is not None and not isinstance(render, str):
            return _undecodable("web draft render order id is not a string")
        return ok(cls(draft=draft, step=settled_step(step, draft), render_order_id=render))


def settled_step(step: WizardStep, draft: WizardDraft) -> WizardStep:
    """:func:`resolve_step` applied until it stops moving — the bot's ``show_step`` fixpoint."""
    for _ in WizardStep:
        resolved = resolve_step(step, draft)
        if resolved is step:
            return step
        step = resolved
    return step


def _undecodable(message: str, **context: object) -> Result[WebDraftDocument]:
    return err(ValidationError(message, context={"reason": "undecodable", **context}))
