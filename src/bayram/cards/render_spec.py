"""The render child's input file and output contract (NEW_YEAR_CARDS_SPEC §2.4, §2.8).

``CardSpec`` is what ``python -m bayram.cards.render --spec F --out D`` reads from ``F``. It
lives here, in a **light** module (§2.1), rather than in ``render.py`` as the spec sketches,
so that the worker job can write ``spec.json`` without importing Pillow or numpy: only the
child process may load those.

The spec travels in a file, never on argv, because it carries the names (§2.4). The job
writes it under ``var/workspace/newyear/<card_id>/`` and removes the directory afterwards.

Also here: the output file names, the child's exit codes, and :func:`parse_failure_line`,
which reads the one sanitised stderr line a failed child writes.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Final

from bayram.cards.catalogue import CARD_LOCALES, STYLE_ID_PATTERN, CardLocale

__all__ = [
    "EXIT_FAILED",
    "EXIT_OK",
    "GIF_MAX_BYTES",
    "GIF_NAME",
    "JPG_NAME",
    "MP4_MAX_BYTES",
    "MP4_NAME",
    "SPEC_FILE_NAME",
    "CardSpec",
    "RenderFailure",
    "decode_spec",
    "encode_spec",
    "parse_failure_line",
]

#: The file the job writes and passes as ``--spec``.
SPEC_FILE_NAME: Final[str] = "spec.json"
#: What the child writes into ``--out``. The job stores them under ``card_key(id, name)``.
MP4_NAME: Final[str] = "card.mp4"
JPG_NAME: Final[str] = "card.jpg"
GIF_NAME: Final[str] = "card.gif"

#: §2.4: the MP4 is at most 8 MB (a bigger one is a failed render), and so is the GIF (a
#: bigger one is deleted and the card is ``done`` without it).
MP4_MAX_BYTES: Final[int] = 8 * 1024 * 1024
GIF_MAX_BYTES: Final[int] = 8 * 1024 * 1024

EXIT_OK: Final[int] = 0
EXIT_FAILED: Final[int] = 2

_KEYS: Final[frozenset[str]] = frozenset(
    {"style_id", "locale", "recipient", "sender", "gif", "ffmpeg_binary", "cta"}
)
_FAILURE_LINE: Final = re.compile(r"^([a-z_]{1,20}) (s[0-9]{2}|-) ([A-Za-z_][A-Za-z0-9_]{0,60})$")


@dataclass(frozen=True, slots=True)
class CardSpec:
    """One card to render. The names are already validated and normalised (§2.5)."""

    style_id: str
    locale: CardLocale
    recipient: str
    sender: str | None
    gif: bool
    #: ``settings.ffmpeg_binary``: the child never relies on ``PATH`` (§2.7).
    ffmpeg_binary: str
    #: Draw the Bayram CTA band on every frame (NEW_YEAR_NAME_VIDEO_SPEC §2.6). The worker
    #: passes ``True``; the gallery previews pass ``False`` (they stay unbranded). Last, with a
    #: default, so existing positional constructions keep compiling.
    cta: bool = False


def encode_spec(spec: CardSpec) -> str:
    """The JSON text of ``spec`` (UTF-8, names unescaped)."""
    body: dict[str, Any] = {
        "style_id": spec.style_id,
        "locale": spec.locale,
        "recipient": spec.recipient,
        "sender": spec.sender,
        "gif": spec.gif,
        "ffmpeg_binary": spec.ffmpeg_binary,
        "cta": spec.cta,
    }
    return json.dumps(body, ensure_ascii=False)


def decode_spec(text: str) -> CardSpec:
    """Parse :func:`encode_spec` output. ``ValueError`` (with no name in it) when malformed."""
    raw = json.loads(text)
    if not isinstance(raw, dict) or set(raw) != _KEYS:
        raise ValueError("spec keys")
    style_id, locale = raw["style_id"], raw["locale"]
    recipient, sender = raw["recipient"], raw["sender"]
    gif, ffmpeg_binary, cta = raw["gif"], raw["ffmpeg_binary"], raw["cta"]
    if not isinstance(style_id, str) or STYLE_ID_PATTERN.fullmatch(style_id) is None:
        raise ValueError("spec style_id")
    if locale not in CARD_LOCALES:
        raise ValueError("spec locale")
    if not isinstance(recipient, str) or not recipient:
        raise ValueError("spec recipient")
    if sender is not None and (not isinstance(sender, str) or not sender):
        raise ValueError("spec sender")
    if not isinstance(gif, bool):
        raise ValueError("spec gif")  # noqa: TRY004 - one documented error for any bad field
    if not isinstance(ffmpeg_binary, str) or not ffmpeg_binary:
        raise ValueError("spec ffmpeg_binary")
    if not isinstance(cta, bool):
        raise ValueError("spec cta")  # noqa: TRY004 - one documented error for any bad field
    return CardSpec(
        style_id=style_id,
        locale=locale,
        recipient=recipient,
        sender=sender,
        gif=gif,
        ffmpeg_binary=ffmpeg_binary,
        cta=cta,
    )


@dataclass(frozen=True, slots=True)
class RenderFailure:
    """The child's sanitised stderr line: ``"<stage> <style_id> <ExceptionType>"``."""

    stage: str
    style_id: str
    exception_type: str


def parse_failure_line(stderr: bytes | str) -> RenderFailure | None:
    """The child's failure line, or ``None`` when ``stderr`` is not exactly one such line.

    Anything else (a crash before ``main`` ran, an interpreter message) is not echoed by the
    caller: it could carry the text being drawn.
    """
    text = stderr.decode("utf-8", "replace") if isinstance(stderr, bytes) else stderr
    match = _FAILURE_LINE.fullmatch(text.strip())
    if match is None:
        return None
    return RenderFailure(match.group(1), match.group(2), match.group(3))
