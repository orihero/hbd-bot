"""Template 3, *Chaqqon va Yoʻqolgan Yorliq* — Qorbobo's helper finds the lost gift tag.

Research §7.3. Slapstick for small children. Chaqqon never talks on screen (his mouth is behind
boxes and mittens); his voice is Google TTS, pitched up a little, and he says the name at the
moment the stamp slams the tag.

======  ============  =======  =================================================
order   segment       kind     content
======  ============  =======  =================================================
1       hook          static   the gift tower crashes, Chaqqon pops out; caption
2       conveyor      static   one lonely box with a blank tag
3       teapot        static   the search: inside the giant choynak (a still, moved)
4       name          dynamic  the kraft tag: the name is stamped in red ink
5       run           static   he runs off with the gift to Doʻmboq
6       endcard       dynamic  the name in gold, greeting, @bayram_uzbot
======  ============  =======  =================================================

Plates (``var/newyear/plates/chaqqon``): ``crash.mp4 conveyor.mp4 run.mp4`` (Flow),
``teapot.jpg`` and ``tag.jpg`` (Flow stills; a ``teapot.mp4`` replaces the still if added),
``music.mp3`` (Lyria). With a photo, it is a snapshot clipped to the tag above the name.
"""

from __future__ import annotations

import json
import math
import random
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Final

from PIL import Image, ImageChops, ImageDraw

from bayram.newyear import fx, tts
from bayram.newyear.photo import snapshot
from bayram.newyear.templates.common import (
    CHIPMUNK,
    PHOTO_END_NAME_Y,
    SIZE,
    Cue,
    Move,
    build_bed,
    caption_png,
    cover,
    frames,
    gold_endcard,
    last_frame,
    mix_order_audio,
    music,
    plate_segment,
    process_audio,
    synth,
    synth_noise,
    voice,
)
from bayram.newyear.typeset import FONT_DISPLAY, FONT_SERIF, FittedText, fit_text, font, text_mask
from bayram.newyear.video import FPS, encode_frames

__all__ = ["TEMPLATE", "Chaqqon"]

VOICE: Final[str] = "Puck"
STYLE: Final[dict[str, str]] = {
    "uz": "Say in Uzbek, as Chaqqon, a tiny, quick, cheerful, mischievous cartoon helper boy, "
    "bouncy and excited, at a fast lively pace",
    "ru": "Say in Russian, as Shustrik, a tiny, quick, cheerful, mischievous cartoon helper boy, "
    "bouncy and excited, at a fast lively pace",
}
NAME_STYLE: Final[str] = "Shout happily and proudly, like an excited little cartoon helper"
LINES: Final[dict[str, dict[str, str]]] = {
    "uz": {
        "voy": "Voy-voy!",
        "intro": "Men — Chaqqon, Qorboboning yordamchisi! Hamma sovgʻalar tarqatildi… "
        "faqat shu bittasi qoldi. Bu kimniki ekan?",
        "search": "Archa tagida yoʻq… choynakda ham yoʻq…",
        "found": "Topdim! Mana yorliq!",
        "after": "Bu sovgʻa — senga! Hoziroq olib boraman!",
        "close": "Yangi yil muborak!",
    },
    "ru": {
        "voy": "Ой-ой-ой!",
        "intro": "Я — Шустрик, помощник Дедушки Мороза! Все подарки розданы… "
        "остался только этот. Чей же он?",
        "search": "Под ёлкой нет… в чайнике нет…",
        "found": "Нашёл! Вот бирка!",
        "after": "Этот подарок — тебе! Уже несу!",
        "close": "С Новым годом!",
    },
}
HOOK_TEXT: Final[dict[str, str]] = {
    "uz": "Bitta sovgʻa egasiz qoldi!",
    "ru": "Остался один подарок\nбез хозяина!",
}
RIBBON: Final[dict[str, str]] = {"uz": "TOPILDI!", "ru": "НАШЁЛСЯ!"}
CARD: Final[dict[str, tuple[str, str]]] = {
    "uz": ("Yangi yil muborak!", "Yaqinlaringizni ismlari bilan tabriklang"),
    "ru": ("С Новым годом!", "Поздравьте близких по имени"),
}

NAME_SLOT_S: Final[float] = tts.MAX_NAME_SECONDS
HOOK_S: Final[float] = 3.6
INK: Final[tuple[int, int, int]] = (176, 22, 28)
#: The tag's clear upper part (the mittens cover its sides from y≈520 down).
TAG_BOX: Final[tuple[int, int]] = (440, 210)
TAG_CENTER: Final[tuple[int, int]] = (355, 440)
PHOTO_TAG_BOX: Final[tuple[int, int]] = (440, 170)
PHOTO_TAG_CENTER: Final[tuple[int, int]] = (355, 430)
#: With a photo: a snapshot between the mittens, under the name.
PHOTO_CENTER: Final[tuple[int, int]] = (355, 735)
PHOTO_H: Final[int] = 260
TAG_WEIGHT: Final[int] = 900
TAG_SIZES: Final[tuple[int, int]] = (34, 150)
END_BOX: Final[tuple[int, int]] = (630, 270)
END_CENTER: Final[tuple[int, int]] = (360, 520)
END_WEIGHT: Final[int] = 700
END_SIZES: Final[tuple[int, int]] = (48, 130)


@dataclass(frozen=True, slots=True)
class Timeline:
    hook: float
    conveyor: float
    teapot: float
    window_start: float
    window: float
    name_at: float
    run: float
    endcard: float
    total: float
    at: dict[str, float]


@dataclass(frozen=True, slots=True)
class NameLayout:
    tag: FittedText
    tag_photo: FittedText
    endcard: FittedText


def _voice(lang: str) -> tts.Voice:
    return tts.native(tts.Voice(VOICE, STYLE[lang]), lang)


def _pitched(path: Path) -> Path:
    return process_audio(path, path.with_name(path.stem + ".chip.wav"), CHIPMUNK)


def _sfx(directory: Path) -> dict[str, Path]:
    return {
        "crash": synth_noise(
            directory / "crash.wav",
            "lowpass=f=2500,volume=2.2,afade=t=out:st=0.05:d=0.9",
            1.0,
        ),
        "stamp": synth(
            directory / "stamp.wav",
            "1.0*sin(2*PI*(95-40*t)*t)*exp(-18*t)+0.4*(random(0)*2-1)*exp(-60*t)",
            0.45,
        ),
        "drum": synth(
            directory / "drumroll.wav",
            "0.35*(random(0)*2-1)*(0.6+0.4*sin(2*PI*22*t))*min(1,t*2)",
            1.2,
        ),
        "cymbal": synth_noise(
            directory / "cymbal.wav", "highpass=f=4000,volume=1.4,afade=t=out:st=0:d=1.6", 1.6
        ),
        "boing": synth(
            directory / "boing.wav",
            "0.3*sin(2*PI*(220+180*sin(2*PI*6*t)*exp(-3*t))*t)*exp(-3*t)",
            0.9,
        ),
    }


class Chaqqon:
    id: Final[str] = "chaqqon"
    version: Final[str] = "v1"
    languages: Final[tuple[str, ...]] = ("uz", "ru")
    takes_photo: Final[bool] = True

    def layout(self, name: str) -> NameLayout | None:
        def fit(box: tuple[int, int]) -> FittedText | None:
            return fit_text(
                name, font_name=FONT_DISPLAY, weight=TAG_WEIGHT, box=box,
                min_size=TAG_SIZES[0], max_size=TAG_SIZES[1],
            )  # fmt: skip

        tag, tag_photo = fit(TAG_BOX), fit(PHOTO_TAG_BOX)
        end = fit_text(
            name + ",", font_name=FONT_SERIF, weight=END_WEIGHT, box=END_BOX,
            min_size=END_SIZES[0], max_size=END_SIZES[1],
        )  # fmt: skip
        if tag is None or tag_photo is None or end is None:
            return None
        return NameLayout(tag=tag, tag_photo=tag_photo, endcard=end)

    # ------------------------------------------------------------------ build

    def _timeline(self, d: dict[str, float]) -> Timeline:
        at = {"voy": 0.45, "intro": HOOK_S + 0.15}
        conveyor = max(4.0, d["intro"] + 0.45)
        at["search"] = HOOK_S + conveyor + 0.15
        teapot = max(3.0, d["search"] + 0.5)
        window_start = HOOK_S + conveyor + teapot
        at["found"] = window_start + 0.2
        name_at = at["found"] + d["found"] + 0.45
        window = (name_at - window_start) + NAME_SLOT_S + 1.4
        at["after"] = window_start + window + 0.2
        run = max(4.5, d["after"] + 0.7)
        at["close"] = window_start + window + run + 0.45
        endcard = max(4.0, d["close"] + 1.8)
        return Timeline(
            hook=HOOK_S,
            conveyor=conveyor,
            teapot=teapot,
            window_start=window_start,
            window=window,
            name_at=name_at,
            run=run,
            endcard=endcard,
            total=window_start + window + run + endcard,
            at=at,
        )

    def build(self, plates: Path, master: Path, lang: str, cache: Path) -> list[Path]:
        raw = {k: tts.speak(v, _voice(lang), cache) for k, v in LINES[lang].items()}
        lines = {k: _pitched(p) for k, p in raw.items()}
        tl = self._timeline({k: tts.duration_s(p) for k, p in lines.items()})
        master.mkdir(parents=True, exist_ok=True)
        (master / "layout.json").write_text(json.dumps(asdict(tl), indent=1), encoding="utf-8")

        caption = caption_png(HOOK_TEXT[lang], master / "caption.png", y=1080)
        built = [
            plate_segment(plates, "crash", master / "hook.mp4", duration=tl.hook,
                          clip_s=3.95, caption=caption),
            plate_segment(plates, "conveyor", master / "conveyor.mp4", duration=tl.conveyor),
            plate_segment(plates, "teapot", master / "teapot.mp4", duration=tl.teapot,
                          move=Move(zoom=(1.0, 1.12), pan=((0.4, 0.45), (0.45, 0.4))), seed=3),
            plate_segment(plates, "run", master / "run.mp4", duration=tl.run),
        ]  # fmt: skip
        last_frame(master / "run.mp4").save(master / "endcard_base.png")

        sfx = _sfx(master.parent / "sfx")
        ec = tl.total - tl.endcard
        cues = [
            music(plates / "music.mp3", 0.0),
            Cue(sfx["crash"], 0.05, 0.9),
            *(voice(lines[k], tl.at[k]) for k in ("voy", "intro", "search", "found", "after")),
            Cue(sfx["boing"], tl.at["search"] + 0.2, 0.6),
            Cue(sfx["drum"], tl.name_at - 1.2, 0.8),
            voice(lines["close"], tl.at["close"]),
            Cue(sfx["cymbal"], ec + 0.1, 0.5),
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
        sfx = _sfx(master.parent / "sfx")
        spoken = tts.speak_name(name, tts.native(tts.Voice(VOICE, NAME_STYLE), lang), cache)
        name_clip = _pitched(spoken) if spoken else None

        window = work / "name.mp4"
        encode_frames(
            _tag(
                plates, layout.tag if photo is None else layout.tag_photo,
                seconds=tl.window, stamp_at=tl.name_at - tl.window_start, seed=seed,
                ribbon=RIBBON[lang], photo=photo,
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
        cues = [Cue(sfx["stamp"], tl.name_at - 0.05, 1.0), Cue(sfx["cymbal"], tl.name_at + 0.7)]
        if name_clip is not None:
            cues.append(voice(name_clip, tl.name_at + 0.1))
        audio = mix_order_audio(master / "bed.wav", cues, work / "audio.m4a", duration=tl.total)
        segments = [
            master / "hook.mp4",
            master / "conveyor.mp4",
            master / "teapot.mp4",
            window,
            master / "run.mp4",
            endcard,
        ]
        return segments, audio


# --------------------------------------------------------------------------- frames


def _grain(seed: int) -> Image.Image:
    rng = random.Random(seed)
    small = Image.new("L", (180, 320))
    small.putdata([rng.randint(150, 255) for _ in range(180 * 320)])
    return small.resize(SIZE, Image.Resampling.BILINEAR)


def _tag(
    plates: Path,
    fitted: FittedText,
    *,
    seconds: float,
    stamp_at: float,
    seed: int,
    ribbon: str,
    photo: Image.Image | None,
) -> Iterator[Image.Image]:
    plate = cover(Image.open(plates / "tag.jpg").convert("RGB"))
    center = TAG_CENTER if photo is None else PHOTO_TAG_CENTER
    mask = text_mask(fitted, font_name=FONT_DISPLAY, weight=TAG_WEIGHT, canvas=SIZE, center=center)
    mask = mask.rotate(-4, resample=Image.Resampling.BICUBIC, center=center)
    ink = ImageChops.multiply(mask, _grain(seed))
    bbox = mask.getbbox() or (0, 0, 1, 1)
    red = Image.new("RGB", SIZE, INK)
    if photo is not None:
        snap = snapshot(photo, PHOTO_H, angle=4)
        plate.paste(
            snap.convert("RGB"),
            (PHOTO_CENTER[0] - snap.width // 2, PHOTO_CENTER[1] - snap.height // 2),
            snap.getchannel("A"),
        )
    banner = _ribbon(ribbon)
    rng = random.Random(seed)
    confetti = [
        (
            rng.uniform(-1, 1) * 9,
            rng.uniform(-14, -5),
            rng.choice(((240, 60, 60), (250, 200, 60), (70, 170, 240), (90, 200, 120))),
            rng.uniform(0, 6.28),
        )
        for _ in range(70)
    ]
    origin = ((bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2)
    for i in range(frames(seconds)):
        t = i / FPS
        frame = plate.copy()
        s = t - stamp_at
        if s >= 0:
            k = min(1.0, s / 0.12)
            scale = 1.3 - 0.3 * k
            alpha = ink.point(lambda v, a=0.4 + 0.6 * k: v * a)
            if scale > 1.001:
                w, h = round(720 * scale), round(1280 * scale)
                big = alpha.resize((w, h), Image.Resampling.BILINEAR)
                ox, oy = round(origin[0] * scale - origin[0]), round(origin[1] * scale - origin[1])
                alpha = big.crop((ox, oy, ox + 720, oy + 1280))
            frame = Image.composite(red, frame, alpha)
            if s >= 0.7:
                u = fx.smoothstep((s - 0.7) / 0.35)
                below = bbox[3] + 30 if photo is None else PHOTO_CENTER[1] + PHOTO_H // 2 + 40
                y = round(below + (1 - u) * 60)
                frame.paste(
                    banner.convert("RGB"),
                    (360 - banner.width // 2, y),
                    banner.getchannel("A").point(lambda v, a=u: v * a),
                )
            if s < 1.6:  # confetti from the stamp
                draw = ImageDraw.Draw(frame)
                for vx, vy, color, ph in confetti:
                    cx = origin[0] + vx * s * 60
                    cy = origin[1] + (vy * s + 9 * s * s) * 60
                    r = 5 + 2 * math.sin(ph + s * 12)
                    draw.rectangle((cx - r, cy - r / 2, cx + r, cy + r / 2), fill=color)
        shake = 0.0
        if 0 <= s < 0.3:
            shake = 10 * (1 - s / 0.3)
        if shake:
            dx = round(math.sin(s * 90) * shake)
            dy = round(math.cos(s * 70) * shake)
            frame = ImageChops.offset(frame, dx, dy)
        yield frame


def _ribbon(text: str) -> Image.Image:
    face = font(FONT_DISPLAY, 54, 800)
    probe = ImageDraw.Draw(Image.new("L", (1, 1)))
    left, top, right, bottom = probe.textbbox((0, 0), text, font=face)
    w, h = round(right - left) + 90, round(bottom - top) + 40
    out = Image.new("RGBA", (w + 40, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(out)
    notch = h // 2
    draw.polygon(
        [
            (0, 0),
            (w + 40, 0),
            (w + 40 - notch // 2, notch),
            (w + 40, h),
            (0, h),
            (notch // 2, notch),
        ],
        fill=(212, 160, 40, 255),
    )
    draw.rectangle((20, 6, w + 20, h - 6), outline=(255, 226, 140, 255), width=3)
    draw.text(((w + 40) / 2, h / 2), text, font=face, anchor="mm", fill=(255, 255, 255, 255))
    return out


TEMPLATE: Final[Chaqqon] = Chaqqon()
