#!/usr/bin/env python3
"""
Where the eye goes in a film, scene after scene: does it find the ask?

A film is seen once, at its own pace: a viewer who misses the point of a scene
does not scroll back to it. So each scene has one message (the sentence or
the number it exists to put on screen) and that message has to be where the
eye lands first. At the end, the call to action has to stay on screen long
enough to be acted on.

The composition is HTML (a HyperFrames film), so the film is not read off its
pixels: it is loaded once in headless Chrome, its GSAP timeline is sought to
a moment of each scene. Every block of text comes back with its box. The
attention model of ``sprezzature-ux-laws`` then says where the gaze lands on
that frame. One frame per scene, at :data:`AT` of its length, once the
entrances have played.

The message of a scene is the element marked ``data-key``, or else its
largest block of text that is not a kicker, or else its largest picture. The call to action is the element marked
``data-cta``, or else the text given with ``--cta``.

Findings (warnings, because the model predicts looking, not remembering):

``FILM201`` a scene's message is not reached in its first predicted fixations.
``FILM202`` a scene's message draws less attention than its size would give it.
``FILM203`` the call to action is not on screen in the last 20 seconds.
``FILM204`` it is, for less than 5 seconds: an end card holds 5 to 20.
``FILM205`` the gaze does not reach it in the first fixations of its scene.
``FILM206`` (info) the film runs longer than 6 minutes, where watching time
drops (GUO, KIM and RUBIN, 2014).

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

#: Where in a scene its frame is taken, as a fraction of its length.
AT = 0.6

#: The first predicted fixations a message or the ask has to be reached within.
FIRST_LOOKS = 6

#: The end window the call to action belongs to, then the least time it holds
#: there, in seconds: an end card lasts 5 to 20 seconds.
END_WINDOW = 20.0
END_CARD_MIN = 5.0

#: Past this length, in seconds, watching time drops.
LONG_FILM = 360.0

#: What a player sets up before the composition's own scripts run.
PRELOAD = "window.__timelines = window.__timelines || {};"

#: Every block of text on the frame, with its box and its font size.
#: A block counts by its tag or its marks; any other element counts when it
#: carries text of its own (an end card's ask often sits in a bare div).
TEXT_JS = """JSON.stringify([...document.querySelectorAll('section.clip *')]
  .filter(e => e.matches('h1,h2,h3,h4,p,li,a,figcaption,blockquote,img,svg,video,canvas,[data-key],[data-cta]')
    || [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()))
  .filter(e => !e.checkVisibility || e.checkVisibility({checkOpacity: true, checkVisibilityCSS: true}))
  .map(e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e);
    const picture = e.matches('img,svg,video,canvas');
    return {text: picture ? (e.getAttribute('alt') || e.getAttribute('aria-label') || e.tagName.toLowerCase())
                          : (e.innerText || '').trim().replace(/\\s+/g, ' ').slice(0, 120),
            picture,
            key: e.hasAttribute('data-key'), cta: e.getAttribute('data-cta') || '',
            size: parseFloat(s.fontSize), spacing: parseFloat(s.letterSpacing) || 0, x: r.x, y: r.y, w: r.width, h: r.height}; })
  .filter(b => b.text && b.w > 0 && b.h > 0 && b.x + b.w > 0 && b.y + b.h > 0
    && b.y < innerHeight && b.x < innerWidth))"""

_SCENE = re.compile(
    r'<section\b[^>]*\bid="([^"]+)"[^>]*\bclass="[^"]*\bclip\b[^"]*"[^>]*'
    r'\bdata-start="([\d.]+)"[^>]*\bdata-duration="([\d.]+)"'
)
_ROOT = re.compile(r'data-composition-id="main"[^>]*\bdata-duration="([\d.]+)"')

MESSAGES = {
    "FILM201": "{scene}: the message {text!r} is not reached in the first {n} fixations",
    "FILM202": "{scene}: the message {text!r} draws less than its size (lift {lift})",
    "FILM203": "the call to action is not on screen in the last {window:.0f} s",
    "FILM204": "the call to action holds {held:.1f} s in the last {window:.0f} s, under {least:.0f}",
    "FILM205": "{scene}: the call to action {text!r} is not reached in the first {n} fixations",
    "FILM206": "the film runs {length:.0f} s, past {long:.0f} s where watching time drops",
}


@dataclass(frozen=True)
class Scene:
    """One clip of the composition."""

    id: str
    start: float
    duration: float

    @property
    def moment(self) -> float:
        return round(self.start + AT * self.duration, 2)


@dataclass(frozen=True)
class SceneReading:
    """The message of one scene, with the ask when the scene carries it."""

    scene: str
    moment: float
    message: str | None
    share: float | None
    lift: float | None
    order: int | None
    cta: str | None
    cta_order: int | None
    heat: str


def scenes(html: str) -> list[Scene]:
    """The clips of a composition, in film order."""
    found = [Scene(m[1], float(m[2]), float(m[3])) for m in _SCENE.finditer(html)]
    return sorted(found, key=lambda s: s.start)


def length(html: str, clips: list[Scene]) -> float:
    """The film's length: the root's ``data-duration``, else the end of its last clip."""
    root = _ROOT.search(html)
    return float(root[1]) if root else max((s.start + s.duration for s in clips), default=0.0)


def seek(t: float) -> str:
    """The script that shows the clips alive at ``t`` and seeks the timeline there."""
    return (
        "(() => { document.querySelectorAll('section.clip').forEach(s => {"
        " const a = +s.dataset.start, d = +s.dataset.duration;"
        f" s.style.visibility = ({t} >= a && {t} < a + d) ? 'visible' : 'hidden'; }});"
        f" const tl = (window.__timelines || {{}}).main; if (!tl) return false;"
        f" tl.seek({t}, false); return true; }})()"
    )


def is_eyebrow(box: dict[str, Any]) -> bool:
    """A kicker above a title: all capitals, letters spaced out."""
    text = box["text"]
    return any(c.isalpha() for c in text) and text == text.upper() and box.get("spacing", 0) > 0


def message_of(boxes: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The block marked ``data-key``, else the largest text that is not a kicker.

    The kicker of a scene ("A FLOW, DRAWN AS A DOCUMENT") is often its largest
    type and never its point: the title under it is.
    """
    marked = [b for b in boxes if b.get("key")]
    if marked:
        return marked[0]
    words = [b for b in boxes if not b.get("picture")]
    plain = [b for b in words if not is_eyebrow(b)]
    if plain:
        return max(plain, key=lambda b: b["size"])
    pictures = [b for b in boxes if b.get("picture")]
    if pictures:  # a scene whose only words are its kicker is about its picture
        return max(pictures, key=lambda b: b["w"] * b["h"])
    return max(words, key=lambda b: b["size"], default=None)


def cta_of(boxes: list[dict[str, Any]], text: str = "") -> dict[str, Any] | None:
    """The block marked ``data-cta``, else the first whose text holds ``text``."""
    boxes = [b for b in boxes if not b.get("picture")]
    marked = [b for b in boxes if b.get("cta")]
    if marked:
        return marked[0]
    wanted = text.strip().lower()
    return next((b for b in boxes if wanted and wanted in b["text"].lower()), None)


def end_card_time(clips: list[Scene], carries: list[bool], film: float) -> float:
    """Seconds of the last :data:`END_WINDOW` during which a clip carrying the ask is on.

    Clips overlap at their cross-fades, so their spans are merged before they
    are counted. Each clip is judged on its one frame (:data:`AT` of its length).
    """
    window = film - END_WINDOW
    spans = sorted(
        (max(s.start, window), min(s.start + s.duration, film))
        for s, on in zip(clips, carries, strict=True)
        if on
    )
    held, reach = 0.0, window
    for a, b in spans:
        a = max(a, reach)
        if b > a:
            held, reach = held + b - a, b
    return held


def findings(
    readings: list[SceneReading], clips: list[Scene], film: float, asked: bool
) -> list[dict[str, str]]:
    """The FILM20x findings of one film."""
    out: list[dict[str, str]] = []

    def add(rule: str, **kw: Any) -> None:
        kw.update(n=FIRST_LOOKS, window=END_WINDOW, least=END_CARD_MIN, long=LONG_FILM)
        out.append({"rule": rule, "message": MESSAGES[rule].format(**kw)})

    for r in readings:
        if r.message is None:
            continue
        if r.order is None or r.order > FIRST_LOOKS:
            add("FILM201", scene=r.scene, text=r.message)
        elif r.lift is not None and r.lift < 1:
            add("FILM202", scene=r.scene, text=r.message, lift=r.lift)
    if asked:
        held = end_card_time(clips, [r.cta is not None for r in readings], film)
        if held == 0:
            add("FILM203")
        elif held < END_CARD_MIN:
            add("FILM204", held=held)
        for r in readings:
            if r.cta is not None and (r.cta_order is None or r.cta_order > FIRST_LOOKS):
                add("FILM205", scene=r.scene, text=r.cta)
    if film > LONG_FILM:
        add("FILM206", length=film)
    return out


def _attention() -> Any:
    try:
        from sprezzature_ux_laws_scripts import attention
    except ImportError as exc:
        raise ImportError(
            "the attention reading comes from sprezzature-ux-laws 1.7.0 or later: "
            "pip install -U sprezzature-ux-laws"
        ) from exc
    return attention


def _capture_states() -> Any:
    from sprezzature_video._capture import capture_states

    return capture_states


def _size(html: str) -> tuple[int, int]:
    found = re.search(r"html,\s*body\s*\{[^}]*?width:\s*(\d+)px;\s*height:\s*(\d+)px", html)
    return (int(found[1]), int(found[2])) if found else (1920, 1080)


def _one(att: Any, density: Any, box: dict[str, Any] | None) -> Any:
    if box is None:
        return None
    found = att.read_boxes(density, [att.Box(box["text"], box["x"], box["y"], box["w"], box["h"])])
    return found[0] if found else None


def read_scene(att: Any, model: Any, scene: Scene, shot: Any, cta: str) -> SceneReading:
    """The attention reading of one scene's frame; its heat lands beside the frame."""
    from PIL import Image

    image = Image.open(shot.png)
    density = att.predict(image, model)
    key, ask = message_of(shot.boxes), cta_of(shot.boxes, cta)
    marks = [att.Box(b["text"], b["x"], b["y"], b["w"], b["h"]) for b in (key, ask) if b]
    heat = shot.png.with_name(f"{scene.id}-attention.png")
    att.overlay(image, density, marks).save(heat)
    # Each read on its own: two boxes with the same words must not share a reading,
    # and a box the frame does not hold reads as not reached, not as another box.
    k = _one(att, density, key)
    a = _one(att, density, ask)
    return SceneReading(
        scene.id,
        scene.moment,
        key["text"] if key else None,
        k.share if k else None,
        k.lift if k else None,
        k.order if k else None,
        ask["text"] if ask else None,
        a.order if a else None,
        str(heat),
    )


def contact_sheet(readings: list[SceneReading], out: Path, columns: int = 3) -> Path:
    """The scene heats side by side, each labelled with its scene and its second."""
    from PIL import Image, ImageDraw

    thumbs = [Image.open(r.heat).convert("RGB") for r in readings]
    if not thumbs:
        raise ValueError("no scene to lay out")
    w = 480
    h = round(thumbs[0].height * w / thumbs[0].width)
    rows = -(-len(thumbs) // columns)
    sheet = Image.new("RGB", (columns * w, rows * (h + 28)), (255, 255, 255))
    draw = ImageDraw.Draw(sheet)
    for i, (r, im) in enumerate(zip(readings, thumbs, strict=True)):
        x, y = (i % columns) * w, (i // columns) * (h + 28)
        sheet.paste(im.resize((w, h)), (x, y + 28))
        draw.text((x + 8, y + 8), f"{r.scene}  {r.moment:.1f} s", fill=(20, 20, 20))
    sheet.save(out)
    return out


def read_film(
    composition: Path, out: Path, model: str | None = None, cta: str = ""
) -> dict[str, Any]:
    """The attention reading of a whole film: one frame per scene, the ask at the end."""
    att = _attention()
    html = composition.read_text(encoding="utf-8")
    clips = scenes(html)
    if not clips:
        raise ValueError(f"{composition}: no clip with data-start and data-duration")
    film = length(html, clips)
    shots = _capture_states()(
        composition.resolve().as_uri(),
        out,
        _size(html),
        [seek(s.moment) for s in clips],
        TEXT_JS,
        PRELOAD,
    )
    path = att.model_path(model)
    readings = [read_scene(att, path, s, shot, cta) for s, shot in zip(clips, shots, strict=True)]
    asked = bool(cta) or any(r.cta for r in readings)
    return {
        "composition": str(composition),
        "length": film,
        "scenes": [asdict(r) for r in readings],
        "findings": findings(readings, clips, film, asked),
        "contact_sheet": str(contact_sheet(readings, out / "attention-sheet.png")),
    }


def render(data: dict[str, Any]) -> str:
    """The reading as text: one line per scene, then the findings."""
    lines = [f"{data['composition']}  {data['length']:.1f} s"]
    for r in data["scenes"]:
        where = f"fixation {r['order']}" if r["order"] else "not reached"
        line = f"  {r['scene']:6s} {r['moment']:6.1f} s  {(r['message'] or '-')[:48]!r}"
        line += f"  {r['share']}%, lift {r['lift']}, {where}" if r["message"] else ""
        if r["cta"]:
            line += f"  | ask {r['cta'][:30]!r} at fixation {r['cta_order'] or '-'}"
        lines.append(line)
    lines += [f"  {f['rule']}: {f['message']}" for f in data["findings"]]
    lines.append(f"  sheet: {data['contact_sheet']}")
    return "\n".join(lines) + "\n"
