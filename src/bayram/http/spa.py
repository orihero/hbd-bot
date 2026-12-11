"""Serving a built single-page app: hashed assets under ``/assets``, the shell everywhere else.

The admin panel's ``_mount_spa`` pattern, extracted so the web API serves its SPA the same way
(WEB_AND_MINI_APP_BUILD_PLAN §4.6). Two pieces:

* :func:`spa_index_endpoint` — the catch-all's endpoint. It renders the shell **per response**
  with that response's style nonce (:mod:`bayram.http.shell`), which is why it is an
  ``HTMLResponse`` and not a ``FileResponse``: a ``FileResponse``'s ``ETag``/``Last-Modified``
  would advertise a body that differs on every request as revalidatable. Two refusals matter
  more than the success case. An unknown path under the JSON API prefix stays a JSON 404 —
  ``HTTPException`` routes through the process's error handlers — rather than an HTML 200 a
  JSON client chokes on. And a missing bundle (the static directory is gitignored and built by
  the release) answers 404, not 500.
* :func:`mount_spa` — installs the assets mount and the catch-all. Call it from the
  **lifespan**, not the app factory: Starlette matches in registration order, so a catch-all
  installed in the factory would shadow every route a caller adds afterwards. It is idempotent
  (a lifespan may run twice on one application), and it uses Starlette primitives — a
  ``Mount`` and a plain ``Route`` — so neither appears among the ``APIRoute`` table a route
  enumeration test freezes. The catch-all accepts ``GET`` only, so a wrong method on a real
  route is still that route's 405.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Final

from fastapi import FastAPI
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import HTMLResponse, Response
from starlette.routing import Route
from starlette.staticfiles import StaticFiles

from bayram.http.security_headers import IMMUTABLE_PATH_PREFIX, STYLE_NONCE_STATE_KEY
from bayram.http.shell import render_shell

__all__ = [
    "SPA_ASSETS_ROUTE_NAME",
    "SPA_INDEX_ROUTE_NAME",
    "SPA_ROUTE_TEMPLATE",
    "ShellRenderer",
    "mount_spa",
    "response_nonce",
    "spa_index_endpoint",
]

#: The catch-all's route template. Named so it is recognisable in a log line.
SPA_ROUTE_TEMPLATE: Final[str] = "/{spa_path:path}"

#: Route names. The index name is also the idempotency marker :func:`mount_spa` checks.
SPA_INDEX_ROUTE_NAME: Final[str] = "spa-index"
SPA_ASSETS_ROUTE_NAME: Final[str] = "spa-assets"

_NOT_FOUND: Final[int] = 404

#: Renders the shell HTML with one response's nonce.
type ShellRenderer = Callable[[str, str], str]

type _Endpoint = Callable[[Request], Awaitable[Response]]


def response_nonce(request: Request) -> str:
    """This response's style nonce, or ``""`` when no security-headers middleware ran.

    Read off the scope rather than ``request.state`` so a shell served by an application
    assembled without the middleware renders an empty nonce instead of raising. An empty nonce
    is the honest answer there: that response carries no CSP.
    """
    state: dict[str, object] = request.scope.get("state") or {}
    return str(state.get(STYLE_NONCE_STATE_KEY, ""))


def spa_index_endpoint(
    *,
    index: Callable[[], Path],
    api_prefix: str,
    render: ShellRenderer = render_shell,
) -> _Endpoint:
    """The catch-all endpoint for one SPA.

    ``index`` is called per request, so a process (or a test) that re-points the shell path
    after the application was built is honoured. ``api_prefix`` is the JSON API's prefix
    (``/api``); the bare prefix and everything under it is a 404 here.
    """

    async def serve_spa_index(request: Request) -> Response:
        path = request.url.path
        if path == api_prefix or path.startswith(f"{api_prefix}/"):
            raise HTTPException(status_code=_NOT_FOUND)
        shell = index()
        if not shell.is_file():
            raise HTTPException(status_code=_NOT_FOUND)
        # ``Cache-Control`` is the security-headers middleware's job: the shell is outside the
        # immutable prefix, so it is ``no-store`` and a deploy is never pinned to an old bundle.
        return HTMLResponse(render(shell.read_text(encoding="utf-8"), response_nonce(request)))

    return serve_spa_index


def mount_spa(
    application: FastAPI,
    *,
    static_dir: Path,
    endpoint: _Endpoint,
    assets_prefix: str = IMMUTABLE_PATH_PREFIX,
) -> None:
    """Mount ``static_dir``'s assets under ``assets_prefix`` and ``endpoint`` as the catch-all.

    A ``Mount`` STRIPS its own prefix before handing the rest to the sub-application, so the
    directory served is ``static_dir / "assets"``, not ``static_dir``: mounting the parent
    would resolve ``/assets/index-abc.js`` to ``static/index-abc.js`` and 404 every chunk. It
    also keeps ``index.html`` out of reach of the static handler, so the shell has exactly one
    way to be served — the one that sets ``no-store``. ``check_dir=False`` because the
    directory does not exist until the bundle is built; ``StaticFiles`` then 404s per request
    instead of refusing to construct the application.
    """
    if any(getattr(route, "name", None) == SPA_INDEX_ROUTE_NAME for route in application.routes):
        return
    segment = assets_prefix.strip("/")
    application.mount(
        f"/{segment}",
        StaticFiles(directory=static_dir / segment, check_dir=False),
        name=SPA_ASSETS_ROUTE_NAME,
    )
    application.router.routes.append(
        Route(SPA_ROUTE_TEMPLATE, endpoint=endpoint, methods=["GET"], name=SPA_INDEX_ROUTE_NAME)
    )
