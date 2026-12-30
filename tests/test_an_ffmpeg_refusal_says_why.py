"""
When ffmpeg refuses, the error carries what ffmpeg said.

Found on 2026-12-30: ``post`` ran ffmpeg with ``capture_output=True`` and
``check=True``, so the ``CalledProcessError`` held ffmpeg's stderr and its
message did not: "returned non-zero exit status 1" was all a reader saw,
on the command line as in the library. The refusal is staged here, so no
ffmpeg is needed.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from click.testing import CliRunner

from sprezzature_video import post
from sprezzature_video.cli import main

SAID = b"noise\n" * 50 + b"film.mp4: Invalid data found when processing input\n"


@pytest.fixture()
def refusing(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(cmd: list[str], **_kwargs: object) -> None:
        raise subprocess.CalledProcessError(1, cmd, output=b"", stderr=SAID)

    monkeypatch.setattr(post, "_ffmpeg", lambda: "ffmpeg")
    monkeypatch.setattr(post.subprocess, "run", refuse)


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
