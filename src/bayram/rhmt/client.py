"""The outbound HTTP client for the Rahmat / MultiCard REST API.

Handles:
  - Token authentication: POST /auth {application_id, secret}
  - Bearer token caching with early refresh (-60s)
  - 401 recovery (token invalidation and single retry)
  - Invoice creation: POST /payment/invoice
  - Payment status lookup: GET /payment/{uuid} (by PAYMENT uuid)
  - Invoice status lookup: GET /payment/invoice/{uuid} (by INVOICE uuid — the reconcile poll's)

Amounts are always in UZS tiyin (minor units, 1 UZS = 100 tiyin) end-to-end.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from time import time
from typing import Any, Final, Protocol

import httpx

from bayram.contracts import Err, Result, err, ok
from bayram.errors import PaymentError
from bayram.logging import get_logger
from bayram.rhmt.ports import RHMT_PROD_BASE_URL, RHMT_SANDBOX_BASE_URL

__all__ = [
    "RhmtClient",
    "RhmtInvoice",
    "RhmtInvoiceState",
    "RhmtStatusApi",
    "DEFAULT_TIMEOUT_S",
    "read_invoice",
]

_LOG = get_logger(__name__)

DEFAULT_TIMEOUT_S: Final[float] = 10.0
_REFRESH_LEAD_TIME_S: Final[int] = 60


@dataclass(frozen=True, slots=True)
class RhmtInvoice:
    """An invoice created at Rahmat, holding the checkout URL to redirect the customer to."""

    uuid: str
    invoice_id: str
    amount_minor: int
    checkout_url: str
    status: str
    raw: dict[str, Any]


@dataclass(frozen=True, slots=True)
class RhmtInvoiceState:
    """What ``GET /payment/invoice/{uuid}`` says about one invoice, as the reconcile poll reads it.

    ``status`` is the invoice's PAYMENT status (``data.payment.status``), lower-cased and
    stripped; ``""`` when the invoice carries no payment yet or no status — which the poll
    treats as "not paid", never as paid. ``amount_minor`` and ``invoice_id`` are ``None`` when
    absent or unreadable, and the poll refuses to settle on a paid answer missing either,
    because both are what the settlement checks the payment against. ``payment_uuid`` is the
    PAYMENT's own uuid (the one a callback carries as ``uuid``), ``None`` when absent.
    ``paid_at`` is ``payment_time`` read as Tashkent time (GMT+5, which is how Multicard states
    it) and converted to UTC, ``None`` when absent or unreadable.
    """

    uuid: str
    status: str
    amount_minor: int | None
    invoice_id: str | None
    payment_uuid: str | None
    paid_at: datetime | None
    raw: dict[str, Any]


class RhmtStatusApi(Protocol):
    """The one vendor call the worker's reconcile poll makes. :class:`RhmtClient` satisfies it;
    the tests' scripted fake does too, so no test ever reaches Rahmat."""

    async def invoice_status(self, uuid: str) -> Result[RhmtInvoiceState]: ...


#: Multicard states every instant as Tashkent wall-clock time, ``YYYY-mm-dd HH:MM:SS``.
_TASHKENT_OFFSET: Final[timedelta] = timedelta(hours=5)


def read_invoice(body: dict[str, Any], *, uuid: str) -> RhmtInvoiceState:
    """Read a ``GET /payment/invoice/{uuid}`` body. Never raises.

    The documented shape (docs.multicard.uz, "Получение информации о созданном инвойсе") is
    ``{"success": true, "data": {invoice}}`` where the invoice carries ``amount`` (tiyin),
    ``invoice_id`` (ours) and a ``payment`` object with ``uuid``, ``status``,
    ``payment_amount``, ``store_invoice_id`` and ``payment_time``. The status is read from
    ``payment`` ONLY: the invoice itself has no status field, and guessing one from elsewhere
    is how a draft gets read as paid. The amount is the payment's ``payment_amount`` (the
    principal, before any commission the payer bears), falling back to the invoice's
    ``amount``; the reference is the invoice's ``invoice_id``, falling back to the payment's
    ``store_invoice_id``.
    """
    raw_data = body.get("data")
    data: dict[str, Any] = raw_data if isinstance(raw_data, dict) else {}
    raw_payment = data.get("payment")
    payment: dict[str, Any] = raw_payment if isinstance(raw_payment, dict) else {}
    status = str(payment.get("status") or "").strip().lower()
    amount = _int_or_none(payment.get("payment_amount"))
    if amount is None:
        amount = _int_or_none(data.get("amount"))
    invoice_id = (
        str(data.get("invoice_id") or payment.get("store_invoice_id") or "").strip() or None
    )
    payment_uuid = str(payment.get("uuid") or "").strip() or None
    return RhmtInvoiceState(
        uuid=str(data.get("uuid") or uuid),
        status=status,
        amount_minor=amount,
        invoice_id=invoice_id,
        payment_uuid=payment_uuid,
        paid_at=_tashkent_instant(payment.get("payment_time")),
        raw=body,
    )


def _int_or_none(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _tashkent_instant(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        local = datetime.strptime(str(value).strip(), "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None
    return (local - _TASHKENT_OFFSET).replace(tzinfo=UTC)


class RhmtClient:
    """Async client communicating with the Rahmat / MultiCard REST API.

    Cached bearer token is refreshed automatically. A 401 response forces a fresh token
    and retries the request exactly once.
    """

    def __init__(
        self,
        *,
        application_id: str,
        secret: str,
        base_url: str = RHMT_PROD_BASE_URL,
        is_sandbox: bool = False,
        timeout_s: float = DEFAULT_TIMEOUT_S,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._application_id = application_id.strip()
        self._secret = secret.strip()
        default_url = RHMT_SANDBOX_BASE_URL if is_sandbox else RHMT_PROD_BASE_URL
        self._base_url = (base_url or default_url).rstrip("/")
        self._timeout_s = timeout_s
        self._http = http_client or httpx.AsyncClient(timeout=timeout_s)
        self._owns_http = http_client is None

        self._token: str | None = None
        self._token_expires_at: float = 0.0
        self._lock = asyncio.Lock()

    @property
    def base_url(self) -> str:
        return self._base_url

    async def authenticate(self, *, force_refresh: bool = False) -> Result[str]:
        """Obtain or return a valid cached bearer token."""
        async with self._lock:
            now = time()
            lead_time = self._token_expires_at - _REFRESH_LEAD_TIME_S
            if not force_refresh and self._token and now < lead_time:
                return ok(self._token)

            url = f"{self._base_url}/auth"
            payload = {
                "application_id": self._application_id,
                "secret": self._secret,
            }
            try:
                response = await self._http.post(url, json=payload)
            except Exception as exc:
                _LOG.error(
                    "failed to connect to rahmat auth endpoint",
                    extra={"error": str(exc), "url": url},
                )
                return err(PaymentError(f"Rahmat auth network error: {exc}", context={"url": url}))

            if response.status_code != 200:
                _LOG.error(
                    "rahmat auth returned non-200 status",
                    extra={"status_code": response.status_code, "body": response.text[:200]},
                )
                return err(
                    PaymentError(
                        f"Rahmat auth failed with status {response.status_code}",
                        context={"status_code": response.status_code},
                    )
                )

            try:
                body = response.json()
            except Exception as exc:
                return err(PaymentError(f"Rahmat auth response is not JSON: {exc}"))

            token = body.get("token")
            if not token:
                return err(
                    PaymentError(
                        "Rahmat auth response contained no token",
                        context={"body": body},
                    )
                )

            self._token = str(token)
            # Multicard expiry format: "YYYY-MM-DD HH:MM:SS" in GMT+5
            expiry_str = body.get("expiry")
            self._token_expires_at = self._parse_expiry(expiry_str, fallback_seconds=3600)

            _LOG.info(
                "rahmat authenticated successfully",
                extra={"expires_at": self._token_expires_at},
            )
            return ok(self._token)

    async def create_invoice(
        self,
        *,
        store_id: int,
        amount_minor: int,
        invoice_id: str,
        callback_url: str,
        return_url: str,
        language: str = "uz",
        ofd: list[dict[str, Any]] | None = None,
        ttl_s: int | None = None,
    ) -> Result[RhmtInvoice]:
        """Create a payment invoice at Rahmat and receive the checkout URL.

        Amount must be in tiyins (integer).
        """
        payload: dict[str, Any] = {
            "store_id": int(store_id),
            "amount": int(amount_minor),
            "invoice_id": str(invoice_id),
            "callback_url": callback_url,
            "lang": _checkout_lang(language),
        }
        if ttl_s is not None:
            payload["ttl"] = int(ttl_s)
        # Omitted when blank (the boot could not learn the bot's username) rather than sent empty.
        if return_url.strip():
            payload["return_url"] = return_url
        if ofd is not None:
            payload["ofd"] = ofd

        resp = await self._request("POST", "/payment/invoice", json_payload=payload)
        if isinstance(resp, Err):
            return resp

        body = resp.value
        raw_data = body.get("data")
        data: dict[str, Any] = raw_data if isinstance(raw_data, dict) else body

        uuid = data.get("uuid")
        checkout_url = data.get("checkout_url")
        if not uuid or not checkout_url:
            return err(
                PaymentError(
                    "Rahmat invoice creation returned missing uuid or checkout_url",
                    context={"response": body},
                )
            )

        invoice = RhmtInvoice(
            uuid=str(uuid),
            invoice_id=str(data.get("invoice_id") or invoice_id),
            amount_minor=int(data.get("amount") or amount_minor),
            checkout_url=str(checkout_url),
            status=str(data.get("status") or "draft"),
            raw=body,
        )
        return ok(invoice)

    async def get_payment(self, uuid: str) -> Result[dict[str, Any]]:
        """Query payment status by payment uuid."""
        return await self._request("GET", f"/payment/{uuid}")

    async def get_invoice(self, uuid: str) -> Result[dict[str, Any]]:
        """Query an invoice — and the payment made against it — by INVOICE uuid."""
        return await self._request("GET", f"/payment/invoice/{uuid}")

    async def invoice_status(self, uuid: str) -> Result[RhmtInvoiceState]:
        """:meth:`get_invoice`, read into a :class:`RhmtInvoiceState`. Satisfies
        :class:`RhmtStatusApi`.

        The poll holds INVOICE uuids (what ``POST /payment/invoice`` returns), and
        ``GET /payment/{uuid}`` is keyed by the PAYMENT uuid — a different value, which a
        callback carries beside ``invoice_uuid``. Asking the payment endpoint with an invoice
        uuid would only ever answer "not found". An unknown uuid, a cancelled invoice
        (``ERROR_TRANS_NOT_READY``) and a network failure all arrive as ``Err``.
        """
        res = await self.get_invoice(uuid)
        if isinstance(res, Err):
            return res
        return ok(read_invoice(res.value, uuid=uuid))

    async def aclose(self) -> None:
        """Close underlying HTTP client if owned."""
        if self._owns_http:
            await self._http.aclose()

    # --- Internals ---

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json_payload: dict[str, Any] | None = None,
    ) -> Result[dict[str, Any]]:
        """Call an authenticated Rahmat endpoint with 401 token refresh retry."""
        token_res = await self.authenticate()
        if isinstance(token_res, Err):
            return token_res
        token = token_res.value

        url = f"{self._base_url}{path}"
        headers = {
            "Authorization": f"Bearer {token}",
            "X-Access-Token": token,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

        try:
            response = await self._http.request(method, url, json=json_payload, headers=headers)
        except Exception as exc:
            _LOG.error(
                "rahmat request network failure",
                extra={"method": method, "url": url, "error": str(exc)},
            )
            return err(PaymentError(f"Rahmat API network error: {exc}", context={"url": url}))

        if response.status_code == 401:
            # Drop token and retry once
            _LOG.warning(
                "rahmat returned 401, refreshing token and retrying once",
                extra={"url": url},
            )
            token_res = await self.authenticate(force_refresh=True)
            if isinstance(token_res, Err):
                return token_res
            token = token_res.value
            headers["Authorization"] = f"Bearer {token}"
            headers["X-Access-Token"] = token
            try:
                response = await self._http.request(method, url, json=json_payload, headers=headers)
            except Exception as exc:
                return err(
                    PaymentError(
                        f"Rahmat API retry network error: {exc}",
                        context={"url": url},
                    )
                )

        try:
            body = response.json()
        except Exception as exc:
            return err(
                PaymentError(
                    f"Rahmat returned non-JSON response ({response.status_code}): {exc}",
                    context={"status_code": response.status_code, "text": response.text[:200]},
                )
            )

        if not response.is_success or (isinstance(body, dict) and body.get("success") is False):
            error_msg = "Rahmat request failed"
            if isinstance(body, dict) and "error" in body:
                err_data = body["error"]
                if isinstance(err_data, dict):
                    error_msg = err_data.get("details") or err_data.get("code") or error_msg
                else:
                    error_msg = str(err_data)
            return err(
                PaymentError(
                    error_msg,
                    context={"status_code": response.status_code, "body": body},
                )
            )

        return ok(body)

    @staticmethod
    def _parse_expiry(expiry_str: str | None, *, fallback_seconds: int = 3600) -> float:
        """Parse Multicard's 'YYYY-MM-DD HH:MM:SS' into unix timestamp."""
        now = time()
        if not expiry_str:
            return now + fallback_seconds
        try:
            dt = datetime.strptime(str(expiry_str).strip(), "%Y-%m-%d %H:%M:%S")
            # Assume Tashkent time (UTC+5)
            tz_offset = UTC
            # Convert to timestamp
            ts = dt.replace(tzinfo=tz_offset).timestamp() - (5 * 3600)
            return ts if ts > now else now + fallback_seconds
        except Exception:
            return now + fallback_seconds


def _checkout_lang(language: str) -> str:
    """Multicard's checkout page speaks ru, uz and en; Uzbek in either script is ``uz``."""
    if language.startswith("ru"):
        return "ru"
    if language.startswith("en"):
        return "en"
    return "uz"
