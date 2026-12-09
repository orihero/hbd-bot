"""Template 2, *Ayozli Deraza* — Qorqiz breathes on the window and the frost thaws into the name.

Research §7.2. Written in *siz*, so it works for any recipient. Qorqiz never speaks on camera:
her mouth is behind her scarf or her mittens, and every line is Google TTS off-screen.

======  ============  =======  =================================================
order   segment       kind     content
======  ============  =======  =================================================
1       hook          static   black; three knocks; frost creeps in from the corners
2       peek          static   Qorqiz peeks through a wiped circle in the frost
3       breath        static   outside, in profile, she blows a glittering breath
4       name          dynamic  the frosted pane: the name thaws, warm room behind
5       pullback      static   inside: fireworks over the city through the window
6       endcard       dynamic  the name in gold, greeting, @bayram_uzbot
======  ============  =======  =================================================

Plates (``var/newyear/plates/qorqiz``): ``peek.mp4 breath.mp4 pullback.mp4`` (Flow),
``frost.jpg`` (the frosted pane) and ``clear.jpg`` (the warm room through a window), both Flow
stills, and ``music.mp3`` (Lyria). The two stills are not framed alike, so the room seen
through the letters is a blurred crop of the clear still, not a matched plate.
"""

from __future__ import annotations

import json
import math
import random
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Final

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter

from bayram.newyear import fx, tts
from bayram.newyear.photo import oval_frame
from bayram.newyear.templates.common import (
    PHOTO_END_NAME_Y,
    SIZE,
    Cue,
    build_bed,
    cover,
    frames,
    gold_endcard,
    last_frame,
    mix_order_audio,
    music,
    normalize_clip,
    synth,
    voice,
)
from bayram.newyear.typeset import FONT_DISPLAY, FONT_SERIF, FittedText, fit_text, font, text_mask
from bayram.newyear.video import FPS, encode_frames

__all__ = ["TEMPLATE", "Qorqiz"]

VOICE: Final[str] = "Sulafat"
STYLE: Final[dict[str, str]] = {
    "uz": "Say in Uzbek, as Qorqiz, a kind, gentle young woman with a soft, warm, smiling voice, "
    "speaking tenderly but at a natural, brisk, lively pace",
    "ru": "Say in Russian, as Snegurochka, a kind, gentle young woman with a soft, warm, smiling "
    "voice, speaking tenderly but at a natural, brisk, lively pace",
}
NAME_STYLE: Final[str] = (
    "Say softly and warmly, with a gentle smile, like a kind young woman tenderly calling a dear "
    "person's name"
)
LINES: Final[dict[str, dict[str, str]]] = {
    "uz": {
        "intro": "Salom! Bu men — Qorqiz, Qorboboning nevarasi.",
        "search": "Bu kecha butun shaharni aylanib, eng iliq derazalarni qidirdim.",
        "here": "Mana — sizning derazangiz!",
        "found": "Bu tabrik — aynan siz uchun.",
        "wish": "Uyingizda nur va iliqlik boʻlsin, orzularingiz ushalsin!",
        "close": "Yangi yilingiz muborak boʻlsin!",
    },
    "ru": {
        "intro": "Здравствуйте! Это я — Снегурочка, внучка Дедушки Мороза.",
        "search": "Этой ночью я обошла весь город и искала самые тёплые окна.",
        "here": "И вот — ваше окно!",
        "found": "Это поздравление — именно для вас.",
        "wish": "Пусть в вашем доме будут свет и тепло, а мечты — сбываются!",
        "close": "С Новым годом!",
    },
}
HOOK_TEXT: Final[dict[str, str]] = {
    "uz": "Kimdir derazangizni\ntaqillatyapti…",
    "ru": "Кто-то стучит\nв ваше окно…",
}
CARD: Final[dict[str, tuple[str, str]]] = {
    "uz": ("Yangi yilingiz muborak boʻlsin!", "Yaqinlaringizni ismlari bilan tabriklang"),
    "ru": ("С Новым годом!", "Поздравьте близких по имени"),
}

NAME_SLOT_S: Final[float] = tts.MAX_NAME_SECONDS
HOOK_S: Final[float] = 2.5
PEEK_S: Final[float] = 5.0
CLIP_S: Final[float] = 5.9  # usable length of a 6 s Flow clip

PANE_BOX: Final[tuple[int, int]] = (600, 420)
PANE_CENTER: Final[tuple[int, int]] = (360, 600)
#: With a photo: the face thaws out of the frost first, the name under it.
PHOTO_H: Final[int] = 470
PHOTO_CENTER: Final[tuple[int, int]] = (360, 470)
PHOTO_NAME_CENTER: Final[tuple[int, int]] = (360, 940)
PHOTO_NAME_BOX: Final[tuple[int, int]] = (600, 300)
PANE_WEIGHT: Final[int] = 800
PANE_SIZES: Final[tuple[int, int]] = (44, 170)
END_BOX: Final[tuple[int, int]] = (630, 270)
END_CENTER: Final[tuple[int, int]] = (360, 520)
END_WEIGHT: Final[int] = 700
END_SIZES: Final[tuple[int, int]] = (48, 130)
#: The warm room behind the frost: the inner pane of ``clear.jpg`` (768x1376), as fractions.
ROOM_CROP: Final[tuple[float, float, float, float]] = (0.18, 0.2, 0.82, 0.62)


@dataclass(frozen=True, slots=True)
class Timeline:
    hook: float
    peek: float
    breath: float
    breath_speed: float
    window_start: float
    window: float
    name_at: float
    pullback: float
    pullback_speed: float
    endcard: float
    total: float
    at: dict[str, float]


@dataclass(frozen=True, slots=True)
class NameLayout:
    pane: FittedText
    endcard: FittedText


def _voice(lang: str) -> tts.Voice:
    return tts.native(tts.Voice(VOICE, STYLE[lang]), lang)


def _sfx(directory: Path) -> dict[str, Path]:
    return {
        "knock": synth(
            directory / "knock.wav",
            "0.9*sin(2*PI*190*t)*exp(-55*t)+0.5*(random(0)*2-1)*exp(-160*t)",
            0.25,
        ),
        "crackle": synth(
            directory / "crackle.wav",
            "0.18*(random(0)*2-1)*gt(sin(2*PI*29*t)*sin(2*PI*11*t),0.55)*(1-t/2.2)",
            2.2,
        ),
        "shimmer": synth(
            directory / "shimmer.wav",
            "0.10*sin(2*PI*(1800+900*t)*t)*sin(PI*t/1.6)+0.06*sin(2*PI*2637*t)*exp(-2*t)",
            1.6,
        ),
        "chime": synth(
            directory / "chime.wav",
            "0.22*(sin(2*PI*2093*t)+0.5*sin(2*PI*3136*t))*exp(-2.5*t)",
            1.4,
        ),
    }


class Qorqiz:
    id: Final[str] = "qorqiz"
    version: Final[str] = "v1"
    languages: Final[tuple[str, ...]] = ("uz", "ru")
    takes_photo: Final[bool] = True

    def layout(self, name: str) -> NameLayout | None:
        pane = fit_text(
            name, font_name=FONT_DISPLAY, weight=PANE_WEIGHT, box=PANE_BOX,
            min_size=PANE_SIZES[0], max_size=PANE_SIZES[1],
        )  # fmt: skip
        end = fit_text(
            name + ",", font_name=FONT_SERIF, weight=END_WEIGHT, box=END_BOX,
            min_size=END_SIZES[0], max_size=END_SIZES[1],
        )  # fmt: skip
        if pane is None or end is None:
            return None
        return NameLayout(pane=pane, endcard=end)

    def photo_layout(self, layout: NameLayout, name: str) -> NameLayout | None:
        """The same name re-fitted for the shorter box under a photo."""
        pane = fit_text(
            name, font_name=FONT_DISPLAY, weight=PANE_WEIGHT, box=PHOTO_NAME_BOX,
            min_size=PANE_SIZES[0], max_size=PANE_SIZES[1],
        )  # fmt: skip
        return None if pane is None else NameLayout(pane=pane, endcard=layout.endcard)

    # ------------------------------------------------------------------ build

    def _timeline(self, d: dict[str, float]) -> Timeline:
        at: dict[str, float] = {"intro": HOOK_S + 0.2}
        at["search"] = max(at["intro"] + d["intro"] + 0.35, HOOK_S + PEEK_S + 0.1)
        at["here"] = at["search"] + d["search"] + 0.3
        window_start = max(at["here"] - 0.2, HOOK_S + PEEK_S + 3.0)
        breath = window_start - HOOK_S - PEEK_S
        name_at = at["here"] + d["here"] + 0.35
        window = (name_at - window_start) + NAME_SLOT_S + 0.25 + d["found"] + 0.4
        at["wish"] = window_start + window + 0.3
        pullback = max(5.0, d["wish"] + 0.7)
        at["close"] = window_start + window + pullback + 0.4
        endcard = max(4.0, d["close"] + 1.6)
        return Timeline(
            hook=HOOK_S,
            peek=PEEK_S,
            breath=breath,
            breath_speed=min(1.0, CLIP_S / breath),
            window_start=window_start,
            window=window,
            name_at=name_at,
            pullback=pullback,
            pullback_speed=min(1.0, CLIP_S / pullback),
            endcard=endcard,
            total=window_start + window + pullback + endcard,
            at=at,
        )

    def build(self, plates: Path, master: Path, lang: str, cache: Path) -> list[Path]:
        lines = {k: tts.speak(v, _voice(lang), cache) for k, v in LINES[lang].items()}
        tl = self._timeline({k: tts.duration_s(p) for k, p in lines.items()})
        master.mkdir(parents=True, exist_ok=True)
        (master / "layout.json").write_text(json.dumps(asdict(tl), indent=1), encoding="utf-8")
        (master / "found.wav").write_bytes(lines["found"].read_bytes())

        hook = master / "hook.mp4"
        encode_frames(_hook(plates, HOOK_TEXT[lang]), hook)
        built = [
            hook,
            normalize_clip(plates / "peek.mp4", master / "peek.mp4", start=0.3, duration=tl.peek),
            normalize_clip(
                plates / "breath.mp4", master / "breath.mp4",
                start=0.0, duration=tl.breath, speed=tl.breath_speed,
            ),
            normalize_clip(
                plates / "pullback.mp4", master / "pullback.mp4",
                start=0.0, duration=tl.pullback, speed=tl.pullback_speed,
            ),
        ]  # fmt: skip
        last_frame(master / "pullback.mp4").save(master / "endcard_base.png")

        sfx = _sfx(master.parent / "sfx")
        cues = [
            music(plates / "music.mp3", 1.6),
            *(Cue(sfx["knock"], at, 0.9) for at in (0.15, 0.45, 0.75)),
            Cue(sfx["crackle"], 0.9, 0.8),
            *(voice(lines[k], tl.at[k]) for k in ("intro", "search", "here", "wish", "close")),
            Cue(sfx["shimmer"], tl.name_at - 0.6, 0.8),
            Cue(sfx["chime"], tl.total - tl.endcard + 0.1, 0.6),
        ]
        built.append(build_bed(cues, master / "bed.wav", duration=tl.total))
        return built

    # ------------------------------------------------------------------ per order

    def render_order(
        self,
        name: str,
        layout: NameLayout,
        plates: Path,
        master: Path,
        work: Path,
        lang: str,
        *,
        seed: int,
        cache: Path,
        photo: Image.Image | None = None,
    ) -> tuple[list[Path], Path]:
        tl = Timeline(**json.loads((master / "layout.json").read_text(encoding="utf-8")))
        if photo is not None:
            layout = self.photo_layout(layout, name) or layout
        sfx = _sfx(master.parent / "sfx")
        spoken = tts.speak_name(name, tts.native(tts.Voice(VOICE, NAME_STYLE), lang), cache)
        spoken_s = tts.duration_s(spoken) if spoken else 0.8
        found_at = tl.name_at + spoken_s + 0.3

        window = work / "name.mp4"
        encode_frames(
            _thaw(
                plates, layout.pane, seconds=tl.window,
                thaw_at=tl.name_at - tl.window_start - 0.3, seed=seed, photo=photo,
            ),
            window,
        )  # fmt: skip
        endcard = work / "endcard.mp4"
        greeting, footer = CARD[lang]
        encode_frames(
            gold_endcard(
                Image.open(master / "endcard_base.png").convert("RGB"), layout.endcard,
                weight=END_WEIGHT,
                center=END_CENTER if photo is None else (360, PHOTO_END_NAME_Y),
                greeting=greeting, footer=footer, seconds=tl.endcard, seed=seed, photo=photo,
            ),
            endcard,
        )  # fmt: skip
        cues = [
            (voice(spoken, tl.name_at) if spoken else Cue(sfx["chime"], tl.name_at)),
            voice(master / "found.wav", found_at),
        ]
        audio = mix_order_audio(master / "bed.wav", cues, work / "audio.m4a", duration=tl.total)
        segments = [
            master / "hook.mp4",
            master / "peek.mp4",
            master / "breath.mp4",
            window,
            master / "pullback.mp4",
            endcard,
        ]
        return segments, audio


# --------------------------------------------------------------------------- frames


def _frost(plates: Path) -> Image.Image:
    return cover(Image.open(plates / "frost.jpg").convert("RGB"))


def _room(plates: Path) -> Image.Image:
    clear = Image.open(plates / "clear.jpg").convert("RGB")
    w, h = clear.size
    left, top, right, bottom = ROOM_CROP
    room = cover(clear.crop((int(left * w), int(top * h), int(right * w), int(bottom * h))))
    room = ImageEnhance.Brightness(room).enhance(1.25)
    return room.filter(ImageFilter.GaussianBlur(4))


def _corner_field(seed: int) -> Image.Image:
    """Distance from the nearest corner plus low-frequency noise: frost grows along it."""
    w, h = 90, 160
    rng = random.Random(seed)
    field = Image.new("L", (w, h))
    diag = math.hypot(w, h) / 2
    for y in range(h):
        for x in range(w):
            d = min(math.hypot(x - cx, y - cy) for cx in (0, w) for cy in (0, h)) / diag
            field.putpixel((x, y), int(min(255, max(0, (d * 0.85 + rng.uniform(0, 0.15)) * 255))))
    return field.resize(SIZE, Image.Resampling.BICUBIC).filter(ImageFilter.GaussianBlur(6))


def _hook(plates: Path, text: str) -> Iterator[Image.Image]:
    frost = ImageEnhance.Brightness(_frost(plates)).enhance(0.75)
    field = _corner_field(7)
    black = Image.new("RGB", SIZE, (0, 0, 0))
    face = font(FONT_DISPLAY, 44, 600)
    for i in range(frames(HOOK_S)):
        t = i / FPS
        reach = int(255 * fx.smoothstep((t - 0.7) / 1.8) * 1.05)
        mask = field.point(lambda v, r=reach: 255 if v < r - 10 else (0 if v > r else (r - v) * 25))
        frame = Image.composite(frost, black, mask)
        a = fx.smoothstep((t - 0.2) / 0.6)
        if a > 0:
            draw = ImageDraw.Draw(frame)
            for dx, dy, color in ((2, 3, (0, 0, 0)), (0, 0, (240, 246, 255))):
                draw.multiline_text(
                    (360 + dx, 640 + dy), text, font=face, anchor="mm", align="center",
                    spacing=14, fill=fx._scale(color, a),
                )  # fmt: skip
        yield frame


def _thaw(
    plates: Path,
    fitted: FittedText,
    *,
    seconds: float,
    thaw_at: float,
    seed: int,
    photo: Image.Image | None = None,
) -> Iterator[Image.Image]:
    frost = _frost(plates)
    room = _room(plates)
    center = PANE_CENTER if photo is None else PHOTO_NAME_CENTER
    mask = text_mask(fitted, font_name=FONT_DISPLAY, weight=PANE_WEIGHT, canvas=SIZE, center=center)
    face: tuple[Image.Image, Image.Image] | None = None
    if photo is not None:  # full-canvas photo layer + its soft oval alpha
        sprite = oval_frame(photo, PHOTO_H, warmth=0.22, feather=0.06)
        layer_rgb = Image.new("RGB", SIZE, (0, 0, 0))
        layer_a = Image.new("L", SIZE, 0)
        xy = (PHOTO_CENTER[0] - sprite.width // 2, PHOTO_CENTER[1] - sprite.height // 2)
        layer_rgb.paste(sprite.convert("RGB"), xy)
        layer_a.paste(sprite.getchannel("A"), xy)
        face = (layer_rgb, layer_a)
    face_at = max(0.4, thaw_at - 1.8)
    melt = mask.filter(ImageFilter.MaxFilter(3))
    halo = mask.filter(ImageFilter.MaxFilter(25)).filter(ImageFilter.GaussianBlur(26))
    halo = halo.point(lambda v: min(255, v * 2))
    lit = ImageChops.screen(
        ImageEnhance.Brightness(room).enhance(1.5), Image.new("RGB", SIZE, (150, 96, 20))
    )
    rim = ImageChops.offset(mask, 2, 3).filter(ImageFilter.GaussianBlur(3))
    glow = Image.composite(
        Image.new("RGB", SIZE, (255, 178, 80)), Image.new("RGB", SIZE, 0),
        mask.filter(ImageFilter.GaussianBlur(10)),
    )  # fmt: skip
    night = Image.new("RGB", SIZE, (14, 22, 48))
    rng = random.Random(seed)
    box = mask.getbbox() or (0, 0, 1, 1)
    candidates = (
        (rng.randrange(box[0], box[2]), rng.randrange(box[1], box[3])) for _ in range(4000)
    )
    stroke = sorted(p for p in candidates if fx._value(mask.getpixel(p) or 0) > 160)
    twinkles = [
        (rng.uniform(40, 680), rng.uniform(80, 1200), rng.uniform(0, 6.28)) for _ in range(40)
    ]
    thaw_s, run_s = 1.5, 1.4
    for i in range(frames(seconds)):
        t = i / FPS
        u = fx.smoothstep((t - thaw_at) / thaw_s)
        frame = frost
        if face is not None:  # the face melts through first; a breath of frost stays on it
            v = fx.smoothstep((t - face_at) / 1.6)
            if v > 0:
                frame = Image.composite(face[0], frame, face[1].point(lambda a, k=v: a * 0.88 * k))
        if u > 0:
            frame = Image.composite(night, frame, halo.point(lambda v, k=u: v * 0.72 * k))
            frame = Image.composite(night, frame, rim.point(lambda v, k=u: v * 0.8 * k))
            soft = melt.filter(ImageFilter.GaussianBlur(1 + 9 * (1 - u)))
            frame = Image.composite(lit, frame, soft.point(lambda v, k=u: v * k))
        layer = Image.new("RGB", SIZE, (0, 0, 0))
        if u > 0:
            pulse = 0.4 + 0.12 * math.sin((t - thaw_at) * 3)
            layer = glow.point(lambda v, k=u * pulse: v * k)
        draw = ImageDraw.Draw(layer)
        run = (t - thaw_at - 0.3) / run_s
        if stroke and 0 <= run <= 1:
            head = int(run * (len(stroke) - 1))
            for j in range(max(0, head - 40), head + 1, 4):
                sx, sy = stroke[j]
                k = 1 - (head - j) / 40
                r = 1.5 + 3 * k
                draw.ellipse((sx - r, sy - r, sx + r, sy + r), fill=fx._scale((255, 246, 220), k))
        for x, y, ph in twinkles:
            k = max(0.0, math.sin(ph + t * 2.6)) ** 4
            if k > 0.05:
                r = 2 + 6 * k
                c = fx._scale((235, 245, 255), k)
                draw.line((x - r, y, x + r, y), fill=c)
                draw.line((x, y - r, x, y + r), fill=c)
        frame = fx.add_glow(frame, layer, radius=8)
        zoom = 1.0 + 0.05 * (t / seconds)
        zw, zh = int(720 / zoom), int(1280 / zoom)
        yield frame.crop(
            ((720 - zw) // 2, (1280 - zh) // 2, (720 + zw) // 2, (1280 + zh) // 2)
        ).resize(SIZE, Image.Resampling.BILINEAR)


TEMPLATE: Final[Qorqiz] = Qorqiz()
