#!/usr/bin/env python3
"""Guard: Preview (PDFKit) must not read a space before punctuation attached to a word.

PDFKit's `selection` inserts a space before a punctuation mark when any text show sits between the
punctuation glyph and the word it follows in the content stream. Chrome paints a punctuation mark in a
text object of its own, right before the word; a hoisted-marks object left before that word lands exactly
in that gap — the bug this guard exists for (`ليُنسخ:` read `ليُنسخ :`, `أصلًا.` read `أصلًا .` on report p6).

A space before punctuation is an error ONLY WHEN THE SOURCE DOES NOT PUT ONE THERE: every hit is compared
with the document's own source page text (`spec.SOURCE_HTML`; the spec from `--spec`, `$PDF_SPEC` or
nav_spec). The source's own spacing is kept: `check_reading_copy.source_pages` strips whitespace before
`.,،;:!?` for the reading-copy gate, so its normalized page text cannot answer this question — the
parser (`PageTextParser`) and the page split are the same, only that one substitution is not applied.
A source that itself writes `﴾ ؟` (najd-gift p9) is the source's spacing, not a reader defect.

Measured with the project's own Preview reader (scripts/preview_selection.py, CHK-7) and the gate's
normalization N: every page, every occurrence of whitespace directly before [.:،؛؟!…].

    python3 scripts/check_preview_punctuation.py [--spec NAME] PDF [PDF ...]

Exit 0 only when every page is clean. NO PDF ARGUMENT AND A MISSING OR UNREADABLE PDF ARE FAILURES
(CHK-2: a check that cannot read what it needs must fail, not pass). `--self-test` runs the mutations in
process: a run with no PDF fails, a run on a missing PDF fails, and the source decides a hit.

The recorded mutation is the build before the writer fix (round-2026-12-21/punct-space/before/report.pdf):
the same guard fails there with 13 hits and passes on the fixed build.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, REPO)

import preview_selection  # noqa: E402
import spec_loader  # noqa: E402
from check_reading_copy import PageTextParser  # noqa: E402
from conformance.checks.metrics import N  # noqa: E402

SEP = re.compile(r"\s([.:،؛؟!…])")
PAGE_CHUNK = re.compile(r'(?=<div[^>]+class="[^"]*\bpage\b[^"]*")')
PAGE_OPEN = re.compile(r'<div[^>]+class="[^"]*\bpage\b')


def source_pages(spec):
    """The source page text with the source's own spacing kept (module docstring: why not source_pages)."""
    path = os.path.join(REPO, getattr(spec, "SOURCE_HTML", ""))
    if not os.path.isfile(path):
        raise FileNotFoundError(f"{spec.__name__}.SOURCE_HTML not found: {path}")
    import render_markup
    rendered = render_markup.rendered_markup(spec, open(path, encoding="utf-8").read())
    pages = []
    for chunk in PAGE_CHUNK.split(rendered):
        if not PAGE_OPEN.search(chunk):
            continue
        parser = PageTextParser()
        parser.feed(chunk)
        parser.close()
        pages.append(" ".join("".join(parser.parts).split()))
    return pages


def in_source(word, punct, src):
    """True when the source page text itself writes `word` then whitespace then `punct`."""
    if not word:
        return False
    return re.search(re.escape(word) + r"\s" + re.escape(punct), src) is not None


def scan(pages, ref):
    """(hits, allowed): hits are `\\s<punct>` in the Preview reading the source does not have."""
    hits, allowed = [], 0
    for i, page in enumerate(pages):
        text = N(page)
        src = N(ref[i]) if i < len(ref) else ""
        for m in SEP.finditer(text):
            head = text[:m.start()].rstrip()
            word = head.rsplit(None, 1)[-1] if head else ""
            if in_source(word, m.group(1), src):
                allowed += 1
                continue
            hits.append((i + 1, text[max(0, m.start() - 25): m.end() + 15]))
    return hits, allowed


def check(path, spec):
    pages = preview_selection.pages_many([path])[0]
    ref = source_pages(spec)
    if len(ref) != len(pages):
        raise ValueError(f"{len(pages)} pages in the PDF but {len(ref)} source pages — cannot compare")
    hits, allowed = scan(pages, ref)
    if hits:
        for page, ctx in hits[:8]:
            print(f"FAIL {os.path.basename(path)} p{page}: {ctx!r}")
        if len(hits) > 8:
            print(f"  ... {len(hits) - 8} more")
    else:
        extra = f" ({allowed} space(s) the source itself writes)" if allowed else ""
        print(f"PASS preview-punctuation {os.path.basename(path)} — {len(pages)} pages, "
              f"no space before punctuation{extra}")
    return len(hits), len(pages)


def self_test(spec):
    """Mutations: no file fails; a missing file fails; a hit the source writes is not a defect."""
    ok = True
    if main(["check_preview_punctuation.py"]) == 0:
        print("SELFTEST FAIL — a run with no PDF passed")
        ok = False
    if main(["check_preview_punctuation.py", "/nonexistent/nothing-here.pdf"]) == 0:
        print("SELFTEST FAIL — a run on a missing PDF passed")
        ok = False
    for preview, source, want in (
        ("نص ﴾ ؟ نص", "نص ﴿ نجد ﴾ ؟ ٪ نص", 0),       # the source writes the space -> not a defect
        ("نص ليُنسخ : نص", "نص ليُنسخ: نص", 1),        # the source attaches it -> defect
    ):
        got = len(scan([preview], [source])[0])
        if got != want:
            print(f"SELFTEST FAIL — {preview!r} / {source!r}: {got} hit(s), expected {want}")
            ok = False
    if not ok:
        return 1
    print("preview-punctuation self-test PASSED — no file fails, missing file fails, source decides")
    return 0


def main(argv):
    spec, rest = spec_loader.for_cli(argv[1:])
    if "--self-test" in rest:
        return self_test(spec)
    pdfs = [a for a in rest if not a.startswith("-")]
    if not pdfs:
        print("PREVIEW PUNCTUATION GUARD FAILED — no PDF given; a check that cannot read its input must fail")
        return 1
    total, pages = 0, 0
    for p in pdfs:
        if not os.path.isfile(p):
            print(f"PREVIEW PUNCTUATION GUARD FAILED — no such PDF: {p}")
            return 1
        try:
            n, np_ = check(p, spec)
        except Exception as exc:                     # unreadable PDF, missing source, page-count mismatch
            print(f"PREVIEW PUNCTUATION GUARD FAILED — cannot check {p}: {exc}")
            return 1
        total += n
        pages += np_
    if total:
        print(f"PREVIEW PUNCTUATION GUARD FAILED — {total} separated punctuation mark(s) across {pages} pages")
        return 1
    print(f"PREVIEW PUNCTUATION GUARD PASSED — {pages} page(s) across {len(pdfs)} document(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
