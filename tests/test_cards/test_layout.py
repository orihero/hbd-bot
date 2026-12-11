"""Recipes: geometry, determinism, faces, and the child's one-line failure report
(NEW_YEAR_CARDS_SPEC §2.4, §7.1).

No ffmpeg here: ``layout`` draws the poster frame only. The encode path is
``test_render_encode.py`` (integration, run by hand).
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from bayram.cards import engine, fonts, render
from bayram.cards.catalogue import CATALOGUE, EXCLUDED_STYLE_IDS, STYLE_IDS, CardStyle
from bayram.cards.recipes import RECIPES, TextBox
from bayram.cards.render import CANVAS, build_recipe, layout
from bayram.cards.render_spec import CardSpec, encode_spec, parse_failure_line

# The widest names the rules allow (§2.5: 24 code points, at most 4 words), in both scripts.
LONGEST_LATIN = "Wwwwwwwwwww Mmmmmmmmmmmm"
LONGEST_CYRILLIC = "ЖЖЖЖЖЖЖЖЖЖЖ ШШШШШШШШШШШШ"
LONGEST_SENDER_LATIN = "Mmmmmmmmmmm Wwwwwwwwwwww"
LONGEST_SENDER_CYRILLIC = "Щщщщщщщщщщщ Шшшшшшшшшшш"

W, H = CANVAS
MARGIN_X, MARGIN_Y = W * 0.06, H * 0.06


def _spec(style_id: str, **overrides: Any) -> CardSpec:
    fields: dict[str, Any] = {
        "style_id": style_id,
        "locale": "uz_latn",
        "recipient": "Gʻayrat aka",
        "sender": None,
        "gif": False,
        "ffmpeg_binary": "ffmpeg",
    }
    fields.update(overrides)
    return CardSpec(**fields)


def _outside(box: TextBox) -> bool:
    return box.x0 < MARGIN_X or box.y0 < MARGIN_Y or box.x1 > W - MARGIN_X or box.y1 > H - MARGIN_Y


def test_recipes_are_exactly_the_catalogue() -> None:
    assert set(RECIPES) == set(STYLE_IDS)
    assert len(RECIPES) == 26
    assert not set(RECIPES) & EXCLUDED_STYLE_IDS


@pytest.mark.parametrize("style_id", STYLE_IDS)
@pytest.mark.parametrize(
    ("locale", "recipient", "sender"),
    [
        ("uz_latn", LONGEST_LATIN, LONGEST_SENDER_LATIN),
        ("uz_cyrl", LONGEST_CYRILLIC, LONGEST_SENDER_CYRILLIC),
        ("ru", LONGEST_CYRILLIC, LONGEST_SENDER_CYRILLIC),
        ("en", LONGEST_LATIN, LONGEST_SENDER_LATIN),
    ],
)
def test_every_text_box_stays_inside_the_safe_area(
    style_id: str, locale: str, recipient: str, sender: str
) -> None:
    report = layout(_spec(style_id, locale=locale, recipient=recipient, sender=sender))
    assert report.canvas == CANVAS
    labels = {box.label for box in report.boxes}
    assert "recipient" in labels, style_id
    assert "sender" in labels, style_id
    outside = [box for box in report.boxes if _outside(box)]
    assert outside == [], f"{style_id} {locale}: {outside}"


@pytest.mark.parametrize("style_id", STYLE_IDS)
def test_no_sender_draws_nothing_and_moves_nothing(style_id: str) -> None:
    without = layout(_spec(style_id))
    with_sender = layout(_spec(style_id, sender="Dilnoza"))
    assert not [box for box in without.boxes if box.label == "sender"]
    assert [b for b in with_sender.boxes if b.label != "sender"] == list(without.boxes)


@pytest.mark.parametrize("style_id", STYLE_IDS)
def test_the_poster_is_deterministic(style_id: str) -> None:
    first = layout(_spec(style_id, sender="Dilnoza"))
    second = layout(_spec(style_id, sender="Dilnoza"))
    assert first.poster_sha256 == second.poster_sha256


@pytest.mark.parametrize("style_id", ["s03", "s27", "s08", "s24"])
def test_a_frame_does_not_depend_on_the_frames_drawn_before_it(style_id: str) -> None:
    spec = _spec(style_id, sender="Dilnoza")
    fresh = build_recipe(spec)
    target = min(fresh.frame_count - 1, 13)
    alone = fresh.frame(target).tobytes()
    warmed = build_recipe(spec)
    for i in (
        0,
        5,
        40 % warmed.frame_count,
        2,
        target + 1 if target + 1 < warmed.frame_count else 0,
    ):
        warmed.frame(i)
    assert warmed.frame(target).tobytes() == alone


def test_the_poster_is_identical_across_processes() -> None:
    probe = (
        "import sys; from bayram.cards.render import layout; "
        "from bayram.cards.render_spec import CardSpec; "
        "print(layout(CardSpec('s27','uz_latn','Dilnoza','Bobur',False,'ffmpeg')).poster_sha256)"
    )
    out = subprocess.run(
        [sys.executable, "-c", probe], capture_output=True, text=True, check=True, timeout=120
    ).stdout.strip()
    assert out == layout(_spec("s27", recipient="Dilnoza", sender="Bobur")).poster_sha256


@pytest.mark.parametrize("card", CATALOGUE, ids=lambda c: str(c.id))
def test_a_recipe_draws_only_with_its_declared_faces(
    card: CardStyle, monkeypatch: pytest.MonkeyPatch
) -> None:
    used: set[str] = set()
    real = fonts.get_font

    def recording(face_id: str, *args: Any) -> Any:
        used.add(face_id)
        return real(face_id, *args)

    monkeypatch.setattr(engine, "get_font", recording)
    recipe = build_recipe(_spec(card.id, sender="Dilnoza"))
    recipe.frame(recipe.poster_index)
    assert used, card.id
    assert used <= set(card.faces), f"{card.id} drew with {sorted(used - set(card.faces))}"


def test_spaced_capitals_are_tracked_not_hand_spaced() -> None:
    # s14 tracks OʻLMASOY; the prototype's "O ʻ L M A S O Y" put literal spaces in the name.
    narrow = engine.text_mask("OʻLMASOY", "montserrat", 32, wght=600)
    tracked = engine.text_mask("OʻLMASOY", "montserrat", 32, wght=600, tracking=10)
    assert tracked.width > narrow.width


def test_fit_keeps_a_long_name_within_its_width() -> None:
    mask = engine.fit(LONGEST_LATIN, "pacifico", 860, 230)
    assert mask.width <= 860


# ------------------------------------------------------------------ the child's failure line


def _run_main_in_process(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, spec: CardSpec) -> int:
    spec_file = tmp_path / "spec.json"
    spec_file.write_text(encode_spec(spec), encoding="utf-8")
    # Never renice or rlimit the test process itself.
    monkeypatch.setattr(render, "_harden_process", lambda: None)
    monkeypatch.setattr(sys, "excepthook", sys.excepthook)
    return render.main(["--spec", str(spec_file), "--out", str(tmp_path / "out")])


def test_a_recipe_exception_is_one_sanitised_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    name = "Dilnoza Sirli-Ism"

    def explode(spec: CardSpec, recorder: object = None) -> Any:
        raise ValueError(f"cannot draw {spec.recipient!r}")

    monkeypatch.setattr(render, "build_recipe", explode)
    code = _run_main_in_process(tmp_path, monkeypatch, _spec("s05", recipient=name))
    err = capsys.readouterr().err
    assert code == 2
    assert err.count("\n") == 1
    assert err == "recipe s05 ValueError\n"
    assert "Dilnoza" not in err
    failure = parse_failure_line(err)
    assert failure is not None
    assert (failure.stage, failure.style_id, failure.exception_type) == (
        "recipe",
        "s05",
        "ValueError",
    )


def test_a_frame_exception_is_one_sanitised_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    name = "Dilnoza Sirli-Ism"

    def broken_frame(i: int) -> Any:
        raise KeyError(name)

    real_build = render.build_recipe

    def build(spec: CardSpec, recorder: list[TextBox] | None = None) -> Any:
        recipe = real_build(spec, recorder)
        return type(recipe)(
            recipe.frame_count, recipe.hold_frames, recipe.poster_index, broken_frame
        )

    monkeypatch.setattr(render, "build_recipe", build)
    # `true` swallows stdin and exits 0, so the failure is the frame, not ffmpeg.
    code = _run_main_in_process(
        tmp_path, monkeypatch, _spec("s29", recipient=name, ffmpeg_binary="/usr/bin/true")
    )
    err = capsys.readouterr().err
    assert code == 2
    assert err in {"frames s29 KeyError\n", "encode s29 EncodeError\n"}
    assert "Dilnoza" not in err


def test_a_malformed_spec_names_no_style(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    spec_file = tmp_path / "spec.json"
    spec_file.write_text(json.dumps({"style_id": "Dilnoza", "recipient": "Dilnoza"}))
    monkeypatch.setattr(render, "_harden_process", lambda: None)
    monkeypatch.setattr(sys, "excepthook", sys.excepthook)
    code = render.main(["--spec", str(spec_file), "--out", str(tmp_path / "out")])
    assert code == 2
    assert capsys.readouterr().err == "spec - ValueError\n"


def test_bad_arguments_are_one_line(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(render, "_harden_process", lambda: None)
    monkeypatch.setattr(sys, "excepthook", sys.excepthook)
    assert render.main(["--spec", "x"]) == 2
    assert capsys.readouterr().err == "args - ValueError\n"


def test_the_real_child_reports_a_missing_ffmpeg_in_one_line(tmp_path: Path) -> None:
    name = "Dilnoza Sirli-Ism"
    spec_file = tmp_path / "spec.json"
    spec_file.write_text(
        encode_spec(_spec("s16", recipient=name, ffmpeg_binary=str(tmp_path / "no-ffmpeg"))),
        encoding="utf-8",
    )
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "bayram.cards.render",
            "--spec",
            str(spec_file),
            "--out",
            str(tmp_path),
        ],
        capture_output=True,
        timeout=120,
        check=False,
    )
    assert completed.returncode == 2
    assert completed.stdout == b""
    assert completed.stderr == b"encode s16 FileNotFoundError\n"
