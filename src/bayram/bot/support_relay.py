"""The support desk's two sends that both doors share: the group card and the relay text.

The bot's support handlers and the worker's support jobs (``bayram.runtime.support_jobs``)
post the same card and render the same relay. These functions used to live in
``bayram.bot.handlers.support``, which made importing the worker load the whole handler
package and its routers. They live here now, outside ``bayram.bot.handlers``
(WEB_AND_MINI_APP_BUILD_PLAN §4.3 item 7), and the handler module re-exports them unchanged.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Final

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError

from bayram.bot.delivery import MAX_MESSAGE_CHARS, order_reference
from bayram.bot.i18n import translate
from bayram.bot.support_card import card_keyboard, render_card
from bayram.bot_chats import BotChatDirectory, SupportGroupTarget
from bayram.config import Settings
from bayram.contracts import is_err
from bayram.logging import get_logger
from bayram.support import RelayAddressee, SupportTicketStore, TicketSnapshot

__all__ = [
    "fit_to_one_message",
    "post_card",
    "relay_text_for",
    "support_group_target",
]

_LOG = get_logger(__name__)

#: The catalogue key the relay is rendered from, named so it is one string and so the locale
#: contract's constant scan (``*_KEY`` holding a dotted literal) enrols it automatically.
_RELAY_KEY: Final[str] = "support.ticket.reply"

#: What a trimmed relay ends with, so a customer can tell a cut answer from a complete one.
_RELAY_ELLIPSIS: Final[str] = "…"


async def support_group_target(directory: BotChatDirectory | None) -> SupportGroupTarget | None:
    """Where ticket cards go right now, or ``None`` when nothing should be posted.

    **One function and not a lookup at each door**, because there are two doors — this module's
    ``_handle_description`` and the worker's ``support_jobs._post_first_card`` — and all three
    of the reasons not to post have to be answered identically by both. ``None`` folds together
    a deployment with no directory wired, a directory that could not be read, and a deployment
    where nobody has selected a group yet, and the folding is the decision: not one of the three
    is a reason to fail a customer's complaint, and a door that told them apart would be a door
    with three branches that all do the same thing.

    **A read failure is a WARNING and not an error, and it is not retried here.** The ticket is
    already written and the customer is already answered by the time this is asked; the worst
    case is a card that has to be posted later by the panel's ``support:card_sync`` button,
    which is the same recovery an outright Telegram refusal gets.

    **It is asked EVERY TIME and the answer is never held.** See
    :meth:`~bayram.bot_chats.BotChatDirectory.selected_support_group`: the feature exists so an
    operator can move the inbox and watch it move, and a cache is precisely a window in which
    the tickets keep arriving in the room they just stopped using.
    """
    if directory is None:
        return None
    found = await directory.selected_support_group()
    if is_err(found):
        _LOG.warning(
            "the selected support group could not be read; no card will be posted",
            extra=found.error.to_log_dict(),
        )
        return None
    return found.value


async def post_card(
    bot: Bot | None,
    store: SupportTicketStore,
    settings: Settings,
    ticket: TicketSnapshot,
    *,
    target: SupportGroupTarget | None,
    now: datetime,
) -> None:
    """Put the ticket in front of staff, once, and never at the cost of the ticket.

    Returns quietly in three ordinary cases, each of which is a configuration or a replay
    rather than a fault: no group selected (``target is None``, which switches off ONLY this
    leg — the row is written, the customer is answered, the panel board is populated), a
    snapshot that already carries a card, and a lost race for the latch.

    **The target is a PARAMETER and not something this function looks up**, which is what lets
    the same sequence serve both doors: the bot resolves it from ``deps.bot_chats`` and the
    worker's card-sync job from its own container, and neither has to hold a session factory
    the other does not have. It is also what keeps the lookup honest about being per-call —
    a function that resolved the target itself would be one refactor away from remembering it.

    **``settings`` stays, and it is no longer the group.** The only thing read from it here is
    ``support_panel_base_url``, the deep link on the card's button. The group and its topic left
    the environment entirely (``SUPPORT_TICKETS_SPEC §3.8``); they are a ``bot_chats`` row an
    operator selected, and there is no fallback to a setting because there is no setting.

    **The order is send → claim → settle**, and the seam's docstring is honest about why the
    claim cannot come first: Telegram issues the ``message_id`` in the response to
    ``sendMessage``, so there is nothing to write before the call. What the latch still buys is
    that exactly one racing sender's id is recorded, which is what the relay needs — one card
    to listen to. The loser deletes the card it just sent, so the group does not accumulate
    duplicates; if that delete fails, the surplus card is inert (its buttons carry the same
    ticket id) and a staffer replying to it is answered by
    :data:`_RELAY_NO_TICKET` rather than silently ignored.

    Every failure path leaves the latch UNSET on purpose. An unposted ticket is visible on the
    board, retryable by the panel's ``support:card_sync`` job, and answerable by an operator;
    a ticket marked posted whose card never arrived is invisible to everybody.
    """
    if bot is None or target is None or ticket.is_posted:
        return
    sent = await _send_card(bot, settings, target, ticket)
    if sent is None:
        return
    claimed = await store.claim_group_post(
        ticket.id, group_chat_id=target.chat_id, group_message_id=sent
    )
    if is_err(claimed):
        _LOG.error("the support card claim failed", extra=claimed.error.to_log_dict())
        return
    if not claimed.value:
        await _undo_duplicate_card(bot, target.chat_id, sent, ticket)
        return
    settled = await store.settle_group_post(ticket.id, now=now)
    if is_err(settled):
        # The card is in the group and the id is recorded; only the clock is missing. That is
        # a row worth being able to SEE — a message id with no ``group_posted_at`` is a send
        # that crashed mid-flight — so it is logged and not repaired by guessing.
        _LOG.error("the support card clock was not stamped", extra=settled.error.to_log_dict())


async def _send_card(
    bot: Bot, settings: Settings, target: SupportGroupTarget, ticket: TicketSnapshot
) -> int | None:
    """One ``sendMessage`` into the support group. ``None`` when Telegram refused it.

    ``message_thread_id`` is ``None`` — which aiogram omits from the request entirely — unless
    a forum topic was chosen with the group, because Telegram rejects the parameter with ``0``
    on a group that is not a forum, and a rejected card is the failure this whole function is
    shaped to avoid. ``bot_chats.thread_id`` is nullable rather than defaulted to zero for
    exactly that reason, and :class:`~bayram.bot_chats.SupportGroupTarget` carries the chat and
    the topic as ONE value so the two cannot be read from different places and disagree — as
    two environment variables eventually would have, which is a card posted into a thread that
    does not exist in the group it was sent to.

    **Group sends deserve their own pacing budget, and they do not have one yet.** Telegram
    rate-limits a SINGLE chat at roughly twenty messages a minute — far tighter than the ~30/s
    across different chats that ``BAYRAM_BROADCAST_SEND_RATE_PER_S`` is sized against — and the
    shared ``SendPacer`` bucket (``bayram:send:budget``) meters the TOKEN, not the chat. A burst
    of tickets into one group can therefore earn a ``retry_after`` on the bot token, which
    stops customer ORDERS and not merely tickets. Pacing that on its own key belongs in the
    worker's send path (``bayram.runtime``), which owns the pacer; it is recorded here because
    this is the call site that will cause it.
    """
    order_ref = order_reference(ticket.order_id) if ticket.order_id is not None else None
    try:
        sent = await bot.send_message(
            chat_id=target.chat_id,
            text=render_card(ticket, order_ref=order_ref),
            reply_markup=card_keyboard(ticket, panel_base_url=settings.support_panel_base_url),
            message_thread_id=target.thread_id,
        )
    except TelegramAPIError as exc:
        _LOG.error(
            "the support card could not be posted; the ticket is unaffected",
            extra={
                "ticket_id": str(ticket.id),
                "public_ref": ticket.public_ref,
                "failure": repr(exc),
            },
        )
        return None
    return sent.message_id


async def _undo_duplicate_card(
    bot: Bot, chat_id: int, message_id: int, ticket: TicketSnapshot
) -> None:
    """Take back a card that lost the latch. Best effort, and a failure is not an error.

    The losing send is the one that must be withdrawn rather than the winner: the winner's id
    is what the relay resolves a staff reply through, so deleting it would leave the ticket
    listening on a message that no longer exists. A delete Telegram refuses (older than 48
    hours, or the bot lacks the right) leaves a second, inert card in the group, which is
    cosmetic — both cards carry the same ticket id in their buttons, and a reply to the wrong
    one is answered rather than lost.
    """
    try:
        await bot.delete_message(chat_id=chat_id, message_id=message_id)
    except TelegramAPIError as exc:
        _LOG.info(
            "a duplicate support card could not be withdrawn",
            extra={"ticket_id": str(ticket.id), "failure": repr(exc)},
        )


def relay_text_for(ticket: RelayAddressee, body: str) -> str:
    """The relay, rendered and GUARANTEED to fit in one Telegram message.

    **The bound is computed against the FINISHED message and not against the raw body, which
    is the whole fix.** The old code cut the staffer's words at
    :data:`MAX_BODY_CHARS` — Telegram's own 4096 ceiling, and the right bound for the
    ``support_tickets.body`` COLUMN — and then wrapped them in a header, a ``<blockquote>`` and
    a closing line. Every one of those characters counts towards the same 4096, so a long
    answer produced a message Telegram refused with a 400: the customer got nothing,
    ``relayed_at`` stayed NULL, and the group was told the customer "may have blocked the bot",
    sending the staffer to investigate a block that did not exist.

    HTML escaping is the second reason the raw length cannot be the bound. ``translate``
    escapes every parameter, so one ``&`` the staffer types becomes five characters and one
    ``<`` becomes four; a body measured before escaping can be a fifth of its rendered size.
    :func:`fit_to_one_message` therefore measures the RENDERED string and trims the raw body
    until it fits, which is correct whatever the template and the locale do.

    Exported because it is testable without a Bot and because the worker's operator-reply job
    (``bayram.runtime.support_jobs.relay_support_reply``) renders the same key and needs the
    same bound; see the report filed with this change.

    **And the parameter is :class:`~bayram.support.RelayAddressee` rather than
    :class:`~bayram.support.TicketSnapshot` so that the export is actually usable, which is the
    half that was missing.** The worker does not hold a snapshot: it reads the ticket through
    the panel's own ``get_ticket``, so what it has is a
    ``bayram.db.admin.views.SupportTicketListItem``, and for a while that type mismatch was the
    whole reason the worker went on bounding the RAW body and shipping the defect this function
    was written to remove. Only two fields are read here and both types carry them, so the seam
    is a two-member structural protocol that ``mypy --strict`` checks at each call site — not a
    widening to ``Any`` (which would make a rename of either field an ``AttributeError`` in the
    one job that answers an unhappy customer) and not a second copy of
    :func:`fit_to_one_message` living in ``bayram.runtime``.
    """
    return fit_to_one_message(
        lambda words: translate(_RELAY_KEY, ticket.language, ref=ticket.public_ref, body=words),
        body,
    )


def fit_to_one_message(render: Callable[[str], str], body: str) -> str:
    """Render ``body`` through ``render`` and trim it until the RESULT fits one message.

    Trims the raw body and re-renders rather than truncating the rendered string, because the
    rendered string contains HTML: cutting it can land inside ``&amp;`` or between ``<b>`` and
    its close, and Telegram answers a malformed entity with the same 400 this exists to avoid.

    **A binary search on the raw length rather than "subtract the overflow and retry", and the
    difference is how much of the answer survives.** Escaping is not a constant cost per
    character: an ``&`` becomes five characters and a plain letter stays one, so an overflow
    measured in RENDERED characters says nothing about how many RAW ones to drop. Subtracting
    it directly is correct but wildly over-eager on escape-heavy text — a body of four thousand
    ampersands overflows by sixteen thousand and the first subtraction deletes the entire
    message, handing the customer a header with nothing under it. The search keeps the longest
    prefix that actually fits, at the cost of a dozen renders of a string we were about to
    send anyway.

    Monotone, which is what makes the search valid: the template and the escaper only ever ADD
    characters, so the rendered length is non-decreasing in the raw prefix length. Terminates
    in ``log2(len(body))`` steps.

    The empty-body render is the floor — a header with nothing under it, which is still a
    message the customer can act on — and is returned rather than raising even if it too is
    over the ceiling, because refusing to send is the failure mode this whole function exists
    to remove.
    """
    text = render(body)
    if len(text) <= MAX_MESSAGE_CHARS:
        return text
    shortest = render("")
    #: Invariant: ``low`` raw characters are known to fit and ``high`` is the largest count not
    #: yet ruled out. ``low`` starts at zero because ``shortest`` is the fallback answer.
    low, high = 0, len(body)
    while low < high:
        mid = (low + high + 1) // 2
        candidate = render(body[:mid].rstrip() + _RELAY_ELLIPSIS)
        if len(candidate) <= MAX_MESSAGE_CHARS:
            shortest, low = candidate, mid
        else:
            high = mid - 1
    return shortest
