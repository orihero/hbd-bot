"""The Telegram Login Widget check: derived key, every field signed, constant time, freshness.

WEB_AND_MINI_APP_BUILD_PLAN §2 (the key is ``SHA256(bot_token)``, never the token).
"""

from __future__ import annotations

import hashlib
import hmac
from datetime import timedelta
from typing import Any

import pytest

from bayram.webapi.settings import derive_telegram_keys
from bayram.webapi.telegram_login import (
    LOGIN_MAX_AGE,
    LoginRejection,
    TelegramLogin,
    data_check_string,
    sign_login_fields,
    verify_telegram_login,
)
from tests.conftest import FIXED_NOW
from tests.test_webapi.conftest import LOGIN_KEY, signed_login


def _verify(fields: dict[str, Any], **kwargs: Any) -> TelegramLogin | LoginRejection:
    return verify_telegram_login(fields, login_key_hex=LOGIN_KEY, now=FIXED_NOW, **kwargs)


def test_a_genuine_login_verifies_to_its_account() -> None:
    verdict = _verify(signed_login(auth_date=FIXED_NOW, username="aziz"))
    assert verdict == TelegramLogin(telegram_user_id=424242, auth_date=FIXED_NOW)


def test_the_check_matches_telegrams_documented_algorithm_for_a_real_token() -> None:
    # Arrange — Telegram's recipe, spelled out by hand from an invented bot token.
    token = "123456:invented-bot-token"
    login_key, _ = derive_telegram_keys(token)
    fields = {"auth_date": str(int(FIXED_NOW.timestamp())), "first_name": "Aziz", "id": "7"}
    check = "\n".join(f"{key}={fields[key]}" for key in sorted(fields))
    expected = hmac.new(
        hashlib.sha256(token.encode()).digest(), check.encode(), hashlib.sha256
    ).hexdigest()

    # Act
    verdict = verify_telegram_login(
        {**fields, "hash": expected}, login_key_hex=login_key, now=FIXED_NOW
    )

    # Assert
    assert data_check_string({**fields, "hash": expected}) == check
    assert sign_login_fields(fields, login_key_hex=login_key) == expected
    assert isinstance(verdict, TelegramLogin)


@pytest.mark.parametrize(
    "tamper",
    [
        pytest.param(lambda f: {**f, "id": 1}, id="another-account"),
        pytest.param(lambda f: {**f, "first_name": "Bob"}, id="edited-field"),
        pytest.param(lambda f: {**f, "is_admin": "1"}, id="added-field"),
        pytest.param(lambda f: {**f, "hash": "0" * 64}, id="zero-hash"),
        pytest.param(
            lambda f: {k: v for k, v in f.items() if k != "first_name"}, id="dropped-field"
        ),
    ],
)
def test_a_forged_login_is_a_bad_hash(tamper: Any) -> None:
    assert _verify(tamper(signed_login(auth_date=FIXED_NOW))) is LoginRejection.BAD_HASH


def test_a_login_signed_with_another_key_is_a_bad_hash() -> None:
    fields = signed_login(auth_date=FIXED_NOW)
    verdict = verify_telegram_login(fields, login_key_hex="cd" * 32, now=FIXED_NOW)
    assert verdict is LoginRejection.BAD_HASH


@pytest.mark.parametrize(
    "fields",
    [
        pytest.param({}, id="empty"),
        pytest.param({"id": 7, "auth_date": 1}, id="no-hash"),
        pytest.param({"id": 7, "hash": "xyz"}, id="hash-not-hex"),
        pytest.param({"id": True, "hash": "a" * 64}, id="bool-value"),
        pytest.param({"id": [7], "hash": "a" * 64}, id="nested-value"),
        pytest.param({"Bad-Key": "1", "hash": "a" * 64}, id="odd-key"),
        pytest.param({"id": "7", "x": "y" * 600, "hash": "a" * 64}, id="huge-value"),
    ],
)
def test_a_malformed_payload_is_refused_without_raising(fields: dict[str, Any]) -> None:
    assert _verify(fields) is LoginRejection.MALFORMED


def test_a_signed_payload_without_a_numeric_id_is_malformed() -> None:
    fields: dict[str, Any] = {"id": "abc", "auth_date": str(int(FIXED_NOW.timestamp()))}
    fields["hash"] = sign_login_fields(fields, login_key_hex=LOGIN_KEY)
    assert _verify(fields) is LoginRejection.MALFORMED


def test_a_stale_genuine_login_is_expired_not_forged() -> None:
    old = FIXED_NOW - LOGIN_MAX_AGE - timedelta(seconds=1)
    assert _verify(signed_login(auth_date=old)) is LoginRejection.EXPIRED


def test_a_login_at_the_edge_of_the_window_still_verifies() -> None:
    edge = FIXED_NOW - LOGIN_MAX_AGE
    assert isinstance(_verify(signed_login(auth_date=edge)), TelegramLogin)


def test_a_login_dated_in_the_future_is_refused() -> None:
    ahead = FIXED_NOW + timedelta(minutes=10)
    assert _verify(signed_login(auth_date=ahead)) is LoginRejection.FROM_THE_FUTURE


def test_an_expired_forgery_reports_the_hash_not_the_age() -> None:
    # The signature is checked first, so a forger never learns which refusal is "closer".
    fields = signed_login(auth_date=FIXED_NOW - timedelta(days=3))
    fields["first_name"] = "Mallory"
    assert _verify(fields) is LoginRejection.BAD_HASH


def test_a_broken_configured_key_refuses_rather_than_raises() -> None:
    fields = signed_login(auth_date=FIXED_NOW)
    verdict = verify_telegram_login(fields, login_key_hex="not-hex", now=FIXED_NOW)
    assert verdict is LoginRejection.BAD_HASH
