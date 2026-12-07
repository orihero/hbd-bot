"""``web_sessions`` — one row per signed-in web browser. ``admin_sessions``' shape, for customers.

WEB_AND_MINI_APP_BUILD_PLAN §4.4 (SHOULD, needed by M1), revision 0043.

A table rather than a stateless cookie because sign-out and ``/forget`` must REVOKE: a signed
cookie stays valid until it expires whatever the server thinks. Everything
:mod:`bayram.db.models.admin_session` argues carries over unchanged — the raw token is never
stored (``token_sha256`` only), liveness is decided in SQL, ``expires_at`` is the absolute cap
the purge sweeps, ``revoked_at`` is the early kill, and the IP columns are recorded, never
enforced. The step-up columns are not copied: a customer session has no privileged actions.

Mini App identity is ``initData`` (WEB_AND_MINI_APP_PLAN §0). Its short-lived bearer sessions
live HERE too, marked ``channel = miniapp`` (revision 0045), rather than as stateless HMAC tokens:
a row is revoked by sign-out and erased by ``/forget`` through the same code as the website's,
with no second revocation list in Redis. ``channel`` also scopes the transport: the cookie
reader accepts only ``web`` rows and the bearer reader only ``miniapp`` rows.

``/forget`` DELETES the account's sessions (``bayram.db.web_sessions``), which both signs the
customer out everywhere and removes the IP addresses and user agents recorded against them.
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from bayram.contracts import SaleChannel
from bayram.db.base import SHA256_LENGTH, Base, UtcDateTime, enum_type
from bayram.db.models.admin_session import CSRF_TOKEN_LENGTH, IP_LENGTH, USER_AGENT_LENGTH

__all__ = ["WebSessionRow"]


class WebSessionRow(Base):
    """A live (or once-live) customer web session."""

    __tablename__ = "web_sessions"

    id: Mapped[UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid4)
    #: The Telegram account the login widget proved. Not a foreign key to ``users``: a session
    #: must be revocable and erasable on the id alone, whatever the account row looks like.
    telegram_user_id: Mapped[int] = mapped_column(sa.BigInteger, nullable=False, index=True)
    #: ``sha256(token)``. The raw token exists only in the customer's cookie jar.
    token_sha256: Mapped[str] = mapped_column(
        sa.String(SHA256_LENGTH), nullable=False, unique=True, index=True
    )
    csrf_token: Mapped[str] = mapped_column(sa.String(CSRF_TOKEN_LENGTH), nullable=False)

    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    #: Absolute cap. Indexed because the purge scans exactly this column.
    expires_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, index=True)
    revoked_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)

    created_ip: Mapped[str | None] = mapped_column(sa.String(IP_LENGTH), nullable=True)
    last_ip: Mapped[str | None] = mapped_column(sa.String(IP_LENGTH), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(sa.String(USER_AGENT_LENGTH), nullable=True)
    #: The surface that opened it (revision 0045): ``web`` (the Login Widget's cookie) or
    #: ``miniapp`` (an ``initData`` bearer). Never ``bot``. Server default ``web``: every row
    #: before the column was the website's.
    channel: Mapped[SaleChannel] = mapped_column(
        enum_type(SaleChannel),
        nullable=False,
        default=SaleChannel.WEB,
        server_default=SaleChannel.WEB.value,
    )
