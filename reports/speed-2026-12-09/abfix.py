#!/usr/bin/env python3
"""A/B identity of the text layer: ONE raw Chrome PDF in, two writers out, one digest each.

The claim under test is that making `FontState` a get-then-insert changes only WHEN the object is built,
never WHAT the writer emits. So the proof is not a description of the diff: the same raw file is passed
through `fix_text_layer.process` twice — once with the base commit's module, once with the branch's — and
the outputs are hashed over the three things the text layer is made of:

    every page content stream, every /ToUnicode, every descendant /W — in page/font order.

Those are exactly the structures `process()` rewrites (content streams, ToUnicode CMaps, width tables), so a
digest that matches is the statement «the writer wrote the same layer», not a proxy for it.

usage: abfix.py --module-dir DIR --label NAME --out OUT.pdf RAW.pdf
       abfix.py --hash-only PDF [PDF ...]

--module-dir is a directory holding the `fix_text_layer.py` under test (the base copy, or `scripts/`).
The digest is the first 16 hex characters of sha256, matching the reviewer's A/B values in the brief.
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
    """sha256 over content + ToUnicode + /W, in page/font order — first 16 hex characters."""
    import pikepdf

    h = hashlib.sha256()
    pages_seen = fonts_seen = 0
    with pikepdf.open(path) as pdf:
        for page in pdf.pages:
            pages_seen += 1
            contents = page.get("/Contents")
            streams = [contents] if isinstance(contents, pikepdf.Stream) else list(contents or [])
            for stream in streams:
                h.update(b"content\0")
                h.update(stream.read_bytes())
                h.update(b"\0")
            fonts = page.Resources.get("/Font", {})
            # `pikepdf`'s Dictionary iteration is NOT the file's insertion order: measured on one raw file,
            # two opens gave `/F5,/F7,/F4` and `/F4,/F5,/F7`. Hashing in that order moved the digest between
            # two opens of the SAME bytes — a false regression in the A/B. So the order is imposed here
            # (page order, then font NAME order) and the name is hashed with the data: a renamed font is a
            # different layer, and a re-ordered dictionary is not.
            for name, font in sorted(((str(k), v) for k, v in fonts.items()), key=lambda item: item[0]):
                fonts_seen += 1
                h.update(b"font\0")
                h.update(name.encode())
                h.update(b"\0")
                tu = font.get("/ToUnicode")
                h.update(b"tounicode\0")
                h.update(tu.read_bytes() if tu is not None else b"\0missing\0")
                h.update(b"\0")
                descendants = font.get("/DescendantFonts")
                widths = None
                if descendants is not None and len(descendants):
                    widths = descendants[0].get("/W")
                h.update(b"w\0")
                h.update(json.dumps(_plain(widths), separators=(",", ":"), sort_keys=False).encode())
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
        # instead of publishing the first number.
        for path in args.raw:
            first, second = digest(path), digest(path)
            print(json.dumps({"file": path, "sha256": hashlib.sha256(open(path, "rb").read()).hexdigest(),
                              "layer": first, "layer_again": second, "stable": first == second}))
        return 0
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
