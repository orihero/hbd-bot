"""HTTP byte ranges: one ``Range`` header resolved against an object's real length.

Moved out of ``bayram.admin.services.assets`` (WEB_AND_MINI_APP_BUILD_PLAN §4.3 item 4) so the
admin panel's asset stream and the web API's ``/m/`` media route answer ranges identically. The
admin module re-exports every name, so its routers and tests are unchanged.

Also here: the entity tag both routes send. An archived asset's ETag is its ``sha256`` — the
digest the pipeline computed when it wrote the file — so the tag changes exactly when the bytes
do, and a conditional request can be answered without reading the object.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

__all__ = [
    "ByteRange",
    "RangeOutcome",
    "etag_for",
    "etag_matches",
    "parse_range",
]

#: Bounded so a ``Range`` header of ten thousand digits is a parse failure rather than a
#: bignum allocation. Nineteen digits covers every object any filesystem will hold.
_RANGE_PATTERN: Final[re.Pattern[str]] = re.compile(r"^bytes=(\d{0,19})-(\d{0,19})$")


class RangeOutcome(StrEnum):
    """What a ``Range`` header amounted to, once the object's real length was known."""

    #: No header, or one this server does not implement (multi-range, a unit other than
    #: bytes). RFC 9110 §14.2 permits ignoring a range specification, and ignoring it means
    #: answering 200 with the whole object — never 416, which would break a client that sent
    #: a range it was entitled to send.
    ABSENT = "absent"
    SATISFIABLE = "satisfiable"
    #: 416. The **only** shape that produces it is a first-byte position at or past the end
    #: of the object — which is also why an empty object cannot satisfy any range.
    UNSATISFIABLE = "unsatisfiable"


@dataclass(frozen=True, slots=True)
class ByteRange:
    """A resolved, inclusive ``[start, last]`` slice — HTTP's convention, not Python's."""

    outcome: RangeOutcome
    start: int = 0
    last: int = 0

    @property
    def length(self) -> int:
        """How many bytes the response body will carry."""
        return self.last - self.start + 1

    def content_range(self, *, total: int) -> str:
        """The ``Content-Range`` header for a 206."""
        return f"bytes {self.start}-{self.last}/{total}"


_ABSENT: Final[ByteRange] = ByteRange(outcome=RangeOutcome.ABSENT)
_UNSATISFIABLE: Final[ByteRange] = ByteRange(outcome=RangeOutcome.UNSATISFIABLE)


def parse_range(header: str | None, *, total: int) -> ByteRange:
    """Resolve one ``Range`` header against the object's real length.

    ``total`` comes from ``Storage.size`` and never from ``assets.size_bytes``: that column
    defaults to ``0``, no writer in this repository has ever set it, and a ``Content-Range``
    built from it would read ``bytes 0-99/0`` while making every open-ended ``bytes=N-``
    unsatisfiable.

    The three forms RFC 9110 defines for a single range are all here, and ``end`` past the
    tail is **clamped** rather than refused — a client asking for more than there is has
    asked a satisfiable question.
    """
    if header is None:
        return _ABSENT
    match = _RANGE_PATTERN.match(header.strip())
    if match is None:
        return _ABSENT
    first_text, last_text = match.group(1), match.group(2)
    if not first_text and not last_text:
        # "bytes=-" names neither end. Malformed, so ignored rather than refused.
        return _ABSENT
    if not first_text:
        return _suffix_range(int(last_text), total=total)
    start = int(first_text)
    if start >= total:
        # Includes ``total == 0``: an empty object satisfies no range at all.
        return _UNSATISFIABLE
    last = total - 1 if not last_text else min(int(last_text), total - 1)
    if last < start:
        return _UNSATISFIABLE
    return ByteRange(outcome=RangeOutcome.SATISFIABLE, start=start, last=last)


def _suffix_range(suffix: int, *, total: int) -> ByteRange:
    """``bytes=-N`` — the last ``N`` bytes, clamped to the whole object."""
    if suffix == 0 or total == 0:
        return _UNSATISFIABLE
    return ByteRange(outcome=RangeOutcome.SATISFIABLE, start=max(0, total - suffix), last=total - 1)


_SHA256_PATTERN: Final[re.Pattern[str]] = re.compile(r"^[0-9a-f]{64}$")


def etag_for(sha256: str) -> str:
    """The strong ETag for an asset: its sha256, quoted. Raises on anything but a digest.

    A digest is the only thing allowed into the header: it is lower-case hex by construction
    (``pipeline.assets.sha256_of``), and refusing anything else keeps a stored string from
    ever being written into a response header unchecked.
    """
    digest = sha256.strip().lower()
    if _SHA256_PATTERN.fullmatch(digest) is None:
        raise ValueError("an ETag is built only from a sha256 hex digest")
    return f'"{digest}"'


def etag_matches(if_none_match: str | None, etag: str) -> bool:
    """Whether an ``If-None-Match`` header names ``etag`` (so the answer is a 304).

    RFC 9110 §13.1.2: a weak comparison, ``*`` matches anything, and a list is comma-separated.
    """
    if if_none_match is None:
        return False
    wanted = etag.removeprefix("W/")
    for candidate in if_none_match.split(","):
        tag = candidate.strip()
        if tag == "*" or tag.removeprefix("W/") == wanted:
            return True
    return False
