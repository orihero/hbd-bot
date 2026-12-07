"""A replay after the workspace sweep reads the archive (``WEB_AND_MINI_APP_BUILD_PLAN §4.0 F7``).

``deliver_kit`` sends files, not keys, so once ``runtime.workspace_sweep`` may delete a
finished order's directory the replay path must be able to put the files back. These tests
pin that half: a swept order replays with its delivered files restored byte for byte, a file
that never left the workspace is not re-read from the archive, and a file the archive cannot
produce leaves the kit as it was rather than failing the replay.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from bayram.contracts import Order
from bayram.pipeline.assembly import order_workspace, restore_workspace
from bayram.pipeline.outcome import PipelineOutcome
from bayram.storage import archive_key
from tests.test_pipeline.conftest import Studio, value_of


async def _run(studio: Studio, order: Order) -> PipelineOutcome:
    return value_of(await studio.pipeline().run(order))


async def test_a_replay_after_the_sweep_restores_every_delivered_file(
    studio: Studio, ready_order: Order
) -> None:
    # Arrange — a delivered order whose workspace the sweep has since removed.
    first = await _run(studio, ready_order)
    originals = {asset.path.name: asset.path.read_bytes() for asset in first.kit.all_assets}
    calls_after_first = len(studio.music.compose_calls)
    shutil.rmtree(order_workspace(studio.workspace, ready_order.id))

    # Act
    second = await _run(studio, ready_order)

    # Assert — every file delivery reads is back, from the archive, and no song was re-bought.
    assert len(studio.music.compose_calls) == calls_after_first
    for asset in second.kit.all_assets:
        assert asset.path.parent == order_workspace(studio.workspace, ready_order.id)
        assert asset.path.read_bytes() == originals[asset.path.name]


async def test_a_file_still_in_the_workspace_is_not_read_from_the_archive(
    studio: Studio, ready_order: Order
) -> None:
    first = await _run(studio, ready_order)
    # Empty the archive: if restore consulted it for a file that exists, the kit would change.
    studio.storage.objects.clear()

    kit = await restore_workspace(
        first.kit, workspace_root=studio.workspace, storage=studio.storage
    )

    assert kit is first.kit


async def test_a_file_the_archive_cannot_produce_leaves_the_kit_unchanged(
    studio: Studio, ready_order: Order
) -> None:
    first = await _run(studio, ready_order)
    song = first.kit.song
    song.path.unlink()
    del studio.storage.objects[archive_key(ready_order.id, song.path.name)]

    kit = await restore_workspace(
        first.kit, workspace_root=studio.workspace, storage=studio.storage
    )

    # The song stays pointing where it pointed, so delivery fails on it as it always did;
    # everything else was present and is untouched.
    assert kit.song.path == song.path
    assert not kit.song.path.exists()


async def test_a_moved_data_root_restores_into_the_current_workspace(
    studio: Studio, ready_order: Order, tmp_path: Path
) -> None:
    """The row's absolute path is history; the replaying process's own root is where it goes."""
    first = await _run(studio, ready_order)
    shutil.rmtree(order_workspace(studio.workspace, ready_order.id))
    new_root = tmp_path / "moved" / "workspace"

    kit = await restore_workspace(first.kit, workspace_root=new_root, storage=studio.storage)

    assert kit.song.path == order_workspace(new_root, ready_order.id) / first.kit.song.path.name
    assert (
        kit.song.path.read_bytes()
        == studio.storage.objects[archive_key(ready_order.id, first.kit.song.path.name)]
    )
    # No temporary file is left behind by the atomic write.
    assert not [path for path in kit.song.path.parent.iterdir() if path.name.startswith(".")]
