"""pdfminer.six (through pdfplumber) — the pure-Python extractor inside many document pipelines.

One dependency serves three purposes on purpose: the same library is a declared reader, the structure-tree
source for the structural checks (`page.structure_tree`), and the GLYPH GEOMETRY source for `segment-order`
(`boxes_many`). Two libraries reading the same file would be two interpretations to keep in step.

`boxes_many` is not a second reader: it returns the same `LTChar` objects the text path already walks, as
boxes instead of characters. The checker reads POSITIONS from it and never the order of its text (pdfminer
returns Arabic letter-reversed). It exists because on wkhtmltopdf/Qt output pdfminer emits one box per WORD
(measured: 84 boxes for 84 words on the owner's invoice), so a line must be assembled from glyph positions
rather than from its boxes.
"""
from importlib.metadata import version as dist_version

import pdfplumber
from pdfminer.high_level import extract_pages
from pdfminer.layout import LTChar, LAParams
from pdfminer.pdfpage import PDFPage

NAME = "pdfminer"


def version() -> str:
    return f"pdfplumber {dist_version('pdfplumber')} · pdfminer.six {dist_version('pdfminer.six')}"


def text(path: str) -> str:
    return text_many([path])[0]


def pages_many(paths: list[str]) -> list[list[str]]:
    """The same reading, one string per page (see `pdfium.pages_many`)."""
    out = []
    for path in paths:
        with pdfplumber.open(path) as pdf:
            out.append([(page.extract_text() or "") for page in pdf.pages])
    return out


def text_many(paths: list[str]) -> list[str]:
    return ["\n".join(pages) for pages in pages_many(paths)]


def _glyphs(node):
    """Every `LTChar` under a layout object, depth first — the page holds BOXES, the boxes hold LINES."""
    if isinstance(node, LTChar):
        yield node
        return
    try:
        children = iter(node)
    except TypeError:
        return
    for child in children:
        yield from _glyphs(child)


def boxes_many(paths: list[str]) -> list[list[list[dict]]]:
    """Per file, per page, one box per drawn character: {x0, x1, y0, y1, size, text, upright}.

    Coordinates are pdfminer's, in PDF user space with y upwards — the space the page is drawn in, so a box
    can be compared with a render without a transform. `size` is the font size pdfminer reports (it IS the
    bbox height for horizontal text, in the pinned source); the gap thresholds in `segment_order` are in em.
    `upright` is False for a rotated glyph, whose x is not comparable with the page's.

    `/Rotate` is read from the PDF PAGE, not from the layout object: measured in pdfminer.six 20260107,
    `PDFPageAggregator.begin_page` builds `LTPage(self.pageno, mediabox)` with the DEFAULT `rotate=0`, so
    `LTPage.rotate` is always 0 and a `/Rotate 180` page would be judged in the wrong frame with no guard
    firing. `extract_pages` builds its aggregator internally (it takes no aggregator class), so the rotation
    is collected in the same pass over the page tree and zipped by page index.
    """
    out = []
    for path in paths:
        pages = []
        with open(path, "rb") as handle:
            rotates = [int(getattr(page, "rotate", 0) or 0) for page in PDFPage.get_pages(handle)]
        for index, page in enumerate(extract_pages(path, laparams=LAParams())):
            items = [{"x0": round(float(c.x0), 3), "x1": round(float(c.x1), 3),
                      "y0": round(float(c.y0), 3), "y1": round(float(c.y1), 3),
                      "size": round(float(c.size), 3), "text": c.get_text(),
                      "upright": bool(getattr(c, "upright", True))}
                     for c in _glyphs(page)]
            # A rotated page's coordinates are not the page's, and `segment_order` refuses to judge one rather
            # than comparing two frames.
            rotate = rotates[index] if index < len(rotates) else int(getattr(page, "rotate", 0) or 0)
            pages.append({"rotate": rotate, "boxes": items})
        out.append(pages)
    return out
