"""The welcome gift's bot half (``DECISIONS.md D34``): claimed at the first language choice.

The claim itself — who qualifies — is ``tests/test_db/test_welcome_credits.py``. Here only the
handler's side: it asks once, in the BOT channel, after the menu is drawn; it says so in the
language just chosen when credits were granted; and nothing it can answer — 0, ``Err``, an
exception — costs the customer their first menu.
"""

from __future__ import annotations

import dataclasses

import pytest
from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage

from bayram.bot.app import build_dispatcher
from bayram.bot.callbacks import LanguageCB, LanguageSlot
from bayram.bot.deps import BotDeps
from bayram.bot.i18n import translate
from bayram.contracts import Language, Result, SaleChannel, err, ok
from bayram.errors import StorageError
from tests.test_bot.conftest import USER_ID, RecordingSession
from tests.test_bot.test_onboarding import texts
from tests.test_bot.test_wizard_flow import press, send


class FakeClaimer:
    """Answers a scripted result and records every call."""

    def __init__(self, result: Result[int] | Exception) -> None:
        self.result = result
        self.calls: list[tuple[int, SaleChannel]] = []

    async def claim(self, telegram_user_id: int, *, channel: SaleChannel) -> Result[int]:
        self.calls.append((telegram_user_id, channel))
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def _wired(deps: BotDeps, storage: MemoryStorage, claimer: FakeClaimer | None) -> Dispatcher:
    return build_dispatcher(dataclasses.replace(deps, welcome_credits=claimer), storage=storage)


async def _choose(dispatcher: Dispatcher, bot: Bot, language: Language) -> None:
    await send(dispatcher, bot, "/start")
    await press(dispatcher, bot, LanguageCB(slot=LanguageSlot.UI, code=language).pack())


def _gift_texts(session: RecordingSession) -> list[str]:
    markers = {translate("onboarding.welcome_gift", lang, count=0)[:12] for lang in Language}
    return [text for text in texts(session) if any(text.startswith(m) for m in markers)]


@pytest.mark.parametrize("language", [Language.RU, Language.UZ_LATN, Language.EN])
async def test_a_granted_gift_is_announced_after_the_menu_in_the_chosen_language(
    deps: BotDeps,
    storage: MemoryStorage,
    bot: Bot,
    session: RecordingSession,
    language: Language,
) -> None:
    claimer = FakeClaimer(ok(2))
    dispatcher = _wired(deps, storage, claimer)

    await _choose(dispatcher, bot, language)

    assert claimer.calls == [(USER_ID, SaleChannel.BOT)]
    shown = texts(session)
    gift = translate("onboarding.welcome_gift", language, count=2)
    assert gift in shown
    assert "<b>2</b>" in gift
    menu = next(i for i, text in enumerate(shown) if translate("menu.prompt", language) in text)
    assert shown.index(gift) > menu, "the menu is drawn first; the gift never delays it"


@pytest.mark.parametrize(
    "result",
    [ok(0), err(StorageError("down", is_retryable=True)), RuntimeError("boom")],
    ids=["nothing-granted", "err", "raised"],
)
async def test_no_gift_says_nothing_and_the_menu_still_shows(
    deps: BotDeps,
    storage: MemoryStorage,
    bot: Bot,
    session: RecordingSession,
    result: Result[int] | Exception,
) -> None:
    claimer = FakeClaimer(result)
    dispatcher = _wired(deps, storage, claimer)

    await _choose(dispatcher, bot, Language.EN)

    assert len(claimer.calls) == 1
    assert _gift_texts(session) == []
    assert any(translate("menu.prompt", Language.EN) in text for text in texts(session))


async def test_without_a_claimer_onboarding_is_exactly_as_before(
    deps: BotDeps,
    storage: MemoryStorage,
    bot: Bot,
    session: RecordingSession,
) -> None:
    assert deps.welcome_credits is None
    dispatcher = _wired(deps, storage, None)

    await _choose(dispatcher, bot, Language.EN)

    assert _gift_texts(session) == []
    assert translate("menu.prompt", Language.EN) in session.last_screen.text
