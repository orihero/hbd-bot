"""``bayram.bot.profile`` — the profile copy refuses to exist when Telegram would refuse it.

The checks run at import, so the presets themselves being importable is the main test; the
cases below pin that each check actually fires, because a check that never raises would let
an over-long string reach a live ``setMyDescription`` halfway through a write.
"""

from __future__ import annotations

import pytest

from bayram.bot.profile import (
    MAX_DESCRIPTION,
    MAX_NAME,
    MAX_SHORT_DESCRIPTION,
    PRESETS,
    BotProfile,
)


@pytest.mark.parametrize(
    "field,limit",
    [
        ("name", MAX_NAME),
        ("short_description", MAX_SHORT_DESCRIPTION),
        ("description", MAX_DESCRIPTION),
    ],
)
def test_each_field_at_its_cap_is_accepted_and_one_over_is_refused(field: str, limit: int) -> None:
    def build(value: str) -> BotProfile:
        texts = {"name": "Bayram", "short_description": "", "description": "", field: value}
        return BotProfile(
            name=texts["name"],
            short_description=texts["short_description"],
            description=texts["description"],
        )

    build("x" * limit)
    with pytest.raises(ValueError, match=f"{field} is {limit + 1} characters"):
        build("x" * (limit + 1))


def test_an_empty_name_is_refused() -> None:
    with pytest.raises(ValueError, match="needs a name"):
        BotProfile(name="  ", short_description="", description="")


@pytest.mark.parametrize("lookalike", ["'", "‘", "’", "`"])
def test_uzbek_latin_refuses_an_apostrophe_lookalike(lookalike: str) -> None:
    with pytest.raises(ValueError, match="U\\+02BB"):
        BotProfile(
            name=f"qo{lookalike}shiq", short_description="", description="", uzbek_latin=True
        )


def test_the_okina_itself_and_non_uzbek_apostrophes_are_accepted() -> None:
    BotProfile(name="qoʻshiq", short_description="", description="", uzbek_latin=True)
    BotProfile(name="Bayram's song", short_description="", description="")


@pytest.mark.parametrize("preset", sorted(PRESETS))
def test_every_preset_writes_the_default_slot_first_and_has_no_uz_cyrl(preset: str) -> None:
    codes = [code for code, _ in PRESETS[preset].locales]
    assert codes[0] == ""
    assert set(codes) == {"", "uz", "ru", "en"}
