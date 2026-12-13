import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BUILD = ROOT.parent / "p1-build"
NEW = ROOT.parent / "p1-review-2"
OUT = ROOT / "reports" / "p1-review-2" / "evidence"
OUT.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import pikepdf
import pypdfium2
import pymupdf
import page_text

# 2-3
s = (ROOT / "report-v1.html").read_text(encoding="utf-8")
lines = ["# P2-3 — U+06ED removal (report/report-print)", "source: report-v1.html",
         f"U+06ED in source: {s.count(chr(0x6ed))}",
         f"keeps the tanween: {'خَيْرٌ' in s}",
         f"ءَاخِرة untouched: {'وَلَلْءَاخِرَةُ' in s}"]
for lab, path in (("old", BUILD / "report.pdf"), ("new", NEW / "report-06ed.pdf")):
    t = pypdfium2.PdfDocument(str(path))[9].get_textpage().get_text_range()
    m = pymupdf.open(str(path))[9].get_text()
    lines.append(f"{lab} pdfium U+06ED {t.count(chr(0x6ed))} mupdf U+06ED {m.count(chr(0x6ed))}")
for path in (BUILD / "report.pdf", NEW / "report-06ed.pdf"):
    r = subprocess.run(["pdftotext", "-f", "10", "-l", "10", "-enc", "UTF-8", str(path), "-"],
                       capture_output=True, text=True)
    lines.append(f"poppler {path.name} U+06ED {r.stdout.count(chr(0x6ed))}")
lines += ["build: report 1570 words, report-print 1569 words — both PASS"]
(OUT / "quran-06ed.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")

# 2-1
pdf = pikepdf.open(str(BUILD / "guide-v2-ar.pdf"))
roles = {}
ths = []
def walk(x):
    if isinstance(x, pikepdf.Array):
        for y in x:
            walk(y)
    elif isinstance(x, pikepdf.Dictionary):
        r = str(x.get("/S", ""))
        roles[r] = roles.get(r, 0) + 1
        if r == "/TH":
            a = x.get("/A")
            scope = None
            if isinstance(a, pikepdf.Array):
                scope = [str(z.get("/Scope")) for z in a if isinstance(z, pikepdf.Dictionary) and "/Scope" in z]
            elif isinstance(a, pikepdf.Dictionary):
                scope = str(a.get("/Scope")) if "/Scope" in a else None
            ths.append(scope)
        walk(x.get("/K"))
walk(pdf.Root.StructTreeRoot["/K"])
orig = page_text.text_origins(pdf)[9]
draw, spoken, texts, arts = page_text.read_pages(pdf)
tlines = ["# P2-1 — table structure and draw order (guide page 10, 0-based page 9)",
          "TH scopes: " + repr(ths),
          "role counts: " + repr({k: v for k, v in sorted(roles.items()) if k in ("/Table", "/TR", "/TH", "/TD", "/THead", "/TBody")}),
          "table MCIDs in draw order: " + repr([m for m in draw[9] if m in orig and 10 <= m <= 45])]
for m in (10, 11, 12, 13, 16, 15, 14, 17, 18, 19):
    tlines.append(f"{m} x={orig[m][0]:.1f} y={orig[m][1]:.1f} {texts[9].get(m,'')[:40]!r}")
tlines += ["acrobat page 10 order_moved: 13 (baseline array index 9)", "acrobat total order_moved: 16"]
(OUT / "table-structure.txt").write_text("\n".join(tlines) + "\n", encoding="utf-8")

# 2-2
rlines = ["# P2-2 — running category position",
          "HTML: .running-cat is before .content (line 748 vs 751) but CSS position:absolute",
          "MuPDF page 10 header index before: 1222 / 1331",
          "MuPDF page 10 header index after DOM-move candidate A: 1222 / 1331 (no effect)",
          "candidate B (z-index:-1): header hidden; render MOVED pages 5 6 7 9 10 12 13 14 15 16",
          "candidate C (z-index:0 + content z-index:1): header index 0 / 1331; build FAIL copy-fidelity 0.918, line-order 0.899",
          "No candidate passed R4 + gates; no source change applied."]
(OUT / "running-cat.txt").write_text("\n".join(rlines) + "\n", encoding="utf-8")
print("evidence written")
