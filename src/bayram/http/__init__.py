"""Shared web foundation for the admin panel and the web API (WEB_AND_MINI_APP_BUILD_PLAN §4.6).

Framework-light helpers every HTTP process uses, extracted from ``bayram.admin`` (whose old
import paths re-export them). Nothing here imports aiogram, the bot or ``bayram.admin``.

* :mod:`~bayram.http.correlation` — the validated, echoed ``X-Correlation-ID``;
* :mod:`~bayram.http.unhandled` — the in-stack catch-all, with an injected renderer;
* :mod:`~bayram.http.request_log` — one line per request, route template only, event as a parameter;
* :mod:`~bayram.http.security_headers` — the headers middleware factory taking a ``SecurityPolicy``;
* :mod:`~bayram.http.shell` and :mod:`~bayram.http.spa` — nonce injection and the SPA mount;
* :mod:`~bayram.http.errors` — the JSON error envelope (each process keeps its own taxonomy);
* :mod:`~bayram.http.origin` — the exact-match ``Origin`` check;
* :mod:`~bayram.http.clientip` — client IP from ``X-Forwarded-For`` (admin's and Payme's rules);
* :mod:`~bayram.http.range` — byte ranges and ETags for media.

Kept admin-only on purpose: sessions, CSRF tokens, permissions and the fail-closed limiter.
"""
