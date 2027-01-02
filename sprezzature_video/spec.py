#!/usr/bin/env python3
"""
A film as a reviewable text file.

The claims a film makes, the assets it renders from and the lines it speaks all
have to live somewhere a person can read and a reviewer can diff. A Python
literal buried in a generator is none of those things: the four films this
package generalises kept their claims inside a 707-line script, which is
exactly why "127" survived a catalogue growing to 167 — nobody opens a
generator to re-read its strings.

So a spec is YAML, like `assets/*.yaml` everywhere else in the suite, and it
holds the three things that go stale:

``claims``
    what the film asserts, and where each assertion is checked.
``assets``
    what it renders from, classified by whether it can be got again.
``narration``
    what it says, per language, with the audio that says it.

Nothing here describes *motion*. Timing, layout and animation belong to the
renderer behind the seam; this file is the part that has to stay true.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sprezzature_video.assets import Asset, AssetLedger, Provenance
from sprezzature_video.captions import Spoken
from sprezzature_video.claims import Claim, as_claim


@dataclass
class FilmSpec:
    """
    One film's checkable content, loaded from YAML.

    Parameters
    ----------
    name : str
        The film's identifier, used for output filenames.
    claims : list[Claim]
        What the film asserts, each with the place that decides its truth.
    ledger : AssetLedger
        What the film renders from.
    narration : dict[str, list[Spoken]]
        Language code to narration lines.
    pitch : dict[str, list[int]]
        Beat name to the scene indices that carry it, for
        :func:`sprezzature_video.pitch.from_spec`. Indices rather than a copy
        of the text, so the check runs against the film that exists.
    scenes : list[dict]
        What each scene puts on screen and when, in film order: ``text`` and
        ``start``. The indices in ``pitch`` point into this list.
    """

    name: str
    claims: list[Claim] = field(default_factory=list)
    ledger: AssetLedger = field(default_factory=AssetLedger)
    narration: dict[str, list[Spoken]] = field(default_factory=dict)
    pitch: dict[str, list[int]] = field(default_factory=dict)
    scenes: list[dict[str, Any]] = field(default_factory=list)


def _asset_from(raw: dict[str, Any]) -> Asset:
    """
    Build an :class:`Asset` from its YAML form.

    Raises
    ------
    KeyError
        If ``rel`` or ``provenance`` is absent.
    ValueError
        If ``provenance`` is not one of the three classes, or if a ``sole``
        entry carries no reason. The reason is required because "missing" on
        its own tells nobody what to do, and a ``sole`` asset is the one class
        where nobody can work it out later.
    """
    try:
        provenance = Provenance(raw["provenance"])
    except ValueError as exc:
        kinds = ", ".join(p.value for p in Provenance)
        raise ValueError(
            f"unknown provenance {raw['provenance']!r}; expected one of {kinds}"
        ) from exc

    why = raw.get("why", "")
    if provenance is Provenance.SOLE and not why:
        raise ValueError(f"{raw['rel']}: a 'sole' asset must say why it exists nowhere else")

    return Asset(
        rel=raw["rel"],
        provenance=provenance,
        source=raw.get("source", ""),
        recipe=raw.get("recipe", ""),
        why=why,
    )


def _spoken_from(raw: dict[str, Any], *, base: Path) -> Spoken:
    """
    Build a :class:`Spoken` line from its YAML form.

    ``audio`` is resolved against *base* so a spec can name its narration files
    relative to itself rather than to whatever directory the command ran in.

    Raises
    ------
    ValueError
        If ``text`` is not a string: YAML reads ``text: 42`` as a number and an
        empty ``text:`` as ``None``, and either loaded as the line's words.
    """
    text = raw["text"]
    if not isinstance(text, str):
        raise ValueError(
            f"a narrated line's text is words, got {type(text).__name__} {text!r}; "
            "quote it in the YAML"
        )
    audio = raw.get("audio")
    return Spoken(
        start=float(raw["start"]),
        text=text,
        audio=(base / audio) if audio else None,
        duration=float(raw["duration"]) if raw.get("duration") is not None else None,
    )


def load(path: Path | str) -> FilmSpec:
    """
    Read a film spec from YAML.

    Parameters
    ----------
    path : Path or str
        The ``.yaml`` file.

    Returns
    -------
    FilmSpec

    Raises
    ------
    FileNotFoundError
        If the spec is absent.
    ValueError
        If the document is not a mapping, or a section is malformed. A spec
        that half-loads is worse than one that refuses: the half that vanished
        is the half nothing then checks.

    Examples
    --------
    >>> # claims:
    >>> #   - text: "167 kinds, every one hand-authored."
    >>> #     value: 167
    >>> #     source: {path: "catalog/figures.json", method: json_len}
    """
    import yaml

    target = Path(path)
    if not target.exists():
        raise FileNotFoundError(f"film spec not found: {target}")

    doc = yaml.safe_load(target.read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        raise ValueError(f"{target}: a film spec must be a mapping, got {type(doc).__name__}")

    base = target.parent
    claims = [as_claim(c) for c in doc.get("claims") or []]
    ledger = AssetLedger([_asset_from(a) for a in doc.get("assets") or []])

    narration: dict[str, list[Spoken]] = {}
    for lang, lines in (doc.get("narration") or {}).items():
        if not isinstance(lang, str):
            # YAML reads a bare ``no`` (Norwegian) as false.
            raise ValueError(f"{target}: narration language {lang!r} is not text; quote it")
        narration[lang] = [_spoken_from(line, base=base) for line in lines]

    scenes: list[dict[str, Any]] = []
    for raw in doc.get("scenes") or []:
        scenes.append(
            {
                "text": str(raw.get("text", "")),
                "start": float(raw.get("start", 0.0)),
            }
        )
    # ``pitch.scene_of`` walks the starts in order and stops at the first one
    # still to come: starts that went backwards put lines under the wrong
    # scene, and the pitch was judged on it. ``not b > a`` refuses nan too.
    for n, (before, after) in enumerate(zip(scenes, scenes[1:], strict=False), 1):
        if not after["start"] > before["start"]:
            raise ValueError(
                f"{target}: scene {n} starts at {after['start']}s, not after scene "
                f"{n - 1} at {before['start']}s; scenes are written in film order"
            )

    pitch: dict[str, list[int]] = {}
    for beat, indices in (doc.get("pitch") or {}).items():
        if isinstance(indices, int):
            indices = [indices]
        pitch[str(beat)] = [int(i) for i in indices]
        # An index names a scene of this spec or nothing. Until 0.5.2 one past
        # the end read as an empty scene at 0.0 s, and -1 as the last scene,
        # so a typo in the pitch block was judged as a film with a silent beat
        # at the start, or with its call to action as its problem.
        stray = [i for i in pitch[str(beat)] if not 0 <= i < len(scenes)]
        if stray:
            raise ValueError(
                f"{target}: pitch {beat!r} points at scene(s) {stray}, and the spec "
                f"has {len(scenes)} scene(s), numbered from 0"
            )

    return FilmSpec(
        name=doc.get("name") or target.stem,
        claims=claims,
        ledger=ledger,
        narration=narration,
        pitch=pitch,
        scenes=scenes,
    )
