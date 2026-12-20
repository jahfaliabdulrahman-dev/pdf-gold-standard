#!/usr/bin/env python3
"""Guard: the reading-copy QR + link on the data page must point to this edition's pinned release URL.

Source of truth:
  * nav_spec.GUIDE_VERSION -> release tag `v<GUIDE_VERSION>.0` (never typed per release)
  * the PDF page READING_COPY_PAGE carries one vector QR and one clickable URI link
  * zxingcpp decodes the QR from a 150 dpi render to the literal expected URL
  * neither the spec URL nor the QR/link payload may point to `latest`
  * the link's visible sentence is present in the text layer
  * every QR is an Artifact: its painting is inside /Artifact marked content and no /Figure or
    /Formula structure element exists on its page (decorative duplicate of the adjacent link)
  * every QR has a same-page link annotation covering it with the exact same URI, and the text
    inside that link rectangle is readable in the structure tree (a decorative QR is allowed only
    when the page carries the same link as tagged text — WCAG H67 / owner rule 2026-12-20)
  * Preview (PDFKit) selection text on every page that contains a QR has zero U+FFFC
    (the `aa6d819` promise; PDFKit returns U+FFFC for /Figure-role MCIDs, independently of XObjects)

Exit 0 only when every row passes; every failure is named on stdout.
"""
import argparse
import importlib
import os
import re
import sys

import pikepdf
import pymupdf
import zxingcpp
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.abspath(__file__))
for _path in (ROOT, HERE):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import logical_order  # noqa: E402
import page_text  # noqa: E402
import preview_selection  # noqa: E402
import text_contract  # noqa: E402

RELEASE_BASE = "https://github.com/jahfaliabdulrahman-dev/pdf-gold-standard/releases/download/"
RELEASE_RE = re.compile(r"/releases/download/(v[^/]+)/")


def load_spec(name):
    return importlib.import_module(name)


def expected_url(spec, guide_version: str) -> str:
    kind = "guide" if getattr(spec, "__name__", "") == "nav_spec" else "report"
    tag = f"v{guide_version}.0"
    return f"{RELEASE_BASE}{tag}/{kind}-reading-copy.epub"


def _has_latest(value: str) -> bool:
    return "/latest" in value.lower()


def _release_tag_of(url: str) -> str:
    match = RELEASE_RE.search(url)
    return match.group(1) if match else ""


def _barcodes_with_boxes(page, dpi=150):
    """Decode every QR on the page and return its payload plus its page-space box (top-left origin)."""
    pix = page.get_pixmap(dpi=dpi, alpha=False)
    image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    scale = 72.0 / dpi
    found = []
    for item in zxingcpp.read_barcodes(image):
        pos = getattr(item, "position", None)
        if pos is None:
            continue
        pts = [pos.top_left, pos.top_right, pos.bottom_left, pos.bottom_right]
        xs = [pt.x * scale for pt in pts]
        ys = [pt.y * scale for pt in pts]
        found.append({"text": item.text,
                      "rect": pymupdf.Rect(min(xs), min(ys), max(xs), max(ys))})
    return found


def _barcodes(page) -> list[str]:
    return [item["text"] for item in _barcodes_with_boxes(page)]


def _mul(a, b):
    a0, a1, a2, a3, a4, a5 = a
    b0, b1, b2, b3, b4, b5 = b
    return (a0 * b0 + a1 * b2, a0 * b1 + a1 * b3,
            a2 * b0 + a3 * b2, a2 * b1 + a3 * b3,
            a4 * b0 + a5 * b2 + b4, a4 * b1 + a5 * b3 + b5)


def _apply(m, x, y):
    return m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]


def _add_point(bbox, ctm, x, y):
    px, py = _apply(ctm, float(x), float(y))
    if bbox is None:
        return [px, py, px, py]
    bbox[0] = min(bbox[0], px)
    bbox[1] = min(bbox[1], py)
    bbox[2] = max(bbox[2], px)
    bbox[3] = max(bbox[3], py)
    return bbox


def _overlaps(a, b):
    return a[0] < b[2] and a[2] > b[0] and a[1] < b[3] and a[3] > b[1]


def _mostly_inside(shape, box):
    """True when a painted shape is the QR mark itself, not a page/card background overlapping its box."""
    if not _overlaps(shape, box):
        return False
    area = max(0.0, shape[2] - shape[0]) * max(0.0, shape[3] - shape[1])
    if area <= 0:
        return False
    ix0, iy0 = max(shape[0], box[0]), max(shape[1], box[1])
    ix1, iy1 = min(shape[2], box[2]), min(shape[3], box[3])
    inter = max(0.0, ix1 - ix0) * max(0.0, iy1 - iy0)
    return inter / area >= 0.5


def _non_artifact_paint_in_boxes(pdf, page_index, boxes_top_left):
    """Painting operators whose geometry overlaps a QR box must sit inside /Artifact marked content.

    Returns a list of human-readable violations. Boxes arrive in PyMuPDF's top-left page space;
    content-stream coordinates are PDF user space (origin at the bottom-left of the MediaBox).
    """
    page = pdf.pages[page_index]
    height = float(page.obj["/MediaBox"][3])
    boxes = [(r.x0, height - r.y1, r.x1, height - r.y0) for r in boxes_top_left]
    identity = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    ctm = identity
    ctm_stack = []
    mc_stack = []
    path = None
    violations = []
    for index, (operands, operator) in enumerate(pikepdf.parse_content_stream(page)):
        op = str(operator)
        if op == "q":
            ctm_stack.append(ctm)
        elif op == "Q":
            ctm = ctm_stack.pop() if ctm_stack else identity
        elif op == "cm" and len(operands) >= 6:
            ctm = _mul(tuple(float(v) for v in operands[:6]), ctm)
        elif op in ("BMC", "BDC"):
            mc_stack.append(str(operands[0]) if operands else "")
        elif op == "EMC":
            if mc_stack:
                mc_stack.pop()
        elif op in ("m", "l") and len(operands) >= 2:
            path = _add_point(path, ctm, operands[0], operands[1])
        elif op == "c" and len(operands) >= 6:
            for j in (0, 2, 4):
                path = _add_point(path, ctm, operands[j], operands[j + 1])
        elif op in ("v", "y") and len(operands) >= 4:
            for j in (0, 2):
                path = _add_point(path, ctm, operands[j], operands[j + 1])
        elif op == "re" and len(operands) >= 4:
            x, y, w, h = (float(v) for v in operands[:4])
            for cx, cy in ((x, y), (x + w, y), (x + w, y + h), (x, y + h)):
                path = _add_point(path, ctm, cx, cy)
        elif op in ("f", "F", "f*", "B", "B*", "b", "b*", "S", "s"):
            if path is not None and any(_mostly_inside(path, box) for box in boxes):
                if "/Artifact" not in mc_stack:
                    violations.append(
                        f"p{page_index + 1} op#{index} {op} at {[round(v, 1) for v in path]} is not /Artifact")
            path = None
        elif op == "n":
            path = None
        elif op == "Do" and operands:
            name = str(operands[0])
            xobjects = page.obj.get("/Resources", {}).get("/XObject", {})
            xobj = xobjects.get(name) if hasattr(xobjects, "get") else None
            if xobj is not None:
                bbox = xobj.get("/BBox") if str(xobj.get("/Subtype")) == "/Form" else None
                if bbox is not None and len(bbox) >= 4:
                    x0, y0, x1, y1 = (float(v) for v in bbox[:4])
                    box = None
                    for cx, cy in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
                        box = _add_point(box, ctm, cx, cy)
                    if any(_mostly_inside(box, qr) for qr in boxes) and "/Artifact" not in mc_stack:
                        violations.append(
                            f"p{page_index + 1} op#{index} Do {name} at {[round(v, 1) for v in box]} is not /Artifact")
    return violations


def _structure_on_page(pdf, page_index):
    """(roles on page, MCIDs owned by structure elements on page)."""
    st = pdf.Root.get("/StructTreeRoot")
    if st is None:
        return set(), set()
    pages = {page.obj.objgen: i for i, page in enumerate(pdf.pages)}
    roles, mcids = set(), set()

    def collect_k(k, pno):
        if isinstance(k, pikepdf.Array):
            for child in k:
                collect_k(child, pno)
        elif isinstance(k, int):
            if pno == page_index:
                mcids.add(int(k))
        elif isinstance(k, pikepdf.Dictionary):
            if "/MCID" in k:
                if pno == page_index:
                    mcids.add(int(k.MCID))
            elif "/S" in k:
                walk(k, pno)
            elif "/K" in k:
                collect_k(k["/K"], pno)

    def walk(node, pno):
        if isinstance(node, pikepdf.Array):
            for child in node:
                walk(child, pno)
            return
        if not isinstance(node, pikepdf.Dictionary):
            return
        if "/Pg" in node:
            try:
                pno = pages.get(node["/Pg"].objgen, pno)
            except Exception:
                pass
        if "/S" in node and pno == page_index:
            roles.add(str(node["/S"]))
        if "/K" in node:
            collect_k(node["/K"], pno)

    walk(st.get("/K"), None)
    return roles, mcids


def _tagged_words_by_page(pdf):
    """{page: set of words readable from structure-tree MCIDs} using the same decoder as the gate."""
    draw, spoken, texts, _art = page_text.read_pages(pdf)
    out = {}
    for pi, per in texts.items():
        roles, mcids = _structure_on_page(pdf, pi)
        words = set()
        for mcid in mcids:
            raw = str(per.get(mcid, ""))
            if not raw:
                continue
            logical, _why = logical_order.invert_verified(raw)
            words.update(text_contract.words(logical if logical is not None else raw))
        out[pi] = words
    return out


def _link_text_problems(doc, pdf, page_index, entries, tagged_words):
    """Each QR must be covered by a same-URI link whose rectangle holds tagged text."""
    problems = []
    page = doc[page_index]
    links = [link for link in page.get_links() if link.get("uri")]
    page_words = page.get_text("words")
    for entry in entries:
        uri, qr = entry["text"], entry["rect"]
        center = pymupdf.Point((qr.x0 + qr.x1) / 2, (qr.y0 + qr.y1) / 2)
        covering = [link for link in links if pymupdf.Rect(link["from"]).contains(center)]
        if not covering:
            problems.append(f"p{page_index + 1} {uri}: no link annotation covers the QR")
            continue
        matching = [link for link in covering if link.get("uri") == uri]
        if not matching:
            got = sorted({str(link.get("uri")) for link in covering})
            problems.append(f"p{page_index + 1} {uri}: covering link URI(s) {got} differ from QR")
            continue
        has_tagged_text = False
        for link in matching:
            rect = pymupdf.Rect(link["from"])
            inside = [word[4] for word in page_words
                      if rect.contains(pymupdf.Point((word[0] + word[2]) / 2, (word[1] + word[3]) / 2))]
            tokens = set()
            for text in inside:
                tokens.update(text_contract.words(text))
            if tokens & tagged_words.get(page_index, set()):
                has_tagged_text = True
                break
        if not has_tagged_text:
            problems.append(f"p{page_index + 1} {uri}: link rectangle has no tagged text in the structure tree")
    return problems


def evaluate(pdf_path, spec, guide_version: str | None = None):
    """Return list of (check_name, ok, detail) rows."""
    rows = []

    def add(name, ok, detail=""):
        rows.append((name, bool(ok), detail))

    if guide_version is None:
        guide_version = load_spec("nav_spec").GUIDE_VERSION
    want = expected_url(spec, guide_version)
    declared = str(getattr(spec, "READING_COPY_URL", "") or "")
    declared_tag = str(getattr(spec, "RELEASE_TAG", "") or "")
    want_tag = f"v{guide_version}.0"

    add("spec-release-tag", declared_tag == want_tag,
        f"RELEASE_TAG {declared_tag or 'missing'} vs v{guide_version}.0")
    add("spec-url-not-latest", bool(declared) and not _has_latest(declared), declared or "missing")
    add("spec-url-matches-release", declared == want, declared or "missing")

    page_index = int(getattr(spec, "READING_COPY_PAGE", 14))
    text = str(getattr(spec, "READING_COPY_TEXT", "") or "")
    doc = pymupdf.open(pdf_path)
    pdf = pikepdf.open(pdf_path)
    try:
        if page_index < 0 or page_index >= doc.page_count:
            add("qr-present", False, f"page {page_index + 1} not in {doc.page_count}-page PDF")
            return rows
        page = doc[page_index]
        entries_by_page = {}
        for index in range(doc.page_count):
            entries = _barcodes_with_boxes(doc[index])
            if entries:
                entries_by_page[index] = entries
        decoded = [entry["text"] for entry in entries_by_page.get(page_index, [])]
        qr_pages = sorted(entries_by_page)
        page_text_value = " ".join(page.get_text().split())
        add("label-text", bool(text) and " ".join(text.split()) in page_text_value, text or "missing")
        add("qr-present", bool(decoded), f"barcodes on page {page_index + 1}: {decoded}")
        add("qr-not-latest", bool(decoded) and all(not _has_latest(d) for d in decoded), str(decoded))
        add("qr-matches-release", decoded == [want], f"decoded {decoded} vs {want}")
        link_uris = [l.get("uri") for l in page.get_links() if l.get("uri")]
        add("link-present", bool(link_uris), f"URIs on page {page_index + 1}: {link_uris}")
        add("link-not-latest", bool(link_uris) and all(not _has_latest(u) for u in link_uris), str(link_uris))
        add("link-matches-release", link_uris == [want], f"link {link_uris} vs {want}")
        if decoded and decoded[0] != want:
            got_tag = _release_tag_of(decoded[0])
            add("qr-version", got_tag == want_tag, f"QR release {got_tag or 'unknown'} vs {want_tag}")
        else:
            add("qr-version", decoded == [want], f"QR release {want_tag}")

        artifact_problems = []
        for index, entries in entries_by_page.items():
            artifact_problems.extend(_non_artifact_paint_in_boxes(
                pdf, index, [entry["rect"] for entry in entries]))
            roles, _mcids = _structure_on_page(pdf, index)
            bad_roles = sorted(role for role in roles if role in ("/Figure", "/Formula"))
            if bad_roles:
                artifact_problems.append(f"p{index + 1}: QR page has structure roles {bad_roles}")
        detail = ("; ".join(artifact_problems[:4]) if artifact_problems
                  else f"QR pages {[i + 1 for i in qr_pages]}: all QR painting inside /Artifact")
        add("qr-artifacts", bool(entries_by_page) and not artifact_problems, detail)

        try:
            tagged_words = _tagged_words_by_page(pdf)
            link_problems = []
            for index, entries in entries_by_page.items():
                link_problems.extend(_link_text_problems(doc, pdf, index, entries, tagged_words))
        except Exception as exc:
            link_problems = [f"tagged text reader failed: {exc}"]
        detail = ("; ".join(link_problems[:4]) if link_problems
                  else f"QR pages {[i + 1 for i in qr_pages]}: same-URI link with tagged text on every QR")
        add("qr-text-links", bool(entries_by_page) and not link_problems, detail)

        try:
            preview_pages = preview_selection.pages_many([pdf_path])[0]
            offenders = [i + 1 for i in qr_pages
                         if i < len(preview_pages) and "\ufffc" in preview_pages[i]]
            detail = (f"QR pages {[i + 1 for i in qr_pages]}: Preview U+FFFC on {offenders}"
                      if offenders else f"QR pages {[i + 1 for i in qr_pages]}: 0 U+FFFC")
            add("preview-no-fffc", bool(qr_pages) and not offenders, detail)
        except Exception as exc:
            add("preview-no-fffc", False, f"Preview selection reader failed: {exc}")
    finally:
        pdf.close()
        doc.close()
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf", required=True)
    parser.add_argument("--spec", default=os.environ.get("PDF_SPEC", "nav_spec"))
    parser.add_argument("--guide-version", default=None,
                        help="expected guide version (default: nav_spec.GUIDE_VERSION)")
    args = parser.parse_args()
    spec = load_spec(args.spec)
    rows = evaluate(args.pdf, spec, args.guide_version)
    failed = [name for name, ok, _ in rows if not ok]
    for name, ok, detail in rows:
        print(("PASS " if ok else "FAIL ") + name + (f" — {detail}" if detail else ""))
    if failed:
        print("READING-COPY-QR FAILED — " + ", ".join(failed))
        return 1
    print("PASS reading-copy-qr — QR decodes and link points to the pinned release URL")
    return 0


if __name__ == "__main__":
    sys.exit(main())
