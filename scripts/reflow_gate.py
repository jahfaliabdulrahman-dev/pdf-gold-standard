#!/usr/bin/env python3
"""Reflow-reader gate: extract text blocks in drawing order with font sizes from PDFium and pdf.js,
then flag the geometric defects that reflow readers such as @Voice expose.

WHY THIS GATE EXISTS
@Voice (Android) ignores the structure tree: it follows drawing order, infers headings from font size,
and merges vertically close lines into one paragraph. The tagged-PDF gates and Acrobat readings did not
catch the panel-caption reversal (caption painted before its image/word), the 12 pt card heading that
@Voice merged with its sentence, the display number that merged into its 10.5 pt sentence, the verse
lines that merged without a paragraph break, or the back-cover title/subtitle merge. This gate reads the
PDF the way a reflow reader does — PDFium (pypdfium2) and pdf.js (`pdfjs_reflow.mjs`) — and checks those
rules directly from glyph geometry and draw order.

RULES
  figure-caption-order      a panel caption is painted after the large overlay word (and an image exists)
  caption-text              the caption text read by each engine matches the declared reading-order text
  display-number-separation a >=32 pt display number is vertically separated from the following small line
  verse-line-separation     consecutive same-size verse lines are separated by a real paragraph gap
  back-cover-title-separation a >=60 pt title is vertically separated from the following subtitle
  heading-size-floor        declared headings meet their minimum font size and stay off the body baseline

A finding may be waived only by an explicit entry in the document spec's REFLOW_WAIVERS, with a written
reason; the gate prints WAIVED lines and still exits 0 only when no unwaived finding remains. This keeps a
known, owner-visible blocker visible instead of hiding it in prose.

USAGE
  python3 scripts/reflow_gate.py najd-gift.pdf --spec najd_gift_spec --json reflow.json
  python3 scripts/reflow_gate.py guide-v3-ar.pdf --spec nav_spec --report-only
"""
import argparse
import importlib
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for path in (ROOT, HERE):
    if path not in sys.path:
        sys.path.insert(0, path)

import pypdfium2 as pdfium  # noqa: E402
import reading_pdf  # noqa: E402

PDFJS_SCRIPT = os.path.join(HERE, "pdfjs_reflow.mjs")
BIDI = "\u200e\u200f\u061c\ufeff"
ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def norm(text):
    text = re.sub("[" + BIDI + "]", "", str(text))
    return re.sub(r"\s+", " ", text).strip()


def load_spec(name):
    return importlib.import_module(name)


def pdfjs_pages(paths):
    node = "node"
    if not os.path.isfile(PDFJS_SCRIPT):
        raise RuntimeError("pdfjs_reflow.mjs is missing")
    proc = subprocess.run([node, PDFJS_SCRIPT, *[os.path.abspath(p) for p in paths]],
                          capture_output=True, text=True, timeout=300, cwd=HERE)
    if proc.returncode != 0:
        raise RuntimeError("node/pdf.js failed: " + (proc.stderr or proc.stdout).strip()[:300])
    data = json.loads(proc.stdout)
    return data["version"], {os.path.abspath(p): v for p, v in data["pages"].items()}


def pdfium_lines(pdf_path):
    """Lines as PDFium chars report them, in glyph order: text, baseline y, font size, bbox, draw order."""
    pages = reading_pdf.read_pages(pdf_path)
    out = []
    images = []
    doc = pdfium.PdfDocument(pdf_path)
    try:
        for pno, page_data in enumerate(pages):
            groups = reading_pdf.line_groups(page_data["chars"])
            lines = []
            for group in groups:
                if not group:
                    continue
                text = norm(reading_pdf.assemble_text(group, drop_separators=False))
                if not text:
                    continue
                lines.append({
                    "text": text,
                    "size": max(c["size"] for c in group),
                    "y": sum(c["y"] for c in group) / len(group),
                    "x0": min(c["x0"] for c in group),
                    "x1": max(c["x1"] for c in group),
                    "bottom": min(c["bottom"] for c in group),
                    "top": max(c["top"] for c in group),
                    "order": min(c["index"] for c in group),
                })
            lines.sort(key=lambda line: line["order"])
            out.append(lines)
            page = doc[pno]
            page_images = []
            for obj in page.get_objects():
                if obj.type == 3:  # FPDF_PAGEOBJ_IMAGE
                    x0, y0, x1, y1 = obj.get_bounds()
                    page_images.append({"x0": x0, "y0": y0, "x1": x1, "y1": y1})
            images.append(page_images)
    finally:
        doc.close()
    return out, images


def pdfjs_lines(page_payload):
    """Group pdf.js text items by baseline while preserving the draw-order index of each line."""
    lines = []
    for index, item in enumerate(page_payload["items"]):
        size = float(item.get("height") or 0)
        if not item.get("str") or size <= 0:
            continue
        y = float(item.get("y") or 0)
        placed = None
        for line in lines:
            if abs(y - line["y"]) <= 0.35 * max(size, line["size"]):
                placed = line
                break
        if placed is None:
            placed = {"text": "", "size": size, "y": y, "x0": item["x"], "x1": item["x"] + item.get("width", 0),
                      "order": index, "items": []}
            lines.append(placed)
        placed["items"].append((index, item))
        placed["size"] = max(placed["size"], size)
    for line in lines:
        line["text"] = norm("".join(item["str"] for _, item in line["items"]))
        line["order"] = min(index for index, _ in line["items"])
        line["x0"] = min(item["x"] for _, item in line["items"])
        line["x1"] = max(item["x"] + item.get("width", 0) for _, item in line["items"])
    lines.sort(key=lambda line: line["order"])
    return lines


def find_line(lines, needle, min_size=None, max_size=None):
    needle = norm(needle)
    hits = [line for line in lines if needle and needle in line["text"]
            and (min_size is None or line["size"] >= min_size - 0.25)
            and (max_size is None or line["size"] <= max_size + 0.25)]
    return max(hits, key=lambda line: line["size"]) if hits else None


def make_finding(rule, engine, pno, message, text=""):
    return {"rule": rule, "engine": engine, "page": pno, "message": message, "text": text}


def check_page(pno, spec, doc_cfg, engines):
    findings = []
    auto = not any(doc_cfg.get(key) for key in ("panels", "display_numbers", "verse_pages", "back_cover", "headings"))
    cfg_panels = [p for p in doc_cfg.get("panels", []) if p["page"] == pno]
    cfg_numbers = [p for p in doc_cfg.get("display_numbers", []) if p["page"] == pno]
    cfg_headings = [p for p in doc_cfg.get("headings", []) if p["page"] == pno]
    cfg_verse = pno in doc_cfg.get("verse_pages", [])
    cfg_back = [p for p in doc_cfg.get("back_cover", []) if p["page"] == pno]

    for engine, payload in engines.items():
        lines = payload["lines"][pno - 1] if pno - 1 < len(payload["lines"]) else []
        images = payload.get("images", [[]])[pno - 1] if pno - 1 < len(payload.get("images", [])) else []
        if auto:
            # Generic shape checks for documents that have no REFLOW_DOC declaration yet: the same rules
            # applied by shape rather than by name, so a failure in the other three documents is measured
            # and reported instead of silently skipped.
            big = [line for line in lines if line["size"] >= 60]
            for caption in [line for line in lines if 5 <= line["size"] <= 12
                            and line["text"].startswith(("لوحة", "شكل", "جدول", "صورة", "مخطط", "خطاطة"))]:
                earlier = [line for line in big if line["order"] < caption["order"]]
                if earlier:
                    findings.append(make_finding("figure-caption-order", engine, pno,
                                                 "caption is drawn before a >=60 pt line on the page",
                                                 caption["text"][:60]))
            for number in [line for line in lines if line["size"] >= 32
                           and re.search(r"[0-9٠-٩]", line["text"]) and len(line["text"]) < 40]:
                below = [line for line in lines if line["size"] < 0.5 * number["size"] and line["y"] < number["y"]]
                if below:
                    nxt = max(below, key=lambda line: line["y"])
                    gap = number["y"] - nxt["y"]
                    if gap < 0.85 * number["size"]:
                        findings.append(make_finding("display-number-separation", engine, pno,
                                                     "number %.0f pt sits %.1f pt above a %.1f pt line"
                                                     % (number["size"], gap, nxt["size"]), number["text"]))
            for title in big:
                below = [line for line in lines if 8 <= line["size"] <= 30 and line["y"] < title["y"]]
                if below:
                    nxt = max(below, key=lambda line: line["y"])
                    gap = title["y"] - nxt["y"]
                    if gap < 0.8 * title["size"]:
                        findings.append(make_finding("back-cover-title-separation", engine, pno,
                                                     "%.0f pt title sits %.1f pt above %.1f pt text"
                                                     % (title["size"], gap, nxt["size"]), title["text"][:40]))
            verse = [line for line in lines if 16 <= line["size"] <= 30 and len(line["text"]) >= 12]
            verse.sort(key=lambda line: -line["y"])
            for first, second in zip(verse, verse[1:]):
                gap = first["y"] - second["y"]
                indent = abs(first["x0"] - second["x0"])
                if gap < 1.95 * first["size"] and indent >= 20 and abs(first["size"] - second["size"]) < 0.5:
                    findings.append(make_finding("verse-line-separation", engine, pno,
                                                 "verse-like lines %.1f pt apart at %.1f pt with %.1f pt indent"
                                                 % (gap, first["size"], indent), first["text"][:40]))
            continue
        # A-1: panel caption after the image and the large overlay word, with the right text.
        for panel in cfg_panels:
            caption = find_line(lines, panel["caption"], max_size=14)
            word = find_line(lines, panel["word"], min_size=90)
            if not images:
                findings.append(make_finding("figure-caption-order", engine, pno,
                                             "no image object on the panel page: %s" % panel["caption"]))
            if caption is None:
                findings.append(make_finding("figure-caption-order", engine, pno,
                                             "caption not extracted: %s" % panel["caption"]))
                continue
            if caption["text"] != norm(panel["caption"]):
                findings.append(make_finding("caption-text", engine, pno,
                                             "caption text differs: %r" % caption["text"], caption["text"]))
            if word is not None and caption["order"] < word["order"]:
                findings.append(make_finding("figure-caption-order", engine, pno,
                                             "caption is drawn before the overlay word %r" % panel["word"],
                                             caption["text"]))
        # B-1: a large display number must not sit within the following small line's leading.
        for item in cfg_numbers:
            number = find_line(lines, item["text"], min_size=item.get("min_size", 32))
            if number is None:
                findings.append(make_finding("display-number-separation", engine, pno,
                                             "display number not found at >= %s pt: %s"
                                             % (item.get("min_size", 32), item["text"])))
                continue
            below = [line for line in lines if line["size"] < 0.5 * number["size"] and line["y"] < number["y"]]
            if below:
                nxt = max(below, key=lambda line: line["y"])
                gap = number["y"] - nxt["y"]
                if gap < 0.85 * number["size"]:
                    findings.append(make_finding("display-number-separation", engine, pno,
                                                 "number %.0f pt sits %.1f pt above a %.1f pt line (need >= %.1f pt)"
                                                 % (number["size"], gap, nxt["size"], 0.85 * number["size"]),
                                                 number["text"]))
        # B-2: verse lines that share a tight baseline grid with alternating indentation.
        if cfg_verse:
            verse = [line for line in lines if 16 <= line["size"] <= 30 and len(line["text"]) >= 12]
            verse.sort(key=lambda line: -line["y"])
            for first, second in zip(verse, verse[1:]):
                gap = first["y"] - second["y"]
                indent = abs(first["x0"] - second["x0"])
                if gap < 1.95 * first["size"] and indent >= 20:
                    findings.append(make_finding("verse-line-separation", engine, pno,
                                                 "verse lines %.1f pt apart at %.1f pt face with %.1f pt indent change"
                                                 % (gap, first["size"], indent), first["text"][:40]))
        # B-3: back-cover title and subtitle must not share a leading band.
        for item in cfg_back:
            title = find_line(lines, item["title"], min_size=item.get("min_size", 60))
            if title is None:
                findings.append(make_finding("back-cover-title-separation", engine, pno,
                                             "back-cover title not found: %s" % item["title"]))
                continue
            below = [line for line in lines if 8 <= line["size"] <= 30 and line["y"] < title["y"]]
            if below:
                nxt = max(below, key=lambda line: line["y"])
                gap = title["y"] - nxt["y"]
                if gap < 0.8 * title["size"]:
                    findings.append(make_finding("back-cover-title-separation", engine, pno,
                                                 "%.0f pt title sits %.1f pt above %.1f pt subtitle (need >= %.1f pt)"
                                                 % (title["size"], gap, nxt["size"], 0.8 * title["size"]),
                                                 title["text"][:40]))
        # B-4: declared heading floors and separation from body text.
        for item in cfg_headings:
            heading = find_line(lines, item["text"], min_size=0)
            if heading is None:
                findings.append(make_finding("heading-size-floor", engine, pno,
                                             "heading not found: %s" % item["text"]))
                continue
            if heading["size"] < item.get("min_size", 0) - 0.25:
                findings.append(make_finding("heading-size-floor", engine, pno,
                                             "%r is %.1f pt (floor %.1f pt)"
                                             % (item["text"], heading["size"], item.get("min_size", 0)),
                                             heading["text"]))
            if "body" in item:
                body = find_line(lines, item["body"], max_size=14)
                if body is not None and abs(heading["y"] - body["y"]) < 0.8 * max(heading["size"], body["size"]):
                    findings.append(make_finding("heading-size-floor", engine, pno,
                                                 "%r shares a leading band with its body line" % item["text"],
                                                 heading["text"]))
    return findings


def waive(findings, waivers):
    kept, skipped = [], []
    for finding in findings:
        hit = None
        for waiver in waivers:
            if waiver.get("rule") != finding["rule"]:
                continue
            if waiver.get("page") not in (None, finding["page"]):
                continue
            if waiver.get("engine") not in (None, finding["engine"]):
                continue
            if waiver.get("text") and waiver["text"] not in finding["text"]:
                continue
            hit = waiver
            break
        if hit is None:
            kept.append(finding)
        else:
            skipped.append({**finding, "waiver": hit.get("reason", "declared waiver")})
    return kept, skipped


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("pdf", nargs="?", default=None)
    ap.add_argument("--spec", default=os.environ.get("PDF_SPEC", "nav_spec"))
    ap.add_argument("--json", dest="json_path", default=None)
    ap.add_argument("--max-findings", type=int, default=40)
    args = ap.parse_args(argv)
    spec = load_spec(args.spec)
    pdf_path = args.pdf or getattr(spec, "OUTPUT_PDF", None)
    if not pdf_path or not os.path.isfile(pdf_path):
        ap.error("PDF not found: %r" % pdf_path)
    doc_cfg = getattr(spec, "REFLOW_DOC", {})
    waivers = getattr(spec, "REFLOW_WAIVERS", [])
    pdfjs_version, js_pages = pdfjs_pages([pdf_path])
    pdfjs_page = js_pages[os.path.abspath(pdf_path)]
    pdfium_l, pdfium_i = pdfium_lines(pdf_path)
    engines = {
        "pdfium": {"lines": pdfium_l, "images": pdfium_i},
        "pdfjs": {"lines": [pdfjs_lines(p) for p in pdfjs_page],
                  "images": [[{"count": p["image_ops"]}] * p["image_ops"] for p in pdfjs_page]},
    }
    page_count = len(pdfium_l)
    findings = []
    for pno in range(1, page_count + 1):
        findings.extend(check_page(pno, spec, doc_cfg, engines))
    # auto-detected rules are intentionally narrow: they only fire on the same declared shapes.
    unwaived, waived = waive(findings, waivers)
    print("reflow gate · %s · %d page(s) · PDFium + pdf.js %s" % (os.path.basename(pdf_path), page_count, pdfjs_version))
    for finding in unwaived[:args.max_findings]:
        print("FAIL %s [%s p%d] %s%s" % (finding["rule"], finding["engine"], finding["page"], finding["message"],
                                          (" — " + finding["text"]) if finding["text"] else ""))
    if len(unwaived) > args.max_findings:
        print("... %d more unwaived finding(s)" % (len(unwaived) - args.max_findings))
    for finding in waived:
        print("WAIVED %s [%s p%d] %s — %s" % (finding["rule"], finding["engine"], finding["page"],
                                               finding["message"], finding["waiver"]))
    if args.json_path:
        with open(args.json_path, "w", encoding="utf-8") as fh:
            json.dump({"pdf": pdf_path, "spec": args.spec, "pdfjs": pdfjs_version,
                       "findings": findings, "unwaived": unwaived, "waived": waived}, fh,
                      ensure_ascii=False, indent=1)
    if unwaived:
        print("REFLOW GATE FAILED — %d unwaived finding(s), %d waived" % (len(unwaived), len(waived)))
        return 1
    print("REFLOW GATE PASSED — 0 unwaived, %d waived" % len(waived))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
