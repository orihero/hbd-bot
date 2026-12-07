"""``forget_account``: the one entry point for a data-subject erasure request.

WEB_AND_MINI_APP_BUILD_PLAN §4.1, R1 item 5. The erasure that used to be orchestrated inside
the bot's ``/forget`` handler (``bayram.bot.handlers.commands.handle_forget``), lifted out so
the Telegram command and the web/Mini App account page erase the same things in the same
order. The bot's handler still owns what is genuinely Telegram's — clearing the aiogram FSM
and re-parking an order already at the studio — and calls this for everything stored.

**What it erases today** (exactly what ``/forget`` erased before this module):

1. the PROFILE — the ``user_profiles`` row (phone, ``@username``, Telegram names) and the
   avatar's bytes, DELETED. The ``users`` row survives on purpose: an operator's block must
   outlast a data-subject request, or the request becomes a way to lift one;
2. the CREDIT record — the live balance is deleted and the append-only ledger anonymised
   (``bayram.db.credit_erasure`` argues the asymmetry);
3. the SUPPORT tickets — deleted, with their timelines by ``ON DELETE CASCADE``.

**Every arm runs, whatever an earlier arm answered**, and the first ``Err`` is returned. A
failure is reported rather than papered over (the confirmation claims these went), and every
arm is idempotent, so the customer sending the request again finishes the job. It is not one
database transaction: the arms are separate ports, and the profile arm also unlinks an
object in storage, which no transaction can roll back.

**An unwired port and an unknown account both succeed.** Neither is a failure the customer
could act on: a deployment with no such store has never written a row to erase, and a
request with no account names nobody.

**Extension points.** The web surface will add stores of its own, and each joins this one
call rather than growing a second erasure path:

* ``web_drafts`` — wizard drafts parked server-side for the web (§4.4, R4);
* ``web_sessions`` — login sessions and Mini App bearers (§4.4, R4);
* ``share_links`` — public ``/g/<code>`` links to a song (§4.4, R4).

All three exist as of revisions 0042–0043 (§4.4). Each implements :class:`ErasureArm` and
is passed in :attr:`ErasurePorts.extra_arms` — ``bayram.db.web_erasure.web_erasure_arms``
builds them, and the bot's ``/forget`` passes them through ``BotDeps.erasure_arms``. Each
DELETES the account's rows. Arms run in the order given, after the three above.

What this does NOT erase is stated in ``handle_forget``'s docstring and stays true: an order
that reached the queue is on the ``/privacy`` retention schedule, and there is no per-user
order erasure yet (``ADMIN_PANEL_PLAN §9.3``).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

from bayram.contracts import Err, Result, ok
from bayram.logging import get_logger

__all__ = [
    "AccountEraser",
    "ErasureArm",
    "ErasurePorts",
    "SupportTicketEraser",
    "forget_account",
]

_LOG = get_logger(__name__)


# ---------------------------------------------------------------------------
# Ports
# ---------------------------------------------------------------------------
@runtime_checkable
class AccountEraser(Protocol):
    """The one method of a store that erases what it holds about an account.

    Satisfied structurally by ``bayram.user_profiles.UserProfileStore`` and
    ``bayram.entitlements.EntitlementStore`` — the erasure needs nothing else from either.
    """

    async def forget(self, telegram_user_id: int) -> Result[None]: ...


@runtime_checkable
class SupportTicketEraser(Protocol):
    """Deletes one customer's support tickets. The erasure route ``/forget`` promises.

    **A port of its own rather than a method on** :class:`bayram.support.SupportTicketStore`:
    that is the working seam held by handlers a customer drives, and folding an irreversible
    delete into it would put one within reach of every support handler. This protocol can
    express one thing, and it is DELETE.

    **Delete, not anonymise, and that is a schema fact rather than a preference.**
    ``support_tickets.telegram_user_id`` is NOT NULL — deliberately unlike
    ``broadcast_recipients`` and ``credit_ledger``, which keep a count with the account number
    taken off it — because a ticket without the person it belongs to is a complaint nobody can
    answer and a body nobody may read. ``support_ticket_events.ticket_id`` is
    ``ON DELETE CASCADE`` so the timeline goes with it in one statement.

    Returns how many tickets were removed, so the erasure can log a number rather than a
    boolean; zero is the ordinary answer and is success. Idempotent.

    Moved here from ``bayram.bot.ports`` (WEB_AND_MINI_APP_BUILD_PLAN §4.1), which re-exports it.
    """

    async def forget_tickets(self, telegram_user_id: int) -> Result[int]: ...


@runtime_checkable
class ErasureArm(Protocol):
    """One further store to erase, for the extension points in the module docstring.

    ``name`` is logged when the arm fails, so an operator can tell which store refused.
    Must be idempotent and must never raise — return ``Err`` instead.
    """

    @property
    def name(self) -> str: ...

    async def erase(self, telegram_user_id: int) -> Result[None]: ...


@dataclass(frozen=True, slots=True)
class ErasurePorts:
    """The stores an erasure reaches. ``None`` means unwired on this deployment."""

    profiles: AccountEraser | None = None
    credits: AccountEraser | None = None
    tickets: SupportTicketEraser | None = None
    #: Web drafts, web sessions, share links — see the module docstring.
    extra_arms: Sequence[ErasureArm] = field(default_factory=tuple)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
async def forget_account(telegram_user_id: int | None, ports: ErasurePorts) -> Result[None]:
    """Erase everything stored about ``telegram_user_id``. Every arm runs; first ``Err`` wins.

    ``None`` (a request that names nobody) succeeds without touching any store.
    """
    if telegram_user_id is None:
        return ok(None)
    results: list[Result[None]] = [
        await _forget_profile(ports.profiles, telegram_user_id),
        await _forget_credits(ports.credits, telegram_user_id),
        await _forget_tickets(ports.tickets, telegram_user_id),
    ]
    for arm in ports.extra_arms:
        erased = await arm.erase(telegram_user_id)
        if isinstance(erased, Err):
            _LOG.error(
                "an erasure arm could not erase",
                extra={"arm": arm.name, **erased.error.to_log_dict()},
            )
        results.append(erased)
    failure = next((result for result in results if isinstance(result, Err)), None)
    return failure if failure is not None else ok(None)


async def _forget_profile(store: AccountEraser | None, telegram_user_id: int) -> Result[None]:
    """Erase who the customer is: the ``user_profiles`` row and the avatar's bytes."""
    if store is None:
        return ok(None)
    forgotten = await store.forget(telegram_user_id)
    if isinstance(forgotten, Err):
        _LOG.error("the profile could not be erased", extra=forgotten.error.to_log_dict())
    return forgotten


async def _forget_credits(store: AccountEraser | None, telegram_user_id: int) -> Result[None]:
    """Erase the credit record: delete the balance, anonymise the ledger."""
    if store is None:
        return ok(None)
    erased = await store.forget(telegram_user_id)
    if isinstance(erased, Err):
        _LOG.error("the credit record could not be erased", extra=erased.error.to_log_dict())
    return erased


async def _forget_tickets(store: SupportTicketEraser | None, telegram_user_id: int) -> Result[None]:
    """Delete the customer's support tickets and everything written on their timelines.

    The count is dropped rather than returned because the confirmation the customer reads does
    not quote numbers; it is logged, where it is the one evidence that this arm did anything.
    """
    if store is None:
        return ok(None)
    removed = await store.forget_tickets(telegram_user_id)
    if isinstance(removed, Err):
        _LOG.error("the support tickets could not be erased", extra=removed.error.to_log_dict())
        return removed
    _LOG.info("support tickets erased on request", extra={"tickets_deleted": removed.value})
    return ok(None)
