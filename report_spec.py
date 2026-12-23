"""Spec for «الحرف المقلوب» — the proof report.

One document, one spec: `build.py` injects the interactive layer FROM these numbers, `scripts/verify_pdf.py`
checks the PDF AGAINST them, and `postprocess.py` writes the metadata declared here. A page added or removed
breaks the build until every number below is re-measured (`scripts/calibrate.py`), never hand-tuned.

Measurement provenance: every figure printed in the report is copied from ROADMAP.md, which records the build
and the reader it was measured on. This file carries no claim of its own.
"""

import spec_base as _gate_base   # the gate's own contract: CHECK_NAMES, MUTATION_SUITE_SIZE
from render_markup import arabic_digits
# The printed gate count is derived once, before the outline is written: the outline title must repeat the
# exact text the page prints, not a hand-typed number (the old outline said «أربعة وثلاثون» while the page
# printed the derived ٤٢).  The gate count itself is unchanged.
GATE_CHECKS = len(_gate_base.CHECK_NAMES)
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

GUIDE_VERSION = "1.4"
# Metadata is part of the document, not of the pipeline (build.py reads these).
DOC_TITLE = "الحرف المقلوب — تقرير إثبات عن طبقة النص العربية في PDF"
DOC_SUBJECT = "تشخيص وإصلاح وإثبات لطبقة النص العربية في PDF"
DOC_KEYWORDS = "PDF, Arabic, RTL, PDF/A-3b, طبقة النص, إثبات"
GUIDE_VERSION_AR = GUIDE_VERSION.translate(str.maketrans("0123456789.", "٠١٢٣٤٥٦٧٨٩٫"))

PAGES = 17
# Where the writer puts a wrapped line's trailing space (fix_text_layer.space_wrapped_lines): beside a show on
# the SAME baseline as the line's end, so a list number drawn a unit off its text is not pulled into two
# baselines and repainted last. Reviewer's decision on PR #104 (23 December 2026): the report and its print
# copy only — see nav_spec and docs/layers/CONTRACT.md for why the guide differs.
LINE_END_SPACE_SAME_BASELINE = True
BASMALA, CONTENTS = 1, 2
# Pages that set vocalised text in the macOS system face (webfont subsets misplace tashkeel in Chrome).
VOCALISED_PAGES = {1, 9}

TOC = [
    [1, "الغلاف", 1],
    [1, "البسملة", 2],
    [1, "جدول المحتويات", 3],
    [1, "القسم الأول — التشخيص", 4],
    [2, "لماذا يُقلب الحرف؟", 5],
    [2, "القياس: خمسة قرّاء", 6],
    [1, "القسم الثاني — الإصلاح والإثبات", 7],
    [2, "إصلاح ١ — شكل واحد = حرف واحد", 8],
    [2, "إصلاح ٢ — الأشكال المدموجة", 9],
    [2, "إصلاح ٣ — التشكيل", 10],
    [2, "إصلاح ٤ — ترتيب السطر واللاتينية", 11],
    [2, f"البوابة: {arabic_digits(GATE_CHECKS)} فحصا", 12],
    [2, "المطابقة: PDF/A-3b", 13],
    [2, "ما لا يفعله هذا الملف", 14],
    [1, "النموذج والمراجع", 15],
    [2, "المراجع والأدوات", 16],
    [1, "الغلاف الخلفي", 17],
]

# Nav strip: 4 fixed buttons on every body page. Slot x (left edge, pt) -> role.
NAV_PAGES = range(3, 16)            # pages 4..16 (index 3..15)


def nav_target(role: str, i: int) -> int:
    """Expected destination of the button `role` on page index i."""
    return {"home": COVER, "contents": CONTENTS, "prev": i - 1, "next": i + 1}[role]


# Contents-page rows, top to bottom -> destination page index.
TOC_ROWS = [4, 5, 7, 11, 12, 13, 15]


def toc_row_top(k: int) -> float:
    return (64 + k * 16.5) * MM



# References page: external links, top to bottom. {{QR_1}}..{{QR_4}} in the HTML carry the same URLs.
REF_PAGE = 15
REF_URLS = [
    "https://github.com/IBM/plex",
    "https://pymupdf.readthedocs.io",
    "https://github.com/veraPDF/veraPDF-library",
    "https://developer.chrome.com/docs/chromium/headless",
]

# Accessible names: a generic label on every row announces nothing. One per row, in row order.
CONTENTS_LABELS = [
    "لماذا يُقلب الحرف؟",
    "القياس: خمسة قرّاء",
    "أربعة إصلاحات",
    "البوابة",
    "المطابقة",
    "ما لا يفعله هذا الملف",
    "المراجع والأدوات",
]
REF_LABELS = ["عائلة خطوط IBM Plex", "مكتبة PyMuPDF", "أداة veraPDF", "محرك Chrome Headless"]


HOUSE_FONT_PREFIX = "IBMPlexSansArabic"
BASMALA_FACES = {"GeezaPro"}

SOURCE_HTML = "report-v1.html"

# Pre-PDF reading copy (same contract as nav_spec): deterministic identity from the rendered markup.
EPUB_MODIFIED = "2026-12-19T00:00:00Z"
READING_COPY_EMBED = {
    "name": "report-reading-copy.epub",
    "description": "نسخة القراءة النصية الكاملة للتقرير — EPUB 3.3 للبحث والنسخ وقارئ الشاشة",
}
# The release tag is the guide edition's tag (v3.2.0): the public release carries both reading copies.
# Derived once in nav_spec from GUIDE_VERSION; never typed into the URL or the markup.
from nav_spec import RELEASE_TAG  # noqa: E402  (single source of the release tag)
READING_COPY_URL = (
    "https://github.com/jahfaliabdulrahman-dev/pdf-gold-standard/releases/download/"
    f"{RELEASE_TAG}/report-reading-copy.epub"
)
READING_COPY_PAGE = 14
READING_COPY_TEXT = "نسخة نصية سليمة للنسخ والبحث وقارئ الشاشة"
READING_COPY_BOX_MM = (20.46, 243, 189.54, 265)   # x0, top, x1, bottom (matches .reading-copy CSS)
QR_FIXED = [("{{QR_READING_COPY}}", READING_COPY_URL)]
# The MuPDF word-order floor for THIS document: calibrated by scripts/calibrate.py --write as
# max(gate_policy.LINE_ORDER_FLOOR, measured - gate_policy.LINE_ORDER_DRIFT), and the gate refuses any
# value below the floor. The two numbers live in gate_policy.py, not in this comment.
# >>> CALIBRATED LINE_ORDER_MIN
LINE_ORDER_MIN = 0.750
# <<< CALIBRATED LINE_ORDER_MIN

# --------------------------------------------------------------------------------------------------------------
# P-1 · What MUST exist. Measured on the approved build; `scripts/calibrate.py --write` rewrites the blocks
# marked CALIBRATED. Never edit one to make a failing build pass.
# --------------------------------------------------------------------------------------------------------------
# >>> DECLARED EXPECTED  (counts of structures the spec declares, not a measurement)
EXPECTED = {"pages": 17, "nav_pages": 13, "source_strips": 13, "slots_per_strip": 4, "source_icons": 52, "ref_links": 4, "toc_rows": 7}
# <<< DECLARED EXPECTED


PAGE_INK_MIN_RETENTION, PAGE_INK_CELL_FLOOR = 0.60, 0.005
# >>> CALIBRATED PAGE_INK
PAGE_INK = {
    0: (0.071, (0.0, 0.2182, 0.0979, 0.0, 0.0007, 0.1098, 0.2419, 0.0087, 0.0108, 0.1594, 0.1925, 0.0121, 0.0046, 0.0203, 0.0541, 0.004)),
    1: (0.0064, (0.0, 0.01, 0.0132, 0.0, 0.0024, 0.0356, 0.0325, 0.0024, 0.0, 0.0, 0.0, 0.0, 0.005, 0.0, 0.0, 0.0004)),
    2: (0.0118, (0.0006, 0.0274, 0.0338, 0.0062, 0.0033, 0.0, 0.0292, 0.0246, 0.002, 0.0087, 0.0258, 0.0123, 0.0, 0.0077, 0.0073, 0.0)),
    3: (0.1357, (0.0073, 0.0065, 0.0, 0.0, 0.0, 0.5127, 0.6325, 0.1286, 0.0004, 0.5925, 0.2849, 0.0018, 0.0, 0.0, 0.0, 0.0)),
    4: (0.0295, (0.0252, 0.0362, 0.0414, 0.0408, 0.018, 0.0453, 0.0516, 0.0336, 0.0225, 0.0425, 0.0677, 0.0399, 0.0025, 0.0, 0.0, 0.0053)),
    5: (0.0266, (0.0116, 0.0402, 0.0601, 0.0399, 0.0061, 0.026, 0.01, 0.032, 0.022, 0.0619, 0.0395, 0.0377, 0.0042, 0.0055, 0.0176, 0.0112)),
    6: (0.1195, (0.0066, 0.0065, 0.0, 0.0, 0.0011, 0.1419, 0.3711, 0.1392, 0.0092, 0.1756, 0.2206, 0.0043, 0.0011, 0.4116, 0.4161, 0.0017)),
    7: (0.1997, (0.0388, 0.0737, 0.0872, 0.0547, 0.5272, 0.8693, 0.871, 0.5358, 0.0145, 0.0289, 0.0556, 0.0285, 0.0025, 0.0, 0.0, 0.0005)),
    8: (0.0243, (0.0155, 0.0266, 0.0658, 0.0371, 0.0138, 0.0335, 0.0471, 0.0193, 0.0166, 0.0427, 0.0456, 0.0227, 0.0025, 0.0, 0.0, 0.0004)),
    9: (0.0229, (0.0065, 0.0228, 0.0335, 0.0148, 0.0167, 0.0558, 0.069, 0.0288, 0.0098, 0.0324, 0.032, 0.0246, 0.0025, 0.0, 0.0088, 0.0088)),
    10: (0.028, (0.0309, 0.0571, 0.0734, 0.0439, 0.0209, 0.052, 0.0528, 0.0429, 0.0087, 0.0186, 0.029, 0.0146, 0.0025, 0.0, 0.0, 0.001)),
    11: (0.0208, (0.0137, 0.0368, 0.0453, 0.0383, 0.0086, 0.052, 0.0636, 0.0235, 0.0065, 0.0123, 0.0143, 0.0144, 0.0025, 0.0, 0.0, 0.0008)),
    12: (0.023, (0.0125, 0.0309, 0.0506, 0.0392, 0.0186, 0.0473, 0.0582, 0.0273, 0.0067, 0.0143, 0.0395, 0.0194, 0.0025, 0.0, 0.0, 0.0008)),
    13: (0.016, (0.0168, 0.0243, 0.0306, 0.0361, 0.0068, 0.0048, 0.0259, 0.0357, 0.008, 0.0146, 0.0265, 0.0223, 0.0025, 0.0, 0.0, 0.0009)),
    14: (0.0199, (0.0296, 0.0515, 0.0481, 0.0488, 0.0, 0.0, 0.0, 0.0109, 0.0057, 0.0123, 0.0143, 0.0094, 0.0032, 0.0502, 0.0256, 0.0085)),
    15: (0.0199, (0.0063, 0.0182, 0.0284, 0.043, 0.0, 0.0023, 0.0429, 0.1056, 0.0, 0.0, 0.0181, 0.0386, 0.0023, 0.0052, 0.0061, 0.0008)),
    16: (0.173, (0.0, 0.0, 0.0, 0.0, 0.0024, 0.0338, 0.0355, 0.0017, 0.0935, 0.5271, 0.5167, 0.103, 0.1202, 0.5878, 0.5939, 0.1485)),
}
# <<< CALIBRATED PAGE_INK

# >>> CALIBRATED PAGE_WORDS
PAGE_WORDS = {0: 44, 1: 38, 2: 71, 3: 10, 4: 156, 5: 160, 6: 11, 7: 155, 8: 142, 9: 105, 10: 154, 11: 132, 12: 123, 13: 96, 14: 94, 15: 67, 16: 19}
# <<< CALIBRATED PAGE_WORDS

# >>> CALIBRATED IMAGE_PAGES
IMAGE_PAGES = {0: (1, 0.9995), 3: (1, 0.9995), 6: (1, 0.9995), 16: (1, 0.9995)}
# <<< CALIBRATED IMAGE_PAGES

# >>> CALIBRATED FOOTER
FOOTER = {1: 2, 4: 5, 5: 6, 7: 8, 8: 9, 9: 10, 10: 11, 11: 12, 12: 13, 13: 14, 14: 15, 15: 16}
# <<< CALIBRATED FOOTER

VERSION_SPOTS = [("cover", COVER), ("back", PAGES - 1)]
PRINTED_COUNTS_PAGE = 11      # the page that prints «N فحصا» and «M عطلا»

ART_DPI_DECLARED = {3: 205, 6: 205, 16: 205}   # measured: min(w,h) dpi of the artwork at A4
ART_PAGE_SHARE = 0.30
ART_FILES = [
    ("{{ART_COVER}}", "embed-report-cover.jpg"),
    ("{{ART_DIVIDER}}", "embed-report-divider-a.jpg"),
    ("{{ART_DIVIDER2}}", "embed-report-divider-b.jpg"),
    ("{{ART_BACK}}", "embed-back.jpg"),
]

PRINTS_LINK_COUNT = True     # page 12 prints «٦٤ رابطا»; the gate parses and compares it
LINKS_CLAIM = "و٦٤ رابطا حيا"   # injected into {{LINKS_CLAIM}}; the print variant states its own truth
GATE_NA = {}                                   # every mutation applies to this document
GATE_MUTATIONS = _gate_base.MUTATION_SUITE_SIZE - len(GATE_NA)
# Measured 2026-11-17 by scripts/claim_probe.py on this build: zero rules remain under either claim.
CLAIM_EXPECTED = {"3b": set(), "ua1": set()}

# --------------------------------------------------------------------------------------------------------------
# Stage-5 features (postprocess.py, declared in features.toml).
# --------------------------------------------------------------------------------------------------------------
DEST_NAMES = [("cover", COVER), ("basmala", BASMALA), ("contents", CONTENTS), ("section-1", 3),
              ("section-2", 6), ("form", 14), ("references", REF_PAGE), ("back", PAGES - 1)]
PAGE_LABELS = [(0, None, "غ"), (1, "D", 1)]
# The class the navigation strip is drawn with: the producer removes it and the gate reads it.
XMP_TITLE = f"{DOC_TITLE} · الإصدار {GUIDE_VERSION_AR}"   # one source of truth for the title string
XMP_DESCRIPTION = "تشخيص وإصلاح وإثبات لطبقة النص العربية في PDF، بأرقام مقاسة على خمسة قرّاء"
# Declared only when veraPDF reports ZERO failures for it — the gate reads the baseline and refuses otherwise.
PDFUA = True

# Text that sits outside every marked-content block is page furniture. The producer marks it
# /Artifact /Pagination, and this band is the ONLY place such text may sit: a body line swept into the
# artifact is text a screen reader never reads, so anything outside the band stops the build by name.
FURNITURE_BANDS = [(0, 60)]   # the running footer prints at y=36.4 (measured)
CONFORMANCE = {"pdfaid:part": "3", "pdfaid:conformance": "B", "pdfuaid:part": "1"}
VERAPDF_BASELINE = "verapdf-baseline-report.toml"

ATTACHMENT_FILES = [
    ("manifest.json", None, "application/json", "Source"),
    ("features.toml", "features.toml", "application/toml", "Data"),
    ("verapdf-baseline.toml", VERAPDF_BASELINE, "application/toml", "Data"),
]

# Widget rectangles in PDF points (origin bottom-left). The HTML draws the line each field sits on.
def _field(top_mm: float, height_mm: float) -> list[float]:
    y1 = (PAGE_H_MM - top_mm) * MM
    return [20.46 * MM, y1 - height_mm * MM, 189.54 * MM, y1]


ACROFORM_FIELDS = [
    {"name": "reader_name", "tu": "اسم القارئ", "page": 14, "rect": _field(72, 12)},
    {"name": "reader_email", "tu": "البريد الإلكتروني", "page": 14, "rect": _field(106, 12)},
    {"name": "reader_note", "tu": "ملاحظة عن الملف", "page": 14, "rect": _field(144, 45), "multiline": True},
]

# >>> CALIBRATED EXPECTED_LINKS
EXPECTED_LINKS = 64
# <<< CALIBRATED EXPECTED_LINKS
