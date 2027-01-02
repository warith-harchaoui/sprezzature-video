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
from click.testing import CliRunner

from sprezzature_video.blame import blame
from sprezzature_video.claims import Claim, ClaimSource
from sprezzature_video.cli import main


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


def test_a_source_with_an_accented_name_is_dated(root: Path) -> None:
    """git quotes such a path by default, and every version then read as absent."""
    repo = root / "brick"
    for n, message in ((4, "quatre"), (5, "cinq")):
        (repo / "modèles d'été.json").write_text(json.dumps(list(range(n))))
        _git(repo, "add", ".")
        _git(repo, "commit", "-q", "-m", message)
    b = blame(Claim("4 kinds.", 4, ClaimSource("brick/modèles d'été.json", "json_len")), root)
    assert b.held_at is not None and b.held_at.subject == "quatre"
    assert b.broke_at is not None and b.broke_at.actual == 5


def test_an_edit_not_committed_yet_is_named_as_such(root: Path) -> None:
    """The last commit holds the claim, so "never held" was false."""
    (root / "brick" / "kinds.json").write_text(json.dumps(list(range(6))))
    b = blame(claim(5), root)
    assert not b.holds_now and b.held_at is not None and b.broke_at is None
    assert "never held" not in b.sentence
    assert b.held_at.commit[:8] in b.sentence and "not committed" in b.sentence


def test_a_source_no_commit_holds_is_not_a_claim_that_never_held(root: Path) -> None:
    (root / "brick" / "new.json").write_text("[1]")
    b = blame(Claim("2 kinds.", 2, ClaimSource("brick/new.json", "json_len")), root)
    assert b.read == 0
    assert "never held" not in b.sentence and "no commit" in b.sentence


def test_a_quote_that_left_its_source_is_not_said_to_be_none(root: Path) -> None:
    """A ``literal`` claim has no count to print once its phrase is gone."""
    repo = root / "brick"
    for text in ("30 laws", "33 laws"):
        (repo / "laws.md").write_text(text)
        _git(repo, "add", "laws.md")
        _git(repo, "commit", "-q", "-m", text)
    b = blame(Claim("30 laws", "30 laws", ClaimSource("brick/laws.md", "literal", "30 laws")), root)
    assert b.broke_at is not None and b.broke_at.subject == "33 laws"
    assert "None" not in b.sentence


def test_a_source_outside_the_root_cannot_be_dated_and_exits_2(tmp_path: Path) -> None:
    """Exit 1 says the claim is false today; here nothing was read."""
    spec = tmp_path / "film.yaml"
    spec.write_text(
        'claims: [{text: "4", value: 4, source: {path: ../x.json, method: json_len}}]\n',
        encoding="utf-8",
    )
    result = CliRunner().invoke(main, ["blame", str(spec), "--root", str(tmp_path)])
    assert result.exit_code == 2, result.output
    assert "leaves the root" in result.stderr
