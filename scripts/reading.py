#!/usr/bin/env python3
"""The one READING of a file, with no measure of it — extracted from `pr8_measure` (PR-12).

WHY IT EXISTS: `pr11_measure` imported `pr8_measure.measure`, and `measure` runs the RETIRED reader majority to
build a `before` column. PR-11's own artifact reads none of that column — it takes the file's levels, each
reader's text and pages, and the glyph boxes (`pr11_measure.py:44-45`) — so the PR-11 producer exercised the vote
on every file of the population while publishing nothing it produced. `segment_order` ships "no majority
anywhere"; a producer whose module graph contradicts that sentence is the defect, even when its output is clean.

So the reading and the measure are two functions now:

  · `read_once(path, thresholds)` — ONE blind pass (which carries the geometry pass as a spy) and nothing else:
    the file's level, the overall level, the file's own signal ids, each reader's text and pages, the glyph boxes.
  · The caller adds the measure it needs. `pr8_measure.measure` adds the retired vote and the coverage ratio
    (its job IS the before column); `pr11_measure.summarise` adds the geometric verdicts and no vote at all.

The geometry pass is a subprocess (~0.10 s on the invoice, ~1 s on a 17-page document), so it runs ONCE per file:
`isolate.boxes` is spied during `blind.check` — which needs it for the signal — and the same boxes come back
here. Before this, the PR-8 sweep paid for three passes.
"""
import os
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from arabic_pdf_check import blind                                    # noqa: E402


def read_once(path: str, thresholds: dict) -> dict:
    """{file_level, overall_level, file_signals, texts, pages, boxes} — one file, one blind pass.

    `boxes` is None when the geometry pass failed or the file has no glyph positions; the callers decide what a
    missing reference means (both of them record the reason instead of judging nothing silently).
    """
    recorded: dict[str, tuple] = {}
    boxes_by_path: dict[str, list] = {}
    real = blind.isolate.read
    real_boxes = blind.isolate.boxes

    def spy(name: str, target: str):
        got = real(name, target)
        recorded[name] = got
        return got

    def spy_boxes(name: str, target: str, *args, **kwargs):
        got = real_boxes(name, target, *args, **kwargs)
        boxes_by_path.setdefault(target, got)
        return got

    blind.isolate.read = spy
    blind.isolate.boxes = spy_boxes
    try:
        report = blind.check(path, thresholds)
    finally:
        blind.isolate.read = real
        blind.isolate.boxes = real_boxes

    texts: dict[str, str] = {}
    pages: dict[str, list] = {}
    for name, (got_pages, text) in recorded.items():
        if got_pages is None:
            texts[name], pages[name] = text, []
        else:
            texts[name], pages[name] = "\n".join(got_pages), got_pages
    return {"file_level": report["risk"]["file"]["level"],
            "overall_level": report["risk"]["level"],
            "file_signals": sorted(s["id"] for s in report["signals"]),
            "texts": texts, "pages": pages, "boxes": boxes_by_path.get(path)}
