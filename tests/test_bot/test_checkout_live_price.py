"""The bot's paywall and checkout price from the operator's LIVE settings (DECISIONS.md D34).

``BotDeps.commerce`` is the per-process reader of the admin panel's commerce settings. With it
wired, the Confirm paywall, ``/balance`` and the price press all quote the live price — and
the intent is opened at it — and a song switched off for sale draws no price button and says
``checkout.unavailable``. With it unset, every other bot suite is the proof that nothing moved.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import datetime

from aiogram import Bot
from aiogram.fsm.storage.memory import MemoryStorage

from bayram.bot.app import build_dispatcher
from bayram.bot.callbacks import NavAction, NavCB
from bayram.bot.deps import BotDeps
from bayram.bot.i18n import translate
from bayram.bot.pricing import GROUPING_SPACE
from bayram.commerce.settings import CommerceSettings, commerce_defaults
from bayram.config import Settings
from bayram.contracts import Language
from tests.test_bot.conftest import (
    FakePurchases,
    RecordingCheckout,
    RecordingSession,
    RecordingSubmitter,
    buttons,
)
from tests.test_bot.test_checkout import balance_screen, screen_texts, selling
from tests.test_bot.test_wizard_flow import complete_onboarding, press, send, walk_to_confirm

PAY = NavCB(action=NavAction.PAY).pack()
CONFIRM = NavCB(action=NavAction.CONFIRM).pack()
LIVE_PRICE = 2_000_000
LIVE_LABEL = f"20{GROUPING_SPACE}000"


class FakeReader:
    """A ``CommerceSettingsReader`` stand-in whose snapshot a test can change mid-flow."""

    def __init__(self, snapshot: CommerceSettings) -> None:
        self.snapshot = snapshot
        self.reads = 0

    async def current(self) -> CommerceSettings:
        self.reads += 1
        return self.snapshot


def live(
    settings: Settings,
    submitter: RecordingSubmitter,
    clock: Callable[[], datetime],
    purchases: FakePurchases,
    reader: FakeReader,
    checkout: RecordingCheckout,
) -> BotDeps:
    deps = selling(settings, submitter, clock, purchases, checkout=checkout)
    return replace(deps, commerce=reader)  # type: ignore[arg-type]


def snapshot(settings: Settings, **changes: object) -> CommerceSettings:
    return replace(commerce_defaults(settings), version=1, **changes)  # type: ignore[arg-type]


async def test_the_paywall_names_the_live_price_and_the_intent_is_opened_at_it(
    settings: Settings,
    bot: Bot,
    session: RecordingSession,
    storage: MemoryStorage,
    submitter: RecordingSubmitter,
    clock: Callable[[], datetime],
    purchases: FakePurchases,
) -> None:
    # Arrange
    reader = FakeReader(snapshot(settings, song_price_minor=LIVE_PRICE))
    checkout = RecordingCheckout()
    deps = live(settings, submitter, clock, purchases, reader, checkout)
    dispatcher = build_dispatcher(deps, storage=storage)
    assert settings.single_song_price_minor != LIVE_PRICE

    # Act
    await walk_to_confirm(dispatcher, bot)

    # Assert — the text and the button both say 20 000.
    expected = translate("checkout.paywall_single", Language.EN, single_amount=LIVE_LABEL)
    assert session.last_screen.text == expected
    labels = [text for text, data in buttons(session.last_screen.reply_markup) if data == PAY]
    assert labels and LIVE_LABEL in labels[0]

    # Act — the press charges the live price.
    await press(dispatcher, bot, PAY)

    # Assert
    assert [request.amount_minor for request in checkout.requests] == [LIVE_PRICE]
    assert reader.reads >= 2


async def test_a_song_off_for_sale_draws_no_price_button_and_says_why(
    settings: Settings,
    bot: Bot,
    session: RecordingSession,
    storage: MemoryStorage,
    submitter: RecordingSubmitter,
    clock: Callable[[], datetime],
    purchases: FakePurchases,
) -> None:
    # Arrange
    reader = FakeReader(snapshot(settings, song_sale_enabled=False))
    checkout = RecordingCheckout()
    dispatcher = build_dispatcher(
        live(settings, submitter, clock, purchases, reader, checkout), storage=storage
    )

    # Act
    await walk_to_confirm(dispatcher, bot)

    # Assert — no price button and no Record it: the account still cannot afford a render.
    offered = {data for _text, data in buttons(session.last_screen.reply_markup)}
    assert PAY not in offered
    assert CONFIRM not in offered
    text = session.last_screen.text
    assert isinstance(text, str)
    assert translate("checkout.unavailable", Language.EN) in text
    assert checkout.requests == []
    assert submitter.submitted == []


async def test_balance_draws_no_price_button_when_the_song_is_off_for_sale(
    settings: Settings,
    bot: Bot,
    session: RecordingSession,
    storage: MemoryStorage,
    submitter: RecordingSubmitter,
    clock: Callable[[], datetime],
    purchases: FakePurchases,
) -> None:
    # Arrange
    reader = FakeReader(snapshot(settings, song_sale_enabled=False))
    dispatcher = build_dispatcher(
        live(settings, submitter, clock, purchases, reader, RecordingCheckout()), storage=storage
    )
    await complete_onboarding(dispatcher, bot, language=Language.EN)
    session.clear()

    # Act
    await send(dispatcher, bot, "/balance")

    # Assert
    assert PAY not in {data for _text, data in buttons(session.last_screen.reply_markup)}
    assert translate("checkout.unavailable", Language.EN) in screen_texts(session)


async def test_balance_quotes_the_live_price(
    settings: Settings,
    bot: Bot,
    session: RecordingSession,
    storage: MemoryStorage,
    submitter: RecordingSubmitter,
    clock: Callable[[], datetime],
    purchases: FakePurchases,
) -> None:
    # Arrange
    reader = FakeReader(snapshot(settings, song_price_minor=LIVE_PRICE))
    checkout = RecordingCheckout()
    dispatcher = build_dispatcher(
        live(settings, submitter, clock, purchases, reader, checkout), storage=storage
    )

    # Act
    await balance_screen(dispatcher, bot, session)
    labels = [text for text, data in buttons(session.last_screen.reply_markup) if data == PAY]
    await press(dispatcher, bot, PAY)

    # Assert
    assert labels and LIVE_LABEL in labels[0]
    assert [request.amount_minor for request in checkout.requests] == [LIVE_PRICE]


async def test_a_price_button_pressed_after_the_sale_was_switched_off_charges_nothing(
    settings: Settings,
    bot: Bot,
    session: RecordingSession,
    storage: MemoryStorage,
    submitter: RecordingSubmitter,
    clock: Callable[[], datetime],
    purchases: FakePurchases,
) -> None:
    """A button drawn before the switch flipped is refused like a deployment that cannot sell."""
    # Arrange
    reader = FakeReader(snapshot(settings))
    checkout = RecordingCheckout()
    dispatcher = build_dispatcher(
        live(settings, submitter, clock, purchases, reader, checkout), storage=storage
    )
    await walk_to_confirm(dispatcher, bot)
    assert PAY in {data for _text, data in buttons(session.last_screen.reply_markup)}
    reader.snapshot = snapshot(settings, song_sale_enabled=False)
    session.clear()

    # Act
    await press(dispatcher, bot, PAY)

    # Assert
    assert checkout.requests == []
    assert purchases.grants == []
    assert translate("checkout.unavailable", Language.EN) in screen_texts(session)
