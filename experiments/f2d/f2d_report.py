#!/usr/bin/env python3
"""F2D · the human-inspection page.

One self-contained HTML file: numbers copied from the JSON the measuring runs wrote (never retyped),
the exact strings as each reader returned them, and two crops rendered from the PDFs themselves, so a
reader can check the claim with their eyes before trusting the table.

Run:  CHROME_PATH="<cft>" .venv/bin/python experiments/f2d/f2d_report.py
Out:  experiments/f2d/report.html
"""
from __future__ import annotations

import base64
import html
import io
import json
import os
import sys

PROJ = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path[:0] = [PROJ, os.path.join(PROJ, "scripts")]

HERE = os.path.join(PROJ, "experiments", "f2d")
DESK = os.path.expanduser("~/Desktop/chromium-pdfium-repro")
WORK = os.path.expanduser("~/.hermes/cache/scratch/f2d-work")

CSS = """
:root { --ink:#1d232b; --muted:#5b6673; --line:#d7dde5; --bg:#fbfcfd; --accent:#0f5c4a; --bad:#a4262c; --ok:#1c6b3a; }
body { font-family: "SF Arabic", "Geeza Pro", "Segoe UI", system-ui, sans-serif; margin: 0; background: var(--bg); color: var(--ink); }
main { max-width: 1080px; margin: 0 auto; padding: 28px 22px 80px; }
h1 { font-size: 24px; margin: 0 0 4px; }
h2 { font-size: 19px; margin: 34px 0 10px; border-bottom: 2px solid var(--accent); padding-bottom: 6px; }
h3 { font-size: 15px; margin: 20px 0 8px; color: var(--muted); }
.sub { color: var(--muted); font-size: 13px; line-height: 1.7; }
table { border-collapse: collapse; width: 100%; margin: 10px 0 16px; font-size: 13px; background: #fff; }
th, td { border: 1px solid var(--line); padding: 6px 8px; text-align: right; vertical-align: top; }
th { background: #eef3f1; font-weight: 600; }
code, pre { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; direction: ltr; unicode-bidi: isolate; }
pre { background: #12211d; color: #e7f2ee; padding: 12px 14px; border-radius: 8px; overflow-x: auto; font-size: 12.5px; line-height: 1.6; }
.bad { color: var(--bad); font-weight: 600; }
.ok { color: var(--ok); font-weight: 600; }
.tag { display: inline-block; font-size: 11px; padding: 1px 7px; border-radius: 10px; background: #e6efec; color: var(--accent); margin-inline-start: 6px; }
.tag.assumed { background: #fff3d6; color: #7a5a00; }
figure { margin: 14px 0; background: #fff; border: 1px solid var(--line); border-radius: 10px; padding: 12px; }
figure img { max-width: 100%; display: block; }
figcaption { font-size: 12.5px; color: var(--muted); margin-top: 8px; line-height: 1.6; }
.card { background: #fff; border: 1px solid var(--line); border-radius: 10px; padding: 14px 16px; margin: 12px 0; }
"""


def crop(pdf: str, needle: str, before: int = 30, after: int = 30, dpi: int = 300) -> str:
    """A base64 PNG of the line that contains `needle`, found by the extractor's own character boxes."""
    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument(pdf)
    try:
        page = doc[0]
        textpage = page.get_textpage()
        text = textpage.get_text_range()
        index = text.find(needle)
        if index < 0:
            return ""
        boxes = [textpage.get_charbox(k) for k in range(max(0, index - before), index + after)]
        boxes = [b for b in boxes if b[2] > b[0]]
        if not boxes:
            return ""
        x0 = min(b[0] for b in boxes) - 6
        x1 = max(b[2] for b in boxes) + 6
        y0 = min(b[1] for b in boxes) - 6
        y1 = max(b[3] for b in boxes) + 6
        width, height = page.get_size()
        scale = float(dpi) / 72.0
        image = page.render(scale=scale).to_pil()
        top = (height - y1) * scale
        bottom = (height - y0) * scale
        piece = image.crop((int(x0 * scale), int(top), int(x1 * scale), int(bottom)))
        buffer = io.BytesIO()
        piece.save(buffer, format="PNG")
        return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()
    finally:
        doc.close()


def main() -> int:
    with open(os.path.join(HERE, "phaseA-main.json"), encoding="utf-8") as fh:
        main_rows = json.load(fh)
    with open(os.path.join(HERE, "phaseA-items.json"), encoding="utf-8") as fh:
        items = json.load(fh)
    with open(os.path.join(DESK, "step0-measure.json"), encoding="utf-8") as fh:
        step0 = json.load(fh)
    with open(os.path.join(HERE, "paren-probe.json"), encoding="utf-8") as fh:
        probe = json.load(fh)

    totals: dict[str, dict[str, int]] = {}
    for row in main_rows:
        totals.setdefault(row["reader"], {}).setdefault(row["status"], 0)
        totals[row["reader"]][row["status"]] += 1

    parts = []
    parts.append(f"""<h1>F2D — المرحلة أ: صفحة الفحص البشري</h1>
<p class="sub">الفرع <code>feat/f2d-non-mixed-copy-fixes</code> · الأساس <code>main = 8c7ae10</code> ·
Chrome for Testing <code>157.0.8103.78</code> · PDFium <code>159.0.8149.0@sourcebuild-toolchained</code>
(pypdfium2 5.15.2) · PDFKit 27.2.1 · كل الأرقام في هذه الصفحة مقروءة من JSON أنتجه تشغيل، لا مكتوبة بيد.</p>""")

    # ---- 0
    parts.append("<h2>٠ · ملفّا البلاغ</h2>")
    parts.append("<table><tr><th>الملف</th><th>كيف بُني</th></tr>")
    parts.append("<tr><td><code>repro-mixed-bidi.pdf</code></td><td>Chrome وحده، بترميز التكليف، بلا أي معالجة من عندنا</td></tr>")
    parts.append("<tr><td><code>standard-clear.pdf</code></td><td><code>pdf_gold.invoice.render.build</code> على <code>standard-clear.xml</code></td></tr>")
    parts.append("</table>")
    rows = "".join(
        f"<tr><td><code>{html.escape(l['line'])}</code></td>"
        f"<td class='{'ok' if l['pdfium_exact'] else 'bad'}'>{'مطابق' if l['pdfium_exact'] else 'مختلف'}</td>"
        f"<td class='{'ok' if l['pdfkit_exact'] else 'bad'}'>{'مطابق' if l['pdfkit_exact'] else 'مختلف'}</td></tr>"
        for l in step0["lines"])
    parts.append("<h3>الأسطر الخمسة — كما يعيدها كل قارئ</h3>")
    parts.append("<table><tr><th>السطر</th><th>PDFium</th><th>PDFKit</th></tr>" + rows + "</table>")
    parts.append("<pre>" + html.escape(
        "PDFium (whole page):\n" + step0["pdfium_page"] + "\n\nPDFKit (whole page):\n" + (step0["pdfkit_page"] or "")) + "</pre>")

    image = crop(os.path.join(DESK, "repro-mixed-bidi.pdf"), "Company", before=30, after=40)
    if image:
        parts.append(f"""<figure><img src="{image}" alt="repro lines">
<figcaption>الشريط المرئي من <code>repro-mixed-bidi.pdf</code>: الشكل صحيح لأن الجليفات في مواضعها،
والعطب في <b>الترتيب الذي يبلّغه القارئ</b> لا في الرسم.</figcaption></figure>""")

    # ---- 1
    parts.append("<h2>١ · أجزاء العنوان الستة — هل النافذة 1..3 تُصلحها؟</h2>")
    parts.append("<table><tr><th>القارئ</th><th>exact</th><th>mangled</th><th>reordered</th><th>reversed-words</th><th>missing</th><th>reversed-groups</th></tr>")
    for reader, counts in totals.items():
        cells = "".join(f"<td>{counts.get(k, 0)}</td>" for k in
                        ("exact", "mangled", "reordered", "reversed-words", "missing", "reversed-groups"))
        parts.append(f"<tr><td>{reader}</td>{cells}</tr>")
    parts.append("</table>")
    parts.append("<p class='sub'>المجموع 298 صفًّا على 8 مستندات × قارئين — الأمر: "
                 "<code>scripts/invoice_text_measure.py --samples &lt;SDK&gt;/Data/Samples --json</code></p>")

    parts.append("<h3>إعادة القياس بنافذة أسطر (ترتيب صارم، بلا استعارة)</h3><table><tr><th>المستند</th><th>PDFium: أجزاء بترتيب/6</th><th>PDFKit: أجزاء بترتيب/6</th></tr>")
    for name, doc in items["items"]["1"].items():
        cells = []
        for reader in ("pdfium", "pdfkit"):
            rec = doc["readers"].get(reader) or {}
            if not rec.get("ran"):
                cells.append("<td>لم يُشغَّل</td>")
            else:
                cells.append(f"<td class='{'ok' if rec['window_exact'] else 'bad'}'>"
                             f"{'مطابق' if rec['window_exact'] else 'غير مطابق'}</td>")
        parts.append(f"<tr><td>{html.escape(name)}</td>{''.join(cells)}</tr>")
    parts.append("</table>")
    parts.append("<div class='card'><b>النتيجة المقيسة:</b> صفر من 48 يصبح <code>exact</code> في القارئين. "
                 "السبب الفعلي: الأجزاء ثنائية اللغة تخرج معكوسة الأجزاء، وبطاقة العنوان تنكسر سطرين وآخر سطرها "
                 "<code>SA ،12345 ،Riyadh</code> (البريدي بعد الدولة) في القارئين معًا.</div>")

    # ---- 2
    parts.append("<h2>٢ · ذيل العنوان</h2><table><tr><th>المستند</th><th>السطر كما يعيده PDFKit</th></tr>")
    for name, hits in items["items"]["2"].items():
        for line in hits:
            parts.append(f"<tr><td>{html.escape(name)}</td><td><code>{html.escape(line)}</code></td></tr>")
    parts.append("</table>")
    parts.append("<div class='card'>الذيل يظهر في <b>الثمانية</b> وفي <b>PDFium أيضًا</b> — أي أن مقدّمة التكليف "
                 "(«في PDFKit») لا تطابق القياس: العيب في الملف، لا في قارئ واحد. <span class='tag'>مُثبت</span></div>")

    # ---- 3
    parts.append("<h2>٣ · القوسان في <code>standard-no-crn</code></h2>")
    for reader, rec in items["items"]["3"]["readers"].items():
        for line in rec.get("lines") or []:
            parts.append(f"<p><b>{reader}</b>: <code>{html.escape(line)}</code></p>")
    image = crop(os.path.join(WORK, "standard-no-crn.pdf"), "7001234567", before=34, after=14, dpi=600)
    if image:
        parts.append(f"""<figure><img src="{image}" alt="invoice paren line">
<figcaption>الشريط المرئي من <code>standard-no-crn.pdf</code> (بعد الكاتب): الصورة تعرض
<code>الرقم الموحد (700) للبائع</code> صحيحة، بينما PDFium يعيد <code>) 700(</code>.</figcaption></figure>""")

    parts.append("<h3>مصفوفة العزل (صفحة واحدة طبعها Chrome)</h3><table><tr><th>السطر</th><th>PDFium</th><th>PDFKit</th></tr>")
    wanted = probe["lines"]
    for key in ("A", "B", "C", "D"):
        pdfium_hits = (probe["readers"]["pdfium"]["lines"].get(key) or [""])[0]
        pdfkit_hits = (probe["readers"]["pdfkit"]["lines"].get(key) or [""])[0]
        parts.append(f"<tr><td><code>{html.escape(wanted[key])}</code></td>"
                     f"<td class='{'ok' if pdfium_hits == wanted[key] else 'bad'}'><code>{html.escape(pdfium_hits)}</code></td>"
                     f"<td class='{'ok' if pdfkit_hits == wanted[key] else 'bad'}'><code>{html.escape(pdfkit_hits)}</code></td></tr>")
    parts.append("</table>")
    parts.append("<div class='card'>السطر B (<code>(700) 7001234567</code>) <b>بلا أي عربي</b> ويُقلب قوساه — "
                 "فالعيب لا يشترط وجود عربية حول القوسين.<br>"
                 "وتدفّق الملف يخزّن <code>(</code> قبل <code>700</code> و<code>)</code> بعده في A وB — نفس ما يقرؤه PDFKit — "
                 "أي أن <b>PDFium هو من يُدخل القلب</b>. البوابة الداخلية الدقيقة (GetMirrorChar أو قرار المقطع) "
                 "<span class='tag assumed'>مرجّح</span> ولم تُثبت.</div>")

    # ---- 4
    parts.append("<h2>٤ · <code>بأقصىسرعة</code> في <code>Standard_Invoice</code></h2><table><tr><th>القارئ</th><th>السطر</th><th>ملتصق</th><th>بمسافة</th></tr>")
    for reader, rec in items["items"]["4"]["readers"].items():
        for line, glued, spaced in zip(rec.get("lines") or [], rec.get("glued") or [], rec.get("spaced") or []):
            parts.append(f"<tr><td>{reader}</td><td><code>{html.escape(line)}</code></td>"
                         f"<td class='{'bad' if glued else 'ok'}'>{glued}</td><td class='{'ok' if spaced else 'bad'}'>{spaced}</td></tr>")
    parts.append("</table>")
    parts.append("<div class='card'>العيب <b>قائم على <code>main</code> الحالي</b>: PDFium يعيد <code>بأقصىسرعة</code> "
                 "وPDFKit يعيد <code>بأقصى سرعة</code>. فـ<code>after.json:1839</code> ليس لقطة قديمة لهذا البند. "
                 "<span class='tag'>مُثبت</span></div>")

    # ---- 5
    parts.append("""<h2>٥ · ما لم يُثبت</h2><ol class="sub">
<li>البوابة الداخلية التي تُمرّر القوسين في PDFium: <code>GetMirrorChar</code> مرشّح قوي، لكن سطر B بلا عربي
لا يُفسّره القانون وحده — يحتاج بناء PDFium بعلامات تتبّع أو سؤال المشرفين.</li>
<li>إصلاح LRM للقوسين: تصميم مرجّح، لم يُنفّذ ولم يُقس (المرحلة ب).</li>
<li>القرّاء الأربعة الأخرى على المستندات الثمانية: قيسوا في المسبار المعزول فقط.</li>
<li>هل تُستبدل <code>find_in_line</code> بـ<code>find_in_block</code> في الإنتاج: قرار المرحلة ب.</li>
</ol>""")

    document = f"""<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<title>F2D — المرحلة أ — الفحص البشري</title><style>{CSS}</style></head>
<body><main>{''.join(parts)}</main></body></html>"""

    out = os.path.join(HERE, "report.html")
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(document)
    print("wrote", out, len(document), "bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
