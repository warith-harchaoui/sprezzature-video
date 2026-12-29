"""
The CLI contract of lot 7 (2026-12-28), held by running the commands.

Standard output carries the result alone; ``--json`` prints one envelope
``{"ok", "data", "error"}`` where ``ok`` says the check ran and ``data``
holds its verdict; a check that cannot run exits 2 with one stderr line;
Ctrl-C exits 130; a bug keeps its traceback.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import json
from pathlib import Path

import click
import pytest
from click.testing import CliRunner

from sprezzature_video import claims as claims_mod
from sprezzature_video.cli import main

PAGE = "<p>Ten tools, 167 charts.</p>"


@pytest.fixture
def page(tmp_path: Path) -> Path:
    path = tmp_path / "index.html"
    path.write_text(PAGE, encoding="utf-8")
    return path


def _raise(exc: BaseException):
    def boom(*_args: object, **_kwargs: object) -> None:
        raise exc

    return boom


def test_a_json_check_prints_one_successful_envelope(page: Path) -> None:
    result = CliRunner().invoke(main, ["scan", str(page), "--json"])
    assert result.exit_code == 1  # numbers no claim accounts for: an answer
    envelope = json.loads(result.stdout)
    assert envelope["ok"] is True and envelope["error"] is None
    assert envelope["data"]["count"] == 1
    assert envelope["data"]["undeclared"][0]["written"] == "167"


def test_prose_answers_in_json_too(tmp_path: Path) -> None:
    text = tmp_path / "t.txt"
    text.write_text("One plain line.\n", encoding="utf-8")
    result = CliRunner().invoke(main, ["prose", str(text), "--json"])
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["data"]["lines"] == 1


def test_a_check_that_cannot_run_fails_with_an_envelope_and_exit_2(tmp_path: Path) -> None:
    spec = tmp_path / "film.yaml"
    spec.write_text("name: empty\n", encoding="utf-8")
    result = CliRunner().invoke(main, ["assets", str(spec), "--tree", str(tmp_path), "--json"])
    assert result.exit_code == 2
    envelope = json.loads(result.stdout)
    assert envelope["ok"] is False and envelope["data"] is None
    assert "nothing was audited" in envelope["error"]["message"]
    assert len(result.stderr.strip().splitlines()) == 1


def test_an_anticipated_failure_is_one_line(page: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(claims_mod, "undeclared_numbers", _raise(OSError("disk gone")))
    result = CliRunner().invoke(main, ["scan", str(page), "--json"])
    assert result.exit_code == 2
    assert json.loads(result.stdout)["error"] == {"type": "OSError", "message": "disk gone"}
    assert result.stderr.strip().splitlines() == ["Error: OSError: disk gone"]


def test_stdout_carries_the_result_and_nothing_else(page: Path) -> None:
    result = CliRunner().invoke(main, ["scan", str(page), "--json"])
    json.loads(result.stdout)  # one document, no report line around it
    assert result.stderr == ""


def test_ctrl_c_exits_130(page: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(claims_mod, "undeclared_numbers", _raise(KeyboardInterrupt()))
    result = CliRunner().invoke(main, ["scan", str(page)])
    assert result.exit_code == 130


def test_a_bug_keeps_its_traceback(page: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(claims_mod, "undeclared_numbers", _raise(ZeroDivisionError("bug")))
    result = CliRunner().invoke(main, ["scan", str(page)])
    assert isinstance(result.exception, ZeroDivisionError)


def test_no_format_option_offers_json() -> None:
    """JSON has one door, --json: no `--format` choice may name it."""
    for command in main.commands.values():
        for param in command.params:
            if "--format" in getattr(param, "opts", []) and isinstance(param.type, click.Choice):
                assert "json" not in param.type.choices, command.name
