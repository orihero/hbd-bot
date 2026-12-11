"""Background package data and the dropped styles (NEW_YEAR_CARDS_SPEC §2.2, §2.7, §7.1).

The catalogue-only checks live in ``test_catalogue.py``; these need the asset files.
"""

from __future__ import annotations

import hashlib
import json
from importlib.resources import files
from pathlib import Path

from PIL import Image

from bayram.cards.catalogue import CATALOGUE, EXCLUDED_STYLE_IDS
from bayram.cards.recipes import RECIPES

_ASSETS = Path(str(files("bayram.cards"))) / "assets"
_BG = _ASSETS / "bg"


def _manifest() -> dict[str, dict[str, object]]:
    document = json.loads((_BG / "BACKGROUNDS.json").read_text(encoding="utf-8"))
    backgrounds: dict[str, dict[str, object]] = document["backgrounds"]
    return backgrounds


def test_there_are_exactly_26_background_files() -> None:
    assert len(list(_BG.glob("*.jpg"))) == 26


def test_every_catalogue_background_has_a_file_and_a_manifest_entry() -> None:
    manifest = _manifest()
    wanted = {bg for card in CATALOGUE for bg in card.backgrounds}
    assert set(manifest) == wanted
    for bg_id in wanted:
        assert (_BG / f"{bg_id}.jpg").is_file(), bg_id


def test_the_manifest_hashes_and_sizes_match() -> None:
    for bg_id, entry in _manifest().items():
        data = (_BG / str(entry["file"])).read_bytes()
        assert entry["file"] == f"{bg_id}.jpg"
        assert entry["sha256"] == hashlib.sha256(data).hexdigest(), bg_id
        assert entry["bytes"] == len(data), bg_id


def test_backgrounds_are_full_frame_jpegs_except_the_s01_photo() -> None:
    for path in _BG.glob("*.jpg"):
        with Image.open(path) as image:
            assert image.format == "JPEG"
            expected = (1088, 1360) if path.stem == "01_photo_pic" else (1080, 1350)
            assert image.size == expected, path.name


def test_every_background_has_its_prompt_as_provenance() -> None:
    rows = (_BG / "PROMPTS.tsv").read_text(encoding="utf-8").splitlines()
    ids = {row.split("\t", 1)[0] for row in rows if row}
    assert ids == set(_manifest())
    for entry in _manifest().values():
        assert entry["prompt_id"] in ids


def test_the_dropped_styles_appear_in_no_recipe_or_asset() -> None:
    assert not {str(k) for k in RECIPES} & EXCLUDED_STYLE_IDS
    dropped_bgs = ("12_", "22_", "26_")
    for path in (_ASSETS / "bg").iterdir():
        assert not path.name.startswith(dropped_bgs), path.name
    for path in (_ASSETS / "previews").iterdir():
        assert path.name[:3] not in EXCLUDED_STYLE_IDS, path.name
    text = "".join(
        (_BG / name).read_text(encoding="utf-8") for name in ("BACKGROUNDS.json", "PROMPTS.tsv")
    )
    for needle in ("12_living_photo", "22_mascot", "26_3d_burst"):
        assert needle not in text
