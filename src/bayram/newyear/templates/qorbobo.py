"""Template 1, *Qorboboning Oltin Daftari* — Qorbobo finds the child's name in his golden book.

Research §7.1. Flow clips (Omni 1.2 Flash, silent) for every shot with a character; the name
window is our own locked still of the book page, so the name is typeset by Pillow and spoken by
Google TTS in Qorbobo's voice — never on a visible mouth.

Shot list (seconds are computed per language at build time from the measured voice lines and
saved to ``layout.json``):

======  ============  =======  =================================================
order   segment       kind     content
======  ============  =======  =================================================
1       hook          static   Doʻmboq the donkey sniffs the lens
2       descent       static   Qorbobo leads Doʻmboq down the mountain path
3       book_open     static   over the shoulder: the golden book opens
4       name          dynamic  the page: the name writes itself in gold, wax seal
5       book_close    static   Qorbobo closes the book, Doʻmboq nuzzles him
6       endcard       dynamic  the name in gold, greeting, @bayram_uzbot
======  ============  =======  =================================================

Plates directory (``var/newyear/plates/qorbobo``): ``hook.mp4 descent.mp4 book_open.mp4
book_close.mp4`` (Flow), ``page.png`` and ``seal.png`` (Flow stills), ``music.mp3`` (Lyria).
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
from bayram.newyear.typeset import FONT_SERIF, FittedText, fit_text, text_mask
from bayram.newyear.video import FPS, encode_frames

__all__ = ["TEMPLATE", "Qorbobo"]

STORY_VOICE: Final[str] = "Algenib"
STYLE: Final[dict[str, str]] = {
    "uz": "Say in Uzbek, as Qorbobo, a kind, warm, smiling old grandfather talking to a small "
    "child, at a natural lively storytelling pace",
    "ru": "Say in Russian, as Ded Moroz, a kind, warm, smiling old grandfather talking to a small "
    "child, at a natural lively storytelling pace",
}
NAME_STYLE: Final[str] = (
    "Say warmly and joyfully, like a kind old grandfather who just found a child's name in his "
    "golden book"
)

LINES: Final[dict[str, dict[str, str]]] = {
    "uz": {
        "intro": "Assalomu alaykum! Men — Qorbobo. Doʻmboq ikkalamiz yoʻlga chiqdik!",
        "book": (
            "Oltin daftarimda — yil boʻyi yaxshi boʻlgan bolalarning ismlari. Qani, kim bor ekan?"
        ),
        "fallback": "Topdim!",
        "found": "Mana, sening isming ham shu yerda!",
        "outro": "Sovgʻang yoʻlda. Yangi yil muborak!",
    },
    "ru": {
        "intro": "Здравствуй! Это я — Дедушка Мороз. Мы с Пончиком уже в пути!",
        "book": "В моей золотой книге — имена всех добрых детей. Посмотрим, кто здесь?",
        "fallback": "Нашёл!",
        "found": "Вот и твоё имя!",
        "outro": "Подарок уже в пути. С Новым годом!",
    },
}
CARD: Final[dict[str, tuple[str, str]]] = {
    "uz": ("Yangi yil muborak!", "Yaqinlaringizni ismlari bilan tabriklang"),
    "ru": ("С Новым годом!", "Поздравьте близких по имени"),
}

#: The longest spoken name we leave room for; longer TTS clips fall back to the fixed line.
NAME_SLOT_S: Final[float] = tts.MAX_NAME_SECONDS

PAGE_BOX: Final[tuple[int, int]] = (540, 300)
PAGE_CENTER: Final[tuple[int, int]] = (360, 600)
#: With a photo: the oval portrait is drawn into the page above the name.
PHOTO_H: Final[int] = 400
PHOTO_CENTER: Final[tuple[int, int]] = (360, 450)
PHOTO_NAME_CENTER: Final[tuple[int, int]] = (360, 830)
PAGE_WEIGHT: Final[int] = 700
PAGE_SIZES: Final[tuple[int, int]] = (52, 150)
END_BOX: Final[tuple[int, int]] = (630, 270)
END_CENTER: Final[tuple[int, int]] = (360, 520)
END_WEIGHT: Final[int] = 700
END_SIZES: Final[tuple[int, int]] = (48, 130)
ENDCARD_S: Final[float] = 4.0


@dataclass(frozen=True, slots=True)
class Timeline:
    """Absolute seconds for one language, computed at build time from the voice lines."""

    hook: float
    descent: float
    book_open: float
    book_open_speed: float
    window_start: float
    window: float
    name_at: float
    book_close: float
    endcard: float
    total: float
    found_s: float

    @property
    def found_latest(self) -> float:
        return self.name_at + NAME_SLOT_S + 0.25


@dataclass(frozen=True, slots=True)
class NameLayout:
    page: FittedText
    endcard: FittedText


def _voice(lang: str) -> tts.Voice:
    return tts.native(tts.Voice(STORY_VOICE, STYLE[lang]), lang)


def _name_voice(lang: str) -> tts.Voice:
    return tts.native(tts.Voice(STORY_VOICE, NAME_STYLE), lang)


def _sfx(directory: Path) -> dict[str, Path]:
    directory.mkdir(parents=True, exist_ok=True)
    return {
        "bell": synth(
            directory / "bell.wav",
            "0.25*(sin(2*PI*1568*t)+0.6*sin(2*PI*2349*t)+0.3*sin(2*PI*3136*t))*exp(-3*t)"
            "*(1+0.5*sin(2*PI*14*t))",
            1.6,
        ),
        "shimmer": synth(
            directory / "shimmer.wav",
            "0.10*sin(2*PI*(1800+900*t)*t)*sin(PI*t/1.6)+0.06*sin(2*PI*2637*t)*exp(-2*t)",
            1.6,
        ),
        "thump": synth(
            directory / "thump.wav",
            "0.9*sin(2*PI*(70-30*t)*t)*exp(-14*t)+0.25*(random(0)*2-1)*exp(-40*t)",
            0.5,
        ),
    }


class Qorbobo:
    id: Final[str] = "qorbobo"
    version: Final[str] = "v1"
    languages: Final[tuple[str, ...]] = ("uz", "ru")
    takes_photo: Final[bool] = True
    order: Final[tuple[str, ...]] = (
        "hook",
        "descent",
        "book_open",
        "name",
        "book_close",
        "endcard",
    )

    # ------------------------------------------------------------------ fit

    def layout(self, name: str) -> NameLayout | None:
        page = fit_text(
            name, font_name=FONT_SERIF, weight=PAGE_WEIGHT, box=PAGE_BOX,
            min_size=PAGE_SIZES[0], max_size=PAGE_SIZES[1],
        )  # fmt: skip
        end = fit_text(
            name + ",", font_name=FONT_SERIF, weight=END_WEIGHT, box=END_BOX,
            min_size=END_SIZES[0], max_size=END_SIZES[1],
        )  # fmt: skip
        if page is None or end is None:
            return None
        return NameLayout(page=page, endcard=end)

    # ------------------------------------------------------------------ build

    def _timeline(self, durations: dict[str, float]) -> Timeline:
        hook = 3.0
        descent = 5.6
        intro_at = 0.35
        book_at = max(intro_at + durations["intro"] + 0.3, hook + 3.2)
        book_end = book_at + durations["book"]
        window_start = max(hook + descent + 2.5, book_end - 1.0)
        book_open = window_start - (hook + descent)
        name_at = book_end + 0.35
        window = (name_at - window_start) + NAME_SLOT_S + 0.25 + durations["found"] + 0.35
        book_close = 5.0
        total = window_start + window + book_close + ENDCARD_S
        return Timeline(
            hook=hook,
            descent=descent,
            book_open=book_open,
            book_open_speed=min(1.0, 4.0 / book_open),
            window_start=window_start,
            window=window,
            name_at=name_at,
            book_close=book_close,
            endcard=ENDCARD_S,
            total=total,
            found_s=durations["found"],
        )

    def build(self, plates: Path, master: Path, lang: str, cache: Path) -> list[Path]:
        lines = {k: tts.speak(v, _voice(lang), cache) for k, v in LINES[lang].items()}
        durations = {k: tts.duration_s(p) for k, p in lines.items()}
        tl = self._timeline(durations)
        master.mkdir(parents=True, exist_ok=True)
        (master / "layout.json").write_text(json.dumps(asdict(tl), indent=1), encoding="utf-8")
        for key in ("fallback", "found"):
            (master / f"{key}.wav").write_bytes(lines[key].read_bytes())

        built = [
            normalize_clip(plates / "hook.mp4", master / "hook.mp4", start=0.4, duration=tl.hook),
            normalize_clip(
                plates / "descent.mp4", master / "descent.mp4", start=0.2, duration=tl.descent
            ),
            normalize_clip(
                plates / "book_open.mp4",
                master / "book_open.mp4",
                start=0.0,
                duration=tl.book_open,
                speed=tl.book_open_speed,
            ),
            normalize_clip(
                plates / "book_close.mp4",
                master / "book_close.mp4",
                start=0.3,
                duration=tl.book_close,
            ),
        ]
        last_frame(master / "book_close.mp4").save(master / "endcard_base.png")

        sfx = _sfx(master.parent / "sfx")
        book_close_at = tl.window_start + tl.window
        cues = [
            music(plates / "music.mp3", 0.0),
            Cue(sfx["bell"], 0.25, 0.8),
            voice(lines["intro"], 0.35),
            voice(lines["book"], tl.name_at - 0.35 - durations["book"]),
            Cue(sfx["shimmer"], tl.name_at - 0.3, 0.9),
            voice(lines["outro"], book_close_at + 0.6),
            Cue(sfx["bell"], book_close_at + 1.2, 0.5),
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
        spoken = tts.speak_name(name, _name_voice(lang), cache)
        name_clip = spoken or master / "fallback.wav"
        spoken_s = tts.duration_s(name_clip)
        found_at = tl.name_at + spoken_s + 0.3
        seal_at = found_at + 0.4 - tl.window_start

        window = work / "name.mp4"
        encode_frames(
            self._page(
                plates,
                layout.page,
                seed=seed,
                tl=tl,
                write_at=tl.name_at - tl.window_start - 0.25,
                seal_at=seal_at,
                photo=photo,
            ),
            window,
        )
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
        sfx = _sfx(master.parent / "sfx")
        audio = mix_order_audio(
            master / "bed.wav",
            [
                voice(name_clip, tl.name_at),
                Cue(sfx["thump"], tl.window_start + seal_at, 0.9),
                voice(master / "found.wav", found_at),
            ],
            work / "audio.m4a",
            duration=tl.total,
        )
        segments = [
            master / "hook.mp4",
            master / "descent.mp4",
            master / "book_open.mp4",
            window,
            master / "book_close.mp4",
            endcard,
        ]
        return segments, audio

    def _page(
        self,
        plates: Path,
        fitted: FittedText,
        *,
        seed: int,
        tl: Timeline,
        write_at: float,
        seal_at: float,
        photo: Image.Image | None = None,
    ) -> Iterator[Image.Image]:
        page = cover(Image.open(plates / "page.png").convert("RGB"))
        center = PAGE_CENTER if photo is None else PHOTO_NAME_CENTER
        mask = text_mask(
            fitted, font_name=FONT_SERIF, weight=PAGE_WEIGHT, canvas=SIZE, center=center
        )
        portrait = oval_frame(photo, PHOTO_H, warmth=0.3) if photo is not None else None
        bbox = mask.getbbox() or (0, 0, 1, 1)
        gold = _ink_gold(bbox[1], bbox[3])
        ink = Image.new("RGB", SIZE, (70, 36, 8))
        shadow = ImageChops.offset(mask, 2, 3).filter(ImageFilter.GaussianBlur(2.5))
        seal = _seal(plates / "seal.png", 150)
        seal_xy = (360 - 75, bbox[3] + 50)
        if portrait is not None:  # the seal presses onto the portrait's lower-right edge
            seal_xy = (
                360 + portrait.width // 2 - 110,
                PHOTO_CENTER[1] + portrait.height // 2 - 120,
            )
        photo_at = 0.5
        rng = random.Random(seed)
        dust = [
            (rng.uniform(60, 660), rng.uniform(150, 1150), rng.uniform(8, 25), rng.uniform(0, 6.28))
            for _ in range(60)
        ]
        write_s = 1.1
        for i in range(frames(tl.window)):
            t = i / FPS
            frame = page.copy()
            if portrait is not None and t >= photo_at:
                shown = appear(portrait, fx.smoothstep((t - photo_at) / 0.9))
                frame.paste(
                    shown.convert("RGB"),
                    (PHOTO_CENTER[0] - portrait.width // 2, PHOTO_CENTER[1] - portrait.height // 2),
                    shown.getchannel("A"),
                )
            u = fx.smoothstep((t - write_at) / write_s)
            if u > 0:
                edge = bbox[0] + (bbox[2] - bbox[0]) * u
                reveal = Image.new("L", SIZE, 0)
                ImageDraw.Draw(reveal).rectangle((0, 0, int(edge), 1280), fill=255)
                m = ImageChops.multiply(mask, reveal)
                frame = Image.composite(
                    ink, frame, ImageChops.multiply(shadow, reveal).point(lambda v: v * 0.8)
                )
                frame = Image.composite(gold, frame, m)
            layer = Image.new("RGB", SIZE, (0, 0, 0))
            draw = ImageDraw.Draw(layer)
            if 0 < u < 1:  # the quill-tip sparkle at the writing edge
                ex = bbox[0] + (bbox[2] - bbox[0]) * u
                ey = (bbox[1] + bbox[3]) / 2 + math.sin(t * 25) * (bbox[3] - bbox[1]) * 0.3
                draw.ellipse((ex - 7, ey - 7, ex + 7, ey + 7), fill=(255, 240, 190))
            if u >= 1:
                glow = 0.25 + 0.15 * math.sin((t - write_at) * 3)
                layer = ImageChops.add(
                    layer,
                    ImageChops.multiply(gold, mask.convert("RGB")).point(lambda v, g=glow: v * g),
                )
            for x, y, speed, ph in dust:
                yy = (y - speed * t) % 1100 + 120
                k = 0.35 + 0.35 * math.sin(ph + t * 2)
                draw.ellipse(
                    (x - 1.5, yy - 1.5, x + 1.5, yy + 1.5), fill=fx._scale((255, 220, 150), k)
                )
            frame = fx.add_glow(frame, layer, radius=6)
            if t >= seal_at:
                k = fx.smoothstep((t - seal_at) / 0.18)
                size = int(150 * (1.6 - 0.6 * k))
                sprite = seal.resize((size, size), Image.Resampling.LANCZOS)
                alpha = sprite.getchannel("A").point(lambda v, a=k: v * a)
                frame.paste(
                    sprite.convert("RGB"),
                    (seal_xy[0] + (150 - size) // 2, seal_xy[1] + (150 - size) // 2),
                    alpha,
                )
            zoom = 1.0 + 0.06 * (t / tl.window)
            zw, zh = int(720 / zoom), int(1280 / zoom)
            frame = frame.crop(
                ((720 - zw) // 2, (1280 - zh) // 2, (720 + zw) // 2, (1280 + zh) // 2)
            ).resize(SIZE, Image.Resampling.BILINEAR)
            yield frame


def _ink_gold(top: int, bottom: int) -> Image.Image:
    """A deeper, more saturated gold than the night-sky one: it must read on cream parchment."""
    column = Image.new("RGB", (1, SIZE[1]))
    span = max(1, bottom - top)
    for y in range(SIZE[1]):
        u = min(1.0, max(0.0, (y - top) / span))
        a, b = (236, 176, 52), (150, 86, 8)
        column.putpixel((0, y), tuple(int(a[i] + (b[i] - a[i]) * u) for i in range(3)))
    return column.resize(SIZE)


def _seal(path: Path, size: int) -> Image.Image:
    """The wax seal still is on black; key the black out into alpha."""
    image = Image.open(path).convert("RGB")
    bbox = image.convert("L").point(lambda v: 255 if v > 24 else 0).getbbox() or (0, 0, *image.size)
    image = image.crop(bbox)
    side = max(image.size)
    square = Image.new("RGB", (side, side), (0, 0, 0))
    square.paste(image, ((side - image.width) // 2, (side - image.height) // 2))
    square = square.resize((size, size), Image.Resampling.LANCZOS)
    alpha = square.convert("L").point(lambda v: min(255, max(0, (v - 18) * 6)))
    square.putalpha(alpha)
    return square


TEMPLATE: Final[Qorbobo] = Qorbobo()
