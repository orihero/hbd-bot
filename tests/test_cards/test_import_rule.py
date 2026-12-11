"""The light modules never load an image library, the bot, the ORM or the database layer
(NEW_YEAR_CARDS_SPEC §2.1, §7.1).

The webapi imports these modules, and the most exposed process must not carry Pillow or numpy
(§5.8). Each module is imported in a FRESH interpreter, so another test's imports cannot hide
a regression.
"""

from __future__ import annotations

import json
import subprocess
import sys

import pytest

LIGHT_MODULES = (
    "bayram.cards",
    "bayram.cards.catalogue",
    "bayram.cards.copy",
    "bayram.cards.text",
    "bayram.cards.ports",
    "bayram.cards.policy",
    "bayram.cards.wire",
    "bayram.cards.service",
    "bayram.cards.queue",
    "bayram.cards.render_spec",
)

FORBIDDEN_PREFIXES = ("PIL", "numpy", "aiogram", "sqlalchemy", "bayram.db")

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
        [sys.executable, "-c", _PROBE, "bayram.cards"],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    loaded: list[str] = json.loads(completed.stdout)
    assert [name for name in loaded if name.startswith("bayram.cards.")] == []
