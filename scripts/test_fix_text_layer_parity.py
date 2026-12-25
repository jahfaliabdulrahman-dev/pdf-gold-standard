#!/usr/bin/env python3
"""The writer must not change the text layer it is handed.

The audit's acceptance is byte-identical output on the four shipped documents. The whole PDF is NOT
byte-identical between two runs of the OLD writer either — pikepdf reassigns object numbers — so the
invariant that matters is the layer: per page, the content stream bytes and the /ToUnicode bytes of every
font.

The constants below are the layer of the SECOND pass — the writer run over a document this writer built — and
they moved once, deliberately, with the pen fix (f1ba458): the invisible copies of a lam-alef cluster are now
written at the glyph's own x instead of the line origin, so `report` and `report-print` carry different copy
bytes than the pre-fix build. That is the change working, not the writer drifting: the 150 dpi render of both
documents is identical page for page before and after the second pass (`render_sha.py --same`:
`SAME · 17 vs 17`), and the pen only moves copies that draw nothing. Any OTHER movement here is a regression.

`najd.pdf` is built locally with a font that CI does not ship; the test skips it by name when absent and the
delivery report carries its local measurement.

The guide moved once more with the Edition 3.0 17-page redesign (emerald/gold layout, Amiri display
pairing, full F1–F3b scope); `report`, `report-print`, and `najd` remain unchanged byte-for-byte.

The four moved again with the Acrobat tiled-gradient fix (2026-12-09): the documents now print
«٤٠ فحصا / ٦٤ عطلا» instead of «٣٩ / ٦٣», and the guide/report/najd backgrounds are solid fills. The
writer itself did not move: the SECOND pass renders pixel-identical to the first on every page of all
four (`render_sha.py --same`: SAME · 17/17 · 17/17 · 17/17 · 11/11), so these are content changes,
re-seated deliberately — not writer drift.

The guide and najd moved once more with the WCAG text-ink fix (2026-12-09): gold text uses #84622A
and najd's primary/muted text uses its darker inks, while the ornamental fills are untouched. The
second pass again renders pixel-identical to the first (`render_sha.py --same`: SAME · 17 vs 17 and
SAME · 11 vs 11), so the layer changed because the visible text colour changed, not because the
writer moved. `report` and `report-print` carry no such text and remained byte-identical.

The guide alone moved again with the v3.0.2 content sync (2026-12-09): pages 12–14 now print the
invoice suite's sealed count (278), the accepted type codes, the F3b copy fraction, and eight upstream
reports, plus the WCAG/axe and Acrobat cards. `render_sha.py` against the v3.0.1 build shows the other
14 pages SAME and only 12–14 MOVED; the second pass is still the invariant, not a writer move.

The guide moved once more in the PR #72 repair round (2026-12-09): the gate prints ٤١ فحصا / ٦٥ عطلا,
the type-code list uses Arabic commas and a no-wrap span, the report rows are generated from
BUG_REPORTS, and the WCAG/Acrobat wording was corrected. The guide's layer hash was re-seated after
`fix_text_layer.py` on the published file rendered SAME on all 17 pages at 150 dpi; report, report-print
and najd were not rebuilt here (the build-guide job skips them by name).

C1 (2026-12-10) re-seats guide/report/report-print: the gap letter is a duplicate glyph with hmtx = /W
and there is no U+2060 or hidden copy, so the second pass writes a different layer. The reseat is the
invariant, not the bytes: a SECOND writer pass over the C1 build is idempotent (2nd and 3rd hashes equal),
and the 2nd pass renders SAME on all 17 pages at 150 dpi. New goldens are the 2nd-pass hashes below;
najd was not rebuilt and keeps its old golden until it is.

The guide moved again with the roles/tagging fix (2026-12-11): the 14 text MCIDs under NonStruct became
real source elements (cover chips, TOC header, section h2, figure rows, back-cover version), so the page
content streams changed. It moved once more with the measured line-break space (P2-5): Chrome drops the
collapsible space at a wrap, and Acrobat read «من» + «خمسين» as one token; one mapped empty CID now carries
U+0020 at that wrap. The second pass is idempotent (pass1 = pass2 = e849d598…) and renders SAME 17/17 at
150 dpi; Acrobat reads **2542** words (the one corrected boundary, no blank token), 0 reversed, 0 repeated.
The reseat is the content change, not the writer: this batch rebuilt report and report-print too; both are
pixel-SAME against the previous CI artifacts, and their second pass is idempotent. najd was not built here.

P1-6 (2026-12-11) makes the line-break space a RULE: every break inside one text block — the element that
directly owns the content item in /StructTreeRoot /ParentTree, or its nearest TEXT_BLOCK_ROLE — whose source
carries a space takes a mapped U+0020 at the line's logical end, in the line's own font and size, shown
before the line's first show (the line is emitted in visual order, so the logical end is its first show and
every RTL reader reverses it to the line's last character). The word list `{"من"}` is gone. Measured: guide
111 insertions, report and report-print 44 each, invoice 0 (its six geometric candidates are cell
boundaries); PDFium, poppler, pdf.js, PDFKit and PDFMiner see 0 changed pages in the guide and only two
intended word splits in the report/print («بترتيبل» PDFKit, «٢MuPDF» MuPDF); MuPDF reads the spaces at the
line's start (its bidi guess for a lone space is 0 when the show before it ends LTR) with the word sequence
unchanged. Pass1 = pass2 on all three (328b7526…, ee49316c…, 9a03bc38…) and SAME 17/17 at 150 dpi;
Acrobat reads **2542** words, 0 reversed, 0 repeated, 0 broken joins. najd was not built here.


The guide moved once more with the L-1 band-structure fix (2026-12-11): the nine bands are now
`h2.band-h` + `p.band-tx` instead of one `div.band[role=paragraph]`, so Chrome's text blocks and the
line-break-space insertion changed. The second pass is idempotent (pass2 = pass3 = 5627acd4…) and
renders SAME on all 17 pages at 150 dpi; Acrobat reads the same 2542 words (0 reversed, 0 repeated,
0 broken joins) and PDFium/poppler see 0 changed pages. The reseat is the content change, not writer
drift; report and report-print keep their hashes (not rebuilt here).

P2-7 (2026-12-11) re-seats report and report-print: the roles repair in `report-v1.html` gives 205 text MCIDs
a semantic source element, so `feature_actualtext` no longer creates the 35 synthetic paragraphs and the
content streams carry fewer `/Span /ActualText` wrappers (40 → 39). The text itself is unchanged — Acrobat
still reads 1760 words with 0/97 and 0/98 diacritised — and the second pass is idempotent (pass 2 and pass 3
hash equal) and renders SAME on all 17 pages at 150 dpi. The guide and najd were not rebuilt here.
P1 (2026-12-12) re-seats guide/report/report-print: the writer now merges adjacent `/ReversedChars`
runs on one baseline, so every page's content stream changed. The second pass is idempotent (the
pass-3 hash equals the pass-2 hash below) and renders SAME on all 17 pages at 150 dpi; the hashes in
this block are the second-pass layer of the P-1 build, confirmed by CI run 48905752190. The reseat
is the content change, not writer drift. najd was not rebuilt and keeps its old golden until it is.
P2-3 (2026-12-12) re-seats report and report-print only: source U+06ED (ARABIC SMALL LOW MEEM) after
«خَيْرٌ» is removed at the source and at the fetch boundary, so the content stream and the text layer
change on page 10 only. Pass 3 equals pass 2 and the second pass renders SAME 17/17. The guide is
unchanged; najd remains unbuilt.
F-5 deletion (2026-12-19) re-seats guide/report/report-print: the invisible `3 Tr` table separator
was removed from the build by owner decision (VoiceOver reading in Preview identical with and without
it; zero pixel change). The goldens below are the second-pass hashes after the deletion; najd has no
tagged table cells and keeps its golden.

The raised-badge merge (2026-12-19) re-seats the guide golden only: `merge_raised_short_blocks` now opens
the short unit's marked-content first and nests the same-baseline line units inside it, drawing the short
unit's own glyphs last, so the glyph order stays the x-order merge that fixes the copy while the badge's
MCID stays ahead in draw order (screen-reader draw-order: declared same-line RTL 76/76, hard 0).
Pass 3 equals pass 2 (4fefccf0…) and the second pass renders SAME 17/17 at 150 dpi against the branch
build; report/report-print merge zero groups and keep their goldens.

F-5 (2026-12-13) re-seats guide/report/report-print: the approved table separator adds one invisible
`3 Tr` text object per TH/TD (28/48/48). `fix_text_layer` masks those blocks from the pen and glyph
walks and leaves them byte-for-byte in the output; measured after the second pass: separator count and
positions identical (28/48/48, 0 moved), pass 3 equals pass 2 on all three, and the second pass renders
SAME 17/17. The goldens below are the second-pass hashes of the F-5 build; the visible text layer is
unchanged. najd remains unbuilt and keeps its golden.

v3.1.0 housekeeping (2026-12-14) re-seats the guide golden only (`guide-v3.html` / `guide-v3-ar.pdf`,
Edition 3.1 content sync); the `report` and `report-print` goldens are unchanged byte-for-byte.
The p13 correction (2026-12-14) re-seats the guide golden again (`guide-v3.html` typo «يحرس» and
Arabic-Indic «١٤ حارسا» replacing the bdi-wrapped 14): pass 3 equals pass 2 and the second pass renders
SAME 17/17 at 150 dpi; report and report-print are untouched and keep their goldens.

The attached-prefix direction-mark fix (2026-12-19) re-seats the guide golden only: a neutral prefix sign
(`# @ $ € £ ¥`) attached with no gap to an LTR run no longer takes the LRM before the run in
`direction_marks`' left-edge punctuation branch (`\u200f#\u200e593…` → `\u200f#593…` on p6 and p14).
Pass 3 equals pass 2, pixel diff is zero on all 17 pages, and report/report-print have no such line and
keep their goldens byte-for-byte.

The RTL-context prefix LRM (2026-12-19d) re-seats the guide golden once more: a prefix sign attached to a
Latin LETTER token inside a line that carries RTL letters gets an LRM directly before the sign (`@Voice`
p13 — PDFKit read `Voice@` without it; measured `1573 → 1571` preview errors, 0 pixel diff). Report and
report-print keep their goldens byte-for-byte (no such line). The same rule also fixes najd p1
(`aziz4ai@` → `@aziz4ai`, preview 491 → 489, pixel diff 0 on 16 pages); najd's golden is re-seated to the
hash measured locally (`b53e01ef…`) since CI does not build najd.

The v3.2.0 release preparation (2026-12-20) re-seats guide/report/report-print: the reading-copy route on
page 15 (Arabic sentence + vector QR) adds one semantic paragraph and one Figure with Alt to the guides, the
Edition 3.2 version text changes the guide cover/back, and the printed link-count claims change on guide p13
and report p12. The writer itself did not move: a second pass over each build is idempotent (p3 == p2:
0583bb7a…, 742b0eb3…, 3643ac21…) and renders SAME on all 17 pages at 150 dpi; the goldens below are the
second-pass hashes of those builds. najd was not rebuilt and keeps its golden.

The QR-artifact round (2026-12-20) re-seats all three again: the five QR images in each document became
source-level Artifacts (`alt="" role="presentation" aria-hidden="true"`), so their content streams now wrap
the vector painting in `/Artifact` instead of `/Figure <</MCID>>`; glyphs and pixels did not move. Pass 3
equals pass 2 (d856babb…, b5248b14…, 5ed05595…) and the second pass renders SAME on 17/17 pages at 150 dpi;
the goldens below are these second-pass hashes. najd was not rebuilt and keeps its golden.

The preview-punctuation fix (2026-12-21) re-seats report and report-print only: where a hoisted-marks
object sits after an object that ends in a punctuation glyph, the marks object is painted before that
punctuation (join_lines), so no text show sits between a punctuation mark and its word — PDFKit `selection`
read `ليُنسخ :` and `أصلًا .` on report p6 (13 such splits in report/report-print, 0 in guide) and now
reads all 13 attached; the word's own leading RLM show is dropped in the same step. Glyphs moved nowhere:
both builds render SAME against the previous build on 17/17 pages at 150 dpi (`render_sha.py --same`), the
second pass over each build is idempotent (pass 3 equals pass 2: 526a23e2…, 3f1cdbf3…) and renders SAME
17/17; the goldens below are these second-pass hashes. The guide is unchanged byte-for-byte and keeps its
golden; najd was not rebuilt and keeps its golden.

The preview-punctuation follow-up (2026-12-21, audit of PR #99) re-seats report and report-print once more:
the zero-width RLM show that `hoist_marks` put at the start of a mark-first word block is MOVED (not
dropped) to just before the word's first glyph show when that block is painted in front of punctuation —
dropping it left PDFium's bidi segmenter with no RLM between the punctuation and the mark's letter, and it
read `ثانٍ.` as `ثان.ٍ` (report p12: 41 → 42). Moved, the boundary is back (PDFium p12: 40) and Preview
stays clean (`preview_hits` 0). Glyphs moved nowhere: `render_sha.py --same` SAME 17/17 at 150 dpi; the
second pass over each build is idempotent (pass 3 equals pass 2: da951e6b…, 2c2f03d5…) and the goldens
below are these second-pass hashes. The guide is unchanged byte-for-byte and keeps its golden; najd was
not rebuilt and keeps its golden.

The page-17 chain fix (2026-12-23) re-seats report and report-print only: each Latin name in the colophon
chain is isolated with `<bdi>` in `report-v1.html`, so the line prints in source order, and the two names before an
arrow carry an `&rlm;`, so PDFKit copies the chain in order. Chrome draws that mark as a space; the writer now keeps
the space and restores the mark beside it (`source_marks`: 2 here, 0 in guide and najd). A Linux before/after
build of report changes the content stream and the pixels of page 17 alone; on Linux the second pass over both
documents is idempotent (pass 3 equals pass 2) and renders SAME 17/17 at 150 dpi. The layer hash differs
between Linux and macOS builds, so the goldens below are the second-pass hashes of the macOS CI build (run
51265443474). Guide and najd keep their goldens.

The x-ray tag round (2026-12-23b) re-seats report and report-print only. Against `main` (a32adf8), measured
per page: the same characters at the same places on 17/17 pages (four zero-ink spaces on
pages 5 and 13 take another font: the one of the show they are written beside); the DRAW ORDER differs on
pages 5, 13 and 15, where the writer now puts a wrapped line's trailing space beside a show on the line's own
baseline (`LINE_END_SPACE_SAME_BASELINE`, passed to this second pass from the same spec), and the new list
tags add marked-content operators. `render_sha.py --same` is SAME 17/17 at 150 dpi. The guide does not declare
the rule: its text layer is byte for byte the one on `main` and keeps its golden; najd was not rebuilt and
keeps its golden.

The pre-release copy faults (2026-12-24) re-seat guide, report and report-print. The writer moved on purpose:
a glyph's advance is narrowed beside a word space PDFium could not read, the advance of a line's rightmost
letter or number is widened where a mark would have cut the line, and the invisible RLM of a mark-first line now
stands at the mark instead of the line origin. Against `main` (454a3af): no pixel moved on any page of the three
(110 dpi), and over each new build pass 3 equals pass 2 with SAME pixels. The report's source also changed on
page 17 (`&nbsp;` beside the drawn arrows). najd's second-pass layer is the same before and after this change.
After the review of the same day the fit became `pdfium_fit.py` (a show's true end; the glyph PDFium measures;
marks and rotated text left out): report and report-print re-seated again, readers' text identical, 0 pixels.

The marks anchor (2026-12-25) re-seats guide, report and report-print. The writer moved on purpose: a marks wrapper
whose tab would cut a line of MuPDF's text now opens with one blank, zero-width glyph (`place_mark_anchors`), and
`pdfium_fit` leaves that glyph out of its line model, as PDFium does. Against `main` (14ae259), at 300 dpi: no pixel
moved on any page under MuPDF, PDFium or poppler; PDFium's, poppler's and PDFKit's text is unchanged; over each new
build pass 3 equals pass 2 and pass 2 renders SAME. najd was not rebuilt and keeps its golden.
"""
import hashlib
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, HERE)
sys.path.insert(0, REPO)

from layer_sha import layer_hash  # noqa: E402  (the one text-layer hash, shared with the invoice seal)
import spec_loader  # noqa: E402

# The second pass must run the writer the way the build ran it: each document's rules come from its spec.
SPECS = {"guide-v3-ar": "nav_spec", "report": "report_spec", "najd": "najd_spec", "report-print": "report_print_spec"}

GOLDEN = {
    "guide-v3-ar": "c560da04978794d443a6a78816e7ebf08e0d812f826434d49764f5e75ce3a8ac",
    "report": "0fb0801b585ef2bfcc377c27d321cef3f6cf0635d632e21f5d4184614b12c3ea",
    "najd": "b53e01efb9e73c0714046822ab2faa8a9f0d23107a838289baacf4631b10bc60",
    "report-print": "e70b0531579d19b2f731eca3ba73928301d3037c356122d79d7664f647c4beff",
}

fails = []
compared = 0


def report_inputs(paths):
    """Say WHICH bytes were compared: a parity pass that does not name its inputs cannot be filed against a
    build, and two runs of it are indistinguishable in the log."""
    for path in paths:
        if not os.path.exists(path):
            print(f"input {os.path.basename(path)}: absent (skipped by name)")
            continue
        with open(path, "rb") as fh:
            print(f"input {os.path.basename(path)}: {os.path.getsize(path)} B sha256:{hashlib.sha256(fh.read()).hexdigest()[:16]}")


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f" - {detail}" if detail and not ok else ""))
    if not ok:
        fails.append(name)


with tempfile.TemporaryDirectory(prefix="ftl-parity-") as tmp:
    report_inputs([os.path.join(REPO, name + ".pdf") for name in GOLDEN])
    for name, golden in GOLDEN.items():
        source = os.path.join(REPO, name + ".pdf")
        if not os.path.exists(source):
            print(f"SKIP {name}: the built PDF is absent (najd is not built in CI; measured locally)")
            continue
        out = os.path.join(tmp, name + ".pdf")
        command = [sys.executable, os.path.join(HERE, "fix_text_layer.py"), source, out]
        if getattr(spec_loader.load(SPECS[name]), "LINE_END_SPACE_SAME_BASELINE", False):
            command.append("--line-end-space-same-baseline")
        r = subprocess.run(command, cwd=REPO, capture_output=True, text=True, timeout=600)
        check(f"{name}:writer-exit", r.returncode == 0, (r.stderr or r.stdout)[-300:])
        if r.returncode == 0:
            compared += 1
            got = layer_hash(out)
            check(f"{name}:layer-identical", got == golden, f"{got} != {golden}")

print(f"\ncompared {compared} document(s)")
if not compared:
    print("FIX TEXT LAYER PARITY FAILED — no document was compared; a pass here would be empty")
    raise SystemExit(1)
if fails:
    print(f"FIX TEXT LAYER PARITY FAILED — {fails}")
    raise SystemExit(1)
print("FIX TEXT LAYER PARITY PASSED — the text layer is the old one, layer for layer")
