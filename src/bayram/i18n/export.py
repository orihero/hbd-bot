"""Export the shared copy to the web SPA: ``python -m bayram.i18n.export``.

WEB_AND_MINI_APP_BUILD_PLAN §4.7. ``locales/*.json`` is the one source for copy both surfaces
show — the ``web.*`` namespace and the shared enumerations (occasion, genre, voice and language
names). This writes ``webapp/src/i18n/generated/<language>.json``, which is checked in, and CI
re-runs it with ``--check`` so a catalogue edit without a re-export fails the gate.

What crosses into the browser bundle is decided here, not by the SPA:

* **Allow-listed prefixes only** (:data:`EXPORTED_PREFIXES`). Bot-only copy — error wording,
  payment instructions, delivery captions — stays out of the public bundle until a web screen
  needs it and its prefix is added on purpose.
* **Telegram HTML is stripped** (``<b>``, ``<i>``, ``<a href>``…) and its entities unescaped,
  because the SPA renders text, never markup. ``{placeholders}`` are kept verbatim.
* Plural entries stay objects of CLDR categories; the SPA picks the form with ``Intl``.

The output is deterministic (sorted keys, two-space indent, trailing newline), so ``--check``
is a byte comparison.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Final

from bayram.contracts import Language
from bayram.i18n.catalog import SUPPORTED_LANGUAGES, Catalog, Entry, load_catalogs

__all__ = [
    "DEFAULT_OUT_DIR",
    "EXPORTED_PREFIXES",
    "export_catalog",
    "main",
    "render_catalog",
    "strip_telegram_html",
    "write_exports",
]

#: Key prefixes the web bundle may carry. Adding one is a decision about what ships publicly.
EXPORTED_PREFIXES: Final[tuple[str, ...]] = (
    "web.",
    "common.",
    "language.",
    "occasion.",
    "genre.",
    "voice.",
)

#: Relative to the working directory, which is the repository root in CI and in ``make``.
DEFAULT_OUT_DIR: Final[Path] = Path("webapp") / "src" / "i18n" / "generated"

#: A Telegram HTML tag. Telegram's parse mode allows a small tag set with simple attributes,
#: and catalogue text never contains a literal ``<`` otherwise (it would have to be ``&lt;``).
_TAG: Final[re.Pattern[str]] = re.compile(r"</?[A-Za-z][A-Za-z0-9-]*(?:\s[^<>]*)?/?>")


def strip_telegram_html(text: str) -> str:
    """Remove Telegram HTML tags and unescape entities; ``{placeholders}`` are untouched."""
    return html.unescape(_TAG.sub("", text))


def _is_exported(key: str) -> bool:
    return key.startswith(EXPORTED_PREFIXES)


def _clean(entry: Entry) -> str | dict[str, str]:
    if isinstance(entry, str):
        return strip_telegram_html(entry)
    return {category: strip_telegram_html(form) for category, form in sorted(entry.items())}


def export_catalog(catalog: Catalog) -> dict[str, str | dict[str, str]]:
    """The allow-listed, HTML-free slice of one catalogue, keys sorted."""
    return {
        key: _clean(entry) for key, entry in sorted(catalog.entries.items()) if _is_exported(key)
    }


def render_catalog(catalog: Catalog) -> str:
    """The exact text written for one language."""
    return json.dumps(export_catalog(catalog), ensure_ascii=False, indent=2) + "\n"


def write_exports(
    out_dir: Path,
    catalogs: Mapping[Language, Catalog] | None = None,
    *,
    check: bool = False,
) -> list[Path]:
    """Write (or, with ``check``, compare) every language's export.

    Returns the paths written — or, under ``check``, the paths that are missing or differ from
    what would be written. Under ``check`` nothing on disk changes.
    """
    source = catalogs if catalogs is not None else load_catalogs()
    touched: list[Path] = []
    if not check:
        out_dir.mkdir(parents=True, exist_ok=True)
    for language in SUPPORTED_LANGUAGES:
        target = out_dir / f"{language.value}.json"
        rendered = render_catalog(source[language])
        if check:
            current = target.read_text(encoding="utf-8") if target.is_file() else None
            if current != rendered:
                touched.append(target)
            continue
        target.write_text(rendered, encoding="utf-8")
        touched.append(target)
    return touched


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point. Exit 1 under ``--check`` when the checked-in export is stale."""
    parser = argparse.ArgumentParser(
        prog="python -m bayram.i18n.export",
        description="Export the allow-listed shared copy to the web SPA.",
    )
    parser.add_argument(
        "--out", type=Path, default=DEFAULT_OUT_DIR, help=f"default: {DEFAULT_OUT_DIR}"
    )
    parser.add_argument(
        "--check", action="store_true", help="exit 1 if the export is stale; write nothing"
    )
    args = parser.parse_args(argv)
    out_dir: Path = args.out
    paths = write_exports(out_dir, check=args.check)
    if args.check:
        if paths:
            for path in paths:
                print(f"stale: {path}", file=sys.stderr)
            print("Run `python -m bayram.i18n.export` and commit the result.", file=sys.stderr)
            return 1
        print(f"i18n export is current ({out_dir})")
        return 0
    for path in paths:
        print(f"wrote {path}")
    return 0


if __name__ == "__main__":  # pragma: no cover - exercised through main()
    raise SystemExit(main())
