"""The assembled application: CSP and security headers, probes, the shell and the 404s.

WEB_AND_MINI_APP_BUILD_PLAN §2 ("CSP differs from admin"), §4.6.
"""

from __future__ import annotations

import re
from pathlib import Path

import httpx
import pytest
from redis.asyncio import Redis

from bayram.http.shell import CSP_NONCE_PLACEHOLDER
from bayram.webapi import app as webapi_app
from bayram.webapi.app import create_app
from bayram.webapi.container import WebApiContainer, build_webapi_container
from bayram.webapi.csp import (
    TELEGRAM_FRAME_ANCESTORS,
    TELEGRAM_SDK_ORIGIN,
    TURNSTILE_ORIGIN,
    build_csp_template,
)
from tests.test_webapi.conftest import make_prod_settings, make_rhmt, open_client


def _directives(response: httpx.Response) -> dict[str, list[str]]:
    policy = response.headers["content-security-policy"]
    parsed: dict[str, list[str]] = {}
    for directive in policy.split(";"):
        name, *values = directive.split()
        parsed[name] = values
    return parsed


# ---------------------------------------------------------------------------
# CSP and the constant headers
# ---------------------------------------------------------------------------
async def test_every_response_carries_the_web_csp_and_hardening_headers(
    client: httpx.AsyncClient,
) -> None:
    response = await client.get("/healthz")
    directives = _directives(response)

    assert directives["frame-ancestors"] == list(TELEGRAM_FRAME_ANCESTORS)
    assert "https://web.telegram.org" in directives["frame-ancestors"]
    assert "'none'" not in directives["frame-ancestors"]
    assert directives["script-src"][0] == "'self'"
    assert "'unsafe-inline'" not in directives["script-src"]
    assert directives["object-src"] == ["'none'"]
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-correlation-id"]


async def test_media_src_is_scoped_to_the_media_and_share_paths(tmp_path: Path) -> None:
    # Arrange — the production origins.
    settings = make_prod_settings(tmp_path)
    container = await build_webapi_container(settings)
    application = create_app(container=container, rhmt_settings=make_rhmt())

    # Act
    try:
        async for client in open_client(application):
            response = await client.get("/healthz")
    finally:
        await container.aclose()

    # Assert
    # The New Year galleries' previews (NEW_YEAR_CARDS_SPEC §5.8, NEW_YEAR_NAME_VIDEO_SPEC
    # §5.8) on the app origin, and
    # nothing broader: no 'self', no origin without a path.
    media_src = _directives(response)["media-src"]
    assert media_src == [
        "https://app.bayrambot.uz/m/",
        "https://bayrambot.uz/g/",
        "https://app.bayrambot.uz/g/",
        "https://app.bayrambot.uz/api/newyear/previews/",
        "https://app.bayrambot.uz/api/namevideo/previews/",
    ]
    assert "'self'" not in media_src
    assert all(source.endswith("/") and source.count("/") > 3 for source in media_src)


async def test_the_style_nonce_differs_per_response(client: httpx.AsyncClient) -> None:
    first = _directives(await client.get("/healthz"))["style-src"]
    second = _directives(await client.get("/healthz"))["style-src"]
    assert first != second
    assert first[1].startswith("'nonce-")


async def test_the_csp_lets_telegram_load_and_frame_the_mini_app(
    client: httpx.AsyncClient,
) -> None:
    # Arrange / Act — WEB_AND_MINI_APP_BUILD_PLAN §11: the Mini App SDK comes from Telegram.
    directives = _directives(await client.get("/healthz"))

    # Assert — exactly telegram.org's SDK origin joins script-src, nothing looser.
    assert directives["script-src"] == ["'self'", TURNSTILE_ORIGIN, TELEGRAM_SDK_ORIGIN]
    assert TELEGRAM_SDK_ORIGIN == "https://telegram.org"
    assert not any("*" in source for source in directives["script-src"])
    # Telegram Web's clients and t.me may frame it; no other ancestor, never a wildcard.
    assert set(directives["frame-ancestors"]) == {
        "https://web.telegram.org",
        "https://webk.telegram.org",
        "https://webz.telegram.org",
        "https://t.me",
    }
    # The SDK needs no frame, connection or style source of its own.
    assert directives["connect-src"] == ["'self'"]
    assert TELEGRAM_SDK_ORIGIN not in directives["frame-src"]


@pytest.mark.parametrize("allow_self_media", [False, True])
def test_media_src_names_self_only_for_dev(allow_self_media: bool) -> None:
    template = build_csp_template(
        public_origin="https://app.bayrambot.uz",
        share_origin="https://bayrambot.uz",
        allow_self_media=allow_self_media,
    )
    media = next(part.split()[1:] for part in template.split("; ") if part.startswith("media-src "))
    assert ("'self'" in media) is allow_self_media
    # The scoped paths stay either way.
    assert "https://app.bayrambot.uz/api/namevideo/previews/" in media


def test_the_csp_template_has_no_field_but_the_nonce() -> None:
    template = build_csp_template(
        public_origin="https://app.bayrambot.uz", share_origin="https://bayrambot.uz"
    )
    assert template.format(nonce="N").count("'nonce-N'") == 1


# ---------------------------------------------------------------------------
# Probes
# ---------------------------------------------------------------------------
async def test_healthz_is_a_bare_200(client: httpx.AsyncClient) -> None:
    response = await client.get("/healthz")
    assert response.status_code == 200
    assert response.content == b""


async def test_readyz_tells_an_unauthenticated_caller_a_constant_word(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def _explode(self: Redis[str], *args: object, **kwargs: object) -> bool:
        raise AssertionError("an unauthenticated readyz must ping nothing")

    monkeypatch.setattr(Redis, "ping", _explode)
    response = await client.get("/readyz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_readyz_with_the_probe_token_reports_the_database_and_redis(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def _pong(self: Redis[str], *args: object, **kwargs: object) -> bool:
        return True

    monkeypatch.setattr(Redis, "ping", _pong)
    response = await client.get("/readyz", headers={"X-Probe-Token": "a-monitor-token"})
    assert response.json() == {"status": "ok", "database": True, "redis": True}


async def test_readyz_is_degraded_rather_than_raising_when_redis_is_down(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def _refuse(self: Redis[str], *args: object, **kwargs: object) -> bool:
        raise ConnectionError("no redis here")

    monkeypatch.setattr(Redis, "ping", _refuse)
    response = await client.get("/readyz", headers={"X-Probe-Token": "a-monitor-token"})
    assert response.status_code == 200
    assert response.json() == {"status": "degraded", "database": True, "redis": False}


async def test_a_wrong_probe_token_gets_the_constant_word(client: httpx.AsyncClient) -> None:
    response = await client.get("/readyz", headers={"X-Probe-Token": "not-the-token"})
    assert response.json() == {"status": "ok"}


# ---------------------------------------------------------------------------
# The SPA shell and the JSON 404s
# ---------------------------------------------------------------------------
@pytest.fixture
def no_bundle(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    static = tmp_path / "static"
    monkeypatch.setattr(webapi_app, "STATIC_DIR", static)
    return static


async def test_dev_with_no_bundle_serves_the_placeholder_shell_with_the_nonce(
    no_bundle: Path, client: httpx.AsyncClient
) -> None:
    response = await client.get("/qoshiqlarim")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    nonce = _directives(response)["style-src"][1].removeprefix("'nonce-").removesuffix("'")
    assert CSP_NONCE_PLACEHOLDER not in response.text
    assert f'content="{nonce}"' in response.text
    assert response.headers["cache-control"] == "no-store"


async def test_prod_with_no_bundle_answers_404_not_the_placeholder(
    no_bundle: Path, tmp_path: Path
) -> None:
    container = await build_webapi_container(make_prod_settings(tmp_path))
    try:
        async for client in open_client(create_app(container=container, rhmt_settings=make_rhmt())):
            response = await client.get("/")
    finally:
        await container.aclose()
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


async def test_a_built_bundle_is_served_with_the_nonce_and_assets_are_immutable(
    no_bundle: Path, client: httpx.AsyncClient
) -> None:
    # Arrange — files written AFTER the app was built: the index is resolved per request.
    (no_bundle / "assets").mkdir(parents=True)
    (no_bundle / "index.html").write_text(
        f'<meta name="csp-nonce" content="{CSP_NONCE_PLACEHOLDER}"><p>built</p>', encoding="utf-8"
    )
    (no_bundle / "assets" / "index-abc123.js").write_text("void 0;", encoding="utf-8")

    # Act
    shell = await client.get("/qoshiqlarim")
    asset = await client.get("/assets/index-abc123.js")

    # Assert
    assert "built" in shell.text
    assert CSP_NONCE_PLACEHOLDER not in shell.text
    assert asset.status_code == 200
    assert asset.headers["cache-control"] == "public, max-age=31536000, immutable"


_REPO_ROOT = Path(__file__).resolve().parents[2]
_SPA_ROUTES = ["/", "/yangi?step=2", "/tolov", "/kirish", "/qoshiqlarim", "/o/abc123"]


def test_the_spa_source_shell_carries_the_nonce_placeholder() -> None:
    # The Vite build copies webapp/index.html; the server can only fill a nonce it can find.
    source = (_REPO_ROOT / "webapp" / "index.html").read_text(encoding="utf-8")
    assert f'<meta name="csp-nonce" content="{CSP_NONCE_PLACEHOLDER}"' in source


@pytest.mark.skipif(
    not (webapi_app.STATIC_DIR / "index.html").is_file(),
    reason="the SPA is not built (npm run build -w webapp)",
)
@pytest.mark.parametrize("route", _SPA_ROUTES)
async def test_the_built_spa_is_served_on_every_route_with_the_nonce_and_its_assets(
    client: httpx.AsyncClient, route: str
) -> None:
    """WEB_AND_MINI_APP_BUILD_PLAN §4.4 "M1 frontend": the real bundle, not a synthetic one."""
    # Act
    shell = await client.get(route)

    # Assert — the shell (or, at `/`, the prerendered page), with this response's nonce and no
    # inline script (script-src 'self'): every <script> is a file under /assets/, or the JSON-LD
    # data block, which is never executed.
    assert shell.status_code == 200
    assert shell.headers["content-type"].startswith("text/html")
    assert shell.headers["cache-control"] == "no-store"
    nonce = _directives(shell)["style-src"][1].removeprefix("'nonce-").removesuffix("'")
    assert CSP_NONCE_PLACEHOLDER not in shell.text
    assert f'<meta name="csp-nonce" content="{nonce}"' in shell.text
    assert re.search(r'<div id="root"( data-prerendered="")?>', shell.text)
    scripts = re.findall(r"<script\b[^>]*>", shell.text)
    assert scripts
    assert all(
        'src="/assets/' in tag or tag == '<script type="application/ld+json">' for tag in scripts
    )

    # Every script and stylesheet it names is served, immutable, from /assets/.
    referenced = re.findall(r'(?:src|href)="(/assets/[^"]+)"', shell.text)
    assert referenced
    for path in referenced:
        asset = await client.get(path)
        assert asset.status_code == 200, path
        assert asset.headers["cache-control"] == "public, max-age=31536000, immutable"


@pytest.mark.parametrize("path", ["/api", "/api/nothing", "/m/x", "/g/abc", "/g"])
async def test_api_media_and_share_paths_never_get_the_html_shell(
    no_bundle: Path, client: httpx.AsyncClient, path: str
) -> None:
    response = await client.get(path)
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/json")
    assert response.json()["error"]["code"] == "not_found"


async def test_a_wrong_method_is_a_json_405(client: httpx.AsyncClient) -> None:
    response = await client.post("/healthz")
    assert response.status_code == 405
    assert response.json()["error"]["code"] == "method_not_allowed"


async def test_no_schema_browser_is_published(client: httpx.AsyncClient) -> None:
    for path in ("/docs", "/redoc", "/openapi.json"):
        response = await client.get(path)
        assert "swagger" not in response.text.lower()
        assert "openapi" not in response.text.lower()


async def test_the_lifespan_publishes_the_container(
    container: WebApiContainer, tmp_path: Path
) -> None:
    application = create_app(container=container)
    async for _client in open_client(application):
        assert application.state.container is container


def test_constructing_the_module_app_reads_no_configuration() -> None:
    assert webapi_app.app is not None
