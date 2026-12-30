"""
A path that resolves outside its root is refused, however it was spelled.

Found on 2026-12-30. The claim reader refused ``/etc/passwd`` and ``..``,
but not a symbolic link inside the root that points out of it, so a
``literal`` claim on ``/v1/verify`` told whether any file the server could
read held a given string. The asset audit on ``/v1/assets`` let an asset's
``rel`` or ``source`` climb out of the fence with ``..``: its verdict told
whether a file existed there, or matched another.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from sprezzature_video import claims as claims_mod


@pytest.fixture()
def fenced(tmp_path: Path) -> tuple[Path, Path]:
    """A root holding a link to a secret that lies outside it."""
    root = tmp_path / "root"
    root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    secret = outside / "secret.txt"
    secret.write_text("SECRET-TOKEN\n", encoding="utf-8")
    (root / "leak.txt").symlink_to(secret)
    (root / "door").symlink_to(outside, target_is_directory=True)
    return root, secret


@pytest.mark.parametrize("rel", ["leak.txt", "door/secret.txt"])
def test_a_link_out_of_the_root_is_refused(fenced: tuple[Path, Path], rel: str) -> None:
    root, _ = fenced
    source = claims_mod.ClaimSource(path=rel, method="literal", selector="SECRET-TOKEN")
    with pytest.raises(ValueError, match="leaves the root"):
        claims_mod.read_actual(source, root)


def test_a_link_that_stays_inside_still_reads(tmp_path: Path) -> None:
    (tmp_path / "real.txt").write_text("a\nb\n", encoding="utf-8")
    (tmp_path / "alias.txt").symlink_to(tmp_path / "real.txt")
    source = claims_mod.ClaimSource(path="alias.txt", method="line_count")
    assert claims_mod.read_actual(source, tmp_path) == 2


@pytest.fixture()
def client():  # type: ignore[no-untyped-def]
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from sprezzature_video.api import app

    return TestClient(app)


def test_the_verify_route_is_no_oracle_through_a_link(  # type: ignore[no-untyped-def]
    client, fenced: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    root, _ = fenced
    monkeypatch.setenv("SPREZZATURE_VIDEO_ROOT", str(root))
    claim = {
        "text": "SECRET-TOKEN",
        "value": "SECRET-TOKEN",
        "source": {"path": "leak.txt", "method": "literal", "selector": "SECRET-TOKEN"},
    }
    answer = client.post("/v1/verify", json={"claims": [claim], "root": str(root)}).json()
    assert answer["ok"] is False
    assert "leaves the root" in answer["verdicts"][0]["detail"]


@pytest.mark.parametrize(
    "asset",
    [
        "{rel: ../outside/secret.txt, provenance: sole, why: drawn by hand}",
        "{rel: logo.png, provenance: tracked, source: ../outside/secret.txt}",
    ],
)
def test_the_assets_route_reads_nothing_past_the_fence(  # type: ignore[no-untyped-def]
    client, fenced: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch, asset: str
) -> None:
    root, _ = fenced
    spec = root / "film.yaml"
    spec.write_text(f"name: demo\nassets:\n  - {asset}\n", encoding="utf-8")
    monkeypatch.setenv("SPREZZATURE_VIDEO_ROOT", str(root))
    body = {"spec": str(spec), "tree": str(root), "repo": str(root)}
    assert client.post("/v1/assets", json=body).status_code == 403
