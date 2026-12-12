#!/usr/bin/env python3
"""Fully vocalised paragraphs must copy exactly — and the test must be able to fail.

Usage: python3 scripts/test_vocalised.py

tests/vocalised_raw.pdf is Chrome's untouched output for two paragraphs of fully vocalised text (Surah 93, GeezaPro,
printed on macOS); tests/vocalised_truth.txt is the text of one paragraph. The raw file must score BELOW the bar
(a test never seen failing is unverified); after scripts/fix_text_layer.py every word must come back with its marks,
in order, from PDFium and MuPDF, and not one pixel may change.
"""
import difflib
import os
import re
import sys
import tempfile
import unicodedata

import pikepdf
import pymupdf
import pypdfium2

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fix_text_layer  # noqa: E402

RAW = os.path.join(HERE, "..", "tests", "vocalised_raw.pdf")
TRUTH = os.path.join(HERE, "..", "tests", "vocalised_truth.txt")
CTRL = re.compile("[⁠‎‏‪-‮⁦-⁩؜ـ\x00]")
norm = lambda t: unicodedata.normalize("NFC", CTRL.sub("", t))


def extract(path):
    doc = pypdfium2.PdfDocument(path)
    return {"PDFium": "\n".join(doc[i].get_textpage().get_text_range() for i in range(len(doc))),
            "MuPDF": "\n".join(p.get_text() for p in pymupdf.open(path))}


def exact(text, want):
    got = norm(text).split()
    return sum(b.size for b in difflib.SequenceMatcher(None, want, got, autojunk=False).get_matching_blocks()) / len(want)


# Measured on the checked-in fixture tests/vocalised_raw.pdf (Chrome, GeezaPro): PDFium copies the joiner at
# character 103 (the end of the first RTL line), MuPDF at character 1 (right after its leading tab). A
# structural rule («any line end», «any tab») accepted a joiner anywhere along a line; the index does not.
GAP_SEAT = {"PDFium": 103, "MuPDF": 1}


def gap_seam(engine, strict_text, loose_text):
    """The C1 seam: no invisible filler at all, and the copy is exactly the loose copy.

    The old strict branch put one U+2060 at the seam; C1 draws the same glyph with a font width that
    matches /W, so the copied text must carry neither U+2060 nor U+200B, and must not otherwise differ.
    """
    n = strict_text.count("\u2060") + strict_text.count("\u200b")
    if n:
        return False, f"{n} invisible filler(s) in the copied text (must be 0)"
    if norm(strict_text) != norm(loose_text):
        return False, "the C1 width alias changed the copied text beyond the seam"
    return True, "no invisible filler; the copy is unchanged"


def r2l(src, dst):
    """build.py declares the document right-to-left; PDFium orders a line by that flag."""
    with pikepdf.open(src) as pdf:
        pdf.Root.ViewerPreferences = pikepdf.Dictionary(Direction=pikepdf.Name.R2L)
        pdf.save(dst)


def with_gap(src, dst, em=0.15):
    """Move one glyph right by `em` so it kerns away from its neighbour — the gap class the fix fills.

    GAP_MIN/GAP_MAX are 0.10/0.25 em; this fixture sits at 0.15, i.e. inside the band the code claims to
    handle. Without such a gap the strict branch never runs and the test proves nothing about it.
    """
    with pikepdf.open(src) as pdf:
        page = pdf.pages[0]
        data = bytes(page.Contents.read_bytes())
        m = list(re.finditer(rb"<([0-9A-Fa-f]+)>\s*Tj", data))
        if len(m) < 2:
            raise SystemExit("fixture: fewer than two <...> Tj glyph runs")
        size = float(re.findall(rb"/\w+\s+([\d.]+)\s+Tf", data)[0])
        shift = (f"{em * size:.3f} 0 Td\n").encode()
        pos = m[1].start()
        page.Contents = pdf.make_stream(data[:pos] + shift + data[pos:])
        pdf.save(dst)


if __name__ == "__main__":
    one = norm(open(TRUTH, encoding="utf-8").read()).split()
    want = one + one                                     # the fixture prints the paragraph twice
    failed = []
    with tempfile.TemporaryDirectory() as tmp:
        raw, mid, fixed = (os.path.join(tmp, n) for n in ("raw.pdf", "mid.pdf", "fixed.pdf"))
        r2l(RAW, raw)
        stats = fix_text_layer.process(RAW, mid, strict_widths=True); r2l(mid, fixed)
        print(f"fix_text_layer: {stats}")
        for engine, text in extract(raw).items():
            s = exact(text, want); ok = s < 0.5
            print(f"{'PASS' if ok else 'FAIL'} raw-must-fail/{engine} - {s:.3f} (must be < 0.5)")
            if not ok: failed.append(f"raw-must-fail/{engine}")
        for engine, text in extract(fixed).items():
            s = exact(text, want); ok = s == 1.0
            print(f"{'PASS' if ok else 'FAIL'} vocalised-paragraphs/{engine} - {s:.3f} of {len(want)} words exact with their marks, in order")
            if not ok: failed.append(f"vocalised-paragraphs/{engine}")
        # nothing but the text may be pasted: no invisible filler for the drawn marks, no lines made of it
        for engine, text in extract(fixed).items():
            extra = sorted({f"U+{ord(c):04X}" for c in text if not ("\u0600" <= c <= "\u06ff") and c not in " \t\r\n\u200f"})
            lines = [l for l in text.splitlines() if l.strip()]
            ok = not extra and len(lines) == 8
            print(f"{'PASS' if ok else 'FAIL'} clean-paste/{engine} - {len(lines)} text lines (8 printed), foreign characters: {extra or 'none'}")
            if not ok: failed.append(f"clean-paste/{engine}")
        # a drawn glyph keeps the width of the font program (PDF/A 6.2.11.5, PDF/UA 7.21.5); hidden copies are exempt
        bad = fix_text_layer.drawn_width_mismatches(fixed)
        print(f"{'PASS' if not bad else 'FAIL'} drawn-widths - {len(bad)} drawn glyph(s) whose /W differs from the font program {bad[:3] if bad else ''}")
        if bad: failed.append("drawn-widths")
        a, b = pymupdf.open(RAW), pymupdf.open(fixed)
        diff = sum(a[i].get_pixmap(dpi=150).samples != b[i].get_pixmap(dpi=150).samples for i in range(len(a)))
        print(f"{'PASS' if not diff else 'FAIL'} pixels - {diff} page(s) differ at 150 dpi")
        if diff: failed.append("pixels")
        # The C1 branch itself: a fixture whose glyphs kern 0.15 em apart must be closed by a width alias. The
        # same fixture under strict_widths=False keeps the old width-only alias and must show the /W≠hmtx
        # mismatch — the negative control that proves C1 is what makes the strict build 0 (a test never seen
        # failing is unverified).
        gap_src, gap_strict, gap_loose = (
            os.path.join(tmp, n) for n in ("gap.pdf", "gap-fixed.pdf", "gap-loose.pdf"))
        with_gap(RAW, gap_src)
        st_strict = fix_text_layer.process(gap_src, gap_strict, strict_widths=True)
        st_loose = fix_text_layer.process(gap_src, gap_loose, strict_widths=False)
        filled = st_strict.get("gap_closed_by_width", 0)
        ok = filled >= 1 and "gap_filled" not in st_strict
        print(f"{'PASS' if ok else 'FAIL'} gap-filled/strict - {filled} gap(s) inside "
              f"{fix_text_layer.GAP_MIN}–{fix_text_layer.GAP_MAX} em closed by the C1 width alias, "
              f"no hidden copy")
        if not ok: failed.append("gap-filled/strict")
        loose_bad = fix_text_layer.drawn_width_mismatches(gap_loose)
        ok = len(loose_bad) >= 1 and st_loose.get("gap_closed_by_width", 0) == 1
        print(f"{'PASS' if ok else 'FAIL'} gap-widths/loose - strict_widths=False gives "
              f"{len(loose_bad)} drawn /W mismatch(es) and {st_loose.get('gap_closed_by_width', 0)} width alias "
              f"(the negative control for C1)")
        if not ok: failed.append("gap-widths/loose")
        # The fixture itself must carry the C1 guarantee, not only the main document.
        bad_fixture = fix_text_layer.drawn_width_mismatches(gap_strict)
        ok = not bad_fixture
        print(f"{'PASS' if ok else 'FAIL'} drawn-widths/C1-fixture - {len(bad_fixture)} drawn glyph(s) whose /W differs from the font program {bad_fixture[:3] if bad_fixture else ''}")
        if not ok: failed.append("drawn-widths/C1-fixture")
        src_pdf, fixed_pdf = pymupdf.open(gap_src), pymupdf.open(gap_strict)
        diff = sum(src_pdf[i].get_pixmap(dpi=150).samples != fixed_pdf[i].get_pixmap(dpi=150).samples
                   for i in range(len(src_pdf)))
        ok = diff == 0
        print(f"{'PASS' if ok else 'FAIL'} pixels/C1-fixture - {diff} page(s) differ at 150 dpi")
        if not ok: failed.append("pixels/C1-fixture")
        # What the fill PUT in the text, not only that it ran: no filler and no other change.
        strict_text, loose_text = extract(gap_strict), extract(gap_loose)
        for engine in ("PDFium", "MuPDF"):
            ok, why = gap_seam(engine, strict_text[engine], loose_text[engine])
            print(f"{'PASS' if ok else 'FAIL'} gap-text/{engine} - {why}")
            if not ok: failed.append(f"gap-text/{engine}")
        # Counters at the measured seat: U+2060 and U+200B must both be refused (a check never seen failing
        # is unverified).
        def planted(ch):
            out = {}
            for e, t in strict_text.items():
                i = GAP_SEAT.get(e, 0)
                out[e] = t[:i] + ch + t[i:]
            return out
        seat_bad = {e: gap_seam(e, planted("\u2060")[e], loose_text[e])[0] for e in strict_text}
        ok = not any(seat_bad.values())
        print(f"{'PASS' if ok else 'FAIL'} gap-text/counter - a U+2060 at the measured seat is refused: {seat_bad}")
        if not ok: failed.append("gap-text/counter")
        zwsp_bad = {e: gap_seam(e, planted("\u200b")[e], loose_text[e])[0] for e in strict_text}
        ok = not any(zwsp_bad.values())
        print(f"{'PASS' if ok else 'FAIL'} gap-text/counter-zwsp - a U+200B at the measured seat is refused: {zwsp_bad}")
        if not ok: failed.append("gap-text/counter-zwsp")
    if failed:
        print(f"\nTEST FAILED: {failed}"); raise SystemExit(1)
    print("\nTEST PASSED")
