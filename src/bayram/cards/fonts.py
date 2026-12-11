"""The vendored font registry, its loader and its per-process cache (POSTCARD_SPEC §5, §4.7).

Every face lives in ``assets/fonts/<dir>/`` beside its ``OFL.txt`` and is listed in
``assets/fonts/FONTS.json`` with its sha256. This module is the only place in the package that
opens a font file, and it only ever opens one of those: ``ImageFont.load_default`` and system
font paths are never used (``tests/test_postcards/test_no_system_fonts.py``). A card drawn in
whatever the host happened to have installed is exactly the defect ``audio/lyrics_image.py``
lives with; postcards do not inherit it.

**Coverage is read from the font's own ``cmap``**, parsed here with :mod:`struct`. The spec's
suggested check (compare ``getmask`` of a character with that of U+FFFF) is a heuristic: it
cannot tell a missing glyph from a covered one whose outline happens to equal ``.notdef``, and
it calls every space "missing". The ``cmap`` is what FreeType itself consults, so it is exact,
and it still needs no fontTools dependency.

**Glyph aliases** (§5.2): four script faces lack U+02BB but carry U+2018, the same turned-comma
shape. A face may declare ``"ʻ" -> "‘"`` and ``"ʼ" -> "’"``, and nothing else
(:data:`LEGAL_GLYPH_ALIASES`). The substitution happens only at draw time, only for that face
and only for a character the face really lacks; the text itself keeps U+02BB everywhere else.
"""

from __future__ import annotations

import hashlib
import json
import struct
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from functools import lru_cache
from importlib.resources import files
from pathlib import Path
from types import MappingProxyType
from typing import Final

from PIL import ImageFont, features

__all__ = [
    "FONTS_PACKAGE",
    "LEGAL_GLYPH_ALIASES",
    "AXIS_NAMES",
    "FONT_CACHE_SIZE",
    "LayoutEngine",
    "FontFace",
    "fonts_root",
    "verify_installed_fonts",
    "font_registry",
    "face",
    "codepoints",
    "missing_characters",
    "covers",
    "alias_for_drawing",
    "get_font",
    "layout_engine_available",
]

#: The importable package that holds the font files. ``importlib.resources`` resolves it the
#: same way from a source checkout and from an installed wheel.
FONTS_PACKAGE: Final[str] = "bayram.cards.assets.fonts"

#: The only two substitutions a face may declare (§5.2). Anything else is refused at load.
LEGAL_GLYPH_ALIASES: Final[Mapping[str, str]] = MappingProxyType({"ʻ": "‘", "ʼ": "’"})

#: OpenType axis tags as ``FONTS.json`` and the pairings name them, mapped to the axis names
#: Pillow reports. Pillow does not expose tags, and reports axes in the font's own order
#: (Noto Sans lists Weight before Width although its file name says ``[wdth,wght]``), so axes
#: are always matched by name, never by position.
AXIS_NAMES: Final[Mapping[str, bytes]] = MappingProxyType(
    {"wght": b"Weight", "wdth": b"Width", "opsz": b"Optical size"}
)

#: §4.7: fonts are loaded once per process into an LRU keyed by (face, size, axes, engine).
FONT_CACHE_SIZE: Final[int] = 256

_MANIFEST_NAME: Final[str] = "FONTS.json"


class LayoutEngine(StrEnum):
    """Pillow's text layout engine, chosen by configuration and passed explicitly (§4.4).

    ``basic`` applies no kerning and no ``calt``/``liga``; ``raqm`` shapes with HarfBuzz and
    needs ``libraqm`` and ``libfribidi`` at runtime. The owner chooses between them from the
    M1 specimen sheet.
    """

    BASIC = "basic"
    RAQM = "raqm"

    @property
    def pillow(self) -> ImageFont.Layout:
        return ImageFont.Layout.RAQM if self is LayoutEngine.RAQM else ImageFont.Layout.BASIC


@dataclass(frozen=True, slots=True)
class FontFace:
    """One vendored font file, as ``FONTS.json`` describes it."""

    id: str
    family: str
    file: str
    sha256: str
    licence: str
    licence_file: str
    source_url: str
    axes_default: Mapping[str, float]
    glyph_aliases: Mapping[str, str]
    roles: tuple[str, ...]

    @property
    def is_variable(self) -> bool:
        return bool(self.axes_default)


def fonts_root() -> Path:
    """The directory the vendored fonts live in, from a checkout or an installed wheel."""
    return Path(str(files(FONTS_PACKAGE)))


def _parse_face(raw: Mapping[str, object]) -> FontFace:
    aliases = raw.get("glyph_aliases") or {}
    axes = raw.get("axes_default") or {}
    roles = raw.get("roles") or []
    if not isinstance(aliases, dict) or not isinstance(axes, dict) or not isinstance(roles, list):
        raise TypeError(f"malformed FONTS.json entry: {raw.get('id')!r}")
    for source, target in aliases.items():
        if LEGAL_GLYPH_ALIASES.get(source) != target:
            raise ValueError(
                f"face {raw.get('id')!r} declares an illegal glyph alias {source!r} -> {target!r}; "
                "only ʻ -> ‘ and ʼ -> ’ are allowed (POSTCARD_SPEC §5.2)"
            )
    for tag in axes:
        if tag not in AXIS_NAMES:
            raise ValueError(f"face {raw.get('id')!r} names an unknown axis {tag!r}")
    return FontFace(
        id=str(raw["id"]),
        family=str(raw["family"]),
        file=str(raw["file"]),
        sha256=str(raw["sha256"]),
        licence=str(raw["licence"]),
        licence_file=str(raw["licence_file"]),
        source_url=str(raw["source_url"]),
        axes_default=MappingProxyType({str(k): float(v) for k, v in axes.items()}),
        glyph_aliases=MappingProxyType({str(k): str(v) for k, v in aliases.items()}),
        roles=tuple(str(role) for role in roles),
    )


@lru_cache(maxsize=1)
def font_registry() -> Mapping[str, FontFace]:
    """Every vendored face by id, read once from ``FONTS.json``."""
    document = json.loads((fonts_root() / _MANIFEST_NAME).read_text(encoding="utf-8"))
    faces = [_parse_face(entry) for entry in document["faces"]]
    registry = {item.id: item for item in faces}
    if len(registry) != len(faces):
        raise ValueError("FONTS.json lists a face id twice")
    return MappingProxyType(registry)


def verify_installed_fonts() -> tuple[str, ...]:
    """Every problem with the INSTALLED font set, or ``()`` (POSTCARD_SPEC M4, release verify).

    A wheel that shipped without ``assets/fonts`` (a packaging glob that missed a directory)
    imports cleanly and then fails every card at render time, on the worker, after payment.
    ``bayram-release verify`` calls this so that failure happens at deploy instead. Checks
    that each face in ``FONTS.json`` is present, matches its sha256, and has its licence
    file beside it. Never raises: a malformed manifest is reported as a problem.
    """
    problems: list[str] = []
    try:
        registry = font_registry()
    except Exception as exc:
        return (f"FONTS.json could not be read: {type(exc).__name__}: {exc}",)
    root = fonts_root()
    for item in registry.values():
        path = root / item.file
        if not path.is_file():
            problems.append(f"{item.id}: {item.file} is missing")
            continue
        if hashlib.sha256(path.read_bytes()).hexdigest() != item.sha256:
            problems.append(f"{item.id}: {item.file} does not match its sha256")
        if not (root / item.licence_file).is_file():
            problems.append(f"{item.id}: licence file {item.licence_file} is missing")
    return tuple(problems)


def face(face_id: str) -> FontFace:
    """The face called ``face_id``. ``KeyError`` for an unknown id is a programming error."""
    return font_registry()[face_id]


def _cmap_table(data: bytes) -> tuple[int, int]:
    (table_count,) = struct.unpack_from(">H", data, 4)
    for index in range(table_count):
        tag, _checksum, offset, length = struct.unpack_from(">4sIII", data, 12 + 16 * index)
        if tag == b"cmap":
            return offset, length
    raise ValueError("font has no cmap table")


def _format_12(data: bytes, start: int) -> set[int]:
    (group_count,) = struct.unpack_from(">I", data, start + 12)
    found: set[int] = set()
    for group in range(group_count):
        first, last, _glyph = struct.unpack_from(">III", data, start + 16 + 12 * group)
        found.update(range(first, last + 1))
    return found


def _format_4(data: bytes, start: int) -> set[int]:
    (segments_x2,) = struct.unpack_from(">H", data, start + 6)
    segments = segments_x2 // 2
    ends = struct.unpack_from(f">{segments}H", data, start + 14)
    starts = struct.unpack_from(f">{segments}H", data, start + 16 + segments_x2)
    deltas = struct.unpack_from(f">{segments}h", data, start + 16 + 2 * segments_x2)
    range_base = start + 16 + 3 * segments_x2
    range_offsets = struct.unpack_from(f">{segments}H", data, range_base)
    found: set[int] = set()
    for segment in range(segments):
        for code in range(starts[segment], ends[segment] + 1):
            if code == 0xFFFF:
                continue
            if range_offsets[segment] == 0:
                glyph = (code + deltas[segment]) & 0xFFFF
            else:
                at = (
                    range_base + 2 * segment + range_offsets[segment] + 2 * (code - starts[segment])
                )
                (glyph,) = struct.unpack_from(">H", data, at)
                if glyph:
                    glyph = (glyph + deltas[segment]) & 0xFFFF
            if glyph:
                found.add(code)
    return found


def parse_cmap(data: bytes) -> frozenset[int]:
    """Every code point a TrueType/OpenType font maps to a real glyph.

    Reads the Unicode subtables only (full repertoire first: 3/10 and 0/4 in format 12, then
    BMP: 3/1 and 0/3 in format 4), which is every subtable a Google Fonts file carries.
    """
    cmap_offset, _ = _cmap_table(data)
    (subtable_count,) = struct.unpack_from(">H", data, cmap_offset + 2)
    subtables: dict[tuple[int, int], int] = {}
    for index in range(subtable_count):
        platform, encoding, offset = struct.unpack_from(">HHI", data, cmap_offset + 4 + 8 * index)
        subtables[(platform, encoding)] = cmap_offset + offset
    for key in ((3, 10), (0, 4), (3, 1), (0, 3)):
        start = subtables.get(key)
        if start is None:
            continue
        (fmt,) = struct.unpack_from(">H", data, start)
        if fmt == 12:
            return frozenset(_format_12(data, start))
        if fmt == 4:
            return frozenset(_format_4(data, start))
    raise ValueError("font has no Unicode cmap subtable in format 4 or 12")


@lru_cache(maxsize=64)
def codepoints(face_id: str) -> frozenset[int]:
    """The code points ``face_id`` has a glyph for (its ``cmap``), parsed once per process."""
    return parse_cmap((fonts_root() / face(face_id).file).read_bytes())


def missing_characters(face_id: str, text: str) -> tuple[str, ...]:
    """Characters of ``text`` neither in the face's ``cmap`` nor reachable by a legal alias."""
    covered = codepoints(face_id)
    aliases = face(face_id).glyph_aliases
    missing: list[str] = []
    for character in dict.fromkeys(text):
        if ord(character) in covered:
            continue
        target = aliases.get(character)
        if target is not None and ord(target) in covered:
            continue
        missing.append(character)
    return tuple(missing)


def covers(face_id: str, text: str) -> bool:
    """True when every character of ``text`` can be drawn in ``face_id`` (§4.4 coverage)."""
    return not missing_characters(face_id, text)


def alias_for_drawing(face_id: str, text: str) -> str:
    """``text`` with this face's declared aliases applied where the face lacks the character.

    Called at draw time only. A face that has U+02BB draws U+02BB, alias or not.
    """
    aliases = face(face_id).glyph_aliases
    if not aliases:
        return text
    covered = codepoints(face_id)
    return "".join(
        aliases[character] if character in aliases and ord(character) not in covered else character
        for character in text
    )


def layout_engine_available(engine: LayoutEngine) -> bool:
    """Whether this Pillow can honour ``engine``. BASIC always can; RAQM needs libraqm."""
    return engine is LayoutEngine.BASIC or bool(features.check("raqm"))


@lru_cache(maxsize=FONT_CACHE_SIZE)
def get_font(
    face_id: str,
    size: int,
    axes: tuple[tuple[str, float], ...],
    engine: LayoutEngine,
) -> ImageFont.FreeTypeFont:
    """The face at ``size`` px with ``axes`` applied, cached per process (§4.7).

    ``axes`` overrides the face's ``axes_default`` by tag; a static face ignores it. Raises on
    a missing file or an unavailable engine: the caller (``render.render_card``) turns that
    into an ``Err``. Pillow would otherwise fall back from RAQM to BASIC **silently**, and the
    golden tests pin the engine, so an unavailable engine is refused rather than swapped.
    """
    if not layout_engine_available(engine):
        raise RuntimeError(f"layout engine {engine} is not available in this Pillow build")
    spec = face(face_id)
    path = fonts_root() / spec.file
    font = ImageFont.truetype(str(path), size, layout_engine=engine.pillow)
    if spec.is_variable:
        wanted = {**spec.axes_default, **dict(axes)}
        by_name = {AXIS_NAMES[tag]: value for tag, value in wanted.items()}
        values: list[float] = []
        for axis in font.get_variation_axes():
            name = axis["name"]
            value = by_name.get(name if isinstance(name, bytes) else str(name).encode(), None)
            low = float(axis["minimum"] or 0)
            high = float(axis["maximum"] or 0)
            chosen = float(axis["default"] or 0) if value is None else value
            values.append(min(max(chosen, low), high))
        font.set_variation_by_axes(values)
    return font
