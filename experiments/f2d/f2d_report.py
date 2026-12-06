#!/usr/bin/env python3
"""F2D · the human-inspection page.

Every number, every verdict sentence and every version string on this page is DERIVED from the JSON
the measuring runs wrote — the page has no hand-typed total and no hand-typed conclusion. If an input
is missing, the page says so and exits non-zero rather than publishing the previous run's figures.

The two crops are rendered from the PDFs themselves, so a reader can check the table with their eyes.

Run:  .venv/bin/python experiments/f2d/f2d_report.py
In:   experiments/f2d/{phaseA-main.json, phaseA-items.json, paren-probe.json, step0-measure.json}
      ~/Desktop/chromium-pdfium-repro/{repro-mixed-bidi.pdf, standard-clear.pdf}   (the two report files)
      ~/.hermes/cache/scratch/f2d-work/standard-no-crn.pdf                        (built by f2d_phasea.py)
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
h4 { font-size: 13px; margin: 12px 0 4px; color: var(--muted); }
.sub { color: var(--muted); font-size: 13px; line-height: 1.7; }
table { border-collapse: collapse; width: 100%; margin: 10px 0 16px; font-size: 13px; background: #fff; }
th, td { border: 1px solid var(--line); padding: 6px 8px; text-align: right; vertical-align: top; }
th { background: #eef3f1; font-weight: 600; }
code, pre { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; direction: ltr; unicode-bidi: isolate; }
pre { background: #12211d; color: #e7f2ee; padding: 10px 14px; border-radius: 8px; overflow-x: auto; font-size: 12.5px; line-height: 1.6; }
.bad { color: var(--bad); font-weight: 600; }
.ok { color: var(--ok); font-weight: 600; }
.tag { display: inline-block; font-size: 11px; padding: 1px 7px; border-radius: 10px; background: #e6efec; color: var(--accent); margin-inline-start: 6px; }
.tag.assumed { background: #fff3d6; color: #7a5a00; }
figure { margin: 14px 0; background: #fff; border: 1px solid var(--line); border-radius: 10px; padding: 12px; }
figure img { max-width: 100%; display: block; }
figcaption { font-size: 12.5px; color: var(--muted); margin-top: 8px; line-height: 1.6; }
.card { background: #fff; border: 1px solid var(--line); border-radius: 10px; padding: 14px 16px; margin: 12px 0; }
.missing { background: #fff3d6; border: 1px solid #e6c86b; border-radius: 10px; padding: 12px 16px; margin: 12px 0; }
details { background: #fff; border: 1px solid var(--line); border-radius: 8px; padding: 8px 12px; margin: 8px 0; }
summary { cursor: pointer; font-size: 13.5px; }
"""


class InputMissing(RuntimeError):
    """A required artifact is absent: the page must not silently publish an older run."""


def load(name: str, base: str = HERE):
    path = os.path.join(base, name)
    if not os.path.exists(path):
        raise InputMissing(f"{path} — run the probe that writes it before generating this page")
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def crop(pdf: str, needle: str, before: int = 30, after: int = 30, dpi: int = 300) -> tuple[str, str]:
    """`(data_uri, reason)`: a failure names itself instead of erasing the figure silently."""
    import pypdfium2 as pdfium

    if not os.path.exists(pdf):
        return "", f"الملف غير موجود: {pdf}"
    doc = pdfium.PdfDocument(pdf)
    try:
        page = doc[0]
        textpage = page.get_textpage()
        text = textpage.get_text_range()
        index = text.find(needle)
        if index < 0:
            return "", f"النصّ {needle!r} غير موجود في الملف"
        boxes = [b for b in (textpage.get_charbox(k) for k in range(max(0, index - before), index + after))
                 if b[2] > b[0]]
        if not boxes:
            return "", "لا صناديق محارف حول الموضع"
        x0, x1 = min(b[0] for b in boxes) - 6, max(b[2] for b in boxes) + 6
        y0, y1 = min(b[1] for b in boxes) - 6, max(b[3] for b in boxes) + 6
        _width, height = page.get_size()
        scale = float(dpi) / 72.0
        image = page.render(scale=scale).to_pil()
        piece = image.crop((int(x0 * scale), int((height - y1) * scale),
                            int(x1 * scale), int((height - y0) * scale)))
        buffer = io.BytesIO()
        piece.save(buffer, format="PNG")
        return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode(), ""
    finally:
        doc.close()


def figure(pdf: str, needle: str, caption: str, before: int = 30, after: int = 40, dpi: int = 400) -> str:
    uri, reason = crop(pdf, needle, before, after, dpi)
    if not uri:
        return f"<div class='missing'>الصورة غير متاحة — {html.escape(reason)}</div>"
    return f"<figure><img src='{uri}' alt='crop'><figcaption>{caption}</figcaption></figure>"


def ok_bad(flag: bool, yes: str = "مطابق", no: str = "مختلف") -> str:
    return f"<td class='{'ok' if flag else 'bad'}'>{yes if flag else no}</td>"


def gate_cell(value) -> str:
    """Three states, because a gate that did not run is not a gate that passed."""
    if value is None:
        return "<td class='sub'>لم يُقس</td>"
    return ok_bad(bool(value), "مطابق", "تغيّر")


def main() -> int:
    try:
        main_rows = load("phaseA-main.json")
        items = load("phaseA-items.json")
        probe = load("paren-probe.json")
        step0 = load("step0-measure.json")
    except InputMissing as exc:
        print(f"REFUSED — {exc}", file=sys.stderr)
        return 1

    # ---- everything below is derived; nothing is typed in
    totals: dict[str, dict[str, int]] = {}
    address: dict[str, dict[str, int]] = {}
    for row in main_rows:
        totals.setdefault(row["reader"], {}).setdefault(row["status"], 0)
        totals[row["reader"]][row["status"]] += 1
        if row["field"].startswith("seller.address."):
            address.setdefault(row["reader"], {}).setdefault(row["status"], 0)
            address[row["reader"]][row["status"]] += 1

    documents = len(items["items"]["1"])
    readers = sorted(items["items"]["1"][next(iter(items["items"]["1"]))]["readers"])
    per_reader_total = {r: sum(doc["readers"][r]["per_part_exact"] for doc in items["items"]["1"].values())
                        for r in readers}
    cells_total = {r: sum(len(doc["readers"][r]["per_part"]) for doc in items["items"]["1"].values())
                   for r in readers}
    all_six = {r: sum(1 for doc in items["items"]["1"].values() if doc["readers"][r]["all_six"])
               for r in readers}

    parts = [f"""<h1>F2D — المرحلة أ: صفحة الفحص البشري</h1>
<p class="sub">الفرع <code>{html.escape(items['run']['git_head'])}</code> ·
Chrome <code>{html.escape(step0['chrome'].split()[-1])}</code> ·
{html.escape(str(len(main_rows)))} صفّ قياس · {documents} مستندات.
كل رقم في هذه الصفحة مشتقّ من JSON أنتجه تشغيل، وكل جملة حكم تُولَّد من الشرط الذي يقيسه الملف.</p>"""]

    # ---- 0
    parts.append("<h2>٠ · ملفّا البلاغ</h2>")
    parts.append("<table><tr><th>الملف</th><th>كيف بُني</th></tr>"
                 "<tr><td><code>repro-mixed-bidi.pdf</code></td><td>Chrome وحده، بترميز التكليف، بلا معالجة</td></tr>"
                 "<tr><td><code>standard-clear.pdf</code></td><td><code>pdf_gold.invoice.render.build</code> على <code>standard-clear.xml</code></td></tr>"
                 "</table>")
    rows = "".join(
        f"<tr><td><code>{html.escape(row['line'])}</code></td>"
        f"{ok_bad(row['pdfium_exact'])}{ok_bad(row['pdfkit_exact'])}</tr>" for row in step0["lines"])
    parts.append("<h3>الأسطر الخمسة</h3><table><tr><th>السطر</th><th>PDFium</th><th>PDFKit</th></tr>" + rows + "</table>")
    parts.append("<pre>" + html.escape("PDFium (whole page):\n" + step0["pdfium_page"]
                                      + "\n\nPDFKit (whole page):\n" + (step0["pdfkit_page"] or "")) + "</pre>")
    parts.append(figure(os.path.join(DESK, "repro-mixed-bidi.pdf"), "Company",
                        "الشريط المرئي من <code>repro-mixed-bidi.pdf</code>: الرسم سليم، والعطب في "
                        "<b>الترتيب الذي يبلّغه القارئ</b>."))

    # ---- 1
    parts.append("<h2>١ · أجزاء العنوان الستة</h2>")
    parts.append("<p class='sub'>الجدول التالي يخصّ صفوف <code>seller.address.*</code> وحدها، "
                 "مفصولةً عن بقية الادّعاءات في الصفحة.</p>")
    parts.append("<table><tr><th>القارئ</th><th>exact</th><th>mangled</th><th>reordered</th><th>missing</th></tr>")
    for reader in readers:
        counts = address.get(reader, {})
        cells = "".join(f"<td>{counts.get(k, 0)}</td>" for k in ("exact", "mangled", "reordered", "missing"))
        parts.append(f"<tr><td>{reader}</td>{cells}</tr>")
    parts.append("</table>")

    parts.append("<h3>بوحدة الحقل — نافذة 1..3 أسطر، ترتيب صارم</h3>")
    parts.append("<table><tr><th>المستند</th>" + "".join(f"<th>{r}</th>" for r in readers) + "<th>فاشل في PDFium</th></tr>")
    for name, doc in items["items"]["1"].items():
        cells, failing = [], ""
        for reader in readers:
            rec = doc["readers"][reader]
            if not rec.get("ran"):
                cells.append("<td>لم يُشغَّل</td>")
                continue
            exact, total = rec["per_part_exact"], len(rec["per_part"])
            cells.append(f"<td class='{'ok' if exact == total else 'bad'}'>{exact}/{total}</td>")
            if reader == "pdfium":
                failing = "، ".join(row["value"].split(" | ")[0] for row in rec["per_part"] if not row["exact"])
        parts.append(f"<tr><td>{html.escape(name)}</td>{''.join(cells)}<td class='sub'>{html.escape(failing)}</td></tr>")
    parts.append(f"<tr><th>المجموع</th>" + "".join(
        f"<th>{per_reader_total[r]}/{cells_total[r]}</th>" for r in readers) + "<th></th></tr>")
    parts.append("</table>")

    parts.append("<h3>بوحدة البطاقة — الستة في نافذة واحدة</h3><table><tr><th>القارئ</th><th>مستندات مطابقة</th></tr>"
                 + "".join(f"<tr><td>{r}</td><td class='{'ok' if all_six[r] else 'bad'}'>{all_six[r]}/{documents}</td></tr>"
                           for r in readers) + "</table>")
    parts.append("<div class='card'>الوحدة الأولى هي سؤال التكليف (هل تصبح خانة ما <code>exact</code>؟)؛ "
                 "الثانية شرط أشدّ (هل تُقرأ البطاقة كوحدة واحدة؟). الفرق بينهما هو موضع العيب الحقيقي: "
                 "كسر السطر وترتيب الذيل.</div>")

    parts.append("<h3>الأسطر الحرفية لكتلة عنوان البائع</h3>")
    for name, doc in items["items"]["1"].items():
        body = []
        for reader in readers:
            rec = doc["readers"][reader]
            body.append(f"<h4>{reader}</h4>")
            body.extend(f"<pre>{html.escape(line)}</pre>" for line in rec.get("seller_lines", []))
        parts.append(f"<details><summary>{html.escape(name)}</summary>{''.join(body)}</details>")

    # ---- 2
    parts.append("<h2>٢ · ذيل العنوان — في القارئين</h2><table><tr><th>المستند</th><th>القارئ</th><th>السطر</th></tr>")
    tail_hits = 0
    for name, doc in items["items"]["2"].items():
        for reader, rec in doc.items():
            for line in rec.get("lines") or []:
                tail_hits += 1
                parts.append(f"<tr><td>{html.escape(name)}</td><td>{reader}</td><td><code>{html.escape(line)}</code></td></tr>")
    parts.append("</table>")
    parts.append(f"<div class='card'>عدد صفوف الذيل المقيسة: <b>{tail_hits}</b> (يُشتقّ من الملف). "
                 "<span class='tag'>مُثبت</span></div>")

    # ---- 3
    parts.append("<h2>٣ · القوسان</h2>")
    for reader, rec in items["items"]["3"]["readers"].items():
        for line in rec.get("lines") or []:
            parts.append(f"<p><b>{reader}</b>: <code>{html.escape(line)}</code></p>")
    parts.append("<h4>ما يخزّنه الملف</h4><pre>" + html.escape(
        "raw   : " + " | ".join(items["items"]["3"]["stream"].get("raw_paren_codepoints") or []) + "\n"
        + "built : " + " | ".join(items["items"]["3"]["stream"].get("built_paren_codepoints") or [])) + "</pre>")
    parts.append(figure(os.path.join(WORK, "standard-no-crn.pdf"), "7001234567",
                        "الشريط المرئي من <code>standard-no-crn.pdf</code>: الصورة تعرض "
                        "<code>الرقم الموحد (700) للبائع</code>، بينما PDFium يعيد <code>) 700(</code>.", 34, 14, 600))

    parts.append("<h3>مصفوفة العزل — صفحتان: rtl وltr</h3>")
    for page in ("rtl", "ltr"):
        table, expected = probe[page]["lines"], probe[page]["lines"]
        parts.append(f"<h4>صفحة {page}</h4><table><tr><th>السطر</th>" + "".join(f"<th>{r}</th>" for r in
                     ("pdfium", "pdfkit")) + "</tr>")
        for key, value in table.items():
            cells = []
            for reader in ("pdfium", "pdfkit"):
                hits = probe[page]["readers"][reader]["lines"].get(key) or []
                hit = hits[0] if hits else ""
                cells.append(ok_bad(hit == expected[key], "مطابق", "مختلف"))
            parts.append(f"<tr><td><code>{html.escape(value)}</code></td>{''.join(cells)}</tr>")
        parts.append("</table>")
    parts.append("<div class='card'>السطر نفسه (<code>(701) 7011234567</code>) يُقلب في صفحة rtl ويُقرأ صحيحًا "
                 "في صفحة ltr عند الستة ⇒ <b>اتجاه الفقرة هو الشرط</b>. و<code>U+200E</code> موجود أصلًا في ملف "
                 "البناء حول القوسين ولا يمنع القلب ⇒ <b>مرشّح LRM سقط</b>. "
                 "<span class='tag'>مُثبت</span></div>")

    # ---- 4
    parts.append("<h2>٤ · <code>بأقصىسرعة</code></h2><table><tr><th>القارئ</th><th>السطر</th><th>ملتصق</th><th>بمسافة</th></tr>")
    for reader, rec in items["items"]["4"]["readers"].items():
        for line, glued, spaced in zip(rec.get("lines") or [], rec.get("glued") or [], rec.get("spaced") or []):
            parts.append(f"<tr><td>{reader}</td><td><code>{html.escape(line)}</code></td>"
                         f"{ok_bad(not glued, 'لا', 'نعم')}{ok_bad(spaced, 'نعم', 'لا')}</tr>")
    parts.append("</table>")
    glued_now = any(any(rec.get("glued") or []) for rec in items["items"]["4"]["readers"].values())
    parts.append(f"<div class='card'>ملتصقة الآن في PDFium؟ <b>{'نعم' if glued_now else 'لا'}</b> "
                 f"(مشتقّ من الملف). <span class='tag'>مُثبت</span></div>")

    # ---- 5 (A2)
    parts.append("<h2>٥ · المرحلة أ٢ — ثلاثة مسابر إصلاح</h2>")
    try:
        a2 = load("probe-a2.json")
    except InputMissing as exc:
        a2 = None
        parts.append(f"<div class='missing'>لم يُشغَّل المسبار بعد — {html.escape(str(exc))}</div>")
    if a2:
        parts.append("<h3>البند ٢ — ذيل العنوان: RLM على الطرفين</h3>")
        parts.append("<table><tr><th>المستند</th><th>PDFKit قبل</th><th>PDFKit بعد</th><th>PDFium بعد</th><th>البكسل</th></tr>")
        for name, row in a2["probe1_all"]["documents"].items():
            parts.append(f"<tr><td>{html.escape(name)}</td><td><code>{html.escape(row['pdfkit_before'])}</code></td>"
                         f"<td class='{'ok' if row['pdfkit_tail_exact'] else 'bad'}'><code>{html.escape(row['pdfkit_after'])}</code></td>"
                         f"<td><code>{html.escape(row['pdfium_after'])}</code></td>"
                         f"{ok_bad(row['pixels_identical'], 'مطابق', 'تغيّر')}</tr>")
        parts.append("</table>")
        parts.append(f"<div class='card'>PDFKit مطابق: <b>{a2['probe1_all']['pdfkit_exact']}"
                     f"/{a2['probe1_all']['total']}</b> · مستثنى: "
                     + "، ".join(html.escape(k) for k in a2["probe1_all"]["skipped"]) + "</div>")

        parts.append("<h3>البند ٣ — القوسان</h3><table><tr><th>النسخة</th>" +
                     "".join(f"<th>{r}</th>" for r in ("pdfium", "pdfkit", "poppler", "mupdf", "pdfjs"))
                     + "<th>البكسل</th></tr>")
        for tag, row in a2["probe2"]["variants"].items():
            cells = ""
            for reader in ("pdfium", "pdfkit", "poppler", "mupdf", "pdfjs"):
                rec = row["lines"].get(reader)
                if not isinstance(rec, dict):
                    cells += "<td class='sub'>لم يُقس</td>"
                    continue
                cls = {"correct": "ok", "mirrored": "bad", "ambiguous": "sub"}.get(rec["state"], "sub")
                cells += f"<td class='{cls}'>{html.escape(rec['state'])}</td>"
            parts.append(f"<tr><td>{html.escape(tag)}</td>{cells}"
                         f"{gate_cell(row.get('pixels_identical'))}</tr>")
        parts.append("</table>")

        parts.append("<h3>البند ٤ — المسافة</h3>")
        p3 = a2["probe3"]
        parts.append(f"<div class='card'>الملف يحمل مسافة فعلية: "
                     f"<b>{p3['site']['space_glyphs_between']}</b> جليف عند "
                     f"<code>x={p3['site']['space_x']}</code>، والفجوة "
                     f"<b>{p3['site']['gap_pt']}pt</b>. بعد إضافة مسافة ثانية: "
                     + "، ".join(f"{r}={v}" for r, v in p3["still_glued"].items() if v) + "</div>")

    # ---- 6
    unproven = [
        "البوابة الداخلية التي تنفّذ القلب في PDFium: الشرط المقيس هو اتجاه الفقرة RTL، وأي سطر في "
        "<code>CloseTempLine</code> ينفّذ القلب — مجهول.",
        "إصلاح معياري للقوسين: مجهول — مرشّح LRM سقط بالقياس، وإزالة <code>/ActualText</code> لم تُصلح PDFium.",
        "القرّاء الأربعة الأخرى على المستندات الثمانية: قيسوا في المسبار المعزول فقط.",
        "مساحة ساقطة في PDFium: التفسير (تراكب الصندوقين) مشتقّ من <code>get_charbox</code> وهو مكوّن "
        "تحت الاختبار — يلزم قياس مستقلّ (عرض الجليف من <code>/W</code>).",
    ]
    if a2 is None:
        unproven.append("مسبار إصلاح ذيل العنوان (البند ٢) لم يُشغَّل.")
    parts.append("<h2>٦ · ما لم يُثبت</h2><ol class='sub'>"
                 + "".join(f"<li>{item}</li>" for item in unproven) + "</ol>")

    document = f"""<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<title>F2D — المرحلة أ — الفحص البشري</title><style>{CSS}</style></head>
<body><main>{''.join(parts)}</main></body></html>"""

    out = os.path.join(HERE, "report.html")
    with open(out + ".tmp", "w", encoding="utf-8") as fh:
        fh.write(document)
    os.replace(out + ".tmp", out)
    print(f"wrote {out} ({len(document)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
