"""Signature verification for Rahmat / MultiCard webhooks.

Multicard/Rahmat supports two signature schemes:
  1. 'webhooks' (recommended): sha1(uuid + invoice_id + amount + secret)
  2. 'success' (legacy):        md5(store_id + invoice_id + amount + secret)

Both amounts are formatted as integer tiyin (e.g. 700000).

**The legacy scheme also pins the store** (``WEB_AND_MINI_APP_BUILD_PLAN §4.0 F4``). Its
signature covers ``store_id``, but covering a field only proves the signer chose it — not that
it chose OUR store. A secret that signs for more than one store (a sandbox store and a live
one issued to the same merchant, or a store retired and re-issued) would otherwise have a
callback for store A settle an intent we opened against store B, because ``invoice_id`` is the
only thing the settlement looks up. So when a store id is configured, a callback naming any
other store is rejected exactly as a bad signature is: same ``False``, same 400 "invalid
signature" from the service, nothing that tells a prober which half failed.
"""

from __future__ import annotations

import hashlib
import hmac
from typing import Any

from bayram.rhmt.ports import DEFAULT_CALLBACK_SCHEME, RhmtCallbackScheme

__all__ = ["rhmt_store_matches", "verify_rhmt_webhook"]


def rhmt_store_matches(payload: dict[str, Any], store_id: int | str | None) -> bool:
    """Whether the callback's ``store_id`` is the store we are configured as.

    ``store_id`` blank, ``None`` or ``0`` means "not configured" and answers True: there is
    nothing to compare against, and rejecting every callback on a gateway whose ``.env.rhmt``
    predates this check would lose every payment instead of guarding any. The store id is not a
    secret, but the comparison is constant-time anyway (``hmac.compare_digest`` over bytes, so
    a non-ASCII value in an attacker's payload cannot raise) because it sits next to one and
    costs nothing.

    Both sides are compared as their trimmed decimal TEXT: Rahmat sends the id as a JSON number
    in the captured payloads, and a string in some of its documentation, and either must match.
    """
    expected = str(store_id if store_id is not None else "").strip()
    if not expected or expected == "0":
        return True
    presented = str(payload.get("store_id") if payload.get("store_id") is not None else "").strip()
    return hmac.compare_digest(presented.encode("utf-8"), expected.encode("utf-8"))


def verify_rhmt_webhook(
    payload: dict[str, Any],
    *,
    secret: str,
    scheme: str | RhmtCallbackScheme = DEFAULT_CALLBACK_SCHEME,
    store_id: int | str | None = None,
) -> bool:
    """Verify that an inbound callback from Rahmat was signed with ``secret``.

    Returns False immediately if secret is blank, sign is missing, or the signature
    does not match. Case-insensitive comparison via hmac.compare_digest.

    Under the legacy ``success`` scheme, also returns False when ``store_id`` is configured and
    the callback names a different store (:func:`rhmt_store_matches`; §4.0 F4). The ``webhooks``
    scheme's signature does not cover a store id, so ``store_id`` is not consulted there.
    """
    if not secret:
        return False

    sign = str(payload.get("sign") or "").strip()
    if not sign:
        return False

    invoice_id = str(payload.get("invoice_id") or "")
    amount_raw = payload.get("amount")
    try:
        amount_int = int(amount_raw)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return False

    scheme_str = scheme.value if isinstance(scheme, RhmtCallbackScheme) else str(scheme).lower()

    if scheme_str == RhmtCallbackScheme.SUCCESS.value:
        payload_store_id = str(payload.get("store_id") or "")
        sign_string = f"{payload_store_id}{invoice_id}{amount_int}{secret}"
        expected = hashlib.md5(sign_string.encode("utf-8")).hexdigest()
        # Both comparisons always run, and are combined without short-circuiting, so the time
        # taken does not say whether it was the store or the signature that failed.
        signature_ok = hmac.compare_digest(expected.lower(), sign.lower())
        store_ok = rhmt_store_matches(payload, store_id)
        return signature_ok & store_ok

    uuid = str(payload.get("uuid") or "")
    sign_string = f"{uuid}{invoice_id}{amount_int}{secret}"
    expected = hashlib.sha1(sign_string.encode("utf-8")).hexdigest()
    return hmac.compare_digest(expected.lower(), sign.lower())
