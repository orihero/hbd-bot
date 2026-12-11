"""``newyear_card_budgets`` — the free daily card cap, one row per owner (NEW_YEAR_CARDS_SPEC
§2.10, §3.1).

Shaped like ``lyric_budgets`` (revision 0013) and for the same reasons: one row per owner
rather than per owner per day, rolled over in place by the claim's ``CASE`` over the stored
``day_index`` (``bayram.db.newyear_cards.SqlCardBudget``), charge-first so ``used`` may exceed
the limit.

**Keyed by ``owner_key``, not by a Telegram id**, so the one counter is shared by the bot, the
signed-in website and the Mini App, and a future non-Telegram owner (§9 Q3) needs no new
table.

**Not erased by ``/forget``**, following ``lyric_budgets``: it holds an owner key, a day
number and a count — an abuse control, not a record about a person — and deleting it would
make ``/forget`` a repeatable cap reset. The retention pass deletes rows whose ``day_index``
is more than two days old, so a forgotten account's row is gone within three days anyway.
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from bayram.db.base import Base, TimestampMixin
from bayram.db.models.newyear_card import OWNER_KEY_LENGTH

__all__ = ["NewYearCardBudgetRow"]


class NewYearCardBudgetRow(TimestampMixin, Base):
    """How many cards one owner has rendered today, and which day that is."""

    __tablename__ = "newyear_card_budgets"
    __table_args__ = (sa.CheckConstraint("used >= 0", name="used_not_negative"),)

    owner_key: Mapped[str] = mapped_column(sa.String(OWNER_KEY_LENGTH), primary_key=True)
    #: Whole UTC days since the epoch (``bayram.lyric_budget.day_index_for``).
    day_index: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    #: Renders charged against ``day_index``. May exceed the limit (charge-first).
    used: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0)
