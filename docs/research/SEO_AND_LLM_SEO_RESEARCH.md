# SEO and LLM-SEO for bayrambot.uz and the bot — research (2026-12)

**Date:** 2026-12-04. **Status:** research only. Nothing in the code, the deploy, Cloudflare, BotFather or
any external account was changed to produce this document. No paid API calls were made.
**Frozen at its date** (see `docs/README.md`): correct it by adding a dated note, not by rewriting.

**Inputs.** This document synthesises eight research passes run on 2026-12-04: the site-code audit (worktree
`/Users/ai/Desktop/work/projects/hbd-bot-web`, branch `feat/web-app`, HEAD 3b7d48f plus 32 uncommitted
files), a live-site audit (about 35 read-only GETs), a product/positioning brief from repo docs, a
market and keyword pass, a competitor/SERP pass, an LLM-SEO/GEO pass and a Telegram-discoverability pass, plus
an off-page/local pass. Each external pass was fact-checked the same day. Claims a fact-check **refuted** are
left out. Claims it could not reproduce are marked **UNVERIFIED** here as well.

**Conventions.**
- Code paths without a prefix are relative to the `feat/web-app` worktree. That is the deployed code (rc8, live
  on the apex since 2026-12-03), not this checkout's `cover` branch.
- **Doc references** are cited by section, from the repository root. A doc that exists **only on
  `feat/web-app`** is prefixed `feat/web-app:` (e.g. `feat/web-app: docs/deployment/13-webapi.md §4`). Docs
  cited without that prefix exist in both trees (their line numbers differ, which is why lines are not cited).
- "LIVE" means the result was observed on https://bayrambot.uz on 2026-12-04.
- Cite this document by section: `SEO_AND_LLM_SEO_RESEARCH §5.3`.
- **Raw evidence** (robots.txt body, homepage HTML, header dumps) is copied into Appendix A. The pass outputs
  it came from lived in a session scratchpad outside the repository and are ephemeral.

**Filing note (2026-12-04).** This file was written on the checkout of branch `cover`, which may be deleted and
must never be merged into `feat/web-app` (project memory, 2026-12-01). It should be committed on `main` or on
`feat/web-app` (where the audited code lives), not on `cover`, or it risks being lost. Its `docs/README.md` row
should be committed on its own, not bundled with the unrelated README edits in the same working tree (the
moved `### audits/` heading and the BUILD_PLAN row belong to other changes).

---

## 1. Summary — the 10 highest-leverage actions

Ranked by impact divided by effort. The first five are prerequisites: until they are done, nothing else in
this document pays off.

| # | Action | Impact | Effort | Section |
|---|---|---|---|---|
| 1 | Serve real HTML on the public pages, through build-time prerender or server-filled templates. Today every crawler gets an 833-byte shell with an empty `<div id="root">`. Guard the Mini App against a Landing→MiniAppHome flash, and make `AppContext` safe for `renderToString`. | Very high | M | §5.1 |
| 2 | Give the shell real head tags: per-route `<title>`, meta description, canonical, OG/Twitter tags, favicon, and Organization + WebSite JSON-LD. This also fixes the Telegram, Instagram and WhatsApp link previews of bayrambot.uz (then refresh Telegram's cached preview). | High | S | §5.4, §5.6 |
| 3 | Return a real 404 for unknown paths, put `noindex` on the app routes (`/yangi`, `/tolov`, `/kirish`, `/qoshiqlarim`, `/qoshiq/*`, `/o/*`), and serve a real `/sitemap.xml` with a `Sitemap:` line in robots.txt. | High | S | §5.2, §5.5 |
| 4 | In the Cloudflare dashboard: turn on HTTP→HTTPS redirect and HSTS, and confirm in AI Crawl Control that search and user-fetch AI bots are **Allowed**. | High | XS (owner) | §5.2, §7.1 |
| 5 | Register Google Search Console (Domain property), Yandex Webmaster and Bing Webmaster Tools (import from GSC). Submit the sitemap and wire IndexNow into the release. | High | XS | §10.1 |
| 6 | Fix the bot profile and links. Keep keywords in the **default** BotFather name and short description, and do not apply the poetic `uz_latn` name from `brand/bot-decoration.json` as the default. Add `?start=web_<page>_<lang>` to the 4 untagged website→bot links. Turn `@hbduzbot` into a "moved → @bayram_uzbot" signpost. | High | XS | §8 |
| 7 | Build the first occasion pages, uz + ru, starting with **Yangi yil** now (31 Dec), then tugʻilgan kun, onamga, toʻy, and 8 Mart by early February. Each needs a keyword-bearing H1, real sample songs, price in soʻm, how it works and an FAQ. | Very high | M–L | §6.1 |
| 8 | Move to one URL per language: `/` = uz-Latn, `/ru/`, `/en/`, plus `/uz-cyrl/` (home + birthday hub only, since the web already ships `uz_cyrl` copy), with reciprocal hreflang and an `<a href>` language switcher. This replaces the localStorage switch. | High | M | §5.3 |
| 9 | Earned and owned off-page work: a Bayram Telegram channel (public `t.me/s/` text), listings on Yandex Business, BotoStore and classifieds, a founder post on vc.ru or Habr, and seasonal press pitches to uz media. | Medium–High | M | §9 |
| 10 | Name pages, **only** with a real cached sample per name, about 30 names with demand evidence, one page per name, and noindex on the long tail. | Medium | L | §6.2 |

What not to do: llms.txt first (§7.2), mass programmatic pages per occasion × recipient × script (§6.2),
making `/g/` share pages indexable (§6.4), or advertising postcards, image/video, ES/PT or Teachers' Day before
they ship (§11).

---

## 2. Where we stand today

### 2.1 Rendering: a client-only SPA, so crawlers without JavaScript get an empty page

- **Stack:** React 18.3.1 + Vite 6, with no SSR or SSG (`webapp/package.json:20-40`). There are two build
  inputs, `index` and `share` (`webapp/vite.config.ts:34-39`), output to `src/bayram/webapi/static`
  (`vite.config.ts:28`).
- **Server:** FastAPI serves one shell for every path except `/api`, `/m` and `/g`, through a catch-all
  `GET /{spa_path:path}` (`src/bayram/http/spa.py:49, 76-90, 121`; `src/bayram/webapi/app.py:101-102, 179-192, 232`).
  The only per-request work is inserting the CSP style nonce (`spa.py:84-90`).
- **Shell** (`webapp/index.html:1-16`), LIVE, 833 bytes, zero visible words:
  ```html
  <html lang="uz">
  <title>Bayram — shaxsiy qoʻshiq</title>
  <meta name="viewport" …> <meta name="referrer" content="no-referrer"> <meta name="theme-color" content="#00163A">
  <meta name="csp-nonce" …> <script type="module" src="/assets/index-BREKFAus.js"> + modulepreload + 2 css
  <body><div id="root"></div>
  ```
- **Price is fetched client-side** from the catalog API and shows "—" until it loads (`Landing.tsx:49, 146`).
- **Who sees what:**
  - Google renders JavaScript in a deferred phase and still recommends SSR or prerendering
    ([JS SEO basics](https://developers.google.com/search/docs/crawling-indexing/javascript/javascript-seo-basics), undated).
    Google's AI-optimization guide (updated 2026-12-02) says "Google is able to process content within
    JavaScript as long as it isn't blocked". So the SPA alone does not block Google. The soft-404s, the
    duplicates, the missing sitemap and the single URL do
    ([guide](https://developers.google.com/search/docs/fundamentals/ai-optimization-guide)).
  - GPTBot, OAI-SearchBot, ChatGPT-User, ClaudeBot, PerplexityBot, Meta-ExternalAgent and Bytespider do
    **not** execute JavaScript ([Vercel, 2024-12-17](https://vercel.com/blog/the-rise-of-the-ai-crawler);
    restated in [Vercel KB, 2026-10-01](https://vercel.com/kb/guide/agentic-commerce-readiness)). **To ChatGPT,
    Claude and Perplexity the site is blank.**
  - Yandex relies heavily on raw HTML. That was a judgement in the competitor pass, not measured: UNVERIFIED.
  - Telegram, WhatsApp and Facebook link previews get only the `<title>`. That their preview bots don't run JS
    is UNVERIFIED, but nothing else is in the HTML for them to use.

### 2.2 Routes: one content page

Routes are defined in `webapp/src/app/router.tsx:67-95` and dispatched in `App.tsx:68-93`:

| Path | Page | Should be indexed? |
|---|---|---|
| `/` | Landing (web) or MiniAppHome (Telegram) | **Yes**, the only content page |
| `/shartlar`, `/maxfiylik` | terms, privacy | yes (low value) |
| `/yangi`, `/tolov`, `/kirish`, `/qoshiqlarim`, `/o/<ref>`, `/qoshiq/<uuid>` | wizard, checkout, login, library, order return, player | **No**, and none is noindexed today |
| `/g/<code>` | share page (server-filled `share.html`, `routers/share.py`) | No, by privacy design |

- Unknown paths fall through to the landing page (`router.tsx:94`).
- The occasion pages `/tugilgan-kun`, `/toy`, `/onamga` … are planned but not built:
  `docs/product/WEB_AND_MINI_APP_PLAN.md` §5 M4 ("Growth"), and the "M3 Growth" row of
  `docs/product/WEB_AND_MINI_APP_BUILD_PLAN.md` §5 (Milestones, revised). The two plans number that milestone
  differently.

### 2.3 Head tags, structured data, icons

- **Title:** the same static title on every route (`index.html:10`). Nothing sets `document.title`; a grep of
  `webapp/src` found none, and the LIVE bundles have 0 matches.
- **Missing on every SPA route:** meta description, `og:*`, `twitter:*`, canonical, hreflang, JSON-LD,
  `<link rel=icon>`, apple-touch-icon and manifest.
- **Only the share page has OG/Twitter tags** (`webapp/share.html:17-25`), using constants from
  `src/bayram/webapi/share_page.py:54-58`. The site-code pass said MOCKUP_SPEC also wanted og tags on the site.
  On re-reading, the only og tags in `docs/product/WEB_AND_MINI_APP_MOCKUP_SPEC.md` are under §B W-3 (the
  public song page, i.e. `/g/`), so nothing in the spec asked for landing og tags. The gap is real either way.
- **No favicon.** `webapp/public` holds only `assets/brand/robot-96-v1.png`, `robot-480-v1.jpg` and
  `assets/og/share-card-v1.png`. LIVE: `/favicon.ico` returns **200 text/html**, the shell.
- **Images all use `alt=""`:** `Landing.tsx:106-112, 165`, `Header.tsx:70-73, 149`, `MiniAppHome.tsx:76`.

### 2.4 Language: client state, not a URL

- The web catalogue has **4 languages**: uz_latn (default), uz_cyrl, ru, en (`webapp/src/i18n/index.ts:11, 32`).
  ES/PT are not on the web.
  - The live-site pass listed uz/ru/en/es/pt as sharing one URL. That conflicts with the code and with the
    product brief, which says ES/PT are uncommitted work on another branch. **Treat ES/PT as not live.**
- The initial language comes from `localStorage["language"]`, falling back to uz_latn (`AppContext.tsx:53-57`;
  `storage.ts:42-44`). The switcher is `<button>`s calling `setLanguage` (`Header.tsx:11-16, 156-165`).
  `<html lang>` changes only client-side (`AppContext.tsx:109`).
- LIVE: `/ru` and `/en` return the same `lang="uz"` shell. **Crawlers can only ever see Uzbek Latin.** RU, EN
  and Cyrillic copy cannot be indexed or tied together with hreflang.
- Google recommends separate URLs per language, not cookies or browser settings, and Googlebot sends no
  Accept-Language header ([managing multi-regional sites](https://developers.google.com/search/docs/specialty/international/managing-multi-regional-sites)).

### 2.5 robots.txt, sitemap, llms.txt, 404s, http/https

- **robots.txt** is answered by Caddy (`deploy/caddy/bayrambot.uz.caddy:33-42`, a `respond` block). LIVE:
  72 bytes (the live-site pass reported 59; re-measured 72 on 2026-12-04), `text/plain`, `max-age=14400`,
  `server: cloudflare`, and on the re-check `cf-cache-status: HIT` (served from Cloudflare's cache). The
  robots.txt response itself carries **no** `via` header (re-checked 2026-12-04); `via: 1.1 Caddy` was seen on
  the **homepage** response only (Appendix A). The evidence that Caddy serves it behind the Tunnel is that the
  LIVE body matches the Caddy block byte for byte, plus Caddy being in the homepage path. That **strongly indicates**, but does not prove, that the Caddy
  rule is what answers. (A `respond` block does not proxy, which would explain the missing `via`; that is an
  inference.)
  ```
  User-agent: *
  Disallow: /g/
  Disallow: /m/
  Disallow: /o/
  Disallow: /api/
  ```
  - There is no `Sitemap:` line.
  - There is no Cloudflare managed block (no `Content-Signal`, no AI-bot Disallow), so managed robots.txt looks
    OFF ([CF managed robots.txt](https://developers.cloudflare.com/bots/additional-configurations/managed-robots-txt)).
  - The docs are stale: `feat/web-app: docs/deployment/13-webapi.md` §4 ("Ingress — Caddy and the Cloudflare
    Tunnel") still says robots.txt is `Disallow: /`, in two places. That file does not exist on this checkout.
  - Plan vs code: `docs/product/WEB_AND_MINI_APP_PLAN.md` §5.1 (endpoints table, the `GET /g/{code}` row)
    planned "disallow `/g/` except TelegramBot, Twitterbot, facebookexternalhit, WhatsApp". What shipped is a
    blanket Disallow.
- **These all return 200 text/html with the shell:** `/sitemap.xml`, `/llms.txt`, `/favicon.ico`,
  `/this-page-does-not-exist-xyz`, `/tugilgan-kun`, `/ru`, and `/qoshiqlarim/` with a trailing slash. They are
  soft 404s: every unknown URL is an indexable duplicate of the homepage (`spa.py:76-90` + `router.tsx:94`).
- A missing `/assets/*` file returns a correct 404, but it is cached `public, max-age=31536000, immutable`, so a
  404 can be cached for a year.
- **`http://bayrambot.uz/` returns HTTP/1.1 200 with no redirect**, and there is no HSTS header. That gives an
  http/https duplicate with no canonical to merge them.
  - `www.` and `app.` redirect 308 to the apex (`bayrambot.uz.caddy:68-69`), and LIVE confirms it.
- **Conflict on `/g/`:** robots.txt disallows it, and the page also sends noindex (`routers/share.py:121, 242-249, 504`;
  `share.html:14`). A robots-blocked page's noindex is never seen, and "the page can still appear in search
  results … if other pages link to it" ([Google: block indexing](https://developers.google.com/search/docs/crawling-indexing/block-indexing)).

### 2.6 Crawler blocking (AI bots)

- LIVE: spoofed UAs for Googlebot, YandexBot, Bingbot, GPTBot, OAI-SearchBot, ChatGPT-User, ClaudeBot,
  PerplexityBot, CCBot and curl all got **200** and the same shell. None got a challenge page, `cf-mitigated`
  or "Just a moment".
- On the free plan, AI Crawl Control "identifies crawlers by user agent string"
  ([CF docs](https://developers.cloudflare.com/ai-crawl-control/features/manage-ai-crawlers/)). So a UA-based
  AI block is probably not active.
- **UNVERIFIED:** real crawler IPs may be treated differently by verified-bot or managed rules. A spoofed UA is
  not the real bot. Check in Cloudflare Dashboard → AI Crawl Control → Security tab → Crawlers.
- **UNVERIFIED** which defaults this zone was given. Since 2025-07-01, new Cloudflare domains "start with the
  default of control" and are asked at signup
  ([CF press](https://www.cloudflare.com/press/press-releases/2025/cloudflare-just-changed-how-ai-crawlers-scrape-the-internet-at-large/)).
- **The real problem today is not blocking. It is that allowed bots receive nothing to read.**

### 2.7 Content, headings, links

- **Landing headings:** one h1 (`Landing.tsx:67`) and h2s at `:119, :139, :167`. The structure is fine.
- **The H1 is emotional and has no keywords:** "Siz yaxshi koʻrgan odam hali birorta qoʻshiqda oʻz ismini
  eshitmagan." "Tugʻilgan kun" appears once, in `step1_body`. "Ismga qoʻshiq" and "tabrik qoʻshiq" appear
  nowhere.
- **The page is thin:** no FAQ and no samples. The sample carousel was deliberately left out because no
  samples are cleared (`Landing.tsx:32-35`).
- **Internal links:**
  - The footer has only Instagram, terms, privacy and the phone number (`SiteFooter.tsx:16-25`). The
    "SEO occasion links" in the footer (`docs/product/WEB_AND_MINI_APP_MOCKUP_SPEC.md` §B W-1, item 8) are not
    built.
  - `Link` renders a real `<a href>` (`router.tsx:103-123`), which is good.
- **Site↔bot linking:** the CTAs go to plain `https://t.me/<bot>` without `?start=`. There are four of them:
  - `Landing.tsx:171`
  - `MiniAppHome.tsx:121`
  - `Progress.tsx:183`
  - `Checkout.tsx:250`

  The username comes from the catalog API, with fallback `"bayram_uzbot"` (`Landing.tsx:48`). The LIVE bundle
  contains no literal `t.me/bayram_uzbot`, only `t.me/share`, so the crawlable HTML has no site→bot link.
  Whether the fallback matches the prod bot's username is UNVERIFIED. **Before the prerendered HTML hard-codes
  the bot link, confirm the username with `getMe` on the prod token** (an owner step; it was not run here), and
  bake the verified value in rather than relying on the fallback.

### 2.8 Performance (LIVE, brotli)

- **JS:** about 109 KB compressed (348 KB raw): `index-CtCE_hRX.js` is 262 KB raw / 81 KB br, and
  `index-BREKFAus.js` is 86 KB raw / 29 KB br.
- **CSS:** about 8 KB br.
- **No route splitting:** the wizard, checkout, player and all 4 locale catalogues (about 73 KB raw JSON,
  `i18n/index.ts:6-22`) ship with the landing page.
- **Fonts:** `@fontsource-variable/nunito` is imported whole (`styles/index.css:1`), including a Vietnamese
  subset. There is no preload for the Latin or Cyrillic woff2.
- **LCP** depends on JS running first. The hero is an 89 KB 480-px JPG.
- **Caching:**
  - Assets are `immutable` for a year (`http/security_headers.py:62-69`).
  - HTML is `no-store`, so there is no edge caching (`cf-cache-status: DYNAMIC`).
  - Compression: br by default, gzip as fallback.
  - **Absent headers** on the homepage (LIVE): `ETag`, `Last-Modified`, `Vary`, `content-language`, `Link`,
    `x-robots-tag` and HSTS. With no validators, crawlers cannot make cheap conditional requests (§5.2, §5.8).
- **No field data.** Neither the passes nor this document measured Core Web Vitals; see §5.7 for the baseline
  to take.

### 2.9 Index status

- The WebSearch tool (US-only) found nothing for `site:bayrambot.uz` or `bayrambot`.
- A single Chrome snapshot reported 1 URL indexed, and the brand query `bayram bot qo'shiq` ranking #2 behind
  `instagram.com/bayrambot_uz/`. A re-check hit a Google CAPTCHA, so this is **UNVERIFIED**.
- The domain has been live since 2026-12-03, so being unindexed is expected. GSC and Yandex Webmaster are
  probably not set up (UNVERIFIED).

### 2.10 The bot's public page (the one asset that *is* crawlable)

- `https://t.me/bayram_uzbot` (LIVE) has:
  - name/og:title **"Bayram — Tabriklar, Qoʻshiqlar"**
  - og:description "Yaqinlaringizga ismi aytilgan maxsus qoʻshiq sovgʻa qiling! Tugʻilgan kun, toʻy va
    bayramlar uchun betakror tuhfa 🎁"
  - no noindex, and `t.me/robots.txt` is a 404
- That `@bayram_uzbot` is prod bot 8512686028 comes from project memory. It was not checked with `getMe`, so it
  is UNVERIFIED in this pass.
- **The repo's planned copy differs from what is live.** `brand/bot-decoration.json` `uz_latn.bot_name` is
  "Bayram — ichida ismingiz bor qoʻshiq", with no "tabrik" keyword. Whether the localized copy was ever applied
  is UNVERIFIED.

---

## 3. The search market in Uzbekistan and the keyword universe

### 3.1 Engines

From the StatCounter CSV, all platforms, re-pulled 2026-12-04
([source](https://gs.statcounter.com/search-engine-market-share/all/uzbekistan)):

| Month | Google | Yandex | Bing |
|---|---|---|---|
| 2024-01 | 73.1 | 25.4 | 1.1 |
| 2025-01 | 78.8 | 20.0 | 1.0 |
| 2026-01 (Yandex peak) | 68.5 | 28.8 | 2.0 |
| 2026-06 | 77.1 | 20.4 | 1.8 |
| 2026-11 (in progress) | 80.7 | 17.5 | 1.3 |

- **Yandex has ranged 17–29% over 35 months.** There is **no** consistent winter seasonality (an earlier claim
  to that effect was refuted). Its share rose to January 2026 and has fallen since.
- **By host, November 2026:** google.com 80.5%, yandex.uz 15.9%, yandex.ru 1.3%
  ([host share](https://gs.statcounter.com/search-engine-host-market-share/all/uzbekistan)).
- **StatCounter's device split for UZ is erratic** (desktop share swings 38–82%), so treat device cuts with
  caution. Google first and Yandex second holds in every cut.
  - One device trend is still worth keeping: Yandex's **yearly mobile** share rose 19.73% (2024) → 23.74%
    (2025) → 25.30% (2026), but its **November 2026 mobile** monthly is 18.75%, below that average, so the gain
    has reversed in recent months
    ([mobile](https://gs.statcounter.com/search-engine-market-share/mobile/uzbekistan)). Most Bayram traffic is
    mobile (§5.7), so watch Yandex mobile in Yandex Webmaster rather than assume a direction.
- **Consequence:** do the work for both Google **and** Yandex. Bing at about 1–2% matters only for Copilot and
  as one of ChatGPT's sources (§7.3).
- That Russian speakers skew to Yandex is UNVERIFIED; no source splits engine share by language.
- **Absolute volumes are unavailable.** Yandex Wordstat requires login
  ([help](https://yandex.ru/support2/wordstat/en/)). Every figure below is relative (Trends) or presence-only
  (autocomplete). Getting Wordstat volumes is an owner action (§11).

### 3.2 How people type

- **Uzbek Latin dominates autocomplete,** with apostrophe variants side by side (CONFIRMED in a re-probe):
  - `tug'ilgan` (ASCII), `tugʻilgan` (U+02BB), `tug ilgan`, `tugilgan`
  - `qo'shiq` / `qo shiq` / `qoshiq` / `qòshiq`
- **Rule:** canonical `tugʻilgan kun` in titles and H1s, with the apostrophe-free form in body text and the FAQ.
  How far Google merges the variants is UNVERIFIED.
- **Cyrillic Uzbek** has its own autocomplete, often typed without the special letters (`туғилган кун табриги`
  and `тугилган кун табриги`, `кушик мр3`). This was not re-probed: UNVERIFIED.
- **The alphabet changes on 2027-04-22.** The law was signed 2026-10-21: Oʻ→Ö, Gʻ→Ğ, Sh→Ş, Ch→Ç, with
  textbooks switching from 2027/28
  ([Daryo, 2026-10-22](https://daryo.uz/en/2026/10/22/mirziyoyev-signs-law-revising-uzbekistans-latin-alphabet-with-textbook-rollout-from-2027/);
  [gov.uz](https://gov.uz/en/yoshlar/news/view/246056)). `tuğilgan kun` and `qöşiq` will join the variants.
  - **Slugs must be ASCII and apostrophe-free** (`tugilgan-kun`, `navruz`).
  - How fast queries migrate to the new letters is UNVERIFIED; monitor it through 2027.
- **Google Trends UZ, 5-year average** (read by eye, **UNVERIFIED**, not reproduced): `день рождения` ≈48,
  `tug'ilgan kun` ≈25, `тугилган кун` ≈19, `tugilgan kun` ≈7. Russian may be the single largest birthday
  term on Google.
- **Telegram is the dominant discovery channel.** In a September 2026 survey of 1,411 adults (published
  2026-11-03), 86.1% used Telegram and Telegram channels were the top news source at 51.6%
  ([UzDaily](https://www.uzdaily.uz/en/telegram-and-television-lead-media-consumption-in-uzbekistan/)).
  Search is one channel among several. See §8.

### 3.3 Keyword tables

Legend:
- **G** = Google autocomplete (gl=uz); **G✓** = re-confirmed 2026-12-04
- **Y** = Yandex autocomplete (lr=10335). Uzbek-Latin **Y** tags are UNVERIFIED (the re-probe returned empty).
- **S** = seen on a live SERP, single snapshot, UNVERIFIED
- **P** = proposed, no demand evidence

**Uzbek Latin (primary)**

| Cluster | Phrases | Evidence | Target page |
|---|---|---|---|
| Song for a name | `<ism> ismiga qo'shiq(lar)` (Mushtariy, Sevinch, Dilnoza, Munira, Gulsanam, Muhammad, Shahzoda, Zilola, Kamola, Fotima, Dilnura, Umida, Madina, Malika, Feruza, Farangiz …); `qizlar ismiga qo'shiqlar` | G✓ (19+ names; 26 across hl values) | name pages §6.2 |
| Order | `ismga qo'shiq buyurtma qilish`, `ismli qo'shiq buyurtma` | S only (no autocomplete) | home, occasion hubs |
| Birthday song | `tug'ilgan kun qo'shiqlari`, `tug'ilgan kun tabrik qo'shiqlari`, `tugilgan kunga qoshiq`, `tugilgan kun uchun qoshiqlar` | G (Y UNVERIFIED) | `/tugilgan-kun` |
| Birthday greeting + recipient | `tug'ilgan kun tabrigi` + `onamga / dadamga / opamga / singlimga / dugonamga / sevgilimga / ayolimga / qizimga / akamga` | G✓ | recipient sections, `/onamga` |
| AI / create | `sun'iy intellekt qo'shiq yaratish`, `qo'shiq yaratish`, `bepul qo'shiq yaratish`, `ai qo'shiqlar`, `qo'shiq bot`, `tabrik bot` | G | home, FAQ |
| Occasions | `yangi yil tabriklari`, `8 mart tabriklari (onalar uchun)`, `navruz tabriklari`, `hayit tabriklari`, `to'y tabriklari`, `14 yanvar tabriklari` | G (not re-probed) | occasion hubs |

- **"tug'ilgan kun uchun qo'shiq", "ismga qo'shiq", "ismli qo'shiq" and "ismingizga qo'shiq" got no
  suggestion** (re-confirmed). People type "**`<Ism>` ismiga qoʻshiq**".
- For a given name, image and poem suggestions (rasm, sher, gullar) outnumber song suggestions.

**Uzbek Cyrillic** (not re-probed, UNVERIFIED)

| Phrases | Evidence |
|---|---|
| `туғилган кун табриги` (+ аёл кишига / эркак кишига / опамга / укамга / аёлимга / қиз болага) | G, Y |
| `туғилган кунга қўшиқлар мп3`, `тугилган кунингиз билан кушик мр3`, `тугилган кун табриги исмлар` | G |
| `исмига қўшиқ` | no suggestion |

**Russian**

| Cluster | Phrases | Evidence |
|---|---|---|
| Song as a gift | `песня на заказ` (+ по вашей истории / в подарок / на день рождения мужу / подруге / ии) | G✓ |
| Birthday song | `песня на день рождения` (+ маме / сестре / подруге / мужчине / дочери); `поздравление с днем рождения песня` | G, Y |
| Name song | `именная песня` (+ на заказ ✓ / с днём рождения ✓); `песня по имени` (mostly existing songs) | G✓ partly |
| Neural net | `песня нейросеть` (+ создать / бесплатно / по тексту); `нейросеть песня на день рождения`; `песня на заказ искусственный интеллект` | G, Y |
| Bilingual need | `поздравление с наврузом на узбекском языке`, `открытка с днем рождения на узбекском языке` | G (not re-probed) |

- "песня на день рождения по имени" got no suggestion (re-confirmed).

**English** (low priority for UZ): `happy birthday song with name`, `ai birthday song with name`,
`personalized birthday song`, `custom song gift` — all G.

**ES/PT:** not probed, and not live. Out of scope.

### 3.4 Seasonality calendar of occasions

The Trends index values are **UNVERIFIED** (read by eye, not reproduced). The dates are fixed or sourced.
"Page live by" is about 4–6 weeks before the peak, so the page can be indexed in time.

| Occasion | Date (2026–27) | Trends signal (12 mo, UZ) | Page live by | Bayram occasion key |
|---|---|---|---|---|
| **Yangi yil** | 31 Dec / 1 Jan | `yangi yil` = 100 (late Dec 2025); about 14 and rising on 2026-12-04 | **now** | `holiday` |
| Vatan himoyachilari kuni | 14 Jan | — | late Dec | `holiday` (professional day) |
| 14 fevral | 14 Feb | — | mid Jan | `love` |
| **8 Mart** | 8 Mar | `8 mart` ≈38; highest of the "tabrik" phrases over 5 years | **early Feb** | `holiday` |
| **Ramazon hayiti** | provisionally **9 Mar 2027** (one source says 11 Mar; official only once the Muslim Board announces it) ([OfficeHolidays](https://www.officeholidays.com/holidays/uzbekistan/eid-al-fitr); [Wikipedia](https://en.wikipedia.org/wiki/2027_in_Uzbekistan)) | `hayit` ≈75 (Mar 2026) | early Feb | `holiday` |
| **Navroʻz** | 21 Mar | `navruz` ≈19 | mid Feb | `holiday` |
| Qurbon hayiti | about 16–17 May 2027 (from the postcard research doc, ±1 day) | `hayit` ≈43 (late May 2026) | mid Apr | `holiday` |
| 9 May, Soʻnggi qoʻngʻiroq, 1 June, graduations | May–June | — | Apr | `holiday` / `kids` |
| Mustaqillik | 1 Sep | — | Aug | `holiday` |
| Toʻy season | year-round, strong in autumn (UNVERIFIED) | — | evergreen | `wedding` |
| Tugʻilgan kun, birth-month hooks ("Noyabr tugʻilganlar") | year-round | the base demand | evergreen | `birthday` |

- 8 Mart, Ramazon hayiti and Navroʻz fall **within about two weeks of each other in March 2027**. Plan one
  "March" content sprint, live by early February.
- **Blocklist, no festive promotion:** 31 Aug, 2 Sep, Ashura, taziya (from the postcard research).
- **Ustozlar kuni (1 Oct)** is a big card occasion, but the `teachers_day` occasion was **retired by the owner
  on 2026-11-26**. Do not build a page for it without asking (§11).

---

## 4. Competitors and what ranks

The Google rankings come from one Chrome snapshot on 2026-12-04 (gl=uz, pws=0, signed-in browser). A re-check
hit a CAPTCHA, so **every Google rank is UNVERIFIED**. One Yandex query was re-checked. The on-page facts
(titles, schema, sitemaps, prices) were re-fetched and CONFIRMED unless marked otherwise.

### 4.1 Who ranks, by query type

| Query type | Who holds it | Opening for Bayram |
|---|---|---|
| **Uzbek order intent** (`ismga qo'shiq buyurtma`, `ismli qo'shiq buyurtma`) | Google (UNVERIFIED): IG reels, small or old YT channels, classifieds, no real website. **Yandex (re-checked): #1 megaonlayn.uz, #2 uzsong.com, #3 muzgift.com/uz/blog/sovgaga-qoshiq**, then a YT video, TikTok, mysong.site/uz, songly.gift/uz | **Best opening on Google.** Harder on Yandex, where 3 real sites hold the top |
| **Uzbek "yaratish"** (`tug'ilgan kunga qo'shiq yaratish`, `sun'iy intellekt qo'shiq yaratish`) | the songly.gift / promli.com / homiwork.com network, plus songupai, 1min.ai, seapik, storiko | Hard: mass-localised generators |
| **Per-name** (`Nodira ismiga qo'shiq`, `madina ismiga qo'shiq`) | YouTube ×6, MP3 sites (uzhits, muzofond, muz.uz); an AI overview lists existing songs | Listen/download intent; needs a playable sample |
| **Uzbek family occasions** (beshik toʻyi, sunnat toʻyi, yubiley 63, qiz uzatish) | only one muzgift post found | Little competing content found (single snapshot, UNVERIFIED) |
| **Telegram bot** (`telegram bot qo'shiq yaratish`, `бот создать песню телеграм`) | t.me/easysongbot #1 (UNVERIFIED), vc.ru, sostav, habr | bot-page copy (§8) |
| **Russian** (`песня на день рождения с именем`, `персональная песня в подарок`, `песня с именем на заказ`) | about 15 RU AI-song sites (pesnii, podari-track, vasha-pesnya, musicwave, audioprivet, hotsound…), plus olx.uz and ozon.uz for "ташкент" | Crowded. Win the **Tashkent / Uzbek** angle, not generic RU |
| **Greeting cards** (`открытка с днем рождения на узбекском`) | Pinterest, IG, card sites | Not a target until postcards ship |

### 4.2 Competitor profiles

| Competitor | What it is | What it does that ranks | Price / offer | How Bayram beats it |
|---|---|---|---|---|
| **megaonlayn.uz** ("Dildan izhor") | Closest local direct competitor; Yandex #1 (CONFIRMED) | Server-rendered, 6-URL sitemap. Title "Shaxsiy qo'shiq buyurtma — ism bilan · Dildan izhor". H1 "Shaxsiy qo'shiq buyurtma qiling — ismi qo'shiqda yangraydi". H2s "Qanday ishlaydi? / Kimga sovg'a qilasiz? / Narxi". JSON-LD Organization, WebSite, Product, AggregateOffer, Offer, ContactPoint. `/onamga-qoshiq` adds FAQPage + BreadcrumbList | 29 000 soʻm (1 song), 39 000 (2 variants); 45-second free preview; Paynet / UZCARD / HUMO / Payme | Breadth: occasions × recipients × 3 languages; lyrics free before paying; 15 000 soʻm (§4.3). Faster delivery is a plausible edge but UNVERIFIED: Bayram's render time was not measured |
| **uzsong.com** | Shopify store; Yandex #2 (CONFIRMED) | ProductGroup/Product/Offer schema; `/products/bolangizga-atalgan-qoshiq` | 199 000 UZS; 10–12 h standard, +39k for 3–5 h, +99k for 1 h. "Human-made" is UNVERIFIED | Price; speed only once Bayram's render time is measured (UNVERIFIED) |
| **muzgift.com** (@MuzGiftBot) | Telegram bot with SEO content; Yandex #3 (CORRECTED from #2) | One Uzbek post, about 1,720 words, 11 H2s + FAQ, Article/FAQPage/Breadcrumb/Organization schema, 31-locale hreflang. Published 2026-11-15, modified 2026-12-04. Uzbek has only 4 URLs | 425 Stars | Several native uz + ru guides with real samples |
| **songly.gift / promli.com / homiwork.com** | Likely one operator: promli's menu cross-promotes the other two (legal entity UNVERIFIED) | `/{lang}/app/{type}/create/{slug}`. promli: 6,832 URLs = 122 × 56 locales. songly: 7,165 URLs / 41 locales. homiwork: 36,975 / 45. promli's Uzbek birthday page: H1 "Tug'ilgan kun qo'shiq generatori", about 2,090 words, WebApplication + Offer + FAQPage, 57 hreflang. songly H2s per recipient (Ona, Dada, Opa-singil, Aka-uka, Buvi, Bobo…) | generic text/image tools | A real sung song with the name, in soʻm, with local payment. Whether their Uzbek is machine-translated is UNVERIFIED |
| **mysong.site** | UGC gallery, also ranks with `/uz` on Yandex | 573 URLs: 481 `/song/{id}`, 50 `/author/`, occasion pages (`/pesnya-na-den-rozhdeniya`, `/pesnya-po-imeni`), Organization/SoftwareApplication/WebSite | — | Opt-in sample gallery only (§6.4) |
| **pesnii.com** (RU) | Recipient × occasion matrix | 392 URLs: 40 `/ideas/poluchatel/*`, 17 `/ideas/povod/*`, 157 blog. Service/Offer/Organization/WebSite + SearchAction, FAQPage | 2 free full previews, then 399 ₽ | Copy the matrix shape at small scale, localised to UZ |
| **musicwave.ai, hotsound.io** (RU) | Occasion landings | H1 "Именная песня на день рождения"; FAQPage, BreadcrumbList | — | — |
| **t.me/easysongbot** | Telegram bot | Indexable t.me page: og:title "Сонграйтер - создать песню и видео Suno", keyword-rich Russian description, "72 630 monthly users". It is **not** in the vc.ru listicle once claimed to support it (REFUTED) | — | Keyword-rich bot name and description (§8.2) |
| **YouTube per-name channels** | e.g. "Love Melodies 💖" (10.9K subs): "Yasmina uchun tug'ilgan kun qo'shig'i…", 2,144 views, 2025-10-14. "ISMLARGA QO'SHIQLAR": 35 subs, 3 videos about 6 years old | Exact-match titles | — | A Bayram YouTube channel of consented or demo name songs (§9.4) |
| **Classifieds** (olx.uz, birbir.uz, devor.uz, ozon.uz) | Rank for RU "на заказ ташкент" (UNVERIFIED) | — | — | List Bayram as a service; whether listings are free is UNVERIFIED |
| **Global** (suno.com: 2-URL sitemap; songfinch.com: 4,118 stories, 216 `/custom-gift/*`) | English SERP | — | — | Low priority |
| **Makon** (@makon_qoshiq, IG; orders via `t.me/qoshiq_zakaz_uz`) | Instagram seller, 9,798 followers; sister account @makon.zakaz_musiqa has reels at 956K, 649K and 1.3M plays | Uses the phrase **"Ismlarga maxsus qoʻshiq"** | about 50 000 soʻm "promo" | Keyword and hook evidence for §6.1, §9.4 (from `docs/research/competitor-instagram-ai-song-bots-2026-10.md`, 2026-10, not re-checked) |

**App stores and Russian-market name-song apps (UNVERIFIED, one-line note).** In the single `именная песня на
день рождения` (hl=ru) snapshot, Google's AI overview named **Voiser** (voiser.net also ranked organically) and
a Google Play app **"Birthday Song with Name"** (reported 4.3★ / 27,139 ratings, not re-checked). Russian
name-song demand is partly served by apps, so app-store search (ASO) is a channel Bayram does not occupy. Bayram
has no app; this is noted, not recommended.

### 4.3 Price positioning

| Product | Price | Note |
|---|---|---|
| **Bayram** | **15 000 soʻm per song** (`.env.example:299-315`; `config.py:257-260`; owner decision 2026-09-14) | Live price comes from the catalog API; not re-checked here |
| megaonlayn | 29 000 / 39 000 soʻm | free 45-second preview |
| uzsong | 199 000 soʻm + speed upsells | 10–12 h |
| muzgift | 425 Stars | |
| pesnii | 399 ₽ | 2 free previews |
| Makon (IG) | about 50 000 soʻm "promo" against a claimed 100–150k | from `CONVERSION_OPTIMIZATION_STRATEGY §2.6` |

If the live price is 15 000, Bayram is about 2× cheaper than megaonlayn and about 13× cheaper than uzsong.
**Put the price in the HTML** (§5.6), because the competitors do.

### 4.4 Patterns that win

1. Server-rendered pages with an exact-match Uzbek title and H1, visible price, "how it works" and an FAQ. Every
   competitor re-checked does this. **This is a prerequisite.**
2. A recipient × occasion hub structure: megaonlayn has 1 page, pesnii 57, songly has recipient H2s.
3. hreflang across languages.
4. A `sitemap.xml`. Every competitor checked publishes one.
5. Real examples: songs, galleries, YouTube.

**Instagram content evidence** (from the repo's October 2026 competitor research,
`docs/research/competitor-instagram-ai-song-bots-2026-10.md`, and `CONVERSION_OPTIMIZATION_STRATEGY §2.6`; not
re-checked in this pass):
- **Birth-month cards** ("Born in October" / "Noyabr tugʻilganlar") were the **only** hook to reach 1M plays.
- **Kinship terms** (husband, wife, daughter, mother-in-law) and common names beat rare names.
- Makon's phrase **"Ismlarga maxsus qoʻshiq"** is the seller vocabulary for the product.
- Uzbek willingness to pay peaks on **ota-ona** (parents) and **toʻy**.

These shape §6.1 (recipient H2s lead with kinship terms; a birth-month section on `/tugilgan-kun`), §6.2
(kinship pages before rare names) and §9.4 (birth-month and kinship reels).

---

## 5. Technical SEO plan for the site

### 5.1 Rendering: prerender the public pages, keep the app client-side

**Goal:** for every *public* URL, the raw HTML contains the H1, body copy, price, internal links, head tags and
JSON-LD. The app routes and the Telegram Mini App stay as they are.

**Recommended approach: build-time prerender with Vite SSR, served by `spa.py`.**

1. **Add an SSR entry**, e.g. `webapp/src/entry-server.tsx`, that exports `render(url, language)` and returns
   `renderToString(<App …/>)` for the public routes plus a head-tags object. Vite's SSR build
   (`vite build --ssr`) runs it in Node at build time.
2. **Add a post-build script** that iterates over a **public route manifest**: `/`, `/ru/`, `/en/`, the legal
   pages and each occasion page. For each, it writes `static/prerender/<path>/index.html` = shell + rendered
   body + head. The same manifest generates `sitemap.xml` (§5.5).
3. **Change `spa.py:76-90`:**
   - If the path is in the manifest, serve its prerendered file. Keep the per-request nonce substitution as it
     is today.
   - Else, if the path is a known app route (`/yangi`, `/tolov`, `/kirish`, `/qoshiqlarim`, `/qoshiq/*`,
     `/o/*`), serve the shell with `X-Robots-Tag: noindex`.
   - Else, return **404** with the shell, `X-Robots-Tag: noindex` and a "not found" view.
4. **Client side:** `main.tsx:13-28` hydrates the web landing with `hydrateRoot`. When `platform.kind ===
   "telegram"` (`platform/index.ts:19-22`), it keeps `createRoot`, so MiniAppHome replaces the prerendered
   Landing (`App.tsx:69-76`). Crawlers always get the web variant, which is correct.
5. **Price:** bake the catalog price into the prerender at build time, using the same config value as the
   catalog API, and keep the live fetch as a refresh. No more "—" in the HTML.
6. **Mini App flash (must be solved, not just noted).** Under step 4, a Telegram user opening `/` first sees
   the prerendered **Landing** HTML, and only after JS boots does `createRoot` swap in MiniAppHome. The Telegram
   launch data arrives in the URL **hash** (`tgWebAppData…`), which the server never sees, so the server cannot
   choose the right variant. Two fixes; pick one:
   - **(a) Hide `#root` until platform detection runs.** A tiny inline `<script>` in the head checks
     `location.hash` for Telegram launch params and adds a class (e.g. `html.tg`) that hides the prerendered
     body; the app removes it after mount. The CSP is nonce-based (`script-src 'self' …`, per-response nonce
     substituted by `bayram.http.shell`), so this inline script **needs the per-response nonce** — today the
     nonce is used for styles only (`style-src 'nonce-…'`), so `script-src` would have to gain the nonce too.
     That is a CSP change; review it as one.
   - **(b) Give the Mini App its own, non-prerendered launch path**, e.g. `/ilova`, served as the bare shell with
     `noindex`, and point the BotFather Main Mini App URL and the menu button (`src/bayram/bot/miniapp_menu.py`)
     at it. No inline script and no CSP change; `startapp` links keep working because they open the Main Mini
     App URL. This is the simpler option and is **recommended**, subject to checking that existing
     `t.me/bayram_uzbot?startapp=…` links (`App.tsx:33-53`) still resolve.
7. **SSR safety.** `renderToString` runs in Node, where `window` and `localStorage` do not exist. The initial
   language read (`initialLanguage()` → `languageStore.get()`, `webapp/src/app/AppContext.tsx:53-57`;
   `storage.ts:42-44`) and the platform detection (`platform/index.ts:19-22`) must be guarded
   (`typeof window !== "undefined"`) or receive the language from the route during prerender. Expect the same
   for any other module-level browser access found when the SSR build first runs.

**Alternative, lighter but weaker:** use the existing **share-page pattern** (`routers/share.py` server-fills
`share.html`) for public pages. A Jinja-style template per route would fill the head tags and a static `<main>`
with the copy, and React would mount over it. This is less code but duplicates copy between the template and
the React components. Choose it only if a Node SSR step in the build is unwelcome.

**Edge caching caveat (inference).** The HTML is `no-store` and carries a per-request CSP nonce, so Cloudflare
cannot cache it (`cf-cache-status: DYNAMIC`). That is acceptable for SEO. If the prerendered pages should be
edge-cached later, the public pages need a hash-based CSP instead of a nonce. That is a security decision;
leave it as is for now.

**Do not** adopt Next or Remix for this. The site is about 10 routes, and a prerender step reuses the existing
Vite + FastAPI layout.

### 5.2 Status codes, redirects, indexing controls

| Item | Today | Target | Where |
|---|---|---|---|
| `http://bayrambot.uz/` | 200, no redirect | 301 → https | Cloudflare "Always Use HTTPS" (owner dashboard) |
| HSTS | absent | `Strict-Transport-Security: max-age=31536000` (add `includeSubDomains` only after checking every subdomain) | Cloudflare edge or `http/security_headers.py` |
| Unknown path | 200 shell | 404 + noindex | `spa.py:76-90`, `router.tsx:94` |
| Trailing-slash variants (`/qoshiqlarim/`) | 200 duplicate | 308 to one form; pick trailing slash for language folders (`/ru/`) and none for pages | `spa.py` |
| App routes | indexable | `X-Robots-Tag: noindex` (not robots Disallow, so the noindex is seen) | `spa.py` |
| `/g/<code>` | Disallow **and** noindex | **Remove `Disallow: /g/`, keep the noindex header and meta.** That is the stronger guarantee against URL-only listings, and it also lets preview bots read the generic OG card, as the PLAN wanted (`docs/product/WEB_AND_MINI_APP_PLAN.md` §5.1, `GET /g/{code}` row). Google's 2026-10-26 guidance accepts noindex as the default for shareable pages ([SEJ](https://www.searchenginejournal.com/google-indexing-advice-shareable-pages-spam-guide/)) | `bayrambot.uz.caddy:34-42` |
| `/assets/*` 404 | cached for a year, immutable | `no-store` or a short max-age on 404 | `security_headers.py:62-69` |
| `/favicon.ico` | 200 HTML | a real icon | `webapp/public` |
| `/llms.txt` | 200 HTML | 404 until written (§7.2) | `spa.py` |
| Validators on public HTML | no `ETag`, no `Last-Modified`, no `Vary` (LIVE) | prerendered pages send `Last-Modified` (the build or copy date) and a **weak** `ETag` (`W/…`, because the per-response nonce changes the bytes) computed from the body before nonce substitution, and answer `If-Modified-Since` / `If-None-Match` with 304. Add `Vary: Accept-Encoding` | `spa.py` |

Also fix the stale `Disallow: /` text in `feat/web-app: docs/deployment/13-webapi.md` §4 (two places).

### 5.3 URL and language structure

Use subfolders on one domain, as Google recommends (subdirectories are "Easy to set up" and "Low maintenance";
use separate URLs, no IP-based adaptation, no auto-redirect)
([source](https://developers.google.com/search/docs/specialty/international/managing-multi-regional-sites)):

```
/                      uz-Latn (primary; keeps the URL already printed on Instagram videos)   hreflang="uz"  + x-default
/ru/                   Russian (Tashkent register)                                            hreflang="ru"
/en/                   English                                                                hreflang="en"
/uz-cyrl/              Uzbek Cyrillic — home + birthday hub in wave 1, the rest on demand     hreflang="uz-Cyrl"
/es/ /pt/              only once ES/PT are live and have native copy                          hreflang="es" / "pt"
```

- **Occasion pages are nested per language**, with native slugs: `/tugilgan-kun`, `/ru/pesnya-na-den-rozhdeniya/`,
  `/en/birthday-song/`. Each page lists itself and all its alternates, reciprocally. "If two pages don't both
  point to each other, the tags will be ignored." Region-only codes are invalid, so do not use `ru-UZ` as a
  bare country, and do not add `-UZ` to `ru` at all
  ([localized versions](https://developers.google.com/search/docs/specialty/international/localized-versions)).
- **Put hreflang in the sitemap** (the three methods are equivalent; the sitemap is easiest to keep in sync), and
  mirror it in `<link rel="alternate">` in the prerendered head.
- **Language switcher:** replace the `<button>`s at `Header.tsx:156-165` with `<a href>` to the equivalent URL.
  The URL becomes the source of truth for language. `localStorage["language"]` (`AppContext.tsx:53-57`) only
  remembers a preference for the app routes and **never redirects** a public URL.
- **Set `<html lang>` per page at prerender time:** `uz`, `ru`, `en`, `uz-Cyrl`. Today it is client-only
  (`AppContext.tsx:109`).
- **Why `/` for uz rather than `/uz/`:** the root already exists, is printed in marketing ("bayrambot.uz ·
  15 000 soʻm"), and Uzbek is the primary market. The off-page pass suggested `/uz/` with `/` as a picker. That
  is equally valid, but it costs a redirect or a thin picker page. **Choose before the first sitemap
  submission and do not change it afterwards.**
- **Slugs:** ASCII, hyphenated, no apostrophes (the 2027 alphabet change, §3.2). Keep app-route slugs as they
  are.
- **Why `/uz-cyrl/` is in wave 1, not deferred.** The earlier draft deferred it until demand showed. Two facts
  argue against waiting: the (UNVERIFIED, by-eye) Trends reading puts `тугилган кун` at ≈19 against
  `tug'ilgan kun` at ≈25, i.e. the same order of magnitude; and the web already ships `uz_cyrl` copy
  (`webapp/src/i18n/index.ts:8, 19, 27`, mapped to `uz-Cyrl`), so the home page costs little more than a route.
  Scope it to the **home page and the `/uz-cyrl/tugilgan-kun` hub** only; expand from GSC/Wordstat data.
  - **Spelling in Cyrillic body copy:** use the correct `ғ/ў/қ/ҳ` forms in titles and H1s, and also include the
    plain-letter forms people type (`г/у/к/х`: `тугилган кун`, `кушик`, `табриги`) naturally in body text and
    the FAQ, matching the autocomplete evidence in §3.2 (itself not re-probed, UNVERIFIED). Do not keyword-stuff
    both forms into one sentence.
- **Split the i18n bundle:** load one catalogue per language (dynamic `import()` in `i18n/index.ts`) instead of
  all four (about 73 KB raw).

### 5.4 Metadata per page

Prerender writes these into the head of every public page:

| Tag | Rule | Example (`/`) |
|---|---|---|
| `<title>` | ≤ about 60 chars, keyword first, brand last | `Ismli qoʻshiq buyurtma — tugʻilgan kun qoʻshigʻi · Bayram` |
| meta description | ≤ about 155 chars, price + differentiator | `Yaqiningiz ismi kuylangan shaxsiy qoʻshiq: tugʻilgan kun, toʻy, yubiley. Matn bepul, faqat yozuv uchun 15 000 soʻm.` |
| canonical | absolute, self-referencing, https, apex | `https://bayrambot.uz/` |
| hreflang | all alternates + `x-default` | §5.3 |
| `og:title/description/url/image/locale`, `og:type=website` | a per-language OG card (1200×630) carrying the brand robot | reuse the `share-card-v1.png` style, but **not** the recipient-free "Siz uchun…" share copy |
| `twitter:card=summary_large_image` | | |
| `<link rel=icon>`, `apple-touch-icon`, `manifest.webmanifest` | from `robot-96-v1.png` / `robot-480-v1.jpg`, or `brand/Logo-Bot.png`. **Not** the retired magenta SVG | |
| `theme-color` | keep `#00163A` | |

A delivery-time claim (e.g. "Bir necha daqiqada") is deliberately **left out** of the example. Bayram's render
time was not measured in this pass, and the competitor speed comparison is UNVERIFIED. Add it only once the
time is measured (§11.1).

- **Russian title example (`/ru/`):** `Песня с именем на заказ — на день рождения, свадьбу · Bayram`. Tashkent
  Russian; no "незабываемые эмоции" or "магия" (brand rule).
- **Brand rules for all copy:**
  - "Bayram" stays in Latin script and untranslated, in every language.
  - Never imply that "bayram" means birthday.
  - Don't put the bare word "bayram" on the same screen as the brand name. Write "8 Mart, Navroʻz, Hayit"
    instead.
  - No QA register such as "ismi toʻgʻri aytiladi".

**H1 copy.** Keep the emotional line, but demote it to a subtitle, and give the H1 the query.
- `/` H1: "Ismingiz kuylangan qoʻshiq — tugʻilgan kun, toʻy va har qanday sana uchun". Subtitle: the current
  "Siz yaxshi koʻrgan odam hali…".
- `/ru/` H1: "Песня с именем близкого человека — в подарок на день рождения, свадьбу, юбилей".

#### 5.4.1 Link previews in Telegram, Instagram and WhatsApp in-app browsers

Most traffic is mobile and in-app: 79–83% of mobile traffic is Android, much of it arrives through the
**Instagram in-app browser**, and Instagram is the dominant network (`docs/product/WEB_AND_MINI_APP_PLAN.md`
§1, §3.3; doc figures, not re-verified). The link is usually first seen as a **preview card** in a chat, not as a
search result, so the OG tags above matter as much as the title.
- **Test previews** of `/`, `/ru/` and one hub after shipping, by pasting the URL into a Telegram chat, an
  Instagram DM and WhatsApp. Check the title, description, image (1200×630) and that no "—" placeholder or empty
  description shows.
- **Refresh Telegram's cached preview.** Telegram caches link previews; the shell-only preview of
  `bayrambot.uz` seen since 2026-12-03 may persist after the OG tags ship. **@WebpageBot** is the tool commonly
  used to force a refresh (UNVERIFIED; not in the research passes). Other apps' caches (Meta's sharing
  debugger for Instagram/WhatsApp) are likewise UNVERIFIED as refresh routes here.
- **Telegram Instant View** for the §6.5 guides (an IV template would render articles inside Telegram) is worth
  assessing later. Whether IV is still open to new templates and whether it helps discovery are UNVERIFIED.

### 5.5 robots.txt and sitemap

**Proposed robots.txt** (Caddy, `bayrambot.uz.caddy:34-42`):

```
User-agent: *
Disallow: /m/
Disallow: /o/
Disallow: /api/

# Content-Signal: search=yes, ai-input=yes, ai-train=<owner decision>   (optional, preference only — §7.1)

Sitemap: https://bayrambot.uz/sitemap.xml
```

- `/g/` is dropped in favour of noindex (§5.2).
- App routes are handled by noindex, not Disallow.
- No per-bot groups are needed while `*` allows everything. If a per-bot group is ever added, that bot stops
  reading the `*` group. Watch for that if Cloudflare managed robots.txt is turned on, because it prepends
  its own groups.

**sitemap.xml** is generated at build time from the public route manifest (§5.1):
- one `<url>` per public page per language
- `<xhtml:link rel="alternate" hreflang>` for every alternate, plus `x-default`
- a `<lastmod>` taken from the copy's git date

Serve it as `application/xml` from FastAPI or as a static file. Never add `/g/`, `/qoshiq/` or app routes.

### 5.6 Structured data (JSON-LD, in the prerendered HTML)

| Page | Types | Notes |
|---|---|---|
| `/` (each language) | `Organization` (name "Bayram", url, logo, `sameAs`: `https://t.me/bayram_uzbot`, the Instagram profile, YouTube and the Telegram channel once they exist; contactPoint with the support handle), `WebSite` (name, url, `inLanguage`) | `sameAs` is a recommended Organization property ([Google](https://developers.google.com/search/docs/appearance/structured-data/organization)). **Disambiguation matters: "Bayram" is a common word and a common name** |
| `/` and occasion pages | `Product` or `Service` with `Offer` (`price: 15000`, `priceCurrency: UZS`, `availability: InStock`) | megaonlayn and uzsong both mark up UZS offers |
| occasion pages | `BreadcrumbList`, `FAQPage` (only for a visible FAQ), `VideoObject` / `AudioObject` for embedded samples | **FAQ rich results were discontinued in Google Search from 2026-05-07** ([FAQPage doc](https://developers.google.com/search/docs/appearance/structured-data/faqpage)). Keep the FAQ *content*; the markup is optional and harmless |
| `/` | `HowTo` is optional for the 3-step "Qanday ishlaydi" (`Landing.tsx:118-135`) | Low value |

- **No `AggregateRating` from our own testimonials.** Self-served reviews are ineligible for star snippets
  ([review snippet](https://developers.google.com/search/docs/appearance/structured-data/review-snippet)).
- Google says structured data "isn't required for generative AI search". It is still useful for rich results
  and for entity clarity ([AI guide](https://developers.google.com/search/docs/fundamentals/ai-optimization-guide)).

### 5.7 Performance

1. Prerendering (§5.1) fixes LCP, which today waits on JS. The H1 paints from HTML.
2. Route-level code splitting: `React.lazy` for the wizard, checkout, player and library. Landing visitors
   should not download them.
3. Load one i18n catalogue per language (§5.3).
4. Fonts: import only the `latin`, `latin-ext` and `cyrillic` Nunito subsets (drop Vietnamese), and
   `<link rel=preload>` the woff2 for the page's script.
5. Hero: serve `robot-480-v1.jpg` as WebP or AVIF with `srcset`, add `fetchpriority="high"`, and keep the
   explicit width and height.
6. Images get alt text where they carry meaning (the logo: `alt="Bayram"`). Sample-song covers get descriptive
   alt text.

**Who the pages are for.** 79–83% of mobile traffic in Uzbekistan is Android, much of it inside the Instagram
in-app browser (`docs/product/WEB_AND_MINI_APP_PLAN.md` §3.3; not re-verified). Optimise for a low-end Android
phone on mobile data, not a desktop.

**Core Web Vitals: take a baseline; there is no field data.**
- Neither the passes nor this document measured CWV. **CrUX will have no field data** for a domain live since
  2026-12-03, so Search Console's CWV report will be empty for weeks. Use lab data first.
- **Baseline now, and after each of §5.1 and §5.7 items 2–5:** PageSpeed Insights (mobile) and Lighthouse
  (mobile preset) on `/`, and on the first hub once it exists. Record LCP, **INP** (Lighthouse reports TBT as the
  lab proxy) and **CLS**, not LCP alone.
- **Test profile:** a low-end Android device or Chrome DevTools emulation (mid-tier Android, 4× CPU slowdown,
  "Slow 4G"), and one real run inside the Instagram in-app browser.
- **Targets:** the standard "good" thresholds, LCP < 2.5 s, INP < 200 ms, CLS < 0.1, at the 75th percentile,
  on 4G. (Thresholds are Google's published CWV definitions; not re-fetched in this pass, so cite them from
  web.dev when the baseline is written up.)
- **After prerender the hero image becomes the LCP element:** the 89 KB `robot-480-v1.jpg`. Item 5 above
  (WebP/AVIF, `srcset`, `fetchpriority="high"`, explicit size) is therefore the main LCP lever once the HTML is
  real. Preload it if the H1 is not the LCP element.
- **INP risk:** hydrating a 109 KB-br bundle on a low-end phone. Route splitting (item 2) and per-language
  catalogues (item 3) are the INP levers.

### 5.8 Yandex specifics (research list, all UNVERIFIED)

Yandex is about 17–29% of UZ search (§3.1) and powers "Search with Alice" (§7.3). None of the points below was
researched in the passes; each is a known Yandex topic to check against current Yandex Webmaster help before
acting. All are **UNVERIFIED**.
- **Commercial ranking factors on transactional queries.** Yandex is widely reported to reward visible price,
  payment methods, contacts and legal details (company name, tax ID, offer/terms) on commercial pages.
  For Bayram that argues for the price, the rails, the support handle and the legal entity in the HTML of every
  hub, not only on `/biz-haqimizda`.
- **`Clean-param` in robots.txt** (a Yandex-only directive) to collapse `?step=`, `?start=` and `utm_*`
  parameters, e.g. `Clean-param: step&start&utm_source&utm_medium&utm_campaign`. Google ignores it; canonical
  tags remain the Google mechanism. Syntax to confirm against Yandex help before adding.
- **The site quality index (ИКС)** shown in Yandex Webmaster: a reported measure of site popularity. Track it;
  do not optimise for it directly.
- **How much JavaScript Yandex renders.** Yandex has documented some JS rendering, but how fully and how often
  is unknown here. §5.1 makes the question moot for public pages.
- **`Last-Modified` / `If-Modified-Since`.** Yandex help has long recommended conditional responses so its
  robot can skip unchanged pages. The site sends no validators today (§2.8); the §5.2 row fixes that.
- **Yandex Metrica and behavioural factors.** Whether installing Metrica feeds behavioural ranking signals is
  UNVERIFIED and disputed; see §10.2 for the analytics choice, which should not be made on this basis alone.
- **Wordstat** needs a logged-in Yandex account (§3.1); getting access is an owner action.

---

## 6. Content plan

### 6.1 Occasion and recipient hubs (the core)

**Template** for each page, per language:
- H1 matching the query
- a unique introduction of 150–300 words, written natively, not translated boilerplate. Google warns that
  translating only the boilerplate is "a bad user experience".
- 3–6 **real sample songs** with lyrics as text
- "Qanday ishlaydi" in 3 steps
- the price in soʻm and how payment works (web: card via Rahmat; bot: Payme, checkout.uz, Rahmat)
- an FAQ written as natural questions
- one CTA to `/yangi` with the occasion preselected, plus a bot link `t.me/bayram_uzbot?start=web_<slug>_<lang>`
  - **Design the CTA for the Telegram-login wall.** The web has no guest checkout: the buyer must sign in with
    Telegram at the pay step, and the web takes Rahmat card payments only (`docs/decisions/DECISIONS.md` D30).
    An organic visitor from a hub meets that wall after writing lyrics. Say it up front next to the CTA ("Toʻlov
    Telegram orqali kirib, bank kartasi bilan"), and offer the bot link as an equal second CTA for visitors who
    already have Telegram open. See the funnel risk in §10.2.
- footer links to the sibling hubs (the "SEO occasion links" of `docs/product/WEB_AND_MINI_APP_MOCKUP_SPEC.md`
  §B W-1, item 8)

**Build order and slugs.** Wave 1 is uz + ru, about 12 pages.

| # | uz slug / H1 | ru slug / H1 | Why now |
|---|---|---|---|
| 1 | `/yangi-yil` — "Yangi yil tabrik qoʻshigʻi — ismi bilan" | `/ru/pesnya-na-novyj-god/` — "Новогодняя песня-поздравление с именем" | Peak in 4 weeks |
| 2 | `/tugilgan-kun` — "Tugʻilgan kun qoʻshigʻi — ismi bilan, buyurtma" | `/ru/pesnya-na-den-rozhdeniya/` — "Песня на день рождения с именем" | Year-round base; largest cluster |
| 3 | `/onamga` — "Onamga qoʻshiq — tugʻilgan kun va 8 Mart uchun" | `/ru/pesnya-mame/` — "Песня маме в подарок" | Mother is the top theme in the channel-video brief; megaonlayn's only hub |
| 4 | `/toy` — "Toʻyga qoʻshiq — kelin-kuyov ismi bilan" | `/ru/pesnya-na-svadbu/` — "Песня на свадьбу в подарок" | Willingness to pay peaks on toʻy and parents (`CONVERSION_OPTIMIZATION_STRATEGY §2.6`) |
| 5 | `/8-mart` — "8 Mart tabrik qoʻshigʻi — onaga, opaga, ayolga" | `/ru/pesnya-na-8-marta/` | Live by early Feb |
| 6 | `/hayit` — "Hayit tabrigi — ismli qoʻshiq" | (uz only at first) | Live by early Feb |
| 7 | `/navruz` — "Navroʻz tabrik qoʻshigʻi" | `/ru/pozdravlenie-s-navruzom/` (bilingual-need query) | Live by mid Feb |
| 8 | `/yubiley` — "Yubiley qoʻshigʻi — 50, 60, 63, 70 yosh" (muchal 63 is a local occasion) | `/ru/pesnya-na-yubilej/` | Little competing content found (single snapshot, UNVERIFIED) |
| 9 | `/beshik-toyi`, `/sunnat-toyi` | — | Little competing content found (single snapshot, UNVERIFIED); uz only |
| 10 | `/sevgi-izhori` (occasion `love`; 14 Feb) | `/ru/pesnya-lyubimoj/` | Feb |
| 11 | `/bolalar-uchun` (occasion `kids`) | `/ru/pesnya-dlya-rebenka/` | Channel brief theme "for a child" |
| 12 | `/hazil` (occasion `prank`, a friendly roast) | — | Differentiator |

**Recipient sections inside hubs, not separate pages.** On `/tugilgan-kun`, use H2s per recipient: onamga,
dadamga, opamga, singlimga, akamga, ayolimga, sevgilimga, dugonamga, qizimga, oʻgʻlimga. These match the G✓
recipient modifiers. This mirrors songly's H2 structure without multiplying URLs. Split a recipient into its own
page (as with `/onamga`) only when GSC shows impressions for it.
- Lead with **kinship terms** (ona, ota, er, xotin, qiz, kelin/qaynona): in the October 2026 Instagram research,
  kinship terms beat names, and willingness to pay peaks on parents and toʻy (§4.4).
- Add a **birth-month section** to `/tugilgan-kun` ("Dekabrda tugʻilganlar uchun qoʻshiq"), rotated monthly:
  birth-month cards were the only Instagram hook to reach 1M plays (§4.4). Whether birth-month phrases have
  *search* demand is UNVERIFIED; treat it as a hook for social traffic landing on the hub.
- Use the seller vocabulary **"ismlarga maxsus qoʻshiq"** (Makon, §4.2) in intro copy, since it is how the
  market already describes the product.

**Wave 1 also includes uz-Cyrl** `/uz-cyrl/` home and `/uz-cyrl/tugilgan-kun` (§5.3).

**Wave 2 (EN, then more uz-Cyrl):** EN copies of hubs 2–4 only. Further Uzbek Cyrillic hubs are added when
Wordstat or GSC show demand for them.

**Genre pages** (Oʻzbek estradasi, Oʻzbek xalq ohangi, Shashmaqom, Retro estrada, Pop, Hip-hop, Rok, Akustik
ballada, Raqs elektronikasi, Jaz launj): **one** page, `/uslublar`, with a sample per genre, not 10 thin pages.
Shashmaqom and xalq ohangi are culturally distinctive and worth sections with real text. There is no keyword
evidence for genre queries (UNVERIFIED), so this is a support page.

### 6.2 Name pages, with thin-content safeguards

**Demand:** `<Ism> ismiga qoʻshiq` is real (G✓, 19–26 names). The SERP intent is **listen or download**: an AI
overview lists existing songs, then YouTube and MP3 sites (single snapshot, UNVERIFIED).

**Risk.** Google's spam policies define doorway abuse ("substantially similar pages that are closer to search
results than a clearly defined, browseable hierarchy") and scaled content abuse ("many pages … generated for the
primary purpose of manipulating search rankings … no matter how it's created", explicitly including generative
AI "without adding value") ([spam policies](https://developers.google.com/search/docs/essentials/spam-policies);
scaled content abuse introduced 2024-03-05, [blog](https://developers.google.com/search/blog/2024/03/core-update-spam-policies)).
A template that differs only by the name, multiplied by occasion × language × script, fits both.

**Safeguards (all required):**
1. **A real playable sample of that name sung**, generated once and cached. This costs generation credits, so
   it needs explicit owner approval with count and cost, per the no-paid-probes rule.
2. **Name-specific content:** meaning and origin, Latin and Cyrillic spellings, variants (Madina / Madinaxon),
   and a pronunciation note. This is where Bayram's "the name sung the way their mother says it" positioning
   becomes real text.
3. **Start with about 30 names that have autocomplete evidence**, and grow only from GSC and Yandex impressions.
   Long-tail names go on one `/ismlar` directory page or stay `noindex`.
4. **One page per name**, e.g. `/ism/madina`, with hreflang to `/ru/imya/madina/` only if the RU copy is
   genuinely different. Do not create name × occasion × relationship × script pages.
5. **Privacy:** names come from a public demand list, **never** from customer orders (recipient names must
   never be searchable; `WEB_AND_MINI_APP_PLAN §6`).
   - **The sample song on a name page must never be a real customer render**, not even with the name changed
     or the lyrics edited. A customer render carries a real sender's story, occasion and often family details;
     changing the name does not anonymise it. Name-page samples are generated in-house for that name, with
     in-house lyrics.
   - Legal review items for name pages are listed in §6.4.1.
6. Expect fewer clicks than impressions, because AI overviews already answer "list songs named X".

The name ladder is cheaper and more effective as **YouTube/Shorts and Instagram** content first (§9.4), with web
name pages following once samples exist.

### 6.3 FAQ (on `/` and each hub)

These are answer-first, quotable statements of fact, which is what both GEO research and users need (§7.3).
Uzbek examples:
- **"Qoʻshiq qancha turadi?"** — "Bitta qoʻshiq 15 000 soʻm. Matnni bepul oʻqib, tahrirlaysiz; pul faqat yozib
  olish uchun toʻlanadi."
- **"Qoʻshiq qancha vaqtda tayyor boʻladi?"** — the measured figure (UNVERIFIED here; measure first).
- **"Qaysi tillarda?"** — oʻzbek (lotin va kirill), rus, ingliz. The interface and song languages are chosen
  separately.
- **"Qanday uslublar bor?"** — the 10 genres; voice: ayol, erkak, duet.
- **"Oʻz matnimni yozsam boʻladimi?"** — yes, "✍️ Oʻz matnim".
- **"Qanday toʻlayman?"** — web: bank card via Rahmat; Telegram bot: Payme, checkout.uz, Rahmat. Only list the
  rails that are actually switched on in prod (UNVERIFIED which).
- **"Qoʻshiq kimga tegishli? / Sunʼiy intellekt bilan yaratilganmi?"** — honest AI disclosure, including that AI
  output may not attract copyright (SCOPE_OF_WORK legal constraint).
- **"Taniqli xonanda ovozida boʻladimi?"** — no. No celebrity voice impersonation.

Russian examples: «Сколько стоит песня?», «За сколько минут будет готова?», «Можно ли со своим текстом?», «Как
оплатить картой Uzcard или Humo?».

### 6.4 Example songs: a curated public tier, not `/g/`

- `/g/` pages stay **noindex** (privacy, and Google's 2026-10-26 shareable-page guidance).
- For SEO value, build a separate, curated set at `/namunalar/<slug>` (`/ru/primery/<slug>/`), limited to 50–200
  songs:
  - explicit opt-in from the sender (ideally also the recipient), or in-house demo names
  - moderated before indexing
  - lyrics as text, genre, occasion, and a "make one like this" CTA
- This conflicts with existing privacy positions, so it needs an **owner decision recorded in
  `docs/decisions/`**. mysong.site (481 indexed songs) and Songfinch (4,118 stories) show the pattern works.
  Bayram should do it at curated, not mass, scale.
- **Until samples are cleared, the hubs have no audio.** This is the single biggest content blocker. The landing
  carousel was skipped for the same reason (`Landing.tsx:32-35`).

#### 6.4.1 Legal and consent checks for public songs and name pages (for legal review, all UNVERIFIED)

None of these was researched in the passes. They are listed so that the owner's decision in §6.4 and the
name-page build in §6.2 go through legal review first. Every item is **UNVERIFIED** and needs a lawyer or a
primary source, not this document.
- **Uzbekistan's personal-data law** (Law No. ZRU-547 "On personal data", 2019) and its reported
  **data-localisation requirement** for citizens' personal data. It affects (a) any public page carrying a real
  person's name, voice or story, and (b) the analytics choice in §10.2 if a tool stores identifiable data of UZ
  users outside Uzbekistan.
- **Minors.** The `kids` occasion means children's names and sometimes children's details. A public sample for
  `kids` should use in-house demo names only; real children's songs should never be published, consent or not,
  unless a lawyer says otherwise.
- **Commercial-use rights of the generation vendors** (ElevenLabs, Gemini Lyria, any fallback engine) for
  publicly published samples, including use in marketing and on YouTube. Check each vendor's current terms
  for the plan actually in use.
- **Consent records.** For any customer-sourced sample: who consented (sender and, ideally, recipient), to what
  (which URL, which channels), when, and how to withdraw. Store the record with the sample; removing a sample
  must also remove it from the sitemap and request de-indexing.
- **Cookie and analytics consent** on the public pages, whatever tool §10.2 picks.
- **Advertising-law language requirements** for the Uzbek copy (whether advertising must carry a state-language
  version, and in which script). This affects ru-only pages and ads.
- The existing SCOPE_OF_WORK constraints still apply: AI disclosure, no celebrity voices, no undisclosed
  affiliate placement.

### 6.5 Blog and guides (wave 3)

These are greeting-text guides that catch the large "tabrik" text intent and point to the song:
- "Tugʻilgan kun tabriklari onaga — 20 ta matn va qoʻshiq"
- "Toʻyga qanday qoʻshiq sovgʻa qilish mumkin"
- "8 Mart tabriklari: onaga, ustozga, hamkasbga"
- Russian: «Поздравление с Наврузом на узбекском языке — тексты и песня»

Muzgift ranks Yandex #3 with **one** 1,720-word Uzbek post (Article + FAQ schema). Bayram can publish 5–10 native
ones. Volumes are UNVERIFIED; Wordstat should decide the order.

### 6.6 Trust pages

- `/biz-haqimizda` (about + contacts): Tashkent, the legal entity, the support Telegram handle and the phone as
  **text**. Yandex region moderation requires prominent text contacts (§10.1).
- `/narx` (pricing).
- `/matbuot` (press kit: logo, screenshots, consented samples, boilerplate, contact).
- The existing `/shartlar` and `/maxfiylik`.

---

## 7. LLM-SEO / GEO plan

### 7.1 Crawler policy

| Agent | Owner | Purpose | robots.txt honoured? | Bayram policy | Source |
|---|---|---|---|---|---|
| Googlebot | Google | Search, AI Overviews, AI Mode (renders JS) | yes | **Allow** | common knowledge; AI features use the Search index per the [AI guide](https://developers.google.com/search/docs/fundamentals/ai-optimization-guide) |
| Google-Extended | Google | Token for Gemini training and non-Search grounding; does **not** affect Search or AI Overviews | yes | Owner choice (allow recommended) | [Google](https://developers.google.com/crawling/docs/google-extended) |
| Bingbot | Microsoft | Bing, Copilot grounding, one of ChatGPT's sources | yes | **Allow** | common knowledge (robots honouring); Copilot via [Bing AI Performance](https://blogs.bing.com/webmaster/February-2026/Introducing-AI-Performance-in-Bing-Webmaster-Tools-Public-Preview); ChatGPT link is secondary ([Peec](https://docs.peec.ai/research/chatgpt-search-result-providers)) |
| YandexBot | Yandex | Search | yes | **Allow** | common knowledge; Alice answers come from the Yandex index ([Yandex](https://yandex.ru/support/webmaster/en/alice)) |
| YandexAdditional / YandexAdditionalBot | Yandex | Opt-out switch for "Search with Alice" answers | yes | **Do not disallow** | [Yandex](https://yandex.ru/support/webmaster/en/alice) |
| OAI-SearchBot | OpenAI | ChatGPT search | yes (about 24 h to apply) | **Allow** | [OpenAI](https://developers.openai.com/api/docs/bots) |
| ChatGPT-User | OpenAI | user-initiated fetch | "may not apply" | **Allow** | same |
| GPTBot | OpenAI | training | yes | Owner choice (allow recommended) | same |
| Claude-SearchBot | Anthropic | search indexing | yes | **Allow** | [Anthropic](https://support.claude.com/en/articles/8896518-does-anthropic-crawl-data-from-the-web) |
| Claude-User | Anthropic | user fetch | yes | **Allow** | same |
| ClaudeBot | Anthropic | training | yes | Owner choice | same |
| PerplexityBot | Perplexity | search, not foundation-model training | yes | **Allow** | [Perplexity](https://docs.perplexity.ai/guides/bots) |
| Perplexity-User | Perplexity | user fetch | "generally ignores" | Allow | same |
| Applebot / Applebot-Extended | Apple | search ("may render") / training token | yes | Allow / owner choice | [Apple](https://support.apple.com/en-us/119829) |

- **The training tokens are the owner's choice.** For a small brand that wants models to know it exists,
  allowing them is the usual pick.
- **Russian-language AI assistants are not covered by this table (UNVERIFIED gap).** For Russian-language
  answers in Uzbekistan, users may ask **GigaChat** (Sber), **YandexGPT / Alice**, **DeepSeek** and similar.
  The passes did not research their crawlers, user agents or retrieval sources. Alice is covered through
  YandexBot and YandexAdditional above. Whether GigaChat or DeepSeek run their own crawlers, under which UA
  tokens, and whether they honour robots.txt are all UNVERIFIED. With `User-agent: *` allowing everything, the
  current policy does not block them; check server logs (§10.3) for unknown AI-looking UAs and add rows once
  identified.
- Cloudflare de-listed Perplexity as a verified bot on 2025-08-04 over undeclared crawlers
  ([CF blog](https://blog.cloudflare.com/perplexity-is-using-stealth-undeclared-crawlers-to-evade-website-no-crawl-directives/)).
  That doesn't change the policy here. Perplexity's rebuttal was not checked.

**Cloudflare settings to check (owner, dashboard, read first, then decide):**
1. **AI Crawl Control → Security tab → Crawlers:** every search and user-fetch agent in the table above should be
   **Allow**. A Block is enforced as a WAF custom rule
   ([CF](https://developers.cloudflare.com/ai-crawl-control/features/manage-ai-crawlers/)).
2. **Security → Bots, and any custom WAF rules:** confirm nothing challenges verified bots.
3. **Managed robots.txt:** leave it OFF, because the repo's robots.txt is the source of truth. If it is turned
   on, it prepends a block that disallows training tokens such as Google-Extended "but not Googlebot"
   ([CF, 2025-07-01](https://blog.cloudflare.com/control-content-use-for-ai-training/)).
4. **Optional `Content-Signal: search=yes, ai-input=yes, ai-train=…`:** a preference, "not technical
   countermeasures" ([CF, 2025-09-24](https://blog.cloudflare.com/content-signals-policy/)).
5. **"Block AI bots" on ad-showing pages from 2026-09-15:** this probably does not apply, because bayrambot.uz
   has no ads. Whether it took effect as scheduled is UNVERIFIED
   ([CF docs](https://developers.cloudflare.com/bots/additional-configurations/block-ai-bots/)).
6. **Pay Per Crawl / Pay Per Use** (closed betas): irrelevant for a product that wants to be cited.

**What decides AI visibility for Bayram today is §5.1, not this table.** Allowed bots that don't run JS get an
empty `div`.

### 7.2 llms.txt: low priority, optional

- Ahrefs (2026-06-15, 137,210 domains): 28% publish llms.txt, and **97% of those files got zero requests** in May
  2026. OAI-SearchBot, PerplexityBot and Claude's search bot together made 233 fetches
  ([Ahrefs](https://ahrefs.com/blog/llmstxt-study/)).
- Google: llms.txt "will neither harm nor help … Google Search ignores them", and no special files, markup or
  chunking are needed ([AI guide](https://developers.google.com/search/docs/fundamentals/ai-optimization-guide)).
  John Mueller called it "purely speculative for now" (June 2026, secondary reporting:
  [SEJ](https://www.searchenginejournal.com/google-says-llms-txt-is-purely-speculative-for-now/577576/)).
- **Verdict:** add it last, as a 10-minute job, generated from the same copy as the FAQ:
  - served as real `text/plain`
  - one paragraph on what Bayram is, price, languages, how to order
  - links to `/`, `/ru/`, the hubs and `t.me/bayram_uzbot`

  Until then, `/llms.txt` should return 404 instead of the HTML shell (§5.2).

### 7.3 How each engine picks sources, and what that means for Bayram

| Engine | Retrieval | Bayram action |
|---|---|---|
| Google AI Overviews / AI Mode | Google index with "query fan-out"; pages must be "indexed and eligible … with a snippet"; a Search Console inclusion setting for generative AI features exists (its location in the UI is UNVERIFIED) ([guide](https://developers.google.com/search/docs/fundamentals/ai-optimization-guide); announced [2026-05-15](https://developers.google.com/search/blog/2026/05/a-new-resource-for-optimizing)) | Normal SEO (§5, §6); check the GSC setting |
| ChatGPT search | Own index (OAI-SearchBot) plus third-party providers. The OpenAI help page links Microsoft and Shopify privacy policies without naming providers ([OpenAI](https://help.openai.com/en/articles/9237897)). Peec, Sept 2026 (secondary): its own index plus Google, Bing and other feeds ([Peec](https://docs.peec.ai/research/chatgpt-search-result-providers)). Overlap with the Google/Bing top 10 is about 8% ([Ahrefs, 2025-08-11](https://ahrefs.com/blog/ai-search-overlap/)) | Be indexed in Google **and** Bing; allow OAI-SearchBot |
| Copilot | Bing grounding | Bing Webmaster Tools + IndexNow |
| Claude | Brave Search (subprocessor since 2025-03-19; still listed June 2026 per third-party trackers, PARTLY VERIFIED) plus Claude-SearchBot ([TechCrunch](https://techcrunch.com/2025/03/21/anthropic-appears-to-be-using-brave-to-power-web-searches-for-its-claude-chatbot/); [stackposture](https://stackposture.pages.dev/vendors/anthropic/subprocessors/)) | Brave indexes from the open web; nothing to register (UNVERIFIED) |
| Perplexity | Own index plus live fetch | Allow PerplexityBot |
| Yandex "Search with Alice" | "generated automatically from pages that were indexed by Yandex" ([Yandex](https://yandex.ru/support/webmaster/en/alice)) | Yandex Webmaster; RU + UZ pages; do not block YandexAdditional |

**What the research says works, with modest and conditional effects:**
- The GEO paper (Aggarwal et al., KDD '24; GPT-3.5 lab setting) found quotations +43%, statistics +33% and
  citing sources +28%. Keyword stuffing made things worse. Gains concentrate on lower-ranked sources (+115% at
  rank 5) ([arXiv 2311.09735](https://arxiv.org/html/2311.09735v3)).
- A 2026 critical survey (Martinez, single-author preprint, 45 studies) found gains are "conditional on a source
  already being present", topical relevance and position are the most reproducible levers, and there is no
  stable cross-platform effect ([arXiv 2607.14035](https://arxiv.org/abs/2607.14035)).
- AI engines show a "systematic and overwhelming bias towards Earned media" and a "big brand bias"
  ([arXiv 2509.08919](https://arxiv.org/abs/2509.08919)). Wikipedia and Reddit are about 13% and 12% of US
  ChatGPT citations, but only 5.2% and 4.2% in Google AI Mode
  ([Similarweb, 2026-04-14](https://aisearch.similarweb.com/blog/most-cited-domains-llms/)). That is US data;
  for uz and ru queries, uz news sites, Telegram channels and vc.ru/Habr plausibly matter more (UNVERIFIED).
- AI answers are volatile: the same brand list appeared less than 1% of the time across repeats. Mention
  frequency is more stable than position ([SEJ on SparkToro/Gumshoe, 2026-01-30](https://www.searchenginejournal.com/ai-recommendations-change-with-nearly-every-query-sparktoro/566242)).

**Citation-worthy content for Bayram.** These are concrete facts that an LLM can lift into one sentence, written
once and reused in the FAQ, hubs, press kit and llms.txt:
- "Bayram is a Telegram bot and website (bayrambot.uz) from Uzbekistan that writes and sings a personalised song
  of about 90 seconds with the recipient's name in it, in Uzbek, Russian or English."
- "One song costs 15 000 soʻm. Lyrics are free to read and edit before paying."
- "10 styles, including Oʻzbek estradasi, Oʻzbek xalq ohangi and Shashmaqom."
- Aggregated statistics, only once there is volume and the owner agrees: songs made, the top occasions, the most
  common recipient ("ona"). These serve as the "statistics" lever and as a PR data hook (§9.2). No personal
  data.
- Customer quotes, with consent, as the "quotations" lever.

Write answers first, with one fact per sentence, in all three languages.

### 7.4 Entity building

1. **One identity everywhere:** "Bayram" + a descriptor ("Bayram — ismli qoʻshiq", "Bayram — песня с
   именем"), the same robot logo (`brand/Logo-Bot.png`), the same `@bayram_uzbot`, the same domain and legal
   entity. "Bayram" is a generic word and a common first name, so disambiguation does all the work.
2. **Organization JSON-LD with `sameAs`** (§5.6).
3. **Earned mentions in uz and ru** (§9). Google says that seeking "inauthentic 'mentions' … isn't as helpful as
   it might seem" ([guide](https://developers.google.com/search/docs/fundamentals/ai-optimization-guide)). Earn
   them, don't buy them in bulk.
4. **Wikidata:** wait for independent press. It needs "serious and publicly available references"
   ([Wikidata:Notability](https://www.wikidata.org/wiki/Wikidata:Notability)). Wikipedia is out of reach for now.
5. **Google Business Profile: not eligible.** "Online-only businesses" are excluded
   ([GBP](https://support.google.com/business/answer/13763036)). **Yandex Business** with the online-company
   option is eligible (§9.3).

### 7.5 Measuring AI visibility

See §10.3.

---

## 8. Telegram bot discoverability plan

### 8.1 What Telegram search does (and doesn't) tell us

- **There is no published ranking algorithm.** That username and display name match is common experience, not
  documentation (UNVERIFIED). Whether the description is matched is UNVERIFIED, so treat the description as
  conversion copy.
- The "engagement, retention, Premium" ranking theory comes from sponsored content
  ([Techloy "Partner" post, 2026-05-04](https://www.techloy.com/why-some-telegram-bots-rank-in-search-and-others-stay-invisible-in-2026/)).
  Ignore it.
- Public channels can silently vanish from global search (user reports 2024–2026, no official answer:
  [c/62151](https://bugs.telegram.org/c/62151), [c/46474](https://bugs.telegram.org/c/46474)). **Monthly, search
  for the bot and the channel from a fresh account.**
- Bot profiles show "similar bots" (Bot API 8.3, 2025-02-12, [BotNews/107](https://t.me/s/BotNews/107)). How they
  are selected is not public.
- **The primary username cannot be changed** (5–32 characters, must end in "bot";
  [features](https://core.telegram.org/bots/features)). `@bayram_uzbot` has no keyword in it.
- **Secondary bot usernames** (Bot API 10.4, 2026-11-09): a Premium owner can give up to 2 owned bots secondary
  usernames ending in `agent`, `ai`, `app`, `game` or `gay`
  ([changelog](https://core.telegram.org/bots/api#recent-changes)).
  - Candidates: `@tabrik_qoshiq_ai` (the ASCII spelling people type), `@ismli_qoshiq_app`, `@bayram_app`.
  - Availability is UNVERIFIED, and so is whether global search matches secondary bot usernames (it does for
    channels and users, so it is plausible).
  - Needs the owner's Premium account.

### 8.2 BotFather fields: proposed copy

Limits: name 0–64, short description 0–120, description 0–512; `language_code` is two-letter ISO 639-1, and
empty means default ([Bot API](https://core.telegram.org/bots/api)). The existing tool
`src/bayram/tools/identity.py` writes these per language with the same limits (`_MAX_NAME`,
`_MAX_DESCRIPTION`, `_MAX_SHORT_DESCRIPTION`). Uzbek Cyrillic has no slot, because there is no two-letter code
for it.

**Key rule: keywords go in the default (empty `language_code`).** The default "will be shown to all users for
whose language there is no dedicated name". Many Uzbek users run Telegram in Russian or English (UNVERIFIED), and
whether localized names feed search is UNVERIFIED. **Do not replace the live default name "Bayram — Tabriklar,
Qoʻshiqlar" with the poetic `uz_latn.bot_name` from `brand/bot-decoration.json`.** It drops the keyword.

| Field | Slot | Proposed copy | Length |
|---|---|---|---|
| Name | default + `uz` | `Bayram — tabrik qoʻshiqlari, ismli qoʻshiq` (or keep the live `Bayram — Tabriklar, Qoʻshiqlar`) | 42 / 64 |
| Name | `ru` | `Bayram — песня-поздравление с именем` | 36 / 64 |
| Name | `en` | `Bayram — personalised song with a name` | 38 / 64 |
| Short description | default + `uz` | `Yaqiningiz ismi kuylangan shaxsiy qoʻshiq: tugʻilgan kun, toʻy, yubiley, 8 Mart. Matn bepul. bayrambot.uz` | 105 / 120 |
| Short description | `ru` | `Песня с именем близкого: день рождения, свадьба, юбилей, 8 Марта. Текст бесплатно, платите за запись. bayrambot.uz` | 114 / 120 |
| Short description | `en` | `A song with their name in it — birthday, wedding, anniversary. Lyrics free, pay only for the recording. bayrambot.uz` | 116 / 120 |
| Description (empty chat) | all | **Keep the `bot-decoration.json` descriptions** ("Ichingizda yuz marta aytgansiz… Kimning ismi?"). They are conversion copy and this field is not known to be searched | ≤512 |
| Commands | all | keep `/start /cancel /balance /help /privacy /support /forget` with localized descriptions (`bot/app.py:225 publish_commands`) | — |
| Menu button | default | the Web App button (`bot/miniapp_menu.py`) | — |
| Main Mini App + media previews | BotFather | enable it (whether it is enabled today is UNVERIFIED); upload **localized** previews uz / ru / en ("Media previews support multiple languages", [webapps](https://core.telegram.org/bots/webapps)) | — |

Notes:
- **The short description is the og:description on `t.me/bayram_uzbot`** (observed), and it "is sent together
  with the link when users share the bot". It is the bot's search snippet, so it must carry the keywords.
- The current live short description ends "…Tugʻilgan kun, toʻy va **bayramlar** uchun betakror tuhfa 🎁". The
  brand rule says the bare word should not share a screen with the brand name. The proposal replaces it with
  "8 Mart".
- The price is left out of the short description, because it can change.
- Whether `bayrambot.uz` is linkified on t.me is UNVERIFIED.
- Before applying anything, read the current values with `getMyName` / `getMyShortDescription` per
  `language_code`. That was not done in this pass, to avoid using the production token.

### 8.3 Mini App store and the Apps tab

- **Featuring** needs a Main Mini App **and** payments in Telegram Stars: "Successful bots which enable a main
  Mini App and accept payments in Telegram Stars may be featured" ([webapps](https://core.telegram.org/bots/webapps)).
  There is no submission form.
- **Apps tab:** shows the Main Mini App only "for users who have launched them". It is not a discovery slot.
- **The Stars rule is the largest platform risk:** "Payments for digital goods and services must be carried out
  exclusively in Telegram Stars", and "Telegram cannot display your bot or mini-app to mobile users if you attempt
  to sell digital goods and services via other currencies or through third-party payment providers" (ToS §6.2;
  [payments-stars](https://core.telegram.org/bots/payments-stars)).
  - Bayram has no Stars code (grep for `XTR` / `send_invoice` / `pre_checkout` in `src/bayram` found nothing).
  - The owner accepted this risk in D30 and decided "Stars used nowhere" on 2026-11-26.
  - **For discoverability it means:** no store featuring, no Stars affiliate programme
    ([affiliate programs](https://telegram.org/tour/affiliate-programs) are Stars-only), and exposure to being
    hidden. How strictly this is enforced against UZ local rails is UNVERIFIED.
  - This is the reason the **website** (outside §6.2) is the strategic owned channel.
- **Catalogs:**
  - **BotoStore:** active, with an "Add" button. Submit, but expect low value (about 25.6k of its 131.6k bots are
    Telegram bots).
  - **StoreBot:** dormant since 2020. Skip.
  - **tapps.center:** TON-only, with no submission. Skip.
  - **TGStat / Telemetr:** channel analytics and ad buying, not bot listings (not re-verified). Use them for the
    brand channel and for choosing ad channels.

### 8.4 Deep-link attribution

- **Bot links:** `t.me/bayram_uzbot?start=<payload>`, `[A-Za-z0-9_-]`, ≤64 characters. They show Start even to
  users who already started the bot ([links](https://core.telegram.org/api/links)).
- **Mini App links:** `?startapp=<param>`, read at `webapp/src/platform/telegram.ts:93`. No documented limit; use
  the same 64-character rule.
- **The parser exists:** `parse_channel_param` (`src/bayram/channels.py:40`) strips the prefixes
  `utm_source|utm_campaign|utm_medium|source|src|ref|c` followed by `=` or `_` (the `_PREFIX_PATTERN` regex,
  `src/bayram/channels.py:31-34`, read directly in the worktree; the Telegram pass did not list them) and keeps
  bare labels. It rejects `paid` (the Payme return).
  - **Side effect: the `c_` is stripped before storage.** `c_own_118` is stored as `own_118`, and
    `c_fargona24_202612` as `fargona24_202612` (the function's own doctest: `c_tashkent_news` →
    `tashkent_news`). **Reports must not group by a `c_` prefix**; it is never in the stored label. Group
    channel ads by a naming convention that survives stripping (e.g. the `<channel>_<yyyymm>` shape), or keep a
    list of channel labels.
  - A `web_…` payload is stored as a bare label, which works.
  - `ref_` is also a prefix that `App.tsx:33-53` handles for `startapp`, so **don't use `ref_` for channel
    tags.**

| Source | Payload scheme | Example |
|---|---|---|
| Website | `web_<page>_<lang>` | `web_tugilgan-kun_uz`, `web_home_ru` |
| Telegram channel ads | `c_<channel>_<yyyymm>` | `c_fargona24_202612` |
| Own channel | `c_own_<post>` | `c_own_118` |
| Instagram | `ig_<reel>` (already in the Instagram strategy) | `ig_noyabr01` |
| Telegram Ads | `tga_<campaign>` | not possible for search ads (no start links; [ppc.world, 2025-04-09](https://ppc.world/news/v-telegram-ads-teper-mozhno-zapuskat-poiskovuyu-reklamu/)), so attribute those by time window or a dedicated secondary username |
| Shared song | `share_<id>` or the website share URL (`ShareSheet.tsx`) | — |

**Fix now:** add payloads to all four untagged CTAs (`Landing.tsx:171`, `MiniAppHome.tsx:121`, `Progress.tsx:183`,
`Checkout.tsx:250`). Then web→bot conversion can be measured per page. The site's `Referrer-Policy: no-referrer`
means referrers can't do this job.

### 8.5 Free fixes outside the code

- **`@hbduzbot`** (unserved since 2026-09-11, local `.env` holds its token) still publicly shows "hbd studio ·
  tabrik qoʻshiqlari", with a description ending **"Hozir bepul."** That is a keyword-rich, unanswered bot
  advertising a free offer.
  - Change its name and description to "Endi @bayram_uzbot → t.me/bayram_uzbot" and remove "Hozir bepul".
  - Profile edits need no running process. An auto-responder would need one.
- **Own Bayram Telegram channel** (none found in the docs: UNVERIFIED that one exists):
  - post consented finished songs with a `?start=c_own_<post>` button
  - link the bot and the channel to each other in both directions
  - public posts render as HTML at `t.me/s/<channel>`, which gives crawlers text (whether Google indexes it is
    UNVERIFIED)
  - channel recommendations exist as a search tab since 2024-04-25
    ([blog](https://telegram.org/blog/my-profile-and-15-more))
- **Official Telegram Ads facts (channel ads)** ([ads.telegram.org](https://ads.telegram.org/),
  [getting started](https://ads.telegram.org/getting-started), fetched 2026-12-04): ads are up to **160
  characters**; they run only in **public channels with 1000+ subscribers**; minimum CPM **0.1 Toncoin**; 50% of
  revenue goes to channel owners; and **"Links to external sites are not allowed."**
  - **Consequence: bayrambot.uz pages cannot be promoted through Telegram Ads.** Ads can point to the bot or a
    channel only, so any Telegram Ads spend drives bot starts, not website SEO.
- **Telegram Ads search ads** on "tabrik", "qoʻshiq", "tugʻilgan kun" are the closest thing to buying a search
  rank. Third-party description: up to 10 keywords, bots and channels allowed, €1 minimum bid. **Test small,
  owner decision.**
  - The UZ agency route (ClickMe) reportedly needs a $1,000 deposit; partner status UNVERIFIED
    ([propellerads, updated 2026-11-06](https://propellerads.com/blog/adv-telegram-ads-presupuesto-minimo/)).
  - Channel ads converted about 2% against about 20% organic (internal, 2026-10-08), so judge them on brand
    lift, not direct sales.

---

## 9. Off-page, local and PR

### 9.1 Order of work

Do off-page work only after §5.1–§5.5. Links to an empty shell are wasted.

### 9.2 Digital PR

**Why PR, given Telegram dominates.** Telegram has about **25M users** in Uzbekistan (Wunder Digital, via
[Kursiv, 2026-07-07](https://uz.kursiv.media/2026-07-07/v-kakih-soczsetyah-zalipayut-uzbekistanczy-analiz-digital-rynka/)),
and in the September 2026 survey of 1,411 adults (published 2026-11-03) **86.1%** used it, **94.7% of
18–24s**, and Telegram channels were the top news source at 51.6%. But **trust runs the other way: TV is the
most trusted source (44.3%), against 11.3% for Telegram channels**
([UzDaily](https://www.uzdaily.uz/en/telegram-and-television-lead-media-consumption-in-uzbekistan/);
[report.az](https://report.az/en/other-countries/telegram-leads-for-news-in-uzbekistan-but-tv-retains-most-trust-survey-finds)).
So Telegram buys **reach** and established outlets (and their sites, which also feed Yandex and AI engines'
earned-media bias, §7.3) buy **credibility**. Pitch both; do not treat a Telegram channel post as a substitute
for an article on a trusted outlet.

**Angles, ranked:**
1. "An AI service that sings personalised songs **in Uzbek**, with the name pronounced the way family says it."
   Do **not** claim "the first" (UNVERIFIED).
2. A data hook: aggregated occasions, recipients and regions, with no personal data.
3. Seasonal hooks, pitched 2–3 weeks ahead, each tied to its hub: Yangi yil (pitch **now**), the March cluster
   (8 Mart, Hayit, Navroʻz), graduations, weddings.
4. The founder and technology story, for Spot.uz, IT Park and UzDaily (EN).

**Targets for earned coverage:** Kun.uz, Daryo.uz, Gazeta.uz, Spot.uz, UzDaily, Podrobno.uz, Kursiv Uzbekistan,
Zamin.uz.

**Paid benchmarks** (fetched 2026-12-04, excluding VAT):

| Outlet | Item | Price |
|---|---|---|
| Kun.uz | "PR-maqola"; site states 10.6M monthly visits | price list is a PDF (not seen) ([kun.uz](https://kun.uz/page/reklama)) |
| Anhor.uz | UZ + RU article | 12 500 000 soʻm |
| Anhor.uz | one language | 7 500 000 soʻm ([anhor](https://anhor.uz/ru/stranitsy/reklama-anhoruz)) |
| Afisha.uz | single language | 2.7M or 6.7M soʻm |
| Afisha.uz | RU + UZ package | 8.0M soʻm |
| Afisha.uz | RU + UZ with Instagram | 11.2M soʻm ([afisha](https://www.afisha.uz/ru/reklama)) |

- Paid articles must carry `rel="sponsored"` or nofollow. Value them for brand search, Yandex and AI mentions, not
  link equity.
- The spot.uz "Kun.uz 23 mln" figure is a **Telegram-channel integration** price, not a PR article
  ([spot.uz](https://www.spot.uz/oz/2025/01/23/prices/)).

**Russian founder posts** on vc.ru, Habr, dtf.ru or sostav.ru are a cheap route into Russian search, Yandex and
the earned-media bias of AI engines.
- The cited vc.ru listicle "ТОП-10 Telegram-ботов для создания AI-песен (2026)" (2026-04-06) lists 10 bots
  ([vc.ru](https://vc.ru/ai/2853830-luchshie-telegram-boty-dlya-sozdaniya-ai-pesen)). Pitch its author.
- Whether placements there are paid is UNVERIFIED. The SCOPE_OF_WORK rule applies: no undisclosed affiliate or
  listicle placement.

### 9.3 Local listings

| Platform | Eligible? | Do it? |
|---|---|---|
| Google Business Profile | **No.** Online-only businesses are ineligible; virtual offices only if staffed ([eligibility](https://support.google.com/business/answer/13763036); [guidelines](https://support.google.com/business/answer/3038177)) | No |
| Yandex Business | Yes, through the "У меня онлайн-компания" option with a service territory (secondary guides: [eLama](https://elama.ru/blog/kak-dobavit-kompaniyu-v-yandex-business/); not confirmed in primary Yandex help, UNVERIFIED). After a week, the card can supply the Webmaster region if the site address matches | **Yes** |
| 2GIS | UNVERIFIED (help timed out) | Only with a real office |
| Classifieds (olx.uz, birbir.uz) | Rank for RU "на заказ ташкент" (UNVERIFIED); whether listings are free is UNVERIFIED | Yes, if free |

### 9.4 YouTube, Instagram, TikTok

- **YouTube:**
  - Scale: about 13M monthly users in Uzbekistan, May 2025 (CERR via
    [Kun.uz](https://kun.uz/en/news/2025/05/30/youtube-monetization-in-uzbekistan-could-generate-up-to-50-million-whats-holding-it-back)).
  - YouTube **holds the per-name SERPs** (§4.1).
  - One Bayram channel: lyric or static-card videos of 1–2 minutes plus Shorts, titled "`<Ism>` uchun tugʻilgan
    kun qoʻshigʻi | Bayram".
  - Descriptions open with the hub link and `t.me/bayram_uzbot?start=yt_<video>`; Uzbek Latin first, then a
    Russian block. Playlists per occasion.
  - Embed the videos on the hubs with `VideoObject`.
  - **Consented or demo names only. Generation credits need owner approval.**
- **Instagram:**
  - 14.1M users per Meta ad tools, late-2025 data ([DataReportal](https://datareportal.com/reports/digital-2026-uzbekistan)).
    Instagram is 74.6% of social referrals (StatCounter, November 2026,
    [source](https://gs.statcounter.com/social-media-stats/all/uzbekistan)).
  - Social links are nofollow, so the SEO value is brand-search growth.
  - Reel captions should name the occasion keyword in uz and ru.
  - **The handle is unclear:** the snapshot showed `instagram.com/bayrambot_uz/`, while the strategy doc says
    `@bayrambot.uz` ("assumed") (§11).
- **TikTok:** 2.59M adult users, restricted, no official ad tools ([Kursiv, 2026-07-07](https://uz.kursiv.media/2026-07-07/v-kakih-soczsetyah-zalipayut-uzbekistanczy-analiz-digital-rynka/)).
  Secondary.

### 9.5 Startup ecosystem and directories (low priority)

**Low priority, and why:** none of these has measured value for Bayram's queries, most give nofollow or
low-weight links, and the core problem (no indexable content, §5.1) makes listings pointless until fixed. Do
only the two with a Bayram-specific reason; skip the rest.

- **IT Park Uzbekistan** residency requires a UZ legal entity. Digital Startups participants get residency
  automatically from 2026-04-01 (PP–59, 2026-02-11), and startupbase.uz gives 12 months of free support
  ([outsource.gov.uz](https://www.outsource.gov.uz/en/media/from-idea-to-scaling-into-new-markets-new-government-measures-to-support-startup-development)).
  Whether a public resident directory (a backlink) exists is UNVERIFIED.
  *Bayram-specific reason:* a `.uz` government-adjacent mention is the kind of local, credible reference that
  helps entity disambiguation for a generic name like "Bayram" (§7.4), and later Wikidata.
- **One** international listing, **Product Hunt**, once `/en/` exists: it is a citable third-party page about
  the product in English for AI engines. The other AI directories (There's An AI For That, Futurepedia,
  AlternativeTo) are skipped: value UNVERIFIED, English-only audience, not Bayram's market.

### 9.6 Reviews and social proof (low priority for SEO)

Low priority for **ranking**: there is no review platform that feeds Bayram's search results (no GBP, no
self-served stars). Reviews matter for **conversion and quotability**, so the one item worth doing is
collecting consented testimonials.
- There are no Google reviews without a GBP, and self-hosted reviews earn no stars.
- Keep testimonials on the site, with consent, for conversion and as quotable text for LLMs.
- After delivery, the bot asks for a rating and offers sharing (consented).

---

## 10. Measurement and 30/60/90-day roadmap

### 10.1 Webmaster tools

| Tool | Setup | Watch |
|---|---|---|
| **Google Search Console** | **Domain property** via DNS TXT on Cloudflare (covers http/https/www). Submit the sitemap. Find and enable the generative-AI inclusion setting (UI location UNVERIFIED). Country targeting no longer exists (removed 2022-09-22, [help](https://support.google.com/webmasters/answer/6061244?hl=en)) | Page indexing ("Duplicate without user-selected canonical", "Indexed, though blocked by robots.txt", "Soft 404"); Performance split brand/non-brand and uz/ru; **Generative AI performance report** (impressions; announced 2026-06-03, worldwide by 2026-08-31, [blog](https://developers.google.com/search/blog/2026/06/gen-ai-performance-reports)) |
| **Yandex Webmaster** | Verify with meta or DNS. Submit the sitemap. **Set the region to Tashkent** after the contacts page is live: moderators check that contacts are prominent and in text, and moderation takes "several days to several weeks" ([site region](https://yandex.com/support/webmaster/en/site-geography/site-region)) | Indexing, queries, region status. Use **Wordstat** for real volumes (§3.1) |
| **Bing Webmaster Tools** | Import from GSC (auto-verified; [Bing](https://blogs.bing.com/webmaster/september-2019/Import-sites-from-Search-Console-to-Bing-Webmaster-Tools)). Submit the sitemap explicitly, since the import copying sitemaps is UNVERIFIED | **AI Performance:** Copilot and Bing AI citations, sampled grounding queries, no clicks; preview since 2026-02-10, Intents/Topics/Citation Share added 2026-06-16 ([Bing](https://blogs.bing.com/webmaster/February-2026/Introducing-AI-Performance-in-Bing-Webmaster-Tools-Public-Preview)) |
| **IndexNow** | Host the key file; `bayram-release` POSTs changed public URLs to `api.indexnow.org`. Participants: Amazon, Bing, Naver, Seznam, Yandex, Yep, **not Google**; ≤10,000 URLs per request ([FAQ](https://www.indexnow.org/faq)). Cloudflare Crawler Hints works off cache MISS, and the HTML is DYNAMIC, so it is likely useless here (inference) ([CF](https://developers.cloudflare.com/cache/about/crawler-hints/)) | — |

### 10.2 Analytics and attribution

- **Web analytics on public pages:** landing views per page and language → `/yangi` starts → paid. Realistic
  options for UZ, compared on the existing positions (recipient names never searchable, no recipient data,
  `Referrer-Policy: no-referrer`, the §6.4.1 data-localisation question):

  | Option | Privacy / data location | Fit with existing positions | Yandex fit |
  |---|---|---|---|
  | **Yandex Metrica** | Third-party script; data held by Yandex outside UZ (localisation compliance UNVERIFIED); session replay must be off; needs a cookie notice | The CSP `script-src` would have to allow Yandex's script domain; the wizard and checkout must be excluded so lyrics and recipient names never reach it | Native to Yandex Webmaster. Whether it helps Yandex ranking through behavioural factors is **UNVERIFIED** (§5.8) |
  | **Self-hosted Plausible or Umami** | Cookieless; data stays on our host (in UZ if the host is) | Fits best: page-level counts only, no personal data, served from our origin so no CSP widening | None |
  | **Server-side events only** | No client script; counts from the prerendered-page requests plus the existing `web_*` bot payloads | Fits fully; extends `client_events` already planned in BUILD_PLAN §5 M3 | None |

  **Recommendation:** start with **server-side events**, since they need no new third party and the
  `?start=web_<page>_<lang>` payloads already attribute web→bot conversions. Add self-hosted Umami/Plausible if
  page-level browsing data is needed. Add Metrica only if the owner decides the Yandex-ecosystem benefit is
  worth a third-party script, and then only on the public pages. Whatever is chosen, `no-referrer` means
  outbound referrers to t.me carry nothing, so **the `web_*` payloads are the only web→bot link**; and no tool
  may see the wizard's lyrics or recipient fields.
- **Web→bot:** the `?start=web_<page>_<lang>` payloads (§8.4), recorded through `parse_channel_param`. Report
  per payload: starts → paid.
- **Funnel risk: the Telegram-login wall.** The web has no guest checkout: the buyer must sign in with Telegram
  at the pay step, and pays by card through Rahmat only (`docs/decisions/DECISIONS.md` D30). Organic visitors
  from SEO pages (often in the Instagram in-app browser, where the Telegram hand-off may fail;
  `docs/product/WEB_AND_MINI_APP_PLAN.md` §8, risk 6) hit that wall after investing in lyrics. **Measure the
  drop at the login step separately**, and compare it with the bot CTA path. If it is large, the guest-checkout
  milestone in the PLAN (§5 M3, "owner decision required") becomes an SEO decision too.
- **The KPI that ties SEO to money:** paid orders from organic web pages plus `web_*` bot starts, per month.
- **Brand-search trend:** GSC brand queries ("bayram bot", "bayrambot") plus Wordstat. This is also how
  Instagram, YouTube and PR work shows up.

### 10.3 AI-visibility tracking

- **Server logs:** count hits from OAI-SearchBot, ChatGPT-User, Claude-SearchBot, Claude-User, PerplexityBot,
  YandexBot and Bingbot per week. This also proves Cloudflare lets them through (§2.6). Track referrals from
  `chatgpt.com`, `perplexity.ai`, `copilot.microsoft.com`, `gemini.google.com` and `ya.ru` / Alice.
- **Prompt panel:** about 30 fixed prompts (10 uz, 10 ru, 10 en), run weekly by hand or with a cheap tracker.
  Examples: "tugʻilgan kunga ismli qoʻshiq qayerda buyurtma qilsa boʻladi", «где заказать песню с именем в
  Ташкенте», "AI birthday song with name in Uzbek". Measure **mention frequency**, not position (SparkToro).
  Tracker prices (Otterly from about $29/mo, Peec from about €95/mo) are UNVERIFIED.
- **GSC generative-AI report and Bing AI Performance**, monthly.

### 10.4 Roadmap (from 2026-12-04)

**Days 0–30 (by about 2027-01-03): unblock crawling and catch Yangi yil**
- Owner (dashboard): Cloudflare Always Use HTTPS + HSTS; AI Crawl Control review (§7.1); GSC Domain property,
  Yandex Webmaster, Bing import.
- Code:
  - head tags + Organization/WebSite JSON-LD + favicon/manifest (§5.4, §5.6)
  - `spa.py` 404 and noindex logic (§5.2)
  - robots.txt edit + `sitemap.xml` (§5.5)
  - start payloads on the 4 CTAs (§8.4)
- Prerender `/` (uz) and ship `/yangi-yil` (uz + ru) by about 2026-12-15, so it can be indexed before 31 Dec.
  Ship the Mini App flash fix with it (§5.1 step 6) and take the PageSpeed/Lighthouse mobile baseline before and
  after (§5.7).
- After the OG tags ship: test previews in Telegram, Instagram DM and WhatsApp, and refresh Telegram's cached
  preview (§5.4.1).
- Confirm the prod bot username with `getMe` before it is baked into the prerendered HTML (§2.7).
- BotFather: read the current values, then apply §8.2. `@hbduzbot` signpost.
- Pitch the Yangi yil story to 2–3 outlets. Create the Bayram Telegram channel.
- Get Wordstat access and pull volumes for §3.3.

**Days 31–60 (by about 2027-02-02): languages and the March cluster**
- `/ru/`, `/en/` and `/uz-cyrl/` (home + birthday hub) with hreflang; `<a>` language switcher (§5.3).
- Analytics: server-side events first (§10.2); measure the drop at the Telegram-login step.
- Legal review of §6.4.1 before any public sample or name page.
- Hubs `/tugilgan-kun`, `/onamga`, `/toy`, `/8-mart`, `/hayit`, `/navruz` in uz + ru, **live by early February**.
- An FAQ on every page. First cleared samples (owner decision on the §6.4 gallery).
- Performance: route splitting, per-language catalogues, fonts (§5.7).
- Yandex Business card; Yandex region request once the contacts page is live.
- A founder post on vc.ru or Habr; BotoStore submission; classifieds listings.
- IndexNow in `bayram-release`.

**Days 61–90 (by about 2027-03-04): depth, names, measurement**
- `/yubiley`, `/beshik-toyi`, `/sunnat-toyi`, `/sevgi-izhori`, `/bolalar-uchun`, `/uslublar`, `/biz-haqimizda`,
  `/matbuot`.
- First ≤30 name pages, **only** with cached samples (needs credits approval), or start with the YouTube name
  ladder.
- 2–3 uz guides (§6.5).
- Prompt panel running weekly. First GSC, Yandex and Bing review: which hubs earn impressions, which recipients
  deserve their own pages, and whether uz-Cyrl demand justifies more `/uz-cyrl/` hubs.
- Yandex specifics checked against current Yandex help (§5.8): `Clean-param`, commercial factors on the hubs.
- March PR pitches (8 Mart, Hayit, Navroʻz) sent by mid-February.
- Prepare for the 2027-04-22 alphabet change: on-page copy and internal search accept the Ö/Ğ/Ş/Ç forms.
- Optional: llms.txt.

---

## 11. Open questions for the owner, and claims that remain UNVERIFIED

### 11.1 Questions

1. **URL scheme:** uz at `/` with `/ru/` and `/en/` (recommended), or `/uz/` + `/ru/` + `/en/` with `/` as a
   picker? Decide before the first sitemap submission (§5.3).
2. **AI training bots** (GPTBot, ClaudeBot, Google-Extended, Applebot-Extended): allow or disallow? Search and
   user-fetch bots should be allowed either way (§7.1).
3. **Cloudflare:** may Always Use HTTPS + HSTS be switched on? What does AI Crawl Control show for this zone
   today?
4. **Sample songs:** which songs can be published (consent model, demo names)? May the curated
   `/namunalar/` tier be built, recorded in `docs/decisions/` (§6.4)?
5. **Credits:** approve generating name samples for about 30 names (and later YouTube clips)? A count and cost
   estimate is needed first.
6. **Telegram Stars:** D30 says no Stars anywhere. Discoverability-wise this rules out Mini App store featuring
   and affiliate programmes, and carries a hiding risk (§8.3). Keep that, or add a Stars price beside the soʻm
   rails?
7. **Teachers' Day / Ustozlar kuni (1 Oct)** is a big card and greeting occasion, but it was retired on
   2026-11-26. Confirm it stays out of SEO pages.
8. **Instagram handle:** `@bayrambot_uz` (seen in a SERP snapshot) or `@bayrambot.uz` (strategy doc,
   "assumed")? It matters for `sameAs`.
9. **Owned Telegram channel:** does one exist? If not, may one be created (§8.5)?
10. **Telegram Premium** for secondary bot usernames (`@tabrik_qoshiq_ai`)? A **Telegram Ads** search-ad test
    budget?
11. **Paid PR budget** (Afisha 2.7–11.2M soʻm, Anhor 7.5–12.5M soʻm), or earned coverage only?
12. **Which payment rails are live in prod**, so the FAQ only names real ones? And what is the measured delivery
    time?
13. **Legal entity and contacts** for the about page and Yandex region (Tashkent address with postal code,
    phone as text).
14. **Mini App launch path:** a separate non-prerendered Mini App URL (e.g. `/ilova`, recommended) or an inline
    nonce'd script that hides the prerendered page inside Telegram (a CSP change)? (§5.1 step 6)
15. **Analytics tool:** server-side events only (recommended), self-hosted Umami/Plausible, or Yandex Metrica?
    (§10.2)
16. **Legal review** of public samples and name pages: personal-data law and localisation, minors, vendor
    commercial-use terms, consent records, cookie consent, advertising-language rules (§6.4.1). Who reviews?
17. **Bot username:** confirm with `getMe` that the prod bot is `@bayram_uzbot`, so the prerendered HTML can
    hard-code it (§2.7).
18. **Where to file this document:** commit it on `main` or `feat/web-app`, not on `cover` (filing note at the
    top).

### 11.2 Claims that remain UNVERIFIED

- Any **Google rank position** (single snapshot; CAPTCHA on re-check), including `site:bayrambot.uz` = 1 URL and
  the brand query at #2.
- That real AI-crawler IPs reach the site (only spoofed UAs were tested); which Cloudflare AI defaults this zone
  has; whether Cloudflare's 2026-09-15 "Block AI bots" change took effect.
- That Yandex and link-preview bots rely on raw HTML (judgement).
- **All Google Trends numbers** (by eye, not reproduced). Uzbek-Latin Yandex suggestions. Cyrillic-Uzbek and
  occasion autocomplete (not re-probed). `именная песня + бесплатно / на юбилей`. **All absolute volumes**
  (Wordstat needs login).
- That Russian speakers skew to Yandex.
- How quickly queries will adopt the 2027 alphabet.
- Competitor details: one operator behind songly/promli/homiwork; machine-translated Uzbek; uzsong being
  human-made; audioprivet "1000+ names"; the Play app's 4.3★ / 27,139 ratings; easysongbot's #1 rank; whether
  listicles are paid; whether olx/birbir listings are free.
- That `@bayram_uzbot` is prod bot 8512686028 (project memory, not `getMe`); whether the localized
  `bot-decoration.json` copy was ever applied; whether a Main Mini App is enabled; that the description picture
  is single-language; that many Uzbek users run Telegram in Russian; Telegram search matching description text,
  localized names or secondary bot usernames; whether `t.me/<bot>` and `t.me/s/<channel>` are indexed by Google;
  whether `bayrambot.uz` is linkified on t.me; the `startapp` length limit; enforcement of the Stars rule
  against UZ rails; ads-in-bots thresholds; ClickMe partner status.
- Claude's continued use of Brave (third-party tracker only); a separate Copilot robots token; a Yandex
  AI-citation report; Knowledge Panel timing for UZ brands; the Lighthouse llms.txt audit.
- Yandex Business online-company option (secondary guides only); 2GIS eligibility; Yandex reviews for online
  companies; IT Park resident count and directory; Daryo 2.4M uniques; Bing report pricing; whether the GSC
  import copies sitemaps; ChatGPT search's use of Bing (secondary only).
- That Bayram is "the first" Uzbek AI song service; the value of international AI directories; that young Uzbeks
  search inside Instagram and TikTok.
- The live price (repo config says 15 000 soʻm; the site fetches it from the catalog API); delivery time; which
  payment rails are on.
- AI-visibility tracker prices.
- That Bayram delivers faster than megaonlayn or uzsong ("in minutes"): render time not measured.
- That beshik toʻyi, sunnat toʻyi and yubiley are "uncontested": only a single snapshot found little competing
  content.
- @WebpageBot as the way to refresh Telegram's link preview; Meta's tools for Instagram/WhatsApp previews;
  Telegram Instant View availability.
- All of §5.8 (Yandex commercial factors, `Clean-param` syntax, ИКС, Yandex JS rendering, conditional requests,
  Metrica and behavioural factors).
- Russian-language AI assistants' crawlers (GigaChat, YandexGPT beyond YandexBot, DeepSeek) (§7.1).
- All of §6.4.1 (ZRU-547 and data localisation, minors, vendor terms, cookie consent, advertising-language
  rules).
- The Voiser / "Birthday Song with Name" app mentions (AI overview, single snapshot).
- Whether birth-month phrases have search demand (as opposed to Instagram engagement).
- That the bot-username fallback `bayram_uzbot` matches prod.
- The Mini App option (b) assumption that existing `startapp` links keep working with a changed Main Mini App
  URL.

### 11.3 Conflicts resolved in this document

- **ES/PT on the web:** the live-site pass listed them; the code (`i18n/index.ts:11`) and the product brief say
  they are not live. This document follows the code.
- **Alphabet reform:** the keyword pass had its status UNVERIFIED after 2026-08-25. The off-page pass found the
  law signed 2026-10-21, effective 2027-04-22. The later, sourced fact is used.
- **FAQPage schema:** several passes recommended it for rich results. Google discontinued FAQ rich results from
  2026-05-07. The FAQ content is kept and the markup is optional.
- **Whether Caddy serves robots.txt behind the Tunnel:** strongly indicated, not proven. The LIVE robots.txt
  body matches the Caddy `respond` block exactly, and Caddy is in the request path (the **homepage** carries
  `via: 1.1 Caddy`). The robots.txt response itself has **no** `via` header (re-checked 2026-12-04), so it
  cannot be used as evidence; an earlier draft of this document wrongly said it could.
- **MOCKUP_SPEC og tags:** the site-code pass read them as site-wide; they are under §B W-3 (the share page).
- **PLAN line citations:** the site-code pass cited `WEB_AND_MINI_APP_PLAN` by line; the lines differ between
  this checkout and `feat/web-app`. The preview-bot allow-list is in PLAN §5.1 (the `GET /g/{code}` row), the
  occasion pages in PLAN §5 M4.
- **Refuted claims dropped:** "Yandex peaks in winter"; "Pay Per Crawl renamed Pay Per Use"; "Bing blog says
  Bing grounding is used by ChatGPT"; "`Launch` in the t.me title means a Main Mini App is set"; "easysongbot is
  supported by the vc.ru listicle".

---

## Sources

All accessed 2026-12-04 unless dated otherwise.

**Google**
- JavaScript SEO basics — https://developers.google.com/search/docs/crawling-indexing/javascript/javascript-seo-basics
- AI optimization guide (updated 2026-12-02) — https://developers.google.com/search/docs/fundamentals/ai-optimization-guide
- Announcement of the guide (2026-05-15) — https://developers.google.com/search/blog/2026/05/a-new-resource-for-optimizing
- Generative AI performance reports (2026-06-03) — https://developers.google.com/search/blog/2026/06/gen-ai-performance-reports
- Google-Extended — https://developers.google.com/crawling/docs/google-extended
- Block indexing — https://developers.google.com/search/docs/crawling-indexing/block-indexing
- Multi-regional sites — https://developers.google.com/search/docs/specialty/international/managing-multi-regional-sites
- Localized versions / hreflang — https://developers.google.com/search/docs/specialty/international/localized-versions
- Spam policies — https://developers.google.com/search/docs/essentials/spam-policies
- March 2024 spam update — https://developers.google.com/search/blog/2024/03/core-update-spam-policies
- Organization structured data — https://developers.google.com/search/docs/appearance/structured-data/organization
- FAQPage — https://developers.google.com/search/docs/appearance/structured-data/faqpage
- Review snippet — https://developers.google.com/search/docs/appearance/structured-data/review-snippet
- International targeting deprecated — https://support.google.com/webmasters/answer/6061244?hl=en
- SER on the International Targeting report — https://www.seroundtable.com/google-search-console-deprecates-international-targeting-report-33983.html
- GBP eligibility — https://support.google.com/business/answer/13763036
- GBP guidelines — https://support.google.com/business/answer/3038177
- SEJ, shareable pages guidance (2026-10-26) — https://www.searchenginejournal.com/google-indexing-advice-shareable-pages-spam-guide/
- SEJ, llms.txt "purely speculative" — https://www.searchenginejournal.com/google-says-llms-txt-is-purely-speculative-for-now/577576/

**Cloudflare**
- Managed robots.txt — https://developers.cloudflare.com/bots/additional-configurations/managed-robots-txt
- Block AI bots — https://developers.cloudflare.com/bots/additional-configurations/block-ai-bots/
- Manage AI crawlers — https://developers.cloudflare.com/ai-crawl-control/features/manage-ai-crawlers/
- Pay Per Crawl — https://developers.cloudflare.com/ai-crawl-control/features/pay-per-crawl/what-is-pay-per-crawl/
- Pay Per Use — https://blog.cloudflare.com/pay-per-use/
- Content Signals Policy (2025-09-24) — https://blog.cloudflare.com/content-signals-policy/
- Content Independence Day — https://blog.cloudflare.com/content-independence-day-ai-options/
- Control content use for AI training (2025-07-01) — https://blog.cloudflare.com/control-content-use-for-ai-training/
- Press release, default of control — https://www.cloudflare.com/press/press-releases/2025/cloudflare-just-changed-how-ai-crawlers-scrape-the-internet-at-large/
- Perplexity stealth crawlers (2025-08-04) — https://blog.cloudflare.com/perplexity-is-using-stealth-undeclared-crawlers-to-evade-website-no-crawl-directives/
- Crawler Hints — https://developers.cloudflare.com/cache/about/crawler-hints/

**AI crawlers and engines**
- Vercel, The rise of the AI crawler (2024-12-17) — https://vercel.com/blog/the-rise-of-the-ai-crawler
- Vercel KB, agentic commerce readiness (2026-10-01) — https://vercel.com/kb/guide/agentic-commerce-readiness
- OpenAI bots — https://developers.openai.com/api/docs/bots
- OpenAI ChatGPT search help — https://help.openai.com/en/articles/9237897
- Anthropic crawlers — https://support.claude.com/en/articles/8896518-does-anthropic-crawl-data-from-the-web
- Perplexity bots — https://docs.perplexity.ai/guides/bots
- Applebot — https://support.apple.com/en-us/119829
- Yandex, Search with Alice — https://yandex.ru/support/webmaster/en/alice
- 3dnews on Search with Alice (2025-05-22) — https://3dnews.ru/1123293/poiskovik-yandeksa-teper-moget-rassugdat-i-generirovat-teksti-i-izobrageniya-s-pomoshchyu-alisi/amp
- Yandex Alice AI launch (2025-10-28) — https://www.yandex.com/company/news/2025-10-28-01
- TechCrunch on Claude and Brave (2025-03-21) — https://techcrunch.com/2025/03/21/anthropic-appears-to-be-using-brave-to-power-web-searches-for-its-claude-chatbot/
- Simon Willison on Claude and Brave — https://simonwillison.net/2025/Mar/21/anthropic-use-brave/
- stackposture, Anthropic subprocessors — https://stackposture.pages.dev/vendors/anthropic/subprocessors/
- Peec, ChatGPT search result providers — https://docs.peec.ai/research/chatgpt-search-result-providers
- Peec, most-cited domains — https://docs.peec.ai/research/most-cited-domains-in-ai-search
- Seer (2025-02-06) — https://www.seerinteractive.com/insights/87-percent-of-searchgpt-citations-match-bings-top-results
- Ahrefs, AI search overlap (2025-08-11) — https://ahrefs.com/blog/ai-search-overlap/
- Ahrefs, llms.txt study (2026-06-15) — https://ahrefs.com/blog/llmstxt-study/
- Similarweb, most-cited domains (2026-04-14) — https://aisearch.similarweb.com/blog/most-cited-domains-llms/
- SEJ on SparkToro/Gumshoe (2026-01-30) — https://www.searchenginejournal.com/ai-recommendations-change-with-nearly-every-query-sparktoro/566242
- Aggarwal et al., GEO — https://arxiv.org/html/2311.09735v3
- Martinez, GEO survey (2026-07-15) — https://arxiv.org/abs/2607.14035
- Chen et al. (2025-09-10) — https://arxiv.org/abs/2509.08919
- Wikidata notability — https://www.wikidata.org/wiki/Wikidata:Notability

**Bing and IndexNow**
- AI Performance (2026-02-10) — https://blogs.bing.com/webmaster/February-2026/Introducing-AI-Performance-in-Bing-Webmaster-Tools-Public-Preview
- AI Visibility Insights (2026-06-16) — https://blogs.bing.com/search/June-2026/New-AI-Visibility-Insights-in-Bing-Webmaster-Tools-Intents-Topics-Citation-Share-Compare
- Import sites from Search Console — https://blogs.bing.com/webmaster/september-2019/Import-sites-from-Search-Console-to-Bing-Webmaster-Tools
- SER on the AI Performance report (2026-01-28) — https://www.seroundtable.com/bing-webmaster-tools-ai-performance-report-40829.html
- SER, Bing powers ChatGPT search — https://www.seroundtable.com/bing-powers-chatgpt-search-38345.html
- IndexNow FAQ — https://www.indexnow.org/faq
- Bing IndexNow, get started — https://www.bing.com/indexnow/getstarted

**Yandex**
- Wordstat help — https://yandex.ru/support2/wordstat/en/
- Site region — https://yandex.com/support/webmaster/en/site-geography/site-region
- Regionality troubleshooting — https://yandex.com/support/webmaster/en/troubleshooting/geo
- eLama, Yandex Business — https://elama.ru/blog/kak-dobavit-kompaniyu-v-yandex-business/
- Sovcombank journal — https://journal.sovcombank.ru/biznesu/kak-dobavit-organizaciiu-na-iandeks-karty

**Market**
- StatCounter, search engine share, all platforms — https://gs.statcounter.com/search-engine-market-share/all/uzbekistan
- StatCounter, search engine share, mobile — https://gs.statcounter.com/search-engine-market-share/mobile/uzbekistan
- StatCounter, search engine share, desktop — https://gs.statcounter.com/search-engine-market-share/desktop/uzbekistan
- StatCounter, host share, all platforms — https://gs.statcounter.com/search-engine-host-market-share/all/uzbekistan
- StatCounter, host share, mobile — https://gs.statcounter.com/search-engine-host-market-share/mobile/uzbekistan
- StatCounter, social media stats — https://gs.statcounter.com/social-media-stats/all/uzbekistan
- StatCounter, platform share — https://gs.statcounter.com/platform-market-share/desktop-mobile-tablet/uzbekistan
- StatCounter, OS share — https://gs.statcounter.com/os-market-share/all/uzbekistan
- UzDaily, media survey (2026-11-03) — https://www.uzdaily.uz/en/telegram-and-television-lead-media-consumption-in-uzbekistan/
- Kursiv, media consumption (2026-11-03) — https://uz.kursiv.media/en/2026-11-03/uzbekistan-media-consumption-telegram-tv/
- report.az — https://report.az/en/other-countries/telegram-leads-for-news-in-uzbekistan-but-tv-retains-most-trust-survey-finds
- Times of Central Asia — https://timesca.com/news-consumption-in-uzbekistan/
- Kursiv, alphabet reform (2026-08-25) — https://uz.kursiv.media/en/2026-08-25/four-letter-reform-uzbekistans-new-latin-alphabet-wins-cautious-support/
- Daryo, alphabet law signed (2026-10-22) — https://daryo.uz/en/2026/10/22/mirziyoyev-signs-law-revising-uzbekistans-latin-alphabet-with-textbook-rollout-from-2027/
- gov.uz — https://gov.uz/en/yoshlar/news/view/246056
- UzDaily, new alphabet in 2027 — https://www.uzdaily.uz/en/uzbekistans-new-latin-alphabet-to-take-effect-in-2027/
- Wikipedia, Uzbek alphabet — https://en.wikipedia.org/wiki/Uzbek_alphabet
- OfficeHolidays, Eid al-Fitr — https://www.officeholidays.com/holidays/uzbekistan/eid-al-fitr
- Wikipedia, 2027 in Uzbekistan — https://en.wikipedia.org/wiki/2027_in_Uzbekistan
- Kursiv, social networks (2026-07-07) — https://uz.kursiv.media/2026-07-07/v-kakih-soczsetyah-zalipayut-uzbekistanczy-analiz-digital-rynka/
- DataReportal, Digital 2026 Uzbekistan — https://datareportal.com/reports/digital-2026-uzbekistan
- Kun.uz, YouTube monetization (2025-05-31) — https://kun.uz/en/news/2025/05/30/youtube-monetization-in-uzbekistan-could-generate-up-to-50-million-whats-holding-it-back
- UzDaily, Telegram 76% (2025-10-22) — https://www.uzdaily.uz/en/telegram-76-reach-youtube-no-1-e-commerce-on-the-rise-inside-uzbekistans-digital-landscape/
- Kun.uz, Uzbekistan second by channel count (2023-03-23) — https://kun.uz/en/news/2023/03/23/uzbekistan-ranks-second-in-the-world-in-terms-of-number-of-telegram-channels
- Trends, birthday terms (5 years) — https://trends.google.com/trends/explore?date=today%205-y&geo=UZ&q=tug'ilgan%20kun,тугилган%20кун,день%20рождения,tugilgan%20kun
- Trends, occasions (12 months) — https://trends.google.com/trends/explore?date=today%2012-m&geo=UZ&q=8%20mart,yangi%20yil,navruz,hayit,ustozlar%20kuni

**Competitors**
- megaonlayn.uz — https://megaonlayn.uz/ · https://megaonlayn.uz/onamga-qoshiq · https://megaonlayn.uz/sitemap.xml
- uzsong.com — https://uzsong.com/products/bolangizga-atalgan-qoshiq
- muzgift.com — https://muzgift.com/uz/blog/sovgaga-qoshiq/ · https://muzgift.com/sitemap.xml
- songly.gift — https://songly.gift/sitemap.xml · https://songly.gift/uz/page/songs/themes/2
- promli.com — https://promli.com/sitemap.xml · https://promli.com/uz/app/songs/create/birthday-song
- homiwork.com — https://homiwork.com/sitemap.xml
- mysong.site — https://mysong.site/ · https://mysong.site/sitemap.xml
- pesnii.com — https://pesnii.com/ · https://pesnii.com/sitemap.xml · https://pesnii.com/ideas/poluchatel/mame
- musicwave.ai — https://musicwave.ai/ru/happy-birthday-song-personalised
- hotsound.io — https://hotsound.io/sitemap.xml · https://hotsound.io/ru/for/birthday
- audioprivet.ru — https://audioprivet.ru/
- suno.com — https://suno.com/sitemap.xml
- songfinch.com — https://www.songfinch.com/sitemap.xml
- easysongbot — https://t.me/easysongbot
- vc.ru listicle (2026-04-06) — https://vc.ru/ai/2853830-luchshie-telegram-boty-dlya-sozdaniya-ai-pesen
- "ISMLARGA QO'SHIQLAR" channel — https://www.youtube.com/channel/UC-1BN5C2G8O_t9LQ4saAZbg
- "Yasmina" video — https://www.youtube.com/watch?v=UDvsb5UDUdU

**Telegram**
- Bot API — https://core.telegram.org/bots/api
- Bot API recent changes — https://core.telegram.org/bots/api#recent-changes
- Bot API changelog — https://core.telegram.org/bots/api-changelog
- Bot features — https://core.telegram.org/bots/features
- Links — https://core.telegram.org/api/links
- Mini Apps — https://core.telegram.org/bots/webapps
- Stars payments — https://core.telegram.org/bots/payments-stars
- Affiliate programs — https://telegram.org/tour/affiliate-programs
- Mini App store blog (2024-07-31) — https://telegram.org/blog/w3-browser-mini-app-store
- Post search blog (2025-07-31) — https://telegram.org/blog/post-search-story-albums-and-more
- Channel recommendations blog (2024-04-25) — https://telegram.org/blog/my-profile-and-15-more
- BotNews/107 — https://t.me/s/BotNews/107
- Bug reports — https://bugs.telegram.org/c/62151 · https://bugs.telegram.org/c/46474 · https://bugs.telegram.org/c/56112
- Telegram Ads — https://ads.telegram.org/ · https://ads.telegram.org/getting-started
- ppc.world, search ads (2025-04-09) — https://ppc.world/news/v-telegram-ads-teper-mozhno-zapuskat-poiskovuyu-reklamu/
- ppc.world, ads in bots — https://ppc.world/news/v-telegram-ads-teper-mozhno-zapuskat-reklamu-v-botah/
- sostav.ru, ads in bots — https://www.sostav.ru/publication/telegram-ads-zapustil-reklamu-vnutri-botov-75124.html
- propellerads, minimum budget — https://propellerads.com/blog/adv-telegram-ads-presupuesto-minimo/
- Techloy (sponsored) — https://www.techloy.com/why-some-telegram-bots-rank-in-search-and-others-stay-invisible-in-2026/
- kun.uz, Telegram in Uzbek (2020-04-15) — https://kun.uz/en/news/2020/04/15/telegram-is-now-available-in-uzbek
- BotoStore — https://botostore.com/
- StoreBot — https://storebot.me/
- Telegram Apps Center — https://tapps.center/
- ranktracker, Telegram SEO — https://www.ranktracker.com/blog/telegram-seo/

**Off-page and local**
- Kun.uz advertising — https://kun.uz/page/reklama
- Daryo advertising — https://daryo.uz/ru/advertising/
- Anhor advertising — https://anhor.uz/ru/stranitsy/reklama-anhoruz
- Afisha advertising — https://www.afisha.uz/ru/reklama
- spot.uz prices (2025-01-23) — https://www.spot.uz/oz/2025/01/23/prices/
- Daryo blogger prices (2025-08-09) — https://daryo.uz/2025/08/09/ozbek-blogerlarining-reklama-narxlari-kimga-qancha-tolaysiz/
- Zamin.uz media kit — https://zamin.uz/mediakit.html
- IT Park requirements — https://www.it-park.uz/en/itpark/residents/requirements
- outsource.gov.uz, startup measures — https://www.outsource.gov.uz/en/media/from-idea-to-scaling-into-new-markets-new-government-measures-to-support-startup-development
- 2GIS help — https://help.2gis.com/question/how-to-add-company-to-2GIS
- IANA uz-Cyrl — https://www.iana.org/assignments/lang-tag-apps/uz-Cyrl

**Repository sources** (worktree `feat/web-app` unless noted)
- `webapp/index.html`, `webapp/share.html`, `webapp/vite.config.ts`, `webapp/package.json`
- `webapp/src/app/router.tsx`, `App.tsx`, `main.tsx`, `AppContext.tsx`, `i18n/index.ts`, `platform/telegram.ts`
- `webapp/src/features/landing/Landing.tsx`, `features/home/MiniAppHome.tsx`, `features/progress/Progress.tsx`, `features/checkout/Checkout.tsx`, `features/player/ShareSheet.tsx`
- `src/bayram/http/spa.py`, `src/bayram/http/security_headers.py`, `src/bayram/webapi/app.py`, `src/bayram/webapi/routers/share.py`, `src/bayram/webapi/share_page.py`
- `src/bayram/channels.py`, `src/bayram/tools/identity.py`, `src/bayram/bot/app.py`, `src/bayram/bot/miniapp_menu.py`, `src/bayram/contracts.py`, `src/bayram/config.py`, `.env.example`
- `deploy/caddy/bayrambot.uz.caddy`, `brand/bot-decoration.json`
- `docs/product/WEB_AND_MINI_APP_PLAN.md`, `docs/product/WEB_AND_MINI_APP_BUILD_PLAN.md`, `docs/product/WEB_AND_MINI_APP_MOCKUP_SPEC.md`, `docs/decisions/DECISIONS.md` (D30) — present in both trees; `feat/web-app: docs/deployment/13-webapi.md` — worktree only
- This checkout: `docs/research/CONVERSION_OPTIMIZATION_STRATEGY.md`, `docs/research/competitor-instagram-ai-song-bots-2026-10.md`, `docs/research/RESEARCH-brohit-teardown.md`, `docs/research/RESEARCH-user-chat-behaviour-2026-10.md`, `docs/product/SCOPE_OF_WORK.md`

---

## Appendix A. Raw evidence (copied 2026-12-04)

The research passes kept their raw outputs in a session scratchpad outside the repository
(`/private/tmp/claude-501/s/804384646073/scratchpad/seo/` and `…/fc/`). Those directories are **ephemeral** and
will be cleared. The key items are copied here so the document stays checkable at its date. Anything not copied
(competitor page dumps, sitemap downloads, autocomplete scripts) is gone with the scratchpad; the public URLs in
Sources can be re-fetched, but will have changed.

**A.1 `https://bayrambot.uz/robots.txt`, body** (72 bytes; identical in the 05:44 UTC capture and the 06:27 UTC
re-check):

```
User-agent: *
Disallow: /g/
Disallow: /m/
Disallow: /o/
Disallow: /api/
```

Matches `deploy/caddy/bayrambot.uz.caddy:33-42` (`handle /robots.txt { … respond … 200 }`, feat/web-app).

**A.2 `https://bayrambot.uz/robots.txt`, response headers** (`curl -sI`, 2026-12-04 06:27 UTC; `report-to`,
`nel` and `cf-ray` omitted):

```
HTTP/2 200
content-type: text/plain; charset=utf-8
content-length: 72
server: cloudflare
age: 2596
accept-ranges: bytes
last-modified: Fri, 04 Dec 2026 05:44:17 GMT
cache-control: max-age=14400
cf-cache-status: HIT
alt-svc: h3=":443"; ma=86400
```

No `via` header.

**A.3 `https://bayrambot.uz/`, response headers** (captured 2026-12-04 05:44 UTC with the ClaudeBot UA; the other
UAs and plain curl returned the same set; `report-to`, `nel`, `cf-ray` and the correlation id omitted):

```
HTTP/2 200
content-type: text/html; charset=utf-8
cache-control: no-store
content-security-policy: default-src 'self'; script-src 'self' https://challenges.cloudflare.com https://telegram.org; style-src 'self' 'nonce-…'; img-src 'self' data:; media-src https://bayrambot.uz/m/ https://bayrambot.uz/g/; connect-src 'self'; frame-src https://challenges.cloudflare.com https://oauth.telegram.org; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors https://web.telegram.org https://webk.telegram.org https://webz.telegram.org https://t.me; worker-src 'none'
referrer-policy: no-referrer
server: cloudflare
via: 1.1 Caddy
x-content-type-options: nosniff
cf-cache-status: DYNAMIC
content-encoding: gzip
alt-svc: h3=":443"; ma=86400
```

Absent: `etag`, `last-modified`, `vary`, `content-language`, `link`, `x-robots-tag`, `strict-transport-security`.
Re-check at 06:27 UTC: `via: 1.1 Caddy` and `cf-cache-status: DYNAMIC` unchanged. `http://bayrambot.uz/`
returned `HTTP/1.1 200 OK` with no redirect.

**A.4 `https://bayrambot.uz/`, full HTML** (2026-12-04 05:44 UTC; the nonce varies per response):

```html
<!doctype html>
<html lang="uz">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover" />
    <meta name="referrer" content="no-referrer" />
    <meta name="theme-color" content="#00163A" />
    <!-- bayram.webapi.app substitutes the per-response nonce (bayram.http.shell). -->
    <meta name="csp-nonce" content="7uDCuHnnAUaSxZgfEXWMAQ" />
    <title>Bayram — shaxsiy qoʻshiq</title>
    <script type="module" crossorigin src="/assets/index-BREKFAus.js"></script>
    <link rel="modulepreload" crossorigin href="/assets/index-CtCE_hRX.js">
    <link rel="stylesheet" crossorigin href="/assets/index-DlINqql_.css">
    <link rel="stylesheet" crossorigin href="/assets/index-BK6KHPsv.css">
  </head>
  <body>
    <div id="root"></div>
  </body>
</html>
```

**A.5 `https://t.me/bayram_uzbot`, head** (2026-12-04): `<title>Telegram: Launch @bayram_uzbot</title>`;
`og:title` "Bayram — Tabriklar, Qoʻshiqlar"; `og:description` "Yaqinlaringizga ismi aytilgan maxsus qoʻshiq
sovgʻa qiling! Tugʻilgan kun, toʻy va bayramlar uchun betakror tuhfa 🎁".
