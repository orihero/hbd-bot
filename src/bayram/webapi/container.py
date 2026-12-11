"""The web API's composition root: engine, Redis, the archive, the media signer, the meter.

**Emphatically not** ``bayram.runtime.container.build_container``: that builds the vendor
adapters, an ffmpeg post-processor and a Telegram ``Bot`` from the model that holds every
outbound credential. The web API renders nothing and messages nobody — it enqueues work for the
worker — so none of that may be in its address space. The two HTTP clients it does hold are
Turnstile's and Rahmat's: the checkout's rail (:mod:`bayram.webapi.checkout_rail`) is built from
:func:`bayram.webapi.boot.rhmt_credentials_for`, the values the boot refusal judges.

**Connections.** ``3 + 2``, like the gateway. With bot 30, worker 30, admin 10 and gateway 5
that is 80 of a stock ``max_connections`` of 100; docs/deployment/13-webapi.md re-argues it.
Every route here is one short read with no vendor call inside it — except the checkout's one
Rahmat invoice call, which holds no database connection while it waits.

**Redis is lazy**, as for the gateway and the admin panel: ``Redis.from_url`` does not connect,
so a Redis outage degrades ``/readyz`` instead of stopping the boot.

**M1's wizard resources** (WEB_AND_MINI_APP_BUILD_PLAN §4.1, §4.4): the ``web_drafts`` store, the
visitor-cookie signer (under the session key — an ephemeral one outside production when it is
blank, as for the media key), the Redis limiter's counters, the per-account lyric budget, the
Turnstile verifier (``None`` when no secret is configured: every anonymous lyric write is then
refused) and the lyric writer. This process holds no LLM key (boot-refused), so the writer is
:class:`bayram.app.lyrics.queued.QueuedLyricWriter`: it enqueues the worker's
``write_web_lyrics`` job on :attr:`WebApiContainer.queue` and waits at most
``BAYRAM_WEBAPI_LYRIC_WAIT_S`` for the answer (WEB_AND_MINI_APP_BUILD_PLAN §10, go-live item 1).
A timeout or a Redis fault is a 503 from the route, never an uncharged write. Tests inject a
fake writer.

**The balance spend** is the same shape: ``POST /api/checkout/credit`` asks the worker's
``start_web_song`` job (:class:`bayram.app.ordering.queued.QueuedSongStarter`) to run the bot's
Confirm sequence for the draft, because this process neither persists an order nor writes a
credit. ``job_for`` hands the starter a handle on an existing job without ``bayram.app``
importing arq.

**The queue is its own Redis client.** :attr:`WebApiContainer.redis` decodes responses to text
(the limiter, the SSE reader); arq pickles its jobs and results, so it needs a bytes client. It
is built from a lazy connection pool as the Payme gateway's is, so Redis being down at boot
degrades the lyric route instead of stopping the process.

**New Year cards** (NEW_YEAR_CARDS_SPEC §5.1): :attr:`WebApiContainer.newyear` holds the
:class:`bayram.cards.service.CardPorts` — the card repo and the per-account daily budget over this
pool, the denylist moderator and :class:`bayram.cards.queue.ArqCardQueue` over the **bytes**
:attr:`WebApiContainer.queue` — and the policy, resolved with ``host_ok=True`` (this process has
no ffmpeg to probe; the worker re-checks every job). Building it never stops the boot: a fault
is logged and the field is ``None``, so every ``/api/newyear/*`` route answers 503 while songs
keep running (§1). Only light ``bayram.cards`` modules are imported: no PIL, no numpy (§5.8).

**New Year name videos** (NEW_YEAR_NAME_VIDEO_SPEC §5.1): :attr:`WebApiContainer.namevideo`
holds the :class:`bayram.namevideo.service.VideoPorts` — the SQL repo and daily budget
(:mod:`bayram.db.name_videos`), the cards' denylist moderator,
:class:`bayram.namevideo.queue.ArqNameVideoQueue` over the **bytes** queue and the
:class:`bayram.namevideo.offer.OfferReader` over ``namevideo_root(settings)`` (read-only here:
the previews and the offer) — and the policy, resolved with ``host_ok=True``. As for cards,
building it never stops the boot; ``None`` makes every ``/api/namevideo/*`` route answer 503.
Only the light ``bayram.namevideo`` modules are imported: never the engine, cv2 or PIL.

**The render gate** mirrors ``AppContainer``: the credit ledger over the plain no-op provider.
``render_gate_is_free`` is true only when no ledger is wired, and the lifespan hands it to
``bayram.free_song_guard.refuse_a_free_render_gate``, which refuses that in production.
"""

from __future__ import annotations

import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Final

import httpx
from arq import ArqRedis
from arq.jobs import Job
from redis.asyncio import ConnectionPool, Redis
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from bayram.app.lyrics.queued import QueuedLyricWriter
from bayram.app.ordering.queued import DEFAULT_SONG_WAIT_S, QueuedSongStarter, SongStarter
from bayram.app.sharing.prepared import QueuedSharePreparer, SharePreparer
from bayram.cards.policy import NewYearCardPolicy, resolve_newyear_card_policy
from bayram.cards.queue import ArqCardQueue
from bayram.cards.service import CardPorts
from bayram.cards.text import DenylistModerator
from bayram.commerce.reader import CommerceSettingsReader
from bayram.commerce.settings import commerce_defaults
from bayram.contracts import PaymentProvider, Storage
from bayram.db.base import utc_now
from bayram.db.credits import SqlCreditLedger
from bayram.db.engine import create_engine, create_session_factory
from bayram.db.lyric_budget import SqlLyricBudget
from bayram.db.models import Base
from bayram.db.name_video_purchases import SqlNameVideoPurchases
from bayram.db.name_videos import SqlNameVideoRepo, SqlVideoBudget
from bayram.db.newyear_cards import SqlCardBudget, SqlNewYearCardRepo
from bayram.db.web_drafts import SqlWebDrafts
from bayram.entitlements import EntitlementStore, resolve_entitlement_policy
from bayram.logging import get_logger
from bayram.lyric_budget import LyricBudgetStore, resolve_lyric_budget_policy
from bayram.media_urls import MIN_SECRET_BYTES, HmacMediaSigner
from bayram.namevideo.offer import OfferReader
from bayram.namevideo.policy import NameVideoPolicy, namevideo_root, resolve_name_video_policy
from bayram.namevideo.queue import ArqNameVideoQueue
from bayram.namevideo.service import VideoPorts
from bayram.payments import CreditGatedPaymentProvider, NoopPaymentProvider
from bayram.rhmt.settings import RhmtSettings
from bayram.storage import LocalFileStorage
from bayram.webapi.checkout_rail import WebRahmatRail, build_web_rahmat_rail
from bayram.webapi.limiter import CounterStore, RedisCounterStore, WebLimiter
from bayram.webapi.settings import WebApiSettings
from bayram.webapi.turnstile import HttpTurnstileVerifier, TurnstileVerifier
from bayram.webapi.visitor import VisitorSigner

if TYPE_CHECKING:
    from bayram.app.lyrics import LyricWriter

__all__ = [
    "WEBAPI_MAX_OVERFLOW",
    "WEBAPI_POOL_SIZE",
    "NameVideoWebPorts",
    "NewYearWebPorts",
    "WebApiContainer",
    "build_namevideo_web_ports",
    "build_newyear_web_ports",
    "build_webapi_container",
]

_LOGGER: Final = get_logger(__name__)

WEBAPI_POOL_SIZE: Final[int] = 3
WEBAPI_MAX_OVERFLOW: Final[int] = 2

_SQLITE_PREFIX: Final[str] = "sqlite"

#: Turnstile's ``siteverify`` is one small POST; a slow answer is an unavailable one.
_TURNSTILE_TIMEOUT_S: Final[float] = 5.0


@dataclass(frozen=True, slots=True)
class NewYearWebPorts:
    """What the New Year routes need (NEW_YEAR_CARDS_SPEC §5.1). Immutable."""

    ports: CardPorts
    #: Resolved with ``host_ok=True``; the worker re-checks the switch and the host (§2.8).
    policy: NewYearCardPolicy


@dataclass(frozen=True, slots=True)
class NameVideoWebPorts:
    """What the name-video routes need (NEW_YEAR_NAME_VIDEO_SPEC §5.1). Immutable."""

    ports: VideoPorts
    #: Resolved with ``host_ok=True``; the worker re-checks the switch and the host (§2.8).
    policy: NameVideoPolicy
    #: The host's offer and the previews folder it names (§2.5), cached for 60 s.
    offer: OfferReader

    @property
    def is_visible(self) -> bool:
        """Switched on AND something is offered: the ``features.nameVideos`` flag (§2.13)."""
        return self.policy.enabled and bool(self.offer.current())


@dataclass(frozen=True, slots=True)
class WebApiContainer:
    """Every long-lived resource the web API holds, already built. Immutable."""

    settings: WebApiSettings
    engine: AsyncEngine
    session_factory: async_sessionmaker[AsyncSession]
    redis: Redis[str]
    #: The archive, read-only in practice: the media route calls ``size`` and ``open_range``.
    storage: Storage
    media_signer: HmacMediaSigner
    payment: PaymentProvider
    credits: EntitlementStore | None
    clock: Callable[[], datetime]
    # -- M1: the wizard (defaulted so an M0-shaped construction still builds) --
    web_drafts: SqlWebDrafts | None = None
    visitor_signer: VisitorSigner | None = None
    counters: CounterStore | None = None
    lyric_budget: LyricBudgetStore | None = None
    turnstile: TurnstileVerifier | None = None
    lyric_writer: LyricWriter | None = None
    http_client: httpx.AsyncClient | None = None
    # -- M1 part 2: the checkout and the library --
    #: The Rahmat rail (``bayram.webapi.checkout_rail``); ``None`` without credentials, which
    #: production refuses at boot — ``POST /api/checkout`` then answers 503.
    rahmat: WebRahmatRail | None = None
    # -- go-live: the lyric writer's queue --
    #: The arq handle :class:`QueuedLyricWriter` enqueues on (bytes, unlike :attr:`redis`).
    queue: ArqRedis | None = None
    # -- M2: the Mini App --
    #: ``savePreparedInlineMessage`` through the worker (this process holds no bot token),
    #: for ``POST /api/orders/{id}/share/prepared``. ``None``: that route answers 503.
    share_preparer: SharePreparer | None = None
    # -- New Year 2027 cards --
    #: ``None``: not wired (or its build failed); every ``/api/newyear/*`` route answers 503.
    newyear: NewYearWebPorts | None = None
    # -- New Year name videos --
    #: ``None``: not wired (or its build failed); every ``/api/namevideo/*`` route answers 503.
    namevideo: NameVideoWebPorts | None = None
    # -- the balance spend --
    #: Starts a song from the balance through the worker (``bayram.app.ordering.queued``), for
    #: ``POST /api/checkout/credit``: this process never writes a credit and never persists an
    #: order itself. ``None``: that route answers 503.
    song_starter: SongStarter | None = None
    # -- live commerce settings (DECISIONS.md D34) --
    #: The operator's price and sale switch behind this process's TTL cache, read once per
    #: ``GET /api/catalog`` and ``POST /api/checkout``. Built ONCE at boot, defaulted to this
    #: process's env. ``None`` (a hand-built container) prices from env exactly as before.
    commerce: CommerceSettingsReader | None = None

    @property
    def limiter(self) -> WebLimiter | None:
        """The fail-closed limiter over :attr:`counters`, or ``None`` when none is wired."""
        return None if self.counters is None else WebLimiter(self.counters)

    @property
    def render_gate(self) -> PaymentProvider:
        """The credit-gated provider, or the bare no-op one when no ledger is wired."""
        if self.credits is None:
            return self.payment
        return CreditGatedPaymentProvider(self.payment, self.credits)

    @property
    def render_gate_is_free(self) -> bool:
        """Read by ``refuse_a_free_render_gate``; see the module docstring."""
        return isinstance(self.render_gate, NoopPaymentProvider)

    async def aclose(self) -> None:
        """Release the HTTP clients, Redis and the pool, reporting each failure separately."""
        if self.rahmat is not None:
            try:
                await self.rahmat.aclose()
            except Exception as exc:
                _LOGGER.warning(
                    "the Rahmat client did not close cleanly",
                    extra={"event": "webapi.container.rhmt_close_failed", "detail": repr(exc)},
                )
        if self.queue is not None:
            try:
                await self.queue.aclose()  # type: ignore[attr-defined]
            except Exception as exc:
                _LOGGER.warning(
                    "the web API job queue did not close cleanly",
                    extra={"event": "webapi.container.queue_close_failed", "detail": repr(exc)},
                )
        if self.http_client is not None:
            try:
                await self.http_client.aclose()
            except Exception as exc:
                _LOGGER.warning(
                    "web API HTTP client did not close cleanly",
                    extra={"event": "webapi.container.http_close_failed", "detail": repr(exc)},
                )
        try:
            # ``aclose`` since redis-py 5.0.1; the pinned types-redis stubs predate it (the
            # suppression ``bayram.admin.container`` carries, for the same stub).
            await self.redis.aclose()  # type: ignore[attr-defined]
        except Exception as exc:
            _LOGGER.warning(
                "web API redis client did not close cleanly",
                extra={"event": "webapi.container.redis_close_failed", "detail": repr(exc)},
            )
        await self.engine.dispose()


def _media_signer(settings: WebApiSettings) -> HmacMediaSigner:
    """The signer over ``BAYRAM_WEBAPI_MEDIA_URL_KEY``, or an ephemeral one outside prod.

    Production never reaches the ephemeral branch: ``refuse_missing_web_secrets`` has already
    refused a blank key. On a dev box a blank key means "links last until the next restart",
    which is said once at WARNING.
    """
    configured = settings.secret("webapi_media_url_key")
    if configured:
        return HmacMediaSigner(configured.encode("ascii"))
    _LOGGER.warning(
        "no media URL key is configured; minting an ephemeral one, so /m/ links stop working "
        "at the next restart",
        extra={"event": "webapi.boot.ephemeral_media_key", "environment": settings.environment},
    )
    return HmacMediaSigner(secrets.token_bytes(MIN_SECRET_BYTES))


def _visitor_signer(settings: WebApiSettings) -> VisitorSigner:
    """The visitor-cookie signer over the session key, or an ephemeral one outside prod."""
    configured = settings.secret("webapi_session_key")
    if configured:
        return VisitorSigner(configured.encode("ascii"))
    _LOGGER.warning(
        "no session key is configured; minting an ephemeral one, so anonymous drafts are "
        "orphaned at the next restart",
        extra={"event": "webapi.boot.ephemeral_session_key", "environment": settings.environment},
    )
    return VisitorSigner(secrets.token_bytes(MIN_SECRET_BYTES))


def _turnstile(settings: WebApiSettings, client: httpx.AsyncClient) -> TurnstileVerifier | None:
    secret = settings.secret("webapi_turnstile_secret")
    if not secret:
        _LOGGER.warning(
            "no Turnstile secret is configured; every anonymous lyric write is refused",
            extra={"event": "webapi.boot.turnstile_unset", "environment": settings.environment},
        )
        return None
    return HttpTurnstileVerifier(client, secret=secret)


def build_newyear_web_ports(
    settings: WebApiSettings,
    *,
    session_factory: async_sessionmaker[AsyncSession],
    queue: ArqRedis,
    clock: Callable[[], datetime],
) -> NewYearWebPorts | None:
    """The card ports, or ``None`` (logged) if anything about them fails. Never raises (§1)."""
    try:
        ports = CardPorts(
            repo=SqlNewYearCardRepo(session_factory),
            budget=SqlCardBudget(session_factory),
            queue=ArqCardQueue(queue),
            moderator=DenylistModerator(),
            clock=clock,
        )
        policy = resolve_newyear_card_policy(settings, host_ok=True)
    except Exception as exc:
        _LOGGER.error(  # noqa: TRY400 -- the type name only; a traceback could carry config
            "the New Year card ports could not be built; cards answer 503",
            extra={"event": "webapi.boot.newyear_unwired", "detail": type(exc).__name__},
        )
        return None
    return NewYearWebPorts(ports=ports, policy=policy)


def build_namevideo_web_ports(
    settings: WebApiSettings,
    *,
    session_factory: async_sessionmaker[AsyncSession],
    queue: ArqRedis,
    clock: Callable[[], datetime],
) -> NameVideoWebPorts | None:
    """The name-video ports, or ``None`` (logged) if anything about them fails. Never raises."""
    try:
        reader = OfferReader(namevideo_root(settings))
        ports = VideoPorts(
            repo=SqlNameVideoRepo(session_factory),
            budget=SqlVideoBudget(session_factory),
            queue=ArqNameVideoQueue(queue),
            moderator=DenylistModerator(),
            offer=reader.current,
            clock=clock,
            purchases=SqlNameVideoPurchases(session_factory),
        )
        policy = resolve_name_video_policy(settings, host_ok=True)
    except Exception as exc:
        _LOGGER.error(  # noqa: TRY400 -- the type name only; a traceback could carry config
            "the name-video ports could not be built; name videos answer 503",
            extra={"event": "webapi.boot.namevideo_unwired", "detail": type(exc).__name__},
        )
        return None
    return NameVideoWebPorts(ports=ports, policy=policy, offer=reader)


async def build_webapi_container(
    settings: WebApiSettings,
    *,
    clock: Callable[[], datetime] = utc_now,
    with_credits: bool = True,
    rhmt_settings: RhmtSettings | None = None,
) -> WebApiContainer:
    """Build everything from configuration. No I/O beyond the SQLite schema shortcut.

    ``with_credits=False`` exists for the one test that proves the free-gate refusal fires; no
    caller in ``src/`` passes it. ``rhmt_settings`` is the lifespan's (a test's fixed Rahmat
    model); ``None`` reads ``.env.rhmt`` as every other process does.
    """
    engine = create_engine(
        settings.database_url, pool_size=WEBAPI_POOL_SIZE, max_overflow=WEBAPI_MAX_OVERFLOW
    )
    if settings.database_url.startswith(_SQLITE_PREFIX):
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
    session_factory = create_session_factory(engine)
    redis: Redis[str] = Redis.from_url(settings.redis_url, decode_responses=True)
    credits: EntitlementStore | None = (
        SqlCreditLedger(session_factory, policy=resolve_entitlement_policy(settings))
        if with_credits
        else None
    )
    http_client = httpx.AsyncClient(timeout=_TURNSTILE_TIMEOUT_S)
    queue = ArqRedis(ConnectionPool.from_url(settings.redis_url))
    return WebApiContainer(
        settings=settings,
        engine=engine,
        session_factory=session_factory,
        redis=redis,
        storage=LocalFileStorage(settings.archive_root),
        media_signer=_media_signer(settings),
        payment=NoopPaymentProvider(),
        credits=credits,
        clock=clock,
        web_drafts=SqlWebDrafts(session_factory, clock=clock),
        visitor_signer=_visitor_signer(settings),
        counters=RedisCounterStore(redis),
        lyric_budget=SqlLyricBudget(session_factory, policy=resolve_lyric_budget_policy(settings)),
        turnstile=_turnstile(settings, http_client),
        lyric_writer=QueuedLyricWriter(queue, wait_s=settings.webapi_lyric_wait_s),
        http_client=http_client,
        rahmat=build_web_rahmat_rail(
            settings, session_factory=session_factory, redis=redis, rhmt_settings=rhmt_settings
        ),
        queue=queue,
        share_preparer=QueuedSharePreparer(queue),
        newyear=build_newyear_web_ports(
            settings, session_factory=session_factory, queue=queue, clock=clock
        ),
        namevideo=build_namevideo_web_ports(
            settings, session_factory=session_factory, queue=queue, clock=clock
        ),
        song_starter=QueuedSongStarter(
            queue, job_for=lambda job_id: Job(job_id, queue), wait_s=DEFAULT_SONG_WAIT_S
        ),
        commerce=CommerceSettingsReader(session_factory, commerce_defaults(settings)),
    )
