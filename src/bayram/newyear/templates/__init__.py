"""The template registry. One module per template; ids are stable, versions bump on any change
to a static segment or to :data:`bayram.newyear.video.ENCODE_ARGS`."""

from __future__ import annotations

from typing import Final

from bayram.newyear.templates.yarim_tun import TEMPLATE as YARIM_TUN
from bayram.newyear.templates.yarim_tun import YarimTun

__all__ = ["TEMPLATES"]

TEMPLATES: Final[dict[str, YarimTun]] = {YARIM_TUN.id: YARIM_TUN}
