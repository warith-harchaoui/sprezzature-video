"""
When ffmpeg refuses, the error carries what ffmpeg said.

Found on 2026-12-30: ``post`` ran ffmpeg with ``capture_output=True`` and
``check=True``, so the ``CalledProcessError`` held ffmpeg's stderr and its
message did not: "returned non-zero exit status 1" was all a reader saw,
on the command line as in the library. The refusal is staged here, so no
ffmpeg is needed.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
from click.testing import CliRunner

from sprezzature_video import post
from sprezzature_video.cli import main

SAID = "noise\n" * 50 + "film.mp4: Invalid data found when processing input\n"


@pytest.fixture()
def refusing(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(cmd: list[str], **_kwargs: object) -> dict[str, object]:
        return {"code": 1, "out": "", "err": SAID}

    monkeypatch.setattr(post, "_ffmpeg", lambda: "ffmpeg")
    monkeypatch.setattr(post.osh, "system", refuse)


def test_poster_says_what_ffmpeg_said(refusing: None, tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="Invalid data found") as caught:
        post.poster(tmp_path / "film.mp4", tmp_path / "p.jpg", at=1)
    # The tail, not the whole log: a failed render can print megabytes.
    assert len(str(caught.value)) < 2000


def test_loudness_says_what_ffmpeg_said(refusing: None, tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="Invalid data found"):
        post.normalize_loudness(tmp_path / "film.mp4", tmp_path / "out.mp4")


def test_the_command_line_shows_it(refusing: None, tmp_path: Path) -> None:
    film = tmp_path / "film.mp4"
    film.write_text("text", encoding="utf-8")
    result = CliRunner().invoke(
        main, ["poster", str(film), "--out", str(tmp_path / "p.jpg"), "--at", "1"]
    )
    assert result.exit_code == 2
    assert "Invalid data found" in result.output


def test_a_frame_past_the_end_says_so(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """ffmpeg 8 answers with ten lines about an encoder that could not open."""
    said = "[mjpeg] ff_frame_thread_encoder_init failed\nNothing was written into output file\n"
    monkeypatch.setattr(post, "_ffmpeg", lambda: "ffmpeg")
    monkeypatch.setattr(post.osh, "system", lambda *_a, **_k: {"code": 234, "out": "", "err": said})
    with pytest.raises(RuntimeError, match="no frame at 99") as caught:
        post.poster(tmp_path / "film.mp4", tmp_path / "p.jpg", at=99)
    assert "encoder" not in str(caught.value)


def test_an_old_poster_is_not_taken_for_a_new_one(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """An ffmpeg that writes nothing and exits 0 left last week's file to be returned."""
    monkeypatch.setattr(post, "_ffmpeg", lambda: "ffmpeg")
    monkeypatch.setattr(post.osh, "system", lambda *_a, **_k: {"code": 0, "out": "", "err": ""})
    old = tmp_path / "p.jpg"
    old.write_bytes(b"last week")
    with pytest.raises(RuntimeError, match="no frame at 99"):
        post.poster(tmp_path / "film.mp4", old, at=99)


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg is not on PATH")
def test_a_percent_sign_in_the_name_is_part_of_the_name(tmp_path: Path) -> None:
    """``100%d.jpg`` was read as a numbered sequence and written as ``1001.jpg``."""
    film = tmp_path / "film.mp4"
    source = "testsrc=size=64x64:rate=10:duration=1"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", source, str(film)], check=True)
    out = tmp_path / "100%d.jpg"
    assert post.poster(film, out, at=0.5) == out
    assert out.is_file()
