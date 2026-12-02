"""The public ``/g/<code>`` page's HTML: the filled ``share.html``, and the generic refusals.

WEB_AND_MINI_APP_BUILD_PLAN §4.4 ("recipient name never public") and §4.7 ("Share page"),
WEB_AND_MINI_APP_PLAN §6, MOCKUP_SPEC W-3.

**What a stranger's browser may learn is :class:`bayram.db.share_links.PublicShare`** — the
narrow DTO whose query never joins ``briefs`` — and nothing else. This module only ever sees
that DTO, so the recipient's name cannot reach it to be printed.

**The OG tags are constants** (:data:`OG_TITLE`, :data:`OG_DESCRIPTION`, :data:`OG_IMAGE_PATH`):
a link preview is rendered by whatever chat the link is pasted into, for everyone in it, and
must read the same for every song. ``og:image`` is one generic card, never a per-order picture.

**Filling.** ``share.html`` (``webapp/share.html``, built into ``static/``) carries
``__BAYRAM_*__`` tokens. Each value is HTML-escaped before it is spliced, the page data goes in
as JSON inside a ``<script type="application/json">`` element (data, not code: ``script-src``
stays ``'self'`` with no nonce) with ``<``, ``>``, ``&`` and the two JavaScript line
separators escaped so no value can close the element, and the style nonce goes through
:func:`bayram.http.shell.render_shell` exactly as the SPA shell's does.

**The refusals are self-contained documents** (no bundle needed): 410 for a link that is gone
(revoked, expired, refunded, purged — or never existed, which is one answer on purpose), 429
when the caller is over the lookup ceiling, 503 when the store cannot answer. None names
anything about any order.
"""

from __future__ import annotations

import html
import json
from dataclasses import dataclass
from typing import Final

from bayram.db.share_links import PublicShare
from bayram.http.shell import render_shell

__all__ = [
    "OG_DESCRIPTION",
    "OG_IMAGE_PATH",
    "OG_TITLE",
    "SHARE_PLACEHOLDERS",
    "SharePageUrls",
    "fill_share_page",
    "gone_page",
    "rate_limited_page",
    "share_audio_path",
    "share_lyrics_path",
    "share_page_data",
    "share_path",
    "unavailable_page",
]

#: MOCKUP_SPEC W-3's preview card. Constants: no order, no name, ever.
OG_TITLE: Final[str] = "Siz uchun maxsus qoʻshiq — Bayram"
OG_DESCRIPTION: Final[str] = "Har kimning oʻz bayrami bor."
#: One generic 1200×630 card (``webapp/public/assets/og/``). Versioned in its name because the
#: ``/assets/`` prefix is cached as immutable for a year.
OG_IMAGE_PATH: Final[str] = "/assets/og/share-card-v1.png"

_TOKEN_TITLE: Final[str] = "__BAYRAM_OG_TITLE__"
_TOKEN_DESCRIPTION: Final[str] = "__BAYRAM_OG_DESCRIPTION__"
_TOKEN_URL: Final[str] = "__BAYRAM_OG_URL__"
_TOKEN_IMAGE: Final[str] = "__BAYRAM_OG_IMAGE__"
_TOKEN_DATA: Final[str] = "__BAYRAM_SHARE_DATA__"
_TOKEN_AUDIO: Final[str] = "__BAYRAM_AUDIO_URL__"
#: Every token the server fills (besides the CSP nonce). A template may use any subset.
SHARE_PLACEHOLDERS: Final[tuple[str, ...]] = (
    _TOKEN_TITLE,
    _TOKEN_DESCRIPTION,
    _TOKEN_URL,
    _TOKEN_IMAGE,
    _TOKEN_DATA,
    _TOKEN_AUDIO,
)

_MISSING_NONCE_EVENT: Final[str] = "webapi.share.nonce_placeholder_missing"

#: What a JSON value must not carry raw inside a ``<script>`` element.
_SCRIPT_ESCAPES: Final[dict[int, str]] = {
    ord("<"): "\\u003c",
    ord(">"): "\\u003e",
    ord("&"): "\\u0026",
    0x2028: "\\u2028",
    0x2029: "\\u2029",
}


def share_path(code: str) -> str:
    return f"/g/{code}"


def share_audio_path(code: str) -> str:
    return f"/g/{code}/audio"


def share_lyrics_path(code: str) -> str:
    return f"/g/{code}/lyrics"


@dataclass(frozen=True, slots=True)
class SharePageUrls:
    """The two origins the page links to: where it lives, and where "make one" goes."""

    share_origin: str
    public_origin: str


def share_page_data(share: PublicShare, urls: SharePageUrls) -> dict[str, object]:
    """The page's data island: the DTO's fields as the player needs them, and two links."""
    return {
        "code": share.short_code,
        "senderDisplay": share.sender_display,
        "audioPath": share_audio_path(share.short_code),
        "durationS": share.song_duration_s,
        "lyricsPath": (
            share_lyrics_path(share.short_code) if share.lyric_card_key is not None else None
        ),
        "createUrl": f"{urls.public_origin}/?ref={share.short_code}",
        "aboutUrl": f"{urls.public_origin}/",
    }


def _script_json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).translate(_SCRIPT_ESCAPES)


def fill_share_page(template: str, share: PublicShare, urls: SharePageUrls, nonce: str) -> str:
    """``template`` with every token filled: escaped constants, the data island, the nonce."""
    filled = {
        _TOKEN_TITLE: html.escape(OG_TITLE),
        _TOKEN_DESCRIPTION: html.escape(OG_DESCRIPTION),
        _TOKEN_URL: html.escape(f"{urls.share_origin}{share_path(share.short_code)}"),
        _TOKEN_IMAGE: html.escape(f"{urls.share_origin}{OG_IMAGE_PATH}"),
        _TOKEN_DATA: _script_json(share_page_data(share, urls)),
        _TOKEN_AUDIO: html.escape(share_audio_path(share.short_code)),
    }
    page = template
    for token, value in filled.items():
        page = page.replace(token, value)
    return render_shell(
        page,
        nonce,
        missing_event=_MISSING_NONCE_EVENT,
        rebuild_hint="Rebuild the web SPA bundle (webapp/share.html).",
    )


_REFUSAL_TEMPLATE: Final[str] = """<!doctype html>
<html lang="uz">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <meta name="robots" content="noindex, nofollow" />
    <meta name="referrer" content="no-referrer" />
    <title>Bayram</title>
    <style nonce="{nonce}">
      :root {{ color-scheme: dark; }}
      body {{ margin: 0; font-family: system-ui, sans-serif; background: #00163a;
        color: #f4f1e8; }}
      main {{ max-width: 35rem; margin: 18vh auto; padding: 0 16px; text-align: center; }}
      h1 {{ font-size: 1.4rem; line-height: 1.3; }}
      a {{ display: inline-block; margin-top: 16px; padding: 12px 20px; border-radius: 12px;
        background: #f2c14e; color: #00163a; font-weight: 700; text-decoration: none; }}
    </style>
  </head>
  <body>
    <main>
      <h1>{headline}</h1>
      <a href="{cta_href}">{cta}</a>
    </main>
  </body>
</html>
"""


def _refusal(*, headline: str, cta: str, public_origin: str, nonce: str) -> str:
    # The nonce goes through the shell's base64url guard before it is spliced.
    checked = render_shell("__BAYRAM_CSP_NONCE__", nonce)
    return _REFUSAL_TEMPLATE.format(
        nonce=checked,
        headline=html.escape(headline),
        cta=html.escape(cta),
        cta_href=html.escape(f"{public_origin}/"),
    )


def gone_page(*, public_origin: str, nonce: str) -> str:
    """410: "This link no longer works." — the same page for every reason, and for no link."""
    return _refusal(
        headline="Bu havola endi ishlamaydi.",
        cta="Oʻzingiz yarating",
        public_origin=public_origin,
        nonce=nonce,
    )


def rate_limited_page(*, public_origin: str, nonce: str) -> str:
    """429: "Too many requests right now." (MOCKUP_SPEC MA-4's wording)."""
    return _refusal(
        headline="Hozir juda koʻp soʻrov. Birozdan keyin qayta urinib koʻring.",
        cta="Bayram",
        public_origin=public_origin,
        nonce=nonce,
    )


def unavailable_page(*, public_origin: str, nonce: str) -> str:
    """503: the store could not answer. Says nothing about whether the link exists."""
    return _refusal(
        headline="Sahifa hozir ochilmadi. Birozdan keyin qayta urinib koʻring.",
        cta="Bayram",
        public_origin=public_origin,
        nonce=nonce,
    )
