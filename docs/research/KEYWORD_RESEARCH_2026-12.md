# Keyword research for bayrambot.uz (2026-12)

**Date:** 2026-12-07. **Status:** research only. Nothing in the code, the deploy or any external account was
changed to produce this document. No paid API was called and no login was used.
**Frozen at its date** (see `docs/README.md`): correct it by adding a dated note, not by rewriting.
**Revised 2026-12-07 (same day, before first commit)** after a read-only review: §1 re-ranked per language with
inflated rows relabelled, two-page keyword conflicts resolved (§6.2), the January–March deadlines re-dated (§4),
five missed clusters added, and three slugs/titles corrected. No new network calls were made for the revision.

**What this is.** A keyword pass for Bayram (https://bayrambot.uz, Telegram `@bayram_uzbot`): personalised
songs that sing a loved one's name, {price} = 15 000 soʻm per song, lyrics free. It builds on
`SEO_AND_LLM_SEO_RESEARCH` §3 (market and keyword universe), §4 (competitors) and §6 (content plan), and maps the
evidence onto the 18 public URLs that were live on 2026-12-07.

**Conventions.**
- Cite this document by section: `KEYWORD_RESEARCH_2026-12 §3.5`.
- **Every demand label (high / medium / low / unknown) is an ESTIMATE** from autocomplete position and source
  count, not a measured volume (§2). **Every difficulty label (easy / medium / hard) is an ESTIMATE** from one
  SERP snapshot taken from outside Uzbekistan (§2).
- Signal shorthand: `G` = Google suggest, `YT` = YouTube suggest, `Y`/`Ya` = Yandex suggest, `#n` = 1-based
  position in the suggestion list, `own seed` = the phrase was itself queried. `G-uz`/`G-us` = Google with
  `gl=uz`/`gl=us`.
- Keywords are written the way people type them (straight apostrophe or none: `tug'ilgan`, `tugilgan`). Copy
  proposed for the site uses the site's own letters (`oʻ`, `gʻ` with U+02BB) and `{price}` instead of a typed
  number, as `webapp/src/features/hubs/types.ts` requires.
- The live copy was read from `webapp/src/features/hubs/content/*.ts` and `webapp/src/i18n/generated/*.json`
  on branch `seo`, and every title and H1 in §3 was checked against `curl https://bayrambot.uz/<path>` on
  2026-12-07 (they match).

---

## 1. Summary — the 20 keywords to win first

**How to read this table.** Demand labels do not compare across languages (§2), so this is **four rankings, not
one**. The 20 slots are split by an explicit market-size weight, **uz-Latn 8 · ru 8 · uz-Cyrl 3 · en 1**
(ESTIMATE; method: the product's market order — Uzbek Latin primary, Russian large, Uzbek Cyrillic minor, English
1–5 % of likely traffic (§3.4) — rounded to 20 slots; Russian gets as many slots as uz-Latn because its SERPs were
the weakest found, §7.5). Within each language block, rows are ranked by (fit with the product) × (weakness of the
SERP) × (how soon the season closes). Row #9 is not "less important" than #8; it is first in another market.

**Difficulty caveat.** Every difficulty label below comes from the US-located WebSearch snapshot of §7.5 (the
uz-Latn ones partly cross-checked against `SEO_AND_LLM_SEO_RESEARCH` §4, itself partly UNVERIFIED), **not from a
`gl=uz` Google SERP**. 18 of the 20 labels are "easy" or "medium" and rest on that snapshot alone; recheck them
from Uzbekistan before committing effort. Two uz-Cyrl clusters (`нилуфар исмига шерлар`, `сунъий интеллект
кушиклари`) had no SERP captured at all (§7.5 marks them "estimate"); neither is a row below.

"Target URL" is an existing page unless marked **new** (§4). Demand and difficulty are ESTIMATES (§2).

| # | Keyword (as typed) | Lang | Intent | Demand evidence | Target URL | Difficulty |
|---|---|---|---|---|---|---|
| 1 | yangi yil qo'shiqlari 2027 (+ yangi yil qo'shiqlari, yangi yil qoshiq) | uz-Latn | free-want → convert | YT#1–2 own seed; head `yangi yil qo'shiqlari` G#1 + YT#1 (high). No 2027-stamped song page exists; rivals are 2–3-year-old listicles and `yangi-yil.uz`. Peak 15–31 Dec | `/yangi-yil` | medium |
| 2 | tug'ilgan kun tabrik qo'shiqlari / tug'ilgan kun tabrigi qo'shiq | uz-Latn | buy | G#3 + G#1 (seed `…tabrigi qo'shiq`); YT#1–3 (medium). The phrase closest to the product | `/tugilgan-kun` | easy (Google SERP is news + spam) |
| 3 | tug'ilgan kuning bilan sevgilim | uz-Latn | free-want, gift | YT#1 own seed; G#1 and #6 (high) | `/tugilgan-kun` section now → **new** `/sevgilimga` | easy |
| 4 | onajonim tug'ilgan kuningiz bilan (+ qo'shiq) / onalar haqida qo'shiq | uz-Latn | free-want, gift | G#1 + YT#3; `onalar haqida qo'shiq` G#1–2 + YT#1–2 (both high) | `/onamga` | medium (2 AI competitors rank) |
| 5 | tug'ilgan kuning bilan qizim / qizim tug'ilgan kuning bilan qoshiq | uz-Latn | greeting phrase: free-want → convert; song form: buy | Greeting phrase YT#1 + many sub-variants (free-want, **high**); song form `qizim tug'ilgan kuning bilan qoshiq` YT#4 (buy, **medium**) | `/tugilgan-kun` (recipient H3) | easy |
| 6 | tabriklash xizmati | uz-Latn | buy | G#1 + YT#1 (high); `tabriklash agentligi` G#3 + YT#5 | `/` (home) | easy (Uztelecom, OLX, junk) |
| 7 | shahzoda / dilnoza / madina ismiga qo'shiq (tier 1, §4.1) + `<name>, tug'ilgan kuning bilan` | uz-Latn | buy | "High" is the demand of the **bare prefix** `ismiga qo'shiq` (completes ~20 names in G and YT), not of any one name. Per name: Shahzoda own seed G#1 + YT#1–3, Dilnoza own seed G#1 + YT#1–2 (high); Madina only G#9 / YT#10 under the bare prefix, own seed YT#1–2 (medium on Google, high on YouTube). Mushtariy is **tier 2** until tested as its own seed (one bare-prefix hit only). Name-first greeting: uz-Cyrl `[исм] тугилган кунинг билан` is G#1 for 14 of 15 names, the strongest Google name signal in any script | **Blocked** — owner approval of sample cost (§4.1, §4 W2). Then **new** `/ism/<name>` | easy (singer bios, name dictionaries) |
| 8 | 8 mart qo'shiqlari / 8 mart tabriklari onalar uchun (+ ru `песня на 8 марта маме`) | uz-Latn (+ ru) | free-want → convert | G#1 + YT#1–3 (high); ru g#1 + y#1 (high). Peak ~1–8 Mar; refresh **both pages by 25 Jan** (they share the item and FAQ work) | `/8-mart`, `/ru/pesnya-na-8-marta` | easy (recycled school-poem blogs) |
| 9 | именная песня на заказ (+ именная песня, персональная песня) | ru | buy | G#1, Y#6; `именная песня` Y#1 + G#2 (high) | `/ru/` (also owns `заказать песню`, `песня на заказ (цена)` — without `день рождения`, §6.2) | easy (freelancer profiles only) |
| 10 | музыкальное поздравление с днем рождения на узбекском языке / ии песня на узбекском (+ с днем рождения песня на узбекском) | ru | buy | Independent evidence: `музыкальное поздравление … на узбекском языке` G#1 from the short prefix `музыкальное поздравление` (gl=uz); `ии песня на узбекском` g#3 + yt#2 under `ии песня` (both high). The g#1 + y#1 for `с днем рождения песня на узбекском` echoes its own seed and Yandex is Russia-centric (§2 limit 4), so that phrase alone counts as **medium** | `/ru/pesnya-na-den-rozhdeniya` H2 now → **new** `/ru/pesnya-na-uzbekskom` | easy (no relevant page ranks) |
| 11 | песня маме на день рождения (от дочери / от сына) + песня маме на юбилей (от детей и внуков) | ru | buy | g#2, yt#2, y#6; `песня для мамы на день рождения` g#1 + y#1; `песня маме на юбилей` g#2 + y#2, `…от детей и внуков` g#1 (all high) | `/ru/pesnya-mame` owns both (§6.2); the generic `песня на юбилей женщине` goes to **new** `/ru/pesnya-na-yubilej` (§4 W5) | easy (an academic PDF ranks for the jubilee tail) |
| 12 | заказать песню на день рождения (+ создать песню на день рождения) | ru | buy | g#2, y#5; `создать песню на день рождения` g#1 + y#1 (high) | `/ru/pesnya-na-den-rozhdeniya` only — the bare `заказать песню` stays on `/ru/` (§6.2) | medium |
| 13 | поздравление с днем рождения по имени / именное поздравление с днем рождения / музыкальное поздравление с днем рождения | ru | buy | g#1 + y#1; y#1 + g#2; y#1 + g#5 (all high). Name tails (ирина, наталья, ольга) on Yandex | `/ru/pesnya-na-den-rozhdeniya` (H2 + secondaries, §3.8) | easy–medium (thin per-name Rutube/OK videos) |
| 14 | песня папе на день рождения от дочери | ru | buy | g#1 (`до слёз`), y#3; `песня папе на день рождения` y#1, yt#3, g#4 (high) | **new** `/ru/pesnya-pape` | easy (a Google Docs file ranks) |
| 15 | песня подруге (+ с днем рождения) | ru | buy | `песня подруге` g#1, y#1, yt#2; `…с днем рождения` g#2, y#3 (high) — at the level of `песня папе` | `/ru/pesnya-na-den-rozhdeniya` item `Подруге` now → **new** `/ru/pesnya-podruge` (§4 W15). `…на свадьбу` (yt#1, g#4) stays on `/ru/pesnya-na-svadbu` | medium (T-J and mail.ru hold the text intent; no song product) |
| 16 | поздравление от деда мороза по имени / именное поздравление от деда мороза | ru | buy | g#1, y#2; `именное поздравление` → Дед Мороз g#1–3 (high). But the tails are mostly `бесплатно` and `видео`, and the SERP is video services where Дед Мороз speaks the child's name: a song is not what most of these searchers want. Window closes 31 Dec | `/ru/pesnya-na-novyj-god` | medium-hard / partial product fit |
| 17 | тугилган кун табриги (no-special-letter spelling) | uz-Cyrl | free-want → convert | G#1 + YT#1 own seed (high). The SERP (qwert.uz, vatanda.com, bilimmarkazi) confirms free-text intent | `/uz-cyrl/tugilgan-kun` | medium |
| 18 | тугилган кунинг билан кизим / углим (+ тугилган кун табриги кизимга / углимга) | uz-Cyrl | free-want → convert | `…кизим` Y#1, G#1, YT#7; `…углим` YT#1, Y#2, G#5 (high) | `/uz-cyrl/tugilgan-kun` recipient items | easy (YouTube clips, thin text) |
| 19 | янги йил табриги 2027 / янги йил кушиклари 2027 + recipient tails (`акажонимга / кудамга янги йил табриги`) | uz-Cyrl | free-want → convert | `янги йил табриги 2027` YT#4 (medium); `…кушиклари` with a year was measured only as `2026` (YT#1 + Y#1) — use `2027` only (§6.2); recipient tails YT#5–6 (low). Overall **medium** | H2 on `/uz-cyrl/` until 31 Dec + the Cyrillic Short (§5.2); hub `/uz-cyrl/yangi-yil` in **Nov 2027** (§4 W1) | hard on the head (president), medium on year + recipient tails |
| 20 | happy birthday song in uzbek / happy birthday in uzbek | en | buy / info | G-uz#1 + YT#1 for `happy birthday in uzbek`; song form YT#3 (medium) | `/en/birthday-song` H2 → optional **new** `/en/happy-birthday-in-uzbek` | easy (phrasebooks only) |

**Low priority (English, global demand — no slot).** `personalized birthday song with name` / `custom birthday
song` (G-uz#2, G-us#2, YT#2; medium SERP) → `/en/birthday-song`; `birthday song for mom from daughter` (G-uz#2,
YT#2; easy SERP) → `/en/song-for-mom`. Their "high" is worldwide demand: `gl=uz` and `gl=us` returned identical
lists with Hindi and US tails (§2 limit 3), and English is 1–5 % of likely traffic (§3.4). Make the §3.9 and §3.13
changes when convenient.

**Three things to do this week** (the New Year window closes on 31 Dec):
1. Retitle `/yangi-yil` around `Yangi yil qoʻshiqlari 2027` and add the recipient greeting block (§3.5).
2. Add the Дед Мороз angle and `2027` to `/ru/pesnya-na-novyj-god` (§3.6), keeping in mind #16 is a partial fit.
3. Upload 3–5 New Year Shorts, one of them Cyrillic, before about 20 Dec (§5.2), and add a Cyrillic New Year H2
   to `/uz-cyrl/` (#19). `/uz-cyrl/yangi-yil` is **skipped for 2026** (§4 W1).

---

## 2. Method and limits

**Autocomplete passes (2026-12-07), one per language, all free, no login, no personal data, ≥ 1.1 s between calls:**

| Language | Calls | Sources | Shape |
|---|---|---|---|
| uz-Latn | 284 | Google suggest (`client=firefox&hl=uz&gl=uz`), YouTube suggest (`ds=yt`), Yandex suggest (`uil=uz&lr=10335`, Tashkent) | 40 seeds × 3 sources (apostrophe, no-apostrophe and `oʻ/gʻ` spellings), 32 expansions × G+YT, 15 names × 2 patterns × G+YT, 20 recipient/gift/video/brand seeds × G+YT. Yandex dropped after round 1 (empty for most uz-Latn seeds) |
| uz-Cyrl | ~290 | same three | 8 Cyrillic seeds × 3; 20 modifier expansions in proper (ғ/қ/ў) and Russian-keyboard (г/к/у) spelling; 15 names × 4 patterns; 10 Latin equivalents on Google for comparison |
| ru | 227 | Google (`hl=ru&gl=uz`), YouTube, Yandex (`uil=ru&lr=10335`) | 26 seeds × 3; 15 Uzbek names; 34 modifier queries incl. letter suffixes (`заказать песню у/с/п`); 22 recipient/occasion/New Year expansions |
| en | ~167 | Google `gl=uz` and `gl=us` (seeds only), YouTube, Yandex (`uil=en`) | 7 seeds × 4; one expansion level of modifier stems; 15 names as `happy birthday <name>`, 5 as `happy birthday song <name>` |

**SERP snapshot.** Each language pass also ran a WebSearch SERP check per cluster. These results come from a
US-located search tool, not from Google with `gl=uz`; the uz-Cyrl pass was partly rate-limited (two clusters have
estimated SERPs only, §7.5). The uz-Latn difficulty labels also draw on the `SEO_AND_LLM_SEO_RESEARCH` §4
snapshot of 2026-12-04, which is itself partly UNVERIFIED.

**Demand labels (ESTIMATE).** high = returned by ≥ 2 sources with at least one at #1–3, or completed from a very
short prefix; medium = 1–2 sources or a lower position; low = one source deep in the list or only on a long
prefix; unknown = the seed returned nothing (too little volume for autocomplete, not zero searches). The four
passes used slightly different cut-offs (stated in each pass); they agree on the ordering within a language,
**not across languages**: a "high" in English is global demand, a "high" in uz-Cyrl is a smaller market than a
"high" in uz-Latn.

**Intent labels were not normalised across passes.** The uz-Cyrl pass (§7.2) labels plain greeting-text queries
"buy" (`тугилган кун табриги`, `онамга табрик тугилган кунга`, `8 март табриги`, `тўй табриги`, the vocative
`тугилган кунинг билан <recipient>` rows), while the uz-Latn pass labels the same queries "free-want"
(`tug'ilgan kun tabrigi`, `8 mart tabriklari`). The uz-Cyrl SERPs (qwert.uz, vatanda.com, bilimmarkazi) show
free-text intent, so the uz-Latn reading is the right one. §1 uses the normalised label (free-want → convert);
the appendix tables keep each pass's labels as recorded.

**Seed echoes.** A suggestion that only repeats the queried seed (or a near-copy of it) counts as **low/medium**,
not high, whatever its position; §1 states demand on independent completions from shorter prefixes where they
exist (e.g. §1 #10).

**Limits.**
1. **Suggest shows order, not volume.** No Wordstat, Keyword Planner or Google Trends numbers were used. §2.1
   is the place to add them.
2. **Spelling variants split demand.** `tug'ilgan / tugilgan / tugʻilgan / tuģilgan / tug ilgan` and
   `qo'shiq / qoshiq / qõshiq` co-exist; in Cyrillic, `туғилган / тугилган` and `қўшиқ / кушик`. A
   "medium" spread over four spellings may be a "high" in total.
3. **English is global.** `gl=uz` and `gl=us` returned identical English lists; the tails are Hindi/Tamil/US.
   English labels say nothing about Uzbekistan's share (estimate: small, mostly diaspora and foreigners).
4. **Yandex Russian is Russia-centric** even with `lr=10335`. Read it as Russian-speaking demand overall.
5. **One IP, no personalisation, one day.** Seasonal clusters (New Year now; 8 March, Hayit, Navroʻz later)
   were measured at different points of their cycle: New Year is near its peak, March occasions are not.
6. **Brand demand is zero.** `bayram bot` returns unrelated results (Bayram namazi, Turkish names, Bottrop).
7. **Raw data** lives in the session scratchpad, which is ephemeral:
   `/private/tmp/claude-501/s/804384646073/scratchpad/kw/` (uz-Latn `r1–r4.jsonl`; ru `all.jsonl`,
   `idx.txt`), `…/kw_uzcyrl/` (`r2–r7.jsonl`), `…/kw_en/` (`exp1.json`, `exp2.json`, `seeds.json`). §7 is the
   durable copy.

### 2.1 Yandex Wordstat volumes (to fill)

**Empty on purpose.** To be filled by the owner session from Yandex Wordstat (wordstat.yandex.ru, needs a Yandex
login, which this pass did not use). Suggested settings: region **Uzbekistan** (and a second column for
**Tashkent**), the last 12 months, all devices. Record the broad number and the exact-phrase number
(`"…"` or `!word` operators). Write the date of the lookup. When filled, re-rank §1 by these numbers and note what
changed in a dated note under this table.

| # | Phrase to look up (as typed) | Lang | Maps to | Broad / month (UZ) | Exact / month (UZ) | Tashkent | Peak month | Looked up on |
|---|---|---|---|---|---|---|---|---|
| 1 | tug'ilgan kun qo'shiqlari | uz-Latn | `/tugilgan-kun` | | | | | |
| 2 | tugilgan kun qoshiq | uz-Latn | `/tugilgan-kun` | | | | | |
| 3 | tug'ilgan kun tabriklari | uz-Latn | `/tugilgan-kun` (text block) | | | | | |
| 4 | tug'ilgan kuning bilan | uz-Latn | `/tugilgan-kun` recipients | | | | | |
| 5 | ismiga qo'shiq | uz-Latn | `/ismlar`, `/ism/<name>` | | | | | |
| 6 | madina ismiga qo'shiq | uz-Latn | `/ism/madina` | | | | | |
| 7 | yangi yil qo'shiqlari | uz-Latn | `/yangi-yil` | | | | | |
| 8 | yangi yil tabriklari | uz-Latn | `/yangi-yil` | | | | | |
| 9 | onalar haqida qo'shiq | uz-Latn | `/onamga` | | | | | |
| 10 | to'yga tabrik | uz-Latn | `/toy` | | | | | |
| 11 | 8 mart qo'shiqlari | uz-Latn | `/8-mart` | | | | | |
| 12 | hayit tabrigi | uz-Latn | `/hayit` | | | | | |
| 13 | tabriklash xizmati | uz-Latn | `/` | | | | | |
| 14 | sun'iy intellekt qo'shiq yaratish | uz-Latn | guide (§4 W13) | | | | | |
| 15 | тугилган кун табриги | uz-Cyrl | `/uz-cyrl/tugilgan-kun` | | | | | |
| 16 | исмига кушик | uz-Cyrl | `/uz-cyrl/` (home; §6.2) | | | | | |
| 17 | янги йил табриги | uz-Cyrl | `/uz-cyrl/` H2 now, `/uz-cyrl/yangi-yil` in Nov 2027 | | | | | |
| 18 | песня на день рождения | ru | `/ru/pesnya-na-den-rozhdeniya` | | | | | |
| 19 | именная песня | ru | `/ru/` | | | | | |
| 20 | заказать песню | ru | `/ru/` | | | | | |
| 21 | песня маме на день рождения | ru | `/ru/pesnya-mame` | | | | | |
| 22 | песня на юбилей | ru | `/ru/pesnya-na-yubilej` | | | | | |
| 23 | поздравление от деда мороза по имени | ru | `/ru/pesnya-na-novyj-god` | | | | | |
| 24 | песня на свадьбу | ru | `/ru/pesnya-na-svadbu` | | | | | |
| 25 | с днем рождения песня на узбекском | ru | `/ru/pesnya-na-uzbekskom` | | | | | |
| 26 | ramazon tabrigi | uz-Latn | `/hayit` (Ramadan lead-in; **not measured**) | | | | | |
| 27 | ramazon muborak | uz-Latn | `/hayit` (Ramadan lead-in; **not measured**) | | | | | |
| 28 | navro'z tabriklari | uz-Latn | `/navroz` (§4 W8) | | | | | |
| 29 | navruz tabriklari | uz-Latn | `/navroz` — spelling test for the slug (§4 W8) | | | | | |
| 30 | песня подруге | ru | **new** `/ru/pesnya-podruge` (§4 W15) | | | | | |
| 31 | поздравление с днем рождения по имени | ru | `/ru/pesnya-na-den-rozhdeniya` | | | | | |
| 32 | музыкальное поздравление с днем рождения | ru | `/ru/pesnya-na-den-rozhdeniya` | | | | | |
| 33 | tug'ilgan kunga sovg'a | uz-Latn | **new** gift guide (§4 W16) | | | | | |
| 34 | vatan himoyachilari kuni tabrigi | uz-Latn | `/dadamga` section (§4 W6; **not measured**) | | | | | |
| 35 | песня папе на 23 февраля | ru | `/ru/pesnya-pape` section (§4 W6; **not measured**) | | | | | |
| 36 | музыкальная открытка с днем рождения | ru | postcards, once shipped (§6.1) | | | | | |

#### 2.1.1 Wordstat lookup, 2026-12-07 (region Uzbekistan, broad match, period 03.11–02.12.2026)

Looked up in the owner's Yandex account. Counts are **Yandex searches per month in Uzbekistan** — Yandex is a
minor engine there, so read them as *relative* signals among Russian queries, never as market size. The Uzbek-Latin
terms are essentially absent on Yandex (Uzbek searchers use Google), which confirms §2: Uzbek demand must be judged
from Google/YouTube suggest and, later, GSC impressions.

| Phrase | Yandex UZ / month |
|---|---|
| песня на узбекском | **82** |
| тугилган кун табриги | **48** |
| песня на новый год | 46 |
| песня мужу | 41 |
| песня на день рождения | 29 |
| песня подруге | 18 |
| песня на свадьбу | 14 |
| tug'ilgan kun tabriklari | 11 |
| музыкальное поздравление с днем рождения | 10 |
| поздравление с днем рождения по имени | 8 |
| заказать песню · песня маме на день рождения | 4 · 4 |
| tug'ilgan kuning bilan | 3 |
| tug'ilgan kun qo'shiqlari | 2 |
| песня на юбилей | 1 |
| именная песня · поздравление от деда мороза по имени · песня папе на день рождения | 0 |
| tugilgan kun qoshiq · ismiga qo'shiq · yangi yil qo'shiqlari · yangi yil tabriklari · hayit tabrigi | 0 |

**What changed.** (1) `песня на узбекском` is the largest Russian-language number found — it backs W3
(`/ru/pesnya-na-uzbekskom`) as the first new RU page. (2) `песня мужу` (41) is larger than `песня папе` (0) on Yandex:
W7's RU partner page outranks W6's RU father page. (3) The Cyrillic `тугилган кун табриги` (48) beats every Uzbek-Latin
form on Yandex, supporting `/uz-cyrl/tugilgan-kun`. (4) `именная песня` and the Дед Мороз phrase are 0 in UZ — their
§1 demand came from Russia-centred suggest (§2 limit 4); rows #9 and #16 are lowered for Uzbekistan.

---

## 3. Keyword → page map for the 18 live URLs

Each block: the live title and H1 (2026-12-07), the primary keyword the page should own, secondary keywords,
what the live copy misses, and concrete changes. Proposed titles are ≤ 60 characters including ` · Bayram`
(`SEO_AND_LLM_SEO_RESEARCH` §5.4). Copy lives in `webapp/src/features/hubs/content/<hub>.ts` (hubs) and
`web.seo.home.*` / `web.landing.*` in the locale catalogues (homes). Hub FAQ questions are added to that hub's
`faq` array; the shared questions in `hubs.ts COMMON_FAQ` stay.

**Cross-cutting finding.** Three of the four home titles lead with phrasings that returned **zero** suggestions:
`ismli qo'shiq` / `исмли қўшиқ` (zero in all sources, both scripts) and `песня с именем на заказ` (zero; Russian
speakers type `именная песня на заказ` or `песня на заказ`). These are the cheapest fixes in the whole report.

### 3.1 `/` (home, uz-Latn)

- **Live:** title `Ismli qoʻshiq buyurtmasi — tugʻilgan kun uchun · Bayram`; H1 `Yaqiningiz ismi kuylangan qoʻshiq — tugʻilgan kun, toʻy va har qanday sana uchun`.
- **Primary:** `qo'shiq buyurtma berish` (the only completion of "order a song", low but pure buy) + `tabriklash xizmati` (high).
- **Secondary:** `ismiga qo'shiq` (high), `ismli tabriklar` (medium), `sun'iy intellekt qo'shiq yaratish` (medium). `tug'ilgan kunga sovg'a` (high, gift intent) is a `tug'ilgan kun` phrase and goes to the gift guide (§4 W16), linked from the home, not targeted by it (§6.2).
- **Misses:** `ismli qoʻshiq` is a zero-demand phrase; `tabriklash xizmati`, `buyurtma berish` and `ismiga` are absent. The title also says `tugʻilgan kun`, which competes with `/tugilgan-kun` (§6.2).
- **Changes:**
  - Title → `Qoʻshiq buyurtma berish — ismiga tabrik qoʻshigʻi · Bayram` (58).
  - Keep the H1. Add an H2 `Tabriklash xizmati: ismi kuylangan qoʻshiq-tabrik, {price} soʻm` with 2–3 sentences positioning Bayram against phone-greeting services and OLX greeters (instant, sent via Telegram).
  - Description (`web.seo.home.description`) → mention `ismiga qoʻshiq` and `tabrik`, e.g. `Yaqiningiz ismiga qoʻshiq — tabrik qoʻshigʻini buyurtma bering: tugʻilgan kun, toʻy, yubiley. Matn bepul, yozib olish {price} soʻm.`
  - FAQ to add: `Qoʻshiq buyurtma berish qancha turadi?`; `Bu oddiy tabriklash xizmatidan nimasi bilan farq qiladi?`; `Qaysi ismga qoʻshiq yozsa boʻladi?` (answer: any name, sung the way you write it).

### 3.2 `/ru/` (home, ru)

- **Live:** title `Песня с именем на заказ — на день рождения, свадьбу · Bayram`; H1 `Песня с именем близкого человека — в подарок на день рождения, свадьбу, юбилей`.
- **Primary:** `именная песня на заказ` (high, easy SERP).
- **Secondary:** `песня на заказ` (+ `цена`, `по вашей истории`), `заказать песню` (+ `в подарок`, `со своими словами`, `ии / через нейросеть`), `песня в подарок` (high), `персональная песня`, `песня с именем` (high).
- **Misses:** `именная`, `персональная`, `цена`, `по вашей истории`, `на узбекском`. The title's `песня с именем на заказ` is a zero-suggest phrase (its words still match the head terms, so this is a re-weighting, not an emergency).
- **Changes:**
  - Title → `Именная песня на заказ — в подарок, на узбекском · Bayram` (57). The fuller `…на узбекском и русском · Bayram` is 67 characters, over the limit.
  - Ownership: `/ru/` owns `заказать песню` and `песня на заказ (цена)` **without** `день рождения`; `заказать песню на день рождения` belongs to `/ru/pesnya-na-den-rozhdeniya` (§6.2 row 1). Keep `день рождения` out of the `/ru/` title, H2s and FAQ wording.
  - Add H2 `Песня на заказ: цена и сроки` (the {price} сум, minutes, not weeks; the T-Journal framing that a studio costs 50–130k RUB is in §7.5) and H2 `Песня на узбекском языке с именем` (links to the §4 W3 page when it exists).
  - Description → lead with `Именная песня на заказ с именем близкого человека…`.
  - FAQ to add: `Сколько стоит заказать песню?`; `Можно ли заказать песню по своей истории или со своими словами?` (rephrase of the shared `Можно ли со своим текстом?` so it matches the query); `Можно ли песню на узбекском языке?`.

### 3.3 `/uz-cyrl/` (home, uz-Cyrl)

- **Live:** title `Исмли қўшиқ буюртмаси — туғилган кун учун · Bayram`; H1 `Яқинингиз исми куйланган қўшиқ — туғилган кун, тўй ва ҳар қандай сана учун`.
- **Primary:** `исмига кушик` (high on YT; `исмига қўшиқ` in proper spelling returned **zero** in all three sources).
- **Primary ownership:** the bare Cyrillic `исмига кушик` belongs to this page, not to the Latin `/ismlar` directory; name pages carry only `<исм> исмига кушик` (§6.2).
- **Secondary:** `[исм] исмига табрик` (high), `сунъий интеллект кушиклари` (high, awareness). `исмига тугилган кун табриги` (high) is a `тугилган кун` phrase: it belongs to `/uz-cyrl/tugilgan-kun` (§6.2 row 1); link to it.
- **Misses:** both the word order (`исмли` vs `исмига`) and the spelling users type (`кушик`).
- **Changes:**
  - Title → `Исмига кушик — буюртма қилинг · Bayram` (38) — no `тугилган кун`, which `/uz-cyrl/tugilgan-kun` owns (the same fix §3.1 makes on the uz-Latn home). This deliberately uses the Russian-keyboard spelling users type; the H1 and body keep correct orthography and repeat the typed form once (e.g. `қўшиқ (кушик)`). **Owner decision required and to be recorded before shipping** (in `docs/decisions/`): a deliberately misspelt title (`кушик`, `тугилган`) on `/uz-cyrl/` and `/uz-cyrl/tugilgan-kun`. If it is refused, put the typed form in the description and first paragraph instead. *(Decided 2026-12-07: approved for the `<title>` only, with no page per spelling — `DECISIONS.md` D33.)*
  - Until 31 Dec 2026: H2 `Янги йил табриги 2027 — исми билан кушик (қўшиқ)` with recipient lines (`онамга`, `дадамга`, `акажонимга`, `кудамга`) — this replaces the skipped `/uz-cyrl/yangi-yil` hub (§1 #19, §4 W1). Remove or shrink it in January.
  - FAQ to add: `Исмига кушик қандай буюртма қилинади?`; `Сунъий интеллект ёрдамида исмига кушик қилса бўладими?`.

### 3.4 `/en/` (home, en)

- **Live:** title `Personalized song with a name — birthday, wedding · Bayram`; H1 `A song that sings your loved one's name — for a birthday, a wedding or any day`.
- **Primary:** `personalized song gift` (G-uz#2, YT#3) / `custom song gift` (high; US commerce SERP, hard).
- **Secondary:** `custom song gift cost` (medium), `custom song gift reviews` (high, info), `make a song for me` (high).
- **Changes (low priority; English is 1–5 % of likely traffic, estimate):** title → `Personalized song gift with their name · Bayram` (47); FAQ `How much does a custom song cost?` (answer with the fixed {price} UZS and "about USD 1.20, approximate").

### 3.5 `/yangi-yil` (New Year, uz-Latn) — **this week**

- **Live:** title `Yangi yil tabrik qoʻshigʻi — ismi bilan · Bayram`; H1 the same; recipients: Onaga va dadaga, Turmush oʻrtogʻingizga, Farzandingizga, Uzoqdagi yaqinlarga, Hamkasblar va doʻstlarga.
- **Primary:** `yangi yil qo'shiqlari 2027` (rolling over from `…2026`; G and YT complete both).
- **Secondary:** `yangi yil qoshiq` (high), `yangi yil qo'shiqlari bolalar uchun` (medium), `yangi yil tabriklari sevgilimga` (medium), `yangi yil tabrigi onamga` (low), `yangi yil tabriklari` (high, text intent), `yangi yil sovg'asi` (medium).
- **Avoid:** `yangi yil tabrigi` / `…2026` as the primary — the presidential address inflates it (navigational, §6.1).
- **Changes:**
  - Title → `Yangi yil qoʻshiqlari 2027 — ismi bilan tabrik · Bayram` (55). H1 → `Yangi yil qoʻshigʻi 2027 — yaqiningiz ismi bilan`.
  - Show a visible "updated" date and set `dateModified`; resubmit the sitemap and ping IndexNow for Yandex (`SEO_AND_LLM_SEO_RESEARCH` §5.5, §5.8).
  - H2 `Yangi yil tabriklari 2027: sevgilimga, onamga, dadamga` — 15–20 original greeting lines grouped by recipient, ending in "make it a song — the lyrics are free". Add a `Sevgilimga` recipient item (missing today).
  - H2 `Yangi yil qoʻshiqlari: bolalar uchun ham` — a short list of classic Uzbek New Year and kids' songs (informational intent), then the personal-song CTA. Mention MP3 delivery.
  - FAQ to add: `2027-yil Yangi yil qoʻshigʻini qachongacha buyurtma qilsa boʻladi?`; `Bolaga Yangi yil qoʻshigʻi ismi bilan boʻladimi?`; `Qoʻshiqni MP3 qilib olsa boʻladimi?`.

### 3.6 `/ru/pesnya-na-novyj-god` (New Year, ru) — **this week**

- **Live:** title and H1 `Новогодняя песня-поздравление с именем`.
- **Primary:** `именное поздравление от деда мороза` / `поздравление от деда мороза по имени (ребенка)` (high; g#4 `…нейросеть`).
- **Secondary:** `поздравление с новым годом 2027` (g#1, y#1), `поздравление с новым годом песня` (g#1), `песня с новым годом` + recipient tails `папа / мама` (yt).
- **Zero-suggest (do not lead with):** `песня на новый год с именем`, `поздравление с новым годом по имени`.
- **Changes:**
  - Title → `Именное поздравление от Деда Мороза — песня 2027 · Bayram` (57), so the title carries the primary instead of a zero-suggest phrase. Subject to the caveat in the next bullet: use it only if the lyrics carry Дед Мороз; otherwise fall back to `Новогодняя песня с именем — поздравление 2027 · Bayram` (54). This cluster is a partial product fit (§1 #16): most searchers want a free or video greeting.
  - H2 `Именное поздравление от Деда Мороза — песней` with a `Детям` sub-section: a song for a child by name, from Дед Мороз / Qor bobo **in the lyrics**. Only claim a Дед Мороз voice if the product can actually sing as one; otherwise say "песня, в которой Дед Мороз поздравляет ребёнка по имени".
  - Description → add `2027` and `ребёнку`.
  - FAQ to add: `Можно ли сделать именное поздравление ребёнку от Деда Мороза?`; `Успеете до 31 декабря?`.

### 3.7 `/tugilgan-kun` (birthday, uz-Latn)

- **Live:** title `Tugʻilgan kun tabrik qoʻshigʻi — ismi bilan · Bayram` (already matches #2 in §1); H1 `Tugʻilgan kun qoʻshigʻi — ismi bilan, buyurtma asosida`; recipient items: Onamga, Dadamga, Opamga va singlimga, Akamga va ukamga, Ayolimga yoki erimga, Dugonamga va doʻstimga, Qizimga va oʻgʻlimga.
- **Primary:** `tug'ilgan kun tabrik qo'shiqlari` / `tug'ilgan kun tabrigi qo'shiq`.
- **Secondary:** `tug'ilgan kun qo'shiqlari` (high, but MP3-mirror SERP), `tugilgan kun qoshiq` (high, no-apostrophe), `tug'ilgan kun qo'shiqlari mp3 skachat` (hook only), vocatives `tug'ilgan kuning bilan qizim / o'g'lim / sevgilim / jiyanim / singlim / ukajonim / dadajonim` (high–medium), `tug'ilgan kun tabriklari <recipient>ga` (opamga, singlimga high), `turmush o'rtog'imga tug'ilgan kun tabrigi` (medium).
- **Misses:** `sevgilimga` (high) and `jiyanimga` (medium) have no item; items are titled with `…ga` forms only, not the vocative `tugʻilgan kuning bilan …` forms people type; no `mp3`; no free greeting text; `turmush oʻrtogʻimga` (the neutral spouse term) is absent.
- **Changes:**
  - Title: optional → `Tugʻilgan kun tabrik qoʻshigʻi — ismi bilan, mp3 · Bayram` (57). H1 unchanged.
  - Recipient items: add `Sevgilimga` (→ `/sevgilimga` when built) and `Jiyanimga`; rename `Ayolimga yoki erimga` → `Turmush oʻrtogʻimga`; give each item one line in the vocative form (`Tugʻilgan kuning bilan, qizim!`). Set `link: "mum"` on `Onamga` if it is not already set.
  - H2 `Tugʻilgan kun qoʻshiqlari — tayyorini emas, ismi bilan yangisini oling` with a short curated list of the well-known songs (Lola, Imron, Ulugʻbek Rahmatullayev — from the SERP, §7.5) and "your own MP3 with their name". Use the no-apostrophe forms `tugilgan kun qoshiq` once in body copy.
  - H2 `Tugʻilgan kun tabriklari` — 20–30 original lines grouped by recipient, ending in `Bu tabrikni qoʻshiq qilib yuboring — matni bepul`.
  - FAQ to add: `Tugʻilgan kun qoʻshigʻini MP3 qilib olsa boʻladimi?`; `Sevgilimga tugʻilgan kun qoʻshigʻi qanday yoziladi?`; `Tabrik matni oʻrniga qoʻshiq yuborsa boʻladimi?`.

### 3.8 `/ru/pesnya-na-den-rozhdeniya` (birthday, ru)

- **Live:** title `Песня на день рождения с именем на заказ · Bayram`; H1 `Песня на день рождения с именем`; items: Маме, Папе, Сестре, Подруге, Мужу или жене, Дочери или сыну, Коллеге или другу.
- **Primary:** `песня на день рождения` (head, hard) → really the make/order tail: `заказать песню на день рождения`, `создать песню на день рождения` (g#1, y#1).
- **Secondary:** name and musical greetings (all high): `поздравление с днем рождения по имени` (g#1, y#1), `именное поздравление с днем рождения` (y#1, g#2), `музыкальное поздравление с днем рождения` (y#1, g#5); recipient × sender pairs (all high): `брату от сестры`, `сестре от сестры`, `мужу от жены`, `сыну/дочери от мамы`, `бабушке`, `мужчине`, `женщине`, `девушке`; emotional `до слёз`; `песня в подарок на день рождения` (high); `с днем рождения песня на узбекском` (medium as an echo, §2). **Owned elsewhere:** `маме от дочери/сына` (`/ru/pesnya-mame`), `папе от дочери` (future `/ru/pesnya-pape`), `песня подруге (с днем рождения)` (future `/ru/pesnya-podruge`; this page's `Подруге` item holds it until then), `музыкальное поздравление … на узбекском языке` (future `/ru/pesnya-na-uzbekskom`).
- **Misses:** the name-greeting and musical-greeting cluster above is not mapped to any page; `брату`, `бабушке`, `внучке`, `мужчине`, `женщине`, `девушке/парню` have no item; no `от кого`; no `до слёз`; no Uzbek-language section.
- **Changes:**
  - Title: optional → `Песня на день рождения на заказ — с именем · Bayram` (51).
  - H2 `Именное музыкальное поздравление с днём рождения — по имени` (the name is sung, not read; contrast with per-name stock videos), carrying `поздравление с днем рождения по имени` and `именное поздравление` in the first paragraph. The ru SERP is thin per-name Rutube/OK videos (§7.5).
  - Items: add `Брату (от сестры)`, `Бабушке`, `Внучке от бабушки и дедушки`, `Девушке или парню`. Keep `Маме` and `Папе` as **plain** items with a one-line teaser and a link (`/ru/pesnya-mame`, the future `/ru/pesnya-pape`) — no `от дочери / от сына` wording here, so the mother and father pages own those phrases (§6.2 row 3).
  - H2 `Песня с днём рождения на узбекском языке` (3–4 sentences + a sample) until the §4 W3 page exists; then link to it.
  - One sentence of `до слёз` copy: the note field is where real memories go, which is what makes it moving.
  - FAQ to add: `Можно ли песню на узбекском языке?`; `Можно ли создать песню на день рождения с помощью ИИ?` (answer honestly: yes, and you read the lyrics free first); `Сколько стоит заказать песню на день рождения?`.

### 3.9 `/en/birthday-song` (birthday, en)

- **Live:** title `Birthday song with their name, made to order · Bayram`; H1 `A birthday song with their name — made to order`.
- **Primary:** `personalized birthday song with name` / `custom birthday song`.
- **Secondary:** `ai birthday song with name` (high), `birthday song generator / maker with name` (high, hard SERP), `personalized birthday song for kids` (medium), `song for wife / husband / daughter / sister birthday` (high), `happy birthday song in uzbek` (medium).
- **Changes:**
  - Title → `Personalized birthday song with their name · Bayram` (51). H1 → `A personalized birthday song with their name — made to order`.
  - H2 `Happy birthday in Uzbek — a song with their name` (how to say it, Latin + Cyrillic, then the CTA).
  - Add a `Your child` item (kids' style, name and age).
  - FAQ to add: `Is it free?` (lyrics free; the song is {price} UZS — answers the large `free` tail honestly); `Can I download it as an MP3?`; `Can the song be in Uzbek?`.

### 3.10 `/uz-cyrl/tugilgan-kun` (birthday, uz-Cyrl)

- **Live:** title `Туғилган кун табрик қўшиғи — исми билан · Bayram`; H1 `Туғилган кун қўшиғи — исми билан, буюртма асосида`.
- **Primary:** `тугилган кун табриги` (G#1 + YT#1 in the no-special-letter spelling; free-want → convert, §2).
- **Secondary:** `туғилган кун табриги аёл кишига / эркак кишига` (high; SERP owned by one 2020 text site), `тугилган кунинг билан кизим / углим` and `тугилган кун табриги кизимга / углимга` (high, §1 #18), `исмига тугилган кун табриги` (high; moved here from the home, §3.3), `тугилган кун кушиги углимга` (medium), `тугилган кун табриги неварамга / набирамга` (medium — grandparents are the Cyrillic buyer persona), `тугилган кунингиз билан кушик мр3` (medium).
- **Misses:** the typed spelling appears once (in the intro quote); no gender split; no grandchild item; no MP3 mention.
- **Changes:**
  - Title → `Тугилган кун табриги — исми билан кушик (қўшиқ) · Bayram` (56) — `исми билан`, not `исмига`, so the title does not carry the home's primary `исмига кушик` (§6.2). Same owner decision on the typed spelling as §3.3. *(Decided 2026-12-07 — `DECISIONS.md` D33: the owner chose `Тугилган кун табриги — исми билан қўшиқ · Bayram`, typed `тугилган`, correct `қўшиқ`.)*
  - Items: add `Неварамга`, and `Кизимга / Углимга` items whose first line is the vocative `Тугилган кунинг билан, кизим!` (§1 #18). Add an `Онажоним, тугилган кунингиз билан` line on `Онамга` that links onward: this page holds `онажоним тугилган кунингиз билан` **only until** `/uz-cyrl/onamga` (§4 W11) ships; then that page owns it and the item shrinks to a teaser and a link (§6.2).
  - H2 `Тугилган кун табриги аёл кишига ва эркак кишига` with sub-sections for a colleague (ҳамкасб), a boss (раҳбар) and everyday — the split the ranking site uses — and the song as the colleague gift.
  - Write copy in the formal `сиз` form (older audience).
  - FAQ to add: `Тугилган кун кушигини мр3 қилиб юборса бўладими?`; `Исмига тугилган кун табриги қандай ёзилади?`.

### 3.11 `/onamga` (mum, uz-Latn)

- **Live:** title and H1 `Onamga qoʻshiq — tugʻilgan kun va 8 Mart uchun`; items: Tugʻilgan kuniga, 8 Martga, Yubileyiga, Shunchaki rahmat uchun.
- **Primary:** `onajonim tug'ilgan kuningiz bilan` (+ `qo'shiq`) and `onalar haqida qo'shiq` (both high).
- **Secondary:** `onamga qo'shiq` (medium; polluted by the song title *Onamga aytmang*), `tug'ilgan kun tabrigi onamga` (high), `onajonim tug'ilgan kuningiz bilan video` (medium; video intent, §5), `onalar uchun tabrik videolar` (medium), later `hayit tabrigi onamga` (medium).
- **Changes:**
  - Title → `Onamga qoʻshiq — onajonim, tugʻilgan kuningiz bilan · Bayram` (60). Keep the H1.
  - H2 `Onalar haqida qoʻshiq — onangizning ismi bilan` (why a song *about* mothers can be *to* yours).
  - H2 `Onajonim, tugʻilgan kuningiz bilan: tabrik soʻzlari` — 8–12 original lines, then the song CTA.
  - Lead the price line with "about half the price of the other name-song service" only if that stays true (`SEO_AND_LLM_SEO_RESEARCH` §4.3).
  - Add a `Hayitda` item linking to `/hayit` once built (§4 W4).
  - FAQ to add: `Onamga qoʻshiqni MP3 qilib olsa boʻladimi?`; `Bir nechta farzand nomidan yozsa boʻladimi?`.

### 3.12 `/ru/pesnya-mame` (mum, ru)

- **Live:** title `Песня маме в подарок — с её именем · Bayram`; H1 `Песня маме в подарок`; items: На день рождения, На 8 Марта, На юбилей, Просто так.
- **Primary:** `песня маме на день рождения` / `песня для мамы на день рождения` (high).
- **Secondary:** `песня маме от сына` (y#1), `…от дочери (до слёз)`, `песня маме на юбилей (от детей и внуков)` (high), `песня в подарок маме` (low).
- **Changes:**
  - Title → `Песня маме на день рождения — с её именем · Bayram` (50). H1 → `Песня маме в подарок — на день рождения и юбилей`.
  - Split the `На день рождения` item into `От дочери` and `От сына` H3s; extend `На юбилей` into an H2 `Песня маме на юбилей от детей и внуков` (several names in one song, via the note). This page, not the future юбилей page, owns "маме на юбилей" (§6.2).
  - FAQ to add: `Можно ли песню маме от всех детей и внуков?`; `Можно ли песню маме на узбекском?`.

### 3.13 `/en/song-for-mom` (mum, en)

- **Live:** title `Song for mom with her name — a gift · Bayram`; H1 `A song for mom, with her name in it`.
- **Primary:** `birthday song for mom from daughter` (high, easy).
- **Secondary:** `birthday song for mom (from son)`, `song for mom birthday` (high), `personalized song for mom` (medium).
- **Avoid:** the memorial tail of `song for mom` (`in heaven`, `who passed away`) — keep the copy clearly celebratory (§6.1).
- **Changes:** title → `Birthday song for mom — from daughter or son · Bayram` (53); H1 → `A birthday song for mom, with her name in it`; FAQ `Can it be from me and my siblings together?`.

### 3.14 `/toy` (wedding, uz-Latn)

- **Live:** title and H1 `Toʻyga qoʻshiq — kelin-kuyov ismi bilan`; items: Doʻstlar va dugonalar, Opa-singil va aka-uka, Ota-ona, Toʻy yilligiga.
- **Primary:** `kelin kuyov uchun qo'shiqlar` (medium; weak SERP).
- **Secondary:** `kelin kuyov kirib kelishi` (medium; entrance music), `to'yga tabrik` (high, text intent), `nikoh to'yi tabriklari` (medium), `sunnat to'yga tabrik` (medium; not covered).
- **Avoid as primary:** `to'y qo'shiqlari`, `to'ybop qo'shiqlar` (party playlists, exact-match albums; hard, §6.1).
- **Changes:**
  - Title: optional → `Toʻyga qoʻshiq — kelin kuyov uchun, ismlari bilan · Bayram` (58).
  - H2 `Kelin-kuyov kirib kelishi uchun qoʻshiq` (the entrance moment; only if the product's styles suit it — a duet or estrada track).
  - H2 `Toʻyga tabrik — soʻz bilan emas, qoʻshiq bilan` with 6–8 original `toʻyga tabrik` lines.
  - Add a `Sunnat toʻyi` item until the §4 W9 page exists.
  - FAQ: rephrase `Qoʻshiqni toʻyda qoʻyib bersa boʻladimi?` → `Kelin-kuyov kirib kelishiga qoʻyib bersa boʻladimi?`; add `Nikoh toʻyi uchun ham boʻladimi?`.

### 3.15 `/ru/pesnya-na-svadbu` (wedding, ru)

- **Live:** title `Песня на свадьбу в подарок — с именем · Bayram`; H1 `Песня на свадьбу в подарок`; items: Друзья и подруги, Сёстры и братья, Родители, На годовщину свадьбы.
- **Primary:** `песня в подарок на свадьбу` (high) — the title already carries it.
- **Secondary:** `песня на свадьбу дочери от мамы` / `сыну от мамы` / `от родителей` (medium), `песня сестре на свадьбу` (high), `песня подруге на свадьбу` (high), `брату на свадьбу от сестры` (medium), `на свадьбу для молодых` (medium), `песня на годовщину свадьбы (мужу от жены, родителям)` (medium), `песня на свадьбу на узбекском` (low, yt).
- **Changes:** title → `Песня в подарок на свадьбу — с именами · Bayram` (47) (optional). Turn the items into H3s that carry the query: `Дочери от мамы`, `Сыну от мамы`, `Сестре или брату на свадьбу`, `Подруге на свадьбу`, `Молодожёнам от родителей`. Add H2 `Песня на свадьбу на узбекском — для тоя`. FAQ to add: `Можно ли песню на свадьбу на узбекском языке?`; `Подойдёт ли на годовщину свадьбы?`.

### 3.16 `/en/wedding-song` (wedding, en)

- **Live:** title `Wedding song with a name — a gift for the couple · Bayram`; H1 `A wedding song for the bride and groom`.
- **Primary:** `wedding song for brother / sister` (medium; no product on page 1).
- **Secondary:** `wedding song gift` (high, hard — secondary only), `anniversary song for parents` (low), `song for sister wedding` (medium).
- **Changes:** H2 `A wedding song for your brother or sister, from you` (the Uzbek toʻy custom of a song from relatives); H2 `An anniversary song for your parents`. Title optional → `Wedding song gift — for the couple, with names · Bayram` (55).

### 3.17 `/8-mart` (8 March, uz-Latn) — refresh by 25 January

- **Live:** title `8 Mart tabrik qoʻshigʻi — ismi bilan · Bayram`; H1 `8 Mart tabrik qoʻshigʻi — onaga, opaga, ayolga`; items: Onamga, Ayolimga, Opamga va singlimga, Buvimga, Ustozimga.
- **Primary:** `8 mart qo'shiqlari` (high). **Secondary:** `8 mart tabriklari` (high), `…onalar uchun` (medium), `…ustozlar uchun` (medium).
- **Changes (by 25 January, together with §3.18 — the two pages share the item and FAQ work; peak ~1–8 Mar):** title → `8 Mart qoʻshiqlari — onaga, opaga, ismi bilan · Bayram` (54); H2 with a short curated list of popular songs about women and mothers (the listicle intent the SERP rewards) + an `8 mart tabriklari onalar va ustozlar uchun` block of original lines; set `link: "mum"` on `Onamga`. FAQ: `8 Mart qoʻshigʻini bir nechta ayolga bir vaqtda buyurtma qilsa boʻladimi?` exists — keep.

### 3.18 `/ru/pesnya-na-8-marta` (8 March, ru) — refresh by 25 January

- **Live:** title `Песня на 8 Марта с именем — маме, жене · Bayram`; H1 `Песня на 8 Марта с именем — маме, жене, сестре`.
- **Primary:** `песня на 8 марта маме` (high; the only clearly buy-intent 8 March phrase).
- **Secondary:** `песня для мамы на 8 марта` (y#4), `песня в подарок маме на 8 марта` (not measured; from the SERP listicle), `песня на 8 марта с именем` (zero-suggest — fine to keep in the H1, don't expect volume).
- **Avoid:** the matinee head `песня на 8 марта` (school songs) and `дарят всем подарки` (one existing song).
- **Changes (by 25 January, with §3.17):** title → `Песня на 8 Марта маме, жене — с именем · Bayram` (47); an option `от детей` (several children's names in one song); link `Маме` to `/ru/pesnya-mame`.

---

## 4. Wave-2 pages to build, ranked

Rules carried from `SEO_AND_LLM_SEO_RESEARCH`: slugs are ASCII, hyphenated, apostrophe-free (§5.3) — Uzbek pages
use ASCII Uzbek Latin with the apostrophe dropped (`/toy`, `/tugilgan-kun`), and uz-Cyrl pages reuse the uz-Latn
slug under `/uz-cyrl/`; "page live by" is 4–6 weeks before the peak (§3.4); recipients start as **sections**
inside hubs and get their own page only when GSC shows impressions (§6.1) — the exceptions below are recipients
whose own query is high and whose SERP is weak. A new hub needs a `PublicRoute` per language in
`webapp/src/seo/registry.ts` and copy in `features/hubs/content/` (`hubs.ts` header). **Occasions that need an
owner decision are marked.** Rows W1–W14 are ranked W1 (first) to W14; W15–W16 were added in the 2026-12-07
revision and are placed by their "Live by" date, not their number. Cite a row as `§4 W3`.

| Rank | Page | Slug per language | Target keywords (demand, ESTIMATE) | Why | Live by |
|---|---|---|---|---|---|
| W1 | New Year, uz-Cyrl | `/uz-cyrl/yangi-yil` | `янги йил табриги 2027` (medium), `янги йил кушиклари 2027` (not measured with 2027; the `2026` form was YT#1 + Y#1), `янги йил табриклари` (high), `онамга / дадамга / акажонимга / кудамга янги йил табриги` (low) | The Cyrillic head is navigational (the presidential address); only the year and recipient tails are open, on medium suggest evidence. A new hub (route, copy, hreflang, sitemap) in 5 days, then indexing during the 20–31 Dec peak, is not worth it this year. **Default: skip for 2026** — carry the Cyrillic tails as an H2 on `/uz-cyrl/` (§3.3) plus the Cyrillic Short (§5.2). Title in the typed spelling (`кушик`), H1 proper, when built | **Skip for 2026; build in November 2027** |
| W2 | Name pages + directory | uz-Latn `/ismlar` (directory, H1 `Ismiga qoʻshiq — ismlar`) and `/ism/<name>`; Cyrillic spellings and `<исм> исмига кушик` on the same page (the bare `исмига кушик` stays on `/uz-cyrl/`, §6.2) | `<name> ismiga qo'shiq` (tier 1, §4.1: Shahzoda and Dilnoza high on their own seed; Madina medium on Google, high on YouTube; Mushtariy untested as own seed → tier 2), `<Name>, tug'ilgan kuning bilan` (**co-primary**: uz-Cyrl `[исм] тугилган кунинг билан` is G#1 for 14 of 15 names; the uz-Latn name-first form is medium), uz-Cyrl `[исм] исмига кушик / исмига тугилган кун табриги` (high) | Strongest buy signal and the weakest SERP in every script (singer bios, name dictionaries, Telegram channels). Google returned nothing for `<name> ismiga qo'shiq` for about half the names, so the name-greeting form carries the Google side. **Format slug: `ismiga`, not `ismga`** — `ismga qo'shiq`, `ismli qo'shiq`, `shaxsiy qo'shiq` and `qo'shiq sovg'a` returned zero | No season. **Blocked** on owner approval of sample generation cost (§4.1) |
| W3 | Uzbek-language song, for Russian speakers | `/ru/pesnya-na-uzbekskom` (H1 `Песня с днём рождения на узбекском языке — с именем`) | `музыкальное поздравление с днем рождения на узбекском языке` (high), `ии песня на узбекском` (high), `песня на узбекском языке` (high, info), `с днем рождения песня на узбекском` (medium — seed echo, §2) | Bayram's sharpest differentiator; no page on the web answers it. Uzbek lyrics with a Russian translation beside them | January 2027 |
| W4 | Hayit | `/hayit` (uz-Latn first; `/uz-cyrl/hayit` later) | `hayit tabrigi` (high), `hayit muborak` (high), `hayit tabrigi onamga` (medium), recipient variants opalar / akajonim / dugonamga; Ramadan lead-in `ramazon tabrigi`, `ramazon muborak` (**not measured**, §2.1) | G#1 + YT#1; no hub today. Ramazon hayiti is **provisionally ~9–10 Mar 2027** (Ramadan 1448 starts about 8 Feb 2027; `SEO_AND_LLM_SEO_RESEARCH` §3.4 says 9 Mar, the keyword pass estimated ~10 Mar). It is **unofficial until the Muslim Board of Uzbekistan announces it: page copy must not print a fixed date before then.** Searches build through Ramadan, so a Ramadan greeting section opens the page. Qurbon hayiti ~16–17 May 2027 (also provisional). Never pair bare `hayit` (Haiti, hayit namozi) | **Ramazon hayiti: end of January 2027** (4–6 weeks before the ~9 Mar peak, §3.4 rule; searches build from ~8 Feb). **Qurbon hayiti: refresh by mid-April 2027** |
| W5 | Jubilee | `/ru/pesnya-na-yubilej`, `/yubiley` | ru `песня на юбилей` (high), `…женщине` / `…мужчине` (high, by age 50/55/60/70/75/80), `песня подруге на юбилей 50 лет` (medium); uz `yubiley tabriklari` (low), `60 yillik yubiley tabriklari` (low; muchal 63 angle) | RU SERP is the weakest found (an academic PDF ranks). Age is a strong modifier: H2s per age. uz version is thinner — build it second. `песня маме на юбилей` stays on `/ru/pesnya-mame` (§6.2) | Evergreen; **after 8 March 2027** (out of the March sprint) |
| W6 | Father | `/ru/pesnya-pape`, `/dadamga` | ru `песня папе на день рождения (от дочери, до слёз)` (high), `…от семьи`, `песня папе на юбилей от детей и внуков` (medium); uz `tugilgan kun tabrik dadamga` (medium), `tug'ilgan kuning bilan dadajonim` (medium), `ota haqida qo'shiq` (medium, YT only) | High RU demand, weak SERP, no father page. 23 February and 14 January (Vatan himoyachilari kuni) were **not measured** in this pass (§2.1 #34–35) — add them as sections, and set an occasion deadline, only if Wordstat shows demand | **January 2027, evergreen** (no occasion deadline until Wordstat confirms 14 Jan / 23 Feb) |
| W7 | Partner | `/sevgilimga` (uz); ru `/ru/pesnya-muzhu` and `/ru/pesnya-zhene` | uz `tug'ilgan kuning bilan sevgilim` (high), `tug'ilgan kun tabriklari sevgilimga` (medium), `sevgilimga tabrik` (medium), `sevgilimga sovg'a` (medium), `yangi yil tabriklari sevgilimga` (medium); ru `песня мужу (на день рождения, от жены, до слёз)` (high), `песня любимому мужу` (high), `песня жене на день рождения / от мужа` (high/medium) | Very weak uz SERP (ok.ru, .ru poem farms). One page covers birthday, New Year and 14 Feb. RU: never target bare `песня жене` (Женевьева) | **mid-Jan 2027** (for 14 Feb) |
| W8 | Navroʻz | `/navroz` (slug rule: ASCII Uzbek Latin, apostrophe dropped, as `/toy`) | `navro'z bayrami tabriklari` (medium), `navro'z tabriknoma` (G#1), `navro'z muborak` (Y#9); spelling variant `navruz` (**not measured**, §2.1 #28–29) | Medium demand, 21 March. `navruz` (Russian-style transliteration) is also widely typed and is the spelling `SEO_AND_LLM_SEO_RESEARCH`'s Trends query uses, but this pass measured only `navro'z`: test both before the slug is fixed, and use `/navruz` only if it clearly wins (record why, since it breaks the slug rule). No RU data was collected for `/ru/pozdravlenie-s-navruzom` (proposed in `SEO_AND_LLM_SEO_RESEARCH` §6.1) — look it up in Wordstat first | **≤ 10 Feb 2027** (mid-Feb is the outer edge of the 4–6-week rule for a brand-new URL) |
| W9 | Sunnat toʻyi | `/sunnat-toyi` | `sunnat to'yga tabrik` (medium), `hatna to'yga tabriklar` (YT#6), uz-Cyrl `суннат тўй табриги` (low) | Appeared unprompted in uz-Latn and uz-Cyrl; little competing content (`SEO_AND_LLM_SEO_RESEARCH` §6.1 #9, UNVERIFIED) | Evergreen |
| W10 | Children (daughter / son) | Section on `/tugilgan-kun` now; page `/qizimga` only when GSC shows impressions | `tug'ilgan kuning bilan qizim` (high), `…o'g'lim` (high), `tug'ilgan kun qo'shiqlari qizim / o'g'il bolalar` (medium); uz-Cyrl `тугилган кун табриги кизимга / углимга` (high); ru `песня на день рождения дочери / сыну (от мамы)` (high) | Strong in all three languages, but the §6.1 rule (sections first) holds — the section can be written now | With §3.7 |
| W11 | uz-Cyrl mirrors | `/uz-cyrl/onamga`, then `/uz-cyrl/8-mart`, `/uz-cyrl/toy` | `онажоним тугилган кунингиз билан` (high, easy SERP: Pinterest and ok.ru at #1–2); `8 март табриги (узбекча)` (high, fragmented SERP); `тўй табриги` (medium) | `/uz-cyrl/onamga` has the best uz-Cyrl evidence after New Year; when it ships it takes `онажоним тугилган кунингиз билан` over from `/uz-cyrl/tugilgan-kun` (§6.2). 8 Mart in Cyrillic is largely captured by Russian queries; open with `табриги`, not `песня` | onamga: Jan; 8-mart: **optional, ≤ 1 Feb only if W4 and W8 are on time**, else 2028; toy: later |
| W12 | English Uzbek-greeting page | `/en/happy-birthday-in-uzbek` | `happy birthday in uzbek` (medium), `happy birthday song in uzbek` (medium), `uzbek birthday song` (low), `happy birthday uzbek version` (low) | The only Uzbekistan-specific English niche; near-zero competition (Omniglot has no Uzbek version). Start as an H2 on `/en/birthday-song` (§3.9); split out only if it gets impressions | Optional |
| W13 | AI-song guide (wave 3, `SEO_AND_LLM_SEO_RESEARCH` §6.5) | uz `/qollanma/suniy-intellekt-qoshiq` (slug illustrative), uz-Cyrl `/uz-cyrl/qollanma/suniy-intellekt-qoshiq` (the Latin slug under `/uz-cyrl/`, like `/uz-cyrl/tugilgan-kun` — never the typed `kushik`), ru guide on vc.ru / sostav.ru first | `sun'iy intellekt qo'shiq yaratish / yozish` (medium), `ai qo'shiq yaratish` (medium), `сунъий интеллект кушик ясаш` (low), `создать песню на день рождения с помощью ии` (medium) | Creator intent is a direct fit, but the `sun'iy intellekt qo'shiqlari` head is listeners of viral AI covers. Lead with "your words, your name" (UZA frames AI songs negatively). Be honest vs Suno | Wave 3 |
| W14 | Teachers' Day | `/ustozlarga` (illustrative) | `ustozlar kuniga tabrik` (high), `ustozga atalgan qo'shiqlar` (medium, YT), `ustozlar kuniga tabrik video` (medium); en `song for teachers day` (high, global) | High demand, but the `teachers_day` occasion was **retired by the owner on 2026-11-26** (`SEO_AND_LLM_SEO_RESEARCH` §3.4). **Do not build without asking** | end of Aug 2027 if approved (1 Oct) |
| W15 | Female friend, ru | `/ru/pesnya-podruge` | `песня подруге` (high: g#1, y#1, yt#2), `песня подруге с днем рождения` (high: g#2, y#3, yt#4), `песня в подарок подруге на день рождения` (medium), `заказать песню подруге` (low) | Demand at the level of `песня папе` (W6) and no song product on page 1 (T-J and mail.ru hold the text intent; medium). `…на свадьбу` stays on `/ru/pesnya-na-svadbu` and `…на юбилей 50 лет` on the jubilee page (§6.2). Until it ships, the `Подруге` item on `/ru/pesnya-na-den-rozhdeniya` holds the birthday phrase | Evergreen; **March 2027, after 8 March** |
| W16 | Birthday gift guide, uz-Latn | `/tugilgan-kunga-sovga` (illustrative) | `tug'ilgan kunga sovg'a` (high: G#2, YT#1 own seed), `tug'ilgan kun sovg'alari` (YT#8), `tug'ilgan kunga sovg'a olish` (low) | Commercial gift intent; the SERP is brand-blog listicles (LG, Meest, Graver Studio; medium), as the SERP pass suggested. A gift-ideas guide with the named song as one idea, linked from `/` and `/tugilgan-kun`; the DIY `yasash` tail is not the target. `sevgilimga sovg'a` stays with W7 | Evergreen; **April 2027** |
| — | Graduation, 23 Fevral, 14 January, Ramadan, Valentine's as its own page | — | **Not measured** in this pass (Ramadan: `ramazon tabrigi`, `ramazon muborak`, from ~8 Feb; also the `navruz` spelling) | Fold Valentine's into `/sevgilimga` (W7) and Ramadan into `/hayit` (W4) as a lead-in section. Look graduation, 23 Fevral, 14 January and Ramadan up in Wordstat (§2.1) before planning a page | — |

**January–March load (revised).** The first draft put about nine deliverables into January to mid-February. The
revised sequence, by date: W7 partner (mid-Jan) · W3 Uzbek-language RU page and W6 father (January, no hard
deadline) · both 8 March refreshes, §3.17 + §3.18 (**25 Jan**) · W4 Hayit (**end of Jan**) · W8 Navroʻz
(**≤ 10 Feb**) · `/uz-cyrl/8-mart` only if W4 and W8 are on time. W5 jubilee and W15 move after 8 March; W16 to
April. If January slips, drop in this order: `/uz-cyrl/8-mart`, W6, W3 — never the 25 Jan refreshes, which reuse
live pages.

### 4.1 Name pages (W2): which names, and the safeguards

**Names with evidence (ESTIMATE tiers from suggest coverage):**

| Tier | uz-Latn (`<name> ismiga qo'shiq`) | uz-Cyrl (`исмига кушик / табрик / тугилган кун табриги`) | ru (`песня с именем <имя>`) | en (`happy birthday <name> song`) |
|---|---|---|---|---|
| 1 | Shahzoda, Dilnoza, Madina | Нилуфар, Мадина, Феруза, Наргиза, Дилноза, Азиза | Мадина, Зарина, Малика | Madina, Malika |
| 2 | Mushtariy (one bare-prefix hit, G#1; not yet tested as its own seed — promote only after testing), Kamola, Zilola, Malika, Zarina, Mohinur, Sevinch, Munisa, Ruxshona, Mubina, Farangiz, Munira, Gulsanam, Muhammad, Sevara, Nilufar | Шахноза, Нигора, Камола, Гулноза, Малика, Юлдуз, Зухра, Сафия, Рухшона, Мохира, Динара, Хадича, Мухаммад | Азиза, Камила (yt/g only) | Aziza, Zarina, Aziz |
| 3 | Aziza, Sardor, Bobur, Jasur, Aziz (YT only); long tail Maftuna, Feruza, Soliha, Umida, Sarvinoz, Zuhra, Hadicha, Marjona, Mahliyo, Farzona, Robiya, Muxlisa, Muslima, Jasmina, Zahro | — | the other 10 tested names: zero-suggest | Dilnoza, Mohinur, Sevara, Sardor, Shahzoda, Gulnoza, Kamola, Nilufar (exact-match only) |

**Recommendations.**
- Start with **~15–20 female names** from tier 1–2 plus Muhammad (male names are consistently weaker). This sits
  inside the "about 30 names with autocomplete evidence" ceiling of `SEO_AND_LLM_SEO_RESEARCH` §6.2 safeguard 3.
- **One page per name, in Uzbek Latin**, carrying the Cyrillic spelling, the `<исм> исмига кушик` and
  `<исм> тугилган кунинг билан` phrasings (never the bare `исмига кушик`, which `/uz-cyrl/` owns, §6.2) and a
  pronunciation note on the page (§6.2 safeguards 2 and 4: no name × occasion × script pages). Separate
  `/uz-cyrl/ism/<name>` pages only if Yandex or GSC later show Cyrillic impressions on the Latin page.
- **No Russian name pages in wave 2**: only 3–5 of 15 Uzbek names registered in Russian. No English name pages
  (`happy birthday <name>` is typed by Uzbek users in Latin — it belongs in an H2 on the uz page:
  `Happy birthday Madina — qoʻshiq`).
- **Title: the name-greeting is co-primary.** uz-Cyrl `[исм] тугилган кунинг билан` is G#1 for 14 of 15 names, the
  strongest Google name signal in any script, while `<name> ismiga qo'shiq` was empty on Google for about half the
  names. Title pattern: `Madina, tugʻilgan kuning bilan — ismiga qoʻshiq · Bayram` (56). The longer
  `Madina ismiga qoʻshiq — Madina, tugʻilgan kuning bilan · Bayram` is 63, over the 60-character limit
  (it fits only names of three letters or fewer).
- Each page: H1 `Madina ismiga qoʻshiq — tugʻilgan kun tabrigi`; the meaning of the name (to take the slot
  ismlar.com and myfarzand.uz hold); an original 4–8-line poem (the `<исм> исмига шерлар` free-want funnel); a
  `Madina, tugʻilgan kuning bilan` section; a playable 20–30 s sample; a CTA with the name prefilled.
- For names shared with famous singers (Shahzoda, Madina), the title pattern above already puts `tugʻilgan kuning bilan`
  first, which separates the intent from the singer.
- **Hard requirements from §6.2:** a real sample of that name sung (generation credits need **explicit owner
  approval with count and cost** — e.g. 20 names × 1 render), names from this public demand list and **never from
  customer orders**, and never a customer render reused as a sample. Check that singer-collision names render
  without a refusal before publishing.
- The cheaper first step is the same ladder as **YouTube Shorts** (§5), with web pages following once samples exist.

---

## 5. YouTube and Telegram opportunities

### 5.1 Where Google shows video (from the SERP snapshot, §7.5)

| Cluster | What ranks | What it means |
|---|---|---|
| `tug'ilgan kun tabrigi video`, `tabrik video`, `singlimga / opamga tabrik video` (uz-Latn) | 9 of 9 results are YouTube, plus an Instagram account selling "Ismga mos video" | A web page will not win; YouTube can |
| `yangi yil tabrigi 2027`, `yangi yil tabrigi video` (uz-Latn); `янги йил табриги 2026` (uz-Cyrl) | YouTube nearly exclusively (and the presidential address); Shorts at #4, #6, #11–12 in Cyrillic | Shorts rank on the head term this month |
| `<name> tug'ilgan kuning bilan`, `[исм] исмига тугилган кун табриги`, `азиза тугилган кунинг билан` | YouTube name-videos by individuals; Telegram channels selling named greetings; a suno.com user song at #5 | Per-name video demand is real and unserved by any per-name page |
| `qizim / o'g'lim` kinship clusters (both scripts) | YouTube 5+ times in the top 10 | Pair each kinship section with a Short of the same title |
| `онажоним тугилган кунингиз билан` | Pinterest, ok.ru, then ~half YouTube | Weak, video-heavy SERP |
| ru `поздравление с днем рождения по имени песня` | Per-name Rutube and OK.ru videos; a competitor channel (`rutube.ru/u/podarok`) running one video per name | The programmatic name-video play exists in Russian already |
| en `happy birthday madina song` and other names | No matching web page; served on YouTube (suggest) | Same ladder works in English titles |

Autocomplete agrees: **YouTube suggest was the richest source** for song and name queries in uz-Latn and uz-Cyrl;
Google returned nothing for `<name> ismiga qo'shiq` for about half the tested names while YouTube completed all 15.

### 5.2 Upload strategy

- **One Bayram channel**, as in `SEO_AND_LLM_SEO_RESEARCH` §9.4: lyric or static-card videos of 1–2 minutes plus
  Shorts. Descriptions open with the hub link and `t.me/bayram_uzbot?start=yt_<video>` (§8.4 scheme); Uzbek Latin
  first, then a Russian block. Embed on the matching hub with `VideoObject`.
- **Now (before ~20 Dec):** 3–5 New Year Shorts titled `Yangi yil tabrigi 2027 — <ism> uchun qoʻshiq` and one
  Cyrillic `2027 Янги йил табриги — исмингиз билан кушик`.
- **Name ladder:** `<Ism> tugʻilgan kuning bilan — ismiga qoʻshiq | Bayram` (uz-Latn), `<ИСМ> ТУГИЛГАН КУНИНГ
  БИЛАН — исмига кушик` (uz-Cyrl), and for the YouTube-only English pattern `Happy Birthday <Name> — song with
  name`. Start with the tier-1/2 names of §4.1. Demo or consented names only; **credits need owner approval**.
- **Kinship ladder:** `Qizim, tugʻilgan kuning bilan — qoʻshiq`, `Onajonim, tugʻilgan kuningiz bilan — qoʻshiq`,
  `Tugʻilgan kun tabrigi qoʻshiq` (the phrase lives on YouTube, §3.7), `Kelin kuyov uchun qoʻshiq`.
- **Spelling:** titles use the form that completes best on YouTube — `tugilgan kun qoshiq` without apostrophes
  completes better than the apostrophe form; Cyrillic titles use `тугилган / кушик`.
- **Russian:** mirror the name and kinship Shorts on **Rutube and OK.ru**, where the RU SERP shows video
  (`С днём рождения, Мадина! — песня с именем`, `Песня маме на день рождения от дочери`).
- **Suno interception:** Uzbek YouTube queries `suno ai haqida`, `suno ai ishlatish` showed up in the English pass.
  One Uzbek tutorial/comparison (`Suno oʻrniga — tayyor qoʻshiq ismi bilan`) catches that demand.

### 5.3 Telegram and other off-site surfaces seen in the SERPs

- **Indexed Telegram channels rank** for greeting queries: `t.me/s/TUGILGAN_KUN_TABRIKNOMALARI` (#2–4, ~2.8k
  subscribers, sells named greetings through a bot), `t.me/s/tabrik_nomalar` (~3.7k, Cyrillic), `t.me/s/toy_tabriklari`
  (#1–2 for `тўй табриги`), `t.me/s/kelin_kuyovtv`. A public Bayram channel's `t.me/s/` preview is indexable:
  posts titled with the same name and kinship phrases are a second surface. These channels are also ad partners
  (`c_<channel>_<yyyymm>`, §8.4).
- **OLX** `Xizmatlar → tabriklar` ranks for `tabriklash xizmati`; a Bayram listing is cheap.
- **Russian listicles** on vc.ru, sostav.ru, tenchat.ru, tproger.ru fill page 1 for AI-song and gift queries and
  are cited by LLMs; a Bayram post there ("ИИ-песня на день рождения на узбекском и русском") is faster than
  ranking the site. Telegram-bot competitors (`@melodikaaa_bot`, from 300 RUB) appear inside them.
- **English directories** (Product Hunt, AlternativeTo, Peerlist, ToolPilot, There's An AI For That, Futurepedia)
  hold about a third of page 1 for `birthday song maker`, and Trustpilot/Product Hunt show for `custom song gift`.

---

## 6. Keywords to avoid, and cannibalisation risks

### 6.1 Keywords to avoid as page targets

| Keyword(s) | Lang | Why |
|---|---|---|
| `ismli qo'shiq`, `ismga qo'shiq`, `shaxsiy qo'shiq`, `qo'shiq sovg'a`, `ismingizga qo'shiq`, `qo'shiq buyurtma qilish` | uz-Latn | Zero suggestions in G, YT and Y. Use `ismiga qo'shiq` and `qo'shiq buyurtma berish` |
| `исмга қўшиқ`, `исмли қўшиқ`, `қўшиқ буюртма`, `табрик қўшиқ`, `исмли кушиклар`, `исмли табрик` | uz-Cyrl | Zero in all sources |
| `песня на новый год с именем`, `поздравление с новым годом по имени`, `песня на 8 марта с именем`, `песня на день рождения с именем`, `песня с именем на заказ` | ru | Zero-suggest: the phrases that describe the product best are not what people type. Keep in copy, don't lead with them |
| `песня на заказ ташкент`, `заказать песню ташкент`, `песня на заказ узбекистан` | ru | Zero-suggest; no geo pages |
| `yangi yil tabrigi prezident`, `шавкат мирзиёев янги йил табриги`, bare `yangi yil tabrigi (2026)` | uz | Navigational (presidential address); inflates the head term |
| `tug'ilgan kun qo'shiqlari mp3 skachat`, `песня на день рождения скачать (бесплатно)`, `birthday song with name mp3 free download`, `тўйлар муборак мр3 скачать бесплатно` | all | Free-download intent: a hook (mention MP3 delivery), not a target |
| `to'y qo'shiqlari`, `to'ybop qo'shiqlar`, `тўйбоп қўшиқлар 2026`, `тўйлар муборак қўшиғи`, `uzbek wedding songs` | uz, en | Party playlists and specific existing songs |
| bare `onamga`, `onamga aytmang`, `онамга мактуб / хат`, `онажоним согиндим кушиги` | uz | Song and film titles own the seed |
| bare `eriga`, `akamga`, `yubiley`, `navro'z`, `hayit`, `xotinimga` | uz-Latn | Hijacked (Ertiga, Akame ga Kill, Yubileynoe biscuits, the singer Navroʻz Sobirov, Haiti, hayit namozi). Always pair with `tabrik` / `qo'shiq` |
| `табрик` (bare), `табрикот барои зодруз` | uz-Cyrl | Google with `hl=uz` returns Tajik for 9 of 10 slots |
| `8 марта песня / поздравления` under the Cyrillic `8 март` seed; `песня на 8 марта дарят всем подарки` | uz-Cyrl, ru | Russian leakage; one specific existing song |
| bare `песня жене`, `песня женевье`, `звезда по имени солнце`, `песня сестрёнка`, `братуха` | ru | Homophones and existing songs |
| `песня на никах` | ru | Tails are Tatar |
| `sun'iy intellekt qo'shiqlari`, `сунъий интеллект кушиклари`, `ai song generator (free)`, `нейросеть песня бесплатно`, `сгенерировать песню своим голосом`, `suno ai`, `suno песня` | all | Listeners of AI covers or free-tool seekers; a guide at most (§4 W13), never a hub target |
| `telegram bot qo'shiqlar`, `telegram song bot`, `бот песня телеграм` | all | Music-download bots, or no category at all |
| `bayram bot` | uz | Zero brand demand, ambiguous (Bayram namazi, Turkish names) |
| `tug'ilgan kun rasmlari` (high), `музыкальная открытка с днем рождения` (ru, g#1 + y#1, with name tails) | uz, ru | Image and card intent. **Conditional: avoid only while postcards are unshipped — this becomes a target when the postcard feature ships** (§2.1 #36) |
| `tabriknoma yasash`, `тўйга таклифнома`, `туғилган куним`, `қўшиқлар 2026`, `uzbek songs` | uz, en | DIY cards, invitations, self-birthday, generic music |
| `song for mom in heaven (from daughter)`, `wedding song gift canvas`, `custom songs` (game mods), `happy birthday song name wala`, `women's day song` (Indian regional) | en | Memorial, physical prints, Beat Saber/Geometry Dash, Hindi audience |
| `… video` queries (`tabrik video`, `tug'ilgan kun tabrigi video`, `birthday song with name and photo`) | all | The site does not make video; win them on YouTube (§5) and mention video on the site only once video output exists |

### 6.2 Cannibalisation risks between pages

| Risk | Pages | Resolution |
|---|---|---|
| Home titles say "birthday" | `/` vs `/tugilgan-kun`; `/uz-cyrl/` vs `/uz-cyrl/tugilgan-kun`; `/ru/` vs `/ru/pesnya-na-den-rozhdeniya` | Homes own the format and order terms (`qo'shiq buyurtma berish`, `tabriklash xizmati`, `ismiga` inside the order phrase, `именная песня на заказ`, `заказать песню`, `песня на заказ (цена)`, `песня в подарок`, `исмига кушик`); birthday hubs own every `tug'ilgan kun` / `тугилган кун` / `день рождения` phrase, including `заказать песню на день рождения` (`/ru/pesnya-na-den-rozhdeniya`, not `/ru/`) and `исмига тугилган кун табриги`. Drop `tugʻilgan kun uchun` from the uz home title (§3.1); the `/uz-cyrl/` title carries no `тугилган кун` and the `/uz-cyrl/tugilgan-kun` title carries no `исмига` (§3.3, §3.10) |
| "Order" terms twice in Russian | `/ru/` vs a separate `/ru/imennaya-pesnya` or `/ru/zakazat-pesnyu` (suggested in the SERP pass) | Retarget `/ru/` instead of adding a page; build a separate order page only if GSC shows `/ru/` ranking for the order terms on page 2+ |
| Mother in three places | `/onamga` vs the `Onamga` items on `/tugilgan-kun` and `/8-mart`; `/ru/pesnya-mame` vs `/ru/pesnya-na-8-marta` `Маме` | Mother pages own `onajonim…`, `onalar haqida qo'shiq`, `песня маме (на день рождения)`. The items on other hubs stay short and link to the mother page (`HubItem.link`): on `/ru/pesnya-na-den-rozhdeniya` the item is plain `Маме` (no `от дочери / от сына`, which `/ru/pesnya-mame` owns as H3s, §3.8, §3.12); the same for `Папе` once `/ru/pesnya-pape` exists |
| Mother, uz-Cyrl | `/uz-cyrl/tugilgan-kun` `Онамга` item vs future `/uz-cyrl/onamga` (§4 W11) | Until W11 ships, `/uz-cyrl/tugilgan-kun` holds `онажоним тугилган кунингиз билан` as an item that links onward; once `/uz-cyrl/onamga` exists, that page owns it and the item shrinks to a teaser and a link |
| Mother's jubilee | `/ru/pesnya-mame` vs future `/ru/pesnya-na-yubilej` | `песня маме на юбилей (от детей и внуков)` lives on `/ru/pesnya-mame`; the jubilee page owns the generic and age-bracket terms and links to it |
| Partner | Future `/sevgilimga` vs `Sevgilimga` items on `/tugilgan-kun`, `/yangi-yil` | Items link to `/sevgilimga` once it exists; the page owns `tug'ilgan kuning bilan sevgilim`, `sevgilimga tabrik / sovg'a` |
| Father | Future `/dadamga`, `/ru/pesnya-pape` vs `Dadamga` / `Папе` items | Same pattern |
| Uzbek-language RU page | Future `/ru/pesnya-na-uzbekskom` vs the interim H2 on `/ru/pesnya-na-den-rozhdeniya` | When the page ships, shrink the H2 to two sentences and a link |
| Name pages vs home vs directory | `/ism/<name>` vs `/ismlar` vs `/` | Name pages own `<name> ismiga qo'shiq` and `<Name>, tug'ilgan kuning bilan`; `/ismlar` owns the bare `ismiga qo'shiq` and `ismiga atalgan qo'shiqlar`; the home keeps `ismiga` only inside the order phrase |
| Bare Cyrillic `исмига кушик` | `/uz-cyrl/` (home primary, §3.3) vs Latin `/ismlar` and `/ism/<name>` (§4 W2) | The **uz-Cyrl home owns the bare `исмига кушик`** (a Cyrillic searcher should land on a Cyrillic page). `/ismlar` does not use it; name pages carry only `<исм> исмига кушик` and `<исм> тугилган кунинг билан`, and link to `/uz-cyrl/` |
| Female friend, ru | Future `/ru/pesnya-podruge` (§4 W15) vs `Подруге` item on `/ru/pesnya-na-den-rozhdeniya`, `Подруге на свадьбу` H3 on `/ru/pesnya-na-svadbu`, `песня подруге на юбилей` on the jubilee page | `/ru/pesnya-podruge` owns `песня подруге` and `…с днем рождения`; the wedding hub keeps `…на свадьбу` and the jubilee page keeps `…на юбилей`, each linking to it. Until W15 ships the birthday-hub item holds the birthday phrase |
| Birthday gift | Future gift guide (§4 W16) vs `/` and `/tugilgan-kun` | The guide owns `tug'ilgan kunga sovg'a`; the home and the birthday hub link to it and do not target it (§3.1) |
| Name × script | `/ism/madina` vs a later `/uz-cyrl/ism/madina` | Don't build the Cyrillic twin until it has its own evidence (§4.1); if built, hreflang `uz-Latn` / `uz-Cyrl` pairs them |
| Year stamps | `2026` vs `2027` on `/yangi-yil` | Use `2027` only; the queries are rolling over. Replace it with `2028` next November |
| Hayit vs Onamga | `/hayit` `onamga` section vs `/onamga` | `/hayit` owns `hayit tabrigi onamga`; `/onamga` links to it from a `Hayitda` item |
| uz-Cyrl spelling | typed `кушик` vs proper `қўшиқ` on the same page | Not cannibalisation (one URL); keep both forms on one page, never two URLs per spelling |

---

## 7. Raw keyword tables (appendix)

Copied from the four autocomplete passes, as recorded (the keyword field keeps the pass's own spelling; a few
rows bundle variants the pass grouped). Demand = ESTIMATE (§2). Signal shorthand as in the conventions.

### 7.1 Uzbek Latin (284 calls)

| Keyword | Cluster | Intent | Demand | Signal |
|---|---|---|---|---|
| tug'ilgan kun tabriklari | birthday × generic × greeting text | free-want | high | G#1 seed `tug'ilgan kun`; Y#2; YT#4; G#1 for `tugʻilgan kun` and `tugilgan kun tabrik`. Head term of the universe |
| tug'ilgan kun tabrigi | birthday × generic × greeting text | free-want | high | G#3, Y#1 (`tug'ilgan kun`); G#1 (`tugilgan kun`); G#2 (`tugʻilgan kun`) |
| tug'ilgan kun qo'shiqlari | birthday × generic × song | free-want | high | YT#1 seed `tug'ilgan kun`; G#1 + YT#1 + Y#2 seed `tug'ilgan kun qo'shiq`. Core product term; searchers want existing songs |
| tug'ilgan kuning bilan | birthday × generic × greeting phrase | free-want | high | G#8, YT#10 (`tug'ilgan kun`); G#3, YT#2 (`tugilgan kun`); G#1 own seed. Prefix recipients and names attach to |
| tug'ilgan kun muborak | birthday × generic × greeting phrase | free-want | high | YT#2 (`tug'ilgan kun`, `tugʻilgan kun`) |
| tug'ilgan kun qo'shiqlari mp3 skachat | birthday × song download | free-want | medium | Y#10 (`tug'ilgan kun`), Y#1 (`tug'ilgan kun qo'shiq`); YT `tugilgan kun qoshiq mp3` #5 |
| tugilgan kun qoshiq | birthday × generic × song | free-want | high | YT#7 (`tugilgan kun`), YT#1 own seed; G `tugilgan kun haqida qoshiq` #1, `…uchun qoshiqlar` #2 |
| tugilgan kun uchun qo'shiqlar | birthday × generic × song | free-want | medium | YT#9 (`tugilgan kun`); G#2 (`tugilgan kun qoshiq`) |
| tug'ilgan kun tabrik qo'shiqlari | birthday × song-greeting | buy | medium | G#3 (`tug'ilgan kun qo'shiq`); G#1 (`tug'ilgan kun tabrigi qo'shiq`); YT `tug'ilgan kun tabrigi qo'shiq` #1–3 |
| tug'ilgan kun tabrigi qo'shiq | birthday × song-greeting | buy | medium | YT#1 own seed, plurals YT#2–3 |
| tug'ilgan kun qo'shiqlari qizim | birthday × daughter × song | free-want | medium | YT#2 (`tug'ilgan kun qo'shiq`); YT `tugilgan kun qoshiq qizim` #3; YT `qizim tug'ilgan kuning bilan qoshiq` #4 |
| tug'ilgan kun qo'shiqlari o'g'il bolalar | birthday × son × song | free-want | medium | YT#5 (`tug'ilgan kun qo'shiq`); YT `tugilgan kun qoshiq oglim` #2 |
| tug'ilgan kun qo'shiqlari qizlar uchun | birthday × girls × song | free-want | medium | YT#4 (`tug'ilgan kun qo'shiq`) |
| tug'ilgan kun qo'shiqlari dugonalar uchun | birthday × female friend × song | free-want | medium | YT#6 (`tug'ilgan kun qo'shiq`) |
| tugilgan kun qoshiq mp3 singlim | birthday × younger sister × song | free-want | low | YT#6 (`tugilgan kun qoshiq`) |
| tug'ilgan kun qoshiq mp3 onajonim | birthday × mother × song | free-want | low | YT#10 (`tugilgan kun qoshiq`) |
| tug'ilgan kun qoshiq bolalar uchun | birthday × kids × song | free-want | low | YT#9 (`tugilgan kun qoshiq`) |
| tug ilgan kun qo shiqlari ingliz tilida | birthday × song (English) | free-want | low | G#2 (`tug'ilgan kun qo'shiq`) |
| tug'ilgan kun tabrigi onamga | birthday × mother × greeting | free-want | high | G#7 (`tug'ilgan kun`); Y#4 `tabriklari onamga`, Y#7 `tabrigi onam uchun`; G#8 `tugilgan kun tabrik onamga` |
| onajonim tug'ilgan kuningiz bilan | birthday × mother × greeting phrase | free-want | high | G#1, YT#3 (`onajonim tug'ilgan kuning`); tabrik / sher / video / karaoke / lyrics variants fill both lists |
| onajonim tug'ilgan kuningiz bilan video | birthday × mother × video greeting | buy | medium | G#10, YT#5 (`onajonim tug'ilgan kuning`) |
| tugilgan kuning bilan onajonim | birthday × mother × greeting phrase | free-want | medium | G#1–3, YT#1–2 (`tug'ilgan kuning bilan onajon`) |
| tug'ilgan kun tabriklari opamga | birthday × elder sister × greeting | free-want | high | Y#5 (`tug'ilgan kun`); G#5 (`tugilgan kun tabrik`); Y#1 (`opamga`); G `opamga tabrik tug ilgan kun` #2 |
| opamga tabrik mp3 | birthday × elder sister × audio greeting | buy | medium | G#3 (`opamga`) |
| opamga tabrik video | birthday × elder sister × video greeting | buy | medium | G#7 (`opamga`); G#4 (`tabrik video`) |
| tug'ilgan kun tabriklari singlimga | birthday × younger sister × greeting | free-want | high | Y#2 (`tugilgan kun`), Y#2 (`tugilgan kun tabrik`), Y#2 (`singlimga`); G `singlimga tabrik tug ilgan kun` #2 |
| singlimga tabrik mp3 | birthday × younger sister × audio greeting | buy | low | G#10 (`singlimga`) |
| singlimga tabrik videolar | birthday × younger sister × video greeting | buy | medium | G#3 (`singlimga`); G#3 (`tabrik video`) |
| singlimga atalgan qoshiq | birthday × younger sister × song | buy | low | YT#6 (`singlimga`) |
| tug'ilgan kun tabriklari akamga | birthday × elder brother × greeting | free-want | medium | Y#5, Y#4, Y#2 (`akamga`); YT `akamga tug'ilgan kun tabrigi` #1. Google bare `akamga` is hijacked by *Akame ga Kill* |
| tug'ilgan kun tabriklari ukamga | birthday × younger brother × greeting | free-want | medium | Y#7 (`tugilgan kun tabrik`); G `tugilgan kuning bilan ukajonim` #2 |
| tug'ilgan kun tabriklari do'stimga | birthday × friend × greeting | free-want | medium | Y#3 (`do'st uchun`); Y#6, Y#5; YT `tugilgan kuning bilan do'stim` #3 |
| tugilgan kun tabrik dugonamga | birthday × female friend × greeting | free-want | medium | G#7 (`tugilgan kun tabrik`); Y#4; G `tug'ilgan kuning bilan dugonajon` #7; YT `dugonam` #7 |
| dugonamga tabrik videolar | birthday × female friend × video greeting | buy | low | G#5 (`tabrik video`) |
| tug'ilgan kun tabriklari sevgilimga | birthday × partner × greeting | free-want | medium | Y#8; Y#4–6 (`sevgilimga`); G `sevgilimga tugʻilgan kun tabrigi` #7; YT#7 |
| tug'ilgan kuning bilan sevgilim | birthday × partner × greeting phrase | free-want | high | YT#1 own seed; G `sevgilim tug'ilgan kuning bilan` #1 and #6; YT#10; YT `tugʻilgan kuning sevgilim` #8 |
| tugilgan kuning bilan sevgilim mp3 | birthday × partner × song download | buy | low | YT#2 (`tug'ilgan kuning bilan sevgilim`) |
| sevgilimga tabrik | any × partner × greeting | free-want | medium | G#4; `tabrik sherlar` #3 (`sevgilimga`) |
| sevgilimga sovg'a | any × partner × gift | buy | medium | YT#4 (`sevgilimga`) |
| tug'ilgan kun tabriklari xotinimga | birthday × wife × greeting | free-want | low | Y#10, Y#1 (`xotinimga`); YT `xotinimga tabrik` #7. Bare `xotinimga` is noisy |
| turmush o'rtog'imga tug'ilgan kun tabrigi | birthday × spouse × greeting | free-want | medium | YT#2 (`turmush o'rtog'imga`); G `turmush o rtog imga tabriklar` #3. Bare `eriga` is noise everywhere |
| turmush o'rtog'imga qo'shiq | any × spouse × song | buy | low | YT#5 (`turmush o'rtog'imga`) |
| turmush o'rtog'imga sovg'a | any × spouse × gift | buy | low | YT#6 (`turmush o'rtog'imga`) |
| tugilgan kun tabrik dadamga | birthday × father × greeting | free-want | medium | G#9 (`tugilgan kun tabrik`); G `dadamga tabrik` #1, `tabrik sherlar` #2, `tabrik so zlar` #3; YT#4 |
| tug'ilgan kuning bilan dadajonim | birthday × father × greeting phrase | free-want | medium | G#2, YT#2 (`…dadajon`); G `dadajonim tugilgan kuning bilan` #8 |
| tug'ilgan kuning bilan qizim | birthday × daughter × greeting phrase | free-want | high | YT#1 (`tug'ilgan kuning bilan`); YT#9 (`tug'ilgan kun`); sub-variants sher, rasm, mp3, tabrik |
| qizim tug'ilgan kuning bilan qoshiq | birthday × daughter × song | buy | medium | YT#4 (`tug'ilgan kuning bilan qizim`); `mp3` #3, `mp3 skachat` #9 |
| tug'ilgan kuning bilan o'g'lim | birthday × son × greeting phrase | free-want | high | YT#2, G#3–4 (`tug'ilgan kuning bilan`) |
| tug'ilgan kuning bilan jiyanim | birthday × niece/nephew × greeting phrase | free-want | medium | G#10, YT#5 (`tug'ilgan kuning bilan`) |
| tugilgan kuning bilan ukajonim | birthday × younger brother × greeting phrase | free-want | medium | G#2 (`tug'ilgan kuning bilan`) |
| tug'ilgan kuning bilan singlim | birthday × younger sister × greeting phrase | free-want | medium | G#5 (`tug'ilgan kuning bilan`) |
| tug'ilgan kun tabriklari ayollar uchun | birthday × women × greeting | free-want | medium | G#9 (`tug'ilgan kun`); G `…ayollar uchun video` #3 |
| tugʻilgan kun tabriklari erkaklar uchun | birthday × men × greeting | free-want | medium | G#8 (`tugʻilgan kun`); G `erkaklar uchun videolar` #4 |
| tug'ilgan kun tabrigi video | birthday × video greeting | buy | high | G#1, YT#2 own seed; G `tugilgan kun tabrik video skachat` #2; YT `tugilgan kun tabrik videolar` #5 |
| tug ilgan kun tabriklari qizlarga video | birthday × girls × video greeting | buy | low | G#7 (`tug'ilgan kun tabrigi video`) |
| tabrik video | any × video greeting | buy | high | G#1, YT#1 own seed; G `singlimga/opamga/dugonamga tabrik video` #3–5 |
| tabrik qo'shiqlar | any × song-greeting | buy | medium | YT#1 (`tabrik qo'shiq`), `tabrik uchun qo'shiqlar` #2, `tabrik qoshiq` #4; G empty |
| tabriklash uchun qo'shiqlar | any × song-greeting | buy | medium | YT#3 (`tabriklash`) |
| tabriklash xizmati | any × service | buy | high | G#1, YT#1 (`tabriklash`); YT#7 (`tabrik`) |
| tabriklash agentligi | any × service | buy | medium | G#3, YT#5 (`tabriklash`) |
| telefonda tabriklash | any × service (phone) | buy | low | G#9 (`tabriklash`) |
| instagramda tabriklash | any × format (social) | info | low | YT#6–8 (`tabriklash`) |
| ismli tabriklar | name-song × greeting | buy | medium | G#1–2, YT#1–2 (`ismli tabrik`) |
| ismiga qo'shiq | name-song × generic | buy | high | Bare prefix completes with names in G and YT (10 each); G#7 (`ismiga qoshiq`) `ismiga qoʻshiq`. `ismga qo'shiq` nearly empty; `ismli qo'shiq` nothing |
| ismiga atalgan qo'shiqlar | name-song × generic | buy | medium | YT#3–5; `nilufar/aziza ismiga atalgan qo'shiqlar` #1–2 |
| qizlar ismiga qo'shiqlar | name-song × girls | buy | low | G#10 (`ismiga qo'shiq`) |
| madina ismiga qo'shiq | name page | buy | high | YT#10 (`ismiga qo'shiq`); G#9 (`ismiga qoshiq`); YT#2 (`ismga qoshiq`); own seed YT#1–2. Strongest tested name |
| shahzoda ismiga qo'shiq | name page | buy | high | G#8 (`ismiga qo'shiq`), G#4 (`ismiga qoshiq`); own seed G#1 + YT#1–3 |
| dilnoza ismiga qo'shiq | name page | buy | high | G#3 (`ismiga qo'shiq`); own seed G#1 + YT#1–2 |
| kamola ismiga qo'shiq | name page | buy | medium | G#9; own seed G#1 + YT#1–3 (incl. mp3) |
| mushtariy ismiga qo'shiq | name page | buy | high | G#1 and YT#7 (`ismiga qo'shiq`); not in the tested 15. Top Google slot for the bare prefix |
| zilola ismiga qo'shiq | name page | buy | medium | G#9 (`ismiga qo'shiq`); YT#6 (`ismiga qoshiq`) |
| sevinch ismiga qo'shiq | name page | buy | medium | G#2 (`ismiga qo'shiq`); YT `tug'ilgan kuning bilan sevinch` #6 |
| munisa ismiga qo'shiq | name page | buy | medium | G#2 + YT#3 (`ismiga qoshiq`) |
| ruxshona ismiga qo'shiq | name page | buy | medium | YT#5 (`ismiga qo'shiq`); G#5 (`ismiga qoshiq`); YT#2 (`ismga qo'shiq`) |
| mubina ismiga qo'shiq | name page | buy | medium | YT#1 (`ismiga qo'shiq`) |
| farangiz ismiga qo'shiq | name page | buy | medium | G#1 (`ismiga qoshiq`) |
| munira ismiga qo'shiq | name page | buy | medium | G#4 (`ismiga qo'shiq`) |
| gulsanam ismiga qo'shiq | name page | buy | medium | G#5 (`ismiga qo'shiq`) |
| muhammad ismiga qo'shiq | name page (male) | buy | medium | G#6 (`ismiga qo'shiq`); YT#5 (`ismiga qoshiq`). Strongest male name |
| sevara ismiga qo'shiq | name page | buy | medium | YT#8 (`ismiga qoshiq`); own seed YT#1–2; G empty |
| malika ismiga qo'shiq | name page | buy | medium | Own seed G#1 + YT#1–3 |
| zarina ismiga qo'shiq | name page | buy | medium | Own seed G#1 + YT#1–3 |
| mohinur ismiga qo'shiq | name page | buy | medium | Own seed G#1 + YT#1–2 |
| nilufar ismiga qo'shiq | name page | buy | medium | Own seed YT#1–4 (incl. `atalgan`); G empty |
| aziza ismiga qo'shiq | name page | buy | low | Own seed YT#1–3; G empty |
| sardor ismiga qo'shiq | name page (male) | buy | low | Own seed YT#1–5 (incl. mp3); G empty |
| bobur ismiga qo'shiq | name page (male) | buy | low | Own seed YT#1–2 only |
| jasur ismiga qo'shiq | name page (male) | buy | low | Own seed YT#1 only |
| gulnoza ismiga qo'shiq | name page | buy | low | Own seed returned only `dilnoza ismiga…` (auto-corrected) |
| maftuna / feruza / soliha / umida / sarvinoz / zuhra / hadicha / marjona / mahliyo / farzona / robiya / muxlisa / muslima / jasmina / zahro ismiga qo'shiq | name page (long tail) | buy | low | Each appeared once in G or YT for the `ismiga qo'shiq/qoshiq` prefix (#1–10) |
| madina tug'ilgan kuning bilan | birthday × name × greeting | buy | medium | G#1 + YT#1 (`tug'ilgan kuning bilan madina`). Name-first form completes on G for aziza, jasur, malika, shahzoda, mohinur, kamola; on YT for dilnoza, gulnoza, aziz, nilufar |
| shahzoda tug'ilgan kuning bilan | birthday × name × greeting | buy | medium | G#1 + YT#1 (own seed) |
| yangi yil qo'shiqlari | new year × song | free-want | high | G#1, YT#1 (`yangi yil qo'shiq`); YT#1 (`yangi yil qoshiq`) |
| yangi yil qo'shiqlari 2026 | new year × song | free-want | high | YT#4–5; `…2027` completes too |
| yangi yil qo'shiqlari 2027 | new year × song | free-want | medium | YT#1–2 own seed; YT#8–9 (`yangi yil 2027`); G empty. Leading indicator |
| yangi yil qoshiq | new year × song | free-want | high | G#1, YT#2 own seed; YT#3 (`yangi yil qo'shiq`) |
| yangi yil haqida qo'shiqlar | new year × song | free-want | medium | G#7–9 (`yangi yil qo'shiq`) |
| yangi yil qo'shiqlari bolalar uchun | new year × kids × song | free-want | medium | G#5 `bolajonlar uchun`, YT#8 |
| yangi yil qo'shiq matni | new year × lyrics | info | low | G#4; G `yangi yil qoshiq tekst` #2 |
| yangi yil tabrigi 2026 | new year × greeting | free-want | high | G#1, YT#3 (`yangi yil tabrigi`); `tabrigi 2027` YT#4; G `yangi yil tabriklari 2026` #2 |
| yangi yil tabriklari | new year × greeting | free-want | high | G#1 own seed; YT#7 |
| yangi yil tabrigi matni | new year × greeting text | free-want | medium | G#3, #5 (`yangi yil tabrigi`); G#3 (`yangi yil tabriklari`) |
| yangi yil tabrigi video | new year × video greeting | buy | medium | G#1, YT#1–3 own seed; G `yangi yil tabrik videolar` #10 |
| yangi yil tabriklari sevgilimga | new year × partner × greeting | free-want | medium | G#10 (`yangi yil tabriklari`); G `sevgilim yangi yil tabrigi` #9 and #1 own seed |
| yangi yil tabrigi onamga | new year × mother × greeting | free-want | low | G#1 own seed only; YT empty |
| yangi yil tabriklari ustozlar uchun | new year × teacher × greeting | free-want | low | G#6; YT `ustoz haqida yangi yil tabriklari` #8 |
| yangi yil sovg'asi | new year × gift | buy | medium | G#1, YT#1 (`yangi yil sovg'a`); mixed with a film title |
| yangi yil tabrigi prezident | new year × navigational | navigational | high | YT#5–10 (`yangi yil tabrigi`). Exclude; inflates the head |
| onalar haqida qo'shiq | mothers × song | free-want | high | G#1–2, YT#1–2 own seed; `ona haqida qo'shiq` G#2, YT#1 |
| onalar haqida qo'shiq tug'ilgan kuni | mothers × birthday × song | buy | low | YT#5 |
| onamga qo'shiq | mothers × song | buy | medium | YT#2–3; G#1 (`onamga qoshiq`). Polluted by the title *Onamga aytmang* |
| onalar uchun tabrik videolar | mothers × video greeting | buy | medium | G#7, YT#5 (`tabrik video`) |
| ota haqida qo'shiq | fathers × song | free-want | medium | YT#1–3 own seed (incl. `tug'ilgan kuni` #8, `toyda` #10); G empty |
| to'y qo'shiqlari | wedding × song | free-want | high | YT#1 (`to'y qo'shiq`); YT#2 (`toy qoshiq`); G `toy qoshiqlar` #1. Party playlists |
| to'ybop qo'shiqlar | wedding × song | free-want | high | G#1; Y#1; G#3–6 (`toy qoshiq`); Y `toy bop qoshiqlar mp3` #1–6 |
| kelin kuyov uchun qo'shiqlar | wedding × couple × song | buy | medium | YT#10 (`kelin kuyov`); YT#1–2 own seed; YT `kelin kuyov qoshiq` #9 |
| kelin kuyov kirib kelishi | wedding × entrance music | buy | medium | YT#2 (`kelin kuyov`); `kelin kuyov valsi/vals` #3/#6 |
| to'yga tabrik | wedding × greeting | free-want | high | G#1–2, YT#1–3 own seed; `sherlar / so'zlar / tabriknoma` fill both |
| nikoh to'yi tabriklari | wedding × couple × greeting | free-want | medium | G#1, YT#1–2 own seed; G `nikoh to yga tabrik sherlar` #8 |
| sunnat to'yga tabrik | sunnat to'y × greeting | free-want | medium | G#9, YT#7 and #10 (`to'yga tabrik`); YT `hatna to'yga tabriklar` #6 |
| 8 mart qo'shiqlari | 8 March × song | free-want | high | G#1 + YT#1–3 (`8 mart qo'shiq`); `uchun / haqida / bayramiga` variants fill G |
| 8 mart tabriklari | 8 March × greeting | free-want | high | G#1, YT#1, Y#1 (`8 mart tabrik`) |
| 8 mart tabriklari onalar uchun | 8 March × mother × greeting | free-want | medium | G#5 (`8 mart tabrik`) |
| 8 mart tabriklari ustozlar uchun | 8 March × teacher × greeting | free-want | medium | G#4 (`8 mart tabrik`) |
| 8 mart tabrik video skachat | 8 March × video | free-want | low | G#9 (`tabrik video`) |
| hayit tabrigi | Hayit × greeting | free-want | high | G#1, YT#1 own seed; YT#9 (`hayit`); Y `hayit bayrami tabrigi/tabrik` #8–9; also `qurbon hayit tabrigi` |
| hayit tabrigi onamga | Hayit × mother × greeting | free-want | medium | G#4; YT `…opalar uchun` #5, `akajonim hayit tabrigi` #6, `dugonamga hayit tabrigi` #10 |
| hayit muborak | Hayit × greeting phrase | free-want | high | YT#1 (`hayit`) |
| navro'z bayrami tabriklari | Navroʻz × greeting | free-want | medium | G#4–5 (`navro'z tabrik`); G `navro'z tabriknoma` #1; YT#1 `navro'z tabriklari`; Y `navro'z muborak` #9 |
| navro'z haqida sherlar | Navroʻz × poem | free-want | low | Y#8, #10 (`navro'z`); Y `navro'z bayrami ssenariysi` #9 |
| ustozlar kuniga tabrik | Teachers' Day × greeting | free-want | high | G#2, YT#1, Y#3 (`ustozlar kuni`) |
| ustozlar kuniga tabrik video | Teachers' Day × video | buy | medium | YT#2 (`tabrik video`); G#6 `ustozlarga tabrik video` |
| ustozga atalgan qo'shiqlar | Teachers' Day × song | buy | medium | YT#1–4 (`ustozga qo'shiq`); G empty |
| ustoz tabriklash | Teachers' Day × greeting | free-want | low | G#7, YT#10 (`tabriklash`) |
| yubiley tabriklari | jubilee × greeting | free-want | low | G#1, YT#2 (`yubiley tabrik`). Bare `yubiley` is noise |
| 60 yillik yubiley tabriklari | jubilee × elder × greeting | free-want | low | G#2 (`yubiley tabrik`) |
| sun'iy intellekt qo'shiqlari | AI song × generic | info | high | G#1, YT#1. Mostly listeners of viral AI covers |
| sun'iy intellekt qo'shiq yaratish | AI song × create | buy | medium | G#4; YT#4 (`qo'shiq yaratish`) |
| sun'iy intellekt qo'shiq yozish | AI song × create | buy | medium | G#6; G#4 (`qo'shiq yozish`) |
| ai qo'shiq yaratish | AI song × create | buy | medium | YT#3 (`ai qo'shiq`); YT#3 (`qo'shiq yaratish`); YT#1 own seed |
| ai qo'shiqlar uzbekcha | AI song × generic | info | medium | YT#6; `ai uzbekcha qoshiqlar` #9; G `ai qo shiqlar` #1 |
| bepul qo'shiq yaratish | AI song × create (free) | free-want | low | G#2 (`qo'shiq yaratish`) |
| telefonda qo'shiq yaratish | AI song × create (mobile) | buy | low | YT#2 (`qo'shiq yaratish`) |
| qo'shiq buyurtma berish | order × song | buy | low | G#1, YT#1 (`qo'shiq buyurtma`), the only completion; `qo'shiq buyurtma qilish`, `shaxsiy qo'shiq` returned nothing |
| telegram bot qo'shiqlar | Telegram bot × song | navigational | low | YT#1–2. Music-downloader bots |
| tug'ilgan kunga sovg'a | birthday × gift | buy | high | G#2, YT#1 own seed; YT#8 `tug'ilgan kun sovg'alari`; heavily DIY (`yasash`) |
| tug'ilgan kunga sovg'a olish | birthday × gift | buy | low | YT#6 |
| tug'ilgan kun sherlari | birthday × poem | free-want | high | YT#10; G#4 (`tugʻilgan kun`); G#4 `tugilgan kun sher`, #6 `tabrik sher` |
| tug'ilgan kun rasmlari | birthday × image | free-want | high | G#4, G#6 |
| tabriknoma yasash | card DIY | free-want | high | G#4, YT#1, Y#6 (`tabrik`); YT `…tug'ilgan kunga` #9 |
| bayram bot | brand × navigational | navigational | unknown | G and YT return unrelated results (Bottrop, Bayram namazi, Turkish names) |
| ismli qo'shiq / ismga qo'shiq / shaxsiy qo'shiq / qo'shiq sovg'a / ismingizga qo'shiq | zero-demand phrasings | buy | unknown | NOTHING in G, YT and Y |
| eriga / akamga / yubiley / navro'z / hayit (bare) | noise | irrelevant | unknown | Ertiga cars, Akame ga Kill, Yubileynoe biscuits, singer Navroʻz Sobirov, Haiti, hayit namozi |

**Pass insights worth keeping.** Name demand is mostly girls' names and lives on YouTube. The vocative forms
(`tug'ilgan kuning bilan qizim / o'g'lim / onajonim / dadajonim / sevgilim / jiyanim / ukajonim`) are high on
Google and YouTube; `tug'ilgan kun tabriklari <recipient>ga` is Yandex's strength. Spelling: Google often
normalises the apostrophe to a space (`tug ilgan`, `qo shiq`); Yandex users type `tuģilgan`, `dòstimga`. Pages
should carry the apostrophe form in the H1 and the no-apostrophe form in body or FAQ.

### 7.2 Uzbek Cyrillic (~290 calls)

| Keyword | Cluster | Intent | Demand | Signal |
|---|---|---|---|---|
| [исм] исмига кушик (азиза / камола / юлдуз / нафиса…) | name-song × any | buy | high | Seed `исмига кушик`: G 3 names (дилдора, наргиза, нилуфар), YT all 10 slots; `камола исмига` YT#1. Proper `исмига қўшиқ` returned ZERO in all 3 sources |
| [исм] исмига кушиклар (мадина / сафия / рухшона / зухра / феруза / мохира / нигора / динара / хадича / нилуфар) | name-song × any | free-want | high | YT#1–10 all names; G#1–2 (наргиза, нилуфар) |
| [исм] исмига тугилган кун табриги (феруза / мадина / азиза / дилноза / нигора / мухаммад…) | name-song × birthday | buy | high | G#1–3, YT#1–10 all names: densest name × birthday pattern |
| [исм] исмига табрик (нилуфар / дилноза / шахноза / малика / мадина / гулноза…) | name-greeting | buy | high | G#1–10 and YT#1–10 all names |
| [исм] тугилган кунинг билан (all 15 tested names) | name-greeting × birthday | buy | high | G#1 for 14 of 15 names; female names also get `кизим` and `опа` variants |
| [исм] тугилган кунингиз билан (гулноза / зарина / камола / азиз / азиза) | name-greeting × birthday (formal) | buy | medium | G#1 and YT#1–2 |
| туғилган кун табриги | birthday × greeting | buy | high | G#1, Y#1 (`туғилган кун`); YT#7 |
| тугилган кун табриги | birthday × greeting (typed spelling) | buy | high | G#1 and YT#1 (`тугилган кун`); G#1/YT#1 own seed |
| туғилган кун табриклари | birthday × greeting | buy | high | G#5, YT#1, Y#3 |
| туғилган кун табриги аёл кишига | birthday × woman × greeting | buy | high | G#2, YT#3, Y#2; typed form G#3 |
| туғилган кун табриги эркак кишига | birthday × man × greeting | buy | high | G#3, YT#5, Y#9 |
| тугилган кун табриги аёл кишига кушик | birthday × woman × song | buy | medium | YT#3–4 (кушик / кушиги); standalone G/YT suggestion |
| тугилган кун табриги эркак кишига кушик | birthday × man × song | buy | low | Standalone in G and YT |
| туғилган кун қўшиқлари / қушиқлари | birthday × song | free-want | medium | G#1 (`туғилган кун қўшиқ`); YT#4 (`туғилган кун`) |
| туғилган кун учун қўшиқ | birthday × song | buy | medium | YT#9; YT#1 (`туғилган кун қўшиқ`) |
| тугилган кун кушиги | birthday × song (typed) | free-want | medium | Y#1 (both spellings); G and YT extend heavily |
| тугилган кун кушиги углимга | birthday × son × song | buy | medium | YT#1 (`тугилган кун кушиги`) |
| тугилган кун кушиги кизимга / кизим тугилган кун кушиги | birthday × daughter × song | buy | medium | YT#4, YT#9 |
| онам тугилган кун кушиги | birthday × mother × song | buy | low | YT#10 |
| тугилган кун табрик кушиги / тугилган кун муборак кушиги | birthday × song | buy | low | G#3–4 |
| тугилган кун кушиги болалар учун | birthday × kids × song | free-want | medium | G#1, YT#3 |
| туғилган кун табриги қўшиқлари | birthday × song | free-want | low | G#4; only G result for `туғилган кун табриги қўшиқ` |
| тугилган кунингиз билан кушик мр3 | birthday × song file | free-want | medium | G#1 (`тугилган кунингиз билан`); `тугилган кунинг билан мр3` G#9 |
| онажоним тугилган кунингиз билан | birthday × mother × greeting | buy | high | G#3, YT#2 (`онажоним`); G#1/YT#1 own seed; Y#1 `онажоним туғилган куниз билан` |
| онажоним тугилган кунингиз билан кушик | birthday × mother × song | buy | medium | G#3, YT#2; `кушик мр3` G#9 |
| онажоним тугилган кунингиз билан музыка | birthday × mother × song | free-want | medium | G#2 |
| онажоним учун тугилган кун табриги | birthday × mother × greeting | buy | low | YT#6 |
| тугилган кунингиз билан онажон | birthday × mother × greeting | buy | high | YT#1, G#8, Y#7 |
| онамга табрик тугилган кунга | birthday × mother × greeting | buy | high | G#2, YT#1, Y#1 |
| туғилган кун табриклари онамга | birthday × mother × greeting | buy | medium | Y#3–6 (several spellings incl. `туғулган`) |
| онамга табрик сузлар тугилган кунга | birthday × mother × text | info | medium | G#4, YT#2, Y#2 |
| онамга табрикнома | birthday × mother × card | free-want | low | G#6, YT#3 |
| онамга кушик | mother × song | buy | low | YT#1 only; G swamped by `онамга айтманг` |
| туғилган кун табриги опамга / опамга табрик тугилган кунга | birthday × elder sister | buy | high | Y#7; G#1, YT#1, Y#1 for `опамга табрик` |
| тугилган кунингиз билан опажон | birthday × elder sister | buy | medium | G#10, YT#8, Y#2 |
| синглимга табрик тугилган кунга / туғилган кун табриклари синглимга | birthday × younger sister | buy | high | G#1–3, YT#1–2, Y#1–4 |
| тугилган кун табриги синглимга | birthday × younger sister | buy | medium | YT#5, Y#4 |
| тугилган кунинг билан синглим | birthday × younger sister | buy | medium | YT#4, Y#4/7, G#8 |
| тугилган кун табриги кизимга | birthday × daughter | buy | high | YT#2 (`тугилган кун табриги`); G#1/YT#1 own seed; YT#8 (`туғилган кун`) |
| тугилган кунинг билан кизим | birthday × daughter | buy | high | Y#1, G#1, YT#7 |
| тугилган кун табриги углимга / туғилган кун табриги ўғлимга | birthday × son | buy | high | G#1, YT#1, Y#1 own seed; Y#8 |
| тугилган кунинг билан углим | birthday × son | buy | high | YT#1, Y#2, G#5; YT#3 (`тугилган кун`) |
| тугилган кун табриклари угил болага | birthday × boy | buy | medium | YT#3, G#10; Y long tail `ўғил болага қисқача сўз билан` |
| тугилган кун табриги дадамга / дадамга табрик тугилган кунга | birthday × father | buy | medium | YT#7; G#1–4, YT#1, Y#1 for `дадамга табрик` |
| тугилган кунингиз билан дадажоним | birthday × father | buy | low | Y#4 |
| туғилган кун табриги акамга / тугилган кунингиз билан акажон | birthday × elder brother | buy | medium | Y#7; YT#7, Y#5, G#5 for `акажон` |
| туғилган кун табриги укамга / туғилган кунинг билан укам | birthday × younger brother | buy | medium | YT#6; G#10 and YT#6 |
| туғилган кун табриги дугонамга / дугонамга табрик тугилган кунга | birthday × female friend | buy | medium | YT#10; G#2 and YT#1; Y#1 |
| тугилган кунинг билан дугонажон / дустим | birthday × friend | buy | medium | YT#3 and #5, Y#3 |
| туғилган кун табриги севгилимга / севгилимга табрик тугилган кунга | birthday × partner | buy | medium | Y#10; G#1 (`севгилимга табрик`); Y#1–6 |
| туғилган кун табриклари севгилимга хотинимга / эримга | birthday × spouse | buy | low | Y#3–4 |
| турмуш уртогимга табрик | birthday × spouse | buy | low | G#1, YT#1 |
| тугилган кунингиз билан бегим | birthday × husband | buy | low | YT#2 |
| тугилган кун табриги неварамга / набирамга / тугилган кунинг билан неварам | birthday × grandchild | buy | medium | YT#9–10; YT#8. Grandparents typing in Cyrillic = the buyer persona |
| тугилган кунинг билан жияним | birthday × niece/nephew | buy | low | YT#10 |
| холажоним тугилган кунингиз билан | birthday × aunt | buy | low | Y#6 |
| тугилган кун табриги исмлар / исмларга тугилган кун табриги | name-greeting × birthday | buy | medium | G#6; G#5; own seed G#1–4 |
| [исм] исмига шер / шерлар (нилуфар / мадина / феруза / наргиза…) | name-greeting × poem | free-want | high | G#1–10, YT#1–10 all names |
| [исм] кушиги (мадина / малика / азиза кушиги) | name-song | buy | medium | G#1/YT#1 for мадина, малика; YT#1 азиза; mixed with celebrity tracks |
| мохинур кушиги / шахзода тугилган кун кушиги | name-song × birthday | buy | low | YT#7; YT#3 |
| мадина исмига тугилган кун табриги | name-song × birthday | buy | medium | YT#2 (`мадина тугилган кун`) |
| [исм] кизим тугилган кунинг билан (мадина / малика / дилноза) | name × daughter × birthday | buy | medium | G#2–4 |
| [исм] опа тугилган кунингиз билан (дилноза / мадина / нилуфар) | name × elder woman × birthday | buy | medium | G#2–4 |
| туғилган кунингиз билан табриклайман | birthday × greeting | buy | medium | G#10; G#9, Y#3 |
| туғилган кунингиз муборак бўлсин | birthday × greeting | buy | medium | G#6 |
| туғилган кун муборак | birthday × greeting | buy | low | G#9 |
| туғилган кунга тилаклар / табриклар | birthday × text | info | medium | G#7–8 |
| тугилган кун табриги текст / тугилган кун табрик сузлар | birthday × text | info | medium | G#4–5; G#3 |
| туғилган кун табриги фото / …фото скачат | birthday × image | free-want | low | Y#10, G#7 |
| тугилган кун табриги видео / видео скачат | birthday × video | free-want | medium | G#1–3 own seed incl. `аёл кишига видео`; YT empty |
| тугилган кун табриги смс | birthday × text | info | low | G#8 |
| туғилган куним | birthday × self | irrelevant | medium | YT#2 |
| янги йил табриги 2026 | new year × greeting | buy | high | G#1, YT#1 |
| янги йил табриги | new year × greeting | buy | high | G#2, YT#3; Y empty |
| янги йил табриклари 2026 | new year × greeting | buy | high | G#1 (`янги йил`, `янги йил табриклари`) |
| янги йил табриги 2027 | new year × greeting | buy | medium | YT#4 |
| янги йил табриги матни / текст / матни 2025 | new year × text | info | medium | G#3–4, G#9; YT#2 |
| янги йил табриги узбекча | new year × greeting | buy | low | G#7 |
| янги йил табриги рус тилида | new year × greeting (RU) | info | low | G#5 |
| акажонимга янги йил табриги / кудамга янги йил табриги | new year × relative | buy | low | YT#5–6 |
| янги йил табриги видео | new year × video | free-want | low | G#1 own seed |
| янги йил табриклари 2026 скачать | new year × file | free-want | low | G#10 |
| янги йил табриги смс / фото | new year × text/image | free-want | low | G#8, G#10 |
| янги йил кушиклари / янги йил қўшиқлари | new year × song | free-want | high | G#5 (`янги йил`); G#1, YT#1–2 own seed |
| янги йил кушиклари 2026 | new year × song | free-want | high | YT#1, Y#1; G#5 and Y#6 (`янги йил`) |
| янги йил кушиклари болалар учун / болажонлар учун… | new year × kids × song | free-want | medium | G#2, YT#4, YT#7 |
| янги йил шерлари (болалар учун) | new year × poem | free-want | medium | G#4, G#10 |
| янги йилингиз билан | new year × greeting | buy | low | Y#3, mixed with an Indian film title |
| янги йил совгалари | new year × gift | buy | low | YT#7 |
| шавкат мирзиёев / узбекистон президенти янги йил табриги | new year × president | navigational | medium | YT#7–9 |
| 8 март табриги | 8 March × greeting | buy | high | Y#1 (`8 март`); G#1, YT#1 own seed |
| 8 март табриклари / …узбекча | 8 March × greeting | buy | medium | G#1–3, YT#1, Y#1; YT#8 |
| 8 март табриги онамга / 8 март табриклари онамга | 8 March × mother | buy | medium | G#4, G#4 |
| 8 март табриги синглимга / опамга | 8 March × sister | buy | low | G#3, G#9 |
| 8 март табриги онажонлар | 8 March × mothers | buy | low | G#8 |
| 8 март табриклари синфдошлар учун / синфдош кизларга… | 8 March × classmates | buy | low | G#9, YT#3 |
| 8 март табриклари опалар учун | 8 March × colleagues | buy | low | G#10 |
| 8 март табриги видео | 8 March × video | free-want | low | G#1 own seed; G#9 |
| 8 март табриги матни / текст / сузлар | 8 March × text | info | medium | G#2, #6, #7 |
| 8 март табриклари узбекча скачать | 8 March × file | free-want | low | G#2 |
| 8 март халқаро хотин қизлар байрами | 8 March × info | info | low | Y#3 |
| 8 марта песня / 8 марта поздравления | 8 March × RU leakage | irrelevant | high | G#1–8 and YT for `8 март` are mostly Russian |
| тўй табриги / тўй табриклари | wedding × greeting | buy | medium | G#3 (`тўй`); G#1, YT#1 own seed |
| тўй табриги матни | wedding × text | info | low | G#2, YT#2 |
| суннат тўй табриги | sunnat to'y × greeting | buy | low | G#3 (`тўй табриги`) |
| келин куёвга табрик / табрик сўзлар | wedding × couple | buy | low | G#1, YT#1–2, Y#1 |
| тўйлар муборак қўшиғи | wedding × song | free-want | high | G#2; YT#2. A specific famous song |
| тўйлар муборак мр3 скачать бесплатно | wedding × file | free-want | medium | Y#1–3 |
| тўйбоп қўшиқлар / тўй боб қўшиқлар 2026 | wedding × song | free-want | high | G#6; Y#1–4 |
| тўйга таклифнома / тўй таклифномалари | wedding × invitation | irrelevant | medium | G#5, #7 |
| тугилган кун табриги аёл кишига / эркак кишига (Yandex) | birthday × gender | buy | high | Y#2 and #9; Yandex returns proper ғ/ў spelling |
| сунъий интеллект кушиклари | AI song × generic | free-want | high | G#1–10, YT#1–10 own seed; `қўшиқ суний интеллект` G#9, YT#7 |
| сунъий интеллект кушиклари узбекча / узбек тилида | AI song × Uzbek | free-want | medium | G#5, #9; YT#6–7 |
| сунъий интеллект кушик ясаш / кушик ясаш | AI song × make | buy | low | YT#1–2 |
| туғилган кун табриги қўшиқ (proper spelling) | birthday × song | buy | low | Only G#1 (`…қўшиқлари`); YT and Y nothing |
| исмга қўшиқ / исмли қўшиқ / қўшиқ буюртма / табрик қўшиқ | name-song / order (proper spelling) | buy | unknown | ZERO in G, YT, Y; also `исмли кушиклар`, `кушиклар исмга`, `исмли табрик` |
| туғилган кун табриги қизимга / ўғлимга (proper spelling) | birthday × child | buy | low | Y#1 each; Google returns only typed forms |
| табриклар тугилган кунга / табрик туғилган кун синглимга | birthday × greeting | buy | medium | YT#5 and #10 (`табрик`); Y#1–2 |
| табрикнома / табрикнома ясаш | card × make | free-want | medium | YT#3, #6 |
| табрикот барои зодруз | Tajik leakage | irrelevant | high | G#1–6, #8–10 for `табрик` are Tajik |
| онамга айтманг / онамга мактуб / онамга хат | song and film titles | irrelevant | high | G#1–9, YT#1, Y#1–10 |
| онажоним согиндим кушиги | song title | irrelevant | medium | G#1, #6; YT#1 |
| хайит табриклари онамга / синглимга | Hayit × relative | buy | low | YT#6; YT#7–8; `табрикоти иди курбон` Y#7 |
| қўшиқлар 2026 / кушиклар 2026 | generic music | irrelevant | high | G#2, YT#2–4, Y#2 |
| [исм] alone (азиза, севара, жасур, бобур…) | name × celebrity | irrelevant | unknown | Bare names return celebrities 9–10 of 10 times; exceptions `гулноза/мохинур с днём рождения` (G#4–5), `гулноза тугилган кунингиз билан` (G#9) |

**Pass insights worth keeping.** Depth depends on spelling: Russian-keyboard forms (`тугилган`, `кушик`, `углимга`,
`кизимга`) fill all 10 Google and YouTube slots; proper forms with ғ/қ/ў return fewer. Cyrillic carries perhaps
20–40 % of Latin demand for occasion queries — **a guess from suggestion density, not a measurement**. Yandex
returns better-spelt Uzbek-Cyrillic lists than Google, so Yandex Webmaster indexing of `/uz-cyrl/` matters. The
formal `кунингиз билан` and `неварамга` point to an older buyer; write in the `сиз` form.

### 7.3 Russian (227 calls)

Signals: `g` Google, `y` Yandex, `yt` YouTube; `~` = the seed itself.

| Keyword | Cluster | Intent | Demand | Signal |
|---|---|---|---|---|
| песня на день рождения | birthday × song | buy | high | g#1, yt#1, y#2 (y#1 `~ скачать`) |
| заказать песню | order | buy | high | g#1, y#1, yt#1; g tails на день рождения, в подарок, бесплатно, для мужа; y tails ии, через нейросеть |
| песня в подарок | gift | buy | high | g#1, y#1, yt#1; tails на день рождения, на свадьбу, маме, мужу, подруге, istudio (competitor) |
| песня с днем рождения | birthday × song | free-want | high | g#1, y#1, yt#1; tails mostly Allegrova / children's songs; yt `на узбекском языке` |
| поздравление с днем рождения песня | birthday × greeting-song | buy | high | g#1, y#1, yt#1; y `~ ии` #2; `~ скачать бесплатно` |
| песня с именем | name-song | buy | high | y#1, yt#1, g#8; every g tail is a first name (аня, артем, максим, даша…) |
| песня на день рождения маме | birthday × mother | buy | high | g#7, y#5 in the seed list |
| песня маме на день рождения | birthday × mother | buy | high | g#2, yt#2, y#6 |
| песня для мамы на день рождения | birthday × mother | buy | high | g#1, y#1; tails от дочери, от сына, до слез, текст |
| песня маме | mother | buy | high | g#1, yt#1, y#8; tails от сына (y#1), на юбилей, на день матери, от дочери до слез |
| песня маме от сына | mother × from son | buy | high | y#1, yt#4, g#7 |
| песня папе на день рождения | birthday × father | buy | high | y#1, yt#3, g#4; g `от дочери до слёз` #1, `от дочки` #2, `от семьи` #3 |
| песня папе на день рождения от дочери | birthday × father × from daughter | buy | high | g#1 (`до слёз`), y#3, y#10 (`до слез с текстом`) |
| песня мужу на день рождения | birthday × husband | buy | high | y#1, yt#2, g#5; y#4 `от жены до слез` |
| песня мужу | husband | buy | high | yt#1, y#2, g#7; g#1 `~ до слёз`, g#2 `от жены` |
| песня жене на день рождения | birthday × wife | buy | high | yt#2, g#4, y#5; bare `песня жене` is noisy (Женевьева) |
| песня жене от мужа | wife × from husband | buy | medium | g#3, yt#4, y#6 |
| песня подруге | female friend | buy | high | g#1, y#1, yt#2 |
| песня подруге с днем рождения | birthday × female friend | buy | high | g#2, y#3, yt#4; g#3 `~ современная` |
| песня на день рождения подруге | birthday × female friend | buy | medium | g#9, y#8, yt#4 |
| песня на день рождения сестре | birthday × sister | buy | medium | g#2 `сестре от сестры`, yt#6, y#5 |
| песня брату на день рождения от сестры | birthday × brother × from sister | buy | high | g#1 (+ `слушать` #2, `до слёз` #3), yt#8; `песня брату` g#5, y#1, yt#1 |
| песня брату | brother | buy | high | y#1, yt#1, g#5 |
| песня на день рождения дочери | birthday × daughter | buy | high | g#1, y#1, yt#5; tails от мамы, от папы, 10 / 14 / 18 лет |
| песня на день рождения сыну | birthday × son | buy | high | g#1, y#1; yt#2 `сына`; tails от мамы, 18 лет, 1 годик |
| песня на день рождения сыну от мамы | birthday × son × from mother | buy | high | g#2, y#2 |
| песня на день рождения дочери от мамы | birthday × daughter × from mother | buy | medium | y#2, g#4 |
| песня на день рождения бабушке | birthday × grandmother | buy | high | g#1, y#1, yt#3; `от внучки до слез` y#2 |
| песня на день рождения внучке от бабушки и дедушки | birthday × granddaughter | buy | medium | g#4; yt#9 `внучке` |
| песня на день рождения мужчине | birthday × man | buy | high | g#1, y#1; tails 50 / 55 / 60 лет, прикольные, переделка |
| песня на день рождения женщине | birthday × woman | buy | high | g#1, y#1; tails веселая современная, красивые и душевные, 50 / 60 лет |
| песня на день рождения девушке | birthday × girlfriend | buy | high | g#1, y#1; tails красивая, 18 лет, современная |
| песня на день рождения парню | birthday × boyfriend | buy | medium | g#1, y#1; g#3 `для видео…` |
| песня любимой на день рождения | birthday × beloved | buy | medium | g#1, y#1 |
| песня любимому мужу на день рождения | birthday × husband | buy | high | `песня любимому` → мужу g#2/y#2, мужу на день рождения g#3/y#5 |
| песня любимому мужчине | beloved male | buy | medium | y#1, g#4 (`который далеко` g#1) |
| песня девочке на день рождения | birthday × girl | buy | medium | g#3, g#6 `~ 10 лет`, y#9 `11 лет` |
| именная песня | name-song | buy | high | y#1, g#2; yt nothing |
| именная песня на заказ | name-song × order | buy | high | g#1, y#6 |
| именная песня на день рождения | name-song × birthday | buy | medium | y#2; g#3 |
| именная песня для поздравления с днем рождения | name-song × birthday | buy | medium | g#3, y#3 |
| именная песня с днем рождения бесплатно | name-song × free | free-want | low | y#5; `именная песня бесплатно` y#8 |
| именная песня на юбилей | name-song × jubilee | buy | low | y#7 |
| персональная песня | name-song | buy | medium | g#1, y#1 but short lists; y#2 `~ нейросеть` |
| песня на заказ | order | buy | high | g#1, y#1; tails нейросеть g#2, цена g#3, по вашей истории, в подарок… |
| песня на заказ по вашей истории | order × story | buy | medium | y#2, g#6 |
| песня на заказ цена | order × price | buy | medium | g#3; `сколько стоит заказать песню ии` in g letter expansion |
| песня на заказ нейросеть | order × AI | buy | medium | g#2; y `~ ии` #9 |
| заказать песню на день рождения | order × birthday | buy | high | g#2, y#5; g#5 `по телефону` |
| заказать песню в подарок | order × gift | buy | high | y#2, g#3; y#3 `…на день рождения`, y#10 `…мужу` |
| заказать песню ии | order × AI | buy | medium | y#6; `заказать песню у ии` g#1; `через нейросеть` y#9, `через ии` y#8 |
| заказать песню со своими словами | order × custom lyrics | buy | medium | g#2 (`заказать песню с`); `со своим текстом` g#3, `со своей историей` g#5 |
| заказать песню по истории любви | order × story × romance | buy | low | g#3 `по истории`, g#5, g#8 |
| заказать песню поздравление | order × greeting | buy | low | g#2 `поздравление на телефон`, g#4 |
| заказать песню для мужа | order × husband | buy | low | g#9 |
| заказать песню подруге | order × female friend | buy | low | g#6 |
| заказать песню на юбилей | order × jubilee | buy | medium | g#1, y#1; other tails are radio/DJ intent |
| заказать песню на свадьбу | order × wedding | buy | low | y#1; y#3 `в подарок на свадьбу`; g nothing |
| песня в подарок на день рождения | gift × birthday | buy | high | g#2, yt#4, y#7 |
| песня в подарок мужу на день рождения | gift × birthday × husband | buy | medium | g#10, y#10; y#9 `песня в подарок мужу` |
| песня в подарок подруге на день рождения | gift × birthday × female friend | buy | medium | g#8; letter expansion g#1 |
| песня в подарок маме | gift × mother | buy | low | g#6 |
| песня в подарок на день рождения женщине | gift × birthday × woman | buy | low | y#4 |
| песня в подарок сестре на день рождения | gift × birthday × sister | buy | low | g#1 (`песня в подарок с`) |
| песня в подарок бесплатно | gift × free | free-want | medium | g#4; `песня на заказ в подарок бесплатно` y#8 |
| песня на свадьбу | wedding | buy | high | g#1, yt#1, y#7; yt#9 `на узбекском` |
| песня в подарок на свадьбу | wedding × gift | buy | high | g#2, yt#3, y#8; y#3 `…молодоженам` |
| песня на свадьбу от родителей | wedding × from parents | buy | medium | y#3, g#8; `дочери от мамы` g#5/y#4, `сыну от мамы` g#9/y#5, `дочери от папы/отца` g#10/y#6 |
| песня на свадьбу дочери от мамы | wedding × daughter × from mother | buy | medium | g#5, y#4 |
| песня на свадьбу сыну от мамы | wedding × son × from mother | buy | medium | g#9, y#5; g#6 `сыну` |
| песня сестре на свадьбу | wedding × sister | buy | high | yt#1, g#3, y#4; `от брата` g#6 |
| песня брату на свадьбу от сестры | wedding × brother × from sister | buy | medium | g#10, y#6, yt#5 (`до слез`) |
| песня подруге на свадьбу | wedding × female friend | buy | high | yt#1, g#4, y#5 |
| песня на свадьбу для молодых в подарок | wedding × couple × gift | buy | medium | y#1; y#2 `молодоженам` |
| песня на свадьбу на узбекском | wedding × Uzbek language | buy | low | yt#9 |
| песня на никах | wedding × nikah | info | low | g#1, y#2 but Tatar tails |
| песня на годовщину свадьбы | anniversary | buy | medium | g#1; tails мужу g#2/y#5, родителям g#5/y#3, by year |
| песня на годовщину свадьбы мужу от жены | anniversary × husband | buy | medium | y#1; g#2; `песня мужу на годовщину свадьбы` g#8, yt#10 |
| песня жене на годовщину свадьбы | anniversary × wife | buy | low | g#6 (`песня жене`) |
| песня на юбилей | jubilee | buy | high | yt#1, g#3, y#6 |
| песня на юбилей женщине | jubilee × woman | buy | high | y#1, g#2, yt#9; by age: 80 лет g#1, 70 g#7, 55 g#9 |
| песня на юбилей мужчине | jubilee × man | buy | high | y#2, g#4; `50 лет мужчине` g#8, y#7, yt#10; `60 лет` g#10 |
| песня маме на юбилей | jubilee × mother | buy | high | g#2, y#2; yt#3 `песня на юбилей маме` |
| песня маме на юбилей от детей и внуков | jubilee × mother × from family | buy | high | g#1, y#9; g#3 (`песня маме`) |
| песня маме на юбилей от дочери | jubilee × mother × from daughter | buy | medium | y#1, g#4 |
| песня папе на юбилей от детей и внуков | jubilee × father | buy | medium | g#9 (`песня папе`); yt#4 `песня на юбилей папе` |
| песня подруге на юбилей 50 лет | jubilee × female friend | buy | medium | g#6, y#9 |
| песня мужу на юбилей от жены | jubilee × husband | buy | medium | g#6; yt#10 `на 50 лет от жены` |
| песня бабушке на юбилей от внуков | jubilee × grandmother | buy | low | yt#7 |
| песня на 8 марта | 8 March | free-want | high | g#1, y#1, yt#1; tails are school/children's songs |
| песня на 8 марта маме | 8 March × mother | buy | high | g#1, y#1 (seed list g#3, y#6); `песня для мамы на 8 марта` y#4 |
| песня на 8 марта для всех женщин | 8 March × women | free-want | medium | g#2 |
| песня на 8 марта с именем | 8 March × name-song | buy | unknown | zero-suggest in g and y |
| песня на 8 марта дарят всем подарки | 8 March × specific song | irrelevant | high | yt#2, g#5, y#7 — one existing song |
| песня на новый год с именем | New Year × name-song | buy | unknown | zero-suggest in all 3 |
| поздравление с новым годом по имени | New Year × name-greeting | buy | unknown | zero-suggest in all 3; demand goes to Дед Мороз |
| поздравление от деда мороза по имени | New Year × name-greeting × child | buy | high | g#1, y#2 (`для ребенка по имени бесплатно`); `…по имени ребенка бесплатно` g#2/y#1 |
| поздравление от деда мороза | New Year × greeting | buy | high | g#1, y#1; tails бесплатно, нейросеть (g#4), именное (g#7), видео, 2026 |
| поздравление от деда мороза нейросеть | New Year × greeting × AI | buy | medium | g#4 |
| именное поздравление от деда мороза | New Year × name-greeting | buy | high | g#1–3 under `именное поздравление` (incl. `бесплатно 2026`), y#6, y#10 |
| видео поздравление от деда мороза по имени | New Year × name-greeting × video | free-want | low | g#6 |
| песня с новым годом | New Year | free-want | high | g#1, y#1, yt#1, but existing songs; yt tails папа, мама, братан |
| песня на новый год | New Year | free-want | high | y#1, g#2; mostly matinee songs |
| поздравление с новым годом песня | New Year × greeting-song | free-want | medium | g#1; `коллегам` g#4, `красивая` g#7 |
| поздравление с новым годом 2027 | New Year × greeting | info | medium | g#1, y#1; y `~ коза` |
| песня по имени | name-song | buy | medium | yt#1, y#3, g#9; diluted by `звезда по имени солнце` |
| песня про имя | name-song | buy | medium | g#1, y#2; tails names (саша, аня, ислам y#1, амир y#2) |
| песня с именем мадина | name-song × Uzbek name | buy | medium | g#1, y#1 (exact echo); yt `с днём рождения мадина` (музыка / видео tails) |
| песня с именем зарина | name-song × Uzbek name | buy | medium | g#1, y#1 (echo); g `с днем рождения зарина песня`; yt `поздравление…зарина` |
| песня с именем малика | name-song × Uzbek name | buy | medium | y#1 (echo); g `с днем рождения малика песня`; yt `поздравление…малика` |
| с днем рождения азиза песня | name-song × Uzbek name | buy | low | g#1, yt#1; `песня с именем азиза` zero |
| с днем рождения камила песня | name-song × Uzbek name | buy | low | yt#2 |
| с днем рождения дильноза | name-song × Uzbek name | buy | low | yt only (`дильноза` spelling); `Дилноза` zero in g and y |
| с днем рождения севара / жасур / сардор / анвар | name-song × Uzbek name | buy | low | YouTube echoes only; `песня с именем` + Севара, Гулноза, Жасур, Сардор, Бобур, Азиз, Шахзода, Мохинур, Камола, Нилуфар is zero in g and y |
| песня с именем даша | name-song × Slavic name | buy | high | g#4, y#4, yt#4 (benchmark; also аня g#1, максим g#3, настя yt#2) |
| поздравление с днем рождения по имени | name-greeting × birthday | buy | high | g#1, y#1; y tails ирина, наталья, ольга…; g#4 `музыкальное по имени` |
| именное поздравление с днем рождения | name-greeting × birthday | buy | high | y#1, g#2, g#4; tails женщине, мужчине, видео, создать, бесплатно |
| именное видео поздравление с днем рождения | name-greeting × video | free-want | medium | g#7 (`бесплатно`), y#8; `ребенку` y#7 |
| музыкальное поздравление с днем рождения | musical greeting × birthday | buy | high | y#1, g#5; tails дочери от мамы, сестре, подруге, сыну |
| музыкальное поздравление с днем рождения на узбекском языке | musical greeting × Uzbek language | buy | high | g#1 under `музыкальное поздравление` with gl=uz |
| музыкальное поздравление внучке от бабушки и дедушки | musical greeting × grandchild | buy | medium | g#2–4 |
| музыкальная открытка с днем рождения | musical postcard | free-want | high | g#1, y#1; name tails (вика, наташа, софия, людмила) |
| поздравление с днем рождения на узбекском языке | greeting × Uzbek language | info | high | y#1–2, g#2; tails мужчине, маме, подруге, коллеге, `своими словами` g#1 |
| с днем рождения песня на узбекском | birthday × Uzbek × song | buy | high | g#1, y#1; `песня на узбекском языке с днем рождения` g#4, y#2 |
| песня на узбекском языке | Uzbek language | info | high | g#1, y#1; g#8 `~ искусственный интеллект`, g#10 `про маму` |
| ии песня на узбекском | AI × Uzbek language | buy | high | g#3 and yt#2 under `ии песня` with gl=uz; `ии песня узб` yt#4 |
| нейросеть песня | AI | free-want | high | g#1, y#1, yt#1; tails создать, бесплатно, по тексту, по фото |
| ии песня | AI | free-want | high | g#1, yt#1, y#2 |
| сгенерировать песню | AI | free-want | high | yt#1, g#2, y#1; бесплатно, без регистрации, своим голосом |
| создать песню на день рождения | AI × birthday | buy | high | g#1, y#1; tails с помощью ии, мужу, маме, сыну, подруге; y `бесплатно` #2 |
| создать песню маме на день рождения | AI × birthday × mother | buy | medium | g#4; y#10 |
| создать песню мужу на день рождения | AI × birthday × husband | buy | medium | g#3; y#8 |
| создать песню с помощью ии на день рождения | AI × birthday | buy | medium | g#2; y#5 `~ ии`, y#9 `нейросетью` |
| нейросеть песня на день рождения | AI × birthday | buy | medium | g echo; `поздравление с днём рождения песня ии` y#2 |
| создать песню | AI | free-want | high | g#3 + many free tails |
| создать песню нейросеть бесплатно | AI × free | free-want | high | g#4/#9, y#1/#7 |
| нейросеть которая пишет песни | AI × tool info | info | high | g#1, y#1; `на русском` g#4, `как называется` g#5 |
| сгенерировать песню своим голосом | AI × voice clone | free-want | medium | g#8, yt#2; `suno своим голосом` g#3/y#7 |
| suno песня | AI × competitor | navigational | medium | g#1, y#3 |
| песня маме от дочери до слез | mother × from daughter × emotional | buy | medium | g#10; `песня для мамы на день рождения от дочери до слез` y#3 |
| песня мужу до слез | husband × emotional | buy | medium | g#1, g#3 (`текст`) |
| песня на день рождения скачать | birthday × download | free-want | high | y#1; `… скачать бесплатно` all over Yandex |
| поздравление с днем рождения песня переделка | birthday × parody | free-want | medium | g#3, y#8 |
| бот песня телеграм | Telegram bot | navigational | unknown | g echo only; y generic bot noise |
| песня на заказ ташкент | order × geo | buy | unknown | zero-suggest in g and y (also `заказать песню ташкент`, `песня на заказ узбекистан`) |
| песня жене (женевьева) | noise | irrelevant | high | g#1, y#1–4 for `песня женевье де шерше` |

**Pass insights worth keeping.** Russian demand is recipient × sender led (`маме от сына`, `папе от дочери`,
`брату от сестры`, `мужу от жены`, `внучке от бабушки и дедушки`), with emotional (`до слёз`, `современная`) and
age (`50/55/60/70/80 лет`) modifiers — cheap long-tail H2s. Only Мадина, Зарина, Малика (and Азиза in g + yt)
registered among 15 Uzbek names.

### 7.4 English (~167 calls)

`G-uz` and `G-us` returned identical lists for every seed: these are global (mostly India and US) demand signals.

| Keyword | Cluster | Intent | Demand | Signal |
|---|---|---|---|---|
| personalized birthday song with name | birthday × named song | buy | high | G-uz#2, G-us#2, YT#2 (`personalized birthday song`); YT#7 (`birthday song with name`) |
| personalized birthday song | birthday × named song | buy | high | Seed; G-uz#1, G-us#1, YT#1 |
| custom birthday song | birthday × named song | buy | high | YT#3; own stem G-uz#1, YT#1 |
| birthday song with name | birthday × named song | buy | high | Seed; G-uz#1, G-us#1, YT#1. Tail leans Hindi/Tamil |
| customized birthday song with name | birthday × named song | buy | medium | YT#4, YT#10, YT#3 |
| custom birthday song with name | birthday × named song | buy | medium | G-uz#2 (`custom birthday song`); YT#7 |
| personalized happy birthday song with name | birthday × named song | buy | medium | YT#8; G-uz#2 (`…with name free`) |
| personalised birthday song with name | birthday × named song | buy | low | YT#5 |
| ai birthday song with name | birthday × AI generator | buy | high | G-uz#3 (`ai birthday song`); G-uz#2 (`ai song with name`) |
| ai birthday song generator | birthday × AI generator | buy | high | G-uz#2 and YT#2; G-uz#5 and YT#6 (`birthday song generator`) |
| ai birthday song | birthday × AI generator | buy | high | G-uz#1, YT#1 |
| birthday song generator with name | birthday × AI generator | buy | high | G-uz#2; G-uz#6 (`ai birthday song generator with name`) |
| birthday song maker with name | birthday × AI generator | buy | high | G-uz#2, YT#4; G-uz#8 |
| birthday song generator | birthday × AI generator | buy | high | G-uz#1, YT#1; G-uz#9 |
| birthday song maker | birthday × AI generator | buy | high | G-uz#1, YT#1; YT#3 |
| ai birthday song maker with name | birthday × AI generator | buy | low | G-uz#8 |
| birthday song maker app | birthday × AI generator | buy | medium | YT#2; G-uz#7; YT#2 |
| birthday song with name maker | birthday × AI generator | buy | medium | G-uz#3, G-us#4 |
| birthday song with name app | birthday × AI generator | buy | medium | G-us#5, YT#2 |
| happy birthday song name generator | birthday × AI generator | buy | medium | G-us#2, G-uz#9 |
| happy birthday song name create | birthday × AI generator | buy | medium | G-uz#5, G-us#6 |
| custom birthday song ai | birthday × AI generator | buy | low | G-uz#7 |
| personalized birthday song with name free | birthday × free | free-want | high | G-uz#4, G-us#4; own stem G-uz#1 |
| personalized birthday song free | birthday × free | free-want | high | G-uz#3, G-us#3; YT#9 |
| birthday song with name free | birthday × free | free-want | high | G-uz#4, G-us#3 |
| ai birthday song with name free | birthday × free | free-want | medium | G-uz#5; G-uz#3 |
| birthday song generator with name free | birthday × free | free-want | medium | G-uz#3 |
| birthday song maker with name online free | birthday × free | free-want | low | G-uz#5 |
| birthday song with name online free | birthday × free | free-want | medium | G-uz#9, G-us#10 |
| happy birthday song name create online free | birthday × free | free-want | medium | G-uz#8, G-us#9 |
| customized birthday song with name online free | birthday × free | free-want | low | G-uz#3 |
| birthday song with name mp3 download | birthday × download | free-want | medium | G-uz#5, G-us#6; G-uz#3 |
| birthday song with name mp3 free download | birthday × download | free-want | medium | G-uz#6, G-us#7 |
| personalized birthday song download | birthday × download | free-want | low | G-uz#9, G-us#9 |
| birthday song with name and photo | birthday × video | free-want | high | G-uz#2, G-us#2 (photo slideshow — Bayram does not make it) |
| personalized birthday song video | birthday × video | buy | medium | G-uz#6, G-us#6; YT#7; G-uz#8 |
| birthday song maker with name and photo | birthday × video | free-want | medium | YT#4, YT#3 |
| personalized birthday song for kids | birthday × child | buy | medium | G-uz#5, G-us#5 |
| personalized birthday card with song | birthday × card | buy | low | G-uz#10, G-us#10 |
| happy birthday song name | birthday × named song | buy | high | Seed; G-uz#1, G-us#1, YT#1 |
| happy birthday song name edit | birthday × video | free-want | medium | G-uz#2, G-us#3 |
| happy birthday song name wala | birthday × named song | irrelevant | medium | G-uz#4, G-us#5 (Hindi audience) |
| custom song gift | gift × custom song | buy | high | Seed; G-uz#1, G-us#1, YT#1; G-uz#2 (`custom song`) |
| personalized song gift | gift × custom song | buy | high | G-uz#2 and YT#3 (`personalized song`); YT#2 |
| custom song gift reviews | gift × custom song | info | high | G-uz#2, G-us#2 |
| custom song gift cost | gift × custom song | buy | medium | G-us#3, G-uz#5; G-uz#9 (`personalized songs cost`) |
| custom song gift free | gift × free | free-want | medium | G-uz#4, G-us#5 |
| custom song gift ai | gift × AI | buy | low | G-uz#10, G-us#10 |
| song gift ideas | gift × custom song | info | medium | G-uz#2, YT#8; G-uz#2 (`wedding song gift`) |
| song gift website | gift × custom song | buy | low | G-uz#6 |
| custom song as a gift | gift × custom song | buy | low | G-uz#3 |
| personalized song gift for him | gift × partner | buy | medium | G-uz#1 |
| personalised song gift for her | gift × partner | buy | low | G-uz#5 |
| personalized songs | gift × custom song | buy | high | G-uz#1, YT#1 |
| custom songs | gift × custom song | buy | medium | G-uz#1, YT#1; crowded by game mods (Ya#1) |
| personalized song maker | gift × AI | buy | low | G-uz#5 |
| custom song maker | gift × AI | buy | low | G-uz#5; G-uz#10 (`…free`) |
| custom song for wife | wife × custom song | buy | high | G-uz#1 and YT#1 (`custom song for`); G-uz#8; YT#3 |
| custom song for husband | husband × custom song | buy | high | G-uz#2 and YT#2; G-uz#7 |
| personalized song for husband | husband × custom song | buy | high | G-uz#1 and YT#1 (`personalized song for`); YT#2 |
| personalized song for wife | wife × custom song | buy | medium | G-uz#2; G-uz#10 |
| personalized song for husband birthday | birthday × husband | buy | low | G-uz#4 |
| custom song for anniversary | anniversary × partner | buy | medium | G-uz#4; G-uz#3 |
| custom song for girlfriend | girlfriend | buy | low | G-uz#5 |
| custom song for boyfriend | boyfriend | buy | medium | G-uz#8; YT#5 |
| custom song for birthday | birthday | buy | medium | G-uz#6; G-uz#9 |
| custom song for best friend | birthday × friend | buy | low | G-uz#7 |
| custom song for loved one | any | buy | low | G-uz#10; G-uz#7 (`ai song for loved one`) |
| personalized song for mom | mother | buy | medium | G-uz#6; G-uz#8 (`ai song for moms`) |
| personalized song for daughter | birthday × child | buy | low | G-uz#10; G-uz#9 |
| make a song for me | any × AI | buy | high | G-uz#2 and YT#1 (`make a song for`); G-uz#5 |
| make a song for my husband | husband × AI | buy | high | G-uz#3; G-uz#2 (`create…`); G-uz#2 (`how to…`) |
| make a song for someone | any × AI | buy | medium | G-uz#6; G-uz#4 (`…online free`); G-uz#4 (`create…`) |
| make a song for my wife | wife × AI | buy | medium | G-uz#5; G-uz#7 |
| create a song for a loved one | any × AI | buy | low | G-uz#3 |
| make a song for your mom | mother × AI | buy | low | YT#10; YT#9 (`how to…`) |
| how to make a song for my husband | husband × how-to | info | medium | G-uz#2 (`how to make a song for`) |
| how to make a song for free with ai | how-to | info | low | G-uz#7; G-uz#10 |
| ai song for my wife | wife × AI | buy | medium | G-uz#2 (`ai song for`); YT#8 |
| ai song for my girlfriend | girlfriend × AI | buy | low | G-uz#5 |
| ai song with name | any × AI | buy | high | G-uz#1, YT#1; YT#1 (`ai song for name`) |
| ai song generator with name | any × AI | buy | medium | G-uz#4 |
| ai song maker with name | any × AI | buy | low | G-uz#5 |
| ai song generator | generic AI tool | info | high | Seed; #1 in all four sources. Tool-seekers (Suno/Udio) |
| ai song generator free | generic AI tool | free-want | high | #2 in G-uz, G-us, YT, Ya |
| ai song generator with voice | generic AI tool | free-want | medium | G-uz#5, G-us#3 |
| ai song generator from lyrics | generic AI tool | info | medium | G-uz#6, G-us#4 |
| ai song generator app | generic AI tool | navigational | medium | G-uz#10, G-us#9, YT#3 |
| ai song maker | generic AI tool | info | medium | Ya#3; G-uz#2 (`song maker ai`) |
| suno ai | generic AI tool | navigational | high | G-uz#1, YT#1; YT includes Uzbek `suno ai haqida`, `suno ai ishlatish` |
| song for mom | mother × existing song | info | high | Seed; G-uz#1, G-us#2, YT#2; memorial-heavy tail |
| song for mom birthday | birthday × mother | buy | high | G-uz#3; G-us#6; YT#3 |
| birthday song for mom | birthday × mother | buy | high | Own stem G-uz#1, YT#1 |
| birthday song for mom from daughter | birthday × mother | buy | high | G-uz#2, YT#2 |
| birthday song for mom from son | birthday × mother | buy | medium | G-uz#4, YT#5 |
| song for mom and daughter | mother × existing song | info | medium | G-uz#4, G-us#4, YT#5 |
| song for mom in heaven from daughter | memorial | irrelevant | high | G-us#1, G-uz#2 |
| song for mom dad anniversary | anniversary × parents | buy | medium | YT#6; G-uz#10; YT#10, YT#5 (`anniversary song for parents`) |
| mother's day song | mother's day | info | high | G-uz#1, YT#1 (US May) |
| wedding song gift | wedding × custom song | buy | high | Seed; G-uz#1, G-us#1, YT#1 |
| wedding song gift ideas | wedding | info | medium | G-uz#2, G-us#2 |
| wedding song gift for wife | wedding × wife | buy | medium | G-uz#6, G-us#6 |
| wedding song gift for husband | wedding × husband | buy | low | G-uz#8, G-us#8 |
| wedding song gift for anniversary | anniversary | buy | low | G-uz#7, G-us#7; YT#3 |
| wedding song gift canvas | wedding × print | irrelevant | low | G-uz#5, G-us#5 |
| marriage gift song | wedding | buy | low | YT#2 |
| wedding song for sister | wedding × sibling | buy | medium | YT#5; G-uz#6 (`song for sister wedding`); YT#2 (`…video`) |
| wedding song for brother | wedding × sibling | buy | medium | YT#1 (`wedding song for`) |
| wedding song for bride | wedding × bride | info | medium | G-uz#4, YT#9 |
| wedding song for groom | wedding × groom | info | low | G-uz#9 |
| anniversary song for husband | anniversary × husband | buy | low | G-uz#9; G-uz#8 |
| anniversary song for couple | anniversary × couple | buy | medium | G-uz#3 |
| song for wife birthday | birthday × wife | buy | high | G-uz#2, YT#2 |
| song for husband birthday | birthday × husband | buy | high | G-uz#2, YT#2 |
| song for wife from husband | wife | buy | medium | G-uz#5, YT#4 |
| song for husband from wife | husband | buy | medium | G-uz#3, YT#3 |
| song for daughter birthday | birthday × child | buy | high | G-uz#2, YT#2 |
| song for sister birthday | birthday × sibling | buy | high | G-uz#2, YT#5 |
| song for girlfriend birthday | birthday × girlfriend | buy | medium | YT#2; G-uz#5 |
| song for boyfriend birthday | birthday × boyfriend | buy | high | G-uz#2, YT#2 |
| song for dad birthday | birthday × father | buy | medium | G-uz#4 |
| song for grandma birthday | birthday × grandmother | buy | medium | G-uz#3, YT#3 |
| birthday song for someone special | birthday × partner | buy | medium | G-uz#1 |
| birthday song for friend | birthday × friend | buy | high | G-uz#4, YT#2 |
| birthday song for son | birthday × child | buy | medium | G-uz#3, YT#5 |
| birthday song for brother | birthday × sibling | buy | medium | G-uz#6, YT#3 |
| song for teachers day | Teachers' Day | info | high | G-uz#1, YT#1 (`song for teacher`); G-uz#9 |
| happy birthday in uzbek | birthday × Uzbek language | info | medium | G-uz#1, YT#1; G-uz#7 (`happy birthday to you in uzbek`) |
| happy birthday song in uzbek | birthday × Uzbek language | buy | medium | YT#3; YT#1 (`birthday song in uzbek`) |
| uzbek birthday song | birthday × Uzbek language | buy | low | G-uz#1, YT#1 (2-item list) |
| happy birthday uzbek version | birthday × Uzbek language | free-want | low | YT#5 |
| uzbek wedding songs | wedding × Uzbek language | info | low | G-uz#1, YT#1 (2–3 items); YT#3 |
| uzbek songs | generic Uzbek music | irrelevant | high | G-uz#1, YT#1 |
| happy birthday madina song | birthday × name | buy | medium | G-uz#4; YT#2; G-uz#1 (`happy birthday song madina`) |
| happy birthday malika song | birthday × name | buy | medium | G-uz#6; YT#7 |
| happy birthday aziza song | birthday × name | buy | low | G-uz#4 |
| happy birthday zarina song | birthday × name | buy | low | G-uz#5; G-uz#1 |
| happy birthday aziz song | birthday × name | buy | low | G-uz#9; G-uz#1 and YT#1 (`happy birthday song aziz`); polluted by singer Nakash Aziz |
| happy birthday song dilnoza | birthday × name | buy | low | YT#2; YT#1; Google empty |
| happy birthday song mohinur | birthday × name | buy | low | YT#2 |
| happy birthday to you sevara | birthday × name | buy | low | YT#2; same pattern for Gulnoza, Sardor, Bobur, Shahzoda, Mohinur, Dilnoza |
| happy birthday jasurbek | birthday × name | buy | low | G-uz#2, YT#2; -bek/-jon/-xon forms on YT |
| happy birthday sardor | birthday × name | buy | low | G-uz#1, YT#1 (exact match only) |
| happy birthday shahzoda | birthday × name | buy | low | G-uz#1, YT#1 (exact match only) |
| happy birthday gulnoza | birthday × name | buy | low | G-uz#1 (1-item list); YT `happy birthday to you gulnoza` #2 |
| happy birthday kamola | birthday × name | buy | low | G-uz#1 (2 items); YT corrected to `komal` |
| happy birthday nilufar | birthday × name | buy | low | G-uz#1 (2 items); YT only `nilofar` |
| happy new year song with name | New Year × named song | buy | low | G-uz#1; rest is film-title noise; YT empty |
| happy new year wishes song with name | New Year × named song | buy | low | G-uz#3 |
| new year song 2026 | New Year × existing song | info | medium | G-uz#4, YT#6; YT#6 `new year song for 2027` |
| new year songs for kids | New Year × child | free-want | high | G-uz#5, YT#2; G-uz#1 and YT#1 (`new year song for`) |
| new year song for instagram story | New Year × social clip | free-want | medium | G-uz#3, YT#10 |
| 8 march song | 8 March | info | low | G-uz#1, YT#1; Google tail is noise |
| 8 march women's day songs | 8 March | info | low | G-uz#5 |
| women's day song english | 8 March | info | low | YT#7; list otherwise Indian regional |
| valentine song for husband | Valentine × husband | buy | medium | G-uz#3; G-uz#5 (`…for wife`) |
| valentine song for mom | Valentine × mother | buy | low | YT#2, YT#3 |
| telegram song bot | Telegram | navigational | medium | YT#2; G-uz#2 (`telegram bot song`). Download bots |
| anniversary song for parents | anniversary × parents | buy | low | YT#5 |

**Pass insight worth keeping.** Yandex with `uil=en` returned nothing for 6 of 7 English seeds: Russian-speaking
Uzbeks don't search this in English. Expect perhaps 1–5 % of organic traffic from English (estimate); the
English pages mainly serve as citation surfaces for AI search.

### 7.5 SERP snapshot by cluster (difficulty = ESTIMATE)

US-located WebSearch on 2026-12-07 (uz-Cyrl partly via Brave, rate-limited), plus `SEO_AND_LLM_SEO_RESEARCH` §4
where marked. Not a `gl=uz` Google SERP.

| Lang | Cluster (head query) | What ranks | Difficulty |
|---|---|---|---|
| uz-Latn | `madina ismiga qo'shiq` | ok.ru music pages, Wikipedia for same-named singers, last.fm / Apple Music, TikTok UGC, ismlar.com, poem sites (sherlar.net, baxtiyor.uz…); research §4.1 (UNVERIFIED): YouTube ×6 + MP3 sites | easy |
| uz-Latn | `onajonim tug'ilgan kuningiz bilan` | YouTube greeting clips, thin text blogs (talimuchun, tavsiyalar, qwert), MP3 sites, streaming pages for *Onamning tug'ilgan kuni*, songly.gift AI catalogue, megaonlayn.uz/onamga-qoshiq (FAQPage + Breadcrumb) | medium |
| uz-Latn | `tug'ilgan kun qo'shiqlari` | MP3 aggregators (uzhits, quvonch, yoshlar, muzfm, chaqqon), last.fm, news noise | medium |
| uz-Latn | `tug'ilgan kun tabrigi qo'shiq` | daryo/kun news, a spam bandcamp page, kursiv tabriknoma list, ok.ru, Telegram poem channels | easy |
| uz-Latn | `qizim tug'ilgan kuning bilan qoshiq mp3` | MP3 mirror search pages, songly.gift, poem sites; `opamga tabrik mp3` polluted by an Indian soundtrack | easy |
| uz-Latn | `tug'ilgan kun tabriklari` | News (kursiv, anhor, daryo, president.uz) + old text blogs | medium |
| uz-Latn | `tug'ilgan kun tabrigi video` | 9/9 YouTube + an Instagram "Ismga mos video" seller | hard (web) |
| uz-Latn | `tabriklash xizmati` | Uztelecom `Tabrik` phone service (~780 soʻm), OLX greeters, tovar.uz, noise; research §4.1 (Yandex): megaonlayn #1, uzsong #2, muzgift #3 for `ismga qo'shiq buyurtma` | easy (Google), slower (Yandex) |
| uz-Latn | `yangi yil qo'shiqlari 2027` | yangi-yil.uz (fresh exact-match domain), 2–3-year-old listicles (ilmlar, abiturtest, mbaza), kids' YouTube playlists, holiday calendars | medium |
| uz-Latn | `yangi yil tabrigi 2027` | YouTube nearly exclusively + the presidential address | hard |
| uz-Latn | `to'ybop qo'shiqlar` / `kelin kuyov uchun qo'shiqlar` | Streaming album *To'y Bop Qo'shiqlar*, YouTube party playlists; for kelin-kuyov: Telegram, one artist track, folklore PDFs | hard (head), medium/easy (personal tail) |
| uz-Latn | `8 mart qo'shiqlari` | Recycled school-poem blogs (abiturtest, abituriyentlar, bilimmarkazi, uzbaza, ilmlar, baxtiyor) | easy |
| uz-Latn | `sun'iy intellekt qo'shiq yaratish` | YouTube tutorials, AI-tool directory, generic AI articles; mass-localised generator networks (research §4.1) | medium |
| uz-Latn | `tug'ilgan kunga sovg'a` / `sevgilimga sovg'a` | Brand content (LG, Meest, Graver Studio), listicles; `sevgilimga sovg'a` weak (ok.ru, quote farms) | medium / easy-medium |
| uz-Latn | `tug'ilgan kuning bilan sevgilim` | ok.ru posts, old .ru/.su poem sites, machine-translated farms | easy |
| uz-Cyrl | `[исм] исмига тугилган кун табриги` | YouTube name videos, Telegram channels selling named greetings (TUGILGAN_KUN_TABRIKNOMALARI ~2.8k, tabrik_nomalar ~3.7k), a suno.com user song | easy |
| uz-Cyrl | `мадина исмига кушик` | myfarzand.uz, ismlar.com, islom.uz Q&A, songs containing the name | easy |
| uz-Cyrl | `тугилган кун табриги` | bilimmarkazi, vatanda (2018–20), YouTube, Telegram, gptbot.uz listicle (57 greetings) | medium |
| uz-Cyrl | `тугилган кун табриги аёл кишига` | qwert.uz holds 8–10 of the top 12 (2020 posts) | medium |
| uz-Cyrl | `онажоним тугилган кунингиз билан` | Pinterest #1, ok.ru #2, bilimlar.uz, personal YouTube uploads | easy |
| uz-Cyrl | `тугилган кун табриги кизимга` / `…кушиги углимга` | YouTube clips dominate; thin text; uzhits | easy |
| uz-Cyrl | `синглимга / опамга / дадамга табрик` | qwert.uz, vatanda, talaba.su, Telegram | medium |
| uz-Cyrl | `тугилган кун кушиги` | MP3 portals, Shazam/Apple Music, official artist videos | hard |
| uz-Cyrl | `янги йил табриги 2026` | president.uz and news, YouTube Shorts, yangi-yil.uz | hard |
| uz-Cyrl | `8 март табриги` | Fragmented: institutional greetings, poem sites, YouTube, Pinterest, Tajik leakage | easy |
| uz-Cyrl | `тўй табриги` | Telegram channels, ok.ru, wedding-performer YouTube clips | easy |
| uz-Cyrl | `нилуфар исмига шерлар` | Not captured (rate limit); estimated Latin name-poem aggregators | easy (estimate) |
| uz-Cyrl | `сунъий интеллект кушиклари` | Only AI-policy news (gov.uz, uza.uz, kun.uz); no tool page | easy (estimate) |
| ru | `песня на день рождения` | suno.com occasion page, OK/Rutube greeting videos, playlists, programmatic tenchat "top 10 AI services" listicles | hard |
| ru | `заказать песню` | Freelancer/studio profiles (teletype, vc, VK, OK), T-Journal cost guide (studio 50–130k RUB), tproger/tenchat AI listicles | medium |
| ru | `песня в подарок` | musci.io/ru/gift-song, GiftSong directory, vc.ru how-tos, tenchat, rutube.ru/u/podarok | medium |
| ru | `именная песня на заказ` | OK, tenchat, vc, VK, fl.ru (Suno resold at 3 900 RUB, 3 days), SoundCloud | easy |
| ru | `поздравление с днем рождения по имени песня` | Per-name Rutube/OK videos, sostav.ru how-tos | easy |
| ru | `песня с именем мадина` | Pages about singers named Madina, chords index, Wikipedia — nothing answers the intent | easy |
| ru | `песня маме на день рождения` | woman.ru forum, OK videos, teletype lists, suno.com, Skillbox list | easy |
| ru | `песня папе на день рождения от дочери до слёз` | Wrong-direction Rutube videos, Lifehacker greetings, thin lists, a Google Docs file | easy |
| ru | `песня мужу на день рождения` | Greeting-text media (mail.ru, telegraf, 24tv), Rutube musical cards | easy |
| ru | `песня подруге с днем рождения` | T-J, nur.kz, Halva, lady.mail.ru; sostav/tenchat AI how-tos | medium |
| ru | `песня в подарок на свадьбу` | vc.ru rating, playlists (Rambler, Halva), OK family videos, wondera.ai for parent variants | medium (head), easy (tails) |
| ru | `песня маме на юбилей от детей и внуков` | OK cover, a university PDF, children's-song pages; Rutube "С Юбилеем 75 лет" videos | easy |
| ru | `поздравление от деда мороза по имени` | OK videos funnelling to paid Дед Мороз video services; KudaGo, RBC, mel.fm | medium |
| ru | `создать песню на день рождения с помощью ии` | Listicles on sostav, vc, tenchat, dtf, tproger (mention `@melodikaaa_bot` from 300 RUB); suno.com; an App Store app | medium–hard |
| ru | `с днем рождения песня на узбекском` | One OK video, WE Project playlists, gov.uz music page, news — no relevant page | easy |
| ru | `песня на 8 марта маме` | infourok scripts, children's songs, a tenchat listicle | easy (gift variants) |
| en | `personalized birthday song with name` | App listings, CapCut template, Fiverr, Amazon Music per-name tracks, thin affiliate blogs, cal.com parasite page | medium |
| en | `ai birthday song generator with name` | Programmatic SaaS pages (TopMediai, ImagineArt, Easy-Peasy, Freebeat), app listings, "best of 2026" listicles | hard |
| en | `birthday song with name free` | Freemium tools, CapCut, Google Sites spam | medium |
| en | `custom song gift` | Songfinch, CustomSongGift, ForeverSongs, HosannaSong, Fiverr, Etsy, Uncommon Goods, Trustpilot, Product Hunt | hard |
| en | `custom song gift cost` | Vendor blogs and help articles ($19–$500) | medium |
| en | `custom song for wife` | Vendor blog posts per relationship (giftsong.ai, hosannasong), The Knot, Fiverr | medium |
| en | `make a song for my husband` | Thin AI how-to farms, one vendor blog | easy |
| en | `song for husband birthday` | Wishes listicles (MomJunction, Adobe Express, The Knot, AOL/Yahoo) | medium |
| en | `birthday song for mom from daughter` | Wishes/poem pages, syndicated song lists, one Wondera AI page (reverse direction) | easy |
| en | `wedding song gift` | Wedding publishers, Etsy prints, ForeverSongs, Songfinch | hard |
| en | `wedding song for brother from sister` | Existing-song lists and forums, no product | easy |
| en | `personalized birthday song for kids` | ~17 of 19 results are Amazon Music per-name tracks | medium |
| en | `happy birthday madina song` | Celebrity news, generic tracks — nothing answers it | easy |
| en | `happy birthday song in uzbek` | Phrasebooks, Omniglot (no Uzbek version), unrelated .uz news | easy |
| en | `birthday song maker` | AI directories (Peerlist, AlternativeTo, Product Hunt, ToolPilot), SaaS pages, video makers | medium |
