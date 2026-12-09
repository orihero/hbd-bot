"""``python -m bayram.tools.credits grant|block|grant-campaign`` — operator credit writes.

Somebody's song failed in a way the refund path could not see, or somebody is farming the
free allowance from a script. Until a Phase 5 admin route exists, the alternative to this
file is an operator typing ``UPDATE credit_accounts SET balance = balance + 1`` into
``psql``, which is worse in three specific ways: it moves the balance without writing the
ledger row that explains it (``verify_balances`` would then report the account as drifted
forever), it is not idempotent under a retry, and it records nobody as having done it.

So the rule this module is built on: **it writes through the same functions the product
does, and never its own SQL.** ``grant`` goes through
:meth:`bayram.entitlements.EntitlementStore.grant`, ``block`` through ``set_blocked``. Both
are the exact calls the render gate and the inbound gate make, so the CLI cannot produce a
row shape the ordinary path could not, and a change to the entitlement policy reaches this
tool with no edit at all.

**Idempotency belongs to the operator.** A grant is keyed on ``grant:admin:{reference}``
and the reference is printed on success, so a run that timed out somewhere between the
statement and the terminal can be repeated verbatim with ``--reference`` and top the
account up exactly once. Without one, a fresh ``uuid4`` is minted — safe for a first run,
and deliberately NOT safe to repeat blindly, which is why the reference is printed rather
than kept quiet.

**Who did it is recorded where the schema can hold it.** ``--actor`` becomes
``admin:{name}`` in ``credit_ledger.actor``, which is a real column on a real row an
auditor can read months later. A BLOCK has nowhere equivalent to go — ``users`` carries no
actor column and ``docs/product/ADMIN_PANEL_PLAN.md`` §5.11 forbids DDL on it — so for that verb
the actor is written to the process log and nothing pretends otherwise. That is stated in
``--help`` too, because an operator should not have to read this docstring to find out
which of their two actions is attributable.

**A malformed id is refused, not coerced.** ``--telegram-user-id`` is taken as text and
validated, because ``argparse``'s ``type=int`` accepts ``-1`` and ``0x10`` and turns a typo
into a traceback rather than a sentence. Granting credits to the wrong account is a real
cost and the id is the only thing in the command that identifies anybody.

**``grant-campaign`` gives every reachable account N credits, once per named campaign.** It
is a dry run unless ``--apply`` is given, and ``--apply`` additionally needs
``--expect-environment`` and ``--expect-database``, which are compared against the loaded
settings before anything is written — the only environment marker this system has is
``Settings.environment``, so the operator names the target and the tool checks it. Who is
eligible is the broadcast's own "reachable" predicate, the key is
``grant:campaign:{campaign}:{telegram_user_id}``, and the ledger reason is ``promo_grant``.
The loop lives in :mod:`bayram.tools.campaign_grant` and the SQL in
:mod:`bayram.db.campaign_grants`; this file only parses and refuses. Exit 3 means some
accounts failed and the identical command should be run again.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final
from uuid import uuid4

from sqlalchemy.engine import make_url

from bayram.config import build_settings
from bayram.contracts import Err
from bayram.db import ACTOR_LENGTH, SqlCreditLedger, create_engine, create_session_factory
from bayram.db.campaign_grants import CAMPAIGN_NAME_PATTERN
from bayram.entitlements import EntitlementStore, resolve_entitlement_policy
from bayram.errors import BayramError
from bayram.logging import configure_logging, get_logger
from bayram.tools.campaign_grant import (
    DEFAULT_BATCH_SIZE,
    CampaignGrant,
    CampaignSummary,
    run_campaign,
)

__all__ = [
    "main",
    "plan",
    "apply",
    "Grant",
    "Block",
    "CampaignGrant",
    "Request",
    "RefusedError",
    "EXIT_OK",
    "EXIT_REFUSED",
    "EXIT_CONFIG",
    "EXIT_PARTIAL",
]

_LOG = get_logger(__name__)

EXIT_OK: Final[int] = 0
EXIT_REFUSED: Final[int] = 1
EXIT_CONFIG: Final[int] = 2
#: ``grant-campaign --apply`` finished but some accounts failed: run the same command again.
EXIT_PARTIAL: Final[int] = 3

#: ``admin:`` plus the operator's name, capped by ``credit_ledger.actor``. Imported rather
#: than restated so a widened column cannot leave this refusal rejecting names it would now
#: hold — and so a NARROWED one cannot let this tool write a silently truncated attribution.
_ACTOR_PREFIX: Final[str] = "admin:"
_MAX_ACTOR_NAME: Final[int] = ACTOR_LENGTH - len(_ACTOR_PREFIX)

#: Telegram ids are positive and fit in a signed 64-bit column. Both halves matter: a
#: negative id is a CHAT id (a group), not a person, and granting a group's "account"
#: credits would open a row no gate will ever read.
_MAX_TELEGRAM_USER_ID: Final[int] = 2**63 - 1

#: What may appear in ``--reference``. Deliberately narrow: the value is concatenated into
#: an idempotency key that is also a diagnostic string, and a reference containing a colon
#: could be made to collide with ``grant:period:{id}:{index}`` — i.e. to consume the key a
#: rolling allowance has not been minted under yet, and silently cancel it.
_REFERENCE_CHARS: Final[frozenset[str]] = frozenset(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_."
)
_MAX_REFERENCE_CHARS: Final[int] = 64

#: A campaign may give at most this many credits per account. A bound, not a policy: the
#: grant cannot be undone, and a typo of ``--credits 10`` across the whole audience would be
#: a liability nobody can take back.
_MAX_CAMPAIGN_CREDITS: Final[int] = 5
_MIN_BATCH_SIZE: Final[int] = 50
_MAX_BATCH_SIZE: Final[int] = 2000
_ENVIRONMENTS: Final[tuple[str, ...]] = ("dev", "staging", "prod")


class RefusedError(Exception):
    """An operator-facing refusal. Its message is printed; nothing else is.

    An exception rather than a ``Result`` — the one place in this codebase where that is
    the right shape, and the same one :mod:`bayram.admin.bootstrap` uses. There is no caller to
    hand a value back to: :func:`main` is the boundary, and what it owes the operator is one
    sentence and an exit code, never a traceback carrying the DSN.
    """


@dataclass(frozen=True, slots=True)
class Grant:
    """A validated ``grant``. Carries the finished key, so ``apply`` decides nothing."""

    telegram_user_id: int
    credits: int
    actor: str
    idempotency_key: str


@dataclass(frozen=True, slots=True)
class Block:
    """A validated ``block``. ``is_blocked`` is False for ``--unblock``."""

    telegram_user_id: int
    actor: str
    is_blocked: bool


type Request = Grant | Block | CampaignGrant


def _parse(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m bayram.tools.credits",
        description="Grant credits to a Telegram account, or bar it from ordering.",
    )
    sub = parser.add_subparsers(dest="verb", required=True)

    grant = sub.add_parser("grant", help="add credits to one account, idempotently")
    _add_common(grant)
    grant.add_argument("--credits", required=True, help="how many credits to add (at least 1)")
    grant.add_argument(
        "--reference",
        default=None,
        help=(
            "idempotency token; reuse it to retry a run that may already have landed. "
            "A fresh one is minted and printed when this is omitted."
        ),
    )

    block = sub.add_parser("block", help="bar an account from ordering, or lift the bar")
    _add_common(block)
    block.add_argument("--unblock", action="store_true", help="lift the bar instead of setting it")

    campaign = sub.add_parser(
        "grant-campaign",
        help="give every reachable account N credits, once per campaign; dry run unless --apply",
    )
    campaign.add_argument(
        "--campaign", required=True, help="campaign name: 3-40 of a-z, 0-9 and '-'"
    )
    campaign.add_argument(
        "--credits", required=True, help=f"credits per account, 1 to {_MAX_CAMPAIGN_CREDITS}"
    )
    campaign.add_argument(
        "--actor", required=True, help="who is doing this. Recorded in credit_ledger.actor."
    )
    campaign.add_argument("--apply", action="store_true", help="grant; without it, only count")
    campaign.add_argument(
        "--expect-environment",
        default=None,
        help="required with --apply: the BAYRAM_ENVIRONMENT you mean to write to",
    )
    campaign.add_argument(
        "--expect-database",
        default=None,
        help="required with --apply: the database NAME you mean to write to (e.g. hbd)",
    )
    campaign.add_argument(
        "--batch-size",
        default=str(DEFAULT_BATCH_SIZE),
        help=f"accounts per transaction, {_MIN_BATCH_SIZE} to {_MAX_BATCH_SIZE}",
    )
    campaign.add_argument(
        "--limit", default=None, help="stop after this many NEW grants (a canary run)"
    )
    return parser.parse_args(argv)


def _add_common(parser: argparse.ArgumentParser) -> None:
    """The two arguments both verbs need, defined once so they cannot describe differently."""
    parser.add_argument("--telegram-user-id", required=True, help="the account to act on")
    parser.add_argument(
        "--actor",
        required=True,
        help=(
            "who is doing this. Recorded in credit_ledger.actor for a grant; for a block "
            "it goes to the process log only, because `users` carries no actor column."
        ),
    )


def _telegram_user_id(raw: str) -> int:
    """A Telegram account id, or a refusal that names what is wrong with the one given."""
    text = raw.strip()
    if not text.isdigit():
        raise RefusedError(
            f"Refusing --telegram-user-id {raw!r}: a Telegram account id is a positive "
            "whole number. A negative id is a chat, not a person."
        )
    value = int(text)
    if value < 1 or value > _MAX_TELEGRAM_USER_ID:
        raise RefusedError(f"Refusing --telegram-user-id {raw!r}: out of range for an account id.")
    return value


def _actor(raw: str) -> str:
    """``admin:{name}``, refused rather than truncated when the name will not fit."""
    name = raw.strip()
    if not name:
        raise RefusedError("--actor must name a person; an empty one records nobody.")
    if len(name) > _MAX_ACTOR_NAME:
        raise RefusedError(
            f"Refusing --actor {raw!r}: at most {_MAX_ACTOR_NAME} characters, or the "
            "attribution would be stored cut in half."
        )
    return f"{_ACTOR_PREFIX}{name}"


def _credits(raw: str) -> int:
    """How many to add. Refused here so the operator reads a sentence, not a constraint name."""
    text = raw.strip()
    if not text.isdigit() or int(text) < 1:
        raise RefusedError(f"Refusing --credits {raw!r}: a grant must add at least 1 credit.")
    return int(text)


def _idempotency_key(reference: str | None) -> str:
    """``grant:admin:{reference}``, minting a reference when the operator gave none."""
    if reference is None:
        return f"grant:admin:{uuid4()}"
    token = reference.strip()
    if not token or len(token) > _MAX_REFERENCE_CHARS:
        raise RefusedError(
            f"Refusing --reference: give 1 to {_MAX_REFERENCE_CHARS} characters, or omit it."
        )
    if not set(token) <= _REFERENCE_CHARS:
        raise RefusedError(
            "Refusing --reference: letters, digits, dash, underscore and dot only. A colon "
            "would let the key collide with an allowance that has not been minted yet."
        )
    return f"grant:admin:{token}"


def plan(argv: Sequence[str]) -> Request:
    """What this command line asks for, fully validated — or a :class:`RefusedError`.

    Separated from :func:`main` so that the deciding half of this tool can be exercised
    without a database and without a process: every refusal below is a judgement about the
    operator's input alone, and none of them should need an engine to be proved.
    """
    return _collect(_parse(argv))


def _collect(args: argparse.Namespace) -> Request:
    """Turn parsed arguments into a validated request. Every refusal happens here."""
    if args.verb == "grant-campaign":
        return _collect_campaign(args)
    telegram_user_id = _telegram_user_id(str(args.telegram_user_id))
    actor = _actor(str(args.actor))
    if args.verb == "grant":
        return Grant(
            telegram_user_id=telegram_user_id,
            credits=_credits(str(args.credits)),
            actor=actor,
            idempotency_key=_idempotency_key(args.reference),
        )
    return Block(telegram_user_id=telegram_user_id, actor=actor, is_blocked=not bool(args.unblock))


def _whole_number(flag: str, raw: str, *, low: int, high: int | None) -> int:
    text = raw.strip()
    if not text.isdigit() or int(text) < low or (high is not None and int(text) > high):
        bound = f"{low} to {high}" if high is not None else f"at least {low}"
        raise RefusedError(f"Refusing {flag} {raw!r}: give a whole number, {bound}.")
    return int(text)


def _campaign_name(raw: str) -> str:
    text = raw.strip()
    if CAMPAIGN_NAME_PATTERN.fullmatch(text) is None:
        raise RefusedError(
            f"Refusing --campaign {raw!r}: 3 to 40 lowercase letters, digits or dashes. "
            "It becomes part of every account's idempotency key, so a colon or a capital "
            "is refused rather than rewritten."
        )
    return text


def _collect_campaign(args: argparse.Namespace) -> CampaignGrant:
    """A validated ``grant-campaign``. ``--apply`` must name its target."""
    is_apply = bool(args.apply)
    environment = None if args.expect_environment is None else str(args.expect_environment)
    database = None if args.expect_database is None else str(args.expect_database).strip()
    if environment is not None and environment not in _ENVIRONMENTS:
        raise RefusedError(
            f"Refusing --expect-environment {environment!r}: one of {', '.join(_ENVIRONMENTS)}."
        )
    if is_apply and (not environment or not database):
        raise RefusedError(
            "Refusing --apply without --expect-environment and --expect-database: the "
            "command must name the database it is about to write to."
        )
    return CampaignGrant(
        campaign=_campaign_name(str(args.campaign)),
        credits=_whole_number("--credits", str(args.credits), low=1, high=_MAX_CAMPAIGN_CREDITS),
        actor=_actor(str(args.actor)),
        is_apply=is_apply,
        expect_environment=environment,
        expect_database=database or None,
        batch_size=_whole_number(
            "--batch-size", str(args.batch_size), low=_MIN_BATCH_SIZE, high=_MAX_BATCH_SIZE
        ),
        limit=(
            None
            if args.limit is None
            else _whole_number("--limit", str(args.limit), low=1, high=None)
        ),
    )


def check_target(request: CampaignGrant, *, environment: str, database_name: str | None) -> None:
    """Refuse an apply whose ``--expect-*`` flags do not match what this process loaded.

    There is no environment marker inside the database; ``Settings.environment`` and the
    DSN's database name are the only facts there are, so they are what is compared. The
    refusal prints both actual values and never the DSN.
    """
    if not request.is_apply:
        return
    if environment != request.expect_environment or database_name != request.expect_database:
        raise RefusedError(
            f"Refusing --apply: this env file loads environment {environment!r} and database "
            f"{database_name!r}, but the command expected {request.expect_environment!r} and "
            f"{request.expect_database!r}. Nothing was written."
        )


def database_label(database_url: str) -> str:
    """``host:port/name`` — enough to recognise the target, never the user or password."""
    url = make_url(database_url)
    if url.host is None:
        return url.database or "(no database)"
    port = "" if url.port is None else f":{url.port}"
    return f"{url.host}{port}/{url.database or ''}"


async def apply(store: EntitlementStore, request: Request) -> str:
    """Perform the request against the store and hand back what to print.

    Takes the seam rather than a session so this is the same object the bot and the worker
    hold: every guarantee the store makes — one transaction per call, idempotent on the
    key, never raises — is a guarantee this tool inherits instead of re-implementing.
    """
    if isinstance(request, Grant):
        return await _grant(store, request)
    if isinstance(request, CampaignGrant):  # pragma: no cover - main() routes it elsewhere
        raise RefusedError("grant-campaign runs through run_campaign, not the store.")
    return await _block(store, request)


async def _grant(store: EntitlementStore, request: Grant) -> str:
    granted = await store.grant(
        telegram_user_id=request.telegram_user_id,
        credits=request.credits,
        idempotency_key=request.idempotency_key,
        actor=request.actor,
    )
    if isinstance(granted, Err):
        raise RefusedError(granted.error.operator_message)
    balance = granted.value
    # The reference is printed on EVERY run, including the one that added nothing because
    # the key had already been used. That is the shape an operator needs: the second run of
    # the same command prints the same balance and the same reference, which is how they
    # can tell a retry that was already applied from a grant that did not happen.
    return (
        f"Account {balance.telegram_user_id}: balance is now {balance.credits}. "
        f"Reference: {request.idempotency_key}"
    )


async def _block(store: EntitlementStore, request: Block) -> str:
    blocked = await store.set_blocked(request.telegram_user_id, is_blocked=request.is_blocked)
    if isinstance(blocked, Err):
        raise RefusedError(blocked.error.operator_message)
    # The only place this actor is recorded. Said plainly in `--help` as well, because an
    # attribution an operator believes is in the database and is not would be worse than
    # none at all.
    _LOG.info(
        "an operator changed an account's block",
        extra={
            "telegram_user_id": request.telegram_user_id,
            "is_blocked": request.is_blocked,
            "actor": request.actor,
        },
    )
    verb = "blocked" if request.is_blocked else "unblocked"
    return (
        f"Account {request.telegram_user_id} is now {verb}. Recorded in the log as {request.actor}."
    )


async def _run_campaign(request: CampaignGrant) -> CampaignSummary:
    """Load the env file, check the target, and run the campaign; dispose on every path."""
    settings = build_settings(require_vendor_secrets=False)
    label = database_label(settings.database_url)
    check_target(
        request,
        environment=settings.environment,
        database_name=make_url(settings.database_url).database,
    )
    engine = create_engine(settings.database_url)
    try:
        return await run_campaign(
            create_session_factory(engine),
            request,
            environment=settings.environment,
            database_label=label,
        )
    finally:
        await engine.dispose()


async def _run(request: Request) -> str:
    """Open the database, do the one write, and release the engine on every path.

    ``require_vendor_secrets=False``: comping a customer must not require the ElevenLabs
    and Gemini keys to be present on the box the operator happens to be on. The engine is
    disposed in a ``finally`` because a refusal is the likeliest outcome of a mistyped
    command and a leaked pool would keep the process from exiting.
    """
    settings = build_settings(require_vendor_secrets=False)
    engine = create_engine(settings.database_url)
    try:
        store = SqlCreditLedger(
            create_session_factory(engine), policy=resolve_entitlement_policy(settings)
        )
        return await apply(store, request)
    finally:
        await engine.dispose()


def main(argv: Sequence[str] | None = None) -> int:
    """Console entry point. Returns an exit code and never raises.

    Every failure prints one line and nothing else. A traceback here would carry the DSN,
    which is the one thing this command must never put on a terminal or in a scrollback.
    """
    configure_logging()
    try:
        request = plan(sys.argv[1:] if argv is None else argv)
    except RefusedError as exc:
        print(str(exc))
        return EXIT_REFUSED
    try:
        if isinstance(request, CampaignGrant):
            summary = asyncio.run(_run_campaign(request))
            return EXIT_PARTIAL if summary.failed else EXIT_OK
        print(asyncio.run(_run(request)))
    except RefusedError as exc:
        print(str(exc))
        return EXIT_REFUSED
    except BayramError as exc:
        print(exc.operator_message)
        return EXIT_CONFIG
    return EXIT_OK


if __name__ == "__main__":  # pragma: no cover - process entry point
    raise SystemExit(main())
