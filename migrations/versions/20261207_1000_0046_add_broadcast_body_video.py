"""Let a broadcast body carry a video: the object-store key and Telegram's cached handle.

Revision ID: 0046
Revises: 0045
Create Date: 2026-12-07

BROADCAST_SPEC §2.4. A body's attachment was an image only; a campaign may now send an
``.mp4`` through ``sendVideo`` instead. The video is stored exactly the way the image is — a
key into our object store, plus the ``file_id`` Telegram answers the first upload with — as
two NULLABLE columns on ``broadcast_bodies``:

* ``video_storage_key`` — the operator's ``.mp4``, ``media_storage_key``'s width;
* ``video_file_id`` — written by the worker after the first send, ``media_file_id``'s width.

Three CHECKs mirror the image pair's: a video body is a caption (≤ 1 024 characters), a cached
id needs its stored original, and a body carries an image OR a video, never both. Every
existing row has NULL video columns, so each CHECK holds for every row already there and no
``UPDATE`` runs.

**The downgrade drops them.** A campaign composed with a video then reads as text-only; finish
or cancel any video campaign first.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0046"
down_revision: str | None = "0045"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

#: Literals, not ``bayram.db.models.broadcast_body``'s constants: no migration imports
#: application code.
_STORAGE_KEY_LENGTH = 512
_FILE_ID_LENGTH = 128
_CAPTION_LENGTH = 1024


def upgrade() -> None:
    with op.batch_alter_table("broadcast_bodies", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("video_storage_key", sa.String(length=_STORAGE_KEY_LENGTH), nullable=True)
        )
        batch_op.add_column(
            sa.Column("video_file_id", sa.String(length=_FILE_ID_LENGTH), nullable=True)
        )
        batch_op.create_check_constraint(
            batch_op.f("ck_broadcast_bodies_video_caption_length"),
            f"video_storage_key IS NULL OR length(text) <= {_CAPTION_LENGTH}",
        )
        batch_op.create_check_constraint(
            batch_op.f("ck_broadcast_bodies_video_pair"),
            "video_file_id IS NULL OR video_storage_key IS NOT NULL",
        )
        batch_op.create_check_constraint(
            batch_op.f("ck_broadcast_bodies_one_attachment"),
            "media_storage_key IS NULL OR video_storage_key IS NULL",
        )


def downgrade() -> None:
    with op.batch_alter_table("broadcast_bodies", schema=None) as batch_op:
        batch_op.drop_constraint(batch_op.f("ck_broadcast_bodies_one_attachment"), type_="check")
        batch_op.drop_constraint(batch_op.f("ck_broadcast_bodies_video_pair"), type_="check")
        batch_op.drop_constraint(
            batch_op.f("ck_broadcast_bodies_video_caption_length"), type_="check"
        )
        batch_op.drop_column("video_file_id")
        batch_op.drop_column("video_storage_key")
