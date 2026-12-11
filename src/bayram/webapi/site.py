"""The public site: prerendered pages, real 404s, noindex app routes, robots, sitemap, icons.

SEO_AND_LLM_SEO_RESEARCH §5.1 step 3, §5.2, §5.5, §7.1, §7.2. The SPA catch-all
(:func:`bayram.webapi.app._spa_endpoint`) asks :func:`resolve` what a path is and answers:

* **a public page** (``/``, ``/ru/``, ``/en/``, ``/uz-cyrl/`` and every hub the registry adds) —
  its prerendered HTML, with the per-response nonce, ``Content-Language``, and validators
  (a weak ``ETag`` over the bytes before the nonce, ``Last-Modified`` from the file) answered
  with 304, so a crawler's conditional request is cheap (§5.2, §5.8);
* **the other slash form of a known path** (``/ru``, ``/yangi/``) — a 301 to the canonical one;
* **an app route** (``/yangi``, ``/tolov``, ``/kirish``, ``/qoshiqlarim``, ``/o/<ref>``,
  ``/qoshiq/<uuid>``) — the empty shell with ``X-Robots-Tag: noindex``. Not a robots.txt
  Disallow: a crawler must be allowed to fetch a page to see its noindex (§5.5);
* **a client-rendered page** (``/shartlar``, ``/maxfiylik``) — the shell, ``noindex`` until
  each is a prerendered page with its own title, description and canonical (§5.4): the shell's
  head is the generic one every app route shares, and the copy is still a draft;
* **anything else** — **404** with the prerendered not-found page (or the shell) and noindex.
  Until 2026-12 every unknown URL was a 200 copy of the home page: a soft 404 (§2.5).

Bare section numbers in this module are SEO_AND_LLM_SEO_RESEARCH's.

**Where the list of public pages comes from.** Not from this module: ``npm run build`` writes
``static/prerender/manifest.json`` from the web app's route registry (``webapp/src/seo/
registry.ts``), and :func:`load_manifest` reads it. A hub page added there is served here with no
Python change. A bundle without a manifest (built before the prerender existed, or the dev
placeholder) serves ``/`` as the plain shell, as before.

The app-route list below mirrors ``webapp/src/app/router.tsx`` ``matchRoute``;
``tests/test_webapi/test_site.py`` fails when a path is added there and not here.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from email.utils import formatdate, parsedate_to_datetime
from enum import StrEnum
from pathlib import Path
from typing import Final

__all__ = [
    "APP_ROUTE_PATHS",
    "CACHEABLE_SITE_PATHS",
    "LLMS_PATH",
    "MANIFEST_FILE",
    "NOINDEX",
    "ROBOTS_PATH",
    "ROOT_FILES",
    "SHELL_ROUTE_PATHS",
    "SITEMAP_PATH",
    "TRAINING_CRAWLERS",
    "PrerenderedPage",
    "Resolution",
    "RouteKind",
    "SiteManifest",
    "is_not_modified",
    "load_manifest",
    "resolve",
    "robots_txt",
    "validators_for",
]

ROBOTS_PATH: Final[str] = "/robots.txt"
SITEMAP_PATH: Final[str] = "/sitemap.xml"
LLMS_PATH: Final[str] = "/llms.txt"

#: Files Vite copies from ``webapp/public`` to the bundle's root, served at the site root:
#: browsers and crawlers ask for these names without reading any ``<link>``.
ROOT_FILES: Final[Mapping[str, tuple[str, str]]] = {
    "/favicon.ico": ("favicon.ico", "image/x-icon"),
    "/apple-touch-icon.png": ("apple-touch-icon.png", "image/png"),
    "/site.webmanifest": ("site.webmanifest", "application/manifest+json"),
}

#: The site files a shared cache may keep for a while (``bayram.webapi.csp``): no customer data,
#: and none of them carries the per-response nonce. Everything else stays ``no-store``.
CACHEABLE_SITE_PATHS: Final[tuple[str, ...]] = (ROBOTS_PATH, SITEMAP_PATH, LLMS_PATH, *ROOT_FILES)

#: Where the build writes the manifest, relative to the static directory.
MANIFEST_FILE: Final[str] = "prerender/manifest.json"

#: The header value for every page that must stay out of an index (SEO_AND_LLM_SEO_RESEARCH §5.2).
NOINDEX: Final[str] = "noindex"

#: ``webapp/src/app/router.tsx`` ``PATHS``: the app's own screens, never indexed.
#: ``/tabriknomalar`` (New Year cards), ``/yangi-yil-tabriklari`` (name videos) and its retired
#: ``/ismli-video`` are app screens too; ``/yangi-yil`` is NOT: it is the prerendered SEO song page.
APP_ROUTE_PATHS: Final[tuple[str, ...]] = (
    "/yangi",
    "/tolov",
    "/kirish",
    "/qoshiqlarim",
    "/tabriknomalar",
    "/yangi-yil-tabriklari",
    "/ismli-video",
)
#: ``/o/<ref>`` (the payment return) and ``/qoshiq/<uuid>`` (the player), as ``matchRoute``
#: reads them.
_APP_ROUTE_PATTERNS: Final[tuple[re.Pattern[str], ...]] = (
    re.compile(r"\A/o/[A-Za-z0-9_-]{1,62}\Z"),
    re.compile(r"\A/qoshiq/[0-9a-fA-F-]{36}\Z"),
)
#: Client-rendered: the Terms and the Privacy policy (draft copy, one URL each, in the reader's
#: stored language). Served ``noindex`` and kept out of the sitemap until they are prerendered
#: pages with a head of their own (§5.4); unlike an app route they are real content.
SHELL_ROUTE_PATHS: Final[tuple[str, ...]] = ("/shartlar", "/maxfiylik")

#: Without a manifest, the root is still the home page (the shell), exactly as before.
_FALLBACK_HOME: Final[str] = "/"


@dataclass(frozen=True, slots=True)
class PrerenderedPage:
    path: str
    file: str
    hreflang: str
    lastmod: str


@dataclass(frozen=True, slots=True)
class SiteManifest:
    """``static/prerender/manifest.json``: the build's account of what it prerendered."""

    origin: str
    pages: Mapping[str, PrerenderedPage]
    not_found: str | None
    sitemap: str | None
    llms: str | None


class RouteKind(StrEnum):
    PUBLIC = "public"
    APP = "app"
    SHELL = "shell"
    NOT_FOUND = "not_found"


@dataclass(frozen=True, slots=True)
class Resolution:
    kind: RouteKind
    #: Set when the request's path is the other slash form of a known one: 301 here.
    redirect_to: str | None = None
    #: The prerendered page, for :attr:`RouteKind.PUBLIC` with a manifest.
    page: PrerenderedPage | None = None


_SAFE_RELATIVE: Final[re.Pattern[str]] = re.compile(r"\A[A-Za-z0-9_./-]+\Z")
_manifest_cache: dict[Path, tuple[int, SiteManifest | None]] = {}


def _relative_file(value: object) -> str | None:
    """A path inside the static directory, or ``None``: the manifest is build output, but a
    file name with ``..`` in it must not become a read outside the bundle."""
    if not isinstance(value, str) or _SAFE_RELATIVE.fullmatch(value) is None:
        return None
    if value.startswith("/") or ".." in value.split("/"):
        return None
    return value


def _parse_manifest(raw: str) -> SiteManifest | None:
    try:
        data = json.loads(raw)
    except ValueError:
        return None
    if not isinstance(data, dict) or data.get("version") != 1:
        return None
    pages: dict[str, PrerenderedPage] = {}
    for item in data.get("pages") or []:
        if not isinstance(item, dict):
            continue
        path, file = item.get("path"), _relative_file(item.get("file"))
        if not isinstance(path, str) or not path.startswith("/") or file is None:
            continue
        pages[path] = PrerenderedPage(
            path=path,
            file=file,
            hreflang=str(item.get("hreflang") or ""),
            lastmod=str(item.get("lastmod") or ""),
        )
    origin = data.get("origin")
    return SiteManifest(
        origin=origin if isinstance(origin, str) else "",
        pages=pages,
        not_found=_relative_file(data.get("notFound")),
        sitemap=_relative_file(data.get("sitemap")),
        llms=_relative_file(data.get("llms")),
    )


def load_manifest(static_dir: Path) -> SiteManifest | None:
    """The bundle's manifest, re-read only when the file changes; ``None`` without one."""
    path = static_dir / MANIFEST_FILE
    try:
        stamp = path.stat().st_mtime_ns
    except OSError:
        _manifest_cache.pop(path, None)
        return None
    cached = _manifest_cache.get(path)
    if cached is not None and cached[0] == stamp:
        return cached[1]
    try:
        manifest = _parse_manifest(path.read_text(encoding="utf-8"))
    except OSError:
        manifest = None
    _manifest_cache[path] = (stamp, manifest)
    return manifest


def _slashless(path: str) -> str:
    return path.rstrip("/") or "/"


def resolve(path: str, manifest: SiteManifest | None) -> Resolution:
    """What ``path`` is (module docstring). Redirect targets are only ever known paths, so a
    crafted ``//host`` cannot turn into an open redirect."""
    bare = _slashless(path)
    if manifest is not None:
        for canonical, page in manifest.pages.items():
            if _slashless(canonical) == bare:
                if path == canonical:
                    return Resolution(RouteKind.PUBLIC, page=page)
                return Resolution(RouteKind.PUBLIC, redirect_to=canonical, page=page)
    elif bare == _FALLBACK_HOME:
        return Resolution(RouteKind.PUBLIC, redirect_to=None if path == "/" else "/")
    if bare in APP_ROUTE_PATHS or any(p.fullmatch(bare) for p in _APP_ROUTE_PATTERNS):
        return Resolution(RouteKind.APP, redirect_to=None if path == bare else bare)
    if bare in SHELL_ROUTE_PATHS:
        return Resolution(RouteKind.SHELL, redirect_to=None if path == bare else bare)
    return Resolution(RouteKind.NOT_FOUND)


#: The robots tokens of crawlers that fetch for TRAINING only (no search index to keep a page
#: out of). They get their own robots.txt group, which repeats the ``*`` rules and adds
#: ``Disallow: /g/``: a share page's ``noindex`` keeps it out of a search index, but no crawler
#: says it governs training use, and ``/g/`` is a customer's song, private by design (§6.4).
TRAINING_CRAWLERS: Final[tuple[str, ...]] = (
    "GPTBot",
    "ClaudeBot",
    "CCBot",
    "Google-Extended",
    "Applebot-Extended",
    "meta-externalagent",
    "Bytespider",
)

_SHARED_RULES: Final[str] = "Disallow: /api/\nDisallow: /m/\nDisallow: /o/\n"


def robots_txt(origin: str) -> str:
    """robots.txt (SEO_AND_LLM_SEO_RESEARCH §5.5, §7.1): the site is open to every crawler —
    search and AI alike, training crawlers included (owner decision, 2026-12) — plus a
    ``Sitemap:`` line.

    ``/api/``, ``/m/`` (signed media) and ``/o/`` (payment returns) are disallowed: nothing to
    index and nothing to spend crawl budget on. For ``*`` the other app routes and ``/g/`` are
    NOT disallowed, on purpose: they answer ``X-Robots-Tag: noindex``, and a disallowed URL's
    noindex is never seen, so it can still be listed from links (§5.2).

    The :data:`TRAINING_CRAWLERS` group is the one exception: it also disallows ``/g/``, because
    noindex does not stop training use of a customer's song, name and lyrics. A bot with its own
    group stops reading ``*``, so that group repeats every ``*`` rule — keep the two in step.
    """
    training = "".join(f"User-agent: {token}\n" for token in TRAINING_CRAWLERS)
    return (
        "# Every crawler is welcome here, search and AI alike.\n"
        "User-agent: *\n"
        f"{_SHARED_RULES}"
        "Allow: /\n"
        "\n"
        "# Training crawlers too, except the private /g/ share pages (noindex does not cover\n"
        "# training use).\n"
        f"{training}"
        f"{_SHARED_RULES}"
        "Disallow: /g/\n"
        "Allow: /\n"
        "\n"
        f"Sitemap: {origin}{SITEMAP_PATH}\n"
    )


def validators_for(raw: bytes, mtime: float) -> tuple[str, str]:
    """``(ETag, Last-Modified)`` for a prerendered page. The tag is WEAK because the served bytes
    differ per response (the nonce); it is computed over the file, which does not."""
    digest = hashlib.sha256(raw).hexdigest()[:20]
    return f'W/"{digest}"', formatdate(int(mtime), usegmt=True)


def is_not_modified(headers: Mapping[str, str], etag: str, mtime: float) -> bool:
    """RFC 9110 §13.1: ``If-None-Match`` (weak comparison) wins over ``If-Modified-Since``."""
    if_none_match = headers.get("if-none-match")
    if if_none_match is not None:
        wanted = etag.removeprefix("W/")
        tags = [tag.strip().removeprefix("W/") for tag in if_none_match.split(",")]
        return "*" in tags or wanted in tags
    if_modified_since = headers.get("if-modified-since")
    if if_modified_since is None:
        return False
    try:
        since = parsedate_to_datetime(if_modified_since)
    except (TypeError, ValueError):
        return False
    if since.tzinfo is None:
        return False
    return int(mtime) <= since.timestamp()
