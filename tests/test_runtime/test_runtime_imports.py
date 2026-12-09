"""The worker's render and resume modules do not load the bot's handler package.

WEB_AND_MINI_APP_BUILD_PLAN §4.3 item 7: ``runtime.jobs`` and ``runtime.render_resume`` used to
import ``ORDER_ID_KEY`` from ``bayram.bot.handlers.submitting`` (and the support jobs imported
the card and relay helpers from ``bayram.bot.handlers.support``), which loaded every router in
``bayram.bot.handlers``. The FSM keys now live in ``bayram.bot.fsm_keys`` and the support sends
in ``bayram.bot.support_relay``; the old import paths re-export them.

Each probe runs in a fresh interpreter, because in this one the handlers are already imported.
"""

from __future__ import annotations

import subprocess
import sys

import pytest

from bayram.bot import fsm_keys, support_relay
from bayram.bot.cleanup import (
    MENU_MESSAGE_ID_KEY,
    NOTICE_MESSAGE_IDS_KEY,
    PROGRESS_MESSAGE_ID_KEY,
    SCREEN_MESSAGE_ID_KEY,
    TRACKING_KEYS,
)
from bayram.bot.handlers import submitting
from bayram.bot.handlers import support as support_handlers


@pytest.mark.parametrize(
    "module",
    [
        "bayram.runtime.jobs",
        "bayram.runtime.render_resume",
        "bayram.runtime.render.telegram",
        "bayram.runtime.support_jobs",
        "bayram.runtime.payme_jobs",
    ],
)
def test_the_runtime_imports_no_bot_handler_module(module: str) -> None:
    # Arrange / Act
    probe = subprocess.run(
        [
            sys.executable,
            "-c",
            f"import sys; import {module}; "
            "print(sorted(m for m in sys.modules if m.startswith('bayram.bot.handlers')))",
        ],
        capture_output=True,
        text=True,
        check=True,
    )

    # Assert
    assert probe.stdout.strip() == "[]", probe.stdout


def test_the_fsm_key_module_is_a_leaf() -> None:
    # Arrange / Act
    probe = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys; before = set(sys.modules); import bayram.bot.fsm_keys; "
            "print(sorted(m for m in set(sys.modules) - before "
            "if m.startswith(('bayram', 'aiogram')) and m != 'bayram.bot.fsm_keys' "
            "and m not in ('bayram', 'bayram.bot')))",
        ],
        capture_output=True,
        text=True,
        check=True,
    )

    # Assert
    assert probe.stdout.strip() == "[]", probe.stdout


def test_the_old_import_paths_still_name_the_same_constants() -> None:
    # Assert — the moved constants are re-exported, identical, where callers already look
    assert submitting.ORDER_ID_KEY is fsm_keys.ORDER_ID_KEY == "order_id"
    assert submitting.PROGRESS_MESSAGE_ID_KEY is fsm_keys.PROGRESS_MESSAGE_ID_KEY
    assert PROGRESS_MESSAGE_ID_KEY == "progress_message_id"
    assert SCREEN_MESSAGE_ID_KEY is fsm_keys.SCREEN_MESSAGE_ID_KEY
    assert MENU_MESSAGE_ID_KEY is fsm_keys.MENU_MESSAGE_ID_KEY
    assert NOTICE_MESSAGE_IDS_KEY is fsm_keys.NOTICE_MESSAGE_IDS_KEY
    assert TRACKING_KEYS is fsm_keys.TRACKING_KEYS
    assert support_handlers.post_card is support_relay.post_card
    assert support_handlers.relay_text_for is support_relay.relay_text_for
    assert support_handlers.support_group_target is support_relay.support_group_target
