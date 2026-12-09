"""The web API loads no bot, no runtime, no admin, no vendor adapter and no image library.

WEB_AND_MINI_APP_BUILD_PLAN §2: the most exposed process must not have the bot's or the
worker's machinery — or the credentials those load — in its address space. Every module under
``src/bayram/webapi`` is discovered from the tree and imported in a FRESH interpreter, so another
test's imports cannot hide a regression.
"""

from __future__ import annotations

import json
import pkgutil
import subprocess
import sys

import bayram.webapi

_FORBIDDEN_PREFIXES = (
    "aiogram",
    "PIL",
    "bayram.bot",
    "bayram.runtime",
    "bayram.admin",
    "bayram.providers",
    "bayram.pipeline",
    "bayram.payme.app",
    "bayram.payme.container",
)

_PROBE = """
import importlib, json, sys
names, prefixes = json.loads(sys.argv[1]), json.loads(sys.argv[2])
for name in names:
    importlib.import_module(name)
print(json.dumps(sorted(
    k for k in sys.modules if any(k == p or k.startswith(p + ".") for p in prefixes)
)))
"""


def _webapi_modules() -> list[str]:
    names = ["bayram.webapi"]
    names += [
        info.name for info in pkgutil.walk_packages(bayram.webapi.__path__, prefix="bayram.webapi.")
    ]
    return sorted(names)


def test_the_module_list_covers_the_process() -> None:
    modules = _webapi_modules()
    for expected in (
        "bayram.webapi.app",
        "bayram.webapi.boot",
        "bayram.webapi.container",
        "bayram.webapi.routers.health",
        "bayram.webapi.routers.media",
    ):
        assert expected in modules


def test_no_webapi_module_loads_a_forbidden_package() -> None:
    out = subprocess.run(
        [
            sys.executable,
            "-c",
            _PROBE,
            json.dumps(_webapi_modules()),
            json.dumps(_FORBIDDEN_PREFIXES),
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    assert json.loads(out) == []
