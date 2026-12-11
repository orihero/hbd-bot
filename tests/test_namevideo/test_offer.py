"""What a host offers (NEW_YEAR_NAME_VIDEO_SPEC §2.5, §7.2): filesystem only, never raises."""

from __future__ import annotations

import json
from pathlib import Path

from bayram.namevideo.catalogue import CATALOGUE
from bayram.namevideo.offer import EMPTY_OFFER, OfferReader
from tests.test_namevideo.fake_root import write_root

FIRST = CATALOGUE[0].id
SECOND = CATALOGUE[1].id


def _reader(root: Path) -> OfferReader:
    return OfferReader(root, ttl_s=0)


def test_everything_present_is_offered_in_catalogue_order(tmp_path: Path) -> None:
    root = write_root(tmp_path, {SECOND: {}, FIRST: {"languages": ["uz", "ru"]}})

    offer = _reader(root).current()

    assert [t.id for t in offer.templates] == [FIRST, SECOND]
    first = offer.get(FIRST)
    assert first is not None
    assert first.languages == ("uz", "ru")
    assert first.version == "v1"
    assert first.takes_photo is True
    assert first.speaks_name is True  # missing in an older manifest => true
    pair = first.previews["uz"]
    assert pair.mp4.endswith(".mp4")
    assert offer.preview(pair.mp4) is not None
    assert offer.preview("../" + pair.mp4) is None


def test_a_missing_master_drops_only_that_language(tmp_path: Path) -> None:
    root = write_root(tmp_path, {FIRST: {"languages": ["uz", "ru"]}}, skip_master=[(FIRST, "ru")])

    first = _reader(root).current().get(FIRST)

    assert first is not None
    assert first.languages == ("uz",)
    assert "ru" not in first.previews


def test_missing_previews_plates_or_masters_hide_a_template(tmp_path: Path) -> None:
    root = write_root(
        tmp_path,
        {FIRST: {"languages": ["uz"]}, SECOND: {"languages": ["uz"]}},
        skip_preview=[(FIRST, "uz")],
        skip_plates=[SECOND],
    )
    assert _reader(root).current().templates == ()


def test_a_template_not_in_the_catalogue_is_not_offered(tmp_path: Path) -> None:
    root = write_root(tmp_path, {"zz_new_template": {}, FIRST: {"languages": ["uz"]}})

    offer = _reader(root).current()

    assert [t.id for t in offer.templates] == [FIRST]


def test_speaks_name_is_read_from_the_manifest(tmp_path: Path) -> None:
    root = write_root(tmp_path, {FIRST: {"languages": ["uz"], "speaksName": False}})

    first = _reader(root).current().get(FIRST)

    assert first is not None
    assert first.speaks_name is False


def test_any_exception_is_the_empty_offer(tmp_path: Path) -> None:
    assert _reader(tmp_path / "absent").current() is EMPTY_OFFER
    root = write_root(tmp_path)
    (root / "previews" / "PREVIEWS.json").write_text("{not json", encoding="utf-8")
    assert _reader(root).current() is EMPTY_OFFER
    (root / "previews" / "PREVIEWS.json").write_text(json.dumps({"schema": 2}), encoding="utf-8")
    assert _reader(root).current() is EMPTY_OFFER
    assert not EMPTY_OFFER


def test_the_reader_caches_for_its_ttl(tmp_path: Path) -> None:
    now = [0.0]
    reader = OfferReader(tmp_path, clock=lambda: now[0], ttl_s=60)
    assert reader.current() is EMPTY_OFFER

    write_root(tmp_path, {FIRST: {"languages": ["uz"]}})
    now[0] = 30.0
    assert reader.current() is EMPTY_OFFER
    now[0] = 61.0
    assert [t.id for t in reader.current().templates] == [FIRST]


def test_neighbours_wrap_over_offered_ids_only(tmp_path: Path) -> None:
    ids = [item.id for item in CATALOGUE[:3]]
    root = write_root(tmp_path, {i: {"languages": ["uz"]} for i in ids}, skip_plates=[ids[1]])
    offer = _reader(root).current()

    assert [t.id for t in offer.templates] == [ids[0], ids[2]]
    assert offer.neighbours(ids[0]) == (ids[2], ids[2])
    assert offer.position(ids[2]) == 2
    assert offer.position(ids[1]) == 0
    assert EMPTY_OFFER.neighbours(ids[0]) == ("", "")
