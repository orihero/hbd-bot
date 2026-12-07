"""Record which web draft a payment intent was opened for.

Revision ID: 0044
Revises: 0043
Create Date: 2026-11-28

WEB_AND_MINI_APP_BUILD_PLAN §4.2 item 3 and §4.4. When a web or Mini App payment settles, the
worker renders the song into the buyer's library from the draft the payment was made for. A
bot intent finds its draft in the chat's FSM entry; a web intent has no chat, so it must name
its ``web_drafts`` row. One column:

* ``payment_intents.web_draft_id`` — a nullable foreign key to ``web_drafts.id``, ``ON DELETE
  SET NULL``: the draft purge (and ``/forget``) must not take a payment's history with it, and
  a settlement that finds the column NULL simply starts no render (``no_storage``), which is
  exactly what it does for a draft that has gone. Written once by the intent's insert; NULL
  for every bot intent and every intent opened before this revision. Indexed, because
  Postgres does not index a foreign key's referencing side and the ``SET NULL`` would
  otherwise scan ``payment_intents`` for every draft the purge deletes.

**The downgrade drops it.** A web intent that settles afterwards renders nothing; turn the web
surface off first.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0044"
down_revision: str | None = "0043"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("payment_intents", schema=None) as batch_op:
        batch_op.add_column(sa.Column("web_draft_id", sa.Uuid(), nullable=True))
        batch_op.create_foreign_key(
            batch_op.f("fk_payment_intents_web_draft_id_web_drafts"),
            "web_drafts",
            ["web_draft_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index(batch_op.f("ix_payment_intents_web_draft_id"), ["web_draft_id"])


def downgrade() -> None:
    with op.batch_alter_table("payment_intents", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_payment_intents_web_draft_id"))
        batch_op.drop_constraint(
            batch_op.f("fk_payment_intents_web_draft_id_web_drafts"), type_="foreignkey"
        )
        batch_op.drop_column("web_draft_id")
