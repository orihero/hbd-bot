# The web + Mini App API — `bayram-webapi`

This page covers provisioning, configuring, starting and probing the fifth process: the web API
behind `app.bayrambot.uz` (the SPA, `/api`, the signed `/m/` media links) and the apex
`bayrambot.uz` (`/g/` share pages only). The reasons for the design are in
`WEB_AND_MINI_APP_BUILD_PLAN §2, §4.5, §4.6`; the product decisions it rests on are
`WEB_AND_MINI_APP_PLAN §0` (Rahmat only, soʻm only, no Stars, Telegram login at the pay step,
Mini App identity = initData) and `DECISIONS.md D30`.

> **STATUS: WRITTEN FROM THE TREE ON 2026-11-27 (branch `feat/web-app`, milestone M0). NOTHING ON
> THIS PAGE HAS BEEN DONE ON THE HOST.** No unit is installed, no `webapi.env` exists, no Caddy
> site is appended and no Cloudflare Tunnel route exists for `app.` or the apex. Every step below
> is a step to perform. Statements carry `[TREE 2026-11-27]` when read off the code; `[HOST <date>]`
> only once somebody has checked them on `aizu`.

> **M0 shipped probes and media; M1 adds the API** — auth, catalog, drafts and lyrics (§7.1),
> checkout, payments and the library with SSE progress (§7.2), and the `/g/` share pages with the
> owner's `/api/orders/{id}/share` switch (§7.3). With no built SPA, production answers the shell
> and `/g/<code>` with 404 until a release ships one. Every route is listed in §7.4.

> **M1 is proven end to end in the tree, not on the host (2026-11-30).**
> `tests/test_webapi/test_m1_end_to_end.py` drives the real web API app, the real payme gateway's
> `/rhmt/callback` and the real worker jobs over one Postgres database, one archive and one Redis:
> anonymous draft → lyric → Telegram sign-in → Rahmat checkout → signed callback → settlement →
> library render → SSE `end` → `/m/` playback → share link → `/g/` page with no recipient name →
> revoke → 410. Only Rahmat's HTTP client, Telegram, Turnstile and the vendors are fakes. **Before
> the website can take a real order, §9 must be done.** Its first item, the lyric writer, is now
> built in the tree (`write_web_lyrics`, §7.1) and ships with the next release; it needs the
> worker and the web API on the same release.

> **M2 (the Mini App) is proven end to end in the tree, not on the host (2026-11-30).**
> `tests/test_webapi/test_m2_end_to_end.py` signs `initData` the way Telegram does, under the key
> derived from the same test bot token the worker's `Bot` holds, and walks: `initData` → bearer
> (no cookie, no CSRF; a forged `initData` is 401) → draft → lyric written by the worker's
> `write_web_lyrics` on a real arq worker → Rahmat checkout returning into
> `t.me/bayram_uzbot/app?startapp=o_<ref>` → signed callback on the gateway → settlement →
> library render → the kit also sent into the bot chat by `send_library_kit_to_chat` (once; a
> replay answers `already_sent`) → SSE `end` read with the bearer → `/m/` playback → share link →
> `shareMessage` prepared by the worker's `prepare_share_message` → `/g/` with no recipient name →
> sign-out revokes the bearer. **The one go-live checklist for both surfaces is §9.**

---

## 1. What the process is

```
Cloudflare Tunnel (aizu-vds)  ─►  Caddy http://127.0.0.1:80  (Host split)
    app.bayrambot.uz   ──►  everything except /healthz /readyz /g/*  ─┐
    bayrambot.uz       ──►  /g/* and /assets/* only (+ robots.txt)   ─┤
                                                                      ▼
                                          bayram-webapi  127.0.0.1:8092
                                            │  Postgres (app role, pool 3+2)
                                            │  Redis (lazy; arq queue, flags, progress)
                                            └  var/archive (read-only, for /m/)
```

- Unit: `deploy/systemd/bayram-webapi.service` — `uvicorn bayram.webapi.app:app --host 127.0.0.1
  --port 8092`, `WorkingDirectory=/var/lib/bayram` (the same as the bot and the gateway, so
  `.env.rhmt` and `var/archive` resolve to the same files). `[TREE 2026-11-27]`
- Local run: `make webapi` (reads `.env.webapi`; `ENV=prod` reads `.env.webapi.prod`).
- It renders nothing and messages nobody: renders and notifications are worker jobs reached
  through Redis. It holds no HTTP client in M0.

## 2. What it holds, and what it must never hold

| Held — in `/etc/bayram/webapi.env` | Why |
| --- | --- |
| `BAYRAM_WEBAPI_SESSION_KEY` | signs the web session cookie and the Mini App bearer (M1) |
| `BAYRAM_WEBAPI_MEDIA_URL_KEY` | signs `/m/` links; its own key, so rotating it expires media links and nothing else |
| `BAYRAM_WEBAPI_TELEGRAM_LOGIN_KEY` | `SHA256(bot_token)` — verifies the Telegram Login Widget |
| `BAYRAM_WEBAPI_TELEGRAM_WEBAPP_KEY` | `HMAC_SHA256("WebAppData", bot_token)` — verifies Mini App `initData` |
| `BAYRAM_WEBAPI_TURNSTILE_SECRET` | the web wizard's bot check |
| `BAYRAM_DATABASE_URL`, `BAYRAM_REDIS_URL` | the application role, never the owner role |

| Held — in `.env.rhmt` (the file every process reads) | Why |
| --- | --- |
| `BAYRAM_RHMT_APPLICATION_ID`, `BAYRAM_RHMT_SECRET`, `BAYRAM_RHMT_STORE_ID` | creating the Rahmat invoice the web checkout opens — `WEB_AND_MINI_APP_BUILD_PLAN §7 Q2` |

**The Telegram keys are derived, never the token.** Run, as the operator, where the token
already is:

```bash
/opt/bayram/venv/bin/python -m bayram.webapi.derive_keys   # token on stdin, not echoed
```

It prints the two `BAYRAM_WEBAPI_TELEGRAM_*_KEY=` lines. Both are one-way: holding them lets the
web API check a Telegram signature, not act as the bot. (Telegram also documents an Ed25519
"third-party" `initData` check keyed on the public bot id — `BAYRAM_WEBAPI_TELEGRAM_BOT_ID` — which
M2 may adopt to drop the webapp key altogether.)

**Never held** (a prod boot refuses, naming the variable, if any is in the environment or in
`webapi.env`): `BAYRAM_TELEGRAM_BOT_TOKEN`, every vendor key (`ELEVENLABS`, `LLM`,
`LLM_FALLBACK`, `OPENROUTER_MANAGEMENT`, `GEMINI`), `BAYRAM_CHECKOUTUZ_API_KEY`,
`BAYRAM_PAYME_MERCHANT_KEY` and `BAYRAM_ADMIN_AUDIT_HMAC_KEY`. The list is derived in
`bayram.webapi.boot.FORBIDDEN_ENV_VARS` from `bayram.config`, so a new vendor key is forbidden
here without editing this process. `InaccessiblePaths` in the unit additionally hides `bot.env`,
`bayram-bot.env`, `bayram.env`, `bayram-admin.env`, `admin.env` and `payme.env`. `[TREE 2026-11-27]`

### 2.1 Variables mirrored from the bot's dotenv

The domain half of the configuration (`DomainSettings`) is read from `webapi.env` too, because
the bot's file holds the Telegram token and is inaccessible to this unit. **These must equal the
bot's values** — a drift here is a web price that differs from the bot's, the hazard
the admin panel's hand-mirrored price variables have already hit:

**The rule is every `DomainSettings` field, not a hand-picked subset.** The web API's own objects
read more of them than the checkout does: the credit ledger is built with
`resolve_entitlement_policy(settings)`, which derives the settlement grace from the queue ladder,
and the plan grant (M1) reads the plan's song count and length. Leaving one out does not fail the
boot — it runs the web ledger or plan on different terms from the bot's. The full list, which
`tests/test_webapi/test_env_example.py` keeps equal to the model:

`BAYRAM_ENVIRONMENT`, `BAYRAM_KIT_PRICE_AMOUNT_MINOR`, `BAYRAM_KIT_CURRENCY`,
`BAYRAM_SINGLE_SONG_PRICE_MINOR`, `BAYRAM_STARTER_PLAN_PRICE_MINOR`,
`BAYRAM_IS_STARTER_PLAN_OFFERED`, `BAYRAM_STARTER_PLAN_SONGS`, `BAYRAM_STARTER_PLAN_DAYS`,
`BAYRAM_CREDITS_ENFORCED`, `BAYRAM_FREE_ALLOWANCE_CREDITS`, `BAYRAM_SETTLEMENT_GRACE_S`,
`BAYRAM_QUEUE_JOB_TIMEOUT_S`, `BAYRAM_QUEUE_MAX_TRIES`, `BAYRAM_PROVIDER_BACKOFF_BASE_S`,
`BAYRAM_LYRIC_WRITES_PER_DAY`, `BAYRAM_CHECKOUT_PROVIDER`, `BAYRAM_CHECKOUTUZ_ENABLED`,
`BAYRAM_AUTO_RENDER_ON_PAYMENT`, and the New Year card settings (NEW_YEAR_CARDS_SPEC §2.6)
`BAYRAM_NEWYEAR_CARDS_ENABLED`, `BAYRAM_NEWYEAR_CARDS_PER_DAY`,
`BAYRAM_NEWYEAR_CARD_PRICE_CREDITS`, `BAYRAM_NEWYEAR_CARD_RETENTION_DAYS`,
`BAYRAM_NEWYEAR_CARD_GIF`, `BAYRAM_NEWYEAR_MAX_BACKLOG`, and the New Year name-video settings
(NEW_YEAR_NAME_VIDEO_SPEC §2.4) `BAYRAM_NAMEVIDEO_ENABLED`, `BAYRAM_NAMEVIDEO_PER_DAY`,
`BAYRAM_NAMEVIDEO_PRICE_CREDITS`, `BAYRAM_NAMEVIDEO_EXTRA_PRICE_MINOR`, `BAYRAM_NAMEVIDEO_RETENTION_DAYS`,
`BAYRAM_NAMEVIDEO_MAX_BACKLOG`, `BAYRAM_NAMEVIDEO_ROOT` (absolute: the web API serves the
previews from it) — each one only if the bot's file sets
it (an unset variable is the same default in both processes). Plus the Rahmat public mirrors: `BAYRAM_RHMT_IS_SANDBOX`,
`BAYRAM_PAYME_INTENT_TTL_S` (how long a web intent and its Rahmat invoice stay payable), and —
only if the bot keeps them in its own file rather than in `.env.rhmt` — `BAYRAM_RHMT_APPLICATION_ID`,
`BAYRAM_RHMT_STORE_ID`, `BAYRAM_RHMT_CHECKOUT_BASE_URL`, `BAYRAM_RHMT_CALLBACK_URL`.

**The six `BAYRAM_NEWYEAR_*` variables** (§7.7) are the D19 hazard again: a drift makes the
website and the bot disagree on the daily cap and the backlog. The on/off switch is safe either
way — the worker re-reads it from the bot's file before every render — but turn the website's
gallery on and off by setting `BAYRAM_NEWYEAR_CARDS_ENABLED` in **both** files and restarting
both units.

A quick drift check on the host (names only, no values):

```bash
diff <(sudo grep -oE '^BAYRAM_[A-Z_]+=' <bot env> | sort) \
     <(sudo grep -oE '^BAYRAM_[A-Z_]+=' /etc/bayram/webapi.env | sort)
```

### 2.2 Its own non-secret variables

| Variable | Default | Production |
| --- | --- | --- |
| `BAYRAM_WEBAPI_ENABLED` | `false` | `true`. The kill switch: `false` refuses to start in every environment. |
| `BAYRAM_WEBAPI_PUBLIC_ORIGIN` | `http://127.0.0.1:8092` | `https://app.bayrambot.uz` |
| `BAYRAM_WEBAPI_SHARE_ORIGIN` | blank = public origin | `https://bayrambot.uz` |
| `BAYRAM_WEBAPI_TRUSTED_PROXY_HOPS` | `0` | `2` (Cloudflare, then Caddy). Read by the lyric limiter's per-IP buckets, Turnstile's `remoteip` and the session's recorded IP (§7.1). At `0` every caller is Caddy's loopback address and shares one per-IP bucket; a production boot with `0` logs `webapi.boot.no_proxy_hops`. |
| `BAYRAM_WEBAPI_LYRIC_WAIT_S` | `90` | `90`. How long a lyric write waits for the worker's `write_web_lyrics` job before answering **503** (§7.1); at most `95`, under Cloudflare's 100-second proxy timeout. |
| `BAYRAM_WEBAPI_DATA_ROOT` | `var` | `var` (resolves under `/var/lib/bayram`) |
| `BAYRAM_WEBAPI_PROBE_TOKEN` | blank | a random word, for `bayram-release` |
| `BAYRAM_WEBAPI_TELEGRAM_BOT_ID`, `_BOT_USERNAME`, `BAYRAM_WEBAPI_TURNSTILE_SITE_KEY` | blank | public values. The bot username and the site key are handed to the SPA by `/api/catalog` and `/api/auth/session`; the bot id is read by the Mini App's `initData` check (M2). |

There is no host or port variable: the bind address is `127.0.0.1:8092`, written in the unit's
`ExecStart` and the `make webapi` target, and changed there.

## 3. Boot refusals

All in `bayram.webapi.boot` and the settings model, run by the lifespan **before** a pool is
opened (the render-gate check runs on the built container). Prod only, except the first; the
foreign-secret check is a WARNING outside prod. Every message names variables, never values.
`[TREE 2026-11-27]`

| Refused | Message names |
| --- | --- |
| `BAYRAM_WEBAPI_ENABLED=false` (any environment) | `BAYRAM_WEBAPI_ENABLED` |
| another process's secret within reach (§2) | each variable found |
| `BAYRAM_CHECKOUT_PROVIDER=stub` | free-song machine |
| `BAYRAM_CHECKOUT_PROVIDER=payme` (no Rahmat: the web sells on Rahmat only, D30) | the value |
| `BAYRAM_CREDITS_ENFORCED=false` | `BAYRAM_CREDITS_ENFORCED` |
| blank/placeholder Rahmat application id, secret or store id | each variable |
| `BAYRAM_RHMT_IS_SANDBOX=true` in `webapi.env`, or a Rahmat host that resolves to `dev-mesh.multicard.uz` | the sandbox variables |
| a no-op render gate (no credit ledger wired) | wiring defect |
| a blank/placeholder web secret (§2) | each variable |
| a Cloudflare TEST Turnstile secret (`1x…AA`, `2x…AA`, `3x…AA`) | `BAYRAM_WEBAPI_TURNSTILE_SECRET` |
| the same value for the session and media keys | both |
| an `http://` public or share origin | the origin variables |
| `BAYRAM_LOG_LEVEL=DEBUG` or `BAYRAM_IS_DEBUG=true` | DEBUG |
| an environment other than `dev`/`staging`/`prod`, a short key, a non-hex Telegram key, an origin with a path | the variable (settings validation) |

**Check before the first prod start**: `.env.rhmt` in `/var/lib/bayram` must either say
`BAYRAM_RHMT_IS_SANDBOX=false` or `webapi.env` must set `BAYRAM_RHMT_CHECKOUT_BASE_URL` to the
production host — the same precedence the bot uses. `[UNPROVEN]` which of the two the host uses.

## 4. Ingress — Caddy and the Cloudflare Tunnel

**Caddy.** Append `deploy/caddy/app.bayrambot.uz.caddy` and `deploy/caddy/bayrambot.uz.caddy` to
`/etc/caddy/Caddyfile` (single file, no `import`), then `sudo caddy validate --config
/etc/caddy/Caddyfile` — and watch for the root-owned log file trap in
`pay.bayrambot.uz.caddy`'s last comment — then `sudo systemctl reload caddy`. Both sites are
`http://` on purpose (the tunnel speaks plain HTTP; a bare hostname answers 308 to itself, §4.3 of
08-payme). `app.` proxies everything except `/healthz`, `/readyz` and `/g/*` (404), with
`flush_interval -1` for SSE. The apex proxies `/g/*` and `/assets/*` (the hashed bundle the share
page loads, and the generic OG card — no data), answers `robots.txt` (`Disallow: /`) itself, and
404s everything else. *(Superseded, 2026-12-07: the apex now proxies everything to the app, and
`robots.txt` is the app's own — `bayram.webapi.site`; `deploy/caddy/bayrambot.uz.caddy` no longer
answers it.)* **A host whose apex block predates M1 part 3 proxies `/g/*` only: re-append
the file, or every share page loads without its script and styles and previews show no image.**

**Cloudflare Tunnel — dashboard only, nothing in this repository changes it.** In Zero Trust →
Networks → Tunnels → `aizu-vds` → Public hostnames, add two routes, each to `http://127.0.0.1:80`
(Caddy, never the app port directly — Caddy is what keeps the probes private):

| Hostname | Service |
| --- | --- |
| `app.bayrambot.uz` | `http://127.0.0.1:80` |
| `bayrambot.uz` | `http://127.0.0.1:80` |

The apex may already carry a DNS record (a landing page, MX-adjacent records): a tunnel route
needs the name's record to be of type `Tunnel`, and an existing `A`/`CNAME` on it blocks saving
the route. Check before adding. `[UNPROVEN]` — not looked at.

Verify after both: `curl -sI https://app.bayrambot.uz/healthz` → **404** from Caddy (the probe is
private); `curl -sI https://app.bayrambot.uz/` → the app's CSP header with
`frame-ancestors https://web.telegram.org …`; `curl -s https://bayrambot.uz/robots.txt` →
`User-agent: *` with `Disallow: /api/`, `/m/`, `/o/` and a `Sitemap:` line (2026-12-07; it was
`Disallow: /` before).

## 5. Installing the unit — before the first release that carries it

`[TREE 2026-11-28]` `bayram-release` now restarts, imports, probes and asserts the static bundle of
this unit (`UNITS`, `READY_PROBES`, `bayram.webapi.app`, the wheel must carry
`bayram/webapi/static/{index,share}.html` plus hashed `assets/*.js` and the manifest's `webapp`
block), `sudoers.d/bayram-deploy` grants its verbs and journal, and `cutover-to-bayram.sh` writes it
as a fifth unit (`WEB_AND_MINI_APP_BUILD_PLAN §4.8`). What none of them does is **install** it, so
this must run on the host — and the reinstalled `sudoers.d/bayram-deploy` must pass
`visudo -cf` — **before** the first `bayram-release deploy` of a wheel built from this branch, or
beat 5 fails on a unit systemd does not know (and with `BAYRAM_WEBAPI_ENABLED` unset the unit
refuses to boot, which fails it too). A `bayram-release rollback` to a wheel older than the web
API (rc7 and before) stops bayram-webapi itself, and its restart, verify and readiness beats skip
the unit while the installed code has no `bayram.webapi` package; a later deploy of a
webapi-bearing wheel starts it again.

```bash
sudo install -m 0640 -o root -g bayram /dev/null /etc/bayram/webapi.env   # then fill it (§2)
sudo cp deploy/systemd/bayram-webapi.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now bayram-webapi
journalctl -u bayram-webapi -n 50        # expect event webapi.boot.ok, environment prod
curl -s -H "X-Probe-Token: $TOKEN" http://127.0.0.1:8092/readyz
#   {"status":"ok","database":true,"redis":true}
```

**Connections**: bot 30 + worker 30 + admin 10 + payme 5 + webapi 5 = **80** of a stock
`max_connections` of 100. A sixth process must re-argue this, not inherit it.

## 6. Probes

- `GET /healthz` — bare 200, touches nothing.
- `GET /readyz` — `{"status":"ok"}` to anyone (pings nothing); with `X-Probe-Token` matching
  `BAYRAM_WEBAPI_PROBE_TOKEN`, pings Postgres and Redis and answers
  `{"status":"ok"|"degraded","database":…,"redis":…}`. A Redis outage is `degraded`, never a 500.

Neither is reachable from the internet (§4).

## 7. The media route `/m/{exp}/{sig}/{key}`

`[TREE 2026-11-27]` `bayram.webapi.routers.media`:

- `sig` = base64url HMAC-SHA256 over `key|exp|purpose` with `BAYRAM_WEBAPI_MEDIA_URL_KEY`;
  verified in constant time. Forged or malformed → **404**; genuine but expired → **410**
  `link_expired`. Links live at most 24 h.
- `?dl=1` verifies the link as a **download** link and answers `Content-Disposition: attachment`
  (`bayram-song.mp3`, `bayram-lyrics.png` — never a name). A play link with `?dl=1` appended is a
  404: the purpose is signed.
- Only archive keys `orders/{uuid}/{file}`; only the song and the lyric card; only `audio/mpeg`,
  `audio/ogg`, `audio/mp4`, `image/png` (exact match); only within the asset's retention.
- **New Year cards** (`[TREE 2026-12-09]`, NEW_YEAR_CARDS_SPEC §5.7): a key
  `cards/{uuid}/card.(mp4|jpg|gif)` is looked up in `newyear_cards` instead, and served only
  while that row is `done`, unexpired, still records that very key and carries its sha256 (the
  ETag). The attachment name is `bayram-yangi-yil.mp4` / `.jpg` / `.gif` — never the recipient's
  name. Ownership is checked when the link is minted (`GET /api/newyear/renders/{id}`).
- **New Year name videos** (`[TREE 2026-12-09]`, NEW_YEAR_NAME_VIDEO_SPEC §5.7): a key
  `namevideos/{uuid}/(video.mp4|poster.jpg)` is looked up in `name_video_media`, and served only
  while that row is unexpired, still records that very key and carries its sha256 (the ETag).
  `thumb.jpg` is never signable (a Telegram-only file). The attachment is
  `bayram-yangi-yil-tabrik.mp4` / `.jpg`. A media row can be shared by several requests (a cached
  name-only render), so ownership is checked when the link is minted
  (`GET /api/namevideo/renders/{id}`), as for cards.
- `Range` → 206 / 416; `ETag` = the asset's sha256; `If-None-Match` → 304. HEAD is supported.
- `Cache-Control: no-store` and `Referrer-Policy: no-referrer` on every response: a signed link
  is a bearer credential.

**Rotating the media key** expires every outstanding link (pages re-mint on 410). Rotating the
session key orphans every anonymous draft (its visitor cookie no longer verifies); signed-in
sessions are random tokens stored as a digest and survive it — revoke them in `web_sessions`.
They are separate keys so that each is a separate decision.

## 7.1 Sign-in, drafts and lyrics (M1)

`[TREE 2026-11-28]` `bayram.webapi.routers.auth`, `.catalog`, `.drafts`, `.lyrics`:

- **Writes need our `Origin`.** Every POST/PATCH compares `Origin` exactly with
  `BAYRAM_WEBAPI_PUBLIC_ORIGIN` (in `dev` also the loopback and Vite `:5175` spellings); absent
  or foreign is **403** `origin_refused`. A signed-in write also needs the session's CSRF token in
  `X-CSRF-Token` (**403** `csrf_failed`); the SPA gets it from `/api/auth/session`.
- **Sign-in** (`POST /api/auth/telegram`) verifies the Login Widget result with
  `BAYRAM_WEBAPI_TELEGRAM_LOGIN_KEY`; a forged one is **401** `login_invalid`, one older than an
  hour **401** `login_expired`. A blank login key is **503** (`login_unconfigured`). It opens a
  `web_sessions` row (30 days; the cookie `__Host-bayram_session`, `HttpOnly; Secure;
  SameSite=Lax`), claims the browser's anonymous drafts in the same transaction and creates the
  `users` row with no bot chat — a web-only account is not a broadcast recipient.
- **Anonymous drafts** are owned by the signed visitor cookie `__Host-bayram_visitor` (7 days,
  like the draft, and re-issued on every write as the draft's expiry is pushed out). Stale
  writes are **409** `version_conflict`; so is a second lyric write racing the first on one
  draft (the per-draft charge is saved before the writer is called).
- **Lyric writes fail closed.** An anonymous write needs a Turnstile token; Cloudflare
  unreachable, no `BAYRAM_WEBAPI_TURNSTILE_SECRET`, or a secret Cloudflare refuses (logged as
  `webapi.turnstile.bad_secret`), is **503** `turnstile_unavailable`.
  Redis counts each write per caller (4 a minute, `BAYRAM_LYRIC_WRITES_PER_DAY` a day) and per IP
  (20 a minute, 200 a day) — a caller already over their own ceiling is not charged to the
  shared per-IP buckets; over a ceiling is **429** with `Retry-After`, and **Redis down is 503**
  `limiter_unavailable`, never an uncounted write. A signed-in write is also charged to the
  account's durable daily budget, as in the bot.
- **The writer runs in the worker.** This process holds no LLM key, so it enqueues the worker's
  arq job `write_web_lyrics` (`bayram.runtime.lyric_job`, the bot's `LlmContentWriter` over the
  worker's primary LLM provider, `max_tries=1`, result kept 120 s and deleted on read) on its own
  bytes Redis client and waits `BAYRAM_WEBAPI_LYRIC_WAIT_S`. The job is enqueued with the same
  expiry, so a worker that reaches it after the caller left drops it unrun. Redis refusing the
  enqueue, or no answer in time, is **503** `lyrics_unavailable` with the draft's `version` — the
  per-draft charge was already stored, so it is never an uncharged write. **Deploy order:** the
  worker must run a release that registers `write_web_lyrics` before (or with) the web API;
  against an older worker every write waits the full timeout and answers 503. All worker slots
  busy with renders means a lyric waits in the same queue (WEB_AND_MINI_APP_BUILD_PLAN §10).

## 7.2 Checkout, payments and the library (M1)

`[TREE 2026-11-28]` `bayram.webapi.routers.checkout`, `.payments`, `.orders`;
`bayram.webapi.checkout_rail`:

- **`POST /api/checkout`** (`{"draftId"}` + an `Idempotency-Key` header, 8–40 of
  `[A-Za-z0-9_-]`, else **400** `idempotency_key_invalid`) needs a signed-in account (**401**)
  and a draft of that account with an approved lyric (**409** `draft_incomplete`; one whose song
  started is **409** `already_ordered`). It runs `CheckoutService` on **Rahmat only**, under the
  key `web:{tg}:{draft_id}:{Idempotency-Key}:topup:rhmt`: the same header retried is the same
  intent and the same page, and a NEW header while the draft still has an open (pending or
  awaiting, unexpired) intent for the same song re-answers that open intent. The intent records `channel = web` and the draft
  (`payment_intents.web_draft_id`, revision 0044); the return URL is
  `https://app.bayrambot.uz/o/<ref>`, derived from the intent. No Rahmat credentials (dev only —
  production refuses at boot) is **503** `checkout_unavailable`; the operator pause or the owner's
  Rahmat switch is **503** `checkout_paused`; Rahmat refusing is **502** `checkout_failed`.
- **`GET /api/payments/{ref}`** is the return page's poll: the state, the amount, and once PAID
  the order it renders (`orderId`, `isOrderStarted`). Another account's reference is the same
  **404** as an unknown one.
- **Settlement** is unchanged on the gateway. The worker's `notify_payment_settled` renders a web
  order FIRST (`deliver_to_library`, from the intent's draft — no chat needed), then sends the
  Telegram message best effort; Telegram's "chat not found" for a buyer who never started the
  bot is logged at INFO and stamped, never retried. A web order does not set
  `users.bot_chat_started_at`.
- **`GET /api/orders`** (newest first, `?before=` pages) and **`GET /api/orders/{id}`** list the
  account's paid-for orders with `/m/` links for the song and the lyric card (play, and `?dl=1`
  download), each valid one hour. **`GET /api/orders/{id}/events`** replays the order's Redis
  stream `bayram:progress:{order_id}` as SSE: `id:` is the entry id (`Last-Event-ID` resumes),
  `event: progress` / `event: end`, a `: ping` every 15 s of silence, at most ten minutes per
  response; an order that is already over with nothing left on its stream gets one `end`
  (`source: "order"`) and the response closes.

## 7.3 Share links and the public `/g/` page (M1)

`[TREE 2026-11-29]` `bayram.webapi.routers.share`, `bayram.webapi.share_page`,
`bayram.db.share_links`:

- **`GET|POST|DELETE /api/orders/{id}/share`** — signed in; writes need the `Origin` and CSRF
  token. `POST {showLyrics, senderDisplay}` answers the live link (options updated in place, same
  code) or mints one; only a delivered order with an archived song (**409**
  `share_unavailable`). `DELETE` revokes at once (**204**).
- **`GET /g/<code>`** — the built `share.html`, filled server-side: constant OG tags, the generic
  card `/assets/og/share-card-v1.png`, the CSP nonce, and the page data from the recipient-free
  query only. **`GET|HEAD /g/<code>/audio`**, **`GET /g/<code>/lyrics`** — the archived bytes
  (Range/206, ETag/304). A malformed code is a JSON **404**; any code without a live link —
  revoked, expired, refunded, purged or unknown — is the same HTML **410** page.
- **Limits** — per client IP (so `BAYRAM_WEBAPI_TRUSTED_PROXY_HOPS` matters here too): 60/min and
  600/h on pages, 300/min on their media; **429** with `Retry-After`. Redis down **fails open**
  (`webapi.share.limiter_unavailable` at WARNING): the songs stay reachable.
- Views and plays are counted in `share_link_stats` (a play is a first-byte audio GET). Neither
  the stats nor any log line carries a person.

## 7.4 Routes at a glance

`[TREE 2026-11-30]`. "Host" is the Caddy site that proxies it (§4); `app.` = `app.bayrambot.uz`,
apex = `bayrambot.uz`. **W** = a write: needs our `Origin`, plus `X-CSRF-Token` once signed in.

| Route | Host | Who | What |
| --- | --- | --- | --- |
| `GET /healthz`, `GET /readyz` | loopback only | `bayram-release` | probes (§6) |
| `GET /`, `/yangi`, `/tolov`, `/kirish`, `/o/<ref>`, `/qoshiq/<id>`, `/qoshiqlarim`, `/assets/*` | `app.` (`/assets/*` also apex) | anyone | the SPA shell (nonce-injected) and its hashed bundle |
| `GET /api/catalog` | `app.` | anyone | occasions, genres, voices, languages, the soʻm price, Rahmat, the Turnstile site key |
| `GET /api/auth/session` | `app.` | anyone | who is signed in, the CSRF token |
| `GET /api/auth/telegram/start` | `app.` | anyone | Telegram's hosted login URL, `return_to=<origin>/kirish` |
| `POST /api/auth/telegram` · `POST /api/auth/logout` | `app.` | anyone · signed in | **W** sign in (claims anonymous drafts) · sign out |
| `POST /api/drafts` · `GET\|PATCH /api/drafts/{id}` | `app.` | owner (visitor cookie or session) | **W** the wizard's answers, optimistic `version` |
| `POST /api/drafts/{id}/lyrics` | `app.` | owner | **W** one lyric write: Turnstile (anonymous), limiter, budget, then the worker's `write_web_lyrics` job; **503** on a queue timeout (§7.1) |
| `POST /api/checkout` | `app.` | signed in | **W** `Idempotency-Key`; Rahmat `checkoutUrl` |
| `GET /api/payments/{ref}` | `app.` | signed in, owner | the return page's poll |
| `GET /api/orders` · `GET /api/orders/{id}` | `app.` | signed in, owner | the library, with one-hour `/m/` links |
| `GET /api/orders/{id}/events` | `app.` | signed in, owner | SSE progress (`Last-Event-ID` resumes) |
| `GET\|POST\|DELETE /api/orders/{id}/share` | `app.` | signed in, owner | **W** (POST/DELETE) the share switch |
| `POST /api/auth/miniapp` | `app.` | a Mini App | `{initData}` → a one-hour bearer (§7.5); `Origin` checked when sent |
| `POST /api/orders/{id}/share/prepared` | `app.` | Mini App bearer, owner | **W** `savePreparedInlineMessage` via the worker's `prepare_share_message` job, for `shareMessage` (§7.5) |
| `GET /api/newyear/cards` | `app.` | anyone | the New Year gallery: 26 styles, the switch, today's remaining free cards for a Telegram caller (§7.7) |
| `GET\|HEAD /api/newyear/previews/{file}` | `app.` | anyone | static preview MP4/JPG from the wheel, `immutable` for a year (§7.7) |
| `POST /api/newyear/renders` | `app.` | Telegram identity (session or Mini App bearer) | **W** start a personalised card; limiter, then the daily cap; anonymous → 401 (§7.7) |
| `GET /api/newyear/renders/{id}` | `app.` | owner | status poll, with one-hour `/m/` links once `done` (§7.7) |
| `POST /api/newyear/renders/{id}/send` | `app.` | owner with a Telegram id | **W** the Mini App's "send to my chat" — the worker job delivers (§7.7) |
| `GET /api/namevideo/templates` | `app.` | anyone | the name-video gallery: the host's offer, the switch, today's remaining free videos for a Telegram caller (§7.8) |
| `GET\|HEAD /api/namevideo/previews/{file}` | `app.` | anyone | preview MP4/JPG from `<root>/previews/` (read-only), `immutable` for a year (§7.8) |
| `POST /api/namevideo/renders` | `app.` | Telegram identity (session or Mini App bearer) | **W** start a name video (JSON, optional base64 photo, 9 000 000-byte cap); limiter, then the daily cap; anonymous → 401 (§7.8) |
| `GET /api/namevideo/renders/{id}` | `app.` | owner | status poll, with one-hour `/m/` links once `done` (§7.8) |
| `POST /api/namevideo/renders/{id}/send` | `app.` | owner with a Telegram id | **W** "send to my Telegram chat" — the worker job delivers (§7.8) |
| `GET\|HEAD /m/{exp}/{sig}/{key}` | `app.` | the signed link | song / lyric card / New Year card bytes (§7) |
| `GET /g/<code>` · `GET\|HEAD /g/<code>/audio` · `GET /g/<code>/lyrics` | apex | anyone with the code | the share page and its media (§7.3) |
| `POST /rhmt/callback` | `pay.bayrambot.uz` — **the payme gateway, not this process** | Rahmat | signature-verified settlement (08-payme, §7.2) |

## 7.5 The Mini App: `initData`, the bearer, the chat copy (M2)

`[TREE 2026-11-30]` Built in the tree, not deployed (`WEB_AND_MINI_APP_BUILD_PLAN §11`).

- **Sign-in.** `POST /api/auth/miniapp {"initData": "<Telegram.WebApp.initData>"}` is verified
  under `BAYRAM_WEBAPI_TELEGRAM_WEBAPP_KEY` (§2): Telegram's HMAC, constant time, any repeated
  field refused, `auth_date` at most 24 h old. The answer is `{accessToken, tokenType: "Bearer",
  expiresAt}` — a `web_sessions` row with `channel = miniapp` (revision 0045) that lives one
  hour; no cookie. A blank webapp key answers 503 `miniapp_unconfigured`. `401 login_invalid` =
  forged/malformed, `401 login_expired` = reopen the Mini App.
- **The bearer.** `Authorization: Bearer <token>` on every call. A request carrying it is judged
  by it alone: dead → `401 session_expired` (`WWW-Authenticate: Bearer`), never anonymous. No
  CSRF token; `Origin` refused when foreign, accepted when absent. A cookie token is not a
  bearer and a bearer is not a cookie. Sign-out and `/forget` revoke it like a web session.
  **SSE:** `EventSource` cannot send a header, so the Mini App reads
  `/api/orders/{id}/events` with `fetch` streaming.
- **No bot chat is recorded.** The users row is written `is_bot_chat=False`:
  `users.bot_chat_started_at` stays NULL until the bot itself sees the customer, so a Mini
  App-only account is in no broadcast.
- **Sale channel.** A bearer's checkout records `channel = miniapp` on the intent (and so the
  order); Rahmat returns the payer to `https://t.me/bayram_uzbot/app?startapp=o_<ref>` — the
  Mini App must be registered in BotFather with the short name `app`.
- **The order also arrives in the chat.** After a Mini App library render is delivered, the
  worker queues `send_library_kit_to_chat` (job id `kitchat:<order_id>`, `max_tries=1`), which
  sends the kit into the bot chat only when `bot_chat_started_at` is set and the bot is not
  blocked. At most one copy per order: before sending it takes the Redis claim
  `kitchat:sent:<order_id>` (`SET NX`, 180 days, never released), because arq's job-id dedupe
  lasts only the `keep_result` hour. Log `worker.chat_copy.done` with `reason` (`sent`,
  `no_bot_chat`, `already_sent`, `claim_failed`, `send_failed`, …). It never touches the order, its settlement or the library.
- **`shareMessage`.** `POST /api/orders/{id}/share/prepared {language?}` needs a Mini App
  bearer (`403 miniapp_required` otherwise) and a live share link (`409` with
  `reason: no_share_link`); this process holds no bot token, so it enqueues the worker's
  `prepare_share_message` and waits up to 10 s (`503 share_unavailable` on a timeout). The
  prepared message is the share page's eyebrow and its `/g/` link — it names nobody.
- **Deploy order:** both new jobs are worker jobs; release the worker with (or before) this
  process, as for `write_web_lyrics`.
- **The SPA side** (`WEB_AND_MINI_APP_BUILD_PLAN §11` "M2 frontend"). The page loads
  `https://telegram.org/js/telegram-web-app.js` only for a Mini App launch (the URL carries
  `#tgWebAppData=…`); the CSP allows exactly that origin in `script-src` and lets
  `web.telegram.org` (and `webk.`/`webz.`) and `t.me` frame the app. The bearer lives in
  memory only and is renewed by re-posting `initData`; the progress stream is read with
  `fetch`. Rahmat opens with `openLink` and the app moves to `/o/<ref>`, which polls and
  re-checks when the customer comes back. `startapp`: `o_<ref>` → the order page, `new_<occasion>`
  → the wizard, `ref_<code>` is kept in the tab only (nothing records it yet).

## 7.6 The bot's menu button "Qoʻshiq yaratish" (M2)

`[TREE 2026-11-30]` Built in the tree, **off**, not deployed; none of the BotFather steps below
has been performed (`WEB_AND_MINI_APP_BUILD_PLAN §11`).

This is a **bot** setting, not a web API one: it goes in the bot's env file
(`/etc/bayram/bayram.env`, read by `bayram-bot`), never in `webapi.env`.

| Variable | Default | Meaning |
| --- | --- | --- |
| `BAYRAM_MINIAPP_URL` | empty | The Mini App's `https://` address, e.g. `https://app.bayrambot.uz/`. **Empty = the bot makes no `setChatMenuButton` call at all** — the live bot behaves exactly as before. Anything but an absolute `https://` URL is refused at start (`Settings` validation). |

**What it does when set** (`bayram.bot.miniapp_menu`):

- **At start**, after the command menu is published, the bot sets the **default** menu button
  to a `web_app` button opening `BAYRAM_MINIAPP_URL`, labelled in
  `BAYRAM_DEFAULT_UI_LANGUAGE` (`uz_latn` → "Qoʻshiq yaratish"). Log `mini app menu button published`, or
  `could not publish the mini app menu button` (ERROR, swallowed — the bot still polls).
- **On a language tap** (onboarding's first question and Settings → language), the bot sets
  **that chat's** button in the chosen language: "Qoʻshiq yaratish" / "Қўшиқ яратиш" / "Создать песню" / "Create a song"
  (catalogue key `miniapp.menu_button`). Telegram's menu button has no `language_code` (unlike
  `setMyCommands`), so a per-chat button is the only way to localise it. A customer who picks
  the **default** language (`BAYRAM_DEFAULT_UI_LANGUAGE`) gets no override: the chat is reset
  to `{"type":"default"}`, which inherits the bot-wide button and clears any override an
  earlier tap wrote. So only chats reading another language carry a per-chat button. A refusal
  is a WARNING and the tap still completes.
- **`/start` is untouched.** No `startapp`/`ref` payload reaches the bot: a Mini App opened from
  the menu button or from `t.me/bayram_uzbot/app?startapp=…` receives the parameter inside the
  Mini App as `start_param` (§7.5, "The SPA side"); the bot gets no update for it.
- **What the customer sees change:** the chat's left-hand "Menu" button now opens the Mini App
  instead of the command list. The commands still appear when the customer types `/`.

**BotFather setup — do this before setting the variable (NOT performed):**

1. `/mybots` → the production bot → **Bot Settings → Configure Mini App → Enable Mini App**, URL
   `https://app.bayrambot.uz/` (the address the SPA is served at, §4). This is the bot's *main*
   Mini App.
2. `/newapp` → the production bot → title "Bayram", a short description, a 640×360 photo, **short
   name `app`**, URL `https://app.bayrambot.uz/`. The short name is load-bearing: the Rahmat
   return URL for a Mini App purchase is `https://t.me/bayram_uzbot/app?startapp=o_<ref>` (§7.5).
   Check the link opens the Mini App on a phone before going on.
3. **Do not** set a menu button in BotFather (*Bot Settings → Menu Button*): the bot overwrites
   the default one at every start, and two sources for one button is how it drifts.
4. Put `BAYRAM_MINIAPP_URL=https://app.bayrambot.uz/` in the bot's env file and restart
   `bayram-bot`. Check the start log for `mini app menu button published`, then open the chat on
   a phone: the button reads "Qoʻshiq yaratish" and opens the Mini App signed in (§7.5). Change the language
   in Settings and check the label follows.

Steps 1–2 need the web API, the tunnel routes and the SPA live first (§9) — a menu button that
opens a dead page is worse than none.

**Turning it off.** Empty the variable and restart: the bot stops making the calls, **but
Telegram keeps the buttons already set** — the default one and every per-chat one written by a
language tap. Reset the default by hand (the bot's token stays on the host, never in a shell
history you share):

```bash
curl -s "https://api.telegram.org/bot$TOKEN/setChatMenuButton" \
  -H 'content-type: application/json' -d '{"menu_button":{"type":"default"}}'
```

Per-chat buttons outrank the default and are **not** reset by that call; there is no bulk
reset, so a chat that picked its language while the button was on keeps opening the Mini App
until it is overwritten per `chat_id`. Keep the web API serving the SPA (even signed-out) for as
long as those buttons exist. The kill switch of §9 therefore leaves those chats with a button
that opens an error page — prefer leaving the SPA up.

**Changing the address has the same problem.** A new `BAYRAM_MINIAPP_URL` plus a restart
republishes only the **default** button. Every per-chat button (a ru / en / uz_cyrl chat that
tapped a language while the button was on) still carries the **old** `web_app` URL until that
customer taps a language again. Before moving the Mini App to another host, keep the old
address serving — at least as a redirect to the new one — for as long as those chats exist.

## 7.7 New Year 2027 cards

`[TREE 2026-12-09]` Built in the tree, **off by default** (`BAYRAM_NEWYEAR_CARDS_ENABLED=false`),
not deployed. `bayram.webapi.routers.newyear`, NEW_YEAR_CARDS_SPEC §5. The web API only admits
and reads cards; the worker renders them (`render_newyear_card`, enqueued on the bytes ArqRedis)
and this process never imports the renderer, PIL or numpy (`test_import_boundary.py`).

- **Wiring.** `WebApiContainer.newyear` holds the card repo, the per-account daily budget, the
  denylist moderator and the queue, plus the policy resolved from the mirrored variables (§2.1)
  with the host check assumed good — the worker re-checks the switch and its libx264 probe on
  every job. If building them fails, the boot goes on (`webapi.boot.newyear_unwired`, ERROR) and
  every `/api/newyear/*` route answers **503 `card_unavailable`**; songs are untouched.
- **Gallery** `GET /api/newyear/cards` — always 200 while wired, `no-store`. `enabled: false`
  when the switch is off (the SPA shows its "unavailable" copy). `remainingToday` is `null` for
  an anonymous caller (`signInRequired: true`) and when the budget cannot be read
  (`webapi.newyear.peek_failed`).
- **Previews** `GET|HEAD /api/newyear/previews/s01-v1.mp4` — only a file named in the wheel's
  `PREVIEWS.json`, everything else 404; `Cache-Control: public, max-age=31536000, immutable`
  (stamped by `PreviewCacheHeaders` outside the security headers), the manifest sha256 as ETag,
  Range supported. No limiter; Cloudflare may cache them. A new preview set ships under a new
  `-v{N}` name, never over the old one. `webapi.newyear.previews_unreadable` at the first request
  means the manifest is missing from the installed wheel.
- **Render** `POST /api/newyear/renders {styleId, recipientName, senderName?, locale?}` — a
  Telegram identity is required (anonymous → **401 `auth_required`**, no visitor cookie).
  Limiter first, refusing closed on a Redis fault (503 `limiter_unavailable`): 3/min per account,
  10/min and 30/day per IP. Then the shared `request_card`. Answers: **202** `{id, status,
  cached, statusPath}`; 422 `validation_failed` (`styleId`) / `card_name_refused` (`field`,
  `reason`); 429 `card_daily_limit` (`limit`, `resetsAt`, `Retry-After`); 409 `card_busy`
  (`details.id` — the card still rendering); 503 `card_queue_full` (`Retry-After: 60`); 503
  `card_unavailable` (off, priced, store or queue fault). The website has no server-side UI
  language per caller, so the request's `locale` (default `uz_latn`) is also the row's UI
  language.
- **Status** `GET /api/newyear/renders/{id}` — owner only; another owner's, an unknown or a
  malformed id are all **404**. `media` (play and `?dl=1` links, one hour each) only when
  `done`; `failure` only when `failed`; `delivery.error` is the last "send to chat" outcome
  (`blocked`/`chat_not_found` → the customer must open the bot and press Start).
- **Send to chat** `POST /api/newyear/renders/{id}/send` — owner, `done` only (409 `card_busy`
  while rendering), once per card per 30 s (429, `Retry-After: 30`) and 5 per 10 min per account.
  202 means queued, not delivered.
- **CSP.** `media-src` gains exactly `{BAYRAM_WEBAPI_PUBLIC_ORIGIN}/api/newyear/previews/`;
  personalised cards play from `/m/`, already allowed. Posters are `<img>` under `img-src 'self'`.
- **Logs never carry a name**: `webapi.newyear.requested` has `card_id`, `style_id`, `channel`,
  `cached` only.

**Turning cards on** (after the release that carries them, and after the libx264 check of
04-release): set `BAYRAM_NEWYEAR_CARDS_ENABLED=true` in the bot's env file **and**
`webapi.env`, restart `bayram-bot`, `bayram-worker` and `bayram-webapi`, then
`curl -s https://app.bayrambot.uz/api/newyear/cards | jq .enabled` → `true`. **Off:** the same
variable `false` in both, restart; already-made cards stay playable until their retention ends.

## 7.8 New Year name videos

`[TREE 2026-12-09]` Built in the tree, **off by default** (`BAYRAM_NAMEVIDEO_ENABLED=false`), not
deployed. `bayram.webapi.routers.namevideo`, NEW_YEAR_NAME_VIDEO_SPEC §5. As for cards, this
process only admits and reads videos; the worker renders them (`render_name_video`, on the bytes
ArqRedis). It never imports the engine (`bayram.newyear`), OpenCV, PIL, the CTA band drawing or
the render child (`test_import_boundary.py`).

- **Wiring.** `WebApiContainer.namevideo` holds the SQL repo and daily budget, the cards'
  denylist moderator, the queue, an `OfferReader` over `BAYRAM_NAMEVIDEO_ROOT` and the policy
  (host check assumed good; the worker re-checks). A build failure is
  `webapi.boot.namevideo_unwired` (ERROR) and every `/api/namevideo/*` route answers **503
  `video_unavailable`**.
- **The asset root, read-only.** The web API reads `<root>/previews/PREVIEWS.json` and the
  preview files, and `stat`s `<root>/plates/` and `<root>/masters/` to decide what is offered
  (re-read at most once a minute, so an rsynced template appears without a restart). It never
  writes there. `BAYRAM_NAMEVIDEO_ROOT` must be set **absolute** in `webapi.env`
  (`/srv/bayram/var/newyear`): this unit's working directory is not the bot's. `ProtectSystem=strict`
  leaves `/srv/bayram/var` readable; no `ReadWritePaths` change is needed.
- **Gallery** `GET /api/namevideo/templates` — 200 while wired, `no-store`. `enabled` is the
  switch **and** a non-empty offer; with `enabled: false` the `templates` list is empty (off means
  invisible). `remainingToday` is `null` for an anonymous caller (`signInRequired: true`) or when
  the budget cannot be read (`webapi.namevideo.peek_failed`). `limits` carries the name and
  photo bounds the form enforces client-side.
- **Previews** `GET|HEAD /api/namevideo/previews/<id>-<version>-<lang>-<sha8>.(mp4|jpg)` — only a
  file the current manifest names for an **offered** template language; anything else 404
  (traversal is impossible: the name is matched against the manifest before a path is built).
  `Cache-Control: public, max-age=31536000, immutable` (`NameVideoPreviewCacheHeaders`), the
  manifest sha256 as ETag, Range supported, no limiter. A regenerated preview gets a new name.
- **Render** `POST /api/namevideo/renders {templateId, lang?, recipientName, photo?: {mime,
  data(base64)}, locale?}` — JSON only (`python-multipart` is deliberately absent). The body is
  read by hand: a `Content-Length` over **9 000 000** (or a chunked body with no length) is
  **413 `payload_too_large`** before a byte is read, and the running count caps a lying length.
  Telegram identity required (anonymous → 401). Name typos and undecodable base64 are answered
  422 **before** the limiter (3/min per account, 10/min and 30/day per IP, refusing closed on a
  Redis fault), then the shared `request_video`. Answers: **202** `{id, status, cached,
  statusPath}`; 422 `validation_failed` (`details.field` `templateId`/`lang`), 422
  `video_name_refused` / `video_photo_refused` (`details.reason`); 429 `video_daily_limit`
  (`limit`, `resetsAt`, `Retry-After`); 409 `video_busy` (`details.id`); 503 `video_queue_full`
  (`Retry-After: 60`); 503 `video_unavailable` (off, priced, not offered here, store or queue
  fault). `locale` (optional, default `uz_latn`) is the row's UI language and picks the default
  video language when `lang` is absent.
- **Status** `GET /api/namevideo/renders/{id}` — owner only, everything else 404. `media` (video
  and poster, play + `?dl=1` links for one hour, `durationS`, `width`, `height`) only when
  `done`; `failure` is `{code, reason}` only when `failed`; `delivery.error` is the last "send to
  chat" outcome.
- **Send to chat** `POST /api/namevideo/renders/{id}/send` — owner, `done` only (409
  `video_busy` while rendering), once per video per 30 s (429, `Retry-After: 30`) and 5 per
  10 min per account. 202 means queued, not delivered.
- **Catalog.** `GET /api/catalog` carries `features: {newyearCards, nameVideos}`; the SPA shows a
  seasonal header link, landing section or Mini App tile only when its flag is true
  (NEW_YEAR_NAME_VIDEO_SPEC §2.13).
- **CSP.** `media-src` gains exactly `{BAYRAM_WEBAPI_PUBLIC_ORIGIN}/api/namevideo/previews/`;
  personalised videos play from `/m/`. Posters are `<img>` under `img-src 'self'`.
- **Logs never carry** the name, the photo, its size or any base64: `webapi.namevideo.requested`
  has `video_id`, `template_id`, `lang`, `channel`, `cached`, `has_photo` only; a validation
  failure reports field locations only.

**Turning name videos on** is the 04-release §3.2 procedure: assets rsynced, preflight clean,
then `BAYRAM_NAMEVIDEO_ENABLED=true` (and the same `BAYRAM_NAMEVIDEO_ROOT`) in the bot's env file
**and** `webapi.env`, restart `bayram-bot`, `bayram-worker`, `bayram-webapi`, and
`curl -s https://app.bayrambot.uz/api/namevideo/templates | jq '.enabled, (.templates|length)'`
→ `true` and the number of offered templates.

## 8. Troubleshooting

| Symptom | Look at |
| --- | --- |
| unit restarts in a loop | `journalctl -u bayram-webapi` — a `ConfigError` names the variable (§3) |
| every web write is 403 `origin_refused` | `BAYRAM_WEBAPI_PUBLIC_ORIGIN` must be exactly the address bar's origin (§7.1) |
| lyric writes answer 503 | `details.reason`: `lyrics_unavailable` (the worker's `write_web_lyrics` did not answer in `BAYRAM_WEBAPI_LYRIC_WAIT_S` — worker down, on an older release, or every slot rendering), `turnstile_unavailable`, `limiter_unavailable` (Redis) — §7.1 |
| `webapi.boot.foreign_env_present` WARNING (dev) / refusal (prod) | the variable is in the environment or `webapi.env`; remove it |
| `/m/` links 404 right after a restart on a dev box | no media key configured → an ephemeral key per boot (`webapi.boot.ephemeral_media_key`) |
| `/m/` 404 with `webapi.media.object_missing` | the row exists, the archive file does not (swept or never archived) |
| every `/api/newyear/*` answers 503 `card_unavailable` | `webapi.boot.newyear_unwired` at boot: the card ports failed to build (§7.7) |
| `POST /api/newyear/renders` answers 503 `card_unavailable` but the gallery loads | the switch is off or a price is set in `webapi.env` (`GET /api/newyear/cards` → `enabled: false`), or the card store / queue failed (§7.7) |
| the gallery is on but every card ends `failed` | the worker's side: the switch off in the bot's file, the libx264 probe failed, or a render timeout — the worker log, not this one (§7.7) |
| every `/api/namevideo/*` answers 503 `video_unavailable` | `webapi.boot.namevideo_unwired` at boot: the ports failed to build (§7.8) |
| `GET /api/namevideo/templates` → `enabled: false` with the switch on | the offer is empty on this unit: `BAYRAM_NAMEVIDEO_ROOT` unset or relative in `webapi.env`, or `PREVIEWS.json` / a master missing under it — `namevideo.offer.unreadable` WARNING, or run the worker's preflight (§7.8) |
| name-video upload answers 413 `payload_too_large` | the body was over 9 000 000 bytes: the client must downscale the photo first (NEW_YEAR_NAME_VIDEO_SPEC §6.4) |
| New Year previews 404 | `webapi.newyear.previews_unreadable` — `PREVIEWS.json` missing from the installed wheel (§7.7) |
| Mini App blank inside Telegram Web | check the response's `frame-ancestors`; a proxy that rewrites or strips CSP, or adds `X-Frame-Options`, breaks it |
| Mini App opens as the website (signed out, web landing, no MainButton) | `telegram-web-app.js` did not load within 5 s: the CSP must carry `https://telegram.org` in `script-src`; check the browser console for a CSP report or a blocked request to `telegram.org` |
| `webapi.boot.bundle_missing` | no SPA built into the wheel yet — expected in M0 |
| checkout answers 503 `checkout_unavailable` with `reason: no_rail` | no Rahmat credentials resolved (`webapi.boot.rhmt_unset` at boot) — `.env.rhmt` not readable by this unit (§7.2) |
| Mini App calls all `401 session_expired` | the bearer outlived its hour — the SPA must re-post `initData`; if that is `login_expired`, the Mini App was open > 24 h (§7.5) |
| a chat's menu button opens an old Mini App address after `BAYRAM_MINIAPP_URL` changed | a per-chat button from an earlier language tap — only the default one is republished at start; keep the old address redirecting (§7.6) |
| the chat's menu button is not "Qoʻshiq yaratish" after a restart | `BAYRAM_MINIAPP_URL` empty or not in the bot's env file; else the bot's start log `could not publish the mini app menu button` (§7.6) |
| a Mini App order is in the library but not in the chat | `worker.chat_copy.done` `reason`: `no_bot_chat` is the designed answer for an account that never pressed Start (§7.5) |
| a web buyer paid and no song started | the worker's `the settled payment's render was considered` line: `no_storage` = the intent names no draft (purged, or opened before 0044); `draft_moved` = the draft was edited after paying (§7.2) |

## 9. Go-live — the website and the Mini App (none of it done)

`[TREE 2026-11-30]` **The single checklist for both surfaces.** It replaces the M1-only list
that stood here; `WEB_AND_MINI_APP_BUILD_PLAN §10` and §12 point at it. Every item is **open**:
nothing was deployed, no host file was touched, no dashboard or BotFather setting was changed.
Do them in this order — each one needs the ones above it.

**A. Code that must be on the host (one release carries all of it).**

1. **Worker and web API on the same release, or the worker first.** The web API enqueues three
   worker jobs by name — `write_web_lyrics` (§7.1), `send_library_kit_to_chat` and
   `prepare_share_message` (§7.5) — and the gateway/worker settlement path renders a web or Mini
   App order through `deliver_to_library`. Against an older worker every lyric write waits the
   full `BAYRAM_WEBAPI_LYRIC_WAIT_S` and answers 503, and `shareMessage` answers 503.
2. **Migrations through the branch head `0045`** (0040–0045, chained from production's 0030:
   Rahmat invoices, sale channels and `users.bot_chat_started_at`, share links, web drafts and
   sessions, the intent's draft, the session's `channel`). `bayram-release` migrates and asserts
   the manifest's `migrations.head`; the run must end on `0045`.

**B. The web API's host install.**

3. **`/etc/bayram/webapi.env`** — §5. Every secret of §2: the session and media keys (two
   different values), the two Telegram keys **derived** with `python -m
   bayram.webapi.derive_keys` from the production bot's token (the webapp key is what verifies
   the Mini App's `initData`; a key derived from any other token makes every Mini App sign-in
   401 `login_invalid`), and the Turnstile secret (item 7). The mirrored `DomainSettings` of
   §2.1, then the drift check. `BAYRAM_WEBAPI_ENABLED=true`,
   `BAYRAM_WEBAPI_PUBLIC_ORIGIN=https://app.bayrambot.uz`,
   `BAYRAM_WEBAPI_SHARE_ORIGIN=https://bayrambot.uz`, `BAYRAM_WEBAPI_TRUSTED_PROXY_HOPS=2`,
   `BAYRAM_WEBAPI_TELEGRAM_BOT_USERNAME`, a probe token. Settle the `.env.rhmt` sandbox question
   of §3 first.
4. **The unit** — copy, `daemon-reload`, enable; reinstall `sudoers.d/bayram-deploy` and pass
   `visudo -cf` (§5). Expect `webapi.boot.ok` with `environment: prod` and `/readyz` with the
   probe token answering `database: true, redis: true`.

**C. Ingress.**

5. **Caddy** — append `app.bayrambot.uz.caddy` and `bayrambot.uz.caddy` (the apex block with
   `/assets/*`), `caddy validate`, reload (§4).
6. **Cloudflare Tunnel routes** — `app.bayrambot.uz` and `bayrambot.uz` to
   `http://127.0.0.1:80`, dashboard only, after checking the apex's existing DNS records (§4).
   Then §4's three `curl`s, and check the CSP's `frame-ancestors` lists `web.telegram.org`
   (and `webk.`/`webz.`) and `t.me` on `https://app.bayrambot.uz/`.

**D. Vendor and Telegram settings.**

7. **Turnstile keys** — a production widget for `app.bayrambot.uz` (Managed); site key in
   `BAYRAM_WEBAPI_TURNSTILE_SITE_KEY`, secret in `BAYRAM_WEBAPI_TURNSTILE_SECRET` (a test secret
   is refused at boot, §3); restart; check the widget renders under the CSP on a phone (only
   guests see it — a Mini App caller is signed in and never does).
8. **BotFather `/setdomain`** → `app.bayrambot.uz`, for the website's Login Widget; then one real
   `oauth.telegram.org` → `/kirish#tgAuthResult` round trip.
9. **BotFather Mini App** (§7.6 steps 1–3): enable the bot's main Mini App at
   `https://app.bayrambot.uz/`, and `/newapp` with the **short name `app`** — the Mini App's
   Rahmat return URL `https://t.me/bayram_uzbot/app?startapp=o_<ref>` is written into the code
   with that bot username and that short name (`app.checkout.return_urls`), so either one
   differing sends every paying Mini App customer to a dead link. Do **not** set a menu button
   in BotFather. Open `t.me/bayram_uzbot/app` on a phone: the app must open signed in (no Login
   Widget, a MainButton at the bottom).

**E. Release and switch on.**

10. **Release** the wheel carrying the built SPA with `bayram-release deploy` (04-release); the
    unit's restart, import, readiness and bundle beats must pass.
11. **The menu-button flag** — only after item 9 and a working item 10: put
    `BAYRAM_MINIAPP_URL=https://app.bayrambot.uz/` in the **bot's** env file and restart
    `bayram-bot` (§7.6 step 4). Check `mini app menu button published`, the button reads "Qoʻshiq yaratish"
    and opens the app; change the language in Settings and check the label follows. Read §7.6
    "Turning it off" before switching it on: per-chat buttons cannot be bulk-reset.

**F. Smoke test — with the owner's explicit yes for each real payment it costs.**

12. **Website**: sign in, pay the real soʻm price on Rahmat, watch `/o/<ref>` turn paid, the
    song render and play, a share link open in a private window with no name on it.
13. **Mini App**: from the menu button (or `t.me/bayram_uzbot/app`), make a song, pay on Rahmat,
    and check Rahmat returns **into the Mini App** on the order page; the progress screen ends
    "ready"; the song is in the library **and** arrives in the bot chat (worker log
    `worker.chat_copy.done reason=sent`); "Send" opens Telegram's chat picker with the prepared
    message (worker log `a share message was prepared`) and the recipient's chat shows a link
    to `bayrambot.uz/g/…` naming nobody.
14. **Refund both by hand** from the Rahmat cabinet and correct the credits by hand — there is
    no automatic delivered-order refund — and revoke each share link from the share sheet
    (FR-104, revoke-on-refund, is open).

**Kill switch**: `BAYRAM_WEBAPI_ENABLED=false` and a restart makes the unit refuse to boot;
removing the two tunnel routes takes the website and the Mini App off the internet without
touching the bot, the gateway or the worker. If item 11 was done, empty `BAYRAM_MINIAPP_URL` too
and reset the default menu button (§7.6 "Turning it off") — but chats with a per-chat button keep
opening the app's address, so prefer leaving the SPA served over removing the routes.
