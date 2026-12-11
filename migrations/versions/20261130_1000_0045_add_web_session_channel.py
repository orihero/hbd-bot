"""Mark which surface opened each customer session: the website's cookie or the Mini App's bearer.

Revision ID: 0045
Revises: 0044
Create Date: 2026-11-30

WEB_AND_MINI_APP_BUILD_PLAN §4.4 and §11 (M2: Mini App identity = ``initData``). The Mini App's
short-lived bearer sessions live in ``web_sessions`` too, so sign-out and ``/forget`` revoke
them through the code that already revokes the website's. One column:

* ``web_sessions.channel`` — ``web`` | ``miniapp``, a NON-NATIVE enum (a ``VARCHAR(32)``, as
  every enum in this schema), NOT NULL with a server default of ``web``. Every existing row
  was opened by the Telegram Login Widget on the website, so the default IS the backfill and
  no ``UPDATE`` runs. A cookie is accepted only for a ``web`` row and a bearer only for a
  ``miniapp`` row, so a token can never cross from one transport to the other.

**The downgrade drops it.** A Mini App bearer row then reads as a website session; it is short
lived (an hour), so turn the Mini App off and wait that long first.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0045"
down_revision: str | None = "0044"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

#: A literal, not ``bayram.db.base.ENUM_LENGTH``: no migration imports application code.
_ENUM_LENGTH = 32
_CHANNEL_DEFAULT = "web"


def upgrade() -> None:
    with op.batch_alter_table("web_sessions", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                "channel",
                sa.String(length=_ENUM_LENGTH),
                nullable=False,
                server_default=_CHANNEL_DEFAULT,
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("web_sessions", schema=None) as batch_op:
        batch_op.drop_column("channel")
