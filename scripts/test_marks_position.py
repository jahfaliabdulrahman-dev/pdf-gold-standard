#!/usr/bin/env python3
"""A drawn-marks wrapper cuts no line of what MuPDF copies.

Usage: python3 scripts/test_marks_position.py built.pdf [built.pdf ...]

The writer draws the tashkeel inside a `/Span <</ActualText <FEFF0009>>>` wrapper. MuPDF writes that one tab where
the wrapper's FIRST glyph stands, and a mark stands off the line's pen: between two words the tab opened a line of
its own, and the next word another. A heading of the report was copied from «لا متوسط», before «القياس: خمسة
قرّاء،». The writer now opens each wrapper with an anchor on MuPDF's pen (`place_mark_anchors`).

MuPDF is read BOTH ways: straight from the page (`page.get_text()`) and through a display list (`mutool draw`, and
any viewer that keeps one). The two disagree: a list drops a node whose box is empty, so an anchor that only one
path sees is not an anchor.

The measure is the file against itself with the wrapped glyphs taken out: MuPDF must read the same lines in both.
Lines are compared without their white space — a tab between two words is printed below, it is not a cut. Also
held: the sentences of page 6 the owner heard are whole in the report AND carry no tab between their words
(a reader may stop there; which readers do is not known), and a copy of the file with the anchors taken out
(the wrapper as it was) FAILS the first measure in at least one file — a check never seen failing proves nothing.
"""
import json
import os
import re
import sys
import tempfile
import unicodedata

import pikepdf
import pymupdf

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from conformance.cmap import parse_tu  # noqa: E402

#: the source whose heard lines are held by name (the report and its print copy are printed from it): page 6, the
#: heading and both lines of «ماذا نقيس بالضبط؟» the owner heard out of order
HEARD_SOURCE, HEARD_PAGE = "report-v1.html", 6
HEARD = ("القياس: خمسة قراء، لا متوسط", "كلمات في ترتيبها، لا حروفا متفرقة: النص",
         "المستخرج يقارن بكلمات المصدر بترتيبها، فالكلمة")
PATHS = ("direct", "display-list")
fails = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (" - " + str(detail) if detail and not ok else ""))
    if not ok:
        fails.append(name)


def _is_wrapper(ins):
    if str(ins.operator) != "BDC" or not isinstance(ins.operands[1], pikepdf.Dictionary):
        return False
    return str(ins.operands[1].get("/ActualText", "")) == "\t"


def wrappers(instructions):
    """`[(first, last)]` instruction indexes of every marks wrapper, BDC and EMC included."""
    out, i = [], 0
    while i < len(instructions):
        if _is_wrapper(instructions[i]):
            j = i + 1
            while str(instructions[j].operator) != "EMC":
                j += 1
            out.append((i, j))
            i = j
        i += 1
    return out


def rewrite(source, target, dropped):
    """A copy of `source` without the instructions `dropped(instructions, page)` names."""
    with pikepdf.open(source) as pdf:
        for page in pdf.pages:
            instructions = list(pikepdf.parse_content_stream(page))
            drop = dropped(instructions, page)
            if drop:
                kept = [ins for k, ins in enumerate(instructions) if k not in drop]
                page.Contents = pdf.make_stream(pikepdf.unparse_content_stream(kept))
        pdf.save(target)


def wrapped_glyphs(instructions, _page=None):
    """No wrapper and no wrapped show; every positioning and font operator stays."""
    drop = set()
    for first, last in wrappers(instructions):
        drop |= {first, last} | {k for k in range(first, last) if str(instructions[k].operator) == "Tj"}
    return drop


def anchors(instructions, page):
    """What the writer put there for MuPDF: a wrapper's first show when it has its own `Tm` before it, the first
    mark's `Tm` right after it, and copies as U+200B. A wrapper's marks are placed with `Tm Td Tj`, then `Td Tj`,
    so no drawn mark stands between two `Tm`; a line-end space the writer put first does, and copies as U+0020."""
    drop, maps = set(), {}
    for first, last in wrappers(instructions):
        shows = [k for k in range(first, last) if str(instructions[k].operator) == "Tj"]
        if len(shows) < 2 or any(str(instructions[k].operator) != "Tm" for k in (shows[0] - 1, shows[0] + 1)):
            continue
        font = next(str(instructions[k].operands[0]) for k in range(shows[0], -1, -1)
                    if str(instructions[k].operator) == "Tf")
        if font not in maps:
            maps[font] = parse_tu(page.Resources.Font[font].ToUnicode.read_bytes().decode("latin-1"))
        if maps[font].get(int.from_bytes(bytes(instructions[shows[0]].operands[0]), "big")) == "\u200b":
            drop.add(shows[0])
    return drop


def lines_of(path, how):
    """Per page: the raw lines MuPDF reads, through the path named."""
    with pymupdf.open(path) as doc:
        pages = []
        for page in doc:
            if how == "direct":
                text = page.get_text()
            else:
                listed = page.get_displaylist().get_textpage(pymupdf.TEXTFLAGS_TEXT)
                text = pymupdf.TextPage(listed).extractText()
            pages.append([line for line in text.split("\n") if line.split()])
        return pages


def bare(page):
    return ["".join(line.split()) for line in page]


def differing_pages(a, b):
    return [n for n, (x, y) in enumerate(zip(a, b), 1) if bare(x) != bare(y)]


def plain(text, keep_tabs=False):
    """Without marks and controls; a run of white space is one space. `keep_tabs` leaves the wrapper's tab
    where MuPDF put it, so a sentence with a tab inside it does not read as whole."""
    text = unicodedata.normalize("NFKC", text)
    text = "".join(c for c in text if unicodedata.category(c) not in ("Mn", "Cf"))
    return re.sub(r"[^\S\t]+" if keep_tabs else r"\s+", " ", text).strip(" ")


def source_of(path):
    """The source the build names in its own manifest ("" when the file carries none)."""
    with pikepdf.open(path) as pdf:
        if "manifest.json" not in pdf.attachments:
            return ""
        return json.loads(pdf.attachments["manifest.json"].get_file().read_bytes()).get("source", "")


def measure(path, work):
    """Check one file; returns how many of its pages are cut once the anchors are taken out."""
    name = os.path.basename(path)
    with pikepdf.open(path) as pdf:
        count = sum(len(wrappers(list(pikepdf.parse_content_stream(page)))) for page in pdf.pages)
    check(f"{name}/wrappers-present", count > 0, "no marks wrapper in this file: nothing was measured")
    source = source_of(path)
    check(f"{name}/source-named", bool(source), "no manifest.json names the source: the heard lines cannot be required")
    control, unanchored = os.path.join(work, "control.pdf"), os.path.join(work, "unanchored.pdf")
    rewrite(path, control, wrapped_glyphs)
    rewrite(path, unanchored, anchors)
    bitten = 0
    for how in PATHS:
        read, want = lines_of(path, how), lines_of(control, how)
        cut = differing_pages(read, want)
        detail = ""
        if cut:
            have = set(bare(want[cut[0] - 1]))
            got = [line for line in read[cut[0] - 1] if "".join(line.split()) not in have]
            detail = f"pages {cut}; first on page {cut[0]}: {got[:3]}"
        check(f"{name}/{how}/lines-kept", not cut, detail)
        if source == HEARD_SOURCE:
            for label, keep_tabs, what in (("heard-line-whole", False, "no line carries"),
                                           ("heard-line-unbroken", True, "no line carries, with no tab inside,")):
                lines = [plain(line, keep_tabs) for line in read[HEARD_PAGE - 1]]
                for wanted in HEARD:
                    check(f"{name}/{how}/{label}", any(wanted in line for line in lines), f"{what} «{wanted}»")
        caught = differing_pages(lines_of(unanchored, how), want)
        bitten += len(caught)
        gaps = sum([line.split() for line in a] != [line.split() for line in b]
                   for a, b in zip(read, want) if bare(a) == bare(b))
        print(f"     {name}/{how}: {count} wrapper(s); without anchors {len(caught)} page(s) are cut; "
              f"with them, {gaps} page(s) keep every line but gain a gap inside one")
    return bitten


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    with tempfile.TemporaryDirectory() as tmp:
        bitten = sum(measure(pdf_path, tmp) for pdf_path in sys.argv[1:])
    check("bites-without-anchors", bitten > 0, "the anchors taken out were not noticed in any file")
    if fails:
        print(f"\nTEST FAILED: {fails}")
        raise SystemExit(1)
    print("\nTEST PASSED")
