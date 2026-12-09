"""Owner-editable commerce settings: prices, sale switches and the welcome gift (D34).

The values live in Postgres (``commerce_settings_versions``, one immutable row per save) and
fall back, key by key, to each process's own env. :mod:`bayram.commerce.settings` is the leaf
every process imports; :mod:`bayram.commerce.reader` is the per-process TTL cache;
:mod:`bayram.commerce.published` is the bot's advisory note of its env defaults for the panel.

Nothing is re-exported here on purpose: ``reader`` imports the database layer, and a caller
that only needs the value types must not pull SQLAlchemy in by importing the package.
"""

from __future__ import annotations
