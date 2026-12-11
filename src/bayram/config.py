"""All configuration, in one place, validated at startup.

Two rules this module exists to enforce:

1. **No magic numbers anywhere else.** Timeouts, retry bounds, loudness targets, chunk
   durations and free-tier caps are settings, not literals buried in a worker.
2. **The name-candidate order is CONFIGURATION.** ``name_candidate_order`` is read by the
   name subsystem to rank orthographies. A bake-off result is applied by reordering this
   list in the environment — never by editing code.

``load_settings()`` never raises a pydantic error at a call site: it converts a failure
into a ``ConfigError`` whose operator message names every offending variable.

**Vendor credentials are required by the caller, not by the class.** The bot and the
worker cannot run without ``telegram_bot_token``, ``elevenlabs_api_key`` and
``llm_api_key``, and they must still fail at startup naming the missing variable. The
admin process holds none of them by design (see ``docs/product/ADMIN_PANEL_PLAN.md`` §4.2)
and the config editor validates a candidate override set in a process that has no vendor
key to offer. Making the three fields optional on ``Settings`` alone would weaken the
startup check that protects the two processes that spend money; so :class:`Settings`
declares them optional and :class:`_VendorBoundSettings` — the class
``build_settings(require_vendor_secrets=True)`` actually instantiates, which is what
``load_settings`` calls — re-declares them as required. Nothing about the bot's or the
worker's boot changes.

**The channel-neutral half is its own class.** :class:`DomainSettings` holds pricing,
currency, the credit policy, the lyric budget and the rail switches, and :class:`Settings`
extends it (WEB_AND_MINI_APP_BUILD_PLAN §4.5). It declares no credential, so a selling
process that is neither the bot nor the worker can load it — :func:`build_domain_settings` —
without being handed an ElevenLabs key it has no use for.

**Two tuples, because there are two different claims.** ``VENDOR_SECRET_FIELDS`` is every
credential the admin host must never hold — the admin lifespan derives its refusal list
from it — while ``REQUIRED_VENDOR_SECRET_FIELDS`` is the narrower set the bot and the
worker cannot start without. ``llm_fallback_api_key`` is in the first and not the second:
a deployment with no LLM failover configured is supported, but a prod admin host holding
that key is exactly the blast radius the third process exists to avoid. Conflating the two
is what let it reach a prod admin host with neither a refusal nor a warning.

**And a third tuple, which is not a list of fields at all.** ``FOREIGN_SECRET_ENV_VARS``
names environment VARIABLES belonging to a settings model in another process — today just
``BAYRAM_PAYME_MERCHANT_KEY``, which lives on ``bayram.payme.settings.PaymeSettings`` and is
deliberately absent from :class:`Settings`. A secret can be one this process must refuse to
hold without being one this process can be configured with, and the two lists above could not
express that: both are keyed on field names, and this credential has no field here to name.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from functools import lru_cache
from typing import Annotated, Any, Final, Literal
from urllib.parse import urlsplit

from pydantic import Field, field_validator
from pydantic import ValidationError as PydanticValidationError
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict
from pydantic_settings.exceptions import SettingsError

from bayram.contracts import Language, NameStrategy
from bayram.errors import ConfigError

__all__ = [
    "DomainSettings",
    "Settings",
    "build_domain_settings",
    "build_settings",
    "load_settings",
    "get_settings",
    "LogLevel",
    "CheckoutRail",
    "VENDOR_SECRET_FIELDS",
    "REQUIRED_VENDOR_SECRET_FIELDS",
    "FOREIGN_SECRET_ENV_VARS",
    "DEFAULT_NAME_CANDIDATE_ORDER",
    "ENV_PREFIX",
    "ENV_FILE",
    "ENV_FILE_VAR",
    "env_file",
    "resolve_env_file",
]

ENV_PREFIX: Final[str] = "BAYRAM_"

#: The dotenv file the bot and the worker read when nothing selects another. Unchanged from
#: what it has always been, so a checkout with a ``.env`` and no ``BAYRAM_ENV_FILE`` behaves
#: exactly as before.
ENV_FILE: Final[str] = ".env"

#: The variable that selects a different one — ``BAYRAM_ENV_FILE=.env.prod``, which is how
#: ``ENV=prod make dev`` exercises a production configuration from a development machine, and
#: how a systemd unit points at ``/etc/bayram/bayram.env`` outside the checkout.
#:
#: **Read from the process environment ONLY**, and it has to be: a dotenv file cannot name
#: the dotenv file that is about to be read. Writing ``BAYRAM_ENV_FILE`` *into* ``.env`` is
#: therefore a line with no effect, not a redirect — the same chicken-and-egg every dotenv
#: loader has, stated here because the failure is silent.
ENV_FILE_VAR: Final[str] = f"{ENV_PREFIX}ENV_FILE"


def resolve_env_file(variable: str, default: str) -> str:
    """``os.environ[variable]`` when it holds a path, else ``default``.

    Blank is "not set". An exported-but-empty variable is what a shell script produces from
    an unset interpolation, and resolving that to the empty path would silently read no
    dotenv file at all — the failure mode being avoided is a process that boots on defaults
    because a deploy script had a typo.
    """
    return os.environ.get(variable, "").strip() or default


def env_file() -> str:
    """Which dotenv file :func:`build_settings` reads. See :data:`ENV_FILE_VAR`."""
    return resolve_env_file(ENV_FILE_VAR, ENV_FILE)


#: Typed rather than ``str`` because ``configure_logging`` calls ``root.setLevel(value)``,
#: and an unknown level raises there — inside a running process, long after the point where
#: a configuration mistake is still cheap to report.
type LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR"]

#: Which checkout rail sells a credit. Closed rather than a free ``str`` so that an operator's
#: typo is a boot failure naming ``BAYRAM_CHECKOUT_PROVIDER`` instead of a silent fall-through to
#: the stub — a deployment that thinks it went live and is quietly selling nothing.
#:
#: **The two strings are spelled here as literals and are also canonical constants elsewhere** —
#: ``bayram.checkout.STUB_PROVIDER_NAME`` and ``bayram.payme.ports.PAYME_PROVIDER_NAME``, which
#: is what the composition root compares against and what the ledger writes onto every receipt.
#: A ``Literal`` cannot be built from imported names, and this module must not import either
#: package anyway (``bayram.checkout`` is a leaf ``bayram.db`` depends on; ``bayram.payme`` is a
#: rail). ``tests/test_runtime/test_wiring.py`` asserts the three spellings agree, so the
#: duplication is pinned rather than merely noticed.
type CheckoutRail = Literal["stub", "payme", "rhmt", "both"]

#: The credentials the admin process must never hold (ADMIN_PANEL_PLAN §4.2, D10). The admin
#: lifespan derives ``FORBIDDEN_ENV_VARS`` from this tuple, so a credential missing here is a
#: credential a prod admin host may hold with neither a refusal nor a warning. Every field on
#: :class:`Settings` whose name ends in a credential word belongs here, and a test in
#: ``tests/test_admin/test_settings_and_boot.py`` asserts exactly that, so the next one added
#: to the class cannot be forgotten.
VENDOR_SECRET_FIELDS: Final[tuple[str, ...]] = (
    "telegram_bot_token",
    "elevenlabs_api_key",
    "llm_api_key",
    "llm_fallback_api_key",
    "openrouter_management_key",
    "gemini_api_key",
    # checkout.uz's Bearer key (DECISIONS.md D28). Held by the bot, which creates payments,
    # and the worker, which polls them — both read ``/etc/bayram/bayram.env``. The admin process
    # and the Payme gateway need neither half of that, so a production admin or gateway holding
    # it is refused.
    "checkoutuz_api_key",
    # The Gemini TTS keys of the New Year name videos (NEW_YEAR_NAME_VIDEO_SPEC §2.4): the
    # worker hands them to the render child's environment. Comma-separated, one field.
    "namevideo_tts_api_key",
)

#: The subset the bot and the worker cannot run without — the ones
#: :class:`_VendorBoundSettings` re-declares as required. Strictly narrower than
#: ``VENDOR_SECRET_FIELDS``: "the admin host must never hold it" and "this process cannot
#: start without it" are different claims, and the documented LLM failover is a supported
#: deployment when it is left unconfigured.
REQUIRED_VENDOR_SECRET_FIELDS: Final[tuple[str, ...]] = (
    "telegram_bot_token",
    "elevenlabs_api_key",
    "llm_api_key",
)

#: **A THIRD tuple, because there is a third claim, and it is about a secret that is not a
#: field on this class at all.** The two tuples above are lists of ``Settings`` FIELDS; this
#: one is a list of ENVIRONMENT VARIABLE NAMES belonging to a settings model in another
#: process — ``bayram.payme.settings.PaymeSettings`` — which the admin host must still never
#: hold, and which the BOT must never hold either.
#:
#: ``BAYRAM_PAYME_MERCHANT_KEY`` is the Payme cashbox key: an INBOUND VERIFICATION secret, whose
#: blast radius is different in kind from the five outbound credentials above. Stealing an
#: outbound key spends our money at a vendor or impersonates our bot; stealing this one lets
#: the thief mint credits by forging settlements at our own gateway. Three blast radii, three
#: containers — and the bot builds checkout links with the PUBLIC merchant id and has no
#: business being able to read the key that verifies them.
#:
#: It is a separate tuple rather than a fifth entry in ``VENDOR_SECRET_FIELDS`` for a
#: mechanical reason as well as a conceptual one: ``tests/test_admin/test_settings_and_boot.py``
#: asserts SET EQUALITY between that tuple and every secret-shaped field name on
#: :class:`Settings`, so a name with no field behind it would fail a test whose whole purpose
#: is to stop the NEXT credential being forgotten. Consumers that refuse an environment — the
#: admin lifespan, and ``bayram.main``'s prod boot check — read both.
FOREIGN_SECRET_ENV_VARS: Final[tuple[str, ...]] = (
    f"{ENV_PREFIX}PAYME_MERCHANT_KEY",
    f"{ENV_PREFIX}RHMT_SECRET",
)

#: The bake-off's winning arm is not yet fed back in, so this is a starting order,
#: not a finding. Override with BAYRAM_NAME_CANDIDATE_ORDER without touching code.
DEFAULT_NAME_CANDIDATE_ORDER: Final[tuple[NameStrategy, ...]] = (
    NameStrategy.STRIPPED,
    NameStrategy.CANONICAL,
    NameStrategy.HYPHENATED,
    NameStrategy.ASCII,
    NameStrategy.PHONETIC,
)


def _split_csv(value: Any) -> Any:
    """Accept ``a,b,c`` from the environment for list-typed settings.

    pydantic-settings would otherwise demand JSON for a complex type, which is not what a
    human types into a ``.env`` file. Stray brackets and quotes are tolerated so a
    JSON-shaped value does not fail confusingly.
    """
    if not isinstance(value, str):
        return value
    stripped = value.strip().strip("[]")
    return [item.strip().strip("\"'") for item in stripped.split(",") if item.strip()]


class DomainSettings(BaseSettings):
    """The channel-neutral half of :class:`Settings`: what is sold, and on what terms.

    Pricing, currency, the credit policy, the lyric budget and the rail switches — the
    knobs every surface that SELLS must agree on, whatever channel the customer came in
    through (WEB_AND_MINI_APP_BUILD_PLAN §4.5). :class:`Settings` (bot + worker) extends it,
    and so will the web API's settings, each adding its own vendor-key requirements on top:
    nothing here is a credential, so a process can load this class with no vendor key in
    its environment at all.

    Same prefix, same dotenv file, same defaults and same validation as when these fields
    lived on ``Settings`` — an inherited field is read from the identical
    ``BAYRAM_<NAME>`` variable, so nothing observable moved for the bot or the worker.
    """

    model_config = SettingsConfigDict(
        env_prefix=ENV_PREFIX,
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True,
    )

    # -- runtime ------------------------------------------------------------
    environment: str = Field(default="dev", description="dev | staging | prod")

    # -- pricing (payment is out of scope; the seam is not) ------------------
    kit_price_amount_minor: int = Field(
        default=0, ge=0, description="Minor units. 0 until a real payment rail lands."
    )
    kit_currency: str = Field(default="UZS", min_length=3, max_length=3)

    #: What the CHECKOUT quotes, as distinct from ``kit_price_amount_minor``, which is what
    #: the RENDER gate is quoted at. They are the same number today and are allowed to
    #: diverge — the render gate's amount is what a future ``PaymentProvider`` authorises per
    #: order, while these are what a customer sees on a button before any order exists.
    #:
    #: Minor units throughout (UZS tiyin, exponent 2), because that is already what
    #: ``PaymentAuthorization.amount_minor`` carries and already what Payme quotes. Storing
    #: 7000 here and multiplying by 100 at the rail is how a rounding bug becomes a pricing
    #: bug, and a pricing bug is invisible until somebody has been charged the wrong amount.
    #: ``bayram.bot.pricing.format_amount`` divides back down for display; nothing else does.
    single_song_price_minor: int = Field(
        default=1_500_000,
        ge=0,
        description="One render, in minor units (UZS tiyin). 1_500_000 == 15 000 soʻm.",
    )
    #: The plan's price is KEPT even though the plan is not offered — see
    #: :attr:`is_starter_plan_offered`. Zeroing it to express "not for sale" would make a plan
    #: FREE to anyone holding a checkout link minted before the switch, which is the one
    #: failure a price field must not have; the offer is withdrawn by the boolean instead.
    starter_plan_price_minor: int = Field(
        default=4_900_000,
        ge=0,
        description="The starter plan, in minor units. 4_900_000 == 49 000 soʻm.",
    )
    #: Whether the twelve-song starter plan is part of the catalogue at all.
    #:
    #: **Ships False: the owner withdrew the plan on 2026-09-14, leaving the single song as
    #: the only product.** This is a catalogue decision, not a rail one — the plan's code
    #: path, its price, its fulfiller and its `plan_purchases` rows all remain, because
    #: customers who already bought one still have a running plan that must keep minting and
    #: a receipt that must keep reading back. What this turns off is the BUTTON.
    #:
    #: `False` therefore means "sell no new plans", never "forget the plans that exist".
    #: :func:`bayram.bot.handlers.balance` ANDs it with "no plan is already running", so the
    #: two reasons a plan is not offered stay distinguishable in the code that decides it.
    is_starter_plan_offered: bool = Field(
        default=False,
        description="Draw the starter-plan button. False sells single songs only.",
    )
    #: The plan is "twelve songs within thirty days", and both halves are configuration
    #: because both are quoted on the button and in the paywall copy. They are bounded rather
    #: than open: a plan of 0 songs is a product that cannot be delivered, and a plan longer
    #: than a year outlives the retention window its receipt is kept under.
    starter_plan_songs: int = Field(
        default=12,
        ge=1,
        le=1_000,
        description="Songs the starter plan mints, lazily, one per render.",
    )
    starter_plan_days: int = Field(
        default=30,
        ge=1,
        le=365,
        description="How long the starter plan keeps minting, from the instant it is bought.",
    )

    # -- entitlements -------------------------------------------------------
    #: Whether the credit balance is actually *enforced* at the render gate.
    #:
    #: Ships **False** on purpose, and the default is the shipped configuration. The merge
    #: that lands the meter must not also be the merge that starts turning paying-intent
    #: customers away, because there is no top-up path in this build (ADMIN_PANEL_PLAN D9
    #: forbids a payment rail) and the only way back for a refused customer is the calendar.
    #:
    #: This flag covers the BALANCE CHECK only, and it covers it as narrowly as one branch:
    #: ``bayram.db.credits.charge`` still opens the account, mints the rolling allowance, runs
    #: the block gate and the in-flight cap, writes the debit and is settled — the ONE thing
    #: it does differently is that a customer who has run out is covered by a
    #: ``CreditReason.UNENFORCED_RENDER`` grant instead of refused.
    #:
    #: It used to be read one level up, by ``CreditGatedPaymentProvider``, which skipped the
    #: store entirely. That looked more cautious and was strictly worse: the in-flight cap
    #: counts unsettled DEBIT rows, so with no charge there were no debits, the cap refused
    #: nobody, and an account blocked after its job was queued still rendered and shipped.
    #: The account block, the in-flight cap and the inbound throttle refuse *abuse*, not
    #: customers, so they are never behind this flag — and now they genuinely are not.
    credits_enforced: bool = Field(
        default=False,
        description="Enforce the credit balance at the render gate. False ships the meter dark.",
    )

    #: Songs given away per rolling 30-day window, before anybody pays for anything.
    #:
    #: **Ships 0, and the 0 is the product decision, not a conservative default.** The free
    #: half of this product is the LYRIC: the wizard writes it, shows it and lets the customer
    #: keep it without charging. The recording is what is sold. A non-zero allowance here
    #: means the pay and subscribe buttons do not appear at all until the allowance is spent,
    #: so the first customers of a paywalled deployment would meet a screen that says nothing
    #: about price and then, three songs later, a screen that does — which is not the product
    #: and is not something a customer can be told in advance.
    #:
    #: It moved out of ``EntitlementPolicy``'s dataclass default (still 3) rather than
    #: changing it, because ``DEFAULT_ENTITLEMENT_POLICY`` is what every caller with no
    #: settings object in hand uses — the data layer's own tests and the sweep's fallback.
    #: Only ``resolve_entitlement_policy`` reads this field, so only a deployment that
    #: actually has ``Settings`` is repriced.
    #:
    #: **That last sentence cost the admin panel a bug, so read it precisely.** The panel
    #: cannot import :mod:`bayram.config` at all, and it used to be listed here as a caller that
    #: legitimately took the dataclass default. It is not one: it projects a balance a
    #: customer is shown, so it must arrive at the SAME number this setting resolves to, and
    #: while it defaulted the allowance it added 3 credits to every account forever — a
    #: permanent overstatement, because a 0 allowance never stamps an allowance period and so
    #: never stops being due. It now mirrors this value as ``admin_free_allowance_credits``
    #: (:mod:`bayram.admin.settings`) and must be moved with it.
    #:
    #: 0 is a valid policy and not a degenerate one: ``EntitlementPolicy.__post_init__``
    #: refuses only negatives, and 0 makes ``bayram.db.credits._mint_due_allowance`` return
    #: immediately, which is exactly "every song is sold".
    free_allowance_credits: int = Field(
        default=0,
        ge=0,
        le=100,
        description=(
            "Free songs granted per rolling window. 0 since the paywall shipped: the lyric "
            "is the free half of the product."
        ),
    )

    #: How long a debit may sit unsettled before the in-flight cap stops counting it and the
    #: stale-debit sweep may close it.
    #:
    #: ``None`` — the shipped value — means DERIVE it from this deployment's own queue
    #: ladder: ``queue_job_timeout_s * queue_max_tries`` plus every ``provider_backoff_base_s``
    #: deferral in between (see ``bayram.entitlements.derive_settlement_grace_s``). That is
    #: deliberately not a fixed number: a fixed hour is shorter than the 4500s of job
    #: timeouts arq alone will spend on one order under the shipped defaults, and a grace
    #: under the ladder makes the sweep refund orders that are still rendering — the customer
    #: keeps the credit AND gets the song. Raising ``BAYRAM_QUEUE_JOB_TIMEOUT_S`` therefore moves
    #: this with it, and an operator who wants a different number has to say so on purpose.
    settlement_grace_s: int | None = Field(
        default=None,
        ge=1,
        description=(
            "Seconds a debit may stay unsettled before the sweep closes it. Unset derives "
            "it from the queue ladder, which is almost always what you want."
        ),
    )

    # -- the queue ladder the settlement grace is derived from ---------------
    #: Domain fields because ``bayram.entitlements.resolve_entitlement_policy`` DERIVES the
    #: settlement grace from them when ``settlement_grace_s`` is unset. A process that
    #: resolved the credit policy without them would fall back to the dataclass default and
    #: project a balance the worker's ledger then disagrees with — so they travel with the
    #: credit policy rather than with the queue section they are otherwise read from.
    queue_job_timeout_s: float = Field(default=900.0, gt=0)
    queue_max_tries: int = Field(
        default=5,
        ge=1,
        le=20,
        description=(
            "How many attempts one order gets before the queue abandons it. Set on the "
            "worker AND read by the job, which stops raising Retry on its last attempt so "
            "the customer is told and the wizard session is released. ARQ abandons an "
            "exhausted job inside its own runner and never re-enters the job function, so "
            "a job that leaves this to the queue leaves the customer parked for the life "
            "of the FSM state."
        ),
    )
    provider_backoff_base_s: float = Field(default=5.0, gt=0)

    # -- lyric budget (the daily ceiling on vendor spend before any gate) ----
    #: Lyric writes one account may be billed for per UTC day.
    #:
    #: **Never behind ``credits_enforced``**, for the same reason the throttle and the block
    #: gate are not: this refuses abuse, not customers. The lyric write is the FIRST vendor
    #: spend in the product and it happens before every gate that guards the worker, so a
    #: person who never presses Confirm meets none of them — and ``MAX_LYRIC_WRITES`` counts
    #: per DRAFT, which ``reset_to_welcome`` throws away, so ``/start`` used to give the
    #: counter back. Shipping this dark would be shipping no rail at all.
    #:
    #: Twenty, and the direction of the error is what chose it. Three songs every thirty
    #: days at five writes each — the per-draft ceiling — is fifteen for a customer who
    #: orders their whole month in one sitting and rerolls every song to the limit, so
    #: twenty leaves that person clear headroom. Too tight refuses a paying-intent customer
    #: at the one step the wizard cannot skip; too loose still turns unbounded spend into a
    #: bounded, observable number. See ``bayram.lyric_budget``.
    lyric_writes_per_day: int = Field(
        default=20,
        ge=1,
        le=1_000,
        description="Lyric writes one account may be billed for per UTC day.",
    )

    # -- New Year cards (NEW_YEAR_CARDS_SPEC §2.6) ----------------------------
    #: Domain fields, so bot, worker and webapi read the same ``BAYRAM_NEWYEAR_*`` variables.
    #: **Mirror them by hand into ``/etc/bayram/webapi.env``** (the D19 failure mode, §9 R3);
    #: the kill switch stays safe either way, because the worker re-checks it from bot.env.
    #:
    #: The kill switch. **Off by default**, and turned on in env only after the host's libx264
    #: check (§9 R1). Off: the bot button answers ``newyear.unavailable``, the web API answers
    #: 503 ``card_unavailable`` and the worker refuses queued card jobs.
    newyear_cards_enabled: bool = Field(default=False)
    #: Free renders per owner (one Telegram account, across bot, website and Mini App) per UTC
    #: day. Five: a family's worth of cards in one sitting, and a bounded cost on a 2-vCPU host
    #: where each render is 10–30 s of CPU next to the song pipeline (§9 R1).
    newyear_cards_per_day: int = Field(default=5, ge=1, le=100)
    #: **The price switch.** 0 means free. Payment is not built, so any value above 0 makes
    #: ``bayram.cards.policy.resolve_newyear_card_policy`` log ERROR and turn cards OFF. It is
    #: deliberately NOT refused here: a typo in bot.env must darken cards, never stop songs.
    newyear_card_price_credits: int = Field(default=0, ge=0)
    #: Days a rendered card (its files and its row, which hold the names) is kept. Thirty,
    #: matching ``RetentionPolicy.free_output_days``: long enough to re-download over the holidays.
    newyear_card_retention_days: int = Field(default=30, ge=1, le=365)
    #: Also render a GIF. Off: the MP4 plays as a Telegram animation and in every browser, and
    #: a GIF is a second ffmpeg pass on a shared CPU for a file most people never open.
    newyear_card_gif: bool = Field(default=False)
    #: Global admission control: at this many ``queued``/``rendering`` cards across all owners,
    #: new requests are refused ``QUEUE_FULL``. Four bounds how many of the worker's arq slots
    #: card jobs can hold while they wait for the single render slot.
    newyear_max_backlog: int = Field(default=4, ge=1, le=50)

    # -- New Year name videos (NEW_YEAR_NAME_VIDEO_SPEC §2.4) -------------------
    #: Domain fields beside the cards', so bot, worker and webapi read the same
    #: ``BAYRAM_NAMEVIDEO_*`` variables. **Mirror them by hand into ``/etc/bayram/webapi.env``**
    #: (D19, §9 R7); the kill switch stays safe either way, because the worker re-checks it.
    #:
    #: The kill switch, **off by default**. Off: the feature is invisible on every surface
    #: (§2.13), the web API answers 503 ``video_unavailable`` and the worker refuses queued jobs.
    namevideo_enabled: bool = Field(default=False)
    #: Free name videos per Telegram account per UTC day (owner decision 1, §1).
    namevideo_per_day: int = Field(default=1, ge=1, le=20)
    #: **The price switch.** 0 means free. Any value above 0 is not implemented: the policy
    #: logs ERROR and turns the feature OFF. Deliberately not refused here (§1, songs keep
    #: running whatever a typo in bot.env says).
    namevideo_price_credits: int = Field(default=0, ge=0)
    #: The price of every name video AFTER the free ones of the day, in minor units (tiyin),
    #: like ``single_song_price_minor`` (owner decision 2026-12-09, NEW_YEAR_NAME_VIDEO_SPEC
    #: §10). Sold through the song rails. 0 disables extras: the daily cap refusal, as before.
    namevideo_extra_price_minor: int = Field(default=500_000, ge=0)
    #: Days a rendered video (its files, and the request row that holds the name) is kept.
    namevideo_retention_days: int = Field(default=30, ge=1, le=365)
    #: Global admission control over ``queued``+``rendering`` name videos (§2.8 step 10).
    namevideo_max_backlog: int = Field(default=4, ge=1, le=50)
    #: The engine asset root (plates, masters, tts-cache, previews; §2.5). Empty: then
    #: ``$BAYRAM_NEWYEAR_ROOT``, then ``<cwd>/var/newyear``. **Production sets it absolute**
    #: (``/srv/bayram/var/newyear``) in bot.env AND webapi.env: the units' working directories
    #: differ (``bayram.namevideo.policy.namevideo_root``).
    namevideo_root: str = Field(default="")

    # -- rail switches --------------------------------------------------------
    #: WHICH RAIL SELLS A CREDIT. Ships ``"stub"``, and the default is the shipped
    #: configuration rather than a conservative placeholder: with it, production behaviour is
    #: byte-identical to what it was before any of this landed. ``StubCheckoutProvider`` stays
    #: wired, stays constructed and stays under test whatever this says, so the rollback from
    #: a live rail is this value plus one restart and nothing else (DECISIONS.md D11).
    #:
    #: A ``Literal`` and not a ``str``, so a typo is a named boot failure — ``BAYRAM_CHECKOUT_
    #: PROVIDER: Input should be 'stub' or 'payme'`` — rather than a container that silently
    #: falls through to the stub and sells nothing while the operator watches for orders.
    checkout_provider: CheckoutRail = Field(
        default="stub",
        description=(
            "stub | payme | rhmt | both (rhmt first, then payme). checkout.uz is NOT a value "
            "here: it is added on top of any of these by BAYRAM_CHECKOUTUZ_ENABLED. Any rail "
            "that takes money must ship WITH credits_enforced; see bayram.main's refusal."
        ),
    )
    #: Whether checkout.uz is SOLD on. A separate bool rather than a fifth
    #: :data:`CheckoutRail` value, because it composes with every existing value instead of
    #: multiplying them: the ordered rail list is ``checkout_provider``'s rails followed by
    #: checkout.uz when this is on (``bayram.checkout_rails.wired_rails``, DECISIONS.md D28).
    #:
    #: **This gates sales, not settlement.** The worker's poller and the webhook route run
    #: whenever :attr:`checkoutuz_api_key` is set, whatever this says, so turning the rail off
    #: never strands a payment a customer already started — there is no drain procedure
    #: because none is needed. The owner's per-rail switch in the admin panel is a softer,
    #: restart-free off on top of this one; this is the hard off.
    checkoutuz_enabled: bool = Field(default=False)
    #: Whether a settled REDIRECT payment starts the render it was opened for.
    #:
    #: ``False`` restores, exactly, the behaviour that shipped before ``DECISIONS.md D17``:
    #: the customer is told their payment landed and presses 🎬 themselves. It is the rollback
    #: lever for that decision, and it is an environment variable rather than a code change
    #: precisely so the rollback needs a restart and not a deploy — which is what this
    #: repository's decision format asks a fallback to be.
    #:
    #: **No effect on a stub deployment**, and therefore no blast radius on one: the pending
    #: branch that records a render marker is unreachable when ``charge`` reports the purchase
    #: already paid, so nothing is ever recorded and nothing is ever resumed. Default ``True``
    #: for that reason — the feature is off by construction everywhere it was not wanted.
    auto_render_on_payment: bool = Field(default=True)

    @property
    def is_production(self) -> bool:
        return self.environment == "prod"


class Settings(DomainSettings):
    """Every knob in the system. Immutable once loaded.

    Build one with :func:`build_settings`, never with ``Settings()`` in application code:
    only ``build_settings`` decides whether the vendor credentials are required, and only
    it converts a validation failure into a ``ConfigError`` that names the variable.

    The pricing, currency, credit-policy, lyric-budget and rail-switch fields are inherited
    from :class:`DomainSettings` (WEB_AND_MINI_APP_BUILD_PLAN §4.5). They are read from the
    same ``BAYRAM_*`` variables with the same defaults as before they moved.
    """

    model_config = SettingsConfigDict(
        env_prefix=ENV_PREFIX,
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True,
    )

    # -- runtime (``environment`` is on DomainSettings) -----------------------
    log_level: LogLevel = Field(default="INFO")
    is_debug: bool = Field(default=False)
    use_fake_providers: bool = Field(
        default=False,
        description=(
            "Swap every vendor adapter for its Fake. No API key is read, nothing is spent, "
            "and the whole app runs offline. Never enable in prod."
        ),
    )

    # -- telegram -----------------------------------------------------------
    #: Empty is only legal in a process that builds settings with
    #: ``require_vendor_secrets=False``; every other caller gets it back as required.
    telegram_bot_token: str = Field(default="")

    # -- infrastructure -----------------------------------------------------
    database_url: str = Field(min_length=1, description="postgresql+asyncpg://…")
    redis_url: str = Field(default="redis://localhost:6379/0")

    # -- Music generation providers -----------------------------------------
    music_provider: Literal["elevenlabs", "gemini"] = Field(
        default="elevenlabs",
        description="Which adapter serves primary music generation: 'elevenlabs' or 'gemini'.",
    )

    # -- ElevenLabs (music + RU/EN TTS + STT) -------------------------------
    elevenlabs_api_key: str = Field(default="")  # required — see telegram_bot_token
    elevenlabs_base_url: str = Field(default="https://api.elevenlabs.io")
    music_model_id: str = Field(default="music_v2", description='"music_v1" | "music_v2"')
    music_output_format: str = Field(default="mp3_44100_128")
    music_max_concurrency: int = Field(
        default=2,
        ge=1,
        le=10,
        description="Vendor's simultaneous-render ceiling: 2 on Starter/Creator/Pro, 5 on Scale.",
    )
    #: The only rate on this class that ships non-zero, and the bound is ``ge`` rather than
    #: ``gt`` so that "I do not know what a minute of music costs" stays sayable. Every other
    #: leg can say it — ``elevenlabs_usd_per_character`` and the four
    #: ``llm_*_usd_per_million_*`` fields all ship ``0.0`` — and a floor that forbids zero
    #: would leave music the one vendor call an operator is FORCED to put a price on, which
    #: is the shape that fabricates numbers.
    music_usd_per_minute: float = Field(
        default=0.15,
        ge=0.0,
        description=(
            "Rate the usage line's cost estimate is derived from. The shipped 0.15 is a "
            "placeholder list price, so a fresh deployment's music rows carry a real figure "
            "labelled ESTIMATED — reconcile it against the dashboard. Set 0.0 to mean NOT "
            "PRICED: the render is still measured and logged, cost_usd stays NULL and the "
            "panel prints 'not priced', which is not the same claim as a free render."
        ),
    )

    # -- Gemini Music (Google Lyria) ----------------------------------------
    gemini_api_key: str = Field(
        default="",
        description="Google AI Studio / Gemini API key. Used for Gemini Music when set.",
    )
    gemini_music_model_id: str = Field(
        default="lyria-3.5",
        description='Gemini music model id, e.g. "lyria-3.5" or "lyria-3-clip-preview".',
    )
    gemini_music_base_url: str = Field(
        default="https://generativelanguage.googleapis.com",
        description="Base URL for Gemini Music API.",
    )
    gemini_music_max_concurrency: int = Field(
        default=2,
        ge=1,
        le=20,
        description="Gemini music simultaneous-render ceiling.",
    )
    gemini_music_usd_per_request: float | None = Field(
        default=None,
        ge=0.0,
        description=(
            "USD Google charges per Lyria request. Lyria is priced per song, not per minute. "
            "Unset means the published price of `gemini_music_model_id` "
            "(`bayram.providers.music.gemini.LYRIA_USD_PER_REQUEST`); an unknown model with "
            "no override is recorded unpriced rather than guessed."
        ),
    )
    tts_max_concurrency: int = Field(default=3, ge=1, le=20)
    tts_model_id: str = Field(default="eleven_v3")
    stt_model_id: str = Field(default="scribe_v2")

    elevenlabs_usd_per_character: float = Field(default=0.0, ge=0.0)

    # -- TTS cast and routing (both are data, replaceable without a deploy) --
    tts_voice_registry_json: str = Field(
        default="", description="Non-empty JSON replaces the persona catalogue."
    )
    tts_routes: str = Field(
        default="",
        description='Non-empty overrides the split, e.g. "ru=elevenlabs_tts".',
    )

    # -- LLM ----------------------------------------------------------------
    llm_api_key: str = Field(default="")  # required — see telegram_bot_token
    llm_base_url: str = Field(default="https://openrouter.ai/api/v1")
    llm_model_id: str = Field(default="google/gemma-4-31b-it:free")
    llm_provider: Literal["gemini", "openai"] = Field(
        default="openai",
        description=(
            "Which adapter serves the primary model. OpenRouter is OpenAI-compatible, so it "
            "uses the 'openai' adapter with llm_base_url pointed at it."
        ),
    )
    #: Optional — an unconfigured failover is a supported deployment — but still a vendor
    #: credential, so it is in ``VENDOR_SECRET_FIELDS`` and the admin host is refused it.
    llm_fallback_api_key: str = Field(default="")
    #: An OpenRouter **management** key, held for one purpose: ``GET /api/v1/credits``, the
    #: only endpoint that reports the account's prepaid balance rather than the cap on one
    #: inference key. ``GET /api/v1/key`` — what the balance poller has always used — answers
    #: ``limit: null`` for an uncapped key, which is an honest "no figure" and cannot be
    #: turned into a percentage; this key is what makes the panel's balance ring a fraction
    #: of something real.
    #:
    #: **It is the most dangerous credential this deployment holds, and it is optional.** A
    #: management key can create and revoke API keys and read the account, so its blast
    #: radius is larger than the spend it reports: leaked, it does not merely bill us, it
    #: locks the workers out. It is therefore in ``VENDOR_SECRET_FIELDS`` (a prod admin host
    #: is refused it outright) and NOT in ``REQUIRED_VENDOR_SECRET_FIELDS`` — every process
    #: starts without it and the poller simply reports the uncapped key it always did. Only
    #: the balance poller in the worker ever reads it; no inference path touches it.
    openrouter_management_key: str = Field(default="")
    llm_fallback_provider: Literal["gemini", "openai"] = Field(
        default="openai", description="Which adapter serves the documented failover model."
    )
    llm_fallback_base_url: str = Field(
        default="", description="Empty means the OpenAI-compatible adapter's own default host."
    )
    llm_fallback_model_id: str = Field(default="gpt-5.6-luna")
    llm_temperature: float = Field(default=0.7, ge=0.0, le=2.0)
    llm_max_output_tokens: int = Field(default=2_048, gt=0)
    llm_disable_reasoning: bool = Field(
        default=False,
        description=(
            "Ask the gateway to turn the model's reasoning trace OFF. Needed for a hybrid "
            "reasoning model behind an OpenRouter-shaped endpoint: the trace is billed and "
            "capped as OUTPUT, so it eats llm_max_output_tokens and the JSON object is cut "
            "off mid-string — finish_reason 'length', then LlmParseError, measured at 1,931 "
            "reasoning tokens of a 2,048 cap on nemotron-3-super. Default off because the "
            "field is an OpenRouter extension that a strict OpenAI host rejects outright, "
            "and because a non-reasoning model does not need it. Ignored by the Gemini "
            "adapter, which has its own thinking controls."
        ),
    )

    # -- LLM token rates (per MILLION tokens) -------------------------------
    #
    # A ZERO rate is the shipped default and it does not mean "free". It means no rate is
    # configured in this deployment, so the chat-completion leg records its token counts
    # and NO dollar figure at all — ``vendor_usage.cost_usd`` stays NULL and the panel
    # prints "not priced" rather than "$0.00". The two readings are different facts and
    # only one of them is true.
    #
    # None of the four is live-editable, deliberately (``docs/product/ADMIN_PANEL_PLAN.md`` §8.4):
    # a rate edited while the system is running silently rewrites what every row already
    # written means, against a ``cost_source`` that still claims the figure was DERIVED
    # from the rate card. Changing a rate is a deploy, and the rows either side of it are
    # then honestly attributable to the rate that was in force.
    #
    # Rates apply only where the vendor did not bill us directly. OpenRouter returns its
    # own ``usage.cost`` and that number always wins (VENDOR_REPORTED); these settings are
    # the fallback arithmetic for a host that reports tokens and nothing else.
    llm_usd_per_million_prompt_tokens: float = Field(default=0.0, ge=0.0)
    llm_usd_per_million_completion_tokens: float = Field(default=0.0, ge=0.0)
    #: The FAILOVER account's own rate card. Separate from the primary's because the
    #: fallback is usually a different model on a different account, and averaging the two
    #: would make "what is the fallback costing us" unanswerable — which is the same reason
    #: ``vendor_usage.is_fallback`` exists.
    llm_fallback_usd_per_million_prompt_tokens: float = Field(default=0.0, ge=0.0)
    llm_fallback_usd_per_million_completion_tokens: float = Field(default=0.0, ge=0.0)

    # NO STT RATE IS DECLARED, AND THE ABSENCE IS THE DECISION. ElevenLabs bills Scribe per
    # MINUTE OF AUDIO, and nothing in this system measures audio duration: the transcription
    # leg knows how many bytes it uploaded and nothing else. A rate multiplied by a guessed
    # bitrate is a fabricated number, so transcription carries no cost at all — its rows are
    # recorded with cost NULL and the panel says so.

    # -- vendor balance polling ---------------------------------------------
    #
    # Read ONLY inside the ARQ worker. The admin process must never hold an HTTP client and
    # a vendor key (ADMIN_PANEL_PLAN §4.2), so the worker polls and writes ``vendor_balances``
    # and the panel reads a table whose numbers are already computed. NONE of the four below
    # is a credential, so ``VENDOR_SECRET_FIELDS`` is untouched and the admin's
    # ``FORBIDDEN_ENV_VARS`` derives the same four names it does today — the poller
    # authenticates with ``llm_api_key``, ``llm_fallback_api_key`` and ``elevenlabs_api_key``,
    # all three already in that tuple. The one endpoint that WOULD have needed a fifth secret
    # (OpenRouter's ``/api/v1/credits``, documented "Management key required") is deliberately
    # not used, and that non-change is the security boundary's receipt.
    vendor_balance_poll_enabled: bool = Field(
        default=True,
        description=(
            "Poll OpenRouter and ElevenLabs hourly for remaining credit and quota. Off means "
            "the balance table is never written and the dashboard's balance tiles render "
            "'not polled', which is the honest empty state. Separate from "
            "BAYRAM_USE_FAKE_PROVIDERS: that says 'contact no vendor at all', this says 'do not "
            "call this one surface'."
        ),
    )
    vendor_balance_timeout_s: float = Field(
        default=10.0,
        gt=0,
        le=60.0,
        description=(
            "Per-request timeout for one balance probe. Matches "
            "providers/tts/elevenlabs_api.DEFAULT_HEALTH_TIMEOUT_S, the timeout the existing "
            "probe of the very same ElevenLabs endpoint already uses — two different timeouts "
            "against one URL would be a difference nobody could explain. Upper bound 60 "
            "because a balance nobody can fetch in a minute is a vendor outage, and reporting "
            "it as one is more useful than waiting."
        ),
    )
    vendor_balance_job_timeout_s: float = Field(
        default=60.0,
        gt=0,
        le=600.0,
        description=(
            "Whole-cron ceiling for the balance poll. Deliberately NOT queue_job_timeout_s "
            "(900.0), which is sized for a music render: this job makes at most three GETs "
            "and runs two small aggregates, and a cron holding a worker slot for fifteen "
            "minutes over a hung probe would starve the job a paying customer is waiting on, "
            "hourly, forever. Not derived from vendor_balance_timeout_s either — the job also "
            "queries the database, and a derived ceiling would silently tighten the moment "
            "somebody lowered the HTTP timeout."
        ),
    )
    vendor_balance_estimate_window_days: int = Field(
        default=30,
        ge=1,
        le=365,
        description=(
            "Trailing window the per-song divisor behind 'songs remaining' is measured over: "
            "vendor spend (or billed characters) attributed to orders delivered in this "
            "window, divided by those orders. 30 days because shorter lets a quiet week "
            "produce a divisor from three orders and longer averages across a rate-card "
            "change. Bounded so a typo cannot put a full scan of the largest table in the "
            "schema on an hourly cron."
        ),
    )

    # -- timeouts (seconds) -------------------------------------------------
    llm_timeout_s: float = Field(default=45.0, gt=0)
    music_timeout_s: float = Field(default=420.0, gt=0)
    tts_timeout_s: float = Field(default=60.0, gt=0)
    stt_timeout_s: float = Field(default=30.0, gt=0)

    # -- retry bounds (``provider_backoff_base_s`` is on DomainSettings) -------
    provider_max_attempts: int = Field(default=4, ge=1, le=10)
    provider_backoff_jitter: float = Field(default=0.2, ge=0.0, le=1.0)
    llm_parse_max_attempts: int = Field(default=2, ge=1, le=5)

    # -- the name subsystem -------------------------------------------------
    name_candidate_order: Annotated[tuple[NameStrategy, ...], NoDecode] = Field(
        default=DEFAULT_NAME_CANDIDATE_ORDER,
        min_length=1,
        description="Rank order for candidate orthographies. Reorder freely; do not edit code.",
    )
    name_verification_max_attempts: int = Field(
        default=3,
        ge=1,
        le=6,
        description="Acoustic re-rolls of the name chunk before we deliver the best attempt.",
    )
    name_match_min_similarity: float = Field(
        default=0.85,
        ge=0.0,
        le=1.0,
        description="Normalised-string similarity above which an STT transcript counts as a match.",
    )
    name_chunk_duration_ms: int = Field(
        default=8_000,
        ge=3_000,
        le=120_000,
        description="The name gets its own short chunk so a re-render costs one chunk.",
    )
    is_name_verification_enabled: bool = Field(default=True)

    # -- song shape ---------------------------------------------------------
    song_length_ms: int = Field(default=90_000, ge=3_000, le=600_000)
    greeting_min_duration_s: float = Field(default=20.0, gt=0)
    greeting_max_duration_s: float = Field(default=45.0, gt=0)
    greetings_per_kit: int = Field(
        default=0,
        ge=0,
        le=5,
        description="0 sells a song-only kit and buys no speech at all.",
    )

    # -- audio post ---------------------------------------------------------
    ffmpeg_binary: str = Field(default="ffmpeg")
    ffprobe_binary: str = Field(default="ffprobe")
    ffmpeg_timeout_s: float = Field(
        default=180.0, gt=0, description="Subprocess wall clock. Not a vendor timeout."
    )

    # -- New Year card renders (worker only, NEW_YEAR_CARDS_SPEC §2.6) ---------
    #: Wall clock for one card render child (frames + MP4 + optional GIF). 150 s is five
    #: times the ~30 s estimate on 2 vCPU, so only a runaway hits it.
    newyear_render_timeout_s: int = Field(default=150, ge=30, le=600)
    #: Card renders at once. One: a render peaks near 350 MB and the host has ~830 MB free,
    #: so two is the most it can carry.
    newyear_render_concurrency: int = Field(default=1, ge=1, le=2)
    #: How long a card job waits for a render slot before failing ``timeout``. The arq job
    #: timeout is DERIVED from this plus the render timeout
    #: (``bayram.cards.policy.newyear_job_timeout_s``), never configured separately.
    newyear_slot_wait_s: int = Field(default=60, ge=5, le=300)

    # -- New Year name-video renders (worker only, NEW_YEAR_NAME_VIDEO_SPEC §2.4) -
    #: Wall clock for one name-video render child: engine render (5–15 s) + TTS (up to 40 s of
    #: rate-limit wait) + the CTA overlay re-encode at ``-threads 1`` + poster/thumb, with room.
    namevideo_render_timeout_s: int = Field(default=240, ge=60, le=900)
    #: How long a name-video job waits for the render slot it SHARES with the cards
    #: (``AppContainer.card_slots``) before failing ``timeout``. Sized for a full backlog of 4.
    #: The arq job timeout is DERIVED: slot wait + render timeout + 60 s
    #: (``bayram.namevideo.policy.name_video_job_timeout_s``).
    namevideo_slot_wait_s: int = Field(default=180, ge=5, le=600)
    #: Comma-separated Gemini API keys for the spoken name, passed to the render child as
    #: ``BAYRAM_GEMINI_TTS_API_KEYS`` (the engine reads ``os.environ``, which ``BAYRAM_ENV_FILE``
    #: never reaches; §2.2 fact 1). Empty: only ``gemini_api_key`` is passed. Both empty: TTS
    #: fails soft and every video uses its template's fixed line.
    namevideo_tts_api_key: str = Field(default="")
    #: Days a spoken-name clip stays in ``<root>/tts-cache`` (§3.2 step 7). 0 (the code
    #: default) never sweeps, so a developer's worker cannot delete a template build cache;
    #: production sets 30.
    namevideo_tts_cache_days: int = Field(default=0, ge=0, le=365)
    loudnorm_song_lufs: float = Field(default=-14.0)
    loudnorm_speech_lufs: float = Field(default=-16.0)
    loudnorm_true_peak_db: float = Field(default=-1.0)
    opus_bitrate_bps: int = Field(default=32_000, gt=0)
    opus_sample_rate_hz: int = Field(default=48_000, gt=0)
    fade_in_ms: int = Field(default=250, ge=0)
    fade_out_ms: int = Field(default=1_500, ge=0)
    silence_trim_threshold_db: float = Field(default=-50.0)

    # -- moderation ---------------------------------------------------------
    is_moderation_enabled: bool = Field(default=True)

    # -- inbound gate (the throttle and the block cache) ---------------------
    #: These three are **never** behind ``credits_enforced``. That flag covers the balance
    #: check, which refuses a paying-intent customer with no way to top up; the throttle and
    #: the block gate refuse abuse, and shipping an abuse rail dark is shipping no rail.
    #:
    #: The throttle is a FIXED window, so a burst can straddle a boundary and land up to
    #: twice ``inbound_max_updates`` inside one window's worth of wall time. That is
    #: deliberate — see ``bayram.ratelimit`` — because what this bounds is one human's tap rate,
    #: not a security boundary.
    inbound_window_s: int = Field(
        default=60, ge=1, description="Length of the inbound throttle's fixed window."
    )
    #: A full walk through the wizard is about ten updates and a customer who re-reads the
    #: lyric a few times is more, so the ceiling sits well clear of any honest session: too
    #: tight and the bot tells a paying customer to slow down mid-order, which costs a sale
    #: to save nothing. Thirty a minute still stops a script dead.
    inbound_max_updates: int = Field(
        default=30, ge=1, description="Updates one account may send per window."
    )
    #: How long a block answer is reused before ``balance_for`` is asked again. The cost is
    #: the lag on an UNBLOCK — an operator lifting a block waits up to this long, per
    #: process — and the thing it buys is that the block gate is not a database round trip
    #: on every inbound update, taken inside the FSM isolation lock.
    inbound_block_cache_s: int = Field(
        default=60, ge=1, description="Seconds a blocked/not-blocked answer is cached for."
    )
    #: ``/privacy``, ``/forget`` and ``/support`` skip the block gate and the ordinary
    #: ceiling — a data-subject request must never be refused by an abuse control — but they
    #: get a budget of their own rather than none. ``/forget`` opens a transaction that
    #: rewrites every ledger row for the account and deletes its balance; exempt from every
    #: limiter, it was an unmetered write amplifier for anyone willing to hold the key down.
    #: Three a minute is far past what a person needs, and the command is idempotent.
    inbound_erasure_max_updates: int = Field(
        default=3, ge=1, description="Data-subject commands one account may send per window."
    )

    # -- support ------------------------------------------------------------
    #: Where ``/support`` sends a customer whose song came out wrong: an ``@handle``, a
    #: ``t.me`` link or an address. Deliberately defaulted to empty rather than to a
    #: plausible-looking placeholder — a destination nobody reads is worse than no
    #: destination, because the customer believes they have reported the problem. The
    #: handler renders different copy when it is empty and asks them to reply in the chat.
    support_contact: str = Field(default="")

    # THE SUPPORT GROUP IS NOT A SETTING. ``support_group_chat_id`` and
    # ``support_group_thread_id`` stood here until 2026-09-15 and were REMOVED — not renamed,
    # not deprecated, not kept as a fallback. The Telegram group that receives ticket cards is
    # now a row in ``bot_chats`` selected from the admin panel: SUPPORT_TICKETS_SPEC §3.8, and
    # the 2026-09-15 amendment to D18. Repointing the staff inbox was a unit-file edit, a
    # redeploy and a bot restart, which is why in practice it never moved.
    #
    # **Do not put either variable back, in any form — seed, pin, default or override.** The
    # database row is the ONLY authority by design. A setting that seeded or overrode the
    # selection would be a second source of truth needing a precedence rule, and the first
    # question asked in every support incident — "which room is this actually posting into?" —
    # would have two answers, one of them invisible to the panel screen that exists to show it.
    # Both fields were added and deleted inside the same day and are deployed nowhere, so
    # nothing here is a compatibility shim: there is no operator to warn and no value to carry.
    #
    # The two readers reach the selection through a port rather than through ``Settings``. The
    # bot resolves it per update, because the group filter is now dynamic: a cached answer keeps
    # claiming messages in a room an operator has just stopped using, and posts the next
    # customer's complaint there. The worker reads it inside the job, after the transaction that
    # chose it has committed. "No group selected" is the same state ``0`` used to mean — the
    # ticket is still written, the customer is still answered, the board still fills, only the
    # group post is skipped — and it remains the shipped default, because an empty table is what
    # a fresh deployment has.
    #
    # :attr:`support_panel_base_url` below STAYS a setting. It is a display string pasted into a
    # URL button, not the group, and nothing selects it.

    #: Base URL of the admin panel, used for one thing: the ``🔗 Open in panel`` URL button on
    #: the group card. Empty is the default and means the button is OMITTED ENTIRELY — not
    #: rendered pointing at a relative path, not pointed at ``localhost``. Telegram validates a
    #: URL button at send time, so a half-configured link is not a dead button but a 400 that
    #: loses the whole card; and a button that opens nothing is the same broken promise
    #: :attr:`support_contact` refuses to make.
    #:
    #: The bot and the worker never *call* the panel — they only paste this string into a
    #: button — so this is a display value, not a service address, and no credential travels
    #: with it.
    support_panel_base_url: str = Field(
        default="",
        description=(
            "Base URL of the admin panel for the ticket card's Open-in-panel button. "
            "Empty omits the button rather than linking nowhere."
        ),
    )

    #: The Mini App's address, for the chat's menu button (WEB_AND_MINI_APP_BUILD_PLAN
    #: §11, M2). **Empty is the default and means the bot makes no menu-button call at all**
    #: — the live bot behaves exactly as it did before this setting existed, and whatever
    #: menu button Telegram already shows is left alone. Set, the bot publishes a ``web_app``
    #: menu button at start and re-labels it per chat when a customer picks a language
    #: (:mod:`bayram.bot.miniapp_menu`). Telegram accepts only an ``https://`` address here,
    #: so anything else is refused at settings-build time rather than as a 400 at start.
    miniapp_url: str = Field(
        default="",
        max_length=512,
        description=(
            "https:// address of the Mini App for the chat menu button 'Qoʻshiq yaratish'. "
            "Empty publishes no menu button (the default)."
        ),
    )

    # -- languages ----------------------------------------------------------
    default_ui_language: Language = Field(default=Language.UZ_LATN)
    supported_languages: Annotated[tuple[Language, ...], NoDecode] = Field(
        default=(Language.UZ_LATN, Language.UZ_CYRL, Language.RU, Language.EN),
        min_length=1,
    )

    # -- queue (``queue_job_timeout_s``/``queue_max_tries`` on DomainSettings) -
    worker_concurrency: int = Field(default=15, ge=1, le=200)
    queue_result_ttl_s: float = Field(
        default=3_600.0,
        gt=0,
        description="How long a finished job's result stays in Redis. Not a storage TTL.",
    )
    #: Whether the hourly workspace sweep (``WEB_AND_MINI_APP_BUILD_PLAN §4.0 F7``,
    #: :mod:`bayram.runtime.workspace_sweep`) only LOGS what it would delete. ``False`` — the
    #: shipped value — deletes: the sweep is the EPHEMERAL retention clock, and a clock that
    #: only reports is the dead promise it replaced. ``True`` is the lever for a host it has
    #: never run on: every per-directory decision is logged as "would delete" and nothing is
    #: removed or archived. Never a boot refusal in either direction.
    workspace_sweep_dry_run: bool = Field(default=False)
    #: THE KILL SWITCH for that sweep. ``False`` skips it entirely — no directory is listed,
    #: judged, archived or deleted — while the retention purge it rides along with runs
    #: exactly as before. Takes effect at the next worker restart, like every setting here.
    #: ``True`` ships, for ``workspace_sweep_dry_run``'s reason.
    workspace_sweep_enabled: bool = Field(default=True)
    #: The most working directories one hourly run deletes. 200 an hour is 4 800 a day, far
    #: above the sale rate, so a first run's backlog drains in days without one long run
    #: holding a worker slot while it unlinks a year of renders. Must equal
    #: ``bayram.runtime.workspace_sweep.DEFAULT_WORKSPACE_SWEEP_BATCH`` (pinned by a test;
    #: not imported, because ``config`` imports nothing from ``runtime``).
    workspace_sweep_batch: int = Field(default=200, ge=1, le=5_000)

    # -- outbound pacing (broadcasts, and every fan-out after them) ---------
    #: HOW FAST THIS DEPLOYMENT MAY TALK TO TELEGRAM, across every worker process.
    #:
    #: Telegram publishes ~30 messages/second to *different* chats as the point at which a
    #: bot starts being rate limited (and 20/minute into one group; a broadcast sends one
    #: message per account, so only the first applies). That figure is a soft threshold the
    #: API documents in prose, not a contract, and exceeding it earns a ``retry_after`` on
    #: the BOT TOKEN — which stops the orders, not merely the campaign.
    #:
    #: Twelve, therefore: NFR-23 caps reminders **plus** broadcasts together at half of the
    #: published ceiling, and twelve sits under that half with headroom for the reminder
    #: fan-out that shares the same Redis bucket by name (``bayram.runtime.pacer``). The cost
    #: of being wrong upwards is an outage of the paid product; the cost of being wrong
    #: downwards is that a 50 000-recipient campaign takes 70 minutes instead of 45.
    #:
    #: Capped at 30 rather than left open: a number above the published ceiling is not a
    #: tuning choice, it is a flood wait with extra steps.
    broadcast_send_rate_per_s: int = Field(
        default=12,
        ge=1,
        le=30,
        description=(
            "Outbound Telegram messages per second, shared across all worker processes "
            "through Redis. Telegram limits at ~30/s per bot token; this stays well under."
        ),
    )

    #: HOW LONG ONE SEND CHUNK MAY HOLD A WORKER SLOT.
    #:
    #: Its own knob and deliberately not ``queue_job_timeout_s``: 900 seconds is sized for a
    #: music render, and a campaign is 250 chunks — a chunk that could hold one of fifteen
    #: slots for a quarter of an hour would starve the paying customer queued behind it, 250
    #: times. At the shipped rate a 200-message chunk is under twenty seconds of sending, so
    #: 120 leaves room for a slow Telegram without ever being the normal case.
    #:
    #: **The timeout is a cancellation and the cancellation is not free.** ARQ cancels the
    #: coroutine, which leaves whatever rows it had claimed in ``sending`` — counted as
    #: neither sent nor failed until the sweep ages them to ``unknown``. That is the correct
    #: trade (a message sent twice is worse than a hole in a counter) and it is also why this
    #: number should not be tuned downwards to "keep chunks snappy": every cancellation buys
    #: an unresolved row.
    broadcast_chunk_timeout_s: float = Field(
        default=120.0,
        gt=0,
        description=(
            "Seconds one broadcast send chunk may run before arq cancels it. A cancelled "
            "chunk leaves its claimed rows unresolved, so this is not a knob to shorten."
        ),
    )
    #: HOW LONG A CLAIMED RECIPIENT MAY SIT IN ``sending`` BEFORE IT IS WRITTEN OFF.
    #:
    #: A row moves to ``sending`` and is committed *before* the message leaves, so a job
    #: killed between the two leaves a row nobody can classify: it may or may not have
    #: reached Telegram. It is never retried — that is the never-double-send rule — and after
    #: this lease the sweep retires it to ``unknown``, where the panel shows it as its own
    #: number rather than folding it into "failed".
    #:
    #: Five minutes: comfortably longer than :attr:`broadcast_chunk_timeout_s`, so a chunk
    #: that is merely slow is never written off underneath itself, and short enough that a
    #: campaign whose last worker died finishes within a sweep or two instead of hanging on
    #: ``outstanding > 0`` forever. The same number bounds "this campaign has stalled" in the
    #: due sweep, because it is the same question asked of the row above the recipients.
    broadcast_sending_lease_s: float = Field(
        default=300.0,
        gt=0,
        description=(
            "Seconds a claimed recipient may stay 'sending' before the sweep retires it to "
            "'unknown'. Must exceed BAYRAM_BROADCAST_CHUNK_TIMEOUT_S."
        ),
    )

    # -- checkout rail (Payme; ``checkout_provider`` is on DomainSettings) -----
    #: The cashbox id, from Кассы -> the kassa -> Настройки -> Инструменты разработчика.
    #:
    #: **Public by design, and that is why it is on THIS model.** It is rendered inside a
    #: base64 blob in a URL a customer's browser opens, so it is neither a credential nor
    #: secret-shaped, and the bot needs it because the BOT is what builds the link. The
    #: Merchant API KEY is a different animal entirely — an inbound verification secret held
    #: by one process — and is deliberately not a field here at all; see
    #: :data:`FOREIGN_SECRET_ENV_VARS`.
    #:
    #: Blank is allowed so that a deployment on the stub boots with no Payme configuration
    #: whatsoever. The refusal happens where the rail is BUILT, in
    #: ``bayram.runtime.container._build_checkout``, which is the ``build_llm_provider``
    #: precedent: a credential is required by the thing that needs it, not by every boot.
    payme_merchant_id: str = Field(default="", max_length=64)
    #: An override for the checkout host. Blank derives it: ``https://checkout.paycom.uz`` in
    #: production, ``https://test.paycom.uz`` when :attr:`payme_is_sandbox`. It exists because
    #: Payme has moved this hostname before and a rail that can only be repointed by a release
    #: is a rail that is down for as long as a release takes.
    payme_checkout_base_url: str = Field(default="", max_length=255)
    #: The account subfield name inside the link (``ac.<field>``). **It must equal the
    #: cabinet's «Настройка Аккаунт» field name exactly**, and that is configured by a human in
    #: a web form no API can read. A mismatch makes every ``CheckPerformTransaction`` a
    #: ``-31050`` that looks like our bug, which is why the gateway's ``-31050`` log line names
    #: the fields it actually received alongside this one.
    payme_account_field: str = Field(default="order_id", min_length=1, max_length=32)
    #: Where Payme sends the customer after paying. **Blank is the default and blank is safe**:
    #: settlement is webhook-driven and depends on nothing the customer does, so an absent
    #: return URL is a fully working payment. A ``;`` anywhere in it is REFUSED below.
    payme_return_url: str = Field(default="", max_length=255)
    #: Whether links are built against the rail's test environment. Stamped onto every intent,
    #: so rehearsal rows are excludable from every revenue figure by construction rather than
    #: by remembering which week the sandbox was in use.
    #:
    #: **Defaults to True**, which is the opposite of most flags here and is deliberate: the
    #: failure mode of an accidental ``true`` in production is a link that does not charge
    #: anybody, and the failure mode of an accidental ``false`` in a rehearsal is a real card
    #: charged for a test. Only one of those needs a refund.
    payme_is_sandbox: bool = Field(default=True)
    #: How long an issued checkout link stays payable, in seconds. 12 hours by default, which
    #: matches Payme's own transaction window.
    #:
    #: Bounded ``60..86_400`` for this rail's own coherence: under a minute is not a product,
    #: and a link valid for longer than the 12-hour transaction it can open is a link whose
    #: second half is a promise the rail will not keep. **The bound that actually matters is not
    #: expressible here** — this must be strictly less than the wizard-state TTL, or a customer
    #: could pay for a draft that has already expired — because that number lives in
    #: ``bayram.bot.app``, which imports this module. ``bayram.main`` asserts it at boot
    #: instead, and the two checks are not redundant: this one is about the rail, that one is
    #: about two subsystems' clocks agreeing.
    payme_intent_ttl_s: int = Field(default=43_200, ge=60, le=86_400)

    # -- checkout rail (Rahmat - rhmt.uz) -----------------------------------
    #: Application ID for Rahmat / MultiCard acquiring API.
    rhmt_application_id: str = Field(default="", max_length=128)
    #: Store ID for Rahmat merchant account.
    rhmt_store_id: int | None = Field(default=None)
    #: Override for Rahmat API base URL (empty derives from rhmt_is_sandbox).
    rhmt_checkout_base_url: str = Field(default="", max_length=255)
    #: Inbound callback URL Rahmat notifies on payment.
    rhmt_callback_url: str = Field(default="https://pay.bayrambot.uz/rhmt/callback", max_length=255)
    #: Where customer returns after paying on Rahmat checkout page. Blank (the default) means
    #: "back to this bot", resolved at boot like ``checkoutuz_return_url`` — unless
    #: ``.env.rhmt`` sets one (``bayram.main.resolve_return_urls``).
    rhmt_return_url: str = Field(default="", max_length=255)
    #: Whether to build links against Rahmat's sandbox (dev-mesh.multicard.uz).
    rhmt_is_sandbox: bool = Field(default=True)
    #: Whether the worker runs the Rahmat reconcile poll (``bayram.rhmt.jobs``,
    #: ``WEB_AND_MINI_APP_BUILD_PLAN §4.0 F5``): every few minutes it asks Rahmat about every
    #: open Rahmat invoice and settles a confirmed paid one through the callback's own
    #: settlement, so a
    #: lost callback no longer means a customer charged with nothing credited. **The kill
    #: switch**: ``false`` removes the cron at the next worker restart and leaves the callback
    #: exactly as it was. Like checkout.uz's poll it deliberately does NOT follow
    #: ``checkout_provider`` — a payment already started must still settle after the rail is
    #: switched off — and it needs no credential of its own beyond the Rahmat application id
    #: and secret the bot already resolves; with neither, every run is a cheap skip.
    rhmt_poll_enabled: bool = Field(default=True)
    #: How often that poll runs, in minutes. With the poll's fixed settle delay
    #: (``RHMT_POLL_SETTLE_DELAY_S``) it sets how long a paying customer waits when the
    #: callback is lost, so customer-facing, hence a setting
    #: (``checkoutuz_poll_minutes``' argument).
    rhmt_poll_minutes: int = Field(default=5, ge=1, le=60)
    #: How many open Rahmat invoices one poll asks about. Bounded so a backlog is worked down
    #: across runs, oldest-asked first, instead of one run hammering Rahmat's API.
    rhmt_poll_batch: int = Field(default=50, ge=1, le=500)

    # -- checkout rail (checkout.uz — Click / Payme aggregator) -------------
    #: The merchant's Bearer key, from the checkout.uz dashboard. A credential, so it is in
    #: :data:`VENDOR_SECRET_FIELDS` and NOT in :data:`REQUIRED_VENDOR_SECRET_FIELDS`: a
    #: deployment that does not sell on checkout.uz boots without it. Blank with
    #: :attr:`checkoutuz_enabled` on is a BOOT REFUSAL naming this variable
    #: (``bayram.runtime.container.build_checkout``): an operator who turned the rail on meant
    #: to sell on it. ``wired_rails`` itself stays pure and requires both.
    checkoutuz_api_key: str = Field(default="")
    #: The API root. Only overridable because a rail repointable only by a release is down
    #: for as long as a release takes; checkout.uz documents no sandbox host.
    checkoutuz_base_url: str = Field(default="https://checkout.uz/api/v1", max_length=255)
    #: The per-payment ``webhook_url`` sent on ``create_payment``. The webhook is unsigned and
    #: never retried, so it only ACCELERATES settlement: the route verifies nothing in the body
    #: and asks the worker to re-read the payment from the API (DECISIONS.md D28). The public
    #: host must route ``/checkoutuz/*`` to the gateway for it to arrive at all.
    checkoutuz_webhook_base_url: str = Field(
        default="https://pay.bayrambot.uz/checkoutuz/callback", max_length=255
    )
    #: Where checkout.uz sends the customer after paying. **Blank (the default) means "back to
    #: this bot"**: the bot process asks Telegram for its own username at boot and uses
    #: ``https://t.me/<username>`` (``bayram.main.resolve_return_urls``), so a dev bot
    #: never hands its testers to the production bot. Set it only to send customers elsewhere.
    checkoutuz_return_url: str = Field(default="", max_length=255)
    #: How often the worker polls pending checkout.uz payments, in minutes. The poll is the
    #: source of truth (the webhook may never come), so this is the ceiling on how long a paid
    #: customer waits when the webhook is lost — customer-facing, hence a setting.
    checkoutuz_poll_minutes: int = Field(default=5, ge=1, le=60)
    #: How many pending payments one poll pass asks checkout.uz about. Bounded so a backlog is
    #: worked down across passes instead of one pass hammering a rail with no documented limit.
    checkoutuz_poll_batch: int = Field(default=50, ge=1, le=500)
    #: How often the worker's Payme sweep runs, in minutes.
    #:
    #: A BACKSTOP, not a mechanism: intent expiry is a predicate evaluated against the injected
    #: clock whenever a request forces the state machine to move, so no correctness property
    #: waits for this. The one arm that is genuinely about delivery is the re-enqueue of unsent
    #: "your payment went through" messages, which makes this number the ceiling on how long a
    #: paying customer can be left unnotified after a Redis outage at settlement time. That is
    #: customer-facing, which is why it is a setting and not a constant.
    payme_sweep_minutes: int = Field(default=5, ge=1, le=60)

    # -- validators ---------------------------------------------------------
    _normalize_lists = field_validator(
        "name_candidate_order", "supported_languages", mode="before"
    )(_split_csv)

    @field_validator("name_candidate_order")
    @classmethod
    def _candidates_must_be_unique(
        cls, value: tuple[NameStrategy, ...]
    ) -> tuple[NameStrategy, ...]:
        if len(set(value)) != len(value):
            raise ValueError(f"duplicate strategies in name_candidate_order: {value}")
        return value

    @field_validator("supported_languages")
    @classmethod
    def _languages_must_be_unique(cls, value: tuple[Language, ...]) -> tuple[Language, ...]:
        if len(set(value)) != len(value):
            raise ValueError(f"duplicate entries in supported_languages: {value}")
        return value

    @field_validator("miniapp_url")
    @classmethod
    def _miniapp_url_must_be_https(cls, value: str) -> str:
        """Empty, or an absolute ``https://`` address — the only kind Telegram takes."""
        value = value.strip()
        if not value:
            return ""
        parsed = urlsplit(value)
        if parsed.scheme != "https" or not parsed.hostname:
            raise ValueError(
                "must be empty or an absolute https:// address — Telegram refuses a web_app "
                "menu button on any other scheme"
            )
        return value

    @field_validator("payme_return_url")
    @classmethod
    def _return_url_must_not_truncate_the_link(cls, value: str) -> str:
        """Refuse a ``;`` in the return URL, because Payme's parser eats it silently.

        The checkout link is ``base64('key=value;key=value;…')`` and ``;`` is the separator.
        A ``;`` inside a VALUE is not escaped and is not rejected — verified against Payme's
        own sandbox parser, which simply truncates the value there and carries on. So a return
        URL containing one produces a link that Payme accepts, a payment that succeeds, and a
        customer redirected to half an address. Nothing observes that, which is exactly why it
        has to be refused at settings-build time: this is the last point at which the mistake
        is still cheap and still attributable.

        Percent-encoding is NOT the fix and must not be attempted here: the parser does not
        decode, so ``%3B`` would arrive as the literal three characters. The value is passed
        raw and the only safe answer is to forbid the character.
        """
        if ";" in value:
            raise ValueError(
                "must not contain ';' — Payme's link parser truncates a value at the first "
                "one, silently, producing a payment that works and a redirect that does not"
            )
        return value

    @field_validator("greeting_max_duration_s")
    @classmethod
    def _greeting_window_must_be_ordered(cls, value: float, info: Any) -> float:
        minimum = info.data.get("greeting_min_duration_s")
        if minimum is not None and value <= minimum:
            raise ValueError(
                f"greeting_max_duration_s ({value}) must exceed greeting_min_duration_s ({minimum})"
            )
        return value


class _VendorBoundSettings(Settings):
    """``Settings`` with ``REQUIRED_VENDOR_SECRET_FIELDS`` required again.

    A subclass rather than a validator flag: the requirement is expressed in the same
    place, and by the same mechanism, as every other constraint in this module, so the
    failure message an operator reads is the one pydantic already produces.
    """

    telegram_bot_token: str = Field(min_length=1)
    elevenlabs_api_key: str = Field(min_length=1)
    llm_api_key: str = Field(min_length=1)


_FAILURE_PREAMBLE: Final[str] = (
    "Configuration is invalid or incomplete. Fix these environment variables (see .env.example):"
)


def _describe_failure(exc: PydanticValidationError) -> str:
    lines: list[str] = []
    for issue in exc.errors():
        field = ".".join(str(part) for part in issue["loc"]) or "<root>"
        env_var = f"{ENV_PREFIX}{field.upper()}"
        lines.append(f"  {env_var}: {issue['msg']}")
    return "\n".join(lines)


def _instantiate[S: DomainSettings](model: type[S], overrides: Mapping[str, object] | None) -> S:
    """Build ``model`` from ``overrides`` + environment + dotenv; ``ConfigError`` on failure."""
    values: dict[str, Any] = dict(overrides or {})
    values.setdefault("_env_file", env_file())
    try:
        return model(**values)  # remaining values come from the environment and .env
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


def build_settings(
    overrides: Mapping[str, object] | None = None,
    *,
    require_vendor_secrets: bool = True,
) -> Settings:
    """Build settings from the environment, with ``overrides`` layered on top.

    ``overrides`` wins over the environment and over ``.env``; it is how the runtime
    config overlay validates a candidate change without writing it anywhere, and how a
    test builds a variant without touching the process environment.

    The dotenv file is :func:`env_file` — ``.env`` unless ``BAYRAM_ENV_FILE`` names another —
    passed as a default, so a caller that already has an opinion keeps it. That is how every
    test in this suite reads no file at all: ``build_settings({"_env_file": None})``.

    ``require_vendor_secrets=False`` builds the same model with the three vendor
    credentials left optional — for a process that must not hold them at all (the admin
    API) or that is only checking whether a set of values *would* validate. It never
    relaxes anything else, and ``load_settings`` — the path the bot and the worker boot
    through — always passes ``True``.

    Raises ``ConfigError`` and nothing else — callers never see a pydantic exception.
    """
    model = _VendorBoundSettings if require_vendor_secrets else Settings
    return _instantiate(model, overrides)


def build_domain_settings(overrides: Mapping[str, object] | None = None) -> DomainSettings:
    """Build only :class:`DomainSettings`, from the same environment and dotenv file.

    For a process that sells but holds none of the bot's or worker's vendor credentials (the
    web API, WEB_AND_MINI_APP_BUILD_PLAN §4.5). ``overrides`` and the dotenv default behave as
    in :func:`build_settings`; ``build_domain_settings({"_env_file": None})`` reads no file.
    Raises ``ConfigError`` and nothing else.
    """
    return _instantiate(DomainSettings, overrides)


def load_settings() -> Settings:
    """The bot's and the worker's boot path: the environment, vendor secrets required."""
    return build_settings(require_vendor_secrets=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Process-wide singleton. Tests should build ``Settings(...)`` directly instead."""
    return load_settings()
