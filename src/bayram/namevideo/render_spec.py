"""The name-video render child's input file and output contract (NEW_YEAR_NAME_VIDEO_SPEC §2.10).

``python -m bayram.namevideo.render_child --spec F --out D`` reads a :class:`VideoSpec` from
``F`` and writes :data:`VIDEO_NAME`, :data:`POSTER_NAME`, :data:`THUMB_NAME` and
:data:`RESULT_FILE_NAME` into ``D``. The spec travels in a file, never on argv, because it
carries the name.

On failure the child writes exactly one sanitised stderr line, read by
:func:`parse_failure_line`::

    <stage> <template_id|-> <ExceptionType>
    refused name|photo <reason>

**Light module** (§2.1): stdlib and ``bayram.cta.copy`` only, so the worker job can write the
spec and read the result without importing Pillow or the engine.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Final, Literal

from bayram.cta.copy import CTA_LOCALES, CtaLocale, CtaPosition

__all__ = [
    "EXIT_FAILED",
    "EXIT_OK",
    "REFUSED",
    "POSTER_NAME",
    "RESULT_FILE_NAME",
    "SPEC_FILE_NAME",
    "TEMPLATE_ID_RE",
    "THUMB_MAX_BYTES",
    "THUMB_NAME",
    "VIDEO_MAX_BYTES",
    "VIDEO_NAME",
    "ChildFailure",
    "RenderResult",
    "VideoSpec",
    "decode_result",
    "decode_spec",
    "encode_result",
    "encode_spec",
    "parse_failure_line",
]

SPEC_FILE_NAME: Final[str] = "spec.json"
RESULT_FILE_NAME: Final[str] = "result.json"
VIDEO_NAME: Final[str] = "video.mp4"
POSTER_NAME: Final[str] = "poster.jpg"
THUMB_NAME: Final[str] = "thumb.jpg"

#: A bigger video is a failed render (stage ``size``); Telegram's bot upload limit is 50 MB.
VIDEO_MAX_BYTES: Final[int] = 30 * 1024 * 1024
#: Telegram's limit for a ``sendVideo`` thumbnail.
THUMB_MAX_BYTES: Final[int] = 200 * 1024

EXIT_OK: Final[int] = 0
EXIT_FAILED: Final[int] = 2

#: The engine template-id shape. Identical to ``catalogue.TEMPLATE_ID_PATTERN`` (§2.3); kept
#: here too so this contract module depends on nothing but ``bayram.cta.copy``.
TEMPLATE_ID_RE: Final = re.compile(r"^[a-z][a-z0-9_]{1,23}$")
_LANG_RE: Final = re.compile(r"^[a-z]{2}$")
_VERSION_RE: Final = re.compile(r"^[A-Za-z0-9.]{1,16}$")
_PHOTO_FILE_RE: Final = re.compile(r"^photo\.(jpg|png|webp)$")
_SLUG_RE: Final = re.compile(r"^[a-z_]{1,32}$")
_EXCEPTION_RE: Final = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,60}$")
_POSITIONS: Final[frozenset[str]] = frozenset({"top", "bottom"})

#: The first token of a refusal line. Reserved: no stage may be called this.
REFUSED: Final[str] = "refused"
type RefusalKind = Literal["name", "photo"]

_SPEC_KEYS: Final[frozenset[str]] = frozenset(
    {
        "template_id",
        "template_version",
        "lang",
        "name",
        "photo_file",
        "cta_position",
        "cta_locale",
        "ffmpeg_binary",
        "root",
    }
)
_RESULT_KEYS: Final[frozenset[str]] = frozenset(
    {
        "photo_used",
        "duration_ms",
        "width",
        "height",
        "engine_key",
        "display_matches",
        "tts_probe",
        "tts_calls",
        "tts_fallbacks",
    }
)


@dataclass(frozen=True, slots=True)
class VideoSpec:
    """One video to render. ``name`` is the predicted engine display (§2.8 step 4)."""

    template_id: str
    template_version: str
    lang: str
    name: str
    #: A file NAME inside the spec's directory (``photo.jpg|png|webp``), never a path.
    photo_file: str | None
    cta_position: CtaPosition
    cta_locale: CtaLocale
    #: ``settings.ffmpeg_binary``: the product's own ffmpeg calls (overlay, poster, probe).
    ffmpeg_binary: str
    #: The engine asset root (``namevideo_root(settings)``), absolute.
    root: str


def encode_spec(spec: VideoSpec) -> str:
    """The JSON text of ``spec`` (UTF-8, the name unescaped)."""
    body: dict[str, Any] = {
        "template_id": spec.template_id,
        "template_version": spec.template_version,
        "lang": spec.lang,
        "name": spec.name,
        "photo_file": spec.photo_file,
        "cta_position": spec.cta_position,
        "cta_locale": spec.cta_locale,
        "ffmpeg_binary": spec.ffmpeg_binary,
        "root": spec.root,
    }
    return json.dumps(body, ensure_ascii=False)


def _str(raw: dict[str, Any], key: str, pattern: re.Pattern[str] | None = None) -> str:
    value = raw[key]
    if not isinstance(value, str) or not value:
        raise ValueError(f"spec {key}")
    if pattern is not None and pattern.fullmatch(value) is None:
        raise ValueError(f"spec {key}")
    return value


def decode_spec(text: str) -> VideoSpec:
    """Parse :func:`encode_spec` output. ``ValueError`` (with no name in it) when malformed."""
    raw = json.loads(text)
    if not isinstance(raw, dict) or set(raw) != _SPEC_KEYS:
        raise ValueError("spec keys")
    photo_file = raw["photo_file"]
    if photo_file is not None and (
        not isinstance(photo_file, str) or _PHOTO_FILE_RE.fullmatch(photo_file) is None
    ):
        raise ValueError("spec photo_file")
    position = raw["cta_position"]
    if position not in _POSITIONS:
        raise ValueError("spec cta_position")
    locale = raw["cta_locale"]
    if locale not in CTA_LOCALES:
        raise ValueError("spec cta_locale")
    return VideoSpec(
        template_id=_str(raw, "template_id", TEMPLATE_ID_RE),
        template_version=_str(raw, "template_version", _VERSION_RE),
        lang=_str(raw, "lang", _LANG_RE),
        name=_str(raw, "name"),
        photo_file=photo_file,
        cta_position=position,
        cta_locale=locale,
        ffmpeg_binary=_str(raw, "ffmpeg_binary"),
        root=_str(raw, "root"),
    )


@dataclass(frozen=True, slots=True)
class RenderResult:
    """What a successful child reports in ``result.json``. Never contains the name."""

    photo_used: bool
    duration_ms: int
    width: int
    height: int
    #: ``Rendered.key``: diagnostic only, never logged (it hashes the name).
    engine_key: str | None
    #: ``Rendered.display == spec.name``; a mismatch is delivered but never cached (§2.9).
    display_matches: bool
    #: The ``speak_name`` observer was installed (§2.10 step 3).
    tts_probe: bool
    tts_calls: int
    #: ``speak_name`` calls that returned ``None`` (the template used its fixed line).
    tts_fallbacks: int


def encode_result(result: RenderResult) -> str:
    return json.dumps(
        {
            "photo_used": result.photo_used,
            "duration_ms": result.duration_ms,
            "width": result.width,
            "height": result.height,
            "engine_key": result.engine_key,
            "display_matches": result.display_matches,
            "tts_probe": result.tts_probe,
            "tts_calls": result.tts_calls,
            "tts_fallbacks": result.tts_fallbacks,
        }
    )


def _bool(raw: dict[str, Any], key: str) -> bool:
    value = raw[key]
    if not isinstance(value, bool):
        raise ValueError(f"result {key}")  # noqa: TRY004 - one documented error for any bad field
    return value


def _int(raw: dict[str, Any], key: str) -> int:
    value = raw[key]
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"result {key}")
    return int(value)


def decode_result(text: str) -> RenderResult:
    """Parse :func:`encode_result` output. ``ValueError`` when malformed."""
    raw = json.loads(text)
    if not isinstance(raw, dict) or set(raw) != _RESULT_KEYS:
        raise ValueError("result keys")
    engine_key = raw["engine_key"]
    if engine_key is not None and not isinstance(engine_key, str):
        raise ValueError("result engine_key")
    return RenderResult(
        photo_used=_bool(raw, "photo_used"),
        duration_ms=_int(raw, "duration_ms"),
        width=_int(raw, "width"),
        height=_int(raw, "height"),
        engine_key=engine_key,
        display_matches=_bool(raw, "display_matches"),
        tts_probe=_bool(raw, "tts_probe"),
        tts_calls=_int(raw, "tts_calls"),
        tts_fallbacks=_int(raw, "tts_fallbacks"),
    )


@dataclass(frozen=True, slots=True)
class ChildFailure:
    """The child's failure line.

    For a refusal: ``stage == "refused"``, ``template_id`` is ``"name"`` or ``"photo"`` (the
    refused input) and ``detail`` the reason slug. Otherwise ``template_id`` is the template
    (or ``"-"``) and ``detail`` the exception type name. Use :attr:`refusal` to tell them apart.
    """

    stage: str
    template_id: str
    detail: str

    @property
    def refusal(self) -> RefusalKind | None:
        if self.stage != REFUSED:
            return None
        return "name" if self.template_id == "name" else "photo"


def parse_failure_line(stderr: bytes | str) -> ChildFailure | None:
    """The child's failure line, or ``None`` when ``stderr`` is not exactly one such line.

    ``refused`` is checked FIRST: ``refused name too_long_for_template`` would otherwise also
    match the generic shape (``name`` is a valid template id) and map to a generic failure.
    """
    text = stderr.decode("utf-8", "replace") if isinstance(stderr, bytes) else stderr
    parts = text.strip().split(" ")
    if len(parts) != 3 or "\n" in text.strip():
        return None
    first, second, third = parts
    if first == REFUSED:
        if second not in ("name", "photo") or _SLUG_RE.fullmatch(third) is None:
            return None
        return ChildFailure(REFUSED, second, third)
    if _SLUG_RE.fullmatch(first) is None:
        return None
    if second != "-" and TEMPLATE_ID_RE.fullmatch(second) is None:
        return None
    if _EXCEPTION_RE.fullmatch(third) is None:
        return None
    return ChildFailure(first, second, third)
