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
import re
import subprocess
import time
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
#: The longest a render waits on TTS rate limits before giving up (the name is then skipped).
MAX_WAIT_S: Final[float] = 40.0
#: A spoken name longer than this is the model adding words — reject it and use the fallback.
MAX_NAME_SECONDS: Final[float] = 2.6


class TtsError(RuntimeError):
    """Synthesis failed. ``retry_after`` is set on a rate limit (HTTP 429), in seconds;
    ``blocked`` when the safety filter refused the prompt; ``empty`` when the answer had no
    audio and no reason."""

    retry_after: float | None = None
    blocked: bool = False
    empty: bool = False


@dataclass(frozen=True, slots=True)
class Voice:
    """A prebuilt Gemini voice plus the delivery direction prepended to every line."""

    name: str
    style: str
    model: str = DEFAULT_MODEL
    #: BCP-47 code sent as ``speechConfig.languageCode`` (None: let the model guess).
    language: str | None = None


#: Gemini has no Uzbek voices; without this a voice reads Latin Uzbek with a Russian accent.
UZBEK_NATIVE: Final[str] = (
    "Speak in Uzbek as a native speaker from Tashkent, with natural Uzbek pronunciation and "
    "intonation — not a Russian accent: pronounce q, gʻ, oʻ, x and h the Uzbek way. Voice: "
)


def native(voice: Voice, lang: str) -> Voice:
    """``voice`` directed to sound native in ``lang`` (Uzbek only; other languages unchanged)."""
    if lang != "uz":
        return voice
    style = voice.style.removeprefix("Say in Uzbek, ")
    return Voice(voice.name, UZBEK_NATIVE + style, voice.model, "uz-UZ")


#: key -> monotonic time until which it is out of daily quota (this process only).
_EXHAUSTED: dict[str, float] = {}


def _api_keys() -> list[str]:
    """The TTS keys in order: ``BAYRAM_GEMINI_TTS_API_KEYS``, ``BAYRAM_GEMINI_API_KEYS``
    (both comma-separated), then ``BAYRAM_GEMINI_API_KEY``. The daily cap is per Google Cloud
    project, so only keys from different projects add capacity."""
    raw = os.environ.get("BAYRAM_GEMINI_TTS_API_KEYS", "").split(",")
    raw += os.environ.get("BAYRAM_GEMINI_API_KEYS", "").split(",")
    raw.append(os.environ.get("BAYRAM_GEMINI_API_KEY", ""))
    keys = list(dict.fromkeys(k.strip() for k in raw if k.strip()))
    if not keys:
        raise TtsError("neither BAYRAM_GEMINI_TTS_API_KEYS nor BAYRAM_GEMINI_API_KEY is set")
    return keys


def _api_key() -> str:
    """The first key not known to be out of quota (else the first, to get a fresh answer)."""
    keys = _api_keys()
    now = time.monotonic()
    return next((k for k in keys if _EXHAUSTED.get(k, 0.0) <= now), keys[0])


def _cache_path(cache: Path, voice: Voice, text: str) -> Path:
    lang = f"|{voice.language}" if voice.language else ""
    digest = hashlib.sha256(
        f"{voice.model}|{voice.name}|{voice.style}{lang}|{text}".encode()
    ).hexdigest()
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


#: An answer with no audio and no reason is transient: asked again, it usually comes.
EMPTY_RETRIES: Final[int] = 3


def speak(text: str, voice: Voice, cache: Path, *, client: httpx.Client | None = None) -> Path:
    """Synthesise ``text`` (cached under ``voice``). Waits out a rate limit (HTTP 429) up to
    :data:`MAX_WAIT_S` in all and retries empty answers. A line the safety filter blocks
    under the native-Uzbek direction is asked once more without it (the language code
    stays). Raises :class:`TtsError`."""
    path = _cache_path(cache, voice, text)
    if path.exists():
        return path
    waited = 0.0
    empties = 0
    asked = voice
    while True:
        key = _api_key()
        try:
            return _speak_once(text, asked, path, client=client, key=key)
        except TtsError as error:
            if error.blocked and asked.style.startswith(UZBEK_NATIVE):
                asked = Voice(asked.name, asked.style.removeprefix(UZBEK_NATIVE), asked.model,
                              asked.language)  # fmt: skip
                continue
            if error.empty and empties < EMPTY_RETRIES:
                empties += 1
                time.sleep(1.0)
                continue
            delay = error.retry_after
            if delay is None:
                raise
            if delay > MAX_WAIT_S:  # a daily cap: park this key, try the next one
                _EXHAUSTED[key] = time.monotonic() + delay
                if all(_EXHAUSTED.get(k, 0.0) > time.monotonic() for k in _api_keys()):
                    raise
                continue
            if waited + delay > MAX_WAIT_S:
                raise
            time.sleep(delay)
            waited += delay


def _speak_once(
    text: str, voice: Voice, path: Path, *, client: httpx.Client | None, key: str
) -> Path:
    prompt = f"{voice.style}: {text}" if voice.style else text
    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice.name}}},
        },
    }
    if voice.language:
        body["generationConfig"]["speechConfig"]["languageCode"] = voice.language  # type: ignore[index]
    own = client is None
    http = client or httpx.Client(timeout=_TIMEOUT_S)
    try:
        response = http.post(
            _URL.format(model=voice.model), headers={"x-goog-api-key": key}, json=body
        )
    except httpx.HTTPError as exc:
        raise TtsError(f"transport: {exc}") from exc
    finally:
        if own:
            http.close()
    if response.status_code != 200:
        error = TtsError(f"HTTP {response.status_code}: {response.text[:300]}")
        if response.status_code == 429:
            error.retry_after = _retry_delay(response.text)
        raise error
    payload = response.json()
    if payload.get("promptFeedback", {}).get("blockReason"):
        error = TtsError(f"blocked: {payload['promptFeedback']['blockReason']}")
        error.blocked = True
        raise error
    if not payload.get("candidates", [{}])[0].get("content", {}).get("parts"):
        error = TtsError(f"no audio in the answer: {response.text[:200]}")
        error.empty = True
        raise error
    try:
        part = payload["candidates"][0]["content"]["parts"][0]["inlineData"]
        wav = _to_wav(base64.b64decode(part["data"]), str(part.get("mimeType", "")))
    except (KeyError, IndexError, ValueError) as exc:
        raise TtsError(f"malformed response: {response.text[:300]}") from exc
    wav = _trim_silence(wav)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(wav)
    tmp.replace(path)
    return path


def _retry_delay(body: str) -> float:
    """The server's ``retryDelay`` ("12s"), else a few seconds."""
    match = re.search(r'"retryDelay":\s*"([0-9.]+)s"', body)
    return float(match.group(1)) if match else 5.0


_APOSTROPHES: Final[dict[int, str]] = {0x02BB: "'", 0x2019: "'", 0x02BC: "'"}


def speak_name(name: str, voice: Voice, cache: Path, *, line: str = "{NAME}!") -> Path | None:
    """The name alone, in ``voice``. ``None`` on any failure or an implausibly long clip.

    The Uzbek okina (ʻ U+02BB, or ’) is sent as an ASCII apostrophe: "Gʻuncha" was sometimes
    read as "Xuncha", while "G'uncha" — how most people type it — was read right every time.
    """
    spoken = spoken_form(name)
    path: Path | None = None
    for _ in range(_ATTEMPTS):
        try:
            path = speak(line.replace("{NAME}", spoken), voice, cache)
            break
        except TtsError:
            continue
    if path is None:
        return None
    seconds = duration_s(path)
    if seconds <= MAX_NAME_SECONDS:
        return path
    if seconds > MAX_NAME_SECONDS * MAX_SPEEDUP:
        return None
    return _speed_up(path, seconds / MAX_NAME_SECONDS)


#: A name a little longer than the slot is sped up (pitch kept) rather than dropped.
MAX_SPEEDUP: Final[float] = 1.45


def spoken_form(text: str) -> str:
    """``text`` as sent to TTS: the okina as an ASCII apostrophe (see :func:`speak_name`)."""
    return text.translate(_APOSTROPHES)


def _speed_up(path: Path, factor: float) -> Path | None:
    out = path.with_name(f"{path.stem}.x{factor:.2f}.wav")
    if not out.exists():
        result = subprocess.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(path),
             "-af", f"atempo={factor + 0.02:.3f}", str(out)],
            capture_output=True, check=False, timeout=60,
        )  # fmt: skip
        if result.returncode != 0:
            return None
    return out
