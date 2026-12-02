"""The composition root: where protocols meet concrete vendors.

Everything below this package depends on a ``Protocol``. Everything in it depends on the
implementations. That is the whole point — no handler, stage or adapter imports another
vendor, so ``BAYRAM_USE_FAKE_PROVIDERS=1`` can swap all six of them at once and the rest of
the application does not notice.

The re-exports below are resolved LAZILY (PEP 562 ``__getattr__``). Importing any
submodule runs this file first, and an eager ``from bayram.runtime.jobs import ...`` here
would load aiogram and ``bayram.bot`` into every process that names, say,
``bayram.runtime.render.targets.LibraryTarget`` — the web process included
(WEB_AND_MINI_APP_BUILD_PLAN §4.3 item 1). ``from bayram.runtime import AppContainer`` and
friends keep working unchanged.
"""

from __future__ import annotations

from importlib import import_module
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from bayram.runtime.container import AppContainer, build_container
    from bayram.runtime.jobs import build_kit_worker_settings, generate_and_deliver
    from bayram.runtime.providers import ProviderSet, build_provider_set
    from bayram.runtime.startup import verify_host
    from bayram.runtime.submitter import ArqOrderSubmitter, InProcessOrderSubmitter

_LAZY: dict[str, str] = {
    "AppContainer": "bayram.runtime.container",
    "build_container": "bayram.runtime.container",
    "ProviderSet": "bayram.runtime.providers",
    "build_provider_set": "bayram.runtime.providers",
    "ArqOrderSubmitter": "bayram.runtime.submitter",
    "InProcessOrderSubmitter": "bayram.runtime.submitter",
    "generate_and_deliver": "bayram.runtime.jobs",
    "build_kit_worker_settings": "bayram.runtime.jobs",
    "verify_host": "bayram.runtime.startup",
}

__all__ = [
    "AppContainer",
    "build_container",
    "ProviderSet",
    "build_provider_set",
    "ArqOrderSubmitter",
    "InProcessOrderSubmitter",
    "generate_and_deliver",
    "build_kit_worker_settings",
    "verify_host",
]


def __getattr__(name: str) -> Any:
    module = _LAZY.get(name)
    if module is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(import_module(module), name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(__all__))
