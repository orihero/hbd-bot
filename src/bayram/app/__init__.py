"""The application layer: what the bot and the web/Mini App API both call.

WEB_AND_MINI_APP_BUILD_PLAN §4.1 (R1). Code here is channel-neutral: it imports neither
``aiogram`` nor ``fastapi`` nor anything under ``bayram.bot``, so the Telegram bot and the
web surface share one definition of the wizard, the catalogue and the rules between them.
The old ``bayram.bot.*`` modules these pieces came from stay as re-export shims, so every
existing import keeps working.

* :mod:`bayram.app.drafts` — the wizard draft, its step orders, and the pure validators
  for the three typed answers (note, name, own lyric).
* :mod:`bayram.app.catalog` — what is sold, at what price, and which checkout face a
  balance earns.
* :mod:`bayram.app.ordering` — the order id, the submit gates, and
  ``OrderingService.confirm`` (progress frames through a ``ProgressTarget`` port).
* :mod:`bayram.app.lyrics` — ``LyricService.write``, the lyric write under the per-draft cap
  and the daily budget, with the budget-gap policy injected (bot fails open, web closed).
* :mod:`bayram.app.erasure` — ``forget_account``, the one erasure entry point.
* :mod:`bayram.app.identity` — who is asking.

``tests/test_app/test_import_boundary.py`` imports every module here in a fresh interpreter
and fails if ``aiogram``, ``fastapi`` or ``bayram.bot`` is loaded.
"""
