#!/usr/bin/env python3
"""PR-11 manual page check — conditions هـ and و, and the two-word risk.

The selection is declared BEFORE the pages are looked at:

  · every new island position on the SDK samples, the four house documents and `owner-tmp`, in key order
    (group, label, reader, page, line);
  · every new island position on the owner corpus, in the same order;
  · every island POSITION of exactly TWO words — the declared floor, and the shape most exposed to the
    LTR-continuation limit; (the reference-key count is separate: `two_word_keys` in the measurement)
  · the deferred pairs `tmp-06`/pdfjs and `tmp-08`/mupdf,pdfjs,poppler are checked by `pr9_manual_check.py
    --pairs` (the run positions PR-10 deferred; this script does not duplicate that mode).

The input is `compare.json` (the measurement's island positions, labels and digests only). For every selected
position the script re-reads that file, renders the reference band at 300 dpi, and writes the words to a SCRATCH
report; the committed projection (`--counts-json`) carries labels, reader, page, band, run, scope, word COUNT
and the CROP's sha256 only — no text.

TWO WRITERS WAS THE DEFECT (PR-12). The `head` and `verdict` fields of the committed artifact were typed by
hand into the JSON in `9121902`, and the head typed there (`82c78e2`, 18:18) was not the head the crops were
rendered at (18:05) — a provenance claim that was never true. Now the producer writes every field:

  · `head`/`dirty` from `conformance.certificate.pipeline_commit()` at the moment it runs;
  · `crop_sha256` = the hash of the image the human looked at, so a verdict cannot drift onto a re-drawn crop;
  · `verdict` DERIVED by `verdict_of(checks)` — `--record label/reader=match|mismatch` is how the human
    judgement enters, and it enters as an INPUT. Nothing is counted that was not recorded; `pending` counts
    the rest, so an unrecorded position can never read as a pass.
"""
import argparse
import hashlib
import json
import os
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "scripts"))

from conformance.certificate import pipeline_commit                                  # noqa: E402
from conformance.checks import lexical, segment_order                               # noqa: E402
from conformance.readers import GEOMETRY_READER, available, isolate                 # noqa: E402
from pr9_manual_check import OUT, _segment_for, paths_by_label, render_entry        # noqa: E402

METHOD = "300 dpi eye check by the executor, one crop per position"


def _sha256(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def verdict_of(checks: list[dict], method: str = METHOD) -> dict:
    """The counts, DERIVED from the recorded judgements — one definition (`test_manual_verdict.py`)."""
    matched = sum(1 for c in checks if c.get("match") is True)
    mismatched = sum(1 for c in checks if c.get("match") is False)
    return {"method": method, "checked": matched + mismatched, "matched": matched, "mismatched": mismatched,
            "pending": len(checks) - matched - mismatched}


def apply_records(checks: list[dict], records: list[str]) -> list[dict]:
    """`--record label/reader=match` — the human judgement enters here, and only here."""
    for record in records:
        key, separator, judgement = record.rpartition("=")
        label, slash, reader = key.partition("/")
        if not separator or not slash or judgement not in ("match", "mismatch"):
            raise SystemExit(f"--record {record!r}: expected label/reader=match|mismatch")
        hits = [c for c in checks if c["label"] == label and c["reader"] == reader]
        if not hits:
            raise SystemExit(f"--record {record!r}: no such check ({label}/{reader})")
        for hit in hits:
            hit["match"] = judgement == "match"
    return checks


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
    ap.add_argument("--record", action="append", default=[], metavar="LABEL/READER=MATCH|MISMATCH",
                    help="one human judgement; repeat for every position that was looked at")
    a = ap.parse_args()
    # The tree this run STARTED on (PR-12): read before the first crop, not after the last one.
    head, dirty = pipeline_commit()
    compare = json.load(open(a.compare, encoding="utf-8"))
    wanted = {(r["group"], r["label"], r["reader"]) for r in compare.get("island_positions") or []}
    by_label = paths_by_label()
    os.makedirs(OUT, exist_ok=True)

    # The selection is by KEY, not by file: one entry per (group, label, reader), then every position of it.
    keys = sorted(wanted, key=lambda k: (k[0], k[1], k[2]))
    picked, seen = [], set()
    for key in keys:
        group, label, reader = key
        path = by_label.get((group, label))
        if not path:
            print(f"MISSING PATH {group}/{label}")
            return 1
        ref, found = measure(path)
        positions = sorted([p for p in (found.get(reader) or [])
                            if p.get("scope") == segment_order.SCOPE_ISLAND],
                           key=lambda p: (p["page"], p.get("band") or 0, p.get("run") or 0))
        if not positions:
            print(f"NO ISLAND POSITION {group}/{label}/{reader}")
            return 1
        for pos in positions:
            ident = (group, label, reader, pos["page"], pos.get("band"), pos.get("run"))
            if ident in seen:
                continue
            two = len(pos["words"]) == 2
            seg = _segment_for(ref, pos["page"], pos.get("band"), pos.get("run"),
                               tuple(pos["reversed_of"]))
            if seg is None:
                print(f"NO SEGMENT {group}/{label}/{reader} p{pos['page']} b{pos.get('band')}")
                return 1
            entry = render_entry(path, group, label, reader, "island", pos["page"], pos["words"],
                                 band=pos.get("band"), run=pos.get("run"), line=pos.get("line"),
                                 seg=seg, pos=pos)
            entry["scope"] = segment_order.SCOPE_ISLAND
            entry["two_word"] = two
            picked.append((group, label, reader, pos, entry))
            seen.add(ident)

    report = [entry for _g, _l, _r, _p, entry in picked]
    with open(os.path.join(OUT, "pr11-manual.json"), "w", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=1)
    counts = [{"group": e["group"], "label": e["label"], "reader": e["reader"], "page": e["page"],
               "band": e["band"], "run": e["run"], "scope": e["scope"], "two_word": e["two_word"],
               "words": len(e["words"]), "dpi": e["dpi"], "renderer": e["renderer"],
               "crop_sha256": _sha256(e["crop"]), "match": None} for e in report]
    apply_records(counts, a.record)
    payload = {"rule": "PR-11 manual check: island positions, 300 dpi, keys and counts only; "
                       "selection declared in the docstring",
               "checks": counts,
               "head": head, "dirty": dirty,
               "verdict": verdict_of(counts)}
    with open(a.counts_json, "w", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, ensure_ascii=False, indent=1) + "\n")
    print(f"\n{len(report)} island position(s); crops in {OUT}; counts in {a.counts_json}")
    print(f"head {head}{' (dirty)' if dirty else ''} · verdict {payload['verdict']}")
    return 0 if report else 1


if __name__ == "__main__":
    sys.exit(main())
