"""``request_card`` with working fakes, in the spec's order (NEW_YEAR_CARDS_SPEC §2.8, §7.1)."""

from __future__ import annotations

import dataclasses
import logging
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

import pytest

from bayram.cards.catalogue import RENDERER_VERSION
from bayram.cards.policy import NewYearCardPolicy
from bayram.cards.ports import NewCard
from bayram.cards.service import (
    CardRefusal,
    CardRefusalCode,
    CardRequest,
    CardTicket,
    request_card,
)
from bayram.cards.text import NameRefusal
from bayram.cards.wire import render_hash
from bayram.contracts import Language, Result, ok
from bayram.lyric_budget import day_index_for, day_resets_at
from tests.test_cards.conftest import NOW, Harness

_OWNER = "tg:4242"
_NAME = "Gʻayrat aka"


def _req(**overrides: Any) -> CardRequest:
    base = CardRequest(
        owner_key=_OWNER,
        telegram_user_id=4242,
        channel="bot",
        style_id="s07",
        recipient_raw="G'ayrat aka",
        sender_raw=None,
        ui_language=Language.UZ_LATN,
        locale_override=None,
        deliver_chat_id=4242,
        progress_message_id=99,
    )
    return dataclasses.replace(base, **overrides)


def _done_card(*, recipient: str = _NAME, locale: str = "uz_latn") -> NewCard:
    return NewCard(
        owner_key=_OWNER,
        telegram_user_id=4242,
        channel="bot",
        style_id="s07",
        locale=locale,
        ui_language=Language.UZ_LATN,
        recipient_name=recipient,
        sender_name=None,
        render_hash=render_hash(style_id="s07", locale=locale, recipient=recipient, sender=None),
        renderer_version=RENDERER_VERSION,
        budget_day_index=None,
    )


def _refusal(result: CardTicket | CardRefusal) -> CardRefusal:
    assert isinstance(result, CardRefusal), result
    return result


def _ticket(result: CardTicket | CardRefusal) -> CardTicket:
    assert isinstance(result, CardTicket), result
    return result


# 1. disabled ----------------------------------------------------------------
async def test_disabled(harness: Harness) -> None:
    result = await request_card(_req(), harness.ports, NewYearCardPolicy(enabled=False))
    assert _refusal(result).code is CardRefusalCode.DISABLED
    assert harness.repo.calls == [] and harness.budget.claims == []


# 2. unknown style -------------------------------------------------------------
@pytest.mark.parametrize("style_id", ["s12", "s99", "x", "", "s07 "])
async def test_unknown_style(harness: Harness, style_id: str) -> None:
    result = await request_card(_req(style_id=style_id), harness.ports, harness.policy)
    assert _refusal(result).code is CardRefusalCode.UNKNOWN_STYLE
    assert harness.repo.calls == []


# 3. the price switch ------------------------------------------------------------
async def test_a_price_is_refused_priced(harness: Harness) -> None:
    priced = NewYearCardPolicy(enabled=True, price_credits=3)
    result = await request_card(_req(), harness.ports, priced)
    assert _refusal(result).code is CardRefusalCode.PRICED
    assert harness.repo.calls == [] and harness.budget.claims == []


# 4. names ------------------------------------------------------------------------
async def test_a_recipient_refused_by_rules_1_to_5(harness: Harness) -> None:
    refusal = _refusal(
        await request_card(_req(recipient_raw="t.me/x"), harness.ports, harness.policy)
    )
    assert (refusal.code, refusal.field, refusal.reason) == (
        CardRefusalCode.NAME,
        "recipient",
        NameRefusal.LINK,
    )
    assert harness.moderator.seen == []
    assert harness.repo.calls == []


async def test_a_sender_refused_by_rules_1_to_5(harness: Harness) -> None:
    refusal = _refusal(
        await request_card(_req(sender_raw="Aziz 2027"), harness.ports, harness.policy)
    )
    assert (refusal.code, refusal.field, refusal.reason) == (
        CardRefusalCode.NAME,
        "sender",
        NameRefusal.BAD_CHARS,
    )


@pytest.mark.parametrize("field", ["recipient", "sender"])
async def test_a_name_refused_by_the_moderator(harness: Harness, field: str) -> None:
    harness.moderator.denied = frozenset({"Yomon"})
    overrides = {"recipient_raw": "Yomon"} if field == "recipient" else {"sender_raw": "Yomon"}
    refusal = _refusal(await request_card(_req(**overrides), harness.ports, harness.policy))
    assert (refusal.code, refusal.field, refusal.reason) == (
        CardRefusalCode.NAME,
        field,
        NameRefusal.NOT_ALLOWED,
    )
    assert harness.repo.calls == []


async def test_the_moderator_sees_the_normalised_names(harness: Harness) -> None:
    await request_card(_req(sender_raw="  Aziz  "), harness.ports, harness.policy)
    assert harness.moderator.seen == [_NAME, "Aziz"]


@pytest.mark.parametrize("blank", ["", "   "])
async def test_a_blank_sender_is_no_sender(harness: Harness, blank: str) -> None:
    _ticket(await request_card(_req(sender_raw=blank), harness.ports, harness.policy))
    (row,) = harness.repo.rows.values()
    assert row.sender_name is None


# 5. locale and hash -----------------------------------------------------------------
async def test_the_row_carries_the_normalised_names_locale_and_hash(harness: Harness) -> None:
    ticket = _ticket(
        await request_card(
            _req(recipient_raw="Ҳилола опа", sender_raw="Aziz"), harness.ports, harness.policy
        )
    )
    row = harness.repo.rows[ticket.card_id]
    assert row.locale == "uz_cyrl"  # uz_latn UI, Cyrillic name (§2.5)
    assert row.ui_language is Language.UZ_LATN
    assert (row.recipient_name, row.sender_name) == ("Ҳилола опа", "Aziz")
    assert row.render_hash == render_hash(
        style_id="s07", locale="uz_cyrl", recipient="Ҳилола опа", sender="Aziz"
    )
    assert row.renderer_version == RENDERER_VERSION
    assert row.status == "queued"


async def test_an_explicit_locale_override_wins(harness: Harness) -> None:
    ticket = _ticket(
        await request_card(_req(locale_override="en", channel="web"), harness.ports, harness.policy)
    )
    assert harness.repo.rows[ticket.card_id].locale == "en"


async def test_an_unknown_locale_override_is_ignored(harness: Harness) -> None:
    ticket = _ticket(await request_card(_req(locale_override="xx"), harness.ports, harness.policy))
    assert harness.repo.rows[ticket.card_id].locale == "uz_latn"


# 6. in flight beats the cache -------------------------------------------------------------
async def test_in_flight_is_busy_even_when_a_cache_hit_exists(harness: Harness) -> None:
    harness.repo.add_done(_done_card(), expires_at=NOW + timedelta(days=30))
    other = dataclasses.replace(_done_card(recipient="Bobur"), render_hash="b" * 64)
    in_flight_id = harness.repo.add_in_flight(other)

    refusal = _refusal(await request_card(_req(), harness.ports, harness.policy))

    assert refusal.code is CardRefusalCode.BUSY
    assert refusal.card_id == in_flight_id
    assert "find_done" not in harness.repo.calls
    assert harness.budget.claims == []


# 7. cache hit ------------------------------------------------------------------------------
async def test_a_cache_hit_claims_nothing_and_enqueues_a_delivery(harness: Harness) -> None:
    cached_id = harness.repo.add_done(_done_card(), expires_at=NOW + timedelta(days=30))

    ticket = _ticket(await request_card(_req(), harness.ports, harness.policy))

    assert ticket == CardTicket(card_id=cached_id, cached=True, status="done")
    assert harness.budget.claims == []
    assert harness.queue.enqueued == [(cached_id, 4242, 99)]
    assert "insert" not in harness.repo.calls


async def test_a_second_hit_within_30s_is_resent_recently_not_busy(harness: Harness) -> None:
    cached_id = harness.repo.add_done(_done_card(), expires_at=NOW + timedelta(days=30))
    _ticket(await request_card(_req(), harness.ports, harness.policy))

    refusal = _refusal(await request_card(_req(), harness.ports, harness.policy))

    assert (refusal.code, refusal.card_id) == (CardRefusalCode.RESENT_RECENTLY, cached_id)
    assert len(harness.queue.enqueued) == 1


async def test_a_web_cache_hit_enqueues_nothing(harness: Harness) -> None:
    cached_id = harness.repo.add_done(_done_card(), expires_at=NOW + timedelta(days=30))
    ticket = _ticket(
        await request_card(_req(channel="web", deliver_chat_id=None), harness.ports, harness.policy)
    )
    assert (ticket.card_id, ticket.cached) == (cached_id, True)
    assert harness.queue.enqueued == []
    assert "claim_resend" not in harness.repo.calls


async def test_an_expired_card_is_not_a_hit(harness: Harness) -> None:
    harness.repo.add_done(_done_card(), expires_at=NOW - timedelta(seconds=1))
    ticket = _ticket(await request_card(_req(), harness.ports, harness.policy))
    assert ticket.cached is False
    assert harness.budget.claims == [_OWNER]


# 8. backlog ------------------------------------------------------------------------------------
async def test_backlog_at_the_cap_is_queue_full(harness: Harness) -> None:
    harness.repo.backlog_value = harness.policy.max_backlog
    refusal = _refusal(await request_card(_req(), harness.ports, harness.policy))
    assert refusal.code is CardRefusalCode.QUEUE_FULL
    assert harness.budget.claims == []


async def test_backlog_below_the_cap_is_admitted(harness: Harness) -> None:
    harness.repo.backlog_value = harness.policy.max_backlog - 1
    _ticket(await request_card(_req(), harness.ports, harness.policy))


# 9. budget ---------------------------------------------------------------------------------------
async def test_a_denied_claim_is_daily_limit_with_resets_at(harness: Harness) -> None:
    policy = NewYearCardPolicy(enabled=True, per_day=1)
    harness.budget.used[_OWNER] = (day_index_for(NOW), 1)

    refusal = _refusal(await request_card(_req(), harness.ports, policy))

    assert refusal.code is CardRefusalCode.DAILY_LIMIT
    assert refusal.limit == 1
    assert refusal.resets_at == day_resets_at(day_index_for(NOW))
    assert "insert" not in harness.repo.calls


async def test_a_claim_err_fails_open_with_no_day_index(harness: Harness) -> None:
    harness.budget.fail_claim = True
    ticket = _ticket(await request_card(_req(), harness.ports, harness.policy))
    assert harness.repo.rows[ticket.card_id].budget_day_index is None


async def test_an_allowed_claim_records_the_day(harness: Harness) -> None:
    ticket = _ticket(await request_card(_req(), harness.ports, harness.policy))
    assert harness.repo.rows[ticket.card_id].budget_day_index == day_index_for(NOW)
    assert harness.queue.enqueued == [(ticket.card_id, 4242, 99)]
    assert ticket.status == "queued" and ticket.cached is False


async def test_an_unwired_budget_means_no_cap(harness: Harness) -> None:
    ports = dataclasses.replace(harness.ports, budget=None)
    ticket = _ticket(await request_card(_req(), ports, harness.policy))
    assert harness.repo.rows[ticket.card_id].budget_day_index is None


# 10. insert conflict ----------------------------------------------------------------------------------
async def test_an_insert_conflict_refunds_and_is_busy_with_the_winner(harness: Harness) -> None:
    winner = harness.repo.add_in_flight(_done_card(recipient="Bobur"))
    harness.repo.force_conflict = True
    # The in-flight read at step 6 must miss the winner (it inserted in between): hide it once.
    real_in_flight = harness.repo.in_flight
    seen = {"n": 0}

    async def racing_in_flight(owner_key: str) -> Any:
        seen["n"] += 1
        if seen["n"] == 1:
            return ok(None)
        return await real_in_flight(owner_key)

    harness.repo.in_flight = racing_in_flight  # type: ignore[method-assign]

    refusal = _refusal(await request_card(_req(), harness.ports, harness.policy))

    assert (refusal.code, refusal.card_id) == (CardRefusalCode.BUSY, winner)
    assert harness.budget.refunds == [(_OWNER, day_index_for(NOW))]
    assert harness.budget.used[_OWNER] == (day_index_for(NOW), 0)
    assert harness.queue.enqueued == []


# 11. enqueue Err ------------------------------------------------------------------------------------------
async def test_an_enqueue_err_fails_the_row_and_refunds(harness: Harness) -> None:
    harness.queue.fail = True
    refusal = _refusal(await request_card(_req(), harness.ports, harness.policy))

    assert refusal.code is CardRefusalCode.UNAVAILABLE
    ((card_id, code),) = harness.repo.failed
    assert code == "enqueue"
    assert harness.repo.rows[card_id].status == "failed"
    assert harness.budget.refunds == [(_OWNER, day_index_for(NOW))]


async def test_an_enqueue_err_whose_mark_failed_errs_leaves_the_refund_to_the_reaper(
    harness: Harness,
) -> None:
    from bayram.contracts import err
    from bayram.errors import StorageError

    async def broken(card_id: UUID, code: str, now: datetime) -> Result[bool]:
        return err(StorageError("db down"))

    harness.queue.fail = True
    harness.repo.mark_failed = broken  # type: ignore[method-assign]

    refusal = _refusal(await request_card(_req(), harness.ports, harness.policy))

    assert refusal.code is CardRefusalCode.UNAVAILABLE
    assert harness.budget.refunds == []  # the reaper fails AND refunds the still-queued row


# Never raises; never logs a name ------------------------------------------------------------------------------
async def test_a_store_err_is_unavailable(harness: Harness) -> None:
    harness.repo.fail.add("in_flight")
    refusal = _refusal(await request_card(_req(), harness.ports, harness.policy))
    assert refusal.code is CardRefusalCode.UNAVAILABLE


async def test_an_exception_in_a_port_is_unavailable_not_raised(harness: Harness) -> None:
    async def explode(text: str) -> bool:
        raise RuntimeError(text)

    harness.moderator.allows = explode  # type: ignore[method-assign]
    refusal = _refusal(await request_card(_req(), harness.ports, harness.policy))
    assert refusal.code is CardRefusalCode.UNAVAILABLE


async def test_logs_never_carry_a_name(harness: Harness, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.DEBUG, logger="bayram.cards"):
        await request_card(_req(sender_raw="Azizbek"), harness.ports, harness.policy)
        harness.queue.fail = True
        await request_card(
            _req(recipient_raw="Bobur", sender_raw="Azizbek"), harness.ports, harness.policy
        )
        harness.moderator.denied = frozenset({"Yomon"})
        await request_card(_req(recipient_raw="Yomon"), harness.ports, harness.policy)
    assert caplog.records
    for record in caplog.records:
        blob = repr(record.__dict__)
        for name in ("ayrat", "Azizbek", "Bobur", "Yomon"):
            assert name not in blob, record.getMessage()
