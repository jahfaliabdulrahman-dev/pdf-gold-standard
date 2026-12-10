#!/usr/bin/env python3
"""A/B identity of the text layer: ONE raw Chrome PDF in, two writers out, one digest each.

The claim under test is that making `FontState` a get-then-insert changes only WHEN the object is built,
never WHAT the writer emits. So the proof is not a description of the diff: the same raw file is passed
through `fix_text_layer.process` twice — once with the base commit's module, once with the branch's — and
the outputs are hashed over EXACTLY the three structures the brief names:

    every page content stream, every /ToUnicode, every descendant /W.

This is the brief's measurement digest, not the product's layer hash: `scripts/layer_sha.py` is the one hash
the parity test and the invoice layer seal share (content + ToUnicode only). Keeping this instrument separate
is deliberate — its definition is fixed by the requirement, and folding `/W` into `layer_sha` would move the
sealed constants those two checks pin. What `process()` also writes and this digest does NOT cover — the
`/CIDToGIDMap` alias stream and the house-key mark array — is covered by `test_invoice_layer_seal.py` and by
`test_fix_text_layer_parity.py`, which must both stay green beside this table.

Font order is imposed by resource NAME: `pikepdf`'s Dictionary does not iterate in the file's order (measured
on one raw file: two opens gave `/F5,/F7,/F4` and `/F4,/F5,/F7`), so hashing in that order moved the digest
between two opens of the SAME bytes and would have reported a false regression.

usage: abfix.py --module-dir DIR --label NAME --out OUT.pdf RAW.pdf
       abfix.py --hash-only PDF [PDF ...]

--module-dir is a directory holding the `fix_text_layer.py` under test (a copy of the base commit, or
`scripts/`). The digest is the first 16 hex characters of sha256, the width the brief's A/B values use.
"""
import argparse
import hashlib
import json
import os
import sys

PROJ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _plain(value):
    """A pikepdf value as a JSON-serialisable tree, so `/W` has ONE stable spelling on both sides."""
    import pikepdf

    if isinstance(value, pikepdf.Array):
        return [_plain(v) for v in value]
    if isinstance(value, pikepdf.Dictionary):
        return {str(k): _plain(v) for k, v in value.items()}
    try:
        return float(value)
    except (TypeError, ValueError):
        return str(value)


def digest(path: str) -> str:
    """sha256 over content + ToUnicode + every descendant's /W — first 16 hex characters."""
    import pikepdf

    h = hashlib.sha256()
    pages_seen = fonts_seen = 0
    with pikepdf.open(path) as pdf:
        for page in pdf.pages:
            pages_seen += 1
            contents = page.obj.get("/Contents")
            if contents is None:
                streams = []
            elif isinstance(contents, pikepdf.Array):
                streams = list(contents)
            else:
                streams = [contents]
            for stream in streams:
                h.update(b"content\0")
                h.update(stream.read_bytes())
                h.update(b"\0")
            # `Page.resources` follows `/Resources` inheritance; `page.obj.get("/Resources")` would raise on
            # an inherited page (reproduced on a constructed one) — the same trap `layer_sha.py` documents.
            resources = pikepdf.Page(page).resources or {}
            fonts = resources.get("/Font") or {}
            for _name, font in sorted(((str(k), v) for k, v in fonts.items()), key=lambda item: item[0]):
                fonts_seen += 1
                tu = font.get("/ToUnicode")
                h.update(b"tounicode\0")
                h.update(tu.read_bytes() if tu is not None else b"\0missing\0")
                h.update(b"\0")
                descendants = font.get("/DescendantFonts")
                h.update(b"w\0")
                for descendant in descendants or []:
                    widths = descendant.get("/W")
                    h.update(json.dumps(_plain(widths), separators=(",", ":"), sort_keys=True).encode())
                    h.update(b"\0")
                h.update(b"\0")
    if not pages_seen:
        raise SystemExit(f"{path}: no pages — refusing to digest an empty document")
    return h.hexdigest()[:16]


def run_writer(module_dir: str, raw: str, out: str) -> None:
    """Import the `fix_text_layer` under test and rewrite the text layer of `raw` into `out`."""
    sys.path.insert(0, PROJ)
    sys.path.insert(0, os.path.abspath(module_dir))
    import fix_text_layer                                     # noqa: E402

    got = os.path.abspath(fix_text_layer.__file__)
    want = os.path.join(os.path.abspath(module_dir), "fix_text_layer.py")
    if got != want:
        raise SystemExit(f"imported {got}, not the module under test {want}")
    fix_text_layer.process(raw, out, strict_widths=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--module-dir")
    parser.add_argument("--label", default="")
    parser.add_argument("--out")
    parser.add_argument("--hash-only", action="store_true")
    parser.add_argument("raw", nargs="+")
    args = parser.parse_args()
    if args.hash_only:
        # The digest is computed TWICE and both values are printed: an instrument whose own value moves
        # between two opens of one file (measured once, from `pikepdf`'s dictionary order) must say so
        # instead of publishing the first number — and must FAIL, not merely print.
        unstable = 0
        for path in args.raw:
            first, second = digest(path), digest(path)
            unstable += first != second
            print(json.dumps({"file": path, "sha256": hashlib.sha256(open(path, "rb").read()).hexdigest(),
                              "layer": first, "layer_again": second, "stable": first == second}))
        return 1 if unstable else 0
    if not (args.module_dir and args.out):
        parser.error("--module-dir and --out are required unless --hash-only")
    run_writer(args.module_dir, args.raw[0], args.out)
    print(json.dumps({"label": args.label, "raw": args.raw[0], "out": args.out,
                      "raw_sha256": hashlib.sha256(open(args.raw[0], "rb").read()).hexdigest()[:16],
                      "raw_layer": digest(args.raw[0]), "out_layer": digest(args.out),
                      "out_sha256": hashlib.sha256(open(args.out, "rb").read()).hexdigest()}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
