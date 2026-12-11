"""The vendored fonts: coverage, manifest integrity and provenance (NEW_YEAR_CARDS_SPEC §2.5, §2.7).

The allowed name characters are fixed (§2.5 rule 3), so glyph safety is checked here, at test
time, and ``text.py`` stays free of Pillow. Every face a style draws with must cover every
character a name may contain, plus every character of the copy that face draws.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from bayram.cards import fonts
from bayram.cards.catalogue import CARD_LOCALES, CATALOGUE, CardStyle
from bayram.cards.copy import EXTRAS, SHARED
from bayram.cards.text import ALLOWED_CHARACTERS

#: sha256 of every file under ``assets/fonts``, recorded from feat/postcards'
#: ``src/bayram/postcards/assets/fonts`` on 2026-12-07. The copy is byte-identical (§2.7):
#: never subset, rename or edit a file there.
PINNED: dict[str, str] = {
    "FONTS.json": "6597a5347569febaec7ead96a9448fc325f97232cdbbc0ade0fcd9162a1497fa",
    "__init__.py": "7193cbfb8a309878c6ef572aa4ab5e69a4d064568be51677163d9b7afc2152da",
    "badscript/BadScript-Regular.ttf": "40ec737eee65ec4efbc24ae636fa31d7d84d1ccca83ab54cd555edb72cb3eaf0",
    "badscript/OFL.txt": "0b742ad45c246502b6d56c62146011e37098978b8feb5970d7da313553dedd91",
    "caveat/Caveat[wght].ttf": "0bdb6b660482d31531b3945849fba5916b3ef8695da7024a9e6b9ee3c4157988",
    "caveat/OFL.txt": "1f9d81d094273d82f3898a1ee8b598a717d050ecbf5ff7bede105b704880157b",
    "cormorantgaramond/CormorantGaramond[wght].ttf": "b20b7d9626dd956b2c5e558692ad328b1f19e3275e2782db4fa07670d83f35e0",
    "cormorantgaramond/OFL.txt": "60700d351cac4650c51f3f9db318d2a420f8b45052dba2715eb5fec41f0f6956",
    "ebgaramond/EBGaramond[wght].ttf": "ef9512f92f6d579e5dc75af59a5a4b1b8b47d2eda89e00b954d44520e5369027",
    "ebgaramond/OFL.txt": "0985066662eb755ed3683ae5482a81a9195b49ce3f7e165cc2388b3dbece7dd7",
    "lora/Lora[wght].ttf": "822a6621ccbe8d97d20ac88c1c41f5615c9c2c202eaa75f272cd452aac6475a7",
    "lora/OFL.txt": "1d9a970809ac804b582a6ce7f0ebc4e7fefcbfd7ff6299cad35ee656a21be716",
    "marmelad/Marmelad-Regular.ttf": "aadcea7a972d84294ab5399b99654506559d328e03169a2351854c7046b77fc6",
    "marmelad/OFL.txt": "b0a0977df31de3ec1e62bb819c410feda2944bcdab999a9aac2468e715cc99e1",
    "montserrat/Montserrat[wght].ttf": "0f7b311b2f3279e4eef9b2f968bcdbab6e28f4daeb1f049f4f278a902bcd82f7",
    "montserrat/OFL.txt": "8b7141c03fa4f8d44e6345d5d4931709290f0f67875e452e95ac1fd3a027802e",
    "notosans/NotoSans[wdth,wght].ttf": "bfb7bb691513f12e734dc346c03a03f784912432d7e3fa8e56efcf906fe86b3d",
    "notosans/OFL.txt": "cee9892f9f0cc8fe882c9e9537ee6a89621d86ee7ceaf70b02e2b2b1c25c061a",
    "notoserif/NotoSerif[wdth,wght].ttf": "4d8e6761424656867019081a1a01336f3cb086982682698714054fc33f782713",
    "notoserif/OFL.txt": "cee9892f9f0cc8fe882c9e9537ee6a89621d86ee7ceaf70b02e2b2b1c25c061a",
    "nunito/Nunito[wght].ttf": "bb55a5ca5c2042335b3991af27c4d0705d0ef41cac6164ac737fd8f2a1e85207",
    "nunito/OFL.txt": "580df76c95a1ec5ab878ceb25bb3d85c6a076804e9c970c8c6972aea775fdf65",
    "oswald/OFL.txt": "0fd731a904b729a4e02eaf5e8ebd06783edd9abe400e8882760160230675b652",
    "oswald/Oswald[wght].ttf": "5b38c246e255a12f5712d640d56bcced0472466fc68983d2d0410ec0457c2817",
    "pacifico/OFL.txt": "a47e5daeda73568969395c656823102678f2eefb0d7d7ecb47aac4cc17e42204",
    "pacifico/Pacifico-Regular.ttf": "5b6c0d5334a7bf77dea52b975c5a0c408878c0f7115ed5b6fb151f634b7bf701",
    "playfair/OFL.txt": "7d16bbb17375beefaa4d1d25c41f860cb161c9e614b44af790983a9fd7102627",
    "playfair/Playfair[opsz,wdth,wght].ttf": "33cfecbc9948cf9eafe54dc9f36d19a03b393cf12221b20be235926d1ca1db61",
    "playpensans/OFL.txt": "59440310cc2c539b53c835306f74ac8c01f1ece58bf4c65e556fca275b80a730",
    "playpensans/PlaypenSans[wght].ttf": "e083f9da8be210e08ea982ab510894641aab37590e70620d6db73f8de881ec4a",
    "raleway/OFL.txt": "7e946cf1171784d1015279e7dc35f827957a6b5d1f1f659ae0c98e5f5e37ed9b",
    "raleway/Raleway[wght].ttf": "8bbcc3eb8275c388f4bcd998832f8a4b943eadbaf6a595205312774b5951aefb",
}

_FACES_IN_USE = sorted({face for card in CATALOGUE for face in card.faces})


def _root() -> Path:
    return fonts.fonts_root()


def test_the_package_path_is_the_cards_one() -> None:
    assert fonts.FONTS_PACKAGE == "bayram.cards.assets.fonts"
    assert _root().parts[-3:] == ("cards", "assets", "fonts")


def test_the_installed_fonts_verify() -> None:
    assert fonts.verify_installed_fonts() == ()


def test_the_files_are_byte_identical_to_the_postcards_source() -> None:
    root = _root()
    found = {
        str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in root.rglob("*")
        if path.is_file() and "__pycache__" not in path.parts
    }
    assert found == PINNED


def test_every_face_has_its_licence_beside_it() -> None:
    for item in fonts.font_registry().values():
        assert item.licence == "OFL-1.1"
        assert (_root() / item.licence_file).is_file()
        assert Path(item.licence_file).parent == Path(item.file).parent


@pytest.mark.parametrize("face_id", _FACES_IN_USE)
def test_every_face_in_use_covers_every_allowed_name_character(face_id: str) -> None:
    text = "".join(sorted(ALLOWED_CHARACTERS))
    assert fonts.missing_characters(face_id, text) == ()
    # Upper-casing is how tracked names are drawn (§2.3); ʻ and ʼ have no case.
    assert fonts.missing_characters(face_id, text.upper()) == ()


def _copy_text() -> str:
    parts: list[str] = []
    for locale in CARD_LOCALES:
        parts += SHARED[locale].values()
        for by_locale in EXTRAS.values():
            parts += by_locale[locale].values()
    text = "".join(parts).replace("{name}", "").replace("{sender}", "")
    return text + text.upper()


@pytest.mark.parametrize("card", CATALOGUE, ids=lambda c: str(c.id))
def test_every_face_covers_the_copy_it_may_draw(card: CardStyle) -> None:
    text = "".join(ch for ch in dict.fromkeys(_copy_text()) if ch not in "\n|→")
    for face_id in card.faces:
        assert fonts.missing_characters(face_id, text) == (), face_id


def test_the_years_arrow_face_has_the_arrow() -> None:
    # s03 draws "1977 → 2027" in EB Garamond; most other faces lack U+2192.
    assert fonts.covers("eb-garamond", "→")
