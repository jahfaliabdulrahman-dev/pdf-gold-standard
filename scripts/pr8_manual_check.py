#!/usr/bin/env python3
"""PR-8 condition ح — the manual page check: pick by a declared rule, render, look.

Selection rule, declared BEFORE looking at any position:
  · the populations section ٢ of the assignment names: `owner-tmp`, the SDK samples, and the four house
    documents (`doc:*`). The calibration files are the owner's graded set and are not re-graded here.
  · the first five `new` and the first five `dropped`, sorted by (group, label, reader, page, line);
  · at most one position per (file, reader), so five looks are five independent looks.

For every selected key it prints the reader's words and the page's words (the reference) and saves a 300-dpi
crop of the BAND the reference names (`band`, not the encoded `line`). The crops stay on the machine that owns
the files: `$PR8_MANUAL_OUT` defaults to the scratch directory, never the repository. Verdicts (matches the eye or not)
are recorded by hand in the README with keys and numbers only.
"""
import glob
import json
import os
import sys

REPO = os.environ.get("PR8_REPO") or os.getcwd()
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "scripts"))

import pymupdf                                                             # noqa: E402
from conformance.readers import GEOMETRY_READER, isolate, available, text_many, pages_many  # noqa: E402
from conformance.checks import lexical, segment_order                      # noqa: E402
from pr7_measure import population                                          # noqa: E402
from retired_segment_order import majority_rule                             # noqa: E402

ART = os.path.join(REPO, "docs", "checker-v0", "measurements", "pr8", "segment-order-before-after.json")
OUT = os.path.expanduser(os.environ.get("PR8_MANUAL_OUT", "~/.hermes/cache/scratch/pr8-manual"))
WANT = 5


def paths_by_label() -> dict[tuple[str, str], str]:
    owner = os.path.expanduser(os.environ.get("OWNER_CORPUS_DIR", "~/Projects/.owner-corpus-55"))
    rows = population(owner, os.environ.get("CASES_DIR", "/tmp/cases-a"), REPO, [])
    out = {(group, label): path for group, label, path in rows}
    for i, path in enumerate(sorted(glob.glob(os.path.join(REPO, "owner-tmp", "*.pdf")), key=os.path.basename), 1):
        out[("owner-tmp", f"tmp-{i:02d}")] = path
    return out


def main() -> int:
    art = json.load(open(ART, encoding="utf-8"))
    paths = paths_by_label()
    # Declared population: the three sets whose verdicts this PR changes and whose pages the eye can arbitrate
    # (SDK, house + corpus, owner-tmp). The calibration files are the owner's graded set — not re-graded here.
    ELIGIBLE = {"zatca", "owner-tmp"}

    def eligible(row):
        """The populations section ٢ of the assignment names: owner-tmp, SDK, and the four house documents."""
        return row["group"] in ELIGIBLE or (row["group"] == "clean" and row["label"].startswith("doc:"))
    chosen = []
    for kind in ("new", "dropped"):
        entries = [(row["group"], row["label"], e["reader"], e.get("page") or 0, e.get("line") or 0)
                   for row in art["files"] if eligible(row) for e in (row.get(kind) or [])]
        entries.sort()
        # one file and one reader per key at most: repeats of the same page+reader are not five independent looks
        seen, picked = set(), []
        for group, label, reader, page, line in entries:
            if (group, label, reader) in seen:
                continue
            seen.add((group, label, reader))
            picked.append((kind, group, label, reader, page, line))
            if len(picked) == WANT:
                break
        chosen += picked

    ok, _ = available()
    vocab = lexical.lexicon()
    os.makedirs(OUT, exist_ok=True)
    report = []
    for kind, group, label, reader, page, line in chosen:
        path = paths.get((group, label))
        if not path:
            print(f"MISSING {group}/{label}")
            continue
        boxes = isolate.boxes(GEOMETRY_READER, path)
        ref = segment_order.reference_pages(boxes)
        texts = {n: text_many(n, [path])[0] for n in ok}
        pages = {n: pages_many(n, [path])[0] for n in ok}
        seg = next((s for s in ref[page - 1]["segments"] if s["line"] == line), None) if page else None
        entry = {"kind": kind, "group": group, "label": label, "reader": reader, "page": page, "line": line,
                 "page_words": list(seg["display"]) if seg else None}
        if kind == "new" and seg:
            found, _stats = segment_order.evaluate({reader: texts[reader]}, vocab, ref, pages)
            pos = next((p for p in (found.get(reader) or []) if p["page"] == page and p["line"] == line), None)
            entry["reader_words"] = list(pos["display"]) if pos else None
        else:
            # The retired rule needs a jury: run it on every reader that read, then take this reader's rows.
            before, _j = majority_rule(texts, vocab, pages)
            cand = [p for p in (before.get(reader) or []) if (p.get("page") or 0) == page]
            entry["reader_words"] = list(cand[0]["display"]) if cand else None
            entry["majority_of"] = list(cand[0]["reversed_of"]) if cand else None
        if seg or page:
            doc = pymupdf.open(path)
            doc_page = doc[page - 1]
            height = doc_page.rect.height
            if seg:
                clip = pymupdf.Rect(0, max(height - float(seg["y1"]) - 4, 0),
                                    doc_page.rect.width, min(height - float(seg["y0"]) + 4, height))
            else:
                clip = doc_page.rect                    # no band: the whole page is the evidence
            pix = doc_page.get_pixmap(dpi=300, clip=clip)
            name = f"{kind}-{group}-{label}-{reader}-p{page}.png".replace(" ", "_")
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
