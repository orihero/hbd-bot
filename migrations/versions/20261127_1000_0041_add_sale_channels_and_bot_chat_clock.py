"""Record which surface sold each order and intent, and which accounts really have a bot chat.

Revision ID: 0041
Revises: 0040
Create Date: 2026-11-27

WEB_AND_MINI_APP_BUILD_PLAN §4.4 (R4, MUST). Four columns, no table:

* ``orders.channel`` and ``payment_intents.channel`` — ``bot`` | ``miniapp`` | ``web``, a
  NON-NATIVE enum (a ``VARCHAR(32)``, as every enum in this schema), NOT NULL with a server
  default of ``bot``. Every existing row was the bot's, so the default IS the backfill and no
  ``UPDATE`` runs.
* ``orders.attribution_id`` — a foreign key to ``channel_attributions.id``, ``ON DELETE SET
  NULL``: pruning an attribution must not take the order's history with it. Indexed, because
  Postgres does not index a foreign key's referencing side and the ``SET NULL`` would
  otherwise scan ``orders`` for every attribution deleted.
* ``users.bot_chat_started_at`` — when the account first really talked to the bot, so a
  broadcast can leave web-only accounts out. Backfilled from ``created_at``: every row that
  exists was written by a bot-side path. ``NULL`` will mean exactly "web-only".

**``payment_intents.rhmt_uuid`` is NOT added**, though §4.4 lists it. Revision 0040
(``rhmt_invoices``, F5) already records every Rahmat invoice uuid behind an intent, one row
per invoice; a column would hold only the latest and duplicate that table's job.

**The downgrade drops all four.** Rows a web or Mini App sale wrote then read as nothing at
all; turn the web surface off first.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0041"
down_revision: str | None = "0040"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

#: A literal, not ``bayram.db.base.ENUM_LENGTH``: no migration imports application code.
_ENUM_LENGTH = 32
#: The three values, spelled once. A non-native enum is a VARCHAR plus, on SQLAlchemy's side,
#: a CHECK constraint we do NOT create — matching every other enum column in this schema.
_CHANNEL_DEFAULT = "bot"


def _channel_column() -> sa.Column[str]:
    return sa.Column(
        "channel",
        sa.String(length=_ENUM_LENGTH),
        nullable=False,
        server_default=_CHANNEL_DEFAULT,
    )


def upgrade() -> None:
    with op.batch_alter_table("orders", schema=None) as batch_op:
        batch_op.add_column(_channel_column())
        batch_op.add_column(sa.Column("attribution_id", sa.Uuid(), nullable=True))
        batch_op.create_foreign_key(
            batch_op.f("fk_orders_attribution_id_channel_attributions"),
            "channel_attributions",
            ["attribution_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index(batch_op.f("ix_orders_attribution_id"), ["attribution_id"])

    with op.batch_alter_table("payment_intents", schema=None) as batch_op:
        batch_op.add_column(_channel_column())

    with op.batch_alter_table("users", schema=None) as batch_op:
        # Plain timezone-aware DateTime, never UtcDateTime — no application imports here.
        batch_op.add_column(
            sa.Column("bot_chat_started_at", sa.DateTime(timezone=True), nullable=True)
        )
    op.execute(sa.text("UPDATE users SET bot_chat_started_at = created_at"))


def downgrade() -> None:
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.drop_column("bot_chat_started_at")

    with op.batch_alter_table("payment_intents", schema=None) as batch_op:
        batch_op.drop_column("channel")

    with op.batch_alter_table("orders", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_orders_attribution_id"))
        batch_op.drop_constraint(
            batch_op.f("fk_orders_attribution_id_channel_attributions"), type_="foreignkey"
        )
        batch_op.drop_column("attribution_id")
        batch_op.drop_column("channel")
