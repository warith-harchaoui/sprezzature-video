"""
A layout refuses a time that is not a finite number of seconds.

Found on 2026-12-30: ``nan`` fails every comparison, so a line measured at
``nan`` seconds, or a film ``nan`` seconds long, passed the negative checks
and came out as a script that fits. ``inf`` passed them too. A layout built
on either is quietly wrong, which the rest of :func:`lay_out` refuses to be.
"""

from __future__ import annotations

import math

import pytest

from sprezzature_video import timeline

NOT_TIMES = [math.nan, math.inf, -math.inf]


@pytest.mark.parametrize("bad", NOT_TIMES)
def test_a_measured_length_that_is_not_a_time_is_refused(bad: float) -> None:
    with pytest.raises(ValueError, match="finite"):
        timeline.lay_out([1.0, 5.0], [2.0, bad], duration=60.0)


@pytest.mark.parametrize("bad", NOT_TIMES)
def test_a_requested_start_that_is_not_a_time_is_refused(bad: float) -> None:
    with pytest.raises(ValueError, match="finite"):
        timeline.lay_out([bad], [2.0], duration=60.0)


@pytest.mark.parametrize("bad", NOT_TIMES)
def test_a_film_length_that_is_not_a_time_is_refused(bad: float) -> None:
    with pytest.raises(ValueError, match="finite"):
        timeline.lay_out([1.0], [2.0], duration=bad)


@pytest.mark.parametrize("bad", NOT_TIMES)
def test_a_gap_that_is_not_a_time_is_refused(bad: float) -> None:
    with pytest.raises(ValueError, match="finite"):
        timeline.lay_out([1.0], [2.0], duration=60.0, gap=bad)
