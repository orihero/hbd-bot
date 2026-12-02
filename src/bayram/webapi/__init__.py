"""``bayram-webapi`` — the web + Mini App process (WEB_AND_MINI_APP_BUILD_PLAN §2).

FastAPI on ``127.0.0.1:8092`` behind Caddy and the Cloudflare Tunnel, serving ``app.bayrambot.uz``
(the SPA, ``/api``, ``/m/``) and the apex ``bayrambot.uz`` (``/g/`` only). Its own env file
(``BAYRAM_WEBAPI_ENV_FILE``), its own unit, and a boot that refuses every configuration that
would sell a free song or hold another process's secret (:mod:`bayram.webapi.boot`).

No aiogram, no ``bayram.bot``, no ``bayram.runtime``, no vendor adapter: pinned by
``tests/test_webapi/test_import_boundary.py``.
"""
