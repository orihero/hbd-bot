"""Verifying a Telegram Mini App's ``initData`` — the Mini App's identity.

WEB_AND_MINI_APP_PLAN §0 (Mini App identity = ``initData``) and §7; WEB_AND_MINI_APP_BUILD_PLAN
§2 (the verification material is derived, never the bot token) and §11.

Telegram's documented check (core.telegram.org/bots/webapps, "Validating data received via the
Mini App"):

* ``initData`` is a URL-encoded query string. The **data-check-string** is every received field
  except ``hash``, as ``key=value`` (values URL-DECODED), sorted by key and joined with ``\\n``;
* the **secret key** is ``HMAC_SHA256(key="WebAppData", msg=bot_token)`` — which this process
  holds only as hex in ``BAYRAM_WEBAPI_TELEGRAM_WEBAPP_KEY`` (``python -m
  bayram.webapi.derive_keys``), never the token;
* ``hash`` must equal ``hex(HMAC_SHA256(secret_key, data_check_string))``, compared in constant
  time;
* ``auth_date`` (Unix seconds) must be recent, or a captured ``initData`` is good for ever.

Stricter than the letter of the docs, on purpose:

* **a repeated key is refused** (``hash`` or any other). ``dict(parse_qsl(...))`` keeps the last
  copy, so a payload carrying two ``user`` fields would verify one and let the reader read
  another; a single signed payload never repeats a key;
* the size is bounded before anything is parsed (:data:`MAX_INIT_DATA_CHARS`);
* the signature is checked BEFORE the age and before ``user`` is parsed, so ``EXPIRED`` is only
  said about data Telegram really issued and a forged payload learns nothing from the refusal.

``signature`` (Telegram's Ed25519 field for third-party validation) is simply one more signed
field here: like every field this code does not read, it is part of the data-check-string, so a
field Telegram adds tomorrow does not break sign-in and a field an attacker adds breaks the hash.

**What ``initData`` does not prove.** It proves the account and that the Mini App was opened in
Telegram for our bot. It does NOT prove a bot chat: a Mini App opened from a direct link or a
menu button is not ``/start``, and ``allows_write_to_pm`` is a permission to message, not a
conversation. :attr:`MiniAppInitData.allows_write_to_pm` is surfaced for logging only; the
route records the account with ``is_bot_chat=False`` (see :mod:`bayram.webapi.routers.auth`).

Pure: no I/O, no logging; the route logs.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Final
from urllib.parse import parse_qsl, urlencode

__all__ = [
    "INIT_DATA_MAX_AGE",
    "INIT_DATA_MAX_SKEW",
    "MAX_INIT_DATA_CHARS",
    "InitDataRejection",
    "MiniAppInitData",
    "init_data_check_string",
    "sign_init_data",
    "verify_init_data",
]

#: How old ``initData`` may be when it is exchanged. ``auth_date`` is when the Mini App was
#: OPENED, and the SPA re-exchanges the same ``initData`` whenever its hour-long bearer runs
#: out, so this is "how long one opening of the Mini App stays signed in" — a working day.
#: Past it the customer closes and reopens the Mini App, which mints fresh ``initData``.
INIT_DATA_MAX_AGE: Final[timedelta] = timedelta(hours=24)

#: How far in the FUTURE ``auth_date`` may be — clock skew between Telegram and this host.
INIT_DATA_MAX_SKEW: Final[timedelta] = timedelta(minutes=2)

#: Telegram's ``initData`` is a few hundred bytes (a user object, a hash, a signature). 4 KiB
#: is far above any real one and keeps a hostile body from costing a parse.
MAX_INIT_DATA_CHARS: Final[int] = 4096

_HASH_FIELD: Final[str] = "hash"
_FIELD_NAME: Final[re.Pattern[str]] = re.compile(r"^[a-z_]{1,32}$")
_HEX_HASH: Final[re.Pattern[str]] = re.compile(r"^[0-9a-f]{64}$")
#: Telegram's ``start_param`` charset and length (``startapp``).
_START_PARAM: Final[re.Pattern[str]] = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_LANGUAGE_CODE: Final[re.Pattern[str]] = re.compile(r"^[A-Za-z-]{2,16}$")
_MAX_FIELDS: Final[int] = 24
#: ``users.telegram_user_id`` is a BIGINT.
_MAX_ID: Final[int] = 2**63


class InitDataRejection(StrEnum):
    """Why ``initData`` was refused. The route maps these onto two public codes."""

    MALFORMED = "malformed"
    DUPLICATE_FIELD = "duplicate_field"
    BAD_HASH = "bad_hash"
    EXPIRED = "expired"
    FROM_THE_FUTURE = "from_the_future"


@dataclass(frozen=True, slots=True)
class MiniAppInitData:
    """Verified ``initData``: the account it proves and what else the route may read."""

    telegram_user_id: int
    auth_date: datetime
    #: ``user.language_code`` — the Telegram client's language, a hint and never a choice.
    language_code: str | None = None
    #: ``user.allows_write_to_pm``. A permission to message, NOT evidence of a bot chat.
    allows_write_to_pm: bool = False
    #: ``start_param`` (the ``startapp`` value), already checked against Telegram's charset.
    start_param: str | None = None


def init_data_check_string(fields: dict[str, str]) -> str:
    """``key=value`` lines for every field but ``hash``, sorted by key."""
    return "\n".join(f"{key}={fields[key]}" for key in sorted(fields) if key != _HASH_FIELD)


def _digest(fields: dict[str, str], *, webapp_key_hex: str) -> str:
    secret = bytes.fromhex(webapp_key_hex)
    return hmac.new(secret, init_data_check_string(fields).encode(), hashlib.sha256).hexdigest()


def sign_init_data(fields: dict[str, str], *, webapp_key_hex: str) -> str:
    """``initData`` as Telegram would send it for ``fields``: URL-encoded, ``hash`` appended.

    For tests and local development; production ``initData`` is only ever Telegram's.
    """
    unsigned = {key: value for key, value in fields.items() if key != _HASH_FIELD}
    return urlencode({**unsigned, _HASH_FIELD: _digest(unsigned, webapp_key_hex=webapp_key_hex)})


def _fields(raw: str) -> dict[str, str] | InitDataRejection:
    """The decoded fields, refusing a malformed string and any repeated key."""
    if not raw or len(raw) > MAX_INIT_DATA_CHARS:
        return InitDataRejection.MALFORMED
    try:
        pairs = parse_qsl(
            raw, keep_blank_values=True, strict_parsing=True, max_num_fields=_MAX_FIELDS
        )
    except ValueError:
        return InitDataRejection.MALFORMED
    fields: dict[str, str] = {}
    for key, value in pairs:
        if _FIELD_NAME.fullmatch(key) is None:
            return InitDataRejection.MALFORMED
        if key in fields:
            return InitDataRejection.DUPLICATE_FIELD
        fields[key] = value
    return fields


def _user(fields: dict[str, str]) -> tuple[int, str | None, bool] | None:
    """``(id, language_code, allows_write_to_pm)`` from the signed ``user`` JSON, or ``None``."""
    try:
        user = json.loads(fields.get("user", ""))
    except ValueError:
        return None
    if not isinstance(user, dict):
        return None
    user_id = user.get("id")
    if isinstance(user_id, bool) or not isinstance(user_id, int) or not 0 < user_id < _MAX_ID:
        return None
    language = user.get("language_code")
    language_code = (
        language if isinstance(language, str) and _LANGUAGE_CODE.fullmatch(language) else None
    )
    return user_id, language_code, user.get("allows_write_to_pm") is True


def verify_init_data(
    raw: str,
    *,
    webapp_key_hex: str,
    now: datetime,
    max_age: timedelta = INIT_DATA_MAX_AGE,
) -> MiniAppInitData | InitDataRejection:
    """Verify a Mini App's ``initData``. Total: every input ends in a value, never an exception."""
    fields = _fields(raw)
    if isinstance(fields, InitDataRejection):
        return fields
    received = fields.get(_HASH_FIELD, "").lower()
    if _HEX_HASH.fullmatch(received) is None:
        return InitDataRejection.MALFORMED
    try:
        expected = _digest(fields, webapp_key_hex=webapp_key_hex)
    except ValueError:
        # Not hex: the configured key itself is broken. Refuse rather than guess.
        return InitDataRejection.BAD_HASH
    if not hmac.compare_digest(expected, received):
        return InitDataRejection.BAD_HASH

    auth_date_text = fields.get("auth_date", "")
    if not auth_date_text.isdecimal():
        return InitDataRejection.MALFORMED
    try:
        issued = datetime.fromtimestamp(int(auth_date_text), tz=UTC)
    except (OverflowError, OSError, ValueError):
        return InitDataRejection.MALFORMED
    user = _user(fields)
    if user is None:
        return InitDataRejection.MALFORMED
    if issued > now + INIT_DATA_MAX_SKEW:
        return InitDataRejection.FROM_THE_FUTURE
    if now - issued > max_age:
        return InitDataRejection.EXPIRED
    telegram_user_id, language_code, allows_write_to_pm = user
    start_param = fields.get("start_param")
    return MiniAppInitData(
        telegram_user_id=telegram_user_id,
        auth_date=issued,
        language_code=language_code,
        allows_write_to_pm=allows_write_to_pm,
        start_param=start_param
        if start_param is not None and _START_PARAM.fullmatch(start_param)
        else None,
    )
