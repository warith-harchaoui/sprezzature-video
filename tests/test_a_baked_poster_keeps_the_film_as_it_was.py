"""
Baking the poster in as frame 0 leaves the film's rate and sound alone.

Two faults found on 2026-12-30. ``bake_poster`` read ``probe["fps"]`` from
``video_helper.video_dimensions``, which names that key ``frame_rate``, so
every film came out at 30 fps whatever its own rate. The still clip had no
audio track either, so the concat demuxer, which takes its streams from the
first file, wrote a film with no sound at all.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="ffmpeg and ffprobe are needed to build and read a clip",
)


def _ffmpeg(*args: str) -> None:
    subprocess.run(["ffmpeg", "-y", "-v", "error", *args], check=True, capture_output=True)


def _streams(video: Path) -> dict[str, dict[str, str]]:
    out = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "stream=codec_type,r_frame_rate:format=duration",
            "-of",
            "json",
            str(video),
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    data = json.loads(out)
    found = {s["codec_type"]: s for s in data["streams"]}
    found["format"] = data["format"]
    return found


@pytest.fixture
def film(tmp_path: Path) -> Path:
    """Two seconds at 25 fps with a tone, the shape of a narrated film."""
    path = tmp_path / "film.mp4"
    _ffmpeg(
        "-f", "lavfi", "-i", "testsrc=size=160x90:rate=25:duration=2",
        "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=2",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
        str(path),
    )  # fmt: skip
    return path


@pytest.fixture
def still(tmp_path: Path) -> Path:
    path = tmp_path / "still.jpg"
    _ffmpeg("-f", "lavfi", "-i", "color=c=red:size=160x90", "-frames:v", "1", str(path))
    return path


def test_the_baked_film_keeps_its_frame_rate(film: Path, still: Path, tmp_path: Path) -> None:
    pytest.importorskip("video_helper")
    from sprezzature_video.post import bake_poster

    out = bake_poster(film, still, tmp_path / "out.mp4")
    assert _streams(out)["video"]["r_frame_rate"] == "25/1"


def test_the_baked_film_keeps_its_sound(film: Path, still: Path, tmp_path: Path) -> None:
    pytest.importorskip("video_helper")
    from sprezzature_video.post import bake_poster

    streams = _streams(bake_poster(film, still, tmp_path / "out.mp4"))
    assert "audio" in streams, "the soundtrack was dropped by the concat"
    # Two seconds of film plus one frame of poster, within an audio frame.
    assert float(streams["format"]["duration"]) == pytest.approx(2.04, abs=0.06)


def test_a_silent_film_stays_silent(still: Path, tmp_path: Path) -> None:
    pytest.importorskip("video_helper")
    from sprezzature_video.post import bake_poster

    mute = tmp_path / "mute.mp4"
    _ffmpeg(
        "-f", "lavfi", "-i", "testsrc=size=160x90:rate=24:duration=1",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", str(mute),
    )  # fmt: skip
    streams = _streams(bake_poster(mute, still, tmp_path / "out.mp4"))
    assert "audio" not in streams
    assert streams["video"]["r_frame_rate"] == "24/1"
