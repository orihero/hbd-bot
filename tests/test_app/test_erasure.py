"""``bayram.app.erasure.forget_account``: every arm runs, the first ``Err`` is reported.

WEB_AND_MINI_APP_BUILD_PLAN §4.1 (R1 item 5). The bot's ``/forget`` suites
(``test_commands``, ``test_support``, ``test_onboarding``) pin the behaviour through the
command; these drive the entry point directly, the way the web account page will.
"""

from __future__ import annotations

import pytest

import bayram.bot.ports as bot_ports
from bayram.app.erasure import (
    AccountEraser,
    ErasureArm,
    ErasurePorts,
    SupportTicketEraser,
    forget_account,
)
from bayram.contracts import Err, Result, err, ok
from bayram.errors import StorageError

pytestmark = pytest.mark.anyio


class _Store:
    def __init__(self, log: list[str], name: str, answer: Result[None] | None = None) -> None:
        self._log = log
        self._name = name
        self._answer = answer if answer is not None else ok(None)

    async def forget(self, telegram_user_id: int) -> Result[None]:
        self._log.append(f"{self._name}:{telegram_user_id}")
        return self._answer


class _Tickets:
    def __init__(self, log: list[str], answer: Result[int] | None = None) -> None:
        self._log = log
        self._answer = answer if answer is not None else ok(2)

    async def forget_tickets(self, telegram_user_id: int) -> Result[int]:
        self._log.append(f"tickets:{telegram_user_id}")
        return self._answer


class _Arm:
    def __init__(self, log: list[str], name: str, answer: Result[None] | None = None) -> None:
        self._log = log
        self._name = name
        self._answer = answer if answer is not None else ok(None)

    @property
    def name(self) -> str:
        return self._name

    async def erase(self, telegram_user_id: int) -> Result[None]:
        self._log.append(f"{self._name}:{telegram_user_id}")
        return self._answer


async def test_every_arm_runs_in_order() -> None:
    log: list[str] = []
    ports = ErasurePorts(
        profiles=_Store(log, "profile"),
        credits=_Store(log, "credits"),
        tickets=_Tickets(log),
        extra_arms=(_Arm(log, "web_drafts"), _Arm(log, "share_links")),
    )
    assert await forget_account(9, ports) == ok(None)
    assert log == ["profile:9", "credits:9", "tickets:9", "web_drafts:9", "share_links:9"]


async def test_a_failing_arm_does_not_stop_the_rest_and_the_first_failure_is_reported() -> None:
    log: list[str] = []
    first = StorageError("profile store down")
    second = StorageError("ticket store down")
    ports = ErasurePorts(
        profiles=_Store(log, "profile", err(first)),
        credits=_Store(log, "credits"),
        tickets=_Tickets(log, err(second)),
        extra_arms=(_Arm(log, "web_sessions", err(StorageError("x"))),),
    )
    result = await forget_account(9, ports)
    assert isinstance(result, Err)
    assert result.error is first
    assert log == ["profile:9", "credits:9", "tickets:9", "web_sessions:9"]


async def test_a_failing_extra_arm_is_reported() -> None:
    log: list[str] = []
    failure = StorageError("share links down")
    result = await forget_account(
        9, ErasurePorts(extra_arms=(_Arm(log, "share_links", err(failure)),))
    )
    assert isinstance(result, Err)
    assert result.error is failure


async def test_unwired_ports_succeed() -> None:
    assert await forget_account(9, ErasurePorts()) == ok(None)


async def test_a_request_naming_nobody_touches_no_store() -> None:
    log: list[str] = []
    ports = ErasurePorts(
        profiles=_Store(log, "profile"),
        credits=_Store(log, "credits"),
        tickets=_Tickets(log),
        extra_arms=(_Arm(log, "web_drafts"),),
    )
    assert await forget_account(None, ports) == ok(None)
    assert log == []


def test_the_fakes_satisfy_the_ports_and_the_bot_shim_is_the_same_protocol() -> None:
    log: list[str] = []
    assert isinstance(_Store(log, "p"), AccountEraser)
    assert isinstance(_Tickets(log), SupportTicketEraser)
    assert isinstance(_Arm(log, "a"), ErasureArm)
    assert bot_ports.SupportTicketEraser is SupportTicketEraser
