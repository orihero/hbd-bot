"""Signed media URLs: ``/m/{exp}/{sig}/{key}``, served from archive keys only.

WEB_AND_MINI_APP_BUILD_PLAN §4.3 item 4. The web API hands a buyer a link to their song or
lyric card that works for a while and then stops, without a session lookup per byte range an
``<audio>`` element asks for. The link carries everything the server needs to check it:

* ``key`` — an **archive key** (``orders/{order_id}/{filename}``, ``bayram.storage.archive_key``).
  Never a workspace path: the workspace is a cache that the sweep deletes;
* ``exp`` — the expiry, as Unix seconds, IN THE PATH. It is part of what is signed, so a client
  cannot extend its own link, and the server checks it before it does any crypto;
* ``sig`` — ``base64url(HMAC-SHA256(secret, key | exp | purpose))``, unpadded. ``purpose``
  (play, download, share) is signed but not in the URL: the route that serves the link says
  which purpose it is serving, so a link minted to PLAY cannot be replayed against the share
  route, and the other way round.

**Its own secret.** ``BAYRAM_WEBAPI_MEDIA_URL_KEY`` (to come with the webapi settings, §4.5) and
nothing else: never the session key, never a rail credential. A leaked media key lets someone
mint links to objects whose keys they already know, and nothing more. Rotating it invalidates
every link outstanding, which is the point of having it separate.

:class:`UrlSigner` is the seam a different backend slots into (Cloudflare R2 presigned URLs,
when the media moves off this host — §4.3, last paragraph); :class:`HmacMediaSigner` is the
one in use, and it is the only one with a :meth:`~HmacMediaSigner.verify`, because a presigned
R2 URL is verified by R2.

No FastAPI, no aiogram: the worker can mint links too (e.g. for a notification).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import re
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Final, Protocol, runtime_checkable

__all__ = [
    "MAX_TTL_S",
    "MEDIA_PATH_PREFIX",
    "MIN_SECRET_BYTES",
    "HmacMediaSigner",
    "MediaPurpose",
    "MediaVerdict",
    "SignedMedia",
    "UrlSigner",
    "is_archive_key",
]

#: Where the web API mounts the media route.
MEDIA_PATH_PREFIX: Final[str] = "/m"

#: A signing key shorter than this is refused at construction: HMAC-SHA256 is only as strong
#: as its key, and a short one is a configuration mistake to catch at boot, not in production.
MIN_SECRET_BYTES: Final[int] = 32

#: The longest a link may live. Long enough for a buyer to come back to the page the same day;
#: short enough that a forwarded link does not become a permanent public file.
MAX_TTL_S: Final[int] = 24 * 3_600

#: What an archive key looks like: ``orders/{uuid}/{filename}``, filename restricted to the
#: names the pipeline writes. Anything else — a ``..``, a leading slash, a second directory —
#: is refused before it reaches storage, which has its own check as well.
#:
#: Widened for New Year cards (NEW_YEAR_CARDS_SPEC §3.1) to also accept EXACTLY
#: ``cards/{uuid}/card.(mp4|jpg|gif)`` — the three names ``bayram.storage.card_key`` writes and
#: nothing else, so a card key can never name a file the render did not produce.
#:
#: And for name videos (NEW_YEAR_NAME_VIDEO_SPEC §3.1): EXACTLY
#: ``namevideos/{uuid}/(video.mp4|poster.jpg)``. Not ``thumb.jpg``: that is a Telegram-only
#: artefact and is never signed for a browser.
_ARCHIVE_KEY: Final[re.Pattern[str]] = re.compile(
    r"^(?:orders/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/"
    r"[A-Za-z0-9_-][A-Za-z0-9._-]{0,127}"
    r"|cards/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/"
    r"card\.(?:mp4|jpg|gif)"
    r"|namevideos/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/"
    r"(?:video\.mp4|poster\.jpg))$"
)

#: A Unix-seconds expiry with no sign, no leading zero and at most eleven digits (year 5138).
_EXPIRY: Final[re.Pattern[str]] = re.compile(r"^[1-9][0-9]{0,10}$")

#: An unpadded base64url SHA-256 digest is exactly 43 characters.
_SIGNATURE: Final[re.Pattern[str]] = re.compile(r"^[A-Za-z0-9_-]{43}$")


class MediaPurpose(StrEnum):
    """What a link was minted for. Signed, never carried in the URL."""

    #: Inline playback or display (``<audio>``, ``<img>``) for the signed-in buyer.
    PLAY = "play"
    #: The same bytes as an attachment (``?dl=1`` on the route).
    DOWNLOAD = "download"
    #: The public share page's audio (``/g/{code}/audio``).
    SHARE = "share"


class MediaVerdict(StrEnum):
    """Why a link was or was not honoured. Only :attr:`VALID` serves bytes."""

    VALID = "valid"
    #: Not a link this server could have minted: a malformed part, or a signature mismatch.
    #: The route answers 404 for this, never 403, so a probe learns nothing.
    INVALID = "invalid"
    #: A genuine link past its expiry. The route may answer 410 so the page can re-mint one.
    EXPIRED = "expired"


@dataclass(frozen=True, slots=True)
class SignedMedia:
    """One minted link, in parts and as the path the route serves."""

    key: str
    expires_at: int
    signature: str

    @property
    def path(self) -> str:
        return f"{MEDIA_PATH_PREFIX}/{self.expires_at}/{self.signature}/{self.key}"


def is_archive_key(key: str) -> bool:
    """Whether ``key`` is an archive key this module will sign or serve."""
    return _ARCHIVE_KEY.fullmatch(key) is not None


@runtime_checkable
class UrlSigner(Protocol):
    """Mints a time-limited URL for one archived object. The seam an R2 backend slots into.

    ``url_for`` raises ``ValueError`` for a key that is not an archive key or a ``ttl_s``
    outside ``1..MAX_TTL_S``: both are programming errors at the call site, never input.
    """

    def url_for(self, key: str, *, purpose: MediaPurpose, ttl_s: int, now: datetime) -> str: ...


class HmacMediaSigner:
    """HMAC-SHA256 links for ``/m/`` served by this host. A :class:`UrlSigner`."""

    def __init__(self, secret: bytes) -> None:
        if len(secret) < MIN_SECRET_BYTES:
            raise ValueError(f"the media URL key must be at least {MIN_SECRET_BYTES} bytes")
        self._secret = secret

    def sign(self, key: str, *, purpose: MediaPurpose, ttl_s: int, now: datetime) -> SignedMedia:
        if not is_archive_key(key):
            raise ValueError("only an archive key can be signed")
        if not 1 <= ttl_s <= MAX_TTL_S:
            raise ValueError(f"a media link lives between 1 and {MAX_TTL_S} seconds")
        expires_at = int(now.timestamp()) + ttl_s
        return SignedMedia(
            key=key, expires_at=expires_at, signature=self._mac(key, expires_at, purpose)
        )

    def url_for(self, key: str, *, purpose: MediaPurpose, ttl_s: int, now: datetime) -> str:
        return self.sign(key, purpose=purpose, ttl_s=ttl_s, now=now).path

    def verify(
        self,
        *,
        expires: str,
        signature: str,
        key: str,
        purpose: MediaPurpose,
        now: datetime,
    ) -> MediaVerdict:
        """Check the three path parts a request carried. Constant-time on the signature.

        The order is shape, then signature, then expiry: an expired link is reported as
        expired only once it is known to be genuine, so a forged one is never told apart from
        a real one by the answer it gets.
        """
        if (
            _EXPIRY.fullmatch(expires) is None
            or _SIGNATURE.fullmatch(signature) is None
            or not is_archive_key(key)
        ):
            return MediaVerdict.INVALID
        expires_at = int(expires)
        expected = self._mac(key, expires_at, purpose)
        if not hmac.compare_digest(expected.encode("ascii"), signature.encode("ascii")):
            return MediaVerdict.INVALID
        if int(now.timestamp()) >= expires_at:
            return MediaVerdict.EXPIRED
        return MediaVerdict.VALID

    def _mac(self, key: str, expires_at: int, purpose: MediaPurpose) -> str:
        message = f"{key}|{expires_at}|{purpose.value}".encode()
        digest = hmac.new(self._secret, message, hashlib.sha256).digest()
        return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
