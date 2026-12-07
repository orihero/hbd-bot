"""Google (Gemini) TTS for the templates: the fixed voice lines at build time, the name per order.

Owner decision 2026-12-07 (research §12): every voice is Google TTS, and the name is spoken per
render. Each clip is cached on disk by (model, voice, style, text), so a name is synthesised once
per voice no matter how many orders use it.

Fail-soft by contract: :func:`speak_name` returns ``None`` on any vendor problem or an implausible
result, and the template falls back to its fixed line — an outage never blocks delivery.
"""

from __future__ import annotations

import base64
import hashlib
import io
import os
import subprocess
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import httpx

__all__ = ["DEFAULT_MODEL", "Voice", "TtsError", "duration_s", "speak", "speak_name"]

DEFAULT_MODEL: Final[str] = "gemini-3.1-flash-tts-preview"  # 3.8 reads the style text aloud
_URL: Final[str] = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
_RATE: Final[int] = 24_000
_TIMEOUT_S: Final[float] = 30.0
_ATTEMPTS: Final[int] = 2
#: A spoken name longer than this is the model adding words — reject it and use the fallback.
MAX_NAME_SECONDS: Final[float] = 2.6


class TtsError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class Voice:
    """A prebuilt Gemini voice plus the delivery direction prepended to every line."""

    name: str
    style: str
    model: str = DEFAULT_MODEL


def _api_key() -> str:
    key = os.environ.get("BAYRAM_GEMINI_API_KEY", "").strip()
    if not key:
        raise TtsError("BAYRAM_GEMINI_API_KEY is not set")
    return key


def _cache_path(cache: Path, voice: Voice, text: str) -> Path:
    digest = hashlib.sha256(f"{voice.model}|{voice.name}|{voice.style}|{text}".encode()).hexdigest()
    return cache / digest[:2] / f"{digest[:32]}.wav"


def _to_wav(data: bytes, mime: str) -> bytes:
    if data[:4] == b"RIFF":
        return data
    if "pcm" not in mime.lower() and "l16" not in mime.lower():
        raise TtsError(f"unexpected audio mime {mime!r}")
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(_RATE)
        out.writeframes(data)
    return buffer.getvalue()


def _trim_silence(wav: bytes) -> bytes:
    """Strip leading/trailing silence so the clip sits exactly in the template's gap."""
    graph = (
        "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.03,"
        "areverse,silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.05,areverse"
    )
    result = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "wav", "-i", "-",
         "-af", graph, "-ac", "1", "-ar", str(_RATE), "-f", "s16le", "-"],
        input=wav, capture_output=True, check=False, timeout=30,
    )  # fmt: skip
    if result.returncode != 0 or len(result.stdout) < 1000:
        return wav
    # piped WAV from ffmpeg has no length in its header; write raw PCM and wrap it ourselves
    return _to_wav(result.stdout, "audio/pcm")


def duration_s(path: Path) -> float:
    with wave.open(str(path), "rb") as clip:
        return clip.getnframes() / float(clip.getframerate())


def speak(text: str, voice: Voice, cache: Path, *, client: httpx.Client | None = None) -> Path:
    """Synthesise ``text`` (cached). Raises :class:`TtsError`."""
    path = _cache_path(cache, voice, text)
    if path.exists():
        return path
    prompt = f"{voice.style}: {text}" if voice.style else text
    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice.name}}},
        },
    }
    own = client is None
    http = client or httpx.Client(timeout=_TIMEOUT_S)
    try:
        response = http.post(
            _URL.format(model=voice.model), headers={"x-goog-api-key": _api_key()}, json=body
        )
    except httpx.HTTPError as exc:
        raise TtsError(f"transport: {exc}") from exc
    finally:
        if own:
            http.close()
    if response.status_code != 200:
        raise TtsError(f"HTTP {response.status_code}: {response.text[:300]}")
    try:
        part = response.json()["candidates"][0]["content"]["parts"][0]["inlineData"]
        wav = _to_wav(base64.b64decode(part["data"]), str(part.get("mimeType", "")))
    except (KeyError, IndexError, ValueError) as exc:
        raise TtsError(f"malformed response: {response.text[:300]}") from exc
    wav = _trim_silence(wav)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(wav)
    tmp.replace(path)
    return path


_APOSTROPHES: Final[dict[int, str]] = {0x02BB: "'", 0x2019: "'", 0x02BC: "'"}


def speak_name(name: str, voice: Voice, cache: Path, *, line: str = "{NAME}!") -> Path | None:
    """The name alone, in ``voice``. ``None`` on any failure or an implausibly long clip.

    The Uzbek okina (ʻ U+02BB, or ’) is sent as an ASCII apostrophe: "Gʻuncha" was sometimes
    read as "Xuncha", while "G'uncha" — how most people type it — was read right every time.
    """
    spoken = name.translate(_APOSTROPHES)
    path: Path | None = None
    for _ in range(_ATTEMPTS):
        try:
            path = speak(line.replace("{NAME}", spoken), voice, cache)
            break
        except TtsError:
            continue
    if path is None:
        return None
    if duration_s(path) > MAX_NAME_SECONDS:
        return None
    return path
