"""The idempotency keys a purchase collapses onto, per surface.

WEB_AND_MINI_APP_BUILD_PLAN §4.1 (R1 item 3). Minting is separated from where the counter
lives: the bot keeps its per-scope ``purchase_seq`` in FSM data and hands the number in; the
web hands in the client's ``Idempotency-Key`` header instead. Neither surface's storage is
visible here.

Every key lands on a unique index — ``credit_ledger``, ``topup_purchases``,
``plan_purchases`` and ``payment_intents`` all carry ``idempotency_key`` at 128 characters —
so a key that reaches the store twice grants once and opens one intent.

**The two namespaces are disjoint by construction.** Bot keys begin ``topup:`` or ``plan:``;
web keys begin ``web:``. A web client can therefore never pick a header value that collides
with a bot purchase, however it spells it, because the prefix is ours and not theirs.
"""

from __future__ import annotations

import re
from typing import Final

from bayram.checkout import Product

__all__ = [
    "BALANCE_SCOPE",
    "MAX_KEY_LENGTH",
    "WEB_KEY_PREFIX",
    "InvalidIdempotencyKeyError",
    "balance_scope",
    "idempotency_key",
    "web_idempotency_key",
]

#: The width of every ``idempotency_key`` column the key can land on.
MAX_KEY_LENGTH: Final[int] = 128

#: The namespace every web/Mini App key starts with. No bot key starts with it.
WEB_KEY_PREFIX: Final[str] = "web"

#: The scope of a ``/balance`` purchase on a button that has no message (an inline message,
#: which this bot never sends). A constant so the fallback cannot mint a fresh key per press.
BALANCE_SCOPE: Final[str] = "balance"

#: What a client-supplied ``Idempotency-Key`` may contain. A UUID (36) fits with room to
#: spare; the bound is what keeps the whole web key inside :data:`MAX_KEY_LENGTH`. No ``:``,
#: so a client value can never forge another segment of the key.
_CLIENT_KEY: Final[re.Pattern[str]] = re.compile(r"[A-Za-z0-9_-]{8,40}")
#: A draft id: a UUID, with or without hyphens.
_DRAFT_ID: Final[re.Pattern[str]] = re.compile(r"[A-Za-z0-9-]{1,36}")
#: A rail name, as ``bayram.checkout_rails`` spells them.
_RAIL: Final[re.Pattern[str]] = re.compile(r"[a-z0-9_]{1,16}")


class InvalidIdempotencyKeyError(ValueError):
    """A web key part that is malformed, or a key that would not fit its column."""


def _product_tag(product: Product) -> str:
    return "topup" if product is Product.SINGLE else f"plan:{product.value}"


def idempotency_key(
    telegram_user_id: int, scope: str, *, product: Product, seq: int, rail: str | None = None
) -> str:
    """The bot's key: ``topup:{tg}:{scope}:{seq}`` / ``plan:starter:{tg}:{scope}:{seq}``.

    Moved verbatim from ``bayram.bot.handlers.checkout._idempotency_key``, which is now a
    thin wrapper that delegates here; that wrapper's docstring is the full account of which failure
    the key defends (a RETRY) and which it does not (a redelivery or a double tap, closed by
    the bot adapter's own guards).

    The product prefix keeps single and plan apart in one scope; ``seq`` makes a deliberate
    second purchase a different purchase; a named rail appends ``:{rail}`` (``DECISIONS.md
    D28``), and the generic buttons keep the unsuffixed key so every key minted before D28
    still collapses onto the same intent. **These strings are already on unique indexes in
    production and may never change shape.**
    """
    key = f"{_product_tag(product)}:{telegram_user_id}:{scope}:{seq}"
    return key if rail is None else f"{key}:{rail}"


def balance_scope(message_id: int | None) -> str:
    """The scope of a purchase made from ``/balance``: the message the button was drawn on."""
    return BALANCE_SCOPE if message_id is None else f"{BALANCE_SCOPE}:{message_id}"


def web_idempotency_key(
    telegram_user_id: int,
    draft_id: str,
    client_key: str,
    *,
    product: Product,
    rail: str | None = None,
) -> str:
    """The web/Mini App key: ``web:{tg}:{draft_id}:{Idempotency-Key}:{product}[:{rail}]``.

    The namespace the plan names (``web:{tg}:{draft_id}:{Idempotency-Key}``), followed by the
    same product tag and rail suffix the bot key carries. Those two are not decoration: a
    client that reuses one header value for the single and then the plan, or for Rahmat and
    then another rail, would otherwise collapse onto the FIRST intent and be handed the wrong
    payment page — the exact defect the D28 rail suffix closed on the bot.

    There is no counter. The client's header IS the "is this a new purchase" bit: the same
    header retried (a flaky network, a double submit) re-mints this string; a new purchase
    sends a new header.

    Raises :class:`InvalidIdempotencyKeyError` on a malformed part or an over-long key, so the
    API can answer 400 instead of truncating — a truncated key is a key two purchases share.
    """
    if not _CLIENT_KEY.fullmatch(client_key):
        raise InvalidIdempotencyKeyError("the Idempotency-Key must be 8-40 of [A-Za-z0-9_-]")
    if not _DRAFT_ID.fullmatch(draft_id):
        raise InvalidIdempotencyKeyError("the draft id is malformed")
    if rail is not None and not _RAIL.fullmatch(rail):
        raise InvalidIdempotencyKeyError("the rail name is malformed")
    key = f"{WEB_KEY_PREFIX}:{telegram_user_id}:{draft_id}:{client_key}:{_product_tag(product)}"
    if rail is not None:
        key = f"{key}:{rail}"
    if len(key) > MAX_KEY_LENGTH:
        raise InvalidIdempotencyKeyError("the idempotency key would not fit its column")
    return key
