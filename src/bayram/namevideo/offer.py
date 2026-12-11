"""What this host can render right now (NEW_YEAR_NAME_VIDEO_SPEC §2.5).

A template is offered **iff all** of these hold (filesystem only, never the engine):

1. it has a :class:`~bayram.namevideo.catalogue.TemplateEntry` in ``CATALOGUE``;
2. ``<root>/previews/PREVIEWS.json`` parses and has an entry for it;
3. ``<root>/plates/<id>/`` is a directory;
4. per manifest language: ``<root>/masters/<id>/<version>/<lang>/`` holds at least one
   ``*.mp4`` **and** both preview files exist. A language that fails is dropped; a template
   with no language left is not offered.

Any exception (missing root, bad JSON, permissions) yields :data:`EMPTY_OFFER` and one WARNING
per process — **a missing or half-built template is invisible, never an error** (§1 owner
decision 8). Engine facts (version, languages, photo slot, whether the name is spoken) come
from the manifest the previews CLI wrote from the engine's ``TEMPLATES``, so light code learns
them without importing the engine.

**Light module** (§2.1): stdlib, ``bayram.logging`` and the catalogue.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import Any, Final

from bayram.logging import get_logger
from bayram.namevideo.catalogue import CATALOGUE, VIDEO_LANG_PATTERN, TemplateEntry

__all__ = [
    "EMPTY_OFFER",
    "MANIFEST_NAME",
    "PREVIEWS_DIRNAME",
    "PREVIEW_FILE_PATTERN",
    "Offer",
    "OfferReader",
    "OfferedTemplate",
    "PreviewFile",
    "PreviewFiles",
]

_LOGGER = get_logger(__name__)

PREVIEWS_DIRNAME: Final[str] = "previews"
MANIFEST_NAME: Final[str] = "PREVIEWS.json"
_MANIFEST_SCHEMA: Final[int] = 1
#: ``<id>-<version>-<lang>-<sha8>.<ext>`` (identical to ``previews.PREVIEW_FILE_PATTERN``).
PREVIEW_FILE_PATTERN: Final = re.compile(
    r"^[a-z][a-z0-9_]{1,23}-[A-Za-z0-9.]{1,16}-[a-z]{2}-[0-9a-f]{8}\.(mp4|jpg)$"
)
_VERSION_PATTERN: Final = re.compile(r"^[A-Za-z0-9.]{1,16}$")
_SHA256_PATTERN: Final = re.compile(r"^[0-9a-f]{64}$")
_DEFAULT_TTL_S: Final[float] = 60.0

#: Logged once per process (§2.5).
_WARNED: set[str] = set()


@dataclass(frozen=True, slots=True)
class PreviewFile:
    """One preview file named in the manifest (what the webapi serves, §5.3)."""

    file: str
    sha256: str
    size_bytes: int
    mime: str


@dataclass(frozen=True, slots=True)
class PreviewFiles:
    """The preview pair of one template language: file NAMES inside ``<root>/previews/``."""

    mp4: str
    jpg: str
    mp4_sha256: str = ""
    jpg_sha256: str = ""


@dataclass(frozen=True, slots=True)
class OfferedTemplate:
    entry: TemplateEntry
    #: The engine ``Template.version``, from the manifest.
    version: str
    #: Offered languages, engine order.
    languages: tuple[str, ...]
    takes_photo: bool
    #: One per offered language.
    previews: Mapping[str, PreviewFiles]
    #: Whether the template SPEAKS the name (``yarim_tun`` only draws it). Copy only (§4.4).
    speaks_name: bool = True

    @property
    def id(self) -> str:
        return self.entry.id


@dataclass(frozen=True, slots=True)
class Offer:
    #: Catalogue order.
    templates: tuple[OfferedTemplate, ...]
    #: Every preview file named by an offered language, by file name (§5.3).
    preview_files: Mapping[str, PreviewFile] = field(default_factory=lambda: MappingProxyType({}))

    def get(self, template_id: str) -> OfferedTemplate | None:
        for template in self.templates:
            if template.entry.id == template_id:
                return template
        return None

    def neighbours(self, template_id: str) -> tuple[str, str]:
        """``(previous, next)`` over OFFERED ids, wrapping. An unknown id gets the first
        template's neighbours; an empty offer answers ``("", "")``."""
        ids = [template.entry.id for template in self.templates]
        if not ids:
            return ("", "")
        index = ids.index(template_id) if template_id in ids else 0
        return (ids[(index - 1) % len(ids)], ids[(index + 1) % len(ids)])

    def position(self, template_id: str) -> int:
        """1-based position among the offered templates; 0 when not offered."""
        for index, template in enumerate(self.templates, start=1):
            if template.entry.id == template_id:
                return index
        return 0

    def preview(self, file_name: str) -> PreviewFile | None:
        """A preview file the current manifest names for an offered language, else ``None``."""
        if PREVIEW_FILE_PATTERN.fullmatch(file_name) is None:
            return None
        return self.preview_files.get(file_name)

    def __bool__(self) -> bool:
        return bool(self.templates)


EMPTY_OFFER: Final[Offer] = Offer(templates=())


def _warn_once(reason: str, **context: object) -> None:
    if reason in _WARNED:
        return
    _WARNED.add(reason)
    _LOGGER.warning(
        "the name-video offer could not be read; no template is offered",
        extra={"event": "namevideo.offer.unreadable", "reason": reason, **context},
    )


def _file_entry(raw: object) -> tuple[str, str, int] | None:
    if not isinstance(raw, dict):
        return None
    name = raw.get("file")
    sha = raw.get("sha256")
    size = raw.get("bytes")
    if not isinstance(name, str) or PREVIEW_FILE_PATTERN.fullmatch(name) is None:
        return None
    if not isinstance(sha, str) or _SHA256_PATTERN.fullmatch(sha) is None:
        return None
    if isinstance(size, bool) or not isinstance(size, int) or size < 0:
        return None
    return name, sha, size


def _has_master(root: Path, template_id: str, version: str, lang: str) -> bool:
    directory = root / "masters" / template_id / version / lang
    if not directory.is_dir():
        return False
    return any(child.suffix == ".mp4" and child.is_file() for child in directory.iterdir())


def _read_offer(root: Path) -> Offer:
    previews_dir = root / PREVIEWS_DIRNAME
    manifest = json.loads((previews_dir / MANIFEST_NAME).read_text(encoding="utf-8"))
    if not isinstance(manifest, dict) or manifest.get("schema") != _MANIFEST_SCHEMA:
        raise ValueError("manifest schema")
    templates_raw = manifest.get("templates")
    if not isinstance(templates_raw, dict):
        raise ValueError("manifest templates")  # noqa: TRY004 - one documented error type
    offered: list[OfferedTemplate] = []
    files: dict[str, PreviewFile] = {}
    for catalogue_entry in CATALOGUE:
        raw: Any = templates_raw.get(catalogue_entry.id)
        template = _offered(root, previews_dir, catalogue_entry, raw, files)
        if template is not None:
            offered.append(template)
    return Offer(templates=tuple(offered), preview_files=MappingProxyType(files))


def _offered(
    root: Path,
    previews_dir: Path,
    entry: TemplateEntry,
    raw: object,
    files: dict[str, PreviewFile],
) -> OfferedTemplate | None:
    if not isinstance(raw, dict):
        return None
    version = raw.get("version")
    languages = raw.get("languages")
    previews = raw.get("previews")
    if not isinstance(version, str) or _VERSION_PATTERN.fullmatch(version) is None:
        return None
    if not isinstance(languages, list) or not isinstance(previews, dict):
        return None
    if not (root / "plates" / entry.id).is_dir():
        return None
    kept: list[str] = []
    pairs: dict[str, PreviewFiles] = {}
    found: dict[str, PreviewFile] = {}
    for lang in languages:
        if not isinstance(lang, str) or VIDEO_LANG_PATTERN.fullmatch(lang) is None:
            continue
        if lang in kept:
            continue
        pair = previews.get(lang)
        if not isinstance(pair, dict):
            continue
        mp4 = _file_entry(pair.get("mp4"))
        jpg = _file_entry(pair.get("jpg"))
        if mp4 is None or jpg is None:
            continue
        if not (mp4[0].endswith(".mp4") and jpg[0].endswith(".jpg")):
            continue
        if not ((previews_dir / mp4[0]).is_file() and (previews_dir / jpg[0]).is_file()):
            continue
        if not _has_master(root, entry.id, version, lang):
            continue
        kept.append(lang)
        pairs[lang] = PreviewFiles(mp4=mp4[0], jpg=jpg[0], mp4_sha256=mp4[1], jpg_sha256=jpg[1])
        found[mp4[0]] = PreviewFile(mp4[0], mp4[1], mp4[2], "video/mp4")
        found[jpg[0]] = PreviewFile(jpg[0], jpg[1], jpg[2], "image/jpeg")
    if not kept:
        return None
    files.update(found)
    speaks = raw.get("speaksName", True)
    return OfferedTemplate(
        entry=entry,
        version=version,
        languages=tuple(kept),
        takes_photo=raw.get("takesPhoto") is True,
        previews=MappingProxyType(pairs),
        speaks_name=speaks if isinstance(speaks, bool) else True,
    )


class OfferReader:
    """Reads the offer from the asset root, cached for ``ttl_s``. Constructed once per process.

    :meth:`current` is sync and cheap (a few ``stat`` calls at most once a minute) and NEVER
    raises, so the bot can call it at every menu draw (§2.13): a template rsynced onto the host
    appears without a restart.
    """

    __slots__ = ("_cached", "_clock", "_read_at", "_root", "_ttl_s")

    def __init__(
        self,
        root: Path,
        *,
        clock: Callable[[], float] = time.monotonic,
        ttl_s: float = _DEFAULT_TTL_S,
    ) -> None:
        self._root = root
        self._clock = clock
        self._ttl_s = ttl_s
        self._cached: Offer = EMPTY_OFFER
        self._read_at: float | None = None

    @property
    def root(self) -> Path:
        return self._root

    @property
    def previews_dir(self) -> Path:
        return self._root / PREVIEWS_DIRNAME

    def current(self) -> Offer:
        now = self._clock()
        if self._read_at is not None and now - self._read_at < self._ttl_s:
            return self._cached
        self._read_at = now
        try:
            self._cached = _read_offer(self._root)
        except Exception as exc:  # absent root, bad JSON, permissions: dark, never an error
            _warn_once(type(exc).__name__, detail=type(exc).__name__)
            self._cached = EMPTY_OFFER
        return self._cached
