"""The web API's configuration: the domain half, plus the web secrets and nothing else.

WEB_AND_MINI_APP_BUILD_PLAN §2 and §4.5. :class:`WebApiSettings` extends
:class:`bayram.config.DomainSettings` — pricing, currency, the credit policy and the rail
switches, the knobs every selling surface must agree with the bot on — and adds what only this
process holds:

* the **session signing key** (web sessions and the Mini App's short-lived bearer);
* the **media-URL HMAC key** (``/m/{exp}/{sig}/{key}``, :mod:`bayram.media_urls`);
* the **Telegram verification material** — NOT the bot token. The Login Widget is verified
  with ``SHA256(bot_token)`` and Mini App ``initData`` with ``HMAC_SHA256("WebAppData",
  bot_token)``; both are one-way derivations, so this process can check a Telegram signature
  without being able to act as the bot. :func:`derive_telegram_keys` computes them;
* the **Turnstile secret** (the web wizard's bot check);
* the database and Redis URLs.

**The Rahmat create-invoice credential is held by this process, but not in this model.** It is
read through :class:`bayram.rhmt.settings.RhmtSettings` from the one Rahmat file every process
already reads (``.env.rhmt``, or the file ``BAYRAM_RHMT_ENV_FILE`` names), with the application
id and store id falling back to this process's own dotenv — the precedence the bot uses
(``bayram.free_song_guard.resolve_rhmt_credentials``). One copy of the secret, not a mirrored
one. Why the web API holds it at all is WEB_AND_MINI_APP_BUILD_PLAN §7 Q2.

**Its own dotenv, through its own pointer.** ``BAYRAM_WEBAPI_ENV_FILE`` selects the file
(``/etc/bayram/webapi.env`` on the host); it is read from the process environment only, for
the reason :data:`bayram.config.ENV_FILE_VAR` states, and it is a separate variable from
``BAYRAM_ENV_FILE`` for the reason :data:`bayram.payme.settings.PAYME_ENV_FILE_VAR` states: one
knob deriving both paths is one edit away from handing the public web process the bot token.

**The domain fields must be mirrored from the bot's dotenv.** ``BAYRAM_ENVIRONMENT``,
``BAYRAM_CHECKOUT_PROVIDER``, ``BAYRAM_CREDITS_ENFORCED``, the prices and the plan switch are
read from ``webapi.env`` too, because the bot's file holds the Telegram token and is
``InaccessiblePaths`` to this unit. docs/deployment/13-webapi.md lists them.

Every boot refusal that needs more than one field lives in :mod:`bayram.webapi.boot`; the two
validators here are the ones that are properties of the values alone.
"""

from __future__ import annotations

import hashlib
import hmac
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Final, Literal, Self

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic import ValidationError as PydanticValidationError
from pydantic_settings import SettingsConfigDict
from pydantic_settings.exceptions import SettingsError

from bayram.app.lyrics.queued import DEFAULT_LYRIC_WAIT_S
from bayram.config import ENV_PREFIX, DomainSettings, LogLevel, resolve_env_file
from bayram.errors import ConfigError

__all__ = [
    "DEFAULT_PUBLIC_ORIGIN",
    "MIN_KEY_CHARS",
    "TELEGRAM_WEBAPP_HMAC_KEY",
    "WEBAPI_ENV_FILE",
    "WEBAPI_ENV_FILE_VAR",
    "WEBAPI_SECRET_FIELDS",
    "WebApiEnvironment",
    "WebApiSettings",
    "build_webapi_settings",
    "derive_telegram_keys",
    "webapi_env_file",
]

#: Never ``.env``, ``.env.admin`` or ``.env.payme``: one process, one file, one blast radius.
WEBAPI_ENV_FILE: Final[str] = ".env.webapi"

#: Selects a different one — ``BAYRAM_WEBAPI_ENV_FILE=/etc/bayram/webapi.env``, which is what
#: ``deploy/systemd/bayram-webapi.service`` sets. Read from the process environment only.
WEBAPI_ENV_FILE_VAR: Final[str] = f"{ENV_PREFIX}WEBAPI_ENV_FILE"

#: Every secret on this model, by field NAME. Each one is a ``SecretStr`` (a test pins that), so
#: ``repr()``, ``model_dump()`` and the boot log render ``**********`` rather than the value.
WEBAPI_SECRET_FIELDS: Final[tuple[str, ...]] = (
    "webapi_session_key",
    "webapi_media_url_key",
    "webapi_telegram_login_key",
    "webapi_telegram_webapp_key",
    "webapi_turnstile_secret",
)

#: The shortest signing key accepted, in characters. A ``secrets.token_urlsafe(48)`` is 64; 32
#: is the floor :class:`bayram.media_urls.HmacMediaSigner` enforces in bytes, and an ASCII key of
#: 32 characters is 32 bytes.
MIN_KEY_CHARS: Final[int] = 32

#: The HMAC key Telegram documents for deriving the ``initData`` secret from a bot token.
TELEGRAM_WEBAPP_HMAC_KEY: Final[bytes] = b"WebAppData"

#: Where a developer's browser reaches this process (``make webapi``). Production sets
#: ``https://app.bayrambot.uz``.
DEFAULT_PUBLIC_ORIGIN: Final[str] = "http://127.0.0.1:8092"

#: Closed, for :data:`bayram.payme.settings.PaymeEnvironment`'s reason: ``prod`` is what arms
#: every refusal in :mod:`bayram.webapi.boot`, so ``production`` must be a boot failure rather
#: than a silently disarmed web API.
type WebApiEnvironment = Literal["dev", "staging", "prod"]

_DEBUG_LEVEL: Final[str] = "DEBUG"

#: ``scheme://host[:port]`` and nothing else — no path, no trailing slash, no credentials. The
#: value is spliced into the CSP and compared against ``Origin`` headers, so it is refused at
#: boot rather than normalised.
_ORIGIN: Final[re.Pattern[str]] = re.compile(
    r"^https?://[a-z0-9]([a-z0-9.-]*[a-z0-9])?(:\d{1,5})?$"
)

#: Origins ``dev`` accepts on top of the configured one: the API itself and the Vite dev server,
#: each under both loopback spellings. Never consulted outside ``dev``.
_DEV_EXTRA_ORIGINS: Final[tuple[str, ...]] = (
    "http://127.0.0.1:8092",
    "http://localhost:8092",
    "http://127.0.0.1:5175",
    "http://localhost:5175",
)

#: A SHA-256 digest in lower-case hex: the shape of both derived Telegram keys.
_HEX_DIGEST: Final[re.Pattern[str]] = re.compile(r"^[0-9a-f]{64}$")


def webapi_env_file() -> str:
    """Which dotenv file the web API reads. See :data:`WEBAPI_ENV_FILE_VAR`.

    Reads the module global at call time, so a test that monkeypatches :data:`WEBAPI_ENV_FILE`
    redirects every reader of it — including the boot scan, which must read the file that was
    actually loaded.
    """
    return resolve_env_file(WEBAPI_ENV_FILE_VAR, WEBAPI_ENV_FILE)


def derive_telegram_keys(bot_token: str) -> tuple[str, str]:
    """``(login_key, webapp_key)`` for a bot token, both lower-case hex. Pure; logs nothing.

    * ``login_key`` = ``SHA256(bot_token)`` — the Login Widget's ``secret_key``;
    * ``webapp_key`` = ``HMAC_SHA256(key="WebAppData", msg=bot_token)`` — the Mini App
      ``initData`` ``secret_key``.

    Run once by the operator (``python -m bayram.webapi.derive_keys``), never at boot: the point
    is that this process is never handed the token the keys came from.
    """
    token = bot_token.strip().encode()
    if not token:
        raise ValueError("a bot token is required to derive the Telegram verification keys")
    login_key = hashlib.sha256(token).hexdigest()
    webapp_key = hmac.new(TELEGRAM_WEBAPP_HMAC_KEY, token, hashlib.sha256).hexdigest()
    return login_key, webapp_key


class WebApiSettings(DomainSettings):
    """The web API's whole configuration surface. Immutable once loaded.

    Build one with :func:`build_webapi_settings`, which converts a validation failure into a
    ``ConfigError`` naming the offending ``BAYRAM_*`` variable. No aliases: every variable is
    ``BAYRAM_`` + the field name upper-cased, which is what ``.env.example`` documents.
    """

    model_config = SettingsConfigDict(
        env_prefix=ENV_PREFIX,
        env_file=WEBAPI_ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True,
    )

    # -- runtime -------------------------------------------------------------
    environment: WebApiEnvironment = Field(default="dev")
    log_level: LogLevel = Field(default="INFO")
    is_debug: bool = Field(default=False)

    # -- infrastructure: the same database and Redis the other processes use --
    #: The APPLICATION role, never the owner role, as for the gateway.
    database_url: str = Field(min_length=1, description="postgresql+asyncpg://…")
    redis_url: str = Field(default="redis://localhost:6379/0")
    #: The data root the pipeline archives under. Only ``<root>/archive`` is read — the
    #: ``/m/`` route serves archive keys and nothing else — and this unit never writes to it.
    webapi_data_root: Path = Field(default=Path("var"))

    # -- the process ---------------------------------------------------------
    #: Off by default, and the lifespan refuses to start while it is false — the kill switch is
    #: one variable and a restart, as ``payme_enabled`` is for the gateway.
    webapi_enabled: bool = Field(default=False)
    #: No host or port field: the bind address (``127.0.0.1:8092``) is the unit's ``ExecStart``
    #: and the ``make webapi`` target, and a setting nothing reads would only look like a knob.
    #: Lets ``bayram-release`` read ``/readyz``'s detail. Empty disables that path entirely.
    webapi_probe_token: str = Field(default="")
    #: Proxy hops in front of this process (Cloudflare, then Caddy: 2 in production). Zero
    #: makes ``X-Forwarded-For`` inert, which is the safe default (:mod:`bayram.http.clientip`).
    #: Read by the lyric limiter's per-IP buckets, Turnstile and the session's recorded IP (M1).
    webapi_trusted_proxy_hops: int = Field(default=0, ge=0, le=4)
    #: The SPA's origin — ``https://app.bayrambot.uz`` in production. Spliced into the CSP's
    #: ``media-src`` for ``/m/`` and compared against ``Origin`` by the API routes to come.
    webapi_public_origin: str = Field(default=DEFAULT_PUBLIC_ORIGIN)
    #: The share page's origin — ``https://bayrambot.uz`` (the apex) in production. Blank means
    #: the public origin, which is what a single-host dev box wants.
    webapi_share_origin: str = Field(default="")
    #: How long ``POST /api/drafts/{id}/lyrics`` waits for the worker's ``write_web_lyrics``
    #: job (seconds) before answering 503. Under Cloudflare's 100-second proxy read timeout
    #: (WEB_AND_MINI_APP_BUILD_PLAN §10, go-live item 1).
    webapi_lyric_wait_s: float = Field(default=DEFAULT_LYRIC_WAIT_S, gt=0, le=95)

    # -- secrets (each a SecretStr; see WEBAPI_SECRET_FIELDS) -----------------
    #: Signs the web session cookie and the Mini App bearer. Never the media key.
    webapi_session_key: SecretStr = Field(default=SecretStr(""))
    #: Signs ``/m/`` links. Its own key, so rotating it expires every outstanding media link
    #: and nothing else. Blank outside production mints an ephemeral key per boot.
    webapi_media_url_key: SecretStr = Field(default=SecretStr(""))
    #: ``SHA256(bot_token)`` in hex — verifies the Telegram Login Widget. See
    #: :func:`derive_telegram_keys`.
    webapi_telegram_login_key: SecretStr = Field(default=SecretStr(""))
    #: ``HMAC_SHA256("WebAppData", bot_token)`` in hex — verifies Mini App ``initData``.
    webapi_telegram_webapp_key: SecretStr = Field(default=SecretStr(""))
    #: Cloudflare Turnstile's server-side secret. Cloudflare's documented TEST secrets (which
    #: pass or fail every token) are refused in production.
    webapi_turnstile_secret: SecretStr = Field(default=SecretStr(""))

    # -- public Telegram identity (not secrets) -------------------------------
    #: The bot's numeric id — the part of the token before ``:``, public. Telegram's
    #: third-party ``initData`` validation (Ed25519) is keyed on it.
    webapi_telegram_bot_id: int = Field(default=0, ge=0)
    #: ``bayram_uzbot`` — the Login Widget's ``data-telegram-login`` and the Mini App link.
    webapi_telegram_bot_username: str = Field(default="", max_length=64)
    #: Turnstile's public site key, rendered into the page.
    webapi_turnstile_site_key: str = Field(default="", max_length=128)

    # -- Rahmat: the public half, mirroring the bot's own fields --------------
    #: Same name and meaning as ``Settings.rhmt_is_sandbox``. Production refuses ``true``.
    rhmt_is_sandbox: bool = Field(default=True)
    #: Fallbacks for ``.env.rhmt``, exactly as the bot's dotenv is
    #: (``bayram.free_song_guard.resolve_rhmt_credentials``). The SECRET is never read here.
    rhmt_application_id: str = Field(default="", max_length=128)
    rhmt_store_id: int | None = Field(default=None)
    #: Same name and meaning as ``Settings.rhmt_checkout_base_url``: an explicit Rahmat API
    #: host that wins over ``.env.rhmt``'s derived one, as it does in the bot.
    rhmt_checkout_base_url: str = Field(default="", max_length=255)
    #: Same name and meaning as ``Settings.rhmt_callback_url``: where Rahmat posts the payment
    #: callback (the gateway on ``pay.bayrambot.uz``). Blank: ``.env.rhmt``'s value, as in the bot.
    rhmt_callback_url: str = Field(default="", max_length=255)
    #: Same name, meaning and default as ``Settings.payme_intent_ttl_s``: how long a web intent
    #: (and so its Rahmat invoice) stays payable. Mirror the bot's value.
    payme_intent_ttl_s: int = Field(default=43_200, ge=60, le=86_400)
    #: DEV ONLY. ``true`` settles every web checkout the moment its intent opens, through the
    #: same ``settle_rhmt_payment`` the Rahmat callback runs, so the song starts with no card
    #: and no payment page. Refused at boot in any environment but ``dev``.
    webapi_dev_free_checkout: bool = Field(default=False)

    # -- validators ----------------------------------------------------------
    @field_validator("webapi_public_origin", "webapi_share_origin")
    @classmethod
    def _an_origin_is_only_an_origin(cls, value: str) -> str:
        if value and _ORIGIN.fullmatch(value) is None:
            raise ValueError(
                "must be scheme://host[:port] in lower case, with no path and no trailing slash"
            )
        return value

    @field_validator("webapi_session_key", "webapi_media_url_key")
    @classmethod
    def _a_signing_key_is_long_enough(cls, value: SecretStr) -> SecretStr:
        text = value.get_secret_value()
        if text and (len(text.strip()) < MIN_KEY_CHARS or not text.isascii()):
            raise ValueError(
                f"must be at least {MIN_KEY_CHARS} ASCII characters "
                '(python -c "import secrets; print(secrets.token_urlsafe(48))")'
            )
        return value

    @field_validator("webapi_telegram_login_key", "webapi_telegram_webapp_key")
    @classmethod
    def _a_telegram_key_is_a_digest(cls, value: SecretStr) -> SecretStr:
        text = value.get_secret_value()
        if text and _HEX_DIGEST.fullmatch(text.strip().lower()) is None:
            raise ValueError(
                "must be 64 hex characters, as printed by python -m bayram.webapi.derive_keys "
                "— the derived key, never the bot token itself"
            )
        return value

    @model_validator(mode="after")
    def _free_checkout_is_dev_only(self) -> Self:
        """A switch that gives songs away must never survive into staging or production."""
        if self.webapi_dev_free_checkout and self.environment != "dev":
            raise ValueError(
                "BAYRAM_WEBAPI_DEV_FREE_CHECKOUT gives every song away and is refused outside dev"
            )
        return self

    @model_validator(mode="after")
    def _debug_is_refused_in_prod(self) -> Self:
        """DEBUG echoes bound SQL parameters — Telegram user ids, draft text — into the journal."""
        if self.is_production and (self.is_debug or self.log_level == _DEBUG_LEVEL):
            raise ValueError(
                "DEBUG logging is refused in prod: the ORM echoes bound parameters — Telegram "
                "user ids and draft text with recipient names — into logs that no retention "
                "sweep can reach"
            )
        return self

    # -- derived -------------------------------------------------------------
    @property
    def share_origin(self) -> str:
        """The share page's origin, defaulting to the public one."""
        return self.webapi_share_origin or self.webapi_public_origin

    @property
    def accepted_origins(self) -> frozenset[str]:
        """The ``Origin`` values a state-changing request may carry (:mod:`bayram.http.origin`).

        Exactly the public origin outside ``dev``. In ``dev`` the loopback spellings of it and
        the Vite dev server's (``webapp/``, port 5175, which proxies ``/api`` here) are
        accepted too, so a developer is not refused for typing ``localhost``.
        """
        if self.environment != "dev":
            return frozenset({self.webapi_public_origin})
        return frozenset({self.webapi_public_origin, *_DEV_EXTRA_ORIGINS})

    @property
    def archive_root(self) -> Path:
        """``<data root>/archive`` — the only directory the media route reads."""
        return self.webapi_data_root / "archive"

    def secret(self, field_name: str) -> str:
        """One secret in the clear, by field name. The one way to read one deliberately."""
        if field_name not in WEBAPI_SECRET_FIELDS:
            raise KeyError(field_name)
        value = getattr(self, field_name)
        if not isinstance(value, SecretStr):  # pragma: no cover - pinned by a test
            raise TypeError(f"{field_name} is not a SecretStr")
        return value.get_secret_value().strip()


_FAILURE_PREAMBLE: Final[str] = (
    "The web API's configuration is invalid or incomplete. Fix these environment variables "
    "(see the web API section of .env.example):"
)


def _describe_failure(exc: PydanticValidationError) -> str:
    """One line per issue, naming the ``BAYRAM_*`` variable. Never a secret's value."""
    lines: list[str] = []
    for issue in exc.errors():
        field = ".".join(str(part) for part in issue["loc"])
        prefix = f"{ENV_PREFIX}{field.upper()}: " if field else ""
        lines.append(f"  {prefix}{issue['msg']}")
    return "\n".join(lines)


def build_webapi_settings(overrides: Mapping[str, object] | None = None) -> WebApiSettings:
    """Build from :func:`webapi_env_file` and the environment, ``overrides`` on top.

    Raises ``ConfigError`` and nothing else. ``{"_env_file": None}`` reads no file, which is
    how every test builds one.
    """
    values: dict[str, Any] = dict(overrides or {})
    values.setdefault("_env_file", webapi_env_file())
    try:
        return WebApiSettings(**values)
    except PydanticValidationError as exc:
        raise ConfigError(
            f"{_FAILURE_PREAMBLE}\n{_describe_failure(exc)}",
            context={"issue_count": len(exc.errors())},
            cause=exc,
        ) from exc
    except SettingsError as exc:
        raise ConfigError(
            f"{_FAILURE_PREAMBLE}\n  {exc}",
            context={"issue_count": 1},
            cause=exc,
        ) from exc
