"""``/healthz`` (liveness) and ``/readyz`` (readiness: the database and Redis).

The admin panel's and the gateway's contract, unchanged (``bayram.admin.routers.health``):

* ``/healthz`` is a bare 200 with an empty body that touches nothing, so a database blip never
  becomes a restart loop;
* ``/readyz`` answers an unauthenticated caller a **constant** ``{"status": "ok"}`` and pings
  nothing — a detailed body is fleet telemetry — and with ``X-Probe-Token`` matching
  ``BAYRAM_WEBAPI_PROBE_TOKEN`` (``compare_digest``) pings both and reports
  ``{"status": "ok"|"degraded", "database": bool, "redis": bool}``. ``bayram-release`` greps
  that body for ``degraded``.

Neither path is reachable from the internet: the Caddy sites for ``app.`` and the apex do not
route them (deploy/caddy/app.bayrambot.uz.caddy).
"""

from __future__ import annotations

import secrets
from typing import Any, Final

from fastapi import APIRouter, Request, Response

from bayram.db.engine import ping
from bayram.logging import get_logger
from bayram.webapi.container import WebApiContainer

__all__ = [
    "HEALTH_PATH",
    "PROBE_TOKEN_HEADER",
    "PUBLIC_STATUS",
    "READY_PATH",
    "STATUS_DEGRADED",
    "STATUS_OK",
    "build_health_router",
]

_LOGGER: Final = get_logger(__name__)

HEALTH_PATH: Final[str] = "/healthz"
READY_PATH: Final[str] = "/readyz"
PROBE_TOKEN_HEADER: Final[str] = "X-Probe-Token"
STATUS_OK: Final[str] = "ok"
STATUS_DEGRADED: Final[str] = "degraded"
#: What every unauthenticated caller is told, whatever the deployment is doing.
PUBLIC_STATUS: Final[str] = STATUS_OK


def _is_probe_authorised(request: Request, container: WebApiContainer) -> bool:
    """Constant-time match against the probe token. An empty setting authorises nobody."""
    configured = container.settings.webapi_probe_token
    presented = request.headers.get(PROBE_TOKEN_HEADER)
    if not configured or not presented or not presented.isascii():
        return False
    return secrets.compare_digest(presented, configured)


async def _redis_ok(container: WebApiContainer) -> bool:
    """True when Redis answers. Never raises — a probe that crashes reports nothing."""
    try:
        return bool(await container.redis.ping())
    except Exception as exc:
        _LOGGER.warning(
            "web API redis ping failed",
            extra={"event": "webapi.health.redis_unreachable", "detail": repr(exc)},
        )
        return False


def build_health_router() -> APIRouter:
    router = APIRouter(tags=["health"])

    @router.get(HEALTH_PATH, include_in_schema=False)
    async def healthz() -> Response:
        return Response(status_code=200)

    @router.get(READY_PATH, include_in_schema=False)
    async def readyz(request: Request) -> dict[str, Any]:
        container: WebApiContainer = request.app.state.container
        if not _is_probe_authorised(request, container):
            return {"status": PUBLIC_STATUS}
        is_db_ok = await ping(container.engine)
        is_redis_ok = await _redis_ok(container)
        return {
            "status": STATUS_OK if is_db_ok and is_redis_ok else STATUS_DEGRADED,
            "database": is_db_ok,
            "redis": is_redis_ok,
        }

    return router
