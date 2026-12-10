#!/usr/bin/env python3
"""Count `FontState` constructions in one `fix_text_layer.process()` call — the number the fix moves.

The defect was a `setdefault` whose default is evaluated on every call, so the discarded work is invisible
in the output and in the timing of anything but the writer. This instrument names it: it swaps the module
global `FontState` for a factory that counts per font object and delegates to the real class.

usage: count_fontstate.py --module-dir DIR RAW.pdf OUT.pdf
"""
import argparse
import collections
import os
import sys
import time

PROJ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--module-dir", required=True)
    parser.add_argument("raw")
    parser.add_argument("out")
    args = parser.parse_args()
    sys.path.insert(0, PROJ)
    sys.path.insert(0, os.path.abspath(args.module_dir))
    import fix_text_layer                                    # noqa: E402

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
    print(f"fonts {len(counts)} · constructions {sum(counts.values())} · "
          f"max per font {max(counts.values()) if counts else 0} · {elapsed:.3f} s")
    print(dict(counts))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
