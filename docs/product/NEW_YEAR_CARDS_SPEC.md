# New Year 2027 cards — implementation spec

> **Status:** specification, 2026-12-07, revised the same day after two reviews (see the Review
> log at the end). Nothing in it is built yet. Branch `feat/web-app` (worktree `hbd-bot-web`,
> the branch production rc8 runs). Head migration is `0045`.
>
> **How to use it.** A CORE team builds §2–§3 first. When CORE reports done (all §7.1 gates
> green), three teams work in parallel: BOT (§4), WEBAPI (§5) and WEBAPP (§6). §8 names who owns
> each file, so no two teams edit the same file. Cite this document by section from code
> (`NEW_YEAR_CARDS_SPEC §2.6`), never by path.
>
> Line numbers are from `56e4ade`. They will drift, so use the symbol name next to each one.

---

## §1 Scope and binding decisions

The owner settled these. They are not open for reinterpretation:

1. **A standalone New Year card module on `feat/web-app`.** `feat/postcards` (worktree
   `hbd-bot-postcards`) is **not merged**. Copying specific files from it is allowed: the 15
   vendored OFL fonts with `FONTS.json`, the `fonts.py` helper, and the carousel *pattern* in
   `src/bayram/bot/postcard_screens.py` on that branch.
2. **Bot:** a **new main-menu button** opens a **carousel**. It shows one animated preview at a
   time, with previous, next and pick.
   **Website and Mini App:** a **new section** that renders **all** cards as a gallery.
3. **After picking a card,** the user types the recipient's name and can optionally add a sender
   signature. The server renders a **personalised animated card**: an MP4 at 1080×1350 and a still
   JPG, with a GIF as an option. Our code draws the name. Delivery:
   - Bot: `sendAnimation` plus the still.
   - Web and Mini App: play, download and share.
4. **Price:** **free**, with a **daily per-user cap**, behind a **config switch** so a price can
   be turned on later. No payment code is written now, only the switch point (§2.10).
5. **Styles:** 26 of the 29 prototypes. **Excluded: `s12_living_photo`, `s22_mascot`,
   `s26_burst`.**
6. **Code always draws the text, never an AI model.** Uzbek Latin must be correct (U+02BB in
   oʻ gʻ) and so must Uzbek Cyrillic (ў қ ғ ҳ).

Process constraints for every team: **do not commit, push or deploy.** Run Python tests with
`-m "not integration"` only, and never run two pytest suites at once (a killed run corrupts
`hbd_test`).

**Production-safety principle for this feature.** Cards are a seasonal extra running on the same
2-vCPU host, the same worker and the same database as the paid song product. Every failure mode
in this spec resolves to **"cards go dark, songs keep running"**: no card setting, probe or
dependency may stop the bot, worker or webapi from booting (§2.6, §2.7), card jobs may not hold
song worker slots while they wait (§2.8), and a render child can never outlive its job (§2.4).

**Out of scope (v1):**
- A payment flow.
- User photos (s12 was dropped for this reason).
- Per-locale preview renders (§9 Q2).
- SSE progress (polling is enough for a render of about 30 s).
- Telegram `shareMessage` / prepared inline messages.
- 9:16 Story renders.
- ES/PT (`Language` has 4 members, `src/bayram/contracts.py:144`).
- **Anonymous website renders.** Everyone can browse the gallery; rendering needs a Telegram
  identity (the Mini App bearer, or a website session signed in with Telegram). See §5.4 and
  §9 Q3.

---

## §2 Core module (CORE team)

### §2.1 Package layout

The package is `src/bayram/cards/`. It is a new name, so it cannot collide with
`bayram.postcards` if that branch is ever merged.

```
src/bayram/cards/
  __init__.py        # EMPTY of imports. The webapi imports submodules; PIL must not load (§5.8)
  catalogue.py       # pure data: StyleId, CardStyle, CATALOGUE, versions               (light)
  copy.py            # pure data: greeting text per locale and per-style extras (§2.3)  (light)
  text.py            # recipient and sender validation plus the moderation hook (§2.5)   (light)
  ports.py           # CardRow, DeliveredIds, NewYearCardRepo, CardQueue, CardBudgetStore,
                     #   BudgetVerdict: the cross-team interfaces (§2.11)               (light)
  policy.py          # leaf: NewYearCardPolicy, resolve_*, charge_for                    (light)
  wire.py            # leaf: job name, job payload <-> dict, owner-key helpers           (light)
  service.py         # request_card(): the ONE entry point used by bot and web (§2.8)    (light)
  queue.py           # ArqCardQueue: enqueue port over an ArqRedis                       (light)
  fonts.py           # copied from feat/postcards src/bayram/postcards/fonts.py      (PIL)
  engine.py          # ny.py helpers: text_mask/fit/paint/gold/chrome/shadow/glow/
                     #   scrim/put/reveal/sweep/kenburns, Snow/Dust/Glints/Fireworks (PIL+numpy)
  recipes.py         # 26 recipe functions, one per style                            (PIL+numpy)
  render.py          # `python -m bayram.cards.render --spec F --out D` child entry  (PIL+numpy)
  previews.py        # `python -m bayram.cards.previews` CLI (§2.7)                  (PIL+numpy)
  assets/
    bg/*.jpg  bg/BACKGROUNDS.json  bg/PROMPTS.tsv
    fonts/**  (15 OFL faces + licences + FONTS.json, byte-identical copy)
    previews/{id}-v{PREVIEW_VERSION}.mp4|.jpg   previews/PREVIEWS.json
    denylist.txt
```

**Import rule for "light" modules.** They must not import PIL, numpy, aiogram, sqlalchemy or
`bayram.db`. Allowed: the stdlib, `arq` (in `queue.py` only), `bayram.contracts` (for
`Result`/`Ok`/`Err` and `Language`, `contracts.py:792`), `bayram.errors`, `bayram.names.*` and
`bayram.lyric_budget` (for `day_index_for`/`day_resets_at`). The share preparer is the precedent
for `arq` in a light module (`src/bayram/app/sharing/prepared.py:158`). The webapi
import-boundary test (`tests/test_webapi/test_import_boundary.py:18-28`) is the enforcement for
PIL and numpy; a new CORE test (§7.1 `test_import_rule.py`) enforces the rest by importing each
light module in a subprocess and checking `sys.modules`.

### §2.2 Style catalogue (`catalogue.py`)

```python
StyleId = NewType("StyleId", str)          # "s01" … "s29": three chars, fits callback data
STYLE_ID_PATTERN: Final = re.compile(r"^s[0-9]{2}$")   # the one format check, in code (§3.1)
PREVIEW_VERSION: Final[int] = 1            # bump => new preview filenames (immutable caching)
RENDERER_VERSION: Final[int] = 1           # bump on ANY visual change => cache keys change (§2.9). Becomes 2 with the Bayram CTA band on rendered cards (NEW_YEAR_NAME_VIDEO_SPEC §2.6: CardSpec.cta, compact band in the bottom 6 % margin; gallery previews stay unbranded)

@dataclass(frozen=True, slots=True)
class CardStyle:
    id: StyleId                # "s07"
    slug: str                  # "s07_gold_writeon" (= the prototype recipe name)
    order: int                 # carousel/gallery position, 1-based
    titles: Mapping[str, str]  # keys exactly "uz_latn","uz_cyrl","ru","en"
    faces: tuple[str, ...]     # font ids the recipe draws with (for the glyph-coverage test)
    backgrounds: tuple[str, ...]  # bg ids the recipe reads (§2.7); () for s16 and s29
    sample_name: str           # name drawn on the generic preview (uz_latn)

CATALOGUE: Final[tuple[CardStyle, ...]]    # 26 entries, sorted by order
def style(style_id: str) -> CardStyle | None
def neighbours(style_id: StyleId) -> tuple[StyleId, StyleId]   # (prev, next), wraps around
def preview_filename(style_id: StyleId, ext: Literal["mp4","jpg"]) -> str  # "s07-v1.mp4"
```

Titles are the single source for all three surfaces. The bot reads them straight from the
catalogue (not through `translate`), and the web API returns them (§5.2). That way no locale file
duplicates them.

| order | id | slug | uz_latn | uz_cyrl | ru | en | sample_name |
|---|---|---|---|---|---|---|---|
| 1 | s01 | s01_photo_card | Bayram dasturxoni | Байрам дастурхони | Праздничный стол | Festive table | Dilnoza |
| 2 | s02 | s02_cinematic_winter | Qishki oqshom | Қишки оқшом | Зимний вечер | Winter evening | Gʻayrat aka |
| 3 | s03 | s03_retro_tashkent | Retro Toshkent | Ретро Тошкент | Ретро Ташкент | Retro Tashkent | Nodira |
| 4 | s04 | s04_gold_fireworks | Oltin mushak | Олтин мушак | Золотой салют | Golden fireworks | Kamola |
| 5 | s05 | s05_black_gold | Qora va oltin | Қора ва олтин | Чёрное золото | Black and gold | Shahzoda |
| 6 | s06 | s06_rollover | Yil almashuvi | Йил алмашуви | Смена года | Year rollover | Bobur |
| 7 | s07 | s07_gold_writeon | Oltin yozuv | Олтин ёзув | Золотая надпись | Golden script | Dilnoza |
| 8 | s08 | s08_disco | Disko | Диско | Диско | Disco | Malika |
| 9 | s09 | s09_evergreen | Archa va mandarin | Арча ва мандарин | Хвоя и мандарины | Fir and tangerines | Hilola opa |
| 10 | s10 | s10_humour | 2027-yil rejalari | 2027 йил режалари | Планы на 2027 | Plans for 2027 | Jasur |
| 11 | s11 | s11_cheeky_illustration | 1-yanvar rejasi | 1-январ режаси | План на 1 января | January 1st plan | Sardor |
| 12 | s13 | s13_year_vs_year | 2026 / 2027 | 2026 / 2027 | 2026 / 2027 | 2026 / 2027 | Nilufar |
| 13 | s14 | s14_chrome_2027 | Ayozli 2027 | Аёзли 2027 | Морозный 2027 | Frosted 2027 | Oʻlmasoy |
| 14 | s15 | s15_editorial_goat | Echki yili | Эчки йили | Год Козы | Year of the Goat | Kamola |
| 15 | s16 | s16_kinetic_type | Harakatdagi yozuv | Ҳаракатдаги ёзув | Живой шрифт | Kinetic type | Otabek aka |
| 16 | s17 | s17_fire_goat | Olovli echki | Оловли эчки | Огненная Коза | Fire Goat | Gʻayrat aka |
| 17 | s18 | s18_cozy_window | Iliq deraza | Илиқ дераза | Уютное окно | Cozy window | Azizlarim |
| 18 | s19 | s19_frosty | Qirov | Қиров | Иней | Frost | Shahzoda |
| 19 | s20 | s20_tea_toast | Choy ustida tilak | Чой устида тилак | Тост за чаем | Tea toast | Bobur |
| 20 | s21 | s21_glass_ornament | Shisha oʻyinchoq | Шиша ўйинчоқ | Стеклянный шар | Glass ornament | Dilnoza |
| 21 | s23 | s23_handdrawn | Qoʻlda chizilgan | Қўлда чизилган | Нарисовано от руки | Hand-drawn | Ustozim |
| 22 | s24 | s24_stamp | Pochta markasi | Почта маркаси | Почтовая марка | Postage stamp | Otabek aka |
| 23 | s25 | s25_art_deco | Ar-deko | Ар-деко | Ар-деко | Art deco | Malika |
| 24 | s27 | s27_sparkler | Bengal olovi | Бенгал олови | Бенгальский огонь | Sparkler | Dilnoza |
| 25 | s28 | s28_snow_globe | Qorli shar | Қорли шар | Снежный шар | Snow globe | Kamola |
| 26 | s29 | s29_wrapped | 2027 sizniki | 2027 сизники | 2027 — ваш | 2027 is yours | Sardor |

The catalogue order is the order above. The owner may reorder by editing `order`; the tests pin
only the *set* of ids. `s12`, `s22` and `s26` must not appear anywhere: not in the catalogue,
recipes, assets or previews. A test pins this.

### §2.3 Greeting copy (`copy.py`)

The copy is pure data, keyed by card locale ∈ {`uz_latn`, `uz_cyrl`, `ru`, `en`}. **Names are
never inflected or gendered.** There is no `-ga`/`-ka` suffix and no «Дорогой/Дорогая». The name
always stands alone or in the vocative after a comma. In uz_latn every oʻ/gʻ is U+02BB (pinned by
a test that greps for `'`, U+2018 and U+2019).

Shared slots:

| slot | uz_latn | uz_cyrl | ru | en |
|---|---|---|---|---|
| `greeting` | Yangi yilingiz muborak! | Янги йилингиз муборак! | С Новым годом! | Happy New Year! |
| `greeting_to` | Yangi yilingiz muborak, {name}! | Янги йилингиз муборак, {name}! | С Новым годом, {name}! | Happy New Year, {name}! |
| `greeting_lines` (2-line hero) | Yangi yilingiz\nmuborak! | Янги йилингиз\nмуборак! | С Новым\nгодом! | Happy\nNew Year! |
| `signature` | — {sender} | — {sender} | — {sender} | — {sender} |

Spaced capitals (s05, s06, s07, s21, s14 name, s19 name) are drawn with `text_mask(...,
tracking=…)` on `str.upper()` of the slot. **Never insert literal spaces.** The prototype's
`"O ʻ L M A S O Y"` (s14) is a bug.

Per-style extras (`EXTRAS[style_id][locale][key]`). Any style not listed uses only the shared
slots.

| style | key | uz_latn | uz_cyrl | ru | en |
|---|---|---|---|---|---|
| s03 | `years` | 1977 → 2027 | 1977 → 2027 | 1977 → 2027 | 1977 → 2027 |
| s08 | `hero` | Yangi\nyil! | Янги\nйил! | Новый\nгод! | New\nYear! |
| s08 | `line` | {name}, 2027 — seniki! | {name}, 2027 — сеники! | {name}, 2027 — твой! | {name}, 2027 is yours! |
| s10 | `l1` | 2027-yilda barcha rejalaringiz\namalga oshsin. | 2027 йилда барча режаларингиз\nамалга ошсин. | Пусть в 2027 году сбудутся\nвсе ваши планы. | May all your plans\nfor 2027 come true. |
| s10 | `l2` | Hech boʻlmasa — yarmi. | Ҳеч бўлмаса — ярми. | Ну хотя бы половина. | Well, at least half. |
| s11 | `l1` | 1-YANVAR REJASI: | 1-ЯНВАР РЕЖАСИ: | ПЛАН НА 1 ЯНВАРЯ: | PLAN FOR JANUARY 1: |
| s11 | `l2` | plov, mandarin\nva uyqu. | палов, мандарин\nва уйқу. | плов, мандарины\nи сон. | plov, tangerines\nand sleep. |
| s13 | `old` / `new` | rejalar / natijalar | режалар / натижалар | планы / итоги | plans / results |
| s15 | `kicker` | ECHKI YILI | ЭЧКИ ЙИЛИ | ГОД КОЗЫ | YEAR OF THE GOAT |
| s16 | `words` | YANGI\|YILINGIZ\|MUBORAK! | ЯНГИ\|ЙИЛИНГИЗ\|МУБОРАК! | С\|НОВЫМ\|ГОДОМ! | HAPPY\|NEW\|YEAR! |
| s17 | `kicker` | 2027 · OLOVLI ECHKI YILI | 2027 · ОЛОВЛИ ЭЧКИ ЙИЛИ | 2027 · ГОД ОГНЕННОЙ КОЗЫ | 2027 · YEAR OF THE FIRE GOAT |
| s18 | `l1` | Xonadoningizga tinchlik,\nqalbingizga iliqlik. | Хонадонингизга тинчлик,\nқалбингизга илиқлик. | Мира вашему дому,\nтепла вашему сердцу. | Peace to your home,\nwarmth to your heart. |
| s20 | `hero` | Yangi yil uchun! | Янги йил учун! | За Новый год! | To the New Year! |
| s20 | `wish` | {name}, sizga sogʻlik, baraka\nva shirin choy suhbatlari! | {name}, сизга соғлиқ, барака\nва ширин чой суҳбатлари! | {name}, здоровья, достатка\nи тёплых чаепитий! | {name}, wishing you health, plenty\nand long talks over tea! |
| s29 | `head` | 2027 SIZNIKI | 2027 СИЗНИКИ | 2027 — ВАШ | 2027 IS YOURS |
| s29 | `in_head` / `out_head` | OLIB OʻTAMIZ / QOLDIRAMIZ | ОЛИБ ЎТАМИЗ / ҚОЛДИРАМИЗ | БЕРЁМ С СОБОЙ / ОСТАВЛЯЕМ | TAKING ALONG / LEAVING BEHIND |
| s29 | `ins` | oilaviy kechalar\|sport\|yangi shahar\|kitoblar | оилавий кечалар\|спорт\|янги шаҳар\|китоблар | семейные вечера\|спорт\|новый город\|книги | family evenings\|sport\|a new city\|books |
| s29 | `outs` | kechikishlar\|ortiqcha tashvish\|«ertaga»\|kechki ovqat 23:00 da | кечикишлар\|ортиқча ташвиш\|«эртага»\|кечки овқат 23:00 да | опоздания\|лишние тревоги\|«завтра»\|ужин в 23:00 | being late\|needless worry\|“tomorrow”\|dinner at 11 pm |

`|` separates list items. The uz_cyrl and ru copy was written for this spec and has **not been
checked by a native speaker** (§9 Q1).

**Where the name goes in each style.** This replaces every hard-coded name in ny.py:

- **Name inside `greeting_to`:** s10, s11, s13, s15, s18, s29.
- **Name in the style's own line:** s08 `line`, s20 `wish`.
- **Name as the hero (fitted big):** s27.
- **Name on its own line, every other style:**
  - s01: `2027 · {name}`
  - s03: a new name line under `years` (the prototype had no name)
  - s23: replaces "Sevimli ustozimga"
  - s24: replaces "Hurmatli Otabek akaga"
  - s14: tracked capitals

**Sender.** When present, the sender is drawn with `signature` at the recipe's declared
`sender_anchor` in its secondary face. When absent, nothing is drawn and the layout does not
shift.

### §2.4 Recipes and the renderer (`engine.py`, `recipes.py`, `render.py`)

Port ny.py (scratchpad `ny/ny.py`, 1041 lines) into a typed library (`mypy --strict`; `PIL.*` is
already `ignore_missing_imports`, see `pyproject.toml:180`).

```python
CANVAS: Final = (1080, 1350)         # every recipe draws at this size, always

@dataclass(frozen=True, slots=True)
class CardSpec:                      # what render.py reads from --spec (JSON)
    style_id: str
    locale: Literal["uz_latn","uz_cyrl","ru","en"]
    recipient: str                   # already validated by text.py (§2.5)
    sender: str | None
    gif: bool
    ffmpeg_binary: str               # settings.ffmpeg_binary; the child never relies on PATH

@dataclass(frozen=True, slots=True)
class Recipe:
    frame_count: int                 # animated frames
    hold_frames: int                 # repeats of the last frame (s01's "+ [last]*36")
    poster_index: int                # frame written as the still JPG
    frame: Callable[[int], Image.Image]   # i -> RGB frame at CANVAS; PURE in i (see determinism)

RECIPES: Final[Mapping[StyleId, Callable[[RecipeContext], Recipe]]]  # exactly the 26 ids

def layout(spec: CardSpec) -> LayoutReport
    # draws the poster frame only, no ffmpeg; returns the text boxes drawn (geometry test, §7.1)
def render(spec: CardSpec, out_dir: Path, *, crf: int, preset: str,
           out_size: tuple[int, int] | None = None) -> RenderedPaths
    # writes out_dir/card.mp4, out_dir/card.jpg, (out_dir/card.gif if spec.gif)
```

**Size.** Recipes always draw at 1080×1350; the prototype's coordinates are absolute (s27:
`fit(name, …, 860, 230)` at y=520), so there is no per-recipe scaling. When `out_size` is set
(previews: `(540, 675)`), ffmpeg downscales with `-vf scale=540:675:flags=lanczos` and the poster
is resized with `Image.resize(out_size, Image.LANCZOS)`.

Mandatory changes from the prototype:

1. **Stream frames.** Spawn ffmpeg with `-f rawvideo -pix_fmt rgb24 -s 1080x1350 -r 24 -i -` and
   write `frame(i).tobytes()` one frame at a time. Never keep a list of frames. The prototype
   peaked at 490–790 MB, and the host has about 830 MB free. **Target peak RSS: under 350 MB for
   the child, ffmpeg included** (measured on Linux, §7.1).
2. **Output:**
   - MP4: `-c:v libx264 -pix_fmt yuv420p -preset veryfast -crf 23 -threads 1 -movflags
     +faststart -an` (no audio, so Telegram shows it as an animation), 24 fps, at most 8 MB.
     `-threads 1` because the host has 2 vCPU shared with song ffmpeg and two event loops.
   - JPG: the poster frame, quality 90.
   - GIF (only when `spec.gif`): a second ffmpeg pass *from the MP4* at 540 px wide, 12 fps.
     **Capped at 8 MB.** A larger GIF is deleted and reported as absent; the card stays `done`
     with `gif_key = NULL`.
3. **Fit every user-supplied string.** Draw `recipient`, `sender` and slots containing `{name}`
   through `fit(text, face, max_w, max_size)`, never through a fixed-size `text_mask`. A
   24-character name must stay inside the safe area. This is pinned by a geometry test (§7.1).
4. **Backgrounds through `importlib.resources`.** Read with `resources.files("bayram.cards") /
   "assets/bg/…"` and `@lru_cache` the decoded image. Never read relative to the CWD: the worker
   and webapi units run from different working directories.
5. **Determinism.** Seed every RNG per `(style_id, frame_index)`. This fixes s27's single
   `Random(27)`, whose output depended on call order. The same spec must produce byte-identical
   JPGs.
6. **Fix the prototype bugs** (runtime map):
   - s20 builds `name` and never uses it.
   - s11 builds `Snow` and never draws it. Draw it or delete it.
   - s10 and s23 strip emoji. Remove the strip, because copy no longer contains emoji.
   - s14 hand-spaces its capitals.
   - s29 rewrites `‘`. Remove the rewrite, because copy is already correct.
   - s01 and s13 load two backgrounds. They use `bg(bg_id)` like the rest (§2.7 ids).
7. **No drawtext.** The host ffmpeg has no freetype. All text is Pillow (`LayoutEngine.BASIC`).

**The child process contract** (`python -m bayram.cards.render --spec <file.json> --out <dir>`):

- The spec travels in a **file**, never on argv, so no command line can carry the name.
- **First thing in `main()`:** `os.nice(10)` and `resource.setrlimit(RLIMIT_AS, (1 GiB, 1 GiB))`
  (Linux only; skipped where `resource.RLIMIT_AS` is unsupported). ffmpeg inherits both. 1 GiB of
  address space, not 350 MB: address space is not RSS, and numpy plus x264 reserve well above
  what they touch. The RSS target is enforced by the §7.1 gate, the rlimit is the backstop that
  turns a runaway into a failed card instead of an OOM kill of the worker.
- ffmpeg is spawned with `preexec_fn` setting `prctl(PR_SET_PDEATHSIG, SIGKILL)` through ctypes
  on Linux, so it dies with the child.
- **Exit 0 on success.** On any failure, `main()` catches `BaseException` and writes exactly one
  line `"<stage> <style_id> <ExceptionType>"` to stderr and exits 2. `sys.excepthook` is replaced
  with the same writer. **No traceback, no exception message, no repr**: a Pillow `ValueError`
  can contain the text it was drawing.
- The worker side of the contract (process group, kill on timeout or cancel) is §2.8.

**Scratch workspace.** The job writes under `var/workspace/newyear/<card_id>/`, which holds the
names in `spec.json`. A `finally` removes it, but a `kill -9`, an OOM kill or a hard restart skips
the `finally`, so the hourly retention pass **and** the worker's `startup` hook both remove
entries under `var/workspace/newyear/` whose mtime is older than 1 hour, via
`asyncio.to_thread(shutil.rmtree)` (§3.2). The existing workspace sweep is not involved: it only
considers UUID-named dirs directly under `var/workspace` (`workspace_sweep._list_candidates`,
`src/bayram/runtime/workspace_sweep.py:242`), and `newyear/` deliberately is not one.

### §2.5 Name validation and moderation (`text.py`)

```python
class NameRefusal(StrEnum):
    EMPTY="empty"; TOO_SHORT="too_short"; TOO_LONG="too_long"; TOO_MANY_WORDS="too_many_words"
    BAD_CHARS="bad_chars"; MIXED_SCRIPT="mixed_script"; LINK="link"; NOT_ALLOWED="not_allowed"

@dataclass(frozen=True, slots=True)
class CardName:
    text: str                 # normalised, exactly what is drawn
    script: Literal["latn","cyrl"]

def clean_name(raw: str, *, field: Literal["recipient","sender"]) -> CardName | NameRefusal
    # sync, no moderator: rules 1-5 below
def card_locale_for(ui_language: Language, name: CardName) -> str     # see below

class CardTextModerator(Protocol):
    async def allows(self, text: str) -> bool: ...
class DenylistModerator:
    def __init__(self, entries: Iterable[str] | None = None) -> None
        # reads assets/denylist.txt ONCE here (process start), never per call
```

Rules, applied in this order. **`clean_name` performs rules 1–5. `request_card` performs rule 6**
(it is async and holds the moderator):

1. **Normalise.** `bayram.names.marks.normalize_input` (`src/bayram/names/marks.py:121`)
   canonicalises every apostrophe to U+02BB/U+02BC. Then apply NFC, collapse whitespace and
   strip.
2. **Links and mentions.** Refuse with `LINK` if the text contains `@`, `#`, `/`, `:`, `www`, or
   a `.` followed by 2+ letters (`a.uz`).
3. **Allowed characters.** ASCII letters, U+02BB, U+02BC, Cyrillic U+0410–U+044F, Ёё, Ўў, Ққ,
   Ғғ, Ҳҳ, space, hyphen and period. Anything else is `BAD_CHARS`. This refuses digits (no phone
   numbers on a card) and emoji.
4. **Length.**
   - Recipient: 2–24 code points and at most 4 words.
   - Sender: 2–24 code points and at most 4 words.
5. **Script.** A word that mixes Latin and Cyrillic letters is refused with `MIXED_SCRIPT` (see
   `bayram.names.script.detect_script`, `src/bayram/names/script.py:76`).
6. **Moderation.** `await moderator.allows(text)`, otherwise `NOT_ALLOWED`. `DenylistModerator`
   matches **whole tokens**, not substrings: the text is casefolded, marks stripped, split on
   space/hyphen/period, and each token is compared against the list. It checks the text **and**
   `bayram.names.translit.cyrillic_to_latin(text)`, so a word cannot pass by being typed in the
   other script. `denylist.txt` ships with a seed list that the owner curates (§9 Q4). The hook is
   a Protocol so an LLM or vendor check can be added later without changing callers.

**Glyph safety.** The allowed character set is fixed, so it is checked **at test time**, not
per request. A test asserts that every face in every `CardStyle.faces` covers every allowed
character (`fonts.missing_characters`). That keeps `text.py` free of PIL so the webapi can import
it.

**Card locale** (`card_locale_for`). The default is the UI language, with one adjustment: uz_latn
with a Cyrillic name becomes uz_cyrl, and uz_cyrl with a Latin name becomes uz_latn. ru and en
keep their locale whatever the script. The web form may override the locale explicitly (§5.4).
The UI language is stored separately on the row (`ui_language`, §3.1), because bot captions and
failure copy are in the customer's UI language, not the card's.

### §2.6 Settings and the price switch (`config.py`, `policy.py`)

These go on `DomainSettings` next to `lyric_writes_per_day` (`src/bayram/config.py:424`), so
bot, worker and webapi read the same `BAYRAM_*` variables. **They must be mirrored by hand into
`/etc/bayram/webapi.env`**, which is the D19 failure mode (§9 R3). Each gets a `#:` comment
explaining its default, as house style requires. `tests/test_domain_settings.py`
(`_DOMAIN_FIELDS`, lines 30-90) pins the field set, so CORE updates it (§8).

| setting | type / default | meaning |
|---|---|---|
| `newyear_cards_enabled` | `bool = False` | Kill switch, **off by default**. It is turned on in env only after the host check (§9 R1). **When off, no always-visible entry point shows the cards** (revised 2026-12-09, owner: "hide it for now"; the rule and its tests are `NEW_YEAR_NAME_VIDEO_SPEC §2.13`): the 🎄 button is **not drawn** in the bot's main menu, and the website header link is not rendered (`/api/catalog` `features.newyearCards` is false); the Landing section and the Mini App home tile already hide on `enabled: false`. A customer who still has the old keyboard pinned and presses 🎄 gets `newyear.unavailable` **and** a freshly drawn menu without the button. The web API returns 503 `card_unavailable` — including `GET /api/newyear/previews/*` and `POST …/renders/{id}/send` (only an owner's status read of a finished card stays) — and the worker refuses queued jobs (§2.8) and, for a `done` card, records `delivery_error = "disabled"` instead of uploading it. |
| `newyear_cards_per_day` | `int = 5`, `ge=1, le=100` | Free renders per owner per UTC day (§2.10). |
| `newyear_card_price_credits` | `int = 0`, `ge=0` | **The price switch.** `0` means free. Any value above 0 makes `resolve_newyear_card_policy` log ERROR ("card pricing is not implemented — NEW_YEAR_CARDS_SPEC §2.10") and return `enabled=False`. **No validator refuses boot**: a typo in `bot.env` must darken cards, never stop songs. |
| `newyear_card_retention_days` | `int = 30`, `ge=1, le=365` | Rendered files and rows are purged after this many days (§3.2). |
| `newyear_card_gif` | `bool = False` | Also render a GIF. |
| `newyear_max_backlog` | `int = 4`, `ge=1, le=50` | Global admission control: when this many cards are `queued` or `rendering` across all owners, new requests are refused with `QUEUE_FULL` (§2.8). |

Worker-only settings go on `Settings` next to `ffmpeg_timeout_s` (`config.py:793`):

| setting | default | bounds |
|---|---|---|
| `newyear_render_timeout_s` | `150` | `ge=30, le=600` |
| `newyear_render_concurrency` | `1` | `ge=1, le=2` (two renders at ~350 MB is the most the host's ~830 MB free can carry) |
| `newyear_slot_wait_s` | `60` | `ge=5, le=300` |

The arq job timeout is **derived**, never hard-coded: `newyear_job_timeout_s(settings) =
newyear_slot_wait_s + newyear_render_timeout_s + 60` (default 270), a function in
`bayram.cards.policy` used by `jobs.py` and by the stuck-row reaper (§3.2). Because it is derived,
no validator is needed to keep the parts below the whole.

`policy.py` copies the shape of `src/bayram/lyric_budget.py` (`LyricBudgetPolicy` at 83,
`resolve_lyric_budget_policy` at 107, `day_index_for` at 124, `day_resets_at` at 135). It is a
leaf module, reads settings through `getattr`, and reuses `day_index_for` and `day_resets_at`
(UTC midnight, which is 05:00 in Tashkent). The store Protocol and verdict live in `ports.py`
(§2.11).

```python
@dataclass(frozen=True, slots=True)
class NewYearCardPolicy:
    enabled: bool; per_day: int; price_credits: int; retention_days: int; gif: bool
    max_backlog: int
    def __post_init__(self) -> None: ...   # ConfigError on per_day<1, price_credits<0
def resolve_newyear_card_policy(settings: object | None = None, *, host_ok: bool = True
                                ) -> NewYearCardPolicy
    # enabled = settings.newyear_cards_enabled and host_ok and price_credits == 0
    # logs ERROR (once per process) for each reason it forced enabled=False; never raises
def newyear_job_timeout_s(settings: object) -> int

class CardCharge(StrEnum): FREE = "free"; PRICED = "priced"
def charge_for(policy: NewYearCardPolicy) -> CardCharge    # THE switch point (§2.10)
```

### §2.7 Assets, previews and how they reach the host

- **Backgrounds.** Of the 26 styles, 22 draw one background, s01 and s13 draw two, and s16 and
  s29 draw a flat colour: **26 background files.** Files are named by the **prototype background
  id**, `assets/bg/{bg_id}.jpg`: `01_photo_paper`, `01_photo_pic`, `02_winter_street`,
  `03_retro_tashkent`, `04_fireworks_skyline`, `05_black_gold`, `06_navy_texture`,
  `07_gold_bokeh`, `08_disco_ball`, `09_evergreen`, `10_humour_snow`, `11_cheeky_illustration`,
  `13_split_spring`, `13_split_winter`, `14_frost_ornaments`, `15_goat_linocut`, `17_fire_goat`,
  `18_cozy_window`, `19_frosty_blue`, `20_tea_toast`, `21_glass_ornament`, `23_handdrawn`,
  `24_stamp`, `25_art_deco`, `27_sparkler_night`, `28_snow_globe`. Full-frame backgrounds are
  converted once with `ImageOps.fit` to **1080×1350 JPEG q90**. **`01_photo_pic` is the
  exception:** ny.py fits it to 760×820 inside the frame, so it is kept at its source size
  (1088×1360) as JPEG q90 and the recipe fits it exactly as the prototype did. About 6 MB in
  total, against 48 MB of PNG. `BACKGROUNDS.json` maps `bg_id -> {file, sha256, bytes,
  prompt_id}`. The matching rows of the scratchpad `prompts.tsv` are copied to
  `assets/bg/PROMPTS.tsv` as provenance. The conversion is a one-off scratchpad script that is
  not shipped. `12_living_photo`, `22_mascot` and `26_3d_burst` are not copied.
- **Fonts.** Copy `src/bayram/postcards/assets/fonts/**` from feat/postcards **byte-identical**:
  15 faces, OFL licence files and `FONTS.json` with its sha256 pins, about 12 MB. Copy `fonts.py`
  too, changing only its package path. Keep the licence files next to the faces.
- **Previews.** `python -m bayram.cards.previews [--style s07 …] [--check]` renders each style
  with its `sample_name`, locale `uz_latn` and no sender, through `render(...,
  out_size=(540, 675))`. Encoding is `-preset slow -crf 28`, at most **600 KB per MP4**, with a
  JPG poster at q82. Output goes to `assets/previews/{id}-v{PREVIEW_VERSION}.{mp4,jpg}`, and the
  CLI rewrites `PREVIEWS.json` (`{file, sha256, bytes}`). `--check` re-hashes and fails on drift,
  a missing file or the size budget (26 MP4s, at most 12 MB in total). The previews are
  **committed** and ship in the wheel (hatch `packages=["src/bayram"]`, `pyproject.toml:101`,
  already ships non-ignored package data). This is the **single copy** that both surfaces use:
  - the bot uploads them with `FSInputFile` and caches the returned `file_id` (§4.4);
  - the webapi serves them at `GET /api/newyear/previews/{file}` (§5.3).

  They are not duplicated into `webapp/public`.
- **Dependency: numpy.** ny.py uses numpy for gradients, chrome and particles (`np.gradient`,
  `np.linspace`, …), so a Pillow-only port is not attempted in v1. Add `numpy>=2.1,<3` to
  `pyproject.toml` dependencies and run `uv lock`. Only the render child imports numpy.
  **Release hazard:** `deploy/bayram-release` installs the wheel with `pip install
  --force-reinstall --no-deps` and then runs `pip check` (lines 911-937), *after* the migration
  beat. A wheel that needs numpy on a venv that lacks it fails `pip check` with the database
  already at `0046`. So the release that carries this feature has a **mandatory pre-release host
  step**, which CORE writes into `docs/deployment/04-release.md`:
  `/srv/bayram/.venv/bin/pip install 'numpy>=2.1,<3' && /srv/bayram/.venv/bin/pip check`, run
  and verified **before** `bayram-release`.
- **Host prerequisite: libx264.** `src/bayram/runtime/startup.py` gains
  `probe_libx264(ffmpeg_binary: str) -> bool` (runs `ffmpeg -hide_banner -encoders` once, looks
  for `libx264`). It **never raises**: a failed probe logs ERROR and returns `False`. It is **not**
  called from `verify_host` and **not** added to `REQUIRED_ENCODERS`
  (`src/bayram/audio/constants.py:121`), because either would let a card prerequisite stop song
  boot. The bot (`main.py`) and the worker (`startup` in `jobs.py`) call it once and pass the
  result as `host_ok` to `resolve_newyear_card_policy`. The webapi has no ffmpeg to probe; the
  worker's re-check (§2.8 step 2) covers it.
- **Which ffmpeg.** The render child uses `CardSpec.ffmpeg_binary`, filled from
  `settings.ffmpeg_binary` (`config.py:793`), so it never depends on `PATH` under systemd.

### §2.8 Where the render runs, and the single entry point

**Entry point (`service.py`).** Bot and web both call one function, so cap, cache and in-flight
logic exist once:

```python
@dataclass(frozen=True, slots=True)
class CardPorts:
    repo: NewYearCardRepo            # §2.11
    budget: CardBudgetStore | None   # None => unwired (dev): no cap
    queue: CardQueue                 # §2.11; implemented by queue.ArqCardQueue
    moderator: CardTextModerator
    clock: Callable[[], datetime]

@dataclass(frozen=True, slots=True)
class CardRequest:
    owner_key: str                   # "tg:<telegram_user_id>" (wire.owner_key_for_telegram)
    telegram_user_id: int
    channel: Literal["bot","web","miniapp"]
    style_id: str; recipient_raw: str; sender_raw: str | None
    ui_language: Language            # bayram.contracts.Language; stored on the row
    locale_override: str | None
    deliver_chat_id: int | None      # bot: the private chat; web: None
    progress_message_id: int | None

@dataclass(frozen=True, slots=True)
class CardTicket: card_id: UUID; cached: bool; status: str

class CardRefusalCode(StrEnum):
    DISABLED="disabled"; UNKNOWN_STYLE="unknown_style"; NAME="name"; DAILY_LIMIT="daily_limit"
    BUSY="busy"; RESENT_RECENTLY="resent_recently"; QUEUE_FULL="queue_full"
    UNAVAILABLE="unavailable"; PRICED="priced"
@dataclass(frozen=True, slots=True)
class CardRefusal:
    code: CardRefusalCode; field: str | None = None; reason: NameRefusal | None = None
    limit: int | None = None; resets_at: datetime | None = None
    card_id: UUID | None = None      # set for BUSY: the in-flight (or rate-limited cached) card

async def request_card(req: CardRequest, ports: CardPorts, policy: NewYearCardPolicy
                       ) -> CardTicket | CardRefusal       # never raises
```

Order inside `request_card`:

1. **Enabled?** If not → `DISABLED`.
2. **Style known?** (`catalogue.style`, which also applies `STYLE_ID_PATTERN`.) If not →
   `UNKNOWN_STYLE`.
3. **Charge.** `charge_for(policy)`. `PRICED` cannot happen in v1, because a price above 0
   resolves to `enabled=False` (§2.6), but the branch is handled: return `PRICED`.
4. **Names.** `clean_name` the recipient and the sender (rules 1–5), then `moderator.allows`
   on each (rule 6). On failure → `NAME(field, reason)`.
5. **Locale and hash.** Pick the locale (§2.5) and compute `render_hash` (§2.9).
6. **In flight.** `repo.in_flight(owner_key)` returns `Result[UUID | None]`. If a `queued` or
   `rendering` row exists → `BUSY` with its `card_id`. This runs **before** the cache, so a cache
   hit cannot bypass it.
7. **Cache hit.** If `repo.find_done(owner_key, render_hash, now)` finds a `done`, unexpired row:
   - with `deliver_chat_id` set, call `repo.claim_resend(card_id, now, min_gap_s=30)`. It is a
     conditional `UPDATE … SET delivery_requested_at = now WHERE id = :id AND
     (delivery_requested_at IS NULL OR delivery_requested_at < now - 30 s)`, which also clears
     `delivered_at` and `delivery_error` so a poll never reads the previous attempt's outcome. A
     rowcount of 0 → `RESENT_RECENTLY` with `card_id` (not `BUSY`: nothing is being drawn, and
     the card is already in the chat). Otherwise enqueue a delivery-only job;
   - return `CardTicket(cached=True, status="done")`. **No budget claim.**
8. **Backlog.** `repo.backlog()` counts `queued`/`rendering` rows across all owners. At or above
   `policy.max_backlog` → `QUEUE_FULL`. This is the global admission control that keeps a burst
   of card requests from occupying the worker (see the job below).
9. **Budget.** `budget.claim(owner_key, limit=policy.per_day, now=now)`. If not allowed →
   `DAILY_LIMIT` with `limit` and `resets_at`. **An `Err` fails open** (logged), as lyric_budget
   does; the row then records `budget_day_index = NULL`, so nothing is refunded later. The webapi
   limiter (§5.4) is the closed backstop.
10. **Insert** the row with status `queued`, `ui_language` and `budget_day_index =
    verdict.day_index`. The partial unique index `ux_newyear_cards_owner_in_flight` (§3.1) makes
    this the atomic in-flight guard: a concurrent second insert (a double-tapped Skip, a double
    web submit) gets `Ok(None)` from `repo.insert`, refunds its claim and returns `BUSY` (with the
    winner's id from a fresh `in_flight` read).
11. **Enqueue.** `queue.enqueue(card_id, deliver_chat_id, progress_message_id)`. On `Err`, mark
    the row `failed` with `failure_code='enqueue'`, refund, and return `UNAVAILABLE`.

**Queue port (`queue.py`).** `ArqCardQueue(redis: ArqRedis)` calls `enqueue_job(NEWYEAR_CARD_JOB_NAME,
payload_dict, _job_id=f"nycard:{card_id}:{uuid4().hex[:8]}")`. The job id is unique per enqueue,
because DB status, not the job id, is the idempotency guard. It returns `Result[None]` and never
raises.

**The worker job** (`src/bayram/runtime/newyear_job.py`, CORE):

- Names: `NEWYEAR_CARD_JOB_NAME = "render_newyear_card"`, defined in `bayram.cards.wire` and
  imported by both sides.
- Registration in `src/bayram/runtime/jobs.py` `WorkerSettings.functions` (333+) as
  `func(render_newyear_card, name=NEWYEAR_CARD_JOB_NAME, max_tries=1,
  timeout=newyear_job_timeout_s(settings), keep_result=60)`. `WorkerSettings` is already built
  from `settings` (jobs.py:740-760), so the derived timeout is available there. Add it to
  `__all__` and to the name-equals-function asserts (jobs.py:765+).
- Payload wire: `{"cardId": str, "deliverChatId": int|null, "progressMessageId": int|null}`.
  **It carries no name**, because arq results and payloads sit in Redis and the job reads the
  spec from the DB row.
- **Container wiring.** `AppContainer` (`src/bayram/runtime/container.py`) is a frozen dataclass
  whose field order is pinned by `tests/test_runtime/test_purge_cron.py:458-477` (every field
  after the required head has a default, and `profiles` is last). Add, **inside the defaulted
  tail, before `profiles`**:
  `card_slots: asyncio.Semaphore | None = None`, `newyear_repo: NewYearCardRepo | None = None`,
  `newyear_budget: CardBudgetStore | None = None`, `newyear_moderator: CardTextModerator | None
  = None`. `build_container` builds them beside the `SqlLyricBudget` build (container.py:892):
  the Semaphore from `newyear_render_concurrency`, `SqlNewYearCardRepo`, `SqlCardBudget`,
  `DenylistModerator()`. `AppContainer.services()` (container.py:252-268) fills the matching new
  `AppServices` fields (§8). The job treats any `None` as "not wired" and marks the card failed
  (`render`).

Steps (`render_newyear_card(ctx, payload)`):

1. **Load.** `repo.get(card_id)`. A missing row, or one with `recipient_name IS NULL` (erased,
   §3.2), is a no-op: return `{cardId, status: "gone"}`.
2. **Policy re-check.** `resolve_newyear_card_policy(settings, host_ok=ctx["newyear_host_ok"])`.
   The worker loads `bot.env`, so this is the kill switch even when `webapi.env` was not mirrored.
   If disabled and the row is not `done` → failure path with `disabled`.
3. If the row is `done`, skip to step 7. This covers resends and "send to chat".
4. **Slot.** `await asyncio.wait_for(container.card_slots.acquire(), newyear_slot_wait_s)`. On
   timeout → failure path with `timeout`. The backlog cap (step 8 of `request_card`) bounds how
   many card jobs can be waiting here, so they cannot occupy more than `newyear_max_backlog` of
   the 15 arq slots (`max_jobs = worker_concurrency`, jobs.py:749, config.py:923). The slot is
   released in a `finally`.
5. **Mark rendering**, only now that the slot is held: `repo.mark_rendering(card_id)` is a
   conditional `UPDATE … WHERE status = 'queued' AND recipient_name IS NOT NULL`. Rowcount 0 (the
   row was erased or reaped meanwhile) → release and no-op.
6. **Render.**
   - Write `spec.json` into `var/workspace/newyear/<card_id>/` with `asyncio.to_thread`. **The
     parent is not UUID-named** (§2.4).
   - Run the child with the card runner in `newyear_job.py` (not `audio.runner.run_command`,
     which logs the stderr tail and kills only the direct child):
     `asyncio.create_subprocess_exec(sys.executable, "-m", "bayram.cards.render", "--spec", f,
     "--out", d, start_new_session=True, stdout=DEVNULL, stderr=PIPE)`, awaited with
     `asyncio.wait_for(…, newyear_render_timeout_s)`. On `TimeoutError` **and on
     `asyncio.CancelledError`**, `os.killpg(proc.pid, SIGKILL)` (the child, ffmpeg and any GIF
     pass are in that group), `await proc.wait()`, then re-raise. The stderr line is the child's
     sanitised one-liner (§2.4); it is logged only as `failure_detail` truncated to 120 chars.
     **Not `to_thread`**: the particle loops hold the GIL and would stall the 15-slot loop.
   - Read each output with `await asyncio.to_thread(path.read_bytes)` and `storage.put` it under
     `card_key(card_id, "card.mp4"|"card.jpg"|"card.gif")` (§3.1). A GIF over 8 MB is skipped
     (§2.4).
   - `finally`: `await asyncio.to_thread(shutil.rmtree, dir, ignore_errors=True)`.
   - `repo.mark_done(card_id, media, now, expires_at=now + retention_days)` stores the keys and
     the `sha256`/`size_bytes` of each `StoredObject` (`contracts.py:1157`). It is conditional on
     `status = 'rendering' AND recipient_name IS NOT NULL`; rowcount 0 (erased mid-render) → the
     job deletes the three objects it just stored and returns.
7. **Delivery.** If `deliverChatId` is set, call `bayram.bot.newyear_delivery.deliver_card(
   ctx["bot"], row, storage=container.storage, progress_message_id=…)` (§4.6).
   - `Ok(ids)` → `repo.set_delivered(card_id, ids, now)` stores the `file_id`s and
     `delivered_at`, and clears `delivery_error`. A later resend sends by `file_id` with no upload.
   - `Err` → `repo.set_delivery_error(card_id, code, now)`. **A delivery failure never changes
     `status`.** A finished card stays `done`, keeps its files, stays servable on the web and
     stays a cache hit. `code` ∈ {`blocked` (Telegram 403), `chat_not_found`, `bad_request`,
     `network`, `storage`}.
8. **Failure path** (`timeout`, `render`, `storage`, `disabled`):
   - `repo.mark_failed(card_id, code, now)` sets `status='failed'`, `failure_code`, and
     `expires_at = now + 1 day` (so the names are purged, §3.2);
   - refund the budget if `budget_day_index` is not NULL;
   - if `deliverChatId` is set, call `deliver_failure(...)`.
9. **Cancellation.** The whole body is wrapped in `except asyncio.CancelledError:`, which runs
   `await asyncio.shield(<the step-8 failure path with code "timeout">)` and then **re-raises**.
   arq's job timeout and a SIGTERM during a `bayram-release` restart both arrive as
   `CancelledError`; without this the row would stay `rendering`, unrefunded, with the progress
   message frozen. The reaper (§3.2) is the backstop if even the shielded path is cut short.

The job never raises anything but `CancelledError`, and it returns a small wire dict
`{cardId, status}`.

`failure_code` ∈ {`timeout`, `render`, `storage`, `disabled`, `enqueue`, `erased`}. Delivery
errors are **not** failure codes; they live in `delivery_error`.

### §2.9 Caching

`render_hash = sha256(f"{RENDERER_VERSION}|{style_id}|{locale}|{recipient}|{sender or ''}")`,
computed over the **normalised** names.

The cache is **per owner**. A hit needs the same owner, the same hash, `status='done'` and
`expires_at > now`.

The cache is not shared across owners, for two reasons. Erasing one owner must never delete a
file another owner is using. And file reuse across accounts would reveal "someone already sent
this name".

A hit costs no budget. The Telegram `file_id`s on the row make a bot resend free as well. Resends
are throttled to one per card per 30 s (`claim_resend`, §2.8 step 7).

The hash is a dictionary-recoverable function of the names, so erasure **overwrites it** (§3.2);
while the row is live the names sit in the row anyway.

Generic previews are cached separately, by Telegram `file_id` in the bot (§4.4) and by immutable
versioned URLs on the web.

### §2.10 The free daily cap and the switch point

- **One counter per owner per UTC day, persisted** (table `newyear_card_budgets`, §3.1). Claim
  before rendering. Refund only when our side failed. **Owner key:** the Telegram identity,
  `tg:<id>`. The bot, the signed-in website and the Mini App all share it, so the counter is one
  counter across surfaces. There is no anonymous owner in v1 (§1, §9 Q3).
- **A global backlog cap** (`newyear_max_backlog`, §2.6) bounds concurrent work across all
  owners.
- **`charge_for(policy)` is the only place a price may enter.** When payment is built later, the
  `PRICED` branch in `request_card` becomes "debit `price_credits` from entitlements, or refuse
  with `PRICED`", and `resolve_newyear_card_policy` stops forcing `enabled=False` for a price
  above 0. No other file changes shape.

### §2.11 Cross-team interfaces (`ports.py`)

`ports.py` is light (§2.1) and is a **frozen contract** (§8). BOT, WEBAPI and the worker code
against it; `bayram.db.newyear_cards` implements it.

```python
CardStatus = Literal["queued", "rendering", "done", "failed"]

@dataclass(frozen=True, slots=True)
class CardRow:
    id: UUID
    owner_key: str
    telegram_user_id: int | None
    channel: Literal["bot", "web", "miniapp"]
    style_id: str
    locale: str                      # card locale
    ui_language: Language            # customer's UI language: captions and failure copy
    recipient_name: str | None       # None once erased
    sender_name: str | None
    render_hash: str
    renderer_version: int
    status: CardStatus
    failure_code: str | None
    budget_day_index: int | None     # the day the claim was made; None => nothing to refund
    mp4_key: str | None; jpg_key: str | None; gif_key: str | None
    mp4_sha256: str | None; jpg_sha256: str | None; gif_sha256: str | None
    mp4_bytes: int | None; jpg_bytes: int | None; gif_bytes: int | None
    tg_animation_file_id: str | None; tg_photo_file_id: str | None
    delivery_requested_at: datetime | None
    delivered_at: datetime | None
    delivery_error: str | None
    finished_at: datetime | None
    expires_at: datetime | None
    created_at: datetime

@dataclass(frozen=True, slots=True)
class NewCard:                       # what request_card inserts
    owner_key: str; telegram_user_id: int; channel: str; style_id: str; locale: str
    ui_language: Language; recipient_name: str; sender_name: str | None
    render_hash: str; renderer_version: int; budget_day_index: int | None

@dataclass(frozen=True, slots=True)
class StoredCardMedia:               # what mark_done stores, one per produced file
    key: str; sha256: str; size_bytes: int

@dataclass(frozen=True, slots=True)
class DeliveredIds: animation_file_id: str | None; photo_file_id: str | None

class NewYearCardRepo(Protocol):
    async def insert(self, card: NewCard) -> Result[UUID | None]: ...   # None => in-flight conflict
    async def get(self, card_id: UUID) -> Result[CardRow | None]: ...
    async def get_owned(self, card_id: UUID, owner_key: str) -> Result[CardRow | None]: ...
    async def find_done(self, owner_key: str, render_hash: str, now: datetime
                        ) -> Result[CardRow | None]: ...
    async def in_flight(self, owner_key: str) -> Result[UUID | None]: ...
    async def backlog(self) -> Result[int]: ...
    async def claim_resend(self, card_id: UUID, now: datetime, *, min_gap_s: int) -> Result[bool]: ...
    async def mark_rendering(self, card_id: UUID, now: datetime) -> Result[bool]: ...
    async def mark_done(self, card_id: UUID, *, mp4: StoredCardMedia, jpg: StoredCardMedia,
                        gif: StoredCardMedia | None, now: datetime, expires_at: datetime
                        ) -> Result[bool]: ...
    async def mark_failed(self, card_id: UUID, code: str, now: datetime) -> Result[None]: ...
    async def set_delivered(self, card_id: UUID, ids: DeliveredIds, now: datetime) -> Result[None]: ...
    async def set_delivery_error(self, card_id: UUID, code: str, now: datetime) -> Result[None]: ...
    async def expired(self, now: datetime, limit: int) -> Result[list[CardRow]]: ...
    async def stuck(self, older_than: datetime, limit: int) -> Result[list[CardRow]]: ...
    async def delete(self, card_id: UUID) -> Result[None]: ...

class CardQueue(Protocol):
    async def enqueue(self, card_id: UUID, deliver_chat_id: int | None,
                      progress_message_id: int | None) -> Result[None]: ...

@dataclass(frozen=True, slots=True)
class BudgetVerdict:
    allowed: bool; used: int; limit: int; day_index: int; resets_at: datetime
    @property
    def remaining(self) -> int: return max(0, self.limit - self.used)

class CardBudgetStore(Protocol):
    async def claim(self, owner_key: str, *, limit: int, now: datetime) -> Result[BudgetVerdict]: ...
    async def refund(self, owner_key: str, *, day_index: int) -> Result[None]: ...
    async def peek(self, owner_key: str, *, limit: int, now: datetime) -> Result[BudgetVerdict]: ...
        # read-only; used = 0 when the stored day_index is not today; allowed = used < limit
```

---

## §3 Persistence (CORE team)

### §3.1 Tables, migration `0046`

File: `migrations/versions/20261207_1200_0046_add_newyear_cards.py`, with `revision="0046"` and
`down_revision="0045"`. House style: a long docstring, no app imports, literal constants,
`op.f()` names. The template is `20260830_1400_0013_add_lyric_budgets.py`. The docstring states
that the migration is **additive only** (two new tables, no lock on any existing table), so rc8
code runs unchanged against `0046`, and that the downgrade drops both tables together with the
PII they hold.

**CHECK constraints are portable.** `tests/test_db/conftest.py:70-79` builds the schema with
`Base.metadata.create_all` on SQLite, which has no `~` operator, and no existing model uses one.
So model and migration use only `LIKE`, `length()` and `IN` lists. Strict formats (style id,
hash hex) are validated in code (`STYLE_ID_PATTERN`, `wire`). Enum-like columns are
`String(32)`, the non-native enum convention of `0045`.

**`newyear_cards`** (model `src/bayram/db/models/newyear_card.py`, `TimestampMixin`):

| column | type | notes |
|---|---|---|
| `id` | uuid PK | |
| `owner_key` | `String(80)` not null | ck `owner_key LIKE 'tg:%'` |
| `telegram_user_id` | bigint null | for `/forget`; indexed; NULLed on erasure |
| `channel` | `String(32)` not null | ck in (`bot`,`web`,`miniapp`) |
| `style_id` | `String(8)` not null | ck `length(style_id) = 3` |
| `locale` | `String(32)` not null | ck in the 4 locales |
| `ui_language` | `String(32)` not null | ck in the 4 locales |
| `recipient_name` | text null | **PII**; nulled on erasure |
| `sender_name` | text null | **PII**; nulled on erasure |
| `render_hash` | `String(64)` not null | zeroed on erasure |
| `renderer_version` | int not null | |
| `status` | `String(32)` not null | ck in (`queued`,`rendering`,`done`,`failed`) |
| `failure_code` | `String(32)` null | §2.8 set |
| `budget_day_index` | int null | |
| `mp4_key`, `jpg_key`, `gif_key` | text null | storage keys (`cards/<uuid>/card.*`) |
| `mp4_sha256`, `jpg_sha256`, `gif_sha256` | `String(64)` null | from `StoredObject`; the `/m/` ETag |
| `mp4_bytes`, `jpg_bytes`, `gif_bytes` | int null | from `StoredObject.size_bytes` |
| `tg_animation_file_id`, `tg_photo_file_id` | text null | |
| `delivery_requested_at` | timestamptz null | resend throttle (§2.8 step 7) |
| `delivered_at` | timestamptz null | |
| `delivery_error` | `String(32)` null | last delivery failure; never changes `status` |
| `finished_at` | timestamptz null | |
| `expires_at` | timestamptz null | set on done (+retention), failed (+1 day), erased (now); purge clock |
| `created_at`, `updated_at` | timestamptz | mixin; `ix_newyear_cards_created_at` |

Indexes: `(owner_key, render_hash)`, `(owner_key, status)`, `(telegram_user_id)`, `(expires_at)`,
and the **partial unique index** `ux_newyear_cards_owner_in_flight ON newyear_cards (owner_key)
WHERE status IN ('queued','rendering')` (SQLAlchemy `Index(..., unique=True,
postgresql_where=…, sqlite_where=…)`; both dialects support it). It is the atomic in-flight guard
(§2.8 step 10).

**`newyear_card_budgets`** (model `src/bayram/db/models/newyear_card_budget.py`). PK
`owner_key String(80)`, `day_index int not null`, `used int not null ck used >= 0`, plus the mixin.

The budget is **charge-first**, like `claim_write` (`src/bayram/db/lyric_budget.py:55`):
- `claim` = `upsert_statement` (`src/bayram/db/credit_sql.py:92`) with
  `used = CASE WHEN day_index = :d THEN used + 1 ELSE 1 END, day_index = :d`, returning the row;
  then `allowed = used <= limit`. A denied claim leaves `used` above `limit`, which is harmless
  (the comparison stays false until the day rolls over) and is how `claim_write` behaves.
- `refund` decrements only `WHERE owner_key = :k AND day_index = :d AND used > 0`.
- `peek` is a plain `SELECT`; `used = 0` when the row is missing or its `day_index` is stale.

**Repository and stores** (`src/bayram/db/newyear_cards.py`, SQLAlchemy only, no PIL):

- `SqlNewYearCardRepo(session_factory)` implements `NewYearCardRepo` (§2.11). `insert` catches
  the `IntegrityError` of the partial unique index and returns `Ok(None)`. `mark_rendering` and
  `mark_done` are conditional updates as §2.8 states.
- `SqlCardBudget(session_factory)` implements `CardBudgetStore`.
- `NewYearCardEraser`, the `/forget` arm (§3.2).

Register the models in `src/bayram/db/models/__init__.py`. `tests/test_db/test_migrations.py`
must see a single head `0046`.

**Storage key.** Add `card_key(card_id: UUID, filename: Literal["card.mp4","card.jpg","card.gif"])
-> str` returning `cards/{uuid}/{filename}`, beside `archive_key` (`src/bayram/storage.py:73`).
`media_urls._ARCHIVE_KEY` (`src/bayram/media_urls.py:66-69`) is widened to also accept exactly
`^cards/<uuid>/card\.(mp4|jpg|gif)$`, and nothing else. That is CORE's change. The *lookup* that
serves these keys is WEBAPI's (§5.7).

### §3.2 Retention and `/forget`

- **Retention.** The hourly purge (`src/bayram/runtime/retention_job.py`) gains a card pass, in
  this order:
  1. **Reaper.** `repo.stuck(older_than = now - (newyear_job_timeout_s + 60 s))` returns rows
     still `queued` or `rendering`. Each is marked `failed`/`timeout` (`expires_at = now + 1
     day`), refunded if `budget_day_index` is set, and counted — only when `mark_failed` returns
     `Ok(True)`, so a row the job settled between the read and the write is never refunded twice.
     A reaped `bot` card's owner gets `newyear.failed` as a new message. This also releases the
     in-flight index for that owner. The worker's `startup` hook runs the same reaper with
     `at_boot=True`, which fails every `rendering` row at once (one worker: a row still
     `rendering` at boot belongs to a process that died), so a hard kill does not leave owners
     refused `BUSY` until the next hourly pass.
  2. **Purge.** For rows with `expires_at < now`, delete all three `card_key(id, …)` names
     (`card.mp4`, `card.jpg`, `card.gif`) whether or not the row's key columns are set — a job
     cancelled between `storage.put` and `mark_done` leaves a file no column names — with
     `storage.delete`, treating an already-absent object as success.
     **Delete the row only when every key is gone**; otherwise keep it and count it in the report
     as `card_files_pending`, so the next pass retries and no MP4 with a name drawn on it is
     orphaned. Then remove the empty `cards/<uuid>/` directory (`LocalFileStorage`; a no-op
     elsewhere). `Storage` has no prefix delete, so keys are deleted one by one.
  3. **Safety net.** Rows with `expires_at IS NULL AND created_at < now - 1 day` (which the
     reaper and `mark_failed` should make impossible) are treated as expired.
  4. **Budgets.** Delete budget rows whose `day_index < today - 2`.
  5. **Scratch.** Remove `var/workspace/newyear/*` entries older than 1 hour (§2.4).

  `RetentionPolicy` (`src/bayram/db/retention.py:74`) gets no new field, because the period is
  the domain setting `newyear_card_retention_days` (default 30, which matches
  `free_output_days`).
- **arq results** hold no PII (§2.8). `keep_result=60`.
- **`/forget`.** `NewYearCardEraser` is added to `web_erasure_arms`
  (`src/bayram/db/web_erasure.py:20`), which today is consumed only by the bot `/forget`
  (`main.py:519`, `handlers/commands.py:298`); the webapi has no erasure route. Its arm name is
  `newyear_cards`, appended **after** `share_links`, and `tests/test_db/test_web_drafts_and_sessions.py:182-186`
  (which pins the arm-name list) is updated by CORE. For the account's rows
  (`telegram_user_id = id`), in one statement:
  - `recipient_name = sender_name = NULL`;
  - `telegram_user_id = NULL`;
  - `render_hash = '0' * 64` (the hash is dictionary-recoverable, §2.9);
  - `owner_key = 'tg:0'`, so the rows can no longer be found by the account;
  - `expires_at = now()`, so the next hourly purge deletes the files (the arm runs in processes
    that have no `Storage`);
  - for rows not `done`: `status = 'failed'`, `failure_code = 'erased'`.

  A job that later loads such a row no-ops (`recipient_name IS NULL`, §2.8 step 1), and the
  conditional `mark_rendering`/`mark_done` cannot resurrect it.

  The **`newyear_card_budgets` row is not deleted**, following the `lyric_budgets` precedent
  (`src/bayram/db/models/lyric_budget.py:20-24`): it is an abuse control holding a count, not a
  record about a person, and deleting it would make `/forget` a repeatable cap reset. The
  retention pass removes it within 3 days anyway.

  The arm is idempotent and returns `Err`, never raising. Cards already delivered into Telegram
  chats are the user's messages and are not ours to delete. No new privacy copy is planned in
  v1; whether `/privacy` should mention card names is §9 Q6.
- **Logs** never carry `recipient_name` or `sender_name`. Log `card_id`, `style_id`, `channel`
  and lengths only. The render child's stderr is sanitised at the source (§2.4) and the job logs
  only its one line.

---

## §4 Bot (BOT team)

### §4.1 Menu button

- `MENU_NEWYEAR_LABEL_KEY: Final[str] = "menu.newyear"` sits beside `keyboards.py:206-209`. Put
  it **first** in `MENU_BUTTON_KEYS` (`keyboards.py:216`). `MENU_LABELS` and `_KEY_BY_LABEL` then
  follow automatically.
- **Layout: three rows when cards are on, two when off** (revised 2026-12-09,
  `NEW_YEAR_NAME_VIDEO_SPEC §2.13`: `main_menu_keyboard(language, features: MenuFeatures)` draws
  the 🎄 row only when `features.newyear_cards`, and every `menu_screen(...)` call passes
  `features=deps.menu_features`). When on, the New Year button is **full-width on top**,
  `[[newyear], [generate, balance], [settings, help]]`, in `main_menu_keyboard`
  (`keyboards.py:1048`, rows at 1068-1081); the name-video button, when also on, sits above it.
  It is **unstyled**: green (`GO_STYLE`) stays the song CTA's alone. Update the docstring ("Two
  rows of two") and `resize_keyboard` reasoning.
- Labels (a full-width row, so the 34-character pair rule `MAX_REPLY_ROW_LABEL_CHARS` does not
  bind, but keep it at most 34):

  | locale | `menu.newyear` |
  |---|---|
  | en | 🎄 New Year cards |
  | ru | 🎄 Новогодние открытки |
  | uz_latn | 🎄 Yangi yil tabriknomalari |
  | uz_cyrl | 🎄 Янги йил табрикномалари |

- `handlers/menu.py` `handle_menu_label` (`menu.py:120-137`) gains `case "menu.newyear": await
  open_carousel(message, state, deps, start=None)`. **Also in `handle_menu_label`:** if the
  current state is a `NewYearCard` state, restore the parked state first (§4.3) before
  dispatching any menu key. This keeps a reply-menu press from leaving the user stuck in the name
  step.
- Existing users see the button only after some message carries the new keyboard (the menu is
  re-sent on a language change, `menu.py:245-255`). Accept this for v1 (§9 Q5). If the button is
  ever removed after the season, add its four labels to `RETIRED_MENU_LABELS`
  (`keyboards.py:241`).

### §4.2 Callbacks

The callback data class is created by **CORE in phase 0** as
`src/bayram/bot/newyear_callbacks.py` (imports aiogram only), because the worker-side
`deliver_card`/`deliver_failure` need it before BOT starts. It is a frozen contract (§8). In
phase 1 BOT re-exports both names from `callbacks.py` (after `EditSongCB` at 244) and lists them
in its `__all__`.

```python
class NewYearAction(StrEnum):
    SHOW = "s"        # draw style `style` in the carousel (prev/next carry the target id)
    PICK = "p"        # choose `style`, ask for the name (also the "try again" button)
    SKIP_SENDER = "k" # no signature
    AGAIN = "a"       # "make another": reopen carousel at `style`
    CLOSE = "x"       # leave the carousel, back to the menu
class NewYearCB(CallbackData, prefix="ny"):
    action: NewYearAction
    style: str        # "s07" or NO_REFERENCE "-"
```

The payload carries the **style id, not an index** (the postcards-branch rule), so a catalogue
reorder can never make Pick choose a card other than the one shown. The longest payload is
`ny:p:s07`, about 8 bytes. A test pins every packed value at 64 bytes or less. An unknown or
retired style id answers with the `newyear.gone` notice and redraws the first card.

### §4.3 FSM

- In `states.py`: `class NewYearCard(StatesGroup): name = State(); sender = State()`, exported.
  **Never add members to `Wizard`** (states.py docstring 58-81).
- The carousel is **stateless**: `SHOW`, `AGAIN` and `CLOSE` work from any state except
  `Wizard.submitting`, and a parked wizard draft is never touched. Never call
  `clear_keeping_identity` or `reset_to_welcome`.
- `PICK`:
  1. Store `await state.get_state()` under `NEWYEAR_PARKED_STATE_KEY`, but only if it is not
     already a `NewYearCard` state.
  2. Store the style under `NEWYEAR_STYLE_KEY` and call `set_state(NewYearCard.name)`.
- **Finish or cancel:** `set_state(parked)`, then pop `NEWYEAR_STYLE_KEY`,
  `NEWYEAR_RECIPIENT_KEY` and `NEWYEAR_PARKED_STATE_KEY`. No other data key is touched.
- New keys go in `fsm_keys.py` only (the leaf module, imports nothing but typing) and are
  re-exported from `cleanup.py:54-79`:
  - `NEWYEAR_PREVIEW_MESSAGE_ID_KEY = "newyear_preview_message_id"`. **Added to
    `TRACKING_KEYS`**, so a later `clear_keeping_identity` keeps it and the next carousel open can
    retire the old carousel.
  - `NEWYEAR_STYLE_KEY`, `NEWYEAR_RECIPIENT_KEY`, `NEWYEAR_PARKED_STATE_KEY`. These are not
    tracking keys.

### §4.4 Carousel UX (`src/bayram/bot/newyear_screens.py`, new)

Adapt `present_photo`, `_edit` and `retire_preview` from feat/postcards
`src/bayram/bot/postcard_screens.py`, changing photo to animation. Do not import that branch.
The signature is pinned as **`retire_preview(bot: Bot, state: FSMContext, chat_id: int) ->
None`**, the same as the postcards original (`postcard_screens.py:134`).

- **Open** (menu button or `AGAIN`):
  1. `retire_preview(bot, state, chat_id)`, which deletes any previous carousel by
     `NEWYEAR_PREVIEW_MESSAGE_ID_KEY` through `retire_message_id`.
  2. `retire_tracked_screen` (`common.py:264`).
  3. `bot.send_animation(chat_id, animation=<file_id or FSInputFile(preview)>, width=540,
     height=675, caption=…, parse_mode=HTML, reply_markup=carousel_keyboard(style, lang))`.
  4. `note_sent`, then store the message id under `NEWYEAR_PREVIEW_MESSAGE_ID_KEY`.
- **Step** (`SHOW`): `bot.edit_message_media(chat_id, message_id=callback.message.message_id,
  media=InputMediaAnimation(media=<file_id or FSInputFile>, caption=…, parse_mode=HTML, width=540,
  height=675), reply_markup=…)`. Failure handling:
  - swallow "message is not modified";
  - on "message to edit not found" / "message can't be edited", fall back to Open;
  - on `TelegramRetryAfter` with `retry_after <= 5`, wait once and retry, otherwise drop
    silently;
  - `await callback.answer()` comes **first** in every handler.
- **Caption:** `newyear.carousel.caption` = `"<b>{title}</b>  ·  {position}/{total}\n{hint}"`,
  where `title` comes from `CardStyle.titles[lang]` and `hint` is `newyear.carousel.hint`.
- **Keyboard** (`newyear_carousel_keyboard(style_id, lang, miniapp_url)` in `keyboards.py`):

  ```
  [ ◀️ (SHOW prev) ] [ ▶️ (SHOW next) ]
  [ ✅ button.newyear_pick (PICK style) ]          ← GO_STYLE
  [ 🌐 button.newyear_all (web_app) ]              ← only when miniapp_url is set
  [ ⬅️ button.newyear_close (CLOSE) ]              ← unstyled
  ```

  - CLOSE is **unstyled**. `LEAVE_STYLE` (red) is reserved for Cancel (`keyboards.py:350`).
  - The web_app button is `WebAppInfo(url=miniapp_url.rstrip("/") + "/tabriknomalar")` (§6.1);
    the `miniapp_url` validator (`config.py:1167`) allows a trailing slash.
  - Add the keyboard to `every_keyboard` in `tests/test_bot/test_keyboards.py:259-272`, so the
    width and colour checks cover it.
- **`file_id` cache:** a module-level `dict[tuple[int, str, int], str]` keyed `(bot.id, style_id,
  PREVIEW_VERSION)`. It is filled from `message.animation.file_id` on the first upload, from both
  `send_animation` and `edit_message_media` returns. It is in-process by design: after a restart
  each preview is re-uploaded once (26 × ≤600 KB). Preview paths come from
  `importlib.resources.as_file(files("bayram.cards") / "assets/previews" / preview_filename(...))`.
- **Close:** `retire_preview`, then `present(message, menu_screen(lang))`.
- **The inbound throttle** (30 updates/min, `bot/gate.py`) also applies to carousel taps. Fast
  tapping can get `error.too_fast`. This is accepted.

### §4.5 Name entry

- **On `PICK`:**
  1. `retire_preview` (delete the carousel, keeping the chat clean).
  2. `present(...)`, a text Screen: `newyear.ask_name` with `{title}`.
  3. Inline keyboard `[⬅️ button.newyear_back_to_cards (AGAIN style)]`.
- **The `NewYearCard.name` text handler**, in this order:
  1. Guard: `typed.startswith(COMMAND_PREFIX) or is_menu_label(typed)` → redraw the prompt and
     store nothing (the `handlers/name.py:72-75` pattern).
  2. `clean_name(field="recipient")`. A refusal → `say(NEWYEAR_NAME_REFUSED_KEYS[reason])`, and
     the state stays.
  3. Store the normalised name under `NEWYEAR_RECIPIENT_KEY`, then `set_state(NewYearCard.sender)`
     and `present(newyear.ask_sender)` with `[button.newyear_skip_sender (SKIP_SENDER)]`.
- **The `NewYearCard.sender` text handler** uses the same guard and `field="sender"`. Then
  submit. `SKIP_SENDER` submits with `sender=None`.
- **A non-text message** in either state → `say(newyear.type_letters)` (the `name.py:107`
  pattern).
- **Refusal keys are explicit.** `newyear.name_refused.{reason}` is never built at runtime.
  `handlers/newyear.py` declares one `*_KEY` constant per reason and
  `NEWYEAR_NAME_REFUSED_KEYS: Final[dict[NameRefusal, str]]` mapping all eight, so
  `test_every_key_the_code_renders_is_defined_in_every_catalogue` sees every key. A test asserts
  the dict covers every `NameRefusal` member.
- **Submit:**
  1. Send a progress message `newyear.rendering`, plain text, **not tracked** under
     `SCREEN_MESSAGE_ID_KEY`.
  2. `request_card(CardRequest(owner_key=f"tg:{uid}", telegram_user_id=uid, channel="bot",
     ui_language=lang, deliver_chat_id=chat_id, progress_message_id=msg.id, …),
     deps.newyear_ports, deps.newyear_policy)`.
  3. Restore the parked state.
  4. On `CardRefusal`, edit the progress message into the refusal copy:

     | code | message |
     |---|---|
     | `DAILY_LIMIT` | `newyear.cap_reached` `{limit}`, `{time}` (`resets_at` in `Asia/Tashkent`, HH:MM) |
     | `BUSY` | `newyear.busy` |
     | `RESENT_RECENTLY` | `newyear.just_sent` |
     | `QUEUE_FULL` | `newyear.queue_full` |
     | `DISABLED` / `UNAVAILABLE` / `PRICED` | `newyear.unavailable` |
     | `NAME` | `NEWYEAR_NAME_REFUSED_KEYS[reason]` (moderation reached late) |

- **Router.** The router lives in `src/bayram/bot/handlers/newyear.py` with `build_router()`.
  Every handler is filtered `~StateFilter(Wizard.submitting)` (the `edit.py:184` pattern). It is
  included as `only_in_private(newyear.build_router())` **between `edit` and `navigation`**
  (`handlers/__init__.py:237-238`), below `menu` and above `questions`, `name` and `lyrics`, so
  its typed-name step beats the wizard's free-text steps. Update the pinned list in
  `tests/test_bot/test_app.py:182-199`.

### §4.6 Delivery (`src/bayram/bot/newyear_delivery.py`, runs in the WORKER)

```python
async def deliver_card(bot: Bot, card: CardRow, *, storage: Storage,
                       progress_message_id: int | None) -> Result[DeliveredIds]
async def deliver_failure(bot: Bot, card: CardRow, *, progress_message_id: int | None) -> None
```

`CardRow` and `DeliveredIds` come from `bayram.cards.ports` (§2.11); `NewYearCB` from
`bayram.bot.newyear_callbacks` (§4.2). This module must not import `bayram.bot.handlers`,
because the worker loads it. The chat id is `card.telegram_user_id` (the bot's private chat id
equals the user id); the copy language is `card.ui_language`.

`deliver_card` does four things, in order:

1. `send_animation(chat_id, animation=<tg_animation_file_id, or
   BufferedInputFile((await storage.get(mp4_key)).value, filename="bayram-yangi-yil.mp4")>,
   width=1080, height=1350, caption=translate("newyear.ready_caption", card.ui_language,
   title=…, name=recipient))`. The scratch dir is gone by now and `Storage` exposes no path, so
   media always comes from `storage.get`, which also works for a future S3 backend. The name is
   HTML-escaped by `translate`, and the caption is at most 1024 characters.
2. `send_photo(chat_id, photo=<tg_photo_file_id or BufferedInputFile(jpg bytes,
   filename="bayram-yangi-yil.jpg")>)` with no caption. This is the still, for saving and
   forwarding as an image.
3. Delete the progress message (if any; "message to delete not found" is swallowed).
4. Send `newyear.after` (`{name}`) with `[button.newyear_another (AGAIN style)] [button.newyear_close
   (CLOSE)]`.

Any Telegram or storage error returns `Err` with one of the `delivery_error` codes (§2.8 step 7);
the job records it and never changes the card's status.

Delivered messages are **never tracked**, so no later `present()` can delete the customer's card.
The `newyear.after` message is not tracked either. Its buttons are stateless and keep working.

`deliver_failure` edits the progress message into `newyear.failed` with `[button.newyear_retry
(PICK style)]` (or sends it when there is no progress message). For `failure_code='disabled'` it
uses `newyear.unavailable` with no button. It swallows its own Telegram errors.

**Handoff.** CORE creates this file in phase 0 with the **complete** `deliver_card` (steps 1–4)
and `deliver_failure`, plus `newyear_callbacks.py`, so the job and its tests are whole before
BOT starts. CORE adds exactly the locale keys this module renders (§8). At handoff the file
becomes BOT-owned; BOT may polish copy and layout but not the signatures.

### §4.7 Bot locale keys (all four catalogues, en first, uz_latn with U+02BB)

Every `button.newyear_*` value, in all four locales, **starts with an emoji** (with U+FE0F where
the glyph needs it), as `tests/test_bot/test_locale_contract.py:417`
(`test_every_button_label_leads_with_an_emoji`) requires.

| key | en (reference) |
|---|---|
| `menu.newyear` | 🎄 New Year cards |
| `newyear.carousel.caption` | `<b>{title}</b>  ·  {position}/{total}\n{hint}` |
| `newyear.carousel.hint` | Flip with ◀️ ▶️ and pick the card you like. It's free. |
| `button.newyear_prev` / `button.newyear_next` | ◀️ / ▶️ |
| `button.newyear_pick` | ✅ This one |
| `button.newyear_all` | 🌐 See all cards |
| `button.newyear_close` | ⬅️ Menu |
| `button.newyear_back_to_cards` | ⬅️ Back to cards |
| `newyear.ask_name` | <b>{title}</b>\nWho is the card for? Type the name exactly as it should appear, e.g. <i>Kamola</i> or <i>Bobur aka</i>. |
| `newyear.ask_sender` | Sign the card? Type your name (e.g. <i>Aziz</i>) or press Skip. |
| `button.newyear_skip_sender` | ⏭️ Skip |
| `newyear.name_refused.{empty,too_short,too_long,too_many_words,bad_chars,mixed_script,link,not_allowed}` | one line each, e.g. bad_chars: "Only letters, please: no digits, emoji or symbols." Referenced only through `NEWYEAR_NAME_REFUSED_KEYS` (§4.5). |
| `newyear.type_letters` | Please type the name as text. |
| `newyear.rendering` | 🎨 Drawing your card… about half a minute. |
| `newyear.ready_caption` | {title}: for {name} 🎄 |
| `newyear.after` | Your card for {name} is ready. Forward it, or make another one. |
| `button.newyear_another` | 🎄 Another card |
| `button.newyear_retry` | 🔁 Try again |
| `newyear.failed` | Something went wrong while drawing. It did not count toward your daily limit. Try again. |
| `newyear.cap_reached` | You've made {limit} cards today. New ones unlock at {time} (Tashkent time). |
| `newyear.busy` | Your previous card is still being drawn. One moment. |
| `newyear.just_sent` | This card was sent a moment ago: it is in the chat above. 🎄 |
| `newyear.queue_full` | Lots of cards are being drawn right now. Please try again in a minute. |
| `newyear.unavailable` | Cards are taking a short break. Please come back later. |
| `newyear.gone` | That card is no longer available. Here are the others. |

Every key constant in code must end in `_KEY` so `test_locale_contract` can see it.

### §4.8 Wiring

- **`BotDeps`** (`src/bayram/bot/deps.py:45`, beside `lyric_budget` at 119) gains
  `newyear_ports: CardPorts | None = None` and `newyear_policy: NewYearCardPolicy | None = None`,
  set through `from_services`. When either is `None`, the button answers `newyear.unavailable`.
- **`main.py:450-472`** builds `ArqCardQueue(pool)` from the existing Redis pool, takes
  `newyear_repo`, `newyear_budget` and `newyear_moderator` from `AppServices` (CORE adds the
  fields and fills them in `AppContainer.services()`, §2.8), calls `probe_libx264` once, and
  passes `resolve_newyear_card_policy(settings, host_ok=…)` as the policy.

---

## §5 Web API (WEBAPI team)

### §5.1 Module and container

- **Router:** new `src/bayram/webapi/routers/newyear.py` exposing `build_newyear_router()`. It is
  included in `create_app` next to the others (`src/bayram/webapi/app.py:293-302`), never in the
  lifespan. List its routes in the app.py module docstring.
- **Container:** `WebApiContainer` (`src/bayram/webapi/container.py:95`) gains `newyear:
  NewYearWebPorts | None = None`, a frozen dataclass holding the `CardPorts`
  (`ArqCardQueue(container.queue)`, the **bytes** ArqRedis, never `container.redis`, plus
  `SqlNewYearCardRepo`, `SqlCardBudget` and `DenylistModerator`) and the
  `NewYearCardPolicy` (resolved with `host_ok=True`; the worker re-checks, §2.8 step 2). It is
  wired in `build_webapi_container` (`container.py:226-276`). When it is `None`, every route
  answers 503.
- **Allowed imports:** `bayram.cards.{catalogue,copy,text,ports,policy,wire,service,queue}` and
  `bayram.db.newyear_cards`. Nothing that imports PIL or numpy.

### §5.2 `GET /api/newyear/cards`: public catalogue

The caller is resolved, not required. The response is `Cache-Control: no-store` because it
carries the caller's remaining count.

```json
{
  "enabled": true,
  "free": true,
  "priceCredits": 0,
  "dailyLimit": 5,
  "remainingToday": 3,
  "resetsAt": "2026-12-08T00:00:00Z",
  "signInRequired": false,
  "previewVersion": 1,
  "styles": [
    {"id": "s01", "order": 1,
     "titles": {"uz_latn": "Bayram dasturxoni", "uz_cyrl": "Байрам дастурхони", "ru": "Праздничный стол", "en": "Festive table"},
     "previewUrl": "/api/newyear/previews/s01-v1.mp4",
     "posterUrl": "/api/newyear/previews/s01-v1.jpg"}
  ]
}
```

`remainingToday` and `resetsAt` come from `budget.peek(owner_key, limit=policy.per_day,
now=…)` (§2.11): `remaining = max(0, limit - used)`, with `used = 0` when the stored day is
stale. They are `null` for a caller with no Telegram identity, and then `signInRequired` is
`true`. A `peek` `Err` also gives `null` (logged), never a 5xx: the gallery must render.

### §5.3 `GET|HEAD /api/newyear/previews/{file}`: static previews

- `file` must match `^s[0-9]{2}-v[0-9]+\.(mp4|jpg)$` **and** appear in `PREVIEWS.json`.
  Anything else is 404.
- The route serves the package file through `importlib.resources.as_file`, with
  `Cache-Control: public, max-age=31536000, immutable`, a strong `ETag` from the manifest sha256,
  and Range support. Use the shared `serve_stored` helper (§5.7) over a file-backed reader, or
  `FileResponse`. Content types are `video/mp4` and `image/jpeg`.
- Public, with no limiter: the files are static, and Cloudflare caches them.

### §5.4 `POST /api/newyear/renders`: start a render

Write guard: `caller = await guard_write(request, container)` (`identity.py:277`). That means
Origin plus CSRF for cookie callers; bearer callers need no CSRF.

**A Telegram identity is required.** A caller with no Telegram user id (an anonymous website
visitor) gets **401 `auth_required`**, and the SPA starts the Telegram sign-in (§6.3). No
visitor cookie is minted and no Turnstile check is made; both return only if anonymous renders
are opened later (§9 Q3).

Body (subclass `drafts.ApiBody`: camelCase, `extra=forbid`):

```json
{"styleId": "s07", "recipientName": "Gʻayrat aka", "senderName": "Aziz", "locale": "uz_latn"}
```

Raw bounds: `recipientName`/`senderName` `max_length=64` (the real limit is in `clean_name`),
`locale` optional and one of the 4 locales. `ui_language` for the `CardRequest` is the caller's
resolved UI language (the same resolution the other routes use).

Identity and owner key:

| caller | owner_key | channel |
|---|---|---|
| Mini App bearer | `tg:<id>` | `miniapp` |
| website signed in | `tg:<id>` | `web` |
| website anonymous | — | 401 `auth_required` |

Limiter. It runs **before** `request_card` and **refuses closed** on a Redis fault (503, as
`lyrics.py:289-294` does). Rules are added to `limiter.py` beside `LYRIC_RULES_*` (172-180), with
a builder `newyear_subjects()` modelled on `lyric_subjects` (183). The caller rule goes first,
then IP:
- `NEWYEAR_RULES_BY_CALLER = (LimitRule("newyear.burst", 3, 60),)`
- `NEWYEAR_RULES_BY_IP = (LimitRule("newyear.ip.burst", 10, 60), LimitRule("newyear.ip.day", 30,
  86_400))`. Every render is also capped per Telegram account (§2.10) and globally by the
  backlog (§2.8), so the IP day rule is a backstop, kept loose enough for CGNAT.

A limiter refusal is 429 `rate_limited` with `Retry-After` and `details.resetsAt`.

Then call `request_card(...)` and map the result:

| result | HTTP | body |
|---|---|---|
| `CardTicket` | **202** | `{"id": "<uuid>", "status": "queued"\|"done", "cached": bool, "statusPath": "/api/newyear/renders/<uuid>"}` |
| `UNKNOWN_STYLE` | 422 `validation_failed` | `details: {"field": "styleId"}` |
| `NAME` | 422 **`card_name_refused`** (new) | `details: {"field": "recipientName"\|"senderName", "reason": "<NameRefusal>"}` |
| `DAILY_LIMIT` | 429 **`card_daily_limit`** (new) | `details: {"limit": 5, "resetsAt": "…"}` plus `Retry-After` |
| `BUSY` | 409 **`card_busy`** (new) | `details: {"id": "<CardRefusal.card_id>"}`, so the SPA can resume polling it |
| `QUEUE_FULL` | 503 **`card_queue_full`** (new) | `Retry-After: 60` |
| `DISABLED` / `UNAVAILABLE` / `PRICED` | 503 **`card_unavailable`** (new) | |

New error codes go in the `WebApiErrorCode` enum and in `STATUS_BY_CODE`
(`src/bayram/webapi/errors.py:37-89, 92+`). Log `webapi.newyear.requested` with `card_id`,
`style_id`, `channel` and `cached`, **never a name**.

### §5.5 `GET /api/newyear/renders/{id}`: status poll

The caller is resolved, and `repo.get_owned(id, owner_key)` must match. A wrong owner, an
unknown id or a malformed id is **404** (never 403, so no existence oracle). The response is
`Cache-Control: no-store`.

```json
{"id": "…", "styleId": "s07", "status": "queued|rendering|done|failed",
 "failure": null,
 "media": {
   "video": {"url": "/m/…/cards/<id>/card.mp4", "downloadUrl": "/m/…?dl=1", "mime": "video/mp4", "expiresInS": 3600},
   "still": {"url": "/m/…/cards/<id>/card.jpg", "downloadUrl": "…", "mime": "image/jpeg", "expiresInS": 3600},
   "gif":   null
 },
 "delivery": {"deliveredAt": null, "error": null},
 "expiresAt": "2027-01-06T10:00:00Z"}
```

- `media` is present only when the status is `done`. Each entry matches the webapp's
  `mediaSchema` (`webapp/src/api/schemas.ts:163-170`), including `expiresInS`. Links come from
  `container.media_signer.url_for(card_key(...), purpose=MediaPurpose.PLAY|DOWNLOAD,
  ttl_s=3600, now=container.clock())` (`src/bayram/media_urls.py:147`; download adds `?dl=1`,
  as in `orders.py:151-185`). `gif` is `null` when `gif_key` is NULL.
- `failure` is one of `timeout`, `render`, `storage`, `disabled`, `enqueue` or `erased` when the
  status is `failed`, else `null`.
- `delivery` reports the last Mini App "send to chat" outcome: `error` is a `delivery_error`
  code (§2.8 step 7) or `null`. The SPA uses it to tell the user to open the bot and press Start
  when the code is `blocked` or `chat_not_found`.
- The client polls every 1.5 s for up to 120 s (§6.3). The route needs no limiter beyond the
  existing request logging. It is a single indexed DB read.

### §5.6 `POST /api/newyear/renders/{id}/send`: Mini App "send to my chat"

- Uses `guard_write`. The caller must have a `telegram_user_id`; otherwise 401 `auth_required`.
- The row must be owned and `done`; otherwise 404, or 409 `card_busy` while the card is still
  rendering.
- `repo.claim_resend(id, now, min_gap_s=30)`; rowcount 0 → 429 `rate_limited` with
  `Retry-After: 30`. Otherwise enqueue the same job with `deliverChatId = telegram_user_id`. The
  job sends by cached `file_id` when one exists.
- Response: 202 `{"sent": true}`. Delivery is asynchronous, so a Telegram 403 cannot be reported
  here; it shows up in the status poll's `delivery.error` (§5.5) and never changes the card's
  status.
- Limiter: `LimitRule("newyear.send", 5, 600)` per caller.

### §5.7 Serving personalised media through `/m/`

CORE widens the key regex (§3.1). WEBAPI makes the route serve the keys:

- **`src/bayram/db/web_media.py`.** `ArchivedMedia` (59-67) is **unchanged** (it needs
  `order_id`, `kind: AssetKind` and `sha256`, and `test_media_route.py` pins it). Add a separate
  frozen dataclass:

  ```python
  @dataclass(frozen=True, slots=True)
  class CardMedia:
      card_id: UUID
      key: str
      mime: str          # video/mp4 | image/jpeg | image/gif
      sha256: str        # from newyear_cards.{mp4,jpg,gif}_sha256
      size_bytes: int
  async def find_card_media(session, key: str, now: datetime) -> CardMedia | None
  ```

  `find_card_media` parses `cards/<uuid>/card.<ext>`, loads the `newyear_cards` row, and
  requires `status='done'`, `expires_at > now`, that the key equals the stored
  `mp4_key`/`jpg_key`/`gif_key`, and that the matching sha256 is set. `SERVABLE_KINDS` and
  `SERVABLE_MIMES` (45-55) for **order** assets stay untouched: the card path is a separate
  branch.
- **`src/bayram/webapi/routers/media.py`.**
  - Extract the body of `serve_archived_media` (79) into
    `serve_stored(request, container, *, key: str, mime: str, sha256: str, filename: str)`,
    which owns ETag, Range and `Content-Disposition`. `serve_archived_media` becomes a thin
    wrapper that passes `download_filename(media)`; its behaviour and the existing tests are
    unchanged.
  - In the `/m/` handler (153-171), branch on the `cards/` prefix to `find_card_media`, then
    call `serve_stored(..., filename="bayram-yangi-yil" + ext)`.
  - `_STEMS` (64-67, keyed by `AssetKind`) is **not** touched. The card stem is a separate
    constant `CARD_STEM = "bayram-yangi-yil"`, and `.mp4`, `.jpg` and `.gif` are added to
    `_EXTENSIONS`. The download name is `bayram-yangi-yil.mp4`, never the recipient's name.
- **The signature still binds `key|exp|purpose`.** Ownership is enforced at minting time (§5.5),
  as it is for orders.

### §5.8 CSP and import boundary

- **CSP.** `src/bayram/webapi/csp.py`: `media-src` must also allow
  `{public_origin}/api/newyear/previews/`. Add it as a third entry beside `MEDIA_PATHS` (45) in
  `build_csp_template` (76-89). Posters are `<img>`, which `img-src 'self'` already covers.
  Personalised cards are under `/m/`, which is already allowed. Update the pinned CSP test
  `tests/test_webapi/test_app.py:58`.
- **Import boundary.** `tests/test_webapi/test_import_boundary.py` must stay green. Optionally,
  add `bayram.webapi.routers.newyear` to its expected list (49-58).

---

## §6 Webapp (WEBAPP team)

### §6.1 Routes and entry points

- **Route** in `webapp/src/app/router.tsx`:
  - add `| { readonly name: "newyear" }` to the `Route` union (56-65);
  - add `newyear: "/tabriknomalar"` to `PATHS` (67-80), ASCII Uzbek like `/qoshiqlarim`;
  - in `matchRoute` (82-95), match before the regexes;
  - update the "nine routes" header comment.
- **`App.tsx` `Routes()`** (56-94): `case "newyear": return <><Header /><NewYearCards /></>;`.
  `Header` already returns null in Telegram (`Header.tsx:129`), so one element serves both
  surfaces.
- **Website entry points:**
  - in `Landing.tsx`, a new `<section aria-labelledby="newyear-title">` between genres/price
    (ends at 160) and the Telegram band (162), with a title, a lead, 4 poster tiles (`<img>`, not
    video, to keep the landing light) and a `<Link to={PATHS.newyear}>` CTA;
  - in `Header.tsx` nav (154-175), a top-level link `web.newyear.nav`, **rendered only when
    `catalog.features.newyearCards` is true** (revised 2026-12-09, `NEW_YEAR_NAME_VIDEO_SPEC
    §2.13`; the flag comes from `GET /api/catalog`, which the SPA already loads at boot).
- **Mini App entry point:** in `MiniAppHome.tsx`, a new `<section className={ui["stack"]}>` after
  the occasion grid (ends at 89) and before recent songs (91). It is a large tile with a poster
  and a `Link` to `PATHS.newyear`.
- **Poster data for Landing and MiniAppHome.** Both call `api.listNewYearCards()` lazily (after
  first paint, with the `live` guard), take the first 4 `styles` by `order`, and **hide the
  section** when the call fails or `enabled` is `false`. URLs are never hard-coded, so the SPA is
  not coupled to `PREVIEW_VERSION`.
- **Deep links:**
  - `webapp/src/platform/launch.ts`: `PREFIXED` (line 5) becomes `/^(ref|o|new|ny)_(.+)$/`, and a
    separate branch **before** the regex handles the bare `raw === "ny"` (the regex requires
    `_(.+)`). Both give a `StartParam` member `{ kind: "newyear"; styleId?: string }`
    (`platform/types.ts:44-47`). `styleId` is accepted only if it matches `^s[0-9]{2}$`;
    otherwise it is dropped and the gallery opens without preselection. `useLaunch`
    (`App.tsx:33-53`) navigates to `PATHS.newyear` (with `?style=s07` to preselect).
  - The bot's web_app button opens `{miniapp_url}/tabriknomalar` directly, so the Mini App must
    resolve its initial route from `location.pathname`. Verify this in `MiniApp.test.tsx` (§9 R6).

### §6.2 API client

In `webapp/src/api/bayram.ts`, the interface (44-65) and `createBayramApi` (69-189) gain:

```ts
listNewYearCards(): Promise<ApiResult<NewYearCatalog>>                // GET /api/newyear/cards
startNewYearCard(body: {styleId: string; recipientName: string; senderName?: string;
                  locale?: LanguageCode}): Promise<ApiResult<NewYearTicket>>
getNewYearCard(id: string): Promise<ApiResult<NewYearRender>>        // GET /api/newyear/renders/{id}
sendNewYearCardToChat(id: string): Promise<ApiResult<{sent: boolean}>>
```

- Endpoint strings take the form `"POST /api/newyear/renders"`, and ids go through
  `encodeURIComponent`.
- zod schemas in `webapp/src/api/schemas.ts` mirror §5.2, §5.4 and §5.5 exactly, in camelCase,
  with open strings for `status`, `failure` and `delivery.error`. Each `media` entry reuses
  `mediaSchema` (163-170), whose `expiresInS` §5.5 now emits.
- Add all four methods to `fakeApi`'s `base` in `webapp/src/test/fakes.tsx` (~165-190), plus a
  `NEWYEAR_CATALOG` fixture.

### §6.3 Feature folder `webapp/src/features/newyear/`

| file | contents |
|---|---|
| `NewYearCards.tsx` | Page and state machine. `type View = {kind:"gallery"} \| {kind:"form"; style} \| {kind:"rendering"; id; style} \| {kind:"result"; render} \| {kind:"error"; …}`. Loads the catalogue on mount with the `live` guard. When `enabled` is `false` it shows `web.newyear.error.unavailable` instead of the gallery. |
| `CardGallery.tsx` | Responsive grid of **all 26** tiles. Two columns on phones, 3–4 on desktop, 4:5 aspect. Visible to everyone, signed in or not. |
| `CardTile.tsx` | `<video muted loop playsInline preload="none" poster={posterUrl}>`. Plays only while ≥50% visible, through an `IntersectionObserver`, and pauses otherwise. It never calls `play()` in jsdom (guard on `typeof el.play === "function"` and catch the promise). Shows the title in the current language, with a "Free" badge. |
| `CardForm.tsx` | Selected card preview, recipient input (`maxLength` 24), optional sender input, a card-language select defaulting to the UI language, and the remaining-today hint. When the catalogue says `signInRequired`, the submit button reads `web.newyear.form.sign_in` and calls `startSignIn(PATHS.newyear)` instead of the API. The submit goes through `PrimaryBar` (`web.newyear.form.submit`), and back goes through `useBackAction` to the gallery. |
| `CardRendering.tsx` | Spinner plus `web.newyear.rendering.body`. Polls `getNewYearCard` every 1500 ms, up to 120 s, then shows the failed state with a retry. |
| `CardResult.tsx` | `<video controls autoPlay muted loop playsInline src={media.video.url} poster={media.still.url}>`, then the actions (§6.4) and "Make another" (back to the gallery). |
| `NewYearCards.module.css`, `NewYearCards.test.tsx` | |

- **Client-side validation** mirrors §2.5 only loosely (required, length). The server is the
  authority. Map `card_name_refused.details.reason` to `web.newyear.error.name.<reason>`.
- **Error handling.** Handle screen-specific codes first:
  - `card_daily_limit` → `web.newyear.error.daily_limit` with `{limit}` and `{time}`;
  - `card_busy` → resume polling `details.id`;
  - `card_queue_full` → `web.newyear.error.queue_full`;
  - `card_unavailable` → `web.newyear.error.unavailable`;
  - `auth_required` (401) → `startSignIn(PATHS.newyear)`, for both an anonymous visitor and an
    expired session.

  Everything else goes to `describeFailure(t, failure)` (`app/failures.ts:12`), shown in
  `<p className={ui["notice"]} role="alert">`.
- **Haptics:** `platform.haptic("selection")` on tile pick, `"success"` on result.

### §6.4 Download and share (mirror `features/player/SongActions.tsx:41-114`)

- **Download video / Download image.**
  - If `platform.canDownloadFile()`: `platform.downloadFile({url: absoluteUrl(downloadUrl),
    fileName: "bayram-yangi-yil.mp4"|".jpg"})`.
  - Otherwise, `<a href={downloadUrl} download>`.
- **Share (web).** If `navigator.canShare?.({files:[file]})`, fetch the still or MP4 as a blob and
  call `navigator.share({files:[new File(...)]})`. Otherwise, fall back to the
  WhatsApp/Telegram link pattern from `ShareSheet.tsx:113-226`. That fallback shares the site
  link `/tabriknomalar`, **not** the signed media URL, which expires and is personal.
- **Mini App:** a "Send to my Telegram chat" button calls `sendNewYearCardToChat(id)` (§5.6) and
  shows `web.newyear.result.sent_to_chat`. On the next poll, a `delivery.error` of `blocked` or
  `chat_not_found` shows `web.newyear.result.open_bot`. **No `shareToStory`**, because the cards
  are 4:5 and Stories need 9:16.

### §6.5 i18n

Keys go under `web.newyear.*` in all four `src/bayram/i18n/locales/{en,ru,uz_latn,uz_cyrl}.json`
(uz_latn uses U+02BB). Then run `.venv/bin/python -m bayram.i18n.export`. **Never hand-edit
`webapp/src/i18n/generated/*.json`.** The `web.` prefix is already exported
(`src/bayram/i18n/export.py:46-53`).

Required keys:
- `nav`
- `section.title`, `section.lead`, `section.cta`
- `page.title`, `page.lead`
- `badge.free`
- `remaining` (CLDR plural, `{count}`)
- `tile.pick`
- `form.title`, `form.recipient_label`, `form.recipient_placeholder`, `form.recipient_hint`,
  `form.sender_label`, `form.sender_placeholder`, `form.locale_label`, `form.submit`,
  `form.sign_in`, `form.back`
- `rendering.title`, `rendering.body`
- `result.title`, `result.download_video`, `result.download_image`, `result.share`,
  `result.send_to_chat`, `result.sent_to_chat`, `result.open_bot`, `result.another`
- `error.daily_limit`, `error.busy`, `error.queue_full`, `error.unavailable`, `error.failed`,
  `error.timeout`
- `error.name.{empty,too_short,too_long,too_many_words,bad_chars,mixed_script,link,not_allowed}`

Style titles are **not** i18n keys. They come from the API (`titles[language]`).

---

## §7 Tests and gates

All Python runs from `/Users/ai/Desktop/work/projects/hbd-bot-web` with `.venv/bin/…`, always
`-m "not integration"`, and never two suites at once. The repo defines only the `integration`
marker and runs pytest with `--strict-markers` (`pyproject.toml:191`), so no other marker may be
used.

### §7.1 CORE

New tests:

- **`tests/test_cards/test_catalogue.py`**
  - exactly 26 ids;
  - `{s12,s22,s26}` absent everywhere (catalogue, `RECIPES`, `assets/bg`, `assets/previews`);
  - every `CardStyle.backgrounds` id has a file and a `BACKGROUNDS.json` entry, and there are
    exactly 26 background files;
  - unique `order`;
  - 4 titles per style;
  - uz_latn titles and copy contain no `'`, U+2018 or U+2019;
  - `neighbours` wraps around.
- **`test_copy.py`**
  - every locale has every slot;
  - `{name}` appears exactly where §2.3 says;
  - uz_cyrl strings contain no Latin letters, and the reverse.
- **`test_text.py`** is a table of accept and refuse cases:
  - `Gʻayrat aka`, `G'ayrat` (normalised to U+02BB), `Ҳилола опа`, `Анна-Мария`, `O. Bobur`;
  - refuse `@x`, `t.me/x`, `x.uz`, digits, emoji, mixed-script words, 25 characters, 5 words;
  - `card_locale_for` follows its matrix.
- **`test_moderation.py`**
  - a denylisted word is refused, also when typed in the other script;
  - a legitimate name that merely *contains* a denylisted substring is allowed (token match);
  - the shipped `denylist.txt` rejects none of the names in a fixture of at least 200 common
    Uzbek and Russian given names (`tests/test_cards/fixtures/names.txt`, plus every name
    `bayram.names` already knows, if it exposes a list);
  - the file is read once (`DenylistModerator` construction), not per call.
- **`test_import_rule.py`.** Each light module (§2.1), imported in a fresh subprocess, leaves
  none of `PIL`, `numpy`, `aiogram`, `sqlalchemy`, `bayram.db` in `sys.modules`.
- **`test_fonts_coverage.py`.** Every face in every `CardStyle.faces` covers the full allowed
  character set. `FONTS.json` sha256 values match the files, and the files are byte-identical to
  the feat/postcards source, recorded as pinned hashes.
- **`test_policy.py`**
  - the policy rejects bad values;
  - `charge_for` is `FREE` at price 0;
  - `newyear_card_price_credits=1` resolves to `enabled=False` with an ERROR log, and
    **`Settings` still builds** (no boot refusal);
  - `host_ok=False` resolves to `enabled=False`;
  - `newyear_cards_enabled` defaults to `False`;
  - `newyear_job_timeout_s` is `slot_wait + render_timeout + 60`.
- **`test_service.py`** drives `request_card` with fakes, in order:
  1. disabled;
  2. unknown style;
  3. name refusal (rules 1–5 from `clean_name`, rule 6 from the moderator);
  4. in-flight → `BUSY` with `card_id`, **even when a cache hit exists**;
  5. cache hit → no claim and a delivery-only enqueue; a second hit within 30 s → `RESENT_RECENTLY`;
  6. backlog at `max_backlog` → `QUEUE_FULL`;
  7. claim denied → `DAILY_LIMIT` with `resets_at`;
  8. claim `Err` → fail open, row has `budget_day_index = None`;
  9. insert conflict (`Ok(None)`) → refund and `BUSY`;
  10. enqueue `Err` → row failed (`enqueue`) and refund.
- **`test_layout.py`** (unit, no ffmpeg):
  - **geometry:** for all 26 styles, `layout(spec)` at 1080×1350 with the longest allowed
    recipient and sender keeps every text box inside the 6% safe margin;
  - **determinism:** two Pillow posters at `poster_index` have an identical sha256;
  - a recipe exception inside `render.main()` produces exactly one stderr line
    `"<stage> <style_id> <ExceptionType>"` that does not contain the recipient name.
- **`test_render_encode.py`** (marked `integration`, run manually; needs ffmpeg with libx264):
  - render s05, s16 and s29 with a 24-character recipient and a sender;
  - the MP4 probes as h264/yuv420p with no audio stream, the JPG is 1080×1350;
  - `out_size=(540, 675)` gives a 540×675 MP4 and JPG;
  - a GIF over 8 MB is dropped;
  - killing the job's process group leaves no `ffmpeg` process behind.
- **`test_previews_manifest.py`.** `python -m bayram.cards.previews --check` passes: every file
  is present, every hash matches, each MP4 is at most 600 KB and the total is at most 12 MB.
  (`--check` only hashes; it does not encode.)
- **`tests/test_db/test_newyear_cards.py`** (SQLite, per `tests/test_db/conftest.py`;
  non-integration):
  - claim is charge-first; refund only on the matching day and `used > 0`; `peek` reads 0 on a
    stale day and never writes;
  - day rollover;
  - `find_done` respects expiry and owner;
  - the partial unique index refuses a second in-flight row for one owner and allows it after
    `done`/`failed`;
  - `mark_rendering`/`mark_done` are no-ops on an erased row;
  - `mark_failed` sets `expires_at = now + 1 day`;
  - the eraser nulls names and `telegram_user_id`, zeroes `render_hash`, sets `owner_key='tg:0'`
    and `expires_at`, fails non-done rows with `erased`, and leaves the budget row; **no column
    of an erased row contains the user id, a name or the original hash**;
  - `tests/test_db/test_migrations.py` sees head `0046`.
- **`tests/test_db/test_web_drafts_and_sessions.py`**: the arm-name list becomes
  `["web_drafts","web_sessions","share_links","newyear_cards"]`.
- **`tests/test_domain_settings.py`**: `_DOMAIN_FIELDS` gains the six `newyear_*` domain fields.
- **`tests/test_runtime/test_newyear_job.py`**, with a fake subprocess factory, fake storage and
  a recording Bot:
  - status transitions; `rendering` is set only after the slot is held;
  - slot-wait timeout → `failed`/`timeout`, refund, `deliver_failure`;
  - the policy re-check: disabled in the worker → `failed`/`disabled` and refund;
  - the scratch dir lives under `workspace/newyear/` and is removed;
  - failure → refund plus `deliver_failure`;
  - **cancellation** during the render → the process group is killed, the row is
    `failed`/`timeout`, the budget refunded, `deliver_failure` called, and `CancelledError`
    re-raised;
  - a `deliver_card` `Err` on a `done` row → `status` stays `done`, `delivery_error` set;
  - a done row → no render, a send by `file_id`;
  - media is read through `storage.get` (`BufferedInputFile`), never from a path;
  - an erased row → no-op;
  - the job is registered with `max_tries=1`, the right name and the derived timeout;
  - the spec path is on argv, the name is not; caplog never contains the name.
- **`tests/test_runtime`** retention (CORE adds `test_newyear_retention.py`):
  - the reaper fails and refunds stuck rows;
  - expired rows have their files deleted and then the row; a failed file delete keeps the row;
  - a row with `expires_at IS NULL` older than a day is purged;
  - old `var/workspace/newyear/*` dirs are removed, fresh ones kept.
- **`tests/test_runtime/test_purge_cron.py`** must pass unchanged (new `AppContainer` fields are
  in the defaulted tail, `profiles` stays last).
- **`tests/test_media_urls.py`.** `cards/<uuid>/card.mp4` is accepted. `cards/<uuid>/x.mp4`,
  `cards/../` and a second directory are refused.
- **`.env.example`** gains the new `BAYRAM_NEWYEAR_*` keys (`tests/test_webapi/test_env_example.py`).

Gates:

```bash
cd /Users/ai/Desktop/work/projects/hbd-bot-web
uv lock && uv sync --extra dev
.venv/bin/python -m pytest -m "not integration" tests/test_cards tests/test_db/test_newyear_cards.py tests/test_db/test_migrations.py tests/test_db/test_web_drafts_and_sessions.py tests/test_domain_settings.py tests/test_runtime tests/test_media_urls.py tests/test_webapi/test_env_example.py tests/test_webapi/test_import_boundary.py -q
.venv/bin/python -m bayram.cards.previews --check
.venv/bin/python -m ruff check src tests && .venv/bin/python -m ruff format --check src tests
.venv/bin/python -m mypy
```

Manual gates (not in CI):

- `test_render_encode.py`, run once by hand with `-m integration -k render_encode` on a machine
  with libx264 (this is the only exception to "never run integration", and it touches no
  database).
- **RSS on Linux.** On the host or a Linux box matching it: `/usr/bin/time -v
  .venv/bin/python -m bayram.cards.render --spec <scratch>/s29.json --out <scratch>/out` with
  `gif: true` for the heaviest style; "Maximum resident set size" must be under 350 MB
  (the child's own figure; also watch ffmpeg with `ps` during the run). macOS `time -l` reports a
  different metric and does not count.

### §7.2 BOT

New tests:

- **`tests/test_bot/test_newyear.py`.** Use the real dispatcher (`build_dispatcher(deps,
  storage=MemoryStorage())`) and `RecordingSession` (`conftest.py:86`), with `complete_onboarding`,
  then `tap`, `press` and `send` (`test_wizard_flow.py:55-74`):
  - the menu button sends a `SendAnimation` with the carousel keyboard;
  - next and prev produce `EditMessageMedia` with the expected style in the callback data, and
    wrap around;
  - a second step reuses the cached `file_id` (no `FSInputFile` the second time);
  - `failures_once["EditMessageMedia"] = TelegramBadRequest("message to edit not found")` falls
    back to a new `SendAnimation`;
  - "message is not modified" is swallowed;
  - the web_app button URL has no `//` when `miniapp_url` ends in `/`;
  - Pick deletes the carousel and asks for the name;
  - a menu label or `/cmd` typed at the name step is not stored;
  - a non-text message → `type_letters`;
  - a refusal per `NameRefusal` → `say`, and `NEWYEAR_NAME_REFUSED_KEYS` covers every member;
  - Skip sender → `request_card` is called with `sender=None`, the right `owner_key` and
    `ui_language`;
  - each `DAILY_LIMIT`, `BUSY`, `QUEUE_FULL` and `DISABLED` refusal edits the progress message;
  - **a parked `Wizard` state and its draft data survive** a full card flow and a cancel;
  - a `Wizard.submitting` user gets no newyear handling.
- **`tests/test_bot/test_newyear_delivery.py`** (CORE writes the first version in phase 0; BOT
  owns it after handoff):
  - `send_animation` with width and height, then `send_photo`, then the progress message is
    deleted, then the `after` message is sent;
  - media comes from `storage.get` as `BufferedInputFile`;
  - `file_id`s are returned;
  - a resend uses `file_id`s;
  - captions are escaped and in `card.ui_language`;
  - a Telegram 403 returns `Err` with code `blocked`.
- **Update:**
  - `test_menu.py:165-197`: three rows, `MENU_BUTTON_KEYS` with `menu.newyear` first;
  - `test_app.py:182-199`: the router list includes `newyear` between `edit` and `navigation`;
  - `test_keyboards.py:259-272`: add the carousel and newyear keyboards to `every_keyboard`;
  - `test_keyboards.py:909-913`: the menu colours, with the newyear button unstyled;
  - a `NewYearCB` 64-byte test.
- **`test_i18n.py` / `test_locale_contract.py`** must pass with no change to the tests themselves.

Gates:

```bash
cd /Users/ai/Desktop/work/projects/hbd-bot-web
.venv/bin/pytest tests/test_bot -m "not integration" -q
.venv/bin/python -m ruff check src tests && .venv/bin/python -m mypy
```

### §7.3 WEBAPI

New tests:

- **`tests/test_webapi/test_newyear.py`.** Use `make_settings(tmp_path)` +
  `build_webapi_container` + `dataclasses.replace(..., newyear=fake_ports, counters=FakeCounters())`
  (`conftest.py:73-238`), with header `Origin: http://127.0.0.1:8092`:
  - **catalogue:** shape, 26 styles, `remainingToday` null and `signInRequired` true for an
    anonymous caller, then a number from `peek` for a Telegram caller; a `peek` `Err` → null, 200;
  - **previews:** a 200 with an immutable header and `Range` → 206; an unknown file → 404; a
    traversal attempt → 404;
  - **POST, per caller kind:** anonymous → 401 `auth_required` and no visitor cookie minted;
    signed-in without CSRF → 403; bearer works without CSRF;
  - **each refusal mapping in §5.4**, including `Retry-After` and `details.id` for `card_busy`;
  - a limiter fault → 503;
  - **GET status:** owner → 200; another owner → 404; done → signed `/m/` links that verify,
    each with `expiresInS`; `delivery.error` reflects the row;
  - **send:** anonymous → 401; owner → 202 and an enqueue with `deliverChatId`; a second send
    within 30 s → 429;
  - **logs never contain the recipient name** (caplog).
- **`tests/test_webapi/test_media_route.py`:**
  - a `cards/` key serves mp4/jpg with Range and an ETag from the stored sha256;
  - an expired or failed row → 404;
  - the download name is `bayram-yangi-yil.mp4`;
  - every existing order-asset test passes unchanged (`serve_archived_media` wraps
    `serve_stored`).
- **`tests/test_webapi/test_app.py`:** CSP `media-src` includes `/api/newyear/previews/` and
  nothing broader (no `'self'`).
- **`test_import_boundary.py`** stays green.

Gates:

```bash
cd /Users/ai/Desktop/work/projects/hbd-bot-web
.venv/bin/python -m pytest -m "not integration" tests/test_webapi tests/test_media_urls.py -q
.venv/bin/python -m ruff check src tests && .venv/bin/python -m mypy
```

### §7.4 WEBAPP

New tests in **`webapp/src/features/newyear/NewYearCards.test.tsx`**:

- the gallery renders 26 tiles (stub `HTMLMediaElement.prototype.play`/`pause`);
- `enabled: false` shows the unavailable copy;
- picking a tile shows the form;
- empty recipient → no API call;
- `signInRequired` → the submit starts sign-in and makes no API call;
- submit → `startNewYearCard` with the right body → polling (fake timers) → result with video,
  download and share;
- `card_daily_limit` copy with time;
- `card_name_refused` reason copy;
- `card_busy` resumes polling;
- `card_queue_full` copy;
- the timeout state;
- web download uses `<a download>`; Telegram uses `platform.downloadFile`;
- the Mini App shows "Send to my chat" and calls `sendNewYearCardToChat`; a `delivery.error` of
  `blocked` shows `result.open_bot`.

Also:

- **`App.test.tsx:9-20`:** `matchRoute("/tabriknomalar")` gives `newyear`, and so does a trailing
  slash.
- **`MiniApp.test.tsx`:**
  - `startapp=ny` and `ny_s07` open the page, with preselection; `ny_x1` opens it without;
  - a launch at pathname `/tabriknomalar` opens the page;
  - the MiniAppHome tile links to it, and is hidden when `listNewYearCards` fails.
- **Landing:** the section and CTA link exist with 4 posters from the catalogue; the section is
  hidden when the catalogue call fails or `enabled` is `false`.
- **`i18n.test.ts`** passes (key parity).

Gates:

```bash
cd /Users/ai/Desktop/work/projects/hbd-bot-web
.venv/bin/python -m bayram.i18n.export && .venv/bin/python -m bayram.i18n.export --check
make webapp-check          # typecheck + lint + unit for webapp and packages/api-core
npm run build -w webapp    # writes src/bayram/webapi/static (do not commit unless the branch already tracks it)
```

### §7.5 Final integration (after all four teams)

Run in this order, one at a time:

1. `.venv/bin/python -m pytest -m "not integration" -q`
2. `make webapp-check`
3. `.venv/bin/python -m mypy`

Manual smoke test with the bot against a local worker (with `BAYRAM_NEWYEAR_CARDS_ENABLED=true`
in the local env): a card in each of uz_latn, uz_cyrl, ru and en, a 24-character name, the cap
reached, a resend from cache, a blocked-bot delivery (the card stays `done` on the web), and a
worker restart mid-render (the row ends `failed`/`timeout` and is refunded, no `ffmpeg` left).

---

## §8 File ownership

**Phase 0 is CORE only.** Phase 1 is BOT, WEBAPI and WEBAPP in parallel. A file belongs to
exactly one team. "Handoff" means CORE creates the file in phase 0, then ownership transfers.
Nobody else touches a file in the same phase.

### CORE (phase 0)

| file | change |
|---|---|
| `pyproject.toml`, `uv.lock` | numpy |
| `src/bayram/cards/**` (new, all modules and assets, including `ports.py`) | §2 |
| `src/bayram/config.py` | §2.6 settings (no boot refusal) |
| `.env.example`, `docs/deployment/02-configuration.md` (rows for the new vars, with a note to mirror them into `webapi.env`) | |
| `docs/deployment/04-release.md` | the mandatory numpy pre-release host step (§2.7) and "enable only after the libx264 check" |
| `src/bayram/db/models/newyear_card.py`, `src/bayram/db/models/newyear_card_budget.py` (new), `src/bayram/db/models/__init__.py` | |
| `src/bayram/db/newyear_cards.py` (new) | repo, budget, eraser |
| `src/bayram/db/web_erasure.py` | add the arm |
| `migrations/versions/20261207_1200_0046_add_newyear_cards.py` (new) | |
| `src/bayram/storage.py` | `card_key` |
| `src/bayram/media_urls.py` | regex |
| `src/bayram/runtime/newyear_job.py` (new) | job and card runner |
| `src/bayram/runtime/jobs.py` | registration, derived timeout, `startup` probe + scratch sweep |
| `src/bayram/runtime/container.py` | four defaulted fields before `profiles`; built beside `SqlLyricBudget` (892); filled in `services()` (252-268) |
| `src/bayram/runtime/startup.py` | `probe_libx264` (never raises; not in `verify_host`) |
| `src/bayram/runtime/retention_job.py` | reaper, purge, scratch sweep |
| `src/bayram/app/services.py` | `AppServices.newyear_repo`, `newyear_budget`, `newyear_moderator`, defaulted to `None` |
| `src/bayram/bot/newyear_callbacks.py` (new) | `NewYearAction`, `NewYearCB`; frozen contract, stays CORE-owned |
| `src/bayram/bot/newyear_delivery.py` | complete `deliver_card` + `deliver_failure`; **handoff to BOT** |
| bot locale keys `newyear.ready_caption`, `newyear.rendering`, `newyear.failed`, `newyear.after`, `newyear.unavailable`, `button.newyear_retry`, `button.newyear_another`, `button.newyear_close` in all four `src/bayram/bot/locales/*.py` | exactly the keys `newyear_delivery.py` renders; **handoff to BOT**, which owns all locale files in phase 1 |
| `tests/test_cards/**`, `tests/test_db/test_newyear_cards.py`, `tests/test_db/test_migrations.py`, `tests/test_db/test_web_drafts_and_sessions.py`, `tests/test_domain_settings.py`, `tests/test_runtime/test_newyear_job.py`, `tests/test_runtime/test_newyear_retention.py`, `tests/test_media_urls.py`, `tests/test_webapi/test_env_example.py` (only if it needs a change) | |
| `tests/test_bot/test_newyear_delivery.py` | **handoff to BOT** |

### BOT (phase 1)

| file |
|---|
| `src/bayram/bot/keyboards.py` |
| `src/bayram/bot/callbacks.py` (re-exports `NewYearAction`, `NewYearCB`) |
| `src/bayram/bot/states.py` |
| `src/bayram/bot/fsm_keys.py` |
| `src/bayram/bot/cleanup.py` |
| `src/bayram/bot/handlers/menu.py` |
| `src/bayram/bot/handlers/__init__.py` |
| `src/bayram/bot/handlers/newyear.py` (new) |
| `src/bayram/bot/newyear_screens.py` (new) |
| `src/bayram/bot/newyear_delivery.py` (from handoff) |
| `src/bayram/bot/locales/{en,ru,uz_latn,uz_cyrl}.py` |
| `src/bayram/bot/deps.py` |
| `src/bayram/main.py` |
| `tests/test_bot/**`: new `test_newyear.py`; `test_newyear_delivery.py` (from handoff); edits to `test_menu.py`, `test_app.py` and `test_keyboards.py` |

### WEBAPI (phase 1)

| file |
|---|
| `src/bayram/webapi/routers/newyear.py` (new) |
| `src/bayram/webapi/app.py` |
| `src/bayram/webapi/container.py` |
| `src/bayram/webapi/limiter.py` |
| `src/bayram/webapi/errors.py` |
| `src/bayram/webapi/csp.py` |
| `src/bayram/webapi/routers/media.py` (`serve_stored` extraction, card branch) |
| `src/bayram/db/web_media.py` (`CardMedia`, `find_card_media`) |
| `docs/deployment/13-webapi.md` (routes, CSP, the env mirror note) |
| `tests/test_webapi/test_newyear.py` (new), `test_media_route.py`, `test_app.py`, `test_import_boundary.py` |

`src/bayram/webapi/routers/lyrics.py` is **not** touched: cards do not use Turnstile in v1.

### WEBAPP (phase 1)

| file |
|---|
| `webapp/src/app/router.tsx` |
| `webapp/src/App.tsx` |
| `webapp/src/features/newyear/**` (new) |
| `webapp/src/features/landing/Landing.tsx` (+ its CSS module) |
| `webapp/src/features/home/MiniAppHome.tsx` (+ CSS) |
| `webapp/src/components/Header.tsx` |
| `webapp/src/api/bayram.ts` |
| `webapp/src/api/schemas.ts` |
| `webapp/src/platform/launch.ts` |
| `webapp/src/platform/types.ts` |
| `webapp/src/test/fakes.tsx` |
| `webapp/src/App.test.tsx` |
| `webapp/src/MiniApp.test.tsx` |
| `src/bayram/i18n/locales/{en,ru,uz_latn,uz_cyrl}.json` |
| `webapp/src/i18n/generated/*.json` (regenerated only) |

### Contracts between teams

These are frozen at the end of phase 0. Changing one means stopping and telling every team:

- `bayram.cards.catalogue`: `CardStyle`, `CATALOGUE`, `STYLE_ID_PATTERN`, `preview_filename` and
  `PREVIEW_VERSION`.
- `bayram.cards.text`: `clean_name`, `NameRefusal`, `card_locale_for` and `CardTextModerator`.
- `bayram.cards.ports`: `CardRow`, `NewCard`, `StoredCardMedia`, `DeliveredIds`,
  `NewYearCardRepo`, `CardQueue`, `BudgetVerdict` and `CardBudgetStore` (§2.11).
- `bayram.cards.service`: `CardRequest`, `CardPorts`, `CardTicket`, `CardRefusal`,
  `CardRefusalCode` and `request_card`.
- `bayram.cards.policy`: `NewYearCardPolicy`, `resolve_newyear_card_policy` and
  `newyear_job_timeout_s`.
- `bayram.cards.wire`: `NEWYEAR_CARD_JOB_NAME`, the payload dict and the owner-key helpers.
- `bayram.bot.newyear_callbacks`: `NewYearAction` and `NewYearCB`.
- `bayram.bot.newyear_delivery`: the `deliver_card` and `deliver_failure` signatures (§4.6).
- `bayram.runtime.startup.probe_libx264`.
- **The JSON of §5.2–§5.6.** WEBAPP codes against this section, not against WEBAPI's code. Until
  WEBAPI lands, WEBAPP uses fakes only.

---

## §9 Open questions and risks

**Questions for the owner:**

1. **Q1 Copy review.** The uz_cyrl, ru and en extras in §2.3 and all the bot and web copy need a
   native read before launch, especially s10, s11, s20 and s29.
2. **Q2 Previews are rendered in uz_latn only.** A Russian-UI user browses Uzbek previews and
   then gets a Russian card. Is that acceptable, or should previews be rendered per locale (×4
   files, about 40 MB of package data)?
3. **Q3 Cap value and anonymous web.** 5 per day per Telegram account is the default. **v1
   requires Telegram sign-in to render** (anyone can browse). Opening anonymous renders later
   needs, at minimum: Turnstile required (unconfigured → 503, as lyrics does), a second budget
   claim keyed on `ip:<HMAC(secret, client_ip)>`, a global daily ceiling, and `vis:` owner keys
   (with the `owner_key` CHECK widened). Should that be built?
4. **Q4 Moderation.** Who curates `denylist.txt`? Is a token denylist enough for a free surface
   that prints user text on a branded card?
5. **Q5 Button rollout.** Existing chats keep the old two-row keyboard until a menu is re-sent.
   Should a one-off broadcast re-send the menu? And when the season ends, retire the button
   (`RETIRED_MENU_LABELS`) or keep it under another name?
6. **Q6 Privacy copy.** Should `/privacy` mention that card names are kept for 30 days?
7. **Q7 Sharing.** Should a public `/g/`-style share page for a card exist later? It is excluded
   from v1, because a share link would publish the recipient's name.

**Risks:**

1. **R1 Host capacity.** The render costs are estimates (10–30 s each on 2 vCPU, alongside song
   ffmpeg passes). `card_slots=1` serialises renders, the backlog cap (default 4) bounds how many
   arq slots card jobs can hold, and the child runs at `nice 10` with `-threads 1`. Watch queue
   latency, and lower `newyear_cards_per_day` or `newyear_max_backlog` before raising
   concurrency. **Cards ship disabled.** Before setting `BAYRAM_NEWYEAR_CARDS_ENABLED=true`, run
   `ffmpeg -hide_banner -encoders | grep libx264` on the host; even if skipped, a failed probe
   only keeps cards dark.
2. **R2 Memory.** If frame streaming regresses, the child's `RLIMIT_AS` (1 GiB) turns it into a
   failed card rather than an OOM kill of the worker and its in-flight songs. The Linux RSS gate
   in §7.1 is the real check. Add `MemoryMax=` to the worker unit later (deploy change, out of
   scope here).
3. **R3 Env mirroring.** The six `BAYRAM_NEWYEAR_*` domain variables must be in both `bot.env`
   and `webapi.env`, or the web and bot will disagree on the cap and backlog (the D19 failure
   mode). The kill switch is safe either way: the worker re-checks it from `bot.env` (§2.8
   step 2).
4. **R4 Package size and the numpy release step.** About 6 MB of backgrounds, 12 MB of fonts and
   up to 12 MB of previews go into the wheel. A future merge of feat/postcards would then carry a
   second copy of the fonts at a different path; dedupe at that point. numpy is the first new
   runtime dependency since `--no-deps` releases began, so the pre-release `pip install` step
   (§2.7) is mandatory; skipping it aborts the release after the migration.
5. **R5 Telegram limits.** Edit rate limits on fast carousel taps; 50 MB upload (cards are at
   most 8 MB); an animation must be H.264 with no audio. A user who blocked the bot gets no
   delivery; the card stays available on the web (§2.8 step 7).
6. **R6 Mini App direct-path launch.** The bot's web_app button opens `/tabriknomalar`. If the
   Mini App boot path assumes `/`, the button lands on home. §7.4 tests this.
7. **R7 Copy in images is not reviewable by tests.** A wrong word drawn on a card ships
   silently. The preview CLI output must be eyeballed (all 26) before `PREVIEWS.json` is
   committed.
8. **R8 Seasonality.** After about 15 January the feature should be switched off
   (`newyear_cards_enabled=false`) and its button retired. Schedule this with the owner.
9. **R9 Restart mid-render.** A `bayram-release` restart cancels in-flight card jobs. The
   cancellation path (§2.8 step 9) fails and refunds them, the process-group kill stops their
   ffmpeg, and the reaper (§3.2) catches anything the shielded path missed. The customer sees
   `newyear.failed` with a retry button.

---

## Review log

Two reviews of the 2026-12-07 draft (an integration review and a production-safety review) were
applied. Each item below was checked against `56e4ade`. Accepted items are folded into the
sections above; this log records only what was **rejected or changed** from the suggested fix.

**Integration review**

- 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 18, 19: accepted.
- 3 (`ArchivedMedia`): of the two offered options, a separate `CardMedia` plus a shared
  `serve_stored` helper was chosen, so the pinned order-asset shape is untouched (§5.7).
- 10 (regex CHECKs): the production-safety review's variant was taken: no regex anywhere, not
  even a postgres-only one in the migration, so model and migration stay identical (§3.1).
- 11 ("retention also purges queued/rendering rows older than 1 h"): replaced by the reaper at
  `job_timeout + 60 s` (about 5.5 min), which also refunds (§3.2).
- 11 (eraser): the budget-row deletion was dropped per production-safety item 11 (§3.2).
- 15 (Turnstile): moot. v1 requires a Telegram identity to render (§5.4), so cards call no
  Turnstile and `routers/lyrics.py` is not touched. The "unconfigured → 503" rule is recorded in
  §9 Q3 for when anonymous renders are opened.
- 19, last bullet ("add the cards workspace to the known-unswept list"): superseded. The scratch
  dir is now swept by the retention pass and the worker startup hook (§2.4, §3.2), so it is not
  unswept.

**Production-safety review**

- 1, 2, 3, 4, 5, 7, 8, 9, 11, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22: accepted.
- 1: the dedicated arq queue alternative was not taken (deploy change); the backlog cap plus a
  bounded slot wait was.
- 6 (numpy): the Pillow-only port was rejected for v1 (ny.py relies on `np.gradient`,
  `np.linspace` and array maths throughout); the explicit pre-release host step was taken
  (§2.7, `docs/deployment/04-release.md`).
- 8: "§5.6 maps a Telegram 403 to 409 `card_chat_unreachable`" rejected: the send route only
  enqueues, so it cannot see the 403. The outcome is exposed as `delivery.error` in the status
  poll instead (§5.5, §5.6).
- 10: resolved by requiring Telegram sign-in to render in v1 (the review's "better" option).
  The IP day rule is lowered to 30, not 10: every render is already capped per Telegram account
  and by the global backlog, and 10 would refuse whole CGNAT ranges. The HMAC IP budget and the
  global daily ceiling are deferred to §9 Q3, since they only matter for anonymous renders.
- 12: the `HMAC(secret, …)` render hash was rejected. No secret is shared today by bot, webapi
  and worker, so it would add a fourth hand-mirrored env value (D19), and it buys nothing: a live
  row stores the names in clear anyway, and an erased row has its hash overwritten with zeros.
  The rest of item 12 (NULL `telegram_user_id`, zero hash, `tg:0`, `expires_at = now`, the
  no-identifier test) is accepted.
- 16: the address-space limit is 1 GiB, not 700 MB. `RLIMIT_AS` caps virtual memory, which numpy
  and x264 reserve well above their RSS; 700 MB risks failing healthy renders. The 350 MB RSS
  target stays, enforced by the Linux gate.
