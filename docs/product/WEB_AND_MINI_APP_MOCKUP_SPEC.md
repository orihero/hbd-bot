---
title: Bayram web and Mini App — mockup spec
date: 2026-11-26
for: a designer producing hi-fi mockups (one HTML/Figma frame per screen)
suggested home: docs/product/WEB_AND_MINI_APP_MOCKUP_SPEC.md; rendered mockups go in docs/mockups/
---

# Bayram web and Mini App — mockup spec

> **About "NobleNCT".** The request asked for "NobleNCT". No design system by that name exists in the repo or the account, so it was read as the Mobbin MCP (the UI-reference library); the "Inspired by" links below come from it. The spec is written against tokens, so if a named design system is meant, map §0 to it.
>
> **Rendered mockups:** a Design canvas with 13 artboards (MA-1…MA-8, W-1…W-4 and the OG card), built 2026-11-26 from this spec.

> **Superseded 2026-11-26.** (1) The visual direction in §0 (magenta flame, level-meter mark) is the old hbd identity; the mockups now use the **@bayram_uzbot robot logo**: navy `#00163A`/`#002E61`, glow ring `#00ADFF`, gold `#FFD87A`, royal blue `#0B63CE` for UI accents on light surfaces, Nunito on the web, and the robot mascot cropped from `brand/Logo-Bot.png`. (2) **MA-5 and W-4 now pay through Rahmat only, in soʻm** — no Stars, no Payme/checkout.uz rows. See WEB_AND_MINI_APP_PLAN §0.

> **Superseded 2026-12-01 — always light.** The owner rejected the dark look ("I do not like the dark color"). The website no longer follows `prefers-color-scheme` and the Mini App no longer follows Telegram's theme: both are always light, and the Mini App paints Telegram's header, background and MainButton in the palette instead. The navy header, hero, price card and bottom bar of the mockups are gone; navy survives only inside the robot logo. Three light palettes are built on role tokens in `webapp/src/styles/tokens.css` — `osmon` (sky, the default), `bayram` (warm cream and orange) and `yorqin` (bright royal-blue hero, gold button) — compared in the dev server. **The owner picked `yorqin` on 2026-12-02**: white page, bright royal-blue (`#0B63CE`) header, hero and Mini App header, gold (`#FFD87A`) primary button with navy text. The other two candidates and the dev-only switch were removed; the screens read role tokens only, so a later palette change is one edit of `tokens.css`.

**Copy conventions**
- Uzbek Latin is the primary language. The English gloss is in *italics*.
- Every oʻ and gʻ uses U+02BB (ʻ), never an apostrophe. This is the brand rule (`brand/bot-decoration.json`).
- Copy marked **[bot]** is the live bot string, reused verbatim or nearly so. Copy marked **[new]** is new.
- Use the polite *siz* register throughout. The bot is rarely the grammatical subject.

**Prices are real**
- One song costs **15 000 soʻm**.
- The 49 000 soʻm / 12-song plan is **not** sold. Do not draw it.
- The Stars price in the Mini App is a **placeholder of ⭐ 99** until the owner decides it.

---

## 0. Visual direction

### Brand assets (from `brand/`)

| Token | Hex | Use |
|---|---|---|
| `ink` | `#1C1620` | Text on light backgrounds, dark surfaces on the web. A near-black with a violet bias. |
| `flame` | `#BD32AF` | **The single accent.** Use it for the progress fill, the "now playing" state, the selected chip ring, the logo flame and the primary CTA on the web. |
| `on-flame` | `#FFFFFF` | Text and icons on flame. |
| Derived | `flame-50 #FBEAF8`, `flame-100 #F5D0F0`, `flame-700 #8F2484`, `ink-60 #6B6370`, `ink-10 #EDEBEF`, `paper #FFFDF9` (warm white) | Tints for chips and backgrounds. Check the dark-mode equivalents for contrast. |

**Marks**
- Use `mark-level-meter.svg` (three rounded bars, each with one magenta flame) as the logo glyph from 24 px up.
- Below 24 px, use `mark-level-meter-small.svg`.
- Use `avatar-telegram.svg` (white mark on a magenta disc) for the app icon and the Mini App splash.
- Do **not** use `wordmark-bayram.svg` or either lockup. They still draw the letters "hbd" and are awaiting a redraw. Until then, set the word "Bayram" in type, next to the mark only where there is room. Even so, follow the brand rule: never lock the symbol beside a drawn wordmark.

**The motif**
- The level meter's 3:5:4 bar rhythm, its 9-unit rounded bars and its one flame size can become the **progress indicator**: three bars "fill" as stages pass, and the flame lights at "done".
- The equaliser in the player uses the same rounded bars.

**Song covers**
- Every song currently uses `Logo-Bot.png` as its cover, which carries the @bayram_uzbot handle. Cards therefore show the same cover with an occasion-tinted backdrop.
- Generated per-song covers are a future item. Design the card to accept either.

### Typography

| Surface | Font | Notes |
|---|---|---|
| Mini App | System stack (`-apple-system, Roboto, "Segoe UI"`) | Matches Telegram. Sizes: 28/22/17/15/13. |
| Web | **Manrope** variable (already used by the admin dashboard) for UI and headings | Check that Manrope renders U+02BB ʻ; fall back to the system font. Hero headline 56/64 on desktop and 34/40 on mobile; body 17/26. Avoid a second display face, to keep within the JS/font budget. |

### Tone

- Warm, quiet and specific. Show the person, not the technology. Brand lines to reuse:
  - Tagline **[bot]**: "Har kimning oʻz bayrami bor." — *Everyone has their own celebration.*
  - Name promise **[bot]**: "Ismi pasportda yozilganidek emas, onasi chaqirgandek kuylanadi." — *The name is sung the way their mother calls it, not as written in the passport.*
  - Price honesty **[bot]**: "Pul soʻzlarga emas, yozib olishga toʻlanadi." — *You pay for the recording, not the words.*
- Never say "bepul" (*free*). Make no speed claims. Make no "toʻgʻri talaffuz kafolati" (*correct-pronunciation guarantee*) QA language.

### Mini App theming

- **Never hard-code backgrounds.** Use the Telegram theme variables: `--tg-theme-bg-color`, `--tg-theme-secondary-bg-color`, `--tg-theme-section-bg-color`, `--tg-theme-text-color`, `--tg-theme-hint-color`, `--tg-theme-link-color`, `--tg-theme-accent-text-color`, `--tg-theme-button-color`, `--tg-theme-button-text-color`, `--tg-theme-destructive-text-color`, `--tg-theme-section-separator-color`, `--tg-theme-bottom-bar-bg-color`.
- **Brand flame** is reserved for the progress, the selected state and the play button. The MainButton keeps `button_color` so it feels native; one option is to set it to `#BD32AF` only on MA-5.
- Draw every Mini App screen twice: **light** (iOS default theme) and **dark** (Android night theme).
- Respect `--tg-content-safe-area-inset-*`.

### Frames

- Mini App: 390×844. The Telegram header is drawn by the client: title "Bayram", BackButton on the left, ⋯ menu on the right. The MainButton is drawn by Telegram as a bottom bar of about 56 pt.
- Web mobile: 390×844.
- Web desktop: 1440×900 and up.

### Shared components

- **Chip.** Emoji + label, 44 pt minimum height, radius 14. Selected state: flame ring and `flame-50` fill.
- **Card.** Radius 16, on `section_bg`.
- **Text field.** Live counter at the bottom right ("12 / 40").
- **Stepper header.** "3 / 6" plus a thin bar in flame. In the Mini App it goes under the Telegram header.
- **Player.** Play/pause 64 pt in flame, a scrubber, and a time readout.
- **Toast.**
- **Bottom sheet.**
- **Status pill:** Tayyor / Studiyada / Toʻlov kutilmoqda / Bekor qilingan.

---

## A. Telegram Mini App (390×844)

**Global behaviour**
- Launch: the bot's menu button "🎵 Ilova", the profile "Launch app" button, or `t.me/bayram_uzbot?startapp=…`.
- `startapp` values: `ref_<code>` (attribution), `o_<orderId>` (opens MA-7), `new_<occasion>` (MA-2 with the occasion preselected).
- The BackButton maps to the previous wizard step. It is hidden on MA-1 and MA-6.
- `disableVerticalSwipes` is on during MA-4 editing and MA-6, so the app is not closed by accident.
- The draft auto-saves to the server on each step, with a CloudStorage mirror, so a closed app resumes where it was.
- **First run only:** a single confirm card above MA-1: "Til: Oʻzbekcha (lotin) ✓ · Oʻzgartirish". *Language: Uzbek (Latin) ✓ · Change.* It is preselected from `language_code`. Tapping "Oʻzgartirish" opens a sheet listing the 4 languages in their own names (the TikTok pattern): "Oʻzbekcha (lotin)", "Ўзбекча (кирилл)", "Русский", "English".

### MA-1 Home / occasion picker
- **Goal:** start a song in one tap. The library is one tap away.
- **Inspired by:** Uber Eats gift-card home (occasion chips, then rails; https://mobbin.com/flows/9bbbf098-07b8-4cd9-92dc-3b86350aacbb) and Suno's quota line next to the CTA.
- **Layout, top to bottom:**
  1. Hero card, `section_bg`, radius 20:
     - the level-meter mark at 40 pt;
     - headline **[bot]** "🎂 Bitta odam uchun maxsus qoʻshiq — ismi toʻgʻri kuylanadi." *A personal song for one person — with their name sung properly.*;
     - subline **[bot]** "Uslub va soʻzlarni oʻzingiz tanlaysiz." *You choose the style and words.*;
     - a small ▶ "Namunani tinglang" (*Hear a sample*) plays a 20 s sample inline.
  2. Section title **[bot]** "Nimani nishonlayapmiz?" — *What are we celebrating?*
  3. A 2-column grid of 9 occasion tiles, each 64 pt high with the emoji at 28 pt:
     - 🎂 Tugʻilgan kun *(Birthday)*
     - ❤️ Sevgi izhori *(Confession)*
     - 💪 Dalda *(Encouragement)*
     - 😂 Hazil *(Prank)*
     - 🎉 Bayram *(Holiday)*
     - 💒 Toʻy *(Wedding)*
     - 💍 Yubiley *(Anniversary)*
     - 👶 Bolalar uchun *(For kids)*
     - 🎶 Sababsiz *(No occasion)*
  4. Full-width rows below the grid:
     - "✍️ Oʻz matnim" (*My own lyrics*) with the hint "Soʻzlarni oʻzingiz yozasiz" [new] (*You write the words*);
     - "✨ Boshqa sabab" (*Something else*).
  5. A "Qoʻshiqlarim" row (*My songs*): the last 2 songs as horizontal mini-cards with a status pill, then "Hammasi ›" (*All*).
  6. Footer links: "🎫 Limitim: 0" (*My balance*), "❓ Yordam" (*Help*), "⚙️ Sozlamalar" (*Settings*).
- **MainButton:** hidden until a tile is tapped. A tap selects the tile and goes straight to MA-2; no MainButton is needed on this screen.
- **States:**
  - first run, with the language card;
  - returning user with songs;
  - a render in progress: a sticky top banner "🎬 Hamon studiyada… 40%" (*Still in the studio…*) that opens MA-6;
  - offline: a toast reading "Internet yoʻq" (*No internet*).

### MA-2 Recipient name + note
- **Goal:** collect the name exactly as it should be sung, plus the optional story. This is one screen where the bot uses two.
- **Inspired by:** the Uber Eats "Customize your gift" For/From fields with counters, and the Postmates "Add a special note 17/300" field (https://mobbin.com/screens/4a9c09e7-4f03-4893-b21a-dd4158b34999).
- **Layout:**
  1. Stepper "2 / 5", with the occasion chip echoed ("🎂 Tugʻilgan kun ✎").
  2. Label **[bot]** "Qoʻshiq kim uchun?" (*Who is the song for?*). Text field, placeholder "Masalan: Dilnoza" [new], counter "0 / 40".
  3. Helper **[bot]** "Ismini oʻzingiz yozadigan koʻrinishda yozing. Qanday yozilsa, shunday kuylanadi." *Type the name the way you would write it — the spelling decides how it is sung.*
  4. Card **[bot]** "🎯 {Dilnoza} haqida aytib bering!" (*Tell me about {name}!*). The name updates live as it is typed.
  5. Textarea, 5 lines. Placeholder **[bot]** "Oʻziga xos odatlari, qiziq voqealar, sevimli iboralari yoki asosiy tilak (mehr, hazil, minnatdorlik)." *Quirks, funny stories, catchphrases or the main wish (love, humour, gratitude).* Counter "0 / 600".
  6. Three example chips that insert text [new]: "Onam uchun" (*For my mum*), "Eng yaqin dugonam" (*My best friend*), "Har doim kuldiradi" (*Always makes us laugh*).
  7. Hint "Izoh ixtiyoriy" [new] (*The note is optional*).
- **MainButton:** "Davom etish" [new] (*Continue*). It is disabled until a valid name is entered.
- **SecondaryButton:** none.
- **Errors** (inline, red `destructive_text`):
  - **[bot]** "Menga harflar bilan yozilgan ism kerak…" *I need a name written in letters…*
  - too many words, **[bot]** "Bu gapga oʻxshaydi…" *That looks like a sentence…* (more than 4 words)
  - over 40 characters
  - note over 600 characters
  - moderation: "Bu matnni qoʻshiqqa aylantira olmayman. Boshqacha yozib koʻring." [new] *I can't turn this text into a song. Try wording it differently.*
- **Variants:**
  - **Own lyrics:** this screen is replaced by MA-4b.

### MA-3 Style / genre, voice and song language
- **Goal:** choose the sound. This merges three bot steps into one scroll.
- **Inspired by:** the Canva AI Music mood-chip grid (https://mobbin.com/screens/8605bdea-0697-4240-8d15-1e413539da5d) and Suno advanced mode's vocal-gender toggle.
- **Layout:**
  1. Stepper "3 / 5".
  2. Section **[bot]** "Qoʻshiq qanday yangrasin?" (*What should it sound like?*). A 2-column chip grid of the 10 genres, each with a ▶ 8-second preview icon:
     - 🎤 Pop
     - 📻 Retro estrada
     - 🎧 Xip-xop
     - 🤘 Rok
     - 🎸 Akustik ballada
     - 🕺 Raqs / elektron
     - 🌟 Oʻzbek estradasi
     - 🪕 Oʻzbek xalq qoʻshigʻi
     - 🎻 Shashmaqom
     - 🎷 Jaz-launj
  3. Section **[bot]** "Kim kuylasin?" (*Whose voice should sing it?*). A 4-segment control: 👩 Ayol ovozi · 👨 Erkak ovozi · 👫 Duet · 🎲 Har qanday ovoz (*Female · Male · Duet · Any*).
  4. Section **[bot]** "{Dilnoza} uchun qoʻshiq qaysi tilda boʻlsin?" (*Which language should {name}'s song be in?*). A 4-segment control: Oʻzbekcha (lotin) · Ўзбекча (кирилл) · Русский · English. The default is the UI language.
- **MainButton:** "✍️ Soʻzlarni yozish" [new] (*Write the words*). It is enabled when genre and voice are picked.
- **States:**
  - Genre preview playing: the chip pulses with flame bars.
  - Editing from MA-4 (the draft is already complete): MainButton "Saqlash" (*Save*) returns to MA-4 **without rewriting the lyrics** when only genre or voice changed.

### MA-4 Lyrics preview / edit
- **Goal:** show the free half. The user can approve, rewrite or replace the lyrics.
- **Inspired by:** Suno Custom mode's lyrics box with a "Generate Lyrics" button and counter (https://mobbin.com/flows/4ab01237-a93f-46fa-b273-eb9ecf976d49), and ElevenLabs Music's section-labelled lyrics.
- **Writing state (MA-4a):**
  - a skeleton of 4 verse blocks with a shimmer;
  - copy **[bot]** "✍️ {Dilnoza} uchun soʻzlarni yozayapman… bu bir daqiqagacha oladi." *Writing the words for {name}… it takes up to a minute.*;
  - SecondaryButton "Bekor qilish" (*Cancel*).
- **Ready state, layout:**
  1. Stepper "4 / 5".
  2. Title, from the LLM, 22 pt bold.
  3. Lyrics shown in full with no 3000-character cut, scrollable. Verse cards are labelled "1-kuplet", "Naqorat"… [new] (*Verse 1, Chorus*). **The recipient's name is highlighted in flame** wherever it appears.
  4. Info strip **[bot]** "Aynan shu soʻzlar kuylanadi. Hali hech narsa yozib olinmadi." *These are the exact words that will be sung. Nothing is recorded yet.*
  5. Row of actions:
     - "✏️ Tahrirlash" [new] (*Edit*) makes the lyrics an editable textarea with a counter "1 240 / 5000";
     - **[bot]** "🔄 Boshqa matn yozilsin" (*Write different lyrics*), with the hint "Yana 4 ta urinish" [new] (*4 tries left*);
     - "📋 Nusxalash" (*Copy*).
- **MainButton:** **[bot]** "✅ Shu matn qolsin" (*Use these lyrics*).
- **States:**
  - **edited:** a toast **[bot]** "Qabul qilindi — soʻzlaringizni siz yozgandek kuylayman." *Got it — I will sing your words exactly as you wrote them.*
  - **write failed:** **[bot]** "❌ Bu safar soʻzlar chiqmadi. Hech narsa yoʻqolmadi…" (*The words did not come out this time. Nothing is lost…*) with "🔄 Qayta urinish" (*Try again*).
  - **cap reached:** **[bot]** "…allaqachon 5 ta matn yozdim…" (*I have already written 5 sets…*); the Regenerate button is disabled, and Edit and paste are still allowed.
  - **daily budget spent:** **[bot]** budget copy, including the reset time.
- **MA-4b (own lyrics):**
  - an empty textarea headed **[bot]** "✍️ Kuylanadigan soʻzlarni yuboring." (*Send the words to be sung.*);
  - helper **[bot]** "Kupletlar orasida boʻsh qator qoldiring… 20 tadan 5000 tagacha belgi. Qanday yozsangiz, shundayligicha kuylanadi — ism kerak boʻlsa, oʻzingiz yozing." *Leave a blank line between verses… 20 to 5000 characters. It is sung exactly as written — if a name is needed, type it yourself.*;
  - no Regenerate button. The flow continues to MA-3 and then MA-5.

### MA-5 Checkout — the summary, then Telegram's own Stars sheet
- **Goal:** pay in a way that complies with Telegram Bot Developer Terms §6.2. **The Mini App sells only in Telegram Stars.** There are **no Payme, Click or checkout.uz buttons inside the Mini App, and no "pay on our website" link.**
- **Inspired by:** Meta Quest "Confirm your purchase" (https://mobbin.com/screens/ce7e8049-b1ec-4ad5-8977-229c817015bf) and the DoorDash price-inside-CTA pattern.
- **MA-5a Summary (our screen):**
  1. Stepper "5 / 5".
  2. Order card, based on the bot's confirm summary **[bot]**:
     - "{Dilnoza} uchun qoʻshiq" (*{name}'s song*)
     - 🎂 Tugʻilgan kun · 🌟 Oʻzbek estradasi · 👩 Ayol ovozi · 🌐 Oʻzbekcha (lotin)
     - ✍️ the first line of the note, then "…"
     - "✎" edit links on each row.
  3. Headline **[bot]** "🔒 Soʻzlar sizniki. Pul yozib olishga toʻlanadi." *The words are yours. The recording is what costs.*
  4. Line item "Bitta qoʻshiq" (*One song*), aligned right: "⭐ 99". Under it, in hint colour, "≈ 15 000 soʻm" [new, owner to confirm whether to show the equivalent].
  5. Reassurance **[bot]** "Siz tanlamaguningizcha hech narsa yozilmaydi." *Nothing is recorded until you choose.* Then [new] "Toʻlovdan soʻng qoʻshiq darhol yozila boshlaydi." *After payment the song starts recording right away.*
  6. Small text [new]: "Yulduzlar Telegram ichida sotib olinadi. Toʻlov boʻyicha savollar: /paysupport" *Stars are bought inside Telegram. Payment questions: /paysupport*
- **MainButton:** "⭐ 99 — Yozib olinsin" [new, derived from **[bot]** "🎬 Yozib olinsin"] (*Record it*). It may use the flame colour on this screen only.
- **Credit variant** (balance ≥ 1):
  - the line item reads **[bot]** "Bu qoʻshiq sizdagilardan bittasini oladi. Hozir sizda: 1." *This song uses one of yours. You have: 1.*;
  - MainButton **[bot]** "🎬 Yozib olinsin". No invoice is shown.
- **MA-5b Telegram's native invoice sheet.** Draw it as Telegram renders it; **we do not control its copy**, and the client localises it:
  - a bottom sheet over a dimmed app;
  - the bot avatar (magenta disc mark) and the bot name "Bayram";
  - the invoice title, which we set in `createInvoiceLink`: "{Dilnoza} uchun qoʻshiq" (32 characters max);
  - the description, which we set: "Shaxsiy qoʻshiq: ismi bilan, siz tasdiqlagan soʻzlar bilan." *A personal song with their name, on the words you approved.*;
  - the Star balance row ("Balance ⭐ 12", plus "Buy Stars" if short, which opens Telegram's Star top-up);
  - a full-width button "Confirm and Pay ⭐ 99", drawn by Telegram.
- **MA-5c Outcomes** (from the `openInvoice` callback):
  - `paid`: go to MA-6 immediately.
  - `cancelled`: a toast [new] "Toʻlov bekor qilindi — hech narsa yechilmadi." *Payment cancelled — nothing was charged.* The user stays on MA-5a.
  - `failed`: **[bot]** `checkout.failed` "…sizdan hech narsa yechilmadi" (*…nothing was taken from you*), with a retry button.
  - `pending`: a spinner reading "Toʻlov tekshirilmoqda…" [new] (*Checking the payment…*), polling `/payments/{ref}`.
- **Rail switched off by the owner:** **[bot]** "Hozir toʻlovni qabul qila olmayman…" (*I cannot take a payment right now…*). The MainButton is hidden.
- **Do not draw:** a list of Payme or Click rails in the Mini App. If the owner later decides to accept the D11 risk, that is a separate alternative frame, labelled "NOT RECOMMENDED — §6.2". It would show the rails as rows that open `openLink`.

### MA-6 Generating / progress
- **Goal:** turn a wait of several minutes into anticipation. The user may leave the app.
- **Inspired by:** Character AI "Imagine" ("feel free to navigate away"; https://mobbin.com/screens/38ee1417-01b2-4834-8d57-630df7cdbedd) and Canva Magic Media (the prompt quoted back).
- **Layout:**
  1. A large animated level-meter: the three rounded bars rise with `progress_ratio`, the flame lights at 100%, and the % appears below in 34 pt.
  2. Quote-back card: "🎂 Dilnoza uchun · 🌟 Oʻzbek estradasi · 👩" (*For Dilnoza*).
  3. The stage headline from SSE `ProgressEvent`, all **[bot]**:
     - "🔎 Maʼlumotlarni tekshirayapman…" (*Checking the details…*)
     - "🔐 Buyurtmani tasdiqlayapman…" (*Confirming the order…*)
     - "🛡️ Matnni koʻrib chiqayapman…" (*Reviewing the text…*)
     - "🎼 Qoʻshiqni bastalayapman…" (*Composing the song…*)
     - "🔍 Ism qanday kuylanganini tinglayapman…" (*Listening to how the name was sung…*)
     - "🎚️ Telefonda yaxshi eshitilishi uchun ovozni sozlayapman…" (*Tuning the sound so it plays well on a phone…*)
     - "✅ Tayyor — hozir yuboraman." (*Ready — sending it now.*)

     The headline never moves backwards. On a retry it adds "(2-urinish)" (*(2nd try)*).
  4. Reassurance **[bot]** "Telegramni yopsangiz ham boʻladi — tayyor boʻlgach shu yerga keladi." *You can close Telegram — it will arrive here when ready.*
  5. A card while waiting [new]: "Instagram'da @bayram… — boshqalar nima yasaganini koʻring" (*see what others made*). The handle is to be confirmed.
- **MainButton:** hidden. **SecondaryButton:** "🏠 Bosh sahifa" (*Home*).
- **States:**
  - **failure:** **[bot]** "❌ Bu qoʻshiq yigʻilmadi. Hech narsa yoʻqolmadi." (*This song did not come together. Nothing is lost.*) with "↩️ Qaytadan boshlash" (*Start over*) and "Yordam" (*Help*).
  - **timeout:** **[bot]** "❌ Bu juda uzoq davom etdi…" (*This took too long…*)
  - **completion while the app is closed:** the bot DM arrives as today, and the library shows the song as Tayyor (*Ready*).

### MA-7 Song result player and sharing
- **Goal:** the payoff. The user plays it, and the recipient and others get to hear it.
- **Inspired by:**
  - the Suno full-screen song with large scrolling lyrics;
  - ElevenLabs iOS player actions (https://mobbin.com/screens/af934aae-0c25-4b0c-93d9-489128181345);
  - Suno's "Share Song" sheet (https://mobbin.com/screens/1c7a9051-bfb9-45cd-a5ea-3764602ee9a3);
  - the Spotify story card (https://mobbin.com/screens/e19419ab-cd4b-4868-ad43-04f75342bc0b).
- **Layout:**
  1. The cover at 280 pt, centred, on a soft flame-to-`bg` gradient.
  2. Title 22 pt; subline **[bot]** "{Dilnoza} uchun yozildi va kuylandi. Ovozni yoqing." *Written and sung for {name}. Sound on.*
  3. Player: a 64 pt flame play button, a scrubber, "0:00 / 1:32".
  4. Lyrics below, with the name highlighted. A "Soʻzlar" toggle (*Lyrics*) collapses them.
  5. Action row of 4 round icons with labels [new]:
     - "📤 Yuborish" (*Send*): `shareMessage` with a prepared inline message containing the audio and a "🎂 Siz ham yarating" button;
     - "📸 Hikoya" (*Story*): `shareToStory` with the 1080×1920 card, caption "Har kimning oʻz bayrami bor. @bayram_uzbot" (under 200 characters);
     - "⬇️ Yuklab olish" (*Download*): `downloadFile`, file "Dilnoza-uchun.mp3";
     - "🔗 Havola" (*Link*): opens the share-page sheet (below).
  6. Card "Chatga ham yubordim ✓" [new] (*I also sent it to the chat ✓*), confirming the bot DM'd the lyric card and the audio.
  7. Rows, all **[bot]**:
     - "✏️ Oʻzgartirish" (*Edit song*) → MA-9;
     - "⚠️ Nimadir notoʻgʻri" (*Something is wrong*) → support reasons: 👤 Ism notoʻgʻri yozilgan (*Name spelled wrong*) · 👎 Qoʻshiq yoqmadi (*Didn't like the song*) · ❓ Qoʻshiqni olmadim (*Didn't get the song*) · 💬 Boshqa (*Other*).
- **MainButton:** **[bot]** "🎂 Yana bittasi" (*Make another*).
- **Share-page sheet:**
  - toggle "Ochiq havola yaratish" [new] (*Create a public link*), **off by default**;
  - checkbox "Soʻzlarni ham koʻrsatish" (*Show the lyrics too*), off by default;
  - optional field "Kimdan: …" (*From: …*);
  - note "Havolada ism koʻrinmaydi. Istalgan vaqt oʻchirishingiz mumkin." *The name won't appear in the link preview. You can turn it off any time.*;
  - once on: the URL `bayrambot.uz/g/k7Qp2xVa9L`, "Nusxalash" (*Copy*), and "Oʻchirish" (*Turn off*) in red.
- **States:** loading audio (a skeleton player); the share link revoked.

### MA-8 My songs (library)
- **Goal:** one place for every song: ready, in the studio, and awaiting payment.
- **Inspired by:** the Suno iOS library with locked rows and an "Unlock" pill (https://mobbin.com/screens/3ab0b1ed-c25c-458a-bf83-d71c6dd712a2) and talabat order status pills with contextual CTAs (https://mobbin.com/screens/dc389c20-f77b-4bb3-9dd8-ae52517fe5b2).
- **Layout:**
  1. Title "Qoʻshiqlarim" [new] (*My songs*). Balance chip **[bot]** "🎫 Qolgan qoʻshiqlar: 0" (*Songs left: 0*).
  2. Segmented control: "Hammasi · Tayyor · Jarayonda" (*All · Ready · In progress*).
  3. List rows, 72 pt each:
     - a cover thumbnail with the duration;
     - title, then the "Dilnoza · 🎂 · 🌟" line;
     - date;
     - a status pill and a contextual CTA:
       - **Tayyor** (*Ready*, flame outline): ▶;
       - **Studiyada 60%** (*In the studio 60%*): opens MA-6;
       - **Toʻlov kutilmoqda** (*Awaiting payment*, grey): a lock icon and the pill "Toʻlash ⭐ 99" (*Pay*). This is a draft whose lyrics are approved but not paid;
       - **Qoralama** (*Draft*): "Davom etish" (*Continue*).
  4. A mini-player docked above the bottom bar when something is playing.
- **MainButton:** "🎵 Yangi qoʻshiq" (*New song*).
- **States:**
  - **empty:** illustration of three unlit candles; "Hali qoʻshiq yoʻq. Birinchisini kimga atamoqchisiz?" (*No songs yet. Who will the first one be for?*);
  - **ready toast** at the top: "🎉 Dilnoza uchun qoʻshiq tayyor — tinglang" (*Dilnoza's song is ready — listen*).

### MA-9 Song edit request
- **Goal:** change one aspect of a delivered song. **This is a new paid render**, and the screen must say so up front.
- **Inspired by:** the Suno "Remix" chip on song detail (https://mobbin.com/screens/82d29bf2-f697-4537-8ddf-181199e892c7).
- **Layout:**
  1. Title **[bot]** "Nimani oʻzgartirmoqchisiz?" (*What would you like to change?*)
  2. Five option cards, each with a one-line hint [new]:
     - 📝 Matn (*Lyrics*): "Soʻzlarni tahrirlang" (*Edit the words*);
     - 🎵 Musiqa (*Music*): "Boshqa uslub" (*A different style*);
     - 👤 Ism (*Name*): "Ism yozilishini tuzating" (*Fix how the name is spelled*);
     - 🎤 Ovoz (*Voice*): "Boshqa ovoz" (*A different voice*);
     - 🔄 Hammasini qayta yaratish (*Remake everything*): "Yangi soʻzlar bilan" (*With new words*).
  3. Price note [new]: "Har bir oʻzgarish — yangi yozuv: ⭐ 99 (≈15 000 soʻm). Eski qoʻshiq oʻchmaydi." *Each change is a new recording. The old song stays.*
- **Behaviour:**
  - Each card jumps into the relevant wizard screen (MA-4 / MA-3 / MA-2), prefilled, then goes to MA-5.
  - The "✅ Matn maʼqul" (*Lyrics are fine*) action must lead to MA-5; it must not copy the bot's state bug.
- **MainButton:** hidden until an option is picked, then "Davom etish" (*Continue*).
- **Tester-only variant**, behind the allowlist flag: "🔁 Qoʻshiqni oʻzgartirish (test)" (*Change a song (test)*):
  1. line list showing old → new (<s>eski</s> → **yangi**, *old → new*);
  2. "Oʻzgargan satrlar: N" (*Changed lines: N*);
  3. "🔎 Vaqtlarni topish" (*Find the timings*);
  4. the plan "Qayta kuylanadigan joylar: N", with mm:ss–mm:ss ranges (*Places to re-sing*);
  5. "▶️ Boshlash" (*Start*).

  Free. Draw it as a secondary frame.

---

## B. Web

**Rules for every web screen**
- One SPA served from `app.bayrambot.uz`. Public share pages are rendered on the server at `bayrambot.uz/g/<code>`.
- The header is the level-meter mark plus "Bayram" set in type (not the wordmark SVG), a language switcher "UZ · ЎЗ · RU · EN", and "Qoʻshiqlarim" (*My songs*), shown once signed in.
- The primary CTA uses the flame colour with white text, radius 14 and 56 px height.
- Inside the Instagram in-app browser a slim banner appears [new]: "Toʻlov ochilmasa — ⋯ → «Brauzerda ochish»" *If payment doesn't open — ⋯ → "Open in browser".*

### W-1 Desktop landing (1440)
- **Goal:** turn Instagram and search visitors into started drafts within one screen.
- **Inspired by:** the ElevenLabs Music hero carousel (https://mobbin.com/sites/sections/32c24a2a-bfc5-4c0a-8aac-8949f0c641fa), the try-it widget (https://mobbin.com/sites/sections/04e62df6-a6b5-4f50-9234-cc011ecc8cf4), use-case tabs (cd4ee36b…), the SEO chip grid (16097049…), and the Leonardo and FLORA numbered how-it-works cards.
- **Layout:**
  1. **Hero, split 6/6:**
     - Left:
       - eyebrow "Har kimning oʻz bayrami bor." (*Everyone has their own celebration.*);
       - H1 **[bot, start_welcome]** "Siz yaxshi koʻrgan odam hali birorta qoʻshiqda oʻz ismini eshitmagan." *Someone you love has never heard their own name in a song.*;
       - sub **[bot, about]** "Toʻqson soniya, faqat unga atab yozilgan qoʻshiq. Ismi onasi chaqirgandek kuylanadi." *Ninety seconds, written for them alone. The name sung the way their mother calls it.*
     - Right: the **try-it widget** card. "Qoʻshiq kim uchun?" with a name input; an occasion select (🎂 Tugʻilgan kun ▾); the button "Soʻzlarini koʻrish →" [new] (*See the lyrics*), which opens W-2 at step 3 with the fields filled. Under the button: "Soʻzlarni koʻrish uchun toʻlov kerak emas." [new] *No payment needed to see the lyrics.*
  2. **Sample carousel:** 5 tilted covers, each with ▶ and a caption such as "Onam uchun · Shashmaqom" (*For my mum · Shashmaqom*). These must be real Bayram samples with consent; no invented testimonials.
  3. **How it works:** 3 numbered cards [new]:
     - "1. Sababni tanlang" (*Pick the occasion*);
     - "2. Ism va bir-ikki ogʻiz gap" (*The name and a few words about them*);
     - "3. Soʻzlarni oʻqing, keyin yozib olamiz" (*Read the words, then we record*).

     No timing claims.
  4. **Occasion tabs:** a left list (Tugʻilgan kun, Toʻy, Yubiley, Sevgi izhori, Bolalar uchun, Bayram) switching a centre card with the occasion copy and a sample player.
  5. **Genres strip:** the 10 genre chips. The brand line under them **[bot]** "Pop, bobo uchun esa shashmaqom." *Pop — and shashmaqom for grandpa.*
  6. **Price block:** one card, "Bitta qoʻshiq — 15 000 soʻm" (*One song — 15 000 soʻm*), with the honesty line **[bot]** "Yozib olishdan oldin har bir soʻzni oʻzingiz oʻqiysiz. Pul soʻzlarga emas, yozib olishga toʻlanadi." *You read every word before anything is recorded. You pay for the recording, not the words.* Under it, a row of payment logos: Payme · Click · Uzcard · Humo (Click via checkout.uz).
  7. **"Telegram'da ham bor" band** (*Also on Telegram*): "@bayram_uzbot" with a QR code and "Telegramda ochish" (*Open in Telegram*). This links to the bot from the web, which is fine; the reverse direction is the risky one.
  8. **Footer:** SEO occasion links, Maxfiylik (*Privacy*), Yordam (*Help*), Shartlar (*Terms*), and the language switcher.
- **States:** a sample playing (the carousel item lifts and the flame bars animate); the try-it widget's name error, inline.

### W-2 Mobile web create flow (condensed, 390)
- **Goal:** the whole create flow in 4 steps, reachable without Telegram.
- **Inspired by:** the Uber Eats gift customise flow (https://mobbin.com/flows/bd814f4d-8420-4602-b8cd-236e2aa32e2d), with a sticky price footer as in Fresha (https://mobbin.com/screens/00e2ac90-58dc-43e5-b446-3a3c5821ac03).
- **Steps** (URL `/yangi?step=n`; the browser Back works). A sticky bottom bar holds the CTA, standing in for the MainButton.
  1. **Sabab** (*Occasion*):
     - the MA-1 grid;
     - "✍️ Oʻz matnim" and "✨ Boshqa sabab";
     - CTA "Davom etish" (*Continue*).
  2. **Kim uchun** (*Who it's for*):
     - MA-2's fields;
     - CTA "Davom etish".
  3. **Ovoz va uslub** (*Voice and style*):
     - MA-3's three sections;
     - an invisible Turnstile check;
     - CTA "✍️ Soʻzlarni yozish" (*Write the words*).
  4. **Soʻzlar** (*Lyrics*):
     - the MA-4 preview and edit;
     - the sticky footer shows "Bitta qoʻshiq · 15 000 soʻm" (*One song*) on the left and the CTA **[bot]** "✅ Shu matn qolsin" (*Use these lyrics*) on the right, which leads to W-4;
     - writes-left counter "Yana 4 ta urinish" (*4 tries left*).
- **The progress and result screens are web versions of MA-6 and MA-7:**
  - progress at `/o/<ref>`, with the same level-meter and **[bot]** headlines, and "Sahifani yopsangiz ham boʻladi — qoʻshiq «Qoʻshiqlarim»da va Telegramda kutadi." [new] *You can close this page — the song waits in "My songs" and in Telegram.*;
  - result actions: "⬇️ MP3 yuklab olish" (*Download MP3*), "🔗 Havolani ulashish" (*Share the link*, Web Share API; WhatsApp and Telegram fallbacks), "📸 Hikoya uchun rasm" (*Image for your story*, a 9:16 PNG download), and "Telegramda olish" (*Get it in Telegram*, claim link).
- **States:**
  - guest without login through step 4;
  - lyric-budget errors as in MA-4;
  - "Hozir juda koʻp soʻrov" [new] (*Too many requests right now*) when rate-limited.

### W-3 Public song page — `bayrambot.uz/g/<code>` (the brief's `/s/<slug>`)
- **Goal:** the recipient and their circle listen; strangers convert.
- **Inspired by:** the GiftYourSong and Songful reveal pages (from the competitor report) and the Snapchat "Share Song" card (https://mobbin.com/screens/f6232f78-b49c-4e68-bab4-22ba6be4f7f5).
- **Layout** (mobile first; on desktop, a centred 560 px column):
  1. The header shows only the small mark.
  2. A large cover card with a soft animated flame gradient.
  3. Eyebrow [new] "Siz uchun maxsus qoʻshiq" (*A song made just for you*). The page never prints the recipient's name in text. The name is heard only in the audio, and in the lyrics if the buyer allowed them.
  4. Optional line "Kimdan: Aziz" (*From: Aziz*), only if the buyer typed it.
  5. A big flame ▶ play button (72 px), a scrubber and the time. Audio `preload="none"`.
  6. Lyrics, only if allowed, collapsed behind "Soʻzlarni koʻrish" (*See the lyrics*).
  7. Primary CTA [new] "🎂 Siz ham kimgadir yarating" (*Make one for someone too*) → W-2 with `?ref=<code>`. Inside Telegram's in-app browser it is "Telegramda yaratish" (*Create in Telegram*) → `t.me/bayram_uzbot?startapp=ref_<code>`.
  8. Secondary, small: "Bayram haqida" (*About Bayram*) → W-1.
  9. Footer: "Bu sahifani faqat havola egalari koʻradi." [new] *Only people with the link can see this page.*
- **OG / link-preview card** (draw it as a separate frame, 1200×630):
  - the cover plus the mark;
  - `og:title` "Siz uchun maxsus qoʻshiq — Bayram";
  - `og:description` **[bot, tagline]** "Har kimning oʻz bayrami bor.";
  - **no name, anywhere.**
- **States:**
  - **revoked / expired / refunded:** a 404 page, "Bu havola endi ishlamaydi." (*This link no longer works.*) and the CTA "Oʻzingiz yarating" (*Make your own*);
  - **audio loading:** a skeleton.

### W-4 Web checkout and login
- **Goal:** pay 15 000 soʻm through an Uzbek rail with as little friction as possible, and attach the order to a Telegram identity.
- **Inspired by:** the Contra split web checkout (https://mobbin.com/screens/18342e99-319a-4dd1-9172-7dd9ada45244), IKEA payment-method rows (https://mobbin.com/screens/225477de-68e1-4dd8-9227-5d01937bf79b), and the ExpressVPN trust strip (https://mobbin.com/screens/10754f90-7a1a-4dbb-ba77-df27306becf5).
- **Step W-4a, sign in** (M1; skipped if already signed in):
  - a sheet "Qoʻshiqni qayerga yuboraylik?" [new] (*Where should we send the song?*);
  - button "✈️ Telegram orqali kirish" [new] (*Sign in with Telegram*, OIDC);
  - hint "Qoʻshiq Telegramga ham keladi va «Qoʻshiqlarim»da saqlanadi." *The song also arrives in Telegram and is saved in "My songs".*;
  - **M3 variant:** a "Telegramsiz davom etish" link (*Continue without Telegram*) for guest checkout.
- **Step W-4b, pay.** Mobile is a single column; desktop splits 7/5.
  - Left / top, the order summary card:
    - "{Dilnoza} uchun qoʻshiq" (*{name}'s song*);
    - 🎂 · 🌟 · 👩 · 🌐;
    - title of the lyrics with a "Soʻzlar ›" link (*Lyrics*);
    - edit links.
  - Headline **[bot]** "🔒 Soʻzlar sizniki. Pul yozib olishga toʻlanadi." *The words are yours. The recording is what costs.*
  - Total "Jami: 15 000 soʻm" (*Total*).
  - **Payment rows** (radio list with logos). Only rails that are both configured and switched on are drawn:
    - "📲 Payme orqali" (*Pay via Payme*), direct;
    - "💸 Click / Payme", via checkout.uz. Selecting it expands method tiles 2 per row: Click · Payme · Uzcard / Humo · Plum · Paylov · Xazna · OSON, plus "🌐 Barcha toʻlov usullari" (*All payment methods*);
    - Rahmat (card), if enabled, behind the generic "💳 Karta bilan" (*By card*).
  - Sticky CTA **[bot]** "💳 15 000 soʻm — 1 qoʻshiq" (*15 000 soʻm — 1 song*). Pressing it redirects to the hosted https page.
  - Reassurance **[bot]** "Toʻlov oʻtmaguncha hech narsa yozib olinmaydi." *Nothing is recorded until the payment goes through.*
  - Trust strip [new]: "🔒 Toʻlov Payme / Click sahifasida" (*Payment happens on the Payme / Click page*) · "Muammo boʻlsa — Yordam" (*If something goes wrong — Help*).
  - Link lifetime **[bot, adapted]**: "Havola 12 soat amal qiladi" (*The link is valid for 12 hours*) for Payme, "1 soat" (*1 hour*) for checkout.uz.
- **Step W-4c, return page** `/o/<ref>?paid=1`:
  - it polls `/payments/{ref}` and never trusts the query string;
  - **open:** "Toʻlov tekshirilmoqda…" (*Checking the payment…*) with a spinner and "Toʻlov sahifasiga qaytish" (*Back to the payment page*);
  - **paid:** **[bot]** "✅ Toʻlovingiz oʻtdi. Qoʻshigʻingizni hozir yozishni boshlayapman." (*Your payment landed. I'm starting your song now.*), then it hands off to the progress view;
  - **expired:** "Havola muddati tugadi — yangisini oching" (*The link has expired — open a new one*);
  - **failed:** **[bot]** "…sizdan hech narsa yechilmadi" (*…nothing was taken from you*);
  - **all rails off:** **[bot]** "Hozir toʻlovni qabul qila olmayman…" (*I cannot take a payment right now…*).
- **Desktop:** the right column keeps a live lyric card preview with the play button disabled and "Toʻlovdan soʻng eshitasiz" [new] (*You'll hear it after payment*).

---

## Frame checklist for the designer

| ID | Frames |
|---|---|
| MA-1 | first run (language card), returning, render-in-flight banner, dark |
| MA-2 | empty, filled, name error |
| MA-3 | default, preview playing, editing-return |
| MA-4 | writing skeleton, ready, editing, failed, cap reached, own-lyrics |
| MA-5 | summary (Stars), credit variant, **Telegram native invoice sheet**, cancelled toast, rail-off |
| MA-6 | 15%, 70%, failed |
| MA-7 | playing, share-page sheet (off/on), shareToStory card 1080×1920 |
| MA-8 | list mixed states, empty, ready toast |
| MA-9 | options, price note, tester variant |
| W-1 | full desktop page, sample playing |
| W-2 | steps 1–4, progress, result |
| W-3 | page, OG card 1200×630, 404 |
| W-4 | sign-in sheet, pay (mobile + desktop), checkout.uz expanded, return states |
