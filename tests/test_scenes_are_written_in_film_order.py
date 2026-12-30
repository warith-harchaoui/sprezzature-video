"""
A spec's scenes start in film order, or the spec does not load.

Found on 2026-12-30: ``pitch.scene_of`` walks the scene starts in order and
stops at the first one still to come, so a spec whose starts went backwards
put narrated lines under the wrong scene, then judged the pitch on that
wrong scene, with no error anywhere. Two scenes at the same second leave the
first one on screen for no time at all.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from sprezzature_video import load


def _spec(tmp_path: Path, starts: list[str]) -> Path:
    spec = tmp_path / "film.yaml"
    rows = "".join(f"  - {{text: scene {n}, start: {s}}}\n" for n, s in enumerate(starts))
    spec.write_text(f"scenes:\n{rows}", encoding="utf-8")
    return spec


@pytest.mark.parametrize("starts", [["0", "20", "10"], ["0", "5", "5"], ["0", ".nan"]])
def test_scenes_out_of_order_are_refused(tmp_path: Path, starts: list[str]) -> None:
    with pytest.raises(ValueError, match="scene"):
        load(_spec(tmp_path, starts))


def test_scenes_in_order_load(tmp_path: Path) -> None:
    film = load(_spec(tmp_path, ["0", "5.4", "14.3"]))
    assert [s["start"] for s in film.scenes] == [0.0, 5.4, 14.3]
