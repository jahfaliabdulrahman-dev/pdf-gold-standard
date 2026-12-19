#!/usr/bin/env python3
"""Guard: a `#`/`@`/`$`/… prefix sign attached to an LTR token carries no direction mark.

Why: UAX#9 classes those signs neutral. The left-edge punctuation branch of `direction_marks` used to
wrap an isolated `#593…` / `#161E1B` line in RLM … LRM, and both PDFKit and PDFium then read
`593531962 #` instead of `#593531962` (measured 2026-12-19, guide p6 and p14). The rule in
`fix_text_layer.ATTACHED_PREFIX` makes a gapless prefix sign part of the LTR run, so no mark is added.

Reads a built guide PDF (default `guide-v3-ar.pdf`), walks the text layer with the writer's own
`stream_glyphs`, and checks two things:
  1. no LRM/RLM glyph between a prefix sign and the alphanumerics of its token (p6 `#161E1B`, p14 `#593…`);
  2. a prefix sign attached to a LATIN LETTER token inside a line that carries RTL letters has an LRM
     directly before the sign (p13 `@Voice` — without it PDFKit reads `Voice@`; measured 2026-12-19d).
Mutation proof: on the pre-fix build (PR #94) both fail — five `#` lines for (1) and `@Voice` for (2).

Usage: python3 scripts/test_attached_prefix_marks.py [guide-v3-ar.pdf]
"""
import os
import re
import sys

import pikepdf

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..")))
sys.path.insert(0, HERE)

import fix_text_layer as F  # noqa: E402

TOKEN = re.compile(r"[#@$€£¥][0-9A-Za-z]")
LATIN_TOKEN = re.compile(r"[#@$€£¥][A-Za-z]")
RTL = re.compile(r"[\u0590-\u08ff]")
PREFIX = set("#@$€£¥")
LRM, RLM = "\u200e", "\u200f"


# a direction mark between the prefix sign and the token it is attached to: the pre-fix build has
# `\u200f#\u200e593…` — the LRM before the digits is what made both readers read `593… #`; the RLM before
# the sign is harmless and stays.
MARK_ON_TOKEN = re.compile(r"[#@$€£¥][\u200e\u200f][0-9A-Za-z]")


def main() -> int:
    pdf_path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(HERE), "guide-v3-ar.pdf")
    pdf = pikepdf.open(pdf_path)
    states = F.FontStates()
    checked = 0
    bad = []
    latin_checked = 0
    missing = []
    for pno, page in enumerate(pdf.pages, 1):
        fontmap = {str(k): v for k, v in page.Resources.get("/Font", {}).items()}
        streams = [page.Contents] if isinstance(page.Contents, pikepdf.Stream) else list(page.Contents)
        for cs in streams:
            glyphs = F.stream_glyphs(cs.read_bytes(), fontmap, states)
            for _y, row in F.lines_of(glyphs).items():
                ordered = sorted(row, key=F.line_x)
                chars = "".join(g[2] for g in ordered)
                plain = chars.replace(LRM, "").replace(RLM, "")
                if TOKEN.search(plain):
                    checked += 1
                    if MARK_ON_TOKEN.search(chars):
                        bad.append((pno, plain[:80], chars[:90]))
                if RTL.search(plain) and LATIN_TOKEN.search(plain):
                    for k in range(1, len(ordered) - 1):
                        if ordered[k][2] in PREFIX and ordered[k + 1][2][:1].isalpha() \
                                and ordered[k + 1][2][:1].isascii():
                            latin_checked += 1
                            if ordered[k - 1][2] != LRM:
                                missing.append((pno, plain[:80], chars[:90]))
                                break
    print(f"checked {checked} lines with an attached-prefix token; "
          f"{latin_checked} RTL line(s) with an attached Latin-letter token")
    if checked == 0 or latin_checked == 0:
        print("FAIL: the probe found no attached-prefix token — it is not reading the text layer")
        return 1
    for pno, plain, chars in bad[:10]:
        print(f"FAIL p{pno}: {plain!r} carries a direction mark: {chars!r}")
    if bad:
        print(f"FAIL: {len(bad)} line(s) carry a mark around an attached-prefix token")
        return 1
    for pno, plain, chars in missing[:10]:
        print(f"FAIL p{pno}: {plain!r} lacks an LRM before its prefix sign: {chars!r}")
    if missing:
        print(f"FAIL: {len(missing)} line(s) with an attached Latin-letter token have no LRM before the sign")
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
