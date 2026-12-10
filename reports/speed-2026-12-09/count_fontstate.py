#!/usr/bin/env python3
"""Count `FontState` constructions in one `fix_text_layer.process()` call — the number the fix moves.

The defect was a `setdefault` whose default is evaluated on every call, so the discarded work is invisible
in the output and in the timing of anything but the writer. This instrument names it: it swaps the module
global `FontState` for a factory that counts per font object and delegates to the real class.

The imported module is asserted to be the one under `--module-dir`, and its sha256 is recorded with the
result, for the reason `abfix.py` and `test_fontstate_once.py` state: a `--module-dir` that silently falls
back to `scripts/` would publish the fixed module's count as the "before" one.

usage: count_fontstate.py --module-dir DIR [--label NAME] [--json FILE] RAW.pdf OUT.pdf
"""
import argparse
import collections
import hashlib
import json
import os
import sys
import time

PROJ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _display(path: str) -> str:
    """A path as `$REPO`/`$HOME` — the artifact is public and names the tree, not the machine."""
    return path.replace(PROJ, "$REPO").replace(os.path.expanduser("~"), "$HOME")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--module-dir", required=True)
    parser.add_argument("--label", default="")
    parser.add_argument("--json")
    parser.add_argument("raw")
    parser.add_argument("out")
    args = parser.parse_args()
    sys.path.insert(0, PROJ)
    sys.path.insert(0, os.path.abspath(args.module_dir))
    import fix_text_layer                                    # noqa: E402

    module = os.path.abspath(fix_text_layer.__file__)
    want = os.path.join(os.path.abspath(args.module_dir), "fix_text_layer.py")
    if module != want:
        raise SystemExit(f"imported {module}, not the module under test {want}")
    with open(module, "rb") as fh:
        module_sha = hashlib.sha256(fh.read()).hexdigest()

    real = fix_text_layer.FontState
    counts: collections.Counter = collections.Counter()

    def counted(font):
        counts[font.objgen] += 1
        return real(font)

    setattr(fix_text_layer, "FontState", counted)
    start = time.perf_counter()
    try:
        fix_text_layer.process(args.raw, args.out, strict_widths=True)
    finally:
        setattr(fix_text_layer, "FontState", real)
    elapsed = time.perf_counter() - start
    result = {"label": args.label, "module": _display(module), "module_sha256": module_sha,
              "raw_sha256": hashlib.sha256(open(args.raw, "rb").read()).hexdigest(),
              "fonts": len(counts), "constructions": sum(counts.values()),
              "max_per_font": max(counts.values()) if counts else 0,
              "per_font": {str(k): v for k, v in counts.items()}, "seconds": round(elapsed, 3)}
    print(f"fonts {result['fonts']} · constructions {result['constructions']} · "
          f"max per font {result['max_per_font']} · {elapsed:.3f} s")
    print(dict(counts))
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(result, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
