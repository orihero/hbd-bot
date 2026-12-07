"""``bayram.http.range``: the byte-range parser both HTTP processes share, and the ETag.

The parser's behaviour is pinned by ``tests/test_admin/test_asset_stream.py``, which still
imports it from the admin module; these tests pin the move and the ETag helpers
(WEB_AND_MINI_APP_BUILD_PLAN §4.3 item 4).
"""

from __future__ import annotations

import pytest

from bayram.admin.services import assets as admin_assets
from bayram.http import range as http_range
from bayram.http.range import RangeOutcome, etag_for, etag_matches, parse_range

_DIGEST = "ab" * 32


def test_the_admin_module_re_exports_the_same_parser() -> None:
    # Assert
    assert admin_assets.parse_range is http_range.parse_range
    assert admin_assets.ByteRange is http_range.ByteRange
    assert admin_assets.RangeOutcome is http_range.RangeOutcome


def test_a_range_resolves_against_the_real_length() -> None:
    # Act
    wanted = parse_range("bytes=10-", total=50)

    # Assert
    assert (wanted.outcome, wanted.start, wanted.last, wanted.length) == (
        RangeOutcome.SATISFIABLE,
        10,
        49,
        40,
    )
    assert wanted.content_range(total=50) == "bytes 10-49/50"


def test_the_etag_is_the_quoted_sha256() -> None:
    # Act / Assert
    assert etag_for(_DIGEST) == f'"{_DIGEST}"'
    assert etag_for(_DIGEST.upper()) == f'"{_DIGEST}"'


@pytest.mark.parametrize("bad", ["", "abc", "zz" * 32, '"' + "ab" * 31 + '"', "ab" * 33])
def test_anything_but_a_digest_is_refused_as_an_etag(bad: str) -> None:
    # Act / Assert
    with pytest.raises(ValueError):
        etag_for(bad)


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        (None, False),
        (f'"{_DIGEST}"', True),
        (f'W/"{_DIGEST}"', True),
        (f'"other", "{_DIGEST}"', True),
        ("*", True),
        ('"other"', False),
        (_DIGEST, False),
    ],
)
def test_if_none_match_is_a_weak_comparison_over_a_list(header: str | None, expected: bool) -> None:
    # Act / Assert
    assert etag_matches(header, etag_for(_DIGEST)) is expected
