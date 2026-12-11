"""Rule 6: the whole-token denylist (NEW_YEAR_CARDS_SPEC §2.5, §7.1)."""

from __future__ import annotations

from pathlib import Path

import pytest

from bayram.cards import text as text_module
from bayram.cards.text import CardName, CardTextModerator, DenylistModerator, clean_name
from tests.test_names.golden_data import GOLDEN_NAMES

_FIXTURE = Path(__file__).parent / "fixtures" / "names.txt"


def _fixture_names() -> list[str]:
    lines = _FIXTURE.read_text(encoding="utf-8").splitlines()
    return [line.strip() for line in lines if line.strip() and not line.startswith("#")]


async def test_a_denylisted_word_is_refused() -> None:
    moderator = DenylistModerator(["badword", "плохо"])
    assert not await moderator.allows("badword")
    assert not await moderator.allows("Aziz BADWORD")
    assert not await moderator.allows("Aziz-badword")
    assert not await moderator.allows("плохо")


async def test_a_denylisted_word_is_refused_in_the_other_script() -> None:
    moderator = DenylistModerator(["sikay", "сука"])
    assert not await moderator.allows("сикай")  # Latin entry, typed in Cyrillic
    assert not await moderator.allows("Suka")  # Cyrillic entry, typed in Latin


async def test_marks_do_not_hide_a_word() -> None:
    moderator = DenylistModerator(["qotoq"])
    assert not await moderator.allows("Qoʻtoq")
    assert not await moderator.allows("Қўтоқ")


@pytest.mark.parametrize("typed", ["b-a-d-w-o-r-d", "b.a.d.w.o.r.d", "bad-word", "b a d w"])
async def test_separators_do_not_hide_a_word(typed: str) -> None:
    moderator = DenylistModerator(["badword", "badw"])
    assert not await moderator.allows(typed)


async def test_separators_do_not_hide_a_word_in_the_other_script() -> None:
    moderator = DenylistModerator(["сука"])
    assert not await moderator.allows("s-u-k-a")
    assert not await moderator.allows("с.у.к.а")


async def test_matching_is_by_whole_token_not_substring() -> None:
    moderator = DenylistModerator(["sik", "ass"])
    assert await moderator.allows("Sikandar")
    assert await moderator.allows("Hassan")
    assert await moderator.allows("Assol")
    assert not await moderator.allows("Sik")


def test_a_multi_word_entry_is_ignored_rather_than_denying_each_word() -> None:
    moderator = DenylistModerator(["ona sini"])
    assert moderator._denied == frozenset()


def test_the_moderator_satisfies_the_protocol() -> None:
    assert isinstance(DenylistModerator([]), CardTextModerator)


def test_the_fixture_has_at_least_200_names() -> None:
    assert len(_fixture_names()) >= 200


async def test_the_shipped_list_refuses_no_common_name() -> None:
    moderator = DenylistModerator()
    names = _fixture_names() + [golden.display for golden in GOLDEN_NAMES]
    refused = [name for name in names if not await moderator.allows(name)]
    assert refused == []


async def test_the_shipped_list_refuses_a_seed_word() -> None:
    moderator = DenylistModerator()
    assert not await moderator.allows("Jalab")
    assert not await moderator.allows("хуй")


def test_every_fixture_name_passes_rules_1_to_5() -> None:
    """Otherwise the fixture is not testing names a customer could actually submit."""
    for name in _fixture_names():
        assert isinstance(clean_name(name, field="recipient"), CardName), name


async def test_the_file_is_read_once_at_construction(monkeypatch: pytest.MonkeyPatch) -> None:
    reads: list[int] = []
    real = text_module._read_denylist

    def counting() -> tuple[str, ...]:
        reads.append(1)
        return real()

    monkeypatch.setattr(text_module, "_read_denylist", counting)
    moderator = DenylistModerator()
    for _ in range(5):
        await moderator.allows("Dilnoza")
    assert reads == [1]
