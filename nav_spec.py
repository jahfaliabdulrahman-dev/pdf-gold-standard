"""Single source of truth for the Gold Standard Guide (Edition 3.0).

build.py injects links FROM these numbers and scripts/verify_pdf.py checks the PDF AGAINST them,
so a geometry or target change happens in one place (house rule: CSS, rects and gate share one set
of numbers). All page indices are 0-based.
"""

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
GUIDE_VERSION = "3.0"
# Metadata is part of the document, not of the pipeline (build.py reads these).
DOC_TITLE = "معيار PDF الذهبي — دليل المعيار"
DOC_SUBJECT = "المعيار المرجعي الشامل لإنتاج مستندات PDF العربية التفاعلية والمطابقة للأرشفة والإتاحة"
DOC_KEYWORDS = "PDF, Arabic, RTL, PDF/A-3b, PDF/UA-1, ZATCA, معيار PDF الذهبي"
GUIDE_VERSION_AR = GUIDE_VERSION.translate(str.maketrans("0123456789.", "٠١٢٣٤٥٦٧٨٩٫"))

PAGES = 17
BASMALA, CONTENTS = 1, 2
VOCALISED_PAGES = {1}

# Outline: (level, title, 1-based page) — exactly what doc.set_toc() receives.
TOC = [
    [1, "الغلاف", 1],
    [1, "البسملة والبيان التأسيسي", 2],
    [1, "جدول المحتويات", 3],
    [1, "القسم الأول — الجذور والهوية", 4],
    [2, "لماذا معيارٌ عربيٌّ خالص؟", 5],
    [2, "الهوية البصرية وهندسة الخط العربي", 6],
    [3, "لوحة الزمرد والذهب والورق العاجي", 6],
    [3, "الميزان التايبوغرافي وبوابة قبول الخط", 6],
    [2, "التفاعل الأصيل ونظام التنقل الدائم", 7],
    [1, "القسم الثاني — هندسة الحرف العربي", 8],
    [2, "طبقة النص العربية وإعادة بنائها", 9],
    [3, "الإصلاحات الحتمية وعنقود لام ألف", 9],
    [2, "مصفوفة القرّاء الستة وفاحص النسخ", 10],
    [3, "فاحص النسخ العربي الخالي من القيود", 10],
    [1, "القسم الثالث — الإنتاج المؤسسي والضمان", 11],
    [2, "الفاتورة الضريبية الإلكترونية (ZATCA)", 12],
    [3, "الإشعارات وتعدد الصفحات والاعتماد", 12],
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
    "لماذا معيارٌ عربيٌّ خالص؟",
    "الهوية البصرية وهندسة الخط العربي",
    "التفاعل الأصيل ونظام التنقل الدائم",
    "طبقة النص العربية وإعادة بنائها",
    "مصفوفة القرّاء الستة وفاحص النسخ",
    "الفاتورة الضريبية الإلكترونية (ZATCA)",
    "المطابقة والأرشفة وبوابة التسليم",
    "شهادة الصدق والبلاغات الرسمية",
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
    "محرك Chrome for Testing المثبّت",
]

QR_DARK = "#0F352B"
QR_LIGHT = "#FFFDF8"

# Untagged page furniture band: running footers print inside y in [0, 60] pt and become /Artifact /Pagination.
FURNITURE_BANDS = [(0, 60)]

# Fonts: house families (IBM Plex Sans Arabic + Amiri); the vocalised basmala alone uses the macOS system face.
HOUSE_FONT_PREFIX = ("IBMPlexSansArabic", "Amiri")
BASMALA_FACES = {"GeezaPro"}

SOURCE_HTML = "guide-v2.html"
# >>> CALIBRATED LINE_ORDER_MIN
LINE_ORDER_MIN = 0.792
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
    0: (0.0486, (0.0, 0.0448, 0.039, 0.0, 0.0086, 0.0934, 0.0946, 0.0095, 0.0112, 0.1537, 0.18, 0.013, 0.0059, 0.0731, 0.0436, 0.0068)),
    1: (0.0099, (0.0, 0.0029, 0.0042, 0.0, 0.0057, 0.0656, 0.0655, 0.0073, 0.0, 0.0, 0.0, 0.0, 0.0005, 0.0, 0.0007, 0.0048)),
    2: (0.0171, (0.0015, 0.0257, 0.0302, 0.0068, 0.0016, 0.0, 0.056, 0.0258, 0.0085, 0.0118, 0.0596, 0.027, 0.0, 0.0094, 0.0097, 0.0)),
    3: (0.0399, (0.0064, 0.0062, 0.0153, 0.0283, 0.0149, 0.1481, 0.0848, 0.0179, 0.1437, 0.0172, 0.1402, 0.0, 0.0038, 0.0042, 0.0072, 0.0)),
    4: (0.1106, (0.0613, 0.0926, 0.1164, 0.0853, 0.2349, 0.3559, 0.3845, 0.2612, 0.0211, 0.039, 0.0588, 0.0494, 0.0005, 0.0, 0.0016, 0.005)),
    5: (0.0559, (0.0892, 0.0999, 0.194, 0.1235, 0.0283, 0.0255, 0.0711, 0.0549, 0.0175, 0.0469, 0.0371, 0.0396, 0.0047, 0.014, 0.0229, 0.0258)),
    6: (0.0331, (0.0183, 0.0419, 0.0583, 0.0422, 0.0362, 0.0663, 0.052, 0.0483, 0.0082, 0.0451, 0.0543, 0.0511, 0.0004, 0.0, 0.0019, 0.005)),
    7: (0.026, (0.0063, 0.0061, 0.029, 0.0259, 0.0, 0.0108, 0.0246, 0.0166, 0.0112, 0.1216, 0.1346, 0.0129, 0.0, 0.0056, 0.0112, 0.0)),
    8: (0.0311, (0.0211, 0.0329, 0.0513, 0.0384, 0.0141, 0.0555, 0.0631, 0.0407, 0.0141, 0.0461, 0.0297, 0.0418, 0.006, 0.0129, 0.0149, 0.0155)),
    9: (0.0307, (0.0179, 0.0288, 0.0551, 0.0438, 0.0408, 0.029, 0.0446, 0.0401, 0.0189, 0.0512, 0.0644, 0.0481, 0.0009, 0.0, 0.0031, 0.0052)),
    10: (0.044, (0.0065, 0.0098, 0.036, 0.0327, 0.0226, 0.0213, 0.0508, 0.0188, 0.0251, 0.0935, 0.3761, 0.0028, 0.0, 0.002, 0.0033, 0.0028)),
    11: (0.1063, (0.1196, 0.1901, 0.2071, 0.1403, 0.1784, 0.2904, 0.2746, 0.1988, 0.0071, 0.0208, 0.0383, 0.0238, 0.001, 0.0, 0.0037, 0.0052)),
    12: (0.027, (0.0152, 0.0336, 0.0525, 0.0415, 0.0214, 0.073, 0.0787, 0.0523, 0.0051, 0.011, 0.0256, 0.0124, 0.001, 0.0, 0.0025, 0.0053)),
    13: (0.0267, (0.0206, 0.034, 0.0646, 0.0451, 0.0387, 0.0501, 0.0506, 0.0444, 0.0056, 0.0132, 0.0283, 0.0227, 0.001, 0.0, 0.0028, 0.0047)),
    14: (0.0165, (0.0144, 0.024, 0.0543, 0.0494, 0.0036, 0.0047, 0.0059, 0.0197, 0.0081, 0.0134, 0.0306, 0.019, 0.001, 0.0, 0.0067, 0.0092)),
    15: (0.0298, (0.0132, 0.0211, 0.041, 0.0502, 0.0024, 0.008, 0.0791, 0.1164, 0.0057, 0.0191, 0.0483, 0.0643, 0.001, 0.0, 0.0017, 0.005)),
    16: (0.0355, (0.0, 0.0136, 0.0124, 0.0, 0.0007, 0.0283, 0.0282, 0.0009, 0.0, 0.1876, 0.0825, 0.0, 0.0027, 0.1162, 0.0896, 0.0039)),
}
# <<< CALIBRATED PAGE_INK

# >>> CALIBRATED PAGE_WORDS
PAGE_WORDS = {0: 59, 1: 70, 2: 96, 3: 26, 4: 229, 5: 206, 6: 214, 7: 30, 8: 237, 9: 211, 10: 21, 11: 182, 12: 202, 13: 180, 14: 88, 15: 120, 16: 55}
# <<< CALIBRATED PAGE_WORDS

# >>> CALIBRATED IMAGE_PAGES
IMAGE_PAGES = {0: (1, 0.9995), 3: (1, 0.9995), 7: (1, 0.9995), 10: (1, 0.9995), 15: (4, 0.0185), 16: (1, 0.9995)}
# <<< CALIBRATED IMAGE_PAGES

# >>> CALIBRATED FOOTER
FOOTER = {1: 2, 4: 5, 5: 6, 6: 7, 8: 9, 9: 10, 11: 12, 12: 13, 13: 14, 14: 15, 15: 16}
# <<< CALIBRATED FOOTER

VERSION_SPOTS = [("cover", COVER), ("back", PAGES - 1)]
PRINTED_COUNTS_PAGE = 12     # page 13 prints «N فحصا» and «M عطلا» and «K رابطا»

ART_DPI_DECLARED = {}
ART_PAGE_SHARE = 0.30

PRINTS_LINK_COUNT = True
LINKS_CLAIM = "و٦٤ رابطا حيا"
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
PAGE_LABELS = [(0, None, "غ"), (1, "D", 1)]
XMP_TITLE = f"{DOC_TITLE} · الإصدار {GUIDE_VERSION_AR}"
XMP_DESCRIPTION = (
    "الدليل المرجعي الشامل لمعيار PDF الذهبي: الهوية العربية، طبقة النص، "
    "مصفوفة القرّاء الستة، الفوترة الإلكترونية ZATCA، ومطابقة PDF/A-3b وPDF/UA-1"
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
EXPECTED_LINKS = 64
# <<< CALIBRATED EXPECTED_LINKS
