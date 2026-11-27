"""Boot refusals for the configurations that hand out songs without taking money.

``WEB_AND_MINI_APP_BUILD_PLAN §4.0 F2``. Three wirings in this codebase render a song for a
customer who paid nothing, and each of them is CORRECT somewhere — on a laptop, in the demo, in
a test — which is exactly why none of them can simply be deleted:

* **The stub checkout rail.** ``BAYRAM_CHECKOUT_PROVIDER=stub`` is the shipped default, and
  :class:`bayram.checkout.StubCheckoutProvider` reports every purchase paid and takes nothing.
  It is what lets a fresh clone sell a song end to end with no merchant account, and in
  production it is a free-song machine with a price printed on it.
* **Placeholder Rahmat credentials.** ``bayram.runtime.container._build_rhmt_provider`` fills a
  missing application id, secret or store id with a literal placeholder so a dev box with no
  ``.env.rhmt`` still boots. In production that is a rail that cannot authenticate to Rahmat,
  built silently by a deploy that forgot one file.
* **A render gate that is the bare no-op provider.** :class:`bayram.payments.NoopPaymentProvider`
  authorises everything; ``AppContainer._render_gate`` returns it unwrapped when no credit store
  is wired, and the credit-gated decorator lets every render through anyway when
  ``credits_enforced`` is false (an ``UNENFORCED_RENDER`` grant covers the shortfall).

**Every refusal here fires only when ``environment == "prod"``**, which is the line every other
prod-only refusal in this codebase draws (``Settings.is_production``,
``PaymeSettings.is_production``). Outside production each of these configurations is a
legitimate development shape and a refusal would only teach people to delete the check — the
argument ``bayram.main.refuse_an_unsafe_checkout_rail`` makes for its merchant-key refusal.

**And none of them can trip on a correctly configured production host**, because each one names
a configuration that cannot sell a song for money: a host taking payments already has a real
rail, real Rahmat credentials (or Rahmat would refuse every invoice it creates) and
``BAYRAM_CREDITS_ENFORCED=true`` (which ``refuse_an_unsafe_checkout_rail`` has demanded of a
money-taking rail since the paywall shipped).

This module is deliberately light — settings, the rail list and the Rahmat settings model, and
nothing that opens a socket — because four processes import it: the bot (``bayram.main``), the
worker (``bayram.worker``), the Payme gateway (``bayram.payme.app``) and the web API
(``bayram.webapi.boot``), and the two internet-facing ones must not pull the vendor adapters into
their address space just to read one predicate.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Final, Protocol

from bayram.checkout_rails import wired_rails
from bayram.config import ENV_PREFIX, Settings
from bayram.errors import ConfigError
from bayram.rhmt.settings import RhmtSettings, build_rhmt_settings

__all__ = [
    "PLACEHOLDER_PREFIX",
    "RhmtCredentials",
    "is_placeholder_credential",
    "resolve_rhmt_credentials",
    "refuse_a_free_rail",
    "refuse_placeholder_rhmt_credentials",
    "refuse_a_free_render_gate",
    "refuse_a_placeholder_rhmt_secret",
]

#: What ``bayram.runtime.container`` fills a missing credential with — ``placeholder_app_id``,
#: ``placeholder_secret``, ``placeholder_merchant_id`` — so a value that starts with it is one
#: this codebase invented rather than one a merchant account issued. Matched case-insensitively.
PLACEHOLDER_PREFIX: Final[str] = "placeholder"

#: The other spellings a template value takes when somebody copies an example file and forgets
#: to fill it in. Deliberately short: a real Rahmat application id or secret is an opaque
#: string, and the point of this list is to catch the values a HUMAN types as a stand-in, not to
#: guess at what a real credential looks like.
_TEMPLATE_VALUES: Final[frozenset[str]] = frozenset(
    {"changeme", "change-me", "change_me", "todo", "xxx", "none", "null"}
)


def is_placeholder_credential(value: str | None) -> bool:
    """Whether ``value`` is blank or a stand-in rather than a credential somebody was issued.

    Blank counts, because blank is what an unset variable reads as and what the container's
    fallbacks exist to paper over. Whitespace counts as blank, because a botched paste into a
    dotenv is what actually produces it — the same reason ``bayram.payme.app._refuse_a_blank_key``
    strips before testing.
    """
    text = (value or "").strip().lower()
    return not text or text.startswith(PLACEHOLDER_PREFIX) or text in _TEMPLATE_VALUES


@dataclass(frozen=True, slots=True)
class RhmtCredentials:
    """The three values that identify us to Rahmat, resolved and NOT yet defaulted.

    ``secret`` is excluded from ``repr`` so a log line or a test failure that prints this object
    cannot carry it.
    """

    application_id: str
    secret: str = field(repr=False)
    store_id: int

    def missing(self) -> tuple[str, ...]:
        """The ``BAYRAM_*`` NAMES of the values that are blank or placeholders. Never values."""
        names: list[str] = []
        if is_placeholder_credential(self.application_id):
            names.append(f"{ENV_PREFIX}RHMT_APPLICATION_ID")
        if is_placeholder_credential(self.secret):
            names.append(f"{ENV_PREFIX}RHMT_SECRET")
        if self.store_id <= 0:
            names.append(f"{ENV_PREFIX}RHMT_STORE_ID")
        return tuple(names)


class _RhmtFallback(Protocol):
    """The two public Rahmat values a process's own dotenv may supply as a fallback.

    ``Settings`` (bot + worker) and ``bayram.webapi.settings.WebApiSettings`` both carry them
    under the same names, so the web API resolves its credentials with exactly the bot's
    precedence rather than a copy of it.
    """

    @property
    def rhmt_application_id(self) -> str: ...

    @property
    def rhmt_store_id(self) -> int | None: ...


def resolve_rhmt_credentials(
    settings: _RhmtFallback, rhmt_settings: RhmtSettings
) -> RhmtCredentials:
    """The precedence ``_build_rhmt_provider`` has always used, in ONE place.

    ``.env.rhmt`` first, then the bot's own dotenv, for the application id and the store id; the
    secret only from ``.env.rhmt`` (it is deliberately not a field on ``Settings``). Shared with
    the builder so the refusal below judges exactly the values the rail would be built from — a
    check that resolved them differently could pass a host whose rail is running on
    placeholders, which is the one outcome it exists to prevent.
    """
    return RhmtCredentials(
        application_id=rhmt_settings.rhmt_application_id or settings.rhmt_application_id,
        secret=rhmt_settings.rhmt_secret.get_secret_value(),
        store_id=rhmt_settings.rhmt_store_id or settings.rhmt_store_id or 0,
    )


def refuse_a_free_rail(settings: Settings) -> None:
    """Refuse, in production, a deployment whose sales cost the customer nothing.

    **1. The stub is the rail.** ``wired_rails`` returning ``()`` is exactly the condition under
    which ``build_checkout`` hands back :class:`~bayram.checkout.StubCheckoutProvider` — the stub
    never sits inside a composite, so "the stub is among the enabled rails" and "the stub is THE
    rail" are one statement. ``checkout_provider=stub`` with checkout.uz switched on and keyed is
    therefore NOT refused: checkout.uz is the rail there and it charges real cards
    (DECISIONS.md D28).

    **2. The credit meter is dark.** With ``credits_enforced`` false the worker covers a short
    balance with an ``UNENFORCED_RENDER`` grant and renders anyway, so every song is free however
    honest the rail in front of it is. The bot already refuses this for a money-taking rail; the
    WORKER is the process that actually reads the flag, and it never ran that check — so it is
    here too, where both processes reach it.
    """
    if not settings.is_production:
        return
    if not wired_rails(settings):
        raise ConfigError(
            f"{ENV_PREFIX}CHECKOUT_PROVIDER is '{settings.checkout_provider}' in production and no "
            "other rail is wired, so every purchase goes to the STUB checkout, which reports it "
            "paid and takes nothing: every song is free. Set "
            f"{ENV_PREFIX}CHECKOUT_PROVIDER to rhmt, payme or both (or switch checkout.uz on with "
            f"{ENV_PREFIX}CHECKOUTUZ_ENABLED=true and its key), or run this host with "
            f"{ENV_PREFIX}ENVIRONMENT other than prod.",
            context={
                "checkout_provider": settings.checkout_provider,
                "checkoutuz_enabled": settings.checkoutuz_enabled,
                "environment": settings.environment,
            },
        )
    if not settings.credits_enforced:
        raise ConfigError(
            f"{ENV_PREFIX}CREDITS_ENFORCED is false in production: the render gate covers every "
            "short balance with an UNENFORCED_RENDER grant and renders anyway, so every song is "
            f"free whatever the customer paid. Set {ENV_PREFIX}CREDITS_ENFORCED=true in the "
            "dotenv this process reads (the bot and the worker share it).",
            context={
                "checkout_provider": settings.checkout_provider,
                "credits_enforced": settings.credits_enforced,
                "environment": settings.environment,
            },
        )


def refuse_placeholder_rhmt_credentials(
    settings: Settings, *, rhmt_settings: RhmtSettings | None = None
) -> None:
    """Refuse, in production, a Rahmat rail that would be built on placeholder credentials.

    Only when Rahmat is actually WIRED (``rhmt`` or ``both``): a production deployment selling on
    Payme or checkout.uz alone has, rightly, no ``.env.rhmt`` at all, and refusing it would make
    the check a tax on every rail but one.

    The message names the variables and never their values. ``rhmt_settings`` is injectable so a
    test can hand in a model rather than depend on whatever ``.env.rhmt`` sits in the working
    directory; production passes nothing and reads the same file the builder will.

    **Called by the bot only, and not by the worker, on purpose.** The worker builds the same
    container and therefore the same Rahmat provider, but it never calls ``charge`` — no job in
    ``bayram.runtime`` reads ``container.checkout`` — so a worker whose working directory lacks
    ``.env.rhmt`` is a worker holding a rail it will never use, and refusing it would stop song
    delivery on a host that is selling correctly.
    """
    if not settings.is_production or "rhmt" not in wired_rails(settings):
        return
    credentials = resolve_rhmt_credentials(settings, rhmt_settings or build_rhmt_settings())
    missing = credentials.missing()
    if not missing:
        return
    listed = ", ".join(missing)
    raise ConfigError(
        f"{ENV_PREFIX}CHECKOUT_PROVIDER is '{settings.checkout_provider}' in production but these "
        f"Rahmat credentials are blank or placeholders: {listed}. The rail would be built on "
        "invented values and could not create a single real invoice. Put the values Rahmat "
        f"issued into .env.rhmt (or the file named by {ENV_PREFIX}RHMT_ENV_FILE) — the secret "
        "belongs only there — or take Rahmat off the rail list.",
        context={"checkout_provider": settings.checkout_provider, "variables": list(missing)},
    )


class _Environment(Protocol):
    """What :func:`refuse_a_free_render_gate` reads off a container's settings."""

    @property
    def environment(self) -> str: ...

    @property
    def is_production(self) -> bool: ...


class _RenderGateHolder(Protocol):
    """The one thing :func:`refuse_a_free_render_gate` reads off ``AppContainer``.

    Also satisfied by ``bayram.webapi.container.WebApiContainer``, whose settings are not
    ``Settings`` — hence the narrow :class:`_Environment` rather than the whole model.

    A protocol rather than an import of ``bayram.runtime.container``, which would pull every
    vendor adapter into this module and therefore into the Payme gateway's address space.
    """

    @property
    def settings(self) -> _Environment: ...

    @property
    def render_gate_is_free(self) -> bool: ...


def refuse_a_free_render_gate(container: _RenderGateHolder) -> None:
    """Refuse, in production, a container whose render gate is the bare no-op provider.

    ``build_container`` always wires the credit store today, so this cannot fire on anything
    that function builds. It is here for the day somebody makes the store conditional — the
    ``credits is None`` branch of ``_render_gate`` is reachable from the dataclass's own default
    — because the symptom would be silent: every order renders, nothing is debited, and the
    only trace is a log line per song saying "authorised by the no-op provider".
    """
    if not container.settings.is_production or not container.render_gate_is_free:
        return
    raise ConfigError(
        "The render gate in production is the no-op payment provider: no credit store is wired, "
        "so every order would render without spending a credit. This is a wiring defect, not "
        "a setting — build the container with its credit ledger.",
        context={"environment": container.settings.environment},
    )


def refuse_a_placeholder_rhmt_secret(secret: str, *, is_production: bool) -> None:
    """The Payme gateway's half: refuse, in production, a Rahmat callback secret that is a stand-in.

    The gateway VERIFIES Rahmat's callbacks with this secret and grants credits on the ones that
    verify. A secret this codebase or an example file invented is one anybody who has read the
    repository can sign with, which turns ``/rhmt/callback`` into a public credit mint.

    A BLANK secret is not refused here and that is deliberate: the gateway then mounts no Rahmat
    service at all and answers every callback 503, which loses a payment (``§4.0 F5``) but
    cannot grant a song, and a gateway serving Payme alone legitimately has no Rahmat secret.
    """
    if not is_production or not secret.strip() or not is_placeholder_credential(secret):
        return
    raise ConfigError(
        f"{ENV_PREFIX}RHMT_SECRET in the Payme gateway's environment is a placeholder in "
        "production: it verifies Rahmat's payment callbacks, so a value anybody can read from "
        "the repository would let anybody sign a callback and mint credits. Put the secret "
        "Rahmat issued into .env.rhmt (or the file named by "
        f"{ENV_PREFIX}RHMT_ENV_FILE), or remove it to leave the Rahmat callback unmounted.",
        context={"variables": [f"{ENV_PREFIX}RHMT_SECRET"]},
    )
