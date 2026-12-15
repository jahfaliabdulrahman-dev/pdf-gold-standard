#!/usr/bin/env python3
"""The explicit reading-copy purity check: no torn/reversed/glued witness and no lost source word.

This is not one of the 14 EPUB guards; it is the command the report cites for the assignment's witness list. It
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
# The magazine is not the report or the guide: its own vocabulary (no PDF/A or pdf.js claim), so it
# carries the shared torn/glued witnesses only and its own required terms below.
WITNESSES_NAJD = WITNESSES_COMMON
MISSING_SENTENCE = "تشمل المحطات التالية بطاقة مراجعة تفاعلية، والمراجع والأدوات برموز الاستجابة السريعة"


def witnesses_for(spec_name):
    if "nav" in spec_name:
        return WITNESSES_GUIDE
    if "najd_gift" in spec_name:
        return WITNESSES_NAJD
    return WITNESSES_REPORT


def required_terms_for(spec_name):
    if "najd_gift" in spec_name:
        return ("النسخة ٣٫٢", "OpenType Sanitizer")
    return ("PDF/A-3b", "pdf.js")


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
    source = gate.source_pages(spec)
    epub = epub_pages(args.epub)
    problems = []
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
    witnesses = witnesses_for(args.spec)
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
                if "nav" in args.spec or number != 5 or not correct_pairs:
                    hits.append(f"{witness} (page {number})")
        elif any(witness in page for page in epub):
            hits.append(witness)
    if hits:
        problems.append(f"forbidden witnesses: {hits}")
    if MISSING_SENTENCE in "\n".join(source) and MISSING_SENTENCE not in blob:
        problems.append("the guide's page-3 sentence is missing")
    for required in required_terms_for(args.spec):
        if required not in blob:
            problems.append(f"required source term missing: {required}")

    if problems:
        print("FAIL reading-copy-purity — " + "; ".join(problems[:6]))
        return 1
    print(f"PASS reading-copy-purity — {len(epub)} pages, {len(witnesses)} witnesses, 0 forbidden, 0 missing/extra source words")
    return 0


if __name__ == "__main__":
    sys.exit(main())
