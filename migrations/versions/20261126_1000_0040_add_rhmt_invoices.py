"""Record every Rahmat invoice behind an intent, so a lost callback can be asked about.

Revision ID: 0040
Revises: 0030
Create Date: 2026-11-26

One new table, ``rhmt_invoices``, and no other change of any kind
(``WEB_AND_MINI_APP_BUILD_PLAN §4.0 F5``).

**Why 0040 after 0030.** Revisions on ``feat/web-app`` are numbered from 0040 upward and chain
from 0030, the production head (``WEB_AND_MINI_APP_BUILD_PLAN §8``, F8), so no id here can
collide with ``cover`` (0031–0032) or the parked branches. The gap is deliberate; Alembic
orders by ``down_revision``, never by the number, and ``tests/test_db/test_migrations.py``
asserts one head, not contiguity.

**What it is for.** Until now the invoice uuid ``POST /payment/invoice`` returned was logged
and dropped, which left exactly one way to learn that a customer had paid: the callback. A
callback that never arrived — the gateway down, the edge misrouted, a signature scheme set
wrong — meant money taken and nothing credited, with no record of which Multicard invoice to
ask ``GET /payment/invoice/{uuid}`` about.

**A table, not a column on ``payment_intents``.** A re-pressed pay button reuses the intent
(a redirect rail never bumps the idempotency key's seq) and mints ANOTHER invoice, while the
earlier link stays in the chat, payable until the intent's ``valid_until``. A column would
hold only the latest uuid and leave every earlier link unaskable. One row per invoice; the
model (``bayram.db.models.rhmt_invoice``) says what each column is for.

**No backfill.** An intent opened before this revision has no recorded invoice and the poll
never sees it — the behaviour that shipped before. Its callback path is untouched.

**The downgrade drops the table**, and with it the uuids of invoices still open at that
moment; the callback still settles them, and the poll that needed them is gone with them.
Turn ``BAYRAM_RHMT_POLL_ENABLED`` off first.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0040"
down_revision: str | None = "0030"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "rhmt_invoices"

#: A literal width rather than the model's constant: **no migration in this project imports
#: application code** (``test_no_migration_imports_application_code``).
_RHMT_UUID_LENGTH = 64

#: ``(column, unique)``, created through ``batch_op.f()`` so they take the templated names
#: ``create_all`` derives from the model's ``index=True`` —
#: ``test_the_migrated_indexes_match_the_model_metadata`` compares index NAMES.
_INDEXES: tuple[tuple[str, bool], ...] = (
    ("intent_id", False),
    ("closed_at", False),
    ("created_at", False),
)


def upgrade() -> None:
    op.create_table(
        _TABLE,
        sa.Column("rhmt_uuid", sa.String(length=_RHMT_UUID_LENGTH), nullable=False),
        sa.Column("intent_id", sa.Uuid(), nullable=False),
        # Plain timezone-aware DateTime, never UtcDateTime — see the note on application code.
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("success_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["intent_id"],
            ["payment_intents.id"],
            name=op.f("fk_rhmt_invoices_intent_id_payment_intents"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("rhmt_uuid", name=op.f("pk_rhmt_invoices")),
    )

    # SQLite cannot ALTER an existing table to add an index without a rebuild, so every index
    # in this project is created inside batch_alter_table (render_as_batch=True).
    with op.batch_alter_table(_TABLE, schema=None) as batch_op:
        for column, unique in _INDEXES:
            batch_op.create_index(batch_op.f(f"ix_{_TABLE}_{column}"), [column], unique=unique)


def downgrade() -> None:
    with op.batch_alter_table(_TABLE, schema=None) as batch_op:
        for column, _ in reversed(_INDEXES):
            batch_op.drop_index(batch_op.f(f"ix_{_TABLE}_{column}"))

    op.drop_table(_TABLE)
