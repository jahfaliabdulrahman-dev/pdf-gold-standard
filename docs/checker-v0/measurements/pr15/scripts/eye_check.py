#!/usr/bin/env python3
"""PR-15 stage A — 300 dpi crops of every built producer's fields, three viewers.

For each field the script renders the page with PDFium (`init_forms`!), MuPDF
and poppler, crops the widget rectangle with a 12 pt margin, and composes one
contact sheet per producer (rows = viewers, columns = fields). The sheet is the
human-review artifact; the verdict itself is written by a human in
`eye-verdicts.json`, never inferred from the probe.

The crop uses the field rectangle from `pr15_fields.probe`, so a field on page
2 of the LibreOffice file is cropped from page 2, not page 1.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile

import pypdfium2 as pdfium
from PIL import Image, ImageDraw

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..", ".."))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "scripts"))

import pr15_fields  # noqa: E402

VIEWERS = ("pdfium", "mupdf", "poppler")
SCALE = 300 / 72
PAD_PT = 12


def render_pdfium(path: str, outdir: str) -> dict[int, Image.Image]:
    doc = pdfium.PdfDocument(path)
    doc.init_forms()
    pages = {}
    for i, page in enumerate(doc, 1):
        pages[i] = page.render(scale=SCALE, may_draw_forms=True).to_pil()
        page.close()
    doc.close()
    return pages


def render_mupdf(path: str, outdir: str) -> dict[int, Image.Image]:
    prefix = os.path.join(outdir, "mupdf")
    subprocess.run(["mutool", "draw", "-r", "300", "-o", prefix + "-%d.png", path],
                   check=True, capture_output=True)
    pages = {}
    for name in os.listdir(outdir):
        if name.startswith("mupdf-") and name.endswith(".png"):
            try:
                pages[int(name.split("-")[1].split(".")[0])] = Image.open(os.path.join(outdir, name))
            except ValueError:
                pass
    return pages


def render_poppler(path: str, outdir: str) -> dict[int, Image.Image]:
    prefix = os.path.join(outdir, "poppler")
    subprocess.run(["pdftoppm", "-r", "300", "-png", path, prefix], check=True)
    pages = {}
    for name in os.listdir(outdir):
        if name.startswith("poppler-") and name.endswith(".png"):
            try:
                pages[int(name.split("-")[1].split(".")[0])] = Image.open(os.path.join(outdir, name))
            except ValueError:
                pass
    return pages


def crop(pages: dict[int, Image.Image], page_no: int, rect, img_height_pt: float):
    image = pages[page_no]
    x0, y0, x1, y1 = rect
    left = max(int(x0 * SCALE) - int(PAD_PT * SCALE), 0)
    right = min(int(x1 * SCALE) + int(PAD_PT * SCALE), image.width)
    top = max(int((img_height_pt - y1) * SCALE) - int(PAD_PT * SCALE), 0)
    bottom = min(int((img_height_pt - y0) * SCALE) + int(PAD_PT * SCALE), image.height)
    return image.crop((left, top, right, bottom))


def sheet(label: str, rows: dict[str, list[Image.Image]], out: str):
    cell_w, cell_h, gap = 1100, 90, 10
    fields = max(len(v) for v in rows.values())
    left = 140
    width = left + fields * (cell_w + gap) + gap
    height = 52 + len(VIEWERS) * (cell_h + gap) + gap
    canvas = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(canvas)
    draw.text((12, 16), label, fill="black")
    for r, viewer in enumerate(VIEWERS):
        y = 52 + r * (cell_h + gap)
        draw.text((12, y + cell_h // 2 - 5), viewer, fill="black")
        for c, image in enumerate(rows.get(viewer, [])):
            x = left + c * (cell_w + gap)
            if image is None:
                draw.rectangle([x, y, x + cell_w, y + cell_h], outline="red")
                continue
            scaled = image.resize((cell_w, cell_h), Image.LANCZOS)
            canvas.paste(scaled, (x, y))
            draw.rectangle([x, y, x + cell_w, y + cell_h], outline="#999999")
    canvas.save(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--fixtures", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "fixtures"))
    ap.add_argument("--built-dir", default="/tmp/pr15-lo",
                    help="directory the build wrote (never a hardcoded absolute path in the chain)")
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    os.makedirs(a.out_dir, exist_ok=True)
    crops_dir = os.path.join(a.out_dir, "crops")
    os.makedirs(crops_dir, exist_ok=True)
    files = {
        "A-chrome": os.path.join(a.fixtures, "A-chrome-filled.pdf"),
        "A-rebuilt": os.path.join(a.built_dir, "A-rebuilt.pdf"),
        "A-needtrue": os.path.join(a.built_dir, "A-needtrue.pdf"),
        "Latin": os.path.join(a.built_dir, "latin-rebuilt.pdf"),
        "Empty": os.path.join(a.fixtures, "form-empty.pdf"),
        "Preview": os.path.join(a.built_dir, "preview-rebuilt.pdf"),
        "pypdf-true": os.path.join(a.built_dir, "pypdf-true-rebuilt.pdf"),
        "pypdf-false": os.path.join(a.built_dir, "pypdf-false-rebuilt.pdf"),
        "LibreOffice": os.path.join(a.built_dir, "lo-rebuilt.pdf"),
        "C-ours-flat": os.path.join(a.fixtures, "C-ours-flat.pdf"),
    }
    if a.only:
        files = {k: v for k, v in files.items() if k in a.only.split(",")}
    missing = [f"{k}: {v}" for k, v in files.items() if not os.path.exists(v)]
    if missing:
        raise SystemExit("REFUSED — missing producer(s): " + "; ".join(missing))
    manifest = []
    for label, path in files.items():
        record = pr15_fields.probe(path, allow_text=False)
        fields = record.get("fields") or []
        if not fields:
            print(f"{label}: no text fields (control: no measurement)")
            page_image = None
            if label == "C-ours-flat":
                doc = pdfium.PdfDocument(path)
                page = doc[0]
                page_image = page.render(scale=150 / 72).to_pil()
                page_image = page_image.crop((0, 0, page_image.width,
                                             int(page_image.height * 0.42)))
                page_image.save(os.path.join(crops_dir, "C-ours-flat-page.png"))
                page.close()
                doc.close()
            manifest.append({"label": label, "sha256": record.get("sha256"),
                             "fields": [], "note": "no AcroForm text field",
                             "page": "crops/C-ours-flat-page.png" if page_image else None})
            continue
        with tempfile.TemporaryDirectory(prefix="pr15-eye-") as tmp:
            pdfium_pages = render_pdfium(path, tmp)
            mupdf_pages = render_mupdf(path, tmp)
            poppler_pages = render_poppler(path, tmp)
            page_heights = {}
            for no in set(f["page"] for f in fields):
                # every renderer's page image has the same physical size
                page_heights[no] = pdfium_pages[no].height / SCALE
            rows = {v: [] for v in VIEWERS}
            crops = []
            for f in fields:
                rect = f["rect"]
                for viewer, pages in (("pdfium", pdfium_pages), ("mupdf", mupdf_pages),
                                      ("poppler", poppler_pages)):
                    image = crop(pages, f["page"], rect, page_heights[f["page"]])
                    name = f"{label}-{f['field']}-{viewer}.png"
                    image.save(os.path.join(crops_dir, name))
                    rows[viewer].append(image)
                crops.append({"field": f["field"], "page": f["page"], "rect": rect})
            sheet_path = os.path.join(a.out_dir, f"{label}-sheet.png")
            sheet(label, rows, sheet_path)
            manifest.append({"label": label, "sha256": record.get("sha256"),
                             "need_appearances": record.get("need_appearances"),
                             "fields": crops, "sheet": os.path.basename(sheet_path)})
            print(f"{label}: {len(fields)} field(s) -> {sheet_path}")
    with open(os.path.join(a.out_dir, "fields.json"), "w", encoding="utf-8") as fh:
        json.dump({"schema": "pr15-eye/1", "files": manifest}, fh,
                  ensure_ascii=False, indent=1, sort_keys=True)
        fh.write("\n")
    print(f"\nwritten: {os.path.join(a.out_dir, 'fields.json')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
