"""The one UUID5 that names a render, and the fingerprint it is taken over.

Moved here from ``bayram.bot.order_id`` (WEB_AND_MINI_APP_BUILD_PLAN §4.1, R1 item 2), which
is now a re-export shim: the same three objects, so a bot import and an application-layer
import can never mint two different ids for one draft.

**It has several producers, in different processes.** The Confirm press (bot, and later the
web API) mints it; when a redirect payment settles, ``runtime.render_resume`` recomputes it
from the parked draft and starts the render the customer already paid for, and to do that it
must arrive at the same id that was recorded on the payment intent when the link was built
(``DECISIONS.md D17``). Two spellings of this UUID5 would be two order ids for one draft: the
customer's own press and the settlement's resume would then both succeed, and each would
render, deliver and bill a song.

A leaf module — ``json``, ``uuid5`` and ``WizardDraft`` — so any process can import it without
a dispatcher or a container coming along.

**Never change ``WizardDraft``'s serialized fields** to carry something new: the fingerprint
hashes the whole draft, so any field change moves every order id, including those already
recorded on open payment intents. Keep new data outside the model.
"""

from __future__ import annotations

import json
from typing import Final
from uuid import UUID, uuid5

from bayram.app.drafts.model import WizardDraft
from bayram.app.ordering.gates import DraftReady, check_draft

__all__ = ["ORDER_NAMESPACE", "order_fingerprint", "order_id_for", "resumable_order_id"]

#: Namespace for :func:`order_id_for`. An arbitrary constant whose only requirement is
#: that it never changes: a new namespace would mint a second id for a draft that has
#: already been queued under the old one, which is precisely the collision this exists to
#: cause. Not a secret and not a key — a UUID5 namespace is public by construction.
#:
#: It is also what makes the BOT and the WORKER agree. A namespace changed in one process
#: and not the other would put a settlement's resume and the customer's own press on two
#: different ids, and both would render.
ORDER_NAMESPACE: Final[UUID] = UUID("aa9941d0-85de-4c03-9e82-059b15b28fb7")


def order_fingerprint(telegram_user_id: int, draft: WizardDraft) -> str:
    """A canonical string standing for "this person's answers, exactly as they are now".

    Sorted keys and no whitespace, so two dumps of one draft are byte-identical; the whole
    draft rather than a chosen subset, so a field added to ``WizardDraft`` cannot silently
    stop distinguishing two orders that differ only by it.

    The "whole draft" property is what lets ``runtime.render_resume`` use a single equality
    check to decide whether the draft it found parked is still the draft that was paid for:
    the fingerprint covers the approved lyric and every answer, so an edit of any kind moves
    the id.
    """
    return json.dumps(
        {"telegram_user_id": telegram_user_id, "draft": draft.model_dump(mode="json")},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def order_id_for(telegram_user_id: int, draft: WizardDraft) -> UUID:
    """The id this draft always gets, so a second submission of it is a duplicate.

    ``uuid4()`` made every tap a new order, which is why two taps bought two songs: nothing
    downstream could tell them apart. A UUID5 over the fingerprint pushes the decision to
    the one place equipped to make it — the submitter derives the ARQ job id from the order
    id, and ARQ declines an id it is already running. Changing one answer and confirming
    again is a genuinely different draft and therefore a genuinely different order.

    The fingerprint carries ``WizardDraft.session_id``, so "the same draft" means the same
    RUN through the wizard and not the same answers for all time: a customer who wants a
    second copy of a song starts a new run and gets a new id.

    **Determinism is load-bearing ACROSS PROCESSES.** The bot records this id on the payment
    intent when it hands a customer a payment link, and the worker recomputes it from the
    parked draft when the payment settles. If the two agree, the draft has not moved and the
    render may start; if they disagree, the customer edited something after paying and the
    resume declines. A racing Confirm press computes this same value, so the ``orders``
    primary key, the ARQ job id and ``credits.charge``'s already-paid probe all collide on
    it and only one song is made.
    """
    return uuid5(ORDER_NAMESPACE, order_fingerprint(telegram_user_id, draft))


def resumable_order_id(telegram_user_id: int, draft: WizardDraft) -> UUID | None:
    """The render this draft would produce, or ``None`` if Confirm would refuse to start one.

    The two refusals are :func:`~bayram.app.ordering.gates.check_draft`'s — the same two the
    Confirm press applies, in its order — and that is the point: a payment must never record
    a render that Confirm would itself have refused, because the settlement that reads this
    marker back runs in a process with no screen to refuse ON. The lyric half is the critical
    one: the pipeline writes its own words for a draft that carries none, and a resume that
    skipped the check would deliver a song whose words nobody read.

    ``None`` is ordinary: a customer can buy a song with an unfinished draft on screen, and
    the settlement then announces the payment and leaves them a button.
    """
    if not isinstance(check_draft(draft), DraftReady):
        return None
    return order_id_for(telegram_user_id, draft)
