#!/usr/bin/env python3
"""
sprezzature-video: the FastAPI HTTP surface.

Module summary
--------------
Exposes the claim checker, the undeclared-number scan and the caption builder
over HTTP, so a CI job, an editor plugin or a build step in any language can
ask whether a film still tells the truth without shelling out to Python. Every
route calls the same library functions the command line calls, so the HTTP
answer and the terminal answer cannot disagree.

What ships here
---------------
- ``GET  /health``: a liveness probe.
- ``GET  /v1/methods``: the ways a claim's truth can be read out of the code.
- ``POST /v1/scan``: given a composition's HTML and the declared claims,
  return the numbers on screen that no claim accounts for.
- ``POST /v1/captions``: given narration lines, return a WebVTT document.
- ``POST /v1/verify``: given declared claims and a server-side root, check
  each one against the code.
- ``POST /v1/assets``: audit the asset tree of a server-side spec, read only.
- ``POST /v1/pitch``: problem, solution, secret sauce, on screen or in a voice.
- ``POST /v1/calque``: whether a second-language cut reads as a translation.
- ``POST /v1/prose``: the mechanical half of the writing charter, on a text.

Some operations stay off HTTP, each for a reason. ``poster`` returns a JPEG
written by ffmpeg on the server. ``assets --restore`` copies files on the
server. ``blame`` runs git over the history of the checkouts there. Each
reaches where the caller cannot see, which is a job for the command line run
where the files live.

What this can and cannot tell you
---------------------------------
``/v1/scan`` and ``/v1/captions`` are pure: everything they need arrives in the
request body. ``/v1/verify`` is not, and the difference matters — it reads
files under a root **on the server**, because a claim is only meaningful
against the repository it describes. Point it at a checkout the server can
see, or run the CLI where the code is.

Nothing here renders. Rendering needs a browser and tens of seconds; it lives
behind the renderer seam, not behind an HTTP request.

FastAPI and uvicorn are base dependencies since 2026-11-01, so there
is no extra to ask for::

    pip install 'sprezzature-video'

Then run the app with any ASGI server::

    uvicorn sprezzature_video.api:app --host 0.0.0.0 --port 8000

That serves the HTTP routes only. The MCP endpoint ``/mcp`` is mounted on this
app when :mod:`sprezzature_video.mcp` is imported, which this module never
does, so the bare app answers 404 there. For the routes and ``/mcp`` together,
on one port, run ``sprezzature-video-mcp`` (what the Docker image runs).

Usage example
-------------
>>> # curl -X POST localhost:8000/v1/scan \\
>>> #      -H 'content-type: application/json' \\
>>> #      -d '{"html": "<p>167 kinds, 960 tests</p>", "claims": []}'
>>> # Full OpenAPI docs at http://localhost:8000/docs

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

try:
    from fastapi import FastAPI, HTTPException
    from fastapi.responses import RedirectResponse
except ImportError as exc:  # pragma: no cover - dependency guard
    raise ImportError(
        "The FastAPI HTTP surface could not import fastapi, which is a base "
        "dependency since 2026-11-01 -- so this is a broken install rather "
        "than a missing extra. Reinstall with: "
        "pip install 'sprezzature-video'"
    ) from exc

from pydantic import BaseModel, Field

from sprezzature_video import __version__
from sprezzature_video import captions as captions_mod
from sprezzature_video import claims as claims_mod

app = FastAPI(
    title="sprezzature-video",
    # Read from the package, never typed: a literal here said 0.2.0 on /health
    # for the whole of 0.3.0.
    version=__version__,
    description=(
        "Check what a film says against the project it describes: verify declared "
        "claims, find numbers on screen that no claim accounts for, and build "
        "WebVTT from a narration script."
    ),
)


#: Largest text a request may carry, in characters. A composition is a page,
#: not a corpus; without a bound one request held the server's memory.
MAX_TEXT = 5_000_000


class SpecIn(BaseModel):
    """A film spec on the server, for the operations that read a whole film."""

    spec: str = Field(..., description="Path ON THE SERVER to the film's YAML spec.")


class AssetsIn(SpecIn):
    """The spec, the tree it renders from and the repository its sources live in."""

    tree: str = Field(..., description="The asset tree, on the server.")
    repo: str = Field(".", description="Root that tracked sources are relative to, on the server.")


class PitchIn(SpecIn):
    """The spec, the film's length, and optionally the language to listen to."""

    duration: float = Field(..., gt=0, description="The film's length in seconds.")
    voice: str = Field(
        "", description="Read the narration of this language instead of the text on screen."
    )


class CalqueIn(SpecIn):
    """The spec and the two languages to compare."""

    first: str = Field("en", alias="from", description="The language that was written first.")
    second: str = Field("fr", alias="to", description="The language to judge against it.")


class ProseIn(BaseModel):
    """A text to hold against the writing charter, one line per line."""

    text: str = Field(
        ..., max_length=MAX_TEXT, description="The text, lines separated by newlines."
    )
    lang: Literal["en", "fr"] = Field("en", description="Which charter to apply.")


class ClaimIn(BaseModel):
    """One declared claim, in the shape the YAML spec uses."""

    text: str = Field(..., description="The assertion exactly as it appears on screen.")
    value: int | str = Field(..., description="The asserted value: a count, or a quoted phrase.")
    source: dict[str, str] = Field(
        ...,
        description="Where its truth is read: path, method, and optionally selector.",
    )


class ScanIn(BaseModel):
    """A composition's markup and the claims that should account for its numbers."""

    html: str = Field(..., max_length=MAX_TEXT, description="The composition's HTML.")
    claims: list[ClaimIn] = Field(default_factory=list, description="The declared claims.")
    ignore: list[int | str] = Field(
        default_factory=list,
        description=(
            "Values legitimately on screen without being claims (a year, a version). "
            "A whole number exempts every way of writing it; a string such as "
            '"3.5" exempts that written form.'
        ),
    )


class VerifyIn(BaseModel):
    """Claims to check, and the server-side root their sources are relative to."""

    claims: list[ClaimIn] = Field(..., description="The declared claims.")
    root: str = Field(..., description="Directory on the SERVER that claim paths resolve against.")


class LineIn(BaseModel):
    """One narration line. Either ``audio`` or ``duration`` must be given."""

    start: float = Field(..., description="Start time in the film, in seconds.")
    text: str = Field(..., description="The line, as it was given to the voice.")
    audio: str | None = Field(None, description="Server-side path to the synthesized file.")
    duration: float | None = Field(None, description="Length in seconds, when there is no audio.")


class CaptionsIn(BaseModel):
    """Narration lines for one language of one film."""

    lines: list[LineIn] = Field(..., description="The narration lines, in order.")
    translated: bool = Field(
        False,
        description="True for a track in a different language from the audio: voice tags are omitted.",
    )


#: When set, every server-side path a request names (a root, a spec, a tree,
#: a repository, a narration file) has to lie under this directory. The
#: compose file sets it to the mounted ``/work``. Unset, the server reads what
#: its user can read, which is right for a server on 127.0.0.1 and wrong for
#: one on 0.0.0.0.
CONFINE_ENV = "SPREZZATURE_VIDEO_ROOT"


def _confined(path: str) -> str:
    """
    *path*, refused with 403 when it lies outside :data:`CONFINE_ENV`.

    Raises
    ------
    HTTPException
        403 when the variable is set and *path*, resolved, is not under it.
    """
    import os
    from pathlib import Path

    fence = os.environ.get(CONFINE_ENV)
    if fence and not Path(path).resolve().is_relative_to(Path(fence).resolve()):
        raise HTTPException(status_code=403, detail=f"{path} is outside {CONFINE_ENV}={fence}")
    return path


def _declared(claims: list[ClaimIn]) -> list[claims_mod.Claim]:
    """
    Build library claims from the request body.

    Raises
    ------
    HTTPException
        400 when a ``source`` lacks ``path`` or ``method``, or when the claim
        does not load (unknown method, empty selector, a value whose type does
        not fit the method). ``source`` is typed as a plain mapping, so
        validation lets that through and it used to surface as a 500, which
        says the server broke when the caller did.
    """
    try:
        return [claims_mod.as_claim(c.model_dump()) for c in claims]
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=f"a claim source lacks {exc}") from exc
    except ValueError as exc:
        # An unknown method, an empty selector, a count written as text: the
        # loader refuses them by name since 0.5.2, and the caller wrote them.
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get(
    "/health",
    tags=["meta"],
    operation_id="health",
    summary="Check that this film-checking server is up",
)
def health() -> dict[str, str]:
    """Liveness probe. Returns the package name and version."""
    return {"status": "ok", "service": "sprezzature-video", "version": app.version}


@app.get(
    "/v1/methods",
    tags=["meta"],
    operation_id="list_methods",
    summary="List the ways a claim's truth can be read from the code",
)
def list_methods() -> dict[str, Any]:
    """Describe each claim-source method and what it reads."""
    return {
        "methods": {
            "json_len": "length of a top-level JSON array",
            "json_key_len": "length of the value at `selector` in a JSON object",
            "regex_count": "number of matches of `selector` in the file",
            "line_count": "number of non-blank lines",
            "literal": "the file contains `selector` verbatim",
        }
    }


@app.post(
    "/v1/scan",
    tags=["actions"],
    operation_id="scan_composition",
    summary="Find numbers on screen that no claim accounts for",
)
def scan_composition(body: ScanIn) -> dict[str, Any]:
    """
    Read a composition's visible text and report unaccounted numbers.

    Pure: everything needed is in the request. Stylesheet and script contents
    are excluded, because a keyframe percentage is not a claim about a project.
    """
    declared = _declared(body.claims)
    if not claims_mod.visible_text(body.html):
        raise HTTPException(status_code=400, detail="no visible text — nothing was scanned")
    found = claims_mod.undeclared_numbers(body.html, declared, ignore=frozenset(body.ignore))
    return {
        "undeclared": [{"written": u.written, "context": u.context} for u in found],
        "count": len(found),
        "ok": not found,
    }


@app.post(
    "/v1/verify",
    tags=["actions"],
    operation_id="verify_claims",
    summary="Verify declared claims against the code on this server",
)
def verify_claims(body: VerifyIn) -> dict[str, Any]:
    """
    Check each claim against files under *root*, on this server.

    Raises
    ------
    HTTPException
        400 when no claims are supplied. An empty list would otherwise return
        "all claims hold", which reads exactly like a film that checks out.
    """
    if not body.claims:
        raise HTTPException(status_code=400, detail="no claims supplied — nothing would be checked")
    declared = _declared(body.claims)
    verdicts = claims_mod.verify_all(declared, _confined(body.root))
    return {
        "verdicts": [
            {"text": v.claim.text, "ok": v.ok, "actual": v.actual, "detail": v.detail}
            for v in verdicts
        ],
        "held": sum(1 for v in verdicts if v.ok),
        "total": len(verdicts),
        "ok": all(v.ok for v in verdicts),
    }


@app.post(
    "/v1/captions",
    tags=["actions"],
    operation_id="build_captions",
    summary="Build a WebVTT track from narration lines",
)
def build_captions(body: CaptionsIn) -> dict[str, str]:
    """
    Return a WebVTT document for one language of one film.

    Raises
    ------
    HTTPException
        400 when there is no line, when a line has neither audio nor an
        explicit duration (its timing is unknown, and a zero-length cue is
        never painted), or when its audio file is absent or is not audio.
    """
    from pathlib import Path

    lines = [
        captions_mod.Spoken(
            start=line.start,
            text=line.text,
            audio=Path(_confined(line.audio)) if line.audio else None,
            duration=line.duration,
        )
        for line in body.lines
    ]
    try:
        return {"vtt": captions_mod.write(lines, translated=body.translated)}
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _load(path: str) -> Any:
    """Load a server-side spec, or answer 400 naming what is wrong with it."""
    import yaml

    from sprezzature_video import spec as spec_mod

    try:
        return spec_mod.load(_confined(path))
    except OSError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(
            status_code=400, detail=f"{path}: not a usable film spec: missing key {exc}"
        ) from exc
    except (ValueError, TypeError, AttributeError, yaml.YAMLError) as exc:
        raise HTTPException(
            status_code=400, detail=f"{path}: not a usable film spec: {exc}"
        ) from exc


@app.post(
    "/v1/assets",
    tags=["actions"],
    operation_id="audit_assets",
    summary="Say whether a film can be rendered again from a clone",
)
def audit_assets(body: AssetsIn) -> dict[str, Any]:
    """
    Audit a film's asset tree on this server: tracked, derived or sole.

    Read only. ``--restore`` writes files and stays on the command line.

    Raises
    ------
    HTTPException
        400 when the spec does not load or declares no assets: "0/0 in hand"
        would read as a film that can be rebuilt. 403 when the tree, the
        repository or any path an asset names, resolved, lies outside
        :data:`CONFINE_ENV`.
    """
    from sprezzature_video import assets as assets_mod

    film = _load(body.spec)
    if not film.ledger.assets:
        raise HTTPException(status_code=400, detail="no assets declared — nothing was audited")
    tree, repo = _confined(body.tree), _confined(body.repo)
    # Each asset's own paths too: a ``rel`` or ``source`` with ``..`` climbed
    # out of the fence, and the verdict told whether a file existed there.
    for asset in film.ledger.assets:
        _confined(str(Path(tree) / asset.rel))
        if asset.source:
            _confined(str(Path(repo) / asset.source))
    verdicts = film.ledger.audit(tree, repo)
    return {
        "verdicts": [
            {"rel": v.asset.rel, "state": v.state.value, "ok": v.ok, "detail": v.detail}
            for v in verdicts
        ],
        "report": assets_mod.report(verdicts),
        "held": sum(1 for v in verdicts if v.ok),
        "total": len(verdicts),
        "ok": all(v.ok for v in verdicts),
    }


@app.post(
    "/v1/pitch",
    tags=["actions"],
    operation_id="check_pitch",
    summary="Check a film states its problem, solution and secret sauce in order",
)
def check_pitch(body: PitchIn) -> dict[str, Any]:
    """
    Guy KAWASAKI's order, on screen or, with ``voice``, in that narration.

    Raises
    ------
    HTTPException
        400 when the spec does not load, has no narration in ``voice``, or
        when the duration is not finite.
    """
    from sprezzature_video import pitch as pitch_mod

    film = _load(body.spec)
    try:
        report = pitch_mod.from_film(film, body.duration, voice=body.voice)
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc.args[0])) from exc
    return {
        "film": report.film,
        "findings": list(report.findings),
        "beats": {
            name: {"start": beat.start, "text": beat.text, "source": beat.source}
            for name, beat in report.beats.items()
        },
        "ok": report.ok,
    }


@app.post(
    "/v1/calque",
    tags=["actions"],
    operation_id="check_calque",
    summary="Flag a second-language cut that reads as a translation of the first",
)
def check_calque(body: CalqueIn) -> dict[str, Any]:
    """
    A suspicion, never a verdict: the positions where both cuts line up.

    Raises
    ------
    HTTPException
        400 when the spec does not load, lacks either language, or has no
        line in one of them.
    """
    from sprezzature_video import calque as calque_mod

    film = _load(body.spec)
    try:
        report = calque_mod.compare_spec(film, languages=(body.first, body.second))
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc.args[0])) from exc
    return {
        "score": report.score,
        "threshold": calque_mod.CALQUE_SCORE,
        "suspected": report.suspected,
        "report": report.report(),
    }


@app.post(
    "/v1/prose",
    tags=["actions"],
    operation_id="check_prose",
    summary="Hold a film's text against the writing charter",
)
def check_prose(body: ProseIn) -> dict[str, Any]:
    """
    The mechanical half of the charter: one finding list over every line.

    Pure: the text arrives in the request. Modals and reflex antitheses are
    counted, never failed on, exactly as ``prose`` prints them.
    """
    from sprezzature_video import charter

    result = charter.measure_text(body.text, body.lang)
    return {
        "findings": [str(f) for f in result["findings"]],
        "antithesis": result["antithesis"],
        "modals": result["modals"],
        "lines": result["lines"],
        "ok": not result["findings"],
    }


@app.get("/docs-redirect", include_in_schema=False)
def docs_redirect() -> RedirectResponse:
    """Send a bare visitor to the interactive documentation."""
    return RedirectResponse(url="/docs")
