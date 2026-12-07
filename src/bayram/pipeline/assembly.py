"""Boundary validation, and turning rendered audio into a persisted ``Kit``.

Split out of the orchestrator so the orchestrator stays a readable sequence of stages and
this file can hold the fiddly part: which failures are fatal and which are gaps.

The rule this file encodes: **the song and the lyric are the kit; the greetings are
best-effort.** A greeting that will not transcode is recorded and skipped. Only losing the
song, the sheet, or every last greeting can fail an order. The watermark cover art is one
step further down that scale again: it is not even a gap, because a kit without one is a
complete kit, so :func:`~bayram.pipeline.assets.cover_asset` returns ``None`` and the ledger
records nothing.
"""

from __future__ import annotations

import asyncio
import os
import re
import tempfile
from pathlib import Path
from typing import Final
from uuid import UUID

from bayram.config import Settings
from bayram.contracts import (
    AudioPostProcessor,
    Brief,
    Err,
    GeneratedAsset,
    Kit,
    KitRepository,
    Language,
    LyricDraft,
    Result,
    Storage,
    err,
    ok,
)
from bayram.errors import PipelineError, ValidationError
from bayram.logging import get_logger
from bayram.pipeline.assets import (
    archive_assets,
    cover_asset,
    greeting_asset,
    lyric_card_asset,
    lyric_sheet_asset,
    song_asset,
)
from bayram.pipeline.events import PipelineStage
from bayram.pipeline.greetings import GreetingBatch
from bayram.pipeline.name_stage import SongRender
from bayram.pipeline.outcome import RunLedger
from bayram.pipeline.ports import Sleeper
from bayram.pipeline.retry import RetryPolicy, call_with_retry
from bayram.storage import archive_key

__all__ = [
    "order_workspace",
    "validate_brief",
    "assemble_kit",
    "persist_kit",
    "restore_workspace",
]

_LOGGER = get_logger(__name__)


def order_workspace(root: Path, order_id: UUID) -> Path:
    """Deterministic per-order directory. Re-running an order reuses it by design."""
    return root / str(order_id)


def validate_brief(brief: Brief) -> Result[None]:
    """Re-check the brief at the pipeline boundary. The bot is not the only caller.

    A brief with NO recipient is valid. That is the bring-your-own path, where the wizard
    asks for the words and never asks who the song is for, so there is no name to check —
    as opposed to a name that is present and blank, which is the corruption this guard was
    written to catch and still catches.
    """
    recipient = brief.recipient
    if recipient is None:
        return ok(None)
    if not recipient.display.strip():
        return err(
            ValidationError(
                "recipient display name is blank",
                context={"raw": recipient.raw, "lookup_key": recipient.lookup_key},
            )
        )
    if recipient.language.script is not recipient.script:
        _LOGGER.info(
            "recipient script does not match the name language; continuing",
            extra={"script": recipient.script.value, "language": recipient.language.value},
        )
    return ok(None)


async def _greeting_assets(
    song: SongRender,
    batch: GreetingBatch,
    *,
    workspace: Path,
    post: AudioPostProcessor,
    settings: Settings,
    ledger: RunLedger,
) -> tuple[GeneratedAsset, ...]:
    """Post-process what rendered. A transcode failure costs one greeting, not the kit."""
    built: list[GeneratedAsset] = []
    for render in batch.renders:
        asset = await greeting_asset(
            render.audio,
            render.script,
            index=render.index,
            workspace=workspace,
            post=post,
            settings=settings,
            name_candidate=song.candidate,
        )
        if isinstance(asset, Err):
            ledger.record_gap(
                PipelineStage.POST_PROCESSING,
                asset.error,
                detail=f"greeting {render.index + 1} failed post-processing",
            )
            continue
        built.append(asset.value)
    return tuple(built)


async def assemble_kit(
    *,
    order_id: UUID,
    lyrics: LyricDraft,
    song: SongRender,
    greetings: GreetingBatch,
    workspace_root: Path,
    post: AudioPostProcessor,
    settings: Settings,
    ledger: RunLedger,
    card_language: Language | None = None,
) -> Result[Kit]:
    """Post-process every rendered asset and bind them into one deliverable.

    ``card_language`` is the customer's UI language, which the lyric card is drawn in. Without
    one no card is drawn here (the kit is complete without it, and delivery draws it at send
    time, as it did before the card was an asset).
    """
    workspace = order_workspace(workspace_root, order_id)
    # The cover comes FIRST because the song's branding pass muxes it in, and that pass is
    # part of building the song asset. A cover that could not be drawn is ``None`` and
    # changes nothing else: the tags are still written, the kit is still complete, and
    # ``Kit.cover`` has always been optional.
    cover = await cover_asset(workspace=workspace)
    rendered_song = await song_asset(
        song.audio,
        workspace=workspace,
        post=post,
        settings=settings,
        name_candidate=song.candidate,
        title=lyrics.title,
        cover=cover.path if cover is not None else None,
    )
    if isinstance(rendered_song, Err):
        return rendered_song

    voice_notes = await _greeting_assets(
        song, greetings, workspace=workspace, post=post, settings=settings, ledger=ledger
    )
    # An empty batch means none were requested (greetings_per_kit=0) — a product setting,
    # not a failure. Only a batch that ATTEMPTED greetings and produced none is fatal.
    was_attempted = bool(greetings.renders or greetings.failures)
    if not voice_notes and was_attempted:
        return err(
            PipelineError(
                "every greeting failed, so no kit can be assembled",
                context={
                    "song_path": str(rendered_song.value.path),
                    "order_id": str(order_id),
                },
            )
        )

    sheet = lyric_sheet_asset(lyrics, workspace=workspace)
    if isinstance(sheet, Err):
        return sheet
    card = (
        lyric_card_asset(
            lyrics,
            workspace=workspace,
            language=card_language,
            provider=rendered_song.value.provider,
        )
        if card_language is not None
        else None
    )
    return ok(
        Kit(
            order_id=order_id,
            song=rendered_song.value,
            greetings=voice_notes,
            lyric_sheet=sheet.value,
            lyrics=lyrics,
            # ``Kit`` is frozen, so the cover has to arrive at construction; there is no
            # later point at which one could be attached.
            cover=cover,
            name_verdicts=song.verdicts,
            lyric_card=card,
        )
    )


async def persist_kit(
    kit: Kit,
    *,
    order_id: UUID,
    storage: Storage,
    repository: KitRepository,
    policy: RetryPolicy,
    sleeper: Sleeper,
    ledger: RunLedger,
) -> Result[Kit]:
    """Archive the files, then save the record. Only the save is allowed to fail the order."""
    for failure in await archive_assets(kit.all_assets, order_id=order_id, storage=storage):
        ledger.record_gap(PipelineStage.PERSISTING, failure, detail="asset was not archived")

    async def call() -> Result[Kit]:
        return await repository.save_kit(kit)

    saved, _report = await call_with_retry(
        call, label="repository.save_kit", policy=policy, sleeper=sleeper
    )
    return saved


#: A restorable filename: what ``pipeline.assets`` writes, and nothing that could traverse.
_RESTORABLE_FILENAME: Final[re.Pattern[str]] = re.compile(r"^[A-Za-z0-9_-][A-Za-z0-9._-]{0,127}$")


async def restore_workspace(kit: Kit, *, workspace_root: Path, storage: Storage) -> Kit:
    """Bring back, from the archive, any delivered file a stored kit names that is gone.

    ``WEB_AND_MINI_APP_BUILD_PLAN §4.0 F7``. The workspace used to be the only copy delivery
    could read — ``deliver_kit`` sends ``FSInputFile(asset.path)`` — and it was never deleted,
    so a replayed order always found its files. Now that
    :mod:`bayram.runtime.workspace_sweep` deletes a finished order's directory once its
    grace window has passed, a job that re-enters a delivered order after that (a send
    retried late, a job re-enqueued by hand) would find nothing and fail the send. This is
    the other half of that sweep: the replay path calls it, and the workspace becomes a
    cache of the archive rather than the record.

    Only files that are MISSING are touched. A path that exists is returned unchanged, so a
    replay inside the grace window costs one ``stat`` per asset and reads no archive at all.
    A missing file is fetched under the same key ``archive_assets`` wrote it to and written
    into ``order_workspace(workspace_root, order_id)`` — the directory of the process doing
    the replay, which is not necessarily the one the row's absolute ``path`` names (a data
    root can move; the row's path is history) — atomically, so a crash leaves either nothing
    or the whole file. The asset is then re-pointed at that file.

    Never raises and never fails the replay itself. A file the archive cannot produce is
    logged and left pointing where it pointed, and delivery then fails on it exactly as it
    did before this function existed — retryable, and visible on the order.
    """
    directory = order_workspace(workspace_root, kit.order_id)
    replaced: dict[str, GeneratedAsset] = {}
    for asset in kit.all_assets:
        if await asyncio.to_thread(asset.path.exists):
            continue
        restored = await _restore_one(asset, directory=directory, kit=kit, storage=storage)
        if restored is not None:
            replaced[asset.path.name] = restored
    if not replaced:
        return kit

    def swap(asset: GeneratedAsset) -> GeneratedAsset:
        return replaced.get(asset.path.name, asset)

    _LOGGER.info(
        "restored a replayed order's files from the archive",
        extra={"order_id": str(kit.order_id), "restored": len(replaced)},
    )
    return kit.model_copy(
        update={
            "song": swap(kit.song),
            "greetings": tuple(swap(greeting) for greeting in kit.greetings),
            "lyric_sheet": swap(kit.lyric_sheet),
            "cover": swap(kit.cover) if kit.cover is not None else None,
            "lyric_card": swap(kit.lyric_card) if kit.lyric_card is not None else None,
        }
    )


async def _restore_one(
    asset: GeneratedAsset, *, directory: Path, kit: Kit, storage: Storage
) -> GeneratedAsset | None:
    filename = asset.path.name
    if _RESTORABLE_FILENAME.fullmatch(filename) is None:
        _LOGGER.warning(
            "a stored asset names a file this replay will not restore",
            extra={"order_id": str(kit.order_id), "filename_chars": len(filename)},
        )
        return None
    target = directory / filename
    if not await asyncio.to_thread(target.exists):
        fetched = await storage.get(archive_key(kit.order_id, filename))
        if isinstance(fetched, Err):
            _LOGGER.warning(
                "a replayed order's file is in neither the workspace nor the archive",
                extra={"order_id": str(kit.order_id), **fetched.error.to_log_dict()},
            )
            return None
        try:
            await asyncio.to_thread(_write_atomically, target, fetched.value)
        except OSError as exc:
            _LOGGER.warning(
                "a replayed order's file could not be written back to the workspace",
                extra={"order_id": str(kit.order_id), "failure": type(exc).__name__},
            )
            return None
    return asset.model_copy(update={"path": target})


def _write_atomically(target: Path, data: bytes) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.")
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
        Path(temporary).replace(target)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
