"""Verifying Mini App ``initData`` (WEB_AND_MINI_APP_PLAN §0: Mini App identity = initData).

The signature is Telegram's documented scheme, checked against an independent computation from
a bot token (the same derivation ``python -m bayram.webapi.derive_keys`` prints) so the test is
not the verifier checking itself.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from datetime import timedelta
from typing import Any, Final
from urllib.parse import parse_qsl, quote, urlencode

import pytest

from bayram.webapi.settings import derive_telegram_keys
from bayram.webapi.telegram_webapp import (
    INIT_DATA_MAX_AGE,
    MAX_INIT_DATA_CHARS,
    InitDataRejection,
    MiniAppInitData,
    sign_init_data,
    verify_init_data,
)
from tests.conftest import FIXED_NOW

_BOT_TOKEN: Final[str] = "123456:invented-bot-token-for-tests-only"
_LOGIN_KEY, _WEBAPP_KEY = derive_telegram_keys(_BOT_TOKEN)
_USER_ID: Final[int] = 424242


def _fields(**overrides: Any) -> dict[str, str]:
    user = {
        "id": _USER_ID,
        "first_name": "Aziz",
        "language_code": "uz",
        "allows_write_to_pm": True,
    }
    fields = {
        "query_id": "AAHdF6IQAAAAAN0XohDhrOrc",
        "user": json.dumps(user, separators=(",", ":")),
        "auth_date": str(int(FIXED_NOW.timestamp())),
        "signature": "an-ed25519-signature-the-hmac-check-treats-as-data",
    }
    fields.update({key: str(value) for key, value in overrides.items()})
    return fields


def _telegram_hash(fields: dict[str, str], bot_token: str = _BOT_TOKEN) -> str:
    """Telegram's algorithm, written out from the docs, independent of the module."""
    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    check = "\n".join(f"{key}={fields[key]}" for key in sorted(fields))
    return hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()


def _signed(fields: dict[str, str], bot_token: str = _BOT_TOKEN) -> str:
    return urlencode({**fields, "hash": _telegram_hash(fields, bot_token)})


def _verify(raw: str, **kwargs: Any) -> MiniAppInitData | InitDataRejection:
    return verify_init_data(raw, webapp_key_hex=_WEBAPP_KEY, now=FIXED_NOW, **kwargs)


def test_genuine_init_data_verifies_and_names_the_account() -> None:
    verdict = _verify(_signed(_fields(start_param="o_abc123")))

    assert verdict == MiniAppInitData(
        telegram_user_id=_USER_ID,
        auth_date=FIXED_NOW,
        language_code="uz",
        allows_write_to_pm=True,
        start_param="o_abc123",
    )


def test_the_test_signer_agrees_with_telegrams_algorithm() -> None:
    fields = _fields()
    signed = dict(parse_qsl(sign_init_data(fields, webapp_key_hex=_WEBAPP_KEY)))

    assert signed["hash"] == _telegram_hash(fields)


@pytest.mark.parametrize(
    "tamper",
    [
        pytest.param(lambda f: {**f, "user": f["user"].replace(str(_USER_ID), "1")}, id="user-id"),
        pytest.param(lambda f: {**f, "auth_date": str(int(f["auth_date"]) + 1)}, id="auth-date"),
        pytest.param(lambda f: {**f, "extra": "added"}, id="added-field"),
        pytest.param(lambda f: {k: v for k, v in f.items() if k != "signature"}, id="dropped"),
    ],
)
def test_init_data_changed_after_signing_is_refused(tamper: Any) -> None:
    fields = _fields()
    signature = _telegram_hash(fields)

    verdict = _verify(urlencode({**tamper(fields), "hash": signature}))

    assert verdict is InitDataRejection.BAD_HASH


def test_init_data_for_another_bot_is_refused() -> None:
    assert _verify(_signed(_fields(), bot_token="999:another-bot")) is InitDataRejection.BAD_HASH


def test_a_login_widget_signature_is_not_init_data() -> None:
    # The Login Widget's key is SHA256(token); a payload signed under it must not pass here.
    fields = _fields()
    check = "\n".join(f"{key}={fields[key]}" for key in sorted(fields))
    widget_hash = hmac.new(bytes.fromhex(_LOGIN_KEY), check.encode(), hashlib.sha256).hexdigest()

    assert _verify(urlencode({**fields, "hash": widget_hash})) is InitDataRejection.BAD_HASH


def test_a_missing_hash_is_malformed() -> None:
    assert _verify(urlencode(_fields())) is InitDataRejection.MALFORMED


def test_a_duplicate_hash_is_refused() -> None:
    raw = _signed(_fields())
    duplicated = f"{raw}&hash={'0' * 64}"

    assert _verify(duplicated) is InitDataRejection.DUPLICATE_FIELD


def test_a_smuggled_second_user_is_refused_even_after_a_valid_signature() -> None:
    # parse-to-dict keeps the LAST copy; a verifier that did would read a user it never checked.
    raw = _signed(_fields())
    smuggled = f"{raw}&user={quote(json.dumps({'id': 1}))}"

    assert _verify(smuggled) is InitDataRejection.DUPLICATE_FIELD


def test_stale_init_data_is_refused_as_expired_only_when_genuine() -> None:
    old = FIXED_NOW - INIT_DATA_MAX_AGE - timedelta(seconds=1)
    fields = _fields(auth_date=int(old.timestamp()))

    assert _verify(_signed(fields)) is InitDataRejection.EXPIRED
    # The same stale payload, forged, says nothing about its age.
    assert _verify(urlencode({**fields, "hash": "0" * 64})) is InitDataRejection.BAD_HASH


def test_a_replay_inside_the_window_verifies_and_outside_it_does_not() -> None:
    raw = _signed(_fields())

    assert isinstance(_verify(raw), MiniAppInitData)
    later = FIXED_NOW + INIT_DATA_MAX_AGE + timedelta(seconds=1)
    assert verify_init_data(raw, webapp_key_hex=_WEBAPP_KEY, now=later) is InitDataRejection.EXPIRED


def test_init_data_dated_in_the_future_is_refused() -> None:
    future = FIXED_NOW + timedelta(minutes=10)

    verdict = _verify(_signed(_fields(auth_date=int(future.timestamp()))))

    assert verdict is InitDataRejection.FROM_THE_FUTURE


@pytest.mark.parametrize(
    "user",
    [
        "not json",
        json.dumps([1, 2]),
        json.dumps({"first_name": "no id"}),
        json.dumps({"id": True}),
        json.dumps({"id": "424242"}),
        json.dumps({"id": -5}),
        json.dumps({"id": 2**63}),
    ],
)
def test_a_signed_but_unusable_user_is_malformed(user: str) -> None:
    assert _verify(_signed(_fields(user=user))) is InitDataRejection.MALFORMED


@pytest.mark.parametrize(
    "raw",
    ["", "no-equals-sign", "a=1&&b=2", "UPPER=1&hash=" + "0" * 64, "x" * (MAX_INIT_DATA_CHARS + 1)],
)
def test_garbage_is_malformed_and_never_raises(raw: str) -> None:
    assert _verify(raw) is InitDataRejection.MALFORMED


def test_a_broken_configured_key_refuses_rather_than_raises() -> None:
    verdict = verify_init_data(_signed(_fields()), webapp_key_hex="not-hex", now=FIXED_NOW)

    assert verdict is InitDataRejection.BAD_HASH


def test_a_start_param_outside_telegrams_charset_is_dropped_not_trusted() -> None:
    verdict = _verify(_signed(_fields(start_param="o_abc/../x")))

    assert isinstance(verdict, MiniAppInitData)
    assert verdict.start_param is None


def test_allows_write_to_pm_is_false_unless_telegram_says_true() -> None:
    user = json.dumps({"id": _USER_ID, "allows_write_to_pm": "true"})

    verdict = _verify(_signed(_fields(user=user)))

    assert isinstance(verdict, MiniAppInitData)
    assert verdict.allows_write_to_pm is False
