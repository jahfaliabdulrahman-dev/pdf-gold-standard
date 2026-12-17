"""Spec for «مجلة نَجْد — العدد التذكاري الخاص» (najd-gift.pdf): the 16-page gift magazine.

Same pipeline, different document: this spec only declares what is true of THIS file. Every number under the
CALIBRATED markers is written by `scripts/calibrate.py` from a real build, never typed here.

Deliberate declarations, stated in the document itself:
  · the vocalised couplets on page 8 are shown, NOT claimed to copy mark-for-mark in every reader
    (`VOCALISED_CLAIM = False`);
  · page 14 is a copy-and-listen test sheet (phase 3): it carries no AcroForm field — the page-14 text is
    selectable/copyable/audible in every reader, while `postprocess.form_font` stays as the general engine feature;
  · the reading copy (`najd-gift-reading-copy.epub`) embeds a subset of Najd Regular/Bold for private preview only
    (`granted: false` — no public distribution before written designer permission; no .ttf/.woff2 is committed);
  · the only external destination is `WAITLIST_URL` — one constant, never a GitHub link;
  · Pure-Line Authoring Standard (2026-12-16): ordinary prose on p1–7 and p9–16 carries no combining marks
    (`source_diacritised_words_prose=0`); full vocalisation is confined to p8 and declared as shown-not-copied.
"""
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
    VOCALISED,
    XMP_LANGUAGE,
)

# Page height and the contents row rhythm of this magazine (the shared specs keep their own copies;
# this spec declares its own two lines instead of borrowing another document's module).
PAGE_H_MM = 296.8


def toc_row_top(k: int) -> float:
    return (64 + k * 16.5) * MM


# The file `build.py --spec najd_gift_spec` writes when no output is named.
OUTPUT_PDF = "najd-gift.pdf"

# The one destination of the QR card (page 15): the final waitlist page (verified HTTP 200, phase 2).
WAITLIST_URL = "https://arabic-gold-pdf.jahfaliabdulrahman.workers.dev/"

# Declared exception to docs/PDF-Gold-Standard.md §10.4 («every printed URL is live»): the signature line on
# p15 prints `x.com/JAHFALI_A · @JAHFALI_A` as plain text — WAITLIST_URL is this document's only external
# destination (brief item 6; docstring above), so no second /Link is added. Recorded in docs/layers/CONTRACT.md §5.
PRINTED_URL_EXCEPTIONS = [
    ("p15", "x.com/JAHFALI_A", "signature handle printed as text; WAITLIST_URL is the only external destination"),
]

# This magazine's index and reference rows span the full content width (symmetric 20.46 mm margins,
# 169.08 mm) to align edge-to-edge with `.ded` (p2) and `.colo` (p15). The shared defaults in
# spec_base.py stay untouched for the other three documents (B12).
TOC_ROW_X0, TOC_ROW_X1 = 20.46 * MM, 189.54 * MM
REF_ROW_X0, REF_ROW_X1 = 20.46 * MM, 189.54 * MM

GUIDE_VERSION = "1.0"
DOC_TITLE = "نَجْد — العدد التذكاري الخاص"
DOC_SUBJECT = "مجلة تذكارية في خط نجد ٣٫٢: خمسة أوزان، وكاف تمتد كالكشيدة، وخمسة بدائل، وتشكيل كامل"
DOC_KEYWORDS = "Najd, خط نجد, Arabic type, specimen, magazine"
GUIDE_VERSION_AR = GUIDE_VERSION.translate(str.maketrans("0123456789.", "٠١٢٣٤٥٦٧٨٩٫"))
COVER_TITLE = "نَجْد — العدد التذكاري الخاص"

SOURCE_HTML = "najd-gift.html"

# Muted and primary are ornament and text at once; text uses the darker on-hue inks.
TEXT_INK_TOKENS = {"--muted": "--muted-ink", "--primary": "--primary-ink"}
# The axe gate's self-test: put the old low-contrast gold back into --primary-ink; the gate must name it.
INK_MUTATION = ("--primary-ink", "#B8893A")

PAGES = 16
CONTENTS = 1
BASMALA = 3                         # no basmala line in this magazine; the index is kept for the suite's
                                    # mutations that ask for it, and they report n/a (see GATE_NA)

TOC = [
    [1, "الغلاف", 1],
    [1, "جدول المحتويات", 2],
    [1, "نبض المكان: من الطين إلى الحرف", 3],
    [1, "أوزان نجد الخمسة", 4],
    [1, "مختبر الكاف الذكية", 5],
    [1, "البدائل الأسلوبية", 6],
    [1, "البنية الهندسية ومقياس الحروف", 7],
    [1, "ديوان التشكيل الكامل", 8],
    [1, "توازن الأرقام والأقواس", 9],
    [1, "الإتقان الصامت", 10],
    [1, "لوحة نجد الأولى", 11],
    [1, "لوحة نجد الثانية", 12],
    [1, "نجد في المطبوع والشاشة", 13],
    [1, "اختبر النسخ والاستماع", 14],
    [1, "ختم الصنعة", 15],
    [1, "الغلاف الخلفي", 16],
]

# The navigation strip sits on the thirteen body pages (3..15); cover, contents and back cover carry none.
NAV_PAGES = range(2, 15)


def nav_target(role: str, i: int) -> int:
    """Destination of the button `role` on page index i — this document's pages, not the report's."""
    return {"home": COVER, "contents": CONTENTS, "prev": i - 1, "next": i + 1}[role]


# Contents-page rows, top to bottom -> destination page index (the rows sit on `toc_row_top`).
TOC_ROWS = [2, 3, 4, 5, 7, 9, 13, 14]
CONTENTS_LABELS = [
    "نبض المكان: من الطين إلى الحرف",
    "أوزان نجد الخمسة",
    "مختبر الكاف الذكية",
    "البدائل الأسلوبية",
    "ديوان التشكيل الكامل",
    "الإتقان الصامت",
    "اختبر النسخ والاستماع",
    "ختم الصنعة",
]

# The colophon page carries the single external destination: the QR card links to WAITLIST_URL.
REF_PAGE = 14
REF_URLS = [WAITLIST_URL]
REF_LABELS = ["صفحة الانتظار — المعيار الذهبي للنشر العربي"]
QR_FIXED = [("{{QR_WAITLIST}}", WAITLIST_URL)]
QR_DARK = "#2B1B10"
QR_LIGHT = "#FFFDF9"

HOUSE_FONT_PREFIX = "Najd"
BASMALA_FACES = set()

VOCALISED_CLAIM = False
VOCALISED_REASON = ("البيتان معروضان بالشكل الكامل (ص٨)، ولا ندّعي نسخ الحركات حرفيًا في كل قارئ — "
                    "أُعلن ذلك في الصفحة نفسها وفي REPORT")
VOCALISED_PAGES = set()
# Pure-Line Authoring Standard (2026-12-16): 1-based printed pages allowed to carry Arabic combining marks.
# Page 8 is the declared vocalisation showcase; every other page's prose must carry zero marks.
# `scripts/najd_gift_facts.py` enforces this at source and `scripts/test_najd_pure_line.py` guards it.
PURE_LINE_VOCALISED_PAGES = frozenset({8})

# The page-14 field was removed (phase 3): `ACROFORM_FIELDS = []`; the form-font constants remain declared for a
# future document that opts back in, and `postprocess.form_font` + test_form_font_override stay untouched.
NAJD_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "najd")
FORM_FONT_PATH = os.path.join(NAJD_DIR, "Najd-Regular.ttf")
FORM_FONT_NAME = "/Najd-Regular"
FORM_FONT_KEY = "/NajdForm"


ACROFORM_FIELDS = []   # phase 3: page 14 is «اختبر النسخ والاستماع» — no form field; typed-box readers break Arabic

# This document's MuPDF word-order floor: calibrated by scripts/calibrate.py --write as
# max(LINE_ORDER_FLOOR, measured - LINE_ORDER_DRIFT); the gate refuses any value below the floor.
# >>> CALIBRATED LINE_ORDER_MIN
LINE_ORDER_MIN = 0.957
# <<< CALIBRATED LINE_ORDER_MIN

# >>> DECLARED EXPECTED  (counts the source declares, not a measurement)
EXPECTED = {"pages": 16, "nav_pages": 13, "source_strips": 13, "slots_per_strip": 4, "source_icons": 52,
            "ref_links": 1, "toc_rows": 8}
# <<< DECLARED EXPECTED

VERSION_SPOTS = [("cover", COVER), ("back", PAGES - 1)]
PRINTED_COUNTS_PAGE = None          # decision A1: no developer counts are printed in the magazine
PRINTS_LINK_COUNT = False
GATE_CHECKS = len(_gate_base.CHECK_NAMES)
# Mutations that describe nothing this document carries (measured by scripts/gate_selftest.py, not assumed;
# gate_selftest fails if any of them applies after all).
GATE_NA = {
    "drop_divider_art": "page 4 (index 3) carries no art: the magazine's plates are on pages 1, 3 and 10",
    "wrong_mark": "VOCALISED_CLAIM is False: the magazine shows the couplets and claims no mark-for-mark copy",
    "field_without_tu": "ACROFORM_FIELDS = [] — page 14 is a copy/listen sheet; the document carries no /AcroForm (a filled copy typesets values)",
}
# Extra mutations (scripts/test_gate_mutations_extra.py) whose AcroForm assertions cannot apply to a document
# that declares no fields. Gate self-test's own count is frozen at MUTATION_SUITE_SIZE = 65; these stay separate.
GATE_NA_EXTRA = {
    "foreign_dr_face": "ACROFORM_FIELDS = [] — no /AcroForm; the house-family /DR rule stays exercised by test_form_font_override on other documents",
    "foreign_dr_key": "ACROFORM_FIELDS = [] — no /AcroForm; the declared-key /DR rule stays exercised by test_form_font_override on other documents",
}
GATE_MUTATIONS = _gate_base.MUTATION_SUITE_SIZE - len(GATE_NA)
CLAIM_EXPECTED = {"3b": set(), "ua1": set()}   # measured by scripts/claim_probe.py on this build

ART_FILES = [
    ("{{ART_GIFT_COVER}}", "embed-najd-gift-cover.jpg"),
    ("{{ART_GIFT_COURTYARD}}", "embed-najd-gift-courtyard.jpg"),
    ("{{ART_GIFT_HORIZON}}", "embed-najd-gift-horizon.jpg"),
    ("{{ART_GIFT_PANEL_DAWN}}", "embed-najd-gift-panel-dawn.jpg"),
    ("{{ART_GIFT_PANEL_NIGHT}}", "embed-najd-gift-panel-night.jpg"),
]
# Declared exception with a floor (standards review): the cover art is supplied at 864×1152 — 98.57 dpi at
# its 222.5×296.9 mm placement, below the 300 dpi print recommendation. The declaration pins it (±3 dpi) so
# the gate fails if the image degrades further; replacing the art with a ≥2480×3508 original is a design
# asset decision, not a code change. The three old plates sit under 30% of the page (ART_PAGE_SHARE) and are
# judged by the ceiling only. The two generated panels (pp.11–12, 2026-12-17) cover 60.8% of their pages
# and are supplied at 1752×2336 on a 169.08×220 mm placement = 263.8 dpi; like the cover they pin the
# measured floor (±3 dpi) rather than raising ART_MAX_DPI or lowering ART_PAGE_SHARE. Replacing them with
# ≥300 dpi originals removes the declaration; no upscale is done in the build.
ART_DPI_DECLARED = {0: 99, 10: 264, 11: 264}
ART_PAGE_SHARE = 0.30

DEST_NAMES = [
    ("cover", COVER), ("contents", CONTENTS), ("heart", 2), ("weights", 3), ("kaf", 4), ("styles", 5),
    ("metrics", 6), ("vocalised", 7), ("numerals", 8), ("mastery", 9), ("poster-1", 10), ("poster-2", 11),
    ("press", 12), ("test-copy", 13), ("colophon", 14), ("back", PAGES - 1),
]
PAGE_LABELS = [(0, "D", 1)]   # page labels follow the printed folios ٣..١٥ (physical page = folio)
XMP_TITLE = f"{DOC_TITLE} · الإصدار {GUIDE_VERSION_AR}"
XMP_DESCRIPTION = "مجلة تذكارية في خط نجد ٣٫٢ بهوية نجدية: أوزان، وبدائل، وتشكيل، وصفحة نسخ واستماع"
PDFUA = True
# The running footer (`.foot`, aria-hidden) prints at bottom 11.5 mm → y ≈ 33..43 pt (PDF bottom-left
# origin); Chrome leaves it untagged and postprocess marks it /Artifact /Pagination inside this band.
FURNITURE_BANDS = [(25, 60)]
CONFORMANCE = {"pdfaid:part": "3", "pdfaid:conformance": "B", "pdfuaid:part": "1"}
VERAPDF_BASELINE = "verapdf-baseline-najd-gift.toml"
ACROBAT_BASELINE = "acrobat-baseline-najd-gift.json"

# Reading-copy embedded fonts (phase 3, optional): only the two weights used by reading.css (regular + bold),
# subset with fontTools in reading_copy.py from the EPUB's own text. Local private preview only: the designer's
# written redistribution permission is still `granted: false` (docs/fonts/najd-license.md §5) — no font is committed
# to git and the EPUB stays in the owner's delivery folder, not the repository.
# Reading copy carries the meaningful images (the two panels + the two plates); the other features stay as
# before. Off by default so the three frozen documents' EPUBs remain byte-identical.
EPUB_INLINE_IMAGES = True

EPUB_EMBED_FONTS = [
    {"id": "font-regular", "href": "fonts/Najd-Regular.ttf", "source": FORM_FONT_PATH,
     "media_type": "font/ttf", "family": "Najd", "weight": 400, "style": "normal"},
    {"id": "font-bold", "href": "fonts/Najd-Bold.ttf",
     "source": os.path.join(NAJD_DIR, "Najd-Bold.ttf"),
     "media_type": "font/ttf", "family": "Najd", "weight": 700, "style": "normal"},
]

# Reading-copy purity profile (scripts/check_reading_purity.py): this document declares its own witnesses,
# required terms, and whether a quoted reversed pair has an exception page (none: it cites no defect quote).
PURITY_WITNESSES = ["b-3A/PDF", "js.pdf", "UA/PDF", "A/PDF", "PyMuPDF Chrome HTML"]
PURITY_REQUIRED_TERMS = ("النسخة ٣٫٢", "OpenType Sanitizer")
PURITY_QUOTE_EXCEPTION_PAGE = None

ATTACHMENT_FILES = [
    ("manifest.json", None, "application/json", "Source"),
    ("features.toml", "features.toml", "application/toml", "Data"),
    ("verapdf-baseline.toml", VERAPDF_BASELINE, "application/toml", "Data"),
]

# >>> CALIBRATED PAGE_INK
PAGE_INK = {
    0: (0.2705, (0.0421, 0.0882, 0.0926, 0.0398, 0.2409, 0.1556, 0.0924, 0.0019, 0.3437, 0.3344, 0.1988, 0.2494, 0.5253, 0.6625, 0.5405, 0.7173)),
    1: (0.0174, (0.0013, 0.031, 0.0433, 0.005, 0.0022, 0.0, 0.0274, 0.019, 0.0074, 0.0105, 0.0242, 0.0283, 0.011, 0.0218, 0.0249, 0.0209)),
    2: (0.0972, (0.0157, 0.0444, 0.0515, 0.0336, 0.0168, 0.0546, 0.3941, 0.2774, 0.0153, 0.044, 0.3369, 0.2636, 0.0003, 0.0, 0.0, 0.0049)),
    3: (0.0283, (0.0116, 0.0216, 0.0332, 0.0359, 0.0, 0.0454, 0.0777, 0.0553, 0.0093, 0.0543, 0.0581, 0.0442, 0.0004, 0.0, 0.0, 0.0049)),
    4: (0.0264, (0.014, 0.0191, 0.0346, 0.0353, 0.0023, 0.0794, 0.0842, 0.0023, 0.0262, 0.0492, 0.0341, 0.0371, 0.0002, 0.0, 0.0, 0.0049)),
    5: (0.0234, (0.0133, 0.0185, 0.0317, 0.0374, 0.0046, 0.0203, 0.0483, 0.0335, 0.0023, 0.0236, 0.0539, 0.0327, 0.005, 0.0172, 0.0162, 0.0148)),
    6: (0.0236, (0.0137, 0.0387, 0.0489, 0.0396, 0.0051, 0.0643, 0.0562, 0.0, 0.01, 0.0426, 0.0198, 0.033, 0.0004, 0.0, 0.0, 0.0049)),
    7: (0.0208, (0.015, 0.0182, 0.0441, 0.0358, 0.0092, 0.0514, 0.0503, 0.0094, 0.0103, 0.0371, 0.0236, 0.0231, 0.0004, 0.0, 0.0, 0.0049)),
    8: (0.0215, (0.0114, 0.0203, 0.0521, 0.0373, 0.0089, 0.036, 0.0193, 0.0226, 0.0085, 0.0316, 0.0132, 0.0136, 0.0049, 0.0197, 0.0251, 0.019)),
    9: (0.1554, (0.0216, 0.0558, 0.1985, 0.1388, 0.0219, 0.0588, 0.9621, 0.5981, 0.0033, 0.0345, 0.2497, 0.1265, 0.0002, 0.0, 0.0, 0.0097)),
    10: (0.4009, (0.0063, 0.0305, 0.0472, 0.0192, 0.1797, 0.4402, 0.4482, 0.195, 0.5998, 0.997, 0.9988, 0.6107, 0.3418, 0.5717, 0.5732, 0.353)),
    11: (0.056, (0.0117, 0.0187, 0.0862, 0.024, 0.0068, 0.1272, 0.0893, 0.0003, 0.1409, 0.106, 0.1093, 0.1319, 0.0102, 0.0092, 0.0107, 0.0145)),
    12: (0.0281, (0.0125, 0.0187, 0.0492, 0.0346, 0.0203, 0.0717, 0.0972, 0.052, 0.0, 0.0025, 0.0097, 0.0749, 0.0005, 0.0, 0.0, 0.0049)),
    13: (0.0243, (0.0142, 0.0178, 0.034, 0.0293, 0.0208, 0.0425, 0.0479, 0.0433, 0.0086, 0.0408, 0.041, 0.029, 0.0005, 0.0071, 0.0075, 0.0049)),
    14: (0.0186, (0.0063, 0.0073, 0.0252, 0.0396, 0.0, 0.024, 0.0679, 0.0642, 0.0, 0.0146, 0.0272, 0.0154, 0.0004, 0.0, 0.0, 0.0049)),
    15: (0.0191, (0.0, 0.0, 0.0, 0.0, 0.0, 0.0851, 0.0893, 0.0, 0.0099, 0.045, 0.0461, 0.0075, 0.0047, 0.0053, 0.0066, 0.0047)),
}
# <<< CALIBRATED PAGE_INK

# >>> CALIBRATED PAGE_WORDS
PAGE_WORDS = {0: 27, 1: 125, 2: 125, 3: 102, 4: 81, 5: 117, 6: 106, 7: 103, 8: 111, 9: 98, 10: 16, 11: 16, 12: 124, 13: 164, 14: 93, 15: 19}
# <<< CALIBRATED PAGE_WORDS

# >>> CALIBRATED IMAGE_PAGES
IMAGE_PAGES = {0: (1, 0.9995), 2: (1, 0.1494), 9: (1, 0.1494), 10: (1, 0.608), 11: (1, 0.608), 14: (1, 0.0046)}
# <<< CALIBRATED IMAGE_PAGES

# >>> CALIBRATED FOOTER
FOOTER = {2: 3, 3: 4, 4: 5, 5: 6, 6: 7, 7: 8, 8: 9, 9: 10, 10: 11, 11: 12, 12: 13, 13: 14, 14: 15}
# <<< CALIBRATED FOOTER

# >>> CALIBRATED EXPECTED_LINKS
EXPECTED_LINKS = 61
# <<< CALIBRATED EXPECTED_LINKS

# Reflow-reader gate (scripts/reflow_gate.py). @Voice follows drawing order and font size and merges close
# lines; these are the document's declared checks. REFLOW_WAIVERS records the three items whose removal needs
# a visual gap (owner instruction 2026-12-17: stop and write the reason instead of implementing a visual
# change): control PDFs outside the project reproduce the app-only merges (najd-gift-v2b-2026-12-17/controls).
REFLOW_DOC = {
    "panels": [
        {"page": 11, "caption": "لوحة مستوحاة من خط نجد", "word": "نجد"},
        {"page": 12, "caption": "لوحة مستوحاة من خط نجد", "word": "طين"},
    ],
    "display_numbers": [{"page": 10, "text": "١٦٥٬٩٠٧", "min_size": 40}],
    "verse_pages": [8],
    "back_cover": [{"page": 16, "title": "نجد", "min_size": 80}],
    "headings": [
        {"page": 10, "text": "مدقق الملفات", "min_size": 20, "body": "كل ملفات الخط"},
        {"page": 10, "text": "OpenType Sanitizer", "min_size": 17},
    ],
}
REFLOW_WAIVERS = [
    {"rule": "display-number-separation", "page": 10,
     "reason": "visual-change-required: separating the 44 pt number from its 10.5 pt sentence needs a vertical gap; "
               "the app-only merge is reproduced by an external control PDF (owner instruction 2026-12-17: stop)"},
    {"rule": "verse-line-separation", "page": 8,
     "reason": "visual-change-required: separating the verse lines needs a layout change; the app-only merge is "
               "reproduced by an external control PDF (owner instruction 2026-12-17: stop)"},
    {"rule": "back-cover-title-separation", "page": 16,
     "reason": "visual-change-required: separating the 96 pt title from its 15 pt subtitle needs a vertical gap; "
               "the app-only merge is reproduced by an external control PDF (owner instruction 2026-12-17: stop)"},
]
