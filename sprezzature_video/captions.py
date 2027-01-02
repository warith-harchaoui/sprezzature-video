#!/usr/bin/env python3
"""
Captions for a film, built from the narration script and the **measured**
length of each narration file.

Not transcribed. The text is the script the voice was synthesized from, so it
is exact where a transcriber would only be close — no homophone to repair, no
proper noun to spell wrong, and the French track is a translation of a known
sentence rather than a guess at an audio signal.

The durations are measured here, and that is the one real change from the
script this generalises. That script hard-coded them, with a comment warning
that regenerating a voice line would silently desync the subtitles. It did:
correcting two stale sentences moved them by 43 and 64 milliseconds, and
nothing but a hand edit would have caught it. A number that can be measured
should not be typed.

Timing comes from ``audio_helper.get_audio_duration`` rather than a local
ffprobe call. That is the ai-helpers side of the boundary — video-helper's own
``video_duration`` says in its docstring that it is the mirror of this function
"for the video side", and it raises on an audio-only file, so reaching for it
here would be using the wrong half of a deliberate split.

The width is the suite's, not this module's. A caption is broken up at 42
characters, the Netflix Timed Text Style Guide figure that ``sprezzature-audio``
audits against and that the suite's own films put on screen, and it is broken
up as many times as it takes rather than once. Until 2026-10-29 this module
used 58, a number with no source, so every caption it wrote between 43 and 58
characters passed here and failed there.

The subtitle file itself is written by the suite's single timed-text module,
``video_helper.subtitles``. This is not the place for a fifth writer. It moved
there on 2026-10-31, from ``sprezzature-audio`` where the consolidation was
first done: a caption file is what a player shows over a picture, so the
package that knows players owns the format. The move also means SubRip is one
call away, which matters because every platform that takes a caption upload
takes SubRip and plenty still refuse WebVTT.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import html
import math
from dataclasses import dataclass
from pathlib import Path

#: Longest caption line, in characters, before it is broken up. Netflix Timed
#: Text Style Guide, adult content, which is the same line ``sprezzature-audio``
#: cites above its own ``DEFAULT_LINE_CHARS`` and the number the suite's films
#: put on screen. Named rather than chosen, because a convention with a source
#: is a thing a reader can go and check.
#:
#: It was 58 until 2026-10-29, inherited verbatim from the 707-line script this
#: module generalises, where it had no source and no argument beyond "two short
#: lines read faster than one long one". A second number for the same thing
#: inside one suite is exactly the defect this package exists to catch: the
#: captions it wrote passed its own rule and failed the audit that judges them.
LINE_LIMIT = 42

#: Break *after* these: punctuation keeps its place on the left of a break.
#:
#: The two colon forms are not decoration. French sets a space before it
#: ("ne peut : il regarde"), English does not ("so: it looks"), and a line that
#: cannot break there breaks in the middle of a clause instead -- which is how
#: a caption ended up reading "ce qu'aucune référence / ne peut :".
AFTER = (". ", ", ", " ; ", " : ", ": ", " — ")

#: Break *before* these: a connector word moves to the right, so neither half
#: of a split caption reads as a sentence fragment.
BEFORE = (" and ", " et ", " puis ", " then ", " so ", " alors ")

#: Seconds added to a time before it is written. The writer truncates to the
#: millisecond, and 8.7 + 1.2 is 9.899999999999999 in binary: a millionth of a
#: millisecond absorbs that error and is too small to round anything up.
_FLOAT_SLACK_S = 1e-9


@dataclass(frozen=True)
class Spoken:
    """
    One narration line: when it starts, what it says, and which file says it.

    Parameters
    ----------
    start : float
        Start time in the film, in seconds.
    text : str
        The line, as it was given to the voice.
    audio : Path or None
        The synthesized file. When present its real length is measured; when
        absent, ``duration`` must be supplied.
    duration : float or None
        Length in seconds. Only for lines with no audio file — a translated
        track riding on the original language's timing.
    """

    start: float
    text: str
    audio: Path | None = None
    duration: float | None = None


def measure(path: Path | str) -> float:
    """
    Length of a narration file in seconds.

    Parameters
    ----------
    path : Path or str
        An audio file.

    Returns
    -------
    float
        Duration in seconds.

    Raises
    ------
    FileNotFoundError
        If the file is absent. A missing narration file must not silently
        become a zero-length cue, which would read on screen as a caption that
        never appears. Also when ffprobe, which reads the length, is not on
        PATH.
    ValueError
        If the path is a folder, or holds no sound ffprobe can measure.
    RuntimeError
        If ``audio-helper`` is missing. It is a base dependency (the ``voice``
        extra it briefly lived in was folded back on 2026-11-01), so this only
        fires in a broken environment. Named here rather than left as a bare
        ImportError from inside a function whose contract says
        FileNotFoundError.
    """
    target = Path(path)
    if not target.exists():
        raise FileNotFoundError(f"narration file is missing: {target}")
    if target.is_dir():
        raise ValueError(f"narration file is a folder: {target}")

    # Imported lazily: measuring is only needed when a film actually has a
    # voice, and the dependency should not be required to import this module.
    try:
        import audio_helper as ah
    except ImportError as exc:
        raise RuntimeError(
            f"measuring {target.name} needs audio-helper, a dependency of "
            "sprezzature-video missing from this environment:\n"
            "    pip install --force-reinstall sprezzature-video\n"
            "A film with no narration never reaches this line."
        ) from exc

    import os_helper as osh

    if osh.which("ffprobe") is None:
        raise FileNotFoundError(f"ffprobe is not on PATH; it is required to measure {target}")
    try:
        return float(ah.get_audio_duration(str(target)))
    except Exception as exc:
        # One call, and its two documented refusals share no base narrower
        # than Exception: ``ffmpeg.Error`` when ffprobe rejects the file,
        # ``AssertionError`` when it holds no sound or no length.
        raise ValueError(f"no length could be read from the narration file {target}") from exc


def split_line(text: str) -> tuple[str, str]:
    """
    Split a long caption at the most balanced sensible break.

    Prefers a break after punctuation, then before a connector word, and only
    falls back to the middle word when neither exists.

    Parameters
    ----------
    text : str
        A caption line longer than :data:`LINE_LIMIT`.

    Returns
    -------
    tuple[str, str]
        The two halves. The second is empty only when *text* is a single word.

    Examples
    --------
    >>> split_line("A command line is a wall. This builds the door.")
    ('A command line is a wall.', 'This builds the door.')
    """
    mid = len(text) / 2
    best: tuple[float, str, str] | None = None

    for seps, keep_left in ((AFTER, True), (BEFORE, False)):
        for sep in seps:
            i = text.find(sep)
            while i != -1:
                cut = i + len(sep.rstrip()) if keep_left else i
                # Refuse breaks that leave a stub: a two-word line on screen
                # for half a cue is noise, not a caption.
                if 14 < cut < len(text) - 14:
                    distance = abs(cut - mid)
                    if best is None or distance < best[0]:
                        best = (distance, text[:cut].strip(), text[cut:].strip())
                i = text.find(sep, i + 1)

    if best is not None:
        return best[1], best[2]

    words = text.split()
    run = 0
    for k, word in enumerate(words):
        run += len(word) + 1
        if run >= mid:
            return " ".join(words[: k + 1]), " ".join(words[k + 1 :])
    return text, ""


def split_to_fit(text: str) -> list[str]:
    """
    Break a caption into pieces that each fit :data:`LINE_LIMIT`.

    :func:`split_line` cuts once. One cut is not a budget: a 158-character
    narration line halves into two 79-character captions, both of them over
    the limit that was supposed to govern them, and the limit then reads as
    satisfied because the function that applied it returned. Measured on the
    eleven films' 218 narration lines, cutting once left 41 % of the cues over
    the 42-character budget and the longest at 117 characters; cutting until
    the pieces fit leaves none, and the longest is exactly 42.

    Parameters
    ----------
    text : str
        One caption line, of any length.

    Returns
    -------
    list[str]
        The pieces, in reading order. A single element when *text* already
        fits, or when no break exists.

    Examples
    --------
    >>> split_to_fit("Nine skills, one loop.")
    ['Nine skills, one loop.']
    """
    if len(text) <= LINE_LIMIT:
        return [text]

    head, tail = split_line(text)
    # No break, or a break that shortened nothing. Stop and let the piece go
    # out over budget: the audit in ``sprezzature-audio`` names it, which is
    # worth more than a truncation nobody asked for or a recursion with no
    # floor. A line with no separator and no space is the real case here.
    if not tail or len(head) >= len(text) or len(tail) >= len(text):
        return [text]

    return split_to_fit(head) + split_to_fit(tail)


def _one_line(text: str) -> str:
    """
    *text* as one caption-safe line.

    A narration written as a YAML block keeps its newlines, and a blank line
    inside a cue ends the cue in WebVTT: the rest of the sentence was read as
    a malformed cue and dropped by the player. ``-->`` is the timing arrow,
    forbidden in cue text, and is drawn as the arrow a viewer would read.
    """
    return " ".join(text.replace("-->", "\u2192").split())


def _payload(text: str) -> str:
    """
    *text* as WebVTT cue text, so that a player draws it instead of reading it.

    "Every <img> needs an alt" lost its ``<img>`` on screen, because ``<`` opens
    a tag. ``&`` is escaped only in a line a player would decode: "Q&A" shows
    as written, and stays as written in a SubRip file converted from this one.
    """
    if html.unescape(text) != text:
        text = text.replace("&", "&amp;")
    return text.replace("<", "&lt;")


def to_cues(lines: list[Spoken]) -> list[tuple[float, float, str]]:
    """
    Turn narration lines into timed cues, splitting the long ones.

    A split line's two halves divide its time in proportion to their lengths,
    so the second half is not still on screen after the voice has moved on.

    Parameters
    ----------
    lines : list[Spoken]
        Narration lines, in order.

    Returns
    -------
    list[tuple[float, float, str]]
        ``(start, end, text)`` triples.

    Raises
    ------
    ValueError
        If a line has neither an audio file nor an explicit duration, if its
        start is negative, not a number, or earlier than the line before it,
        or if its length is not a positive number of seconds.
    """
    out: list[tuple[float, float, str]] = []
    previous = -math.inf
    for line in lines:
        if line.audio is not None:
            length = measure(line.audio)
        elif line.duration is not None:
            length = line.duration
        else:
            raise ValueError(f"line at {line.start}s has no audio and no duration: {line.text!r}")

        # Until 0.5.2 none of this was checked, and every case came out as a
        # cue rather than a refusal: a negative or zero duration wrote
        # ``00:00:00.000 --> 00:00:00.000``, the zero-length cue no player
        # paints and the docstring above says is refused; a negative start
        # printed as zero; NaN escaped as a bare ValueError from the
        # timestamp writer, and infinity as an OverflowError the HTTP route
        # turned into a 500. A start before the previous line's start is a
        # typo (1.2 for 12.0) more often than an intent, and WebVTT requires
        # cues in start order.
        if not math.isfinite(line.start) or line.start < 0:
            raise ValueError(f"line {line.text!r} starts at {line.start}s; a start is >= 0")
        if not math.isfinite(length) or length <= 0:
            raise ValueError(
                f"line at {line.start}s lasts {length}s; a cue needs a positive length: "
                f"{line.text!r}"
            )
        if line.start < previous:
            raise ValueError(
                f"line at {line.start}s comes after a line starting at {previous}s; "
                "narration lines are listed in film order"
            )
        previous = line.start

        pieces = split_to_fit(_one_line(line.text))
        if len(pieces) == 1:
            out.append((line.start, line.start + length, pieces[0]))
            continue

        # Each piece takes the share of the line's time its length earns, so a
        # caption leaves the screen when the voice leaves the words. The last
        # one is pinned to the line's end rather than accumulated: adding
        # shares leaves a float residue, and a cue stopping a millisecond early
        # is a caption that flickers.
        total = sum(len(piece) for piece in pieces)
        at, last = line.start, len(pieces) - 1
        for index, piece in enumerate(pieces):
            end = line.start + length if index == last else at + length * len(piece) / total
            out.append((at, end, piece))
            at = end
    return out


def write(lines: list[Spoken], *, translated: bool) -> str:
    """
    Render a WebVTT document for one language of one film.

    Parameters
    ----------
    lines : list[Spoken]
        Narration lines for this language.
    translated : bool
        True for a track in a different language from the audio. Voice tags are
        then omitted: W3C reserves ``<v Name>`` for the same-language captions
        track, and the suite's VTT writer takes the same position.

    Returns
    -------
    str
        A WebVTT document.

    Raises
    ------
    ValueError
        If there is no line to write, or :func:`to_cues` refuses one. A bare
        ``WEBVTT`` header is a valid file and a film with no captions.
    """
    if not lines:
        raise ValueError("no narration line: there is nothing to caption")
    # The suite's one timed-text writer, in video-helper since 2026-10-31.
    # Imported lazily so this module can be read and tested for its splitting
    # rules without the dependency present.
    from video_helper.subtitles import Cue, write_vtt

    cues = [
        Cue(start=a + _FLOAT_SLACK_S, end=b + _FLOAT_SLACK_S, text=_payload(t))
        for a, b, t in to_cues(lines)
    ]
    return str(write_vtt(cues, voices=not translated))
