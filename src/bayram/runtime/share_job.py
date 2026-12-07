"""The worker job that prepares a Mini App's ``shareMessage``: ``prepare_share_message``.

WEB_AND_MINI_APP_BUILD_PLAN §5 (M2) and §11. The web API holds no bot token, so its
``POST /api/orders/{id}/share/prepared`` enqueues this job through
:class:`bayram.app.sharing.prepared.QueuedSharePreparer` and waits a few seconds for the
answer. The job makes ONE Bot API call — ``savePreparedInlineMessage`` — with the worker's
send-only ``Bot``, and returns the prepared message's id for ``Telegram.WebApp.shareMessage``.

**The message names nobody.** It is an article whose text is the share page's own eyebrow
("A song made just for you", ``web.share.eyebrow``) and the ``/g/`` link, with one URL button
("Play the song", ``web.share.player_label``). The copy is the web catalogue's
(:func:`bayram.i18n.t`), the same strings the share page itself shows. Shareable into private
chats and groups; not into bot chats or channels.

The URL is re-checked here against :data:`bayram.app.sharing.prepared.SHARE_URL`, so a
malformed enqueue cannot make the bot link anywhere else. **It never raises**: every outcome is
the wire dict of :func:`bayram.app.sharing.prepared.encode_prepared`. ``max_tries=1``: the
caller waits seconds, and a retry would answer nobody.
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Any, Final

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InlineQueryResultArticle,
    InputTextMessageContent,
)

from bayram.app.sharing.prepared import (
    PREPARE_SHARE_JOB_NAME,
    PREPARE_SHARE_KEEP_RESULT_S,
    SHARE_URL,
    PreparedShare,
    encode_prepared,
)
from bayram.contracts import Language, Result, err, ok
from bayram.errors import BayramError, ErrorCode
from bayram.i18n import t
from bayram.logging import get_logger

__all__ = [
    "PREPARE_SHARE_JOB_NAME",
    "PREPARE_SHARE_JOB_TIMEOUT_S",
    "PREPARE_SHARE_KEEP_RESULT_S",
    "build_share_article",
    "prepare_share_message",
]

_LOG = get_logger(__name__)

#: One Bot API call, with slack.
PREPARE_SHARE_JOB_TIMEOUT_S: Final[float] = 30.0

_BOT_CTX_KEY: Final[str] = "bot"
# The two ``web.share.*`` keys are written at their ``t(...)`` call sites, not as ``*_KEY``
# constants: they live in the web catalogue (``i18n/locales/*.json``, rendered by ``t``), not
# the bot's ``bot/locales`` catalogue, which ``test_locale_contract`` checks every ``*_KEY``
# constant in ``src/`` against.


def _failure(message: str, *, code: ErrorCode, retryable: bool) -> Result[PreparedShare]:
    return err(BayramError(message, code=code, is_retryable=retryable))


def _language(value: object) -> Language:
    try:
        return Language(str(value))
    except ValueError:
        return Language.UZ_LATN


def build_share_article(share_url: str, language: Language) -> InlineQueryResultArticle:
    """The prepared message: the share page's eyebrow, its link, and a button to it."""
    title = t("web.share.eyebrow", language)
    return InlineQueryResultArticle(
        id=uuid.uuid4().hex,
        title=title,
        description=share_url,
        input_message_content=InputTextMessageContent(message_text=f"🎵 {title}\n{share_url}"),
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text=t("web.share.player_label", language), url=share_url)]
            ]
        ),
    )


async def prepare_share_message(
    ctx: Mapping[str, Any], telegram_user_id: object, share_url: object, language: object
) -> dict[str, Any]:
    """Prepare one inline message ``telegram_user_id`` may share. Never raises."""
    bot = ctx.get(_BOT_CTX_KEY)
    if not isinstance(bot, Bot):
        _LOG.error(
            "the share preparation job has no bot", extra={"event": "worker.share_prep.unwired"}
        )
        return encode_prepared(
            _failure("the worker has no bot", code=ErrorCode.CONFIG_INVALID, retryable=True)
        )
    if (
        isinstance(telegram_user_id, bool)
        or not isinstance(telegram_user_id, int)
        or telegram_user_id <= 0
        or not isinstance(share_url, str)
        or SHARE_URL.fullmatch(share_url) is None
    ):
        _LOG.error(
            "the share preparation job got arguments it must not act on",
            extra={"event": "worker.share_prep.bad_arguments"},
        )
        return encode_prepared(
            _failure(
                "the share arguments are malformed", code=ErrorCode.INVALID_INPUT, retryable=False
            )
        )
    try:
        prepared = await bot.save_prepared_inline_message(
            user_id=telegram_user_id,
            result=build_share_article(share_url, _language(language)),
            allow_user_chats=True,
            allow_group_chats=True,
            allow_bot_chats=False,
            allow_channel_chats=False,
        )
    except TelegramAPIError as exc:
        _LOG.warning(
            "Telegram refused to prepare the share message",
            extra={"event": "worker.share_prep.refused", "detail": type(exc).__name__},
        )
        return encode_prepared(
            _failure(
                "Telegram refused to prepare the message",
                code=ErrorCode.DELIVERY_FAILED,
                retryable=True,
            )
        )
    except Exception as exc:  # the network, a timeout: the job must never raise
        _LOG.warning(
            "the share message could not be prepared",
            extra={"event": "worker.share_prep.failed", "detail": type(exc).__name__},
        )
        return encode_prepared(
            _failure(
                "the share message could not be prepared",
                code=ErrorCode.UPSTREAM_TIMEOUT,
                retryable=True,
            )
        )
    expires = prepared.expiration_date
    if isinstance(expires, datetime):
        expires_at = expires if expires.tzinfo is not None else expires.replace(tzinfo=UTC)
    elif isinstance(expires, timedelta):
        expires_at = datetime.now(tz=UTC) + expires
    else:
        expires_at = datetime.fromtimestamp(int(expires), tz=UTC)
    _LOG.info("a share message was prepared", extra={"event": "worker.share_prep.prepared"})
    return encode_prepared(ok(PreparedShare(prepared.id, expires_at)))


if prepare_share_message.__name__ != PREPARE_SHARE_JOB_NAME:  # pragma: no cover - import guard
    raise RuntimeError("prepare_share_message must be registered under PREPARE_SHARE_JOB_NAME")
