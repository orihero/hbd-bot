"""``name_video_budgets`` — the free daily name-video cap, one row per owner
(NEW_YEAR_NAME_VIDEO_SPEC §3.1).

The shape and the reasons of ``newyear_card_budgets`` (revision 0048): one row per owner,
rolled over in place by the claim's ``CASE`` over the stored day, charge-first. **Not erased by
``/forget``** (an abuse control, not a record about a person); rows older than two days are
deleted by the retention pass.
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from bayram.db.base import Base, TimestampMixin
from bayram.db.models.newyear_card import OWNER_KEY_LENGTH

__all__ = ["NameVideoBudgetRow"]


class NameVideoBudgetRow(TimestampMixin, Base):
    """How many name videos one owner has started today, and which day that is."""

    __tablename__ = "name_video_budgets"
    __table_args__ = (sa.CheckConstraint("used >= 0", name="used_not_negative"),)

    owner_key: Mapped[str] = mapped_column(sa.String(OWNER_KEY_LENGTH), primary_key=True)
    #: Whole UTC days since the epoch (``bayram.lyric_budget.day_index_for``).
    day_index: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    used: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0)
