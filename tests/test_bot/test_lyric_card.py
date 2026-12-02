"""The lyric card is a pipeline asset now: drawn, archived, restored, and read by delivery.

WEB_AND_MINI_APP_BUILD_PLAN §4.3 item 3. The card used to be drawn by the Telegram delivery
layer at send time and never archived. The pipeline draws it now (``AssetKind.LYRIC_CARD``),
the archive keeps it under a ``storage_key``, and delivery sends that file — drawing one on the
fly only for a kit archived before the change, which has no card row.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from aiogram import Bot
from aiogram.types import FSInputFile

from bayram.audio.lyrics_image import LYRICS_IMAGE_FILENAME, LYRICS_IMAGE_MIME
from bayram.bot.delivery import deliver_kit
from bayram.config import Settings
from bayram.contracts import AssetKind, CostSource, Kit, Language, Ok, RenderedAudio
from bayram.db.mapping import lyrics_to_payload
from bayram.db.models.asset import AssetRow
from bayram.db.repository import _build_kit
from bayram.pipeline.assembly import assemble_kit, restore_workspace
from bayram.pipeline.assets import archive_assets, sha256_of, storage_key
from bayram.pipeline.greetings import GreetingBatch
from bayram.pipeline.name_stage import SongRender
from bayram.pipeline.outcome import RunLedger
from bayram.storage import LocalFileStorage
from tests.conftest import make_lyrics, make_plan
from tests.test_bot.conftest import CHAT_ID, RecordingSession
from tests.test_pipeline.conftest import FakeAudioPostProcessor, value_of

_SONG = RenderedAudio(
    data=b"song-bytes",
    mime="audio/mpeg",
    duration_s=118.0,
    cost_usd=0.3,
    cost_source=CostSource.DERIVED,
)
_NOW = datetime(2026, 11, 27, 9, 0, tzinfo=UTC)


async def _assemble(workspace: Path, settings: Settings, *, card_language: Language | None) -> Kit:
    return value_of(
        await assemble_kit(
            order_id=uuid4(),
            lyrics=make_lyrics(),
            song=SongRender(audio=_SONG, plan=make_plan()),
            greetings=GreetingBatch(),
            workspace_root=workspace,
            post=FakeAudioPostProcessor(),
            settings=settings,
            ledger=RunLedger(),
            card_language=card_language,
        )
    )


async def test_assembly_draws_the_card_beside_the_song_as_an_asset(
    tmp_path: Path, settings: Settings
) -> None:
    # Act
    kit = await _assemble(tmp_path, settings, card_language=Language.UZ_LATN)

    # Assert
    card = kit.lyric_card
    assert card is not None
    assert card.kind is AssetKind.LYRIC_CARD
    assert card.mime == LYRICS_IMAGE_MIME
    assert card.path == kit.song.path.parent / LYRICS_IMAGE_FILENAME
    assert card.sha256 == sha256_of(card.path)
    assert kit.all_assets[-1] == card


async def test_without_a_language_assembly_draws_no_card(
    tmp_path: Path, settings: Settings
) -> None:
    # Act
    kit = await _assemble(tmp_path, settings, card_language=None)

    # Assert
    assert kit.lyric_card is None
    assert all(asset.kind is not AssetKind.LYRIC_CARD for asset in kit.all_assets)


async def test_the_card_is_archived_and_a_swept_workspace_gets_it_back(
    tmp_path: Path, settings: Settings
) -> None:
    # Arrange
    kit = await _assemble(tmp_path / "work", settings, card_language=Language.EN)
    card = kit.lyric_card
    assert card is not None
    storage = LocalFileStorage(tmp_path / "archive")
    assert await archive_assets(kit.all_assets, order_id=kit.order_id, storage=storage) == ()
    original = card.path.read_bytes()
    card.path.unlink()

    # Act
    restored = await restore_workspace(kit, workspace_root=tmp_path / "work", storage=storage)

    # Assert
    assert storage_key(kit.order_id, card) == f"orders/{kit.order_id}/{LYRICS_IMAGE_FILENAME}"
    assert restored.lyric_card is not None
    assert restored.lyric_card.path.read_bytes() == original


async def test_delivery_sends_the_kits_card_file(
    bot: Bot, session: RecordingSession, tmp_path: Path, settings: Settings
) -> None:
    # Arrange — the card lives somewhere other than beside the song, so the file sent is
    # provably the asset's and not a fresh on-the-fly render
    kit = await _assemble(tmp_path / "work", settings, card_language=Language.EN)
    card = kit.lyric_card
    assert card is not None
    elsewhere = tmp_path / "restored" / LYRICS_IMAGE_FILENAME
    elsewhere.parent.mkdir()
    elsewhere.write_bytes(card.path.read_bytes())
    card.path.unlink()
    kit = kit.model_copy(update={"lyric_card": card.model_copy(update={"path": elsewhere})})

    # Act
    result = await deliver_kit(bot, chat_id=CHAT_ID, kit=kit, language=Language.EN)

    # Assert
    assert isinstance(result, Ok)
    photo = session.last_named("SendPhoto")
    assert photo is not None
    assert isinstance(photo.photo, FSInputFile)
    assert Path(photo.photo.path) == elsewhere
    assert not (kit.song.path.parent / LYRICS_IMAGE_FILENAME).exists()


async def test_a_kit_archived_before_the_change_still_gets_a_card_drawn_at_send_time(
    bot: Bot, session: RecordingSession, kit: Kit
) -> None:
    # Arrange — the shared fixture kit has no card, like every kit archived before §4.3
    assert kit.lyric_card is None
    fallback = kit.song.path.parent / LYRICS_IMAGE_FILENAME
    fallback.unlink(missing_ok=True)

    # Act
    result = await deliver_kit(bot, chat_id=CHAT_ID, kit=kit, language=Language.EN)

    # Assert
    assert isinstance(result, Ok)
    assert fallback.exists()
    assert session.named("SendPhoto")


def _row(kit: Kit, kind: AssetKind, path: Path, mime: str) -> AssetRow:
    return AssetRow(
        id=uuid4(),
        order_id=kit.order_id,
        kind=kind,
        variant_index=0,
        path=str(path),
        storage_key=f"orders/{kit.order_id}/{path.name}",
        mime=mime,
        duration_s=0.0,
        sha256="ab" * 32,
        payload=lyrics_to_payload(kit.lyrics) if kind is AssetKind.LYRIC_SHEET else None,
        created_at=_NOW,
        expires_at=_NOW,
    )


def test_a_stored_kit_comes_back_with_its_card_and_an_old_one_without(kit: Kit) -> None:
    # Arrange
    rows = [
        _row(kit, AssetKind.SONG, kit.song.path, "audio/mpeg"),
        _row(kit, AssetKind.GREETING, kit.greetings[0].path, "audio/ogg"),
        _row(kit, AssetKind.LYRIC_SHEET, kit.lyric_sheet.path, "text/plain"),
    ]
    card_row = _row(
        kit, AssetKind.LYRIC_CARD, kit.song.path.parent / LYRICS_IMAGE_FILENAME, LYRICS_IMAGE_MIME
    )

    # Act
    old = _build_kit(kit.order_id, rows, [])
    new = _build_kit(kit.order_id, [*rows, card_row], [])

    # Assert
    assert old.lyric_card is None
    assert new.lyric_card is not None
    assert new.lyric_card.kind is AssetKind.LYRIC_CARD
    assert new.lyric_card.path.name == LYRICS_IMAGE_FILENAME
