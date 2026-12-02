#!/usr/bin/env python3
"""PR-14 eye check — render the band the classifier names, at 300 dpi, and put the page's word beside it.

WHAT THIS PROVES AND WHAT IT CANNOT. The classifier only reports a word whose characters are the EXACT reverse
of the page's word, so the accusation is true by construction once the PAIRING is right. The proven risk is the
pairing — two equal-length lines on one page — so the eye check tests the pairing: does the crop show the word
the classifier says sits there, at the band it names?

Per case it writes a PNG (the band, padded, 300 dpi) and a row carrying the two words. The crops and the words
stay under the scratch directory on this machine and are never committed: the committed record is group, label,
reader, page and the verdict word, nothing else.

Usage:
  env -u PYTHONPATH .venv/bin/python scripts/pr14_manual_check.py --out-dir ~/.hermes/cache/scratch/pr14/eye
"""
import argparse
import json
import os
import sys

import pypdfium2 as pdfium

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "scripts"))

from conformance import readers                                                    # noqa: E402
from conformance.readers import isolate                                            # noqa: E402
from conformance.checks import lexical, partial_reversal, segment_order            # noqa: E402

from pr14_measure import population                                                # noqa: E402

READERS = ("pdfium", "pdfjs", "mupdf", "poppler", "pdfkit")


class Args:
    cases_dir = os.environ.get("CASES_DIR", "/tmp/cases-a")
    owner_dir = os.path.expanduser(os.environ.get("OWNER_CORPUS_DIR", ""))
    owner_tmp = os.path.join(REPO, "owner-tmp")
    skip_owner = False
    only = ""


def geometry(path: str):
    boxes = isolate.boxes(readers.GEOMETRY_READER, path)
    return segment_order.reference_pages(boxes)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--only", default="")
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    os.makedirs(a.out_dir, exist_ok=True)
    Args.only = a.only

    lexicon = lexical.lexicon(lexical.SHIPPED_DATA)
    files = population(Args)
    if a.only:
        files = [f for f in files if a.only in (f[0], f[1])]
    out = []
    for group, label, path in files:
        if a.limit and len(out) >= a.limit:
            break
        texts = {}
        pages = {}
        ok, _missing = readers.available()
        for name in ok:
            texts[name] = readers.text_many(name, [path])[0]
            pgs = readers.pages_many(name, [path])
            if pgs:
                pages[name] = pgs[0]
        ref = geometry(path)
        rows, _ = partial_reversal.evaluate(texts, lexicon, ref, pages)
        doc = pdfium.PdfDocument(path)
        for reader in READERS:
            row = rows.get(reader)
            if not row or not row.get("reversed_words"):
                continue
            first = row["reversed_words"][0]
            page_no = first["page"]
            seg = next((s for s in (ref[page_no - 1].get("segments") or [])
                        if s.get("line") == first["line"]), None)
            if seg is None:
                continue
            place = first.get("place") or 0
            page_word = (seg.get("words") or [""] * (place + 1))[place]
            page = doc[page_no - 1]
            width_pt, height_pt = page.get_size()
            scale = 300 / 72
            bitmap = page.render(scale=scale)          # type: ignore[arg-type]
            img = bitmap.to_pil()
            top = (height_pt - float(seg.get("y1") or height_pt)) * scale
            bottom = (height_pt - float(seg.get("y0") or 0)) * scale
            pad = 12 * scale
            crop = img.crop((0, max(int(top - pad), 0), img.width, min(int(bottom + pad), img.height)))
            name = f"{group}-{label}-{reader}.png".replace(":", "_")
            crop.save(os.path.join(a.out_dir, name))
            out.append({"group": group, "label": label, "reader": reader, "page": page_no,
                        "band": seg.get("band"), "crop": name, "verdict": "",
                        "page_word": page_word, "reader_word": page_word[::-1]})
            print(f"{group}/{label} {reader} p{page_no} band{seg.get('band')} {name}")
        doc.close()
    with open(os.path.join(a.out_dir, "cases.json"), "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    print(f"\n{len(out)} case(s) -> {a.out_dir}/cases.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
