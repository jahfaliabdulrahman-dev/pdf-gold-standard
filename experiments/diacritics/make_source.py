#!/usr/bin/env python3
"""Write the diacritics fixtures from ayat.json.

Three fixtures, each a different step toward the condition the skill's rule forbids (fully vocalised BODY
text). They are kept apart on purpose: one document would confound the font, the layout and the marks.

  source.html        GeezaPro (the measured system face for tashkeel), flowing A4, right-aligned — full body prose
  source-plex.html   the same prose in IBM Plex Sans Arabic (house face, base64-embedded), right-aligned
  source-guide.html  a faithful slice of the FAILING guide page: fixed 210x296.8mm page, Amiri display + IBM
                     Plex body, right-aligned, the vocalised paragraphs exactly as they shipped in
                     `pdf-gold-standard-guide-v3` at commit ac46134 (before 0334041 stripped the marks to
                     «fix PDFKit selection»). Provenance: `git show ac46134:guide-v2.html` — ac46134 is an
                     ancestor of `main` in THIS repository, so the slice is reproducible from the same clone.

The mark ORDER is never hand-typed: Quran text comes from ayat.json (api.alquran.cloud, quran-uthmani) and
the guide paragraphs are read from the git history of the v3 worktree, not retyped.

Usage: python3 experiments/diacritics/make_source.py [--guide-repo PATH]
"""
import argparse
import html
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)
from render_markup import _embed_css  # noqa: E402

SRC = os.path.join(HERE, "ayat.json")
FONT_DIR = os.path.join(ROOT, "fonts")
GUIDE_COMMIT = "ac46134"
GUIDE_REPO = ROOT          # the commit is an ancestor of main (merged via PR #66) — no second checkout needed


def fonts_css() -> str:
    return _embed_css(open(os.path.join(FONT_DIR, "fonts.css"), encoding="utf-8").read(), FONT_DIR)


def wrap(css: str, body: list[str], title: str) -> str:
    return ('<!DOCTYPE html>\n<html lang="ar" dir="rtl">\n<head>\n<meta charset="UTF-8">\n'
            f"<title>{html.escape(title)}</title>\n<style>{css}</style>\n</head>\n<body>\n"
            + "\n".join(body) + "\n</body>\n</html>\n")


def body_paras(data: dict) -> list[str]:
    out = []
    for surah in data["surahs"]:
        out.append(f'<h2>{html.escape(surah["name"])}</h2>')
        out += [f'<p>{html.escape(a["text"])}</p>' for a in surah["ayahs"]]
    return out


def write(name: str, doc: str) -> None:
    path = os.path.join(HERE, name)
    open(path, "w", encoding="utf-8").write(doc)
    print("wrote", path, len(doc), "chars")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--guide-repo", default=GUIDE_REPO)
    args = ap.parse_args()
    data = json.load(open(SRC, encoding="utf-8"))
    paras = body_paras(data)
    head = ["<h1>مستند اختبار — متن عربي مشكول متعدد الأسطر</h1>",
            '<p class="note">مُولَّد آليًا من <code>ayat.json</code> (quran-uthmani) — لا نصّ مشكول مكتوب يدويًا.</p>']

    system = """
  @page { size: A4; margin: 18mm 16mm 20mm 16mm; }
  html, body { direction: rtl; }
  /* Same CSS as the Plex block below except font-family: the negative control must differ by one variable. */
  body { font-family: "GeezaPro", "Helvetica Neue", sans-serif; font-size: 11pt; line-height: 2.0;
         color: #14141c; text-align: right; margin: 0; }
  h1 { font-size: 17pt; line-height: 1.7; margin: 0 0 14pt; }
  h2 { font-size: 13pt; line-height: 1.7; margin: 16pt 0 8pt; }
  p { margin: 0 0 7pt; }
  .note { color: #5a5a66; font-size: 9pt; line-height: 1.6; margin-bottom: 18pt; }
"""
    write("source.html", wrap(system, head + paras, "diacritics fixture — GeezaPro body"))

    plex = """
  @page { size: A4; margin: 18mm 16mm 20mm 16mm; }
  html, body { direction: rtl; }
  body { font-family: "IBM Plex Sans Arabic", sans-serif; font-size: 11pt; line-height: 2.0;
         color: #14141c; text-align: right; margin: 0; }
  h1 { font-size: 17pt; line-height: 1.7; margin: 0 0 14pt; }
  h2 { font-size: 13pt; line-height: 1.7; margin: 16pt 0 8pt; }
  p { margin: 0 0 7pt; }
  .note { color: #5a5a66; font-size: 9pt; line-height: 1.6; margin-bottom: 18pt; }
"""
    write("source-plex.html", wrap(fonts_css() + plex, head + paras, "diacritics fixture — Plex body"))

    # The guide slice: paragraphs exactly as shipped at ac46134 (vocalised) — read from git, never retyped.
    try:
        g = subprocess.run(["git", "-C", args.guide_repo, "show", f"{GUIDE_COMMIT}:guide-v2.html"],
                           capture_output=True, check=True).stdout.decode("utf-8")
    except (subprocess.CalledProcessError, FileNotFoundError) as exc:
        print(f"guide slice FAILED: {exc} — `ac46134` must be present (it is an ancestor of main); "
              "a slice silently skipped would leave this fixture unreproducible", file=sys.stderr)
        return 1
    import re
    wanted = [
        r'<p class="lead">هوية مستلهمة.*?</p>',
        r'<p class="lead">في أعلى كل صفحة متنٍ.*?</p>',
        r'<p class="rh-intro">خريطة الإيقاع.*?</p>',
        r'<div class="tx">تصحيح خرائط المسافات.*?</div>',
        r'<div class="tx">تعمل حزمة العميل الأساسية.*?</div>',
    ]
    rows = []
    for pat in wanted:
        m = re.search(pat, g, re.S)
        if not m:
            print(f"guide slice: pattern not found: {pat[:40]}…", file=sys.stderr)
            return 1
        rows.append(m.group(0))
    # the type-scale rows (21pt / 14.5pt Amiri bold, vocalised) — the first spans the polish commit undiacritised
    scale = []
    for size, col in (("21pt", "#0F352B"), ("14.5pt", "#B8893A")):
        m = re.search(r'<span style="font-family:var\(--f-display\);font-size:%s;[^"]*">(.*?)</span>' % size, g)
        if not m:
            print(f"guide slice: type-scale span {size} not found", file=sys.stderr)
            return 1
        scale.append((size, col, m.group(1)))

    guide = """
  @page { size: A4; margin: 0; }
  html, body { margin: 0; padding: 0; direction: rtl; }
  *, *::before, *::after { box-sizing: border-box; }
  body { font-family: "IBM Plex Sans Arabic", sans-serif; color: #161E1B; text-align: right; }
  .page { width: 210mm; height: 296.8mm; position: relative; overflow: hidden;
          background: #FAF6EE; padding: 22mm 18mm; }
  h1 { font-size: 16pt; color: #0F352B; margin: 0 0 6mm; }
  .lead { font-size: 10.6pt; line-height: 1.85; margin: 0 0 4mm; }
  .rh-intro { font-size: 10pt; line-height: 1.8; margin: 4mm 0; }
  .tx { font-size: 10pt; line-height: 1.8; background: #FFFDF8; border: 0.3mm solid #E2D6BE;
        border-radius: 2.4mm; padding: 4mm 5mm; margin: 0 0 4mm; }
  .ts-table { background: #FFFDF8; border: 0.35mm solid #E2D6BE; border-radius: 3mm;
              padding: 1.5mm 4.5mm; margin: 6mm 0 0; }
  .ts-row { display: flex; align-items: baseline; justify-content: space-between;
            border-bottom: 0.28mm solid #E2D6BE; padding: 2.6mm 0; }
  .ts-row:last-child { border-bottom: 0; }
  .ts-row .spec { font-size: 8.3pt; color: #54625C; white-space: nowrap; }
"""
    page = ['<div class="page">', "<h1>الهوية البصرية وهندسة الخط العربي</h1>"] + rows
    page.append('<div class="ts-table">')
    for size, col, txt in scale:
        page.append(f'<div class="ts-row"><span style="font-family:\'Amiri\',serif;font-size:{size};'
                    f'font-weight:700;color:{col};">{txt}</span>'
                    f'<span class="spec">خط أميري عريض · {html.escape(size)}</span></div>')
    # the two unvocalised rows of the same table, as Undiacritised controls
    page.append('<div class="ts-row"><span style="font-size:11.2pt;">متن مؤسسي صاف يسهل تتبعه في الفقرات '
                'والجداول والأرقام</span><span class="spec">آي بي إم بلكس عادي · ١١٫٢ نقطة</span></div>')
    page.append("</div></div>")
    write("source-guide.html", wrap(fonts_css() + guide, page,
                                    "diacritics fixture — guide page slice (ac46134)"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
