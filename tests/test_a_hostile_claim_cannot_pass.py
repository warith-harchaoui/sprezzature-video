"""
Inputs written to slip past the claim checker, each one a defect it had.

Two directions of failure, and only one of them is loud. A false "fail" sends
somebody to re-cut a frame that was right, which is costly but visible. A
false "verified" or a number wrongly "accounted for" is silent: the film ships
with the stale figure and the report says it was checked. Every case below was
of the silent kind until 0.5.2.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from sprezzature_video import (
    Claim,
    ClaimSource,
    as_claim,
    numbers_in,
    undeclared_numbers,
    verify,
)
from sprezzature_video import claims as claims_mod


def _claim(value: object, method: str = "line_count", selector: str = "", path: str = "f") -> Claim:
    return Claim(text="on screen", value=value, source=ClaimSource(path, method, selector))  # type: ignore[arg-type]


@pytest.fixture()
def root(tmp_path: Path) -> Path:
    (tmp_path / "f").write_text("alpha\nbeta\n", encoding="utf-8")
    (tmp_path / "j.json").write_text(json.dumps({"kinds": "abcd"}), encoding="utf-8")
    return tmp_path


# ------------------------------------------------------------ reading numbers


def test_a_year_never_heads_a_thousands_group() -> None:
    """ "2026 167" is a year and a count, never two million."""
    assert numbers_in("Since 2026 167 charts") == ["2026", "167"]
    # The real groupings survive, in every width of space French uses.
    assert numbers_in("12 345 678 lignes") == ["12 345 678"]
    assert numbers_in("1 000 tests, 1 000 pages") == ["1 000", "1 000"]


def test_a_decimal_is_not_accounted_for_by_a_count() -> None:
    """A claim of 15 does not account for "1.5", nor 35 for "3,5 %", nor 51 for "0.5.1"."""
    for written, count in (("1.5", 15), ("3,5 %", 35), ("v0.5.1", 51), ("1 000,5 €", 10005)):
        found = undeclared_numbers(f"<p>{written} faster</p>", [_claim(count)])
        assert [u.written for u in found] == [numbers_in(written)[0]], written
    # A real thousands grouping is still the count it reads as.
    for written in ("1,000", "1.000", "1 000", "1 000", "1_000"):
        assert not undeclared_numbers(f"<p>{written} tests</p>", [_claim(1000)]), written


def test_a_minus_sign_is_part_of_the_number() -> None:
    """A drop of twelve on screen is not accounted for by a claim of twelve."""
    assert numbers_in("-12 points, −5 °C") == ["-12", "−5"]
    found = undeclared_numbers("<p>-12 points</p>", [_claim(12)])
    assert [u.written for u in found] == ["-12"]
    # A dash between two numbers is a range, not a sign.
    assert numbers_in("2020-2026") == ["2020", "2026"]


def test_a_fraction_can_be_exempted_as_written() -> None:
    """``ignore`` takes the written form for what no whole number can name."""
    assert not undeclared_numbers("<p>3.5 s</p>", [], ignore=frozenset({"3.5"}))


# ------------------------------------------------------------ verifying claims


def test_an_empty_literal_selector_verifies_nothing(root: Path) -> None:
    """``"" in body`` is true of every file: an empty literal used to pass."""
    verdict = verify(_claim("", method="literal"), root)
    assert not verdict.ok
    assert "selector" in verdict.detail


def test_a_boolean_value_is_not_a_count(root: Path) -> None:
    """``value: yes`` loads as True, and ``True == 1`` in Python."""
    one_line = root / "one"
    one_line.write_text("only\n", encoding="utf-8")
    assert not verify(_claim(True, path="one"), root).ok
    with pytest.raises(ValueError, match="whole number"):
        as_claim({"text": "one", "value": True, "source": {"path": "one", "method": "line_count"}})


def test_a_count_written_as_text_is_refused_at_load() -> None:
    """ "167" in quotes is a typo to name, not drift to re-cut."""
    with pytest.raises(ValueError, match="whole number"):
        as_claim({"text": "167", "value": "167", "source": {"path": "f", "method": "json_len"}})
    with pytest.raises(ValueError, match="unknown method"):
        as_claim({"text": "167", "value": 167, "source": {"path": "f", "method": "count"}})
    with pytest.raises(ValueError, match="needs a selector"):
        as_claim({"text": "x", "value": "x", "source": {"path": "f", "method": "literal"}})


def test_a_string_length_is_not_a_count(root: Path) -> None:
    """``{"kinds": "abcd"}`` holds no four kinds; its length is characters."""
    verdict = verify(_claim(4, method="json_key_len", selector="kinds", path="j.json"), root)
    assert not verdict.ok
    assert "no count" in verdict.detail


def test_a_claim_source_cannot_leave_the_root(
    root: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """An absolute path or ``..`` read any file the process could, whatever the root."""
    outside = tmp_path_factory.mktemp("outside") / "secret"
    outside.write_text("one\ntwo\n", encoding="utf-8")
    for path in (str(outside), f"../{outside.parent.name}/secret", "sub/../../f"):
        verdict = verify(_claim(2, path=path), root)
        assert not verdict.ok, path
        assert "leaves the root" in verdict.detail, path


def test_an_oversized_source_is_refused(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A claim pointed at a huge file is refused before it is read into memory."""
    monkeypatch.setattr(claims_mod, "MAX_SOURCE_BYTES", 4)
    verdict = verify(_claim(2), root)
    assert not verdict.ok
    assert "cap" in verdict.detail
