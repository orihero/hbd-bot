"""``python -m bayram.webapi.derive_keys`` — the two Telegram verification keys, from a bot token.

Reads the token from stdin (``getpass`` when stdin is a terminal, so it is not echoed and not
left in shell history) and prints two ``BAYRAM_*=`` lines for ``/etc/bayram/webapi.env``. Run
it where the token already is (the bot's host, as the operator); the web API itself is never
given the token. See :func:`bayram.webapi.settings.derive_telegram_keys`.
"""

from __future__ import annotations

import getpass
import sys

from bayram.config import ENV_PREFIX
from bayram.webapi.settings import derive_telegram_keys

__all__ = ["main"]


def main() -> int:
    token = (
        getpass.getpass("Telegram bot token (not echoed): ")
        if sys.stdin.isatty()
        else sys.stdin.readline()
    )
    try:
        login_key, webapp_key = derive_telegram_keys(token)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(f"{ENV_PREFIX}WEBAPI_TELEGRAM_LOGIN_KEY={login_key}")
    print(f"{ENV_PREFIX}WEBAPI_TELEGRAM_WEBAPP_KEY={webapp_key}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
