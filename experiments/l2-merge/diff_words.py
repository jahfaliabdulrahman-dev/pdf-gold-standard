#!/usr/bin/env python3
"""Compare two `acrobat_gate.py --dump` files: per-page non-empty multiset deltas and empty-token counts.

    python experiments/l2-merge/diff_words.py base.txt candidate.txt
"""
import re
import sys
from collections import Counter


def pages(path):
    out, cur = {}, None
    for line in open(path, encoding="utf-8"):
        m = re.match(r"page (\d+): (\d+) words", line)
        if m:
            cur = int(m.group(1))
            out[cur] = []
            continue
        if cur is not None:
            out[cur].append(line[:-1] if line.endswith("\n") else line)
    return out


def main():
    if len(sys.argv) != 3:
        raise SystemExit("give base.txt candidate.txt")
    a, b = pages(sys.argv[1]), pages(sys.argv[2])
    bad = 0
    for p in sorted(a):
        ca, cb = Counter(a[p]), Counter(b[p])
        added = {k: v for k, v in (cb - ca).items() if k}
        removed = {k: v for k, v in (ca - cb).items() if k}
        if added or removed or ca[""] != cb[""]:
            print(f"page {p}: n {len(a[p])}->{len(b[p])} · empties {ca['']}->{cb['']} "
                  f"· added {added} · removed {removed}")
            bad += bool(added or removed)
    print("NON-EMPTY STRIPPED TOKENS IDENTICAL (Acrobat getPageNthWord default strips punctuation)"
          if not bad else "NON-EMPTY STRIPPED TOKEN DELTA — FAIL")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
