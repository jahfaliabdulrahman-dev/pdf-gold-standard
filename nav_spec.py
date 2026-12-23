"""Single source of truth for the Gold Standard Guide (Edition 3.2).

build.py injects links FROM these numbers and scripts/verify_pdf.py checks the PDF AGAINST them,
so a geometry or target change happens in one place (house rule: CSS, rects and gate share one set
of numbers). All page indices are 0-based.
"""

import json
import os

import spec_base as _gate_base   # the gate's own contract: CHECK_NAMES, MUTATION_SUITE_SIZE
from spec_base import (  # what every document shares — B12
    ART_MAX_DPI, BLANK_EXEMPT_IMAGE_COVER, COPY_MIN_RECALL,
    COPY_MIN_SEQUENCE, COVER, DOC_AUTHOR,
    FOOTER_Y_MAX, FOOTER_Y_MIN, IMAGE_COVER_TOL,
    LANG, LINK_LABELS, MM,
    NAV_CLASS, NAV_W, NAV_Y0,
    NAV_Y1, PAGE_INK_CELL_FLOOR, PAGE_INK_DPI,
    PAGE_INK_GRID, PAGE_INK_MIN_RETENTION, PAGE_INK_TOL,
    PAGE_WORDS_TOL, SLOTS, SLOT_ICON_MIN_IOU,
    SLOT_INK_CONTRAST, SLOT_INK_MAX, SLOT_INK_MIN,
    SLOT_SHAPE, SLOT_SHAPE_TOL, TOC_ROW_H,
    TOC_ROW_X0, TOC_ROW_X1, VOCALISED,
    XMP_LANGUAGE,
)

PAGE_H_MM = 296.8

# The version printed on the cover, the back cover and in the PDF title. A release tag vX.Y.Z must start with it
# (CI checks the tag, the gate checks the title and the cover).
GUIDE_VERSION = "3.2"
# Metadata is part of the document, not of the pipeline (build.py reads these).
DOC_TITLE = "معيار PDF الذهبي — دليل المعيار"
DOC_SUBJECT = "المعيار المرجعي الشامل لإنتاج مستندات PDF العربية التفاعلية والمطابقة للأرشفة والإتاحة"
DOC_KEYWORDS = "PDF, Arabic, RTL, PDF/A-3b, PDF/UA-1, ZATCA, معيار PDF الذهبي"
GUIDE_VERSION_AR = GUIDE_VERSION.translate(str.maketrans("0123456789.", "٠١٢٣٤٥٦٧٨٩٫"))

PAGES = 17
# Deliberately OFF for the guide (reviewer's decision on PR #104): the report's placement repairs MuPDF here
# too, but splits «الصفحة» for PDFium on page 5 and glues a number to the line's end for Preview on page 13.
# No reader is broken to repair another, so the guide's text layer stays as published.
LINE_END_SPACE_SAME_BASELINE = False
BASMALA, CONTENTS = 1, 2
VOCALISED_PAGES = {1}

# Outline: (level, title, 1-based page) — exactly what doc.set_toc() receives.
TOC = [
    [1, "الغلاف", 1],
    [1, "البسملة والبيان التأسيسي", 2],
    [1, "جدول المحتويات", 3],
    [1, "القسم الأول — الجذور والهوية", 4],
    [2, "لماذا معيار عربي خالص؟", 5],
    [2, "الهوية البصرية وهندسة الخط العربي", 6],
    [2, "التفاعل الأصيل ونظام التنقل الدائم", 7],
    [1, "القسم الثاني — هندسة الحرف العربي", 8],
    [2, "طبقة النص العربية وإعادة بنائها", 9],
    [2, "مصفوفة القراء الستة وفاحص النسخ", 10],
    [1, "القسم الثالث — الإنتاج المؤسسي والضمان", 11],
    [2, "الفاتورة الضريبية المعتمدة", 12],
    [2, "المطابقة والأرشفة وبوابة التسليم", 13],
    [2, "شهادة الصدق والبلاغات الرسمية", 14],
    [2, "بطاقة التوثيق والمراجعة التفاعلية", 15],
    [2, "المراجع والمصادر المفتوحة", 16],
    [1, "الغلاف الخلفي", 17],
]

# Nav strip: 4 fixed buttons on every body & divider page.
NAV_PAGES = range(3, 16)            # pages 4..16 (indices 3..15)


def nav_target(role: str, i: int) -> int:
    """Expected destination of the button `role` on page index i."""
    return {"home": COVER, "contents": CONTENTS, "prev": i - 1, "next": i + 1}[role]


# Contents-page rows, top to bottom -> destination page index (0-based).
TOC_ROWS = [4, 5, 6, 8, 9, 11, 12, 13]


def toc_row_top(k: int) -> float:
    return (64 + k * 16.5) * MM


CONTENTS_LABELS = [
    "لماذا معيار عربي خالص؟",
    "الهوية البصرية وهندسة الخط العربي",
    "التفاعل الأصيل ونظام التنقل الدائم",
    "طبقة النص العربية وإعادة بنائها",
    "مصفوفة القراء الستة وفاحص النسخ",
    "الفاتورة الضريبية المعتمدة",
    "المطابقة والأرشفة وبوابة التسليم",
    "شهادة الصدق والبلاغات الرسمية للمحركات",
]

# References page: external links, top to bottom. {{QR_1}}..{{QR_4}} in HTML carry the same URLs.
REF_PAGE = 15
REF_URLS = [
    "https://github.com/jahfaliabdulrahman-dev/pdf-gold-standard",
    "https://github.com/IBM/plex",
    "https://github.com/veraPDF/veraPDF-library",
    "https://developer.chrome.com/docs/chromium/headless",
]
REF_LABELS = [
    "مستودع معيار PDF الذهبي على GitHub",
    "عائلة خطوط IBM Plex المفتوحة",
    "أداة التحقق المعياري veraPDF",
    "محرك Chrome for Testing المثبت",
]

QR_DARK = "#0F352B"
QR_LIGHT = "#FFFDF8"

# Untagged page furniture bands: running footers in [0, 60] pt and nav captions in [765, 815] pt become /Artifact /Pagination.
FURNITURE_BANDS = [(0, 60), (765, 815)]

# Fonts: house families (IBM Plex Sans Arabic + Amiri); the vocalised basmala alone uses the macOS system face.
HOUSE_FONT_PREFIX = ("IBMPlexSansArabic", "Amiri")
BASMALA_FACES = {"GeezaPro"}

SOURCE_HTML = "guide-v3.html"

# Pre-PDF reading copy: build.py builds this EPUB from the same rendered markup BEFORE printing,
# embeds it as /EmbeddedFiles entry with relationship /Alternative, and names it for the release.
EPUB_MODIFIED = "2026-12-19T00:00:00Z"
READING_COPY_EMBED = {
    "name": "guide-reading-copy.epub",
    "description": "نسخة القراءة النصية الكاملة للدليل — EPUB 3.3 للبحث والنسخ وقارئ الشاشة",
}
# Visible clean-text route on the data page (page 15): Arabic anchor text + a vector QR whose payload is
# the pinned release asset URL. The release tag is derived from GUIDE_VERSION (never typed per release):
# v3.2.0, v3.3.0, ... share the same expression.
RELEASE_TAG = f"v{GUIDE_VERSION}.0"
READING_COPY_URL = (
    "https://github.com/jahfaliabdulrahman-dev/pdf-gold-standard/releases/download/"
    f"{RELEASE_TAG}/guide-reading-copy.epub"
)
READING_COPY_PAGE = 14
READING_COPY_TEXT = "نسخة نصية سليمة للنسخ والبحث وقارئ الشاشة"
READING_COPY_BOX_MM = (20.46, 244, 189.54, 269)   # x0, top, x1, bottom (matches .reading-copy CSS)
QR_FIXED = [("{{QR_READING_COPY}}", READING_COPY_URL)]

# Text on light paper uses the dark on-hue ink; --c-gold stays for ornament only (measured 2026-12-09).
# scripts/axe_gate.py refuses any `color:var(--c-gold)` left in the source and the mutation reverts the value.
TEXT_INK_TOKENS = {"--c-gold": "--c-gold-ink"}
INK_MUTATION = ("--c-gold-ink", "#B8893A")
# >>> CALIBRATED LINE_ORDER_MIN
LINE_ORDER_MIN = 0.904
# <<< CALIBRATED LINE_ORDER_MIN

VERAPDF_BASELINE = "verapdf-baseline.toml"

# --------------------------------------------------------------------------------------------------------------
# P-1 · What MUST exist.
# --------------------------------------------------------------------------------------------------------------
EXPECTED = {
    "pages": 17,
    "nav_pages": 13,
    "source_strips": 13,
    "slots_per_strip": 4,
    "source_icons": 52,
    "ref_links": 4,
    "toc_rows": 8,
}

PAGE_INK_MIN_RETENTION, PAGE_INK_CELL_FLOOR = 0.60, 0.005
# >>> CALIBRATED PAGE_INK
PAGE_INK = {
    0: (0.0497, (0.0, 0.0456, 0.0392, 0.0, 0.0086, 0.0933, 0.0937, 0.0095, 0.0113, 0.1595, 0.1884, 0.0133, 0.0059, 0.0744, 0.0466, 0.005)),
    1: (0.0097, (0.0, 0.0029, 0.0042, 0.0, 0.0057, 0.0643, 0.0646, 0.0073, 0.0, 0.0, 0.0, 0.0, 0.0005, 0.0, 0.0007, 0.0048)),
    2: (0.0175, (0.0035, 0.0257, 0.0276, 0.0121, 0.0022, 0.0, 0.049, 0.0354, 0.0094, 0.0112, 0.0454, 0.0347, 0.0, 0.0094, 0.0122, 0.0024)),
    3: (0.0268, (0.0088, 0.0079, 0.0153, 0.0283, 0.0037, 0.0404, 0.0333, 0.0179, 0.1199, 0.0133, 0.125, 0.0, 0.0038, 0.0042, 0.0072, 0.0)),
    4: (0.1104, (0.0497, 0.0732, 0.093, 0.0692, 0.2491, 0.377, 0.4013, 0.2714, 0.0211, 0.0386, 0.0632, 0.05, 0.0005, 0.0, 0.0016, 0.005)),
    5: (0.0559, (0.0812, 0.0928, 0.1726, 0.1104, 0.0378, 0.0331, 0.086, 0.063, 0.0192, 0.0481, 0.0415, 0.0377, 0.0048, 0.0139, 0.0233, 0.0285)),
    6: (0.0372, (0.0219, 0.0388, 0.0529, 0.0491, 0.0348, 0.0716, 0.056, 0.051, 0.0152, 0.0616, 0.0455, 0.048, 0.0045, 0.0138, 0.0159, 0.0147)),
    7: (0.0232, (0.0088, 0.0079, 0.029, 0.026, 0.0, 0.0102, 0.0243, 0.0163, 0.011, 0.0893, 0.1195, 0.0128, 0.0, 0.0056, 0.0111, 0.0)),
    8: (0.0307, (0.0241, 0.0342, 0.0506, 0.0382, 0.0112, 0.0573, 0.0576, 0.0441, 0.0186, 0.054, 0.0415, 0.0439, 0.0015, 0.0014, 0.0029, 0.0094)),
    9: (0.0309, (0.0209, 0.031, 0.0543, 0.0432, 0.0349, 0.0248, 0.0403, 0.0346, 0.0244, 0.0544, 0.0703, 0.0529, 0.0009, 0.0, 0.0031, 0.0051)),
    10: (0.0391, (0.0091, 0.0115, 0.036, 0.0326, 0.0102, 0.0114, 0.0349, 0.0189, 0.0219, 0.0922, 0.336, 0.0028, 0.0, 0.002, 0.0033, 0.0028)),
    11: (0.1067, (0.1086, 0.1646, 0.1763, 0.1272, 0.1923, 0.3121, 0.303, 0.2159, 0.0072, 0.0208, 0.0411, 0.0265, 0.001, 0.0, 0.0037, 0.0052)),
    12: (0.0468, (0.0186, 0.0362, 0.0537, 0.0441, 0.0209, 0.0733, 0.0773, 0.0519, 0.0262, 0.0602, 0.0837, 0.0404, 0.0198, 0.0673, 0.0363, 0.0385)),
    13: (0.0354, (0.0246, 0.0429, 0.0608, 0.046, 0.0277, 0.0329, 0.0382, 0.0342, 0.0294, 0.0435, 0.06, 0.0482, 0.0078, 0.0129, 0.0297, 0.0277)),
    14: (0.0203, (0.0175, 0.0262, 0.0554, 0.0517, 0.0036, 0.0047, 0.0059, 0.0197, 0.008, 0.0133, 0.0306, 0.019, 0.001, 0.0392, 0.0203, 0.0092)),
    15: (0.0304, (0.0165, 0.0233, 0.0423, 0.0525, 0.0024, 0.0109, 0.0786, 0.1164, 0.0057, 0.0191, 0.0475, 0.0634, 0.001, 0.0, 0.0017, 0.005)),
    16: (0.0355, (0.0, 0.0136, 0.0124, 0.0, 0.001, 0.0282, 0.0284, 0.0014, 0.0, 0.1876, 0.0825, 0.0, 0.0027, 0.1161, 0.0896, 0.0038)),
}
# <<< CALIBRATED PAGE_INK

# >>> CALIBRATED PAGE_WORDS
PAGE_WORDS = {0: 59, 1: 70, 2: 91, 3: 30, 4: 232, 5: 209, 6: 241, 7: 34, 8: 240, 9: 215, 10: 25, 11: 193, 12: 356, 13: 243, 14: 99, 15: 126, 16: 57}
# <<< CALIBRATED PAGE_WORDS

# >>> CALIBRATED IMAGE_PAGES
IMAGE_PAGES = {0: (1, 0.9995), 3: (1, 0.9995), 7: (1, 0.9995), 10: (1, 0.9995), 16: (1, 0.9995)}
# <<< CALIBRATED IMAGE_PAGES

# >>> CALIBRATED FOOTER
FOOTER = {1: 2, 4: 5, 5: 6, 6: 7, 8: 9, 9: 10, 11: 12, 12: 13, 13: 14, 14: 15, 15: 16}
# <<< CALIBRATED FOOTER

VERSION_SPOTS = [("cover", COVER), ("back", PAGES - 1)]
PRINTED_COUNTS_PAGE = 12     # page 13 prints «N فحصا» and «M عطلا» and «K رابطا»

# --------------------------------------------------------------------------------------------------------------
# Claims printed on pages 12–14 are derived from their real sources, never typed into the HTML.
# --------------------------------------------------------------------------------------------------------------
_AR = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")


def _ar(n) -> str:
    return str(int(n)).translate(_AR)


_ROOT = os.path.dirname(os.path.abspath(__file__))

# The invoice suite's sealed names are the suite's own output: `docs/invoice/gate-names.json` is written
# by `scripts/test_invoice_gates.py --seal` and compared on every ordinary run. The count printed in the
# guide is this number, not a copy of it (274 was an intermediate round; the seal is 278).
with open(os.path.join(_ROOT, "docs", "invoice", "gate-names.json"), encoding="utf-8") as _fh:
    INVOICE_GATE_CHECKS = len(json.load(_fh)["checks"])

from pdf_gold.invoice.parse import KIND_BY_TYPE_CODE  # noqa: E402  (the accepted type codes, not a copy)

INVOICE_TYPE_CODES = tuple(sorted(KIND_BY_TYPE_CODE, key=int))
# The dot U+00B7 is drawn by the Arabic face as a small ring that the owner read as «٠» on page 12, and
# a break inside the parenthesised list split one code across two lines. The separator is an Arabic
# comma (a word separator, never a digit) and the page wraps the whole claim in a no-wrap span.
INVOICE_TYPES_CLAIM = (
    f"{_ar(len(INVOICE_TYPE_CODES))} أنواع معتمدة "
    f"({'، '.join(_ar(c) for c in INVOICE_TYPE_CODES)})"
)

# The ten upstream reports, in the order the page prints their rows: (engine, issue, id). The HTML
# carries {{BUG_REPORT_ROWS}} and the rows are generated from this one list, so the page and the count
# cannot describe different sets. The count on page 14 is len(). The 2026-12-08 Adobe row (#51965133)
# records pasting in macOS that turns a space into † and a hyphen into ≠. The ninth report is the
# 2026-12-10 Chromium/PDFium bracket-mirror defect on a mixed RTL/LTR line (#595259336), and the tenth
# is the 2026-12-11 Adobe Acrobat report that splits Arabic words carrying harakat and shadda
# (UserVoice #51973031). The gate also checks that every id below is present on the page.
BUG_REPORTS = (
    ("كروميوم / بي دي إف يوم", "اضطراب ترتيب السطر عند تداخل مقطعين لاتينيين والأقواس", "#593531962"),
    ("كروميوم / بي دي إف يوم", "تشويه النص البديل الفعلي وعكسه في السطر المختلط", "#593748671"),
    ("كروميوم / بلنك وسكيا", "ترك عناصر الخلفية الزخرفية دون وسم عناصر زخرفية", "#593786372"),
    ("موزيلا فايرفوكس", "تجاهل النص البديل الفعلي والعودة إلى الحروف المكسورة", "pdf.js #22695"),
    ("أداة بوبلر", "تجاهل النص البديل في البنية النظيفة وحذف جزء مع العلامة", "poppler #1889"),
    ("محرك ميو بي دي إف", "اختفاء النصف العربي عند تغليف النص البديل الفعلي", "ghostscript #710184"),
    ("أبل بي دي إف كيت", "عكس المعرفات المفصولة بشرطة داخل سطر عربي", "FB25878989"),
    ("أدوبي أكروبات", "لصق في ماك يبدل المسافة والشرطة برمزَي الخنجر واللامساواة", "UserVoice #51965133"),
    ("كروميوم / بي دي إف يوم", "انعكاس الأقواس بين اتجاهي العربية واللاتينية في السطر المختلط", "#595259336"),
    ("أدوبي أكروبات", "تقطيع الكلمات العربية المشكّلة بالحركات والشدة", "UserVoice #51973031"),
)

# F3c measurement (`docs/invoice/f3c/after.json`, 25 authored documents, PDFKit 27.2.1): 751/761 cells
# exact. Both sides of the fraction, and the document count, are read from that file.
with open(os.path.join(_ROOT, "docs", "invoice", "f3c", "after.json"), encoding="utf-8") as _fh:
    _copy_rows = json.load(_fh)
_copy_pdfkit = [r for r in _copy_rows if r["reader"] == "pdfkit"]
COPY_EXACT = sum(1 for r in _copy_pdfkit if r["status"] == "exact")
COPY_TOTAL = len(_copy_pdfkit)
COPY_DOCS = len({r["case"] for r in _copy_rows})
COPY_FRACTION_CLAIM = f"{_ar(COPY_EXACT)}/{_ar(COPY_TOTAL)}"
COPY_DOCS_CLAIM = _ar(COPY_DOCS)
INVOICE_CLAIM_PAGE = 11      # 0-based: the invoice page the two claims above live on
REPORT_CLAIM_PAGE = 13       # 0-based: the honest-certificate page that prints len(BUG_REPORTS)

ART_DPI_DECLARED = {}
ART_PAGE_SHARE = 0.30

PRINTS_LINK_COUNT = True
LINKS_CLAIM = "و٦٥ رابطا حيا"
GATE_NA = {}
GATE_CHECKS = len(_gate_base.CHECK_NAMES)
GATE_MUTATIONS = _gate_base.MUTATION_SUITE_SIZE - len(GATE_NA)

# Measured zero failing rules under both PDF/A-3b and PDF/UA-1 claims.
CLAIM_EXPECTED = {"3b": set(), "ua1": set()}
ART_FILES = [
    ("{{ART_COVER}}", "embed-guide-v3-cover.jpg"),
    ("{{ART_DIVIDER_A}}", "embed-guide-v3-divider-a.jpg"),
    ("{{ART_DIVIDER_B}}", "embed-guide-v3-divider-b.jpg"),
    ("{{ART_DIVIDER_C}}", "embed-guide-v3-divider-c.jpg"),
    ("{{ART_BACK}}", "embed-guide-v3-back.jpg"),
]

# --------------------------------------------------------------------------------------------------------------
# Stage-5 features (postprocess.py, declared in features.toml).
# --------------------------------------------------------------------------------------------------------------
DEST_NAMES = [
    ("cover", COVER),
    ("basmala", BASMALA),
    ("contents", CONTENTS),
    ("section-1", 3),
    ("section-2", 7),
    ("section-3", 10),
    ("form", 14),
    ("references", REF_PAGE),
    ("back", PAGES - 1),
]
PAGE_LABELS = [(0, "D", 1)]
XMP_TITLE = f"{DOC_TITLE} · الإصدار {GUIDE_VERSION_AR}"
XMP_DESCRIPTION = (
    "الدليل المرجعي الشامل لمعيار PDF الذهبي: الهوية العربية، طبقة النص، "
    "مصفوفة القراء الستة، الفوترة الإلكترونية ZATCA، ومطابقة PDF/A-3b وPDF/UA-1"
)
PDFUA = True
CONFORMANCE = {"pdfaid:part": "3", "pdfaid:conformance": "B", "pdfuaid:part": "1"}

ATTACHMENT_FILES = [
    ("manifest.json", None, "application/json", "Source"),
    ("features.toml", "features.toml", "application/toml", "Data"),
    ("verapdf-baseline.toml", VERAPDF_BASELINE, "application/toml", "Data"),
]


def _field(top_mm: float, height_mm: float) -> list[float]:
    y1 = (PAGE_H_MM - top_mm) * MM
    return [20.46 * MM, y1 - height_mm * MM, 189.54 * MM, y1]


ACROFORM_FIELDS = [
    {"name": "reviewer_name", "tu": "اسم القارئ أو المراجع", "page": 14, "rect": _field(74, 12)},
    {"name": "reviewer_org", "tu": "الجهة أو المؤسسة", "page": 14, "rect": _field(106, 12)},
    {"name": "reviewer_note", "tu": "ملاحظات المراجعة والاعتماد", "page": 14, "rect": _field(140, 46), "multiline": True},
]

# >>> CALIBRATED EXPECTED_LINKS
EXPECTED_LINKS = 65
# <<< CALIBRATED EXPECTED_LINKS
