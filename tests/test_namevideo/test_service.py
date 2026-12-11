"""``request_video``: the one entry point, step by step (NEW_YEAR_NAME_VIDEO_SPEC §2.8, §7.2)."""

from __future__ import annotations

import dataclasses
import logging
from datetime import timedelta
from pathlib import Path
from uuid import UUID, uuid4

import pytest

from bayram.contracts import Language, Result, ok
from bayram.cta import copy as cta_copy
from bayram.lyric_budget import day_index_for
from bayram.namevideo.catalogue import CATALOGUE
from bayram.namevideo.offer import OfferReader
from bayram.namevideo.policy import NameVideoPolicy
from bayram.namevideo.ports import NewVideo
from bayram.namevideo.service import (
    PhotoUpload,
    VideoOffer,
    VideoPorts,
    VideoRefusal,
    VideoRefusalCode,
    VideoRequest,
    VideoTicket,
    default_lang_for,
    request_video,
)
from bayram.namevideo.wire import cache_key, engine_display
from tests.test_namevideo.fake_root import write_root
from tests.test_namevideo.fakes import (
    NOW,
    AllowAll,
    DenyWord,
    FakeBudget,
    FakeQueue,
    FakeRepo,
    new_video,
)

PHOTO_TEMPLATE = CATALOGUE[0]
PLAIN_TEMPLATE = CATALOGUE[1]
OWNER = "tg:1001"
POLICY = NameVideoPolicy(enabled=True)
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 4096


@pytest.fixture
def root(tmp_path: Path) -> Path:
    return write_root(
        tmp_path,
        {
            PHOTO_TEMPLATE.id: {"languages": ["uz", "ru"], "takesPhoto": True},
            PLAIN_TEMPLATE.id: {"languages": ["uz"], "takesPhoto": False},
        },
    )


@dataclasses.dataclass
class World:
    repo: FakeRepo
    budget: FakeBudget
    queue: FakeQueue
    ports: VideoPorts


def _world(
    root: Path,
    *,
    budget: FakeBudget | None = None,
    queue: FakeQueue | None = None,
    moderator: object | None = None,
) -> World:
    repo = FakeRepo()
    budget = budget or FakeBudget()
    queue = queue or FakeQueue()
    ports = VideoPorts(
        repo=repo,
        budget=budget,
        queue=queue,
        moderator=moderator or AllowAll(),  # type: ignore[arg-type]
        offer=OfferReader(root, ttl_s=0).current,
        clock=lambda: NOW,
    )
    return World(repo, budget, queue, ports)


def _req(
    *,
    template_id: str = PHOTO_TEMPLATE.id,
    lang: str | None = "uz",
    name: str = "Gʻuncha",
    photo: PhotoUpload | None = None,
    chat: int | None = 1001,
    ui: Language = Language.UZ_LATN,
) -> VideoRequest:
    return VideoRequest(
        owner_key=OWNER,
        telegram_user_id=1001,
        channel="bot",
        template_id=template_id,
        lang=lang,
        recipient_raw=name,
        photo=photo,
        ui_language=ui,
        deliver_chat_id=chat,
        progress_message_id=55 if chat is not None else None,
    )


def _refusal(result: VideoTicket | VideoRefusal | VideoOffer) -> VideoRefusal:
    assert isinstance(result, VideoRefusal), result
    return result


def _ticket(result: VideoTicket | VideoRefusal | VideoOffer) -> VideoTicket:
    assert isinstance(result, VideoTicket), result
    return result


def _key(name: str = "Gʻuncha", lang: str = "uz") -> str:
    display = engine_display(name)
    assert display is not None
    return cache_key(PHOTO_TEMPLATE.id, "v1", lang, PHOTO_TEMPLATE.cta_position, display)


async def test_disabled(root: Path) -> None:
    world = _world(root)
    refusal = _refusal(await request_video(_req(), world.ports, NameVideoPolicy()))
    assert refusal.code is VideoRefusalCode.DISABLED


async def test_unknown_template_and_unknown_lang(root: Path) -> None:
    world = _world(root)
    assert (
        _refusal(await request_video(_req(template_id="nope_nope"), world.ports, POLICY)).code
        is VideoRefusalCode.UNKNOWN_TEMPLATE
    )
    assert (
        _refusal(
            await request_video(_req(template_id=PLAIN_TEMPLATE.id, lang="ru"), world.ports, POLICY)
        ).code
        is VideoRefusalCode.UNKNOWN_LANG
    )


async def test_the_default_language_follows_the_ui(root: Path) -> None:
    assert default_lang_for(Language.RU, ("uz", "ru")) == "ru"
    assert default_lang_for(Language.UZ_CYRL, ("ru", "uz")) == "uz"
    assert default_lang_for(Language.EN, ("ru", "uz")) == "ru"
    assert default_lang_for(Language.RU, ("uz",)) == "uz"
    world = _world(root)

    ticket = _ticket(await request_video(_req(lang=None, ui=Language.RU), world.ports, POLICY))

    assert world.repo.rows[ticket.video_id].lang == "ru"


@pytest.mark.parametrize(
    ("name", "reason"),
    [("", "empty"), ("A", "too_short"), ("Aziza123", "bad_chars"), ("t.me/x", "link")],
)
async def test_name_rules_refuse(root: Path, name: str, reason: str) -> None:
    world = _world(root)
    refusal = _refusal(await request_video(_req(name=name), world.ports, POLICY))
    assert (refusal.code, refusal.reason) == (VideoRefusalCode.NAME, reason)
    assert world.repo.rows == {}


async def test_the_moderator_refuses_after_the_rules(root: Path) -> None:
    world = _world(root, moderator=DenyWord("Badword"))
    refusal = _refusal(await request_video(_req(name="Badword"), world.ports, POLICY))
    assert (refusal.code, refusal.reason) == (VideoRefusalCode.NAME, "not_allowed")


async def test_case_variants_share_one_key_and_the_engine_spelling_is_stored(root: Path) -> None:
    world = _world(root)
    first = _ticket(await request_video(_req(name="aziza", chat=None), world.ports, POLICY))
    row = world.repo.rows[first.video_id]
    assert row.recipient_name == "Aziza"
    assert row.cache_key == _key("Aziza")
    assert _key("aziza") == _key("Aziza")


async def test_a_name_the_engine_rules_refuse_is_refused_up_front(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("bayram.namevideo.service.engine_display", lambda text: None)
    world = _world(root)
    refusal = _refusal(await request_video(_req(), world.ports, POLICY))
    assert (refusal.code, refusal.reason) == (VideoRefusalCode.NAME, "bad_chars")


def test_the_cache_key_changes_with_cta_position_and_revision(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bottom = cache_key("qorbobo", "v1", "uz", "bottom", "Aziza")
    assert cache_key("qorbobo", "v1", "uz", "top", "Aziza") != bottom
    monkeypatch.setattr("bayram.namevideo.wire.CTA_REVISION", cta_copy.CTA_REVISION + 1)
    assert cache_key("qorbobo", "v1", "uz", "bottom", "Aziza") != bottom


def test_the_cache_key_changes_with_the_engine_build(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """§2.9: ``Template.version`` does not move when the engine's output does (feat/new-year
    changed loudness, a line and the Uzbek voice under ``v1``), so the engine's own files are
    in the key: a shared video from another engine build is never served."""
    from bayram.namevideo import wire

    bottom = cache_key("qorbobo", "v1", "uz", "bottom", "Aziza")
    monkeypatch.setattr(wire, "engine_fingerprint", lambda: "0123456789abcdef")
    assert cache_key("qorbobo", "v1", "uz", "bottom", "Aziza") != bottom

    engine = tmp_path / "engine"
    (engine / "templates" / "__pycache__").mkdir(parents=True)
    (engine / "templates" / "mahalla.py").write_text("LINE = 'plov'\n", encoding="utf-8")
    (engine / "templates" / "__pycache__" / "mahalla.cpython-313.pyc").write_bytes(b"x")
    before = wire.fingerprint_tree(engine)
    (engine / "templates" / "__pycache__" / "mahalla.cpython-313.pyc").write_bytes(b"y")
    assert wire.fingerprint_tree(engine) == before  # bytecode is not the engine
    (engine / "templates" / "mahalla.py").write_text("LINE = 'norin'\n", encoding="utf-8")
    assert wire.fingerprint_tree(engine) != before


def test_the_engine_fingerprint_reads_the_installed_engine_without_importing_it() -> None:
    import sys

    from bayram.namevideo import wire

    wire.engine_fingerprint.cache_clear()
    already = "bayram.newyear" in sys.modules
    printed = wire.engine_fingerprint()
    assert len(printed) == 16
    assert all(c in "0123456789abcdef" for c in printed)
    assert ("bayram.newyear" in sys.modules) is already


async def test_a_bad_photo_is_refused(root: Path) -> None:
    world = _world(root)
    refusal = _refusal(
        await request_video(
            _req(photo=PhotoUpload(b"GIF89a" + b"\x00" * 4096, "image/jpeg")), world.ports, POLICY
        )
    )
    assert (refusal.code, refusal.reason) == (VideoRefusalCode.PHOTO, "not_an_image")


async def test_a_photo_is_stored_without_a_cache_key(root: Path) -> None:
    world = _world(root)
    ticket = _ticket(
        await request_video(_req(photo=PhotoUpload(JPEG, "image/jpeg")), world.ports, POLICY)
    )
    row = world.repo.rows[ticket.video_id]
    assert (row.has_photo, row.cache_key) == (True, None)
    assert world.repo.photos[ticket.video_id] == (JPEG, "image/jpeg")
    assert "find_media" not in world.repo.calls


async def test_a_photo_is_dropped_for_a_template_without_a_slot(root: Path) -> None:
    world = _world(root)
    ticket = _ticket(
        await request_video(
            _req(template_id=PLAIN_TEMPLATE.id, photo=PhotoUpload(b"junk", "image/heic")),
            world.ports,
            POLICY,
        )
    )
    row = world.repo.rows[ticket.video_id]
    assert (row.has_photo, row.cache_key is not None) == (False, True)


async def test_in_flight_is_busy_even_with_a_cache_hit(root: Path) -> None:
    world = _world(root)
    busy = world.repo.add(new_video(owner=OWNER))
    world.repo.add_media(cache_key=_key())

    refusal = _refusal(await request_video(_req(), world.ports, POLICY))

    assert (refusal.code, refusal.video_id) == (VideoRefusalCode.BUSY, busy)


async def test_an_own_resend_claims_no_budget_and_is_throttled(root: Path) -> None:
    world = _world(root)
    media = world.repo.add_media(cache_key=_key())
    own = world.repo.add(new_video(owner=OWNER, cache_key=_key()), status="done", media_id=media.id)

    ticket = _ticket(await request_video(_req(), world.ports, POLICY))
    again = _refusal(await request_video(_req(), world.ports, POLICY))

    assert (ticket.video_id, ticket.cached, ticket.status) == (own, True, "done")
    assert world.queue.jobs == [(own, 1001, 55)]
    assert world.budget.used == {}
    assert (again.code, again.video_id) == (VideoRefusalCode.RESENT_RECENTLY, own)


async def test_a_shared_hit_claims_inserts_done_enqueues_delivery_and_extends_the_media(
    root: Path,
) -> None:
    world = _world(root)
    media = world.repo.add_media(cache_key=_key(), expires_at=NOW + timedelta(days=2))

    ticket = _ticket(await request_video(_req(), world.ports, POLICY))

    assert (ticket.cached, ticket.status) == (True, "done")
    row = world.repo.rows[ticket.video_id]
    assert (row.status, row.media_id, row.budget_day_index) == (
        "done",
        media.id,
        day_index_for(NOW),
    )
    assert world.budget.used == {OWNER: 1}
    assert world.queue.jobs == [(ticket.video_id, 1001, 55)]
    assert world.repo.media[media.id].expires_at == NOW + timedelta(days=POLICY.retention_days)
    assert "backlog" not in world.repo.calls


async def test_a_shared_hit_still_respects_the_daily_cap(root: Path) -> None:
    world = _world(root)
    world.budget.used[OWNER] = 1
    world.repo.add_media(cache_key=_key())

    refusal = _refusal(await request_video(_req(), world.ports, POLICY))

    assert refusal.code is VideoRefusalCode.DAILY_LIMIT
    assert refusal.limit == 1
    assert refusal.resets_at is not None


async def test_a_photo_request_never_reaches_the_shared_cache(root: Path) -> None:
    world = _world(root)
    world.repo.add_media(cache_key=_key())

    ticket = _ticket(
        await request_video(_req(photo=PhotoUpload(JPEG, "image/jpeg")), world.ports, POLICY)
    )

    assert (ticket.cached, ticket.status) == (False, "queued")


async def test_the_backlog_is_admission_control(root: Path) -> None:
    world = _world(root)
    for user in range(4):
        world.repo.add(new_video(owner=f"tg:{2000 + user}", user=2000 + user))

    refusal = _refusal(await request_video(_req(), world.ports, POLICY))

    assert refusal.code is VideoRefusalCode.QUEUE_FULL
    assert world.budget.used == {}


async def test_a_denied_claim_is_the_daily_limit(root: Path) -> None:
    world = _world(root)
    world.budget.used[OWNER] = 1
    refusal = _refusal(await request_video(_req(), world.ports, POLICY))
    assert refusal.code is VideoRefusalCode.DAILY_LIMIT


async def test_a_budget_error_fails_open(root: Path) -> None:
    world = _world(root, budget=FakeBudget(fail=True))
    ticket = _ticket(await request_video(_req(), world.ports, POLICY))
    assert world.repo.rows[ticket.video_id].budget_day_index is None


class _LosingRepo(FakeRepo):
    """Loses the insert race: in-flight is empty at step 7, the winner exists at step 12."""

    def __init__(self, winner: UUID) -> None:
        super().__init__()
        self.winner = winner
        self.in_flight_reads = 0

    async def insert(self, video: NewVideo) -> Result[UUID | None]:
        return ok(None)

    async def in_flight(self, owner_key: str) -> Result[UUID | None]:
        self.in_flight_reads += 1
        return ok(None if self.in_flight_reads == 1 else self.winner)


async def test_an_insert_conflict_refunds_and_is_busy(root: Path) -> None:
    world = _world(root)
    winner = uuid4()
    repo = _LosingRepo(winner)
    ports = dataclasses.replace(world.ports, repo=repo)

    refusal = _refusal(await request_video(_req(), ports, POLICY))

    assert (refusal.code, refusal.video_id) == (VideoRefusalCode.BUSY, winner)
    assert world.budget.refunds == [(OWNER, day_index_for(NOW))]


async def test_an_enqueue_error_fails_the_row_and_refunds(root: Path) -> None:
    world = _world(root, queue=FakeQueue(fail=True))

    refusal = _refusal(await request_video(_req(), world.ports, POLICY))

    assert refusal.code is VideoRefusalCode.UNAVAILABLE
    (row,) = world.repo.rows.values()
    assert (row.status, row.failure_code) == ("failed", "enqueue")
    assert world.budget.refunds == [(OWNER, day_index_for(NOW))]


async def test_logs_never_carry_the_name_or_the_key(
    root: Path, caplog: pytest.LogCaptureFixture
) -> None:
    world = _world(root)
    canary = "Zarafshonbek"
    with caplog.at_level(logging.DEBUG):
        _ticket(await request_video(_req(name=canary), world.ports, POLICY))
        _refusal(await request_video(_req(name=canary), world.ports, POLICY))

    text = "\n".join(f"{r.getMessage()} {r.__dict__}" for r in caplog.records)
    assert canary not in text
    assert _key(canary) not in text
    assert "namevideo.requested" in text
