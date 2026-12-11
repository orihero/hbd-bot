"""The web and Mini App :class:`~bayram.app.drafts.store.WebDraftStore`, over ``web_drafts``.

WEB_AND_MINI_APP_BUILD_PLAN §4.2 item 3 (the ``DraftStore`` port) and §4.4 (``web_drafts``).
When a web payment settles, the worker reads the draft that payment was for, proves it is still
the one paid for, and parks it on the order it queued. This is that read and that park for a
draft held in Postgres rather than the bot's FSM.

**Why here and not in ``bayram.db``.** The store decodes the payload into a
:class:`~bayram.app.drafts.model.WizardDraft`, which is application vocabulary, and ``bayram.db``
does not import ``bayram.app``. So the store is written against :class:`WebDraftRecords`, a
two-method port that ``bayram.db.web_drafts.SqlWebDrafts`` satisfies structurally, and the
composition root hands it the SQL store.

**The park is a compare-and-set on the row's version**, which is stronger than the bot's: the
FSM gives no transaction across a read and a write, but ``web_drafts.version`` does. A park that
loses the race to a tab writing the draft at the same instant re-reads once; a draft that moved
off the Confirm step, or onto another order, is left alone.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Final, Protocol, TypeVar
from uuid import UUID

from bayram.app.drafts.store import ParkedDraft
from bayram.app.drafts.web_document import WebDraftDocument
from bayram.contracts import Err, Result, SaleChannel
from bayram.logging import get_logger

__all__ = ["SqlBackedWebDraftStore", "StoredWebDraft", "WebDraftRecords"]

_LOG: Final = get_logger(__name__)

#: How many times a park re-reads after losing a version race before it gives up.
_PARK_ATTEMPTS: Final[int] = 2

_WEB_CHANNELS: Final[frozenset[SaleChannel]] = frozenset({SaleChannel.WEB, SaleChannel.MINIAPP})


class StoredWebDraft(Protocol):
    """One read of a ``web_drafts`` row. ``bayram.db.web_drafts.WebDraft`` is one."""

    @property
    def payload(self) -> Mapping[str, Any]: ...

    @property
    def version(self) -> int: ...


#: The row type a records implementation reads back (``bayram.db.web_drafts.WebDraft``).
_RowT = TypeVar("_RowT", bound=StoredWebDraft)


class WebDraftRecords(Protocol[_RowT]):
    """The two account-scoped operations the store needs. ``SqlWebDrafts`` provides both."""

    async def get_for_account(
        self, draft_id: UUID, telegram_user_id: int
    ) -> Result[_RowT | None]: ...

    async def save_for_account(
        self,
        draft_id: UUID,
        telegram_user_id: int,
        *,
        expected_version: int,
        payload: Mapping[str, Any],
    ) -> Result[int | None]: ...


class SqlBackedWebDraftStore:
    """One buyer's web draft, bound to its row id and owner when it is built."""

    __slots__ = ("_channel", "_draft_id", "_records", "_telegram_user_id")

    def __init__(
        self,
        records: WebDraftRecords[Any],
        *,
        draft_id: UUID,
        telegram_user_id: int,
        channel: SaleChannel = SaleChannel.WEB,
    ) -> None:
        if channel not in _WEB_CHANNELS:
            raise ValueError(f"a web draft store serves the web or the Mini App, not {channel}")
        self._records = records
        self._draft_id = draft_id
        self._telegram_user_id = telegram_user_id
        self._channel = channel

    @property
    def channel(self) -> SaleChannel:
        return self._channel

    @property
    def draft_id(self) -> str:
        return str(self._draft_id)

    async def _load(self) -> tuple[WebDraftDocument, int] | None:
        """The decoded document and its version, ``None`` when absent. Raises on a store fault."""
        read = await self._records.get_for_account(self._draft_id, self._telegram_user_id)
        if isinstance(read, Err):
            raise read.error
        row = read.value
        if row is None:
            return None
        decoded = WebDraftDocument.from_payload(row.payload)
        if isinstance(decoded, Err):
            _LOG.warning(
                "a web draft could not be decoded; treating it as no draft",
                extra={"draft_id": self.draft_id, **decoded.error.to_log_dict()},
            )
            return None
        return decoded.value, row.version

    async def read(self) -> ParkedDraft:
        """The draft as it is parked now. Raises on a storage fault, as the port allows."""
        loaded = await self._load()
        if loaded is None:
            return ParkedDraft(draft=None, is_render_in_flight=False, is_awaiting_render=False)
        document, _ = loaded
        return ParkedDraft(
            draft=document.draft,
            is_render_in_flight=document.render_order_id is not None,
            is_awaiting_render=document.is_awaiting_render,
            in_flight_order_id=document.render_order_id,
        )

    async def park(self, *, order_id: str, progress_message_id: int) -> None:
        """Leave the draft waiting on ``order_id``. Never raises (the render is already queued).

        ``progress_message_id`` is the bot's progress frame; a web draft has none and ignores it.
        """
        try:
            for _ in range(_PARK_ATTEMPTS):
                loaded = await self._load()
                if loaded is None:
                    return
                document, version = loaded
                if document.render_order_id not in (None, order_id):
                    _LOG.info(
                        "the web draft moved onto another order while the render was queued",
                        extra={"draft_id": self.draft_id, "order_id": order_id},
                    )
                    return
                if document.render_order_id is None and not document.is_awaiting_render:
                    _LOG.info(
                        "the web draft left the confirm step while the render was queued",
                        extra={"draft_id": self.draft_id, "order_id": order_id},
                    )
                    return
                saved = await self._records.save_for_account(
                    self._draft_id,
                    self._telegram_user_id,
                    expected_version=version,
                    payload=document.parked_on(order_id).to_payload(),
                )
                if isinstance(saved, Err):
                    _LOG.warning(
                        "could not park the web draft on its render; the render is queued",
                        extra={"draft_id": self.draft_id, **saved.error.to_log_dict()},
                    )
                    return
                if saved.value is not None:
                    return
            _LOG.warning(
                "the web draft kept changing while the render was parked; left as it is",
                extra={"draft_id": self.draft_id, "order_id": order_id},
            )
        except Exception as exc:
            _LOG.warning(
                "could not park the web draft on its render; the render is queued regardless",
                extra={"draft_id": self.draft_id, "order_id": order_id, "detail": repr(exc)},
            )
