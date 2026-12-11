"""A fake name-video asset root built in ``tmp_path`` (shared by the offer, service and job tests)."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from bayram.namevideo.catalogue import CATALOGUE


def write_root(
    root: Path,
    templates: Mapping[str, Mapping[str, Any]] | None = None,
    *,
    skip_master: Iterable[tuple[str, str]] = (),
    skip_preview: Iterable[tuple[str, str]] = (),
    skip_plates: Iterable[str] = (),
) -> Path:
    """An asset root whose manifest names ``templates`` (default: the first two catalogue
    entries, ``uz`` + ``ru``, photo, spoken). Every master, plate and preview file exists unless
    listed in a ``skip_*`` argument."""
    if templates is None:
        templates = {
            item.id: {"version": "v1", "languages": ["uz", "ru"], "takesPhoto": True}
            for item in CATALOGUE[:2]
        }
    masters_skipped = set(skip_master)
    previews_skipped = set(skip_preview)
    plates_skipped = set(skip_plates)
    previews = root / "previews"
    previews.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, Any] = {"schema": 1, "generatedAt": None, "templates": {}}
    for template_id, raw in templates.items():
        version = str(raw.get("version", "v1"))
        languages = list(raw.get("languages", ["uz"]))
        if template_id not in plates_skipped:
            (root / "plates" / template_id).mkdir(parents=True, exist_ok=True)
        pairs: dict[str, Any] = {}
        for lang in languages:
            if (template_id, lang) not in masters_skipped:
                master = root / "masters" / template_id / version / lang
                master.mkdir(parents=True, exist_ok=True)
                (master / "hook.mp4").write_bytes(b"mp4")
            pair: dict[str, Any] = {}
            for ext in ("mp4", "jpg"):
                body = f"{template_id}-{lang}-{ext}".encode()
                sha = hashlib.sha256(body).hexdigest()
                name = f"{template_id}-{version}-{lang}-{sha[:8]}.{ext}"
                if (template_id, lang) not in previews_skipped:
                    (previews / name).write_bytes(body)
                pair[ext] = {"file": name, "sha256": sha, "bytes": len(body)}
            pairs[lang] = pair
        entry = {
            "version": version,
            "languages": languages,
            "takesPhoto": bool(raw.get("takesPhoto", True)),
            "previews": pairs,
        }
        if "speaksName" in raw:
            entry["speaksName"] = raw["speaksName"]
        manifest["templates"][template_id] = entry
    (previews / "PREVIEWS.json").write_text(json.dumps(manifest), encoding="utf-8")
    return root
