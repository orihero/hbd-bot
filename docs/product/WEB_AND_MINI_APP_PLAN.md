---
title: Bayram on the web and as a Telegram Mini App — options and recommendation
date: 2026-11-26
status: research / proposal (no code changed)
suggested home: docs/product/WEB_AND_MINI_APP_PLAN.md (spec companion: docs/product/WEB_AND_MINI_APP_MOCKUP_SPEC.md; HTML mockups, when built, go in docs/mockups/)
---

# Bayram on the web and as a Telegram Mini App — options and recommendation

## 0. Owner decisions, 2026-11-26 — these override the rest of this document

| # | Question (§9) | Decision |
|---|---|---|
| 1 | Mini App payment rail | **Rahmat (rhmt.uz) only**, on both the Mini App and the web. Payme and checkout.uz are not offered on the new surfaces. |
| 2 | Stars price | **No Stars. Prices in soʻm only** — 15 000 soʻm a song. |
| 3 | Add Stars to the chat bot | **No.** |
| 4 | Web identity in M1 | **Yes** — Telegram sign-in (OIDC) at the payment step; no guest checkout. |

Consequences for the text below:
- The Mini App opens Rahmat's hosted page (`app.rhmt.uz/{uuid}`) with `openLink`, then polls `/payments/{ref}` on return. The XTR rail, `openInvoice`, `/paysupport`-for-Stars and `refundStarPayment` work in M2 is **dropped**.
- §3.1's Stars recommendation is **not taken**: the owner knowingly accepts the §6.2 risk for the Mini App, as D11 did for the chat bot. Worth a `DECISIONS.md` entry with a fallback (e.g. switch the Mini App to Stars if Telegram warns the bot or hides it from store clients).
- Rahmat needs a **per-intent return URL** (`PurchaseRequest.return_url`) for both the web (`/o/<ref>`) and the Mini App (`t.me/bayram_uzbot/app?startapp=o_<ref>`); today it is one process-wide setting.
- Brand: the mockups now follow the **@bayram_uzbot robot logo** (`brand/Logo-Bot.png`) — navy night, sky-blue glow ring, gold, the robot mascot — not the old magenta level-meter identity described in the spec's §0.

## 1. Executive summary

- **Build one front-end codebase that ships as two products:** a public website (`app.bayrambot.uz`) and a Telegram Mini App. A thin platform adapter switches on `window.Telegram.WebApp.initData`. The front end talks to a new, fifth backend process (`bayram.webapi`) that reuses the Telegram-free pipeline (`pipeline/orchestrator.py`, `generate_kit`) and the existing payment rails.
- **Payment rules decide the shape.** Telegram Bot Developer Terms §6.2 and the Stars docs require that digital goods sold *inside* a bot or Mini App are paid **only in Telegram Stars (XTR)**. A personalised AI song is a digital good. Since 2026-11-17 there are press reports that Telegram has warned developers this explicitly covers "access to third-party AI models". So the **Mini App checkout should be Stars via `openInvoice`**. **Payme and checkout.uz (Click, Payme, Uzcard/Humo…) belong on the standalone website.** The repo already says the same thing (DECISIONS.md D9, D11, day-plan item 22, rejected item 23).
- **Ship the web flow first (M1), then the Mini App (M2).** The web is where Instagram traffic lands. Instagram is the dominant social network in Uzbekistan (about 14.1M ad reach) and sends about two-thirds of social clicks to outside sites. The web also reuses rails that are already contracted, and it raises no new Telegram-policy question. The Mini App then costs mostly the Stars rail plus the platform adapter.
- **The missing growth loop is a public song page.** Today the only way a song spreads is someone forwarding the audio. SCOPE_OF_WORK FR-59/60/61/104 already specify an opt-in, revocable `/g/<short_code>` page with the recipient's name kept out of the link preview and a "Make one like this" referral CTA. None of it is built. Build it in M1, because it is what makes both new surfaces worth having.
- **Three things need an owner decision before mockups are final:**
  1. Stars-only in the Mini App, or knowingly accept the §6.2 risk again as D11 did.
  2. The Stars price for a 15 000 soʻm song.
  3. Whether a web buyer must sign in with Telegram at checkout (no schema change), or may buy as a guest (needs a new identity table, because `orders.telegram_user_id` is NOT NULL).

  Separately, the **existing chat bot's Payme/checkout.uz paywall is itself exposed** under the same rule. This is a live business risk, apart from the new surfaces.

## 2. What exists today

### 2.1 The customer journey (bot, branch `cover`)

**Shipped scope**
- 4 languages: uz_latn, uz_cyrl, ru, en. `es`/`pt` files exist on disk but are not wired into `Language` or `CATALOGUES`.
- Onboarding is a language choice only. The phone wall is gone from the live path.

**Writer path** (`WIZARD_ORDER`, `bot/states.py:141`)
1. Occasion: 9 occasions plus "✍️ Oʻz matnim" and "✨ Boshqa sabab".
2. Genre: 10 genres.
3. Voice: female, male, duet or any.
4. Name: up to 40 characters and 4 words. The spelling is how the name is sung.
5. Note: up to 600 characters, optional.
6. Song language.
7. Lyrics are written (the LLM call). The user then sees the preview and can keep it, rewrite it, or paste their own.
8. Confirm. Because the free allowance is 0, this step is always the **paywall**:

   > 🔒 Soʻzlar sizniki. Pul yozib olishga toʻlanadi. — 💳 Bitta qoʻshiq — 15 000 soʻm

**Other paths**
- Own-lyrics: Occasion → Lyrics → Genre → Voice → Language → Confirm.

**After payment**
- Payment opens an outside page: Payme (12 h link), Rahmat (12 h), or checkout.uz (1 h link, 12 h intent).
- When the money lands, the worker starts the render (D17).
- Progress is a single 10-block ▰▱ bar edited in place, with real stage headlines.
- Delivery is two messages: a 1080-px lyric-card PNG, then the audio with a watermark caption. The post-delivery buttons are: 🎂 Yana bittasi · ✏️ Oʻzgartirish · ⚠️ Nimadir notoʻgʻri · 🏠.
- ✏️ Oʻzgartirish rebuilds the draft and goes back through Confirm and the paywall, so it is a new paid render.
- A separate tester-only "🔁 Qoʻshiqni oʻzgartirish" flow re-sings changed lines of an uploaded song. It is free and allowlisted.

**Limits and catalogue**
- 5 lyric writes per draft, 20 per day.
- One render in flight per account.
- The 49 000 soʻm / 12 songs / 30 days plan is priced but has not been sold since 2026-09-14.

### 2.2 What a web or Mini App client reuses, and what it lacks

| Area | Reusable as-is | Gap for web/Mini App |
|---|---|---|
| Pipeline | `KitPipeline` / `generate_kit` (Brief in, Kit out; no aiogram) | A new job, `generate_and_publish(order_id)`, that skips `deliver_kit` |
| Progress | `ProgressSink` protocol, `STAGE_ORDER`, `ProgressEvent` | An SSE / Redis pub-sub sink in place of `TelegramProgressSink` |
| Lyrics | `deps.content.write_lyrics(brief)`, `lyric_budget` | A Redis limiter that **fails closed**, keyed per account, device and IP (today's `ratelimit` is in-process and fails open) |
| Name | `resolve_typed_name` (pure) | Expose it as an API |
| Draft | `WizardDraft`, `order_id_for` (UUID5 idempotency) | A store not tied to the FSM (today it is aiogram FSM in Redis, keyed by chat) |
| Payments | `CheckoutProvider.charge` → `checkout_url`; server-to-server settlement; D28 poller | A **per-intent return URL**. Today each rail has one fixed setting per process (checkout.uz and Rahmat default to `t.me/<bot>`; Payme's is empty, so `c=` is omitted). Settle notification and auto-render become rail-agnostic events. A new XTR rail for the Mini App. |
| Audio | `LocalFileStorage.size()/open_range()`; the admin 206/Range route | A customer route that checks ownership, plus short-lived HMAC-signed URLs (`signed_url` returns `file://` today) |
| Identity | `users.telegram_user_id` (unique) | Mini App: none (initData gives the same id). Web guest: a new table, because `orders`, `credit_accounts` and `song_edits` require a Telegram id |
| Ingress | Cloudflare Tunnel → Caddy (`http://host {}` blocks) | A new hostname, `app.bayrambot.uz`, and an allow-list for link-preview bots |
| Front-end stack | admin-dashboard toolchain: React 18.3.1, Vite 6, Tailwind 3.4, TanStack Query 5, zustand, zod; the never-throw `api/client.ts` | A new sibling package, `webapp/`. Reuse none of the admin UI components. Export the bot's locale catalogue to JSON. |

**Chat workarounds the app removes:**
- the one-live-screen cleanup;
- edit-in-place quirks;
- the reply-keyboard menu used as navigation;
- 64-byte callback payloads;
- the text progress bar;
- free text with type guards;
- the 3000-character preview cut;
- payment as a link out plus `/start paid`.

**Things the app must keep:**
- double-tap protection: an explicit `Idempotency-Key` header plus a unique DB constraint;
- the inbound gate;
- the `/forget` carve-outs;
- a chat-log equivalent, as an event log.

## 3. Platform constraints

### 3.1 Payments inside Telegram (verified)

**What the rules say**
- **Bot Developer Terms §6.2** ([source](https://telegram.org/tos/bot-developers#6-2-digital-goods-and-services)): digital goods and services "must be executed exclusively through the exchange of Telegram Stars". If a TPA (bot or Mini App) uses alternative payment systems, Telegram "may have to make your TPA inaccessible from store versions of Telegram or terminate it from Bot Platform."
- **§6.2.1:**
  - every TPA "must be able to respond to the command `/paysupport`";
  - refunds return the Stars, and the developer is responsible for them;
  - penalties go up to "permanent removal of your TPA from Bot Platform or from store versions of Telegram".
- **§10:** a temporary or permanent ban, with no compensation.
- **Stars docs** ([source](https://core.telegram.org/bots/payments-stars)): a bot or Mini App "must use Telegram Stars for the sale of digital goods and services inside Telegram apps … regardless of any other web portals", and "Telegram cannot display your bot or mini-app to mobile users if you attempt to sell digital goods and services via other currencies or through third-party payment providers." Third-party providers are allowed **only for physical goods or services**.

**Enforcement**
- Press reports dated 2026-11-17 ([Meduza](https://meduza.io/en/news/2026/11/18/telegram-to-bar-in-app-card-payments-for-digital-services-exempting-vpn-bots-in-authoritarian-countries), [WiseVoter](https://wisevoter.com/world/2026/11/17/telegram-stars-required-bot-payments)) say Telegram told developers that card payments for digital services, including "access to third-party AI models" and credits, will be accepted only in Stars. No effective date was given and no primary Telegram document was found. A VPN-bot exemption is mentioned, but it comes from Durov's comment and covers only VPN bots in authoritarian countries.
- The Combot precedent ([Apple forum 755947](https://developer.apple.com/forums/thread/755947)) is the developer's own account, not a primary statement. Combot took payment through Stripe **on its own website** and was still threatened, because the bot sent users there.

**Allowed vs not allowed, for Bayram**

| Surface | Payme / Click / checkout.uz / Rahmat | Telegram Stars (XTR) |
|---|---|---|
| Mini App, opened inside Telegram | **Not allowed** for a digital song (§6.2). `openLink` to an outside checkout is still an "alternative payment system" | **Allowed and required**: `createInvoiceLink` (currency `XTR`, empty `provider_token`) → `Telegram.WebApp.openInvoice(url, cb)`, with status `paid / cancelled / failed / pending` |
| Chat bot (today) | Same rule. **Already exposed**; D11 accepted the risk knowingly | Allowed. No writer exists today (`db/admin/views.py:357`) |
| Standalone website `app.bayrambot.uz` | Allowed **if** users reach it from the open web (Instagram, search, QR). Not a TPA. | n/a |
| A "Buy on our website" button in the bot or Mini App | **Risky.** The "regardless of any other web portals" wording and the Combot case argue against it. Do not add one. | — |

- **Non-store clients** (Desktop, Web, direct-download Android): no text grants an exemption. The penalty is worded around store versions, but treating that as permission is an inference. Do not design around it.
- **Stars economics** (§6.2.2–6.2.7):
  - the developer receives 0.013 USD per Star, paid out via Fragment (usually in TON; not checked);
  - Stars can be held up to 21 days and expire after 3 years;
  - a Star is worth 0.02 USD as ad credit;
  - the balance "does not constitute your property".
  - Buyers pay about $0.02 per Star through in-app purchase (secondary sources), so the developer nets about 65%.
  - 15 000 soʻm ≈ $1.20 ≈ **92 Stars net**. Choosing the price is an owner decision (see §10).
- **Mandatory for a Stars rail:** a `/paysupport` command in the bot, `refundStarPayment` wired to the support and refund path, and handling of `successful_payment` / `pre_checkout_query` in the bot process.

### 3.2 Other Mini App constraints that matter

- **Auth:** validate `initData` on the server and check `auth_date` freshness. There are two methods:
  - HMAC-SHA256 with secret = HMAC_SHA256(key="WebAppData", msg=bot_token);
  - the Ed25519 `signature` check, which needs no token. The data string is prefixed `<bot_id>:WebAppData`; the production key is `e7bf03a2…242d`.

  **Prefer Ed25519.** Then `bayram.webapi` never holds the bot token, which keeps the sibling-secret isolation (`main.py _reachable_foreign_secrets`).
- **Bot API 10.2 (2026-07-14):** Mini App methods are refused from any origin other than the Mini App's own domain. This has been on by default since 2026-07-20. Do not iframe outside pages and expect SDK calls to work.
- **Launch options:**
  - Main Mini App (7.8): a "Launch app" button on the bot profile and `t.me/bayram_uzbot?startapp=<param>`;
  - the menu button;
  - inline buttons.

  `sendData` is only for keyboard-button launches and is not needed.
- **Features used** (version they arrived):

  | Feature | Version |
  |---|---|
  | BackButton | 6.1 |
  | MainButton / BottomButton, SecondaryButton | 7.10 |
  | `shareToStory` (caption ≤200 characters; widget link Premium-only) | 7.8 |
  | `shareMessage` + `savePreparedInlineMessage` | 8.0 |
  | `downloadFile` (needs `Content-Disposition: attachment` and `Access-Control-Allow-Origin: https://web.telegram.org`) | 8.0 |
  | `addToHomeScreen`, safe-area insets | 8.0 |
  | CloudStorage, for draft backup | 6.9 |
  | `requestWriteAccess`, so the bot can DM a user who opened the app by direct link | 6.9 |
  | DeviceStorage | 9.0 |

  Latest Bot API: 10.5 (2026-11-22).
- **SDK:** use the official `telegram-web-app.js` plus a typed wrapper of about 100 lines. The `@telegram-apps` / `@tma.js` package names are in churn; if adopted, pin exact versions.

### 3.3 Web constraints

- About 79–83% of mobile traffic in Uzbekistan is Android, and much of it comes through the **Instagram in-app browser**:
  - `payme://`, `click://` and `intent://` hand-offs are unreliable there, so use hosted **https** checkouts only;
  - show a "Brauzerda oching" (open in browser) hint as a fallback.
- **Budget:** under about 150 KB of JS (gzipped), audio `preload="none"`, system or one variable web font.
- **Link previews:**
  - Telegram's crawler UA contains `TelegramBot (like TwitterBot)`;
  - there is no evidence that `og:audio` plays inline, so plan for an image card;
  - Cloudflare Bot Fight Mode must allow-list TelegramBot, Twitterbot, facebookexternalhit and WhatsApp.

## 4. Options

### Option A — One codebase, two targets (web + Mini App), new `bayram.webapi`. **Recommended.**
- One React/Vite SPA with a platform adapter:
  - **Telegram:** MainButton, BackButton, theme variables, initData auth, Stars;
  - **Web:** an in-page sticky CTA, browser history, Telegram OIDC or guest session, Payme and checkout.uz.
- The same API and the same screens. Only the checkout and the share actions branch.

### Option B — Web-first PWA only; the bot stays the Telegram surface
- Build only `app.bayrambot.uz` as an installable PWA. Telegram users keep the chat bot.
- No Mini App and no Stars work.

### Option C — Thin Mini App wrapper around the bot
- A small Mini App covering only the parts chat does badly: the lyrics editor, the player and library, sharing. Creation and payment stay in chat.
- No standalone web.

### Option D — Native mobile apps (for completeness; rejected)
- Store fees, and Apple/Google in-app purchase rules for digital goods. Repeat use is rare: 24 of 33 buyers ordered once.

| | A: shared web + Mini App | B: web-first PWA | C: thin Mini App wrapper | D: native apps |
|---|---|---|---|---|
| Build cost (relative) | M: one SPA, a webapi, Stars rail, share page | S–M: SPA, webapi, share page | S: SPA fragment and a few endpoints | XL |
| Reaches Instagram traffic without Telegram | Yes | Yes | No | Install wall |
| Better UX inside Telegram | Yes (full app) | No | Partly | n/a |
| Payment-policy risk | Low if the Mini App is Stars-only; web uses Uzbek rails | Lowest (no TPA change) | Same as today's bot | App-store IAP |
| New payment work | XTR rail + per-intent return URL | Per-intent return URL | None, or XTR | IAP |
| Viral loop (share page) | Yes, plus `shareMessage` / `shareToStory` | Yes | Story / message share only | Yes |
| Identity work | initData (none) + web guest or OIDC | Web guest or OIDC | None | Accounts |
| Main risk | Scope; two platforms to QA | Telegram users keep the weaker chat UX | Doesn't solve acquisition; external rails still in-Telegram | Cost, store review |

## 5. Recommendation and phased rollout

**Option A, sequenced web-first.** Every milestone can be shipped on its own and is gated by flags.

### M0 — Foundations (backend only, no UI). About 2 weeks.
1. **New process `bayram.webapi`:** FastAPI on `127.0.0.1:8092`, its own systemd unit and env file, never sharing credentials with admin or payme. Route `app.bayrambot.uz` through the Tunnel to Caddy (`http://app.bayrambot.uz {}`), with the static SPA and `/api/*`. Same origin, CORS closed.
2. **Draft store not tied to the FSM:** a Redis hash or `web_drafts` table holding `WizardDraft`. Order ids still come from `order_id_for`.
3. **`OrderSubmitter`:** add a channel-agnostic path, `generate_and_publish(order_id)`. Add `RedisProgressSink` publishing `ProgressEvent` on `order:{id}:events`.
4. **Payments:**
   - `PurchaseRequest.return_url`, a per-intent override threaded through the Payme `c=`, Rahmat `return_url` and checkout.uz `return_url` (no `;` in Payme's `c`);
   - a settle → `order.paid` event usable by any client, with D17 auto-render made rail-agnostic (stop reading the aiogram FSM key).
5. **Audio:** `GET /api/orders/{id}/audio`, ownership-checked, with Range/206 copied from `admin/routers/assets.py`, plus HMAC-signed `?exp&sig` URLs with a TTL of 10 min or less.
6. **Abuse:**
   - a Redis limiter that fails closed on `POST /lyrics`;
   - Cloudflare Turnstile on the web lyric write;
   - **refuse to serve checkout from the stub provider on webapi.** Stub `charge()` grants a free song.
7. **Moderation:** run the denylist and LLM gate on the note in the draft API, **before** payment. This closes the "rejected after payment" refund hole for web.

### M1 — Web create flow + public song page. About 3 weeks.
- Screens W-2 (mobile web create), W-4 (checkout and login) and W-3 (`/g/<code>`), plus a minimal W-1 landing.
- **Checkout:**
  - 📲 Payme orqali (direct);
  - 💸 Click / Payme via checkout.uz per-method buttons;
  - return to `/o/<public_ref>?paid=1`, which **polls our state and never trusts the query string**.
- **Identity in M1:** **Telegram OIDC at the pay step** (lyrics are free and need no login). This keeps `telegram_user_id` as the key, so no schema change.
- "Get it in Telegram" uses `t.me/bayram_uzbot?start=claim_<one-time-token>`: the bot DMs the kit as it does today.
- **Share page:** FR-59/60/61/104, plus a "Make one like this" CTA carrying `?ref=<code>` attribution.

### M2 — Telegram Mini App. About 2–3 weeks.
- Screens MA-1…MA-9 from the same codebase.
- `initData` (Ed25519) auth; Main Mini App enabled in BotFather; the bot's menu button becomes "🎵 Ilova" (app).
- **XTR rail:**
  - `createInvoiceLink` in the bot or worker process, which holds the token;
  - `pre_checkout_query` / `successful_payment` handlers in the bot;
  - credit the account → D17 auto-render;
  - `/paysupport`;
  - `refundStarPayment` behind the support ticket.
- **Delivery:**
  - an in-app player (MA-7);
  - **and** the bot sends the usual two messages (lyric card + audio), so forwarding still works. Use `requestWriteAccess` if the user arrived by direct link.
- **Share:**
  - `shareMessage`: the worker calls `savePreparedInlineMessage` with the audio and the share-page button, and returns `prepared_message_id`;
  - `shareToStory`: a 1080×1920 story card;
  - `downloadFile`.

### M3 — Guest web checkout + account linking. About 2 weeks. Owner decision required.
- A new `customers` table (surrogate `customer_id`, optional `telegram_user_id`) and a `web_sessions` table.
- Either make `orders.telegram_user_id` nullable and add `orders.customer_id` (a deliberate §5.11 DDL-freeze break, as 0017 and 0021 were), or attach guest orders to a "claimable" holding row.
- The claim deep link merges a guest into a Telegram account.
- Ship only if M1 data shows OIDC-at-pay is losing buyers.

### M4 — Growth.
- **Landing and pages:**
  - the full W-1 landing with sample carousel and occasion tabs;
  - SEO occasion pages (`/tugilgan-kun`, `/toy`, `/onamga` …), indexable, unlike `/g/`.
- **Product:**
  - preview-before-pay experiment (a 30 s preview);
  - add-on ladder (story video, instrumental);
  - seasonal promo slots (e.g. Hayit).
- **Re-engagement:** reveal-video incentive, `addToHomeScreen` prompt, `es`/`pt` once the bot ships them.

### 5.1 Endpoints to add (`bayram.webapi`, all under `/api`)

| Method & path | Purpose / reuse |
|---|---|
| `POST /auth/telegram-webapp {initData}` | Ed25519/HMAC validation + `auth_date` ≤ 24 h → session (bearer token in memory; WebView cookies are unreliable) |
| `GET /auth/telegram/start` · `GET /auth/telegram/callback` | Telegram OIDC (Auth Code + PKCE, `oauth.telegram.org`). **Key on the `profile` scope's `id`, not `sub`** |
| `POST /auth/claim {token}` (bot-side `/start claim_<t>`) | Bind a guest order or session to `telegram_user_id` (M3) |
| `GET /catalog?lang=` | Occasions, genres, voices, languages and prices from `contracts` + `bot/pricing.py` (including the Stars price) |
| `POST /drafts` · `PATCH /drafts/{id}` | Occasion, genre, voice, outputLanguage, recipientName (≤40 characters / 4 words → `resolve_typed_name`), note (≤600) → `{draftId, warnings}`. Moderation runs here |
| `POST /drafts/{id}/lyrics` | Write lyrics; returns `{title, sections[], writesLeft}`. Bounded by 5 per draft, 20 per day, plus Turnstile and IP limits on the web |
| `PUT /drafts/{id}/lyrics {approved} \| {ownText 20–5000}` | Accept or replace the lyrics |
| `POST /drafts/{id}/checkout {rail, product, returnUrl}` + `Idempotency-Key` | Web: `payme` / `checkoutuz` / `rhmt` → `{intentRef, checkoutUrl \| payButtons[], expiresAt}`. Mini App: `stars` → `{invoiceLink}`. Credits ≥ 1 → `{orderId}` |
| `GET /payments/{intentRef}` | `{state: open \| paid \| expired, orderId?}` for the return page or polling |
| `POST /drafts/{id}/confirm` | Credit path → `orderId` (UUID5) |
| `GET /orders/{id}` · `GET /orders/{id}/events` (SSE) | State, stage, `progress_ratio`, kit (signed song URL, cover, lyrics) |
| `GET /orders?cursor=` | Library (`list_orders_for_user`) |
| `GET /orders/{id}/audio` (Range) · `GET /orders/{id}/download` | Signed, ownership-checked. Download sends the `Content-Disposition` + ACAO headers that `downloadFile` needs |
| `GET /orders/{id}/story-card.png` · `GET /orders/{id}/lyric-card.png` | 1080×1920 story card / existing 1080-px lyric card |
| `POST /orders/{id}/share {enabled, showLyrics}` · `DELETE …/share` | Opt in or revoke `/g/<code>`. Revoke 404s for every user agent (FR-61) |
| `POST /orders/{id}/prepared-message` | Mini App: the worker calls `savePreparedInlineMessage` → `{preparedMessageId}` |
| `POST /orders/{id}/send-to-chat` | The bot DMs the 2-message kit |
| `POST /orders/{id}/edit {what: lyrics\|music\|name\|voice\|regenerate}` | Rebuild the draft from the order (as in `bot/handlers/edit.py`) → a new draft, so a new paid render |
| `POST /orders/{id}/song-edits` · `GET /song-edits/{id}` | Tester-only line re-sing (`song_edit/`), allowlisted, free |
| `GET /me` · `GET /me/balance` · `POST /me/forget` | Profile/language, `CreditBalance`, erasure (also kills sessions and share pages) |
| `POST /support {reason, text, orderId?}` | Same reasons and daily cap as the bot |
| Public, no auth: `GET /g/{code}` (SSR HTML + OG), `GET /g/{code}/audio` | The share page. Robots: disallow `/g/` except TelegramBot, Twitterbot, facebookexternalhit, WhatsApp |

## 6. Public share page and viral loop

- **URL:** `https://bayrambot.uz/g/<short_code>`. Reuse FR-59's `/g/` instead of inventing `/s/`. The code is 10 or more base62 characters (high entropy, unguessable).
- **Opt-in:** the buyer turns the page on from MA-7 / W-result ("Havola yaratish"). It is off by default. Revocable at any time (FR-61). A refund takes it down within 60 s (FR-104). It expires with the audio's retention class. `/forget` removes it.
- **Privacy defaults:**
  - the **recipient's name never appears in the URL, `<title>`, `og:title`, `og:description` or `og:image`**. OG reads "Siz uchun maxsus qoʻshiq — Bayram";
  - lyrics are hidden unless the buyer ticks "Soʻzlarni ham koʻrsatish" (show the lyrics too);
  - the sender's display name is optional;
  - this matches the existing refusal to make recipient names searchable.
- **On the page:** cover, a big play button, an optional sender line, and lyrics if allowed. Primary CTA "🎂 Siz ham bittasini yarating" (make one too) → web create flow with `?ref=<code>`, or the Mini App `startapp=ref_<code>` when opened in Telegram. Secondary: "Telegramda ochish" (open in Telegram).
- **Loop:**
  1. The buyer shares the link, from Mini App `shareMessage` or the web Web Share API.
  2. The recipient and their family hear the song.
  3. CTA → create, with the referral attributed to the source order (FR-60).
  4. `shareToStory` carries the 9:16 card. On web, a downloadable story PNG feeds Instagram.
- **Measure:** shares per paid order, share-page plays, CTA click-through, and attributed paid orders.

## 7. Auth and account linking

| Surface | Sign-in | Identity key | Notes |
|---|---|---|---|
| Mini App | Automatic, from `initData` | `telegram_user_id`: balance, orders and library shared with the bot | Pre-select the language from `initDataUnsafe.user.language_code`, as Wispr Flow does; the user only confirms |
| Web, M1 | No login until the pay step; then "Telegram orqali kirish" (Telegram OIDC, scopes `openid profile`, optional `telegram:bot_access` so the bot can deliver) | `telegram_user_id` from the `profile` id claim | Lyrics are free as a guest: Turnstile, plus a device and IP lyric budget |
| Web, M3 (optional) | Guest checkout; optional receipt via Telegram claim link | New `customer_id` | Needs a migration; linking via `start=claim_<token>` |
| Rejected for now | SMS OTP (Eskiz 95 soʻm/SMS, legal entities only), Telegram Gateway ($0.01/code), email | — | A phone or email wall before value contradicts the measured 49.6% contact-wall loss (a bot figure; applying it to web is an inference) |

- **Sessions:**
  - Mini App: a bearer token held in memory, minted from initData on every launch;
  - web: an `HttpOnly; Secure; SameSite=Lax` `__Host-` cookie plus a CSRF token, copying the admin model but in a separate process with separate secrets.
- `/forget` from any surface wipes the profile, draft, sessions and share pages.

## 8. Risks

1. **Telegram policy:**
   - the existing bot's external-rail paywall could get the bot hidden from store builds now that enforcement is announced;
   - a Mini App with Payme would be worse;
   - mitigation: Stars in the Mini App, a Stars option in the bot, and Uzbek rails only on the web.
2. **Stars uptake and price:** Uzbek users may not hold Stars. Resellers such as paystars.uz sell them for Payme/Click. The developer nets about 65%, and payout comes after up to 21 days.
3. **LLM spend abuse on the web:** the lyric write sits before every money gate. Fail-closed limiter and Turnstile in M0.
4. **Stub faucet:** a stub checkout exposed on webapi gives songs away. Hard-refuse it.
5. **Privacy of third-party names on public pages:** opt-in, no name in OG, revocable, expiry.
6. **Instagram in-app browser:** OIDC hand-off to the Telegram app and payment hand-offs may fail. Needs device tests; provide the "Brauzerda oching" fallback.
7. **Notification gap on the web:** a user who pays and closes the tab. The order page, the claim-to-Telegram link and the library cover this. There is no email.
8. **Known bot bug, read from code only:** "✅ Matn maʼqul" in the edit-lyrics screen sends CONFIRM from the `Wizard.lyrics` state, and the confirm router does not accept it there. The web/Mini App edit flow must not copy the state machine. Verify in the bot too.
9. **Wordmark still draws "hbd":** `brand/wordmark-bayram.svg` and the lockups must be redrawn before any surface shows a wordmark.

## 9. Open questions for the owner

1. **Mini App payment:** Stars-only (recommended), or Payme/checkout.uz accepting the §6.2 risk as D11 did?
2. **Stars price for one song:**
   - 99 ⭐: about 1.29 USD net, buyer pays about 2 USD;
   - 79 ⭐: about 1.03 USD net, about 12 900 soʻm;
   - 120 ⭐: covers the 21-day float and the fees.
3. **Existing bot:** add Stars to the chat paywall now, in response to the 2026-11-17 warning?
4. **Web identity:** is OIDC at the pay step acceptable for M1, or is guest checkout (schema change) required from day one?
5. **Mini App delivery:** in-app only, or in-app **and** the bot DM (recommended, to keep forwarding alive)?
6. **Share page:** off by default (recommended) or on by default? May lyrics with the name ever be shown publicly?
7. Should `es`/`pt` appear in the new surfaces before the bot ships them? (Recommendation: no.)
8. **"NobleNCT"** in the request matched nothing in the repo, the account's design systems or the web. It was read as the **Mobbin MCP** (the UI-reference library connected to the session), which supplied the references in §10. If it meant a design system, name it and map the spec's §0 tokens to it.
9. Which rails and flags are live in production (`BAYRAM_CHECKOUT_PROVIDER`, `BAYRAM_CHECKOUTUZ_ENABLED`)?
10. Will Payme, checkout.uz and Rahmat accept deep return URLs on `app.bayrambot.uz`? Payme's `c=` cannot contain `;`.

## 10. References

**Telegram (primary)**
- Bot Developer Terms §6.2, §6.2.1–6.2.7, §10 — https://telegram.org/tos/bot-developers
- Stars payments — https://core.telegram.org/bots/payments-stars
- Mini Apps (initData, features, launch) — https://core.telegram.org/bots/webapps
- Bot API changelog (10.2 origin lock; 10.5 on 2026-11-22) — https://core.telegram.org/bots/api-changelog
- Log In With Telegram (OIDC) — https://core.telegram.org/bots/telegram-login
- Mini App Terms — https://telegram.org/tos/mini-apps · Stars Terms — https://telegram.org/tos/stars
- Telegram Gateway — https://core.telegram.org/gateway

**Enforcement and context (secondary)**
- Meduza 2026-11-17 — https://meduza.io/en/news/2026/11/18/telegram-to-bar-in-app-card-payments-for-digital-services-exempting-vpn-bots-in-authoritarian-countries
- WiseVoter — https://wisevoter.com/world/2026/11/17/telegram-stars-required-bot-payments
- Combot / Apple thread — https://developer.apple.com/forums/thread/755947
- paystars.uz — https://paystars.uz/en/news/digital-goods-in-bots-only-via-telegram-stars/

**Market**
- StatCounter Uzbekistan mobile OS — https://gs.statcounter.com/os-market-share/mobile/uzbekistan
- DataReportal Digital 2026 Uzbekistan — https://datareportal.com/reports/digital-2026-uzbekistan
- UzDaily (Telegram reach, Instagram click share) — https://www.uzdaily.uz/en/telegram-76-reach-youtube-no-1-e-commerce-on-the-rise-inside-uzbekistans-digital-landscape/

**Competitors**
- Songful — https://www.songful.com/ · Songlorious FAQ — https://www.songlorious.com/faq · GiftYourSong — https://giftyoursong.com/ · Songfinch Instant — https://songfinch.com/lp/instant
- MySong — https://mysong.site/ · Camorca — https://vc.ru/ai/3056980-bot-dlya-sozdaniya-pesen-v-tg · Beeline Mini App — https://lenta.ru/articles/2025/07/14/muzyka-na-zakaz-za-paru-klikov/
- Бро.Хит teardown — docs/research/RESEARCH-brohit-teardown.md (web twin, shared balance, embedded checkout, `/song/<code>` robots allow-list)
- Udio download shutdown — https://routenote.com/blog/udio-stops-user-downloads-after-umg-deal-heres-why/ · Wishsong — https://trustmrr.com/startup/wishsong-gift-a-song.md

**Mobbin.** Some flow ids were not re-checked by the verifier; the UI patterns were.
- Uber Eats gift card — https://mobbin.com/flows/bd814f4d-8420-4602-b8cd-236e2aa32e2d
- Suno library (locked rows) — https://mobbin.com/screens/3ab0b1ed-c25c-458a-bf83-d71c6dd712a2
- Suno create — https://mobbin.com/flows/3e982415-d814-4251-946e-2c6c502a75da · custom — https://mobbin.com/flows/4ab01237-a93f-46fa-b273-eb9ecf976d49
- Meta Quest confirm — https://mobbin.com/screens/ce7e8049-b1ec-4ad5-8977-229c817015bf · IKEA payment rows — https://mobbin.com/screens/225477de-68e1-4dd8-9227-5d01937bf79b
- Suno share sheet — https://mobbin.com/screens/1c7a9051-bfb9-45cd-a5ea-3764602ee9a3 · Spotify story card — https://mobbin.com/screens/e19419ab-cd4b-4868-ad43-04f75342bc0b
- Character AI waiting — https://mobbin.com/screens/38ee1417-01b2-4834-8d57-630df7cdbedd · talabat orders — https://mobbin.com/screens/dc389c20-f77b-4bb3-9dd8-ae52517fe5b2
- ElevenLabs Music hero — https://mobbin.com/sites/sections/32c24a2a-bfc5-4c0a-8aac-8949f0c641fa · try-it widget — https://mobbin.com/sites/sections/04e62df6-a6b5-4f50-9234-cc011ecc8cf4
- Contra web checkout — https://mobbin.com/screens/18342e99-319a-4dd1-9172-7dd9ada45244

**Repo**
- docs/decisions/DECISIONS.md (D9, D11, D17, D28)
- docs/product/SCOPE_OF_WORK.md (FR-59/60/61/104)
- docs/product/PAYME_INTEGRATION.md
- docs/product/ADMIN_PANEL_PLAN.md (§5.11 DDL freeze)
- docs/research/CONVERSION_OPTIMIZATION_STRATEGY.md
- docs/deployment/01-architecture.md
- brand/README.md
