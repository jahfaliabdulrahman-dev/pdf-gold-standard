#!/usr/bin/env python3
"""PR-9 manual page check — conditions هـ and و: pick by a declared rule, render at 300 dpi, look.

Selection rule, declared BEFORE looking:

  · **new positions** (a position the branch reports and `main` did not) on the SDK samples, the four house
    documents and `owner-tmp`: all of them, in key order (group, label, reader, page, line), at most one per
    (file, reader) — and if there are more than 20, the first 20 of that order plus every house-document one.
  · **the check PR-8 deferred** (section ١.٣ of the assignment): one position per reader on `tmp-06` and
    `tmp-08` — the positions PR-8 never looked at. (The calibration-51/55 rows are not part of PR-10's item 4
    and are removed: `paths_by_label` numbers the owner corpus 51/55, while a `CASES_DIR` glob numbers a
    different copy, so one label would have two documents. The before/after mode still carries the full
    population; the PR-10 pairs are the four named ones.)
  · **`--bands label:page:band,...`** (PR-10): crop a WHOLE band (no position needed) for the visual evidence of
    a card the rule cannot flag (najd p8 band 10). The label resolves through the same direct map.
  · **`--pairs label:reader,...`** (PR-10): measure the named pairs directly from the files, without a
    before/after positions file, one position per reader (all with `--all`). The label is resolved through the
    DIRECT map (`direct_labels`: the four built house files and the `owner-tmp` glob) — no fixture build and no
    Chrome; `doc:report` (a colon in the label) is accepted via `rsplit(":", 1)`. A missing reader/file or an
    empty report exits 1, so the command can gate condition ز.

For each key it prints the reader's words and the page's words (the reference) and saves a crop of the BAND the
reference names (`band`, never the encoded `line`). The crops stay on the machine that owns the files:
`$PR9_MANUAL_OUT` defaults to the scratch directory, never the repository. Verdicts are recorded by hand in the
README with keys and numbers only. `--counts-json PATH` writes the committed counts projection (keys + word
counts + renderer/dpi, no words) from the same run, ONLY when every named pair produced a position.
"""
from __future__ import annotations

import glob
import json
import os
import sys

REPO = os.environ.get("PR9_REPO") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "scripts"))

import pymupdf                                                              # noqa: E402
from conformance.readers import GEOMETRY_READER, available, isolate, pages_many, text_many  # noqa: E402
from conformance.checks import lexical, segment_order                       # noqa: E402
from pr8_measure import population                                          # noqa: E402
import pr10_diagnose                                                          # noqa: E402

OUT = os.path.expanduser(os.environ.get("PR9_MANUAL_OUT", "~/.hermes/cache/scratch/pr9-manual"))
HOUSE = ("doc:report", "doc:print", "doc:najd", "doc:guide")
DEFERRED = (("owner-tmp", "tmp-06"), ("owner-tmp", "tmp-08"))


def paths_by_label() -> dict[tuple[str, str], str]:
    """The ONE label → path map: the measured population plus the `owner-tmp` basename order."""
    owner = os.path.expanduser(os.environ.get("OWNER_CORPUS_DIR", "~/Projects/.owner-corpus-55"))
    rows = population(owner, os.environ.get("CASES_DIR", "/tmp/cases-a"), REPO, [])
    out = {(group, label): path for group, label, path in rows}
    for i, path in enumerate(sorted(glob.glob(os.path.join(REPO, "owner-tmp", "*.pdf")), key=os.path.basename), 1):
        out[("owner-tmp", f"tmp-{i:02d}")] = path
    return out


def direct_labels() -> dict[tuple[str, str], str]:
    """The pairs/bands label map that needs no fixture build: the four built house files and the `owner-tmp`
    glob. The calibration rows are deliberately absent: the owner corpus numbers 51/55 while a CASES_DIR glob
    names a different copy, so one label would have two documents. The full population is for before/after."""
    out = {}
    for label, filename in (("doc:report", "report.pdf"), ("doc:print", "report-print.pdf"),
                            ("doc:najd", "najd.pdf"), ("doc:guide", "guide-v2-ar.pdf")):
        path = os.path.join(REPO, filename)
        if os.path.exists(path):
            out[("clean", label)] = path
    for i, path in enumerate(sorted(glob.glob(os.path.join(REPO, "owner-tmp", "*.pdf")), key=os.path.basename), 1):
        out[("owner-tmp", f"tmp-{i:02d}")] = path
    return out


def load_positions(path: str) -> dict[tuple, dict]:
    out = {}
    with open(path, encoding="utf-8") as handle:
        for row in json.load(handle):
            for pos in row["positions"]:
                out[(row["group"], row["label"], row["reader"], pos["page"], tuple(pos["words"]))] = pos
    return out


def render_entry(path: str, group: str, label: str, reader: str, kind: str, page: int,
                 words: list[str], *, band: int | None = None, run: int | None = None,
                 line: int | None = None, seg: dict | None = None, pos: dict | None = None) -> dict:
    """One position → one 300 dpi band crop + the entry the README's verdict is keyed by.

    ONE renderer for both modes of THIS script (the new/deferred selection and `--pairs`). `pr8_manual_check.py`
    predates it and keeps its own copy (declared debt, not rewritten by PR-10). The entry carries the words for
    the scratch report; the committed README/`--counts-json` records keys and counts only.
    """
    entry = {"kind": kind, "group": group, "label": label, "reader": reader, "page": page,
             "line": line, "band": band, "run": run,
             "page_words": list(seg["display"]) if seg else None,
             "reference_words": list(seg["words"]) if seg else None,
             "reader_words": list(pos.get("display") or pos.get("words") or []) if pos else None,
             "words": list(words), "dpi": 300,
             "renderer": f"pymupdf {getattr(pymupdf, '__version__', 'unknown')}"}
    with pymupdf.open(path) as doc:
        doc_page = doc[page - 1]
        height = doc_page.rect.height
        if seg:
            clip = pymupdf.Rect(0, max(height - float(seg["y1"]) - 4, 0),
                                doc_page.rect.width, min(height - float(seg["y0"]) + 4, height))
        else:
            clip = doc_page.rect                     # no band: the whole page is the evidence
        pix = doc_page.get_pixmap(dpi=300, clip=clip)
        name = (f"{kind}-{group}-{label}-{reader}-p{page}-b{band}-r{run}.png").replace(" ", "_")
        pix.save(os.path.join(OUT, name))
        entry["crop"] = os.path.join(OUT, name)
    return entry


def _segment_for(ref: list[dict], page: int, band, run, want: tuple) -> dict | None:
    """The position's key: (band, run) first, then the words in both orders (a position is the reverse).

    PR-11 adds island keys beside runs; both live on the same page entry, and a position carries its `scope`,
    so searching both is safe: a run's words cannot equal an island key's words on the same place unless the
    two keys describe the same line (in which case the run rule owns it and the island pass is guarded out).
    """
    items = list(ref[page - 1].get("segments") or []) + list(ref[page - 1].get("islands") or [])
    if band is not None and run is not None:
        exact = next((s for s in items if s.get("band") == band and s.get("run") == run), None)
        if exact is not None:
            return exact
    return next((s for s in items if tuple(s["words"]) in (want, want[::-1])), None)


def _write_counts(path: str | None, report: list[dict]) -> None:
    if not path:
        return                                  # the counts projection is optional; --pairs may run without it
    counts = [{"label": row["label"], "reader": row["reader"], "page": row["page"],
               "band": row["band"], "run": row["run"], "words": len(row["words"]),
               "dpi": row["dpi"], "renderer": row["renderer"]} for row in report]
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(json.dumps({"rule": "PR-10 deferred check: one position per pair, 300 dpi; "
                                         "keys and counts only", "checks": counts},
                                ensure_ascii=False, indent=1) + "\n")


def pairs_mode(a) -> int:
    """`--pairs label:reader,...` — one position per pair, or every position with `--all`.

    This is the PR-10 deferred check: the named pairs are measured directly from the files, without a
    before/after positions file. The label is resolved through the one map; a missing reader/file or an
    empty report exits 1, and the counts projection is written ONLY when every named pair succeeded.
    """
    ok, why = available()
    vocab = lexical.lexicon()
    os.makedirs(OUT, exist_ok=True)
    by_label = direct_labels()
    report = []
    missing = 0
    for pair in [p.strip() for p in a.pairs.split(",") if p.strip()]:
        if ":" not in pair:
            print(f"BAD PAIR {pair!r} — want label:reader")
            missing += 1
            continue
        label, reader = pair.rsplit(":", 1)
        if reader not in ok:
            print(f"MISSING {label}/{reader} — {why.get(reader, 'unavailable')}")
            missing += 1
            continue
        matches = [key for key in by_label if key[1] == label]
        if len(matches) != 1:
            print(f"{'MISSING' if not matches else 'AMBIGUOUS'} label {label!r} — "
                  f"{[key[0] for key in matches] or 'no group has it'}")
            missing += 1
            continue
        group = matches[0][0]
        path = by_label[matches[0]]
        boxes = isolate.boxes(GEOMETRY_READER, path)
        ref = segment_order.reference_pages(boxes)
        # ONE measurement path for both modes: the in-process readers (not the isolated subprocess used by
        # blind.check). A None page/text list is normalised, as the evaluate contract requires.
        page_lists = pages_many(reader, [path]) or []
        pages = (page_lists[0] or []) if page_lists else []
        texts = text_many(reader, [path]) or []
        text = texts[0] if texts else ""
        found, _stats = segment_order.evaluate({reader: text}, vocab, ref, {reader: pages})
        rows = sorted(found.get(reader) or [],
                      key=lambda p: (p["page"], p.get("band") or 0, p.get("run") or 0))
        if not rows:
            print(f"NO POSITION {group}/{label}/{reader}")
            missing += 1
            continue
        for pos in (rows if a.all else rows[:1]):
            want = tuple(pos["reversed_of"])
            seg = _segment_for(ref, pos["page"], pos.get("band"), pos.get("run"), want)
            if seg is None:
                print(f"NO SEGMENT {group}/{label}/{reader} p{pos['page']} b{pos.get('band')} r{pos.get('run')}")
                missing += 1
                continue
            entry = render_entry(path, group, label, reader, "deferred", pos["page"], pos["words"],
                                 band=pos.get("band"), run=pos.get("run"), line=pos.get("line"),
                                 seg=seg, pos=pos)
            report.append(entry)
            print(json.dumps(entry, ensure_ascii=False))
    with open(os.path.join(OUT, "pr10-deferred.json"), "w", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=1)
    if report and not missing:
        _write_counts(a.counts_json, report)
    print(f"\n{len(report)} key(s); crops in {OUT}")
    return 0 if report and not missing else 1


def bands_mode(a) -> int:
    """`--bands label:page:band,...` — crop a WHOLE band (no position needed).

    The visual evidence for a card the rule cannot flag: najd p8 band 10 has no >=2-word run, so the pairs
    mode (which renders positions) can never produce its crop. The band height comes from `band_groups`.
    """
    by_label = direct_labels()
    os.makedirs(OUT, exist_ok=True)
    report = []
    missing = 0
    for spec in [s.strip() for s in a.bands.split(",") if s.strip()]:
        try:
            label, page_s, band_s = spec.rsplit(":", 2)
            page, band = int(page_s), int(band_s)
        except ValueError:
            print(f"BAD BAND {spec!r} — want label:page:band")
            missing += 1
            continue
        matches = [key for key in by_label if key[1] == label]
        if len(matches) != 1:
            print(f"MISSING label {label!r}")
            missing += 1
            continue
        group, path = matches[0][0], by_label[matches[0]]
        pages = isolate.boxes(GEOMETRY_READER, path)
        if page < 1 or page > len(pages) or int(pages[page - 1].get("rotate") or 0):
            print(f"REFUSED {label} p{page} — out of range or rotated")
            missing += 1
            continue
        groups = pr10_diagnose.band_groups(pages, page, band)
        if not groups:
            print(f"NO BAND {label} p{page} b{band}")
            missing += 1
            continue
        y0 = min(float(g["y0"]) for g in groups)
        y1 = max(float(g["y0"]) + float(g["size"]) for g in groups)
        entry = render_entry(path, group, label, "band", "band", page, [],
                             band=band, seg={"words": (), "display": (), "y0": y0, "y1": y1})
        report.append(entry)
        print(json.dumps(entry, ensure_ascii=False))
    with open(os.path.join(OUT, "bands.json"), "w", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=1)
    print(f"\n{len(report)} band(s); crops in {OUT}")
    return 0 if report and not missing else 1


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--before", default=None)
    ap.add_argument("--after", default=None)
    ap.add_argument("--pairs", default=None,
                    help="label:reader,... — measure these pairs directly (PR-10 deferred check)")
    ap.add_argument("--bands", default=None,
                    help="label:page:band,... — crop a whole band (no position needed)")
    ap.add_argument("--all", action="store_true", help="with --pairs: every position, not just the first")
    ap.add_argument("--counts-json", default=None,
                    help="with --pairs: write the committed counts projection (no words) here")
    a = ap.parse_args()
    if a.bands:
        if a.before or a.after or a.pairs or a.all or a.counts_json:
            ap.error("--bands cannot be combined with --before/--after/--pairs/--all/--counts-json")
        return bands_mode(a)
    if a.pairs:
        if a.before or a.after:
            ap.error("--pairs cannot be combined with --before/--after")
        return pairs_mode(a)
    if not (a.before and a.after):
        ap.error("pass --before and --after, or --pairs")
    if a.all:
        ap.error("--all requires --pairs")
    if a.counts_json:
        ap.error("--counts-json requires --pairs")
    before, after = load_positions(a.before), load_positions(a.after)

    eligible = {"zatca", "owner-tmp"}
    new_keys = [k for k in after if k not in before
                and (k[0] in eligible or k[1] in HOUSE)]
    new_keys.sort(key=lambda k: (k[0], k[1], k[2], k[3] or 0, after[k].get("line") or 0))
    picked, seen = [], set()
    for k in new_keys:
        if (k[0], k[1], k[2]) in seen:
            continue
        if len(picked) >= 20 and k[1] not in HOUSE:
            break
        seen.add((k[0], k[1], k[2]))
        picked.append(("new", k))
    for k in new_keys:                                   # every new position on a house document is looked at
        if k[1] in HOUSE and ("new", k) not in picked:
            picked.append(("new", k))

    # the deferred check: one position per reader on tmp-06 / tmp-08, and pdfkit on the two calibration files
    for group, label in DEFERRED:
        wanted = {"pdfkit"} if group == "calibration" else None
        seen_readers = set()
        for k in sorted(after, key=lambda key: (key[2], key[3] or 0)):
            if k[0] != group or k[1] != label:
                continue
            if wanted and k[2] not in wanted:
                continue
            if k[2] in seen_readers:
                continue
            seen_readers.add(k[2])
            picked.append(("deferred", k))

    os.makedirs(OUT, exist_ok=True)
    by_label = paths_by_label()
    report = []
    missing = 0
    for kind, key in picked:
        # KEY = the full (group, label, reader, page, words) tuple — never the encoded `line`: two positions
        # in the SAME band share a line (band*1000+run) and a line key hands both the same crop.
        group, label, reader, page, words = key
        path = by_label.get((group, label))
        pos = after.get(key)
        if not path or pos is None:
            print(f"MISSING {group}/{label}/{reader}")
            missing += 1
            continue
        boxes = isolate.boxes(GEOMETRY_READER, path)
        ref = segment_order.reference_pages(boxes)
        want = tuple(words)
        seg = _segment_for(ref, page, pos.get("band"), pos.get("run"), want)
        entry = render_entry(path, group, label, reader, kind, page, list(words),
                             band=pos.get("band"), run=pos.get("run"), line=pos.get("line"),
                             seg=seg, pos=pos)
        report.append(entry)
        print(json.dumps(entry, ensure_ascii=False))
    with open(os.path.join(OUT, "selected-main.json"), "w", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=1)
    print(f"\n{len(report)} key(s); crops in {OUT}")
    return 0 if report and not missing else 1


if __name__ == "__main__":
    raise SystemExit(main())
