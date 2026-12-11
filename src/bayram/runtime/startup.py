"""Checks a process must pass before it accepts its first customer.

Separate from the container on purpose. Building the wiring is cheap and pure; probing the
host shells out to ffmpeg. Keeping them apart means the composition root stays unit-testable
and the probe still runs exactly once per process, at the only moment it is useful — before
anything is accepted that could fail because of it.
"""

from __future__ import annotations

import subprocess
from typing import Final

from bayram.audio.startup import ensure_ffmpeg_available
from bayram.config import Settings, env_file
from bayram.i18n import get_translator
from bayram.logging import get_logger

__all__ = ["probe_libx264", "verify_host"]

_LOG = get_logger(__name__)

#: How long the encoder listing may take. It is a local exec that prints a table and exits.
_PROBE_TIMEOUT_S: Final[float] = 10.0
_LIBX264: Final[str] = "libx264"


def verify_host(settings: Settings) -> None:
    """Fail fast on anything the host cannot do. Raises ``ConfigError`` only."""
    ensure_ffmpeg_available(
        ffmpeg_binary=settings.ffmpeg_binary, ffprobe_binary=settings.ffprobe_binary
    )
    # Loading the catalogues here turns a malformed locale file into one startup failure
    # rather than a broken message in front of a customer.
    translator = get_translator()
    # ``environment`` and ``env_file`` are here because ``BAYRAM_ENV_FILE`` makes it possible to
    # boot a PRODUCTION configuration from a development checkout — that is the point of the
    # variable — and the only thing standing between that and a real bot token pointed at a
    # real database is an operator noticing. One line, at INFO, naming both. Never the DSN.
    _LOG.info(
        "host verified",
        extra={
            "environment": settings.environment,
            "env_file": env_file(),
            "ffmpeg": settings.ffmpeg_binary,
            "locales": len(settings.supported_languages),
            "catalogue_languages": len(translator.catalogs),
        },
    )


def probe_libx264(ffmpeg_binary: str) -> bool:
    """Whether ``ffmpeg`` can encode H.264 — the New Year cards prerequisite. NEVER raises.

    NEW_YEAR_CARDS_SPEC §2.7. Runs ``ffmpeg -hide_banner -encoders`` once and looks for
    ``libx264``. A missing binary, a timeout, a non-zero exit or an absent encoder all log ERROR
    and answer ``False``, which keeps cards dark (``resolve_newyear_card_policy(host_ok=False)``).

    Deliberately NOT part of :func:`verify_host` and not in ``REQUIRED_ENCODERS``: either would
    let a card prerequisite stop the bot or the worker from booting, and cards are a seasonal
    extra on the host that sells songs (§1, "cards go dark, songs keep running").
    """
    try:
        completed = subprocess.run(
            [ffmpeg_binary, "-hide_banner", "-encoders"],
            capture_output=True,
            text=True,
            timeout=_PROBE_TIMEOUT_S,
            check=False,
        )
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        _LOG.error(
            "the libx264 probe could not run; New Year cards stay off",
            extra={
                "event": "newyear.probe.failed",
                "ffmpeg": ffmpeg_binary,
                "detail": type(exc).__name__,
            },
        )
        return False
    found = completed.returncode == 0 and any(
        _LIBX264 in line.split() for line in completed.stdout.splitlines()
    )
    if not found:
        _LOG.error(
            "ffmpeg has no libx264 encoder; New Year cards stay off",
            extra={
                "event": "newyear.probe.missing",
                "ffmpeg": ffmpeg_binary,
                "returncode": completed.returncode,
            },
        )
    return found
