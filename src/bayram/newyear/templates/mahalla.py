"""Template 6, *Mahalla radiosi: "Diqqat, eʼlon!"* — the loudspeaker names this year's dearest.

Research §7.6. Affectionate neighbourhood humour for adults, in *siz*. The announcer is a Google
TTS voice run through a horn-loudspeaker filter, so the per-order name splices in invisibly.
No flags, no officials, no real mahalla.

======  ============  =======  =================================================
order   segment       kind     content
======  ============  =======  =================================================
1       hook          static   a blank notice on a snowy gate; caption
2       speaker       static   the horn loudspeaker crackles: "Diqqat, diqqat!"
3       bobo/kids/opa static   the street freezes to listen (three stills, moved)
4       tension       static   the loudspeaker again, closer: "…eng aziz insoni —"
5       name          dynamic  the notice board: the name in marker, underlined twice
6       payoff        static   neighbours clap, the opa carries norin and olivye
7       endcard       dynamic  the name in gold, greeting, @bayram_uzbot
======  ============  =======  =================================================

Plates (``var/newyear/plates/mahalla``): ``gate speaker bobo kids opa board payoff`` stills
(``.mp4`` of the same stem replaces a still when added) and ``music.mp3``. With a photo, it
is pinned to the notice above the name.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Final

from PIL import Image, ImageChops, ImageDraw, ImageFont

from bayram.newyear import fx, tts
from bayram.newyear.photo import snapshot
from bayram.newyear.templates.common import (
    LOUDSPEAKER,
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

__all__ = ["TEMPLATE", "Mahalla"]

VOICE: Final[str] = "Orus"
STYLE: Final[dict[str, str]] = {
    "uz": "Say in Uzbek, as a cheerful, slightly pompous neighbourhood loudspeaker announcer "
    "making a funny festive announcement, clear, theatrical and warm, "
    "at a brisk, lively pace",
    "ru": "Say in Russian, as a cheerful, slightly pompous neighbourhood loudspeaker announcer "
    "making a funny festive announcement, clear, theatrical and warm, "
    "at a brisk, lively pace",
}
NAME_STYLE: Final[str] = (
    "Announce this name clearly, proudly and warmly but briskly, like a festive loudspeaker "
    "announcer"
)
LINES: Final[dict[str, dict[str, str]]] = {
    "uz": {
        "attn": "Diqqat, diqqat! Muhim eʼlon!",
        "news": "Ertaga — Yangi yil! Qor yogʻdi, norin bilan olivye tayyor!",
        "tension": "Butun mahalla kelishib oldi: bu yilning eng aziz insoni —",
        "found": "Mana shu eʼlonda! Qarsaklar!",
        "wish": "Yangi yilingiz bilan! Uyingizdan baraka arimasin!",
        "close": "Eʼlon tugadi.",
    },
    "ru": {
        "attn": "Внимание, внимание! Важное объявление!",
        "news": "Завтра — Новый год! Снег выпал, нарын и оливье готовы!",
        "tension": "Вся махалля решила: самый дорогой человек года —",
        "found": "Вот оно, объявление! Аплодисменты!",
        "wish": "С Новым годом! Тепла и достатка вашему дому!",
        "close": "Конец объявления.",
    },
}
HOOK_TEXT: Final[dict[str, str]] = {"uz": "Diqqat, eʼlon!", "ru": "Внимание, объявление!"}
HEADER: Final[dict[str, str]] = {"uz": "EʼLON", "ru": "ОБЪЯВЛЕНИЕ"}
TYPED: Final[dict[str, str]] = {
    "uz": "Bu yilning eng aziz insoni:",
    "ru": "Самый дорогой человек года:",
}
CARD: Final[dict[str, tuple[str, str]]] = {
    "uz": ("Yangi yilingiz bilan!", "Yaqinlaringizni ismlari bilan tabriklang"),
    "ru": ("С Новым годом!", "Поздравьте близких по имени"),
}

NAME_SLOT_S: Final[float] = tts.MAX_NAME_SECONDS
HOOK_S: Final[float] = 2.6
MARKER: Final[tuple[int, int, int]] = (22, 42, 140)
PAPER_TEXT: Final[tuple[int, int, int]] = (34, 34, 40)
#: The paper on board.jpg spans x 136–584, y 376–960 (cover-cropped to 720x1280).
BOARD_BOX: Final[tuple[int, int]] = (400, 200)
BOARD_CENTER: Final[tuple[int, int]] = (360, 700)
PHOTO_BOARD_BOX: Final[tuple[int, int]] = (400, 110)
PHOTO_BOARD_CENTER: Final[tuple[int, int]] = (360, 858)
PHOTO_CENTER: Final[tuple[int, int]] = (360, 612)
PHOTO_H: Final[int] = 170
BOARD_WEIGHT: Final[int] = 800
BOARD_SIZES: Final[tuple[int, int]] = (34, 120)
END_BOX: Final[tuple[int, int]] = (630, 270)
END_CENTER: Final[tuple[int, int]] = (360, 520)
END_WEIGHT: Final[int] = 700
END_SIZES: Final[tuple[int, int]] = (48, 130)


@dataclass(frozen=True, slots=True)
class Timeline:
    hook: float
    speaker: float
    street: float  # each of bobo / kids / opa
    tension: float
    window_start: float
    window: float
    name_at: float
    payoff: float
    endcard: float
    total: float
    at: dict[str, float]


@dataclass(frozen=True, slots=True)
class NameLayout:
    board: FittedText
    board_photo: FittedText
    endcard: FittedText


def _voice(lang: str) -> tts.Voice:
    return tts.native(tts.Voice(VOICE, STYLE[lang]), lang)


def _radio(path: Path) -> Path:
    tag = hashlib.sha1(LOUDSPEAKER.encode()).hexdigest()[:8]  # a new filter, a new file
    return process_audio(path, path.with_name(f"{path.stem}.radio-{tag}.wav"), LOUDSPEAKER)


def _sfx(directory: Path) -> dict[str, Path]:
    return {
        "crackle": synth_noise(
            directory / "radio_crackle.wav",
            "highpass=f=1500,volume=0.5,tremolo=f=23:d=0.9,afade=t=out:st=0.8:d=0.6",
            1.4,
        ),
        "tap": synth(
            directory / "mic_tap.wav",
            "0.8*sin(2*PI*(130-50*t)*t)*exp(-30*t)",
            0.3,
        ),
        "drum": synth(
            directory / "drumroll.wav",
            "0.35*(random(0)*2-1)*(0.6+0.4*sin(2*PI*22*t))*min(1,t*2)",
            1.2,
        ),
        "applause": synth_noise(
            directory / "applause.wav",
            "bandpass=f=2200:w=2600,tremolo=f=13:d=0.8,tremolo=f=7.3:d=0.5,volume=2.4,"
            "afade=t=in:d=0.25,afade=t=out:st=3.0:d=1.8",
            4.8,
        ),
        "marker": synth_noise(
            directory / "marker.wav",
            "bandpass=f=5000:w=3000,tremolo=f=9:d=0.9,volume=0.9,afade=t=out:st=0.9:d=0.3",
            1.2,
        ),
    }


class Mahalla:
    id: Final[str] = "mahalla"
    version: Final[str] = "v1"
    languages: Final[tuple[str, ...]] = ("uz", "ru")
    takes_photo: Final[bool] = True

    def layout(self, name: str) -> NameLayout | None:
        def fit(box: tuple[int, int]) -> FittedText | None:
            return fit_text(
                name, font_name=FONT_DISPLAY, weight=BOARD_WEIGHT, box=box,
                min_size=BOARD_SIZES[0], max_size=BOARD_SIZES[1],
            )  # fmt: skip

        board, board_photo = fit(BOARD_BOX), fit(PHOTO_BOARD_BOX)
        end = fit_text(
            name + ",", font_name=FONT_SERIF, weight=END_WEIGHT, box=END_BOX,
            min_size=END_SIZES[0], max_size=END_SIZES[1],
        )  # fmt: skip
        if board is None or board_photo is None or end is None:
            return None
        return NameLayout(board=board, board_photo=board_photo, endcard=end)

    def _timeline(self, d: dict[str, float]) -> Timeline:
        at = {"attn": HOOK_S + 0.5}
        speaker = d["attn"] + 0.8
        at["news"] = HOOK_S + speaker + 0.1
        street = max(1.8, (d["news"] + 0.5) / 3)
        at["tension"] = HOOK_S + speaker + 3 * street + 0.1
        tension = d["tension"] + 0.25
        window_start = at["tension"] - 0.1 + tension
        name_at = window_start + 0.35
        window = (name_at - window_start) + NAME_SLOT_S + 0.3 + d["found"] + 0.4
        at["wish"] = window_start + window + 0.2
        payoff = max(4.0, d["wish"] + 0.5)
        at["close"] = window_start + window + payoff + 0.4
        endcard = max(4.0, d["close"] + 2.0)
        return Timeline(
            hook=HOOK_S,
            speaker=speaker,
            street=street,
            tension=tension,
            window_start=window_start,
            window=window,
            name_at=name_at,
            payoff=payoff,
            endcard=endcard,
            total=window_start + window + payoff + endcard,
            at=at,
        )

    def build(self, plates: Path, master: Path, lang: str, cache: Path) -> list[Path]:
        lines = {
            k: _radio(tts.speak(tts.spoken_form(v), _voice(lang), cache))
            for k, v in LINES[lang].items()
        }
        tl = self._timeline({k: tts.duration_s(p) for k, p in lines.items()})
        master.mkdir(parents=True, exist_ok=True)
        (master / "layout.json").write_text(json.dumps(asdict(tl), indent=1), encoding="utf-8")
        (master / "found.wav").write_bytes(lines["found"].read_bytes())

        caption = caption_png(HOOK_TEXT[lang], master / "caption.png", y=1100, size=54)
        drift = Move(zoom=(1.0, 1.1))
        built = [
            plate_segment(plates, "gate", master / "hook.mp4", duration=tl.hook,
                          move=Move(zoom=(1.0, 1.15), pan=((0.6, 0.5), (0.72, 0.48))),
                          caption=caption, seed=21),
            plate_segment(plates, "speaker", master / "speaker.mp4", duration=tl.speaker,
                          move=Move(zoom=(1.0, 1.08), pan=((0.55, 0.35), (0.6, 0.3)), shake=4),
                          seed=22),
            plate_segment(plates, "bobo", master / "bobo.mp4", duration=tl.street, move=drift,
                          seed=23),
            plate_segment(plates, "kids", master / "kids.mp4", duration=tl.street, move=drift,
                          seed=24),
            plate_segment(plates, "opa", master / "opa.mp4", duration=tl.street,
                          move=Move(zoom=(1.05, 1.15), pan=((0.45, 0.4), (0.4, 0.38))), seed=25),
            plate_segment(plates, "speaker", master / "tension.mp4", duration=tl.tension,
                          move=Move(zoom=(1.3, 1.6), pan=((0.65, 0.3), (0.7, 0.27))), seed=26),
            plate_segment(plates, "payoff", master / "payoff.mp4", duration=tl.payoff,
                          move=Move(zoom=(1.12, 1.0)), seed=27),
        ]  # fmt: skip
        last_frame(master / "payoff.mp4").save(master / "endcard_base.png")

        sfx = _sfx(master.parent / "sfx")
        ws = tl.window_start
        cues = [
            music(plates / "music.mp3", 0.0),
            Cue(sfx["crackle"], HOOK_S - 0.2, 0.8),
            Cue(sfx["tap"], HOOK_S + 0.1, 0.8),
            Cue(sfx["tap"], HOOK_S + 0.3, 0.8),
            *(voice(lines[k], tl.at[k]) for k in ("attn", "news", "tension", "wish", "close")),
            Cue(sfx["drum"], ws - 1.3, 0.8),
            Cue(sfx["marker"], tl.name_at - 0.25, 0.6),
            Cue(sfx["crackle"], tl.total - tl.endcard + 0.2, 0.6),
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
        sfx = _sfx(master.parent / "sfx")
        spoken = tts.speak_name(name, tts.native(tts.Voice(VOICE, NAME_STYLE), lang), cache)
        name_clip = _radio(spoken) if spoken else None
        spoken_s = tts.duration_s(name_clip) if name_clip else 0.0
        found_at = tl.name_at + spoken_s + 0.3

        window = work / "name.mp4"
        encode_frames(
            _board(
                plates, layout.board if photo is None else layout.board_photo, lang,
                seconds=tl.window, write_at=tl.name_at - tl.window_start - 0.25, photo=photo,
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
        cues = [voice(master / "found.wav", found_at), Cue(sfx["applause"], found_at + 0.9, 0.7)]
        if name_clip is not None:
            cues.append(voice(name_clip, tl.name_at))
        audio = mix_order_audio(master / "bed.wav", cues, work / "audio.m4a", duration=tl.total)
        segments = [
            master / "hook.mp4",
            master / "speaker.mp4",
            master / "bobo.mp4",
            master / "kids.mp4",
            master / "opa.mp4",
            master / "tension.mp4",
            window,
            master / "payoff.mp4",
            endcard,
        ]
        return segments, audio


#: Widest line of print that stays on the notice paper, px.
PAPER_TEXT_W: Final[int] = 380


def _fit(draw: ImageDraw.ImageDraw, text: str, size: int, weight: int) -> ImageFont.FreeTypeFont:
    """The display face at ``size`` or smaller, so ``text`` fits on the paper."""
    while True:
        face = font(FONT_DISPLAY, size, weight)
        if draw.textlength(text, font=face) <= PAPER_TEXT_W or size <= 16:
            return face
        size -= 2


def _board(
    plates: Path,
    fitted: FittedText,
    lang: str,
    *,
    seconds: float,
    write_at: float,
    photo: Image.Image | None,
) -> Iterator[Image.Image]:
    board = cover(Image.open(plates / "board.jpg").convert("RGB"))
    draw = ImageDraw.Draw(board)
    header_y, typed_y = (440, 545) if photo is None else (425, 760)
    draw.text((360, header_y), HEADER[lang], font=_fit(draw, HEADER[lang], 58, 900), anchor="mm",
              fill=PAPER_TEXT)  # fmt: skip
    draw.line((200, header_y + 42, 520, header_y + 42), fill=PAPER_TEXT, width=3)
    draw.text((360, typed_y), TYPED[lang], font=_fit(draw, TYPED[lang], 30, 500), anchor="mm",
              fill=PAPER_TEXT)  # fmt: skip
    if photo is not None:
        snap = snapshot(photo, PHOTO_H, angle=-3)
        board.paste(
            snap.convert("RGB"),
            (PHOTO_CENTER[0] - snap.width // 2, PHOTO_CENTER[1] - snap.height // 2),
            snap.getchannel("A"),
        )
    center = BOARD_CENTER if photo is None else PHOTO_BOARD_CENTER
    mask = text_mask(
        fitted, font_name=FONT_DISPLAY, weight=BOARD_WEIGHT, canvas=SIZE, center=center
    )
    mask = mask.rotate(-2, resample=Image.Resampling.BICUBIC, center=center)
    bbox = mask.getbbox() or (0, 0, 1, 1)
    ink = Image.new("RGB", SIZE, MARKER)
    write_s = 1.0
    lines_y = (bbox[3] + 14, bbox[3] + 30)
    flakes = fx.Snow(SIZE, seed=5, count=70)
    for i in range(frames(seconds)):
        t = i / FPS
        frame = board.copy()
        u = fx.smoothstep((t - write_at) / write_s)
        if u > 0:
            edge = bbox[0] + (bbox[2] - bbox[0]) * u
            reveal = Image.new("L", SIZE, 0)
            ImageDraw.Draw(reveal).rectangle((0, 0, int(edge), 1280), fill=255)
            frame = Image.composite(ink, frame, ImageChops.multiply(mask, reveal))
        draw = ImageDraw.Draw(frame)
        for n, y in enumerate(lines_y):  # two underlines, the second a beat later
            v = fx.smoothstep((t - write_at - write_s - 0.1 - 0.25 * n) / 0.3)
            if v > 0:
                x0, x1 = bbox[0] - 6, bbox[0] - 6 + (bbox[2] - bbox[0] + 12) * v
                points = [
                    (x, y + math.sin(x / 37 + n) * 2.5) for x in range(int(x0), int(x1) + 1, 8)
                ]
                if len(points) > 1:
                    draw.line(points, fill=MARKER, width=5)
        zoom = 1.0 + 0.04 * (t / seconds)
        zw, zh = int(720 / zoom), int(1280 / zoom)
        frame = frame.crop(
            ((720 - zw) // 2, (1280 - zh) // 2, (720 + zw) // 2, (1280 + zh) // 2)
        ).resize(SIZE, Image.Resampling.BILINEAR)
        flakes.draw(frame, t, opacity=0.6)
        yield frame


TEMPLATE: Final[Mahalla] = Mahalla()
