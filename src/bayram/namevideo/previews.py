"""Generate the name-video gallery previews (NEW_YEAR_NAME_VIDEO_SPEC §2.7).

::

    python -m bayram.namevideo.previews --root R [--template ID ...] [--lang uz|ru ...]
                                        [--speak] [--check] [--sheet DIR] [--ffmpeg BIN]

For each template that is in the catalogue, in the engine's ``TEMPLATES`` and has a built
master, and each of its languages: render the catalogue's sample name with **no photo**, burn
in the CTA band exactly as a customer video gets it, then encode a 360x640 preview MP4 (at
most 1.5 MB; crf rises by 2 up to 36 until it fits) and a JPG poster taken from the template's
main scene at ``TemplateEntry.poster_at`` of its duration (not the end card, which looks the
same on every template). Files
go to ``<root>/previews/<id>-<version>-<lang>-<sha256[:8]>.{mp4,jpg}`` and are listed in
``<root>/previews/PREVIEWS.json`` (rewritten atomically), which is how light code learns the
engine's version, languages, photo support and whether the template speaks the name.

**No TTS by default**: the three ``BAYRAM_GEMINI_*`` key variables are removed from the
environment, so ``speak_name`` fails soft and the preview uses the template's fixed line (a
sample name already in the root's ``tts-cache`` is still spoken, for free). ``--speak`` keeps
the keys; it is a paid call per template and language, run by the owner on the host only.

``--check`` re-hashes every listed file and fails on drift, a missing file or the size budget;
it never encodes. ``--sheet DIR`` also writes an 8-frame contact sheet per template and
language so a human can check the band covers no face or name (§9 R6).

**Heavy module**: the engine, Pillow, ffmpeg. Run by hand, never by the bot or worker.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final

from bayram.cta.copy import cta_locale_for_video
from bayram.namevideo.catalogue import CATALOGUE, TemplateEntry

__all__ = [
    "MANIFEST_NAME",
    "MANIFEST_SCHEMA",
    "MP4_BUDGET_BYTES",
    "PREVIEW_FILE_PATTERN",
    "PREVIEWS_DIRNAME",
    "TTS_ENV_VARS",
    "check",
    "generate",
    "main",
    "preview_filename",
    "read_manifest",
]

PREVIEWS_DIRNAME: Final[str] = "previews"
MANIFEST_NAME: Final[str] = "PREVIEWS.json"
MANIFEST_SCHEMA: Final[int] = 1

#: ``<id>-<version>-<lang>-<sha8>.<ext>``; the version is the engine's free-form string.
PREVIEW_FILE_PATTERN: Final = re.compile(
    r"^[a-z][a-z0-9_]{1,23}-[A-Za-z0-9.]{1,16}-[a-z]{2}-[0-9a-f]{8}\.(mp4|jpg)$"
)
_VERSION_PATTERN: Final = re.compile(r"^[A-Za-z0-9.]{1,16}$")

PREVIEW_SIZE: Final[tuple[int, int]] = (360, 640)
PREVIEW_CRF: Final[int] = 30
_MAX_CRF: Final[int] = 36
MP4_BUDGET_BYTES: Final[int] = 1_500_000
JPG_QUALITY: Final[int] = 82
SHEET_FRAMES: Final[int] = 8
SHEET_TILE: Final[tuple[int, int]] = (180, 320)

#: Removed from ``os.environ`` unless ``--speak`` (the engine reads its keys from there).
TTS_ENV_VARS: Final[tuple[str, ...]] = (
    "BAYRAM_GEMINI_TTS_API_KEYS",
    "BAYRAM_GEMINI_API_KEYS",
    "BAYRAM_GEMINI_API_KEY",
)


class PreviewError(RuntimeError):
    """A preview could not be produced (ffmpeg failed, or it never fit the size budget)."""


@dataclass(frozen=True, slots=True)
class _Built:
    mp4: str
    jpg: str
    speaks: bool


def preview_filename(template_id: str, version: str, lang: str, sha256: str, ext: str) -> str:
    return f"{template_id}-{version}-{lang}-{sha256[:8]}.{ext}"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _file_entry(path: Path) -> dict[str, Any]:
    return {"file": path.name, "sha256": _sha256(path), "bytes": path.stat().st_size}


def read_manifest(previews_dir: Path) -> dict[str, Any]:
    """The manifest, or an empty one when it is absent. ``ValueError`` when malformed."""
    path = previews_dir / MANIFEST_NAME
    if not path.is_file():
        return {"schema": MANIFEST_SCHEMA, "generatedAt": None, "templates": {}}
    body = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(body, dict) or body.get("schema") != MANIFEST_SCHEMA:
        raise ValueError("manifest schema")
    if not isinstance(body.get("templates"), dict):
        raise ValueError("manifest templates")  # noqa: TRY004 - one documented error
    return body


def _write_manifest(previews_dir: Path, body: Mapping[str, Any]) -> None:
    tmp = previews_dir / (MANIFEST_NAME + ".tmp")
    tmp.write_text(json.dumps(body, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(previews_dir / MANIFEST_NAME)


def _master_built(root: Path, template_id: str, version: str, lang: str) -> bool:
    master = root / "masters" / template_id / version / lang
    return master.is_dir() and any(master.glob("*.mp4"))


def _run(argv: Sequence[str], *, timeout: float = 600.0) -> None:
    completed = subprocess.run(
        list(argv),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=timeout,
        check=False,
    )
    if completed.returncode != 0:
        raise PreviewError(f"ffmpeg exited {completed.returncode}")


def _encode_preview(src: Path, out: Path, ffmpeg: str) -> None:
    w, h = PREVIEW_SIZE
    crf = PREVIEW_CRF
    while True:
        _run(
            [
                ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(src),
                "-vf", f"scale={w}:{h}:flags=lanczos",
                "-c:v", "libx264", "-preset", "slow", "-crf", str(crf), "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", str(out),
            ]
        )  # fmt: skip
        if out.stat().st_size <= MP4_BUDGET_BYTES:
            return
        if crf >= _MAX_CRF:
            raise PreviewError("preview over the size budget")
        crf += 2


def _frame(video: Path, at: float, ffmpeg: str, out_png: Path) -> None:
    _run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{at:.3f}",
         "-i", str(video), "-frames:v", "1", str(out_png)],
        timeout=60,
    )  # fmt: skip


def poster_time_s(duration_ms: int, poster_at: float) -> float:
    """The gallery poster's timestamp: ``poster_at`` of the way in, clamped inside the video.

    Not the customer's poster (``render_child.POSTER_OFFSET_S``, the end card with THEIR name):
    a gallery tile has to show what the template looks like, and the end cards are alike.
    """
    seconds = duration_ms / 1000
    return min(max(0.0, seconds * poster_at), max(0.0, seconds - 0.1))


def _poster(
    video: Path, duration_ms: int, out: Path, ffmpeg: str, work: Path, *, poster_at: float
) -> None:
    from PIL import Image

    png = work / "poster.png"
    _frame(video, poster_time_s(duration_ms, poster_at), ffmpeg, png)
    with Image.open(png) as opened:
        image = opened.convert("RGB").resize(PREVIEW_SIZE, Image.Resampling.LANCZOS)
    image.save(out, "JPEG", quality=JPG_QUALITY, optimize=True)


def _sheet(video: Path, duration_ms: int, out: Path, ffmpeg: str, work: Path) -> None:
    from PIL import Image

    tw, th = SHEET_TILE
    sheet = Image.new("RGB", (tw * SHEET_FRAMES // 2, th * 2))
    for index in range(SHEET_FRAMES):
        at = duration_ms / 1000 * (index + 0.5) / SHEET_FRAMES
        png = work / f"sheet-{index}.png"
        _frame(video, at, ffmpeg, png)
        with Image.open(png) as opened:
            tile = opened.convert("RGB").resize(SHEET_TILE, Image.Resampling.LANCZOS)
        sheet.paste(tile, ((index % (SHEET_FRAMES // 2)) * tw, (index // (SHEET_FRAMES // 2)) * th))
    sheet.save(out, "PNG")


def _build_one(
    root: Path,
    entry: TemplateEntry,
    version: str,
    lang: str,
    previews_dir: Path,
    ffmpeg: str,
    sheet_dir: Path | None,
) -> _Built:
    from bayram.cta.overlay import apply_band
    from bayram.namevideo.render_child import install_tts_observer, probe_video
    from bayram.newyear import render as engine

    with tempfile.TemporaryDirectory(prefix="nvpreview-") as scratch:
        work = Path(scratch)
        observer = install_tts_observer()
        try:
            engine.render(root, entry.id, lang, entry.sample_names[lang], work / "raw.mp4")
        finally:
            observer.uninstall()
        branded = work / "branded.mp4"
        apply_band(
            work / "raw.mp4",
            branded,
            locale=cta_locale_for_video(lang),
            position=entry.cta_position,
            ffmpeg_binary=ffmpeg,
            workdir=work,
            timeout_s=600,
        )
        duration_ms, _w, _h = probe_video(branded, ffmpeg)
        mp4, jpg = work / "preview.mp4", work / "preview.jpg"
        _encode_preview(branded, mp4, ffmpeg)
        _poster(branded, duration_ms, jpg, ffmpeg, work, poster_at=entry.poster_at)
        if sheet_dir is not None:
            sheet_dir.mkdir(parents=True, exist_ok=True)
            _sheet(branded, duration_ms, sheet_dir / f"{entry.id}-{lang}.png", ffmpeg, work)
        names = []
        for path, ext in ((mp4, "mp4"), (jpg, "jpg")):
            name = preview_filename(entry.id, version, lang, _sha256(path), ext)
            shutil.copyfile(path, previews_dir / name)
            names.append(name)
        return _Built(mp4=names[0], jpg=names[1], speaks=observer.calls > 0)


def _prune(previews_dir: Path, manifest: Mapping[str, Any], template_ids: Sequence[str]) -> None:
    """Delete preview files of ``template_ids`` that the manifest no longer lists."""
    listed = {
        item["file"]
        for tpl in manifest["templates"].values()
        for files in tpl.get("previews", {}).values()
        for item in files.values()
    }
    for path in previews_dir.iterdir():
        if not PREVIEW_FILE_PATTERN.fullmatch(path.name) or path.name in listed:
            continue
        if _owner(path.name) in template_ids:
            path.unlink()


def _owner(file_name: str) -> str:
    # ids may contain "_" but never "-", so the id is everything before the first "-"
    return file_name.split("-", 1)[0]


def generate(
    root: Path,
    *,
    template_ids: Sequence[str] = (),
    langs: Sequence[str] = (),
    speak: bool = False,
    ffmpeg: str = "ffmpeg",
    sheet_dir: Path | None = None,
    log: Any = print,
) -> int:
    """Build previews and rewrite the manifest. Returns the number of failures."""
    from bayram.newyear.templates import TEMPLATES

    if not speak:
        for name in TTS_ENV_VARS:
            os.environ.pop(name, None)
    previews_dir = root / PREVIEWS_DIRNAME
    previews_dir.mkdir(parents=True, exist_ok=True)
    manifest = read_manifest(previews_dir)
    failures = 0
    touched: list[str] = []
    for entry in CATALOGUE:
        if template_ids and entry.id not in template_ids:
            continue
        template = TEMPLATES.get(entry.id)
        if template is None:
            log(f"{entry.id}: not in the engine, skipped")
            continue
        version = template.version
        if _VERSION_PATTERN.fullmatch(version) is None:
            log(f"{entry.id}: unsupported version string, skipped")
            failures += 1
            continue
        previous = manifest["templates"].get(entry.id)
        keep: dict[str, Any] = {}
        if isinstance(previous, dict) and previous.get("version") == version:
            keep = dict(previous.get("previews", {}))
        speaks = bool(previous.get("speaksName", False)) if keep and previous else False
        built_any = False
        for lang in template.languages:
            if langs and lang not in langs:
                continue
            if lang not in entry.sample_names:
                log(f"{entry.id}/{lang}: no sample name in the catalogue, skipped")
                continue
            if not _master_built(root, entry.id, version, lang):
                log(f"{entry.id}/{lang}: master not built, skipped")
                continue
            try:
                built = _build_one(root, entry, version, lang, previews_dir, ffmpeg, sheet_dir)
            except Exception as exc:
                log(f"{entry.id}/{lang}: FAILED ({type(exc).__name__})")
                failures += 1
                continue
            keep[lang] = {
                "mp4": _file_entry(previews_dir / built.mp4),
                "jpg": _file_entry(previews_dir / built.jpg),
            }
            speaks = speaks or built.speaks
            built_any = True
            log(f"{entry.id}/{lang}: {built.mp4} ({keep[lang]['mp4']['bytes']} B)")
        if not built_any and not keep:
            continue
        ordered = {lang: keep[lang] for lang in template.languages if lang in keep}
        manifest["templates"][entry.id] = {
            "version": version,
            "languages": list(ordered),
            "takesPhoto": bool(template.takes_photo),
            "speaksName": speaks,
            "previews": ordered,
        }
        touched.append(entry.id)
    manifest["schema"] = MANIFEST_SCHEMA
    manifest["generatedAt"] = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    _write_manifest(previews_dir, manifest)
    _prune(previews_dir, manifest, touched)
    return failures


def check(root: Path) -> list[str]:
    """Problems with the manifest and its files; empty when everything is in order."""
    previews_dir = root / PREVIEWS_DIRNAME
    try:
        manifest = read_manifest(previews_dir)
    except (OSError, ValueError) as exc:
        return [f"{MANIFEST_NAME} unreadable ({type(exc).__name__})"]
    if not (previews_dir / MANIFEST_NAME).is_file():
        return [f"{MANIFEST_NAME} missing"]
    problems: list[str] = []
    for template_id, body in sorted(manifest["templates"].items()):
        previews = body.get("previews", {}) if isinstance(body, dict) else {}
        if not previews:
            problems.append(f"{template_id}: no previews")
        for lang, files in sorted(previews.items()):
            for ext in ("mp4", "jpg"):
                item = files.get(ext) if isinstance(files, dict) else None
                if not isinstance(item, dict):
                    problems.append(f"{template_id}/{lang}: {ext} not listed")
                    continue
                name = str(item.get("file", ""))
                path = previews_dir / name
                if PREVIEW_FILE_PATTERN.fullmatch(name) is None:
                    problems.append(f"{template_id}/{lang}: bad file name {name!r}")
                elif not path.is_file():
                    problems.append(f"{template_id}/{lang}: {name} missing")
                elif _sha256(path) != item.get("sha256"):
                    problems.append(f"{template_id}/{lang}: {name} does not match its sha256")
                elif ext == "mp4" and path.stat().st_size > MP4_BUDGET_BYTES:
                    problems.append(f"{template_id}/{lang}: {name} over the size budget")
    return problems


def _default_root() -> Path:
    for name in ("BAYRAM_NAMEVIDEO_ROOT", "BAYRAM_NEWYEAR_ROOT"):
        value = os.environ.get(name)
        if value:
            return Path(value)
    return Path.cwd() / "var" / "newyear"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m bayram.namevideo.previews")
    parser.add_argument("--root", type=Path, default=None)
    parser.add_argument("--template", action="append", default=[])
    parser.add_argument("--lang", action="append", default=[])
    parser.add_argument("--speak", action="store_true", help="keep the TTS keys (paid calls)")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--sheet", type=Path, default=None)
    parser.add_argument("--ffmpeg", default="ffmpeg")
    args = parser.parse_args(argv)
    root: Path = (args.root or _default_root()).resolve()
    if args.check:
        problems = check(root)
        for problem in problems:
            print(problem, file=sys.stderr)
        print("previews: OK" if not problems else f"previews: {len(problems)} problem(s)")
        return 0 if not problems else 1
    failures = generate(
        root,
        template_ids=args.template,
        langs=args.lang,
        speak=args.speak,
        ffmpeg=args.ffmpeg,
        sheet_dir=args.sheet,
    )
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
