"""Re-export shim: the order id now lives in ``bayram.app.ordering.ids``.

WEB_AND_MINI_APP_BUILD_PLAN §4.1 (R1 item 2) moved it into the channel-neutral application
layer so the web API, the bot and the worker's paid-render resume all mint one id from one
function. The names here are the SAME objects, never copies: two spellings of this UUID5
would be two order ids for one draft, and a settlement's resume and the customer's own press
would then both render (``DECISIONS.md D17``). See that module for the full argument.
"""

from __future__ import annotations

from bayram.app.ordering.ids import ORDER_NAMESPACE, order_fingerprint, order_id_for

__all__ = ["ORDER_NAMESPACE", "order_fingerprint", "order_id_for"]
