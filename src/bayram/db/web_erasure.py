"""The web surface's ``/forget`` arms, built once for every process that erases.

WEB_AND_MINI_APP_BUILD_PLAN §4.4. ``bayram.app.erasure.forget_account`` runs these after the
profile, credit and ticket arms, in this order: drafts (a recipient's name), sessions (signs
the customer out everywhere), share links (the public page dies with them). Each deletes by
``telegram_user_id``, is idempotent, and never raises.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bayram.db.share_links import ShareLinkEraser
from bayram.db.web_drafts import WebDraftEraser
from bayram.db.web_sessions import WebSessionEraser

__all__ = ["web_erasure_arms"]


def web_erasure_arms(
    session_factory: async_sessionmaker[AsyncSession] | None,
) -> tuple[WebDraftEraser | WebSessionEraser | ShareLinkEraser, ...]:
    """The three arms over ``session_factory``; ``()`` on a deployment with no database."""
    if session_factory is None:
        return ()
    return (
        WebDraftEraser(session_factory),
        WebSessionEraser(session_factory),
        ShareLinkEraser(session_factory),
    )
