"""
An asset path that names a directory gets its own verdict, not a traceback.

Found on 2026-12-30: a ``rel`` naming a folder of the tree (a typo, or a
whole ``fonts/`` declared as one asset) reached the digest of a TRACKED
asset and raised ``IsADirectoryError``, which took down the whole audit; a
DERIVED or SOLE one read as "present", though no film renders from a folder.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from sprezzature_video import Asset, AssetLedger, Provenance, State
from sprezzature_video.assets import report


@pytest.fixture()
def tree(tmp_path: Path) -> Path:
    (tmp_path / "repo" / "fonts").mkdir(parents=True)
    (tmp_path / "repo" / "logo.png").write_bytes(b"logo")
    (tmp_path / "tree" / "fonts").mkdir(parents=True)
    (tmp_path / "tree" / "logo.png").mkdir()
    return tmp_path


@pytest.mark.parametrize(
    "asset",
    [
        Asset("logo.png", Provenance.TRACKED),
        Asset("fonts", Provenance.TRACKED),
        Asset("fonts", Provenance.DERIVED, recipe="make fonts"),
        Asset("fonts", Provenance.SOLE, why="drawn by hand"),
        Asset("ok.png", Provenance.TRACKED, source="fonts"),
    ],
    ids=["copy-is-dir", "both-dirs", "derived", "sole", "source-is-dir"],
)
def test_a_directory_is_reported_as_not_a_file(tree: Path, asset: Asset) -> None:
    if asset.rel == "ok.png":
        (tree / "tree" / "ok.png").write_bytes(b"logo")
    (verdict,) = AssetLedger([asset]).audit(tree / "tree", tree / "repo")
    assert verdict.state is State.NOT_A_FILE
    assert not verdict.ok
    assert any("not-a-file" in line for line in report([verdict]))


def test_one_directory_does_not_hide_the_other_verdicts(tree: Path) -> None:
    (tree / "tree" / "fine.png").write_bytes(b"logo")
    ledger = AssetLedger(
        [
            Asset("logo.png", Provenance.TRACKED),
            Asset("fine.png", Provenance.TRACKED, source="logo.png"),
        ]
    )
    states = [v.state for v in ledger.audit(tree / "tree", tree / "repo")]
    assert states == [State.NOT_A_FILE, State.OK]
