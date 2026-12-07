"""Importing the draft value must not drag in the pipeline, audio or DB stack.

WEB_AND_MINI_APP_BUILD_PLAN §4.1: the app layer is pure. ``bayram.app.drafts`` must not
re-export ``own_lyrics`` (it reaches ``bayram.pipeline``, whose package ``__init__`` loads
the worker, audio and DB models). Checked in a fresh interpreter so other tests' imports
cannot hide a regression.
"""

from __future__ import annotations

import subprocess
import sys

_PROBE = """
import sys
import bayram.app.drafts
import bayram.app.drafts.flow
import bayram.app.drafts.model
import bayram.app.drafts.validate
import bayram.app.catalog
import bayram.app.identity
heavy = sorted(
    k for k in sys.modules
    if k.split(".")[:2] in (["bayram", "pipeline"], ["bayram", "db"], ["bayram", "audio"],
                            ["bayram", "storage"], ["bayram", "bot"])
    or k == "aiogram" or k.startswith("aiogram.") or k == "sqlalchemy"
)
print(",".join(heavy))
"""


def test_the_draft_and_catalog_modules_import_without_the_pipeline_or_db() -> None:
    out = subprocess.run(
        [sys.executable, "-c", _PROBE], capture_output=True, text=True, check=True
    ).stdout.strip()
    assert out == ""
