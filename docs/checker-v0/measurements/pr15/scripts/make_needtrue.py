#!/usr/bin/env python3
"""PR-15 stage A — the same broken AP with /NeedAppearances true.

This is the level test: the saved AP is A-chrome-filled's, only the flag
changes. A viewer that regenerates may repair it; one that draws the AP does
not. The assignment declares `true -> medium`; this file measures the claim.
"""
import argparse

import pikepdf


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="src", required=True)
    ap.add_argument("--out", dest="dst", required=True)
    a = ap.parse_args()
    pdf = pikepdf.open(a.src)
    pdf.Root.AcroForm["/NeedAppearances"] = True
    pdf.save(a.dst)
    print(f"NeedAppearances true -> {a.dst}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
