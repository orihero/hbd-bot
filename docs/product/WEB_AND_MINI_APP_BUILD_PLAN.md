---
title: Bayram web + Mini App — build plan, infrastructure, folder structure and the refactors it needs
date: 2026-11-26
status: plan (no code changed)
companions: WEB_AND_MINI_APP_PLAN.md (product options + owner decisions §0), WEB_AND_MINI_APP_MOCKUP_SPEC.md (screens)
---

# Bayram web + Mini App — build plan

Source: a five-part read-only review of the codebase on branch `cover` (2026-11-26):
domain/bot coupling, payments, pipeline/runtime/storage, infra/web stack/frontend, data model/identity.
Load-bearing claims were spot-checked by hand. Citations are `path:line` on that branch.

Owner decisions this plan is built on (WEB_AND_MINI_APP_PLAN §0): **Rahmat is the only rail on the
new surfaces; soʻm only; no Telegram Stars anywhere; web sign-in = Telegram login at the pay step;
Mini App identity = initData.** One React SPA serves both surfaces.

---

## 1. Verdict

The codebase is in better shape for this than its size suggests, and it does **not** need a big-bang
restructure. Three things are true at once:

1. **The core is already channel-agnostic.** The render pipeline imports no aiogram
   (`pipeline/`, `storage.py`, `audio/`, `song_edit/` — grep-clean). `ProgressSink` is a protocol
   (`pipeline/events.py:176`), `Storage` is a port with `size/open_range` (`contracts.py:1334`), and
   the pure wizard modules (`bot/draft.py`, `order_id.py`, `pricing.py`, `name_entry.py`,
   `lyrics_entry.py`) load no aiogram either.
2. **The Telegram coupling is concentrated in five seams**, and each blocks the web/Mini App:
   - the **purchase sequence** lives in a bot handler (`bot/handlers/checkout.py:591-846`), keyed off FSM data;
   - **auto-render after payment (D17)** reads the aiogram FSM (`runtime/render_resume.py:283`) and
     is gated on a successful Telegram DM (`runtime/payme_jobs.py:544`);
   - the **render job** is Telegram-shaped: `generate_and_deliver(ctx, order_id, chat_id, progress_message_id)`
     (`runtime/jobs.py:696`);
   - the **lyric card** is rendered by the Telegram delivery layer at send time and never archived
     (`bot/delivery.py:386`);
   - **`/forget`** is orchestrated inside a bot handler (`bot/handlers/commands.py:271`).
3. **A handful of existing defects must be fixed first**, because the web surface makes them reachable
   by anyone with a browser (§4.0).

So: fix the defects, extract one thin **application layer** (`src/bayram/app/`) that both the bot and
the new API call, cut the five seams, then add the new process and SPA beside the existing ones.
Leave `admin-dashboard/`, `db/` and `bot/` where they are.

---

## 2. Target architecture

```
                         Cloudflare Tunnel (aizu-vds)
                                   │
                         Caddy  http://127.0.0.1:80   (Host split)
     ┌──────────────┬──────────────┼──────────────────┬─────────────────────┐
 admin.bayrambot.uz  pay.bayrambot.uz         app.bayrambot.uz        bayrambot.uz (apex)
     │               /payme /checkoutuz /rhmt        │                  /g/*  /robots.txt only
     ▼                       ▼                       ▼                       │
 bayram-admin :8080   bayram-payme :8091      bayram-webapi :8092  ◄────────┘
 (admin SPA)          (all rail callbacks)    (web/Mini App SPA + /api + /g + /m)
                              │                      │
                              └──── Postgres ────────┤──── Redis (arq queue, flags,
                                                     │      progress streams, rate limits)
 bayram-bot (aiogram polling)          bayram-worker (arq: render, settle-notify, sweeps)
```

**New process: `bayram-webapi`** — FastAPI on `127.0.0.1:8092`, one unit, its own env file via the
pointer pattern (`BAYRAM_WEBAPI_ENV_FILE=/etc/bayram/webapi.env`, `InaccessiblePaths` on the other
four env files), modelled on the payme unit. It serves:

| Path | What |
|---|---|
| `/` , `/assets/*` | the built SPA (`index.html`), nonce-injected like the admin shell |
| `/api/auth/*` | Telegram login (web) → session cookie; initData (Mini App) → short-lived bearer |
| `/api/catalog`, `/api/drafts/*`, `/api/lyrics` | wizard + free lyric writes (Turnstile + fail-closed limiter on web) |
| `/api/checkout` | Rahmat only → `checkout_url` |
| `/api/payments/{ref}` | poll after returning from Rahmat |
| `/api/orders`, `/api/orders/{id}/events` | library + SSE progress (Redis stream replay) |
| `/m/{exp}/{sig}/{key}` | HMAC-signed, Range-capable media (audio, lyric card) |
| `/g/{code}` , `/g/{code}/audio` | public share page (server-injected `share.html`, no recipient name) |
| `/healthz`, `/readyz` | release probes |

**Rail callbacks stay on `pay.bayrambot.uz`** in the payme gateway for now (§4.2 for moving them).

**Secrets.** `webapi.env` holds: session signing key, media-URL HMAC key, Telegram login verification
material, Turnstile secret, the Rahmat create-invoice credential (or keep that in the worker and
enqueue purchase creation — decide in R2), DB/Redis URLs. It must **refuse to boot** on the stub
rail, placeholder Rahmat credentials (`runtime/container.py:370`), `credits_enforced=false`,
sandbox Rahmat in production, or any other process's secret in its environment.

**CSP differs from admin.** `frame-ancestors https://web.telegram.org` (Telegram Web/Desktop run Mini
Apps in an iframe — admin's `'none'` would blank it), `telegram-web-app.js` vendored under `'self'`,
`media-src` for `/m/` and `/g/`. *(Changed in M2, §11: the SDK is loaded from `https://telegram.org`
— Telegram updates it with every client release, so a vendored copy goes stale — and only for a
Mini App launch; `t.me` joins `frame-ancestors`.)*

---

## 3. Folder structure after the change

Only **new** or **changed** paths are annotated; everything else stays.

```
README.md  CLAUDE.md  Makefile  pyproject.toml
package.json                      NEW  npm workspaces: ["admin-dashboard", "webapp", "packages/*"]
package-lock.json                 NEW  one lockfile for both SPAs

admin-dashboard/                  UNCHANGED PATH (wired into vite outDir, pyproject, CI, release, tests)
webapp/                           NEW  the web + Mini App SPA
  index.html                           app entry
  share.html                           /g/<code> entry (placeholders filled by webapi)
  vite.config.ts                       outDir → ../src/bayram/webapi/static ; dev :5175 proxies /api,/g → :8092
  src/
    platform/  telegram.ts web.ts      ONE adapter: MainButton/BackButton/theme/initData vs sticky CTA/history/login
    api/                               typed client on packages/api-core (bearer or cookie)
    features/  wizard/ lyrics/ checkout/ progress/ player/ library/ share/
    components/  styles/               the robot-brand design tokens (navy/gold/sky) — NOT shared with admin
    i18n/generated/<lang>.json         produced by `python -m bayram.i18n.export`, checked in, CI-verified
packages/                         NEW
  tsconfig/  eslint-config/            shared strict base (from admin-dashboard/tsconfig.json)
  api-core/                            the never-throw request<T>()/ApiResult/zod core from admin api/client.ts

src/bayram/
  app/                            NEW  application layer — NO aiogram, NO fastapi (import-boundary test)
    catalog/   pricing.py catalog.py            Pricing, build_offer, effective_price
    drafts/    model.py flow.py validate.py store.py service.py
    lyrics/    own.py service.py                LyricService.write (both caps, usage scope, injected fail-open/closed)
    ordering/  ids.py gates.py service.py       OrderingService.confirm(account, draft, progress_target)
    checkout/  keys.py service.py               CheckoutService.start(account, product, draft, rail, idem_key, return_url)
    identity.py                                 Account(telegram_user_id, ui_language)
    erasure.py                                  forget_account — one entry point for bot + webapi
  http/                           NEW  shared web foundation, extracted from admin/
    correlation.py unhandled.py request_log.py clientip.py shell.py spa.py
    security_headers.py (factory taking a policy)  errors.py  settings_base.py  range.py (from admin/services/assets.py)
  webapi/                         NEW  app.py settings.py container.py
    routers/  auth.py catalog.py drafts.py lyrics.py checkout.py payments.py orders.py media.py share.py health.py
    static/                            built SPA (gitignored, packaged into the wheel)
  payments/                       LATER (R5) rail-neutral: port.py intents.py settle.py sweep.py gateway.py
                                       + rhmt/ payme/ checkoutuz/ adapters (old import paths kept as shims)
  runtime/
    render/    core.py telegram.py library.py progress_bus.py resume.py submitter.py   NEW split of jobs.py
    worker/    settings.py ctx.py                                                       NEW (dedups 4 copied helpers)
    flags.py                                                                            NEW (moved from main.py)
  media_urls.py                   NEW  HMAC sign/verify for /m/ (UrlSigner protocol; R2 can slot in later)
  db/
    web_drafts.py web_sessions.py share_links.py     NEW, same Sql* pattern as the rest
  i18n/
    locales/*.json                     canonical home for SHARED copy; new web.* namespace
    export.py                     NEW  allow-listed export to webapp/src/i18n/generated/
  bot/  admin/  payme/  rhmt/  checkoutuz/  pipeline/  …   unchanged homes; bot shrinks as logic moves to app/

migrations/versions/              + channel columns, web_drafts, web_sessions, share_links, attribution fields
deploy/
  systemd/bayram-webapi.service   NEW  (and resync the other four — the repo copies are stale vs the host)
  caddy/app.bayrambot.uz.caddy    NEW
  caddy/bayrambot.uz.caddy        NEW  apex: /g/* and robots only, 404 otherwise
  caddy/pay.bayrambot.uz.caddy    CHANGED  add handle /rhmt/*
  bayram-release  sudoers.d/  cutover-to-bayram.sh   CHANGED  fifth unit, probe, import check, static assert
docs/deployment/13-webapi.md      NEW  once the process exists
```

**Why not a bigger restructure.** Moving `admin-dashboard/` into `apps/`, re-homing `db/` by feature,
or renaming `bot/` would touch every import and three live branches. The 2026-09-21 bulk path
rewrite broke three things. None of those moves unblocks the web build. Do them later or never.

---

## 4. Refactors, in order

Sizes: S ≈ ≤1 day, M ≈ 2–4 days, L ≈ a week+. "Risk" is the chance of breaking the live bot.

### 4.0 Fix first — defects the web surface would expose (all S)

| # | Defect | Where | Fix |
|---|---|---|---|
| F1 | ~~Teachers' Day discount without the promo flag.~~ **Removed — owner decision 2026-11-26, feature deleted.** The promo is over and the whole feature went with it: the occasion is no longer offered, priced or switchable, and there is no discount anywhere in pricing. `Occasion.TEACHERS_DAY` is kept only as a legacy value so historical briefs still load (`contracts.RETIRED_OCCASIONS`); a parked draft or an old button carrying it is sent back to the occasion question. | — | — |
| F2 | **Stub checkout grants free songs and is the default.** | `checkout.py:352`, `config.py:930` | webapi refuses to boot on it (and on placeholder Rahmat creds `container.py:370`, `NoopPaymentProvider` `payments.py:56`). |
| F3 | **Rahmat callback not routed at the edge in the repo.** | `deploy/caddy/pay.bayrambot.uz.caddy:58` | Check the host (Rahmat settled 2026-09-30, so the host differs from the repo), then commit the real route. |
| F4 | **Rahmat `success` scheme is only an env setting** — default is `webhooks`. | `rhmt/ports.py:38`, `rhmt/settings.py:72` | Boot refusal when not sandbox and scheme ≠ `success`; also compare `store_id` in the md5 path. |
| F5 | **Lost Rahmat callback = money taken, no credit**; no poller (checkout.uz has one, D28). | `rhmt/service.py`, `rhmt/client.py:199` (`get_payment` never called) | Store `rhmt_uuid` on the intent; add a reconcile cron mirroring `checkoutuz/jobs.py`. (M) |
| F6 | **`song_edits` is never purged** and holds lyrics with names. | `db/models/song_edit.py` | `expires_at` + purge arm + `/forget` arm. |
| F7 | **`var/workspace` never swept** — a paid song's working copy outlives its 12-month purge. | `db/retention.py:58` (EPHEMERAL never assigned) | Delete `var/workspace/{order_id}` once archived; replay reads the archive. (M) |
| F8 | **Migration numbers collide across branches** (0029, 0031–0033 on `cover` / `feat/media-products` / `feat/capture-start-payload`). The one-head test fails on whichever merges second. | `migrations/versions/`, `tests/test_db/test_migrations.py:331` | Renumber before the next merge; decide whether `acquisition_source` is superseded by `channel_attributions`. |

### 4.1 R1 — Application layer `src/bayram/app/` (bot keeps working; re-export shims)

Order by risk, lowest first. **Add direct unit tests for the private helpers before moving them**
(`_refusal_for`, `_idempotency_key`, `_resumable_order_id`, `build_offer` have none today); the
existing end-to-end bot tests (`test_checkout` 32, `test_checkout_redirect` 20, `test_submitting` 11…)
must stay green **unchanged**.

1. **drafts + catalog** (S–M, low): move `WizardDraft`, step orders, `resolve_step`, `validate_note`
   (today inline in `handlers/questions.py:153`), `resolve_typed_name`, `parse_typed_lyrics`, `Pricing`.
   FSM codec stays in `bot/`.
2. **ordering** (M, medium): `gates.py` + `OrderingService.confirm`; progress-message creation
   becomes a `ProgressTarget` port (today `confirm.py:202` posts it before `submit`).
3. **checkout** (M, medium): `CheckoutService.start` lifted out of `_settle`; key minting separated
   from the FSM `seq`; web keys in their own namespace `web:{tg}:{draft_id}:{Idempotency-Key}`,
   followed by the same product tag and rail suffix the bot key carries —
   `web:{tg}:{draft_id}:{Idempotency-Key}:{topup|plan:starter}[:{rail}]` — so a client reusing
   one header for another product or rail cannot land on the first intent (the D28 defect).
   The client key is 8–40 of `[A-Za-z0-9_-]`; a malformed part or a key over 128 characters is
   refused (400), never truncated. `update_id` / double-tap guards stay a bot adapter.
4. **lyrics** (M): `LyricService.write` holding both caps (5/draft, 20/day); policy injected — bot
   fails open as today, web fails **closed** on a Redis limiter.
5. **erasure** (M): one `forget_account` transaction (profile, credits, tickets, + new drafts,
   sessions, share links, song_edits). The bot's `/forget` calls it.
6. **Import-boundary test** (S): `bayram.app.*` never loads `aiogram` or `bayram.bot.*`.

**Traps.**
- `order_fingerprint` hashes the **whole** draft (`bot/order_id.py:47`). Adding any field to
  `WizardDraft` changes every order id and breaks resume for intents already open. Keep new fields
  (e.g. `draft_id`) **outside** the model.
- The double-tap tests depend on `payment.authorize` being the first await (`confirm.py:358,573`).
  Don't add an await before it in the service.
- `src/bayram/moderation/` holds only stale `__pycache__` from `feat/media-products`. Delete it so
  nobody imports it.

### 4.2 R2 — Payments for a non-Telegram start

1. `PurchaseRequest.return_url`, used ahead of the process-wide value (`rhmt/provider.py:116`).
   **Derive it server-side** from `(channel, public_ref)` against an allow-list
   (`https://app.bayrambot.uz/o/<ref>` or `https://t.me/bayram_uzbot/app?startapp=o_<ref>`), not
   from the client. (S)
   **Built on `feat/web-app` (2026-11-27):** `PurchaseRequest.return_url` carries a derivation
   over the intent's `public_ref` (the ref exists only once the provider opens the intent), built
   by `app/checkout/return_urls.py` (`SaleChannel`, `return_url_for`); `CheckoutService.start`
   takes a `channel`, never a URL. Only the Rahmat provider honours it; Payme and checkout.uz
   refuse a purchase that carries one (no intent opened) rather than send a web or Mini App
   buyer back to the bot's return page.
2. **One `settle_intent`** for all three rails (today: inline SQL in `rhmt/service.py:133-200`,
   `db/payme.py:1029`, `checkoutuz/settle.py`), emitting `payment.settled` after commit. (M)
   **Built on `feat/web-app` (2026-11-27):** `db/intent_settlement.py` — the rail's own claim
   statement is passed in (terms unchanged: Rahmat `pending|awaiting`, Payme holder-only,
   operator `pending|awaiting`, checkout.uz incl. `expired`), then a `populate_existing` re-read
   and one sale writer; `emit_payment_settled` logs `payment.settled` and enqueues the
   notifier after commit. Payme's ledger emits log-only; its RPC service still enqueues on
   every successful perform. Rail answers are unchanged.
3. **Split D17 into settle → render → notify.**
   - **Settle.** Unchanged.
   - **Render.** Runs for any channel. For bot orders keep today's behaviour: no render when the chat
     is blocked, because the kit can't arrive. For web and Mini App orders, render to the library.
   - **Notify.** Best effort, per channel.
   - **Draft source.** `plan_resume` reads its draft from a `DraftStore`: `FsmDraftStore` for the bot,
     `WebDraftStore` for the web.

   Today a web buyer who never started the bot gets Forbidden on the DM. That returns before the
   render (`payme_jobs.py:544`), so they pay and get no song. Update the D17 text. (M–L)
   **Built on `feat/web-app` (2026-11-27):** `app/drafts/store.py` defines `DraftStore`,
   `ParkedDraft` and the `WebDraftStore` slot. `runtime/render_resume.py` has `FsmDraftStore`
   (the bot's FSM reads and park, unchanged), `ChatProgressTarget` (the bot's progress frame,
   through the existing `ProgressTarget` port), and `sale_channel_of`, which returns `BOT` for
   every intent until R4 records a channel. `notify_payment_settled` picks the order:
   `_notify_then_render` for the bot (unchanged, Forbidden → no render), `_render_then_notify`
   for web and Mini App (render first, then a DM with no keyboard, best effort). A non-bot
   channel has no draft store or progress target yet, so it is announced with no render
   (`no_storage`) until M1 / §4.3. D17 amended.
4. **Should:** move rail callbacks out of the Payme gateway (`payme/app.py:241-258` refuses to boot
   without a Payme merchant key, so Rahmat depends on Payme config staying alive). Rename
   `PAYME_NOTIFY_JOB_NAME` / `run_payme_sweep` to rail-neutral names. Delete the unused
   `rhmt_intent_ttl_s` (defined twice, read nowhere). (M)
   **Built on `feat/web-app` (2026-11-27), renames and deletion only:** `PAYMENT_NOTIFY_JOB_NAME`,
   `PAYMENT_SWEEP_JOB_NAME`, `run_payment_sweep`, `payment_notify_job_id` (and
   `payme.container.PAYMENT_NOTIFY_JOB_NAME`). The old names stay as aliases, and the arq strings
   are unchanged (`notify_payment_settled`, `run_payme_sweep`). The worker registers the sweep
   by explicit name. `rhmt_intent_ttl_s` is removed from `Settings` and `RhmtSettings`. Both are
   `extra="ignore"`, so a leftover `BAYRAM_RHMT_INTENT_TTL_S` is harmless. **Moving the
   callbacks out of the Payme gateway is still open.**
5. **Decision record:** add a `DECISIONS.md` entry. Rahmat is the only rail on the new surfaces, the
   §6.2 risk is accepted, and it names the fallback and the trigger that switches to it. (S)
   **Done 2026-11-27: `DECISIONS.md` D30.**

### 4.3 R3 — Render job, progress, media

1. Split `runtime/jobs.py` (1250 lines):
   - `render/core.run_order(container, order, sink, deliverer)` keeps the retry ladder, `_settle`,
     scopes and cancel path.
   - A `Deliverer` protocol, with `TelegramDeliverer` (today's `_send_kit`, `_release_session`,
     `_tell_the_customer_why`) and `LibraryDeliverer`.
   - A new `deliver_to_library` job that reuses the deterministic `job_id_for(order.id)`, so bot and
     web jobs for one order collapse into one.
   - **Do not build on `pipeline.worker.generate_kit`.** Only a test calls it, and it skips settlement,
     so a failed run never refunds. Mark it test-only or delete it. (M)
   **Built on `feat/web-app` (2026-11-27):** `runtime/render/core.py` (`run_order`, `settle`,
   the retry ladder, both scopes, the cancel path; no aiogram), `render/telegram.py`
   (`TelegramDeliverer`, `generate_and_deliver`) and `render/library.py` (`LibraryDeliverer`,
   `deliver_to_library`). The library deliverer treats the archive as the delivery: it
   re-archives any asset the pipeline's best-effort archive step missed, and a song or lyric
   sheet it still cannot keep is retried like a refused send and, on the last attempt,
   `NOT_DELIVERED` (consumed, the Telegram rule). It reports to a `NullProgressSink` until
   item 2. `runtime/jobs.py` re-exports every old name, privates included; job strings are
   unchanged and `deliver_to_library` is registered in `WorkerSettings`.
   `pipeline.worker.generate_kit` / `build_worker_settings` are marked test-only and refuse
   `environment=prod`.
2. `RedisProgressSink` on a **Redis stream** `bayram:progress:{order_id}` (MAXLEN ~50, TTL ~1 h),
   plus `FanoutSink` on Telegram jobs. A stream rather than pub/sub, because SSE reconnects with
   `Last-Event-ID` and a late subscriber gets a replay. (S)
   **Built on `feat/web-app` (2026-11-27):** `runtime/render/progress_bus.py` — `RedisProgressSink`
   (`XADD … MAXLEN ~ 50`, then `EXPIRE 3600`; a write bounded at 2 s and never raised),
   `FanoutSink` (in order, each sink isolated), an `end` entry per run (`StreamEndingDeliverer`
   writes `delivered` / `not_delivered` / `failed` / `timed_out`, with the failure's locale key —
   `error.delivery_failed` for a failed hand-over), and `decode_entry` for the reader. An end
   carries `final`: `timed_out` is `final: false`, because arq re-runs a cancelled job and the
   replay appends new events after it — a reader keeps waiting until a final end. The Telegram job fans out to its chat sink FIRST and the
   stream second; the library job reports to the stream alone. A job context without
   `ctx["redis"]` (tests, in-process runs) has no stream and runs exactly as before. **Open:** the
   SSE reader in webapi (M1).
3. Make the **lyric card** a pipeline asset (`AssetKind.LYRIC_CARD`), archived with a `storage_key`.
   Telegram delivery then reads that file. (S)
   **Built on `feat/web-app` (2026-11-27):** `pipeline.assets.lyric_card_asset` draws the card in
   `assemble_kit` (same renderer, the order's UI language and the song's provider, same
   `lyrics.png` beside the song), `Kit.lyric_card` is optional and last in `all_assets`, so it is
   archived, recorded with its `storage_key`, re-read by `_build_kit` and restored on a swept
   replay like every other asset. Delivery sends `kit.lyric_card.path` and falls back to today's
   on-the-fly render for a kit archived before the change. No migration: `assets.kind` is a
   `VARCHAR(32)` with no CHECK. A card that cannot be drawn is a warning, not a gap.
   **Rollback hazard (one-way data change):** `assets.kind` is read through a validating
   non-native `sa.Enum`, and rc7's `AssetKind` has no `lyric_card`. Rolling the host back to a
   release without it makes every order rendered since unreadable (`LookupError` in `_build_kit`,
   replays, admin asset views, purge). Before such a rollback, run
   `DELETE FROM assets WHERE kind = 'lyric_card';` — safe, because the older release draws the card
   at send time and never reads that row (the archived `lyrics.png` file may stay).
4. Serve media **from archive keys only**:
   - `media_urls.py`: HMAC over `key|exp|purpose` with its own secret, and the expiry in the path.
   - Move Range/206 parsing out of `admin/services/assets.py:298` into `http/range.py`.
   - `ETag` = asset sha256; `?dl=1` → attachment. (S)
   **Built on `feat/web-app` (2026-11-27):** `src/bayram/media_urls.py` — `UrlSigner` protocol and
   `HmacMediaSigner` (key ≥ 32 bytes; `sig = base64url(HMAC-SHA256(key|exp|purpose))`; purposes
   `play` / `download` / `share`, signed but not in the URL; archive keys only; TTL ≤ 24 h;
   `verify` → `valid` / `invalid` / `expired`, constant-time, shape → signature → expiry).
   `src/bayram/http/range.py` holds `parse_range` / `ByteRange` / `RangeOutcome` (moved, the
   admin module re-exports them) and `etag_for(sha256)` / `etag_matches(If-None-Match)`.
   **Route built (M0, 2026-11-27):** `src/bayram/webapi/routers/media.py` over
   `db/web_media.find_archived_media` — GET/HEAD, 404 for a forged link, 410 for an expired one,
   `?dl=1` verified as a `download` link (a play link plus `?dl=1` is a 404) and answered as an
   attachment with a constant name, song and lyric card only, exact-match types, retention
   honoured, Range/206/416, ETag/304; the key is `BAYRAM_WEBAPI_MEDIA_URL_KEY`.
5. Generalise `ArqOrderSubmitter.submit(order, *, target: TelegramTarget | LibraryTarget)`. Job name
   strings stay the same, because admin and payme enqueue by name. (S)
   **Built on `feat/web-app` (2026-11-27):** `runtime/render/targets.py`. The old
   `submit(order, chat_id=…, progress_message_id=…)` shape still works and means a
   `TelegramTarget`; `LibraryTarget` enqueues `deliver_to_library` under the same
   `job_id_for(order.id)`. Mixing the two shapes is a `TypeError`. `InProcessOrderSubmitter`
   takes an optional `library_runner` and refuses a library target without one, before it
   writes anything. `bot.ports.OrderSubmitter` and `OrderingService` are unchanged.
6. **Should:** `runtime/worker/ctx.py` removes four copied helpers (`payme_jobs.py:301`,
   `support_jobs.py:298`, `broadcast_job.py:257`, `jobs.py:248`). Reorganise `runtime/` by feature
   in one move-only PR. (S + M)
7. **Should:** invert `runtime → bot.handlers` imports (`jobs.py:104`, `render_resume.py:140`): move
   `ORDER_ID_KEY` and similar constants to a leaf module. Then runtime stops pulling in 19 handler
   modules and aiogram. (S)
   **Built on `feat/web-app` (2026-11-27):** `bot/fsm_keys.py` (imports nothing) holds
   `ORDER_ID_KEY`, `PROGRESS_MESSAGE_ID_KEY`, `SCREEN_MESSAGE_ID_KEY`, `MENU_MESSAGE_ID_KEY`,
   `NOTICE_MESSAGE_IDS_KEY`, `TRACKING_KEYS`; `bot.cleanup` and `handlers.submitting` re-export
   them. The support jobs' second path into the handler package went too: `post_card`,
   `support_group_target`, `relay_text_for` moved to `bot/support_relay.py` (re-exported by
   `handlers.support`). `runtime.jobs`, `render_resume`, `render.telegram`, `support_jobs` and
   `payme_jobs` now load no `bayram.bot.handlers` module (pinned by a fresh-interpreter test).
   They still load aiogram and the non-handler bot modules (delivery, progress, keyboards),
   which the Telegram job genuinely needs.

`LocalFileStorage` is enough while everything is on one host. Add Cloudflare R2 when the API moves to
a second host, tunnel egress hurts, or the missing off-box backup gets funded. The `Storage` port and
a small `UrlSigner` protocol already leave room for it.

### 4.4 R4 — Data model (migrations)

**MUST**
- `orders.channel` and `payment_intents.channel`: `enum{bot,miniapp,web}` (non-native, as
  `db/base.py:100`), NOT NULL, default `bot`.
- `orders.attribution_id`: FK to `channel_attributions`, ON DELETE SET NULL.
- `payment_intents.rhmt_uuid`.
- `share_links`:
  - columns: `short_code` (≥10 base62 chars, unique), `order_id` FK CASCADE, `telegram_user_id`,
    `show_lyrics`, `sender_display`, `expires_at` (from the asset), `revoked_at`, `revoke_reason`;
  - a partial unique index on `order_id` for live links;
  - stats in a separate `share_link_stats` table.
- **"Recipient name never public" is structural.**
  - The `/g/` page reads a narrow DTO from a query that never joins `briefs.recipient_*`.
  - A test asserts that query's compiled SQL references no `recipient_` column.
  - OG tags are constants, and `og:image` is a generic card.
  - Refund revokes the link in the same transaction (FR-104).
- **Keep web-only accounts out of broadcasts and churn.** `db/broadcasts.py:860` selects the audience
  straight from `users`. Filter on a real bot chat.
- **Don't write `user_profiles` from webapi** until onboarding stops treating a row's existence as a
  language choice (`bot/handlers/onboarding.py:214`).

**Status (2026-11-27, `feat/web-app`).** Revisions 0041–0043 land the MUST items plus
`web_drafts` and `web_sessions`: `orders.channel`/`payment_intents.channel` (server default
`bot`), `orders.attribution_id` (SET NULL), `users.bot_chat_started_at` (the "real bot chat"
the broadcast audience now filters on; backfilled from `created_at`), `share_links` +
`share_link_stats` with the live-link partial unique index, and the purge/`/forget` arms for all
three new tables. `payment_intents.rhmt_uuid` was **not** added: revision 0040's `rhmt_invoices`
already records every Rahmat invoice per intent. The broadcast audience (the wizard's
`/segments/preview`, the create-time recount and `expand_chunk`) is limited to accounts with a
real bot chat. Still open:
- ~~Writing `channel` from the web checkout~~ — done in M1 part 2 (`ChannelIntentOpener`).
- Share-link revocation on a refund of a *delivered* order (FR-104). The revoke is wired into
  `credit_settlement.refund`, which only runs for failed or undelivered orders, so it never
  finds a link today. This branch has no automatic delivered-order refund: Payme
  cancel-after-perform is refused, and a real refund is a cabinet action plus an operator
  credit correction. Whichever path M1/M2 adds for that refund must call
  `share_links.revoke_for_order` in its own transaction.
- `users.bot_chat_started_at` defaults to the insert instant, because all three current writers
  of `users` are bot-side. The first web-side writer must write `NULL` explicitly through a Core
  insert, or the account will count as reachable by broadcasts.
- Churn, and the `channel_attributions` SHOULD items.

**M1 backend part 1 status (2026-11-28, `feat/web-app`).** The wizard API is built in
`src/bayram/webapi/routers/`: `auth.py` (Telegram Login Widget verified with the derived
`SHA256(token)` key, constant-time, `auth_date` ≤ 1 h; a `web_sessions` row behind a `__Host-`
`HttpOnly; Secure; SameSite=Lax` cookie; the anonymous drafts claimed, the old session revoked and
the `users` row written with `is_bot_chat=False`, all in one transaction; sign-out revokes),
`catalog.py` (`OFFERED_OCCASIONS`, genres, voices, languages, the single-song soʻm price from
`DomainSettings`, Rahmat only), `drafts.py` (signed visitor cookie, create/patch with an optimistic
`version`, every answer through `validate_note` / `resolve_typed_name` / `WizardDraft.updated` /
`resolve_step`) and `lyrics.py` (`LyricService` under `FAIL_CLOSED`, a Redis limiter per caller and
per IP as the service's budget store, then the account's durable daily budget, and Turnstile on
anonymous writes, refused closed when Cloudflare is unreachable). Every state-changing route runs
the `Origin` check from `bayram.http.origin`, plus the session's CSRF token once signed in. The
payload in `web_drafts` is `app/drafts/web_document.py`'s document — the `WizardDraft` under
`draft`, the step and render marker beside it, no new model field. The `WebDraftStore` for
`render_resume` is `app/drafts/web_store.py` (application layer, because `bayram.db` does not
import `bayram.app`), over the account-scoped `get_for_account` / `save_for_account` pair added to
`db/web_drafts.py`; its park is a compare-and-set on `version`. Still open:
- ~~The lyric writer~~ — built after M1 (§10, go-live item 1): the worker's `write_web_lyrics`
  job and the web API's `QueuedLyricWriter`.
- ~~The settlement does not build the `WebDraftStore` yet~~ — done in M1 part 2 (below).
- Bring-your-own lyrics on the web (its parser loads `bayram.pipeline`), the name candidate order
  (the web uses `DEFAULT_NAME_CANDIDATE_ORDER`, not the bot's `BAYRAM_NAME_CANDIDATE_ORDER`), a
  limiter on sign-in and on draft creation, and pre-payment note moderation.

**M1 backend part 2 status (2026-11-28, `feat/web-app`).** Checkout, payments and the library:
- `POST /api/checkout` (`webapi/routers/checkout.py`) runs `CheckoutService` on Rahmat alone
  (`webapi/checkout_rail.py`, built from the same `.env.rhmt` precedence the boot refusal
  judges; the operator pause and the owner's Rahmat switch read from Redis, failing open). Keys
  are `web:{tg}:{draft_id}:{Idempotency-Key}:topup:rhmt`; the client key is validated (400). The
  draft must be resumable (complete + approved lyric) and is moved to `CONFIRM` before the charge.
  The fulfiller handed to the service grants nothing (`RedirectOnly`), so this process cannot
  write a credit. The answer quotes the intent's amount. Two presses in flight at once are one
  purchase (a lost `CONFIRM` compare-and-set continues when the winner parked the same draft),
  and a new header while the draft still has a payable (`pending`/`awaiting`, unexpired) intent
  for the same song re-answers that intent, so one draft is never paid for twice.
- The intent records `channel` and the draft: `PurchaseRequest.channel` / `web_draft_id`, the
  `ChannelIntentOpener` port (the bot's `PaymentIntentOpener` is unchanged) and revision **0044**
  `payment_intents.web_draft_id` (FK `web_drafts`, `ON DELETE SET NULL`). `RhmtCheckoutProvider`
  refuses a non-bot request when it has no channel opener.
- Settlement: `render_resume.draft_store_for` builds `SqlBackedWebDraftStore` from the intent's
  draft (owner-scoped), `LibraryProgressTarget` posts nothing, and the order is submitted with a
  `LibraryTarget` (`deliver_to_library`). `Order.channel` (defaulted `bot`) is written to
  `orders.channel`, and `create_order` passes `is_bot_chat=order.channel is BOT`, so a web order
  never makes its buyer a broadcast recipient. The web notify treats Telegram's 400 "chat not
  found" as unreachable (stamped, not retried); the bot path is byte-for-byte unchanged.
- `GET /api/payments/{ref}` (owner-scoped; a foreign ref is the unknown ref's 404),
  `GET /api/orders[/{id}]` (`db/web_library.py`, ownership in the SQL, song + lyric card with
  one-hour `/m/` play and download links) and `GET /api/orders/{id}/events` (SSE over
  `bayram:progress:{order_id}` with `Last-Event-ID` replay, heartbeat, final-end close and a
  synthesised end for a finished order whose stream expired). The stream's wire format moved to
  the leaf `bayram/progress_stream.py` (re-exported by `progress_bus`) so the web API can read it.
- Still open: a buyer who edits the draft after paying gets `draft_moved` and a credit on the
  balance, which the web cannot spend yet (no "credits ≥ 1 → order" path); a checkout limiter;
  the Mini App channel (initData, M2); ~~the share page~~ (M1 part 3, below); refund-revokes-link
  (FR-104) on a delivered-order refund path.

**M1 backend part 3 status (2026-11-29, `feat/web-app`): share links.**
`src/bayram/webapi/routers/share.py` and `share_page.py`:
- **Owner side** (signed in, `guard_write` on writes; another account's order is the 404):
  `GET /api/orders/{id}/share` → `{link: null | {code, url, showLyrics, senderDisplay, expiresAt,
  createdAt, views, plays}}`; `POST` `{showLyrics, senderDisplay}` turns sharing on — the live
  link is answered with its options updated **in place** (the code already sent keeps working),
  otherwise one is minted (`db/share_links.ensure_link`; a lost insert race against the live-link
  index is retried once in a fresh transaction and answers the winner's link). Only a DELIVERED
  order with an archived song (409 `share_unavailable`). The sender line is NFC, whitespace
  collapsed, ≤ 64 characters, no control/format/private-use characters (422); markup characters
  are allowed because every value is escaped where printed. `DELETE` revokes (204, idempotent).
- **Public side**: `GET /g/{code}` fills `share.html` (the built `webapp/share.html`, or
  `placeholder/share.html` outside production with no bundle; production without one is 404) from
  `public_share` — the narrow recipient-free DTO — only: constant `og:title`/`og:description`,
  `og:image` = the one generic card `/assets/og/share-card-v1.png`, escaped `og:url`, the page
  data as a `<script type="application/json">` island with `<`, `>`, `&`, U+2028/9 escaped, and
  the CSP nonce through `render_shell`. One view counted. `GET|HEAD /g/{code}/audio` and
  `GET /g/{code}/lyrics` (only when the sender showed the lyric) serve the archived bytes through
  the `/m/` route's own code path (`media.serve_archived_media`: ETag/304, Range/206) with the
  live link as the authorisation; a first-byte GET counts one play. A malformed code is a JSON 404
  with no database read; any well-formed code without a live link (revoked, expired, refunded,
  purged, never minted) is one generic **410** page. Every `/g/` response is
  `X-Robots-Tag: noindex, nofollow`.
- **Rate limit**: per IP, 60/min and 600/h on the page, 300/min on its media, charged before the
  lookup; 429 with `Retry-After`. It **fails open** (logged `webapi.share.limiter_unavailable`):
  a lookup spends nothing and a Redis outage must not take every shared song offline.
- **Privacy test**: `tests/test_webapi/test_share.py` seeds a recipient with a name found in no
  other fixture and asserts it appears in no body or header of the page, audio, lyric card or
  the 410 page.
- **Apex**: `deploy/caddy/bayrambot.uz.caddy` now also proxies `/assets/*` (the hashed bundle the
  share page loads, and the OG card) — not yet applied on the host.
- **Still open**: FR-104 on a delivered-order refund path (above); the `?ref=<code>` attribution
  (`channel_attributions.share_link_id`, FR-60) — the CTA carries the code but nothing records it
  yet; a designed OG card (the committed one is a text-free placeholder in the brand colours); the
  Mini App `startapp=ref_<code>` CTA variant (M2); the share sheet in the SPA (MA-7) — the page
  (W-3) is built, ~~the owner's UI is not~~ (done, "M1 frontend" below).

**M1 frontend status (2026-11-29, `feat/web-app`, committed `af1313f`).** The website screens of
WEB_AND_MINI_APP_MOCKUP_SPEC W-1, W-2, W-4 (W-3 was built with part 3) in `webapp/src/`:
- **Routes** (a small history router, `app/router.tsx` — no new dependency): `/` landing,
  `/yangi?step=1..4` wizard, `/tolov` checkout, `/kirish` Telegram sign-in return, `/o/<ref>`
  Rahmat return page, `/qoshiq/<orderId>` progress → player, `/qoshiqlarim` library. Every screen
  talks to the API through `api/bayram.ts` (typed, zod-parsed bodies over `packages/api-core`) and
  to its surface through the platform adapter, so M2 swaps the CTA/back/identity, not the screens.
- **Wizard**: the draft lives on the server (`/api/drafts`), its id in local storage; every write
  names the version it read (a conflict re-reads). The landing's try-it answers become one create.
  The lyric is written from the step-3 press (never from an effect, so React's double effects
  cannot spend a Turnstile token or a write twice); Turnstile only while signed out and only if
  the catalog names a site key. Approval is `PATCH step=confirm`.
- **Sign-in**: CSP forbids Telegram's widget script, so `GET /api/auth/telegram/start` (new,
  `routers/auth.py`) answers Telegram's hosted `oauth.telegram.org/auth` URL for our bot and
  origin with `return_to=<origin>/kirish`; `/kirish` decodes `#tgAuthResult`, removes it from the
  address bar and posts it to `POST /api/auth/telegram`. The CSRF token from that answer is held
  in memory (`packages/api-core` cookie mode gained `getCsrfToken`).
- **Checkout**: one rail (Rahmat, soʻm), the server's amount, an `Idempotency-Key` kept per draft
  in session storage (a reload or a double tap is the same purchase; a hard failure mints a new
  one). The return page polls `GET /api/payments/{ref}` every 3 s and trusts only its `state`.
- **Progress** follows `/api/orders/{id}/events` (SSE) and never moves backwards; **player**:
  custom controls over `<audio preload="none">`, the lyric card, MP3 download, a fresh signed URL
  on an audio error; **share sheet** (MA-7): off until turned on, lyrics hidden unless chosen,
  Web Share with WhatsApp/Telegram fallbacks, revoke. **Library**: filters, status pills, pages.
- **i18n**: the `web.*` block in `src/bayram/i18n/locales/*.json`, re-exported; uz_cyrl is
  transliterated from uz_latn and wants a native read.
- **Tests**: vitest component tests per screen with a fake API and a scripted EventSource;
  `tests/test_webapi/test_app.py` serves the real built bundle on every route with the nonce
  substituted and its `/assets/` files (skipped when the SPA is not built).
- **Not built / deferred**: the sample carousel (W-1; no consented samples), own lyrics and lyric
  text edits on the web (no endpoint), Terms/Privacy pages, the 9:16 story image, a "get it in
  Telegram" claim link, drafts awaiting payment in the library (the API lists orders only), genre
  previews, the credit path. **Needs a live check before launch**: the Telegram OAuth
  `tgAuthResult` round trip (the bot's domain must be set with BotFather) and the Turnstile widget
  under the CSP.

**SHOULD**
- `web_drafts` in Postgres, not Redis, so the draft can be claimed atomically at sign-in:
  - `payload` JSONB (holds PII), `version` for optimistic concurrency, `expires_at` + purge arm;
  - an index on `(telegram_user_id, updated_at desc)`.
- `web_sessions`: a table, because sign-out and `/forget` must revoke. Copy `admin_sessions`.
- Mini App sessions: stateless HMAC bearer tokens from initData (TTL ≤1 h), revocable through a
  per-account `sessions_valid_after` in Redis.
- `channel_attributions`: add `source`, `share_link_id` and `visitor_key_sha256`. Add a partial unique
  index on first touch, because the select-then-insert at `db/channel_attributions.py:35` races.

**Later**
- Split `db/admin/views.py` (2,945 lines, 87 DTOs) per feature.
- Move the song_edit store into `db/` with `enum_type`.
- Rename `credit_erasure.py`.

### 4.5 R5 — Config and composition

- Extract `DomainSettings` from the 141-field `config.Settings` (`config.py:206`): pricing, currency,
  credit policy, lyric budget, rail switches. `Settings` (bot + worker) and the new
  `WebApiSettings` both extend it. Each keeps its own vendor-key requirements; today's loader would
  force an ElevenLabs key onto the web API. (S–M)
- Move the Redis flag readers (pause, rail switch, music provider) out of `main.py:275-322` into
  `runtime/flags.py`. (S)
- An `AppServices` bundle built from `runtime.container.build_container` replaces the domain half of
  `BotDeps`. (S)

**Status (2026-11-27, `feat/web-app`, M0): `WebApiSettings` built** (`src/bayram/webapi/settings.py`):
extends `DomainSettings`, its own dotenv through `BAYRAM_WEBAPI_ENV_FILE` (process environment
only), `SecretStr` session and media keys, derived Telegram login/initData keys (never the bot
token; `python -m bayram.webapi.derive_keys`), the Turnstile secret, origins, and the Rahmat
public mirrors (`rhmt_is_sandbox`, application id, store id, checkout base URL). The boot
refusals are in `src/bayram/webapi/boot.py`; `free_song_guard.resolve_rhmt_credentials` and
`refuse_a_free_render_gate` now take narrow protocols so the web API reuses them unchanged. The
domain fields must be mirrored from the bot's dotenv (docs/deployment/13-webapi.md §2.1).

### 4.6 Shared web foundation `src/bayram/http/` (S–M)

Extract from `admin/`, which are already leaf modules:
- `middleware/correlation.py` and `middleware/unhandled.py`;
- `logging_mw.py`, with the event name as a parameter;
- `security/clientip.py`, which also absorbs payme's `_peer_ip` copy;
- `shell.py` (nonce injection) and the `_mount_spa` pattern;
- the error envelope;
- the security-headers **factory**, which takes a policy;
- `verify_origin`.

**Keep admin-only:** sessions, CSRF cookies, permissions, and admin's fail-closed limiter. Admin's
≥85% coverage gate protects the extraction.

**Status (2026-11-27, `feat/web-app`): extracted.** `src/bayram/http/` now holds `correlation`,
`unhandled`, `request_log` (event name is a parameter), `clientip` (admin's resolver plus
`forwarded_client_ip`, the Payme gateway's hop-count rule kept identical and pinned by a parity
test), `shell` + `spa` (`spa_index_endpoint`, `mount_spa`), `errors` (the envelope only — each
process keeps its own code taxonomy), `security_headers` (`SecurityPolicy` +
`security_headers_middleware(policy)`) and `origin` (`verify_origin`). Every old `bayram.admin`
import path re-exports or binds the shared piece, so the admin and payme suites run unchanged.
The CI/Makefile 85% re-report now covers `src/bayram/http/*` as well as `src/bayram/admin/*`.
The web API's own `SecurityPolicy` (Telegram `frame-ancestors`, `media-src` for `/m/` and `/g/`)
is written with the webapi process, not here.

### 4.7 Frontend and i18n (S–M)

- **npm workspaces at the root.** Add `webapp/` as a sibling of `admin-dashboard/`, plus
  `packages/{tsconfig,eslint-config,api-core}`. The design system is **not** shared, because the new
  brand is the navy/gold robot.
- **One wheel.** Build the SPA into `src/bayram/webapi/static/` and add it as a hatch artifact. One
  version, one rollback, and the existing integrity check in `bayram-release`.
- **i18n.** `src/bayram/i18n/locales/*.json` becomes the source for shared copy, with a `web.*`
  namespace and the shared enumerations (occasion, genre, voice and language names).
  `python -m bayram.i18n.export` writes `webapp/src/i18n/generated/`: allow-listed prefixes,
  Telegram HTML stripped, `{placeholders}` kept. CI re-runs the export and diffs. Move bot keys to
  JSON gradually; leave the admin catalogues alone.
- **Share page.** Vite multi-page build with `share.html`. The web API fills in the escaped OG values
  and the nonce, so no Jinja dependency until SEO pages arrive.

**Status (2026-11-28, M0 step 3):** root `package.json` with npm workspaces
`["admin-dashboard","webapp","packages/*"]` and one root `package-lock.json` (admin-dashboard's own
lockfile removed; it resolves the identical versions); `packages/tsconfig`, `packages/eslint-config`
(a factory over admin's strict config) and `packages/api-core` (the never-throw `request<T>()` core;
admin keeps its own copy for now). `webapp/` is a Vite + React + TS skeleton with `index.html` and
`share.html` entries, `outDir ../src/bayram/webapi/static`, dev server `:5175` proxying `/api`, `/g`,
`/m` and the probes to `:8092`, the `src/platform/{telegram,web}.ts` adapters, the robot-brand tokens
(Nunito) and a landing placeholder. `python -m bayram.i18n.export` exports `web.`, `common.`,
`language.`, `occasion.`, `genre.` and `voice.` keys. **Not yet:** ~~the share page's server-side
fill (M1)~~ (done, §4.4 "M1 backend part 3"), moving admin onto the shared packages, ~~the Telegram SDK
script (M2)~~ (done, §11 "M2 frontend").

### 4.8 Deploy and CI wiring (M)

- **Deploy scripts.**
  - `bayram-release`: add the unit to `UNITS`, `/readyz` to `READY_PROBES`, `bayram.webapi.app` to
    the import check, a static-asset assertion, and update the "four units" strings.
  - `sudoers.d/bayram-deploy`: the unit in all three lists.
  - `cutover-to-bayram.sh`: a fifth unit heredoc in the generator.
  - **Resync `deploy/systemd/*.service` with the host**; they have drifted.
- **CI.**
  - `ci.yml`: the node job becomes a matrix (or runs from the workspace root).
  - Coverage floor: add `--include='src/bayram/webapi/*'`.
  - `gate` depends on it.
  - `release.yml`: build both SPAs before `uv build` and add a `webapp` block to MANIFEST.json.
  - `pyproject.toml`: add the artifact and fix the stale "TWO ASGI applications" comment.
- **Ingress.**
  - Tunnel routes for `app.` and the apex; these live in the Zero Trust dashboard, not the repo.
  - Caddy files for both; `TRUSTED_PROXY_HOPS=2`.

**Status (2026-11-27, M0):** committed to the tree, not the host — `deploy/systemd/bayram-webapi.service`
(`127.0.0.1:8092`, `InaccessiblePaths` on every other unit's env file), `deploy/caddy/app.bayrambot.uz.caddy`,
`deploy/caddy/bayrambot.uz.caddy` (apex: `/g/*` and `robots.txt` only), `make webapi`, the `.env.example`
section and docs/deployment/13-webapi.md (which documents the two tunnel routes). **Still open:**
`bayram-release` / sudoers / `cutover-to-bayram.sh` wiring, the CI coverage include and node matrix,
the `webapp` hatch artifact and the static-asset assertion, and resyncing the other four unit files.

**Status (2026-11-28, M0 step 4):** in the tree, not on the host — `bayram-release` knows the fifth
unit (`UNITS`, `READY_PROBES` on `:8092`, `bayram.webapi.app` in the import check, the wheel must
carry `bayram/webapi/static/{index,share}.html` plus `assets/*.js`, and the manifest must carry a
`webapp` block whose digest matches; the admin probe token is now sent to the admin only);
`sudoers.d/bayram-deploy` names it in all three lists (plus `stop`); `cutover-to-bayram.sh` writes it
as a fifth unit when the wheel has `bayram.webapi` and starts it only when `webapi.env` exists. CI's
node job runs every gate from the workspaces root and builds both SPAs; the Python job re-reports
`src/bayram/webapi/*` at 85% and runs `python -m bayram.i18n.export --check`; `release.yml` builds
both SPAs before `uv build` and writes the `webapp` manifest block. The `webapp` hatch artifact is in
`pyproject.toml`. **Still open:** resyncing the other four unit files with the host; `bayram-release`
does not send `BAYRAM_WEBAPI_PROBE_TOKEN`, so the web API's `/readyz` is probed for reachability only;
the unit must be installed on the host before the first deploy of a wheel that carries it
(docs/deployment/13-webapi.md §5).

---

## 5. Milestones (revised)

| Phase | Content | Ships to users? | Size |
|---|---|---|---|
| **R0 Hygiene** | Merge or park the live branches (`cover` is far ahead of `main`; `feat/media-products`, `feat/capture-start-payload` carry colliding migrations). Renumber migrations (F8). Commit the host's real Caddy/`/rhmt` route (F3). | No | S–M |
| **R1 Defects** | F2, F4, F5, F6, F7 (F1 removed with the feature) | Bot gets safer | M |
| **R2 Seams** | §4.1 app layer, §4.2 payments, §4.3 render/progress/media, §4.5 config. The bot stays green throughout. | No (bot unchanged) | L (≈3 wk) |
| **M0 webapi foundation** | §4.6 http/, the webapi skeleton + unit + env + CSP + probes, §4.8 deploy/CI, R4 MUST migrations | Health endpoints only | M (≈1.5 wk) |
| **M1 Web** | W-1…W-4 screens: Telegram login at pay, Rahmat checkout, `/o/<ref>` return + poll, SSE progress, player, library, `share_links` + `/g/` page | **Yes** — public website | L (≈3 wk) |
| **M2 Mini App** | Same SPA behind the platform adapter: initData auth, MainButton/BackButton/theme, Rahmat via `openLink` + poll, `shareMessage`/`shareToStory`/`downloadFile`, bot menu button "Ilova". Order arrives in chat too. | **Yes** | M (≈2 wk) |
| **M3 Growth** | Attribution (`ref`), `web_sessions` hardening, `client_events`, R2 storage if needed, SEO occasion pages | Yes | M |

Total to a public website ≈ 8–9 weeks of one developer; Mini App ≈ +2 weeks. R2 is the long pole and
the one that protects the live bot. Each refactor PR must leave the existing bot suite green
unchanged.

---

## 6. Corrections to WEB_AND_MINI_APP_PLAN.md

- §2.2 says to reuse `generate_kit`. **Don't.** It is test-only and skips settlement (§4.3).
- §5 M2 and §5.1 still describe a Stars/XTR rail, Payme/checkout.uz options on
  `POST /drafts/{id}/checkout`, and a Stars price in `/catalog`. §0 overrides all of these: Rahmat
  only, soʻm only.
- §5 M0 item 4 should store `rhmt_uuid` and derive `return_url` server-side; it should not persist a
  client-supplied URL.

## 7. Questions for the owner or operator

1. On the host, how does `/rhmt/callback` reach the payme process today? The repo's Caddy file
   answers 404. Paste `/etc/caddy/Caddyfile` or the tunnel ingress rule.
2. Should the Rahmat create-invoice credential live in the web API process, or should it stay with
   the worker, with the web API enqueuing purchase creation?
   **Decided 2026-11-27 (M0, `feat/web-app`): the web API holds it.** It reads the credential
   from the same `.env.rhmt` the bot, worker and gateway read (`RhmtSettings`, with the bot's
   precedence: `.env.rhmt` first, then the process's own dotenv for the application id and store
   id), so there is one copy, not a mirrored one. Why: `POST /api/checkout` must answer with a
   `checkout_url` while the buyer waits, and an enqueue-and-wait through the worker adds a queue
   round trip, a timeout path and a second failure mode to the one press that takes money; the
   worker already holds the same secret for the reconcile poll, so keeping it there would not
   shrink the set of processes holding it. The accepted cost: the internet-facing web process
   holds a secret that also verifies Rahmat callbacks, so a compromise here could forge one. It
   is contained by the web API holding no bot token, no vendor key and no other rail's key
   (boot-refused, §2), and by the callback being verified only on the gateway, whose md5 check
   also pins `store_id`. **Fallback:** move invoice creation behind an arq job in the worker and
   drop the secret from this unit. **Trigger:** the web API gains any second internet-reachable
   responsibility that widens its attack surface (file uploads, server-side rendering of
   user-supplied HTML), or Rahmat issues separate create-invoice and callback secrets — then the
   create half alone may stay here.
3. Does Multicard accept a repeated `invoice_id`? `create_invoice` runs on every "pay" press for a
   reopened intent. Settles whether we reuse an invoice or mint a new one.
4. Do the bot's Payme and checkout.uz buttons stay? §0 limits only the new surfaces. If they go too,
   about 3k lines can be removed later.
5. Which branches are still alive? R0 has to merge or park them before any migration lands.

---

## 8. R0 status (2026-11-26)

- **Base.** Branch `feat/web-app` starts from `v0.1.0-rc7` (`cf0fc9f`), confirmed against the
  host's release record (`/opt/bayram/release/state.json`: release 0.1.0-rc7, deployed
  2026-10-15, schema at revision 0030). Unreleased `cover` work (song edits 0031/0032, ES/PT,
  Spark ACE) is **not** on this branch.
- **F3 closed.** The host already routes `/rhmt/*` to the gateway; the repository copy of
  `deploy/caddy/pay.bayrambot.uz.caddy` now carries the same block.
- **F6 does not apply to this branch** — `song_edits` exists only on `cover`. It must be fixed
  there before `cover` ships.
- **F8: migration numbering rule.** Revisions on this branch are numbered from **0040** upward
  (`down_revision` chains from `0030`, the production head). That keeps every revision id
  disjoint from `cover` (0031–0032), `feat/media-products` (0030–0033, whose 0030 already
  collides with production's) and `feat/capture-start-payload` (0029). Whichever branch merges
  second adds one Alembic merge revision; nothing is renumbered after it has run anywhere.
- **Open — owner's call.** Which of `feat/media-products`, `feat/capture-start-payload`,
  `chore/monorepo-layout` are alive. None was deleted or rewritten.
- **Test isolation.** This branch's integration tests run against their own database
  (`BAYRAM_TEST_POSTGRES_URL=…/hbd_test_web`) so they never share `hbd_test` with another
  checkout. Baseline on rc7: 3 unit and 8 integration tests already fail (test-DB grants,
  a date-dependent plan test, end-to-end kit tests); they are not regressions.

## 9. Host changes and vendor checks (2026-11-26)

- **Gateway now runs as prod.** `/etc/bayram/payme.env` had no `BAYRAM_ENVIRONMENT`, so
  `bayram-payme` booted as `dev` and every prod refusal in it was disarmed. Added
  `BAYRAM_ENVIRONMENT=prod` (backup `payme.env.bak-20261126`) after a dry run of rc7's boot
  refusals under prod passed; the restarted gateway logs `payme.boot.ok` with
  `environment: prod` and `/healthz` answers 200. The F2/F4 refusals in §8 arm on it when
  this branch ships.
- **Rahmat invoice status shape confirmed live.** One read-only `GET /payment/invoice/{uuid}`
  on the latest paid invoice: `success: true`; status sits only in `data.payment.status`
  (`"success"`); `amount` and `payment_amount` are integers and equal (`commission_type`
  `down` — the merchant bears the commission); `data.invoice_id` is ours; `payment_time` is
  Tashkent wall-clock `YYYY-mm-dd HH:MM:SS`. This is exactly what `read_invoice` and the F5
  poll assume. Untested: an invoice whose commission is `up` (payer-borne), where
  `total_amount` would exceed `amount`; the poll reads `payment_amount`, the principal.

## 10. M1 status (2026-11-30)

**The M1 website is built and proven end to end in the tree. Nothing is deployed.** Branch
`feat/web-app`; the four M1 parts are in §4.4 (backend parts 1–3, frontend).

**End-to-end test** — `tests/test_webapi/test_m1_end_to_end.py` (marked `integration`: Postgres,
Redis, ffmpeg; skips without Postgres or Redis). It wires the three processes' real code over one
Postgres database, one archive directory and one Redis, as the host does:

- the **web API**: the real ASGI app, its container from `build_webapi_container` on Postgres,
  the real Rahmat rail with only its HTTP client faked;
- the **payme gateway**: the real ASGI app; `/rhmt/callback` verifies a legacy `success`-scheme
  md5 signature pinned to the store (§4.0 F4) and settles; its queue handle records the notify
  job;
- the **worker**: `build_container` with `use_fake_providers=True` (real orchestrator, real
  ffmpeg, no vendor), running `notify_payment_settled` and then the `deliver_to_library` job it
  queued, writing the real Redis progress stream.

It walks: anonymous draft → lyric (guest, Turnstile) → approve → Telegram sign-in claims the
draft → `POST /api/checkout` (return URL `/o/<ref>`, the SPA shell answers it) → payment poll
unpaid → gateway callback settles (a replay writes and queues nothing) → poll paid → the worker
queues the library job under the order's job id, Telegram's "chat not found" is stamped →
library render → SSE replays every stage and ends `delivered` (and `Last-Event-ID` resumes after
the last entry) → a WEB order, DELIVERED, the buyer with no bot chat and a zero balance, the song
made from the lyric approved on the web → library entry with a signed `/m/` link that answers
Range → share link → `/g/<code>`, its audio, its lyric card 404 while hidden, with the
recipient's name in no body or header → showing the lyric keeps the same code and serves the card
→ revoke → 410.

**What it revealed.** Nothing in the code needed fixing: every seam R2 and M0–M1 cut agreed
with its neighbour on the first run, including the bytes-vs-text Redis stream between the
worker's ARQ connection and the web API's decoding client, and one archive root shared
through `BAYRAM_WEBAPI_DATA_ROOT`. (All three processes run on wall time in the test, as on the
host; a skewed clock between them is not exercised.) It also made the go-live blocker below
plain: the test can only reach the pay step by injecting a lyric writer.

**What remains for go-live** (the runbook is 13-webapi §9; none of it performed). *Superseded
2026-11-30 by the single web + Mini App checklist in 13-webapi §9 (§12 below); this list is kept
as the M1 record.*

1. ~~**The lyric writer (code).**~~ **Built in the tree (2026-11-30), not deployed.** The worker
   registers a new arq job, `write_web_lyrics` (`runtime/lyric_job.py`; every existing job-name
   string unchanged): it decodes the brief, refuses one with no recipient or an approved lyric,
   and writes with the bot's `LlmContentWriter` over the worker's primary LLM provider under a
   `LYRICS_PREVIEW` usage scope; it never raises (a failure crosses as its error code only),
   `max_tries=1`, `timeout` = `llm_timeout_s × llm_parse_max_attempts + 15 s` (not the render's
   900 s), `keep_result` 120 s. The web API's `lyric_writer` is `app/lyrics/queued.py`'s
   `QueuedLyricWriter` over its own lazy bytes `ArqRedis` (`WebApiContainer.queue`): one job per
   write (`weblyr:<uuid4>`), enqueued with `_expires` = the wait so a job nobody waits for is
   dropped unrun, the whole call bounded by `BAYRAM_WEBAPI_LYRIC_WAIT_S` (default 90, at most 95,
   under Cloudflare's 100 s), the result deleted once read. The M1 sequence is unchanged — the
   writer is still called only after the per-draft charge's compare-and-set — so a timeout, a
   Redis fault on the enqueue or an unreadable answer is **503** `lyrics_unavailable` (with the
   draft's `version`) on an already-charged attempt, never an uncharged write; a writer failure
   in the worker is still 502 `lyrics_failed`. The pinned worker list in
   `tests/test_runtime/test_entrypoints.py` gained `WEB_LYRICS_JOB_NAME`; the end-to-end test now
   writes the lyric through the queued writer and a real arq `Worker` on its own queue. **Deploy
   order:** the worker must run a release with the job before (or with) the web API. Open:
   lyric jobs share the render queue, so a worker whose slots are all rendering makes a lyric wait
   (and possibly time out); a job already running when the wait ends still spends its call.
2. **Host install** — `/etc/bayram/webapi.env` (secrets, derived Telegram keys, the mirrored
   `DomainSettings`, origins, `TRUSTED_PROXY_HOPS=2`), the unit, the reinstalled sudoers file,
   and the `.env.rhmt` sandbox check (13-webapi §2, §3, §5).
3. **Turnstile keys** — a production widget for `app.bayrambot.uz`, site key and secret in
   `webapi.env`; check that the widget renders under the CSP.
4. **Telegram login domain** — BotFather `/setdomain` to `app.bayrambot.uz`; one live
   `tgAuthResult` round trip.
5. **Caddy** — append `app.bayrambot.uz.caddy` and `bayrambot.uz.caddy` (with `/assets/*`).
6. **Cloudflare Tunnel routes** — `app.bayrambot.uz` and the apex to Caddy, after checking the
   apex's existing DNS records.
7. **Release and smoke test** — a wheel with the built SPA through `bayram-release deploy`; one
   real purchase on the website, with the owner's yes, refunded by hand afterwards.

**Still open but not blocking a first launch** (each recorded in §4.4): own lyrics and lyric
edits on the web; the credit path (a buyer who edits after paying gets `draft_moved` and a credit
the web cannot spend); a limiter on sign-in, draft creation and checkout; pre-payment note
moderation; FR-104 (revoke the share link on a delivered-order refund — there is no such refund
path yet); `?ref=` attribution; a designed OG card; Terms/Privacy pages; drafts awaiting payment
in the library; a native read of the uz_cyrl strings. M2 (Mini App) backend identity: §11.


## 11. M2 status — Mini App identity (2026-11-30)

**The Mini App's backend identity is built in the tree (`feat/web-app`), not deployed.** The
runbook is `docs/deployment/13-webapi.md` §7.5. What is built:

- **`initData` verification** (`src/bayram/webapi/telegram_webapp.py`, pure): Telegram's HMAC
  under the derived `HMAC_SHA256("WebAppData", bot_token)` key (the web API still never holds
  the token), constant time, signature before age, `auth_date` ≤ 24 h (+2 min skew), **any
  repeated field refused** (a `dict(parse_qsl(...))` reader would verify one `user` and read
  another), a 4 KiB bound, `user` JSON parsed only after the signature.
- **`POST /api/auth/miniapp`** → a **one-hour bearer**. **Deviation from §4.4 "SHOULD":** not a
  stateless HMAC token with a Redis `sessions_valid_after`, but a `web_sessions` row marked
  `channel = miniapp` (revision **0045**, server default `web`). Reason: sign-out and `/forget`
  already revoke and erase `web_sessions` rows, so the bearer is revocable with no second
  revocation mechanism, and identity does not depend on Redis. A cookie is accepted only for a
  `web` row, a bearer only for a `miniapp` row.
- **The identity guard** accepts `Authorization: Bearer` beside the cookie: a request carrying it
  is judged by the bearer alone (dead → 401 `session_expired`, never anonymous); bearer writes
  need no CSRF token; `Origin` is still refused when present and foreign. The re-exchange of
  the same `initData` inside its 24 h is how the SPA renews the bearer — accepted by design
  (that is Telegram's model); a replay after 24 h is `login_expired`.
- **The users row — decision:** `ensure_user(..., is_bot_chat=False)`. `initData` proves the
  account and that the Mini App was opened for our bot, never that the customer pressed Start
  (direct links and the menu button open it without a chat; `allows_write_to_pm` is a
  permission, not a conversation). `users.bot_chat_started_at` stays fail-closed.
- **Sale channel:** the checkout records the session's channel (`Caller.sale_channel`), so a
  bearer purchase is `channel = miniapp` on the intent and the order, with
  `return_url_for(MINIAPP)` = `https://t.me/bayram_uzbot/app?startapp=o_<ref>`.
- **"The order also arrives in the chat":** after a delivered Mini App library run,
  `deliver_to_library` queues the worker job `send_library_kit_to_chat`
  (`runtime/render/chat_copy.py`; `kitchat:<order_id>`, `max_tries=1`), which sends the kit
  when `users.bot_chat_started_at IS NOT NULL` and `blocked_bot_at IS NULL`
  (`db/users_sql.has_bot_chat`). At most once per order by a durable Redis claim
  (`kitchat:sent:<order_id>`, `SET NX`, 180 days) taken just before the send — the job id alone
  dedupes only while arq keeps the job/result (about an hour). Best effort by construction: queued after settlement and the
  stream end, never raises, never touches the order.
- **`shareMessage`:** `POST /api/orders/{id}/share/prepared` (Mini App bearer, owner, live share
  link required) → the worker job `prepare_share_message` (`runtime/share_job.py`) calls
  `savePreparedInlineMessage` with the worker's bot; the web API waits ≤ 10 s
  (`app/sharing/prepared.py`, the `QueuedLyricWriter` pattern). The prepared article is the
  share page's eyebrow plus the `/g/` link; it names nobody.

**Not done (M2 remainder):** ~~the SPA's platform adapter (`webapp/src/platform/telegram.ts`:
`initData` exchange, bearer in memory, `fetch`-streamed SSE since `EventSource` cannot send a
header, MainButton/BackButton/theme, `openLink` for Rahmat, `shareMessage` / `shareToStory` /
`downloadFile`)~~ (built, "M2 frontend" below); BotFather: the Mini App short name `app` (the
return URL depends on it); ~~the menu button "Ilova"~~ (built behind `BAYRAM_MINIAPP_URL`,
default empty = off, below — the BotFather half and switching it on are not done); ~~routing the `startapp=o_<ref>`
parameter (answered as `startParam`) to the order page~~ (built, below); a `web_drafts.channel` column (the draft's surface is today only the intent's);
recording `allows_write_to_pm` (unused); the Ed25519 third-party check that would drop the
webapp key; recording a block when the chat copy is refused (`worker.chat_copy.send_failed` is a
log line only); a rate limit on `/api/auth/miniapp` and on prepared shares; a one-payment-per-
draft edge — a draft whose open intent was started on the website re-answers that intent (web
channel and return URL) when paid from the Mini App.

### M2 bot entry — the menu button "Ilova" (2026-11-30)

**Built in the tree (`feat/web-app`), off by default, not deployed.** Runbook: `13-webapi.md`
§7.6.

- **The gate.** `Settings.miniapp_url` (`BAYRAM_MINIAPP_URL`), empty by default; empty means
  the bot makes no `setChatMenuButton` call anywhere, so the live bot is unchanged until the
  owner sets it. A non-`https://` value is refused at settings-build time.
- **Default button at start** (`bot.miniapp_menu.publish_menu_button`, from `run_polling` after
  `publish_commands`): a `web_app` button labelled in `default_ui_language` ("Ilova").
- **Per-chat label on a language tap** (onboarding and Settings → language, after the menu is
  drawn): `setChatMenuButton` has no `language_code`, so the localised label ("Ilova" /
  "Илова" / "Приложение" / "App", key `miniapp.menu_button`) is a per-chat button. Best effort,
  never raises, never blocks the tap.
- **No `/start` change.** `startapp` parameters go to the Mini App as `start_param`, never to
  the bot, so no `/start` payload handling was needed; `ref_<code>` stays in the tab (M3).

**Not done:** BotFather (`app` short name, main Mini App URL) and setting the variable on the
host; a bulk reset of per-chat buttons if the feature is switched off again (there is no such
Telegram call — runbook §7.6 "Turning it off"); re-labelling chats whose language was chosen
before the switch is turned on (they see the default "Ilova" until they change language).

### M2 frontend — the Mini App SPA (2026-11-30)

**Built in the tree (`feat/web-app`), not deployed.** Same SPA, same screens, same code path as
the website; the adapter (`webapp/src/platform/`) is chosen at runtime.

- **SDK and CSP.** `main.tsx` injects `https://telegram.org/js/telegram-web-app.js` only when the
  URL carries Telegram's launch fragment (`#tgWebAppData=…`) or the SDK's saved launch
  parameters are in this tab's sessionStorage (a reload), waits ≤ 5 s, then picks the adapter;
  a website visitor never contacts telegram.org. The `initData` fragment is then scrubbed from
  the address. **Deviation from §2:** not vendored under `'self'` — Telegram updates the script
  with each client release, so a copy goes stale and an SRI hash would break on Telegram's
  schedule. `bayram.webapi.csp`: `script-src 'self' challenges.cloudflare.com telegram.org`
  (exactly that origin), `frame-ancestors` gains `https://t.me` beside the three
  `web.telegram.org` hosts; pinned by `test_the_csp_lets_telegram_load_and_frame_the_mini_app`.
- **Identity.** `initData` → `POST /api/auth/miniapp` → the bearer, **in memory only**
  (`api/miniapp.ts`): every request waits for it, renews ~60 s before `expiresAt`, and one
  `401 session_expired` is retried once after a fresh exchange; a 4xx answer to the exchange
  stops further exchanges for the launch (the screen says "reopen the app"). The progress
  stream is read with `fetch` (`api/stream.ts`: `Last-Event-ID` resume, `retry:`, give-up on
  a 4xx, one renewal on 401), since `EventSource` cannot send the header.
- **Native controls.** Always light (2026-12-01, MOCKUP_SPEC "Superseded 2026-12-01"): `themeParams`
  are no longer followed; the palette's `--tg-*` hex tokens paint the header, background, bottom
  bar and MainButton (`platform/theme.ts`); MainButton is every screen's `PrimaryBar`; BackButton walks the wizard (step 1
  → home), checkout → lyrics, order/player → library, library → home, hidden on home; vertical
  swipes are locked on MA-6 only (MA-4's "Tahrirlash" textarea, the other place the spec locks
  them, is not built yet — see "Not done"); haptics on a tile, a paid payment, a delivered or failed song, a
  sent message. Every call newer than the client is version-gated (`isVersionAtLeast`), so an
  old client gets the web fallback instead of `WebAppMethodUnsupported`.
- **Links out.** Every `<a>` that leaves the app (help, the share sheet's WhatsApp/Telegram
  fallbacks, "back to payment") is an `ExternalLink`: in the Mini App the click goes through
  `openTelegramLink` (`t.me`) or `openLink` (the rest), so the Mini App's own webview never
  navigates away from the app and its in-memory bearer.
- **Pay.** Rahmat via `openLink`; the app moves to `/o/<ref>`, which polls every 3 s and
  re-checks at once on `activated` / `visibilitychange`.
- **MA-1 home** (`features/home/MiniAppHome.tsx`): hero, the occasion grid (one tap → MA-2,
  via the wizard's seed), the latest two songs with status pills, a "still in the studio"
  banner, help. **MA-7 actions** (`features/player/SongActions.tsx`): Send (`shareMessage` of
  the prepared message; no live link → the share sheet opens with the reason), Story
  (`shareToStory`, shown only when the order carries a `storyCard`), Download (`downloadFile`,
  `<Name>-uchun.mp3`; the web keeps `<a download>`), Link (the sheet).
- **The owner's share sheet** (`ShareSheet.tsx`) serves both surfaces: an on/off toggle
  (`aria-pressed`), show-lyrics, "From", the URL, copy, send (Telegram's chat picker in the
  Mini App; Web Share / WhatsApp / Telegram links on the web), stats and the red "turn off".
- **`startapp`.** `o_<ref>` → the order page; `new_<occasion>` → the wizard, only for an
  occasion the catalog offers; `ref_<code>` → kept in the tab only. Answered once per tab.
- **A web bug this exposed, fixed:** a seeded wizard start without a name (the landing's
  try-it with an empty name, and now every MA-1 tile) navigated to step 2 before the created
  draft had committed; the router's synchronous re-render read the URL as "ahead of the draft"
  and sent it back to step 1. The seed now navigates from an effect after the commit.

**Not done (M2 frontend):** the 1080×1920 story card itself (no `storyCard` media kind is
rendered or served — Story stays hidden until it is); "Chatga ham yubordim ✓" on MA-7 (the web
API does not report whether the chat copy was sent); the first-run language card and
preselecting the language from `initDataUnsafe.user.language_code`; the CloudStorage draft
mirror; MA-4's "✏️ Tahrirlash" editable textarea, and with it the `disableVerticalSwipes` lock
the spec asks for while editing (MOCKUP_SPEC §A "Global behaviour"); `new_<occasion>`/home
tiles for MA-4b own lyrics and the MA-9 edit flow (not on this branch); BackButton is shown, not hidden, on MA-6 (it leads to the library; the render
continues); MainButton keeps Telegram's colour on MA-5; sending the `ref_` code anywhere (M3);
BotFather (`app` short name, "🎵 Ilova" menu button) and a live check on a real client.


## 12. M2 status — end to end (2026-11-30)

**The Mini App is built and proven end to end in the tree (`feat/web-app`). Nothing is
deployed.** The M2 parts are §11 (identity, chat copy, `shareMessage`), "M2 bot entry" and "M2
frontend" above; the runbook is `docs/deployment/13-webapi.md` §7.5–§7.6.

**End-to-end test** — `tests/test_webapi/test_m2_end_to_end.py` (marked `integration`: Postgres,
Redis, ffmpeg; skips without Postgres or Redis). The same three processes' real code as the M1
test (§10), over one Postgres database, one archive directory and one Redis, with these
differences:

- **identity is `initData`**, signed as Telegram signs it under the key `derive_telegram_keys`
  derives from the SAME test bot token the worker's `Bot` holds — so the web API's verification
  key and the worker's bot agree the way the operator's derivation makes them agree on the host;
- **the three queue-borne worker jobs run on a real arq `Worker`** built from the entries
  `build_kit_worker_settings` registers (`write_web_lyrics`, `send_library_kit_to_chat`,
  `prepare_share_message`), on the test's own queue, with a recording `Bot`; the web API's
  `QueuedLyricWriter` and `QueuedSharePreparer` enqueue onto it over a real `ArqRedis`.
  `notify_payment_settled` and `deliver_to_library` run inline (as in M1), the latter with the
  worker's real arq pool as `ctx["redis"]`, so the progress stream is real and the chat-copy
  enqueue is the production one;
- **the buyer pressed Start in the bot earlier** (`ensure_user(..., is_bot_chat=True)`, as the
  bot's gate writes it), so the delivered order must also arrive in the chat.

It walks: `initData` → `POST /api/auth/miniapp` → bearer (no cookie; a forged `initData` under
another bot's key is 401) → every later call carries only `Authorization: Bearer` — no CSRF
token → draft owned by the account from the start → lyric written by the worker's job (no
Turnstile for a signed-in caller) → approve → `POST /api/checkout` with Rahmat's return URL
`https://t.me/bayram_uzbot/app?startapp=o_<ref>` → gateway `/rhmt/callback` settles once →
poll paid → settlement queues the library job and tells the chat → library render → the arq
worker sends the kit into the chat (`reason: sent`), and a replay of the delivered order sends
nothing (`already_sent`, the durable claim) → SSE replays to `end: delivered` with the bearer
header → a `miniapp` order and intent, DELIVERED, the account's `bot_chat_started_at` kept, one
`miniapp` session, a zero balance, the song made from the approved lyric → library with a `/m/`
link answering Range → share link → `shareMessage` prepared by the worker
(`savePreparedInlineMessage` for this user, the article's text and button carry the `/g/` link
and no name; the queued answer deleted on read) → `/g/<code>` and its audio name nobody →
sign-out revokes the bearer (401). Every Redis key it writes is deleted afterwards. The M1 test
still passes beside it.

**What it revealed.** Nothing in the code needed fixing: the bearer, the `miniapp` channel on
the intent and the order, the Mini App return URL, the queued lyric and share jobs, the chat copy
and its once-only claim all agreed with their neighbours on the first run. Recorded, not
changed:

- **The Mini App return URL is a code constant** (`app.checkout.return_urls`:
  `bayram_uzbot` and the short name `app`), not read from `BAYRAM_WEBAPI_TELEGRAM_BOT_USERNAME`.
  Right for production; a staging bot's Mini App purchase would return into production's Mini
  App. No earlier item tracks this (§4.2 R2 records the allow-list as built, and §4.5 R5 does not
  mention return URLs); it is **new and open** here: read the username and short name from
  settings before a staging bot sells through its Mini App. Until then BotFather's short name
  `app` is load-bearing (13-webapi §9 item 9).
- **A Mini App buyer with a bot chat gets two chat messages** — the settlement's "your song is
  starting" sentence (best effort, sent after the render is queued) and later the kit itself.
  As designed in §11; whether the first is wanted for Mini App orders is a product call.
- **The chat copy is deduped twice**: within arq's `keep_result` hour by the job id (a replayed
  enqueue answers `None`), after it by the `kitchat:sent:` claim — the test exercises the second
  by deleting the job's result first.
- The test does not exercise a skewed clock between processes, the library job travelling
  through arq (it runs inline, as in M1), or a Mini App buyer with no bot chat (unit-tested in
  `tests/test_runtime/test_miniapp_jobs.py`: `no_bot_chat`).

**Go-live.** The single consolidated checklist for the website AND the Mini App is
`docs/deployment/13-webapi.md` §9 — code on the host (worker with or before the web API,
migrations to 0045), the `webapi.env` and unit install, Caddy, the Cloudflare Tunnel routes,
Turnstile keys, BotFather `/setdomain`, the BotFather Mini App with short name `app`, the
release, the `BAYRAM_MINIAPP_URL` menu-button flag, and a real-payment smoke test on each
surface with the owner's yes, refunded by hand. **None of it has been performed.**

**Still open** (recorded above in §10, §11, "M2 frontend" and this section): the Mini App
return URL read from settings rather than the `bayram_uzbot`/`app` constant; the story card and Story
button; "sent to the chat too ✓" on MA-7; the first-run language card; the CloudStorage draft
mirror; MA-4's editable lyric; a `web_drafts.channel` column; the Ed25519 `initData` check;
recording a block when the chat copy is refused; rate limits on `/api/auth/miniapp` and prepared
shares; the one-payment-per-draft cross-surface edge; a live check on a real Telegram client.
