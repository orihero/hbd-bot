"""Where a settled payment finds the draft it was paid for: the ``DraftStore`` port.

WEB_AND_MINI_APP_BUILD_PLAN §4.2 (R2 item 3). When a redirect payment settles, the worker
starts the render the customer paid for (``DECISIONS.md D17``). To do that it must read the
draft that is parked *now*, prove it is still the one that was paid for, and — once the render
is queued — leave the draft waiting on it. Those three operations are this port.

Two implementations, one per surface:

* **The bot** keeps its draft in the aiogram FSM (Redis), on the chat's storage key.
  ``bayram.runtime.render_resume.FsmDraftStore`` is that implementation, and it is exactly the
  read-and-park the settlement did before this port existed.
* **The web and the Mini App** keep theirs in ``web_drafts`` (R4). :class:`WebDraftStore` is the
  protocol; ``bayram.app.drafts.web_store.SqlBackedWebDraftStore`` implements it (M1). The
  settlement does not build one yet: no payment intent records which web draft it was opened
  for until the web checkout lands, so a web intent is still announced without a render.

Channel-neutral, like the rest of :mod:`bayram.app`: no aiogram, no FastAPI.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from bayram.app.drafts.model import WizardDraft

if TYPE_CHECKING:
    # Type-only: importing ``bayram.app.checkout`` at run time loads the checkout service, and
    # this module must stay as light as the draft value it describes.
    from bayram.app.checkout.return_urls import SaleChannel

__all__ = ["DraftStore", "ParkedDraft", "WebDraftStore"]


@dataclass(frozen=True, slots=True)
class ParkedDraft:
    """What one read of a buyer's draft found. A snapshot; reading it writes nothing.

    The three fields are the three questions the settlement asks, in the order it asks them:

    ``is_render_in_flight``
        A render is already parked on this draft — the customer started it themselves while
        the payment was settling, or an earlier run of the settlement did.
    ``is_awaiting_render``
        The draft is on its last step (the bot's Confirm screen), waiting for the customer to
        start the song. A customer mid-edit somewhere else is NOT resumed: that would take over
        the screen they are on rather than the one they left.
    ``draft``
        The parked answers, or ``None`` when nothing is parked or it cannot be decoded.
    ``in_flight_order_id``
        The order the in-flight render is parked on, when the store knows it. Lets the
        settlement tell "an earlier attempt of THIS settlement already started the song it was
        paid for" apart from "the customer started some render themselves" — the two read the
        same through ``is_render_in_flight`` alone.
    """

    draft: WizardDraft | None
    is_render_in_flight: bool
    is_awaiting_render: bool
    in_flight_order_id: str | None = None


@runtime_checkable
class DraftStore(Protocol):
    """One buyer's parked draft, on one surface. Bound to that buyer when it is built.

    ``read`` may raise on a storage fault; the caller treats any exception as "the draft could
    not be read" and starts no render. ``park`` never raises: by the time it runs the render is
    already queued, and a park that failed leaves a session the customer can still leave.
    """

    @property
    def channel(self) -> SaleChannel:
        """The surface this draft lives on. Descriptive: nothing in the settlement branches on it.

        The settlement's step order (D17) is chosen from the INTENT, by
        ``bayram.runtime.render_resume.sale_channel_of``, before any store is built — the
        store is picked for that channel, not the other way round. A store reports its channel
        so a caller holding one can check it was handed the right kind.
        """
        ...

    async def read(self) -> ParkedDraft:
        """Read the draft as it is parked now."""
        ...

    async def park(self, *, order_id: str, progress_message_id: int) -> None:
        """Leave the draft waiting on ``order_id``, unless it moved since :meth:`read`."""
        ...


@runtime_checkable
class WebDraftStore(DraftStore, Protocol):
    """The web and Mini App draft store (``bayram.app.drafts.web_store.SqlBackedWebDraftStore``).

    Backed by the ``web_drafts`` table (WEB_AND_MINI_APP_BUILD_PLAN §4.4), keyed by a server-
    minted ``draft_id`` that lives OUTSIDE ``WizardDraft``: the order fingerprint hashes every
    field of the draft, so a new field would move every order id. ``channel`` is
    :attr:`SaleChannel.WEB` or :attr:`SaleChannel.MINIAPP`.
    """

    @property
    def draft_id(self) -> str:
        """The ``web_drafts`` row this store is bound to."""
        ...
