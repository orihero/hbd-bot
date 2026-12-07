"""``python -m bayram.i18n.export`` — the shared copy the web SPA ships (BUILD_PLAN §4.7)."""

from __future__ import annotations

import json
from pathlib import Path
from types import MappingProxyType

import pytest

from bayram.contracts import Language
from bayram.i18n.catalog import SUPPORTED_LANGUAGES, Catalog, load_catalogs
from bayram.i18n.export import (
    DEFAULT_OUT_DIR,
    EXPORTED_PREFIXES,
    export_catalog,
    main,
    strip_telegram_html,
    write_exports,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


def _catalog(entries: dict[str, object]) -> Catalog:
    return Catalog(language=Language.EN, entries=MappingProxyType(entries))  # type: ignore[arg-type]


def test_telegram_html_is_stripped_and_entities_unescaped() -> None:
    assert strip_telegram_html('<b>Hi</b> {name} &amp; <a href="https://x">co</a>') == (
        "Hi {name} & co"
    )


def test_placeholders_and_plain_angle_free_text_are_kept_verbatim() -> None:
    assert strip_telegram_html("From {price} soʻm — {count}") == "From {price} soʻm — {count}"


def test_only_allow_listed_prefixes_are_exported() -> None:
    catalog = _catalog(
        {
            "web.landing.cta": "Go",
            "genre.pop": "Pop",
            "error.payment_failed": "<b>secret bot copy</b>",
            "payment.instructions": "bot only",
        }
    )
    assert export_catalog(catalog) == {"genre.pop": "Pop", "web.landing.cta": "Go"}


def test_plural_entries_stay_objects_and_lose_their_markup() -> None:
    catalog = _catalog({"web.count": {"one": "<i>{count}</i> song", "other": "{count} songs"}})
    assert export_catalog(catalog) == {
        "web.count": {"one": "{count} song", "other": "{count} songs"}
    }


def test_every_shipped_language_exports_the_web_namespace() -> None:
    catalogs = load_catalogs()
    for language in SUPPORTED_LANGUAGES:
        exported = export_catalog(catalogs[language])
        assert "web.landing.cta" in exported, language
        assert all(key.startswith(EXPORTED_PREFIXES) for key in exported)
        assert not any("<" in json.dumps(value) for value in exported.values())


def test_teachers_day_is_never_exported() -> None:
    # The occasion was removed on purpose; only the legacy enum value remains.
    for catalog in load_catalogs().values():
        assert not any("teacher" in key for key in export_catalog(catalog))


def test_write_then_check_round_trips(tmp_path: Path) -> None:
    written = write_exports(tmp_path)
    assert sorted(p.name for p in written) == sorted(f"{lang.value}.json" for lang in Language)
    assert write_exports(tmp_path, check=True) == []
    (tmp_path / "en.json").write_text("{}\n", encoding="utf-8")
    assert write_exports(tmp_path, check=True) == [tmp_path / "en.json"]


def test_check_writes_nothing_and_exits_one_when_stale(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "generated"
    assert main(["--out", str(out), "--check"]) == 1
    assert not out.exists()
    assert "stale" in capsys.readouterr().err
    assert main(["--out", str(out)]) == 0
    assert main(["--out", str(out), "--check"]) == 0


def test_the_checked_in_export_is_current() -> None:
    # The same check CI runs: a catalogue edit without a re-export fails here first.
    assert write_exports(REPO_ROOT / DEFAULT_OUT_DIR, check=True) == []
