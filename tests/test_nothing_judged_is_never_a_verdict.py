"""
Exit 0 says the film is honest, exit 1 that it lies, exit 2 that nothing was
judged. Each case below sat in the wrong one until 0.5.2.

A gate reads the code and nothing else. An empty asset list printed
"0/0 assets in hand" and exited 0; an ``--ignore`` it could not read was
dropped without a word; a composition whose text is all injected by script
was scanned, found empty, and passed.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

from pathlib import Path

import pytest
from click.testing import CliRunner

from sprezzature_video import claims as claims_mod
from sprezzature_video import post
from sprezzature_video.cli import main


def _run(*args: str) -> tuple[int, str]:
    result = CliRunner().invoke(main, list(args))
    return result.exit_code, result.output


def test_an_empty_asset_list_is_not_a_film_in_hand(tmp_path: Path) -> None:
    spec = tmp_path / "film.yaml"
    spec.write_text("name: empty\n", encoding="utf-8")
    code, out = _run("assets", str(spec), "--tree", str(tmp_path))
    assert code == 2, out
    assert "nothing was audited" in out


def test_captions_for_an_absent_language_judges_nothing(tmp_path: Path) -> None:
    spec = tmp_path / "film.yaml"
    spec.write_text("narration:\n  en:\n    - {start: 0, text: hi, duration: 1}\n")
    code, out = _run("captions", str(spec), "--lang", "de")
    assert code == 2, out


def test_an_ignore_it_cannot_read_is_refused(tmp_path: Path) -> None:
    page = tmp_path / "index.html"
    page.write_text("<p>3.5 s, -5 °C, 2026</p>", encoding="utf-8")
    code, out = _run("scan", str(page), "--ignore", "2O26")
    assert code == 2, out
    # Fractions and negatives are exempted as written, the year as a value.
    assert _run("scan", str(page), "--ignore", "3.5,-5,2026")[0] == 0
    assert claims_mod.parse_ignore("2026;3,5") == frozenset({2026, "3,5"})


def test_a_composition_with_no_visible_text_was_not_scanned(tmp_path: Path) -> None:
    page = tmp_path / "index.html"
    page.write_text("<html><body><script>render(167)</script></body></html>")
    code, out = _run("scan", str(page))
    assert code == 2, out
    assert "nothing was scanned" in out


@pytest.mark.parametrize("duration", ["0", "-60"])
def test_a_film_lasts_a_positive_time(tmp_path: Path, duration: str) -> None:
    spec = tmp_path / "film.yaml"
    spec.write_text("scenes:\n  - {text: 'A problem.', start: 0}\npitch: {problem: 0}\n")
    assert _run("pitch", str(spec), "--duration", duration)[0] == 2


def test_an_output_path_is_never_an_ffmpeg_option() -> None:
    """A poster written to ``-y`` was read by ffmpeg as the overwrite flag."""
    assert post._path_arg("-y") == "./-y"
    assert post._path_arg("/tmp/a.jpg") == "/tmp/a.jpg"
    assert post._path_arg("-") == "-"
    with pytest.raises(ValueError):
        post._seconds(float("nan"))
