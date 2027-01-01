"""
``blame`` dates a false claim: the last commit where it held, the first where
it failed, read off the history of its source with no checkout. The history
is a real git repository built in the test.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from sprezzature_video.blame import blame
from sprezzature_video.claims import Claim, ClaimSource


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


@pytest.fixture()
def root(tmp_path: Path) -> Path:
    repo = tmp_path / "brick"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "t@example.org")
    _git(repo, "config", "user.name", "t")
    for n, message in ((3, "three kinds"), (4, "a fourth kind"), (5, "a fifth kind")):
        (repo / "kinds.json").write_text(json.dumps(list(range(n))))
        _git(repo, "add", "kinds.json")
        _git(repo, "commit", "-q", "-m", message)
    (repo / "README.md").write_text("unrelated")
    _git(repo, "add", "README.md")
    _git(repo, "commit", "-q", "-m", "docs")
    return tmp_path


def claim(value: int) -> Claim:
    return Claim(f"{value} kinds.", value, ClaimSource("brick/kinds.json", "json_len"))


def test_a_claim_that_holds_is_left_alone(root: Path) -> None:
    assert blame(claim(5), root).holds_now


def test_a_stale_claim_names_when_it_held_and_what_broke_it(root: Path) -> None:
    b = blame(claim(4), root)
    assert not b.holds_now
    assert b.broke_at.subject == "a fifth kind" and b.broke_at.actual == 5
    assert b.held_at.subject == "a fourth kind"
    assert b.read == 2  # the docs commit never touched the source
    assert "false since" in b.sentence


def test_a_claim_true_in_no_version_says_so(root: Path) -> None:
    b = blame(claim(9), root)
    assert b.held_at is None and b.read == 3
    assert "never held" in b.sentence


def test_a_renamed_source_is_followed(root: Path) -> None:
    repo = root / "brick"
    _git(repo, "mv", "kinds.json", "catalogue.json")
    _git(repo, "commit", "-q", "-m", "rename")
    moved = Claim("3 kinds.", 3, ClaimSource("brick/catalogue.json", "json_len"))
    b = blame(moved, root)
    assert b.held_at is not None and b.held_at.subject == "three kinds"
