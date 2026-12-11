"""What the database knows about the orders whose working directories are on disk.

The workspace sweep (:mod:`bayram.runtime.workspace_sweep`, ``WEB_AND_MINI_APP_BUILD_PLAN
§4.0 F7``) walks ``var/workspace/{order_id}`` and has to decide, per directory, whether the
order behind it is finished and whether every file the customer was delivered has a copy in
the archive. Both questions are answered from two tables — ``orders`` for the state and the
instant it last moved, ``assets`` for the files the order owns and the archive keys they were
written under — and this module is the one place those two reads are spelled.

It is READ-ONLY on purpose. The sweep deletes directories, never rows: an order row is the tax
record (SoW DAT-3) and an asset row is the retention clock's own record of what was delivered,
and both outlive the working copy by design. A sweep that held a write transaction while it
walked a filesystem would also be holding a lock across I/O it does not control.

The reads are batched by the caller: one ``IN`` list per chunk of directory names, so a host
with ten thousand workspaces costs a handful of indexed primary-key reads per run, not ten
thousand round trips.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import PurePosixPath
from typing import Final
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bayram.contracts import OrderState
from bayram.db.models.asset import AssetRow
from bayram.db.models.order import OrderRow
from bayram.storage import archive_key

__all__ = [
    "ArchivedFile",
    "WorkspaceOrder",
    "SqlWorkspaceLedger",
    "WORKSPACE_LOOKUP_CHUNK",
]

#: How many order ids go into one ``IN`` list. Postgres has no practical ceiling this low,
#: but SQLite's default bound-parameter limit is 999 and the unit suite runs on SQLite.
WORKSPACE_LOOKUP_CHUNK: Final[int] = 500


@dataclass(frozen=True, slots=True)
class ArchivedFile:
    """One delivered file: its name inside the workspace and its key in the archive.

    ``filename`` is the LAST component of ``assets.path`` and nothing more. The stored path is
    absolute and names whatever host wrote it — possibly a container that no longer exists —
    so the sweep never opens it; it joins ``filename`` onto the directory it is actually
    looking at.

    ``storage_key`` is ALWAYS the key :func:`bayram.storage.archive_key` builds from
    ``order_id`` and ``filename``, never the recorded column, because that rebuilt key is the
    one every reader of the archive uses: the replay's
    :func:`bayram.pipeline.assembly.restore_workspace` and the panel's
    ``admin.services.assets.object_key`` both rebuild it rather than trust a stored string.
    Verifying any other key would prove a copy exists somewhere nothing reads. The repository
    has written ``assets.storage_key`` as exactly that string since the column was filled
    (``SqlKitRepository._replace_assets``) and older rows carry ``NULL``, so the two agree on
    every row this codebase wrote; ``is_key_divergent`` marks a row where they do not, and the
    sweep keeps that directory rather than reason about a key nobody can explain — archiving
    under the rebuilt key would leave a copy the 12-month purge (which deletes the recorded
    key) never removes.

    ``mime`` is the row's own content type, so a file the sweep has to re-archive goes back
    with the type it was delivered under (``text/plain; charset=utf-8`` for the lyric sheet,
    which ``mimetypes`` would flatten).
    """

    filename: str
    storage_key: str
    mime: str
    is_key_divergent: bool = False


@dataclass(frozen=True, slots=True)
class WorkspaceOrder:
    """The two facts the sweep needs about one order, plus the files it must not lose."""

    state: OrderState
    #: When the order last changed state. The grace window is counted from here, because a
    #: ``FAILED`` order can still be retried out of ``FAILED`` and a ``DELIVERED`` one can
    #: still be replayed by a late job — both of which bump this column.
    updated_at: datetime
    files: tuple[ArchivedFile, ...]


class SqlWorkspaceLedger:
    """:class:`bayram.runtime.workspace_sweep.WorkspaceLedger` over the real tables."""

    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions

    async def orders(self, order_ids: Sequence[UUID]) -> Mapping[UUID, WorkspaceOrder]:
        """Every order in ``order_ids`` that still exists. An absent key means "no such order".

        Absence is the orphan signal, so it must be absence of the ROW, never a failed read:
        an exception here propagates rather than coming back as an empty mapping, because an
        empty mapping would make every workspace on the host look orphaned.
        """
        found: dict[UUID, WorkspaceOrder] = {}
        for start in range(0, len(order_ids), WORKSPACE_LOOKUP_CHUNK):
            chunk = list(order_ids[start : start + WORKSPACE_LOOKUP_CHUNK])
            async with self._sessions() as session:
                found.update(await _orders_in(session, chunk))
        return found


async def _orders_in(session: AsyncSession, chunk: list[UUID]) -> dict[UUID, WorkspaceOrder]:
    order_rows = (
        await session.execute(
            sa.select(OrderRow.id, OrderRow.state, OrderRow.updated_at).where(
                OrderRow.id.in_(chunk)
            )
        )
    ).all()
    if not order_rows:
        return {}
    asset_rows = (
        await session.execute(
            sa.select(AssetRow.order_id, AssetRow.path, AssetRow.storage_key, AssetRow.mime).where(
                AssetRow.order_id.in_([row_id for row_id, _, _ in order_rows])
            )
        )
    ).all()
    files: dict[UUID, list[ArchivedFile]] = {}
    for order_id, path, stored_key, mime in asset_rows:
        filename = PurePosixPath(path).name
        rebuilt = archive_key(order_id, filename)
        files.setdefault(order_id, []).append(
            ArchivedFile(
                filename=filename,
                storage_key=rebuilt,
                mime=mime,
                is_key_divergent=stored_key is not None and stored_key != rebuilt,
            )
        )
    return {
        order_id: WorkspaceOrder(
            state=state,
            updated_at=updated_at,
            files=tuple(files.get(order_id, ())),
        )
        for order_id, state, updated_at in order_rows
    }
