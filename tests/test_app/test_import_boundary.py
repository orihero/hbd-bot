"""The application layer never loads a surface: no ``aiogram``, no ``fastapi``, no ``bayram.bot``.

WEB_AND_MINI_APP_BUILD_PLAN §4.1 (R1 item 6). ``bayram.app`` is what both the Telegram bot and
the web/Mini App API call; the moment it imports either surface, the other one inherits it.
Every module under ``src/bayram/app`` is discovered from the file tree (so a new module is
covered without editing this test) and imported in a FRESH interpreter, so another test's
imports cannot hide a regression.

This is a weaker rule than ``test_drafts_import_weight``, on purpose: ``app.lyrics.own`` and
the services may load the pipeline or the DB stack; only the draft and catalogue values must
stay that light.
"""

from __future__ import annotations

import json
import pkgutil
import subprocess
import sys

import bayram.app

_FORBIDDEN_ROOTS = ("aiogram", "fastapi", "starlette")


def _app_modules() -> list[str]:
    names = ["bayram.app"]
    names += [
        info.name for info in pkgutil.walk_packages(bayram.app.__path__, prefix="bayram.app.")
    ]
    return sorted(names)


_PROBE = """
import importlib, json, sys
names, roots = json.loads(sys.argv[1]), set(json.loads(sys.argv[2]))
for name in names:
    importlib.import_module(name)
forbidden = sorted(
    k for k in sys.modules
    if k.split(".")[0] in roots or k == "bayram.bot" or k.startswith("bayram.bot.")
)
print(json.dumps(forbidden))
"""


def test_the_module_list_is_not_empty() -> None:
    modules = _app_modules()
    for expected in (
        "bayram.app.erasure",
        "bayram.app.lyrics.service",
        "bayram.app.lyrics.own",
        "bayram.app.ordering.service",
        "bayram.app.checkout.service",
    ):
        assert expected in modules


def test_every_app_module_imports_without_a_surface() -> None:
    modules = _app_modules()
    out = subprocess.run(
        [sys.executable, "-c", _PROBE, json.dumps(modules), json.dumps(_FORBIDDEN_ROOTS)],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    assert json.loads(out) == []
