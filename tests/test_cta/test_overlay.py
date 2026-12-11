"""The video overlay pass (NEW_YEAR_NAME_VIDEO_SPEC §2.6, §7.1)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from bayram.cta.overlay import OverlayError, apply_band, band_y, overlay_argv
from bayram.newyear.video import ENCODE_ARGS

CANARY = "Gʻuncha"


def _argv(y: int = 1196) -> list[str]:
    return overlay_argv(
        Path("/w/raw.mp4"), Path("/w/cta-band.png"), Path("/w/video.mp4"), y=y, ffmpeg_binary="ff"
    )


def test_argv_shape() -> None:
    argv = _argv()
    assert argv[0] == "ff"
    assert "-an" not in argv
    assert argv[argv.index("-c:a") + 1] == "copy"
    assert argv[argv.index("-threads") + 1] == "1"
    assert (
        argv[argv.index("-filter_complex") + 1]
        == "[0:v][1:v]overlay=0:1196:format=auto:shortest=1[v]"
    )
    # the band image is looped for the whole video (a single frame stopped being drawn
    # partway through a concatenated engine render)
    band = argv.index("/w/cta-band.png")
    assert argv[band - 3 : band] == ["-loop", "1", "-i"]
    assert argv[argv.index("-map") : argv.index("-map") + 4] == ["-map", "[v]", "-map", "0:a?"]
    assert argv[-1] == "/w/video.mp4"
    # the engine's encoder settings, minus -an, in order
    encode = [a for a in ENCODE_ARGS if a != "-an"]
    start = argv.index(encode[0])
    assert argv[start : start + len(encode)] == encode
    assert argv[argv.index("-movflags") + 1] == "+faststart"


def test_y_per_position() -> None:
    assert band_y("top") == 0
    assert band_y("bottom") == 1280 - 84 == 1196
    assert "overlay=0:0:" in " ".join(_argv(band_y("top")))


def test_no_name_on_argv(tmp_path: Path) -> None:
    assert CANARY not in " ".join(_argv())


def test_failure_raises_without_ffmpeg_text(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake_run(argv: list[str], **kwargs: object) -> subprocess.CompletedProcess[bytes]:
        assert kwargs["stderr"] is subprocess.DEVNULL
        assert (tmp_path / "w" / "cta-band.png").is_file()
        return subprocess.CompletedProcess(argv, 1)

    monkeypatch.setattr(subprocess, "run", fake_run)
    with pytest.raises(OverlayError) as caught:
        apply_band(
            tmp_path / "raw.mp4",
            tmp_path / "out.mp4",
            locale="uz_latn",
            position="bottom",
            ffmpeg_binary="ff",
            workdir=tmp_path / "w",
            timeout_s=5,
        )
    assert str(caught.value) == "ffmpeg exited 1"
    assert not (tmp_path / "w" / "cta-band.png").exists()


def test_timeout_raises_overlay_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_run(argv: list[str], **kwargs: object) -> subprocess.CompletedProcess[bytes]:
        raise subprocess.TimeoutExpired(argv, 1.0)

    monkeypatch.setattr(subprocess, "run", fake_run)
    with pytest.raises(OverlayError):
        apply_band(
            tmp_path / "raw.mp4",
            tmp_path / "out.mp4",
            locale="ru",
            position="top",
            ffmpeg_binary="ff",
            workdir=tmp_path,
            timeout_s=1,
        )


@pytest.mark.integration
def test_end_to_end_overlay_keeps_audio(tmp_path: Path) -> None:
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        pytest.skip("no ffmpeg")
    src = tmp_path / "src.mp4"
    subprocess.run(
        [ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=white:s=720x1280:r=30:d=2",
         "-f", "lavfi", "-i", "sine=frequency=440:duration=2", "-shortest",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(src)],
        check=True,
    )  # fmt: skip
    out = tmp_path / "out.mp4"
    apply_band(
        src, out, locale="uz_latn", position="bottom", ffmpeg_binary=ffmpeg,
        workdir=tmp_path / "w", timeout_s=60,
    )  # fmt: skip
    probe = subprocess.run(
        [ffmpeg.replace("ffmpeg", "ffprobe"), "-v", "error", "-show_entries",
         "stream=codec_type,codec_name,width,height", "-of", "csv=p=0", str(out)],
        check=True, capture_output=True, text=True,
    ).stdout  # fmt: skip
    assert "h264,video,720,1280" in probe.replace(" ", "") or "h264,720,1280,video" in probe
    assert "aac" in probe


@pytest.mark.integration
def test_the_band_stays_on_every_frame_of_a_concatenated_render(tmp_path: Path) -> None:
    """Regression 2026-12-09: on an engine render the band vanished after ~12 s. The engine's
    stream-copied segments disagree on colour space (chaqqon: smpte170m, then bt709 at 12.33 s),
    so ffmpeg rebuilds the filter graph mid-video and an un-looped still image is dropped.
    Builds segments with the same mismatch and samples the band row late in the video."""
    from bayram.newyear.video import assemble

    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        pytest.skip("no ffmpeg")
    segments = []
    for index, space in enumerate(("smpte170m", "bt709", "smpte170m", "bt709")):
        segment = tmp_path / f"seg{index}.mp4"
        subprocess.run(
            [ffmpeg, "-v", "error", "-y", "-f", "lavfi",
             "-i", "color=c=white:s=720x1280:r=30:d=5", *ENCODE_ARGS,
             "-colorspace", space, "-color_primaries", "bt709", str(segment)],
            check=True,
        )  # fmt: skip
        segments.append(segment)
    audio = tmp_path / "audio.m4a"
    subprocess.run(
        [ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=20",
         "-c:a", "aac", str(audio)],
        check=True,
    )  # fmt: skip
    src = tmp_path / "raw.mp4"
    assemble(segments, audio, src)
    out = tmp_path / "out.mp4"
    apply_band(
        src, out, locale="uz_latn", position="bottom", ffmpeg_binary=ffmpeg,
        workdir=tmp_path / "w", timeout_s=120,
    )  # fmt: skip

    def band_pixel(at: float) -> bytes:
        return subprocess.run(
            [ffmpeg, "-v", "error", "-ss", str(at), "-i", str(out), "-frames:v", "1",
             "-vf", "crop=720:2:0:1270", "-f", "rawvideo", "-pix_fmt", "gray", "-"],
            check=True, capture_output=True,
        ).stdout  # fmt: skip

    early, late = band_pixel(1.0), band_pixel(18.0)
    # the same band pixels at 1 s and at 18 s (within encoder noise)
    assert max(abs(a - b) for a, b in zip(early, late, strict=True)) <= 8
    assert min(late) < 200  # and they are the dark band, not the white plate
