"""The web API's mirror list names every ``DomainSettings`` variable (13-webapi §2.1).

The web API reads the domain half of its configuration from its own dotenv, so each field the
bot's file sets must be copied over. A field missing from the list does not fail the boot — it
runs the web ledger or plan on different terms — so the list is pinned to the model here.
"""

from __future__ import annotations

from pathlib import Path

from bayram.config import DomainSettings

_REPO_ROOT = Path(__file__).resolve().parents[2]


def _expected_names() -> set[str]:
    return {f"BAYRAM_{name.upper()}" for name in DomainSettings.model_fields}


def test_the_env_example_mirror_block_names_every_domain_setting() -> None:
    # Arrange
    text = (_REPO_ROOT / ".env.example").read_text(encoding="utf-8")
    start = text.index("# MIRROR FROM THE BOT'S DOTENV")
    block = text[start : text.index("BAYRAM_RHMT_SECRET stays", start)]

    # Act
    missing = sorted(name for name in _expected_names() if name not in block)

    # Assert
    assert missing == []


def test_the_runbook_mirror_list_names_every_domain_setting() -> None:
    # Arrange
    text = (_REPO_ROOT / "docs" / "deployment" / "13-webapi.md").read_text(encoding="utf-8")
    start = text.index("### 2.1")
    section = text[start : text.index("### 2.2", start)]

    # Act
    missing = sorted(name for name in _expected_names() if f"`{name}`" not in section)

    # Assert
    assert missing == []
