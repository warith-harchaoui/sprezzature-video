#!/usr/bin/env python3
"""
What happens to a film after it renders: its poster, and its loudness.

Two jobs, both learned the hard way rather than designed.

**The poster has to be frame 0, not an attribute.** A bare MP4 carries no
poster, and an HTML ``poster=`` attribute only governs the page that serves it.
Slack, X and Discord regenerate their own thumbnail server-side from the first
frame, so the only reliable way to choose the idle image everywhere is to make
frame 0 *be* that image. At 30fps it shows for a thirtieth of a second, which
is imperceptible in playback and decisive in a feed.

**Loudness has to be normalised across a series.** Five films cut on different
days, with narration at one level and a music bed at another, arrive at
different perceived volumes; a viewer who adjusts the volume between two films
of the same series notices the series, not the films. This is the one operation
with no primitive in ``video-helper`` — its surface covers muxing, concat,
overlay, compression and subtitle burn, but not ``loudnorm`` — so
:func:`normalize_loudness` and :func:`measured_loudness` call ffmpeg directly,
and are marked as such rather than hidden. :func:`poster` also calls the
ffmpeg binary directly, for a single-frame extract.

:func:`bake_poster` goes through ``video-helper``, which already owns the ffmpeg
primitives it needs by name: ``image_loop_to_video``, ``concat_videos``,
``video_dimensions``; only the silent track it gives frame 0 calls ffprobe and
ffmpeg directly.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import os_helper as osh

#: EBU R 128 integrated loudness target, in LUFS. -16 rather than broadcast's
#: -23 because these are watched on phones and in browser tabs, where -23 is
#: quiet enough that people reach for the volume.
TARGET_LUFS = -16.0

#: True peak ceiling, dBTP. -1.5 leaves room for the lossy re-encode a social
#: platform will apply on top, which can push a 0 dBTP master into clipping.
TRUE_PEAK = -1.5


def _ffmpeg() -> str:
    """
    Absolute path to ffmpeg, or a clear failure.

    Raises
    ------
    FileNotFoundError
        If ffmpeg is absent. Named explicitly because the alternative is a
        ``FileNotFoundError`` on the string "ffmpeg" from deep inside
        ``subprocess``, which reads as a bug in this package.
    """
    found = osh.which("ffmpeg")
    if found is None:
        raise FileNotFoundError("ffmpeg is not on PATH; it is required for post-processing")
    return found


#: Characters of a failed tool's stderr kept in the error: the end is where
#: ffmpeg names the fault, and a failed render can print megabytes before it.
STDERR_TAIL = 1000


def _run(cmd: list[str]) -> dict[str, Any]:
    """
    Run *cmd* through ``osh.system``, raising a ``RuntimeError`` that carries
    the tail of its stderr.

    ``check=True`` with ``capture_output=True`` once kept ffmpeg's
    explanation in the ``CalledProcessError`` and out of its message, so
    "returned non-zero exit status 1" was all a reader saw. The exit code is
    tested here rather than with ``check_exitcode=True``, whose message
    leaves stderr out.

    Returns
    -------
    dict
        ``{"out", "err", "code"}``, both streams decoded as text.

    Raises
    ------
    RuntimeError
        If *cmd* exits non-zero; the message ends with what it wrote on stderr.
    """
    done = osh.system(cmd, check_exitcode=False)
    if done["code"] != 0:
        tail = done["err"].strip()[-STDERR_TAIL:] or "nothing on stderr"
        raise RuntimeError(f"{Path(cmd[0]).name} exited {done['code']}: {tail}")
    return done


def _path_arg(path: Path | str) -> str:
    """
    *path* as an ffmpeg argument that cannot be read as an option.

    An output path is positional, so a file named ``-y`` or ``-f`` was read
    by ffmpeg as a flag. ``./`` in front keeps the same file and ends the
    ambiguity; absolute paths and ``-`` (a pipe) are left as they are.
    """
    text = str(path)
    return f"./{text}" if text.startswith("-") and text != "-" else text


def _seconds(at: float) -> float:
    """*at* as a frame time, refused when negative or not a finite number."""
    value = float(at)
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"a frame time is a number of seconds >= 0, not {at!r}")
    return value


def poster(video: Path | str, out: Path | str, *, at: float) -> Path:
    """
    Write a single frame of *video* as a JPEG.

    Parameters
    ----------
    video : Path or str
        The rendered film.
    out : Path or str
        Destination ``.jpg``.
    at : float
        Time of the frame, in seconds. Choose a moment where the film's
        strongest line is fully on screen — not 0.0, which on a film that fades
        in is a frame of empty paper.

    Returns
    -------
    Path
        The written poster.

    Raises
    ------
    ValueError
        If *at* is negative or not a finite number of seconds.
    RuntimeError
        If ffmpeg refused (the message ends with what it said), or if the film
        has no frame at *at*.
    """
    out = Path(out)
    # -ss before -i seeks by keyframe and is fast; the frame may land slightly
    # off the requested time, which is correct for a poster and wrong for a
    # measurement. Accuracy is not worth a full decode here.
    cmd = [
        _ffmpeg(),
        "-y",
        "-v",
        "error",
        "-ss",
        f"{_seconds(at)}",
        "-i",
        str(video),
        "-frames:v",
        "1",
        "-q:v",
        "2",
        # The output is one file with this name: without it, "100%d.jpg" is a
        # numbered sequence and the frame lands in "1001.jpg".
        "-update",
        "1",
        _path_arg(out),
    ]
    no_frame = f"there is no frame at {at} s; is that past the end of the film?"
    before = out.stat().st_mtime_ns if out.exists() else None
    try:
        _run(cmd)
    except RuntimeError as exc:
        # What ffmpeg 7 and later print, under ten lines about an encoder.
        if "Nothing was written into output file" in str(exc):
            raise RuntimeError(no_frame) from exc
        raise
    # An earlier ffmpeg exits 0 there, and a poster from a previous run would
    # pass for the one just asked for.
    if not out.exists() or out.stat().st_mtime_ns == before:
        raise RuntimeError(no_frame)
    return out


def bake_poster(video: Path | str, still: Path | str, out: Path | str) -> Path:
    """
    Prepend *still* as the film's first frame, so feeds pick it as the thumbnail.

    Parameters
    ----------
    video : Path or str
        The rendered film.
    still : Path or str
        The image to become frame 0, normally from :func:`poster`.
    out : Path or str
        Destination video.

    Returns
    -------
    Path
        The written video.

    Notes
    -----
    Built from ``video-helper``'s ``image_loop_to_video`` and ``concat_videos``
    rather than a hand-rolled filtergraph: the concat has to match frame rate
    and dimensions exactly or the join stutters, and that matching is precisely
    what the helper already does.

    The concat demuxer takes its streams from the first file, so a film with
    sound needs a frame 0 with sound too: :func:`_add_silence` gives it a
    silent track at the film's own sample rate and channel layout.
    """
    import video_helper as vh

    video, still, out = Path(video), Path(still), Path(out)
    probe = vh.video_dimensions(str(video))
    # ``frame_rate``, the key video-helper writes: ``fps`` was read here, never
    # found, so every film came out at 30 fps. A float keeps 29.97 as it is.
    fps = float(probe["frame_rate"])

    frame0 = out.parent / f".{out.stem}-frame0.mp4"
    voiced = out.parent / f".{out.stem}-frame0-voiced.mp4"
    try:
        # One frame, at the film's own rate and size, so concat does not
        # re-time or re-scale anything.
        vh.image_loop_to_video(
            str(still),
            1.0 / fps,
            str(frame0),
            frame_rate=fps,
            width=int(probe["width"]),
            height=int(probe["height"]),
        )
        first = frame0
        if probe["has_sound"]:
            first = _add_silence(frame0, voiced, like=video, seconds=1.0 / fps)
        vh.concat_videos([str(first), str(video)], str(out), frame_rate=fps)
    finally:
        frame0.unlink(missing_ok=True)
        voiced.unlink(missing_ok=True)
    return out


def _add_silence(clip: Path, out: Path, *, like: Path, seconds: float) -> Path:
    """
    Give the silent *clip* a silent audio track shaped like the sound of *like*.

    Sample rate and channel layout come from *like*'s first audio stream: the
    concat demuxer decodes every file with the first one's parameters, so a
    mono 44.1 kHz frame 0 in front of a stereo 48 kHz film would garble it.
    ``video-helper`` has no primitive for this, hence the direct ffprobe and
    ffmpeg calls.
    """
    found = osh.which("ffprobe")
    if found is None:
        raise FileNotFoundError("ffprobe is not on PATH; it is required for post-processing")
    shown = _run(
        [
            found,
            "-v",
            "error",
            "-select_streams",
            "a:0",
            "-show_entries",
            "stream=sample_rate,channels,channel_layout",
            "-of",
            "json",
            str(like),
        ]
    )["out"]
    audio = json.loads(shown)["streams"][0]
    layout = audio.get("channel_layout") or f"{int(audio['channels'])}c"
    cmd = [
        _ffmpeg(),
        "-y",
        "-v",
        "error",
        "-i",
        str(clip),
        "-f",
        "lavfi",
        "-i",
        f"anullsrc=r={int(audio['sample_rate'])}:cl={layout}",
        "-map",
        "0:v",
        "-map",
        "1:a",
        "-c:v",
        "copy",
        "-c:a",
        "aac",
        "-t",
        f"{seconds}",
        _path_arg(out),
    ]
    _run(cmd)
    return out


def normalize_loudness(
    video: Path | str,
    out: Path | str,
    *,
    target: float = TARGET_LUFS,
    peak: float = TRUE_PEAK,
) -> Path:
    """
    Normalise integrated loudness to *target* LUFS, leaving the picture alone.

    Parameters
    ----------
    video : Path or str
        Input film.
    out : Path or str
        Output film.
    target : float
        Integrated loudness target in LUFS.
    peak : float
        True peak ceiling in dBTP.

    Returns
    -------
    Path
        The written film.

    Raises
    ------
    RuntimeError
        If ffmpeg refused (the message ends with what it said) or produced
        no file.

    Notes
    -----
    Single-pass ``loudnorm``. A two-pass measure-then-apply is more accurate,
    and for a 20-second film the difference is below what anyone hears while
    doubling the work. The video stream is copied, never re-encoded: a
    loudness fix must not cost a generation of picture quality.

    ffmpeg is called directly because ``video-helper`` has no loudness
    primitive (the module docstring lists the other direct calls). If one is
    added there, this function should become a call to it.
    """
    out = Path(out)
    cmd = [
        _ffmpeg(),
        "-y",
        "-v",
        "error",
        "-i",
        str(video),
        "-af",
        # ``float()`` so the filter string holds numbers and nothing else: a
        # string passed here was spliced into the filter graph as written.
        f"loudnorm=I={float(target)}:TP={float(peak)}:LRA=11",
        "-c:v",
        "copy",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        _path_arg(out),
    ]
    _run(cmd)
    if not out.exists():
        raise RuntimeError(f"ffmpeg wrote no output for {video}")
    return out


def measured_loudness(video: Path | str) -> float:
    """
    Integrated loudness of *video* in LUFS, as ffmpeg measures it.

    Useful as a check after :func:`normalize_loudness`: a series whose films
    still differ by more than a decibel was not actually normalised, and
    trusting the command without reading its result is how that goes unnoticed.

    Parameters
    ----------
    video : Path or str
        The film to measure.

    Returns
    -------
    float
        Integrated loudness in LUFS.

    Raises
    ------
    RuntimeError
        If ffmpeg's loudnorm filter reported no integrated value.
    """
    cmd = [
        _ffmpeg(),
        "-hide_banner",
        "-nostats",
        "-i",
        str(video),
        "-af",
        "loudnorm=print_format=summary",
        "-f",
        "null",
        "-",
    ]
    done = osh.system(cmd, check_exitcode=False)
    # loudnorm's summary goes to stderr, and the key is "Input Integrated".
    for line in done["err"].splitlines():
        if "Input Integrated" in line:
            return float(line.split(":")[1].strip().split()[0])
    raise RuntimeError(f"ffmpeg reported no integrated loudness for {video}")
