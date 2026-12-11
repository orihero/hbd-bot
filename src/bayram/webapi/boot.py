"""The web API's boot refusals: every configuration that would sell a free song, or leak.

WEB_AND_MINI_APP_BUILD_PLAN §2 ("It must refuse to boot on…") and §4.0 F2. Run by the lifespan
in :mod:`bayram.webapi.app` before a connection pool is opened, in this order:

1. :func:`refuse_a_disabled_webapi` — ``BAYRAM_WEBAPI_ENABLED`` is the kill switch. Always.
2. :func:`refuse_foreign_credentials` — any other process's secret within reach.
3. :func:`refuse_a_free_web_rail` — the stub rail, no Rahmat, or a dark credit meter.
4. :func:`refuse_an_unsafe_rahmat` — placeholder Rahmat credentials, or the Rahmat sandbox.
5. :func:`refuse_missing_web_secrets` — a blank, stand-in or shared signing key.
6. :func:`refuse_insecure_origins` — a public origin that is not https.

and, once the container exists, :func:`bayram.free_song_guard.refuse_a_free_render_gate` for a
render gate that is the bare no-op provider. DEBUG logging is refused by the settings model.

**Everything but (1) fires only when ``environment == "prod"``**, the line every prod-only
refusal in this codebase draws, and (2) is a WARNING elsewhere — a shared developer ``.env`` is
normal, and a hard failure there teaches people to delete the check.

**The web surfaces sell on Rahmat alone** (DECISIONS.md D30, WEB_AND_MINI_APP_PLAN §0). So the
rail refusal is narrower than the bot's ``refuse_a_free_rail``: Payme or checkout.uz being
wired is irrelevant here — and checkout.uz's key is one this process must not even hold.

Messages name variables, never values. Nothing here opens a socket or imports a vendor adapter.
"""

from __future__ import annotations

import os
import re
from typing import Final

from dotenv import dotenv_values

from bayram.config import ENV_PREFIX, FOREIGN_SECRET_ENV_VARS, VENDOR_SECRET_FIELDS
from bayram.errors import ConfigError
from bayram.free_song_guard import (
    RhmtCredentials,
    is_placeholder_credential,
    resolve_rhmt_credentials,
)
from bayram.logging import get_logger
from bayram.rhmt.ports import RHMT_SANDBOX_BASE_URL
from bayram.rhmt.settings import RhmtSettings
from bayram.webapi.settings import WEBAPI_SECRET_FIELDS, WebApiSettings, webapi_env_file

__all__ = [
    "ADMIN_SECRET_ENV_VARS",
    "FORBIDDEN_ENV_VARS",
    "HELD_FOREIGN_ENV_VARS",
    "WEB_RAILS",
    "present_foreign_vars",
    "refuse_a_disabled_webapi",
    "refuse_a_free_web_rail",
    "refuse_an_unsafe_rahmat",
    "refuse_foreign_credentials",
    "refuse_insecure_origins",
    "refuse_missing_web_secrets",
    "rhmt_base_url_for",
    "rhmt_credentials_for",
]

_LOGGER: Final = get_logger(__name__)

#: The ``checkout_provider`` values under which Rahmat is wired — the only rail the web API
#: sells on. ``stub`` is the free-song machine; ``payme`` alone has no web rail at all.
WEB_RAILS: Final[frozenset[str]] = frozenset({"rhmt", "both"})

#: The admin panel's own secret. Spelled here rather than imported: this process must not load
#: the ``bayram.admin`` package. ``tests/test_webapi/test_boot.py`` derives the admin model's
#: ``SecretStr`` fields and asserts each is on this list, so a second admin secret cannot be
#: forgotten.
ADMIN_SECRET_ENV_VARS: Final[tuple[str, ...]] = (f"{ENV_PREFIX}ADMIN_AUDIT_HMAC_KEY",)

#: The foreign secrets this process HOLDS: the Rahmat secret creates the invoices the web
#: checkout opens (WEB_AND_MINI_APP_BUILD_PLAN §7 Q2). Every other name on
#: ``FOREIGN_SECRET_ENV_VARS`` — the Payme cashbox key today — stays forbidden, and a new one
#: added there is forbidden here without anyone editing this file.
HELD_FOREIGN_ENV_VARS: Final[frozenset[str]] = frozenset({f"{ENV_PREFIX}RHMT_SECRET"})

#: Every variable this host must not have within reach: the bot token and every vendor key
#: (``VENDOR_SECRET_FIELDS``, which includes checkout.uz's), the Payme merchant key, and the
#: admin's audit key. Derived, never restated.
FORBIDDEN_ENV_VARS: Final[tuple[str, ...]] = (
    tuple(f"{ENV_PREFIX}{name.upper()}" for name in VENDOR_SECRET_FIELDS)
    + tuple(name for name in FOREIGN_SECRET_ENV_VARS if name not in HELD_FOREIGN_ENV_VARS)
    + ADMIN_SECRET_ENV_VARS
)

#: Cloudflare's documented Turnstile TEST secrets (always pass, always fail, already spent).
#: A production web API verifying with one of them has no bot check at all.
_TURNSTILE_TEST_SECRET: Final[re.Pattern[str]] = re.compile(r"^[123]x0{30,}AA$")


# ---------------------------------------------------------------------------
# 1. The kill switch
# ---------------------------------------------------------------------------
def refuse_a_disabled_webapi(settings: WebApiSettings) -> None:
    """``BAYRAM_WEBAPI_ENABLED=false`` stops the process, in every environment."""
    if not settings.webapi_enabled:
        raise ConfigError(
            f"The web API is disabled. Set {ENV_PREFIX}WEBAPI_ENABLED=true in the file named by "
            f"{ENV_PREFIX}WEBAPI_ENV_FILE to run it.",
            context={"environment": settings.environment},
        )


# ---------------------------------------------------------------------------
# 2. Other processes' secrets
# ---------------------------------------------------------------------------
def _env_file_names() -> frozenset[str]:
    """The variable NAMES set in the web API's dotenv, upper-cased. Values never returned."""
    path = webapi_env_file()
    try:
        parsed = dotenv_values(path)
    except OSError as exc:
        _LOGGER.warning(
            "could not read the web API env file; the credential check saw the process "
            "environment only",
            extra={"event": "webapi.boot.env_file_unreadable", "path": path},
            exc_info=exc,
        )
        return frozenset()
    return frozenset(name.upper() for name, value in parsed.items() if value)


def present_foreign_vars() -> tuple[str, ...]:
    """Which forbidden variables are within reach — environment or dotenv. Names only."""
    from_file = _env_file_names()
    return tuple(name for name in FORBIDDEN_ENV_VARS if os.environ.get(name) or name in from_file)


def refuse_foreign_credentials(settings: WebApiSettings) -> None:
    """Refuse in prod, warn elsewhere, when another process's secret is within reach.

    This is the most exposed process in the system — a public browser surface — so a bot
    token here would let a compromise message every customer as the bot, a vendor key would
    spend our balance, the Payme key would forge settlements, and the admin audit key would
    forge the audit trail. None of them is anything the web API needs.
    """
    present = present_foreign_vars()
    if not present:
        return
    listed = ", ".join(present)
    if settings.is_production:
        raise ConfigError(
            "The web API must not hold another process's secret, and these are within reach "
            f"of it — in its environment or in {webapi_env_file()}: {listed}. Remove them from "
            "this unit: it serves the public web and holds only its own signing keys, the "
            "Telegram verification keys and the Rahmat credential.",
            context={"variables": list(present)},
        )
    _LOGGER.warning(
        "another process's secrets are within reach of the web API",
        extra={"event": "webapi.boot.foreign_env_present", "variables": list(present)},
    )


# ---------------------------------------------------------------------------
# 3. The rail and the credit meter
# ---------------------------------------------------------------------------
def refuse_a_free_web_rail(settings: WebApiSettings) -> None:
    """Refuse, in production, a web API that cannot take money for what it sells."""
    if not settings.is_production:
        return
    if settings.checkout_provider == "stub":
        raise ConfigError(
            f"{ENV_PREFIX}CHECKOUT_PROVIDER is 'stub' in production: the stub checkout reports "
            "every purchase paid and takes nothing, so every web song would be free. Set "
            f"{ENV_PREFIX}CHECKOUT_PROVIDER=rhmt (or both) in the web API's env file — the same "
            "value as the bot's.",
            context={"checkout_provider": settings.checkout_provider},
        )
    if settings.checkout_provider not in WEB_RAILS:
        raise ConfigError(
            f"{ENV_PREFIX}CHECKOUT_PROVIDER is '{settings.checkout_provider}' in production, "
            "but the web and Mini App sell on Rahmat only (DECISIONS.md D30), so this web API "
            f"would have no rail at all. Set {ENV_PREFIX}CHECKOUT_PROVIDER to rhmt or both.",
            context={"checkout_provider": settings.checkout_provider},
        )
    if not settings.credits_enforced:
        raise ConfigError(
            f"{ENV_PREFIX}CREDITS_ENFORCED is false in production: the render gate covers every "
            "short balance with an UNENFORCED_RENDER grant, so every song is free whatever was "
            f"paid. Set {ENV_PREFIX}CREDITS_ENFORCED=true in the web API's env file (the bot "
            "and worker must say the same).",
            context={"credits_enforced": settings.credits_enforced},
        )


# ---------------------------------------------------------------------------
# 4. Rahmat
# ---------------------------------------------------------------------------
def rhmt_credentials_for(
    settings: WebApiSettings, rhmt_settings: RhmtSettings | None = None
) -> RhmtCredentials:
    """The Rahmat credentials this process would create invoices with, NOT defaulted.

    ``.env.rhmt`` (or ``BAYRAM_RHMT_ENV_FILE``) first, then this process's own dotenv for the
    application id and store id — the bot's precedence, through the bot's function.
    """
    return resolve_rhmt_credentials(settings, rhmt_settings or RhmtSettings.from_env())


def rhmt_base_url_for(settings: WebApiSettings, rhmt_settings: RhmtSettings) -> str:
    """The Rahmat API host invoices would be created on: the bot's precedence.

    ``rhmt_checkout_base_url`` from this process's dotenv when set, else ``.env.rhmt``'s own
    (explicit ``BAYRAM_RHMT_BASE_URL``, or the host its ``BAYRAM_RHMT_IS_SANDBOX`` selects) —
    exactly ``bayram.runtime.container._build_rhmt_provider``'s expression.
    """
    explicit = settings.rhmt_checkout_base_url.strip()
    return (explicit or rhmt_settings.resolved_base_url).rstrip("/")


def refuse_an_unsafe_rahmat(
    settings: WebApiSettings, *, rhmt_settings: RhmtSettings | None = None
) -> None:
    """Refuse, in production, placeholder Rahmat credentials or the Rahmat sandbox.

    Placeholders: the invoice would be created with invented values and fail — or, worse, a
    stand-in secret is one anybody who read the repository could sign with. Sandbox: either the
    web API's own ``BAYRAM_RHMT_IS_SANDBOX`` is true, or the resolved Rahmat base URL is the
    sandbox host (``.env.rhmt``'s own flag defaults to true and selects it), and a sandbox
    "payment" takes no money while the order is rendered as paid.
    """
    if not settings.is_production:
        return
    resolved = rhmt_settings or RhmtSettings.from_env()
    missing = rhmt_credentials_for(settings, resolved).missing()
    if missing:
        listed = ", ".join(missing)
        raise ConfigError(
            "The web API sells on Rahmat, but these Rahmat credentials are blank or "
            f"placeholders in production: {listed}. Put the values Rahmat issued in .env.rhmt "
            f"(or the file named by {ENV_PREFIX}RHMT_ENV_FILE) — the secret belongs only there.",
            context={"variables": list(missing)},
        )
    if settings.rhmt_is_sandbox:
        raise ConfigError(
            f"{ENV_PREFIX}RHMT_IS_SANDBOX is true in the web API's env file in production: "
            "invoices would be created on Rahmat's sandbox, which takes no money. Set it to "
            "false.",
            context={"variables": [f"{ENV_PREFIX}RHMT_IS_SANDBOX"]},
        )
    if rhmt_base_url_for(settings, resolved) == RHMT_SANDBOX_BASE_URL:
        variables = [
            f"{ENV_PREFIX}RHMT_CHECKOUT_BASE_URL",
            f"{ENV_PREFIX}RHMT_BASE_URL",
            f"{ENV_PREFIX}RHMT_IS_SANDBOX",
        ]
        raise ConfigError(
            "The Rahmat API host resolves to the sandbox in production: "
            f"{ENV_PREFIX}RHMT_CHECKOUT_BASE_URL is unset or names it here, and .env.rhmt's "
            f"{ENV_PREFIX}RHMT_BASE_URL / {ENV_PREFIX}RHMT_IS_SANDBOX select it. Invoices there "
            f"take no money. Set {ENV_PREFIX}RHMT_IS_SANDBOX=false in .env.rhmt, or "
            f"{ENV_PREFIX}RHMT_CHECKOUT_BASE_URL to the production host here — the bot's "
            "precedence.",
            context={"variables": variables},
        )


# ---------------------------------------------------------------------------
# 5. The web API's own secrets
# ---------------------------------------------------------------------------
def refuse_missing_web_secrets(settings: WebApiSettings) -> None:
    """Refuse, in production, a blank or stand-in secret, a TEST Turnstile key or a shared key.

    Every secret is required in production: without the session key nobody can sign in,
    without the media key no link verifies, without the Telegram keys no login or ``initData``
    verifies, and without a real Turnstile secret the free lyric write has no bot check.
    """
    if not settings.is_production:
        return
    missing = [
        f"{ENV_PREFIX}{name.upper()}"
        for name in WEBAPI_SECRET_FIELDS
        if is_placeholder_credential(settings.secret(name))
    ]
    if missing:
        raise ConfigError(
            "These web API secrets are blank or placeholders in production: "
            f"{', '.join(missing)}. Generate the signing keys with "
            '`python -c "import secrets; print(secrets.token_urlsafe(48))"`, derive the '
            "Telegram keys with `python -m bayram.webapi.derive_keys`, and copy the Turnstile "
            "secret from the Cloudflare dashboard.",
            context={"variables": missing},
        )
    if _TURNSTILE_TEST_SECRET.fullmatch(settings.secret("webapi_turnstile_secret")):
        raise ConfigError(
            f"{ENV_PREFIX}WEBAPI_TURNSTILE_SECRET is one of Cloudflare's documented TEST "
            "secrets in production: it passes (or fails) every token, so the web has no bot "
            "check. Use the widget's real secret.",
            context={"variables": [f"{ENV_PREFIX}WEBAPI_TURNSTILE_SECRET"]},
        )
    if settings.secret("webapi_session_key") == settings.secret("webapi_media_url_key"):
        raise ConfigError(
            f"{ENV_PREFIX}WEBAPI_SESSION_KEY and {ENV_PREFIX}WEBAPI_MEDIA_URL_KEY are the same "
            "value in production. They must differ: a leaked media key may only mint media "
            "links, never sessions, and rotating one must not log everybody out.",
            context={
                "variables": [
                    f"{ENV_PREFIX}WEBAPI_SESSION_KEY",
                    f"{ENV_PREFIX}WEBAPI_MEDIA_URL_KEY",
                ]
            },
        )


# ---------------------------------------------------------------------------
# 6. Origins
# ---------------------------------------------------------------------------
def refuse_insecure_origins(settings: WebApiSettings) -> None:
    """Refuse, in production, a public or share origin that is not https.

    The CSP's ``media-src`` and the API's ``Origin`` check are built from these, and an
    ``http://`` origin in production would be one a network attacker can serve.
    """
    if not settings.is_production:
        return
    insecure = [
        f"{ENV_PREFIX}{field.upper()}"
        for field, value in (
            ("webapi_public_origin", settings.webapi_public_origin),
            ("webapi_share_origin", settings.share_origin),
        )
        if not value.startswith("https://")
    ]
    if insecure:
        raise ConfigError(
            f"These web API origins are not https in production: {', '.join(insecure)}. Set "
            "BAYRAM_WEBAPI_PUBLIC_ORIGIN to https://bayrambot.uz (the share origin defaults "
            "to it).",
            context={"variables": insecure},
        )
