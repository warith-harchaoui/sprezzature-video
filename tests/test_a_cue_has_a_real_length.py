"""
A caption is a stretch of time with words in it, and each of these lines used
to come out as something else.

Every case below produced a WebVTT document until 0.5.2, which is the problem:
a refusal is read, a cue that no player paints is not. The docstring of
:func:`sprezzature_video.captions.to_cues` already promised the zero-length
case was refused; nothing enforced it.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import pytest

from sprezzature_video import Spoken, to_cues
from sprezzature_video.captions import write


@pytest.mark.parametrize("duration", [0.0, -1.0, float("nan"), float("inf")])
def test_a_cue_with_no_positive_length_is_refused(duration: float) -> None:
    """Zero, negative, NaN and infinite lengths name the line instead of writing it."""
    with pytest.raises(ValueError, match="positive length"):
        to_cues([Spoken(start=1.0, text="hello", duration=duration)])


@pytest.mark.parametrize("start", [-2.0, float("nan")])
def test_a_cue_cannot_start_before_the_film(start: float) -> None:
    """A negative start used to print as 00:00:00.000, a NaN one to crash."""
    with pytest.raises(ValueError, match="starts at"):
        to_cues([Spoken(start=start, text="hello", duration=1.0)])


def test_narration_lines_are_in_film_order() -> None:
    """1.2 typed for 12.0 is refused, not written as an out-of-order cue."""
    lines = [Spoken(10.0, "first", duration=1.0), Spoken(1.2, "second", duration=1.0)]
    with pytest.raises(ValueError, match="film order"):
        to_cues(lines)


def test_a_newline_in_the_script_does_not_end_the_cue() -> None:
    """A blank line inside cue text ends the cue in WebVTT; the arrow is reserved."""
    body = write(
        [Spoken(0.0, "line one\n\nline two --> three", duration=1.0)],
        translated=True,
    )
    cue = body.split("\n\n")[1]
    assert cue.splitlines()[1] == "line one line two → three"
    assert body.count("-->") == 1


def _payload(text: str) -> str:
    return write([Spoken(0.0, text, duration=1.0)], translated=True).splitlines()[3]


def test_a_tag_named_out_loud_stays_on_screen() -> None:
    """A player reads ``<img>`` as markup and draws nothing in its place."""
    assert _payload("Every <img> needs an alt.") == "Every &lt;img> needs an alt."


def test_an_ampersand_is_escaped_only_where_a_player_would_decode_it() -> None:
    """``&lt;`` in the script is four characters to show, ``Q&A`` is safe as it is."""
    assert _payload("Write &lt; for a bracket.") == "Write &amp;lt; for a bracket."
    assert _payload("Q&A, then R & D.") == "Q&A, then R & D."


def test_a_length_counts_visible_characters() -> None:
    """Escaping after the cut: an entity is one character on screen, never split."""
    text = "a < b and b < c and c < d and d < e and e < f and f < g"
    body = write([Spoken(0.0, text, duration=9.0)], translated=True)
    shown = [line for line in body.splitlines() if "&lt;" in line]
    assert " ".join(shown).replace("&lt;", "<") == text


def test_a_millisecond_is_not_lost_to_binary_floats() -> None:
    """8.7 + 1.2 is 9.899999999999999, which was written 9.899."""
    body = write([Spoken(8.7, "hello", duration=1.2)], translated=True)
    assert "00:00:08.700 --> 00:00:09.900" in body
