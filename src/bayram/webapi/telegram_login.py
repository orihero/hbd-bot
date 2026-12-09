"""Verifying a Telegram Login Widget result — the web's sign-in at the pay step.

WEB_AND_MINI_APP_PLAN §0 (web identity = Telegram sign-in at the payment step) and §7;
WEB_AND_MINI_APP_BUILD_PLAN §2 (the verification material is derived, never the bot token).

Telegram's documented check (core.telegram.org/widgets/login, "Checking authorization"):

* the **data-check-string** is every received field except ``hash``, as ``key=value``, sorted by
  key and joined with ``\\n``;
* the **secret key** is ``SHA256(bot_token)`` — the raw 32 bytes, which this process holds only
  as hex in ``BAYRAM_WEBAPI_TELEGRAM_LOGIN_KEY`` (``python -m bayram.webapi.derive_keys``);
* ``hash`` must equal ``hex(HMAC_SHA256(secret_key, data_check_string))``, compared in constant
  time;
* ``auth_date`` (Unix seconds) must be recent, or a captured login could be replayed for ever.

The signature is checked BEFORE the age, so ``EXPIRED`` is only ever said about a login Telegram
really issued: a forged payload learns nothing from which of the two refusals it got.

Every field Telegram sent is part of the check, including ones this code does not read, so a
field Telegram adds tomorrow does not break sign-in — and a field an attacker adds breaks the
hash. Pure: no I/O, no logging; the route logs.
"""

from __future__ import annotations

import hashlib
import hmac
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Final

__all__ = [
    "LOGIN_MAX_AGE",
    "LOGIN_MAX_SKEW",
    "LoginRejection",
    "TelegramLogin",
    "data_check_string",
    "sign_login_fields",
    "verify_telegram_login",
]

#: How old a login may be when it reaches us. The widget hands the result to the page the
#: moment the customer confirms, and the page posts it straight away, so an hour is generous;
#: a longer window only widens what a leaked result is good for.
LOGIN_MAX_AGE: Final[timedelta] = timedelta(hours=1)

#: How far in the FUTURE ``auth_date`` may be — clock skew between Telegram and this host.
LOGIN_MAX_SKEW: Final[timedelta] = timedelta(minutes=2)

_HASH_FIELD: Final[str] = "hash"
_FIELD_NAME: Final[re.Pattern[str]] = re.compile(r"^[a-z_]{1,32}$")
_HEX_HASH: Final[re.Pattern[str]] = re.compile(r"^[0-9a-f]{64}$")
_MAX_FIELDS: Final[int] = 16
_MAX_VALUE_CHARS: Final[int] = 512


class LoginRejection(StrEnum):
    """Why a login was refused. The route maps these onto two public codes."""

    MALFORMED = "malformed"
    BAD_HASH = "bad_hash"
    EXPIRED = "expired"
    FROM_THE_FUTURE = "from_the_future"


@dataclass(frozen=True, slots=True)
class TelegramLogin:
    """A verified login: the account it proves, and when Telegram issued it."""

    telegram_user_id: int
    auth_date: datetime


def data_check_string(fields: Mapping[str, str]) -> str:
    """``key=value`` lines for every field but ``hash``, sorted by key."""
    return "\n".join(f"{key}={fields[key]}" for key in sorted(fields) if key != _HASH_FIELD)


def sign_login_fields(fields: Mapping[str, str], *, login_key_hex: str) -> str:
    """The ``hash`` Telegram would send for these fields. Used by the verifier and by tests."""
    secret = bytes.fromhex(login_key_hex)
    return hmac.new(secret, data_check_string(fields).encode(), hashlib.sha256).hexdigest()


def _normalised(raw: Mapping[str, object]) -> dict[str, str] | None:
    """The fields as the strings Telegram signed, or ``None`` when the shape is wrong.

    Telegram sends ``id`` and ``auth_date`` as JSON numbers and the rest as strings; the
    data-check-string uses their decimal text. A bool, a float or a nested value is never
    something Telegram sent.
    """
    if not raw or len(raw) > _MAX_FIELDS:
        return None
    fields: dict[str, str] = {}
    for key, value in raw.items():
        if not isinstance(key, str) or _FIELD_NAME.fullmatch(key) is None:
            return None
        if isinstance(value, bool) or not isinstance(value, str | int):
            return None
        text = str(value)
        if len(text) > _MAX_VALUE_CHARS:
            return None
        fields[key] = text
    return fields


def verify_telegram_login(
    raw: Mapping[str, object],
    *,
    login_key_hex: str,
    now: datetime,
    max_age: timedelta = LOGIN_MAX_AGE,
) -> TelegramLogin | LoginRejection:
    """Verify a Login Widget payload. Total: every input ends in a value, never an exception."""
    fields = _normalised(raw)
    if fields is None:
        return LoginRejection.MALFORMED
    received = fields.get(_HASH_FIELD, "").lower()
    if _HEX_HASH.fullmatch(received) is None:
        return LoginRejection.MALFORMED
    try:
        expected = sign_login_fields(fields, login_key_hex=login_key_hex)
    except ValueError:
        # Not hex: the configured key itself is broken. Refuse rather than guess.
        return LoginRejection.BAD_HASH
    if not hmac.compare_digest(expected, received):
        return LoginRejection.BAD_HASH
    user_id_text, auth_date_text = fields.get("id", ""), fields.get("auth_date", "")
    if not user_id_text.isdecimal() or not auth_date_text.isdecimal():
        return LoginRejection.MALFORMED
    telegram_user_id = int(user_id_text)
    if telegram_user_id <= 0:
        return LoginRejection.MALFORMED
    try:
        issued = datetime.fromtimestamp(int(auth_date_text), tz=UTC)
    except (OverflowError, OSError, ValueError):
        return LoginRejection.MALFORMED
    if issued > now + LOGIN_MAX_SKEW:
        return LoginRejection.FROM_THE_FUTURE
    if now - issued > max_age:
        return LoginRejection.EXPIRED
    return TelegramLogin(telegram_user_id=telegram_user_id, auth_date=issued)
