#!/usr/bin/env python3
"""PR-11 manual page check — conditions هـ and و, and the two-word risk.

The selection is declared BEFORE the pages are looked at:

  · every new island position on the SDK samples, the four house documents and `owner-tmp`, in key order
    (group, label, reader, page, line), at most 20 of them plus every house one;
  · the first 10 new island positions on the owner corpus, in the same order;
  · every island key of exactly TWO words — the declared floor, and the shape most exposed to the
    LTR-continuation limit;
  · the deferred pairs `tmp-06`/pdfjs and `tmp-08`/mupdf,pdfjs,poppler are checked by `pr9_manual_check.py
    --pairs` (the run positions PR-10 deferred; this script does not duplicate that mode).

The input is `compare.json` (the measurement's island positions, labels and digests only). For every selected
key the script re-reads that file, renders the reference band at 300 dpi, and writes the words to a SCRATCH
report; the committed projection (`--counts-json`) carries labels, reader, page, band, run, scope and word
COUNT only — no text. Verdicts are recorded by hand in the README.
"""
import argparse
import json
import os
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "scripts"))

from conformance.checks import lexical, segment_order                               # noqa: E402
from conformance.readers import GEOMETRY_READER, available, isolate                 # noqa: E402
from pr9_manual_check import OUT, _segment_for, paths_by_label, render_entry       # noqa: E402

HOUSE = ("doc:report", "doc:print", "doc:najd", "doc:guide")
LIMIT = 20


def measure(path: str) -> tuple[list[dict], dict]:
    """(reference pages, {reader: positions}) — the same rule the checker ships, one reading."""
    ok, _why = available()
    ref = segment_order.reference_pages(isolate.boxes(GEOMETRY_READER, path))
    texts, pages = {}, {}
    for name in ok:
        got, text = isolate.read(name, path)
        pages[name] = got or []
        texts[name] = text
    found, _stats = segment_order.evaluate(texts, lexical.lexicon(), ref, pages)
    return ref, found


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--compare", required=True, help="measurements/pr11/compare.json")
    ap.add_argument("--counts-json", required=True, help="the committed counts projection")
    a = ap.parse_args()
    compare = json.load(open(a.compare, encoding="utf-8"))
    wanted = {(r["group"], r["label"], r["reader"]) for r in compare.get("island_positions") or []}
    by_label = paths_by_label()
    os.makedirs(OUT, exist_ok=True)

    # The selection is by KEY, not by file: one entry per (group, label, reader), then every position of it.
    keys = sorted(wanted, key=lambda k: (k[0], k[1], k[2]))
    picked, seen = [], set()
    sdk_or_tmp = 0
    for key in keys:
        group, label, reader = key
        path = by_label.get((group, label))
        if not path:
            print(f"MISSING PATH {group}/{label}")
            return 1
        ref, found = measure(path)
        positions = sorted([p for p in (found.get(reader) or [])
                            if p.get("scope") == "line-across-ltr"],
                           key=lambda p: (p["page"], p.get("band") or 0, p.get("run") or 0))
        if not positions:
            print(f"NO ISLAND POSITION {group}/{label}/{reader}")
            return 1
        for pos in positions:
            ident = (group, label, reader, pos["page"], pos.get("band"), pos.get("run"))
            if ident in seen:
                continue
            house = label in HOUSE
            owner = group in ("owner", "calibration")
            two = len(pos["words"]) == 2
            if not house and not owner and sdk_or_tmp >= LIMIT and not two:
                continue
            if owner and sum(1 for p in picked if p[0] in ("owner", "calibration")) >= 10 and not two:
                continue
            seg = _segment_for(ref, pos["page"], pos.get("band"), pos.get("run"),
                               tuple(pos["reversed_of"]))
            if seg is None:
                print(f"NO SEGMENT {group}/{label}/{reader} p{pos['page']} b{pos.get('band')}")
                return 1
            entry = render_entry(path, group, label, reader, "island", pos["page"], pos["words"],
                                 band=pos.get("band"), run=pos.get("run"), line=pos.get("line"),
                                 seg=seg, pos=pos)
            entry["scope"] = "line-across-ltr"
            entry["two_word"] = two
            picked.append((group, label, reader, pos, entry))
            seen.add(ident)
            if not house and not owner:
                sdk_or_tmp += 1

    report = [entry for _g, _l, _r, _p, entry in picked]
    with open(os.path.join(OUT, "pr11-manual.json"), "w", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=1)
    counts = [{"group": e["group"], "label": e["label"], "reader": e["reader"], "page": e["page"],
               "band": e["band"], "run": e["run"], "scope": e["scope"], "two_word": e["two_word"],
               "words": len(e["words"]), "dpi": e["dpi"], "renderer": e["renderer"]} for e in report]
    with open(a.counts_json, "w", encoding="utf-8") as handle:
        handle.write(json.dumps({"rule": "PR-11 manual check: island positions, 300 dpi, keys and counts only; "
                                         "selection declared in the docstring",
                                 "checks": counts}, ensure_ascii=False, indent=1) + "\n")
    print(f"\n{len(report)} island position(s); crops in {OUT}; counts in {a.counts_json}")
    return 0 if report else 1


if __name__ == "__main__":
    sys.exit(main())
