"""Paid extra name videos against real SQLite (NEW_YEAR_NAME_VIDEO_SPEC §10, §10.8).

The real repository, budget and purchase store under ``request_video`` and
``start_paid_video``; only the queue is a recording fake. Every path of §10.8: the free video,
the offer, the payment settling (through ``write_intent_sale`` as every rail does), the render
being queued, replays, the lapsed offer, the failed paid render, the sweep, ``/forget``, and the
races that must never give a second free video or spend one credit twice.
"""

from __future__ import annotations

import asyncio
import dataclasses
from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import undefer

from bayram.contracts import Language, Result, is_ok
from bayram.db.enums import IntentProduct
from bayram.db.intent_settlement import SaleOutcome, settle_intent
from bayram.db.models.name_video_purchase import NameVideoPurchaseRow
from bayram.db.models.topup_purchase import TopupPurchaseRow
from bayram.db.name_video_purchases import (
    PurchaseSettlement,
    SqlNameVideoPurchases,
    settle_purchase,
    sweep_purchases,
)
from bayram.db.name_videos import NameVideoEraser, SqlNameVideoRepo, SqlVideoBudget
from bayram.db.rhmt_sql import claim_intent_for_rhmt
from bayram.namevideo.catalogue import CATALOGUE
from bayram.namevideo.offer import OfferReader
from bayram.namevideo.paid import PaidStart, start_paid_video
from bayram.namevideo.policy import OFFER_TTL, NameVideoPolicy
from bayram.namevideo.ports import NameVideoPurchaseStore
from bayram.namevideo.service import (
    PhotoUpload,
    VideoOffer,
    VideoPorts,
    VideoRefusal,
    VideoRefusalCode,
    VideoRequest,
    VideoTicket,
    request_video,
    restore_paid_credit,
)
from bayram.namevideo.wire import ERASED_OWNER_KEY, parse_purchase_key, purchase_key
from tests.test_db.rail_helpers import add, make_intent
from tests.test_namevideo.fake_root import write_root
from tests.test_namevideo.fakes import AllowAll, FakeQueue

NOW = datetime(2026, 12, 20, 10, 0, tzinfo=UTC)
USER = 880_101
OWNER = f"tg:{USER}"
PRICE = 500_000
PHOTO_TEMPLATE = CATALOGUE[0]
PLAIN_TEMPLATE = CATALOGUE[1]
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 4096
POLICY = NameVideoPolicy(enabled=True, per_day=1, extra_price_minor=PRICE)


class Clock:
    def __init__(self) -> None:
        self.now = NOW

    def __call__(self) -> datetime:
        return self.now


@dataclasses.dataclass
class World:
    sessions: async_sessionmaker[AsyncSession]
    repo: SqlNameVideoRepo
    budget: SqlVideoBudget
    purchases: SqlNameVideoPurchases
    queue: FakeQueue
    clock: Clock
    ports: VideoPorts


@pytest.fixture
def world(sessions: async_sessionmaker[AsyncSession], tmp_path: Path) -> World:
    root = write_root(
        tmp_path,
        {
            PHOTO_TEMPLATE.id: {"languages": ["uz", "ru"], "takesPhoto": True},
            PLAIN_TEMPLATE.id: {"languages": ["uz"], "takesPhoto": False},
        },
    )
    repo = SqlNameVideoRepo(sessions)
    budget = SqlVideoBudget(sessions)
    purchases = SqlNameVideoPurchases(sessions)
    queue = FakeQueue()
    clock = Clock()
    ports = VideoPorts(
        repo=repo,
        budget=budget,
        queue=queue,
        moderator=AllowAll(),
        offer=OfferReader(root, ttl_s=0).current,
        clock=clock,
        purchases=purchases,
    )
    return World(sessions, repo, budget, purchases, queue, clock, ports)


def _req(name: str = "Malika", *, photo: bool = False, user: int = USER) -> VideoRequest:
    template = PHOTO_TEMPLATE if photo else PLAIN_TEMPLATE
    return VideoRequest(
        owner_key=f"tg:{user}",
        telegram_user_id=user,
        channel="bot",
        template_id=template.id,
        lang="uz",
        recipient_raw=name,
        photo=PhotoUpload(data=JPEG, mime="image/jpeg") if photo else None,
        ui_language=Language.UZ_LATN,
        deliver_chat_id=user,
        progress_message_id=None,
    )


def _value[T](result: Result[T]) -> T:
    assert is_ok(result), result
    return result.value


async def _row(world: World, purchase_id: UUID) -> NameVideoPurchaseRow:
    async with world.sessions() as session:
        row = await session.get(
            NameVideoPurchaseRow, purchase_id, options=[undefer(NameVideoPurchaseRow.photo_bytes)]
        )
        assert row is not None
        return row


async def _finish(world: World, video_id: UUID) -> None:
    """The free video stops being in flight (it failed WITHOUT a refund: still counted)."""
    assert _value(await world.repo.mark_failed(video_id, "render", None, world.clock()))


async def _free_then_offer(world: World, *, photo: bool = False) -> VideoOffer:
    first = await request_video(_req("Aziza"), world.ports, POLICY)
    assert isinstance(first, VideoTicket)
    await _finish(world, first.video_id)
    second = await request_video(_req("Malika", photo=photo), world.ports, POLICY)
    assert isinstance(second, VideoOffer), second
    return second


async def _pay(world: World, purchase_id: UUID, *, rail: str = "rhmt") -> Any:
    """Settle a ``namevideo`` intent through ``write_intent_sale`` exactly as Rahmat does."""
    intent = make_intent(
        now=world.clock(),
        product=IntentProduct.NAMEVIDEO,
        telegram_user_id=USER,
        idempotency_key=purchase_key(purchase_id, rail),
        amount_minor=PRICE,
        provider=rail,
    )
    await add(world.sessions, intent)
    async with world.sessions.begin() as session:
        return await settle_intent(
            session,
            intent_id=intent.id,
            claim=partial(
                claim_intent_for_rhmt,
                session,
                intent_id=intent.id,
                now=world.clock(),
                note=f"rhmt:{intent.public_ref}",
            ),
            reference=intent.public_ref,
            provider=rail,
            rail=rail,
            now=world.clock(),
        )


def test_the_sql_store_satisfies_the_port(sessions: async_sessionmaker[AsyncSession]) -> None:
    assert isinstance(SqlNameVideoPurchases(sessions), NameVideoPurchaseStore)


def test_purchase_keys_round_trip_and_refuse_anything_else() -> None:
    purchase_id = uuid4()
    assert parse_purchase_key(purchase_key(purchase_id)) == purchase_id
    assert parse_purchase_key(purchase_key(purchase_id, "payme")) == purchase_id
    for foreign in ("topup:1:single:0", "namevideo:not-a-uuid", "namevideo:", ""):
        assert parse_purchase_key(foreign) is None
    with pytest.raises(ValueError, match="rail"):
        purchase_key(purchase_id, "Not A Rail!")


# ---------------------------------------------------------------------------
# Free first, then the offer (§10.3)
# ---------------------------------------------------------------------------
async def test_the_first_video_is_free_and_the_second_is_offered_with_its_request_kept(
    world: World,
) -> None:
    offer = await _free_then_offer(world, photo=True)

    assert (offer.amount_minor, offer.currency) == (PRICE, "UZS")
    assert offer.valid_until == NOW + OFFER_TTL
    assert offer.resets_at is not None
    row = await _row(world, offer.purchase_id)
    assert (row.state, row.recipient_name, row.has_photo) == ("awaiting", "Malika", True)
    assert row.photo_bytes == JPEG
    assert row.template_id == PHOTO_TEMPLATE.id
    # Nothing rendered for the offer: one job, the free one.
    assert len(world.queue.jobs) == 1


async def test_extras_switched_off_is_the_plain_cap_message_and_stores_nothing(
    world: World,
) -> None:
    free_only = dataclasses.replace(POLICY, extra_price_minor=0)
    first = await request_video(_req("Aziza"), world.ports, free_only)
    assert isinstance(first, VideoTicket)
    await _finish(world, first.video_id)

    second = await request_video(_req("Malika"), world.ports, free_only)

    assert isinstance(second, VideoRefusal) and second.code is VideoRefusalCode.DAILY_LIMIT
    assert _value(await world.purchases.credits(OWNER)) == 0
    async with world.sessions() as session:
        assert await session.scalar(sa.select(sa.func.count(NameVideoPurchaseRow.id))) == 0


async def test_a_new_offer_lapses_the_previous_one_and_purges_its_request(world: World) -> None:
    first = await _free_then_offer(world, photo=True)
    again = await request_video(_req("Nodira"), world.ports, POLICY)
    assert isinstance(again, VideoOffer)

    old = await _row(world, first.purchase_id)
    assert (old.state, old.recipient_name, old.photo_bytes) == ("expired", None, None)
    assert (await _row(world, again.purchase_id)).state == "awaiting"


async def test_racing_two_first_requests_never_gives_two_free_videos(world: World) -> None:
    """The charge-first budget claim is the guard: of two racing claims at most one is allowed.

    On Postgres the upsert's row lock serialises the two claims, so exactly one wins. The test
    database is ONE shared SQLite connection with no isolation, where both read the count after
    both increments and both are refused — the safe direction. Either way the invariant this
    pins holds: never two free renders, and every loser is an offer or BUSY, never a render.
    """
    outcomes = await asyncio.gather(
        request_video(_req("Aziza"), world.ports, POLICY),
        request_video(_req("Malika"), world.ports, POLICY),
    )

    tickets = [o for o in outcomes if isinstance(o, VideoTicket)]
    assert len(tickets) <= 1, outcomes
    for other in outcomes:
        if not isinstance(other, VideoTicket):
            assert isinstance(other, VideoOffer) or (
                isinstance(other, VideoRefusal) and other.code is VideoRefusalCode.BUSY
            ), other
    assert len(world.queue.jobs) == len(tickets)
    assert _value(await world.budget.peek(OWNER, limit=1, now=NOW)).allowed is False


async def test_repeated_requests_over_the_cap_only_ever_offer(
    world: World,
) -> None:
    first = await request_video(_req("Aziza"), world.ports, POLICY)
    assert isinstance(first, VideoTicket)
    await _finish(world, first.video_id)

    # Three more in a row: each is an offer (the newest replacing the last), none a render.
    for name in ("Malika", "Nodira", "Zulfiya"):
        assert isinstance(await request_video(_req(name), world.ports, POLICY), VideoOffer)
    assert len(world.queue.jobs) == 1


async def test_racing_two_claims_on_one_credit_spends_it_once(world: World) -> None:
    offer = await _free_then_offer(world)
    world.clock.now = NOW + OFFER_TTL + timedelta(minutes=1)
    _value(await sweep_purchases(world.sessions, now=world.clock(), retention_days=30))
    await _pay(world, offer.purchase_id)  # a lapsed offer paid → one credit
    assert _value(await world.purchases.credits(OWNER)) == 1

    claims = await asyncio.gather(
        world.purchases.claim_credit(OWNER, world.clock()),
        world.purchases.claim_credit(OWNER, world.clock()),
    )

    won = [_value(c) for c in claims if _value(c) is not None]
    assert len(won) == 1
    assert _value(await world.purchases.credits(OWNER)) == 0


# ---------------------------------------------------------------------------
# Paying settles; the render is queued (§10.2, §10.4)
# ---------------------------------------------------------------------------
async def test_a_payment_marks_the_offer_paid_and_grants_no_song_credit(world: World) -> None:
    offer = await _free_then_offer(world)

    settled = await _pay(world, offer.purchase_id)

    assert settled.claimed is True and settled.sale is SaleOutcome.WRITTEN
    row = await _row(world, offer.purchase_id)
    assert (row.state, row.provider) == ("paid", "rhmt")
    assert row.paid_key == purchase_key(offer.purchase_id, "rhmt")
    async with world.sessions() as session:
        assert await session.scalar(sa.select(sa.func.count(TopupPurchaseRow.id))) == 0


async def test_a_settled_payment_starts_the_stored_request_once(world: World) -> None:
    offer = await _free_then_offer(world, photo=True)
    await _pay(world, offer.purchase_id)

    started = await start_paid_video(offer.purchase_id, world.ports, POLICY)
    again = await start_paid_video(offer.purchase_id, world.ports, POLICY)

    assert started.outcome is PaidStart.STARTED and started.video_id is not None
    assert again.outcome is PaidStart.ALREADY_STARTED and again.video_id == started.video_id
    assert [job[0] for job in world.queue.jobs][-1] == started.video_id
    assert len(world.queue.jobs) == 2  # the free one, then the paid one — not three
    video = _value(await world.repo.get(started.video_id))
    assert video is not None and video.status == "queued"
    assert video.recipient_name == "Malika" and video.budget_day_index is None
    row = await _row(world, offer.purchase_id)
    # The request moved to the video: the purchase keeps no name and no photo.
    assert (row.state, row.video_id, row.recipient_name, row.photo_bytes) == (
        "used",
        started.video_id,
        None,
        None,
    )
    # A paid video is not today's free one: the budget did not move.
    assert _value(await world.budget.peek(OWNER, limit=1, now=NOW)).used == 2


async def test_a_replayed_settlement_writes_nothing(world: World) -> None:
    offer = await _free_then_offer(world)
    await _pay(world, offer.purchase_id)
    async with world.sessions.begin() as session:
        replay = await settle_purchase(
            session,
            paid_key=purchase_key(offer.purchase_id, "rhmt"),
            telegram_user_id=USER,
            amount_minor=PRICE,
            currency="UZS",
            provider="rhmt",
            reference="again",
            channel="bot",
            now=NOW,
        )
    assert replay is PurchaseSettlement.REPLAY
    assert _value(await world.purchases.credits(OWNER)) == 0


async def test_paying_one_offer_on_two_rails_keeps_the_second_payment_as_a_credit(
    world: World,
) -> None:
    offer = await _free_then_offer(world)
    await _pay(world, offer.purchase_id, rail="rhmt")
    await _pay(world, offer.purchase_id, rail="payme")

    assert (await _row(world, offer.purchase_id)).state == "paid"
    assert _value(await world.purchases.credits(OWNER)) == 1


async def test_a_payment_after_the_offer_lapsed_becomes_a_credit_the_next_request_spends(
    world: World,
) -> None:
    offer = await _free_then_offer(world, photo=True)
    world.clock.now = NOW + OFFER_TTL + timedelta(seconds=1)
    sweep = _value(await sweep_purchases(world.sessions, now=world.clock(), retention_days=30))
    assert sweep.lapsed == 1

    await _pay(world, offer.purchase_id)
    row = await _row(world, offer.purchase_id)
    assert (row.state, row.recipient_name, row.photo_bytes) == ("credit", None, None)
    started = await start_paid_video(offer.purchase_id, world.ports, POLICY)
    assert started.outcome is PaidStart.CREDIT

    # Over the cap again, the credit is spent instead of a new offer.
    spent = await request_video(_req("Nodira"), world.ports, POLICY)
    assert isinstance(spent, VideoTicket)
    assert (await _row(world, offer.purchase_id)).video_id == spent.video_id
    assert _value(await world.purchases.credits(OWNER)) == 0


async def test_a_payment_naming_no_offer_is_kept_as_a_credit(world: World) -> None:
    async with world.sessions.begin() as session:
        outcome = await settle_purchase(
            session,
            paid_key=purchase_key(uuid4(), "rhmt"),
            telegram_user_id=USER,
            amount_minor=PRICE,
            currency="UZS",
            provider="rhmt",
            reference="r",
            channel="web",
            now=NOW,
        )
    assert outcome is PurchaseSettlement.CREDITED
    assert _value(await world.purchases.credits(OWNER)) == 1


async def test_a_buyer_with_a_video_in_flight_is_retried_not_refused(world: World) -> None:
    offer = await _free_then_offer(world)
    await _pay(world, offer.purchase_id)
    # A second paid offer, so the first paid video can be in flight when it settles.
    busy = await request_video(_req("Nodira"), world.ports, POLICY)
    assert isinstance(busy, VideoOffer)
    await _pay(world, busy.purchase_id)
    first = await start_paid_video(offer.purchase_id, world.ports, POLICY)
    assert first.outcome is PaidStart.STARTED

    second = await start_paid_video(busy.purchase_id, world.ports, POLICY)

    assert second.outcome is PaidStart.RETRY
    assert (await _row(world, busy.purchase_id)).state == "paid"
    assert first.video_id is not None
    await _finish(world, first.video_id)
    third = await start_paid_video(busy.purchase_id, world.ports, POLICY)
    assert third.outcome is PaidStart.STARTED


async def test_a_paid_request_the_service_refuses_is_kept_as_a_credit(world: World) -> None:
    offer = await _free_then_offer(world)
    await _pay(world, offer.purchase_id)

    switched_off = dataclasses.replace(POLICY, enabled=False)
    outcome = await start_paid_video(offer.purchase_id, world.ports, switched_off)

    assert outcome.outcome is PaidStart.CREDIT
    assert (await _row(world, offer.purchase_id)).state == "credit"


# ---------------------------------------------------------------------------
# A failed paid render gives the payment back (§10.5)
# ---------------------------------------------------------------------------
async def test_a_failed_paid_render_turns_the_payment_back_into_a_credit(world: World) -> None:
    offer = await _free_then_offer(world)
    await _pay(world, offer.purchase_id)
    started = await start_paid_video(offer.purchase_id, world.ports, POLICY)
    assert started.video_id is not None

    assert _value(await world.repo.mark_failed(started.video_id, "render", None, NOW))
    await restore_paid_credit(world.purchases, started.video_id, NOW)

    row = await _row(world, offer.purchase_id)
    assert (row.state, row.video_id) == ("credit", None)
    assert _value(await world.purchases.credits(OWNER)) == 1
    # Restoring twice (the job and the reaper both see it) gives back once.
    assert _value(await world.purchases.restore_credit(started.video_id, NOW)) is False


async def test_restoring_a_free_video_touches_no_purchase(world: World) -> None:
    first = await request_video(_req("Aziza"), world.ports, POLICY)
    assert isinstance(first, VideoTicket)
    assert _value(await world.purchases.restore_credit(first.video_id, NOW)) is False


async def test_an_enqueue_failure_of_a_credit_video_gives_the_credit_back(world: World) -> None:
    offer = await _free_then_offer(world)
    world.clock.now = NOW + OFFER_TTL + timedelta(seconds=1)
    _value(await sweep_purchases(world.sessions, now=world.clock(), retention_days=30))
    await _pay(world, offer.purchase_id)
    world.queue.fail = True

    refused = await request_video(_req("Nodira"), world.ports, POLICY)

    assert isinstance(refused, VideoRefusal) and refused.code is VideoRefusalCode.UNAVAILABLE
    assert _value(await world.purchases.credits(OWNER)) == 1


# ---------------------------------------------------------------------------
# Retention and /forget (§10.7)
# ---------------------------------------------------------------------------
async def test_the_sweep_lapses_purges_reclaims_and_deletes_only_unpaid_rows(
    world: World,
) -> None:
    offer = await _free_then_offer(world, photo=True)
    paid = await request_video(_req("Nodira"), world.ports, POLICY)
    assert isinstance(paid, VideoOffer)
    await _pay(world, paid.purchase_id)
    # A claim whose process died before it linked a video.
    assert _value(await world.purchases.claim_paid(paid.purchase_id, NOW)) is True

    world.clock.now = NOW + timedelta(hours=2)
    swept = _value(await sweep_purchases(world.sessions, now=world.clock(), retention_days=30))

    assert (swept.lapsed, swept.reclaimed) == (0, 1)  # the first offer was lapsed by the second
    assert (await _row(world, paid.purchase_id)).state == "paid"
    old = await _row(world, offer.purchase_id)
    assert (old.state, old.recipient_name, old.photo_bytes) == ("expired", None, None)

    world.clock.now = NOW + timedelta(days=31)
    late = _value(await sweep_purchases(world.sessions, now=world.clock(), retention_days=30))
    assert late.deleted == 1
    async with world.sessions() as session:
        assert await session.get(NameVideoPurchaseRow, offer.purchase_id) is None
        assert await session.get(NameVideoPurchaseRow, paid.purchase_id) is not None


async def test_an_unpaid_offer_past_its_ttl_is_purged_by_the_sweep(world: World) -> None:
    offer = await _free_then_offer(world, photo=True)
    world.clock.now = NOW + OFFER_TTL + timedelta(seconds=1)

    swept = _value(await sweep_purchases(world.sessions, now=world.clock(), retention_days=30))

    assert swept.lapsed == 1
    row = await _row(world, offer.purchase_id)
    assert (row.state, row.recipient_name, row.photo_bytes, row.photo_mime) == (
        "expired",
        None,
        None,
        None,
    )


async def test_forget_anonymises_purchases_and_lapses_the_open_offer(world: World) -> None:
    offer = await _free_then_offer(world, photo=True)

    _value(await NameVideoEraser(world.sessions, clock=world.clock).erase(USER))

    row = await _row(world, offer.purchase_id)
    assert (row.state, row.owner_key, row.telegram_user_id) == ("expired", ERASED_OWNER_KEY, None)
    assert (row.recipient_name, row.photo_bytes) == (None, None)
