"""The web's Redis limiter, and the lyric budget built on it — both refuse CLOSED.

WEB_AND_MINI_APP_BUILD_PLAN §2 ("Turnstile + fail-closed limiter on web") and §4.1 R1 item 4.
A browser has no inbound throttle in front of it and an anonymous visitor can open sittings
without limit, so the free lyric write — the first vendor spend in the product — is counted per
caller AND per IP address in Redis, and a counter that cannot be read refuses the write.

**Fixed windows.** Each rule's key carries the window index (``…:{rule}:{subject}:{index}``), so
``INCR`` then ``EXPIRE`` in one transaction can never leave an immortal counter: the key name
retires with its window whatever its TTL says. A refused attempt still counts, which is what
makes a ceiling a ceiling (the rule ``bayram.lyric_budget`` states). Written fresh rather than
imported from ``bayram.admin.security.ratelimit``: this process must not load ``bayram.admin``.

**:class:`WebLyricBudget` is a ``bayram.lyric_budget.LyricBudgetStore``**, so
``LyricService`` with ``FAIL_CLOSED`` is the policy that turns a Redis fault into a refusal
(``BudgetUnavailable``) rather than an uncounted write. For a signed-in account the durable
per-account daily budget (``bayram.db.lyric_budget.SqlLyricBudget``, the bot's 20 a day) is
claimed after the Redis rules pass; an anonymous visitor has no account row, so the Redis day
rule keyed on their visitor cookie is their daily budget. The Redis rules bound the visitor
cookie (which a script can drop) by the IP address it came from.

**Shared addresses.** Uzbek mobile carriers put many subscribers behind one address (CGNAT), so
the per-IP ceilings are deliberately several times the per-caller ones; they exist to stop one
machine minting cookies, not to ration a neighbourhood. ``BAYRAM_WEBAPI_TRUSTED_PROXY_HOPS``
must be set behind the tunnel (2 in production), or every caller is Caddy's loopback address
and shares one bucket — the lifespan warns at boot when it is not.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Final, Protocol

from redis.asyncio import Redis

from bayram.contracts import Err, Result, err, ok
from bayram.errors import BayramError
from bayram.lyric_budget import LyricBudgetStore, LyricBudgetVerdict

__all__ = [
    "LYRIC_RULES_BY_CALLER",
    "LYRIC_RULES_BY_IP",
    "NEWYEAR_RULES_BY_CALLER",
    "NEWYEAR_RULES_BY_IP",
    "NEWYEAR_SEND_RULES_BY_CALLER",
    "NAMEVIDEO_RULES_BY_CALLER",
    "NAMEVIDEO_RULES_BY_IP",
    "NAMEVIDEO_SEND_RULES_BY_CALLER",
    "SHARE_MEDIA_RULES_BY_IP",
    "SHARE_PAGE_RULES_BY_IP",
    "CounterStore",
    "LimitRule",
    "LimitVerdict",
    "RedisCounterStore",
    "WebLimiter",
    "WebLyricBudget",
    "lyric_subjects",
    "namevideo_send_subjects",
    "namevideo_subjects",
    "newyear_send_subjects",
    "newyear_subjects",
    "share_subjects",
]

_KEY_PREFIX: Final[str] = "bayram:webapi:limit"


class CounterStore(Protocol):
    """One fixed-window counter: add one and read the total. Raises on a storage fault."""

    async def hit(self, key: str, *, ttl_s: int) -> int: ...


class RedisCounterStore:
    """:class:`CounterStore` over Redis: ``INCR`` and ``EXPIRE`` in one transaction."""

    __slots__ = ("_client",)

    def __init__(self, client: Redis[str]) -> None:
        self._client = client

    async def hit(self, key: str, *, ttl_s: int) -> int:
        async with self._client.pipeline(transaction=True) as pipe:
            pipe.incr(key, 1)
            pipe.expire(key, ttl_s)
            results = await pipe.execute()
        return int(results[0])


@dataclass(frozen=True, slots=True)
class LimitRule:
    """``limit`` hits per ``window``, under a short stable ``name`` that is part of the key."""

    name: str
    limit: int
    window: timedelta

    @property
    def window_s(self) -> int:
        return int(self.window.total_seconds())


@dataclass(frozen=True, slots=True)
class LimitVerdict:
    """The limiter's answer. On a refusal, ``rule`` is the first rule over its ceiling."""

    is_allowed: bool
    used: int
    limit: int
    resets_at: datetime
    rule: str | None = None

    def retry_after_s(self, now: datetime) -> int:
        return max(1, int((self.resets_at - now).total_seconds()))


def _window_end(now: datetime, window_s: int) -> datetime:
    index = int(now.timestamp()) // window_s
    return datetime.fromtimestamp((index + 1) * window_s, tz=UTC)


class WebLimiter:
    """Checks ``(subject, rule)`` pairs in order, charging each up to the first refusal."""

    __slots__ = ("_counters",)

    def __init__(self, counters: CounterStore) -> None:
        self._counters = counters

    async def check(
        self, subjects: Sequence[tuple[str, LimitRule]], *, now: datetime
    ) -> Result[LimitVerdict]:
        """Charge each pair in order; refused at the first over its ceiling. ``Err`` on a fault.

        Charging STOPS at the first refusal: the refusing bucket counts the attempt (that is
        what makes a ceiling a ceiling), but the pairs after it are not touched. Callers list
        the narrow subject first (:func:`lyric_subjects`: the caller, then the address), so a
        caller already over their own ceiling cannot keep spending the per-IP bucket that every
        neighbour behind the same CGNAT address shares — one abuser must not shut the whole
        address out. A script that drops its cookie still passes its (fresh) caller rules and
        is charged per IP, which is the case the per-IP rules exist for.
        """
        refused: LimitVerdict | None = None
        tightest: LimitVerdict | None = None
        for subject, rule in subjects:
            index = int(now.timestamp()) // rule.window_s
            key = f"{_KEY_PREFIX}:{rule.name}:{subject}:{index}"
            try:
                used = await self._counters.hit(key, ttl_s=rule.window_s)
            except Exception as exc:
                return err(
                    BayramError(
                        "the web rate limiter could not be reached",
                        is_retryable=True,
                        context={"rule": rule.name},
                        cause=exc,
                    )
                )
            verdict = LimitVerdict(
                is_allowed=used <= rule.limit,
                used=used,
                limit=rule.limit,
                resets_at=_window_end(now, rule.window_s),
                rule=rule.name,
            )
            if not verdict.is_allowed:
                refused = verdict
                break
            if tightest is None or verdict.limit - verdict.used < tightest.limit - tightest.used:
                tightest = verdict
        if refused is not None:
            return ok(refused)
        if tightest is None:
            return ok(LimitVerdict(is_allowed=True, used=0, limit=0, resets_at=now))
        return ok(tightest)


#: Per caller (account or visitor cookie): a burst ceiling and a day. The day mirrors the bot's
#: per-account budget default (``lyric_writes_per_day``, 20) and is set from it at wiring time.
LYRIC_RULES_BY_CALLER: Final[tuple[LimitRule, ...]] = (
    LimitRule(name="lyrics-caller-min", limit=4, window=timedelta(minutes=1)),
    LimitRule(name="lyrics-caller-day", limit=20, window=timedelta(days=1)),
)
#: Per IP address — several callers' worth, for the shared-address reason in the docstring.
LYRIC_RULES_BY_IP: Final[tuple[LimitRule, ...]] = (
    LimitRule(name="lyrics-ip-min", limit=20, window=timedelta(minutes=1)),
    LimitRule(name="lyrics-ip-day", limit=200, window=timedelta(days=1)),
)


def lyric_subjects(
    *,
    caller_key: str,
    ip: str | None,
    writes_per_day: int,
) -> tuple[tuple[str, LimitRule], ...]:
    """The pairs one lyric write is charged against. ``caller_key`` is ``acct:…`` / ``vis:…``."""
    # Order matters: the caller's own rules first, so a caller over them stops being charged
    # before the shared per-IP buckets (:meth:`WebLimiter.check`).
    pairs: list[tuple[str, LimitRule]] = []
    for rule in LYRIC_RULES_BY_CALLER:
        limit = writes_per_day if rule.name == "lyrics-caller-day" else rule.limit
        pairs.append((caller_key, LimitRule(name=rule.name, limit=limit, window=rule.window)))
    # No address at all is one shared bucket, which is the safe direction.
    pairs.extend((f"ip:{ip or 'unknown'}", rule) for rule in LYRIC_RULES_BY_IP)
    return tuple(pairs)


#: New Year card renders (NEW_YEAR_CARDS_SPEC §5.4), per Telegram account. Every render is also
#: capped per account per day by the durable budget (§2.10) and globally by the backlog (§2.8);
#: this is the burst brake in front of them, and it refuses CLOSED.
NEWYEAR_RULES_BY_CALLER: Final[tuple[LimitRule, ...]] = (
    LimitRule(name="newyear.burst", limit=3, window=timedelta(minutes=1)),
)
#: Per IP address: a backstop only, loose enough for a CGNAT address (module docstring).
NEWYEAR_RULES_BY_IP: Final[tuple[LimitRule, ...]] = (
    LimitRule(name="newyear.ip.burst", limit=10, window=timedelta(minutes=1)),
    LimitRule(name="newyear.ip.day", limit=30, window=timedelta(days=1)),
)
#: The Mini App's "send to my chat" (§5.6), per account. ``claim_resend`` adds 30 s per card.
NEWYEAR_SEND_RULES_BY_CALLER: Final[tuple[LimitRule, ...]] = (
    LimitRule(name="newyear.send", limit=5, window=timedelta(minutes=10)),
)


def newyear_subjects(*, caller_key: str, ip: str | None) -> tuple[tuple[str, LimitRule], ...]:
    """The pairs one card render is charged against: the account first, then the address."""
    pairs: list[tuple[str, LimitRule]] = [(caller_key, rule) for rule in NEWYEAR_RULES_BY_CALLER]
    pairs.extend((f"ip:{ip or 'unknown'}", rule) for rule in NEWYEAR_RULES_BY_IP)
    return tuple(pairs)


def newyear_send_subjects(*, caller_key: str) -> tuple[tuple[str, LimitRule], ...]:
    """The pairs one "send to my chat" is charged against: the account only."""
    return tuple((caller_key, rule) for rule in NEWYEAR_SEND_RULES_BY_CALLER)


#: New Year name-video renders (NEW_YEAR_NAME_VIDEO_SPEC §5.4), per Telegram account: the burst
#: brake in front of the durable 1/day budget and the global backlog. Refuses CLOSED.
NAMEVIDEO_RULES_BY_CALLER: Final[tuple[LimitRule, ...]] = (
    LimitRule(name="namevideo.burst", limit=3, window=timedelta(minutes=1)),
)
#: Per IP address: a backstop only, loose enough for a CGNAT address.
NAMEVIDEO_RULES_BY_IP: Final[tuple[LimitRule, ...]] = (
    LimitRule(name="namevideo.ip.burst", limit=10, window=timedelta(minutes=1)),
    LimitRule(name="namevideo.ip.day", limit=30, window=timedelta(days=1)),
)
#: The Mini App's "send to my chat" for a name video (§5.6), per account.
NAMEVIDEO_SEND_RULES_BY_CALLER: Final[tuple[LimitRule, ...]] = (
    LimitRule(name="namevideo.send", limit=5, window=timedelta(minutes=10)),
)


def namevideo_subjects(*, caller_key: str, ip: str | None) -> tuple[tuple[str, LimitRule], ...]:
    """The pairs one name-video render is charged against: the account, then the address."""
    pairs: list[tuple[str, LimitRule]] = [(caller_key, rule) for rule in NAMEVIDEO_RULES_BY_CALLER]
    pairs.extend((f"ip:{ip or 'unknown'}", rule) for rule in NAMEVIDEO_RULES_BY_IP)
    return tuple(pairs)


def namevideo_send_subjects(*, caller_key: str) -> tuple[tuple[str, LimitRule], ...]:
    """The pairs one name-video "send to my chat" is charged against: the account only."""
    return tuple((caller_key, rule) for rule in NAMEVIDEO_SEND_RULES_BY_CALLER)


#: The public share page's lookups, per IP address (``GET /g/{code}``). A code is ≥ 59 bits,
#: so this is not what makes codes unguessable — it is the brake on one machine walking them
#: or hammering the database, generous enough for a family chat behind one CGNAT address.
SHARE_PAGE_RULES_BY_IP: Final[tuple[LimitRule, ...]] = (
    LimitRule(name="share-ip-min", limit=60, window=timedelta(minutes=1)),
    LimitRule(name="share-ip-hour", limit=600, window=timedelta(hours=1)),
)
#: The share page's audio and lyric card (``/g/{code}/audio``, ``/g/{code}/lyrics``). An
#: ``<audio>`` element makes several range requests per play, so the ceiling is higher.
SHARE_MEDIA_RULES_BY_IP: Final[tuple[LimitRule, ...]] = (
    LimitRule(name="share-media-ip-min", limit=300, window=timedelta(minutes=1)),
)


def share_subjects(
    rules: Sequence[LimitRule], *, ip: str | None
) -> tuple[tuple[str, LimitRule], ...]:
    """The pairs one share lookup is charged against: the address only (nobody is signed in)."""
    return tuple((f"ip:{ip or 'unknown'}", rule) for rule in rules)


class WebLyricBudget:
    """``LyricBudgetStore`` for one web lyric write: the Redis rules, then the account's day.

    Bound to its subjects when built (one per request), so the ``telegram_user_id`` the service
    passes is used only for the account budget — an anonymous visitor's write is charged to
    their visitor key and IP, and ``account_budget`` is ``None``.
    """

    __slots__ = ("_account_budget", "_account_id", "_limiter", "_subjects")

    def __init__(
        self,
        limiter: WebLimiter,
        subjects: Sequence[tuple[str, LimitRule]],
        *,
        account_budget: LyricBudgetStore | None = None,
        account_id: int | None = None,
    ) -> None:
        self._limiter = limiter
        self._subjects = tuple(subjects)
        self._account_budget = account_budget
        self._account_id = account_id

    async def claim_lyric_write(
        self, telegram_user_id: int, *, now: datetime
    ) -> Result[LyricBudgetVerdict]:
        checked = await self._limiter.check(self._subjects, now=now)
        if isinstance(checked, Err):
            return checked
        verdict = checked.value
        if not verdict.is_allowed:
            return ok(
                LyricBudgetVerdict(
                    is_allowed=False,
                    used=verdict.used,
                    limit=verdict.limit,
                    resets_at=verdict.resets_at,
                )
            )
        if self._account_budget is not None and self._account_id is not None:
            return await self._account_budget.claim_lyric_write(self._account_id, now=now)
        return ok(
            LyricBudgetVerdict(
                is_allowed=True,
                used=verdict.used,
                limit=verdict.limit,
                resets_at=verdict.resets_at,
            )
        )
