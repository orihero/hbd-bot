"""The CTA band's copy (NEW_YEAR_NAME_VIDEO_SPEC §2.6, §7.1)."""

from __future__ import annotations

import pytest

from bayram.cta.copy import (
    CALL,
    CTA_LOCALES,
    HANDLE,
    SITE,
    cta_locale_for_video,
    second_line,
)
from bayram.watermark import WATERMARK_HANDLE


def test_four_locales() -> None:
    assert set(CALL) == set(CTA_LOCALES) == {"uz_latn", "uz_cyrl", "ru", "en"}
    assert all(text.strip() == text and text for text in CALL.values())


def test_uz_latn_has_no_ascii_or_curly_apostrophe() -> None:
    for text in (CALL["uz_latn"], second_line()):
        assert not set(text) & {"'", "‘", "’"}


def test_handle_is_the_watermark_constant() -> None:
    assert HANDLE == WATERMARK_HANDLE
    assert SITE == "bayrambot.uz"
    assert second_line() == f"bayrambot.uz  ·  {WATERMARK_HANDLE}"


@pytest.mark.parametrize(
    ("lang", "locale"), [("ru", "ru"), ("uz", "uz_latn"), ("en", "uz_latn"), ("", "uz_latn")]
)
def test_cta_locale_for_video(lang: str, locale: str) -> None:
    assert cta_locale_for_video(lang) == locale
