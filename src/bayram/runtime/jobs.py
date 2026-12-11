"""The render job's public names, and the ``WorkerSettings`` that hosts every job.

The render job itself was split out (WEB_AND_MINI_APP_BUILD_PLAN §4.3 item 1):

* :mod:`bayram.runtime.render.core` — ``run_order``: the retry ladder, the settlement, the
  scopes and the cancellation path, for every destination;
* :mod:`bayram.runtime.render.telegram` — :func:`generate_and_deliver` and the
  ``TelegramDeliverer``: the kit is sent to the chat that asked for it and the wizard is
  un-parked;
* :mod:`bayram.runtime.render.library` — :func:`deliver_to_library` and the
  ``LibraryDeliverer``: a web or Mini App order is kept in the archive and nothing is sent.

Every name this module exported before the split is still importable from here — the job
functions, the context keys and the job-name strings, which are unchanged because the admin
panel and the Payme gateway enqueue by name. The private helpers are re-exported too, so the
many docstrings that cite ``runtime.jobs._settle`` and friends still point at real objects.

It also assembles ``WorkerSettings``, which is where every OTHER job lives. There are twelve
of them now, each in its own module and each registered here:

* the hourly retention sweep (:mod:`bayram.runtime.retention_job`). Until it was added,
  ``functions`` held one entry and ``cron_jobs`` did not exist, so ``purge_expired`` —
  complete, tested and legally required — was called by nothing at all;
* the hourly vendor balance poll (:mod:`bayram.runtime.vendor_balance_job`), the only thing in
  the system that asks a vendor how much credit is left. It runs HERE, in the worker, and
  never in the admin process, which holds no vendor key and no HTTP client by design;
* the nightly activity snapshot (:mod:`bayram.runtime.activity_job`), which gives
  ``users.last_seen_at`` — a gauge that is overwritten every minute — a history that can be
  charted;
* the settled-payment notification and the five-minutely Payme sweep
  (:mod:`bayram.runtime.payme_jobs`). These two are the first entries here whose ENQUEUE side is
  not in this repository's bot or admin process at all: the Payme gateway is a fourth process
  that holds the cashbox key and NO Telegram token, so "tell the customer their payment
  landed" is necessarily a job this worker performs on its behalf. The sweep is the backstop
  for the enqueue that gateway is allowed to lose — it owes Payme an HTTP 200 whether or not
  Redis answered — and it is the only cron here that fires more than once an hour, because its
  cadence is the ceiling on how long a paying customer waits to hear from us;
* the broadcast pipeline (:mod:`bayram.runtime.broadcast_job`) — an expansion, a send chunk, a
  one-account test send and a five-minutely due sweep. Their enqueue side is the ADMIN
  PANEL, the second process after the Payme gateway to queue work here, and for the mirror
  image of that reason: the panel is denied a Telegram token by design, so composing a
  campaign and sending it are necessarily two processes. The sweep is both the scheduled-send
  path (nothing else starts a campaign scheduled for Monday) and the crash recovery for a
  chunk job a deploy cancelled mid-send;
* the two support-ticket jobs (:mod:`bayram.runtime.support_jobs`) — repaint one ticket's card
  in the staff group, and deliver one operator's reply to the customer. Their enqueue side is
  the ADMIN PANEL again, for the same D10 reason as the broadcast four, and they are the first
  entries here with NO backstop sweep behind them. That is deliberate and is argued in their
  module: an unposted card and an undelivered reply are both already visible to an operator —
  on the board and on the ticket's timeline — where a settled-but-unannounced payment was
  visible to nobody, which is the whole reason ``run_payment_sweep`` has a third arm.
* the two checkout.uz jobs and the Rahmat reconcile poll (:mod:`bayram.checkoutuz.jobs`,
  :mod:`bayram.rhmt.jobs`) — the rails' backstops for a webhook or callback that never arrived,
  each settling through its rail's own settlement so a late callback can never grant twice.

The registration is here rather than in each job's own module because ARQ needs one class
naming every job the process can run, and one place naming them is what keeps the enqueue
side and the worker side in step. Every entry states its ``timeout``, ``max_tries`` and
``run_at_startup`` explicitly and says why beside it: those three are where a scheduled job
either starves the customer-facing queue or hammers a rate-limited vendor.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Mapping
from typing import Any

from arq.connections import RedisSettings
from arq.cron import cron
from arq.worker import func

from bayram.cards.policy import newyear_job_timeout_s
from bayram.cards.wire import NEWYEAR_CARD_JOB_NAME
from bayram.checkoutuz.jobs import (
    CHECKOUTUZ_POLL_JOB_NAME,
    CHECKOUTUZ_RECONCILE_JOB_NAME,
    reconcile_checkoutuz_order,
    run_checkoutuz_poll,
)
from bayram.config import Settings
from bayram.logging import get_logger
from bayram.namevideo.policy import name_video_job_timeout_s
from bayram.namevideo.wire import NAME_VIDEO_JOB_NAME
from bayram.pipeline import worker as pipeline_worker
from bayram.pipeline.worker import KIT_JOB_NAME, LIBRARY_JOB_NAME
from bayram.rhmt.jobs import RHMT_POLL_JOB_NAME, run_rhmt_poll
from bayram.runtime.activity_job import (
    ACTIVITY_SNAPSHOT_CRON_HOUR,
    ACTIVITY_SNAPSHOT_CRON_MINUTE,
    ACTIVITY_SNAPSHOT_JOB_NAME,
    record_activity_snapshot,
)
from bayram.runtime.broadcast_job import (
    BROADCAST_DUE_CRON_MINUTE,
    DUE_JOB_NAME,
    EXPAND_JOB_NAME,
    SEND_JOB_NAME,
    TEST_SEND_JOB_NAME,
    expand_broadcast_audience,
    send_broadcast_chunk,
    send_broadcast_test,
    sweep_due_broadcasts,
)
from bayram.runtime.container import AppContainer
from bayram.runtime.lyric_job import (
    WEB_LYRICS_JOB_NAME,
    WEB_LYRICS_KEEP_RESULT_S,
    web_lyrics_job_timeout_s,
    write_web_lyrics,
)
from bayram.runtime.namevideo_job import (
    render_name_video,
    run_namevideo_preflight,
    sweep_namevideo_scratch,
)
from bayram.runtime.newyear_job import (
    NEWYEAR_HOST_OK_CTX_KEY,
    render_newyear_card,
    sweep_newyear_scratch,
)
from bayram.runtime.payme_jobs import (
    PAYME_NOTIFY_JOB_NAME,
    PAYME_NOTIFY_MAX_TRIES,
    PAYME_SWEEP_JOB_NAME,
    PAYMENT_NOTIFY_JOB_NAME,
    PAYMENT_SWEEP_JOB_NAME,
    notify_payment_settled,
    run_payme_sweep,
    run_payment_sweep,
    sweep_minutes,
)
from bayram.runtime.render.chat_copy import (
    CHAT_COPY_JOB_NAME,
    CHAT_COPY_JOB_TIMEOUT_S,
    send_library_kit_to_chat,
)
from bayram.runtime.render.core import CONTAINER_CTX_KEY
from bayram.runtime.render.core import attempt_number as _attempt
from bayram.runtime.render.core import defer_seconds as _defer_seconds
from bayram.runtime.render.core import delivery_reporter as _delivery_reporter
from bayram.runtime.render.core import is_final_attempt as _is_final_attempt
from bayram.runtime.render.core import order_uuid as _order_uuid
from bayram.runtime.render.core import require as _require
from bayram.runtime.render.core import settle as _settle
from bayram.runtime.render.core import utc_now as _utc_now
from bayram.runtime.render.library import deliver_to_library
from bayram.runtime.render.telegram import (
    BOT_CTX_KEY,
    STORAGE_CTX_KEY,
    _record_customer_block,
    _record_file_id,
    _release_session,
    _send_kit,
    _tell_the_customer_why,
    generate_and_deliver,
)
from bayram.runtime.retention_job import (
    RETENTION_CRON_MINUTE,
    RETENTION_JOB_NAME,
    reap_stuck_name_videos,
    reap_stuck_newyear_cards,
    run_retention_sweep,
)
from bayram.runtime.share_job import (
    PREPARE_SHARE_JOB_NAME,
    PREPARE_SHARE_JOB_TIMEOUT_S,
    PREPARE_SHARE_KEEP_RESULT_S,
    prepare_share_message,
)
from bayram.runtime.startup import probe_libx264
from bayram.runtime.support_jobs import (
    SUPPORT_CARD_JOB_NAME,
    SUPPORT_CARD_MAX_TRIES,
    SUPPORT_RELAY_JOB_NAME,
    SUPPORT_RELAY_MAX_TRIES,
    SUPPORT_VERIFY_JOB_NAME,
    SUPPORT_VERIFY_MAX_TRIES,
    relay_support_reply,
    sync_support_card,
    verify_support_group,
)
from bayram.runtime.vendor_balance_job import (
    VENDOR_BALANCE_CRON_MINUTE,
    VENDOR_BALANCE_JOB_NAME,
    poll_vendor_balances,
)
from bayram.runtime.web_song_job import (
    WEB_SONG_JOB_NAME,
    WEB_SONG_JOB_TIMEOUT_S,
    WEB_SONG_KEEP_RESULT_S,
    start_web_song,
)

__all__ = [
    "generate_and_deliver",
    "deliver_to_library",
    "run_retention_sweep",
    "poll_vendor_balances",
    "record_activity_snapshot",
    "notify_payment_settled",
    "run_payment_sweep",
    "run_payme_sweep",
    "expand_broadcast_audience",
    "send_broadcast_chunk",
    "send_broadcast_test",
    "sweep_due_broadcasts",
    "sync_support_card",
    "relay_support_reply",
    "reconcile_checkoutuz_order",
    "run_checkoutuz_poll",
    "checkoutuz_poll_minutes",
    "run_rhmt_poll",
    "rhmt_poll_minutes",
    "build_kit_worker_settings",
    "KIT_JOB_NAME",
    "LIBRARY_JOB_NAME",
    "RETENTION_JOB_NAME",
    "VENDOR_BALANCE_JOB_NAME",
    "ACTIVITY_SNAPSHOT_JOB_NAME",
    "PAYMENT_NOTIFY_JOB_NAME",
    "PAYMENT_SWEEP_JOB_NAME",
    "PAYME_NOTIFY_JOB_NAME",
    "PAYME_SWEEP_JOB_NAME",
    "EXPAND_JOB_NAME",
    "SEND_JOB_NAME",
    "TEST_SEND_JOB_NAME",
    "DUE_JOB_NAME",
    "SUPPORT_CARD_JOB_NAME",
    "SUPPORT_RELAY_JOB_NAME",
    "SUPPORT_VERIFY_JOB_NAME",
    "CHECKOUTUZ_RECONCILE_JOB_NAME",
    "CHECKOUTUZ_POLL_JOB_NAME",
    "RHMT_POLL_JOB_NAME",
    "WEB_LYRICS_JOB_NAME",
    "write_web_lyrics",
    "CHAT_COPY_JOB_NAME",
    "send_library_kit_to_chat",
    "PREPARE_SHARE_JOB_NAME",
    "prepare_share_message",
    "NEWYEAR_CARD_JOB_NAME",
    "render_newyear_card",
    "NAME_VIDEO_JOB_NAME",
    "render_name_video",
    "WEB_SONG_JOB_NAME",
    "start_web_song",
    "CONTAINER_CTX_KEY",
    "BOT_CTX_KEY",
    "STORAGE_CTX_KEY",
]

#: Re-exports of the render job's private helpers, kept at their old import path (see the
#: module docstring). Listed so the linters see them used; nothing new should import them here.
_MOVED_TO_RENDER = (
    _attempt,
    _defer_seconds,
    _delivery_reporter,
    _is_final_attempt,
    _order_uuid,
    _require,
    _settle,
    _utc_now,
    _record_customer_block,
    _record_file_id,
    _release_session,
    _send_kit,
    _tell_the_customer_why,
)

_LOG = get_logger(__name__)

#: ``KIT_JOB_NAME`` and ``LIBRARY_JOB_NAME`` are RE-EXPORTED, not defined: they live in
#: :mod:`bayram.pipeline.worker`, which imports nothing from ``bayram.runtime`` and can
#: therefore be imported by ``runtime.submitter`` while this module is still executing. See
#: that constant's docstring for the cycle. The names stay because every existing importer —
#: and two tests — reach for them here.


def checkoutuz_poll_minutes(settings: Settings) -> tuple[int, ...]:
    """Which minutes past the hour :func:`run_checkoutuz_poll` fires on (DECISIONS.md D28).

    "Every ``checkoutuz_poll_minutes``" counted from :01 rather than :00, because the Payme
    sweep owns the five-minute boundary: at the shipped five that is :01, :06, … :56, which no
    other entry in this worker uses (the sweep :00/:05/…, the broadcast due sweep :04/:09/…,
    retention :17, balances :43, the snapshot :07). A TUPLE for :func:`sweep_minutes`' reason.

    **A cadence that would land on another cron's minute skips that minute** rather than
    contending with it — ``test_no_two_crons_in_this_worker_contend_for_the_same_minute`` is
    the standing rule — so a non-default setting may stretch one gap by a minute or two. The
    poll is idempotent and bounded, so a skipped minute costs latency and nothing else. If the
    filter would leave nothing, the unfiltered set is used: a poller that never runs strands
    every payment whose webhook was lost, which is far worse than one shared minute.
    """
    candidates = tuple(range(1, 60, settings.checkoutuz_poll_minutes))
    taken = {
        *sweep_minutes(settings),
        *BROADCAST_DUE_CRON_MINUTE,
        # The Rahmat poll's minutes are reserved FIRST and this poll yields to them, so the
        # two never meet whatever either cadence is set to — at the defaults (:01/:06/… and
        # :03/:08/…) neither loses a minute. One direction only, so neither function calls the
        # other back.
        *(rhmt_poll_minutes(settings) if settings.rhmt_poll_enabled else ()),
        RETENTION_CRON_MINUTE,
        VENDOR_BALANCE_CRON_MINUTE,
        ACTIVITY_SNAPSHOT_CRON_MINUTE,
    }
    free = tuple(minute for minute in candidates if minute not in taken)
    return free or candidates


def rhmt_poll_minutes(settings: Settings) -> tuple[int, ...]:
    """Which minutes past the hour :func:`run_rhmt_poll` fires on (§4.0 F5).

    :func:`checkoutuz_poll_minutes`' rule, from :03 rather than :01: at the shipped five that is
    :03, :08, … :58, which no other entry uses — the Payme sweep owns :00/:05/…, checkout.uz
    :01/:06/…, the broadcast due sweep :04/:09/… — and the hourly minutes (retention :17,
    balances :43, the snapshot :07) are filtered out, which at the default skips :43 only. A
    skipped minute stretches one gap; if the filter would leave nothing, the unfiltered set is
    used, because a poll that never runs strands every payment whose callback was lost.

    checkout.uz's minutes are NOT filtered here: that poll yields to this one instead (see
    :func:`checkoutuz_poll_minutes`), so the pair never collides and neither function needs the
    other's answer to compute its own.
    """
    candidates = tuple(range(3, 60, settings.rhmt_poll_minutes))
    taken = {
        *sweep_minutes(settings),
        *BROADCAST_DUE_CRON_MINUTE,
        RETENTION_CRON_MINUTE,
        VENDOR_BALANCE_CRON_MINUTE,
        ACTIVITY_SNAPSHOT_CRON_MINUTE,
    }
    free = tuple(minute for minute in candidates if minute not in taken)
    return free or candidates


def build_kit_worker_settings(
    *,
    settings: Settings,
    build_dependencies: Callable[[], Awaitable[Mapping[str, Any]]],
    shutdown: Callable[[Mapping[str, Any]], Awaitable[None]] | None = None,
) -> type[Any]:
    """ARQ's ``WorkerSettings`` for this project, hosting the one job.

    ``build_dependencies`` is awaited once at startup, so no pool is opened at import time
    and ``python -m bayram.worker`` stays importable in a test.
    """

    async def startup(ctx: dict[str, Any]) -> None:
        ctx.update(await build_dependencies())
        # New Year cards (NEW_YEAR_CARDS_SPEC §2.7, §2.4). The libx264 probe NEVER raises and
        # is not part of ``verify_host``: a host that cannot encode cards keeps cards dark and
        # keeps selling songs. The scratch sweep removes card spec files a hard kill left.
        ctx[NEWYEAR_HOST_OK_CTX_KEY] = await asyncio.to_thread(
            probe_libx264, settings.ffmpeg_binary
        )
        container = ctx.get(CONTAINER_CTX_KEY)
        workspace_root = getattr(container, "workspace_root", None)
        if workspace_root is not None:
            await sweep_newyear_scratch(workspace_root)
        # Rows a hard-killed worker left ``rendering`` are failed, refunded and announced NOW,
        # not at the next hourly pass: until then they keep their owners refused BUSY and
        # count toward the global backlog (§3.2). Never raises past a log line.
        if isinstance(container, AppContainer):
            try:
                await reap_stuck_newyear_cards(
                    container, now=_utc_now(), bot=ctx.get(BOT_CTX_KEY), at_boot=True
                )
            except Exception as exc:
                _LOG.error(
                    "the boot-time New Year card reaper failed",
                    extra={"event": "newyear.reaper.boot_failed", "detail": type(exc).__name__},
                )
        # New Year name videos (NEW_YEAR_NAME_VIDEO_SPEC §2.5, §3.2). The boot reaper fails every
        # ``rendering`` row at once (one worker: they died with the previous process), THEN
        # every scratch directory goes regardless of age — any one at boot belongs to a dead
        # render and may hold a customer's photo. The preflight child only reports.
        if isinstance(container, AppContainer):
            try:
                await reap_stuck_name_videos(
                    container, now=_utc_now(), bot=ctx.get(BOT_CTX_KEY), at_boot=True
                )
            except Exception as exc:
                _LOG.error(
                    "the boot-time name-video reaper failed",
                    extra={
                        "event": "namevideo.reaper.boot_failed",
                        "detail": type(exc).__name__,
                    },
                )
            await sweep_namevideo_scratch(container.workspace_root, max_age=None)
            await run_namevideo_preflight(settings)
        _LOG.info(
            "worker started",
            extra={"concurrency": settings.worker_concurrency, "job": KIT_JOB_NAME},
        )

    async def teardown(ctx: dict[str, Any]) -> None:
        if shutdown is not None:
            await shutdown(ctx)

    class WorkerSettings:
        # Every job this process can run, named here as well as scheduled below: ARQ finds
        # ``WorkerSettings`` at import and dispatches by FUNCTION NAME, so a cron entry whose
        # function is absent from this list is a schedule with nothing behind it.
        functions = [
            generate_and_deliver,
            run_retention_sweep,
            poll_vendor_balances,
            record_activity_snapshot,
            # THE SETTLED-PAYMENT NOTIFICATION. Wrapped in ``func`` rather than listed bare
            # for the ``max_tries``: this is the only job here whose enqueue side is another
            # PROCESS — the Payme gateway, which holds the cashbox key and no Telegram token
            # — and its retry ladder is therefore not the queue-wide one. Five attempts, five
            # seconds apart and growing, sized for a Telegram hiccup rather than for a vendor
            # rate limit, because the money is already ours and the customer is waiting. The
            # NAME is stated explicitly instead of being taken from ``__qualname__``: the
            # gateway enqueues by that string across a process boundary, and letting a
            # rename silently change it would stop notifications without failing any build.
            #
            # ``timeout`` is ``queue_job_timeout_s`` and not a knob of its own: the job makes
            # one Telegram call and two short reads, and the only thing it can hang on is the
            # database the kit job already shares that ceiling with.
            func(
                notify_payment_settled,
                name=PAYMENT_NOTIFY_JOB_NAME,
                max_tries=PAYME_NOTIFY_MAX_TRIES,
                timeout=settings.queue_job_timeout_s,
            ),
            # The sweep, registered as well as scheduled below. ARQ dispatches by NAME, so a
            # cron entry whose function is absent from this list is a schedule with nothing
            # behind it — and this one is also enqueued by hand by ``python -m bayram.payme.cli
            # reconcile``, which is a second caller that needs the name to resolve. Named
            # explicitly since the function became ``run_payment_sweep``: the registered
            # string is still ``run_payme_sweep`` (WEB_AND_MINI_APP_BUILD_PLAN §4.2 item 4).
            func(run_payment_sweep, name=PAYMENT_SWEEP_JOB_NAME),
            # THE THREE BROADCAST JOBS. Their enqueue side is the ADMIN PANEL — the second
            # process after the Payme gateway whose jobs run here — so all three names are
            # stated explicitly rather than taken from ``__qualname__``: ``bayram.admin.queue``
            # restates the same strings (it must not import this module, which would drag a
            # ``Bot`` into a process denied a token), and a rename that compiled on both
            # sides would silently stop every campaign without failing a build.
            #
            # ``max_tries=1`` on all three, and it is the same argument the crons make: the
            # retry is not a ladder, it is the successor chunk and the five-minutely due
            # sweep below. A ladder here would re-enter a job whose rows are already claimed
            # — every one of which is settled or released before the job returns — and buy
            # nothing that the sweep does not already provide from a cleaner state.
            #
            # ``timeout`` is ``broadcast_chunk_timeout_s`` and DELIBERATELY NOT
            # ``queue_job_timeout_s``: 900 seconds is sized for a music render, and a
            # campaign is 250 chunks. A chunk holding one of fifteen slots for a quarter of
            # an hour would starve the paying customer behind it, 250 times over. The
            # cancellation that timeout produces is not free either — it leaves claimed rows
            # in ``sending`` for the sweep to retire to ``unknown`` — which is why the number
            # is generous rather than tight.
            func(
                expand_broadcast_audience,
                name=EXPAND_JOB_NAME,
                max_tries=1,
                timeout=settings.broadcast_chunk_timeout_s,
            ),
            func(
                send_broadcast_chunk,
                name=SEND_JOB_NAME,
                max_tries=1,
                timeout=settings.broadcast_chunk_timeout_s,
            ),
            # The test send is one message to one allowlisted operator. ``max_tries=1``
            # matters MORE here than above, not less: a retried test send is a second
            # message to a human who is watching for exactly one.
            func(
                send_broadcast_test,
                name=TEST_SEND_JOB_NAME,
                max_tries=1,
                timeout=settings.broadcast_chunk_timeout_s,
            ),
            # The due sweep, registered as well as scheduled below, for the reason every
            # other cron here is: ARQ dispatches by NAME and a schedule whose function is
            # absent from this list has nothing behind it.
            sweep_due_broadcasts,
            # THE TWO SUPPORT-TICKET JOBS. Their enqueue side is the admin panel too, and
            # their names are stated explicitly for the broadcast trio's reason —
            # ``bayram.admin.queue`` restates the same two strings rather than importing this
            # package, because importing it would put ``aiogram.Bot`` in the import graph of
            # the one process that is structurally forbidden a Telegram token.
            #
            # ``max_tries`` is a DIFFERENT number for each, and both are read back by the job
            # itself: ARQ compares ``job_try > max_tries`` before it re-enters the function,
            # so a ``Retry`` raised on the last permitted attempt is discarded with nobody
            # told, and the constant a job stops raising at must equal the one registered
            # here. Three for the card and five for the reply, because the cost of giving up
            # differs: a stale card is repainted by the next action on that ticket, while an
            # undelivered reply is a customer who thinks they were ignored. Their own modules
            # carry the full argument.
            #
            # ``timeout`` is ``queue_job_timeout_s`` for both, and not a knob of their own:
            # each makes one Telegram call and one or two short reads. The one thing either
            # can sit in for a while is the outbound pacer's park, which is capped at 600
            # seconds — comfortably inside the 900 the kit job already shares that ceiling
            # with, and a job cancelled there has written nothing and is safe to replay.
            func(
                sync_support_card,
                name=SUPPORT_CARD_JOB_NAME,
                max_tries=SUPPORT_CARD_MAX_TRIES,
                timeout=settings.queue_job_timeout_s,
            ),
            func(
                relay_support_reply,
                name=SUPPORT_RELAY_JOB_NAME,
                max_tries=SUPPORT_RELAY_MAX_TRIES,
                timeout=settings.queue_job_timeout_s,
            ),
            # THE SUPPORT GROUP CHECK, and it is the odd one out in this list: it is about a
            # ROOM rather than about a ticket. The panel enqueues it the instant an operator
            # selects a support group, after that selection has COMMITTED — the uncommitted
            # enqueue was a critical defect in this feature only hours ago — and it is the only
            # thing in the system that can answer whether a chat id somebody typed is a real
            # room the bot may post in. Telegram has no "list my groups" API, so a pasted id is
            # the sole route to a group the bot was already sitting in; without this job that
            # route ends in a support inbox that is silently dead.
            #
            # ``max_tries`` is read back by the job for this list's stated reason, and THREE is
            # generous rather than tight: the four verdicts this job exists to produce are all
            # terminal and never touch the ladder at all. The ladder is for Telegram being
            # unreachable or rate-limiting, which is the one case where waiting helps.
            #
            # ``timeout`` is ``queue_job_timeout_s`` for the two above's reason — one ``getChat``,
            # one ``sendMessage`` and two short writes, with the group pacer's 600-second park
            # as the only thing it can sit in.
            func(
                verify_support_group,
                name=SUPPORT_VERIFY_JOB_NAME,
                max_tries=SUPPORT_VERIFY_MAX_TRIES,
                timeout=settings.queue_job_timeout_s,
            ),
            # THE TWO CHECKOUT.UZ JOBS (DECISIONS.md D28). The reconcile's enqueue side is the
            # Payme GATEWAY — the process that mounts checkout.uz's unsigned webhook — so its
            # name is stated explicitly for ``notify_payment_settled``'s reason: it crosses a
            # process boundary as a string. Registered ALWAYS, even on a deployment with no
            # checkout.uz key: a webhook that arrives anyway must resolve to a function, and the
            # job answers "skipped: no key" by itself rather than failing as an unknown name.
            #
            # ``max_tries=1`` on both, and the argument is the Payme sweep's: the poll below,
            # minutes away, IS the retry. A reconcile that could not reach checkout.uz has
            # written nothing, and the poll asks about the same order on its next pass.
            #
            # ``keep_result=0`` on the reconcile, and it is load-bearing: ARQ refuses an enqueue
            # while EITHER ``arq:job:<id>`` or ``arq:result:<id>`` exists, and the job id is
            # deterministic per order. With the worker-wide keep_result (an hour), one early or
            # forged webhook — the bare callback needs no public_ref — would leave a NOT_PAID
            # result behind that silently swallowed the REAL webhook's enqueue for the next hour.
            # With no result kept, the id only collapses reconciles that are queued at once.
            func(
                reconcile_checkoutuz_order,
                name=CHECKOUTUZ_RECONCILE_JOB_NAME,
                max_tries=1,
                timeout=settings.queue_job_timeout_s,
                keep_result=0,
            ),
            func(
                run_checkoutuz_poll,
                name=CHECKOUTUZ_POLL_JOB_NAME,
                max_tries=1,
                timeout=settings.queue_job_timeout_s,
            ),
            # THE RAHMAT RECONCILE POLL (§4.0 F5), registered ALWAYS — even with the switch off —
            # for checkout.uz's reason: ARQ dispatches by NAME, and a job enqueued by hand (or a
            # stale cron entry in Redis across a restart) must resolve to a function. The name
            # is stated, like every rail job's here, so a rename cannot silently orphan the
            # cron entry below. ``max_tries=1``: the next run, minutes away, is the retry.
            func(
                run_rhmt_poll,
                name=RHMT_POLL_JOB_NAME,
                max_tries=1,
                timeout=settings.queue_job_timeout_s,
            ),
            # THE LIBRARY RENDER (WEB_AND_MINI_APP_BUILD_PLAN §4.3 item 1): the web and Mini App
            # twin of ``generate_and_deliver`` — the same run, the same settlement, kept in the
            # archive instead of sent to a chat. Listed bare like the kit job, so it takes the
            # queue-wide ``max_tries`` its retry ladder reads back (``core.is_final_attempt``)
            # and the queue-wide ``job_timeout`` a render is sized for. Its name is asserted
            # against ``LIBRARY_JOB_NAME`` in its module, because the submitter enqueues by it.
            deliver_to_library,
            # THE WEB LYRIC WRITE (WEB_AND_MINI_APP_BUILD_PLAN §10, go-live item 1). The web API
            # holds no LLM key, so it enqueues this by NAME (``bayram.app.lyrics.queued``) and
            # waits for the answer with a bounded wait. ``max_tries=1``: the attempt was charged
            # once before it was enqueued, and a retry would be a second vendor call nobody is
            # waiting for. ``timeout`` is the writer's own worst case, not ``queue_job_timeout_s``
            # (sized for a render). ``keep_result`` is short and the caller deletes it on read,
            # because the answer is a lyric with the recipient's name in it.
            func(
                write_web_lyrics,
                name=WEB_LYRICS_JOB_NAME,
                max_tries=1,
                timeout=web_lyrics_job_timeout_s(settings),
                keep_result=WEB_LYRICS_KEEP_RESULT_S,
            ),
            # THE MINI APP'S CHAT COPY (WEB_AND_MINI_APP_BUILD_PLAN §11): a delivered Mini App
            # library order's kit, also sent into the bot chat when one exists. Queued by
            # ``deliver_to_library`` after the run (``kitchat:<order_id>``), best effort:
            # ``max_tries=1`` so a refused send is never retried into a duplicate kit.
            func(
                send_library_kit_to_chat,
                name=CHAT_COPY_JOB_NAME,
                max_tries=1,
                timeout=CHAT_COPY_JOB_TIMEOUT_S,
            ),
            # THE MINI APP'S shareMessage (§11): ``savePreparedInlineMessage``, made here because
            # the web API holds no bot token. Enqueued by NAME from ``bayram.app.sharing`` and
            # awaited for seconds; ``max_tries=1``, a short ``keep_result`` the caller deletes.
            func(
                prepare_share_message,
                name=PREPARE_SHARE_JOB_NAME,
                max_tries=1,
                timeout=PREPARE_SHARE_JOB_TIMEOUT_S,
                keep_result=PREPARE_SHARE_KEEP_RESULT_S,
            ),
            # THE NEW YEAR CARD (NEW_YEAR_CARDS_SPEC §2.8). Enqueued by NAME from
            # ``bayram.cards.queue`` in the bot and the web API. ``max_tries=1``: the job settles
            # every outcome itself (done, failed + refund) and a retry would re-render a card
            # whose row says otherwise. ``timeout`` is DERIVED (slot wait + render + 60 s), never
            # ``queue_job_timeout_s``, so a card can never hold a song slot for fifteen minutes;
            # the retention reaper uses the same number. ``keep_result`` is short and the result
            # carries no name.
            func(
                render_newyear_card,
                name=NEWYEAR_CARD_JOB_NAME,
                max_tries=1,
                timeout=newyear_job_timeout_s(settings),
                keep_result=60,
            ),
            # THE NEW YEAR NAME VIDEO (NEW_YEAR_NAME_VIDEO_SPEC §2.8). Enqueued by NAME from
            # ``bayram.namevideo.queue``. ``max_tries=1`` for the card's reason; the timeout is
            # DERIVED (slot wait + render + 60 s) and the reaper uses the same number.
            func(
                render_name_video,
                name=NAME_VIDEO_JOB_NAME,
                max_tries=1,
                timeout=name_video_job_timeout_s(settings),
                keep_result=60,
            ),
            # THE WEB "USE A SONG FROM MY BALANCE" PRESS (``bayram.app.ordering.queued``). The web
            # API enqueues it by NAME under ``webspend:<order_id>`` and waits seconds for the
            # answer. It runs the bot's own Confirm sequence and queues the library render; the
            # render job takes the one debit and owns its refund. ``max_tries=1``: the
            # customer's next press is the retry, and it is idempotent per draft. The result is
            # kept a few minutes so a duplicate press reads it; the caller deletes a refusal.
            func(
                start_web_song,
                name=WEB_SONG_JOB_NAME,
                max_tries=1,
                timeout=WEB_SONG_JOB_TIMEOUT_S,
                keep_result=WEB_SONG_KEEP_RESULT_S,
            ),
        ]
        # The FIL-7 retention schedule, on a clock at last. Hourly rather than nightly for
        # two reasons: every sweep is bounded by ``batch_size``, so a backlog is worked off
        # in hourly bites instead of one lock-taking nightly run, and an hourly cadence
        # means a missed window costs an hour of latency on a legal obligation rather than
        # a day. ``max_tries=1`` because a failed sweep must not be retried into a second
        # concurrent purge — the next hour is the retry, and the failed run is on the
        # ``purge_runs`` row either way. ``unique=True`` (arq's default, stated here because
        # it is load-bearing) keeps a multi-worker deployment to ONE sweep per window.
        #
        # This entry carries a SECOND sweep that is not a retention clock: ``purge_expired``
        # also runs ``bayram.db.credits.settle_stale_debits``, which closes debits whose job
        # never came back to settle them — :func:`_settle` runs inside the job, so it cannot
        # close its own. That composes into the purge's transaction rather than taking a
        # cron of its own because it needs exactly what this one already provides, a bounded
        # transaction on a schedule, and a second hourly entry over the same database would
        # be two locks where one will do.
        cron_jobs = [
            cron(
                run_retention_sweep,
                name=RETENTION_JOB_NAME,
                minute=RETENTION_CRON_MINUTE,
                run_at_startup=False,
                unique=True,
                max_tries=1,
                timeout=settings.queue_job_timeout_s,
            ),
            # THE VENDOR BALANCE POLL. Hourly, because a balance moves at the pace of spend
            # and the alert thresholds are in DAYS of cover, so an hour of staleness cannot
            # change a decision — and the row carries ``fetched_at``, so its age is never
            # hidden. Daily was rejected: the SEV-1 condition is a capability's last healthy
            # provider hitting zero, and a day-old zero is a day of failed customer orders.
            #
            # ``timeout`` is ``vendor_balance_job_timeout_s`` and DELIBERATELY NOT
            # ``queue_job_timeout_s`` like every other entry here: 900 seconds is sized for a
            # music render, and a cron holding a worker slot for fifteen minutes over a hung
            # probe would starve the job a paying customer is waiting on, hourly, forever.
            #
            # ``max_tries=1``: the next hour IS the retry. The failure is on the
            # ``vendor_balances`` row either way, with its error code and an incremented
            # ``consecutive_failures``, and a retry ladder against a rate-limited vendor
            # endpoint is how a soft 429 becomes a hard block.
            #
            # ``run_at_startup=False``, and the alternative was considered. A worker
            # cold-started at 12:05 shows "not polled" for 38 minutes, which the tile renders
            # honestly. ``run_at_startup=True`` would close that gap and would fire once PER
            # REPLICA — arq's ``unique`` key derives from the cron WINDOW and a startup
            # invocation is in none — so a three-replica rolling deploy would make three
            # authenticated probes at once. A one-hour cold-start gap on a cached number is
            # cheaper than a rate-limit ban on the credential the pipeline depends on. Anyone
            # flipping this to True must bring their own dedupe.
            cron(
                poll_vendor_balances,
                name=VENDOR_BALANCE_JOB_NAME,
                minute=VENDOR_BALANCE_CRON_MINUTE,
                run_at_startup=False,
                unique=True,
                max_tries=1,
                timeout=settings.vendor_balance_job_timeout_s,
            ),
            # THE NIGHTLY ACTIVITY SNAPSHOT. Once a day just after midnight UTC, because the
            # row it writes IS a daily sample and a second one the same day is ignored by
            # ``uq_user_activity_snapshots_snapshot_date`` anyway. ``unique=True`` and
            # ``max_tries=1`` for the retention entry's reasons; the unique constraint makes
            # a duplicate harmless rather than merely unlikely, which is what lets
            # ``max_tries=1`` be safe here — a lost night is a GAP in the series, and a gap
            # is the honest record of a worker that was down. Nothing back-fills it: the
            # ``last_seen_at`` values that would have answered for yesterday no longer exist.
            #
            # ``timeout`` is ``queue_job_timeout_s`` here and not a knob of its own: this job
            # makes no network call at all, so the only thing it can hang on is the database
            # the kit job already shares that ceiling with.
            cron(
                record_activity_snapshot,
                name=ACTIVITY_SNAPSHOT_JOB_NAME,
                hour=ACTIVITY_SNAPSHOT_CRON_HOUR,
                minute=ACTIVITY_SNAPSHOT_CRON_MINUTE,
                run_at_startup=False,
                unique=True,
                max_tries=1,
                timeout=settings.queue_job_timeout_s,
            ),
            # THE PAYME SWEEP. The ONLY entry here that fires more than once an hour, and the
            # cadence is a customer-facing number rather than a technical one: it is the
            # ceiling on how long somebody who paid during a Redis outage waits to be told,
            # because the gateway's post-commit enqueue is best-effort by design (Payme is
            # owed an HTTP 200 whether or not Redis answered). ``BAYRAM_PAYME_SWEEP_MINUTES``
            # sets it; :func:`bayram.runtime.payme_jobs.sweep_minutes` turns "every N" into the
            # minute SET arq wants and clamps nonsense to the default rather than refusing to
            # build ``WorkerSettings``, which is read at IMPORT time and would take the kit
            # job down with it.
            #
            # ``max_tries=1``: the next run — five minutes away, not an hour — IS the retry,
            # which is the vendor poll's argument with a much shorter penalty. Every arm is
            # bounded by its own batch size and every one of them is idempotent, so a run
            # that dies halfway costs nothing but the rows it had not reached yet.
            #
            # ``unique=True`` (arq's default, stated because it is load-bearing) keeps a
            # multi-replica deployment to ONE sweep per window. Note the same caveat the
            # entries above carry: ``unique`` derives from the cron WINDOW, so a rolling
            # deploy that cold-starts N replicas produces no simultaneous runs here only
            # because ``run_at_startup=False`` — a startup invocation belongs to no window
            # and would fire once per replica. Anyone flipping that to True must bring their
            # own dedupe, and here it would mean N concurrent re-enqueues of the same backlog
            # (harmless, because the notification job id is deterministic, but N times the
            # reads for nothing).
            cron(
                run_payment_sweep,
                name=PAYMENT_SWEEP_JOB_NAME,
                # ``sweep_minutes`` hands back a sorted TUPLE and arq's ``OptionType`` says
                # ``None | int | Set[int]`` — but ``arq.cron._get_next_dt`` dispatches on
                # ``isinstance(v, (set, list, tuple))``, so the annotation is narrower than
                # the behaviour and a tuple is fully supported. The tuple is deliberate: a
                # ``set`` here is unhashable and would break
                # ``test_no_two_crons_in_this_worker_contend_for_the_same_minute``, which
                # collects every entry's ``minute`` to prove no two writers collide.
                minute=sweep_minutes(settings),  # type: ignore[arg-type]
                run_at_startup=False,
                unique=True,
                max_tries=1,
                timeout=settings.queue_job_timeout_s,
            ),
            # THE BROADCAST DUE SWEEP. The second entry here that fires more than once an
            # hour, and it is TWO backstops in one pass because they are one sentence —
            # enqueue what is waiting.
            #
            # It is the SCHEDULED-SEND PATH: the panel deliberately enqueues nothing for a
            # future instant, because a job deferred by three days inside Redis is a promise
            # made by the least durable component in the system, and a campaign an operator
            # scheduled for Monday must go out on Monday whether or not Redis was restarted
            # on Sunday. And it is the CRASH RECOVERY: a chunk job cancelled by a deploy
            # leaves rows claimed and no successor queued, and arq's own retry cannot fix
            # that — ``max_tries=1`` on the chunk means there is no retry, by design.
            #
            # Every campaign it revives has to have STOPPED MOVING first
            # (``broadcasts.updated_at`` older than the sending lease), which is what keeps a
            # sweep running twelve times an hour from giving one healthy campaign twelve
            # parallel chains of chunk jobs.
            #
            # ``:04, :09, …`` rather than ``:00, :05, …``: the Payme sweep already owns the
            # five-minute boundary and ``test_no_two_crons_in_this_worker_contend_for_the_
            # same_minute`` is the assertion that keeps two database writers off one minute.
            #
            # ``max_tries=1`` for the retention entry's reason — the next run five minutes
            # away IS the retry, and a failed sweep must not become two concurrent ones —
            # and ``timeout`` is the chunk timeout rather than ``queue_job_timeout_s``,
            # because this makes one bounded query and at most fifty enqueues and has no
            # business holding a worker slot for fifteen minutes if Redis goes quiet.
            cron(
                sweep_due_broadcasts,
                name=DUE_JOB_NAME,
                minute=BROADCAST_DUE_CRON_MINUTE,  # type: ignore[arg-type]
                run_at_startup=False,
                unique=True,
                max_tries=1,
                timeout=settings.broadcast_chunk_timeout_s,
            ),
        ]
        # THE CHECKOUT.UZ POLL — the rail's source of truth, because its webhook is unsigned,
        # never retried and may never arrive (DECISIONS.md D28). Scheduled whenever the API KEY
        # is set, and deliberately NOT on ``checkoutuz_enabled`` or the owner's switch: those
        # stop new sales, and a payment a customer has already started must still settle after
        # the rail is turned off. Gating this on the flag would strand exactly those payments,
        # and there would be no drain procedure that could save them.
        #
        # ``unique=True``/``run_at_startup=False``/``max_tries=1`` for the Payme sweep's
        # reasons, and the minutes come from :func:`checkoutuz_poll_minutes`, which keeps it off
        # every other entry's minute.
        if settings.checkoutuz_api_key.strip():
            cron_jobs.append(
                cron(
                    run_checkoutuz_poll,
                    name=CHECKOUTUZ_POLL_JOB_NAME,
                    minute=checkoutuz_poll_minutes(settings),  # type: ignore[arg-type]
                    run_at_startup=False,
                    unique=True,
                    max_tries=1,
                    timeout=settings.queue_job_timeout_s,
                )
            )
        # THE RAHMAT RECONCILE POLL — the backstop for a lost Rahmat callback (§4.0 F5,
        # :mod:`bayram.rhmt.jobs`). Scheduled whenever ``BAYRAM_RHMT_POLL_ENABLED`` is on — the
        # kill switch — and deliberately NOT on ``checkout_provider``: a Rahmat payment started
        # before the rail was switched off must still settle. A deployment that never sold on
        # Rahmat pays one indexed read per run and never builds a client. Credentials are not
        # read here, at import, because they live in ``.env.rhmt``; the job resolves them per
        # run and skips with a WARNING when it has intents to ask about and none to ask with.
        #
        # ``unique=True``/``run_at_startup=False``/``max_tries=1`` for the Payme sweep's reasons;
        # the minutes come from :func:`rhmt_poll_minutes`, off every other entry's minute.
        if settings.rhmt_poll_enabled:
            cron_jobs.append(
                cron(
                    run_rhmt_poll,
                    name=RHMT_POLL_JOB_NAME,
                    minute=rhmt_poll_minutes(settings),  # type: ignore[arg-type]
                    run_at_startup=False,
                    unique=True,
                    max_tries=1,
                    timeout=settings.queue_job_timeout_s,
                )
            )
        redis_settings = RedisSettings.from_dsn(settings.redis_url)
        max_jobs = settings.worker_concurrency
        job_timeout = settings.queue_job_timeout_s
        keep_result = settings.queue_result_ttl_s
        # Stated rather than left to ARQ's default, because the job reads the same number
        # to decide when a retryable failure has become terminal. Two places holding
        # different values would either abandon a customer one attempt early or park them
        # for good — see ``_is_final_attempt``.
        max_tries = settings.queue_max_tries
        on_startup = staticmethod(startup)
        on_shutdown = staticmethod(teardown)

    return WorkerSettings


assert generate_and_deliver.__name__ == KIT_JOB_NAME, (
    "the enqueue name and the job function have drifted apart; ARQ would never dispatch"
)

assert KIT_JOB_NAME is pipeline_worker.KIT_JOB_NAME, (
    "one spelling, two importers: the re-export above stopped being the same object"
)

assert deliver_to_library.__name__ == LIBRARY_JOB_NAME, (
    "the enqueue name and the library job function have drifted apart"
)

assert render_newyear_card.__name__ == NEWYEAR_CARD_JOB_NAME, (
    "the enqueue name and the New Year card job function have drifted apart"
)

assert render_name_video.__name__ == NAME_VIDEO_JOB_NAME, (
    "the enqueue name and the name-video job function have drifted apart"
)
