"""The web limiter's windows and keys, and Turnstile's three outcomes over ``siteverify``.

WEB_AND_MINI_APP_BUILD_PLAN §2 ("Turnstile + fail-closed limiter on web").
"""

from __future__ import annotations

import json
from datetime import timedelta

import httpx
import pytest

from bayram.contracts import is_err, is_ok
from bayram.webapi.limiter import LimitRule, WebLimiter, WebLyricBudget, lyric_subjects
from bayram.webapi.turnstile import HttpTurnstileVerifier, TurnstileOutcome
from tests.conftest import FIXED_NOW
from tests.test_webapi.conftest import FakeCounters

_RULE = LimitRule(name="test", limit=2, window=timedelta(minutes=1))


async def test_a_rule_allows_its_limit_then_refuses_until_the_window_turns() -> None:
    limiter = WebLimiter(FakeCounters())
    pairs = (("vis:a", _RULE),)

    verdicts = [await limiter.check(pairs, now=FIXED_NOW) for _ in range(3)]
    later = await limiter.check(pairs, now=FIXED_NOW + timedelta(minutes=1))

    assert [v.value.is_allowed for v in verdicts if is_ok(v)] == [True, True, False]
    refused = verdicts[2]
    assert is_ok(refused)
    assert refused.value.rule == "test"
    assert refused.value.retry_after_s(FIXED_NOW) == 60 - FIXED_NOW.second
    assert is_ok(later)
    assert later.value.is_allowed


async def test_charging_stops_at_the_first_refusing_subject() -> None:
    counters = FakeCounters()
    limiter = WebLimiter(counters)
    pairs = (("vis:a", LimitRule("tight", 0, timedelta(minutes=1))), ("ip:1.2.3.4", _RULE))

    result = await limiter.check(pairs, now=FIXED_NOW)

    assert is_ok(result)
    assert not result.value.is_allowed
    assert result.value.rule == "tight"
    # The refusing caller bucket counted the attempt; the shared address bucket did not.
    assert list(counters.counts) == [f"bayram:webapi:limit:tight:vis:a:{_index()}"]


async def test_a_caller_over_their_ceiling_cannot_drain_the_shared_address() -> None:
    # Arrange — one caller hammers far past their own 4/min ceiling from a shared address.
    counters = FakeCounters()
    limiter = WebLimiter(counters)
    abuser = lyric_subjects(caller_key="acct:1", ip="10.0.0.1", writes_per_day=20)
    neighbour = lyric_subjects(caller_key="vis:n", ip="10.0.0.1", writes_per_day=20)
    for _ in range(300):
        await limiter.check(abuser, now=FIXED_NOW)

    result = await limiter.check(neighbour, now=FIXED_NOW)

    assert is_ok(result)
    assert result.value.is_allowed
    ip_day = f"bayram:webapi:limit:lyrics-ip-day:ip:10.0.0.1:{_index(86400)}"
    assert counters.counts[ip_day] == 5


def _index(window_s: int = 60) -> int:
    return int(FIXED_NOW.timestamp()) // window_s


async def test_a_counter_fault_is_an_err_not_an_allowance() -> None:
    counters = FakeCounters()
    counters.is_down = True

    result = await WebLimiter(counters).check((("vis:a", _RULE),), now=FIXED_NOW)

    assert is_err(result)


def test_the_lyric_subjects_key_the_caller_and_the_address() -> None:
    pairs = lyric_subjects(caller_key="acct:7", ip="10.0.0.1", writes_per_day=9)

    subjects = {(subject, rule.name, rule.limit) for subject, rule in pairs}
    assert ("acct:7", "lyrics-caller-day", 9) in subjects
    assert ("acct:7", "lyrics-caller-min", 4) in subjects
    assert ("ip:10.0.0.1", "lyrics-ip-day", 200) in subjects
    assert ("ip:unknown", "lyrics-ip-min", 20) in {
        (s, r.name, r.limit) for s, r in lyric_subjects(caller_key="x", ip=None, writes_per_day=1)
    }


async def test_the_lyric_budget_reports_a_limiter_refusal_as_a_spent_day() -> None:
    budget = WebLyricBudget(
        WebLimiter(FakeCounters()), (("vis:a", LimitRule("zero", 0, timedelta(days=1))),)
    )

    claimed = await budget.claim_lyric_write(0, now=FIXED_NOW)

    assert is_ok(claimed)
    assert not claimed.value.is_allowed
    assert claimed.value.resets_at > FIXED_NOW


def _verifier(handler: httpx.MockTransport) -> HttpTurnstileVerifier:
    return HttpTurnstileVerifier(httpx.AsyncClient(transport=handler), secret="s3cret")


async def test_turnstile_passes_on_success_and_sends_the_secret_and_address() -> None:
    seen: list[bytes] = []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(request.content)
        return httpx.Response(200, json={"success": True})

    outcome = await _verifier(httpx.MockTransport(answer)).verify("tok", remote_ip="1.2.3.4")

    assert outcome is TurnstileOutcome.PASSED
    assert b"secret=s3cret" in seen[0]
    assert b"response=tok" in seen[0]
    assert b"remoteip=1.2.3.4" in seen[0]


@pytest.mark.parametrize(
    ("status", "body", "expected"),
    [
        (200, {"success": False, "error-codes": ["invalid-input-response"]}, "failed"),
        (200, {"success": False, "error-codes": ["timeout-or-duplicate"]}, "failed"),
        (200, {"success": False, "error-codes": ["internal-error"]}, "unavailable"),
        (200, {"success": False, "error-codes": ["invalid-input-secret"]}, "unavailable"),
        (200, {"success": False, "error-codes": ["missing-input-secret"]}, "unavailable"),
        (500, {"success": True}, "unavailable"),
        (200, ["not", "an", "object"], "unavailable"),
    ],
)
async def test_turnstile_answers_map_to_outcomes(status: int, body: object, expected: str) -> None:
    transport = httpx.MockTransport(
        lambda request: httpx.Response(status, content=json.dumps(body).encode())
    )
    outcome = await _verifier(transport).verify("tok", remote_ip=None)
    assert outcome.value == expected


async def test_turnstile_unreachable_is_unavailable_never_passed() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route", request=request)

    outcome = await _verifier(httpx.MockTransport(refuse)).verify("tok", remote_ip=None)

    assert outcome is TurnstileOutcome.UNAVAILABLE


@pytest.mark.parametrize("token", [None, "", "x" * 2049])
async def test_a_missing_or_oversized_token_fails_without_a_call(token: str | None) -> None:
    def explode(request: httpx.Request) -> httpx.Response:
        raise AssertionError("siteverify must not be called")

    outcome = await _verifier(httpx.MockTransport(explode)).verify(token, remote_ip=None)

    assert outcome is TurnstileOutcome.FAILED
