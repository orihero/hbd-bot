"""The chat menu button that opens the Mini App (WEB_AND_MINI_APP_BUILD_PLAN §11, M2).

Two halves, and the first is the one the live bot depends on: with ``BAYRAM_MINIAPP_URL`` empty
(the default) NOT ONE ``setChatMenuButton`` leaves the process — not at start, not on a
language tap. With it set, the default button is published at start in the default language
and each chat is re-labelled in the language its customer picks.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Final

import pytest
from aiogram import Bot, Dispatcher
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import MenuButtonDefault, MenuButtonWebApp
from pydantic import ValidationError

from bayram.bot.app import build_dispatcher
from bayram.bot.callbacks import LanguageCB, LanguageSlot
from bayram.bot.deps import BotDeps
from bayram.bot.i18n import SUPPORTED_LANGUAGES, translate
from bayram.bot.locales import CATALOGUES
from bayram.bot.miniapp_menu import (
    MENU_BUTTON_KEY,
    publish_menu_button,
    relabel_menu_button_for_chat,
)
from bayram.config import Settings
from bayram.contracts import Language
from tests.test_bot.conftest import CHAT_ID, RecordingSession
from tests.test_bot.test_wizard_flow import complete_onboarding, press, send

URL: Final[str] = "https://app.bayrambot.uz/"
MENU_CALL: Final[str] = "SetChatMenuButton"


@pytest.fixture
def on_settings(settings: Settings) -> Settings:
    return settings.model_copy(update={"miniapp_url": URL})


@pytest.fixture
def on_dispatcher(deps: BotDeps, on_settings: Settings) -> Dispatcher:
    return build_dispatcher(replace(deps, settings=on_settings))


# ---------------------------------------------------------------------------
# The setting
# ---------------------------------------------------------------------------
def test_the_setting_defaults_off(settings: Settings) -> None:
    assert settings.miniapp_url == ""


@pytest.mark.parametrize("bad", ["http://app.bayrambot.uz/", "app.bayrambot.uz", "https://"])
def test_a_url_telegram_would_refuse_is_refused_at_build_time(
    settings: Settings, settings_env: dict[str, str], bad: str
) -> None:
    with pytest.raises(ValidationError):
        _built_with(settings_env, miniapp_url=bad)


def test_a_https_url_is_kept_and_blank_space_is_off(
    settings: Settings, settings_env: dict[str, str]
) -> None:
    assert _built_with(settings_env, miniapp_url=f"  {URL} ").miniapp_url == URL
    assert _built_with(settings_env, miniapp_url="   ").miniapp_url == ""


def _built_with(env: dict[str, str], *, miniapp_url: str) -> Settings:
    """Build like the shared fixture does (no ``.env``), with ``miniapp_url`` validated."""
    return Settings(
        _env_file=None,
        telegram_bot_token=env["BAYRAM_TELEGRAM_BOT_TOKEN"],
        database_url=env["BAYRAM_DATABASE_URL"],
        elevenlabs_api_key=env["BAYRAM_ELEVENLABS_API_KEY"],
        llm_api_key=env["BAYRAM_LLM_API_KEY"],
        miniapp_url=miniapp_url,
    )


def test_the_label_is_in_every_catalogue_and_uzbek_latin_says_ilova() -> None:
    assert translate(MENU_BUTTON_KEY, Language.UZ_LATN) == "Qoʻshiq yaratish"
    for language in SUPPORTED_LANGUAGES:
        assert CATALOGUES[language][MENU_BUTTON_KEY].strip(), language
    labels = {translate(MENU_BUTTON_KEY, language) for language in SUPPORTED_LANGUAGES}
    assert len(labels) == len(SUPPORTED_LANGUAGES), "a locale is still showing another's label"


# ---------------------------------------------------------------------------
# OFF — the live bot today
# ---------------------------------------------------------------------------
async def test_off_publishes_nothing_at_start(bot: Bot, session: RecordingSession) -> None:
    assert await publish_menu_button(bot, url="", language=Language.UZ_LATN) is False
    assert session.calls == []


async def test_off_a_language_choice_makes_no_menu_button_call(
    dispatcher: Dispatcher, bot: Bot, session: RecordingSession
) -> None:
    # Onboarding's language question, then Settings' language picker.
    await complete_onboarding(dispatcher, bot, language=Language.RU)
    await press(dispatcher, bot, LanguageCB(slot=LanguageSlot.SETTINGS, code=Language.EN).pack())

    assert MENU_CALL not in session.call_names


# ---------------------------------------------------------------------------
# ON
# ---------------------------------------------------------------------------
async def test_on_the_default_button_opens_the_mini_app_in_the_default_language(
    bot: Bot, session: RecordingSession
) -> None:
    session.responses[MENU_CALL] = True

    assert await publish_menu_button(bot, url=URL, language=Language.UZ_LATN) is True

    call = session.last_named(MENU_CALL)
    assert call.chat_id is None, "the start-up button is the default one, for every chat"
    assert isinstance(call.menu_button, MenuButtonWebApp)
    assert call.menu_button.text == "Qoʻshiq yaratish"
    assert call.menu_button.web_app.url == URL


async def test_on_a_rejected_button_does_not_stop_the_bot(
    bot: Bot, session: RecordingSession
) -> None:
    session.failures[MENU_CALL] = TelegramBadRequest(
        method=None,  # type: ignore[arg-type]
        message="WEB_APP_URL_INVALID",
    )

    assert await publish_menu_button(bot, url=URL, language=Language.UZ_LATN) is False
    assert (
        await relabel_menu_button_for_chat(bot, chat_id=CHAT_ID, url=URL, language=Language.RU)
        is False
    )
    assert len(session.named(MENU_CALL)) == 2


@pytest.mark.parametrize("language", [Language.RU, Language.UZ_CYRL, Language.EN])
async def test_on_onboarding_relabels_this_chat_in_the_chosen_language(
    on_dispatcher: Dispatcher, bot: Bot, session: RecordingSession, language: Language
) -> None:
    session.responses[MENU_CALL] = True

    await complete_onboarding(on_dispatcher, bot, language=language)

    call = session.last_named(MENU_CALL)
    assert call.chat_id == CHAT_ID
    assert call.menu_button.text == translate(MENU_BUTTON_KEY, language)
    assert call.menu_button.web_app.url == URL
    # The menu screen still arrived — the relabel comes after it, never instead of it.
    assert translate("menu.prompt", language) in session.last_screen.text


async def test_on_settings_relabels_this_chat_when_the_language_changes(
    on_dispatcher: Dispatcher, bot: Bot, session: RecordingSession
) -> None:
    session.responses[MENU_CALL] = True
    await complete_onboarding(on_dispatcher, bot, language=Language.EN)
    session.clear()

    await press(on_dispatcher, bot, LanguageCB(slot=LanguageSlot.SETTINGS, code=Language.RU).pack())

    call = session.last_named(MENU_CALL)
    assert call.chat_id == CHAT_ID
    assert call.menu_button.text == "Создать песню"


async def test_on_the_default_language_points_the_chat_back_at_the_default_button(
    on_dispatcher: Dispatcher, bot: Bot, session: RecordingSession, on_settings: Settings
) -> None:
    """No same-label override: the chat inherits the bot-wide button, and an earlier override
    (here from choosing Russian first) is cleared, so a rollback or URL change has fewer
    per-chat buttons to outlive it (webapi runbook §7.6)."""
    session.responses[MENU_CALL] = True
    default = on_settings.default_ui_language
    await complete_onboarding(on_dispatcher, bot, language=Language.RU)
    assert isinstance(session.last_named(MENU_CALL).menu_button, MenuButtonWebApp)
    session.clear()

    await press(on_dispatcher, bot, LanguageCB(slot=LanguageSlot.SETTINGS, code=default).pack())

    call = session.last_named(MENU_CALL)
    assert call.chat_id == CHAT_ID
    assert isinstance(call.menu_button, MenuButtonDefault)


async def test_on_onboarding_in_the_default_language_writes_no_override(
    on_dispatcher: Dispatcher, bot: Bot, session: RecordingSession, on_settings: Settings
) -> None:
    session.responses[MENU_CALL] = True

    await complete_onboarding(on_dispatcher, bot, language=on_settings.default_ui_language)

    assert isinstance(session.last_named(MENU_CALL).menu_button, MenuButtonDefault)


async def test_on_a_refused_relabel_still_leaves_the_menu_on_screen(
    on_dispatcher: Dispatcher, bot: Bot, session: RecordingSession
) -> None:
    session.failures[MENU_CALL] = TelegramBadRequest(
        method=None,  # type: ignore[arg-type]
        message="chat not found",
    )

    await complete_onboarding(on_dispatcher, bot, language=Language.RU)

    assert session.named(MENU_CALL)
    assert translate("menu.prompt", Language.RU) in session.last_screen.text


async def test_on_start_itself_makes_no_menu_button_call(
    on_dispatcher: Dispatcher, bot: Bot, session: RecordingSession
) -> None:
    """``/start`` is untouched: the button is set at boot and on a language tap only."""
    await send(on_dispatcher, bot, "/start")

    assert MENU_CALL not in session.call_names
