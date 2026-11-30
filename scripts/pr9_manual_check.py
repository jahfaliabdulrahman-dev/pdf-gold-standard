#!/usr/bin/env python3
"""PR-9 manual page check — conditions هـ and و: pick by a declared rule, render at 300 dpi, look.

Selection rule, declared BEFORE looking:

  · **new positions** (a position the branch reports and `main` did not) on the SDK samples, the four house
    documents and `owner-tmp`: all of them, in key order (group, label, reader, page, line), at most one per
    (file, reader) — and if there are more than 20, the first 20 of that order plus every house-document one.
  · **the check PR-8 deferred** (section ١.٣ of the assignment): one position per reader on `tmp-06` and
    `tmp-08`, and one per each of `calibration-51` / `calibration-55` for `pdfkit` — the positions PR-8 never
    looked at.

For each key it prints the reader's words and the page's words (the reference) and saves a crop of the BAND the
reference names (`band`, never the encoded `line`). The crops stay on the machine that owns the files:
`$PR9_MANUAL_OUT` defaults to the scratch directory, never the repository. Verdicts are recorded by hand in the
README with keys and numbers only.
"""
from __future__ import annotations

import collections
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

OUT = os.path.expanduser(os.environ.get("PR9_MANUAL_OUT", "~/.hermes/cache/scratch/pr9-manual"))
HOUSE = ("doc:report", "doc:print", "doc:najd", "doc:guide")
DEFERRED = (("owner-tmp", "tmp-06"), ("owner-tmp", "tmp-08"),
            ("calibration", "calibration-51"), ("calibration", "calibration-55"))


def paths_by_label() -> dict[tuple[str, str], str]:
    owner = os.path.expanduser(os.environ.get("OWNER_CORPUS_DIR", "~/Projects/.owner-corpus-55"))
    rows = population(owner, os.environ.get("CASES_DIR", "/tmp/cases-a"), REPO, [])
    out = {(group, label): path for group, label, path in rows}
    for i, path in enumerate(sorted(glob.glob(os.path.join(REPO, "owner-tmp", "*.pdf")), key=os.path.basename), 1):
        out[("owner-tmp", f"tmp-{i:02d}")] = path
    return out


def load_positions(path: str) -> dict[tuple, dict]:
    out = {}
    for row in json.load(open(path, encoding="utf-8")):
        for pos in row["positions"]:
            out[(row["group"], row["label"], row["reader"], pos["page"], tuple(pos["words"]))] = pos
    return out


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--before", required=True)
    ap.add_argument("--after", required=True)
    a = ap.parse_args()
    before, after = load_positions(a.before), load_positions(a.after)

    eligible = {"zatca", "owner-tmp"}
    new_keys = [k for k in after if k not in before
                and (k[0] in eligible or k[1] in HOUSE)]
    new_keys.sort(key=lambda k: (k[0], k[1], k[2], k[3] or 0, after[k].get("line") or 0))
    picked, seen = [], set()
    for k in new_keys:
        if (k[0], k[1], k[2]) in seen:
            continue
        seen.add((k[0], k[1], k[2]))
        picked.append(("new",) + k)
        if len(picked) >= 20 and k[1] not in HOUSE:
            break
    for k in new_keys:                                   # every new position on a house document is looked at
        if k[1] in HOUSE and ("new",) + k not in picked:
            picked.append(("new",) + k)

    # the deferred check: one position per reader on tmp-06 / tmp-08, and pdfkit on the two calibration files
    for group, label in DEFERRED:
        rows = collections.Counter()
        for k, pos in sorted(after.items(), key=lambda kv: (kv[0][2], kv[0][3] or 0)):
            if k[0] != group or k[1] != label:
                continue
            rows[k[2]] += 1
            key = ("deferred", k[0], k[1], k[2], k[3], pos.get("line"))
            if key not in picked:
                picked.append(key)

    ok, _ = available()
    vocab = lexical.lexicon()
    os.makedirs(OUT, exist_ok=True)
    report = []
    for kind, group, label, reader, page, _line in picked:
        # KEY = (page, band, run). The encoded `line` is band*100+run, so two positions in the SAME band share
        # a line and a line-keyed lookup hands both of them the same crop — measured on tmp-06 page 15, where
        # «الاحتمالية المخاطرة» and «متوسط منخفضة» sit in one band and shared one picture.
        pos_key = next((k for k in after if k[0] == group and k[1] == label and k[2] == reader and k[3] == page
                        and (after[k].get("line") == _line)), None)
        key = pos_key
        path = paths_by_label().get((group, label))
        if not path or key is None:
            print(f"MISSING {group}/{label}/{reader}")
            continue
        boxes = isolate.boxes(GEOMETRY_READER, path)
        ref = segment_order.reference_pages(boxes)
        text = text_many(reader, [path])[0]
        page_text = (pages_many(reader, [path])[0] or [])
        found, _stats = segment_order.evaluate({reader: text}, vocab, ref, {reader: page_text})
        pos = next((p for p in (found.get(reader) or [])
                    if p["page"] == page and tuple(p.get("words") or ()) == tuple(after[key]["words"])
                    and (p.get("band") is None or after[key].get("band") is None
                         or p.get("band") == after[key].get("band"))), None)
        # The segment is found by its WORDS first: they are the reference's own content and two positions that
        # share a band never share a multiset. (band, run) is the tie-break for a multiset that repeats, and an
        # older positions file carries no `run`, so the words decide there.
        want = tuple(after[key]["words"])
        # A POSITION is the reverse of the reference segment by definition, so the words are compared both ways:
        # matching only the forward order would find nothing on exactly the rows this check exists for.
        seg = next((s for s in ref[page - 1]["segments"]
                    if tuple(s["words"]) in (want, want[::-1])), None)
        if seg is None:
            seg = next((s for s in ref[page - 1]["segments"]
                        if s.get("band") == after[key].get("band")
                        and (after[key].get("run") is None or s.get("run") == after[key].get("run"))), None)
        entry = {"kind": kind, "group": group, "label": label, "reader": reader, "page": page,
                 "line": after[key].get("line"), "band": after[key].get("band"),
                 "page_words": list(seg["display"]) if seg else None,
                 "reference_words": list(seg["words"]) if seg else None,
                 "reader_words": list(pos["display"]) if pos else None,
                 "words": list(after[key]["words"])}
        doc = pymupdf.open(path)
        doc_page = doc[page - 1]
        height = doc_page.rect.height
        if seg:
            clip = pymupdf.Rect(0, max(height - float(seg["y1"]) - 4, 0),
                                doc_page.rect.width, min(height - float(seg["y0"]) + 4, height))
        else:
            clip = doc_page.rect                         # no band: the whole page is the evidence
        pix = doc_page.get_pixmap(dpi=300, clip=clip)
        name = (f"{kind}-{group}-{label}-{reader}-p{page}-b{after[key].get('band')}-r{after[key].get('run')}.png"
                .replace(" ", "_"))
        pix.save(os.path.join(OUT, name))
        entry["crop"] = os.path.join(OUT, name)
        doc.close()
        report.append(entry)
        print(json.dumps(entry, ensure_ascii=False))
    json.dump(report, open(os.path.join(OUT, "selected-main.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(f"\n{len(report)} key(s); crops in {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
