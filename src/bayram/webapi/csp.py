"""The web API's Content-Security-Policy: admin's shape, with five deliberate differences.

WEB_AND_MINI_APP_BUILD_PLAN §2 ("CSP differs from admin") and §4.6. The policy is data for the
shared :mod:`bayram.http.security_headers` factory; what differs from the admin panel, and why:

* **``frame-ancestors``** names Telegram's web clients instead of ``'none'``. Telegram Web runs
  a Mini App inside an ``<iframe>`` on ``web.telegram.org`` (both the K and A clients live
  there; ``webk.`` and ``webz.`` are their older hostnames, which Telegram still serves), and a
  ``t.me/<bot>/app`` link opened in a browser hands over to those clients from ``t.me``, which
  is listed too. The desktop and mobile apps open Mini Apps in a native webview, not a frame,
  so they need no entry. Admin's ``'none'`` would render a blank Mini App in a browser.
* **``media-src``** is scoped to the media paths: ``/m/`` on the app origin (the signed
  archive links and the personalised New Year cards), ``/g/`` on the share origin (the public
  share page's audio) and ``/api/newyear/previews/`` on the app origin (the New Year gallery's
  static preview videos, NEW_YEAR_CARDS_SPEC §5.8) and ``/api/namevideo/previews/`` on the app
  origin (the name-video gallery's previews, NEW_YEAR_NAME_VIDEO_SPEC §5.8; personalised name
  videos are under ``/m/``). A media element can load nothing else. **Dev only**
  (``environment == "dev"``), ``'self'`` is added too: locally the page is often served from
  ``http://localhost:8092`` while ``BAYRAM_WEBAPI_PUBLIC_ORIGIN`` names a tunnel, and the
  previews would be blocked. Staging and production never get it.
* **Cloudflare Turnstile** — its script and its frame — on ``challenges.cloudflare.com``,
  and Telegram's login frame on ``oauth.telegram.org``.
* **``img-src``** adds ``https://t.me``: the header shows the signed-in customer's Telegram
  profile photo, whose URL (``t.me/i/userpic/…``) arrives in the signed login itself.
* **``telegram-web-app.js``** from ``https://telegram.org`` in ``script-src``. Telegram
  requires the Mini App SDK from its own origin and updates it with every client release, so
  the build plan's first idea of vendoring it under ``'self'`` would go stale (and an SRI hash
  would break on Telegram's schedule). The SPA injects it only for a Mini App launch
  (``webapp/src/platform/sdk.ts``); a website visitor never fetches it. Only that one origin
  is allowed — no ``'unsafe-inline'``, no nonce, no wildcard.

Everything else is admin's: ``script-src`` has no ``'unsafe-inline'`` and no nonce, styles take
the per-response nonce the shell receives, and ``object-src``/``base-uri``/``worker-src`` are
``'none'``.
"""

from __future__ import annotations

from typing import Final

from bayram.http.security_headers import IMMUTABLE_PATH_PREFIX, SecurityPolicy
from bayram.webapi.site import CACHEABLE_SITE_PATHS

__all__ = [
    "MEDIA_PATHS",
    "NAMEVIDEO_PREVIEWS_PATH",
    "NEWYEAR_PREVIEWS_PATH",
    "TELEGRAM_FRAME_ANCESTORS",
    "TURNSTILE_ORIGIN",
    "TELEGRAM_OAUTH_ORIGIN",
    "TELEGRAM_SDK_ORIGIN",
    "TELEGRAM_USERPIC_ORIGIN",
    "build_csp_template",
    "build_security_policy",
]

#: The Telegram web clients that frame a Mini App (core.telegram.org/bots/webapps).
TELEGRAM_FRAME_ANCESTORS: Final[tuple[str, ...]] = (
    "https://web.telegram.org",
    "https://webk.telegram.org",
    "https://webz.telegram.org",
    "https://t.me",
)

#: Cloudflare Turnstile's script and challenge frame.
TURNSTILE_ORIGIN: Final[str] = "https://challenges.cloudflare.com"

#: The Telegram Login Widget's frame.
TELEGRAM_OAUTH_ORIGIN: Final[str] = "https://oauth.telegram.org"
#: Where a Telegram login's ``photo_url`` points (``https://t.me/i/userpic/…``): the header avatar.
TELEGRAM_USERPIC_ORIGIN: Final[str] = "https://t.me"

#: Where ``telegram-web-app.js`` is served from (core.telegram.org/bots/webapps).
TELEGRAM_SDK_ORIGIN: Final[str] = "https://telegram.org"

#: ``(signed archive media, share-page audio)``. A trailing slash makes each a path prefix.
MEDIA_PATHS: Final[tuple[str, str]] = ("/m/", "/g/")
#: The New Year gallery's static previews (``GET /api/newyear/previews/{file}``), app origin only.
NEWYEAR_PREVIEWS_PATH: Final[str] = "/api/newyear/previews/"
#: The name-video gallery's previews (``GET /api/namevideo/previews/{file}``), app origin only.
NAMEVIDEO_PREVIEWS_PATH: Final[str] = "/api/namevideo/previews/"


def build_csp_template(
    *, public_origin: str, share_origin: str, allow_self_media: bool = False
) -> str:
    """The CSP, with the ``{nonce}`` field the shared middleware fills per response.

    Origins are validated by :class:`bayram.webapi.settings.WebApiSettings` (``scheme://host
    [:port]``, lower case, no path), so splicing them here cannot inject a directive.
    """
    media_paths, share_paths = MEDIA_PATHS
    media_sources = [f"{public_origin}{media_paths}", f"{share_origin}{share_paths}"]
    if share_origin != public_origin:
        # The SPA on the app origin also plays a share link's audio (the library's "shared"
        # preview), so /g/ is allowed on both.
        media_sources.append(f"{public_origin}{share_paths}")
    media_sources.append(f"{public_origin}{NEWYEAR_PREVIEWS_PATH}")
    media_sources.append(f"{public_origin}{NAMEVIDEO_PREVIEWS_PATH}")
    if allow_self_media:
        # Dev only (see the module docstring): whatever origin actually served the page.
        media_sources.insert(0, "'self'")
    return "; ".join(
        (
            "default-src 'self'",
            f"script-src 'self' {TURNSTILE_ORIGIN} {TELEGRAM_SDK_ORIGIN}",
            "style-src 'self' 'nonce-{nonce}'",
            f"img-src 'self' data: {TELEGRAM_USERPIC_ORIGIN}",
            f"media-src {' '.join(media_sources)}",
            "connect-src 'self'",
            f"frame-src {TURNSTILE_ORIGIN} {TELEGRAM_OAUTH_ORIGIN}",
            "object-src 'none'",
            "base-uri 'none'",
            "form-action 'self'",
            f"frame-ancestors {' '.join(TELEGRAM_FRAME_ANCESTORS)}",
            "worker-src 'none'",
        )
    )


def build_security_policy(
    *, public_origin: str, share_origin: str, allow_self_media: bool = False
) -> SecurityPolicy:
    """The web API's :class:`SecurityPolicy`: the CSP above, ``no-referrer``, immutable assets,
    and an hour's cache for the site's public files (robots.txt, the sitemap, the icons:
    :data:`bayram.webapi.site.CACHEABLE_SITE_PATHS`).

    ``no-referrer`` matters more here than on admin: a signed ``/m/`` URL is a bearer link, and
    a Referer header would hand it to whatever the page links to.

    The prerendered pages' JSON-LD (``<script type="application/ld+json">``) needs nothing from
    this policy: a data block is never executed, so ``script-src`` does not govern it. The Mini
    App guard they load is a file under ``'self'`` (SEO_AND_LLM_SEO_RESEARCH §5.1 step 6), so
    ``script-src`` still has no nonce and no ``'unsafe-inline'``.
    """
    return SecurityPolicy(
        csp_template=build_csp_template(
            public_origin=public_origin,
            share_origin=share_origin,
            allow_self_media=allow_self_media,
        ),
        referrer_policy="no-referrer",
        immutable_path_prefix=IMMUTABLE_PATH_PREFIX,
        cacheable_paths=CACHEABLE_SITE_PATHS,
    )
