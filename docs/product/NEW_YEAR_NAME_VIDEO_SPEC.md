# New Year name videos — implementation spec

> **Status:** specification, 2026-12-09, reviewed against the code the same day (see the Review log at the end). Nothing in it is built yet. Branch `feat/web-app`
> (worktree `hbd-bot-web`), which already carries the uncommitted New Year cards feature
> (`NEW_YEAR_CARDS_SPEC`) with head migration `0046`. The render engine exists on branch
> `feat/new-year` (worktree `hbd-bot-newyear`, commit `da55526`). The research behind it is
> `docs/research/new-year-name-videos-2026-12.md` in the main worktree (`hbd-bot`); this spec
> cites it as "research §N".
>
> **How to use it.** Phase 0 has two teams working in parallel: **CORE-ENGINE** (§2.2, §2.5,
> §2.6, §2.7, §2.10) and **CORE-PLATFORM** (§2.1, §2.3, §2.4, §2.8, §2.9, §2.11, §2.12, §3).
> They code against the contracts frozen here, not against each other's code. When both report
> done (all §7.1 and §7.2 gates green), three teams work in parallel: **BOT** (§4), **WEBAPI**
> (§5) and **WEBAPP** (§6). §8 names who owns each file, so no two teams edit the same file.
> Cite this document by section from code (`NEW_YEAR_NAME_VIDEO_SPEC §2.4`), never by path.
>
> **The closest pattern is the cards feature.** Wherever this spec says "as cards do", the
> named cards symbol is the reference implementation. Copy its shape; do not import its
> internals except where this spec names an import (`bayram.cards.text`, `bayram.cards.fonts`,
> `bayram.runtime.startup.probe_libx264`, the `card_slots` semaphore).
>
> Line numbers drift; use the symbol names.

---

## §1 Scope, switch and binding decisions

**The product.** A pre-produced ~20–35 s, 720×1280, 30 fps video **with music** in which the
recipient's **name** is drawn on screen and **spoken** (Google Gemini TTS), and, optionally, the
recipient's **photo** is placed in the scene. Six templates exist today (`qorbobo`, `qorqiz`,
`chaqqon`, `bughujon`, `yarim_tun`, `mahalla`); another agent is adding more on `feat/new-year`
right now.

Owner decisions. They are not open for reinterpretation:

1. **One free video per Telegram account per UTC day**, behind a **price switch** exactly like
   the cards (`newyear_card_price_credits`): a price above 0 is not implemented and turns the
   feature **off** (§2.4). No payment code is written.
   **Amended 2026-12-09 (owner decision, binding): every FURTHER video that day costs
   5 000 soʻm**, paid through the song rails. The free one stays first; the credit-priced
   switch above is unchanged. See §10.
2. **The photo is optional.** "If they want, they can upload."
3. **No pre-recorded name bank.** Every new name is rendered and synthesised. **Name-only renders
   are cached and reused** (across accounts, §2.9). **A render with a photo is never cached and
   never reused** for anyone, including its own owner.
4. The spoken name uses the engine's ASCII-apostrophe rule (`bayram.newyear.tts.spoken_form`);
   the product does nothing extra. The reindeer is spelled **Bugʻujon** (U+02BB).
5. **Every generated video carries a Bayram CTA band** at the top or bottom of the frame (§2.6).
   The same band goes on the New Year cards' rendered MP4/JPG/GIF, not on the generic gallery
   previews of the cards (§2.7).
6. **"Hide it for now."** The cards' always-visible entry points (the 🎄 bot menu button and the
   website header link) are hidden when `newyear_cards_enabled` is false (§2.13). The name-video
   feature ships with **its own switch, default OFF**, and is **fully invisible** when off.
7. **Engine code is copied verbatim and never edited here** (§2.2), so a later merge of
   `feat/new-year` is conflict-free. All product logic lives in the new package
   `bayram.namevideo` and uses the engine only through its public API.
8. **A new template plugs in with one catalogue entry** (titles per locale, order, CTA
   position, captions). A template id missing from the catalogue, or whose master is not built
   on this host, is **not offered** and never crashes anything (§2.5).

Process constraints for every team: **do not commit, push, stash, reset, checkout or deploy.**
Python tests run with `-m "not integration"` only, never two pytest processes at once. The only
paid calls allowed during the build are **Gemini TTS for at most 3 smoke renders in total**
(§7.6), with keys from `/Users/ai/Desktop/work/projects/hbd-bot-web/.env`. No document at the
repository root. uz_latn copy uses U+02BB (oʻ gʻ).

**Production-safety principle** (same as cards). Name videos are a seasonal extra on the same
2-vCPU host, worker and database as the paid song product. Every failure resolves to **"name
videos go dark, songs keep running"**: no setting, probe, missing asset or dependency may stop the
bot, worker or webapi from booting; a name-video job never holds a song slot while it waits; a
render child never outlives its job.

**Out of scope (v1):**
- ~~A payment flow (only the switch point, §2.4).~~ Superseded by §10 (paid extra videos).
- Anonymous website renders (browse yes, render needs a Telegram identity, as cards).
- A bot `/start nv…` deep link (Mini App `startapp` only, as cards; §6.1).
- A "🎵 Song with this name" upsell button (§9 Q6).
- Round video notes, pre-warm of popular names into a private channel (research §5.3).
- A second spoken-name voice per language, per-locale CTA copy beyond the four locales.
- SSE progress (polling).

---

## §2 Core (CORE-ENGINE and CORE-PLATFORM)

### §2.1 Package layout

```
src/bayram/newyear/            ENGINE — verbatim copy of feat/new-year, NEVER edited (§2.2)
src/bayram/cta/                CORE-ENGINE — the Bayram CTA band, shared by name videos and cards
  __init__.py                  EMPTY of imports
  copy.py          (light)     SITE, HANDLE, CALL[locale], CtaPosition, cta_locale_for_video
  band.py          (PIL)       draw_band(...), band_layer(...)
  overlay.py       (PIL, subprocess) overlay_argv(...), apply_band(...)
src/bayram/namevideo/
  __init__.py                  EMPTY of imports (the webapi imports submodules)
  catalogue.py     (light)     CORE-PLATFORM: TemplateEntry, CATALOGUE, patterns, captions
  offer.py         (light)     CORE-PLATFORM: OfferReader — what this host can actually render
  photo_intake.py  (light)     CORE-PLATFORM: size/magic-byte checks, PhotoProblem
  ports.py         (light)     CORE-PLATFORM: rows, repo/budget/queue Protocols (frozen)
  policy.py        (light)     CORE-PLATFORM: NameVideoPolicy, resolve_*, charge_for, timeout
  wire.py          (light)     CORE-PLATFORM: job name, payload, owner keys, cache_key()
  service.py       (light)     CORE-PLATFORM: request_video() — the ONE entry point
  queue.py         (light)     CORE-PLATFORM: ArqNameVideoQueue
  render_spec.py   (light)     CORE-ENGINE: VideoSpec, RenderResult, file names, failure line
  render_child.py  (heavy)     CORE-ENGINE: `python -m bayram.namevideo.render_child`
  previews.py      (heavy)     CORE-ENGINE: `python -m bayram.namevideo.previews`
  preflight.py     (heavy)     CORE-ENGINE: `python -m bayram.namevideo.preflight --json`
```

**Light modules** follow the cards rule (`NEW_YEAR_CARDS_SPEC §2.1`): no PIL, numpy, cv2,
aiogram, sqlalchemy, `bayram.db`, and **no `bayram.newyear`** (the engine imports PIL and numpy
at module level). Allowed: stdlib, `arq` (in `queue.py` only), `bayram.contracts`,
`bayram.errors`, `bayram.names.*`, `bayram.lyric_budget`, `bayram.watermark`, `bayram.cta.copy`
and the light cards modules `bayram.cards.text` and `bayram.cards.wire`. A CORE-PLATFORM test
(`tests/test_namevideo/test_import_rule.py`) imports each light module in a fresh subprocess and
checks `sys.modules` for all of the above, **including `bayram.newyear`**.

**Heavy modules** run only inside a child process (`render_child`, `previews`, `preflight`) or
inside the cards render child (`bayram.cta.band`). The worker, bot and webapi never import them.

### §2.2 The engine copy and the no-edit rule (CORE-ENGINE)

**Copy procedure**, run once from `/Users/ai/Desktop/work/projects/hbd-bot-web` (the two
worktrees share one repository, so the branch is visible here):

```bash
cd /Users/ai/Desktop/work/projects/hbd-bot-web
git ls-tree -r --name-only feat/new-year -- src/bayram/newyear tests/test_newyear |
while IFS= read -r p; do
  mkdir -p "$(dirname "$p")"
  git show "feat/new-year:$p" > "$p"
done
git rev-parse feat/new-year      # record it in ENGINE_PIN.json (below)
```

This copies 20 files under `src/bayram/newyear/` (including two OFL fonts, binary-safe through
`git show >`) and `tests/test_newyear/{__init__,test_newyear}.py`. `git show` of a binary blob
redirected to a file is byte-exact.

**`pyproject.toml`.** Add the three lines `feat/new-year` adds, verbatim and at the same place
(directly under `[project.optional-dependencies]`, before `dev = [`):

```toml
# New Year name videos: face detection to crop the recipient's photo (bayram.newyear.photo).
# Optional so the bot wheel stays small; without it the photo is centre-cropped instead.
newyear = ["opencv-python-headless>=4.10,<5"]
```

Run `uv lock` (no install of the extra is required locally; the engine falls back to a centre
crop without cv2). If the copied engine or its tests trip `ruff` or `mypy` gates on this branch,
**fix it in `pyproject.toml`** (`[tool.ruff.lint.per-file-ignores]` for `src/bayram/newyear/**`
and `tests/test_newyear/**`; a `[[tool.mypy.overrides]]` block for `bayram.newyear.*`), never in
the engine files.

**The no-edit rule.** After the copy, nobody edits anything under `src/bayram/newyear/**` or
`tests/test_newyear/**` on this branch. Enforcement:
`tests/test_namevideo/test_engine_pristine.py` reads `tests/test_namevideo/ENGINE_PIN.json`
(`{"commit": "<sha of feat/new-year>", "files": {"<path>": "<git blob sha1>"}}`, written by the
copy step with `git hash-object`) and asserts that every listed file exists with that blob hash
(computed in Python: `sha1(b"blob %d\0" % len(data) + data)`, no git call) and that no extra file
exists under `src/bayram/newyear/` (ignoring `__pycache__`). **Re-sync** when the template agent
lands new templates: rerun the copy procedure against the new `feat/new-year` head and rewrite
`ENGINE_PIN.json`. That is the only sanctioned way the engine changes here.

**Public API the product may use** (anything else is internal and may change under a re-sync):

| symbol | use |
|---|---|
| `bayram.newyear.render.render(root, template_id, lang, raw_name, out, *, photo=None) -> Rendered` | the render, in the child only |
| `bayram.newyear.render.Rendered` (`path`, `display`, `key`, `photo_used`) | result |
| `bayram.newyear.render.NameRefused` (`.reason`) | name unusable for this template |
| `bayram.newyear.photo.PhotoRefused` (`.reason`) | photo unusable |
| `bayram.newyear.templates.TEMPLATES`, `Template` (`id`, `version`, `languages`, `takes_photo`) | preflight and previews |
| `bayram.newyear.video.ENCODE_ARGS`, `WIDTH`, `HEIGHT`, `FPS` | the CTA overlay pass (§2.6) |
| `bayram.newyear.tts.speak_name` (module attribute) | **observed, never replaced**: the render child and the previews CLI wrap it to count calls and `None` (fallback) returns (§2.10 step 3). Templates call it as `tts.speak_name(...)` through the module, so a wrapper installed before `render()` sees every call. If a re-sync removes or renames it, the wrapper is not installed and the result says `tts_probe=false` (→ never cached) |

**Engine facts the product must work around, without editing the engine:**

1. **TTS keys come from `os.environ`** (`tts._api_keys`: `BAYRAM_GEMINI_TTS_API_KEYS`,
   `BAYRAM_GEMINI_API_KEYS`, `BAYRAM_GEMINI_API_KEY`). On the host the units load secrets from
   `BAYRAM_ENV_FILE` through pydantic, **not** into the process environment
   (`deploy/systemd/bayram-bot.service` header). So the worker passes the keys to the render
   child **in the child's environment** (§2.8 step 6). Without that, every name would silently
   fall back to the fixed line.
2. **ffmpeg is called as `"ffmpeg"` from `PATH`** (`video._ffmpeg`, `tts`, `common`). The child
   environment keeps a `PATH` that contains the host ffmpeg. `settings.ffmpeg_binary` is honoured
   only by the product's own ffmpeg calls (overlay, poster, preview encode).
3. **`render()` works in `tempfile.mkdtemp(prefix="ny-")`.** The child sets `TMPDIR` to its own
   scratch directory so a hard kill leaves those files where the scratch sweep finds them (§3.2).
4. **The TTS cache `<root>/tts-cache/` keeps every spoken name as a WAV** (keyed by a hash of
   model, voice, style and text). It is a name→audio store outside the database; §3.2 gives it a
   retention sweep.
5. **The engine's ffmpeg runs without `-threads`** (x264 uses every core). The child runs at
   `nice 10`; the overlay pass the product adds uses `-threads 1`.
6. **Names are validated twice.** The product validates with `bayram.cards.text.clean_name`
   (light, in bot and webapi) and moderates with `DenylistModerator`; the engine then applies
   its own `prepare_name` and per-template fit inside the child and may still raise
   `NameRefused` (e.g. `too_long_for_template`, `unsupported_character`). That late refusal is a
   normal, refunded failure with its own copy (§2.8, §4.6).
7. **The engine's display spelling is not `clean_name`'s.** `prepare_name` runs
   `bayram.names.resolve.resolve_name(raw, candidate_order=(NameStrategy.CANONICAL,),
   ui_language=Language.UZ_LATN)` and draws `.value.display`, which title-cases
   (verified 2026-12-09: `clean_name("aziza").text == "aziza"` but the engine draws `Aziza`;
   `"Bobur aka"` is drawn `Bobur Aka`). `bayram.names` is light, so the product predicts the
   engine's display in light code (`wire.engine_display`, §2.8 step 4) and uses **that** for the
   cache key, the stored `recipient_name` and the caption — otherwise `aziza`/`Aziza` render
   twice and the caption disagrees with the video. The child reports whether the engine's
   `Rendered.display` equalled the prediction (`display_matches`, §2.10); a mismatch (engine
   rule changed under a re-sync) is delivered but **never cached**.
8. **A TTS failure is invisible in `Rendered`.** `speak_name` returns `None` on any vendor
   problem (quota, network, an over-long clip) and the template silently uses its fixed line;
   `Rendered` does not say so. Caching such a video would pin the *unspoken* version of a name in
   the shared cache for as long as hits keep extending it. Hence the observed wrapper above and
   the rule in §2.9: a render with any TTS fallback (or with `tts_probe=false`) is delivered but
   **not cached**. `yarim_tun` never calls `speak_name` (its audio is fixed: the name is drawn,
   not spoken) — 0 calls and 0 fallbacks is cacheable.
9. **`PATH` ffmpeg vs `settings.ffmpeg_binary`.** The libx264 probe checks
   `settings.ffmpeg_binary`; the engine runs whatever `ffmpeg` is first on `PATH`. The child env
   therefore puts `dirname(shutil.which(settings.ffmpeg_binary))` **first** on `PATH` (§2.8
   step 6), so the probed binary is the one the engine runs.
10. **Photo facts** (`photo.py`): `PhotoRefused` reasons are `too_large` (> 20 MB), `not_an_image`
    (Pillow cannot open it — this includes HEIC, there is no `pillow-heif`) and `too_small`
    (shorter side < 160 px). No face found (or no OpenCV) is **not** a refusal: the crop silently
    falls back to the upper centre. `MAX_IMAGE_PIXELS = 40 M`, so Pillow only *warns* between 40
    and 80 MP; the child's `RLIMIT_AS` is the real bound (a `MemoryError` is a refunded
    `render` failure).

### §2.3 Template catalogue (`catalogue.py`, CORE-PLATFORM)

The catalogue is **product data only**. Engine facts (version, languages, photo slot) come from
the host offer (§2.5), never from here.

```python
TEMPLATE_ID_PATTERN: Final = re.compile(r"^[a-z][a-z0-9_]{1,23}$")   # fits callback data
VIDEO_LANG_PATTERN: Final = re.compile(r"^[a-z]{2}$")                 # engine language codes
CtaPosition = Literal["top", "bottom"]        # re-exported from bayram.cta.copy

@dataclass(frozen=True, slots=True)
class TemplateEntry:
    id: str                          # the engine's Template.id
    order: int                       # carousel/gallery position, 1-based
    titles: Mapping[str, str]        # exactly "uz_latn","uz_cyrl","ru","en"
    captions: Mapping[str, str]      # per VIDEO language ("uz","ru"); each contains "{name}" once
    cta_position: CtaPosition        # where the CTA band sits on THIS template (§2.6)
    sample_names: Mapping[str, str]  # per video language: the name drawn on the preview

CATALOGUE: Final[tuple[TemplateEntry, ...]]            # sorted by order
DEFAULT_CAPTIONS: Final[Mapping[str, str]]             # for a video language a template lacks
def entry(template_id: str) -> TemplateEntry | None    # applies TEMPLATE_ID_PATTERN first
def caption_for(entry: TemplateEntry, lang: str) -> str   # entry.captions[lang], else DEFAULT_CAPTIONS[lang], else DEFAULT_CAPTIONS["uz"]
```

**A new template = one `TemplateEntry`.** Nothing else in product code changes. The tests pin
shape (four titles, `{name}` exactly once per caption, unique order, id pattern, no ASCII or
curly apostrophe in uz_latn strings), never the exact set of ids, so adding an entry needs no
test edit.

| order | id | uz_latn | uz_cyrl | ru | en | cta |
|---|---|---|---|---|---|---|
| 1 | `qorbobo` | Qorboboning oltin daftari | Қорбобонинг олтин дафтари | Золотая книга Деда Мороза | Grandfather Frost's golden book | bottom |
| 2 | `qorqiz` | Ayozli deraza | Аёзли дераза | Морозное окно | The frosted window | bottom |
| 3 | `bughujon` | Bugʻujonning birinchi parvozi | Буғужоннинг биринчи парвози | Первый полёт оленёнка | Bugʻujon's first flight | bottom |
| 4 | `chaqqon` | Chaqqon va yoʻqolgan yorliq | Чаққон ва йўқолган ёрлиқ | Шустрик и потерянная бирка | Chaqqon and the lost gift tag | bottom |
| 5 | `yarim_tun` | Yarim tun: osmondagi ism | Ярим тун: осмондаги исм | Полночь: имя в небе | Midnight: your name in the sky | bottom |
| 6 | `mahalla` | Mahalla radiosi | Маҳалла радиоси | Радио махалли | Mahalla radio | bottom |

**Why `bottom` for all six.** A contact sheet of the sample renders (8 frames per template,
2026-12-09) shows character heads and ears near the top edge (Qorbobo's donkey, the reindeer's
antlers) and the Yarim Tun countdown caption at about y=70. Everything the engine draws at the
bottom ends by about y=1130 (hook captions at y=1060–1100, the end card's handle at 1060 and
footer at 1112). The band occupies y ≥ 1196 (§2.6), below all of it. A template whose scene needs
the band at the top flips `cta_position` in its entry; nothing else changes.

Captions (the `sendVideo` caption, research §5.5; `{name}` is always nominative, set off by
punctuation, never inflected):

| id | `uz` | `ru` |
|---|---|---|
| `qorbobo` | Qorbobodan tabrik! 🎅 {name}, bu video — senga! | Поздравление от Деда Мороза! 🎅 {name}, это видео — тебе! |
| `qorqiz` | Qorqizdan tabrik ❄️ {name}, bu video — sizga! | Поздравление от Снегурочки ❄️ {name}, это видео — вам! |
| `bughujon` | Bugʻujondan tabrik! 🦌 {name}, osmonga qara! | Поздравление от оленёнка! 🦌 {name}, посмотри на небо! |
| `chaqqon` | Chaqqondan tabrik! 🎁 {name}, sovgʻang topildi! | Поздравление от Шустрика! 🎁 {name}, твой подарок нашёлся! |
| `yarim_tun` | {name}, Yangi yilingiz muborak boʻlsin! 🎆 | {name}, с Новым годом! 🎆 |
| `mahalla` | Diqqat, eʼlon! 📢 {name}, bu tabrik — sizga! | Внимание, объявление! 📢 {name}, это поздравление — вам! |
| `DEFAULT_CAPTIONS` | {name}, Yangi yilingiz muborak boʻlsin! 🎄 | {name}, с Новым годом! 🎄 |

`sample_names`: `{"uz": "Kamola", "ru": "Камила"}` for every template (the owner may vary them
per entry).

### §2.4 Settings, policy and the price switch (`config.py`, `policy.py`, CORE-PLATFORM)

Domain settings go on `DomainSettings` next to the `newyear_*` card fields, so bot, worker and
webapi read the same `BAYRAM_*` variables. **They must be mirrored by hand into
`/etc/bayram/webapi.env`** (the D19 failure mode). Each gets a `#:` comment, and
`tests/test_domain_settings.py` `_DOMAIN_FIELDS` gains them.

| setting | type / default | meaning |
|---|---|---|
| `namevideo_enabled` | `bool = False` | Kill switch, **off by default**. Off ⇒ the feature is **invisible** on every surface (§2.13): no menu button, no header link, no landing/home tile, the API answers 503 `video_unavailable` (templates list empty; previews and "send to my chat" refused; an owner's status read of a finished video stays), the worker refuses queued jobs and does not upload a `done` row (`delivery_error = "disabled"`). |
| `namevideo_per_day` | `int = 1`, `ge=1, le=20` | Free videos per Telegram account per UTC day (owner decision 1). |
| `namevideo_price_credits` | `int = 0`, `ge=0` | **The price switch.** `> 0` makes `resolve_name_video_policy` log ERROR ("name-video pricing is not implemented — NEW_YEAR_NAME_VIDEO_SPEC §2.4") and return `enabled=False`. **No validator refuses boot.** |
| `namevideo_extra_price_minor` | `int = 500_000`, `ge=0` | **§10.** The price of every video after the free ones of the day, in minor units (tiyin) like `single_song_price_minor`. `0` = extras disabled: the cap refusal of §4.5 as before. |
| `namevideo_retention_days` | `int = 30`, `ge=1, le=365` | Rendered files and request rows are purged after this many days (§3.2). |
| `namevideo_max_backlog` | `int = 4`, `ge=1, le=50` | Global admission control over `queued`+`rendering` rows (§2.8). |
| `namevideo_root` | `str = ""` | The host asset root (§2.5). Empty ⇒ `$BAYRAM_NEWYEAR_ROOT` if set, else `<cwd>/var/newyear`. **Production sets it absolute** (`/srv/bayram/var/newyear`) in `bot.env` **and** `webapi.env`, because the units have different working directories. Resolved by `policy.namevideo_root(settings) -> Path`. |

Worker-only settings go on `Settings` beside `newyear_render_timeout_s`:

| setting | default | bounds / notes |
|---|---|---|
| `namevideo_render_timeout_s` | `240` | `ge=60, le=900`. Engine render (≈5–15 s) + TTS (≤ 40 s rate-limit wait, `tts.MAX_WAIT_S`) + the CTA overlay re-encode (≈10–25 s at `-threads 1`) + poster/thumb, with headroom. |
| `namevideo_slot_wait_s` | `180` | `ge=5, le=600`. Sized to the backlog: with `namevideo_max_backlog=4` and one render ≈ 20–45 s, the fourth waiter needs ≈ 3 renders' time, and cards share the same semaphore. At 90 s the tail of a full backlog would fail `timeout` on the busiest night. |
| `namevideo_tts_api_key` | `str = ""` | **Comma-separated** Gemini keys (one or more), passed to the child as `BAYRAM_GEMINI_TTS_API_KEYS` (§2.2 fact 1). Env `BAYRAM_NAMEVIDEO_TTS_API_KEY`. Type `str` like `gemini_api_key` (the module has no `SecretStr` fields). **Added to `VENDOR_SECRET_FIELDS`**: the name must end in `_api_key` because `tests/test_admin/test_settings_and_boot.py` asserts *set equality* between that tuple and every field matching `(?:^|_)(?:key\|api_key\|…)$` — a field named `…_api_keys` would not match and listing it would fail that test. Empty ⇒ only `gemini_api_key` is passed (as `BAYRAM_GEMINI_API_KEY`); both empty ⇒ TTS fails soft and every video uses the fixed line (logged once at WARNING by the job, never per render). A `BAYRAM_GEMINI_API_KEYS` line in `bot.env` does **nothing** (settings ignore unknown vars and `BAYRAM_ENV_FILE` never reaches `os.environ`). |
| `namevideo_tts_cache_days` | `0` | `ge=0, le=365`. `> 0` enables the TTS-cache sweep (§3.2). **0 in code** so a developer's local worker can never delete the template agent's build cache; production sets `30` (`docs/deployment/04-release.md`, §9 Q4). |

There is **no** separate concurrency setting: name videos share the cards' render semaphore
(`AppContainer.card_slots`, sized by `newyear_render_concurrency`, default 1), so at most one
heavy render (card or video) runs at a time on the 2-vCPU host.

`policy.py` copies `bayram.cards.policy` exactly in shape:

```python
@dataclass(frozen=True, slots=True)
class NameVideoPolicy:
    enabled: bool = False; per_day: int = 1; price_credits: int = 0
    retention_days: int = 30; max_backlog: int = 4
    def __post_init__(self) -> None: ...     # ConfigError on per_day<1, price_credits<0, …
DEFAULT_NAME_VIDEO_POLICY: Final[NameVideoPolicy]
def resolve_name_video_policy(settings: object | None = None, *, host_ok: bool = True
                              ) -> NameVideoPolicy
    # enabled = settings.namevideo_enabled and host_ok and price_credits == 0
    # logs ERROR once per process per reason it forced enabled=False; never raises
def name_video_job_timeout_s(settings: object) -> int   # slot_wait + render_timeout + 60 (default 480)
def namevideo_root(settings: object | None = None) -> Path
class VideoCharge(StrEnum): FREE = "free"; PRICED = "priced"
def charge_for(policy: NameVideoPolicy) -> VideoCharge    # THE switch point
```

`host_ok` in the bot and worker is `probe_libx264(settings.ffmpeg_binary)` (the existing cards
probe; called once, result shared). In the webapi it is `True` (the worker re-checks). **The offer
(§2.5) is a second, independent gate**: an enabled policy with an empty offer still shows nothing.

### §2.5 Host assets, the offer, and preflight

**Layout under the root** (outside git; the engine's own layout plus one product folder):

```
<root>/plates/<template>/                    engine build input (stills, music)
<root>/masters/<template>/<version>/<lang>/  engine build output (static segments, audio)
<root>/tts-cache/                            engine TTS clips (fixed lines AND spoken names)
<root>/previews/                             PRODUCT: preview MP4/JPG + PREVIEWS.json (§2.7)
```

On this Mac the six masters are built in
`/Users/ai/Desktop/work/projects/hbd-bot-newyear/var/newyear`; local development points
`BAYRAM_NAMEVIDEO_ROOT` there. On the host the whole tree is copied (rsync) to
`/srv/bayram/var/newyear` before enabling (§9 R1). The worker needs read-write (TTS cache,
scratch), the bot and webapi read-only (previews, offer); `/srv/bayram/var` is already
`ReadWritePaths` for bot and worker, and `ProtectSystem=strict` leaves it readable for the webapi.

**The offer (`offer.py`, light).** What this host can render right now:

```python
@dataclass(frozen=True, slots=True)
class PreviewFiles: mp4: str; jpg: str           # file names inside <root>/previews/
@dataclass(frozen=True, slots=True)
class OfferedTemplate:
    entry: TemplateEntry
    version: str                                  # engine Template.version, from the manifest
    languages: tuple[str, ...]                    # offered languages, engine order
    takes_photo: bool
    previews: Mapping[str, PreviewFiles]          # one per offered language
@dataclass(frozen=True, slots=True)
class Offer:
    templates: tuple[OfferedTemplate, ...]        # catalogue order
    def get(self, template_id: str) -> OfferedTemplate | None
    def neighbours(self, template_id: str) -> tuple[str, str]   # wraps; over OFFERED ids only
EMPTY_OFFER: Final[Offer]
class OfferReader:
    def __init__(self, root: Path, *, clock: Callable[[], float] = time.monotonic,
                 ttl_s: float = 60.0) -> None
    def current(self) -> Offer        # sync, cheap; re-reads at most every ttl_s; NEVER raises
```

A template is offered **iff all** of these hold (checked by `OfferReader`, filesystem only):

1. it has a `TemplateEntry` in `CATALOGUE`;
2. `<root>/previews/PREVIEWS.json` parses (schema below) and has an entry for it;
3. `<root>/plates/<id>/` is a directory;
4. for each language in the manifest entry: `<root>/masters/<id>/<version>/<lang>/` is a
   directory containing at least one `*.mp4`, **and** both preview files for that language
   exist in `<root>/previews/`. Languages that fail are dropped; a template with no language
   left is not offered.

Any exception (missing root, bad JSON, permissions) yields `EMPTY_OFFER` and one WARNING per
process (`namevideo.offer.unreadable`, with the exception type only). **A missing or half-built
template is therefore invisible, never an error.** The reader is constructed once per process
(bot, webapi, worker) with `namevideo_root(settings)`.

**`PREVIEWS.json`** (written only by the previews CLI, §2.7):

```json
{"schema": 1,
 "generatedAt": "2026-12-09T10:00:00Z",
 "templates": {
   "qorbobo": {"version": "v1", "languages": ["uz", "ru"], "takesPhoto": true, "speaksName": true,
               "previews": {"uz": {"mp4": {"file": "qorbobo-v1-uz-1a2b3c4d.mp4", "sha256": "…", "bytes": 912345},
                                   "jpg": {"file": "qorbobo-v1-uz-1a2b3c4d.jpg", "sha256": "…", "bytes": 61234}},
                            "ru": {…}}}}}
```

`version`, `languages` and `takesPhoto` are copied from the engine's `TEMPLATES` at generation
time; that is how light code learns engine facts without importing the engine. `speaksName` is
observed while rendering the preview (the `speak_name` wrapper saw ≥ 1 call; `yarim_tun` is
`false`) and only changes copy (§4.4, §6.3): a template that does not speak the name must not be
advertised as "spoken". `OfferedTemplate` gains `speaks_name: bool` (missing in an older
manifest ⇒ `true`). File names are
`<id>-<version>-<lang>-<sha256[:8]>.<ext>`, so a regenerated preview gets a new URL and the
`immutable` cache header stays honest. `OfferReader` validates every file name against
`^[a-z][a-z0-9_]{1,23}-[A-Za-z0-9.]{1,16}-[a-z]{2}-[0-9a-f]{8}\.(mp4|jpg)$` (the version part is
the engine's free-form `Template.version`, not assumed to be `v<digits>`; a version containing
`-` or `/` is reported by preflight as `"unsupported version string"` and not offered).

**Preflight (`preflight.py`, heavy, CORE-ENGINE).** `python -m bayram.namevideo.preflight
--root R --json` prints one JSON object: `{"templates": [{"id", "engineVersion",
"manifestVersion", "languages", "takesPhoto", "inCatalogue", "offered", "problems": [...]}]}`
with problems such as `"master missing: uz"`, `"manifest version v1 != engine v2"`, `"not in
catalogue"`, `"preview missing: ru"`. Exit 0 always (it reports, it does not gate). The worker
runs it once in its `startup` hook as a child process (30 s timeout, `asyncio` subprocess, never
raises), logs `namevideo.preflight` at INFO with the offered ids, and at ERROR for each problem.
The **render child** independently refuses a version mismatch (§2.10), so a stale manifest can
never produce a broken file; it produces a refunded `unavailable` failure instead.

### §2.6 The CTA band (`bayram.cta`, CORE-ENGINE)

**Copy (`copy.py`, light).**

```python
SITE: Final[str] = "bayrambot.uz"
HANDLE: Final[str] = bayram.watermark.WATERMARK_HANDLE        # "@bayram_uzbot", one source
CtaPosition = Literal["top", "bottom"]
CtaLocale = Literal["uz_latn", "uz_cyrl", "ru", "en"]
CALL: Final[Mapping[CtaLocale, str]]
def second_line() -> str                                      # f"{SITE}  ·  {HANDLE}"
def cta_locale_for_video(lang: str) -> CtaLocale              # "ru" -> "ru"; anything else -> "uz_latn"
CTA_REVISION: Final[int] = 1
    # bump on ANY change to the band's copy, drawing or geometry. It is part of the name-video
    # cache key (§2.8 step 6), so a Q2 wording change or a flipped cta_position never serves an
    # old band from the shared cache (whose expiry hits keep extending). The cards' cache is
    # keyed by RENDERER_VERSION instead: a test pins the pair (RENDERER_VERSION, CTA_REVISION)
    # == (2, 1), so bumping one forces a look at the other.
```

| locale | `CALL` (line 1, gold, bold) | line 2 (white) |
|---|---|---|
| uz_latn | Siz ham yuboring! | bayrambot.uz · @bayram_uzbot |
| uz_cyrl | Сиз ҳам юборинг! | bayrambot.uz · @bayram_uzbot |
| ru | Отправьте и вы! | bayrambot.uz · @bayram_uzbot |
| en | Send one too! | bayrambot.uz · @bayram_uzbot |

Formal address on purpose: the viewer of a forwarded video is the *recipient*, often an elder
("Hilola opa", "Ustozim"). The owner's informal draft ("Sen ham yubor" / "Отправь и ты") is one
edit away (§9 Q2). The handle is the watermark constant, so the band, the song watermark and
the engine's end card can never advertise different bots.

**Drawing (`band.py`, PIL).**

```python
def band_height(width: int) -> int                  # round(width * 0.117): 84 px at 720, 126 at 1080
def draw_band(width: int, *, locale: CtaLocale, position: CtaPosition) -> Image.Image
    # RGBA, width x band_height(width)
def band_layer(size: tuple[int, int], *, locale: CtaLocale, position: CtaPosition,
               max_height: int | None = None) -> Image.Image
    # RGBA full frame, transparent except the band at the top or bottom edge
```

- **Background:** a vertical gradient from `rgba(6, 8, 20, 0.0)` on the inner edge to
  `rgba(6, 8, 20, 0.62)` on the frame edge (a scrim, not a box), so it reads on snow and on night
  sky alike.
- **Text:** Montserrat from the cards' vendored fonts (`bayram.cards.fonts.face("montserrat")`,
  variable weight via `AXIS_NAMES`; `alias_for_drawing` for ʻ/ʼ, `LayoutEngine.BASIC`). Line 1
  bold 700 in gold `(255, 214, 120)`, line 2 600 in `(236, 236, 244)`, both centred, sizes as a
  fraction of the band height (≈0.30 and ≈0.24), with a 2 px dark shadow. Each line is shrunk to
  fit 90 % of the width, never wrapped.
- **No emoji, no logo image** (the host has no colour-emoji font; Pillow draws text only).
- `max_height` lets the cards cap the band to their safe margin (below). **Compact mode:** when
  the cap makes the band shorter than its natural height, draw **one** line only —
  `second_line()` in white 700 at ≈ 0.44 of the band height (≈ 36 px at the cards' 81 px), still
  shrink-to-fit 90 % of the width. Two lines at the ≈ 0.30/0.24 fractions would be 24 px and
  19 px on a 1080-wide card — about 6–8 px once Telegram shows the card ~360 px wide, i.e.
  unreadable. Videos (720 wide, uncapped 84 px) keep both lines.
- Pure and deterministic: the same arguments give byte-identical pixels (pinned by a test).

**The video overlay pass (`overlay.py`).** The engine assembles its output by stream copy, so the
band cannot be injected into its segments without editing it. The product therefore re-encodes
the finished video **once**, in the render child, right after `render()`:

```python
def overlay_argv(src: Path, band_png: Path, out: Path, *, y: int, ffmpeg_binary: str) -> list[str]
def apply_band(src: Path, out: Path, *, locale: CtaLocale, position: CtaPosition,
               ffmpeg_binary: str, workdir: Path, timeout_s: float) -> None
```

```
<ffmpeg> -hide_banner -loglevel error -y -i <src> -i <band.png>
  -filter_complex "[0:v][1:v]overlay=0:<y>:format=auto[v]"
  -map "[v]" -map "0:a?" <ENCODE_ARGS without "-an"> -threads 1
  -c:a copy -movflags +faststart <out>
```

- `<y>` is `0` for `top` and `HEIGHT - band_height(WIDTH)` (1196) for `bottom`.
- `ENCODE_ARGS` is imported from `bayram.newyear.video` and filtered (`"-an"` removed, because
  the output keeps the master audio). Using the engine's encoder settings keeps the output in
  the same codec/profile/pixel format family the engine validated, and a re-sync that changes
  `ENCODE_ARGS` flows through automatically.
- The band stays for the whole duration (a single still input repeats, `eof_action=repeat`
  default). Audio is stream-copied, never re-encoded.
- Spawned with `preexec_fn` = Linux `PR_SET_PDEATHSIG(SIGKILL)` (the cards `_die_with_parent`
  pattern), stdout/stderr to `DEVNULL`, a timeout; a non-zero exit raises `OverlayError` with
  no ffmpeg text.

**Cards get the band too (CORE-ENGINE, cards render path).** Cards draw every frame in Pillow, so
there is no extra encode: the band is alpha-composited onto each frame before it is written.

- `bayram.cards.render_spec.CardSpec` gains `cta: bool = False` as its **last** field (a default,
  so the 8 existing `CardSpec(...)` constructions in `tests/` keep compiling; encode always
  writes it, `_KEYS` widened, decode refuses a missing key or a non-bool). The worker job
  (`runtime/newyear_job.py`, the single `CardSpec(...)` construction in `_produce`) passes
  `cta=True` explicitly. `bayram.cards.previews` passes `cta=False` explicitly: **gallery
  previews stay unbranded** (owner decision 5), and `previews --check` stays green.
- `bayram.cards.render` gains one private helper, `_branded(frame, layer)`, applied wherever a
  frame leaves the recipe: in `_stream` onto every frame **before** `tobytes()` and before the
  poster callback (so the MP4, the JPG still, the hold frames and the GIF made from the MP4 all
  carry it), **and** in `layout()` on the poster frame — so the cards unit tests can pixel-check
  the band without ffmpeg. The layer is built once per render: `band_layer(CANVAS,
  locale=spec.locale, position="bottom", max_height=81)` (81 px = the 6 % safe margin of 1350;
  compact single-line mode). Band text is drawn by `bayram.cta`, not recorded as a `TextBox`, and
  lives entirely inside the bottom 6 % margin, so the §7.1 cards geometry test (every recorded
  text box inside the margin) still holds and card text (which ends at y ≤ 1269) is never
  covered.
- `bayram.cards.catalogue.RENDERER_VERSION` goes `1 → 2`, so every cached card render hash
  changes and no unbranded card is served from cache. `PREVIEW_VERSION` stays `1` (previews are
  unchanged and need no regeneration).
- The cards render child gains a stage name `cta` for the one-line failure report.

### §2.7 Previews (`previews.py`, CORE-ENGINE)

```
python -m bayram.namevideo.previews --root R [--template ID …] [--lang uz|ru …]
                                    [--speak] [--check] [--sheet DIR]
```

- For each offered-or-buildable template (catalogue ∩ engine `TEMPLATES` ∩ built master) and
  each of its languages: call `render(root, id, lang, entry.sample_names[lang], tmp/raw.mp4)`
  with **no photo**, apply the band (`entry.cta_position`, `cta_locale_for_video(lang)`), then
  encode the preview: `-vf scale=360:640:flags=lanczos -c:v libx264 -preset slow -crf 30
  -pix_fmt yuv420p -c:a aac -b:a 96k -movflags +faststart`, at most **1.5 MB** per MP4 (the CLI
  raises crf by 2 up to 36 until it fits, else fails that preview). The JPG poster is the frame
  at `duration - 1.5 s` (the end card, with the sample name and the band), 360×640, q82.
- **No TTS by default.** The CLI runs the engine with the three `BAYRAM_GEMINI_*` variables
  removed from `os.environ`, so `speak_name` fails soft and the preview uses the template's fixed
  line (free, deterministic). `--speak` keeps them (12 TTS calls for 6 templates × 2 languages;
  each is cached in `tts-cache`). **The build teams must not run `--speak`** (§1 paid-call
  rule); the owner runs it on the host before launch. Note: a sample name already in the
  root's `tts-cache` is spoken even without keys (the cache is read before any key lookup) —
  free, and fine.
- The CLI installs the same `speak_name` wrapper as the render child (§2.10 step 3) and writes
  `speaksName` = "at least one call was observed" into the manifest (a fallback still counts as
  a call: the template *would* speak the name).
- Writes `<root>/previews/<id>-<version>-<lang>-<sha8>.{mp4,jpg}`, deletes that template's older
  preview files, and rewrites `PREVIEWS.json` atomically (`tmp` + `replace`). `--check` re-hashes
  and fails on drift, a missing file or the size budget; it never encodes.
- `--sheet DIR` also writes one contact sheet per template (8 frames, 180×320 each) so a human
  can eyeball that the band covers no face or name (§9 R6).
- Previews live **outside git** under the root, because masters do and the template agent keeps
  changing them. The bot uploads them once per process and caches the `file_id` (§4.4); the
  webapi serves them (§5.3). They are not copied into `webapp/public`.

### §2.8 The single entry point and the worker job

**Entry point (`service.py`, CORE-PLATFORM).** Bot and web call one function; cap, cache and
in-flight logic exist once.

```python
@dataclass(frozen=True, slots=True)
class VideoPorts:
    repo: NameVideoRepo                    # §2.11
    budget: VideoBudgetStore | None        # None => unwired (dev): no cap
    queue: VideoQueue
    moderator: CardTextModerator           # bayram.cards.text (the cards' DenylistModerator)
    offer: Callable[[], Offer]             # OfferReader(root).current
    clock: Callable[[], datetime]

@dataclass(frozen=True, slots=True)
class PhotoUpload: data: bytes; mime: str  # already read; never logged

@dataclass(frozen=True, slots=True)
class VideoRequest:
    owner_key: str                         # "tg:<id>" (bayram.cards.wire.owner_key_for_telegram)
    telegram_user_id: int
    channel: Literal["bot", "web", "miniapp"]
    template_id: str; lang: str | None     # None => default_lang_for(ui_language, offered)
    recipient_raw: str
    photo: PhotoUpload | None
    ui_language: Language
    deliver_chat_id: int | None; progress_message_id: int | None

@dataclass(frozen=True, slots=True)
class VideoTicket: video_id: UUID; cached: bool; status: str

class VideoRefusalCode(StrEnum):
    DISABLED="disabled"; UNKNOWN_TEMPLATE="unknown_template"; UNKNOWN_LANG="unknown_lang"
    NAME="name"; PHOTO="photo"; DAILY_LIMIT="daily_limit"; BUSY="busy"
    RESENT_RECENTLY="resent_recently"; QUEUE_FULL="queue_full"; UNAVAILABLE="unavailable"
    PRICED="priced"
@dataclass(frozen=True, slots=True)
class VideoRefusal:
    code: VideoRefusalCode
    reason: str | None = None              # NameRefusal value or PhotoProblem value
    limit: int | None = None; resets_at: datetime | None = None
    video_id: UUID | None = None           # BUSY / RESENT_RECENTLY

def default_lang_for(ui_language: Language, languages: Sequence[str]) -> str
    # RU -> "ru" if offered; UZ_LATN/UZ_CYRL -> "uz" if offered; else languages[0]
async def request_video(req: VideoRequest, ports: VideoPorts, policy: NameVideoPolicy
                        ) -> VideoTicket | VideoRefusal          # never raises
```

Order inside `request_video` (the cards' order, with the shared cache inserted):

1. **Enabled?** Else `DISABLED`.
2. **Offered?** `ports.offer().get(template_id)`; missing → `UNKNOWN_TEMPLATE`. `lang` (or the
   default) not in its `languages` → `UNKNOWN_LANG`.
3. **Charge.** `charge_for(policy)`; `PRICED` is unreachable in v1 but handled.
4. **Name.** `clean_name(recipient_raw, field="recipient")` (rules 1–5 of
   `NEW_YEAR_CARDS_SPEC §2.5`: 2–24 code points, ≤ 4 words, letters only, no links, one script),
   then `moderator.allows` → else `NAME(reason)`. Then **predict the engine's spelling**:
   `wire.engine_display(name.text) -> str | None` = `resolve_name(text,
   candidate_order=(NameStrategy.CANONICAL,), ui_language=Language.UZ_LATN)`'s
   `.value.display` (light: `bayram.names` + `bayram.contracts`; §2.2 fact 7). `None` (the
   engine's own name rules would refuse it) → `NAME(bad_chars)` now, instead of a refunded
   late failure. The predicted display is what is stored as `recipient_name`, hashed into the
   cache key, put in the spec and shown in the caption. (Font coverage and per-template fit are
   still checked only in the child.)
5. **Photo.** If the template does not take a photo, the photo is **dropped** (the UIs never
   offer it; the API ignores it). Otherwise `photo_intake.check(data, mime)` →
   `PhotoProblem.{TOO_LARGE, NOT_AN_IMAGE, UNSUPPORTED_TYPE}` → `PHOTO(reason)`. Checks: `len ≤
   MAX_PHOTO_BYTES = 6 * 1024 * 1024`, `len ≥ 1 KiB`, `mime ∈ {image/jpeg, image/png,
   image/webp}` and the magic bytes agree (`FF D8 FF`; `89 50 4E 47 0D 0A 1A 0A`; `RIFF????WEBP`).
   Decoding is left to the child (no PIL here); a photo that sniffs right but does not decode
   fails later as `photo` (refunded).
6. **Cache key** (name-only requests): `wire.cache_key(template_id, version, lang,
   cta_position, display)` = `sha256("nv1|{id}|{version}|{lang}|cta{CTA_REVISION}-{cta_position}|e{engine}|{display}")`
   hex, where `display` is the step-4 prediction, `CTA_REVISION` comes from
   `bayram.cta.copy` (§2.6) — so a changed band never serves an old band from the cache — and
   `engine` is `wire.engine_fingerprint()` (§2.9). `None` when a photo is present.
7. **In flight.** `repo.in_flight(owner_key)` → `BUSY(video_id)`. Before any cache path.
8. **Own resend** (name-only). `repo.find_owned_done(owner_key, cache_key, now)` finds this
   owner's unexpired `done` row for the same video **whose media row is shareable** (the media's
   `cache_key` equals the key too: the request row keeps its key even when the job stored the
   media unshared, e.g. after a TTS fallback, and such a render is never served again, not
   even to its owner) → with `deliver_chat_id`:
   `repo.claim_resend(video_id, now, min_gap_s=30)` (rowcount 0 → `RESENT_RECENTLY`), then a
   delivery-only enqueue. Return `VideoTicket(cached=True, status="done")`. **No budget claim**
   (they already have this video).
9. **Shared cache hit** (name-only). `repo.find_media(cache_key, now)` finds an unexpired shared
   media row → **budget claim** (a new video for this account counts toward the 1/day;
   `DAILY_LIMIT` on deny), then `repo.insert_done(NewVideo(...), media_id, now, expires_at)` which
   inserts the request row directly as `done` and extends the media row's `expires_at` to at
   least the new row's (`now + retention_days`). `Ok(None)` (in-flight index race) → refund,
   `BUSY`. Then a delivery-only enqueue when `deliver_chat_id` is set (enqueue `Err` → the row
   stays `done`, `delivery_error='network'`; the web can still show it). Return
   `VideoTicket(cached=True, status="done")`. Not subject to the backlog: nothing is rendered.
10. **Backlog.** `repo.backlog() ≥ policy.max_backlog` → `QUEUE_FULL`.
11. **Budget.** `budget.claim(owner_key, limit=policy.per_day, now)` → deny `DAILY_LIMIT(limit,
    resets_at)`; `Err` fails open with `budget_day_index=None` (logged), as cards.
12. **Insert** `queued` with the photo bytes on the row (`photo_bytes`, `photo_mime`,
    `has_photo`). `Ok(None)` → refund, `BUSY` (winner's id from a fresh `in_flight`).
13. **Enqueue** `queue.enqueue(video_id, deliver_chat_id, progress_message_id)`; `Err` →
    `mark_failed(video_id, "enqueue")` (which also drops the photo bytes), refund,
    `UNAVAILABLE`.

Log `namevideo.requested` with `video_id`, `template_id`, `lang`, `channel`, `cached`,
`has_photo`, `name_len`. **Never the name, never the cache key** (it is a dictionary-recoverable
hash of the name), never photo bytes or sizes beyond a bucket.

**Queue (`queue.py`).** `ArqNameVideoQueue(redis)` → `enqueue_job(NAME_VIDEO_JOB_NAME, payload,
_job_id=f"nvideo:{video_id}:{uuid4().hex[:8]}")`, `Result[None]`, never raises.

**Wire (`wire.py`).** `NAME_VIDEO_JOB_NAME = "render_name_video"`; payload `{"videoId": str,
"deliverChatId": int|null, "progressMessageId": int|null}` — **no name, no photo**;
`encode_job_payload`/`decode_job_payload`; `cache_key`; `ERASED_OWNER_KEY` reused from
`bayram.cards.wire`.

**The worker job** (`src/bayram/runtime/namevideo_job.py`, CORE-PLATFORM). Registration in
`runtime/jobs.py` `WorkerSettings.functions`: `func(render_name_video,
name=NAME_VIDEO_JOB_NAME, max_tries=1, timeout=name_video_job_timeout_s(settings),
keep_result=60)`, plus `__all__` and the name-equals-function assert, as cards.

Steps (`render_name_video(ctx, payload)`), each mirroring `render_newyear_card`:

1. **Load** `repo.get(video_id)`. Missing, or `recipient_name IS NULL` (erased) → `{status:
   "gone"}`.
2. **Policy re-check** with `host_ok=ctx["newyear_host_ok"]` (the existing libx264 probe
   result). Disabled and not `done` → failure `disabled`.
3. **`done`** → skip to step 8 (resend / shared-cache delivery / "send to my chat").
4. **Offer re-check.** The worker's own `OfferReader` must still offer `(template_id, lang)`;
   else failure `unavailable`.
5. **Slot.** `await asyncio.wait_for(container.card_slots.acquire(), namevideo_slot_wait_s)` —
   **the cards' semaphore**, so cards and videos never render at the same time. Timeout →
   failure `timeout`. Released in `finally`.
6. **Mark rendering** (conditional `WHERE status='queued' AND recipient_name IS NOT NULL`;
   rowcount 0 → release, no-op). Then render:
   - Scratch `var/workspace/namevideo/<video_id>/` (not UUID-named at the top level, so the
     generic workspace sweep ignores it; §3.2 sweeps it), plus `<scratch>/tmp/` created before
     the spawn (it is the child's `TMPDIR`). Write `spec.json` (§2.10) and, when the row has
     photo bytes, `photo.<ext>` — both via `asyncio.to_thread`.
   - **`has_photo` but `get_photo` returns `None`** (the §3.2 safety net or an erasure cleared it
     while the row sat `queued`, e.g. after a long Redis/worker outage) → failure `photo`,
     reason `expired`, refunded. **Never** render such a row without its photo: the customer
     asked for a video with a face.
   - **Drop the photo from the database now**: `repo.clear_photo(video_id)` (sets
     `photo_bytes = NULL`, keeps `has_photo`). From here the only copy is in the scratch dir.
   - Run the child with `run_namevideo_child(spec, out, env=…, timeout_s=…)`, a copy of
     `run_card_child` that takes `env` and the module name: `asyncio.create_subprocess_exec(
     sys.executable, "-m", "bayram.namevideo.render_child", "--spec", f, "--out", d,
     start_new_session=True, env=child_env, stdin/stdout=DEVNULL, stderr=PIPE)`, `wait_for`
     with `namevideo_render_timeout_s`; on `TimeoutError` **and** `CancelledError`:
     `os.killpg(SIGKILL)`, `await shield(proc.wait())`, re-raise.
   - `child_env` is built from scratch, **not inherited**: `PATH` = the directory of
     `shutil.which(settings.ffmpeg_binary)` (when it resolves) **prepended** to the worker's
     `PATH` (§2.2 fact 9), `LANG=C.UTF-8`, `HOME`, `TMPDIR=<scratch>/tmp`,
     `PYTHONDONTWRITEBYTECODE=1`, `OMP_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1` (numpy/OpenCV
     thread pools reserve address space that the child's `RLIMIT_AS` counts),
     `BAYRAM_NEWYEAR_ROOT=<root>`, and — only when set —
     `BAYRAM_GEMINI_TTS_API_KEYS=<namevideo_tts_api_key>` and
     `BAYRAM_GEMINI_API_KEY=<gemini_api_key>`. Secrets travel in the environment of a child we
     own, never on argv; the env is never logged.
   - Exit 0 → read `result.json` (§2.10); `storage.put` `video.mp4`, `poster.jpg`, `thumb.jpg`
     under `namevideo_key(media_id, name)` with a fresh `media_id = uuid4()`.
   - **Shareability** (§2.9): the media row gets the request's `cache_key` **only if**
     `not photo_used and display_matches and tts_probe and tts_fallbacks == 0`; otherwise
     `cache_key = NULL` (delivered to this customer, never reused). A fallback render logs
     `namevideo.tts_fallback` (INFO, `video_id`, `template_id`, `lang` only) — this is the R3
     metric.
   - `repo.complete(video_id, NewMedia(...), now, expires_at=now + retention)` in **one
     transaction**: insert the media row (with the cache key decided above; on a unique
     conflict on `cache_key` — a concurrent render of the same name — insert with `cache_key =
     NULL` so the row stays valid but unshared), then the conditional update of the request row to
     `done` with `media_id`. Request rowcount 0 (erased mid-render) → roll back, return
     `Ok(False)`; the job then deletes the three objects it stored.
   - `finally`: `rmtree(scratch)` (photo, spec, outputs, engine temp) via `to_thread`, and
     `repo.clear_photo(video_id)` again (idempotent; covers the failure paths).
7. **Child failure mapping** from the sanitised stderr line (§2.10):
   `refused name <reason>` → failure `name` with `failure_reason=<reason>`;
   `refused photo <reason>` → `photo`; stage `version`/`offer` → `unavailable`; any other
   non-zero exit (including stage `size`, `cta`, `probe`, an OOM kill with no line) → `render`; a
   `storage.put` error → `storage`. Exit 0 with a missing or undecodable `result.json` →
   `render`.
8. **Delivery** (when `deliverChatId` is set): `bayram.bot.namevideo_delivery.deliver_video(
   ctx["bot"], row, media, storage=…, progress_message_id=…)` → `Ok(file_id)` →
   `repo.set_delivered(video_id, media_id, file_id, now)` (stores `tg_video_file_id` on the
   **media** row, `delivered_at` on the request row) / `Err(code)` →
   `repo.set_delivery_error`. **A delivery failure never changes `status`.**
9. **Failure path** (`timeout`, `render`, `storage`, `disabled`, `unavailable`, `name`,
   `photo`): `repo.mark_failed(video_id, code, reason, now)` (`status='failed'`,
   `expires_at = now + 1 day`, `photo_bytes = NULL`); refund if `budget_day_index` is set
   **and `mark_failed` returned `Ok(True)`** (the cards reaper fix: never refund a row someone
   else already settled); `deliver_failure(...)` when `deliverChatId` is set.
10. **Cancellation.** The whole body is wrapped in `except asyncio.CancelledError`, which runs the
    step-9 path with `timeout` under `asyncio.shield`, then re-raises. Stored objects not yet
    recorded by `complete` are deleted in the same shielded path (the cards "discard unrecorded
    files on cancel" fix).

Never raises anything but `CancelledError`; returns `{videoId, status}`.

**Container wiring.** `AppContainer` gains, in the defaulted tail before `profiles`
(`tests/test_runtime/test_purge_cron.py` pins the order): `namevideo_repo`, `namevideo_budget`,
`namevideo_offer: OfferReader | None`. Built beside the cards' fields; `card_slots` is reused.
`AppServices` gains the same three, defaulted `None`, filled in `AppContainer.services()`.

### §2.9 Caching

- **Shared cache, name-only.** Key
  `sha256("nv1|{id}|{version}|{lang}|cta{CTA_REVISION}-{position}|e{engine}|{predicted display}")`
  (step 6). `engine` = `wire.engine_fingerprint()`: the first 16 hex of a sha256 over every file
  of the installed `bayram.newyear` package (relative path + bytes; `__pycache__`/`*.pyc`
  skipped), read from disk via `importlib.util.find_spec`, **never imported**, cached per
  process; `"none"` when the package is absent. `Template.version` alone is not enough:
  `feat/new-year` changed loudness/ducking, Mahalla's line and the Uzbek voice after `da55526`
  while every template stayed `v1`, so a merge would otherwise keep serving the old audio from
  the shared cache. Bot, webapi and worker run one wheel, so they compute the same value. A hit needs a `name_video_media` row with that `cache_key` and `expires_at > now`.
  Any account may reuse it: the name, not the person, is what the video depends on, and on
  31 December the shared cache is what keeps a 2-vCPU host ahead of demand (research §5.3).
- **Never cached:** anything with a photo (`photo_used=true` media rows have `cache_key NULL`),
  failed renders, media whose request row was erased mid-render, **a render in which any
  `speak_name` call fell back to the fixed line** (TTS quota/outage — otherwise the unspoken
  version of a popular name would be pinned for as long as hits keep extending it; the next
  request for that name renders again and, once quota is back, gets cached properly), a render
  whose `tts_probe` is false, and a render whose engine display differed from the prediction
  (§2.2 facts 7–8).
- **Why the oracle is acceptable here and not for cards.** A shared hit answers instantly, which
  reveals that *someone* asked for that name in that template. For first names that is no
  information; the cards (two free-text names, sender + recipient) stay per-owner.
- **Telegram `file_id`** is stored on the media row after the first successful send, so every
  later delivery of that media (any account) is a send by `file_id`: no upload, no CPU. A
  `file_id` is valid only for the bot that received it; if Telegram rejects it (`400 wrong file
  identifier` / `file reference expired`, or the bot token changed), delivery clears it and
  re-uploads once from storage (§2.12).
- **Expiry.** Each hit extends the media row to at least `now + retention_days`; the purge
  deletes media only after it expires (§3.2), so a request row never points at a purged file.
- **TTS cache** is the engine's (one WAV per spoken name per voice). Retention in §3.2.
- **Previews** are cached by versioned, content-hashed file names on the web and by `file_id`
  in the bot.

### §2.10 The render child (`render_spec.py`, `render_child.py`, CORE-ENGINE)

`render_spec.py` (light) mirrors `bayram.cards.render_spec`:

```python
SPEC_FILE_NAME = "spec.json"; RESULT_FILE_NAME = "result.json"
VIDEO_NAME = "video.mp4"; POSTER_NAME = "poster.jpg"; THUMB_NAME = "thumb.jpg"
VIDEO_MAX_BYTES = 30 * 1024 * 1024      # Telegram bot upload limit is 50 MB
EXIT_OK = 0; EXIT_FAILED = 2

@dataclass(frozen=True, slots=True)
class VideoSpec:
    template_id: str; template_version: str; lang: str
    name: str                            # the predicted engine display (§2.8 step 4)
    photo_file: str | None               # file NAME inside the spec's directory, never a path
    cta_position: CtaPosition; cta_locale: CtaLocale
    ffmpeg_binary: str; root: str
def encode_spec(spec: VideoSpec) -> str; def decode_spec(text: str) -> VideoSpec   # exact key set

@dataclass(frozen=True, slots=True)
class RenderResult:
    photo_used: bool; duration_ms: int; width: int; height: int
    engine_key: str | None               # Rendered.key; diagnostic only, never logged
    display_matches: bool                # Rendered.display == spec.name (no name in the file)
    tts_probe: bool                      # the speak_name wrapper was installed
    tts_calls: int; tts_fallbacks: int   # speak_name calls / None returns seen by the wrapper
def encode_result(r: RenderResult) -> str; def decode_result(text: str) -> RenderResult

@dataclass(frozen=True, slots=True)
class ChildFailure: stage: str; template_id: str; detail: str
def parse_failure_line(stderr: bytes | str) -> ChildFailure | None
    # "<stage> <template_id|-> <ExceptionType>"  or  "refused name|photo <reason>"
    # stage/reason must match ^[a-z_]{1,32}$, template id TEMPLATE_ID_PATTERN; else None.
    # The literal first token "refused" is checked FIRST and is a reserved stage name: without
    # that, "refused name too_long_for_template" also matches the first shape ("name" is a
    # valid template id) and would be mapped to a generic `render` failure.
```

`python -m bayram.namevideo.render_child --spec F --out D` (heavy):

1. **Harden first** (cards `_harden_process`): `os.nice(10)`; on Linux `RLIMIT_AS` =
   **1.5 GiB** (the engine composes 720×1280 RGBA layers and may load OpenCV; ffmpeg inherits it).
   `sys.excepthook` and warnings silenced as in the cards child.
2. Decode the spec. **Version gate:** `TEMPLATES[spec.template_id].version ==
   spec.template_version` and `spec.lang in tpl.languages`, else stage `version` (→
   `unavailable`).
3. Install the TTS observer: if `bayram.newyear.tts` has a callable `speak_name`, replace the
   module attribute with a wrapper that calls the original, counts the call, counts a `None`
   return, and returns the original's result unchanged (`tts_probe=True`); else
   `tts_probe=False`. This reads the engine; it edits nothing on disk. Then
   `render(Path(spec.root), id, lang, spec.name, D/"raw.mp4", photo=<spec dir>/photo_file or
   None)`. `NameRefused` → write `refused name <reason>`; `PhotoRefused` → `refused photo
   <reason>`; a reason that does not match `^[a-z_]{1,32}$` is written as `invalid`.
   `display_matches = (rendered.display == spec.name)`.
4. `apply_band(D/"raw.mp4", D/"video.mp4", …)` (stage `cta`), then delete `raw.mp4`.
5. Probe duration with `ffprobe` (stage `probe`; binary = `ffmpeg_binary` with `ffmpeg` →
   `ffprobe` in its basename). Poster: frame at `max(0, duration - 1.5 s)` → `poster.jpg`
   720×1280 q85. Thumb: the same frame scaled to 180×320, q80, must be ≤ 200 KB (Telegram's
   thumbnail limit). `video.mp4` over `VIDEO_MAX_BYTES` → stage `size`.
6. Write `result.json` and exit 0.

**No traceback, no message, no name** ever reaches stderr: exactly one line, as in the cards
child. The engine's own exceptions carry stderr tails and names (`RenderError`, `NameRefused`'s
message); the child reports only their type or the refusal reason.

### §2.11 Cross-team interfaces (`ports.py`, frozen at the end of phase 0)

```python
VideoStatus = Literal["queued", "rendering", "done", "failed"]

@dataclass(frozen=True, slots=True)
class VideoRow:
    id: UUID; owner_key: str; telegram_user_id: int | None
    channel: Literal["bot", "web", "miniapp"]
    template_id: str; template_version: str; lang: str; ui_language: Language
    recipient_name: str | None            # None once erased
    cache_key: str | None; has_photo: bool
    status: VideoStatus; failure_code: str | None; failure_reason: str | None
    budget_day_index: int | None; media_id: UUID | None
    delivery_requested_at: datetime | None; delivered_at: datetime | None
    delivery_error: str | None
    finished_at: datetime | None; expires_at: datetime | None; created_at: datetime
    # photo bytes are deliberately NOT on the row type: only get_photo() returns them

@dataclass(frozen=True, slots=True)
class MediaRow:
    id: UUID; cache_key: str | None; template_id: str; template_version: str; lang: str
    photo_used: bool
    video_key: str; poster_key: str; thumb_key: str
    video_sha256: str; poster_sha256: str; thumb_sha256: str
    video_bytes: int; poster_bytes: int; thumb_bytes: int
    duration_ms: int; width: int; height: int
    tg_video_file_id: str | None; expires_at: datetime; created_at: datetime

@dataclass(frozen=True, slots=True)
class NewVideo:
    owner_key: str; telegram_user_id: int; channel: str
    template_id: str; template_version: str; lang: str; ui_language: Language
    recipient_name: str; cache_key: str | None
    photo: bytes | None; photo_mime: str | None; budget_day_index: int | None

@dataclass(frozen=True, slots=True)
class NewMedia:   # what complete() inserts; one StoredObject per file
    media_id: UUID; cache_key: str | None; template_id: str; template_version: str; lang: str
    photo_used: bool; video: StoredFile; poster: StoredFile; thumb: StoredFile
    duration_ms: int; width: int; height: int
@dataclass(frozen=True, slots=True)
class StoredFile: key: str; sha256: str; size_bytes: int

class NameVideoRepo(Protocol):
    async def insert(self, video: NewVideo) -> Result[UUID | None]: ...      # None => in-flight conflict
    async def insert_done(self, video: NewVideo, media_id: UUID, now: datetime,
                          expires_at: datetime) -> Result[UUID | None]: ...
    async def get(self, video_id: UUID) -> Result[VideoRow | None]: ...
    async def get_owned(self, video_id: UUID, owner_key: str) -> Result[VideoRow | None]: ...
    async def get_media(self, media_id: UUID) -> Result[MediaRow | None]: ...
    async def get_photo(self, video_id: UUID) -> Result[tuple[bytes, str] | None]: ...
    async def clear_photo(self, video_id: UUID) -> Result[None]: ...
    async def find_owned_done(self, owner_key: str, cache_key: str, now: datetime
                              ) -> Result[VideoRow | None]: ...
    async def find_media(self, cache_key: str, now: datetime) -> Result[MediaRow | None]: ...
    async def in_flight(self, owner_key: str) -> Result[UUID | None]: ...
    async def backlog(self) -> Result[int]: ...
    async def claim_resend(self, video_id: UUID, now: datetime, *, min_gap_s: int) -> Result[bool]: ...
    async def mark_rendering(self, video_id: UUID, now: datetime) -> Result[bool]: ...
    async def complete(self, video_id: UUID, media: NewMedia, now: datetime,
                       expires_at: datetime) -> Result[bool]: ...
    async def mark_failed(self, video_id: UUID, code: str, reason: str | None,
                          now: datetime) -> Result[bool]: ...    # True only if THIS call settled it
    async def set_delivered(self, video_id: UUID, media_id: UUID, file_id: str | None,
                            now: datetime) -> Result[None]: ...
    async def set_delivery_error(self, video_id: UUID, code: str, now: datetime) -> Result[None]: ...
    async def stuck(self, older_than: datetime, limit: int, *,
                    queued_older_than: datetime | None = None) -> Result[list[VideoRow]]: ...
        # exactly SqlNewYearCardRepo.stuck: `rendering` rows with updated_at < older_than, OR
        # `queued` rows with created_at < (queued_older_than or older_than) — a queued row whose
        # arq job was lost (Redis flush) must not hold the owner BUSY or the backlog forever.
    async def clear_media_file_id(self, media_id: UUID) -> Result[None]: ...   # §2.12 fallback
    async def expired_videos(self, now: datetime, limit: int) -> Result[list[VideoRow]]: ...
    async def expired_media(self, now: datetime, limit: int) -> Result[list[MediaRow]]: ...
    async def delete_video(self, video_id: UUID) -> Result[None]: ...
    async def delete_media(self, media_id: UUID) -> Result[None]: ...

class VideoQueue(Protocol):
    async def enqueue(self, video_id: UUID, deliver_chat_id: int | None,
                      progress_message_id: int | None) -> Result[None]: ...

class VideoBudgetStore(Protocol):     # identical in shape to bayram.cards.ports.CardBudgetStore
    async def claim(self, owner_key: str, *, limit: int, now: datetime) -> Result[BudgetVerdict]: ...
    async def refund(self, owner_key: str, *, day_index: int) -> Result[None]: ...
    async def peek(self, owner_key: str, *, limit: int, now: datetime) -> Result[BudgetVerdict]: ...
```

`BudgetVerdict` is imported from `bayram.cards.ports` (same semantics; not duplicated).

### §2.12 Bot delivery module (`src/bayram/bot/namevideo_delivery.py`, CORE-PLATFORM → BOT)

Runs in the **worker**; must not import `bayram.bot.handlers`. CORE-PLATFORM writes it complete
in phase 0 together with `src/bayram/bot/namevideo_callbacks.py` (§4.2), then hands it to BOT.

```python
async def deliver_video(bot: Bot, video: VideoRow, media: MediaRow, *, storage: Storage,
                        progress_message_id: int | None,
                        forget_file_id: Callable[[UUID], Awaitable[object]] | None = None
                        ) -> Result[str | None]
async def deliver_failure(bot: Bot, video: VideoRow, *, progress_message_id: int | None) -> None
```

`deliver_video`, in order:

1. `send_video(chat_id=video.telegram_user_id, video=<media.tg_video_file_id or
   BufferedInputFile(storage.get(video_key), filename="bayram-yangi-yil-tabrik.mp4")>,
   width=media.width, height=media.height, duration=round(duration_ms/1000),
   thumbnail=<BufferedInputFile(thumb bytes, "thumb.jpg")> (upload only), supports_streaming=True,
   caption=caption_for(entry, video.lang).format(name=html.escape(video.recipient_name)),
   parse_mode=HTML)`. **`sendVideo`, never `sendAnimation`**: the video has audio. Returns
   `message.video.file_id`. **Stale `file_id`:** if the send *by file_id* fails with a
   `TelegramBadRequest` (wrong file identifier, expired reference, a different bot token), the
   function calls `repo.clear_media_file_id(media.id)` (passed in as a callable, so the module
   stays free of `bayram.db`) and retries **once** by upload from storage; only that retry's
   error is returned. A missing storage object → `storage`.
2. Delete the progress message (swallow "not found").
3. Send `namevideo.after` (`{name}`, in `video.ui_language`) with `[🎬 button.namevideo_another
   (AGAIN template)] [⬅️ button.namevideo_close (CLOSE)]`. Neither message is tracked.

Errors map to `blocked` (403), `chat_not_found`, `bad_request`, `network`, `storage`; the job
records them and never changes `status`.

`deliver_failure` edits (or sends) the progress message into the copy for `failure_code`
(§4.7): `name` → `namevideo.failed.name` with `[🔁 retry (PICK template)]`; `photo` →
`namevideo.failed.photo` with the same button; `disabled`/`unavailable` →
`namevideo.unavailable`, no button; anything else → `namevideo.failed` with retry. Swallows its
own Telegram errors.

### §2.13 Hiding the cards when off, and visibility of the name videos

**Overrides `NEW_YEAR_CARDS_SPEC §2.6`** (that section is updated in the same change). Rule:
**when a feature is off, no always-visible surface mentions it.** "Always-visible" means the bot's
persistent reply menu and the website/Mini App chrome (header nav, landing section, Mini App home
tile). Direct URLs and old messages may still reach the feature and get the polite
`unavailable` answer; that is acceptable.

**Bot (BOT team).**

- `keyboards.py`: new frozen dataclass
  `MenuFeatures(newyear_cards: bool = False, name_videos: bool = False)` and constant
  `NO_SEASONAL_FEATURES = MenuFeatures()`. `main_menu_keyboard(language, features:
  MenuFeatures = NO_SEASONAL_FEATURES)` draws, top to bottom: `[menu.namevideo]` (only when
  `features.name_videos`), `[menu.newyear]` (only when `features.newyear_cards`), then the
  unchanged `[generate, balance]`, `[settings, help]`. With both off it is the pre-cards two-row
  menu. Docstring updated.
- `MENU_BUTTON_KEYS` keeps **all** keys (adds `MENU_NAMEVIDEO_LABEL_KEY = "menu.namevideo"`), so
  `MENU_LABELS` still claims a stale pinned press of either seasonal label in every state.
- `screens.menu_screen(language, *, is_first_time=False, features=NO_SEASONAL_FEATURES)` passes
  `features` through.
- `BotDeps.menu_features` (a property): `MenuFeatures(newyear_cards=<cards ports wired and
  cards policy enabled>, name_videos=<namevideo ports wired and policy enabled and the offer
  non-empty>)`. The offer part is read at each menu draw (`OfferReader.current()` is cached
  60 s), so a template rsynced onto the host appears without a restart.
- **Every** `menu_screen(...)` call passes `features=deps.menu_features`: `handlers/menu.py`
  (3 sites), `start.py`, `onboarding.py` (3), `edit.py`, `checkout.py`, `fallback.py`,
  `newyear.py` (`handle_close`), and the new `namevideo.py`. A new BOT test
  (`tests/test_bot/test_menu_features.py`) parses every `src/bayram/bot/**/*.py` (today all 11 sites are in `handlers/`, verified 2026-12-09) with `ast` and
  fails if any `menu_screen(` call lacks a `features=` keyword, or if `main_menu_keyboard(` is called anywhere but `screens.menu_screen`, so a future call site cannot
  silently draw the menu without the seasonal buttons (or with stale ones).
- `handle_menu_label`: `menu.newyear` / `menu.namevideo` pressed while the feature is off →
  `say(<newyear|namevideo>.unavailable)` **then** `present(menu_screen(…, features=…))`, which
  replaces the stale pinned keyboard with the current one.

**Website / Mini App (WEBAPI + WEBAPP).**

- WEBAPI: `GET /api/catalog` (`routers/catalog.py` `catalog_body`) gains
  `"features": {"newyearCards": bool, "nameVideos": bool}` — `newyearCards` =
  `container.newyear is not None and container.newyear.policy.enabled`; `nameVideos` =
  `container.namevideo is not None and policy.enabled and offer non-empty`. The catalog is
  already loaded once at boot by `AppContext`, so no new request is added.
- WEBAPP: `catalogSchema` gains `features` (zod, **optional with default
  `{newyearCards: false, nameVideos: false}`** so an older API keeps the links hidden).
  `Header.tsx` renders the `web.newyear.nav` link only when `catalog?.features.newyearCards`,
  and a `web.namevideo.nav` link only when `catalog?.features.nameVideos`. Landing and
  MiniAppHome sections for both features already hide on `enabled === false` (cards:
  `useNewYearPosters`); the name-video sections use the same pattern (§6.1).
- Tests: §7.3 (bot), §7.4 (webapi), §7.5 (webapp).

---

## §3 Persistence (CORE-PLATFORM)

### §3.1 Migration `0047`

File `migrations/versions/20261209_1200_0047_add_name_videos.py`, `revision="0047"`,
`down_revision="0046"`. House style as `0046`: long docstring, no app imports, literal
constants, `op.f()` names, **additive only** (three new tables, no lock on existing tables; rc
code runs unchanged against `0047`), and the downgrade drops all three with the PII they hold.
CHECK constraints are portable (`LIKE`, `length()`, `IN`; no regex), as `0046`.

**`name_video_media`** (model `src/bayram/db/models/name_video_media.py`, `TimestampMixin`):

| column | type | notes |
|---|---|---|
| `id` | uuid PK | also the storage folder |
| `cache_key` | `String(64)` null | unique index `ux_name_video_media_cache_key` (multiple NULLs allowed in both dialects); NULL for photo renders |
| `template_id` | `String(32)` not null | ck `length BETWEEN 2 AND 24` |
| `template_version` | `String(16)` not null | |
| `lang` | `String(8)` not null | ck `length = 2` |
| `photo_used` | bool not null | |
| `video_key`, `poster_key`, `thumb_key` | text not null | `namevideos/<id>/…` |
| `video_sha256`, `poster_sha256`, `thumb_sha256` | `String(64)` not null | the `/m/` ETag |
| `video_bytes`, `poster_bytes`, `thumb_bytes` | int not null | |
| `duration_ms`, `width`, `height` | int not null | |
| `tg_video_file_id` | text null | |
| `expires_at` | timestamptz not null | purge clock; extended on each shared hit |

Index `ix_name_video_media_expires_at`.

**`name_videos`** (model `src/bayram/db/models/name_video.py`):

| column | type | notes |
|---|---|---|
| `id` | uuid PK | |
| `owner_key` | `String(80)` not null | ck `LIKE 'tg:%'` |
| `telegram_user_id` | bigint null | indexed; NULLed on erasure |
| `channel` | `String(32)` | ck in (`bot`,`web`,`miniapp`) |
| `template_id`, `template_version`, `lang` | as above | |
| `ui_language` | `String(32)` | ck in the 4 locales |
| `recipient_name` | text null | **PII**; NULLed on erasure |
| `cache_key` | `String(64)` null | NULL with a photo; NULLed on erasure |
| `has_photo` | bool not null | |
| `photo_bytes` | `LargeBinary` null | **PII** (often a child's face). ck `photo_bytes IS NULL OR length(photo_bytes) <= 6291456`. NULLed when the render starts, on any failure, on erasure, and by the retention safety net |
| `photo_mime` | `String(32)` null | ck in (`image/jpeg`,`image/png`,`image/webp`) |
| `status` | `String(32)` | ck in (`queued`,`rendering`,`done`,`failed`) |
| `failure_code` | `String(32)` null | `timeout`,`render`,`storage`,`disabled`,`enqueue`,`unavailable`,`name`,`photo`,`erased` |
| `failure_reason` | `String(32)` null | the engine/intake refusal slug |
| `budget_day_index` | int null | |
| `media_id` | uuid null | FK `name_video_media.id` **ON DELETE SET NULL**; indexed |
| `delivery_requested_at`, `delivered_at` | timestamptz null | |
| `delivery_error` | `String(32)` null | |
| `finished_at`, `expires_at` | timestamptz null | |

Indexes: `(owner_key, cache_key)`, `(owner_key, status)`, `(telegram_user_id)`, `(expires_at)`,
`(media_id)`, and the partial unique `ux_name_videos_owner_in_flight ON name_videos (owner_key)
WHERE status IN ('queued','rendering')` (both dialects), the atomic in-flight guard.

**`name_video_budgets`** (model `src/bayram/db/models/name_video_budget.py`): PK `owner_key
String(80)`, `day_index int`, `used int ck used >= 0`, mixin. Charge-first `claim`, day-scoped
`refund`, read-only `peek`: the exact semantics of `SqlCardBudget` (`NEW_YEAR_CARDS_SPEC §3.1`).

**Repository** `src/bayram/db/name_videos.py`: `SqlNameVideoRepo`, `SqlVideoBudget`,
`NameVideoEraser`, `delete_stale_video_budgets`. `insert`/`insert_done` catch the partial-index
`IntegrityError` → `Ok(None)`; `complete` handles the `cache_key` unique conflict with a
savepoint and a NULL-key retry. **Errors are logged and returned without SQL parameters** (the
cards fix: `_sanitised_storage_error` — a parameter list would carry the name or the photo).
Register the models in `db/models/__init__.py`; `test_migrations.py` sees a single head `0047`.

**Storage key** in `src/bayram/storage.py`: `NameVideoFilename = Literal["video.mp4",
"poster.jpg", "thumb.jpg"]`; `namevideo_key(media_id: UUID, filename) -> f"namevideos/{uuid}/{filename}"`.
`media_urls._ARCHIVE_KEY` additionally accepts exactly
`^namevideos/<uuid>/(video\.mp4|poster\.jpg)$` — **not** `thumb.jpg`, which is a Telegram-only
artefact. (CORE-PLATFORM; the lookup that serves them is WEBAPI's, §5.7.)

### §3.2 Retention and `/forget`

**Retention** (`runtime/retention_job.py`, a new isolated leg `sweep_name_videos`, after the
cards leg; never raises; summary key `"namevideo"`):

1. **Reaper.** `repo.stuck(older_than = now - (name_video_job_timeout_s + 60 s))` →
   `mark_failed(..., "timeout")`; refund **only on `Ok(True)`**; tell a `bot` row's owner
   `namevideo.failed` (new message). The worker `startup` hook runs it with `at_boot=True`
   (every `rendering` row fails at once), exactly as the cards boot reaper; a failure there is
   logged as `namevideo.reaper.boot_failed` with the exception type only. `queued` rows are
   reaped on the same clock (`queued_older_than`, never "now" at boot: a queued row's arq job
   survives a worker restart in Redis and will still run).
2. **Request rows.** `expired_videos(now)` → delete the row (it holds the name).
3. **Media.** `expired_media(now)` (expired **and** referenced by no request row whose
   `expires_at > now`) → delete `namevideo_key(id, f)` for all three names whether or not the
   columns are set (a cancelled job can leave a file no column names), absent counts as deleted;
   delete the row only when all three are gone, else count `namevideo_files_pending`; then remove
   the empty `namevideos/<uuid>/` directory (`LocalFileStorage`).
4. **Photo safety net.** `UPDATE name_videos SET photo_bytes = NULL WHERE photo_bytes IS NOT NULL
   AND (status IN ('done','failed') OR created_at < now - 1 hour)`. Should always touch 0 rows;
   a non-zero count is logged at ERROR (`namevideo.photo_leak`). A `queued` row whose photo this
   clears fails `photo`/`expired` when its job finally runs (§2.8 step 6), never renders without
   the face.
5. **Budgets.** Delete rows with `day_index < today - 2`.
6. **Scratch.** Remove `var/workspace/namevideo/*` older than 1 hour, via
   `to_thread(shutil.rmtree)`; the engine's `ny-*` temp dirs are inside (`TMPDIR`, §2.8). **At
   worker startup, after the boot reaper, remove every `namevideo/*` directory regardless of
   age**: the worker is a single unit, so any scratch dir at boot belongs to a render that died
   with the previous process — and it may hold a customer's photo (the DB copy was already
   cleared at render start), which must not wait an hour.
7. **TTS cache** (only when `namevideo_tts_cache_days > 0`): delete `<root>/tts-cache/**/*.wav`
   whose mtime is older than that many days. Safe for renders: at render time the engine
   only reads **name** clips from the cache (fixed lines are baked into the masters); a swept
   name is re-synthesised on its next use. Not run on a root that has no `masters/` directory.
   (Fixed voice lines are read only by `build`; a master rebuilt **on the host** after a sweep
   would re-synthesise them, paid — masters are built on the Mac and rsynced, §9 R1.)

**`/forget`.** `NameVideoEraser` (arm name `name_videos`) is appended to `web_erasure_arms`
**after** `newyear_cards`; `tests/test_db/test_web_drafts_and_sessions.py` pins the list and is
updated. For the account (`telegram_user_id = :id`), in one transaction:

1. First, `name_video_media.expires_at = now` for every media row referenced by this account's
   rows that is **either** `photo_used` **or** referenced by no other live account's row (a
   shared name-only video another customer also received survives; it is about a name, not a
   person, and is that customer's delivered video too).
2. Then on the account's `name_videos` rows: `recipient_name = NULL`, `photo_bytes = NULL`,
   `cache_key = NULL`, `telegram_user_id = NULL`, `owner_key = 'tg:0'`, `expires_at = now`, and
   for rows not `done`: `status='failed'`, `failure_code='erased'`.

The budget row is kept (abuse control, cards precedent). A job that loads an erased row no-ops;
the conditional `mark_rendering`/`complete` cannot resurrect it. Videos already delivered into
Telegram chats are the user's messages and are not ours to delete. The arm is idempotent and
returns `Err`, never raises.

`/forget` does **not** touch the engine's `<root>/tts-cache`: it is addressed by a hash of
(model, voice, style, text), holds no account link, and the same spoken name serves every
customer who types it. Its exposure is bounded by the TTS sweep (step 7, `namevideo_tts_cache_days`,
§9 Q4). The privacy notice must say names are sent to Google for speech synthesis (§9 Q5).

**Logs** never carry the name, the cache key, photo bytes, the engine key or the child's env.
Log `video_id`, `media_id`, `template_id`, `lang`, `channel`, `has_photo`, lengths, outcomes.

---

## §4 Bot (BOT)

### §4.1 Menu button

`MENU_NAMEVIDEO_LABEL_KEY = "menu.namevideo"`, full-width, unstyled, drawn **above** the cards
button when both are on (§2.13). Labels (≤ 34 chars). The customer-facing name is **"Yangi yil
tabriklari"** — never "Ismli" (owner, 2026-12-09). A reply button cannot glow, so the emoji pair
is the attention grabber; 🎆 … ✨ also keeps it distinct from the cards' "🎄 Yangi yil
tabriknomalari":

| locale | `menu.namevideo` |
|---|---|
| en | 🎆 New Year greetings ✨ |
| ru | 🎆 Новогодние поздравления ✨ |
| uz_latn | 🎆 Yangi yil tabriklari ✨ |
| uz_cyrl | 🎆 Янги йил табриклари ✨ |

`handle_menu_label` gains `case "menu.namevideo": await open_video_carousel(message, state,
deps, start=None)` (or the unavailable path of §2.13). If the current state is a `NameVideo`
state, restore the parked state first (as cards do for `NewYearCard`).

### §4.2 Callbacks (`src/bayram/bot/namevideo_callbacks.py`, CORE-PLATFORM, frozen)

```python
class NameVideoAction(StrEnum):
    SHOW = "s"        # draw template `template` in the carousel
    PICK = "p"        # choose `template` (also "try again")
    LANG = "l"        # choose video language `lang` for the picked template
    SKIP_PHOTO = "k"  # no photo: submit
    AGAIN = "a"       # reopen the carousel at `template`
    CLOSE = "x"       # back to the menu
class NameVideoCB(CallbackData, prefix="nv"):
    action: NameVideoAction
    template: str     # template id or "-"
    lang: str = "-"   # "uz" | "ru" | "-"
```

Longest payload `nv:l:<24-char id>:uz` ≈ 32 bytes; a test pins ≤ 64 for a 24-char id. BOT
re-exports both from `callbacks.py`. An unknown or no-longer-offered template answers
`namevideo.gone` and redraws the first offered template (or `namevideo.unavailable` when the
offer is empty).

### §4.3 FSM

- `states.py`: `class NameVideo(StatesGroup): language = State(); name = State(); photo =
  State()`. Never add members to `Wizard`.
- The carousel is stateless (SHOW/AGAIN/CLOSE from any state except `Wizard.submitting`).
- `PICK` first **leaves** a New Year card step if the customer is in one (the cards'
  `restore_parked_state`, so the cards' own parked state comes back), then parks the current
  state under `NAMEVIDEO_PARKED_STATE_KEY` (unless already a `NameVideo` state). The cards'
  `handle_pick` does the same in reverse. The two seasonal flows never park each other: a
  parked foreign step would be restored when the second flow ends, and the next ordinary text
  would become a card or a video (and spend the day's free video). stores `NAMEVIDEO_TEMPLATE_KEY`, then: if the template offers more than one
  language → `NameVideo.language`; else stores `NAMEVIDEO_LANG_KEY` and goes to `NameVideo.name`.
- Finish/cancel: restore the parked state and pop `NAMEVIDEO_TEMPLATE_KEY`, `NAMEVIDEO_LANG_KEY`,
  `NAMEVIDEO_RECIPIENT_KEY`, `NAMEVIDEO_PARKED_STATE_KEY` only.
- Keys in `fsm_keys.py`, re-exported from `cleanup.py`: `NAMEVIDEO_PREVIEW_MESSAGE_ID_KEY`
  (**added to `TRACKING_KEYS`**), plus the four above.
- **No photo bytes and no photo `file_id` ever go into FSM data** (FSM storage is Redis). The
  photo is the last step and is submitted by the handler that receives it.

### §4.4 Carousel (`src/bayram/bot/namevideo_screens.py`)

Adapt `bayram.bot.newyear_screens` (open / step / retire / file_id cache) with these changes:

- Media is a **video** with sound: `send_video(…, supports_streaming=True, width=360,
  height=640)` and `edit_message_media(InputMediaVideo(…))`. The file is
  `FSInputFile(<root>/previews/<file>)`, the preview of the **default video language** for this
  user (`default_lang_for(ui_language, offered.languages)`).
- `file_id` cache: module-level `dict[tuple[int, str], str]` keyed `(bot.id, preview file
  name)`; the content hash in the name makes a regenerated preview a new key.
- Caption `namevideo.carousel.caption` = `"<b>{title}</b>  ·  {position}/{total}\n{hint}"`;
  `hint` is `namevideo.carousel.hint` when `OfferedTemplate.speaks_name`, else
  `namevideo.carousel.hint_drawn` (`yarim_tun` draws the name but does not speak it), followed
  by a new line with `namevideo.carousel.hint_photo` when the template takes a photo. Titles
  come from `TemplateEntry.titles[ui_language]`.
- Positions and neighbours are over the **offered** templates only (`Offer.neighbours`).
- Keyboard `namevideo_carousel_keyboard(template_id, language, miniapp_url)` in `keyboards.py`:

  ```
  [ ◀️ (SHOW prev) ] [ ▶️ (SHOW next) ]
  [ ✅ button.namevideo_pick (PICK) ]                 ← GO_STYLE
  [ 🌐 button.namevideo_all (web_app /yangi-yil) ]   ← only when miniapp_url is set
  [ ⬅️ button.namevideo_close (CLOSE) ]                ← unstyled
  ```
- Failure handling exactly as the cards carousel (swallow "not modified", fall back to Open on
  "not found / can't be edited", one short `RetryAfter` retry, `callback.answer()` first).
- Add every new keyboard to `every_keyboard` in `tests/test_bot/test_keyboards.py`.

### §4.5 Language, name and photo steps (`src/bayram/bot/handlers/namevideo.py`)

- **Language** (`NameVideo.language`): `retire_preview`, then `present(namevideo.ask_lang,
  {title})` with one button per offered language (`button.namevideo_lang_uz` "🇺🇿 Oʻzbekcha",
  `button.namevideo_lang_ru` "🇷🇺 Русский"; a language without a label key falls back to its
  code), the default language **first and `GO_STYLE`**, and `[⬅️ button.namevideo_back
  (AGAIN)]`. `LANG` stores the language and moves to `NameVideo.name`. Language label keys are
  declared as explicit `*_KEY` constants in a `NAMEVIDEO_LANG_LABEL_KEYS` dict (no runtime key
  building, so `test_locale_contract` sees them).
- **Name** (`NameVideo.name`): prompt `namevideo.ask_name` (`{title}`), `[⬅️ back (AGAIN)]`.
  The text handler: guard commands/menu labels (redraw, store nothing); `clean_name(field=
  "recipient")`; a refusal → `say(NAMEVIDEO_NAME_REFUSED_KEYS[reason])` (all eight `NameRefusal`
  members, pinned by a test). Store under `NAMEVIDEO_RECIPIENT_KEY`. Then: template takes a photo
  → `NameVideo.photo` with `namevideo.ask_photo` (`{name}`) and `[⏭️ button.namevideo_skip_photo
  (SKIP_PHOTO)]`; else submit with no photo.
- **Photo** (`NameVideo.photo`):
  - `message.photo` → the largest `PhotoSize`; `message.document` with `mime_type` in the three
    allowed types → that document. `file_size > MAX_PHOTO_BYTES` (when Telegram reports it) →
    `say(namevideo.photo_too_large)`, state stays.
  - Download: `await bot.download(file_id, destination=io.BytesIO(), timeout=30)`; a download
    error → `say(namevideo.photo_failed)`, state stays (the user can resend or Skip).
  - Submit with `PhotoUpload(data, mime)` (`image/jpeg` for `message.photo`). The bytes live
    only in the handler's frame and then the request row.
  - Text or any other message → `say(namevideo.send_photo_or_skip)`.
  - A `message.document` with any **other** `image/*` mime (iPhone "send as file" gives
    `image/heic`/`image/heif`, which the engine cannot open, §2.2 fact 10) →
    `say(namevideo.photo_send_as_photo)` ("Please send it as a photo, not as a file — or press
    Skip."), state stays. Never downloaded.
  - `message.photo` whose largest `PhotoSize` has a side < 160 px → `say(namevideo.photo_failed)`
    before download (the engine's `MIN_SIDE`; saves a claim-and-refund round trip).
  - **Albums.** The first photo message moves the state out of `NameVideo.photo` (restore the
    parked state) **before** the download, so the album's other messages are not treated as
    photos for this video. A concurrent update that still slips through hits the in-flight
    guard and gets `namevideo.busy` — acceptable.
- **Submit**: progress message `namevideo.rendering` (plain, untracked) → `request_video(…,
  channel="bot", deliver_chat_id=chat_id, progress_message_id=msg.id)` → restore parked state →
  on refusal edit the progress message:

  | code | message |
  |---|---|
  | `DAILY_LIMIT` | `namevideo.cap_reached` (`{time}` = `resets_at` in Asia/Tashkent HH:MM) |
  | `BUSY` | `namevideo.busy` |
  | `RESENT_RECENTLY` | `namevideo.just_sent` |
  | `QUEUE_FULL` | `namevideo.queue_full` |
  | `NAME` | `NAMEVIDEO_NAME_REFUSED_KEYS[reason]` |
  | `PHOTO` | `namevideo.photo_too_large` / `namevideo.photo_failed` by reason |
  | `UNKNOWN_TEMPLATE` / `UNKNOWN_LANG` | `namevideo.gone` |
  | `DISABLED` / `UNAVAILABLE` / `PRICED` | `namevideo.unavailable` |

- **Router**: `build_router()`, every handler `~StateFilter(Wizard.submitting)`, included as
  `only_in_private(namevideo.build_router())` **directly after `newyear`** (so between `edit` and
  `navigation`, above the wizard's free-text steps). Update the pinned list in
  `tests/test_bot/test_app.py`.

### §4.6 Delivery

`namevideo_delivery.py` (§2.12, handed over from CORE-PLATFORM). BOT may polish copy and layout,
not signatures. Delivered messages are never tracked.

### §4.7 Bot locale keys (four catalogues; every `button.*` starts with an emoji)

| key | en (reference) | uz_latn |
|---|---|---|
| `menu.namevideo` | 🎆 New Year greetings ✨ | 🎆 Yangi yil tabriklari ✨ |
| `namevideo.carousel.caption` | `<b>{title}</b>  ·  {position}/{total}\n{hint}` | same |
| `namevideo.carousel.hint` | A video greeting with the name drawn and spoken. Pick one — it's free. | Ism yozilgan va aytilgan video tabrik. Tanlang — bepul. |
| `namevideo.carousel.hint_drawn` | A video greeting with the name written in it. Pick one — it's free. | Ism yozilgan video tabrik. Tanlang — bepul. |
| `namevideo.carousel.hint_photo` | 📷 You can add a photo too. | 📷 Xohlasangiz, rasm ham qoʻshasiz. |
| `namevideo.photo_send_as_photo` | Please send it as a photo, not as a file — or press Skip. | Rasmni fayl emas, rasm sifatida yuboring yoki «Oʻtkazib yuborish»ni bosing. |
| `button.namevideo_pick` / `_all` / `_close` / `_back` | ✅ This one / 🌐 All videos / ⬅️ Menu / ⬅️ Back to videos | ✅ Shu video / 🌐 Barcha videolar / ⬅️ Menyu / ⬅️ Videolarga qaytish |
| `button.namevideo_prev` / `_next` | ◀️ / ▶️ | ◀️ / ▶️ |
| `namevideo.ask_lang` | <b>{title}</b>\nWhich language should the video speak? | <b>{title}</b>\nVideo qaysi tilda boʻlsin? |
| `button.namevideo_lang_uz` / `_ru` | 🇺🇿 Oʻzbekcha / 🇷🇺 Русский | same |
| `namevideo.ask_name` | <b>{title}</b>\nWho is the video for? Type the name as it should appear and be spoken, e.g. <i>Kamola</i> or <i>Bobur aka</i>. | <b>{title}</b>\nVideo kimga? Ismni videoda chiqishi va aytilishi kerak boʻlgandek yozing, masalan: <i>Kamola</i> yoki <i>Bobur aka</i>. |
| `namevideo.ask_photo` | Add a photo of {name}? Send one photo with the face clearly visible, or press Skip. It is used only for this video and deleted right after. | {name} rasmini qoʻshasizmi? Yuzi aniq koʻrinadigan bitta rasm yuboring yoki «Oʻtkazib yuborish»ni bosing. Rasm faqat shu video uchun ishlatiladi va darhol oʻchiriladi. |
| `button.namevideo_skip_photo` | ⏭️ Skip | ⏭️ Oʻtkazib yuborish |
| `namevideo.send_photo_or_skip` | Please send a photo, or press Skip. | Rasm yuboring yoki «Oʻtkazib yuborish»ni bosing. |
| `namevideo.photo_too_large` | That file is too big (max 6 MB). Send a smaller photo or press Skip. | Fayl juda katta (6 MB gacha). Kichikroq rasm yuboring yoki oʻtkazib yuboring. |
| `namevideo.photo_failed` | I couldn't read that photo. Send another one or press Skip. | Bu rasmni oʻqib boʻlmadi. Boshqasini yuboring yoki oʻtkazib yuboring. |
| `namevideo.name_refused.{8 reasons}` | one line each, as `newyear.name_refused.*` | |
| `namevideo.type_letters` | Please type the name as text. | Ismni matn bilan yozing. |
| `namevideo.rendering` | 🎬 Making your video… usually under a minute. | 🎬 Videoni tayyorlayapmiz… odatda bir daqiqagacha. |
| `namevideo.after` | The video for {name} is ready! Forward it to them. 🎄 | {name} uchun video tayyor! Uni yaqiningizga yuboring. 🎄 |
| `button.namevideo_another` | 🎬 Another video | 🎬 Yana video |
| `button.namevideo_retry` | 🔁 Try again | 🔁 Qayta urinish |
| `namevideo.failed` | Something went wrong while making the video. Your free video was not used. Try again. | Videoni tayyorlashda xatolik yuz berdi. Bepul videongiz sarflanmadi. Qayta urinib koʻring. |
| `namevideo.failed.name` | This name does not fit this video. Try a shorter spelling or another video. Your free video was not used. | Bu ism ushbu videoga sigʻmadi. Qisqaroq yozing yoki boshqa video tanlang. Bepul videongiz sarflanmadi. |
| `namevideo.failed.photo` | I couldn't use that photo. Try another photo or skip it. Your free video was not used. | Bu rasmdan foydalanib boʻlmadi. Boshqa rasm yuboring yoki oʻtkazib yuboring. Bepul videongiz sarflanmadi. |
| `namevideo.cap_reached` | Your free video for today is used. The next one unlocks at {time} (Tashkent time). | Bugungi bepul video ishlatildi. Keyingisi soat {time} da (Toshkent vaqti). |
| `namevideo.busy` | Your previous video is still being made. One moment. | Oldingi videongiz hali tayyorlanmoqda. Biroz kuting. |
| `namevideo.just_sent` | This video was sent a moment ago — it is in the chat above. | Bu video hozirgina yuborildi — u yuqorida. |
| `namevideo.queue_full` | Lots of videos are being made right now. Please try again in a minute. | Hozir videolar koʻp. Bir daqiqadan soʻng qayta urinib koʻring. |
| `namevideo.unavailable` | New Year greetings are taking a short break. Please come back later. | Yangi yil tabriklari vaqtincha mavjud emas. Keyinroq qayting. |
| `namevideo.gone` | That video is no longer available. Here are the others. | Bu video endi mavjud emas. Mana boshqalari. |

uz_cyrl and ru are written by BOT to the same meaning; all four need a native read (§9 Q1).
`CORE-PLATFORM` adds, in phase 0, exactly the keys `namevideo_delivery.py` renders
(`namevideo.after`, `namevideo.failed*`, `namevideo.unavailable`, `button.namevideo_another`,
`button.namevideo_retry`, `button.namevideo_close`), handed to BOT with the locale files.

### §4.8 Wiring

- `BotDeps` gains `namevideo_ports: VideoPorts | None = None`, `namevideo_policy:
  NameVideoPolicy | None = None`, `namevideo_offer: OfferReader | None = None` (trailing,
  defaulted, via `from_services`) and the `menu_features` property (§2.13).
- `main.py` builds `ArqNameVideoQueue(pool)`, takes repo/budget/offer from `AppServices`, the
  moderator from the cards (`newyear_moderator`, one `DenylistModerator` per process), and the
  policy from `resolve_name_video_policy(settings, host_ok=<the existing libx264 probe result>)`.

---

## §5 Web API (WEBAPI)

### §5.1 Module and container

- Router `src/bayram/webapi/routers/namevideo.py`, `build_namevideo_router()`, included in
  `create_app` next to the newyear router; routes listed in the app.py docstring.
- `WebApiContainer.namevideo: NameVideoWebPorts | None = None` holding `VideoPorts`
  (`ArqNameVideoQueue(container.queue)` — the **bytes** ArqRedis —, `SqlNameVideoRepo`,
  `SqlVideoBudget`, the cards' `DenylistModerator`, `OfferReader(namevideo_root(settings))`) and
  the policy (`host_ok=True`). `None` → every route 503 `video_unavailable`.
- Allowed imports: the light `bayram.namevideo.*` modules, `bayram.cards.{text,wire,ports}`,
  `bayram.cta.copy`, `bayram.db.name_videos`. `test_import_boundary.py` stays green; add the
  router to its expected list.

### §5.2 `GET /api/namevideo/templates`

Caller resolved, not required. `Cache-Control: no-store`.

```json
{"enabled": true, "free": true, "priceCredits": 0, "dailyLimit": 1,
 "remainingToday": 1, "resetsAt": "2026-12-10T00:00:00Z", "signInRequired": false,
 "maxWaitS": 600,
 "limits": {"nameMaxChars": 24, "photoMaxBytes": 6291456,
            "photoTypes": ["image/jpeg", "image/png", "image/webp"]},
 "templates": [
   {"id": "qorbobo", "order": 1,
    "titles": {"uz_latn": "…", "uz_cyrl": "…", "ru": "…", "en": "…"},
    "languages": ["uz", "ru"], "takesPhoto": true, "speaksName": true,
    "previews": {"uz": {"videoUrl": "/api/namevideo/previews/qorbobo-v1-uz-1a2b3c4d.mp4",
                        "posterUrl": "/api/namevideo/previews/qorbobo-v1-uz-1a2b3c4d.jpg"},
                 "ru": {…}}}]}
```

`templates` is the **offer** (§2.5), in catalogue order; `enabled` is `policy.enabled and
offer non-empty`. `remainingToday`/`resetsAt` from `budget.peek` (null without a Telegram
identity, then `signInRequired: true`; a `peek` `Err` → null, never 5xx). `maxWaitS` =
`name_video_job_timeout_s(settings) + 120` (`CLIENT_WAIT_HEADROOM_S`: the reaper margin plus
time queued in arq), the client's poll bound (§5.5). The webapi does not carry the worker-only
`namevideo_slot_wait_s`/`namevideo_render_timeout_s`, so it reads their defaults (600 s total);
raising them on the worker without mirroring them only shortens the client's wait.

### §5.3 `GET|HEAD /api/namevideo/previews/{file}`

Switched off → 503 `video_unavailable` (§2.13: off means inert). `file` must match the §2.5
preview-name pattern **and** be named in the current `PREVIEWS.json`; else 404. Served from `<root>/previews/` with `Cache-Control: public,
max-age=31536000, immutable`, strong `ETag` = manifest sha256, Range support (reuse
`serve_stored` over a file reader, or `FileResponse`). `video/mp4`, `image/jpeg`. Public, no
limiter. Path traversal is impossible by construction (the name is matched, then joined).

### §5.4 `POST /api/namevideo/renders`

`guard_write` (Origin + CSRF for cookies; bearer needs none). No Telegram identity → **401
`auth_required`**. Body (`drafts.ApiBody`, camelCase, `extra=forbid`):

```json
{"templateId": "qorbobo", "lang": "uz", "recipientName": "Gʻuncha",
 "photo": {"mime": "image/jpeg", "data": "<base64>"}}
```

- `templateId` ≤ 32, `lang` optional (2 letters), `recipientName` ≤ 64 raw (the real rule is
  `clean_name`), `photo` optional; `photo.data` `max_length = 8_400_000` (base64 of 6 MiB plus
  slack). The API is JSON-only on purpose (`python-multipart` is deliberately absent,
  `pyproject.toml` comment); base64 costs a third more bytes on a once-a-day upload, which is
  acceptable.
- **Before parsing**, the route rejects `Content-Length > 9_000_000` (or a missing length with a
  body) with **413 `payload_too_large`** (new code), so a huge body is never buffered into
  pydantic. **This only works if the route does NOT declare the body as a pydantic parameter**:
  FastAPI reads and parses a declared body before the endpoint *and before its dependencies*
  run. So the route takes `request: Request`, checks the header, then reads
  `request.stream()` with a running byte cap (also 9 000 000; over it → 413, which also covers a
  lying `Content-Length`), and only then calls `RenderBody.model_validate_json(raw)` (a pydantic
  `ValidationError` → the usual 422 `validation_failed`, locations only). The webapi has no
  global body limit today, so this per-route cap is the only one. Base64 that does not decode →
  422 `video_photo_refused` reason `not_an_image`.
- Limiter (before `request_video`, refuses closed on a Redis fault → 503):
  `NAMEVIDEO_RULES_BY_CALLER = (LimitRule("namevideo.burst", 3, 60),)`,
  `NAMEVIDEO_RULES_BY_IP = (LimitRule("namevideo.ip.burst", 10, 60),
  LimitRule("namevideo.ip.day", 30, 86_400))`, builder `namevideo_subjects()`.

| result | HTTP | body |
|---|---|---|
| `VideoTicket` | **202** | `{"id", "status": "queued"\|"done", "cached", "statusPath": "/api/namevideo/renders/<id>"}` |
| `UNKNOWN_TEMPLATE` / `UNKNOWN_LANG` | 422 `validation_failed` | `details.field` = `templateId` / `lang` |
| `NAME` | 422 **`video_name_refused`** | `details: {"reason": "<NameRefusal>"}` |
| `PHOTO` | 422 **`video_photo_refused`** | `details: {"reason": "too_large"\|"not_an_image"\|"unsupported_type"}` |
| `DAILY_LIMIT` | 429 **`video_daily_limit`** | `details: {"limit", "resetsAt"}` + `Retry-After` |
| `BUSY` / `RESENT_RECENTLY` | 409 **`video_busy`** | `details: {"id"}` |
| `QUEUE_FULL` | 503 **`video_queue_full`** | `Retry-After: 60` |
| `DISABLED` / `UNAVAILABLE` / `PRICED` | 503 **`video_unavailable`** | |

New codes in `WebApiErrorCode` and `STATUS_BY_CODE`. Log `webapi.namevideo.requested` (id,
template, lang, channel, cached, has_photo) — never the name, the photo or its size.

### §5.5 `GET /api/namevideo/renders/{id}`

Owner-only via `repo.get_owned`; otherwise 404 (never 403). `no-store`.

```json
{"id": "…", "templateId": "qorbobo", "lang": "uz",
 "status": "queued|rendering|done|failed",
 "failure": null | {"code": "name", "reason": "too_long_for_template"},
 "media": {"video":  {"url": "/m/…/namevideos/<media>/video.mp4", "downloadUrl": "…?dl=1", "mime": "video/mp4", "expiresInS": 3600},
           "poster": {"url": "/m/…/namevideos/<media>/poster.jpg", "downloadUrl": "…", "mime": "image/jpeg", "expiresInS": 3600},
           "durationS": 27, "width": 720, "height": 1280},
 "delivery": {"deliveredAt": null, "error": null},
 "expiresAt": "…"}
```

`media` only when `done` (links minted by `container.media_signer.url_for(namevideo_key(...),
purpose=PLAY|DOWNLOAD, ttl_s=3600)`; ownership is enforced here, at minting). Client polls every
2 s until the row is `done` or `failed`, for at most the catalogue's `maxWaitS` (§5.2, 600 s by
default; the job alone may take 480 s when it waits for the shared render slot, so the old
fixed 300 s showed healthy renders as timeouts). This route stays available while the feature
is switched off, so an owner can still see a finished video.

### §5.6 `POST /api/namevideo/renders/{id}/send`

As cards §5.6: `guard_write`, switched off → 503 `video_unavailable` (and the worker records
`delivery_error = "disabled"` for a `done` row instead of uploading it, §2.13), Telegram
identity required, owned and `done` (else 404 / 409
`video_busy`), `claim_resend(min_gap_s=30)` → 429 with `Retry-After: 30`, enqueue with
`deliverChatId = telegram_user_id`, 202 `{"sent": true}`; outcome surfaces as
`delivery.error`. Limiter `LimitRule("namevideo.send", 5, 600)`.

### §5.7 Serving personalised media through `/m/`

- `src/bayram/db/web_media.py`: `NameVideoMedia(media_id, key, mime, sha256, size_bytes)` and
  `find_namevideo_media(session, key, now)` — parse `namevideos/<uuid>/(video.mp4|poster.jpg)`,
  load the media row, require `expires_at > now` and the key equal to the stored key.
- `routers/media.py`: branch on the `namevideos/` prefix to `serve_stored(...,
  filename="bayram-yangi-yil-tabrik" + ext)`; constant `NAMEVIDEO_STEM`. Order-asset and card paths
  unchanged.

### §5.8 Catalog features, CSP, docs

- `routers/catalog.py`: the `features` object of §2.13.
- `csp.py`: `media-src` also allows `{public_origin}/api/namevideo/previews/`; update the pinned
  CSP test. Posters are `<img>` (`img-src 'self'`); personalised media is under `/m/`.
- `docs/deployment/13-webapi.md`: the routes, the CSP entry, the `BAYRAM_NAMEVIDEO_*` mirror note,
  and that the webapi reads `<root>/previews` (read-only).

---

## §6 Webapp (WEBAPP)

### §6.1 Routes and entry points

- `router.tsx`: `| { readonly name: "namevideo" }`; `PATHS.namevideo = "/yangi-yil"`,
  `PATHS.namevideoTemplate(id) = "/yangi-yil?t=" + encodeURIComponent(id)`,
  `PATHS.namevideoPurchase(id) = "/yangi-yil?p=" + …`; match before the regexes; update the
  routes header comment. The first path, `/ismli-video` (renamed 2026-12-09), stays as
  `PATHS.namevideoLegacy` → `{ name: "namevideoLegacy" }`.
- `App.tsx` `Routes()`: `case "namevideo": <><Header /><NameVideos /></>`; `case
  "namevideoLegacy"`: a client-side redirect that **replaces** the entry with `/yangi-yil` plus
  the same query string and hash (`?p=`, `?t=`), so old links and bookmarks still land.
- **Entry points, all hidden unless enabled:**
  - `Header.tsx`: `web.namevideo.nav` link when `catalog?.features.nameVideos`; and the existing
    `web.newyear.nav` link now only when `catalog?.features.newyearCards` (§2.13).
  - `Landing.tsx`: a `<section aria-labelledby="namevideo-title">` **above** the cards section,
    with 3 poster tiles (`<img>`) from `useNameVideoPosters()` and a CTA link; hidden while
    loading, on error, or when `enabled` is false.
  - `MiniAppHome.tsx`: a large tile with a poster linking to `PATHS.namevideo`, above the cards
    tile, same hiding rule.
- **Deep links** (`platform/launch.ts`): `PREFIXED` becomes `/^(ref|o|new|ny|nv)_(.+)$/`; a bare
  `raw === "nv"` branch before the regex; `StartParam` gains `{ kind: "namevideo"; templateId?:
  string }` with `templateId` accepted only if it matches `^[a-z][a-z0-9_]{1,23}$`. `useLaunch`
  navigates to `PATHS.namevideo` or `PATHS.namevideoTemplate(id)`. The bot's web_app button opens
  `{miniapp_url}/yangi-yil` directly.
- **Naming and the glow** (owner, 2026-12-09). Every title for this feature reads "Yangi yil
  tabriklari" / "Янги йил табриклари" / "Новогодние поздравления" / "New Year greetings"
  (`web.namevideo.nav`, `section.title`, `page.title`; "Ismli" is gone everywhere, the cards'
  `web.newyear.section.title` included). The header nav link, the landing section title, the
  Mini App tile title and the gallery H1 carry the reusable `components/Glow.module.css` class
  (`glowOnBand` on the royal header band, `glow` elsewhere): a gold shimmer sweeping through
  text-clipped gradient plus a pulsing warm `drop-shadow` halo, colours from the `--glow-*`
  role tokens (each AA on its surface), paint-only (no layout shift), static glow under
  `prefers-reduced-motion`.

### §6.2 API client

`webapp/src/api/bayram.ts` + zod schemas mirroring §5.2/§5.4/§5.5 exactly (open strings for
`status`, `failure.code`, `failure.reason`, `delivery.error`; media entries reuse `mediaSchema`):

```ts
listNameVideoTemplates(): Promise<ApiResult<NameVideoCatalog>>       // GET /api/namevideo/templates
startNameVideo(body: {templateId: string; lang?: string; recipientName: string;
                      photo?: {mime: string; data: string}}): Promise<ApiResult<NameVideoTicket>>
getNameVideo(id: string): Promise<ApiResult<NameVideoRender>>
sendNameVideoToChat(id: string): Promise<ApiResult<{sent: boolean}>>
```

`catalogSchema` gains `features` (optional, default both false). `fakeApi` gains all four plus a
`NAMEVIDEO_CATALOG` fixture.

### §6.3 Feature folder `webapp/src/features/namevideo/`

| file | contents |
|---|---|
| `NameVideos.tsx` | Page + state machine: `gallery` → `form(template)` → `rendering(id)` → `result(render)` / `error`. Loads the templates on mount (`live` guard). `enabled: false` → `web.namevideo.error.unavailable`. `?t=<id>` preselects. |
| `TemplateGallery.tsx` | Grid of **all offered** templates, 2 columns on phones, 3 on desktop, 9:16 tiles. |
| `TemplateTile.tsx` | `<video muted loop playsInline preload="none" poster>` of the preview in the UI's default video language; plays only while ≥ 50 % visible (IntersectionObserver), never calls `play()` in jsdom. Title, "Free" badge, a 📷 "photo optional" chip when `takesPhoto`, a 🔊 "says the name" chip only when `speaksName`. |
| `VideoForm.tsx` | The selected preview **with sound on tap** (controls), the name input (`maxLength` from `limits.nameMaxChars`), a language segmented control (only when > 1 language; default `uz`, or `ru` for a Russian UI), the optional photo picker (only when `takesPhoto`), the remaining-today hint. `signInRequired` → the submit reads `web.namevideo.form.sign_in` and calls `startSignIn(PATHS.namevideo)`. |
| `PhotoPicker.tsx` | `<input type="file" accept="image/jpeg,image/png,image/webp,image/heic,image/heif">`. Client checks (§6.4), thumbnail preview, "remove", and the privacy line `web.namevideo.form.photo_note`. |
| `VideoRendering.tsx` | Spinner + `web.namevideo.rendering.body`; polls `getNameVideo` every 2000 ms until `done`/`failed`, for at most `maxWaitS` (§5.5), then the failed state with retry. |
| `VideoResult.tsx` | `<video controls playsInline src poster>` (no muted autoplay: the point is the voice), then the actions (§6.5) and "Make another". |
| `namevideo.ts` | `templateTitle`, `byOrder`, `defaultLang`, `useNameVideoPosters`, `startProblem` (the cards helper's shape with the `video_*` codes), `preparePhoto` (§6.4). |
| `NameVideos.module.css`, `NameVideos.test.tsx`, `NameVideoEntryPoints.test.tsx` | |

### §6.4 Client-side photo checks (`preparePhoto(file): Promise<{mime, data} | PhotoProblem>`)

1. `file.size > 20 MB` → `too_large` before decoding anything.
2. Decode with `createImageBitmap(file, {imageOrientation: "from-image"})`; failure (including
   HEIC on browsers that cannot decode it) → `unsupported_type`.
3. Smaller side < 160 px → `too_small` (the engine's `MIN_SIDE`).
4. Draw onto a canvas scaled so the long side is ≤ 1600 px; `canvas.toBlob("image/jpeg", 0.88)`.
   This also strips EXIF (GPS) before upload.
5. Blob > `limits.photoMaxBytes` → `too_large`; else base64 via `FileReader`.

Errors show `web.namevideo.error.photo.<reason>` inline. The server re-checks everything.

### §6.5 Result actions

- **Download** (`bayram-yangi-yil-tabrik.mp4`): `platform.downloadFile` when available, else `<a
  download>`.
- **Share (web):** `navigator.canShare({files})` → share the MP4 file; else the WhatsApp/Telegram
  link fallback sharing the **page** `/yangi-yil`, never the signed URL.
- **Mini App:** "Send to my Telegram chat" (`sendNameVideoToChat`, then `delivery.error`
  `blocked`/`chat_not_found` → `web.namevideo.result.open_bot`); and **Share to Story** when
  `platform.canShareToStory()` (`shareToStory({mediaUrl: absoluteUrl(media.video.url)})` — the
  video is 9:16 and carries the CTA band).
- Haptics as cards.

### §6.6 i18n

Keys under `web.namevideo.*` in the four `src/bayram/i18n/locales/*.json`, then
`.venv/bin/python -m bayram.i18n.export` (never hand-edit `webapp/src/i18n/generated`): `nav`;
`section.title|lead|cta`; `page.title|lead`; `badge.free`; `badge.photo`; `badge.speaks`; `remaining` (plural);
`form.title|name_label|name_placeholder|name_hint|lang_label|photo_label|photo_add|photo_remove|photo_note|submit|sign_in|back`;
`lang.uz|lang.ru`; `rendering.title|body`;
`result.title|download|share|send_to_chat|sent_to_chat|open_bot|story|another`;
`error.daily_limit|busy|queue_full|unavailable|failed|timeout|name_template|photo_render`;
`error.name.{8 reasons}`; `error.photo.{too_large,not_an_image,unsupported_type,too_small,expired}`.
Template titles come from the API.

---

## §7 Tests and gates

All Python from `/Users/ai/Desktop/work/projects/hbd-bot-web` with `.venv/bin/…`, always `-m
"not integration"`, one pytest process at a time. Only the `integration` marker exists.

### §7.1 CORE-ENGINE

- `tests/test_namevideo/test_engine_pristine.py` (§2.2) and `ENGINE_PIN.json`.
- `tests/test_newyear/**` (copied) runs green, or its specific failures are reported with the
  reason (e.g. a test that needs masters); none is edited.
- `tests/test_cta/test_copy.py`: four locales; no `'`, U+2018, U+2019 in uz_latn; `HANDLE ==
  WATERMARK_HANDLE`; `cta_locale_for_video`.
- `tests/test_cta/test_band.py`: size `(720, band_height(720))`; deterministic bytes; every
  `CALL` and the second line fit 90 % of 720 and of 1080 without wrapping; `band_layer` is fully
  transparent outside the band; `max_height` is honoured and switches to the single-line compact
  mode whose text height is ≥ 30 px at 81 px; Montserrat covers every CTA character;
  `(RENDERER_VERSION, CTA_REVISION) == (2, 1)` (§2.6).
- `tests/test_cta/test_overlay.py`: argv shape (`-an` removed, `-c:a copy`, `-threads 1`, `y`
  per position, no name anywhere). An `integration`-marked end-to-end overlay of a 2 s lavfi
  clip with a sine track (manual).
- `tests/test_cards/…` updates: `CardSpec.cta` encode/decode (default `False`; decode refuses a
  missing key); the band is in `layout(spec).poster` when `cta=True` and absent when `False`
  (pixel check of the bottom 81 rows; no ffmpeg needed because `layout()` applies `_branded`);
  previews still call with `cta=False`; `RENDERER_VERSION == 2`; the geometry test unchanged and
  green.
- `tests/test_namevideo/test_render_spec.py`: spec/result round-trip; exact key set; failure-line
  parser accepts the two shapes and rejects anything with spaces, quotes or non-slug reasons;
  `refused name too_long_for_template` parses as a refusal, not as stage `refused` of template
  `name`.
- `tests/test_namevideo/test_render_child.py` (unit, engine `render` monkeypatched): a
  `NameRefused`/`PhotoRefused` produces exactly the `refused …` line and exit 2; a version
  mismatch → stage `version`; any other exception → one line without the name; the child never
  writes the name to stderr (the name is a canary string); the `speak_name` observer: a fake
  `bayram.newyear.tts` module whose `speak_name` returns `None` once → `tts_fallbacks == 1`; a
  module without `speak_name` → `tts_probe == False`; `display_matches` false when the fake
  `render` returns a different display; the files under `src/bayram/newyear/` are unchanged
  afterwards (the pristine test still passes in the same session).
- `tests/test_namevideo/test_previews.py`: manifest schema, file naming with the hash, `--check`
  detects drift; generation is `integration`-marked (needs masters + ffmpeg).
- `tests/test_namevideo/test_preflight.py`: a fake root (tmp dirs, no ffmpeg) reports a missing
  master, a version mismatch and a non-catalogue template.

Gates:

```bash
cd /Users/ai/Desktop/work/projects/hbd-bot-web
uv lock && uv sync --extra dev
.venv/bin/python -m pytest -m "not integration" tests/test_newyear tests/test_cta tests/test_cards tests/test_namevideo/test_engine_pristine.py tests/test_namevideo/test_render_spec.py tests/test_namevideo/test_render_child.py tests/test_namevideo/test_previews.py tests/test_namevideo/test_preflight.py -q
.venv/bin/python -m bayram.cards.previews --check
.venv/bin/python -m ruff check src tests && .venv/bin/python -m ruff format --check src tests
.venv/bin/python -m mypy
```

Manual (CORE-ENGINE, **free**): `python -m bayram.namevideo.previews --root
/Users/ai/Desktop/work/projects/hbd-bot-newyear/var/newyear --sheet <scratchpad>` **without
`--speak`** — writes previews into that root's `previews/` (the template agent's tree; it adds
one folder and touches nothing else) and contact sheets for the §9 R6 eyeball check.

### §7.2 CORE-PLATFORM

- `tests/test_namevideo/test_catalogue.py`: shape rules of §2.3 (not the id set).
- `test_offer.py`: tmp roots — all present → offered; missing preview / master / plates / bad
  JSON / not in catalogue → not offered; a language dropped alone; exceptions → `EMPTY_OFFER`;
  TTL re-read; `neighbours` over offered ids.
- `test_photo_intake.py`: magic bytes per type, mismatched mime, size bounds.
- `test_policy.py`: as cards (`price_credits=1` → disabled + ERROR, `Settings` still builds;
  `host_ok=False`; default off; derived timeout; `namevideo_root` resolution order).
- `test_service.py` (fakes), in order: disabled; unknown template; unknown lang; default lang;
  name refusal (rules 1–5, then moderator); `aziza` and `Aziza` produce the same cache key and
  the stored `recipient_name` is `Aziza` (engine prediction); a name `resolve_name` refuses →
  `NAME(bad_chars)`; the cache key changes with `cta_position` and `CTA_REVISION`; photo
  refusal; photo dropped for a no-photo template;
  in-flight → BUSY even with a cache hit; own resend (no claim) and RESENT_RECENTLY; shared hit
  → claim + `insert_done` + delivery enqueue + media expiry extended; shared hit with a photo is
  impossible (photo ⇒ no cache key); backlog → QUEUE_FULL; claim denied → DAILY_LIMIT; claim
  `Err` → fail open; insert conflict → refund + BUSY; enqueue `Err` → failed + refund.
- `test_import_rule.py` (§2.1, including `bayram.newyear` absent).
- `tests/test_db/test_name_videos.py` (SQLite): budget semantics; in-flight partial index;
  `insert_done`; `complete` with a cache-key conflict stores NULL; `complete` on an erased row
  rolls back the media row; `mark_failed` returns `True` once and nulls the photo;
  `clear_photo`; `expired_media` skips media still referenced by a live row; the eraser (shared
  media survives, photo/sole media expire; **no column of an erased row holds the user id, the
  name, the cache key or photo bytes**); budget row kept.
- `test_migrations.py` head `0047`; `test_web_drafts_and_sessions.py` arm list ends
  `["…", "newyear_cards", "name_videos"]`; `test_domain_settings.py` `_DOMAIN_FIELDS`;
  `test_media_urls.py` (`namevideos/<uuid>/video.mp4` and `poster.jpg` accepted; `thumb.jpg`,
  other names, traversal refused); `.env.example` keys (`test_env_example.py`).
- `tests/test_runtime/test_namevideo_job.py` (fake spawner, fake storage, recording Bot):
  transitions (`rendering` only after the slot); the **shared `card_slots`** is the semaphore
  used; offer re-check → `unavailable` + refund; photo bytes cleared before the child runs and
  written to the scratch dir; child env contains the TTS keys from settings and **not** the
  worker's other env vars; spec on argv is a path, never the name; `refused name` →
  `failure_code='name'`, reason stored, refunded, `deliver_failure`; cancellation → killpg,
  failed/timeout, refund, unrecorded files deleted, `CancelledError` re-raised; a done row →
  delivery by `file_id`; delivery `Err` → status stays `done`; erased mid-render → files deleted;
  caplog never contains the name or the key; registration (`max_tries=1`, name, derived timeout);
  child `PATH` starts with the directory of `settings.ffmpeg_binary`; `has_photo` with no photo
  bytes → `photo`/`expired`, refunded, child never spawned; a result with `tts_fallbacks > 0`,
  `tts_probe=False` or `display_matches=False` → media stored with `cache_key NULL` and
  `namevideo.tts_fallback` logged for the fallback case; `complete` returning `Ok(False)` →
  stored files deleted.
- `tests/test_runtime/test_namevideo_retention.py`: reaper refunds only on `Ok(True)`; request
  rows purged; media purged only when unreferenced; pending files keep the row; photo safety net;
  scratch sweep (and the age-0 sweep at boot); stuck `queued` rows reaped on their own clock, not
  at boot; TTS sweep only when `days > 0` and only `*.wav` older than the cutoff.
- `tests/test_runtime/test_purge_cron.py` passes unchanged.
- `tests/test_bot/test_namevideo_delivery.py` (handoff to BOT): `send_video` (not
  `send_animation`) with width/height/duration/thumbnail/`supports_streaming`; media from
  `storage.get`; `file_id` returned and later reused; caption escaped and per `video.lang`;
  403 → `blocked`; progress message deleted; `after` sent; a `TelegramBadRequest` on a send by
  `file_id` → `forget_file_id(media.id)` called and exactly one upload retry.

Gates:

```bash
cd /Users/ai/Desktop/work/projects/hbd-bot-web
.venv/bin/python -m pytest -m "not integration" tests/test_namevideo tests/test_db/test_name_videos.py tests/test_db/test_migrations.py tests/test_db/test_web_drafts_and_sessions.py tests/test_domain_settings.py tests/test_runtime tests/test_media_urls.py tests/test_webapi/test_env_example.py tests/test_webapi/test_import_boundary.py tests/test_bot/test_namevideo_delivery.py -q
.venv/bin/python -m ruff check src tests && .venv/bin/python -m ruff format --check src tests
.venv/bin/python -m mypy
```

### §7.3 BOT

- `tests/test_bot/test_namevideo.py` (real dispatcher, `RecordingSession`): the button sends a
  `SendVideo` carousel; next/prev wrap over **offered** templates only; cached `file_id` on the
  second step; fallback on "message to edit not found"; web_app URL without `//`; PICK of a
  two-language template asks the language with the default first; a one-language template skips
  it; name refusals (all eight keys); a photo-taking template asks for the photo; Skip submits
  with `photo=None`; a `message.photo` submits bytes from `bot.download` (fake) with
  `image/jpeg`; an oversize document is refused before download; text at the photo step →
  `send_photo_or_skip`; each refusal code edits the progress message; a parked `Wizard` state and
  draft survive a full flow and a cancel; `Wizard.submitting` gets no handling; **FSM data never
  contains bytes or a photo file_id**.
- **Hide-when-off** (`test_menu.py`, `test_keyboards.py`, new `test_menu_features.py`):
  default `MenuFeatures()` → two rows `[generate, balance] [settings, help]`; cards only → the 🎄
  row on top; both → 🎬 then 🎄; every `menu_screen(` call in `handlers/` passes `features=`
  (ast); pressing a pinned `menu.newyear` / `menu.namevideo` while off → unavailable copy **and** a
  fresh menu without the button; `MENU_LABELS` still contains both labels in all four languages;
  the existing cards tests that assumed an always-present 🎄 row are updated to enable cards in
  their deps.
- `test_app.py` router list; `every_keyboard`; `NameVideoCB` ≤ 64 bytes; locale-contract tests
  unchanged and green.

Gates: `.venv/bin/pytest tests/test_bot -m "not integration" -q`, then ruff and mypy.

### §7.4 WEBAPI

- `tests/test_webapi/test_namevideo.py`: catalogue shape from a fake offer (only offered
  templates, previews per language, `enabled` false when the offer is empty), anonymous →
  `remainingToday` null + `signInRequired`; previews 200 immutable / Range 206 / unknown 404 /
  traversal 404; POST anonymous → 401; cookie without CSRF → 403; bearer OK; every refusal
  mapping incl. `details`, `Retry-After`; `Content-Length` over the cap → 413 without reading the
  body; bad base64 → 422; limiter fault → 503; GET status owner/other-owner 404/signed links with
  `expiresInS`/`failure` object; send 202 then 429; **caplog never contains the name or any
  base64**.
- `test_media_route.py`: `namevideos/` keys serve with Range + ETag; expired → 404; download name
  `bayram-yangi-yil-tabrik.mp4`; order and card tests unchanged.
- `test_catalog` (where the catalog route is tested): `features` reflects both switches and the
  offer.
- `test_app.py` CSP pin; `test_import_boundary.py` green.

Gates: `.venv/bin/python -m pytest -m "not integration" tests/test_webapi tests/test_media_urls.py -q`, ruff, mypy.

### §7.5 WEBAPP

- `NameVideos.test.tsx`: gallery renders the offered templates; `enabled:false` copy; tile →
  form; one-language template hides the language control; empty name → no call; `signInRequired`
  → sign-in, no call; photo picker hidden for a no-photo template; `preparePhoto` refusals
  (oversize, undecodable) block submit; submit body (with and without photo) → polling (fake
  timers) → result with `<video controls>`; each `video_*` error copy; `video_busy` resumes
  polling; timeout; download/share/send-to-chat/story per platform.
- `NameVideoEntryPoints.test.tsx`, `Header` test: the 🎬 and 🎄 nav links appear only when
  `catalog.features` says so (and are hidden when `features` is absent); Landing/MiniAppHome
  sections hidden when the call fails or `enabled` is false.
- `App.test.tsx` (`/yangi-yil` with and without trailing slash; `/ismli-video?p=…`/`?t=…` redirects to `/yangi-yil` with the query kept), `MiniApp.test.tsx` (`nv`,
  `nv_qorbobo`, `nv_BAD!` → page without preselection; pathname launch), `i18n.test.ts` parity.

Gates: `.venv/bin/python -m bayram.i18n.export && .venv/bin/python -m bayram.i18n.export --check`,
`make webapp-check`, `npm run build -w webapp`.

### §7.6 Final integration (after all teams, one at a time)

1. `.venv/bin/python -m pytest -m "not integration" -q`
2. `make webapp-check`
3. `.venv/bin/python -m mypy`

**Smoke renders — at most 3 paid TTS calls in total for the whole build.** The cap counts **HTTP
requests to the TTS endpoint**, not renders: one render can make more than one (`speak_name`
tries twice on an error; `speak` retries a 429). Count them by running the child's `main([...])`
**in-process** from a scratchpad smoke script that first wraps `httpx.Client.send` (outside the
engine; the engine creates its own `httpx.Client`), and make the wrapper raise after the first
non-200 response so a render cannot retry into the budget. Run with
`BAYRAM_NAMEVIDEO_ROOT=/Users/ai/Desktop/work/projects/hbd-bot-newyear/var/newyear`, keys from
`.env`, through the real child code (`bayram.namevideo.render_child.main`, in-process as above), each a **new** name
so the TTS cache cannot hide a failure:

1. `qorbobo`, `uz`, a Latin name with ʻ, no photo — check the band at the bottom, audio present
   (`ffprobe` shows an AAC stream), the name spoken.
2. `mahalla`, `ru`, a Cyrillic name, **with** a photo (any local test portrait) — `photo_used`,
   no cache key, the face not covered by the band.
3. Kept in reserve for a fix-and-retry; if unused, a cache-hit check needs **no** TTS call (the
   same name/template/lang again must not call the API: assert the request count is unchanged).

Record the three results (duration, size, render seconds) in the final report. Also one
card render with `cta=True` (free, no TTS) to eyeball the band on 1080×1350.

---

## §8 File ownership

**Phase 0:** CORE-ENGINE ∥ CORE-PLATFORM. **Phase 1:** BOT ∥ WEBAPI ∥ WEBAPP. A file belongs to
exactly one team per phase. "Handoff" = created in phase 0, owned by the named team in phase 1.

### CORE-ENGINE (phase 0)

| file | change |
|---|---|
| `src/bayram/newyear/**`, `tests/test_newyear/**` | verbatim copy (§2.2), then frozen for everyone |
| `pyproject.toml`, `uv.lock` | the `newyear` optional extra; lint/type overrides for the engine if needed |
| `src/bayram/cta/**` (new) | §2.6 |
| `src/bayram/namevideo/render_spec.py`, `render_child.py`, `previews.py`, `preflight.py` (new) | §2.5, §2.7, §2.10 |
| `src/bayram/cards/render_spec.py`, `src/bayram/cards/render.py`, `src/bayram/cards/catalogue.py` (`RENDERER_VERSION` only), `src/bayram/cards/previews.py` (`cta=False`) | the cards CTA band |
| `src/bayram/runtime/newyear_job.py` | **only** the `CardSpec(...)` construction (`cta=True`); plus `tests/test_runtime/test_newyear_job.py` if (and only if) it needs the new key |
| `tests/test_cta/**`, `tests/test_cards/**` (edits), `tests/test_namevideo/{ENGINE_PIN.json,test_engine_pristine.py,test_render_spec.py,test_render_child.py,test_previews.py,test_preflight.py}` | |

### CORE-PLATFORM (phase 0)

| file | change |
|---|---|
| `src/bayram/namevideo/{__init__,catalogue,offer,photo_intake,ports,policy,wire,service,queue}.py` (new) | §2.3, §2.4, §2.5, §2.8, §2.11 |
| `src/bayram/config.py` | §2.4 settings; `namevideo_tts_api_key` added to `VENDOR_SECRET_FIELDS` (and `tests/test_admin/test_settings_and_boot.py` only if it needs an edit) |
| `.env.example`, `docs/deployment/02-configuration.md`, `docs/deployment/04-release.md` | new vars (mirror into `webapi.env`); the host steps of §9 R1 |
| `src/bayram/db/models/name_video.py`, `name_video_media.py`, `name_video_budget.py` (new), `src/bayram/db/models/__init__.py` | §3.1 |
| `src/bayram/db/name_videos.py` (new), `src/bayram/db/web_erasure.py` | repo, budget, eraser, arm |
| `migrations/versions/20261209_1200_0047_add_name_videos.py` (new) | |
| `src/bayram/storage.py`, `src/bayram/media_urls.py` | `namevideo_key`, regex |
| `src/bayram/runtime/namevideo_job.py` (new) | job + `run_namevideo_child` |
| `src/bayram/runtime/jobs.py` | registration, startup preflight child, boot reaper, scratch sweep |
| `src/bayram/runtime/container.py`, `src/bayram/app/services.py` | three defaulted fields each |
| `src/bayram/runtime/retention_job.py` | the `sweep_name_videos` leg |
| `src/bayram/bot/namevideo_callbacks.py` (new) | frozen contract, stays CORE-PLATFORM |
| `src/bayram/bot/namevideo_delivery.py` (new) | **handoff to BOT** |
| the delivery locale keys (§4.7) in `src/bayram/bot/locales/*.py` | **handoff to BOT** |
| `tests/test_namevideo/{test_catalogue,test_offer,test_photo_intake,test_policy,test_service,test_import_rule}.py`, `tests/test_db/test_name_videos.py`, `test_migrations.py`, `test_web_drafts_and_sessions.py`, `tests/test_domain_settings.py`, `tests/test_runtime/test_namevideo_job.py`, `test_namevideo_retention.py`, `tests/test_media_urls.py`, `tests/test_webapi/test_env_example.py` (only if needed), `tests/test_runtime/test_entrypoints.py` (it pins the registered job names and `set(ctx)` of the startup hook) | |
| `tests/test_bot/test_namevideo_delivery.py` | **handoff to BOT** |

CORE-ENGINE and CORE-PLATFORM share no file. CORE-PLATFORM's job imports CORE-ENGINE's
`render_spec` names; until it lands, CORE-PLATFORM codes against §2.10 and fakes the child.

### BOT (phase 1)

`src/bayram/bot/keyboards.py`, `screens.py`, `callbacks.py` (re-exports), `states.py`,
`fsm_keys.py`, `cleanup.py`, `deps.py`, `main.py` (`src/bayram/main.py`),
`handlers/{__init__,menu,start,onboarding,edit,checkout,fallback,newyear}.py` (the `features=`
pass-through and the hide-when-off menu logic), `handlers/namevideo.py` (new),
`namevideo_screens.py` (new), `namevideo_delivery.py` (handoff), `locales/*.py`,
`tests/test_bot/**` (new `test_namevideo.py`, `test_menu_features.py`; handoff
`test_namevideo_delivery.py`; edits to `test_menu.py`, `test_app.py`, `test_keyboards.py`,
`test_newyear.py`).

### WEBAPI (phase 1)

`src/bayram/webapi/routers/namevideo.py` (new), `routers/catalog.py` (`features`), `app.py`,
`container.py`, `limiter.py`, `errors.py`, `csp.py`, `routers/media.py`,
`src/bayram/db/web_media.py`, `docs/deployment/13-webapi.md`, `tests/test_webapi/**` (new
`test_namevideo.py`; edits to `test_media_route.py`, `test_app.py`, `test_import_boundary.py`,
the catalog test).

### WEBAPP (phase 1)

`webapp/src/app/router.tsx`, `App.tsx`, `features/namevideo/**` (new),
`features/landing/Landing.tsx` (+css), `features/home/MiniAppHome.tsx` (+css),
`components/Header.tsx` (+its test), `api/bayram.ts`, `api/schemas.ts`, `platform/launch.ts`,
`platform/types.ts`, `test/fakes.tsx`, `App.test.tsx`, `MiniApp.test.tsx`,
`src/bayram/i18n/locales/*.json`, `webapp/src/i18n/generated/*.json` (regenerated only).

### SPEC (done in this change)

This document; `docs/README.md` (row); `docs/product/NEW_YEAR_CARDS_SPEC.md` §2.6/§4.1/§6.1 (the
hide-when-off override).

### Contracts frozen at the end of phase 0

`bayram.namevideo.{catalogue,offer,ports,policy,wire,service,photo_intake,render_spec}` public
names; `bayram.cta.copy`; `bayram.bot.namevideo_callbacks`; the `namevideo_delivery`
signatures; `keyboards.MenuFeatures` + the `menu_screen(features=…)` keyword (BOT defines it in
phase 1, but WEBAPP/WEBAPI do not depend on it); the JSON of §5.2–§5.6 (WEBAPP codes against
this section with fakes until WEBAPI lands).

---

## §9 Risks and open owner questions

**Questions (defaults are in force; nothing blocks on them):**

1. **Q1 Copy.** Titles, captions, CTA and all bot/web copy need a native uz/ru read; the
   uz_cyrl and ru strings were written for this spec.
2. **Q2 CTA wording.** Default is formal ("Siz ham yuboring!" / "Отправьте и вы!"). Switch to the
   informal "Sen ham yubor!" / "Отправь и ты!"? One edit in `bayram.cta.copy`.
3. **Q3 Shared cache.** Name-only renders are reused across accounts (§2.9). Keep, or make the
   cache per-owner like cards (costlier on 31 Dec)?
4. **Q4 TTS cache retention.** Spoken names accumulate in `<root>/tts-cache`. Default: swept after
   30 days on the host (`namevideo_tts_cache_days=30` in `bot.env`), off in code. Delete the whole
   cache after the season?
5. **Q5 Photos of children.** The photo is optional, held in the database only until the render
   starts, never cached, and the video with a face is never reused. Should `/privacy` and the
   terms say so explicitly before launch? They must in any case say that the **recipient's name
   is sent to Google (Gemini TTS)** to be spoken, and is kept as a spoken clip in the TTS cache
   for `namevideo_tts_cache_days` (§3.2).
6. **Q6 Upsell.** Research §9 proposes a "🎵 Song with this name" button after delivery. Not in
   v1; add it?
7. **Q7 Cap counting.** A shared-cache hit counts toward the 1/day (it is a new video for that
   account); a resend of the user's own video does not. Confirm.

**Risks:**

1. **R1 Host assets and env (deployment steps, written into `04-release.md` by CORE-PLATFORM).**
   Before `BAYRAM_NAMEVIDEO_ENABLED=true`: rsync `plates/`, `masters/` and `previews/` (≈ 220
   MB) to `/srv/bayram/var/newyear`; set `BAYRAM_NAMEVIDEO_ROOT` in **both** `bot.env` and
   `webapi.env`; set `BAYRAM_NAMEVIDEO_TTS_API_KEY` (comma-separated) (keys from **different** Google Cloud
   projects, since the daily cap is per project) in `bot.env`; optionally `pip install
   'opencv-python-headless>=4.10,<5'` (without it, photos are centre-cropped); run `python -m
   bayram.namevideo.preflight --json` as the `bayram` user and check every template is offered;
   regenerate previews with `--speak` once on the host. A missing step keeps the feature dark,
   never breaks songs.
2. **R2 CPU.** Each fresh render = engine (5–15 s) + a full re-encode for the band (≈10–25 s at
   `-threads 1`) on a 2-vCPU host shared with song ffmpeg. The shared `card_slots` semaphore
   serialises cards and videos; the backlog cap (4) bounds arq slots — but waiting card jobs
   (cards backlog 4) and waiting video jobs (4) together can hold 8 of the worker's 15 arq slots
   (`worker_concurrency`) while songs need theirs; the shared cache absorbs
   common names. Watch queue latency on 31 Dec; the lever is `namevideo_max_backlog`, then a
   pull worker on the Mac/GPU box (research §5.3), not more concurrency.
3. **R3 TTS quota.** A free-tier key allows ~10 TTS requests/day (research §12). Without paid or
   rotated keys most names will use the fixed fallback line — the video still ships (fail-soft),
   but the "spoken name" promise is broken. The child observes `speak_name` (§2.10 step 3), so
   fallbacks are counted: monitor `namevideo.tts_fallback` log lines per day. A fallback render
   is never put in the shared cache (§2.9), so the cache heals itself once quota returns — at the
   price of re-rendering those names. Note: the engine's per-key "exhausted" memory is
   per-process, and every render is a fresh child, so with all keys out of quota each render
   still spends a couple of (free, fast) 429 round trips before falling back. If
   `namevideo_tts_api_key` is empty and `gemini_api_key` is used, TTS shares the Google project
   (and billing) of the live Lyria song path.
4. **R4 Photo bytes in Postgres.** Up to 6 MB per row between submit and render start (seconds),
   then NULLed. Dead tuples are vacuumed; a base backup taken in that window can contain a photo.
   Accepted for v1 (no new store, no new deploy path); the §3.2 safety net logs any leak.
5. **R5 Engine drift.** A re-sync can change `ENCODE_ARGS`, template versions or refusal
   reasons. Versions are gated (preflight + child), reasons are sanitised to slugs, and the
   overlay inherits `ENCODE_ARGS`. A re-sync is a deliberate step with `ENGINE_PIN.json`.
6. **R6 The band could cover something.** Bottom placement was chosen from a contact sheet of six
   sample renders (§2.3), not from every frame of every master. The previews CLI `--sheet` output
   must be eyeballed per template (and per new template) before enabling; flipping
   `cta_position` is one line (and changes the cache key, §2.8 step 6). Verified against the
   engine constants 2026-12-09: every name box, photo slot and end-card element sits at
   y ≤ ~1130 (end card handle y=1060, footer y=1112; the lowest photo slot ends ≈ y=880), so the
   bottom band (y ≥ 1196) covers no name or face; the only thing under it is the launch point of
   the `yarim_tun` name firework (origin y=1180), which is cosmetic. Two accepted side effects:
   (a) the engine's end card already shows `@bayram_uzbot`, so the handle appears twice at the
   end; (b) when the video is reposted as a Telegram/Instagram **story or reel**, the platform's
   reply bar/caption overlay sits over the bottom ~10–15 % of the frame and will hide the band —
   the in-chat player (the main path) does not.
7. **R7 Env mirroring (D19).** The `BAYRAM_NAMEVIDEO_*` domain variables must match in `bot.env`
   and `webapi.env`; the kill switch is safe either way (the worker re-checks from `bot.env`).
8. **R8 Seasonality.** Switch off after ~15 January (both features), then retire the menu labels
   into `RETIRED_MENU_LABELS` when the keys are removed.
9. **R9 Cards cache reset.** `RENDERER_VERSION 1 → 2` means a user re-requesting an identical card
   after the release gets a fresh render (and a budget claim) instead of a cache hit. Cards are not
   live yet (switch off), so this costs nothing in practice.

## §10 Paid extra videos (owner decision 2026-12-09)

**The decision (binding).** Each Telegram account keeps **one free video per UTC day**
(`namevideo_per_day`, default 1). **Every further video that day costs 5 000 soʻm**
(`namevideo_extra_price_minor = 500_000` tiyin, minor units like `single_song_price_minor`).
`0` disables extras and restores the cap refusal (`namevideo.cap_reached`, 429
`video_daily_limit`) exactly. The free video is always used first. The credit-priced switch of
§2.4 (`namevideo_price_credits > 0` ⇒ dark) is untouched: it prices the *first* video, which is
still not implemented.

### §10.1 How songs are sold, and what is reused

Songs are sold **as credits**: a paid `Product.SINGLE` writes a receipt (`topup_purchases`) and
one credit (`credit_ledger`) in the settlement transaction (`bayram.db.intent_settlement.
write_intent_sale`, the ONE settlement path for Rahmat, Payme and checkout.uz), and D17 then
spends that credit on the draft the intent names (`resume_order_id`). A redirect rail opens a
`payment_intents` row keyed by an idempotency key; the worker's `notify_payment_settled` job
(enqueued after the commit, re-enqueued by the payment sweep until `notified_at` is stamped)
announces it and starts the render. The stub rail settles inline in the bot. Live rails today:
**Rahmat** (bot generic button, and the ONLY rail on the web and in the Mini App, D30), **Payme**
and **checkout.uz** (bot only, each behind its owner switch, D28).

A name video is **not** a song credit (5 000 vs 15 000 soʻm, and a song credit must never buy a
video or the reverse), so it is a **new product on the same rails**:

- `bayram.checkout.Product.NAMEVIDEO = "namevideo"` and `bayram.db.enums.IntentProduct.NAMEVIDEO`
  (no DDL: `enum_type` has no constraint). `TopupKind` is NOT extended: `topup_purchases` has
  `credits_granted > 0` and the balance reconciliation reads it.
- The intent is opened by the **same providers** through `CheckoutService.start_namevideo`
  (charge only, no fulfiller; `start()` refuses `NAMEVIDEO` as `cannot_sell`). The idempotency
  key is `namevideo:{purchase_id}:{rail}` (`bayram.namevideo.wire.purchase_key`; the bare
  `namevideo:{purchase_id}` only on the stub, which wires no rail), so a double tap, a
  redelivered update or a retried web press re-opens the SAME intent and the SAME link — no FSM
  guards are needed.
- `write_intent_sale` routes `IntentProduct.NAMEVIDEO` to
  `bayram.db.name_video_purchases.settle_purchase` instead of a receipt + credit: inside the
  settlement transaction the purchase row becomes paid (`paid_key` = the intent's key, unique,
  so a replay or Payme's late Perform after a force-settle writes nothing). The **receipt** is the
  `payment_intents` row (amount, rail, rail reference, `settled_at`) plus the purchase row
  (`amount_minor`, `currency`, `provider`, `reference`, `paid_at`).
- `notify_payment_settled` branches on `Product.NAMEVIDEO` **before** the song resume
  (`payme_jobs._namevideo_settled`), which calls `bayram.runtime.namevideo_payment.
  start_paid_name_video` (finds the purchase by `paid_key`, builds the worker's `VideoPorts`):
  start the video (§10.4), then tell the buyer, then stamp `notified_at`. A failure before the stamp is retried by the job's ladder and
  then by the payment sweep, as for songs.

### §10.2 The purchase row (`name_video_purchases`, migration `0048`, additive)

One row per **offer**. It holds the request (template, version, video language, UI language,
channel, the predicted engine display, the optional photo) from the moment the free video is
found spent until payment, plus the money once paid.

| column | notes |
|---|---|
| `id` uuid PK | the `{purchase_id}` in the key and the callback |
| `owner_key` `String(80)` ck `LIKE 'tg:%'`; `telegram_user_id` bigint null | NULLed / `tg:0` on `/forget` |
| `channel` ck bot/web/miniapp; `template_id`, `template_version`, `lang`, `ui_language` null | null only on a credit row minted at settlement for a payment with no request |
| `recipient_name` text null; `has_photo` bool; `photo_bytes` `LargeBinary` null (≤ 6 MiB ck); `photo_mime` null | **PII**, held only while `awaiting`/`paid` |
| `state` `String(32)` ck in (`awaiting`, `expired`, `paid`, `used`, `credit`) | below |
| `amount_minor` int ck ≥ 0; `currency` `String(3)` | what the customer was quoted |
| `valid_until` timestamptz | `created_at + 1 h` (`OFFER_TTL`): when an unpaid offer lapses |
| `paid_key` `String(128)` null **unique**; `paid_at`; `provider` `String(32)`; `reference` `String(64)` | the settlement |
| `video_id` uuid null (no FK: request rows are purged), indexed; `claimed_at` | the video this payment bought |
| `expires_at` timestamptz null, indexed | retention clock of an UNPAID row only: `= valid_until` while `awaiting`, NULLed once paid; the sweep's lapse predicate reads it (`lapsed_offers_predicate`) |

Partial unique index `ux_name_video_purchases_owner_awaiting ON (owner_key) WHERE state =
'awaiting'`: **one open offer per account**. Opening a new offer first expires (and purges) the
previous one in the same transaction.

States: `awaiting` (offer shown, request held) → **paid** at settlement (`expired` + paid ⇒
`credit`, since the request was purged) → **used** when a `name_videos` row was created from it
(`video_id`) → stays `used` when that video is `done` (consumed), or back to **credit** when it
fails. A `credit` is spent by the account's next request **before** an offer is made (§10.3).
`expired`: an unpaid offer past `valid_until`; name and photo NULLed by retention.

### §10.3 `request_video` (one entry point, two new outcomes)

`VideoPorts.purchases: NameVideoPurchaseStore | None = None` (trailing; `None` = extras unwired)
and `NameVideoPolicy.extra_price_minor`/`currency` (resolved from settings). `request_video(req,
ports, policy, *, paid=None)`:

- **Free first.** Unchanged up to the budget claim (steps 1–11), including the in-flight guard,
  the own-resend (free, no budget) and the backlog.
- **Budget denied** (`DAILY_LIMIT`), extras on (`extra_price_minor > 0`, `ports.purchases` set)
  → (a) `purchases.claim_credit(owner_key, now)`: a `credit` row becomes `used` atomically
  (conditional UPDATE on one row); the video is made from it (`budget_day_index = NULL`; an
  insert failure gives it back to `credit`; `BUSY` cannot reach it, the in-flight guard runs
  before the budget). (b) No credit → `purchases.open_offer(...)`
  stores the request (name, photo) as `awaiting` and the service returns
  **`VideoOffer(purchase_id, amount_minor, currency, resets_at, valid_until)`** instead of the
  refusal. Extras off → the `DAILY_LIMIT` refusal as before.
- **`paid=PaidSlot(purchase_id)`** (settlement, §10.4): no budget, no backlog (a paid video is
  never refused for load), no offer; everything else (offer re-check, name, photo, cache,
  in-flight) as usual. `BUSY` → the caller retries later.
- **No free second by racing.** The budget claim is one atomic upsert (charge-first): of two
  concurrent requests at most one is `allowed` (exactly one on Postgres, where the upsert's row
  lock serialises them; the unit tests' single shared SQLite connection refuses both, the safe
  direction); the other is made an offer (or `BUSY` by the in-flight index). A credit is claimed
  by a conditional `UPDATE … WHERE state='credit'`, so it is spent once. Tests pin both (§10.8).
- **Own resend in paid mode.** If, between offer and payment, the buyer got the very same
  name-only video free (the own-resend path), the paid request resends that video and the
  payment is attached to it (consumed). Rare by construction: an over-cap request never reaches
  an offer when an own-resend exists, because the resend runs before the budget.

### §10.4 Settlement → render (D17 for name videos)

`start_paid_video(purchase_id, ports, policy, *, progress_message_id=None)` in
`bayram.namevideo.paid` (light; the bot's inline stub path and the worker share it). The chat
comes from the row: a `bot` purchase is delivered to `telegram_user_id`, a web one is polled.

1. Read the row: `used` → `ALREADY_STARTED`; `credit` → `CREDIT`; `awaiting`/`expired` (the
   settlement has not committed) → `RETRY`; missing → `GONE`. Then `purchases.claim_paid`:
   `paid → used` (conditional); rowcount 0 → a racing caller won → `ALREADY_STARTED`.
2. A row without its request, or whose photo is gone (never rendered without the face) →
   `to_credit` → `CREDIT`.
3. `request_video(<the stored request>, paid=…)` → `VideoTicket` → `purchases.attach(purchase_id,
   video_id)` (the service already linked a new video) → `STARTED`. `BUSY` (the buyer has
   another video in flight) → `release_paid` (`used → paid`) → `RETRY`. Any other refusal
   (template withdrawn, switched off, name now refused, database down) → `to_credit` → `CREDIT`.

The worker (`payme_jobs._namevideo_settled`): `STARTED`/`ALREADY_STARTED` → `namevideo.paid_started`
("✅ Payment received — your video is being made"); `CREDIT` → `namevideo.paid_credit` ("✅
Payment received. Your next name video is already paid — make it from the menu"); `RETRY` →
the job's retry ladder, then the sweep (`notified_at` stays NULL). **Order: render, then
notify**, for every channel (the D17 amendment's web order): the video is delivered by the render
job to the chat (bot channel, `deliver_chat_id = telegram_user_id`) or polled by the page (web),
so a DM Telegram refuses must not stop it: the message is sent best-effort (a "chat not found"
is stamped like an unreachable chat) so the sweep does not repeat it. A worker that cannot make
videos (ports unwired, no Redis handle) keeps a `paid` row as a credit and says `paid_credit`. `BAYRAM_AUTO_RENDER_ON_PAYMENT=false` does NOT
apply: a name video has no draft to press 🎬 on, so the paid request is always started.

### §10.5 Failed paid renders — the song rule

The song flow refunds the credit on a terminal render failure (`SettlementOutcome.FAILED`) and
consumes it on a delivery failure (`NOT_DELIVERED`). Name videos do the same:

- every path that today refunds the free budget on `mark_failed → Ok(True)` (the job's failure
  path, the reaper, the service's enqueue failure) also calls `purchases.restore_credit(video_id)`
  (`used → credit`, no-op for an unpaid video), through `service.restore_paid_credit`. The
  failure copy (`namevideo.failed`) now says "nothing was used up" in all four catalogues (it
  said "your free video was not used", false for a paid one), and the customer's next request
  spends the credit (§10.3 a) — a retry at no charge;
- a `done` video whose delivery failed (blocked, chat not found) stays consumed: the video exists
  and the web can show it and resend it;
- a crash between `claim_paid` and `attach` (no `video_id` for > 15 min) is returned to `paid`
  by retention and started by the next sweep run;
- **credits never expire** and paid rows are kept as receipts (no name, no photo after
  conversion); `/forget` anonymises them like `payment_intents`.

### §10.6 Surfaces

**Bot.** On `VideoOffer` the progress message is retired and `namevideo.extra_offer` is presented
(`{time}` = the next free video, Tashkent; `{amount}` via `format_amount`) with one price button
per rail that may sell (`deps.enabled_rails()`: the wired rails the owner's switches allow, in
paywall order; the stub's default rail `-` when none is wired): the first is the generic
`button.namevideo_pay` ("💳 Next video: {amount} soʻm"), later ones reuse the paywall's
product-neutral `button.pay_payme` / `button.pay_checkoutuz`; each `NameVideoPayCB(purchase,
rail)` (`nvp:<hex>:<rail>`, ≤ 47 bytes), green (`PAY_STYLE`), plus the carousel's `⬅️ Menu`. The
press → `CheckoutService.start_namevideo` → the song's link screen (`checkout_link_screen`, same
copy, same per-method buttons). Inline (stub) paid → `settle_inline` + `start_paid_video`, the
offer message becoming the progress line the job edits; an inline `RETRY` is kept as a credit
(nothing retries an inline payment). An expired, replaced or foreign offer →
`namevideo.offer_expired`; a late tap on a paid one → `paid_started`/`paid_credit`. A deployment
that cannot sell (`app_services.sells` false) or with every rail switched off gets the old cap
message (the policy is used with `extra_price_minor = 0`, so no offer row is written).

**Web / Mini App** (Rahmat only, D30):
- `POST /api/namevideo/renders` → **402 `video_payment_required`** `details: {purchaseId,
  amountMinor, amount (formatted), currency, resetsAt, validUntil}` (extras off or no Rahmat
  wired → 429 as before).
- `POST /api/namevideo/purchases/{id}/checkout` (guard_write, owner-only; **no limiter rule**:
  one purchase is one key, so a retry re-answers the same intent) → the purchase view plus
  `{intentRef, checkoutUrl, amount, returnPath, devPaid}`; `checkoutUrl: null` when the
  purchase is already paid; **410 `video_offer_expired`** for a lapsed offer. Key
  `namevideo:{id}:rhmt`; channel = the session's; the rail's return URL is `/o/{ref}` as for
  songs. `webapi_dev_free_checkout` settles it at once in dev (`checkout.dev_settle_intent`).
- `GET /api/namevideo/purchases/{id}` (owner-only, `no-store`, malformed id = 404) → `{id,
  state, videoId, amountMinor, amount, currency, validUntil}` (an `awaiting` row past its hour
  reads `expired` before the sweep runs); the page polls it after payment and then follows
  `videoId`.
- `GET /api/payments/{ref}` gains `nameVideoPurchaseId` for a `namevideo` intent; the order page
  redirects to `/yangi-yil?p=<id>`.
- `GET /api/namevideo/templates` gains `extraPrice: {amountMinor, amount, currency} | null` and
  `paidCredits` (unused paid videos of the caller).
- WEBAPP: the form's hint says "The next one costs 5 000 soʻm" when `remainingToday === 0` and
  `extraPrice` is set (or "N paid videos ready" when `paidCredits > 0`); a 402 opens the `offer`
  view ("Next video: 5 000 soʻm" + "Pay 5 000 soʻm"); pay → `openExternal(checkoutUrl)` (the
  song checkout's hand-off); Mini App, already-paid and dev-paid → the `paying` view polling the
  purchase (and on resume); `?p=<id>` opens that view after the return; `used` → the render
  poll, `credit` → "your next video is already paid", `expired` → "make it again".

### §10.7 Retention and `/forget`

Retention leg `bayram.db.name_video_purchases.sweep_purchases` (step 6 of the name-video leg's
purge, never raises; counts in the leg's summary): (1) `awaiting` past `expires_at`
(`lapsed_offers_predicate`, registered with `test_audit_retention`) → `expired`,
name/photo/mime NULLed; (2) photo safety net: any
photo on a row not `awaiting`/`paid`, or older than `OFFER_TTL + 1 h`, NULLed (logged ERROR when
non-zero); (3) `used` with `video_id IS NULL` and `claimed_at` older than 15 min → `paid`;
(4) unpaid rows (`awaiting`/`expired`) older than `namevideo_retention_days` deleted. `/forget`
(`NameVideoEraser`, same transaction): the account's purchase rows lose name, photo,
`telegram_user_id`, `owner_key → tg:0`; an `awaiting` row becomes `expired`.

### §10.8 Tests

As built: `tests/test_db/test_name_video_purchases.py` — the real repository, budget and
purchase store under `request_video` and `start_paid_video` (free → offer with the request
kept; extras off → cap, nothing stored; a new offer lapses the old; two racing first requests
never give two free videos; repeated over-cap requests only ever offer; one credit claimed once
under `gather`; payment through `settle_intent`/`write_intent_sale` marks paid and grants no song
credit; start once, replay writes nothing; two rails ⇒ second credit; lapsed + paid ⇒ credit
spent by the next request; unmatched payment ⇒ credit; BUSY → RETRY → STARTED; refused paid
request ⇒ credit; failed paid render ⇒ credit, once; free video untouched; enqueue failure of a
credit video gives it back; the sweep (lapse, purge, reclaim, delete only unpaid); `/forget`).
`tests/test_runtime/test_payme_jobs.py` (notify branch: started then announced once in the
offer's language with no song credit; a worker that cannot make it ⇒ credit + `paid_credit`).
`tests/test_bot/test_namevideo.py` (offer screen with `nvp:` buttons, stub pay starts at once and
a second tap buys nothing, lapsed offer, cannot-sell keeps the cap copy) and the keyboard
register. `tests/test_webapi/test_namevideo.py` (402, gallery `extraPrice`/`paidCredits`, no
rail ⇒ 429, checkout once per purchase with the intent's product/key/amount and the payments
field, 410, 404s, CSRF). Webapp `NameVideos.test.tsx` (offer + Rahmat hand-off, paid → render,
`?p=` credit, lapsed) and `OrderPage.test.tsx` (redirect).

---

## Review log

**2026-12-09, spec critic** — checked against the engine at `feat/new-year` `da55526`
(`render.py`, `photo.py`, `tts.py`, `video.py`, `templates/*`), the cards code and the runtime in
this worktree. Verified true and left alone: the engine's public API and signatures (`render`,
`Rendered`, `NameRefused`, `PhotoRefused`, `TEMPLATES`/`Template`, `ENCODE_ARGS`), the engine's
dependencies (`bayram.names`, `bayram.contracts` are identical on both branches, so the copy runs
here unchanged), the 20-file copy list and the `newyear` extra, `WATERMARK_HANDLE ==
"@bayram_uzbot"`, the cards symbols named (`clean_name`/`NameRefusal` with 8 members,
`DenylistModerator`, `owner_key_for_telegram`, `ERASED_OWNER_KEY`, `BudgetVerdict`, the
`montserrat` font face, `CANVAS = 1080×1350`, `card_slots`, `NEWYEAR_HOST_OK_CTX_KEY`,
`probe_libx264`, `run_card_child`'s killpg pattern, `web_erasure_arms`), the 11 `menu_screen(`
call sites, the 6 % layout margin test, `BAYRAM_ENV_FILE` not reaching `os.environ`, and the
bottom-band geometry. Nothing in the spec requires editing `src/bayram/newyear/**`. Changes:

1. **TTS fallback poisoned the shared cache** (§2.2 facts 8, §2.9, §2.10, §2.8 step 6, R3).
   `Rendered` does not say whether the name was spoken; a quota outage on 31 Dec would have
   cached the unspoken version of every popular name, with hits extending it indefinitely. The
   child now observes `bayram.newyear.tts.speak_name` (wrapping the module attribute, no file
   edit) and reports `tts_probe/tts_calls/tts_fallbacks`; fallback renders are delivered but
   never cached, and `namevideo.tts_fallback` makes R3 measurable. `yarim_tun` never speaks the
   name — now recorded as `speaksName` in `PREVIEWS.json` and used so copy does not promise a
   spoken name (§2.5, §4.4, §4.7, §6.3).
2. **Engine display ≠ `clean_name` text** (§2.2 fact 7, §2.8 step 4/6, §2.10). The engine
   title-cases (`aziza` → `Aziza`, `Bobur aka` → `Bobur Aka`). The product now predicts the
   engine's display with the same light `resolve_name` call and uses it for the cache key, the
   stored name and the caption; a mismatch reported by the child is never cached; a name the
   engine's rules refuse is refused up front.
3. **CTA changes would never reach cached videos** (§2.6 `CTA_REVISION`, §2.8 step 6, §2.9).
   The cache key now includes the CTA revision and position; the cards pair
   `(RENDERER_VERSION, CTA_REVISION)` is pinned by a test.
4. **Secret setting would have failed an existing test** (§2.4). `namevideo_tts_api_keys:
   SecretStr` → `namevideo_tts_api_key: str` (comma-separated): `VENDOR_SECRET_FIELDS` is
   pinned by set-equality against names ending in `_api_key`/`_key`/…, so a `…_keys` field could
   not be listed; the module has no `SecretStr` fields.
5. **`PATH` ffmpeg vs probed ffmpeg** (§2.2 fact 9, §2.8 step 6): the child's `PATH` now starts
   with the directory of `settings.ffmpeg_binary`; `OMP/OPENBLAS_NUM_THREADS=1` added under
   `RLIMIT_AS`; `<scratch>/tmp` must exist before spawn.
6. **Failure-line ambiguity** (§2.10): `refused name <reason>` also matched the generic shape
   (`name` is a valid template id); `refused` is now checked first and reserved.
7. **Stale Telegram `file_id`** (§2.9, §2.11, §2.12): a rejected `file_id` is cleared and the
   video re-uploaded once (`clear_media_file_id`, `forget_file_id`).
8. **Worker restart / lost jobs / photos** (§2.8 step 6, §2.11 `stuck`, §3.2): `stuck()` gained
   the cards' `queued_older_than` (the spec's signature had dropped it); a `has_photo` row whose
   bytes were cleared while queued fails `photo`/`expired` instead of rendering without the
   face; the boot sweep removes all name-video scratch dirs at once (they can hold a photo);
   `complete` on an erased row returns `Ok(False)` (was `Ok(None)` against `Result[bool]`).
9. **Body cap could not work as written** (§5.4): FastAPI parses a declared body before the
   endpoint and its dependencies; the route now reads `request.stream()` under a byte cap and
   validates manually. The webapi has no global body limit.
10. **Bot photo step** (§4.5, §4.7): HEIC/other image documents get a "send as photo" message
    (Pillow here cannot open HEIC); tiny photos refused before download; albums handled.
11. **Cards band legibility and testability** (§2.6, §7.1): capped at 81 px the two-line band
    would be ~6–8 px on a phone; compact single-line mode added. The band is applied through one
    helper in both `_stream` and `layout()` so unit tests see it without ffmpeg; `CardSpec.cta`
    defaults to `False` so existing constructions compile.
12. **Slot wait too short for a full backlog** (§2.4): `namevideo_slot_wait_s` 90 → 180 (job
    timeout 390 → 480); R2 notes the combined arq-slot use with cards.
13. **Preview file-name regex** assumed `v<digits>` versions (§2.5); relaxed to the engine's
    free-form version.
14. **Smoke budget** (§7.6) counts HTTP requests, not renders (the engine retries), and stops at
    the first failed request.
15. **Ownership gaps** (§8): `tests/test_runtime/test_entrypoints.py` (pins job names and
    `set(ctx)`) → CORE-PLATFORM; `tests/test_admin/test_settings_and_boot.py` → CORE-PLATFORM if
    needed; `tests/test_runtime/test_newyear_job.py` → CORE-ENGINE if needed. The menu `ast`
    test now scans all of `src/bayram/bot/` and forbids `main_menu_keyboard(` outside
    `screens.menu_screen` (§2.13).
16. **Privacy** (§3.2, Q5, R6): `/forget` does not (and cannot meaningfully) touch the
    hash-addressed TTS cache — stated, bounded by the sweep; the privacy notice must say names go
    to Google TTS. R6 records the verified band geometry and that stories/reels UI covers the
    bottom band.
17. **Fix pass (2026-12-09, review findings)**: (a) own resend served unshareable renders —
    `find_owned_done` now also requires the media row's `cache_key` (§2.8 step 8); (b) the
    cards and name-video flows parked each other's name step — each pick now leaves the other
    flow first (§4.3); (c) the web gave up after 300 s while a job may take 480 s — the bound
    is the server's `maxWaitS` (§5.2, §5.5); (d) the engine copy is `da55526` but
    `feat/new-year` moved on under the same `v1` versions — the cache key now carries an engine
    fingerprint (§2.9); (e) the kill switch left previews, "send to my chat" and the worker's
    delivery branch live — all three now honour it, for the cards too (§2.13,
    `NEW_YEAR_CARDS_SPEC §2.6`); (f) `find_owned_done`/`find_media` bound the cache key without
    the sanitised error and could log it on a database error — both now re-raise the
    type-only `StorageError` (§3.2).

**2026-12-09, owner decision — paid extra videos (§10).** One free video per account per UTC
day stays; every further video that day costs 5 000 soʻm (`namevideo_extra_price_minor`,
default 500 000 tiyin; 0 = the old cap). Designed against the song checkout as it is: songs are
sold as credits through one settlement function for all three rails, and D17 starts the render
from the notify job. A name video is a new `Product`/`IntentProduct` (`namevideo`) on the same
rails and the same link screens, settled into a new additive table (`name_video_purchases`,
`0048`) instead of a song credit; the notify job starts the stored request (render, then
notify, every channel). A failed paid render follows the song rule — the payment becomes a
credit that the next request spends before any offer; a delivery failure consumes it. Unpaid
offers lapse after one hour and lose name and photo at the next retention pass. The
`namevideo_price_credits > 0` ⇒ dark rule is kept (it prices the free video, still unbuilt).

**2026-12-09, implementation notes (§10 as built).** §10.1–§10.8 were corrected to the code:
the worker entry is `namevideo_payment.start_paid_name_video` (not `announce_paid_video`); every
bot button carries its rail; the offer's lapse clock is `expires_at`; `start_paid_video` reads
the row first and derives the chat from it; the purchase checkout has no limiter rule (one key
per purchase); a lapsed offer is 410 `video_offer_expired`; the answers carry a formatted
`amount`; `namevideo.failed` copy became "nothing was used up". Open for the owner: the admin
finance cards do not count name-video revenue (it is on `payment_intents`, product
`namevideo`); paid credits never expire; the offer TTL is one hour; on a stub deployment
extras are "paid" inline (free); the new uz/ru copy wants a native read.

**2026-12-09, owner request — rename and glow (§4.1, §4.7, §6.1, §6.5).** The owner does not
want "Ismli" anywhere: the feature is **"Yangi yil tabriklari"** (uz_cyrl "Янги йил табриклари",
ru "Новогодние поздравления", en "New Year greetings") in the web nav, the landing section, the
Mini App tile, the page title, the bot menu button ("🎆 Yangi yil tabriklari ✨", distinct from
the cards' 🎄 button) and the "unavailable" copy; mid-sentence uses were rewritten ("keyingi
ismli videongiz" → "keyingi videongiz"). The cards' section title dropped "Ismli" too ("Yangi yil
tabriknomalari"; ru/en "Новогодние открытки" / "New Year cards"). The route became `/yangi-yil`
(SPA, the bot's web_app button, the purchase `returnPath`); `/ismli-video` redirects there
client-side keeping `?p=`/`?t=`. The download stem became `bayram-yangi-yil-tabrik`. The four
title surfaces glow (CSS only, §6.1). The admin finance cards now count `namevideo` revenue —
the open item from the implementation notes above is closed.

**2026-12-09, owner feedback — glow, playback, posters, landing (§2.7, §5.8, §6.1, §6.3).**
(1) The glow is "Festive aurora", the owner's pick of six: a flowing multicolour gradient
clipped to the text with a warm two-layer `drop-shadow`, a faint dark edge on light surfaces,
static under `prefers-reduced-motion`; it lives only in `components/GlowText.tsx` +
`Glow.module.css`. (2) Previews must PLAY: `components/useInViewPlayback.ts` (shared by both
galleries, the cards' form and the landing) forces `muted` as property, `defaultMuted` and
attribute (Safari / iOS WebView), uses `autoPlay` + `preload="metadata"`, plays from 25 %
visible and on `loadeddata`, retries a refused `play()` on the first pointerdown / touchstart /
keydown / scroll, plays on hover, and shows a ▶ while refused. (3) Gallery posters are a
main-scene frame at `TemplateEntry.poster_at` of the duration (default 0.25; `yarim_tun` 0.06,
its countdown), not the end card that looked the same on all six; the customer's own poster is
unchanged. (4) The landing shows EVERY template as a playing preview linking to
`/yangi-yil?t=<id>` (2 columns on phones, 3 on desktop); the cards' landing section does the
same when cards are on. (5) In `environment == "dev"` only, `media-src` also allows `'self'`, so
a page served from `localhost` while the public origin names a tunnel can play the previews.

### 2026-12-11: the route moved to `/yangi-yil-tabriklari`

Merging rc14 brought the SEO hub `/yangi-yil` (the prerendered page "Yangi yil tabrik qoʻshigʻi — ismi
bilan", LIVE since rc10), which `matchRoute` would have shadowed. The name videos now live at
**`/yangi-yil-tabriklari`** (`PATHS.namevideo`, the bot's `NAMEVIDEO_MINIAPP_PATH`, the paid return
`?p=<id>`). `/ismli-video` still redirects there. The server's `bayram.webapi.site.APP_ROUTE_PATHS` lists
it with `/tabriknomalar` and `/ismli-video` as noindex app screens. Every `/yangi-yil` above that names
the name-video page means `/yangi-yil-tabriklari` now. Migrations were renumbered **0048–0050**: rc14 owns 0046
(`add_broadcast_body_video`) and rc15 (feat/runtime-settings, D34) owns 0047 (`add_commerce_settings_versions`).
