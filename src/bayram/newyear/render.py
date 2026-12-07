"""Per-order rendering: validate the name, draw the dynamic segments, stream-copy the rest.

Layout on disk (outside git, ``BAYRAM_NEWYEAR_ROOT`` or ``var/newyear``)::

    plates/<template>/                    source stills + music (build input)
    masters/<template>/<version>/<lang>/  static segments + audio.m4a (build output)
"""

from __future__ import annotations

import hashlib
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

from bayram.contracts import Language, NameStrategy, is_ok
from bayram.names.resolve import resolve_name
from bayram.names.script import detect_script
from bayram.newyear.photo import load_portrait
from bayram.newyear.templates import TEMPLATES, Template
from bayram.newyear.typeset import FONT_DISPLAY, FONT_SERIF, covers
from bayram.newyear.video import assemble

__all__ = ["NameRefused", "build_master", "cache_key", "prepare_name", "render"]


class NameRefused(ValueError):  # noqa: N818 — a refusal, not an error, in the bot copy
    """The name cannot be used for this template. ``reason`` is a stable slug for the bot copy."""

    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason


def prepare_name(raw: str) -> str:
    """The display spelling, or :class:`NameRefused`. Reuses the bot's name rules
    (``bayram.names.resolve``) and adds the two this product needs: one script per name
    (mixed Latin/Cyrillic is the classic filter-dodge) and font coverage."""
    result = resolve_name(
        raw, candidate_order=(NameStrategy.CANONICAL,), ui_language=Language.UZ_LATN
    )
    if not is_ok(result):
        error = result.error
        raise NameRefused(str(error.context.get("reason", "invalid")), str(error))
    display = result.value.display
    if detect_script(display).is_mixed:
        raise NameRefused("mixed_script", display)
    if not (covers(FONT_DISPLAY, display) and covers(FONT_SERIF, display)):
        raise NameRefused("unsupported_character", display)
    return display


def cache_key(template_id: str, version: str, lang: str, display: str) -> str:
    digest = hashlib.sha256(display.encode("utf-8")).hexdigest()[:24]
    return f"{template_id}:{version}:{lang}:{digest}"


def _template(template_id: str) -> Template:
    try:
        return TEMPLATES[template_id]
    except KeyError as exc:
        raise ValueError(f"unknown template {template_id!r}") from exc


def _master_dir(root: Path, template_id: str, version: str, lang: str) -> Path:
    return root / "masters" / template_id / version / lang


def _cache(root: Path) -> Path:
    return root / "tts-cache"


def build_master(root: Path, template_id: str) -> list[Path]:
    """Build every static segment and the name-free audio for every language. Once per version."""
    tpl = _template(template_id)
    plates = root / "plates" / template_id
    built: list[Path] = []
    for lang in tpl.languages:
        built += tpl.build(plates, _master_dir(root, tpl.id, tpl.version, lang), lang, _cache(root))
    return built


@dataclass(frozen=True, slots=True)
class Rendered:
    path: Path
    display: str
    #: The reuse key for a name-only video; ``None`` when a photo was used — a video with
    #: someone's face is never served to another order.
    key: str | None
    photo_used: bool = False


def render(
    root: Path,
    template_id: str,
    lang: str,
    raw_name: str,
    out: Path,
    *,
    photo: Path | bytes | None = None,
) -> Rendered:
    """Render one order to ``out``. Raises :class:`NameRefused` for an unusable name and
    :class:`bayram.newyear.photo.PhotoRefused` for an unusable photo.

    ``photo`` is optional; a template without a photo slot (``takes_photo``) ignores it.
    """
    tpl = _template(template_id)
    portrait = load_portrait(photo).image if photo is not None and tpl.takes_photo else None
    if lang not in tpl.languages:
        raise ValueError(f"{template_id} has no {lang!r} master")
    display = prepare_name(raw_name)
    layout = tpl.layout(display)
    if layout is None:
        raise NameRefused("too_long_for_template", display)
    master = _master_dir(root, tpl.id, tpl.version, lang)
    key = cache_key(tpl.id, tpl.version, lang, display)
    seed = int(hashlib.sha256(display.encode()).hexdigest()[:8], 16)
    work = Path(tempfile.mkdtemp(prefix="ny-"))
    try:
        segments, audio = tpl.render_order(
            display, layout, root / "plates" / tpl.id, master, work, lang,
            seed=seed, cache=_cache(root), photo=portrait,
        )  # fmt: skip
        missing = [s for s in segments if not s.exists()]
        if missing:
            raise FileNotFoundError(f"master segments missing (run build): {missing}")
        assemble(segments, audio, out)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if portrait is not None:
        return Rendered(path=out, display=display, key=None, photo_used=True)
    return Rendered(path=out, display=display, key=key)
