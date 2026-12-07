"""Template 4, *Bugʻujonning Birinchi Parvozi* — the reindeer calf writes the name in the sky.

Research §7.4. For toddlers; the name is huge, so it also works muted. Bugʻujon never speaks;
Qorqiz narrates off-screen (her Google TTS voice) and says the name as the light trail
finishes writing it. There is no red nose anywhere.

======  ============  =======  =================================================
order   segment       kind     content
======  ============  =======  =================================================
1       hook          static   he pops out of a snowdrift at the lens; caption
2       takeoff       static   harnessed to the sleigh on a rooftop
3       flight        static   wobbling over the night city, antler-light trail
4       name          dynamic  the sky: a comet of light writes the name; fireworks
5       landing       static   a proud hop on a rooftop by a lit archa
6       endcard       dynamic  the name in gold, greeting, @bayram_uzbot
======  ============  =======  =================================================

Plates (``var/newyear/plates/bughujon``): ``faceplant takeoff flight landing`` as ``.jpg``
stills (a ``.mp4`` of the same stem replaces a still when added), ``sky.jpg`` (the empty
sky) and ``music.mp3`` (Lyria). With a photo, it appears in a gold oval among the stars.
"""

from __future__ import annotations

import json
import math
import random
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Final

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from bayram.newyear import fx, tts
from bayram.newyear.photo import appear, oval_frame
from bayram.newyear.templates.common import (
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
    plate_segment,
    synth,
    synth_noise,
)
from bayram.newyear.typeset import FONT_SERIF, FittedText, fit_text, text_mask
from bayram.newyear.video import FPS, encode_frames

__all__ = ["TEMPLATE", "Bughujon"]

VOICE: Final[str] = "Sulafat"
STYLE: Final[dict[str, str]] = {
    "uz": "Say in Uzbek, as Qorqiz, a kind, cheerful young woman telling a magical story to a "
    "small child, warm, lively and smiling, at a natural pace",
    "ru": "Say in Russian, as Snegurochka, a kind, cheerful young woman telling a magical story "
    "to a small child, warm, lively and smiling, at a natural pace",
}
NAME_STYLE: Final[str] = (
    "Say joyfully and warmly, like a kind young woman happily reading a child's name that just "
    "appeared in the night sky"
)
LINES: Final[dict[str, dict[str, str]]] = {
    "uz": {
        "intro": "Bu — Bugʻujon. Bugun u Qorboboning chanasini birinchi marta oʻzi olib uchyapti!",
        "wobble": "Voy, ehtiyot boʻl, Bugʻujon! Barakalla, uddalading!",
        "ask": "Qara, osmonga kimning ismini yozyapti?",
        "found": "Bu — sening isming!",
        "wish": "Yangi yilda senga sihat-salomatlik, quvonch va koʻp-koʻp sovgʻalar!",
        "close": "Yangi yil muborak!",
    },
    "ru": {
        "intro": "Это оленёнок Бугу. Сегодня он впервые сам везёт сани Дедушки Мороза!",
        "wobble": "Осторожно, Бугу! Молодец, справился!",
        "ask": "Смотри, чьё имя он пишет в небе?",
        "found": "Это твоё имя!",
        "wish": "Здоровья, радости и много-много подарков в Новом году!",
        "close": "С Новым годом!",
    },
}
HOOK_TEXT: Final[dict[str, str]] = {
    "uz": "Bugʻujon birinchi marta uchyapti!",
    "ru": "Бугу летит\nв первый раз!",
}
CARD: Final[dict[str, tuple[str, str]]] = {
    "uz": ("Yangi yil muborak!", "Yaqinlaringizni ismlari bilan tabriklang"),
    "ru": ("С Новым годом!", "Поздравьте близких по имени"),
}

NAME_SLOT_S: Final[float] = tts.MAX_NAME_SECONDS
HOOK_S: Final[float] = 3.0
WRITE_S: Final[float] = 1.8
SKY_BOX: Final[tuple[int, int]] = (630, 380)
SKY_CENTER: Final[tuple[int, int]] = (360, 560)
PHOTO_SKY_BOX: Final[tuple[int, int]] = (630, 260)
PHOTO_SKY_CENTER: Final[tuple[int, int]] = (360, 790)
PHOTO_CENTER: Final[tuple[int, int]] = (360, 390)
PHOTO_H: Final[int] = 330
SKY_WEIGHT: Final[int] = 800
SKY_SIZES: Final[tuple[int, int]] = (44, 170)
END_BOX: Final[tuple[int, int]] = (630, 270)
END_CENTER: Final[tuple[int, int]] = (360, 520)
END_WEIGHT: Final[int] = 700
END_SIZES: Final[tuple[int, int]] = (48, 130)


@dataclass(frozen=True, slots=True)
class Timeline:
    hook: float
    takeoff: float
    flight: float
    window_start: float
    window: float
    name_at: float
    landing: float
    endcard: float
    total: float
    at: dict[str, float]


@dataclass(frozen=True, slots=True)
class NameLayout:
    sky: FittedText
    sky_photo: FittedText
    endcard: FittedText


def _voice(lang: str) -> tts.Voice:
    return tts.Voice(VOICE, STYLE[lang])


def _sfx(directory: Path) -> dict[str, Path]:
    return {
        "poof": synth_noise(
            directory / "poof.wav", "lowpass=f=900,volume=2,afade=t=out:st=0.05:d=0.6", 0.7
        ),
        "whoosh": synth_noise(
            directory / "whoosh.wav",
            "bandpass=f=1200:w=900,volume=1.6,afade=t=in:d=0.6,afade=t=out:st=0.7:d=0.7",
            1.4,
        ),
        "shimmer": synth(
            directory / "shimmer.wav",
            "0.10*sin(2*PI*(1800+900*t)*t)*sin(PI*t/1.6)+0.06*sin(2*PI*2637*t)*exp(-2*t)",
            1.6,
        ),
        "pop": synth(
            directory / "pop.wav",
            "0.5*sin(2*PI*(160-80*t)*t)*exp(-9*t)+0.2*(random(0)*2-1)*exp(-25*t)",
            0.6,
        ),
        "bells": synth(
            directory / "bells.wav",
            "0.12*(sin(2*PI*2093*t)+sin(2*PI*2637*t))*(0.5+0.5*sin(2*PI*9*t))*exp(-1.2*t)",
            2.0,
        ),
    }


class Bughujon:
    id: Final[str] = "bughujon"
    version: Final[str] = "v1"
    languages: Final[tuple[str, ...]] = ("uz", "ru")
    takes_photo: Final[bool] = True

    def layout(self, name: str) -> NameLayout | None:
        def fit(box: tuple[int, int]) -> FittedText | None:
            return fit_text(
                name, font_name=FONT_SERIF, weight=SKY_WEIGHT, box=box,
                min_size=SKY_SIZES[0], max_size=SKY_SIZES[1],
            )  # fmt: skip

        sky, sky_photo = fit(SKY_BOX), fit(PHOTO_SKY_BOX)
        end = fit_text(
            name + ",", font_name=FONT_SERIF, weight=END_WEIGHT, box=END_BOX,
            min_size=END_SIZES[0], max_size=END_SIZES[1],
        )  # fmt: skip
        if sky is None or sky_photo is None or end is None:
            return None
        return NameLayout(sky=sky, sky_photo=sky_photo, endcard=end)

    def _timeline(self, d: dict[str, float]) -> Timeline:
        at = {"intro": HOOK_S + 0.2}
        takeoff = max(3.5, d["intro"] + 0.5)
        at["wobble"] = HOOK_S + takeoff + 0.2
        at["ask"] = at["wobble"] + d["wobble"] + 0.3
        flight = max(4.0, at["ask"] + d["ask"] + 0.3 - (HOOK_S + takeoff))
        window_start = HOOK_S + takeoff + flight
        name_at = window_start + WRITE_S + 0.2
        window = (name_at - window_start) + NAME_SLOT_S + 0.3 + d["found"] + 0.9
        at["wish"] = window_start + window + 0.2
        landing = max(4.0, d["wish"] + 0.6)
        at["close"] = window_start + window + landing + 0.45
        endcard = max(4.0, d["close"] + 1.8)
        return Timeline(
            hook=HOOK_S,
            takeoff=takeoff,
            flight=flight,
            window_start=window_start,
            window=window,
            name_at=name_at,
            landing=landing,
            endcard=endcard,
            total=window_start + window + landing + endcard,
            at=at,
        )

    def build(self, plates: Path, master: Path, lang: str, cache: Path) -> list[Path]:
        lines = {k: tts.speak(v, _voice(lang), cache) for k, v in LINES[lang].items()}
        tl = self._timeline({k: tts.duration_s(p) for k, p in lines.items()})
        master.mkdir(parents=True, exist_ok=True)
        (master / "layout.json").write_text(json.dumps(asdict(tl), indent=1), encoding="utf-8")
        (master / "found.wav").write_bytes(lines["found"].read_bytes())

        caption = caption_png(HOOK_TEXT[lang], master / "caption.png", y=1090)
        built = [
            plate_segment(plates, "faceplant", master / "hook.mp4", duration=tl.hook,
                          move=Move(zoom=(1.12, 1.0), shake=7), caption=caption, seed=11),
            plate_segment(plates, "takeoff", master / "takeoff.mp4", duration=tl.takeoff,
                          move=Move(zoom=(1.0, 1.14), pan=((0.45, 0.55), (0.6, 0.5))), seed=12),
            plate_segment(plates, "flight", master / "flight.mp4", duration=tl.flight,
                          move=Move(zoom=(1.05, 1.18), pan=((0.42, 0.45), (0.55, 0.4)), bob=9),
                          seed=13),
            plate_segment(plates, "landing", master / "landing.mp4", duration=tl.landing,
                          move=Move(zoom=(1.12, 1.0), pan=((0.5, 0.45), (0.5, 0.5))), seed=14),
        ]  # fmt: skip
        last_frame(master / "landing.mp4").save(master / "endcard_base.png")

        sfx = _sfx(master.parent / "sfx")
        ws = tl.window_start
        cues = [
            Cue(plates / "music.mp3", 0.0, 0.3),
            Cue(sfx["poof"], 0.05, 0.9),
            Cue(sfx["bells"], HOOK_S + tl.takeoff - 0.8, 0.7),
            Cue(sfx["whoosh"], HOOK_S + tl.takeoff + 0.1, 0.8),
            *(Cue(lines[k], tl.at[k]) for k in ("intro", "wobble", "ask", "wish", "close")),
            Cue(sfx["shimmer"], ws + 0.1, 0.9),
            Cue(sfx["shimmer"], ws + 1.0, 0.7),
            *(Cue(sfx["pop"], tl.name_at + 2.0 + 0.45 * k, 0.5) for k in range(5)),
            Cue(sfx["bells"], tl.total - tl.endcard + 0.2, 0.5),
        ]
        built.append(build_bed(cues, master / "bed.wav", duration=tl.total))
        return built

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
        spoken = tts.speak_name(name, tts.Voice(VOICE, NAME_STYLE), cache)
        spoken_s = tts.duration_s(spoken) if spoken else 0.0
        window = work / "name.mp4"
        encode_frames(
            _sky(
                plates, layout.sky if photo is None else layout.sky_photo,
                seconds=tl.window, write_at=0.3, seed=seed, photo=photo,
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
        cues = [Cue(master / "found.wav", tl.name_at + spoken_s + 0.3)]
        if spoken is not None:
            cues.append(Cue(spoken, tl.name_at))
        audio = mix_order_audio(master / "bed.wav", cues, work / "audio.m4a", duration=tl.total)
        segments = [
            master / "hook.mp4",
            master / "takeoff.mp4",
            master / "flight.mp4",
            window,
            master / "landing.mp4",
            endcard,
        ]
        return segments, audio


def _sky(
    plates: Path,
    fitted: FittedText,
    *,
    seconds: float,
    write_at: float,
    seed: int,
    photo: Image.Image | None,
) -> Iterator[Image.Image]:
    sky = cover(Image.open(plates / "sky.jpg").convert("RGB"))
    center = SKY_CENTER if photo is None else PHOTO_SKY_CENTER
    mask = text_mask(fitted, font_name=FONT_SERIF, weight=SKY_WEIGHT, canvas=SIZE, center=center)
    bbox = mask.getbbox() or (0, 0, 1, 1)
    gold = fx.gold_fill(SIZE, bbox[1], bbox[3])
    amber = Image.new("RGB", SIZE, (255, 170, 70))
    portrait = oval_frame(photo, PHOTO_H, warmth=0.1) if photo is not None else None
    bursts = fx.AmbientBursts(
        seed=seed, duration=seconds, area=(80, 120, 640, 480 if portrait is None else 260)
    )
    burst_from = write_at + WRITE_S + 1.0
    rng = random.Random(seed)
    trail: list[tuple[float, float, float]] = []
    span = bbox[2] - bbox[0]
    for i in range(frames(seconds)):
        t = i / FPS
        frame = sky.copy()
        layer = Image.new("RGB", SIZE, (0, 0, 0))
        if portrait is not None:
            k = fx.smoothstep((t - 0.1) / 0.8)
            if k > 0:
                shown = appear(portrait, k)
                frame.paste(
                    shown.convert("RGB"),
                    (PHOTO_CENTER[0] - portrait.width // 2, PHOTO_CENTER[1] - portrait.height // 2),
                    shown.getchannel("A"),
                )
        u = max(0.0, min(1.0, (t - write_at) / WRITE_S))
        if u > 0:
            edge = bbox[0] + span * u
            reveal = Image.new("L", SIZE, 0)
            ImageDraw.Draw(reveal).rectangle((0, 0, int(edge), 1280), fill=255)
            shown_mask = ImageChops.multiply(mask, reveal)
            halo = shown_mask.filter(ImageFilter.GaussianBlur(14)).point(lambda v: v * 0.45)
            layer = Image.composite(amber, layer, halo)
            frame = Image.composite(gold, frame, shown_mask)
            if u < 1:  # the comet at the writing edge, a sparkle trail behind it
                cy = (bbox[1] + bbox[3]) / 2 + math.sin(u * math.pi * 3) * (bbox[3] - bbox[1]) * 0.3
                trail.append((edge, cy, t))
                for _ in range(3):
                    trail.append((edge - rng.uniform(0, 30), cy + rng.uniform(-20, 20), t))
        if t >= burst_from:
            bursts.draw(layer, t - burst_from + 0.3)
        draw = ImageDraw.Draw(layer)
        trail = [p for p in trail if t - p[2] < 0.8]
        for x, y, born in trail:
            age = (t - born) / 0.8
            r = 5 * (1 - age) + 1
            draw.ellipse((x - r, y - r, x + r, y + r), fill=fx._scale((255, 236, 190), 1 - age))
        if 0 < u < 1:
            x, y, _ = trail[-4] if len(trail) >= 4 else (bbox[0], center[1], t)
            draw.ellipse((x - 11, y - 11, x + 11, y + 11), fill=(255, 250, 230))
        if u >= 1:
            glint = 0.25 + 0.12 * math.sin((t - write_at) * 3)
            layer = ImageChops.add(
                layer,
                ImageChops.multiply(gold, mask.convert("RGB")).point(lambda v, g=glint: v * g),
            )
        yield fx.add_glow(frame, layer, radius=7)


TEMPLATE: Final[Bughujon] = Bughujon()
