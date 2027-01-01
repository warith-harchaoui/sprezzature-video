"""
The film attention reading: the scenes read off a composition, the message
and the ask of each frame, the end-card window, the findings.

Chrome and the model are stood in for: a capture that writes a blank frame
with the boxes a scene would carry; an attention whose density sits
where the test puts it. What is checked is what this brick adds.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest
from PIL import Image

from sprezzature_video import attention as fa

COMPOSITION = """<html><head><style>html, body { width: 800px; height: 450px; }</style></head>
<body><div id="root" data-composition-id="main" data-start="0" data-duration="30.0">
<section id="s1" class="clip" data-start="0.0" data-duration="10.0"><h1>The problem</h1></section>
<section id="s2" class="clip" data-start="10.0" data-duration="12.0"><h1>The fix</h1></section>
<section id="s3" class="clip" data-start="22.0" data-duration="8.0"><h1>Name</h1>
<div data-cta="primary">Book a call</div></section>
</div></body></html>"""

HEADLINE = {"text": "", "key": False, "cta": "", "size": 60, "x": 100, "y": 100, "w": 600, "h": 60}
ASK = {
    "text": "Book a call",
    "key": False,
    "cta": "primary",
    "size": 24,
    "x": 300,
    "y": 300,
    "w": 200,
    "h": 40,
}


@dataclass(frozen=True)
class Shot:
    url: str
    device: str
    png: Path
    boxes: list[dict[str, Any]]


def _stand_ins(monkeypatch: pytest.MonkeyPatch, look: tuple[float, float]) -> None:
    def capture_states(url, out, size, states, boxes_js, preload):  # noqa: ARG001
        out.mkdir(parents=True, exist_ok=True)
        titles = ["The problem", "The fix", "Name"]
        shots = []
        for i, title in enumerate(titles):
            png = out / f"state-{i:02d}.png"
            Image.new("RGB", size, (240, 240, 240)).save(png)
            boxes = [{**HEADLINE, "text": title}] + ([ASK] if title == "Name" else [])
            shots.append(Shot(url, f"state-{i:02d}", png, boxes))
        return shots

    def predict(image, model):  # noqa: ARG001
        w, h = image.size
        yy, xx = np.mgrid[0:h, 0:w]
        d = np.exp(-(((xx / w - look[0]) ** 2) + ((yy / h - look[1]) ** 2)) / 0.001)
        return d / d.sum()

    def read_boxes(density, boxes):
        h, w = density.shape
        y, x = divmod(int(density.argmax()), w)
        out = []
        for b in boxes:
            share = float(density[int(b.y) : int(b.y + b.h), int(b.x) : int(b.x + b.w)].sum())
            area = b.w * b.h / (w * h)
            hit = b.x <= x < b.x + b.w and b.y <= y < b.y + b.h
            out.append(
                SimpleNamespace(
                    text=b.text,
                    share=round(100 * share, 2),
                    lift=round(share / area, 2),
                    order=1 if hit else None,
                )
            )
        return out

    att = SimpleNamespace(
        predict=predict,
        read_boxes=read_boxes,
        model_path=lambda flag=None: Path("model.onnx"),
        overlay=lambda image, density, marks: image,
        Box=lambda text, x, y, w, h: SimpleNamespace(text=text, x=x, y=y, w=w, h=h),
    )
    monkeypatch.setattr(fa, "_attention", lambda: att)
    monkeypatch.setattr(fa, "_capture_states", lambda: capture_states)


def test_the_scenes_and_the_length_come_from_the_composition() -> None:
    clips = fa.scenes(COMPOSITION)
    assert [c.id for c in clips] == ["s1", "s2", "s3"]
    assert clips[1].moment == 10.0 + fa.AT * 12.0
    assert fa.length(COMPOSITION, clips) == 30.0
    assert fa._size(COMPOSITION) == (800, 450)


def test_the_message_is_the_marked_block_else_the_largest() -> None:
    small = {**HEADLINE, "text": "small", "size": 20}
    marked = {**small, "text": "marked", "key": True}
    assert fa.message_of([small, HEADLINE])["size"] == 60
    assert fa.message_of([HEADLINE, marked])["text"] == "marked"
    assert (
        fa.cta_of([{**HEADLINE, "text": "Book a call now"}], "book a call")["text"]
        == "Book a call now"
    )


def test_an_end_card_is_timed_in_the_last_twenty_seconds() -> None:
    clips = fa.scenes(COMPOSITION)
    assert fa.end_card_time(clips, [False, False, True], 30.0) == 8.0
    assert fa.end_card_time(clips, [True, False, False], 30.0) == 0.0


def test_a_film_whose_eye_lands_on_each_message_passes(tmp_path, monkeypatch) -> None:
    _stand_ins(monkeypatch, (0.5, 0.29))  # on the headline of every scene
    path = tmp_path / "index.html"
    path.write_text(COMPOSITION, encoding="utf-8")
    data = fa.read_film(path, tmp_path / "out", cta="")
    assert [r["order"] for r in data["scenes"]] == [1, 1, 1]
    rules = {f["rule"] for f in data["findings"]}
    assert rules == {"FILM205"}  # the ask sits elsewhere than the look
    assert Path(data["contact_sheet"]).is_file()


def test_a_film_whose_eye_misses_its_messages_is_told(tmp_path, monkeypatch) -> None:
    _stand_ins(monkeypatch, (0.5, 0.9))  # below everything
    path = tmp_path / "index.html"
    path.write_text(COMPOSITION, encoding="utf-8")
    data = fa.read_film(path, tmp_path / "out")
    rules = [f["rule"] for f in data["findings"]]
    assert rules.count("FILM201") == 3 and "FILM205" in rules


def test_an_ask_that_arrives_too_early_is_off_the_end_card() -> None:
    clips = [fa.Scene("s1", 0.0, 10.0), fa.Scene("s2", 10.0, 40.0)]
    readings = [
        fa.SceneReading("s1", 6.0, "m", 30.0, 4.0, 1, "Book a call", 1, "h"),
        fa.SceneReading("s2", 34.0, "m", 30.0, 4.0, 1, None, None, "h"),
    ]
    assert [f["rule"] for f in fa.findings(readings, clips, 50.0, True)] == ["FILM203"]
    long = fa.findings(readings[1:], clips[1:], 400.0, False)
    assert [f["rule"] for f in long] == ["FILM206"]


def test_a_kicker_is_never_the_message_when_a_title_or_a_picture_is_there() -> None:
    kicker = {**HEADLINE, "text": "A FLOW, DRAWN AS A DOCUMENT", "size": 36, "spacing": 6}
    title = {**HEADLINE, "text": "Organic search fills the funnel", "size": 18}
    chart = {**HEADLINE, "text": "img", "picture": True, "w": 800, "h": 600}
    assert fa.message_of([kicker, title])["text"] == title["text"]
    assert fa.message_of([kicker, chart])["picture"]
    assert fa.message_of([kicker])["text"] == kicker["text"]
