"""The web API's ASGI application: probes, signed media and the SPA shell (M0).

WEB_AND_MINI_APP_BUILD_PLAN §2, §4.5, §4.6. ``uvicorn bayram.webapi.app:app`` on
``127.0.0.1:8092`` (``deploy/systemd/bayram-webapi.service``). M0 serves:

* ``/healthz``, ``/readyz`` — :mod:`bayram.webapi.routers.health`;
* M1: ``/api/auth/*``, ``/api/catalog``, ``/api/drafts/*`` and ``/api/drafts/{id}/lyrics`` —
  :mod:`bayram.webapi.routers.auth`, ``.catalog``, ``.drafts`` and ``.lyrics``;
* M1: ``POST /api/checkout`` (Rahmat only), ``GET /api/payments/{ref}`` (the return page's
  poll), ``GET /api/orders[/{id}[/events]]`` (the library and its SSE progress) —
  :mod:`bayram.webapi.routers.checkout`, ``.payments`` and ``.orders``;
* M1: ``/api/orders/{id}/share`` (the owner's switch) and the public ``/g/{code}`` page with
  its ``/audio`` and ``/lyrics`` — :mod:`bayram.webapi.routers.share`, filling
  ``static/share.html`` (or, outside production with no bundle, ``placeholder/share.html``);
* New Year 2027 cards (NEW_YEAR_CARDS_SPEC §5): ``GET /api/newyear/cards`` (the gallery),
  ``GET|HEAD /api/newyear/previews/{file}`` (static previews, immutable), ``POST
  /api/newyear/renders``, ``GET /api/newyear/renders/{id}`` and ``POST
  /api/newyear/renders/{id}/send`` — :mod:`bayram.webapi.routers.newyear`;
* New Year name videos (NEW_YEAR_NAME_VIDEO_SPEC §5): ``GET /api/namevideo/templates`` (the
  gallery, the host's offer), ``GET|HEAD /api/namevideo/previews/{file}`` (previews from the
  asset root, immutable), ``POST /api/namevideo/renders`` (JSON with an optional base64 photo,
  capped at 9 000 000 bytes), ``GET /api/namevideo/renders/{id}`` and ``POST
  /api/namevideo/renders/{id}/send`` — :mod:`bayram.webapi.routers.namevideo`;
* ``/m/{exp}/{sig}/{key}`` — :mod:`bayram.webapi.routers.media` (order assets and, under
  ``cards/``, personalised New Year cards, and under ``namevideos/``, name videos);
* ``/assets/*`` and the shell everywhere else — the built SPA from ``static/`` (gitignored,
  built by the release), with the per-response style nonce. With no bundle built, a
  **non-production** process serves ``placeholder/index.html``; production answers 404.
* the public site — prerendered pages, ``/robots.txt``, ``/sitemap.xml``, ``/llms.txt``, the
  root icons, noindex app routes, 301s to the canonical slash form and real 404s
  (SEO_AND_LLM_SEO_RESEARCH §5.1–§5.5) — :mod:`bayram.webapi.site`, through the same catch-all.

``/api/*``, ``/m/*`` and ``/g/*`` that match no route are JSON 404s, never the HTML shell.

**The middleware stack** is admin's, outermost first: correlation id → security headers →
request log → the in-stack catch-all → Starlette's exception middleware → router. The security
headers come from :func:`bayram.webapi.csp.build_security_policy`, whose CSP depends on the
configured origins — which are only known once the lifespan has read the settings — so the
middleware reads the policy off ``app.state`` per request (:class:`_StatePolicyHeaders`) and
falls back to the dev-origin policy before the lifespan has run.

**The lifespan refuses before it builds**: every check in :mod:`bayram.webapi.boot` runs before
a pool is opened, then the render-gate check runs on the built container.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from pathlib import Path
from typing import Final

from fastapi import FastAPI
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import (
    FileResponse,
    HTMLResponse,
    PlainTextResponse,
    RedirectResponse,
    Response,
)
from starlette.types import ASGIApp, Receive, Scope, Send

from bayram.free_song_guard import refuse_a_free_render_gate
from bayram.http.correlation import CorrelationIdMiddleware
from bayram.http.request_log import RequestLogMiddleware
from bayram.http.security_headers import SecurityHeadersMiddleware, SecurityPolicy
from bayram.http.shell import render_shell
from bayram.http.spa import mount_spa, response_nonce
from bayram.http.unhandled import UnhandledErrorMiddleware
from bayram.logging import configure_logging, get_logger
from bayram.media_urls import MEDIA_PATH_PREFIX
from bayram.rhmt.settings import RhmtSettings
from bayram.webapi.boot import (
    refuse_a_disabled_webapi,
    refuse_a_free_web_rail,
    refuse_an_unsafe_rahmat,
    refuse_foreign_credentials,
    refuse_insecure_origins,
    refuse_missing_web_secrets,
)
from bayram.webapi.container import WebApiContainer, build_webapi_container
from bayram.webapi.csp import build_security_policy
from bayram.webapi.errors import handle_unexpected, install_error_handlers
from bayram.webapi.routers.auth import build_auth_router
from bayram.webapi.routers.catalog import build_catalog_router
from bayram.webapi.routers.checkout import build_checkout_router
from bayram.webapi.routers.drafts import build_drafts_router
from bayram.webapi.routers.health import build_health_router
from bayram.webapi.routers.lyrics import build_lyrics_router
from bayram.webapi.routers.media import build_media_router
from bayram.webapi.routers.namevideo import (
    NameVideoPreviewCacheHeaders,
    build_namevideo_router,
)
from bayram.webapi.routers.newyear import PreviewCacheHeaders, build_newyear_router
from bayram.webapi.routers.orders import build_orders_router
from bayram.webapi.routers.payments import build_payments_router
from bayram.webapi.routers.share import build_share_router
from bayram.webapi.settings import (
    DEFAULT_PUBLIC_ORIGIN,
    WebApiSettings,
    build_webapi_settings,
    webapi_env_file,
)
from bayram.webapi.site import (
    LLMS_PATH,
    NOINDEX,
    ROBOTS_PATH,
    ROOT_FILES,
    SITEMAP_PATH,
    PrerenderedPage,
    RouteKind,
    SiteManifest,
    is_not_modified,
    load_manifest,
    resolve,
    robots_txt,
    validators_for,
)

__all__ = [
    "API_PREFIX",
    "NON_SPA_PREFIXES",
    "PLACEHOLDER_INDEX",
    "PLACEHOLDER_SHARE",
    "SHARE_PATH_PREFIX",
    "STATIC_DIR",
    "app",
    "create_app",
]

_LOGGER: Final = get_logger(__name__)

#: The JSON API's prefix. Nothing under it is ever the HTML shell.
API_PREFIX: Final[str] = "/api"
#: The public share page (M1).
SHARE_PATH_PREFIX: Final[str] = "/g"
#: Prefixes the SPA catch-all refuses with a JSON 404 rather than answering with the shell.
NON_SPA_PREFIXES: Final[tuple[str, ...]] = (MEDIA_PATH_PREFIX, SHARE_PATH_PREFIX)

#: Where ``webapp/``'s ``vite build`` writes (§4.7). Gitignored; packaged into the wheel by §4.8.
STATIC_DIR: Final[Path] = Path(__file__).resolve().parent / "static"
#: The development shell, served only outside production when no bundle is built.
PLACEHOLDER_INDEX: Final[Path] = Path(__file__).resolve().parent / "placeholder" / "index.html"
#: The development share page, on the same terms as :data:`PLACEHOLDER_INDEX`.
PLACEHOLDER_SHARE: Final[Path] = Path(__file__).resolve().parent / "placeholder" / "share.html"

_REQUEST_EVENT: Final[str] = "webapi.request"
_MISSING_NONCE_EVENT: Final[str] = "webapi.shell.nonce_placeholder_missing"

#: The policy a request gets before the lifespan has published the configured one.
_FALLBACK_POLICY: Final[SecurityPolicy] = build_security_policy(
    public_origin=DEFAULT_PUBLIC_ORIGIN, share_origin=DEFAULT_PUBLIC_ORIGIN
)


class _StatePolicyHeaders:
    """The shared security-headers middleware, under the policy on ``app.state``."""

    __slots__ = ("_app", "_bound")

    def __init__(self, app: ASGIApp) -> None:
        self._app = app
        self._bound: dict[SecurityPolicy, SecurityHeadersMiddleware] = {}

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        application = scope.get("app")
        state = getattr(application, "state", None)
        policy = getattr(state, "security_policy", None)
        if not isinstance(policy, SecurityPolicy):
            policy = _FALLBACK_POLICY
        middleware = self._bound.get(policy)
        if middleware is None:
            middleware = SecurityHeadersMiddleware(self._app, policy=policy)
            self._bound[policy] = middleware
        await middleware(scope, receive, send)


def _render_shell(html: str, nonce: str) -> str:
    return render_shell(
        html,
        nonce,
        missing_event=_MISSING_NONCE_EVENT,
        rebuild_hint="Rebuild the web SPA bundle (webapp/).",
    )


def _index_for(application: FastAPI) -> Callable[[], Path]:
    """The shell to serve: the built bundle, else the placeholder outside production."""

    def index() -> Path:
        built = STATIC_DIR / "index.html"
        if built.is_file():
            return built
        settings = getattr(application.state, "settings", None)
        if isinstance(settings, WebApiSettings) and not settings.is_production:
            return PLACEHOLDER_INDEX
        return built

    return index


def _share_template(settings: WebApiSettings) -> Path | None:
    """``share.html`` to fill: the built bundle's, else the placeholder outside production.

    Reads :data:`STATIC_DIR` at call time, so a test that points it elsewhere is honoured.
    """
    built = STATIC_DIR / "share.html"
    if built.is_file():
        return built
    if not settings.is_production:
        return PLACEHOLDER_SHARE
    return None


#: The HTTP status of a page that does not exist — with a page, not an empty body.
_NOT_FOUND: Final[int] = 404
#: The slash-form redirect: permanent, so an index keeps one URL (SEO_AND_LLM_SEO_RESEARCH §5.2).
_MOVED_PERMANENTLY: Final[int] = 301


def _public_origin(application: FastAPI, manifest: SiteManifest | None) -> str:
    """The origin the sitemap's URLs use: the build's (they must agree), else this process's."""
    if manifest is not None and manifest.origin:
        return manifest.origin
    settings = getattr(application.state, "settings", None)
    if isinstance(settings, WebApiSettings):
        return settings.webapi_public_origin
    return DEFAULT_PUBLIC_ORIGIN


def _static_file(relative: str | None) -> Path | None:
    """A file of the built bundle, or ``None``. Reads :data:`STATIC_DIR` at call time."""
    if relative is None:
        return None
    path = STATIC_DIR / relative
    return path if path.is_file() else None


def _spa_endpoint(application: FastAPI) -> Callable[[Request], Awaitable[Response]]:
    """The catch-all: the public site (:mod:`bayram.webapi.site`), else the SPA shell."""
    index = _index_for(application)

    def html(
        request: Request, template: Path, *, status: int = 200, headers: dict[str, str]
    ) -> Response:
        body = _render_shell(template.read_text(encoding="utf-8"), response_nonce(request))
        return HTMLResponse(body, status_code=status, headers=headers)

    def shell(request: Request, *, status: int = 200, noindex: bool = False) -> Response:
        template = index()
        if not template.is_file():
            # Production with no bundle: the JSON 404, as before (``webapi.boot.bundle_missing``).
            raise HTTPException(status_code=_NOT_FOUND)
        return html(
            request, template, status=status, headers={"X-Robots-Tag": NOINDEX} if noindex else {}
        )

    def public_page(request: Request, page: PrerenderedPage) -> Response:
        prerendered = _static_file(page.file)
        if prerendered is None:
            return shell(request)
        raw = prerendered.read_bytes()
        mtime = prerendered.stat().st_mtime
        etag, last_modified = validators_for(raw, mtime)
        headers = {"ETag": etag, "Last-Modified": last_modified}
        if page.hreflang:
            headers["Content-Language"] = page.hreflang
        if is_not_modified(request.headers, etag, mtime):
            return Response(status_code=304, headers=headers)
        return html(request, prerendered, headers=headers)

    def not_found(request: Request, manifest: SiteManifest | None) -> Response:
        page = _static_file(manifest.not_found if manifest is not None else None)
        if page is None:
            return shell(request, status=_NOT_FOUND, noindex=True)
        return html(request, page, status=_NOT_FOUND, headers={"X-Robots-Tag": NOINDEX})

    def site_file(relative: str | None, media_type: str) -> Response:
        path = _static_file(relative)
        if path is None:
            raise HTTPException(status_code=_NOT_FOUND)
        return FileResponse(path, media_type=media_type)

    async def serve(request: Request) -> Response:
        path = request.url.path
        for prefix in (API_PREFIX, *NON_SPA_PREFIXES):
            if path == prefix or path.startswith(f"{prefix}/"):
                raise HTTPException(status_code=_NOT_FOUND)
        manifest = load_manifest(STATIC_DIR)
        if path == ROBOTS_PATH:
            return PlainTextResponse(robots_txt(_public_origin(application, manifest)))
        if path == SITEMAP_PATH:
            sitemap = manifest.sitemap if manifest is not None else None
            return site_file(sitemap, "application/xml; charset=utf-8")
        if path == LLMS_PATH:
            # 404 until a build writes it, never the HTML shell (SEO_AND_LLM_SEO_RESEARCH §7.2).
            llms = manifest.llms if manifest is not None else None
            return site_file(llms, "text/plain; charset=utf-8")
        if path in ROOT_FILES:
            name, media_type = ROOT_FILES[path]
            return site_file(name, media_type)
        resolution = resolve(path, manifest)
        if resolution.redirect_to is not None:
            query = request.url.query
            target = resolution.redirect_to + (f"?{query}" if query else "")
            return RedirectResponse(target, status_code=_MOVED_PERMANENTLY)
        match resolution.kind:
            case RouteKind.PUBLIC:
                if resolution.page is None:
                    return shell(request)
                return public_page(request, resolution.page)
            case RouteKind.APP:
                return shell(request, noindex=True)
            case RouteKind.SHELL:
                # The legal pages: noindex until they are prerendered (bayram.webapi.site).
                return shell(request, noindex=True)
            case RouteKind.NOT_FOUND:
                return not_found(request, manifest)

    return serve


def _resolve_settings(
    preset_settings: WebApiSettings | None, preset_container: WebApiContainer | None
) -> WebApiSettings:
    """The container's settings win, so an application never runs under two of them."""
    if preset_container is not None:
        return preset_container.settings
    return preset_settings or build_webapi_settings()


def _lifespan_factory(
    preset_settings: WebApiSettings | None,
    preset_container: WebApiContainer | None,
    preset_rhmt: RhmtSettings | None,
) -> Callable[[FastAPI], AbstractAsyncContextManager[None]]:
    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        settings = _resolve_settings(preset_settings, preset_container)
        configure_logging(level=settings.log_level, is_json=not settings.is_debug)
        refuse_a_disabled_webapi(settings)
        refuse_foreign_credentials(settings)
        refuse_a_free_web_rail(settings)
        refuse_an_unsafe_rahmat(settings, rhmt_settings=preset_rhmt)
        refuse_missing_web_secrets(settings)
        refuse_insecure_origins(settings)
        container = preset_container or await build_webapi_container(
            settings, rhmt_settings=preset_rhmt
        )
        try:
            refuse_a_free_render_gate(container)
        except BaseException:
            if preset_container is None:
                await container.aclose()
            raise
        application.state.settings = settings
        application.state.container = container
        application.state.security_policy = build_security_policy(
            public_origin=settings.webapi_public_origin,
            share_origin=settings.share_origin,
            # Local testing from an origin other than the public one (csp.py docstring).
            allow_self_media=settings.environment == "dev",
        )
        mount_spa(application, static_dir=STATIC_DIR, endpoint=_spa_endpoint(application))
        is_bundle_built = (STATIC_DIR / "index.html").is_file()
        if settings.is_production and settings.webapi_trusted_proxy_hops == 0:
            _LOGGER.warning(
                "no proxy hops are trusted; every caller is the proxy's address, so the "
                "per-IP lyric limits are one shared bucket",
                extra={"event": "webapi.boot.no_proxy_hops"},
            )
        if settings.is_production and not is_bundle_built:
            _LOGGER.warning(
                "no web SPA bundle is built; the shell answers 404 until a release ships one",
                extra={"event": "webapi.boot.bundle_missing", "static_dir": str(STATIC_DIR)},
            )
        _LOGGER.info(
            "web API started",
            extra={
                "event": "webapi.boot.ok",
                "environment": settings.environment,
                "env_file": webapi_env_file(),
                "public_origin": settings.webapi_public_origin,
                "share_origin": settings.share_origin,
                "checkout_provider": settings.checkout_provider,
                "is_bundle_built": is_bundle_built,
            },
        )
        try:
            yield
        finally:
            if preset_container is None:
                await container.aclose()

    return lifespan


def create_app(
    settings: WebApiSettings | None = None,
    *,
    container: WebApiContainer | None = None,
    rhmt_settings: RhmtSettings | None = None,
) -> FastAPI:
    """Build the application. Reads no configuration — the lifespan does that.

    ``container`` and ``rhmt_settings`` are the test seams: a container over in-memory SQLite,
    and a Rahmat model that does not depend on whatever ``.env.rhmt`` sits in the working
    directory. Production passes nothing.
    """
    application = FastAPI(
        title="Bayram Web",
        version="1",
        lifespan=_lifespan_factory(settings, container, rhmt_settings),
        # No schema browser on the public origin: a second HTML surface under the CSP for no
        # user benefit. The SPA's client is typed from the source, not from /openapi.json.
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    install_error_handlers(application)
    application.add_middleware(UnhandledErrorMiddleware, render=handle_unexpected)
    application.add_middleware(RequestLogMiddleware, event=_REQUEST_EVENT)
    application.add_middleware(_StatePolicyHeaders)
    # Outside the security headers, so it can mark a served New Year preview immutable.
    application.add_middleware(PreviewCacheHeaders)
    application.add_middleware(NameVideoPreviewCacheHeaders)
    application.add_middleware(CorrelationIdMiddleware)
    application.include_router(build_health_router())
    application.include_router(build_media_router())
    application.include_router(build_auth_router())
    application.include_router(build_catalog_router())
    application.include_router(build_drafts_router())
    application.include_router(build_lyrics_router())
    application.include_router(build_checkout_router())
    application.include_router(build_payments_router())
    application.include_router(build_orders_router())
    application.include_router(build_share_router(template=_share_template))
    application.include_router(build_newyear_router())
    application.include_router(build_namevideo_router())
    return application


#: The uvicorn entry point. Constructing it reads nothing: a typo in the dotenv must be a
#: message naming the variable at boot, not an ImportError.
app: Final[FastAPI] = create_app()
