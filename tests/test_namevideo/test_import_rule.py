"""The light name-video modules load nothing heavy (NEW_YEAR_NAME_VIDEO_SPEC §2.1, §7.2).

The webapi and the bot import them; the engine (``bayram.newyear``) imports Pillow and numpy at
module level and must only ever run inside a child process. Each module is imported in a FRESH
interpreter, so another test's imports cannot hide a regression.
"""

from __future__ import annotations

import json
import subprocess
import sys

import pytest

LIGHT_MODULES = (
    "bayram.namevideo",
    "bayram.namevideo.catalogue",
    "bayram.namevideo.offer",
    "bayram.namevideo.photo_intake",
    "bayram.namevideo.ports",
    "bayram.namevideo.policy",
    "bayram.namevideo.wire",
    "bayram.namevideo.service",
    "bayram.namevideo.queue",
    "bayram.namevideo.render_spec",
    "bayram.cta.copy",
)

FORBIDDEN_PREFIXES = (
    "PIL",
    "numpy",
    "cv2",
    "aiogram",
    "sqlalchemy",
    "bayram.db",
    "bayram.newyear",
)

_PROBE = """
import importlib, json, sys
importlib.import_module(sys.argv[1])
print(json.dumps(sorted(sys.modules)))
"""


@pytest.mark.parametrize("module", LIGHT_MODULES)
def test_a_light_module_loads_nothing_heavy(module: str) -> None:
    completed = subprocess.run(
        [sys.executable, "-c", _PROBE, module],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    loaded: list[str] = json.loads(completed.stdout)
    heavy = sorted(
        name
        for name in loaded
        if any(name == p or name.startswith(f"{p}.") for p in FORBIDDEN_PREFIXES)
    )
    assert heavy == [], f"{module} loaded {heavy}"


def test_the_package_init_imports_nothing() -> None:
    completed = subprocess.run(
        [sys.executable, "-c", _PROBE, "bayram.namevideo"],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    loaded: list[str] = json.loads(completed.stdout)
    assert [name for name in loaded if name.startswith("bayram.namevideo.")] == []
