#!/usr/bin/env python3
"""PR-15b — re-judge the ten stage-A fixtures with the owner's saved-AP eye.

The eye (owner's decision, 2026-12-03): the saved appearance rendered WITHOUT
regeneration by MuPDF and poppler; a field is broken when its Arabic is not
connected and in correct order in either. PDFium without `init_forms` draws no
widget at all (measured: zero pixels), so the sheet's third column is the live
PDFium form view and is INFORMATION, never the verdict.

Outputs, under `docs/checker-v0/measurements/pr15b/eye-v2/`:
  · `<label>-sheet.png`  — rows = fields, columns = MuPDF | poppler | PDFium-live
  · `<label>-f<k>-<renderer>.png` — the individual crop (for zooming)
  · `fields.json` — field rects, page numbers, checker per-field verdicts
"""
import json
import os
import subprocess
import sys

import pypdfium2 as pdfium
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
PR15B = os.path.dirname(HERE)
REPO = os.path.abspath(os.path.join(PR15B, "..", "..", "..", ".."))
OUT = os.path.join(PR15B, "eye-v2")
FIXDIR = os.path.join(REPO, "docs", "checker-v0", "measurements", "pr15", "fixtures")
SCALE = 300 / 72
PAD = 12
CELL_W = 700

FIXTURES = {
    "A-chrome": "A-chrome-filled.pdf",
    "A-rebuilt": "A-rebuilt.pdf",
    "A-needtrue": "A-needtrue.pdf",
    "Preview": "preview-filled.pdf",
    "pypdf-true": "pypdf-true.pdf",
    "pypdf-false": "pypdf-false.pdf",
    "LibreOffice": "lo-form.pdf",
    "C-ours-flat": "C-ours-flat.pdf",
    "Latin": "latin-filled.pdf",
    "Empty": "form-empty.pdf",
}

sys.path.insert(0, REPO)
from arabic_pdf_check import form_field_signals as fs  # noqa: E402
from arabic_pdf_check.form_fields import probe  # noqa: E402


def crop(img: Image.Image, rect, page_h: float) -> Image.Image:
    x0, y0, x1, y1 = rect
    box = (int((x0 - PAD) * SCALE), int((page_h - y1 - PAD) * SCALE),
           int((x1 + PAD) * SCALE), int((page_h - y0 + PAD) * SCALE))
    box = (max(0, box[0]), max(0, box[1]), min(img.width, box[2]), min(img.height, box[3]))
    return img.crop(box)


def pdfium_pages(path: str) -> dict[int, Image.Image]:
    doc = pdfium.PdfDocument(path)
    doc.init_forms()  # the LIVE form view: information column only
    pages = {}
    for i, page in enumerate(doc, 1):
        pages[i] = page.render(scale=SCALE, may_draw_forms=True).to_pil()
    doc.close()
    return pages


def renderer_pages(path: str, label: str) -> dict[str, dict[int, Image.Image]]:
    mupdf_prefix = os.path.join(OUT, f".{label}-mupdf")
    subprocess.run(["mutool", "draw", "-r", "300", "-o", mupdf_prefix + "-%d.png", path],
                   check=True, capture_output=True)
    pop_prefix = os.path.join(OUT, f".{label}-poppler")
    subprocess.run(["pdftoppm", "-r", "300", "-png", path, pop_prefix],
                   check=True, capture_output=True)
    out = {"mupdf": {}, "poppler": {}}
    for name in os.listdir(OUT):
        if name.startswith(f".{label}-mupdf-") and name.endswith(".png"):
            out["mupdf"][int(name.rsplit("-", 1)[1].split(".")[0])] = Image.open(os.path.join(OUT, name))
        elif name.startswith(f".{label}-poppler-") and name.endswith(".png"):
            out["poppler"][int(name.rsplit("-", 1)[1].split(".")[0])] = Image.open(os.path.join(OUT, name))
    return out


def sheet(label: str, fields: list, crops: dict, checker: list) -> str:
    rows = []
    for i, f in enumerate(fields):
        row = []
        for r in ("mupdf", "poppler", "pdfium"):
            im = crops.get((i, r))
            if im is None:
                im = Image.new("RGB", (CELL_W, 60), "white")
            w = CELL_W
            h = max(1, int(im.height * w / im.width))
            row.append(im.resize((w, h), Image.LANCZOS))
        rows.append(row)
    if not rows:
        return ""
    head = 26
    row_h = max(r.height for r in rows[0]) + 6
    canvas = Image.new("RGB", (CELL_W * 3 + 130, head + row_h * len(rows)), "white")
    d = ImageDraw.Draw(canvas)
    for j, name in enumerate(("MuPDF (saved AP)", "poppler (saved AP)", "PDFium live (info)")):
        d.text((130 + j * CELL_W + 6, 6), name, fill="black")
    for i, row in enumerate(rows):
        y = head + i * row_h
        f = fields[i]
        verdict = checker[i] if i < len(checker) else {}
        mark = "A" if f.get("has_arabic") else "-"
        d.text((4, y + 4), f"f{i + 1} p{f.get('page')} [{mark}]", fill="black")
        for j, im in enumerate(row):
            canvas.paste(im, (130 + j * CELL_W, y))
    path = os.path.join(OUT, f"{label}-sheet.png")
    canvas.save(path)
    return path


def main() -> int:
    os.makedirs(OUT, exist_ok=True)
    all_fields = {}
    for label, fname in FIXTURES.items():
        path = os.path.join(FIXDIR, fname)
        record = probe(path, allow_text=False)
        fields = record.get("fields") or []
        per = fs.evaluate(path)["per_field"]
        pages = renderer_pages(path, label)
        live = pdfium_pages(path)
        crops = {}
        heights = {}
        for i, f in enumerate(fields):
            pg = int(f.get("page") or 1)
            rect = f.get("rect")
            if not rect:
                continue
            for rname, imgs in (("mupdf", pages["mupdf"]), ("poppler", pages["poppler"])):
                im = imgs.get(pg)
                if im is None:
                    continue
                page_h = im.height / SCALE
                c = crop(im, rect, page_h)
                c.save(os.path.join(OUT, f"{label}-f{i + 1}-{rname}.png"))
                crops[(i, rname)] = c
            im = live.get(pg)
            if im is not None:
                page_h = im.height / SCALE
                c = crop(im, rect, page_h)
                c.save(os.path.join(OUT, f"{label}-f{i + 1}-pdfium.png"))
                crops[(i, "pdfium")] = c
        sp = sheet(label, fields, crops, per)
        all_fields[label] = {
            "file": fname,
            "checker": per,
            "fields": [
                {"i": i + 1, "page": f.get("page"), "rect": f.get("rect"),
                 "has_arabic": bool(f.get("has_arabic")),
                 "verdict": per[i] if i < len(per) else {}}
                for i, f in enumerate(fields)
            ],
            "sheet": os.path.basename(sp) if sp else "",
        }
        print(label, "fields:", len(fields), "sheet:", os.path.basename(sp) if sp else "-")
    with open(os.path.join(OUT, "fields.json"), "w", encoding="utf-8") as fh:
        json.dump(all_fields, fh, ensure_ascii=False, indent=2)
    print("written", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
