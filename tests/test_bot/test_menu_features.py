"""Hide-when-off for the seasonal menu buttons (NEW_YEAR_NAME_VIDEO_SPEC §2.13, §7.3).

"Hide it for now": a feature that is off is not drawn on the persistent menu. Two halves:

* every place the bot draws the menu passes ``features=`` (parsed from the source, so a new
  call site cannot silently draw a menu without — or with stale — seasonal buttons);
* ``BotDeps.menu_features`` says "on" only when the feature is wired, switched on and, for
  name videos, has at least one template offered on this host.
"""

from __future__ import annotations

import ast
import dataclasses
from pathlib import Path

import pytest

from bayram.bot.deps import BotDeps
from bayram.bot.i18n import translate
from bayram.bot.keyboards import MENU_LABELS, MenuFeatures
from bayram.cards.policy import NewYearCardPolicy
from bayram.cards.service import CardPorts
from bayram.contracts import Language
from bayram.namevideo.offer import Offer, OfferReader
from bayram.namevideo.policy import NameVideoPolicy
from bayram.namevideo.service import VideoPorts
from tests.test_bot.conftest import FIXED_MOMENT
from tests.test_cards.conftest import FakeBudget as CardBudget
from tests.test_cards.conftest import FakeModerator
from tests.test_cards.conftest import FakeQueue as CardQueue
from tests.test_cards.conftest import FakeRepo as CardRepo
from tests.test_namevideo.fake_root import write_root
from tests.test_namevideo.fakes import AllowAll, FakeBudget, FakeQueue, FakeRepo

_BOT_ROOT = Path(__file__).resolve().parents[2] / "src" / "bayram" / "bot"


def _calls(name: str) -> list[tuple[Path, ast.Call]]:
    found = []
    for path in sorted(_BOT_ROOT.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            called = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", None)
            if called == name:
                found.append((path, node))
    return found


def test_every_menu_screen_call_passes_features() -> None:
    calls = _calls("menu_screen")
    assert len(calls) >= 11, "the scan found too few call sites; it has stopped testing"
    missing = [
        f"{path.relative_to(_BOT_ROOT)}:{node.lineno}"
        for path, node in calls
        if not any(keyword.arg == "features" for keyword in node.keywords)
    ]
    assert missing == []


def test_the_menu_keyboard_is_built_only_by_the_menu_screen() -> None:
    sites = {str(path.relative_to(_BOT_ROOT)) for path, _ in _calls("main_menu_keyboard")}
    assert sites == {"screens.py"}


@pytest.mark.parametrize("language", list(Language))
def test_the_hidden_labels_are_still_routed(language: Language) -> None:
    """A stale pinned 🎬 or 🎄 must still reach the menu router, to be answered and redrawn."""
    assert translate("menu.namevideo", language) in MENU_LABELS
    assert translate("menu.newyear", language) in MENU_LABELS


def _with_videos(deps: BotDeps, root: Path, *, enabled: bool = True) -> BotDeps:
    reader = OfferReader(root, ttl_s=0.0)
    return dataclasses.replace(
        deps,
        namevideo_ports=VideoPorts(
            repo=FakeRepo(),
            budget=FakeBudget(),
            queue=FakeQueue(),
            moderator=AllowAll(),
            offer=reader.current,
            clock=lambda: FIXED_MOMENT,
        ),
        namevideo_policy=NameVideoPolicy(enabled=enabled),
        namevideo_offer=reader,
    )


def _with_cards(deps: BotDeps, *, enabled: bool = True) -> BotDeps:
    return dataclasses.replace(
        deps,
        newyear_ports=CardPorts(
            repo=CardRepo(),
            budget=CardBudget(),
            queue=CardQueue(),
            moderator=FakeModerator(),
            clock=lambda: FIXED_MOMENT,
        ),
        newyear_policy=NewYearCardPolicy(enabled=enabled),
    )


def test_nothing_wired_draws_no_seasonal_button(deps: BotDeps) -> None:
    assert deps.menu_features == MenuFeatures()


def test_cards_on_and_off(deps: BotDeps) -> None:
    assert _with_cards(deps).menu_features == MenuFeatures(newyear_cards=True)
    assert _with_cards(deps, enabled=False).menu_features == MenuFeatures()


def test_name_videos_need_the_switch_and_a_non_empty_offer(deps: BotDeps, tmp_path: Path) -> None:
    built = write_root(tmp_path / "built")
    assert _with_videos(deps, built).menu_features == MenuFeatures(name_videos=True)
    assert _with_videos(deps, built, enabled=False).menu_features == MenuFeatures()
    assert _with_videos(deps, tmp_path / "missing").menu_features == MenuFeatures()


def test_both_on(deps: BotDeps, tmp_path: Path) -> None:
    both = _with_cards(_with_videos(deps, write_root(tmp_path / "root")))
    assert both.menu_features == MenuFeatures(newyear_cards=True, name_videos=True)


def test_an_offer_that_raises_reads_as_off(deps: BotDeps, tmp_path: Path) -> None:
    def broken() -> Offer:
        raise RuntimeError("boom")

    on = _with_videos(deps, write_root(tmp_path / "root"))
    assert on.namevideo_ports is not None
    off = dataclasses.replace(
        on, namevideo_ports=dataclasses.replace(on.namevideo_ports, offer=broken)
    )
    assert off.menu_features == MenuFeatures()
