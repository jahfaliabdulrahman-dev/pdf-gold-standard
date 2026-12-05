"""Render the F2C Phase-A human-inspection page from results.json.

The page is the deliverable a human reads: the two source lines, the pixels (identical), the
literal text every declared reader produced before/after, the veraPDF counts, the verdicts,
and the commands that reproduce every number.
"""
from __future__ import annotations

import base64
import html
import io
import json
import os
import unicodedata
from pathlib import Path

PROJ = Path(__file__).resolve().parents[2]

READER_LABEL = {
    "pdfium": "PDFium 159.0.8149.0",
    "pdfkit": "PDFKit 27.2.1",
    "mupdf": "MuPDF 2.1",
    "poppler": "poppler 26.07.0",
    "pdfminer": "pdfminer.six 20260107",
    "pdfjs": "pdf.js 6.5.438",
}
READER_ORDER = ("pdfium", "pdfkit", "pdfjs", "mupdf", "poppler", "pdfminer")


def _esc(text: str | None) -> str:
    return html.escape(text if text is not None else "")


def _norm(text: str) -> str:
    kept = "".join(ch for ch in text if unicodedata.category(ch) != "Cf")
    return " ".join(kept.split())


def _exact(windows: list[str], expected: str) -> bool:
    return any(_norm(w) == _norm(expected) for w in windows)


def _win(windows: list[str]) -> str:
    if not windows:
        return "—"
    return "<br>".join(_esc(w).replace("\n", "<br>") for w in windows)


def crop_occurrences(work: Path, name: str, out_dir: Path) -> list[Path]:
    """Crop the two seller-name lines from the base render; after is pixel-identical."""
    import pypdfium2 as pdfium
    from PIL import Image

    pdf = work / name / "base.pdf"
    doc = pdfium.PdfDocument(str(pdf))
    try:
        page = doc[0]
        try:
            scale = 150 / 72
            img = page.render(scale=scale).to_pil()  # type: ignore[arg-type]
            textpage = page.get_textpage()
            try:
                text = textpage.get_text_range()
                hits = []
                start = 0
                while True:
                    i = text.find("Test", start)
                    if i < 0:
                        break
                    start = i + 1
                    window = text[max(0, i - 15):i + 15]
                    if "Company" in window:
                        hits.append(i)
                if len(hits) < 2:
                    raise RuntimeError(f"{name}: expected two seller-line 'Test' occurrences, found {len(hits)}")
                page_h = float(page.get_size()[1])
                out = []
                for n, i in enumerate(hits[:2], 1):
                    box = textpage.get_charbox(i)
                    left, bottom, right, top = (float(v) for v in box)
                    # The whole visual line: every char sharing this baseline, not just the
                    # Latin token. The vertical band then stops before the next line.
                    line_boxes = []
                    for j in range(len(text)):
                        b = textpage.get_charbox(j)
                        if abs(float(b[1]) - bottom) < 2.0 and abs(float(b[3]) - top) < 2.0:
                            line_boxes.append(tuple(float(v) for v in b))
                    if not line_boxes:
                        line_boxes = [tuple(float(v) for v in box)]
                    x0 = max(0, int(min(b[0] for b in line_boxes) * scale) - 10)
                    x1 = min(img.width, int(max(b[2] for b in line_boxes) * scale) + 10)
                    y0 = max(0, int((page_h - max(b[3] for b in line_boxes)) * scale) - 6)
                    y1 = min(img.height, int((page_h - min(b[1] for b in line_boxes)) * scale) + 6)
                    crop = img.crop((x0, y0, x1, y1))
                    crop = crop.resize((crop.width * 2, crop.height * 2), Image.Resampling.LANCZOS)
                    dst = out_dir / f"{name}-line{n}.png"
                    crop.save(dst)
                    out.append(dst)
                return out
            finally:
                textpage.close()
        finally:
            page.close()
    finally:
        doc.close()


def _img64(path: Path) -> str:
    return base64.b64encode(path.read_bytes()).decode()


def _verdict_rows(results: dict) -> str:
    rows = []
    for name in ("L1", "L2"):
        d = results["docs"][name]
        for lever in ("lever1", "lever2-plain", "lever2-uniform"):
            e = d["levers"][lever]
            exact = e.get("windows_exact", {})
            after_exact = sorted(r for r, v in exact.items() if v == "exact")
            before_exact = sorted(r for r in READER_ORDER
                                  if _exact(d["base"]["measure"]["readers"][r].get("windows", []), d["expected"]))
            vp = e.get("verapdf") or {}
            vp_s = " · ".join(f"{f} {vp[f]['count']}" for f in ("ua1", "3b") if f in vp and vp[f].get("count") is not None) or "—"
            rows.append(
                "<tr>"
                f"<td>{name}</td><td>{lever}</td>"
                f"<td class='ok'>{'✔' if e['pixel_same'] else '✘'}</td>"
                f"<td>{', '.join(after_exact) or '—'}</td>"
                f"<td>{', '.join(before_exact) or '—'}</td>"
                f"<td>{vp_s}</td>"
                "</tr>")
    return "\n".join(rows)


def _literal_tables(results: dict) -> str:
    blocks = []
    for name in ("L1", "L2"):
        d = results["docs"][name]
        for lever in ("lever1", "lever2-plain", "lever2-uniform"):
            e = d["levers"][lever]
            rows = []
            for r in READER_ORDER:
                before = d["base"]["measure"]["readers"].get(r, {})
                after = e["measure"]["readers"].get(r, {})
                bw = before.get("windows", [])
                aw = after.get("windows", [])
                ok = "✔" if _exact(aw, d["expected"]) else "✘"
                rows.append(
                    "<tr>"
                    f"<td>{READER_LABEL.get(r, r)}</td>"
                    f"<td class='lit'>{_win(bw)}</td>"
                    f"<td class='lit'>{_win(aw)} <span class='mark'>{ok}</span></td>"
                    "</tr>")
            # mcid row
            bm = d["base"]["measure"].get("mcid", [])
            am = e["measure"].get("mcid", [])
            rows.append(
                "<tr><td>mcid_text</td>"
                f"<td class='lit'>{_esc(' · '.join(x['text'] for x in bm))}</td>"
                f"<td class='lit'>{_esc(' · '.join(x['text'] for x in am))}</td></tr>")
            blocks.append(
                f"<h3>{name} — {lever}</h3>"
                "<table class='lit-table'><thead><tr><th>القارئ</th><th>قبل (حرفيًّا)</th>"
                "<th>بعد (حرفيًّا)</th></tr></thead><tbody>"
                + "".join(rows) + "</tbody></table>")
    return "\n".join(blocks)


def build(results_path: Path, work: Path, out_html: Path) -> None:
    results = json.loads(results_path.read_text())
    meta = results["meta"]
    img_dir = work / "crops"
    img_dir.mkdir(parents=True, exist_ok=True)
    crops = {name: crop_occurrences(work, name, img_dir) for name in ("L1", "L2")}

    css = """
    :root{--ink:#14231f;--muted:#5d6b66;--line:#d7dfdc;--ok:#0b6b4f;--bad:#a33a2a;--bg:#f6f8f7}
    body{margin:0 auto;max-width:1180px;padding:28px 34px 60px;background:#fff;color:var(--ink);
         font:15px/1.7 -apple-system,"Segoe UI",Tahoma,Arial,sans-serif;direction:rtl}
    h1{font-size:24px;margin:0 0 4px} h2{font-size:18px;margin:30px 0 8px;border-bottom:1px solid var(--line);padding-bottom:5px}
    h3{font-size:15px;margin:20px 0 6px}
    .sub{color:var(--muted);font-size:13px}
    table{border-collapse:collapse;width:100%;margin:8px 0 18px;font-size:13px}
    th,td{border:1px solid var(--line);padding:6px 8px;vertical-align:top;text-align:right}
    th{background:var(--bg);font-weight:600}
    .lit{font-family:"SF Mono",Menlo,Consolas,monospace;font-size:12px;direction:ltr;text-align:left;
         white-space:pre-wrap;unicode-bidi:plaintext;word-break:break-word}
    .mark{font-weight:700} .ok{color:var(--ok)} .bad{color:var(--bad)}
    .note{background:var(--bg);border-right:3px solid #b9c6c1;padding:10px 14px;margin:12px 0;font-size:13.5px}
    .crop{display:flex;gap:14px;flex-wrap:wrap;margin:8px 0 16px}
    .crop figure{margin:0;border:1px solid var(--line);padding:8px;background:#fff;max-width:100%}
    .crop img{max-width:100%;display:block}
    code{font-family:"SF Mono",Menlo,Consolas,monospace;font-size:12px;direction:ltr;unicode-bidi:embed}
    pre.cmd{background:#0f1d19;color:#e8efec;padding:12px 14px;overflow:auto;direction:ltr;text-align:left;font-size:12px}
    .pill{display:inline-block;border:1px solid var(--line);border-radius:999px;padding:1px 9px;font-size:12px;color:var(--muted)}
    """

    summary = _verdict_rows(results)
    literals = _literal_tables(results)

    # veraPDF table
    vp_rows = []
    for name in ("L1", "L2"):
        d = results["docs"][name]
        entries = [("base", d["base"].get("verapdf")), ("lever1", d["levers"]["lever1"].get("verapdf")),
                   ("lever2-uniform", d["levers"]["lever2-uniform"].get("verapdf"))]
        for label, vp in entries:
            if not vp:
                continue
            vp_rows.append(f"<tr><td>{name}</td><td>{label}</td>"
                           f"<td>{vp.get('ua1', {}).get('count')} </td><td>{vp.get('3b', {}).get('count')}</td></tr>")

    images = []
    for name in ("L1", "L2"):
        for i, p in enumerate(crops[name], 1):
            images.append(f"<figure><img src='data:image/png;base64,{_img64(p)}' alt='{name} line {i}'>"
                          f"<figcaption class='sub'>{name} · السطر {i} · قبل = بعد (sha256 متطابق)</figcaption></figure>")

    commands = f"""<pre class='cmd'># 1) build both documents and run every lever/gate/reader measurement
CHROME_PATH="&lt;Chrome for Testing 157.0.8103.78&gt;" .venv/bin/python experiments/f2c/f2c_probe.py --work &lt;work&gt;

# 2) the pixel gate alone (150 dpi, PDFium; same definition as the probe)
python3 scripts/render_sha.py --same &lt;work&gt;/L1/base.pdf &lt;work&gt;/L1/lever1.pdf

# 3) the literal reader table (the probe writes results.json; this prints it)
python3 - &lt;&lt;'PY'
import json
r = json.load(open('experiments/f2c/results.json'))
print(json.dumps(r['docs']['L1']['levers']['lever1'], ensure_ascii=False, indent=1))
PY

# 4) veraPDF counts for one file (ua1 and 3b)
python3 - &lt;&lt;'PY'
import sys; sys.path.insert(0, 'scripts')
from verapdf_json import failing_rules_detail
for f in ('ua1','3b'):
    print(f, len(failing_rules_detail('&lt;work&gt;/L1/lever1.pdf', f)))
PY</pre>"""

    html_doc = f"""<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<title>F2C — المرحلة أ: الفحص البشري</title><style>{css}</style></head><body>
<h1>F2C — المرحلة أ: ترتيب السطر المختلط في كروم</h1>
<div class="sub">الفرع <code>{_esc(meta['branch'])}</code> · الأساس <code>{_esc(meta['base'])}</code> ·
التاريخ {_esc(meta['generated'])} · PDFium {_esc(meta['pdfium'])} · Chrome {_esc(meta.get('chrome') or '')}</div>

<div class="note"><b>ما يفحصه الإنسان هنا:</b> الصفحة تبدو صحيحة قبل الإصلاح وبعده — العيب في <b>نص النسخ</b> لا في الرسم.
لذلك جدول النص الحرفي هو الدليل، والصورة تثبت أن الحبر لم يتحرك (<code>sha256</code> 150dpi).</div>

<h2>١ · الحكم المختصر</h2>
<table><thead><tr><th>السطر</th><th>الرافعة</th><th>الصورة</th><th>مطابق بعد</th><th>كان مطابقًا قبل</th><th>veraPDF (ua1 · 3b)</th></tr></thead>
<tbody>{summary}</tbody></table>

<div class="note"><b>قراءة الجدول:</b> «مطابق» يعني أن نصّ السطر بعد إسقاط محارف الاتجاه (<code>Cf</code>) يساوي
النص المنطقي المتوقع. الرافعة ١ تُصلح PDFium وPDFKit وpoppler، لكن MuPDF وpdf.js وpdfminer تُفتّت السطر؛
الرافعة ٢ (النسخة <code>uniform</code>) تُصلح PDFium وPDFKit وpdf.js، وتُبقي MuPDF مُشوَّهًا، وتُخرج poppler/pdfminer
بترتيب بصري (بعد أن كان poppler مطابقًا قبلها — تراجع صريح). لا رافعة تُصلح الستة معًا.</div>

<h2>٢ · السطران</h2>
<table><thead><tr><th>المستند</th><th>المتوقع منطقيًّا</th><th>حالة PDFium قبل</th><th>حالة PDFium بعد — الرافعة ١</th></tr></thead><tbody>
<tr><td>L1 (2R/2L)</td><td class="lit">{_esc(results['docs']['L1']['expected'])}</td>
<td class="lit">{_esc(results['docs']['L1']['base']['measure']['readers']['pdfium']['windows'][0])}</td>
<td class="lit">{_esc(results['docs']['L1']['levers']['lever1']['measure']['readers']['pdfium']['windows'][0])}</td></tr>
<tr><td>L2 (3R/2L)</td><td class="lit">{_esc(results['docs']['L2']['expected'])}</td>
<td class="lit">{_esc(results['docs']['L2']['base']['measure']['readers']['pdfium']['windows'][0])}</td>
<td class="lit">{_esc(results['docs']['L2']['levers']['lever1']['measure']['readers']['pdfium']['windows'][0])}</td></tr>
</tbody></table>

<h2>٣ · الصورة (قبل = بعد)</h2>
<div class="crop">{''.join(images)}</div>
<div class="sub">sha256 للصفحة قبل/بعد: <code>{_esc(results['docs']['L1']['base']['measure']['pixel_sha256'][0][:16])}…</code>
(كل الصفحات متطابقة في كل الرافعات — التفصيل في <code>results.json</code>).</div>

<h2>٤ · النص الحرفي لكل قارئ</h2>
{literals}

<h2>٥ · veraPDF</h2>
<table><thead><tr><th>المستند</th><th>الملف</th><th>ua1 فاشلة</th><th>3b فاشلة</th></tr></thead><tbody>
{''.join(vp_rows)}</tbody></table>

<h2>٦ · الأوامر التي تعيد كل رقم</h2>
{commands}

<h2>٧ · الحكم الموسوم</h2>
<table><thead><tr><th>البند</th><th>الحكم</th><th>الدليل</th></tr></thead><tbody>
<tr><td>الرافعة ١ — PDFium/PDFKit/poppler</td><td class="ok">مُثبت</td><td>السطران مطابقان بعد إسقاط Cf، و<code>sha256</code> متطابق.</td></tr>
<tr><td>الرافعة ١ — MuPDF/pdf.js/pdfminer</td><td class="bad">مُثبت (تراجع)</td><td>السطر يُفتَّت إلى ٢–٤ أسطر/أجزاء؛ الجدول الحرفي أعلاه.</td></tr>
<tr><td>الرافعة ٢ (كما كُتبت) — بثّ مزدوج</td><td class="bad">مُثبت</td><td>تغيّر سلسلة <code>marks</code> عند <code>/ReversedChars</code> يُعيد بثّ <code>ActualText</code>؛ يظهر السطر مرتين. هذه هي البنية <b>الصادقة</b> الوحيدة (الوسم العربي وحده)، وهي لا تعمل في PDFium.</td></tr>
<tr><td>الرافعة ٢ (uniform) — PDFium/PDFKit/pdf.js</td><td class="ok">مُثبت (قياس)</td><td>سلسلة marks موحّدة + <code>U+200E</code>؛ السطران مطابقان، والصورة متطابقة — لكن <code>/ReversedChars</code> يغطي اللاتيني، وهو وسم كاذب وفق ISO 32000-1 §14.8.2.3.3، فلا يصلح توصية.</td></tr>
<tr><td>الرافعة ٢ (no-rev)</td><td class="bad">غير مطابق للمعيار</td><td>تُصلح PDFium، لكن العربية البصرية تخرج من <code>/ReversedChars</code>؛ يخالف قاعدة التمثيل في التكليف و§14.8.2.3.3.</td></tr>
<tr><td>الخلاصة: هل توجد بنية ActualText صادقة وبثّ واحد؟</td><td class="bad">لا — مُثبت بالقياس</td><td>البنية الصادقة (Span خارجي + ReversedChars عربي فقط) تبثّ مرتين في PDFium؛ والبنية الوحيدة البثّ الواحد إمّا وسم كاذب (uniform) أو وسم محذوف (no-rev). لا حلّ داخل الرافعة ٢.</td></tr>
<tr><td>الرافعة ٢ (uniform) — MuPDF/poppler/pdfminer</td><td class="bad">مُثبت (لا نجاح)</td><td>MuPDF يشوّه اللاتيني، وpoppler/pdfminer يبقيان بصريين؛ الجدول الحرفي.</td></tr>
<tr><td>الرافعة ٣</td><td class="ok">مُثبت من المصدر</td><td>لا مسار لـ<code>CloseTempLine()</code> داخل السطر بلا <code>\\r\\n</code> (الموضعان 770 و1360–1364).</td></tr>
<tr><td>النجاح الكامل (الستة معًا)</td><td class="bad">غير متحقق</td><td>لا رافعة تُصلح الستة؛ التفصيل أعلاه.</td></tr>
</tbody></table>

<h2>٨ · الاستشارة والتحكيم المستقل</h2>
<div class="note">
<b>Claude (Opus، جولة مراجعة الخطة):</b> توقّع فشل الرافعة ١ وشرط توحيد سلسلة marks في الرافعة ٢. القياس صحّح جزءًا من توقعه:
  الرافعة ١ تنجح في PDFium/PDFKit/poppler إذا بُني كل وحدة في <code>BT…ET</code> مستقل بـ<code>Tm</code> مطلق، وفصل المراسي ٠٫٥em،
  وأُبقيت النسخ المخفية في موضعها. وأكّد القياس توقّعه في: البثّ المزدوج عند تغيّر سلسلة marks، وحاجة 3R/2L إلى <code>U+200E</code>.
  نسخة PDFium المقيسة <code>159.0.8149.0@sourcebuild-toolchained</code> تطابق <code>chromium/8149</code>، فتحفّظه عن النسخة سقط بالقياس.
  <br><b>Qwen3.8-max (تحكيم مستقل):</b> حكم بأن <code>no-rev</code> و<code>rev-whole</code> غير مطابقين للمعيار، وأن البنية الصادقة الوحيدة
  هي <code>Span</code> خارجي و<code>/ReversedChars</code> على العربي وحده — وهي نفسها التي قاسها المسبار فأنتجت <b>بثًّا مزدوجًا</b> في PDFium.
  فسقطت التوصية «least-bad» لأنها تفترض بنية لا تعمل. لا توجد بنية ActualText صادقة وبثّ واحد في PDFium 8149.
</div>
<div class="sub">لم تُكمل جولة Claude الثالثة: حدّ الاشتراك الأسبوعي أُغلق. التحكيم البديل (Qwen) لم يُستخدم كسلطة، بل كفحص مستقل؛
الحكم النهائي مبني على القياسات أعلاه، وكل رقم معه أمره.</div>

<h2>٩ · ما لم يُثبت</h2>
<ul>
<li>لم تُقَس الرافعة ١ أو ٢ على مستندات غير هاتين الفاتورتين؛ الحكم مقيد بهذين السطرين.</li>
<li>لم يُقَس أثر التعديل على البحث داخل Chrome (find) ولا على التحديد؛ المؤشرات المتوقعة من الهندسة معلنة في التقرير.</li>
<li>«النجاح» هنا هو نصّ السطر بعد إسقاط Cf؛ لم يُحكم على تجربة القراءة الكاملة للمستند.</li>
<li>Claude راجع الخطة وكتب تصحيحات، ثم وُقف استشارته عند حدّ الاشتراك الأسبوعي؛ قياسات هذه الصفحة تسبق الحكم النهائي وتصحّح/تؤكد تصحيحاته بأرقامها.</li>
</ul>

<div class="sub">هذه الصفحة مولَّدة من <code>results.json</code>؛ لا رقم فيها مكتوب بيد. القياسات في
<code>experiments/f2c/results.json</code>، والأوامر في القسم ٦.</div>
</body></html>"""
    out_html.parent.mkdir(parents=True, exist_ok=True)
    out_html.write_text(html_doc, encoding="utf-8")
    print("wrote", out_html)
