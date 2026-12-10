"""
A spec names paths and indices, and each one used to be trusted.

``restore`` is the one place this package writes a file, so where it writes
is bounded. The other cases are typos a reader makes every week, and each
was judged as if it were the film: a pitch index one past the end read as a
silent scene at 0.0 s, and -1 as the last scene.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

from pathlib import Path

import pytest

from sprezzature_video import Asset, AssetLedger, Provenance, State, load


def test_an_absolute_asset_path_is_refused() -> None:
    """``Path(tree) / "/etc/hosts"`` is ``/etc/hosts``: the root was ignored."""
    with pytest.raises(ValueError, match="relative"):
        Asset(rel="/etc/hosts", provenance=Provenance.SOLE, why="x")
    with pytest.raises(ValueError, match="relative"):
        Asset(rel="logo.png", provenance=Provenance.TRACKED, source="/etc/hosts")


def test_restore_never_writes_outside_the_tree_and_the_repo(tmp_path: Path) -> None:
    """A ``rel`` climbing past the repository is refused before any copy."""
    repo = tmp_path / "repo"
    tree = repo / "film"
    tree.mkdir(parents=True)
    (repo / "logo.png").write_bytes(b"logo")
    ledger = AssetLedger(
        [
            Asset(rel="first.png", provenance=Provenance.TRACKED, source="logo.png"),
            Asset(rel="../../escaped.png", provenance=Provenance.TRACKED, source="logo.png"),
        ]
    )
    with pytest.raises(ValueError, match="outside"):
        ledger.restore(tree, repo)
    assert not (tmp_path / "escaped.png").exists()
    # Checked for every entry first: the legitimate one was not copied either.
    assert not (tree / "first.png").exists()


def test_a_tree_may_reach_its_logo_one_level_up(tmp_path: Path) -> None:
    """``../logo.png`` from a tree inside the repository is a real spec's layout."""
    repo = tmp_path
    tree = repo / "assets" / "film"
    tree.mkdir(parents=True)
    (repo / "logo.png").write_bytes(b"logo")
    ledger = AssetLedger(
        [Asset(rel="../logo.png", provenance=Provenance.TRACKED, source="logo.png")]
    )
    assert ledger.restore(tree, repo) == ["restored ../logo.png <- logo.png"]
    assert [v.state for v in ledger.audit(tree, repo)] == [State.OK]


def test_a_tracked_asset_without_source_is_its_own_path(tmp_path: Path) -> None:
    """No ``source`` compared the file with the repository directory itself."""
    (tmp_path / "tree" / "img").mkdir(parents=True)
    (tmp_path / "img").mkdir()
    for root in (tmp_path / "tree", tmp_path):
        (root / "img" / "logo.png").write_bytes(b"same")
    asset = Asset(rel="img/logo.png", provenance=Provenance.TRACKED)
    assert asset.source == "img/logo.png"
    assert [v.state for v in AssetLedger([asset]).audit(tmp_path / "tree", tmp_path)] == [State.OK]


@pytest.mark.parametrize("index", [2, -1])
def test_a_pitch_index_names_a_scene_of_the_spec(tmp_path: Path, index: int) -> None:
    """One past the end, or -1, is a typo to name, not a scene to judge."""
    spec = tmp_path / "film.yaml"
    spec.write_text(
        "scenes:\n"
        "  - {text: 'A problem.', start: 0.0}\n"
        "  - {text: 'A solution.', start: 4.0}\n"
        f"pitch:\n  problem: [0]\n  magic: [{index}]\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="numbered from 0"):
        load(spec)
