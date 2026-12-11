"""``POST /api/drafts/{id}/lyrics`` — write (or rewrite) the lyric for a web draft. Free, metered.

WEB_AND_MINI_APP_BUILD_PLAN §2 and §4.1 R1 item 4; WEB_AND_MINI_APP_PLAN §5.1 and §7 (lyrics are
free as a guest: Turnstile, plus a device and IP lyric budget). The write is the bot's
:class:`bayram.app.lyrics.LyricService`, under **``FAIL_CLOSED``**, and the checks run in this
order, cheapest and least spendable first:

1. ``Origin`` (and CSRF once signed in) — :func:`bayram.webapi.identity.guard_write`;
2. the caller's own draft at the ``version`` they read — 404 / 409;
3. a writer is wired at all — otherwise **503** (``lyrics_unavailable``), before a Turnstile
   token is spent;
4. **Turnstile, for an anonymous caller** — a missing or rejected token is 403
   ``turnstile_failed``; Cloudflare unreachable is **503**, refused closed;
5. the service: the per-draft cap (``MAX_LYRIC_WRITES``) → 429 ``lyric_cap_reached``; a draft
   that cannot make a brief → 409 ``draft_incomplete``; then the budget —
   :class:`bayram.webapi.limiter.WebLyricBudget`, the Redis rules per caller (account or visitor
   cookie) and per IP, then a signed-in account's durable daily budget. Over a ceiling is 429
   ``rate_limited`` with ``Retry-After``; **a Redis fault is 503**, because ``FAIL_CLOSED``
   refuses every gap in the count;
6. **the per-draft charge is saved before the writer is called** — a compare-and-set on the
   version the caller read (the service's ``on_admitted`` hook). Of several writes racing on one
   draft only one wins it; the rest are 409 ``version_conflict`` without a vendor call, so a
   burst of parallel requests cannot spend the per-draft cap more than once per write;
7. the writer — in production the worker's ``write_web_lyrics`` job, enqueued and awaited with a
   bounded wait (:class:`bayram.app.lyrics.queued.QueuedLyricWriter`). A failed write still
   counted (the attempt is already charged on the draft and on every budget) and answers 502
   ``lyrics_failed``; a queue that refused the job or a worker that did not answer in time is
   the same charged attempt answered **503** (``lyrics_unavailable``, with the draft's
   ``version``); a written lyric is stored on the draft, which
   moves to the lyric step for approval (``PATCH`` with ``step: confirm``).

The write takes seconds, so another tab may have written the draft meanwhile. The charge is
already stored, so nothing can erase it; the lyric is then kept only when the answers it was
written from are unchanged.
"""

from __future__ import annotations

from typing import Any, Final
from uuid import UUID

from fastapi import APIRouter, Request
from pydantic import Field
from starlette.responses import Response

from bayram.app.drafts.flow import WizardStep
from bayram.app.drafts.model import LYRIC_INPUTS, WizardDraft
from bayram.app.drafts.web_document import WebDraftDocument
from bayram.app.identity import Account
from bayram.app.lyrics import (
    FAIL_CLOSED,
    Admitted,
    BudgetSpent,
    BudgetUnavailable,
    CapReached,
    LyricService,
    NoBrief,
    NoRecipient,
    OwnLyricsDraft,
    Written,
)
from bayram.app.lyrics.queued import LyricQueueUnavailableError
from bayram.contracts import Err, LyricDraft
from bayram.db.web_drafts import DraftOwner, WebDraft
from bayram.logging import get_logger
from bayram.webapi.container import WebApiContainer
from bayram.webapi.errors import WebApiErrorCode, WebApiProblemError
from bayram.webapi.identity import Caller, client_ip, guard_write, refresh_visitor_cookie
from bayram.webapi.limiter import WebLyricBudget, lyric_subjects
from bayram.webapi.routers.drafts import (
    ApiBody,
    draft_view,
    drafts_of,
    load_owned_draft,
    save_document,
    version_conflict,
)
from bayram.webapi.turnstile import TurnstileOutcome

__all__ = ["LYRICS_ROUTE", "VISITOR_ACCOUNT", "WriteLyricsBody", "build_lyrics_router"]

_LOGGER: Final = get_logger(__name__)

LYRICS_ROUTE: Final[str] = "/api/drafts/{draft_id}/lyrics"

#: The account an ANONYMOUS write is handed to ``LyricService`` as. Telegram ids are positive,
#: so 0 is nobody; the budget the service charges (:class:`WebLyricBudget`) is bound to the
#: visitor cookie and IP and never reads it. Without it the service would see "no account" and
#: ``FAIL_CLOSED`` would refuse every guest — the opposite of "lyrics are free as a guest".
VISITOR_ACCOUNT: Final[Account] = Account(telegram_user_id=0)


class WriteLyricsBody(ApiBody):
    version: int = Field(ge=1)
    #: The Turnstile widget's token. Required for an anonymous caller, ignored once signed in.
    turnstile_token: str | None = Field(default=None, max_length=4096)


def _problem(
    code: WebApiErrorCode,
    message: str,
    *,
    details: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
) -> WebApiProblemError:
    return WebApiProblemError(code, message, details=details, headers=headers)


def _unavailable(reason: str) -> WebApiProblemError:
    return _problem(
        WebApiErrorCode.SERVICE_UNAVAILABLE,
        "lyrics cannot be written right now",
        details={"reason": reason},
    )


def _caller_key(caller: Caller) -> str:
    if caller.session is not None:
        return f"acct:{caller.session.telegram_user_id}"
    # The digest, never the cookie: a Redis key is not a secret store.
    return f"vis:{caller.visitor_key_sha256}"


async def _check_turnstile(
    request: Request, container: WebApiContainer, caller: Caller, token: str | None
) -> None:
    if caller.session is not None:
        return
    verifier = container.turnstile
    if verifier is None:
        raise _unavailable("turnstile_unavailable")
    outcome = await verifier.verify(token, remote_ip=client_ip(request, container))
    if outcome is TurnstileOutcome.UNAVAILABLE:
        raise _unavailable("turnstile_unavailable")
    if outcome is not TurnstileOutcome.PASSED:
        raise _problem(WebApiErrorCode.TURNSTILE_FAILED, "the bot check did not pass")


def _merged(latest: WizardDraft, charged: WizardDraft, lyrics: LyricDraft) -> WizardDraft:
    """The lyric re-applied to a newer draft, if the answers it was written from still hold.

    The charge was stored before the writer ran (:func:`_reserve`), so ``latest`` already
    carries it; ``max`` only guards a draft that somehow lost it.
    """
    writes = max(latest.lyric_writes, charged.lyric_writes)
    still_applies = all(getattr(latest, name) == getattr(charged, name) for name in LYRIC_INPUTS)
    if still_applies:
        return latest.updated(lyric_writes=writes, lyrics=lyrics)
    return latest.updated(lyric_writes=writes)


async def _reserve(
    container: WebApiContainer,
    row: WebDraft,
    document: WebDraftDocument,
    owner: DraftOwner,
    charged: WizardDraft,
) -> tuple[WebDraft, WebDraftDocument]:
    """Store the charged attempt at the version the caller read, BEFORE the vendor call.

    A lost compare-and-set means another request (another tab, or a parallel write) moved the
    draft: this one is refused with 409 and the writer is never called, so parallel writes
    cannot all pass the per-draft cap against the same count.
    """
    held = document.with_draft(charged)
    saved = await save_document(container, row, owner, held)
    if saved is None:
        _LOGGER.info(
            "a web lyric write lost the per-draft charge race",
            extra={"event": "webapi.lyrics.charge_race"},
        )
        raise await version_conflict(container, row.id, owner)
    return saved, held


async def _store_written(
    container: WebApiContainer,
    row: WebDraft,
    document: WebDraftDocument,
    owner: DraftOwner,
    charged: WizardDraft,
    lyrics: LyricDraft,
) -> tuple[WebDraft, WebDraftDocument]:
    """Save the lyric over the reserved draft, re-applying once onto a newer version."""
    first = document.with_draft(charged.updated(lyrics=lyrics), step=WizardStep.LYRICS)
    saved = await save_document(container, row, owner, first)
    if saved is not None:
        return saved, first
    latest = await drafts_of(container).get(row.id, owner)
    if isinstance(latest, Err) or latest.value is None:
        raise await version_conflict(container, row.id, owner)
    decoded = WebDraftDocument.from_payload(latest.value.payload)
    if isinstance(decoded, Err):
        raise await version_conflict(container, row.id, owner)
    current = decoded.value
    merged_draft = _merged(current.draft, charged, lyrics)
    applies = merged_draft.lyrics == lyrics
    second = current.with_draft(merged_draft, step=WizardStep.LYRICS if applies else None)
    resaved = await save_document(container, latest.value, owner, second)
    if resaved is None:
        raise await version_conflict(container, row.id, owner)
    return resaved, second


def build_lyrics_router() -> APIRouter:
    router = APIRouter(tags=["lyrics"])

    @router.post(LYRICS_ROUTE)
    async def write_lyrics(
        request: Request, response: Response, draft_id: UUID, body: WriteLyricsBody
    ) -> dict[str, Any]:
        container: WebApiContainer = request.app.state.container
        caller = await guard_write(request, container)
        row, document, owner = await load_owned_draft(container, draft_id, caller)
        if row.version != body.version:
            raise await version_conflict(container, draft_id, owner)
        if document.render_order_id is not None:
            raise _problem(
                WebApiErrorCode.DRAFT_INVALID,
                "this draft is already ordered",
                details={"field": "draft", "reason": "already_ordered"},
            )
        writer = container.lyric_writer
        limiter = container.limiter
        if writer is None or limiter is None:
            raise _unavailable("lyrics_unavailable")
        await _check_turnstile(request, container, caller, body.turnstile_token)

        account_id = caller.telegram_user_id
        budget = WebLyricBudget(
            limiter,
            lyric_subjects(
                caller_key=_caller_key(caller),
                ip=client_ip(request, container),
                writes_per_day=container.settings.lyric_writes_per_day,
            ),
            account_budget=container.lyric_budget if account_id is not None else None,
            account_id=account_id,
        )
        service = LyricService(
            writer=writer, budget=budget, clock=container.clock, on_budget_gap=FAIL_CLOSED
        )
        account = (
            VISITOR_ACCOUNT
            if account_id is None
            else Account(telegram_user_id=account_id, ui_language=document.draft.ui_language)
        )
        reserved: list[tuple[WebDraft, WebDraftDocument]] = []

        async def reserve(admitted: Admitted) -> None:
            reserved.append(await _reserve(container, row, document, owner, admitted.draft))

        outcome = await service.write(account, document.draft, on_admitted=reserve)

        match outcome:
            case OwnLyricsDraft():
                raise _problem(
                    WebApiErrorCode.DRAFT_INVALID,
                    "this draft brings its own lyrics",
                    details={"field": "lyrics", "reason": "own_lyrics"},
                )
            case CapReached(limit=limit):
                raise _problem(
                    WebApiErrorCode.LYRIC_CAP_REACHED,
                    "this draft has used every lyric write",
                    details={"limit": limit},
                )
            case NoBrief() | NoRecipient():
                raise _problem(
                    WebApiErrorCode.DRAFT_INCOMPLETE,
                    "the draft is missing answers the lyric is written from",
                    details={"missing": list(document.draft.missing_answers)},
                )
            case BudgetSpent(verdict=verdict):
                retry_after = max(1, int((verdict.resets_at - container.clock()).total_seconds()))
                _LOGGER.warning(
                    "web lyric write refused by the limiter",
                    extra={
                        "event": "webapi.lyrics.limited",
                        "is_signed_in": account_id is not None,
                    },
                )
                raise _problem(
                    WebApiErrorCode.RATE_LIMITED,
                    "too many lyric writes; try again later",
                    details={"resetsAt": verdict.resets_at.isoformat()},
                    headers={"Retry-After": str(retry_after)},
                )
            case BudgetUnavailable(gap=gap):
                _LOGGER.error(
                    "web lyric write refused: the budget could not be counted",
                    extra={"event": "webapi.lyrics.budget_unavailable", "gap": str(gap)},
                )
                raise _unavailable("limiter_unavailable")
            case Written(draft=charged, lyrics=written):
                held_row, held = reserved[0]
                if isinstance(written, Err) and isinstance(
                    written.error, LyricQueueUnavailableError
                ):
                    raise _problem(
                        WebApiErrorCode.SERVICE_UNAVAILABLE,
                        "lyrics cannot be written right now",
                        details={"reason": "lyrics_unavailable", "version": held_row.version},
                    )
                if isinstance(written, Err):
                    _LOGGER.warning(
                        "the lyric writer failed for a web draft",
                        extra={"event": "webapi.lyrics.failed"},
                    )
                    raise _problem(
                        WebApiErrorCode.LYRICS_FAILED,
                        "the lyric could not be written; try again",
                        details={"version": held_row.version},
                    )
                saved, stored = await _store_written(
                    container, held_row, held, owner, charged, written.value
                )
                refresh_visitor_cookie(request, response, caller)
                return draft_view(saved, stored)

    return router
