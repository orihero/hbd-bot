"""Tests for Rahmat webhook signature verification."""

from __future__ import annotations

import hashlib
from typing import Any

import pytest

from bayram.rhmt.ports import RhmtCallbackScheme
from bayram.rhmt.verify import rhmt_store_matches, verify_rhmt_webhook


def test_verify_webhooks_scheme_sha1_valid() -> None:
    uuid = "f47ac10b-58cc-4372-a567-0e02b2c3d479"
    invoice_id = "inv_123456"
    amount = 700000
    secret = "rhmt_secret_test_xyz"

    sign_str = f"{uuid}{invoice_id}{amount}{secret}"
    valid_sign = hashlib.sha1(sign_str.encode("utf-8")).hexdigest()

    payload = {
        "uuid": uuid,
        "invoice_id": invoice_id,
        "amount": amount,
        "sign": valid_sign,
        "status": 1,
    }

    assert verify_rhmt_webhook(payload, secret=secret, scheme=RhmtCallbackScheme.WEBHOOKS) is True
    assert verify_rhmt_webhook(payload, secret=secret, scheme="webhooks") is True
    # Case-insensitive
    payload["sign"] = valid_sign.upper()
    assert verify_rhmt_webhook(payload, secret=secret) is True


def test_verify_success_scheme_md5_valid() -> None:
    store_id = 1001
    invoice_id = "inv_9999"
    amount = 4900000
    secret = "rhmt_secret_legacy"

    sign_str = f"{store_id}{invoice_id}{amount}{secret}"
    valid_sign = hashlib.md5(sign_str.encode("utf-8")).hexdigest()

    payload = {
        "store_id": store_id,
        "invoice_id": invoice_id,
        "amount": amount,
        "sign": valid_sign,
    }

    assert verify_rhmt_webhook(payload, secret=secret, scheme=RhmtCallbackScheme.SUCCESS) is True
    assert verify_rhmt_webhook(payload, secret=secret, scheme="success") is True


def test_verify_tampered_amount_fails() -> None:
    uuid = "f47ac10b-58cc-4372-a567-0e02b2c3d479"
    invoice_id = "inv_123456"
    amount = 700000
    secret = "rhmt_secret_test_xyz"

    sign_str = f"{uuid}{invoice_id}{amount}{secret}"
    valid_sign = hashlib.sha1(sign_str.encode("utf-8")).hexdigest()

    payload = {
        "uuid": uuid,
        "invoice_id": invoice_id,
        "amount": 700001,  # tampered
        "sign": valid_sign,
    }
    assert verify_rhmt_webhook(payload, secret=secret) is False


def test_verify_tampered_secret_fails() -> None:
    uuid = "f47ac10b-58cc-4372-a567-0e02b2c3d479"
    invoice_id = "inv_123456"
    amount = 700000
    secret = "rhmt_secret_test_xyz"

    sign_str = f"{uuid}{invoice_id}{amount}{secret}"
    valid_sign = hashlib.sha1(sign_str.encode("utf-8")).hexdigest()

    payload = {
        "uuid": uuid,
        "invoice_id": invoice_id,
        "amount": amount,
        "sign": valid_sign,
    }
    assert verify_rhmt_webhook(payload, secret="wrong_secret") is False


def test_verify_empty_secret_fails() -> None:
    payload = {
        "uuid": "abc",
        "invoice_id": "123",
        "amount": 1000,
        "sign": "anything",
    }
    assert verify_rhmt_webhook(payload, secret="") is False


def test_verify_missing_or_empty_sign_fails() -> None:
    payload = {
        "uuid": "abc",
        "invoice_id": "123",
        "amount": 1000,
    }
    assert verify_rhmt_webhook(payload, secret="secret") is False

    payload["sign"] = "   "
    assert verify_rhmt_webhook(payload, secret="secret") is False


def test_verify_invalid_amount_fails() -> None:
    payload = {
        "uuid": "abc",
        "invoice_id": "123",
        "amount": "not-a-number",
        "sign": "abc",
    }
    assert verify_rhmt_webhook(payload, secret="secret") is False


# ---------------------------------------------------------------------------
# The legacy scheme pins the store (WEB_AND_MINI_APP_BUILD_PLAN §4.0 F4)
# ---------------------------------------------------------------------------
_STORE_SECRET = "rhmt_secret_legacy"


def _md5_payload(
    store_id: object, *, invoice_id: str = "inv_9999", amount: int = 700000
) -> dict[str, Any]:
    """The captured legacy shape, signed CORRECTLY for whatever ``store_id`` it names."""
    sign = hashlib.md5(f"{store_id}{invoice_id}{amount}{_STORE_SECRET}".encode()).hexdigest()
    return {"store_id": store_id, "invoice_id": invoice_id, "amount": amount, "sign": sign}


def test_a_validly_signed_callback_for_another_store_is_rejected() -> None:
    """The signature is GOOD — the secret signs for store 2002 too — but 2002 is not us."""
    payload = _md5_payload(2002)

    assert verify_rhmt_webhook(payload, secret=_STORE_SECRET, scheme="success") is True
    assert (
        verify_rhmt_webhook(payload, secret=_STORE_SECRET, scheme="success", store_id=1001) is False
    )


@pytest.mark.parametrize("configured", [1001, "1001", " 1001 "])
@pytest.mark.parametrize("sent", [1001, "1001"])
def test_our_store_matches_whether_sent_or_configured_as_a_number_or_text(
    configured: object, sent: object
) -> None:
    payload = _md5_payload(sent)
    assert (
        verify_rhmt_webhook(
            payload,
            secret=_STORE_SECRET,
            scheme=RhmtCallbackScheme.SUCCESS,
            store_id=configured,  # type: ignore[arg-type]
        )
        is True
    )


@pytest.mark.parametrize("configured", [None, 0, "", "0"])
def test_an_unconfigured_store_checks_nothing(configured: object) -> None:
    """A gateway whose .env.rhmt predates the check must keep settling, not lose every payment."""
    payload = _md5_payload(2002)
    assert (
        verify_rhmt_webhook(
            payload,
            secret=_STORE_SECRET,
            scheme="success",
            store_id=configured,  # type: ignore[arg-type]
        )
        is True
    )


@pytest.mark.parametrize("sent", ["", None, "١٠٠١", "1001x"])
def test_a_missing_or_foreign_store_is_rejected_without_raising(sent: object) -> None:
    """Non-ASCII digits would make ``compare_digest`` over ``str`` raise; bytes cannot."""
    payload = _md5_payload(sent)
    assert rhmt_store_matches(payload, 1001) is False
    assert (
        verify_rhmt_webhook(payload, secret=_STORE_SECRET, scheme="success", store_id=1001) is False
    )


def test_a_bad_signature_from_our_own_store_is_still_rejected() -> None:
    payload = _md5_payload(1001)
    payload["sign"] = "0" * 32
    assert (
        verify_rhmt_webhook(payload, secret=_STORE_SECRET, scheme="success", store_id=1001) is False
    )


def test_the_webhooks_scheme_does_not_consult_the_store() -> None:
    """Its signature covers no store id, and its payloads need not carry one."""
    uuid, invoice_id, amount, secret = "u-1", "inv_1", 700000, "rhmt_secret_test_xyz"
    sign = hashlib.sha1(f"{uuid}{invoice_id}{amount}{secret}".encode()).hexdigest()
    payload = {"uuid": uuid, "invoice_id": invoice_id, "amount": amount, "sign": sign}
    assert verify_rhmt_webhook(payload, secret=secret, scheme="webhooks", store_id=1001) is True
