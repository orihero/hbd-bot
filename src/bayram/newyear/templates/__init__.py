"""The template registry. One module per template; ids are stable, versions bump on any change
to a static segment, a voice line, or :data:`bayram.newyear.video.ENCODE_ARGS`."""

from __future__ import annotations

from pathlib import Path
from typing import Final, Protocol

from PIL import Image

from bayram.newyear.templates.bughujon import TEMPLATE as BUGHUJON
from bayram.newyear.templates.chaqqon import TEMPLATE as CHAQQON
from bayram.newyear.templates.mahalla import TEMPLATE as MAHALLA
from bayram.newyear.templates.qorbobo import TEMPLATE as QORBOBO
from bayram.newyear.templates.qorqiz import TEMPLATE as QORQIZ
from bayram.newyear.templates.yarim_tun import TEMPLATE as YARIM_TUN

__all__ = ["TEMPLATES", "Template"]


class Template(Protocol):
    id: str
    version: str
    languages: tuple[str, ...]
    #: Whether the template can place the recipient's photo (``render_order(photo=...)``).
    takes_photo: bool

    def layout(self, name: str) -> object | None: ...

    def build(self, plates: Path, master: Path, lang: str, cache: Path) -> list[Path]: ...

    def render_order(
        self,
        name: str,
        layout: object,
        plates: Path,
        master: Path,
        work: Path,
        lang: str,
        *,
        seed: int,
        cache: Path,
        photo: Image.Image | None = None,
    ) -> tuple[list[Path], Path]: ...


TEMPLATES: Final[dict[str, Template]] = {
    YARIM_TUN.id: YARIM_TUN,  # type: ignore[dict-item]
    QORBOBO.id: QORBOBO,  # type: ignore[dict-item]
    QORQIZ.id: QORQIZ,  # type: ignore[dict-item]
    CHAQQON.id: CHAQQON,  # type: ignore[dict-item]
    BUGHUJON.id: BUGHUJON,  # type: ignore[dict-item]
    MAHALLA.id: MAHALLA,  # type: ignore[dict-item]
}
