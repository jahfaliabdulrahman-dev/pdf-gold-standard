#!/usr/bin/env python3
"""The blind spot of the brief's digest, measured: `/CIDToGIDMap` and the house-key mark array.

`abfix.py` hashes exactly what the brief names (content, `/ToUnicode`, `/W`) — and `process()` also writes a
`/CIDToGIDMap` alias stream (`FontState.finish`) and a `/PLMarkCids` array. Neither `scripts/layer_sha.py`
(content + `/ToUnicode`) nor the two checks built on it (`test_fix_text_layer_parity`, the invoice layer seal)
can see those two structures, so the A/B table alone does not cover them. This instrument closes the gap
without touching `layer_sha`'s sealed constants: same documents, same font-page walk as `abfix.py`, a sha256
per structure.

Usage: abdeep.py BEFORE.pdf AFTER.pdf [BEFORE.pdf AFTER.pdf ...]  →  one JSON line per pair, exit 1 on any
difference. Run it on the very outputs `abfix.py` produced in the same round.
"""
import hashlib
import json
import os
import sys

import pikepdf

PROJ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, PROJ)
sys.path.insert(0, os.path.join(PROJ, "scripts"))

from fix_text_layer import _house_key                      # noqa: E402

KEY = _house_key()


def probe(path: str) -> dict:
    out = {}
    with pikepdf.open(path) as pdf:
        for pno, page in enumerate(pdf.pages, 1):
            fonts = (pikepdf.Page(page).resources or {}).get("/Font") or {}
            for name, font in sorted((str(k), v) for k, v in fonts.items()):
                for index, descendant in enumerate(font.get("/DescendantFonts") or []):
                    cmap = descendant.get("/CIDToGIDMap")
                    if cmap is None:
                        data = b"<absent>"
                    elif isinstance(cmap, pikepdf.Stream):
                        data = cmap.read_bytes()
                    else:                                   # a name such as /Identity: record the name
                        data = b"<name:" + str(cmap).encode() + b">"
                    out[f"{pno}/{name}/{index}/cid2gid"] = hashlib.sha256(data).hexdigest()[:16]
                marks = font.get(KEY)
                out[f"{pno}/{name}/marks"] = "missing" if marks is None else hashlib.sha256(
                    repr([[float(x) for x in mark] for mark in marks]).encode()).hexdigest()[:16]
    return out


def main() -> int:
    args = sys.argv[1:]
    if not args or len(args) % 2:
        raise SystemExit(__doc__.strip().splitlines()[-1])
    bad = 0
    for before, after in zip(args[0::2], args[1::2]):
        a, b = probe(before), probe(after)
        diff = sorted(key for key in set(a) | set(b) if a.get(key) != b.get(key))
        bad += bool(diff)
        print(json.dumps({"before": before, "after": after, "structures": len(a),
                          "house_key": KEY, "identical": not diff, "differing": diff}))
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
