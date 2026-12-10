"""A server reachable from other machines must name the directory it may read.

Without ``SPREZZATURE_VIDEO_ROOT``, a request reads whatever the server's user
can read. That is fine on 127.0.0.1 and an open file oracle on 0.0.0.0, so
the server now refuses to bind a public interface without the fence
(decided 2026-12-10).
"""

from __future__ import annotations

from pathlib import Path

import pytest
import uvicorn

from sprezzature_video import mcp


@pytest.fixture
def started(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Record the host uvicorn would have bound, without binding it."""
    hosts: list[str] = []
    monkeypatch.setattr(uvicorn, "run", lambda app, host, port, workers: hosts.append(host))
    return hosts


@pytest.mark.parametrize("host", ["0.0.0.0", "::", "192.168.1.20", "example.org"])
def test_a_public_bind_without_a_fence_is_refused(
    host: str, started: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("SPREZZATURE_VIDEO_ROOT", raising=False)
    with pytest.raises(SystemExit) as stop:
        mcp.main(["--host", host])
    assert stop.value.code == 2
    assert started == []


@pytest.mark.parametrize("host", ["127.0.0.1", "::1", "localhost"])
def test_a_loopback_bind_needs_no_fence(
    host: str, started: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("SPREZZATURE_VIDEO_ROOT", raising=False)
    assert mcp.main(["--host", host]) == 0
    assert started == [host]


def test_a_public_bind_with_a_fence_starts(
    started: list[str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("SPREZZATURE_VIDEO_ROOT", str(tmp_path))
    assert mcp.main(["--host", "0.0.0.0"]) == 0
    assert started == ["0.0.0.0"]
