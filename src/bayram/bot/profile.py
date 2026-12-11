"""The bot's public profile — name and both descriptions, per Telegram locale.

Applied by ``python -m bayram.tools.identity profile``, never at start: unlike the command
menu (:func:`bayram.bot.app.publish_commands`), ``setMyName`` is rate-limited hard enough that
a restart loop could lock the profile for hours, and a profile edit is an operator's act that
belongs in a terminal and a diff, not in every deploy.

**Keywords live in the DEFAULT slot** (SEO_AND_LLM_SEO_RESEARCH §8.2). The default — empty
``language_code`` — is what every client without a dedicated translation shows, and the short
description doubles as the ``og:description`` of ``t.me/bayram_uzbot``: the bot's only
crawlable snippet (§2.10). So the default and ``uz`` carry the search words people type
("tabrik qoʻshiqlari", "ismli qoʻshiq", the occasions) and NOT the poetic
``uz_latn.bot_name`` from ``brand/bot-decoration.json``, which drops them. The empty-chat
description is conversion copy, not known to be searched, so it stays the decoration pack's.

**Uzbek Cyrillic has no slot.** Telegram takes two-letter ISO 639-1 codes only; ``uz-cyrl``
is a 400. Uzbek Latin fills both the default and ``uz``, as :data:`~bayram.bot.app.COMMAND_LOCALES`
does for the menu.

Every limit is checked when this module is imported, so copy over Telegram's cap is an import
error in CI rather than a 400 halfway through a live write. Lengths are ``len()``: every
character here is in the BMP, where Python's count and Telegram's UTF-16 count agree.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

__all__ = [
    "MAX_NAME",
    "MAX_SHORT_DESCRIPTION",
    "MAX_DESCRIPTION",
    "BotProfile",
    "ProfilePreset",
    "PRESETS",
    "BAYRAM",
    "MOVED",
]

#: Telegram's own caps (Bot API ``setMyName`` / ``setMyShortDescription`` / ``setMyDescription``).
MAX_NAME: Final[int] = 64
MAX_SHORT_DESCRIPTION: Final[int] = 120
MAX_DESCRIPTION: Final[int] = 512

#: Look-alikes of U+02BB that the brand rule forbids in Uzbek Latin (``oʻ``, ``gʻ``): the ASCII
#: apostrophe and the two typographic quotes a keyboard or an editor substitutes for it.
_NOT_OKINA: Final[frozenset[str]] = frozenset({"'", "‘", "’", "`"})


@dataclass(frozen=True, slots=True)
class BotProfile:
    """The three localisable profile strings for one ``language_code``."""

    name: str
    short_description: str
    description: str
    #: Uzbek Latin copy is also checked for apostrophe look-alikes in place of U+02BB.
    uzbek_latin: bool = False

    def __post_init__(self) -> None:
        # ValueError rather than assert: ``python -O`` strips asserts, and this check is the
        # only thing standing between a too-long string and a half-written live profile.
        if not self.name.strip():
            raise ValueError("a bot profile needs a name; Telegram has no empty-name state")
        for field, limit in (
            ("name", MAX_NAME),
            ("short_description", MAX_SHORT_DESCRIPTION),
            ("description", MAX_DESCRIPTION),
        ):
            value: str = getattr(self, field)
            if len(value) > limit:
                raise ValueError(f"{field} is {len(value)} characters; Telegram's cap is {limit}")
            if self.uzbek_latin and _NOT_OKINA & set(value):
                raise ValueError(f"{field} uses an apostrophe look-alike; Uzbek Latin takes U+02BB")


@dataclass(frozen=True, slots=True)
class ProfilePreset:
    """A whole profile for one bot: which account it is for, and the copy per locale.

    ``username`` is the account the copy describes. The CLI refuses to write a preset to any
    other bot, because the checkout's ``.env`` has pointed at the wrong bot before
    (host inventory, row 51) and ``set`` reported success.
    """

    username: str
    #: ``(language_code, profile)`` in write order; ``""`` is the default slot and goes first.
    locales: tuple[tuple[str, BotProfile], ...]


# -- @bayram_uzbot ----------------------------------------------------------------------------

_UZ: Final[BotProfile] = BotProfile(
    name="Bayram — tabrik qoʻshiqlari, ismli qoʻshiq",
    short_description=(
        "Yaqiningiz ismi kuylangan shaxsiy qoʻshiq: tugʻilgan kun, toʻy, yubiley, 8 Mart. "
        "Matn bepul. bayrambot.uz"
    ),
    description=(
        "Ichingizda yuz marta aytgansiz. Ovoz chiqarib — bir marta ham yoʻq.\n\n"
        "Aytolmaganingizni qoʻshiq aytsin. Toʻqson soniya, bitta odam, naqoratda uning ismi — "
        "pasportda yozilganidek emas, onasi chaqirgandek. Ismi yana buziladi, deb kutib turadi. "
        "Buzilmaydi. Pop, bobo uchun esa shashmaqom.\n\n"
        "Hech kim tilga olmaydigan ogʻir oy. Bir umr aytilmagan rahmat. Tugʻilgan kun. "
        "Sababsiz — bu ham sabab.\n\n"
        "Yozib olishdan oldin har bir soʻzni oʻzingiz oʻqiysiz. Pul soʻzlarga emas, yozib "
        "olishga toʻlanadi.\n\n"
        "Kimning ismi?"
    ),
    uzbek_latin=True,
)

_RU: Final[BotProfile] = BotProfile(
    name="Bayram — песня-поздравление с именем",
    short_description=(
        "Песня с именем близкого: день рождения, свадьба, юбилей, 8 Марта. "
        "Текст бесплатно, платите за запись. bayrambot.uz"
    ),
    description=(
        "Вы говорили это про себя сто раз. Вслух — ни разу.\n\n"
        "Пусть скажет песня. Полторы минуты, один человек, одно имя в припеве — так, как зовёт "
        "мама, а не как пишут в паспорте. Он уже готов к тому, что имя переврут. Не в этот раз. "
        "Поп — или шашмаком, если это дедушкин юбилей.\n\n"
        "Тяжёлый месяц, о котором дома не говорят. День рождения, конечно. Без повода — это "
        "тоже повод. Такую песню включают за столом, при всех.\n\n"
        "Вы читаете каждое слово, прежде чем что-то запишут. Платите за запись, а не за "
        "слова.\n\n"
        "Чьё имя спеть?"
    ),
)

_EN: Final[BotProfile] = BotProfile(
    name="Bayram — personalised song with a name",
    short_description=(
        "A song with their name in it — birthday, wedding, anniversary. "
        "Lyrics free, pay only for the recording. bayrambot.uz"
    ),
    description=(
        "You have said it in your head a hundred times, never once out loud.\n\n"
        "Let the song take the risk. Ninety seconds, one person, their name in the chorus — "
        "said the way their mother says it, not the passport spelling. They brace for it to "
        "come out wrong. It doesn't. Pop, or shashmaqom for a grandfather.\n\n"
        "A hard month nobody mentions. A birthday, obviously. No reason, which is a reason.\n\n"
        "You read every word before anything is recorded. You pay for the recording, not the "
        "words.\n\n"
        "Whose name is it?"
    ),
)

BAYRAM: Final[ProfilePreset] = ProfilePreset(
    username="bayram_uzbot",
    locales=(("", _UZ), ("uz", _UZ), ("ru", _RU), ("en", _EN)),
)


# -- @hbduzbot, the pre-rename bot (SEO_AND_LLM_SEO_RESEARCH §8.5) -----------------------------
# Unserved since the 2026-09-11 cutover, yet still public as "hbd studio · tabrik qoʻshiqlari"
# with "Hozir bepul" in its description: a keyword-rich bot that answers nobody and advertises
# a free offer. The signpost drops both the keywords and the claim, and points at the live bot.

_MOVED_NAME: Final[str] = "Endi → @bayram_uzbot"

_MOVED_UZ: Final[BotProfile] = BotProfile(
    name=_MOVED_NAME,
    short_description="Bu bot endi ishlamaydi. Yangi manzil: @bayram_uzbot → t.me/bayram_uzbot",
    description=(
        "Bu bot endi ishlamaydi va xabarlarga javob bermaydi.\n\n"
        "Ismli tabrik qoʻshiqlari endi shu yerda: @bayram_uzbot → t.me/bayram_uzbot\n\n"
        "Sayt: bayrambot.uz"
    ),
    uzbek_latin=True,
)

_MOVED_RU: Final[BotProfile] = BotProfile(
    name=_MOVED_NAME,
    short_description="Этот бот больше не работает. Новый адрес: @bayram_uzbot → t.me/bayram_uzbot",
    description=(
        "Этот бот больше не работает и не отвечает на сообщения.\n\n"
        "Песни-поздравления с именем теперь здесь: @bayram_uzbot → t.me/bayram_uzbot\n\n"
        "Сайт: bayrambot.uz"
    ),
)

_MOVED_EN: Final[BotProfile] = BotProfile(
    name=_MOVED_NAME,
    short_description="This bot has moved. Find us at @bayram_uzbot → t.me/bayram_uzbot",
    description=(
        "This bot no longer runs and does not answer messages.\n\n"
        "Personalised songs with a name are now here: @bayram_uzbot → t.me/bayram_uzbot\n\n"
        "Website: bayrambot.uz"
    ),
)

MOVED: Final[ProfilePreset] = ProfilePreset(
    username="hbduzbot",
    locales=(("", _MOVED_UZ), ("uz", _MOVED_UZ), ("ru", _MOVED_RU), ("en", _MOVED_EN)),
)

#: The presets the CLI offers, by the name an operator types.
PRESETS: Final[dict[str, ProfilePreset]] = {"bayram": BAYRAM, "moved": MOVED}
