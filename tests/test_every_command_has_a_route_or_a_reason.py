"""
Each judging command of the command line has a route, and so an MCP tool, or
a written reason not to.

Until 0.5.2 the asset audit, ``pitch``, ``calque`` and ``prose`` had no route
and the README said so without saying why. An agent reaching this package over
MCP could check a number and could not ask whether the film explains itself,
which is the question an agent drafting a film asks most.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

from pathlib import Path

import pytest
from click.testing import CliRunner

from sprezzature_video import charter, load
from sprezzature_video import pitch as pitch_mod
from sprezzature_video.cli import main

#: Command name to the MCP tool (the route's operation id) that answers it.
ROUTED = {
    "verify": "verify_claims",
    "scan": "scan_composition",
    "captions": "build_captions",
    "assets": "audit_assets",
    "pitch": "check_pitch",
    "calque": "check_calque",
    "prose": "check_prose",
}

#: Commands that stay off HTTP, each with the reason the API docstring gives.
NOT_ROUTED = {
    "poster": "writes a JPEG on the server through ffmpeg",
    "blame": "runs git over the history of checkouts on the server",
    "skill": "installs files for the agent on the machine that runs it",
}

SPEC = """
name: demo
scenes:
  - {text: "Light grey on white reads fine. To whoever picked it.", start: 5.0}
  - {text: "It redraws the chart the way that eye sees it.", start: 20.0}
  - {text: "Hue goes, saturation goes, and lightness is what holds.", start: 40.0}
pitch: {problem: [0], solution: [1], magic: [2]}
narration:
  en:
    - {start: 6.0, text: "Light grey on white reads fine. At your desk.", duration: 4.0}
    - {start: 21.0, text: "So it redraws the picture the way that eye sees it.", duration: 4.0}
  fr:
    - {start: 6.0, text: "Du gris clair sur du blanc se lit bien. A votre bureau.", duration: 4.0}
    - {start: 21.0, text: "Il redessine donc l'image comme cet oeil la voit.", duration: 4.0}
assets:
  - {rel: logo.png, provenance: tracked, source: logo.png}
"""


@pytest.fixture()
def client():  # type: ignore[no-untyped-def]
    from fastapi.testclient import TestClient

    from sprezzature_video.api import app

    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture()
def spec(tmp_path: Path) -> Path:
    doc = tmp_path / "film.yaml"
    doc.write_text(SPEC, encoding="utf-8")
    (tmp_path / "logo.png").write_bytes(b"logo")
    return doc


def test_every_command_is_routed_or_exempt(client) -> None:  # type: ignore[no-untyped-def]
    commands = set(main.commands)
    assert commands == set(ROUTED) | set(NOT_ROUTED), commands ^ (set(ROUTED) | set(NOT_ROUTED))
    operations = {
        spec["operationId"]
        for methods in client.get("/openapi.json").json()["paths"].values()
        for spec in methods.values()
    }
    missing = {c: op for c, op in ROUTED.items() if op not in operations}
    assert not missing, missing


def test_the_assets_route_is_the_command(client, spec: Path) -> None:  # type: ignore[no-untyped-def]
    body = {"spec": str(spec), "tree": str(spec.parent / "tree"), "repo": str(spec.parent)}
    answer = client.post("/v1/assets", json=body).json()
    assert answer["ok"] is False
    assert [v["state"] for v in answer["verdicts"]] == ["restorable"]
    cli = CliRunner().invoke(
        main, ["assets", str(spec), "--tree", body["tree"], "--repo", body["repo"]]
    )
    assert cli.exit_code == 1
    assert answer["report"][0] in cli.output


def test_the_pitch_route_is_the_command(client, spec: Path) -> None:  # type: ignore[no-untyped-def]
    for voice in ("", "en"):
        answer = client.post(
            "/v1/pitch", json={"spec": str(spec), "duration": 60, "voice": voice}
        ).json()
        direct = pitch_mod.from_film(load(spec), 60, voice=voice)
        assert answer["findings"] == direct.findings
        assert answer["ok"] is direct.ok
    absent = client.post("/v1/pitch", json={"spec": str(spec), "duration": 60, "voice": "de"})
    assert absent.status_code == 400
    assert client.post("/v1/pitch", json={"spec": str(spec), "duration": 0}).status_code == 422


def test_the_calque_route_is_the_command(client, spec: Path) -> None:  # type: ignore[no-untyped-def]
    answer = client.post("/v1/calque", json={"spec": str(spec), "from": "en", "to": "fr"}).json()
    code = CliRunner().invoke(main, ["calque", str(spec)]).exit_code
    assert code == (1 if answer["suspected"] else 0)
    assert client.post("/v1/calque", json={"spec": str(spec), "to": "de"}).status_code == 400


def test_the_prose_route_is_the_command(client) -> None:  # type: ignore[no-untyped-def]
    text = "It is fast — and it is free.\n\nNot slow, but fast."
    answer = client.post("/v1/prose", json={"text": text, "lang": "en"}).json()
    assert answer["findings"] == [str(f) for f in charter.measure_text(text, "en")["findings"]]
    assert answer["findings"], "the fixture was meant to hold a finding"


def test_a_spec_the_server_cannot_load_is_a_400(client, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    assert (
        client.post(
            "/v1/pitch", json={"spec": str(tmp_path / "no.yaml"), "duration": 1}
        ).status_code
        == 400
    )
    bad = tmp_path / "bad.yaml"
    bad.write_text("- a list\n", encoding="utf-8")
    assert client.post("/v1/calque", json={"spec": str(bad)}).status_code == 400


def test_what_the_caller_got_wrong_is_never_a_500(client, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    """Each of these answered 500, which says the server broke."""
    spec = tmp_path / "film.yaml"
    line = "{start: 0, text: hi, duration: 1}"
    spec.write_text(f"narration:\n  en: [{line}]\n  fr: []\n", encoding="utf-8")
    noise = tmp_path / "noise.wav"
    noise.write_text("not a sound", encoding="utf-8")
    json_type = {"content-type": "application/json"}
    answers = {
        "an empty cut": client.post("/v1/calque", json={"spec": str(spec)}),
        "an endless film": client.post(
            "/v1/pitch", content=f'{{"spec": "{spec}", "duration": Infinity}}', headers=json_type
        ),
        "a folder as the spec": client.post(
            "/v1/pitch", json={"spec": str(tmp_path), "duration": 1}
        ),
        "a text file as the audio": client.post(
            "/v1/captions", json={"lines": [{"start": 0, "text": "hi", "audio": str(noise)}]}
        ),
        "no line at all": client.post("/v1/captions", json={"lines": []}),
    }
    assert {what: a.status_code for what, a in answers.items()} == dict.fromkeys(answers, 400)


def test_the_scan_route_takes_written_exemptions(client) -> None:  # type: ignore[no-untyped-def]
    body = {"html": "<p>3.5 s in 2026</p>", "ignore": ["3.5", 2026]}
    assert client.post("/v1/scan", json=body).json()["ok"] is True
    assert client.post("/v1/scan", json={"html": "<script>1</script>"}).status_code == 400


def test_a_confined_server_reads_nothing_outside_its_root(  # type: ignore[no-untyped-def]
    client, spec: Path, tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With the fence set, a root, a spec or an audio file outside it is a 403."""
    elsewhere = tmp_path_factory.mktemp("elsewhere")
    monkeypatch.setenv("SPREZZATURE_VIDEO_ROOT", str(spec.parent))
    claim = {"text": "2", "value": 2, "source": {"path": "film.yaml", "method": "line_count"}}
    assert (
        client.post("/v1/verify", json={"claims": [claim], "root": str(elsewhere)}).status_code
        == 403
    )
    assert (
        client.post("/v1/verify", json={"claims": [claim], "root": str(spec.parent)}).status_code
        == 200
    )
    assert client.post("/v1/calque", json={"spec": str(elsewhere / "x.yaml")}).status_code == 403
    line = {"start": 0, "text": "hi", "audio": str(elsewhere / "a.wav")}
    assert client.post("/v1/captions", json={"lines": [line]}).status_code == 403
