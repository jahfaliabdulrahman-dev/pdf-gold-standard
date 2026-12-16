#!/usr/bin/env python3
"""The explicit reading-copy purity check: no torn/reversed/glued witness and no lost source word.

This is not one of the 15 EPUB guards; it is the command the report cites for the assignment's witness list. It
reuses the checker's independent source-page reader (the checker never imports the generator), compares every
source word page by page, and then checks the measured defect witnesses with their real contexts:

  · `في الترمي` is a defect only when it is not followed by `ز` (`في الترميز` is the correct word).
  · `» إلى الحافظة «` is a legitimate closing/opening boundary when both correct pairs `«الأتمتة»` and
    `«األتمتة»` are present; the old defect was the reversed pair around them.
  · The rest are exact tokens; a substring of a correct word is not a hit.
"""
import argparse
import os
import re
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import check_reading_copy as gate  # noqa: E402

WITNESSES_COMMON = [
    "b-3A/PDF", "js.pdf", "UA/PDF", "A/PDF", "PyMuPDF Chrome HTML",
]
WITNESSES_GUIDE = [
    "صفرخالفة", "ة١الأصالة", "ف٣مصدر", "مل مواصفة", "ا٤محرك", "ة١فحص", "برمزَ ي",
    "زمرسوم", "لماذا ٥ معيار", "نصيلكل", "4.10.2في", "FB25878989 بي",
] + WITNESSES_COMMON
WITNESSES_REPORT = [
    "في الترمي", "» إلى الحافظة «", "مختلففي", "يرسمكائن", "القراءةيفشل", "نصّيحمل",
    "لكنتشكيل", "أقصىاختبار", "الحدالأثرالرقمالحالة",
] + WITNESSES_COMMON
MISSING_SENTENCE = "تشمل المحطات التالية بطاقة مراجعة تفاعلية، والمراجع والأدوات برموز الاستجابة السريعة"

# Legacy profiles for the three documents whose spec files are frozen by the owner's out-of-scope rule in
# this PR (nav_spec.py / report_spec.py must not be touched). They are exact-name keys, never substrings:
# an unknown spec that declares no PURITY_* profile fails by name instead of inheriting report vocabulary.
# New documents declare `PURITY_WITNESSES`, `PURITY_REQUIRED_TERMS`, and `PURITY_QUOTE_EXCEPTION_PAGE` on
# their own spec (see najd_gift_spec.py).
LEGACY_PURITY_PROFILES = {
    "nav_spec": (WITNESSES_GUIDE, ("PDF/A-3b", "pdf.js"), None),
    "report_spec": (WITNESSES_REPORT, ("PDF/A-3b", "pdf.js"), 5),
    "report_print_spec": (WITNESSES_REPORT, ("PDF/A-3b", "pdf.js"), 5),
}


def profile_for(spec):
    """(witnesses, required_terms, quote_exception_page) for a loaded spec, or a named refusal."""
    wit = getattr(spec, "PURITY_WITNESSES", None)
    req = getattr(spec, "PURITY_REQUIRED_TERMS", None)
    if wit is not None and req is not None:
        return wit, req, getattr(spec, "PURITY_QUOTE_EXCEPTION_PAGE", None)
    name = getattr(spec, "__name__", "")
    if name in LEGACY_PURITY_PROFILES:
        return LEGACY_PURITY_PROFILES[name]
    raise ValueError(f"{name or '(unnamed spec)'} declares no PURITY_WITNESSES/PURITY_REQUIRED_TERMS; "
                     "add them to the spec (no name-based fallback)")


def epub_pages(path):
    with zipfile.ZipFile(path) as zf:
        files = {name: zf.read(name) for name in zf.namelist() if not name.endswith("/")}
    pages = []
    for name in gate.page_files(files):
        root = gate.parse_xml(files[name])
        pages.append(gate.page_text(root, skip_generated=True))
    return pages


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("epub")
    parser.add_argument("--spec", default=os.environ.get("PDF_SPEC", "nav_spec"))
    args = parser.parse_args()

    spec = gate.load_spec(args.spec)
    try:
        witnesses, required_terms, quote_page = profile_for(spec)
    except ValueError as exc:
        print(f"FAIL reading-copy-purity — {exc}")
        return 1
    source = gate.source_pages(spec)
    epub = epub_pages(args.epub)
    with zipfile.ZipFile(args.epub) as zf:
        epub_files = {name: zf.read(name) for name in zf.namelist() if not name.endswith("/")}
    problems = []
    font_bad = gate.font_problems(epub_files, spec)
    problems.extend(f"embedded fonts: {item}" for item in font_bad)
    if len(source) != len(epub):
        problems.append(f"source pages {len(source)} != EPUB pages {len(epub)}")
    for index, (src, ep) in enumerate(zip(source, epub), 1):
        missing, extra, order = gate.compare_page(src, ep)
        if missing or extra:
            problems.append(f"page {index}: missing {sorted(missing.items())[:6]}; extra {sorted(extra.items())[:6]}")
        if order:
            problems.append(f"page {index}: {order}")
        src_quotes = "".join(ch for ch in src if ch in "«»")
        ep_quotes = "".join(ch for ch in ep if ch in "«»")
        if src_quotes != ep_quotes:
            problems.append(f"page {index}: guillemet order differs")

    blob = "\n".join(epub)
    hits = []
    for witness in witnesses:
        if witness == "في الترمي":
            if any(re.search(r"في الترمي(?!ز)", page) for page in epub):
                hits.append(witness)
        elif witness == "» إلى الحافظة «":
            # The report quotes this reversed pair on page 5 ONLY to explain the defect it describes.
            # Anywhere else — or on page 5 without the two correct pairs that frame the quotation — it is a hit.
            for number, page in enumerate(epub, 1):
                if witness not in page:
                    continue
                correct_pairs = "«الأتمتة»" in page and "«األتمتة»" in page
                if quote_page is None or number != quote_page or not correct_pairs:
                    hits.append(f"{witness} (page {number})")
        elif any(witness in page for page in epub):
            hits.append(witness)
    if hits:
        problems.append(f"forbidden witnesses: {hits}")
    if MISSING_SENTENCE in "\n".join(source) and MISSING_SENTENCE not in blob:
        problems.append("the guide's page-3 sentence is missing")
    for required in required_terms:
        if required not in blob:
            problems.append(f"required source term missing: {required}")

    if problems:
        print("FAIL reading-copy-purity — " + "; ".join(problems[:6]))
        return 1
    declared_fonts = list(getattr(spec, "EPUB_EMBED_FONTS", None) or [])
    extra = (f", {len(declared_fonts)} embedded font(s) cover the text" if declared_fonts else "")
    print(f"PASS reading-copy-purity — {len(epub)} pages, {len(witnesses)} witnesses, 0 forbidden, 0 missing/extra source words{extra}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
