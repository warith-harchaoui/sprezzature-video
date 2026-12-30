"""
A narrated line's ``text`` is a string, or the spec does not load.

Found on 2026-12-30: YAML reads ``text: 42`` as a number and ``text:`` as
``None``, and ``_spoken_from`` kept either as the line's words. The spec
loaded, then a later step failed far from the typo, or measured a number
as if it were a sentence.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from sprezzature_video import load


@pytest.mark.parametrize("text", ["42", "", "[a, b]", "{a: b}"])
def test_a_line_whose_text_is_not_words_is_refused(tmp_path: Path, text: str) -> None:
    spec = tmp_path / "film.yaml"
    spec.write_text(f"narration:\n  en:\n    - {{start: 1.0, text: {text}}}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="text"):
        load(spec)


def test_a_line_of_words_still_loads(tmp_path: Path) -> None:
    spec = tmp_path / "film.yaml"
    spec.write_text("narration:\n  en:\n    - {start: 1.0, text: Hello}\n", encoding="utf-8")
    assert load(spec).narration["en"][0].text == "Hello"
