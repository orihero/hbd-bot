"""Configuration model for Rahmat (rhmt.uz / MultiCard) acquiring rail."""

from __future__ import annotations

from typing import Any, Final, Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from bayram.config import ENV_PREFIX, resolve_env_file
from bayram.errors import ConfigError
from bayram.rhmt.ports import (
    DEFAULT_RHMT_RETURN_URL,
    RHMT_PROD_BASE_URL,
    RHMT_SANDBOX_BASE_URL,
    RhmtCallbackScheme,
)

__all__ = [
    "RhmtSettings",
    "RHMT_ENV_FILE",
    "RHMT_ENV_FILE_VAR",
    "build_rhmt_settings",
    "refuse_an_unverifiable_callback_scheme",
]

RHMT_ENV_FILE: Final[str] = ".env.rhmt"
RHMT_ENV_FILE_VAR: Final[str] = f"{ENV_PREFIX}RHMT_ENV_FILE"


class RhmtSettings(BaseSettings):
    """Settings required for the Rahmat (rhmt.uz) payment rail.

    Loaded from .env.rhmt (or BAYRAM_RHMT_ENV_FILE).
    """

    model_config = SettingsConfigDict(
        env_prefix=ENV_PREFIX,
        extra="ignore",
        populate_by_name=True,
    )

    rhmt_application_id: str = Field(
        default="",
        max_length=128,
        description="Application ID provided by Rahmat / MultiCard onboarding.",
    )
    rhmt_secret: SecretStr = Field(
        default=SecretStr(""),
        description="API secret key provided by Rahmat (used for auth and webhook verification).",
    )
    rhmt_store_id: int = Field(
        default=0,
        description="Merchant Store ID provided by Rahmat.",
    )
    rhmt_base_url: str = Field(
        default="",
        max_length=255,
        description="Override for Rahmat API base URL. If empty, derived from is_sandbox.",
    )
    rhmt_callback_url: str = Field(
        default="https://pay.bayrambot.uz/rhmt/callback",
        max_length=255,
        description="Our public URL that Rahmat sends payment webhooks to.",
    )
    rhmt_return_url: str = Field(
        default=DEFAULT_RHMT_RETURN_URL,
        max_length=255,
        description="Where customer is returned after completing payment on Rahmat checkout.",
    )
    rhmt_is_sandbox: bool = Field(
        default=True,
        description="Whether to target Rahmat test sandbox (dev-mesh.multicard.uz).",
    )
    #: The default stays ``webhooks`` although Rahmat has only ever sent us ``success``
    #: callbacks (sandbox capture, 2026-09-30): changing it would silently re-hash every
    #: callback on every dev box and test that relies on the default today. Production is
    #: guarded instead — :func:`refuse_an_unverifiable_callback_scheme` (§4.0 F4).
    rhmt_callback_scheme: Literal["webhooks", "success"] = Field(
        default="webhooks",
        description="Signature scheme: 'webhooks' (sha1) or 'success' (md5).",
    )
    rhmt_intent_ttl_s: int = Field(
        default=43_200,
        ge=60,
        le=86_400,
        description="How long an opened intent stays payable (seconds).",
    )
    rhmt_environment: Literal["dev", "staging", "prod"] = Field(
        default="dev",
        description="Runtime environment tier.",
    )

    @property
    def resolved_base_url(self) -> str:
        if self.rhmt_base_url.strip():
            return self.rhmt_base_url.strip().rstrip("/")
        return RHMT_SANDBOX_BASE_URL if self.rhmt_is_sandbox else RHMT_PROD_BASE_URL

    @classmethod
    def from_env(cls, env_file_override: str | None = None) -> RhmtSettings:
        return build_rhmt_settings(env_file_override=env_file_override)


def build_rhmt_settings(
    env_file_override: str | None = None,
    **kwargs: Any,
) -> RhmtSettings:
    """Build RhmtSettings, locating the appropriate env file if not passed."""
    file_path = env_file_override or resolve_env_file(RHMT_ENV_FILE_VAR, RHMT_ENV_FILE)
    values: dict[str, Any] = {"_env_file": file_path, **kwargs}
    return RhmtSettings(**values)


def refuse_an_unverifiable_callback_scheme(scheme: str, *, is_production: bool) -> None:
    """Refuse, in production, a Rahmat callback scheme that cannot verify what Rahmat sends.

    ``WEB_AND_MINI_APP_BUILD_PLAN §4.0 F4``. Rahmat posts our ``callback_url`` the LEGACY
    ``success`` shape: ``sign`` is md5(store_id + invoice_id + amount + secret) and there is no
    ``status`` field (captured from a sandbox payment, 2026-09-30). Under ``webhooks`` the
    gateway hashes sha1 over ``uuid`` instead, so every real callback fails verification, is
    answered 400 "invalid signature", and the customer's money is taken with nothing granted —
    silently, one customer at a time. The code default is ``webhooks``; only an env line on the
    host stands between a deploy and that outcome, which is what this check replaces.

    **Production only** (``is_production`` is the caller's own ``environment == "prod"``
    predicate — ``Settings.is_production`` in the bot, ``PaymeSettings.is_production`` in the
    gateway), the line every other prod-only refusal in this codebase draws. A dev box keeps
    whichever scheme its tests and fixtures assume.

    **Deliberately NOT exempted for ``rhmt_is_sandbox``**, although the plan's row reads "when
    not sandbox". The sandbox callback we captured IS the md5 shape, so a sandbox rail on
    ``webhooks`` loses payments exactly as a live one does; and the gateway — the one process
    that verifies — reads ``rhmt_is_sandbox`` from ``.env.rhmt`` where it defaults to TRUE and
    nothing in the gateway uses it, so a sandbox exemption there would be an exemption almost
    every production gateway silently qualifies for.

    It cannot trip a correctly configured production host, because a host on ``webhooks`` is
    not one: it rejects every Rahmat payment. The caller decides when Rahmat is in play and
    what a refusal costs. Today the only caller is the Payme gateway
    (``bayram.payme.app._is_rhmt_scheme_verifiable``), which asks only when a Rahmat secret is
    present and turns the refusal into "the Rahmat service is not attached" plus a CRITICAL
    line — NOT a failed lifespan, because the same process serves the Payme Merchant API and a
    missing line in ``.env.rhmt`` must not take a working rail down with the broken one.
    """
    if not is_production:
        return
    normalised = scheme.strip().lower()
    if normalised == RhmtCallbackScheme.SUCCESS.value:
        return
    raise ConfigError(
        f"{ENV_PREFIX}RHMT_CALLBACK_SCHEME is '{scheme}' in production, but Rahmat signs its "
        "payment callbacks with the legacy md5 'success' scheme and sends no status field: "
        "every real callback would fail verification and be answered 400, so customers would "
        f"pay and receive nothing. Set {ENV_PREFIX}RHMT_CALLBACK_SCHEME=success in .env.rhmt "
        f"(or the file named by {ENV_PREFIX}RHMT_ENV_FILE).",
        context={
            "variables": [f"{ENV_PREFIX}RHMT_CALLBACK_SCHEME"],
            "callback_scheme": scheme,
        },
    )
