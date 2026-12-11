"""Report what this host can render (NEW_YEAR_NAME_VIDEO_SPEC §2.5).

``python -m bayram.namevideo.preflight --root R [--json]`` prints, for every template in the
engine's ``TEMPLATES`` or in the catalogue::

    {"templates": [{"id", "engineVersion", "manifestVersion", "languages", "takesPhoto",
                    "inCatalogue", "offered", "problems": [...]}]}

with problems such as ``"master missing: uz"``, ``"manifest version v1 != engine v2"``,
``"not in catalogue"``, ``"preview missing: ru"``. It mirrors the offer rules (catalogue entry,
manifest entry, plates directory, a built master and both preview files per language) and adds
the one check light code cannot make: the manifest's version against the engine's. **Exit 0
always**: it reports, it does not gate. The worker runs it once at startup as a child process
and logs the result; the render child independently refuses a version mismatch.

**Heavy module**: imports the engine registry (Pillow, numpy).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Final

from bayram.namevideo.catalogue import CATALOGUE
from bayram.namevideo.previews import (
    PREVIEW_FILE_PATTERN,
    PREVIEWS_DIRNAME,
    _default_root,
    read_manifest,
)

__all__ = ["inspect", "main"]

_VERSION_PATTERN: Final = re.compile(r"^[A-Za-z0-9.]{1,16}$")


def _engine_templates() -> dict[str, Any]:
    from bayram.newyear.templates import TEMPLATES

    return dict(TEMPLATES)


def inspect(root: Path, engine: dict[str, Any] | None = None) -> dict[str, Any]:
    """The preflight report for ``root``. Never raises for a missing or broken tree."""
    engine = _engine_templates() if engine is None else engine
    previews_dir = root / PREVIEWS_DIRNAME
    manifest_problem: str | None = None
    try:
        manifest = read_manifest(previews_dir)["templates"]
        if not (previews_dir / "PREVIEWS.json").is_file():
            manifest_problem = "PREVIEWS.json missing"
    except (OSError, ValueError) as exc:
        manifest, manifest_problem = {}, f"PREVIEWS.json unreadable ({type(exc).__name__})"
    catalogue_ids = [entry.id for entry in CATALOGUE]
    ids = catalogue_ids + sorted(set(engine) - set(catalogue_ids))
    report: list[dict[str, Any]] = []
    for template_id in ids:
        problems: list[str] = []
        template = engine.get(template_id)
        listed = manifest.get(template_id) if isinstance(manifest, dict) else None
        listed = listed if isinstance(listed, dict) else None
        engine_version = getattr(template, "version", None)
        manifest_version = listed.get("version") if listed else None
        in_catalogue = template_id in catalogue_ids
        if not in_catalogue:
            problems.append("not in catalogue")
        if template is None:
            problems.append("not in engine")
        elif _VERSION_PATTERN.fullmatch(str(engine_version)) is None:
            problems.append("unsupported version string")
        if listed is None:
            problems.append(manifest_problem or "no previews in PREVIEWS.json")
        elif engine_version is not None and manifest_version != engine_version:
            problems.append(f"manifest version {manifest_version} != engine {engine_version}")
        if not (root / "plates" / template_id).is_dir():
            problems.append("plates missing")
        languages = list(getattr(template, "languages", ()) or ())
        offered_langs: list[str] = []
        for lang in languages:
            ok = True
            master = root / "masters" / template_id / str(engine_version) / lang
            if not (master.is_dir() and any(master.glob("*.mp4"))):
                problems.append(f"master missing: {lang}")
                ok = False
            previews = listed.get("previews") if listed else None
            files = previews.get(lang) if isinstance(previews, dict) else None
            for ext in ("mp4", "jpg"):
                item = files.get(ext) if isinstance(files, dict) else None
                name = item.get("file") if isinstance(item, dict) else None
                if (
                    not isinstance(name, str)
                    or PREVIEW_FILE_PATTERN.fullmatch(name) is None
                    or not (previews_dir / name).is_file()
                ):
                    problems.append(f"preview missing: {lang}")
                    ok = False
                    break
            if ok:
                offered_langs.append(lang)
        offered = (
            in_catalogue
            and template is not None
            and listed is not None
            and manifest_version == engine_version
            and (root / "plates" / template_id).is_dir()
            and bool(offered_langs)
        )
        report.append(
            {
                "id": template_id,
                "engineVersion": engine_version,
                "manifestVersion": manifest_version,
                "languages": offered_langs if offered else languages,
                "takesPhoto": bool(getattr(template, "takes_photo", False)),
                "inCatalogue": in_catalogue,
                "offered": offered,
                "problems": problems,
            }
        )
    return {"templates": report}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m bayram.namevideo.preflight")
    parser.add_argument("--root", type=Path, default=None)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    root: Path = (args.root or _default_root()).resolve()
    try:
        report = inspect(root)
    except Exception as exc:
        report = {"templates": [], "error": type(exc).__name__}
    if args.json:
        sys.stdout.write(json.dumps(report, ensure_ascii=False) + "\n")
    else:
        for item in report["templates"]:
            state = "offered" if item["offered"] else "NOT offered"
            print(f"{item['id']}: {state} {item['languages']} {'; '.join(item['problems'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
