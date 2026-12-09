"""``POST /api/drafts``, ``GET|PATCH /api/drafts/{id}`` — the web wizard's answers, server-side.

WEB_AND_MINI_APP_BUILD_PLAN §4.1 and §4.4; WEB_AND_MINI_APP_PLAN §5.1. Rules:

* **Anonymous until the pay step.** A caller with no session gets a signed visitor cookie
  (:mod:`bayram.webapi.identity`) when they create their first draft, and the draft is owned by
  that cookie's digest. Every write re-issues the cookie with a fresh TTL, as it extends the
  draft's own expiry. Signing in claims it (``POST /api/auth/telegram``).
* **Every answer goes through the application layer the bot uses** — ``validate_note``,
  ``resolve_typed_name`` (the 77-name golden-fenced resolver), ``WizardDraft.updated`` (which
  throws away a lyric whose inputs changed) and ``resolve_step`` — so the web cannot store an
  answer the bot would refuse. Occasions are ``OFFERED_OCCASIONS`` only.
* **Never a new ``WizardDraft`` field.** The step and the render marker live beside the draft in
  :class:`bayram.app.drafts.web_document.WebDraftDocument`; the draft's own fields hash into
  the order id.
* **Optimistic concurrency.** A PATCH names the ``version`` it read; a stale one is **409**
  ``version_conflict`` carrying the current version, and nothing is overwritten.
* **Ownership is in the SQL** (``bayram.db.web_drafts``): somebody else's draft id is a 404,
  exactly like an unknown one.

Writes are guarded by :func:`bayram.webapi.identity.guard_write` (Origin, and CSRF once signed
in). The bring-your-own-lyrics path is not offered on the web yet (its parser reaches
``bayram.pipeline``, which this process may not load).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Final
from uuid import UUID, uuid4

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel
from starlette.responses import JSONResponse, Response

from bayram.app.catalog.choices import OFFERED_OCCASIONS, VOCAL_GENDER_CHOICES
from bayram.app.drafts.flow import PARKED_ONLY_STEPS, WizardStep
from bayram.app.drafts.model import WizardDraft
from bayram.app.drafts.name import resolve_typed_name
from bayram.app.drafts.validate import validate_note
from bayram.app.drafts.web_document import WebDraftDocument
from bayram.app.lyrics.service import MAX_LYRIC_WRITES
from bayram.config import DEFAULT_NAME_CANDIDATE_ORDER
from bayram.contracts import Err, Genre, Language, LyricDraft, Occasion, VoiceGender
from bayram.db.web_drafts import DraftOwner, SqlWebDrafts, WebDraft
from bayram.errors import BayramError
from bayram.i18n.catalog import SUPPORTED_LANGUAGES
from bayram.logging import get_logger
from bayram.webapi.container import WebApiContainer
from bayram.webapi.errors import WebApiErrorCode, WebApiProblemError
from bayram.webapi.identity import (
    VISITOR_COOKIE,
    VISITOR_TTL,
    Caller,
    guard_write,
    refresh_visitor_cookie,
    resolve_caller,
)
from bayram.webapi.identity import set_cookie as set_identity_cookie

__all__ = [
    "DRAFTS_ROUTE",
    "DRAFT_ROUTE",
    "ApiBody",
    "CreateDraftBody",
    "PatchDraftBody",
    "build_drafts_router",
    "draft_view",
    "load_owned_draft",
    "save_document",
]

_LOGGER: Final = get_logger(__name__)

DRAFTS_ROUTE: Final[str] = "/api/drafts"
DRAFT_ROUTE: Final[str] = "/api/drafts/{draft_id}"

#: Raw input bounds, generous on purpose: the resolver and ``validate_note`` own the real
#: limits and answer them with the bot's own message keys. These only stop a megabyte body.
_MAX_RAW_NAME_CHARS: Final[int] = 200
_MAX_RAW_NOTE_CHARS: Final[int] = 4_000


class ApiBody(BaseModel):
    model_config = ConfigDict(extra="forbid", alias_generator=to_camel, populate_by_name=True)


class DraftAnswers(ApiBody):
    """The answers a create or a patch may carry. An omitted field is left as it is."""

    occasion: Occasion | None = None
    genre: Genre | None = None
    vocal_gender: VoiceGender | None = None
    recipient_name: str | None = Field(default=None, max_length=_MAX_RAW_NAME_CHARS)
    note: str | None = Field(default=None, max_length=_MAX_RAW_NOTE_CHARS)
    output_language: Language | None = None
    ui_language: Language | None = None
    #: The screen the customer is on (or asks for). Resolved server-side with ``resolve_step``.
    step: WizardStep | None = None


class CreateDraftBody(DraftAnswers):
    pass


class PatchDraftBody(DraftAnswers):
    version: int = Field(ge=1)


def _invalid(field: str, reason: str, *, error: BayramError | None = None) -> WebApiProblemError:
    details: dict[str, Any] = {"field": field, "reason": reason}
    if error is not None:
        details["messageKey"] = error.user_message_key
        limit = error.context.get("limit")
        if isinstance(limit, int):
            details["limit"] = limit
    return WebApiProblemError(
        WebApiErrorCode.DRAFT_INVALID, "an answer was not accepted", details=details
    )


def _not_found() -> WebApiProblemError:
    return WebApiProblemError(WebApiErrorCode.NOT_FOUND, "not found")


def _unavailable() -> WebApiProblemError:
    return WebApiProblemError(
        WebApiErrorCode.SERVICE_UNAVAILABLE,
        "drafts are unavailable right now",
        details={"reason": "drafts_unavailable"},
    )


def drafts_of(container: WebApiContainer) -> SqlWebDrafts:
    if container.web_drafts is None:
        raise _unavailable()
    return container.web_drafts


def apply_answers(draft: WizardDraft, answers: DraftAnswers) -> WizardDraft:
    """The draft with the provided answers applied, each validated as the bot validates it.

    Raises :class:`WebApiProblemError` (``draft_invalid``) naming the first refused field.
    One :meth:`WizardDraft.updated` at the end, so a lyric whose inputs changed is dropped
    exactly once, the way a bot answer drops it.
    """
    provided = answers.model_fields_set
    changes: dict[str, Any] = {}
    ui_language = draft.ui_language
    if "ui_language" in provided and answers.ui_language is not None:
        if answers.ui_language not in SUPPORTED_LANGUAGES:
            raise _invalid("uiLanguage", "not_offered")
        ui_language = answers.ui_language
        changes["ui_language"] = ui_language
    if "occasion" in provided:
        if answers.occasion is not None and answers.occasion not in OFFERED_OCCASIONS:
            raise _invalid("occasion", "not_offered")
        changes["occasion"] = answers.occasion
    if "genre" in provided:
        changes["genre"] = answers.genre
    if "vocal_gender" in provided:
        if answers.vocal_gender is not None and answers.vocal_gender not in VOCAL_GENDER_CHOICES:
            raise _invalid("vocalGender", "not_offered")
        changes["vocal_gender"] = answers.vocal_gender
    if "output_language" in provided:
        if answers.output_language is not None and (
            answers.output_language not in SUPPORTED_LANGUAGES
        ):
            raise _invalid("outputLanguage", "not_offered")
        changes["output_language"] = answers.output_language
    if "recipient_name" in provided:
        typed = answers.recipient_name
        if typed is None:
            changes["recipient"] = None
        else:
            resolved = resolve_typed_name(
                typed, ui_language=ui_language, candidate_order=DEFAULT_NAME_CANDIDATE_ORDER
            )
            if isinstance(resolved, Err):
                reason = str(resolved.error.context.get("reason", "unresolved"))
                raise _invalid("recipientName", reason, error=resolved.error)
            changes["recipient"] = resolved.value
    if "note" in provided:
        checked = validate_note(answers.note)
        if isinstance(checked, Err):
            reason = str(checked.error.context.get("reason", "invalid"))
            raise _invalid("note", reason, error=checked.error)
        changes["note"] = checked.value
    if "step" in provided and answers.step in PARKED_ONLY_STEPS:
        raise _invalid("step", "not_a_step")
    return draft.updated(**changes) if changes else draft


def _lyrics_view(lyrics: LyricDraft | None) -> dict[str, Any] | None:
    if lyrics is None:
        return None
    return {
        "title": lyrics.title,
        "language": lyrics.language.value,
        "sections": [
            {
                "label": section.label,
                "lines": list(section.lines),
                "isNameHook": section.is_name_hook,
            }
            for section in lyrics.sections
        ],
    }


def _iso(moment: datetime) -> str:
    return moment.isoformat()


def draft_view(row: WebDraft, document: WebDraftDocument) -> dict[str, Any]:
    """The draft as its owner's browser sees it. The recipient as ``display`` only."""
    draft = document.draft
    return {
        "id": str(row.id),
        "version": row.version,
        "step": document.step.value,
        "expiresAt": _iso(row.expires_at),
        "isComplete": draft.is_complete,
        "isOrdered": document.render_order_id is not None,
        "missing": list(draft.missing_answers),
        "answers": {
            "occasion": None if draft.occasion is None else draft.occasion.value,
            "genre": None if draft.genre is None else draft.genre.value,
            "vocalGender": None if draft.vocal_gender is None else draft.vocal_gender.value,
            "recipientName": None if draft.recipient is None else draft.recipient.display,
            "note": draft.note,
            "outputLanguage": (
                None if draft.output_language is None else draft.output_language.value
            ),
            "uiLanguage": draft.ui_language.value,
        },
        "lyrics": _lyrics_view(draft.lyrics),
        "lyricWritesLeft": max(0, MAX_LYRIC_WRITES - draft.lyric_writes),
    }


async def load_owned_draft(
    container: WebApiContainer, draft_id: UUID, caller: Caller
) -> tuple[WebDraft, WebDraftDocument, DraftOwner]:
    """The caller's live draft, decoded, or a 404. A storage fault is a 503."""
    owner = caller.draft_owner
    if owner is None:
        raise _not_found()
    read = await drafts_of(container).get(draft_id, owner)
    if isinstance(read, Err):
        raise _unavailable()
    if read.value is None:
        raise _not_found()
    decoded = WebDraftDocument.from_payload(read.value.payload)
    if isinstance(decoded, Err):
        _LOGGER.warning(
            "a stored web draft could not be decoded",
            extra={"event": "webapi.drafts.undecodable", **decoded.error.to_log_dict()},
        )
        raise _not_found()
    return read.value, decoded.value, owner


async def save_document(
    container: WebApiContainer,
    row: WebDraft,
    owner: DraftOwner,
    document: WebDraftDocument,
) -> WebDraft | None:
    """Write ``document`` over ``row`` if still at ``row.version``; ``None`` on a lost race."""
    drafts = drafts_of(container)
    saved = await drafts.save(
        row.id, owner, expected_version=row.version, payload=document.to_payload()
    )
    if isinstance(saved, Err):
        raise _unavailable()
    if saved.value is None:
        return None
    reread = await drafts.get(row.id, owner)
    if isinstance(reread, Err) or reread.value is None:
        raise _unavailable()
    return reread.value


async def version_conflict(
    container: WebApiContainer, draft_id: UUID, owner: DraftOwner
) -> WebApiProblemError:
    """The 409 for a stale write, carrying the version the client must re-read."""
    current = await drafts_of(container).get(draft_id, owner)
    if isinstance(current, Err):
        return _unavailable()
    if current.value is None:
        return _not_found()
    return WebApiProblemError(
        WebApiErrorCode.VERSION_CONFLICT,
        "the draft changed since it was read",
        details={"version": current.value.version},
    )


def build_drafts_router() -> APIRouter:
    router = APIRouter(tags=["drafts"])

    @router.post(DRAFTS_ROUTE, status_code=201)
    async def create_draft(request: Request, body: CreateDraftBody) -> JSONResponse:
        container: WebApiContainer = request.app.state.container
        caller = await guard_write(request, container)
        new_cookie: str | None = None
        owner = caller.draft_owner
        if owner is None:
            if container.visitor_signer is None:
                raise _unavailable()
            new_cookie, visitor_key = container.visitor_signer.mint()
            owner = DraftOwner(visitor_key_sha256=visitor_key)
        draft = apply_answers(WizardDraft(session_id=uuid4().hex), body)
        document = WebDraftDocument.new(draft, step=body.step or WizardStep.OCCASION)
        created = await drafts_of(container).create(owner, document.to_payload())
        if isinstance(created, Err):
            raise _unavailable()
        _LOGGER.info(
            "web draft created",
            extra={"event": "webapi.drafts.created", "is_signed_in": caller.session is not None},
        )
        response = JSONResponse(status_code=201, content=draft_view(created.value, document))
        if new_cookie is not None:
            set_identity_cookie(response, VISITOR_COOKIE, new_cookie, max_age=VISITOR_TTL)
        else:
            refresh_visitor_cookie(request, response, caller)
        return response

    @router.get(DRAFT_ROUTE)
    async def get_draft(request: Request, draft_id: UUID) -> dict[str, Any]:
        container: WebApiContainer = request.app.state.container
        caller = await resolve_caller(request, container)
        row, document, _ = await load_owned_draft(container, draft_id, caller)
        return draft_view(row, document)

    @router.patch(DRAFT_ROUTE)
    async def patch_draft(
        request: Request, response: Response, draft_id: UUID, body: PatchDraftBody
    ) -> dict[str, Any]:
        container: WebApiContainer = request.app.state.container
        caller = await guard_write(request, container)
        row, document, owner = await load_owned_draft(container, draft_id, caller)
        if row.version != body.version:
            raise await version_conflict(container, draft_id, owner)
        if document.render_order_id is not None:
            raise _invalid("draft", "already_ordered")
        updated = document.with_draft(apply_answers(document.draft, body), step=body.step)
        saved = await save_document(container, row, owner, updated)
        if saved is None:
            raise await version_conflict(container, draft_id, owner)
        refresh_visitor_cookie(request, response, caller)
        return draft_view(saved, updated)

    return router
