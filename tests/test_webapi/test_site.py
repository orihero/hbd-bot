"""The public site the web API serves: prerendered pages, status codes, headers, robots, sitemap.

SEO_AND_LLM_SEO_RESEARCH §5.1 step 3, §5.2, §5.5, §7.1, §7.2 — :mod:`bayram.webapi.site`
behind the SPA catch-all. Most tests build a small bundle in ``tmp_path`` (the manifest and
the files ``npm run build`` writes); the last group runs against the real build when present.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Final
from urllib.robotparser import RobotFileParser

import httpx
import pytest

from bayram.config import Settings
from bayram.http.security_headers import (
    CACHEABLE_CACHE_CONTROL,
    IMMUTABLE_CACHE_CONTROL,
    NO_STORE,
    SecurityPolicy,
    cache_control_for,
)
from bayram.http.shell import CSP_NONCE_PLACEHOLDER
from bayram.webapi import app as webapi_app
from bayram.webapi.site import (
    APP_ROUTE_PATHS,
    CACHEABLE_SITE_PATHS,
    SHELL_ROUTE_PATHS,
    TRAINING_CRAWLERS,
    RouteKind,
    is_not_modified,
    load_manifest,
    resolve,
    robots_txt,
    validators_for,
)

_REPO_ROOT: Final[Path] = Path(__file__).resolve().parents[2]
_ORDER_ID: Final[str] = "6a1e2c9d-3b4f-4a8e-8c7d-1f2e3d4c5b6a"
_NONCE_META: Final[str] = f'<meta name="csp-nonce" content="{CSP_NONCE_PLACEHOLDER}">'

_MANIFEST: Final[dict[str, object]] = {
    "version": 1,
    "origin": "https://bayrambot.uz",
    "pages": [
        {"path": "/", "file": "prerender/index.html", "hreflang": "uz", "lastmod": "2026-12-07"},
        {
            "path": "/ru/",
            "file": "prerender/ru/index.html",
            "hreflang": "ru",
            "lastmod": "2026-12-07",
        },
    ],
    "notFound": "prerender/404.html",
    "sitemap": "prerender/sitemap.xml",
    "llms": "prerender/llms.txt",
}


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture
def static(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """A built bundle with no prerender: the shell, an asset, and the root icon."""
    root = tmp_path / "static"
    monkeypatch.setattr(webapi_app, "STATIC_DIR", root)
    _write(root / "index.html", f'<html>{_NONCE_META}<div id="root"></div>shell</html>')
    _write(root / "assets" / "index-abc.js", "void 0;")
    (root / "favicon.ico").write_bytes(b"\x00\x00\x01\x00")
    return root


@pytest.fixture
def prerendered(static: Path) -> Path:
    """The same bundle after ``npm run build`` wrote the prerender."""
    _write(static / "prerender" / "manifest.json", json.dumps(_MANIFEST))
    _write(
        static / "prerender" / "index.html",
        f'<html lang="uz">{_NONCE_META}<h1>Ismli qoʻshiq</h1></html>',
    )
    _write(
        static / "prerender" / "ru" / "index.html",
        f'<html lang="ru">{_NONCE_META}<h1>Песня</h1></html>',
    )
    _write(
        static / "prerender" / "404.html", f"<html>{_NONCE_META}<h1>Bu sahifa topilmadi</h1></html>"
    )
    _write(static / "prerender" / "sitemap.xml", '<?xml version="1.0"?><urlset></urlset>\n')
    _write(static / "prerender" / "llms.txt", "# Bayram\n")
    return static


def _nonce(response: httpx.Response) -> str:
    policy = response.headers["content-security-policy"]
    style = next(part for part in policy.split(";") if part.strip().startswith("style-src"))
    return style.split("'nonce-")[1].split("'")[0]


# ---------------------------------------------------------------------------
# Public pages
# ---------------------------------------------------------------------------
async def test_a_public_page_is_its_prerendered_html_with_the_nonce_and_its_language(
    prerendered: Path, client: httpx.AsyncClient
) -> None:
    # Act
    response = await client.get("/ru/")

    # Assert
    assert response.status_code == 200
    assert "<h1>Песня</h1>" in response.text
    assert CSP_NONCE_PLACEHOLDER not in response.text
    assert f'content="{_nonce(response)}"' in response.text
    assert response.headers["content-language"] == "ru"
    assert response.headers["cache-control"] == "no-store"
    assert "x-robots-tag" not in response.headers
    assert response.headers["etag"].startswith('W/"')
    assert response.headers["last-modified"].endswith(" GMT")


async def test_the_home_page_is_prerendered_and_indexable(
    prerendered: Path, client: httpx.AsyncClient
) -> None:
    response = await client.get("/")
    assert response.status_code == 200
    assert "<h1>Ismli qoʻshiq</h1>" in response.text
    assert response.headers["content-language"] == "uz"
    assert "x-robots-tag" not in response.headers


async def test_a_public_page_keeps_its_query_string_with_no_redirect(
    prerendered: Path, client: httpx.AsyncClient
) -> None:
    # Telegram opens the Mini App at `/?tgWebAppStartParam=…`; that must stay `/`.
    response = await client.get("/?tgWebAppStartParam=new_birthday")
    assert response.status_code == 200
    assert "<h1>Ismli qoʻshiq</h1>" in response.text


async def test_a_conditional_request_for_an_unchanged_page_is_a_304(
    prerendered: Path, client: httpx.AsyncClient
) -> None:
    # Arrange
    first = await client.get("/")

    # Act
    by_tag = await client.get("/", headers={"If-None-Match": first.headers["etag"]})
    by_date = await client.get("/", headers={"If-Modified-Since": first.headers["last-modified"]})
    changed = await client.get("/", headers={"If-None-Match": 'W/"something-else"'})

    # Assert
    assert by_tag.status_code == 304
    assert by_tag.content == b""
    assert by_tag.headers["etag"] == first.headers["etag"]
    assert by_date.status_code == 304
    assert changed.status_code == 200


# ---------------------------------------------------------------------------
# Redirects to the canonical slash form
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("path", "location"),
    [
        ("/ru", "/ru/"),
        ("/ru?utm_source=ig", "/ru/?utm_source=ig"),
        ("/ru//", "/ru/"),
        ("/yangi/", "/yangi"),
        ("/qoshiqlarim/?a=b", "/qoshiqlarim?a=b"),
        ("/shartlar/", "/shartlar"),
        (f"/qoshiq/{_ORDER_ID}/", f"/qoshiq/{_ORDER_ID}"),
    ],
)
async def test_the_other_slash_form_is_a_301_to_the_canonical_one(
    prerendered: Path, client: httpx.AsyncClient, path: str, location: str
) -> None:
    response = await client.get(path)
    assert response.status_code == 301
    assert response.headers["location"] == location


async def test_a_protocol_relative_path_is_a_404_never_a_redirect(
    prerendered: Path, client: httpx.AsyncClient
) -> None:
    # Absolute, so the client does not read `//evil.example` as a host of its own.
    response = await client.get("http://webapi//evil.example/")
    assert response.request.url.path == "//evil.example/"
    assert response.status_code == 404
    assert "location" not in response.headers


# ---------------------------------------------------------------------------
# App routes, client-rendered pages, 404s
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "path",
    [
        "/yangi",
        "/yangi?step=2",
        "/tolov",
        "/kirish",
        "/qoshiqlarim",
        "/o/abc_123",
        f"/qoshiq/{_ORDER_ID}",
    ],
)
async def test_an_app_route_is_the_shell_with_noindex(
    prerendered: Path, client: httpx.AsyncClient, path: str
) -> None:
    response = await client.get(path)
    assert response.status_code == 200
    assert "shell" in response.text
    assert response.headers["x-robots-tag"] == "noindex"
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("path", SHELL_ROUTE_PATHS)
async def test_the_legal_pages_are_the_shell_and_noindex_until_prerendered(
    prerendered: Path, client: httpx.AsyncClient, path: str
) -> None:
    # The shell's head is every app route's (one title, no description, no canonical), so the
    # two must not be indexed as thin duplicates (SEO_AND_LLM_SEO_RESEARCH §5.4).
    response = await client.get(path)
    assert response.status_code == 200
    assert "shell" in response.text
    assert response.headers["x-robots-tag"] == "noindex"


@pytest.mark.parametrize(
    "path",
    ["/this-page-does-not-exist-xyz", "/tugilgan-kun", "/qoshiq/not-an-id", "/index.html", "/RU/"],
)
async def test_an_unknown_path_is_a_real_404_with_the_not_found_page(
    prerendered: Path, client: httpx.AsyncClient, path: str
) -> None:
    # Before 2026-12 these were 200 copies of the home page: soft 404s (§2.5).
    response = await client.get(path)
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("text/html")
    assert "Bu sahifa topilmadi" in response.text
    assert CSP_NONCE_PLACEHOLDER not in response.text
    assert response.headers["x-robots-tag"] == "noindex"


async def test_without_a_prerender_the_root_is_the_shell_and_unknown_paths_still_404(
    static: Path, client: httpx.AsyncClient
) -> None:
    home = await client.get("/")
    unknown = await client.get("/nope")
    assert home.status_code == 200
    assert "shell" in home.text
    assert "x-robots-tag" not in home.headers
    assert unknown.status_code == 404
    assert "shell" in unknown.text
    assert unknown.headers["x-robots-tag"] == "noindex"


async def test_the_api_and_media_prefixes_still_answer_json_404s(
    prerendered: Path, client: httpx.AsyncClient
) -> None:
    for path in ("/api/nope", "/m/x", "/g/abc"):
        response = await client.get(path)
        assert response.status_code == 404
        assert response.headers["content-type"].startswith("application/json")


# ---------------------------------------------------------------------------
# robots.txt, sitemap.xml, llms.txt, icons
# ---------------------------------------------------------------------------
async def test_robots_txt_lets_every_crawler_in_and_names_the_sitemap(
    prerendered: Path, client: httpx.AsyncClient
) -> None:
    # Act
    response = await client.get("/robots.txt")

    # Assert
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    assert response.headers["cache-control"] == CACHEABLE_CACHE_CONTROL.decode()
    lines = response.text.splitlines()
    # `*` is the open group; the only other group is the training crawlers' (§5.5, §7.1).
    groups = response.text.split("\n\n")
    everyone = next(group for group in groups if "User-agent: *" in group)
    assert sorted(line for line in everyone.splitlines() if line.startswith("Disallow:")) == [
        "Disallow: /api/",
        "Disallow: /m/",
        "Disallow: /o/",
    ]
    # App routes and /g/ are noindex instead, which a disallowed URL could never show.
    assert "Disallow: /\n" not in response.text
    assert "Disallow: /g/" not in everyone
    assert "Sitemap: https://bayrambot.uz/sitemap.xml" in lines


async def test_robots_txt_falls_back_to_the_configured_origin_without_a_manifest(
    static: Path, client: httpx.AsyncClient
) -> None:
    response = await client.get("/robots.txt")
    assert "Sitemap: http://127.0.0.1:8092/sitemap.xml" in response.text.splitlines()


async def test_the_sitemap_and_llms_txt_are_served_from_the_prerender(
    prerendered: Path, client: httpx.AsyncClient
) -> None:
    sitemap = await client.get("/sitemap.xml")
    llms = await client.get("/llms.txt")
    assert sitemap.status_code == 200
    assert sitemap.headers["content-type"] == "application/xml; charset=utf-8"
    assert "<urlset>" in sitemap.text
    assert sitemap.headers["cache-control"] == CACHEABLE_CACHE_CONTROL.decode()
    assert llms.status_code == 200
    assert llms.headers["content-type"] == "text/plain; charset=utf-8"
    assert llms.text == "# Bayram\n"


async def test_without_a_prerender_the_sitemap_and_llms_txt_are_404_not_the_shell(
    static: Path, client: httpx.AsyncClient
) -> None:
    for path in ("/sitemap.xml", "/llms.txt", "/apple-touch-icon.png"):
        response = await client.get(path)
        assert response.status_code == 404
        assert "shell" not in response.text


async def test_the_favicon_is_a_real_icon_not_the_shell(
    static: Path, client: httpx.AsyncClient
) -> None:
    response = await client.get("/favicon.ico")
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/x-icon"
    assert response.content == b"\x00\x00\x01\x00"
    assert response.headers["cache-control"] == CACHEABLE_CACHE_CONTROL.decode()


# ---------------------------------------------------------------------------
# The module's pure parts
# ---------------------------------------------------------------------------
def test_resolve_names_every_kind_of_path(prerendered: Path) -> None:
    manifest = load_manifest(prerendered)
    assert manifest is not None
    assert resolve("/", manifest).kind is RouteKind.PUBLIC
    assert resolve("/ru", manifest).redirect_to == "/ru/"
    assert resolve("/yangi", manifest).kind is RouteKind.APP
    assert resolve("/o/abc", manifest).kind is RouteKind.APP
    assert resolve("/o/a/b", manifest).kind is RouteKind.NOT_FOUND
    assert resolve("/shartlar", manifest).kind is RouteKind.SHELL
    assert resolve("/en/", manifest).kind is RouteKind.NOT_FOUND  # not in this manifest


def test_a_manifest_cannot_point_outside_the_bundle(static: Path) -> None:
    hostile = {**_MANIFEST, "pages": [{"path": "/", "file": "../../etc/passwd", "hreflang": "uz"}]}
    _write(static / "prerender" / "manifest.json", json.dumps(hostile))
    manifest = load_manifest(static)
    assert manifest is not None
    assert manifest.pages == {}


def test_a_broken_manifest_is_no_manifest(static: Path) -> None:
    _write(static / "prerender" / "manifest.json", "{not json")
    assert load_manifest(static) is None


def test_conditional_request_rules() -> None:
    etag, last_modified = validators_for(b"<html></html>", 1_765_000_000.7)
    assert is_not_modified({"if-none-match": etag}, etag, 1_765_000_000.7)
    assert is_not_modified({"if-none-match": etag.removeprefix("W/")}, etag, 0)
    assert is_not_modified({"if-none-match": '"x", ' + etag}, etag, 0)
    assert is_not_modified({"if-none-match": "*"}, etag, 0)
    assert not is_not_modified(
        {"if-none-match": 'W/"other"', "if-modified-since": last_modified}, etag, 0
    )
    assert is_not_modified({"if-modified-since": last_modified}, etag, 1_765_000_000.7)
    assert not is_not_modified({"if-modified-since": last_modified}, etag, 1_765_000_100.0)
    assert not is_not_modified({"if-modified-since": "yesterday"}, etag, 0)


def test_robots_txt_keeps_training_crawlers_off_share_pages_only() -> None:
    # Arrange
    parser = RobotFileParser()
    parser.parse(robots_txt("https://bayrambot.uz").splitlines())
    site = "https://bayrambot.uz"

    # Assert: everyone, search and AI, may read the site and see /g/'s noindex.
    for agent in ("*", "Googlebot", "YandexBot", "OAI-SearchBot", "PerplexityBot"):
        assert parser.can_fetch(agent, f"{site}/"), agent
        assert parser.can_fetch(agent, f"{site}/g/AbCdEf123456"), agent
        assert not parser.can_fetch(agent, f"{site}/api/catalog"), agent
    # Training crawlers read the site too, but not a customer's shared song (§6.4) …
    for agent in TRAINING_CRAWLERS:
        assert parser.can_fetch(agent, f"{site}/"), agent
        assert parser.can_fetch(agent, f"{site}/ru/pesnya-na-den-rozhdeniya"), agent
        assert not parser.can_fetch(agent, f"{site}/g/AbCdEf123456"), agent
        assert not parser.can_fetch(agent, f"{site}/g/AbCdEf123456/audio"), agent
        # … and, having their own group, still get every `*` rule.
        for path in ("/api/catalog", "/m/token", "/o/ref"):
            assert not parser.can_fetch(agent, f"{site}{path}"), (agent, path)
    assert parser.can_fetch("GPTBot/1.2", f"{site}/en/")
    assert not parser.can_fetch("GPTBot/1.2", f"{site}/g/AbCdEf123456")


def test_the_site_files_are_cacheable_and_nothing_else_is() -> None:
    for path in CACHEABLE_SITE_PATHS:
        assert (
            cache_control_for({"path": path}, "/assets/", CACHEABLE_SITE_PATHS)
            == CACHEABLE_CACHE_CONTROL
        )
    for path in ("/", "/ru/", "/yangi", "/robots.txt/x", "/sitemap.xml.bak"):
        assert cache_control_for({"path": path}, "/assets/", CACHEABLE_SITE_PATHS) == NO_STORE
    assert cache_control_for({"path": "/assets/boot/tg-launch-v1.js"}) == IMMUTABLE_CACHE_CONTROL


def test_a_cacheable_path_must_be_one_exact_file() -> None:
    with pytest.raises(ValueError, match="exact file path"):
        SecurityPolicy(csp_template="style-src 'nonce-{nonce}'", cacheable_paths=("/public/",))


# ---------------------------------------------------------------------------
# Agreement with the web app (the other half of the contract lives in TypeScript)
# ---------------------------------------------------------------------------
def test_the_app_route_list_mirrors_the_web_router() -> None:
    router = (_REPO_ROOT / "webapp" / "src" / "app" / "router.tsx").read_text(encoding="utf-8")
    paths_block = router[router.index("export const PATHS") : router.index("} as const;")]
    declared = set(re.findall(r':\s*"(/[a-z]*)"', paths_block))
    assert declared == {"/", *APP_ROUTE_PATHS, *SHELL_ROUTE_PATHS}
    assert "/^\\/o\\/([A-Za-z0-9_-]{1,62})$/" in router
    assert "/^\\/qoshiq\\/([0-9a-fA-F-]{36})$/" in router


def test_the_baked_price_is_the_configured_default() -> None:
    # The prerendered pages carry it before the catalog answers (webapp/src/seo/price.ts).
    source = (_REPO_ROOT / "webapp" / "src" / "seo" / "price.ts").read_text(encoding="utf-8")
    baked = re.search(r"BAKED_PRICE_MINOR = ([\d_]+);", source)
    assert baked is not None
    assert (
        int(baked.group(1).replace("_", ""))
        == Settings.model_fields["single_song_price_minor"].default
    )


# ---------------------------------------------------------------------------
# The real build, when present (npm run build -w webapp)
# ---------------------------------------------------------------------------
_BUILT: Final[bool] = (webapi_app.STATIC_DIR / "prerender" / "manifest.json").is_file()


@pytest.mark.skipif(not _BUILT, reason="the SPA is not built (npm run build -w webapp)")
async def test_the_built_site_serves_real_html_to_a_crawler_that_runs_no_javascript(
    client: httpx.AsyncClient,
) -> None:
    # Act
    home = await client.get("/", headers={"User-Agent": "GPTBot/1.2"})
    russian = await client.get("/ru/")
    bare = await client.get("/ru")
    missing = await client.get("/nope")
    sitemap = await client.get("/sitemap.xml")
    hub = await client.get("/yangi-yil", headers={"User-Agent": "GPTBot/1.2"})
    russian_hub = await client.get("/ru/pesnya-na-novyj-god/")
    guard = await client.get("/assets/boot/tg-launch-v1.js")
    card = await client.get("/assets/og/site-card-v1.jpg")

    # Assert
    assert home.status_code == 200
    assert re.search(r"<h1[^>]*>Yaqiningiz ismi kuylangan qoʻshiq", home.text)
    assert '<link rel="canonical" href="https://bayrambot.uz/" />' in home.text
    assert 'hreflang="x-default"' in home.text
    assert '<html lang="ru">' in russian.text
    assert bare.status_code == 301
    assert missing.status_code == 404
    assert "Bu sahifa topilmadi" in missing.text
    assert "https://bayrambot.uz/uz-cyrl/" in sitemap.text
    # An occasion hub (SEO_AND_LLM_SEO_RESEARCH §6.1) is a public page, not the `/yangi`
    # app route its path begins with: prerendered, indexable, in the sitemap.
    assert hub.status_code == 200
    assert "x-robots-tag" not in hub.headers
    assert re.search(r"<h1[^>]*>Yangi yil tabrik qoʻshigʻi", hub.text)
    assert '"@type":"FAQPage"' in hub.text
    assert "https://bayrambot.uz/yangi-yil" in sitemap.text
    assert russian_hub.status_code == 301
    assert russian_hub.headers["location"] == "/ru/pesnya-na-novyj-god"
    assert guard.status_code == 200
    assert guard.headers["cache-control"] == IMMUTABLE_CACHE_CONTROL.decode()
    assert card.status_code == 200
    assert card.headers["content-type"] == "image/jpeg"
