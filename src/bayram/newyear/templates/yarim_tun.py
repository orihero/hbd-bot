"""Template 5, *Yarim Tun: Osmondagi Ism* — the name written by fireworks at midnight.

Research §7.5. No characters and no archa, so it suits every family; the name is never
spoken, so it works for any name. 22 s, four segments:

======  =========  ========  =================================================
start   segment    kind      content
======  =========  ========  =================================================
0.0     countdown  static    warm windows, 3 · 2 · 1 slams, caption
5.0     name       dynamic   rocket → burst → sparks converge into the name
11.0    blessing   static    slow drift over the city, four blessing lines
18.0    endcard    dynamic   the name in gold, greeting, @bayram_uzbot
======  =========  ========  =================================================
"""

from __future__ import annotations

import math
import subprocess
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter
from PIL.ImageFont import FreeTypeFont

from bayram.newyear import fx
from bayram.newyear.typeset import FONT_DISPLAY, FONT_SERIF, FittedText, fit_text, font, text_mask
from bayram.newyear.video import FPS, HEIGHT, WIDTH, RenderError, encode_frames

__all__ = ["TEMPLATE"]

SIZE: Final[tuple[int, int]] = (WIDTH, HEIGHT)
HANDLE: Final[str] = "@bayram_uzbot"

COPY: Final[dict[str, dict[str, object]]] = {
    "uz": {
        "countdown": "Yangi yilga oz qoldi…",
        "blessing": (
            "Yangi yil muborak boʻlsin!",
            "Sizga sihat-salomatlik, baxt-saodat va baraka tilaymiz.",
            "Qiyinchiliklar sizni chetlab oʻtsin, muvaffaqiyat esa siz tomon shoshilsin.",
            "Uyingizda tinchlik va hamjihatlik hukm sursin.",
        ),
        "greeting": "yangi yilingiz muborak boʻlsin!",
        "footer": "Yaqinlaringizni ismlari bilan tabriklang",
    },
    "ru": {
        "countdown": "До Нового года совсем чуть-чуть…",
        "blessing": (
            "С Новым годом!",
            "Желаем здоровья, счастья, мира и благополучия.",
            "Пусть трудности обходят стороной, а успех спешит навстречу.",
            "Пусть в доме царят тепло и согласие.",
        ),
        "greeting": "с Новым годом!",
        "footer": "Поздравьте близких по имени",
    },
}

# Name window geometry: the empty upper sky of the ``sky`` plate.
NAME_BOX: Final[tuple[int, int]] = (640, 330)
NAME_CENTER: Final[tuple[int, int]] = (360, 430)
NAME_WEIGHT: Final[int] = 850
NAME_SIZES: Final[tuple[int, int]] = (48, 170)  # (min, max) px

END_BOX: Final[tuple[int, int]] = (630, 270)
END_CENTER: Final[tuple[int, int]] = (360, 520)
END_WEIGHT: Final[int] = 700
END_SIZES: Final[tuple[int, int]] = (48, 130)

DURATIONS: Final[dict[str, float]] = {
    "countdown": 5.0,
    "name": 6.0,
    "blessing": 7.0,
    "endcard": 4.0,
}


def _frames(seconds: float) -> int:
    return round(seconds * FPS)


def _cover(image: Image.Image) -> Image.Image:
    """Scale and centre-crop to the video size."""
    w, h = image.size
    scale = max(WIDTH / w, HEIGHT / h)
    resized = image.resize((math.ceil(w * scale), math.ceil(h * scale)), Image.Resampling.LANCZOS)
    left = (resized.width - WIDTH) // 2
    top = (resized.height - HEIGHT) // 2
    return resized.crop((left, top, left + WIDTH, top + HEIGHT))


def _vertical_shade(size: tuple[int, int], *, top: float, bottom: float) -> Image.Image:
    """An ``L`` mask that is ``top`` opaque at y=0 and ``bottom`` at the last row."""
    w, h = size
    column = Image.new("L", (1, h))
    for y in range(h):
        u = y / (h - 1)
        column.putpixel((0, y), int(255 * (top + (bottom - top) * u)))
    return column.resize(size)


def _darken(image: Image.Image, mask: Image.Image) -> Image.Image:
    return Image.composite(Image.new("RGB", image.size, (4, 6, 18)), image, mask)


@dataclass(frozen=True, slots=True)
class Plates:
    windows: Image.Image
    sky: Image.Image
    city: Image.Image

    @classmethod
    def load(cls, directory: Path) -> Plates:
        def one(stem: str) -> Image.Image:
            return _cover(Image.open(directory / f"{stem}.png").convert("RGB"))

        return cls(windows=one("windows"), sky=one("sky"), city=one("city"))


@dataclass(frozen=True, slots=True)
class NameLayout:
    window: FittedText
    endcard: FittedText


class YarimTun:
    id: Final[str] = "yarim_tun"
    version: Final[str] = "v1"
    languages: Final[tuple[str, ...]] = ("uz", "ru")
    takes_photo: Final[bool] = False
    segments: Final[tuple[str, ...]] = ("countdown", "name", "blessing", "endcard")
    dynamic: Final[frozenset[str]] = frozenset({"name", "endcard"})

    # ------------------------------------------------------------------ name fit

    def layout(self, name: str) -> NameLayout | None:
        """Where the name goes, or ``None`` if it cannot fit legibly (refuse for this template)."""
        window = fit_text(
            name,
            font_name=FONT_DISPLAY,
            weight=NAME_WEIGHT,
            box=NAME_BOX,
            min_size=NAME_SIZES[0],
            max_size=NAME_SIZES[1],
        )
        end = fit_text(
            name + ",",
            font_name=FONT_SERIF,
            weight=END_WEIGHT,
            box=END_BOX,
            min_size=END_SIZES[0],
            max_size=END_SIZES[1],
        )
        if window is None or end is None:
            return None
        return NameLayout(window=window, endcard=end)

    # ------------------------------------------------------------------ static segments

    def build_static(self, plates_dir: Path, out_dir: Path, lang: str) -> dict[str, Path]:
        plates = Plates.load(plates_dir)
        copy = COPY[lang]
        out: dict[str, Path] = {}
        out["countdown"] = out_dir / "countdown.mp4"
        encode_frames(self._countdown(plates, str(copy["countdown"])), out["countdown"])
        out["blessing"] = out_dir / "blessing.mp4"
        encode_frames(self._blessing(plates, copy["blessing"]), out["blessing"])  # type: ignore[arg-type]
        return out

    def build_audio(self, plates_dir: Path, out: Path) -> Path:
        """Music bed + synthesised firework SFX, mixed once. The template never speaks the name,
        so the audio is identical for every order."""
        total = sum(DURATIONS.values())
        burst = DURATIONS["countdown"] + 0.6
        whistle_at = int(DURATIONS["countdown"] * 1000)
        boom_at = int(burst * 1000)
        graph = (
            f"[0:a]atrim=0:{total},asetpts=PTS-STARTPTS,afade=t=in:d=0.4,"
            f"afade=t=out:st={total - 1.6}:d=1.6,volume=0.85[music];"
            "aevalsrc='0.12*sin(2*PI*(700*t+1100*t*t))*(1-t/0.6)':d=0.6:s=48000,"
            f"adelay={whistle_at}|{whistle_at}[whistle];"
            "aevalsrc='(random(0)*2-1)*exp(-3.5*t)':d=2.5:s=48000,lowpass=f=160,lowpass=f=160,"
            f"volume=5,adelay={boom_at}|{boom_at}[boom];"
            "aevalsrc='if(lt(random(1),0.015),(random(2)*2-1),0)*exp(-1.1*t)':d=3:s=48000,"
            f"highpass=f=1500,volume=0.5,adelay={boom_at + 150}|{boom_at + 150}[crackle];"
            "[music][whistle][boom][crackle]amix=inputs=4:normalize=0:duration=first,"
            "alimiter=limit=0.95,aformat=channel_layouts=stereo[a]"
        )
        argv = [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-i", str(plates_dir / "music.mp3"),
            "-filter_complex", graph, "-map", "[a]",
            "-c:a", "aac", "-b:a", "160k", "-ar", "48000", str(out),
        ]  # fmt: skip
        result = subprocess.run(argv, capture_output=True, check=False)
        if result.returncode != 0:
            raise RenderError(result.stderr.decode(errors="replace")[-2000:])
        return out

    def _countdown(self, plates: Plates, caption: str) -> Iterator[Image.Image]:
        base = _darken(plates.windows, _vertical_shade(SIZE, top=0.55, bottom=0.05))
        snow = fx.Snow(SIZE, seed=501)
        cap_face = font(FONT_SERIF, 46, 600)
        digit_face = font(FONT_DISPLAY, 520, 900)
        n = _frames(DURATIONS["countdown"])
        starts = (0.35, 1.85, 3.35)
        for i in range(n):
            t = i / FPS
            zoom = 1.0 + 0.05 * (t / DURATIONS["countdown"])
            zw, zh = int(WIDTH / zoom), int(HEIGHT / zoom)
            frame = base.crop(
                ((WIDTH - zw) // 2, (HEIGHT - zh) // 2, (WIDTH + zw) // 2, (HEIGHT + zh) // 2)
            )
            frame = frame.resize(SIZE, Image.Resampling.BILINEAR)
            if t < 0.3:
                frame = ImageEnhance.Brightness(frame).enhance(t / 0.3)
            snow.draw(frame, t)
            layer = Image.new("RGB", SIZE, (0, 0, 0))
            for index, start in enumerate(starts):
                end = starts[index + 1] if index + 1 < len(starts) else DURATIONS["countdown"]
                if not (start <= t < end):
                    continue
                age = t - start
                scale = 1.0 + 0.45 * (1 - fx.smoothstep(age / 0.2))
                fade = 1.0 if t < end - 0.18 else max(0.0, (end - t) / 0.18)
                glyph = Image.new("L", SIZE, 0)
                ImageDraw.Draw(glyph).text(
                    (360, 600), str(3 - index), font=digit_face, fill=255, anchor="mm"
                )
                if scale != 1.0:
                    gw, gh = int(WIDTH * scale), int(HEIGHT * scale)
                    glyph = glyph.resize((gw, gh), Image.Resampling.BILINEAR).crop(
                        (
                            (gw - WIDTH) // 2,
                            (gh - HEIGHT) // 2,
                            (gw + WIDTH) // 2,
                            (gh + HEIGHT) // 2,
                        )
                    )
                tint = Image.new("RGB", SIZE, fx._scale((235, 200, 140), 0.85 * fade))
                layer = ImageChops.add(layer, ImageChops.multiply(tint, glyph.convert("RGB")))
            frame = fx.add_glow(frame, layer, radius=8)
            draw = ImageDraw.Draw(frame)
            alpha = fx.smoothstep((t - 0.2) / 0.6)
            draw.text((362, 172), caption, font=cap_face, fill=fx._scale((0, 0, 0), 1), anchor="mm")
            draw.text(
                (360, 170),
                caption,
                font=cap_face,
                fill=fx._scale((255, 244, 220), alpha),
                anchor="mm",
            )
            yield frame

    def _blessing(self, plates: Plates, lines: tuple[str, ...]) -> Iterator[Image.Image]:
        big = plates.city.resize((int(WIDTH * 1.12), int(HEIGHT * 1.12)), Image.Resampling.LANCZOS)
        shade = _vertical_shade(big.size, top=0.35, bottom=0.65)
        big = _darken(big, shade)
        bursts = fx.AmbientBursts(seed=77, duration=DURATIONS["blessing"], area=(60, 140, 660, 420))
        snow = fx.Snow(SIZE, seed=902)
        title_face = font(FONT_SERIF, 64, 700)
        body_face = font(FONT_SERIF, 40, 500)
        wrapped = [self._wrap(lines[0], title_face, 620)] + [
            self._wrap(x, body_face, 600) for x in lines[1:]
        ]
        n = _frames(DURATIONS["blessing"])
        for i in range(n):
            t = i / FPS
            u = t / DURATIONS["blessing"]
            ox = int((big.width - WIDTH) * (0.2 + 0.6 * u))
            oy = int((big.height - HEIGHT) * 0.5)
            frame = big.crop((ox, oy, ox + WIDTH, oy + HEIGHT))
            layer = Image.new("RGB", SIZE, (0, 0, 0))
            bursts.draw(layer, t)
            frame = fx.add_glow(frame, layer, radius=6)
            snow.draw(frame, t, opacity=0.8)
            draw = ImageDraw.Draw(frame)
            y = 560
            for index, block in enumerate(wrapped):
                face = title_face if index == 0 else body_face
                alpha = fx.smoothstep((t - 0.3 - index * 1.1) / 0.7)
                for line in block:
                    if alpha > 0:
                        draw.text((362, y + 2), line, font=face, fill=(0, 0, 0), anchor="mm")
                        color = (255, 222, 150) if index == 0 else (250, 246, 236)
                        draw.text(
                            (360, y), line, font=face, fill=fx._scale(color, alpha), anchor="mm"
                        )
                    y += int(face.size * 1.25)
                y += 26
            yield frame

    @staticmethod
    def _wrap(text: str, face: FreeTypeFont, width: int) -> list[str]:
        words, lines, current = text.split(" "), [], ""
        for word in words:
            trial = f"{current} {word}".strip()
            if face.getlength(trial) <= width or not current:
                current = trial
            else:
                lines.append(current)
                current = word
        if current:
            lines.append(current)
        return lines

    # ------------------------------------------------------------------ common interface

    def build(self, plates: Path, master: Path, lang: str, cache: Path) -> list[Path]:
        master.mkdir(parents=True, exist_ok=True)
        built = list(self.build_static(plates, master, lang).values())
        built.append(self.build_audio(plates, master / "audio.m4a"))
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
        del cache, photo  # fixed audio; no photo slot in the night sky
        dynamic = self.render_dynamic(name, layout, plates, work, lang, seed=seed)
        segments = [dynamic[s] if s in self.dynamic else master / f"{s}.mp4" for s in self.segments]
        return segments, master / "audio.m4a"

    # ------------------------------------------------------------------ dynamic segments

    def render_dynamic(
        self, name: str, layout: NameLayout, plates_dir: Path, work: Path, lang: str, *, seed: int
    ) -> dict[str, Path]:
        plates = Plates.load(plates_dir)
        out = {"name": work / "name.mp4", "endcard": work / "endcard.mp4"}
        encode_frames(self._name_window(plates, layout.window, seed=seed), out["name"])
        encode_frames(
            self._endcard(plates, name, layout.endcard, COPY[lang], seed=seed), out["endcard"]
        )
        return out

    def _name_window(
        self, plates: Plates, fitted: FittedText, *, seed: int
    ) -> Iterator[Image.Image]:
        base = _darken(plates.sky, _vertical_shade(SIZE, top=0.25, bottom=0.0))
        mask = text_mask(
            fitted, font_name=FONT_DISPLAY, weight=NAME_WEIGHT, canvas=SIZE, center=NAME_CENTER
        )
        firework = fx.NameFirework(mask, seed=seed, origin=(360, 1180), burst_at=0.6)
        bursts = fx.AmbientBursts(
            seed=seed + 1, duration=DURATIONS["name"], area=(40, 120, 680, 760), every=0.7
        )
        snow = fx.Snow(SIZE, seed=seed + 2, count=90)
        for i in range(_frames(DURATIONS["name"])):
            t = i / FPS
            backdrop = base
            if t > 1.4:
                layer = Image.new("RGB", SIZE, (0, 0, 0))
                bursts.draw(layer, t, intensity=0.55)
                backdrop = fx.add_glow(base, layer, radius=6)
            frame = firework.frame(backdrop, t)
            snow.draw(frame, t, opacity=0.7)
            yield frame

    def _endcard(
        self, plates: Plates, name: str, fitted: FittedText, copy: dict[str, object], *, seed: int
    ) -> Iterator[Image.Image]:
        base = plates.city.filter(ImageFilter.GaussianBlur(6))
        base = _darken(base, Image.new("L", SIZE, 170))
        mask = text_mask(
            fitted, font_name=FONT_SERIF, weight=END_WEIGHT, canvas=SIZE, center=END_CENTER
        )
        fill = fx.gold_fill(SIZE, *(lambda b: (b[1], b[3]))(mask.getbbox() or (0, 0, 1, 1)))
        greet_face = font(FONT_SERIF, 42, 600)
        handle_face = font(FONT_DISPLAY, 44, 700)
        foot_face = font(FONT_DISPLAY, 28, 500)
        snow = fx.Snow(SIZE, seed=seed + 3, count=110)
        bbox = mask.getbbox() or (0, 0, 1, 1)
        greet_y = bbox[3] + 70
        import random

        rng = random.Random(seed + 4)
        twinkles = [
            (
                rng.uniform(bbox[0] - 40, bbox[2] + 40),
                rng.uniform(bbox[1] - 50, bbox[3] + 40),
                rng.uniform(0, 6.28),
            )
            for _ in range(26)
        ]
        for i in range(_frames(DURATIONS["endcard"])):
            t = i / FPS
            a_name = fx.smoothstep(t / 0.5)
            frame = Image.composite(fill, base, mask.point(lambda v, a=a_name: int(v * a)))
            layer = Image.new("RGB", SIZE, (0, 0, 0))
            d = ImageDraw.Draw(layer)
            for x, y, ph in twinkles:
                k = max(0.0, math.sin(ph + t * 4.0)) ** 3 * a_name
                if k > 0.05:
                    r = 1 + 4 * k
                    d.line(
                        (x - r * 2, y, x + r * 2, y), fill=fx._scale((255, 240, 200), k), width=1
                    )
                    d.line(
                        (x, y - r * 2, x, y + r * 2), fill=fx._scale((255, 240, 200), k), width=1
                    )
                    d.ellipse(
                        (x - 1.5, y - 1.5, x + 1.5, y + 1.5), fill=fx._scale((255, 250, 230), k)
                    )
            frame = fx.add_glow(frame, layer, radius=4)
            snow.draw(frame, t, opacity=0.6)
            draw = ImageDraw.Draw(frame)
            a2 = fx.smoothstep((t - 0.4) / 0.5)
            draw.text(
                (360, greet_y),
                str(copy["greeting"]),
                font=greet_face,
                fill=fx._scale((250, 246, 236), a2),
                anchor="mm",
            )
            a3 = fx.smoothstep((t - 0.8) / 0.5)
            draw.text(
                (360, 1060),
                HANDLE,
                font=handle_face,
                fill=fx._scale((255, 214, 120), a3),
                anchor="mm",
            )
            draw.text(
                (360, 1112),
                str(copy["footer"]),
                font=foot_face,
                fill=fx._scale((220, 220, 230), a3),
                anchor="mm",
            )
            yield frame


TEMPLATE: Final[YarimTun] = YarimTun()
