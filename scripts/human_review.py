#!/usr/bin/env python3
"""PR-15 stage A — the human-review page (Arabic, RTL, numbers from JSON).

    env -u PYTHONPATH .venv/bin/python scripts/human_review.py
    env -u PYTHONPATH .venv/bin/python scripts/human_review.py --standalone /tmp/pr15-review.html

The repo page uses relative crops; --standalone embeds them so the page can be
sent to the owner without the repository beside it. No field value, field name
or device path is written: counts and eye verdicts only.
"""
import argparse
import base64
import html
import json
import os

import pr15_fields

M = "docs/checker-v0/measurements/pr15"
LABEL = {
    "A-chrome": "Chrome/PDFium (A الأصلي)",
    "A-rebuilt": "PDFium (إعادة بناء)",
    "A-needtrue": "A + NeedAppearances",
    "Preview": "Preview/PDFKit",
    "LibreOffice": "LibreOffice",
    "pypdf-true": "pypdf (إعادة توليد)",
    "pypdf-false": "pypdf (بلا إعادة)",
    "Latin": "مراقبة لاتينية",
    "Empty": "مراقبة مفرغة",
    "C-ours-flat": "مراقبة مُسطَّحة",
}
CLASS = {
    "A-chrome": "TP", "A-rebuilt": "TP", "A-needtrue": "TP — متوسط",
    "Preview": "FP حرفي · ممسوك", "LibreOffice": "FN",
    "pypdf-true": "FN", "pypdf-false": "FN (حروف مفقودة)",
    "Latin": "TN", "Empty": "TN", "C-ours-flat": "TN بالبناء",
}
EYE = {
    "connected": "متصلة", "separated": "منفصلة", "reversed": "مقلوبة",
    "empty": "فارغة", "garbled": "مشوَّشة", "missing-glyph": "?????",
    "digits": "سليم", "n/a": "—",
}
CROPS = {
    "A-chrome": "A-chrome-1", "A-rebuilt": "A-rebuilt-1",
    "A-needtrue": "A-needtrue-1", "Preview": "Preview-1",
    "LibreOffice": "LibreOffice-1", "pypdf-true": "pypdf-true-1",
    "pypdf-false": "pypdf-false-1", "Latin": "Latin-1", "Empty": "Empty-1",
}


def counts(record):
    fields = record.get("fields") or []
    return (sum(1 for f in fields if pr15_fields.literal_fire(f)),
            sum(1 for f in fields if pr15_fields.raw_fire(f)),
            record.get("summary", {}).get("fields_broken_guarded", 0))


def ap_text(record):
    f = (record.get("fields") or [{}])[0]
    if not f.get("ap_present"):
        return "—"
    if f.get("ap_empty"):
        return "فارغ"
    return "stream"


def eye_for(eye, label, field=1, sha=None):
    for e in eye.get("files", []):
        if e["label"] == label:
            if sha is not None and e.get("source_sha256") != sha.get(label):
                return "غير مُتحقق", "غير مُتحقق", "غير مُتحقق"
            for f in e["fields"]:
                if f["field"] == field:
                    return EYE.get(f["pdfium"], f["pdfium"]), EYE.get(f["mupdf"], f["mupdf"]), EYE.get(f["poppler"], f["poppler"])
    return "غير مُتحقق", "غير مُتحقق", "غير مُتحقق"


def img(path, standalone, base):
    if not os.path.exists(path):
        return ""
    if standalone:
        data = base64.b64encode(open(path, "rb").read()).decode("ascii")
        return f"data:image/png;base64,{data}"
    return os.path.relpath(path, start=base)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fields", default=os.path.join(M, "fields.json"))
    ap.add_argument("--eye", default=os.path.join(M, "eye-verdicts.json"))
    ap.add_argument("--population", default=os.path.join(M, "population.json"))
    ap.add_argument("--base", default=M, help="directory the HTML's relative crops live under")
    ap.add_argument("--out", default=os.path.join(M, "human-review.html"))
    ap.add_argument("--standalone", default="")
    ap.add_argument("--allow-stale", action="store_true",
                    help="render with stale eye verdicts (the page says غير مُتحقق); the install is strict")
    a = ap.parse_args()
    fields = json.load(open(a.fields, encoding="utf-8"))["files"]
    eye = json.load(open(a.eye, encoding="utf-8"))
    sha = {f["label"]: f.get("sha256") for f in fields}
    stale = [e["label"] for e in eye.get("files", [])
             if e.get("source_sha256") != sha.get(e.get("label"))]
    field_pairs = {(f["label"], x["field"]) for f in fields for x in (f.get("fields") or [])}
    verdict_pairs = {(e["label"], x["field"]) for e in eye.get("files", [])
                     for x in (e.get("fields") or [])}
    stale += [f"{a}:{b}" for a, b in sorted(field_pairs - verdict_pairs)]
    if stale:
        print("eye verdicts stale for: " + ", ".join(stale))
    pop = json.load(open(a.population, encoding="utf-8"))
    rows = []
    for r in fields:
        label = r["label"]
        lit, raw, guard = counts(r)
        if not (r.get("fields") or []):
            e = ("لا خانات", "لا خانات", "لا خانات")
        else:
            e = eye_for(eye, label, sha=sha)
        note = " · org فارغ في MuPDF" if label == "Preview" else ""
        rows.append(
            f"<tr><td>{html.escape(LABEL.get(label, label))}</td>"
            f"<td class='num'>{r['summary']['fields_text']}</td>"
            f"<td class='num'>{r['summary']['fields_arabic']}</td>"
            f"<td class='num'>{r['summary']['fields_unjudged_type0']}</td>"
            f"<td>{'نعم' if r.get('need_appearances') else 'لا'}</td>"
            f"<td>{ap_text(r)}</td>"
            f"<td class='num'>{lit}/{raw}/{guard}</td>"
            f"<td>{e[0]} · {e[1]} · {e[2]}{note}</td>"
            f"<td>{CLASS.get(label, '—')}</td></tr>")
    sheet_rows = []
    for label, stem in CROPS.items():
        cells = []
        for v in ("pdfium", "mupdf", "poppler"):
            p = os.path.join(a.base, "eye", "crops", f"{stem}-{v}.png")
            src = img(p, bool(a.standalone), a.base)
            if src:
                cells.append(f"<figure><img src='{src}' alt='{label} {v}'><figcaption>{v}</figcaption></figure>")
        if cells:
            sheet_rows.append(
                f"<section class='prod'><h3>{html.escape(LABEL.get(label, label))}</h3>"
                f"<div class='crops'>{''.join(cells)}</div>"
                f"<p class='muted'><a href='eye/{label}-sheet.png'>الشريحة الكاملة (300 dpi)</a></p></section>")
    preview_exc = []
    for v in ("pdfium", "mupdf", "poppler"):
        p = os.path.join(a.base, "eye", "crops", f"Preview-2-{v}.png")
        src = img(p, bool(a.standalone), a.base)
        if src:
            preview_exc.append(f"<figure><img src='{src}' alt='Preview org {v}'><figcaption>{v}</figcaption></figure>")
    flat = img(os.path.join(a.base, "eye", "crops", "C-ours-flat-page.png"),
               bool(a.standalone), a.base)
    g = pop.get("groups", {})
    t = pop.get("totals", {})
    doc = f"""<!doctype html>
<html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>PR-15 — المرحلة أ — خانات النماذج العربية</title>
<style>
:root {{ color-scheme: light dark; }}
body {{ margin: 0; color: var(--foreground, #1b1f24); background: transparent;
  font-family: var(--font, "SF Arabic", "Somar", "Segoe UI", system-ui, sans-serif); line-height: 1.75; }}
h1,h2,h3 {{ line-height: 1.3; margin: 1.2em 0 .4em; }}
h1 {{ font-size: 1.55rem; }}
h2 {{ font-size: 1.15rem; border-bottom: 1px solid var(--border, #d0d7de); padding-bottom: .3em; }}
.stop {{ border-right: 5px solid #d9534f; background: rgba(217,83,79,.12);
  padding: 12px 16px; border-radius: 6px; margin: 16px 0; }}
.note {{ border-right: 4px solid var(--accent, #0969da); background: rgba(9,105,218,.08);
  padding: 10px 14px; border-radius: 6px; }}
table {{ width: 100%; border-collapse: collapse; font-size: .88rem; margin: 10px 0 18px; }}
th,td {{ border: 1px solid var(--border, #d0d7de); padding: 5px 7px; vertical-align: top; }}
th {{ background: rgba(127,127,127,.10); font-weight: 600; }}
td.num {{ text-align: center; font-variant-numeric: tabular-nums; white-space: nowrap; }}
.muted {{ color: var(--muted-foreground, #57606a); font-size: .85rem; }}
.prod {{ margin: 18px 0 26px; }}
.crops {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; }}
figure {{ margin: 0; }}
figure img {{ width: 100%; border: 1px solid var(--border, #d0d7de); border-radius: 4px; display: block; }}
figcaption {{ font-size: .78rem; color: var(--muted-foreground, #57606a); text-align: center; }}
code {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: .85em;
  background: rgba(127,127,127,.10); padding: 1px 4px; border-radius: 3px; }}
.small {{ font-size: .85rem; }}
ul {{ padding-right: 1.4em; }}
</style></head><body>
<h1>PR-15 · المرحلة أ — خانات النماذج العربية المعطوبة</h1>
<p class="muted">2026-12-02 · <code>feat/form-field-appearance</code> · قاعدة <code>c3ed4ca</code></p>
<div class="stop"><strong>توقف إلزامي.</strong> القاعدة المعلنة تنجح على الموجب المعروف، لكنها تفشل على LibreOffice (مظهر فارغ + NeedAppearances) وpypdf-true (مظهر Helvetica يحمل <code>?????</code> + NeedAppearances) وpypdf-false (المظهر نفسه بلا العلم)، وتُطلق خطأً على مظهر Preview المشكَّل. لا كود في المدقق قبل قرار المالك.</div>
<div class="note"><strong>الخلاصة:</strong> A وA-rebuilt وA-needtrue = TP. Preview = FP حرفي يمسكه الحارس. LibreOffice = FN (مظهر فارغ؛ PDFium يبنيه منفصلًا). pypdf-true = FN (مظهر Helvetica بلا حروف عربية؛ PDFium مع <code>true</code> يعيد البناء منفصلًا). pypdf-false = FN (المظهر المحفوظ <code>?????</code>). Latin وEmpty وC-ours-flat = TN. <strong>لا قاعدة واحدة دقيقة وكاملة.</strong></div>
<h2>1. جدول المنتجين</h2>
<table><thead><tr><th>المنتِج</th><th>خانات نص</th><th>عربية</th><th>type0</th><th>NeedApp</th><th>AP</th><th>حرفي/خام/محروس</th><th>العين: PDFium · MuPDF · poppler</th><th>التصنيف</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table>
<p class="muted">«حرفي» = نصّ التكليف (<code>ap_font_kind</code>). «خام» = <code>ap_font_kind_arabic</code> بلا حارس. «محروس» = بعد <code>code_verdict</code> و<code>ap_matches_value</code> و<code>ap_present</code>… العين على الحقل العربي الأول، والحقول كلها في <code>eye/crops</code>؛ الاستثناء الوحيد: Preview الحقل <code>org</code> فارغ في MuPDF.</p>
<h2>2. حوافز العين — 300 dpi</h2>
<p>كل صف: PDFium / MuPDF / poppler. الصور قصّ من الصفحة عند 300 dpi؛ الحكم للعين لا للأداة.</p>
{''.join(sheet_rows)}
<section class="prod"><h3>Preview — الحقل org (الاستثناء الوحيد: MuPDF فارغ)</h3>
<div class="crops">{''.join(preview_exc)}</div></section>
<section class="prod"><h3>مراقبة مُسطَّحة — C-ours-flat</h3>
{'<img src="' + flat + '" alt="C-ours-flat" style="width:100%;border:1px solid var(--border,#d0d7de);border-radius:4px">' if flat else '<p class="muted">لا صورة.</p>'}
<p class="muted">لا AcroForm؛ القيم على الصفحة. لا قياس.</p></section>
<h2>3. مصفوفة الحقيقة (PDFium مرجعًا)</h2>
<table><thead><tr><th></th><th>العين: منفصلة/معطوبة</th><th>العين: سليمة/فارغة</th></tr></thead>
<tbody>
<tr><th>القاعدة الحرفية تُطلق</th><td>A · A-rebuilt · A-needtrue · pypdf-true · pypdf-false</td><td><strong>Preview</strong></td></tr>
<tr><th>القاعدة الحرفية لا تُطلق</th><td><strong>LibreOffice</strong></td><td>Latin · Empty · C-ours-flat</td></tr>
<tr><th>القاعدة المحروسة تُطلق</th><td>A · A-rebuilt · A-needtrue</td><td>—</td></tr>
<tr><th>القاعدة المحروسة لا تُطلق</th><td><strong>LibreOffice · pypdf-true · pypdf-false</strong></td><td>Preview · Latin · Empty · C-ours-flat</td></tr>
</tbody></table>
<h2>4. المجموعة الكاملة</h2>
<table><thead><tr><th>المجموعة</th><th>العدد</th></tr></thead><tbody>
<tr><td>clean</td><td class="num">{g.get('clean', 0)}</td></tr>
<tr><td>house</td><td class="num">{g.get('house', 0)}</td></tr>
<tr><td>owner</td><td class="num">{g.get('owner', 0)}</td></tr>
<tr><td>owner-tmp</td><td class="num">{g.get('owner-tmp', 0)}</td></tr>
<tr><td>zatca</td><td class="num">{g.get('zatca', 0)}</td></tr>
<tr><th>المجموع على القرص</th><th class="num">{t.get('files', 0)}</th></tr>
<tr><td>المعلن في التكليف</td><td class="num">{pop.get('declared_population', 0)}</td></tr>
<tr><td>الفرق</td><td class="num">{pop.get('difference_from_declared', 0)}</td></tr>
</tbody></table>
<p><strong>{t.get('files_with_acroform', 0)}</strong> ملفات AcroForm · <strong>{t.get('text_fields', 0)}</strong> خانات نص · <strong>{t.get('arabic_fields', 0)}</strong> عربية · <strong>{t.get('empty_ap', 0)}</strong> مظاهر فارغة · <strong>{t.get('unjudged_type0', 0)}</strong> type0. الحياد على المجموعة <strong>بنيوي</strong>.</p>
<p class="muted">المعلن 161 = 70 نظيفة + 4 بيت + 55 مالك + 2 معايرة + 14 owner-tmp + 16 SDK. المقيس 155 = 66 نظيفة + 4 بيت + 55 مالك + 14 owner-tmp + 16 SDK. الفرق: 4 نظيفة غير موجودة في <code>conformance/corpus</code> الحالي (66 حالة فقط)، و2 معايرة/مالك غير قابلتين للفصل بلا <code>calibration.json</code> — <strong>مجهول</strong>، لا ملف مفقود مُثبت.</p>
<h2>5. القرار المطلوب</h2>
<ol>
<li><strong>تضييق النطاق</strong> إلى المظهر المحفوظ، وإعلان المظهر الفارغ «غير محكوم» — أرخص وأصدق.</li>
<li><strong>فرع ثانٍ</strong> للظهر الفارغ + NeedAppearances، بمستوى متوسط وجملة تعتمد على العارض.</li>
<li><strong>إشارة عارض</strong> تبني المظهر بـPDFium — تكشف LibreOffice وpypdf-true، لكنها تغيّر نوع الإشارة.</li>
<li><strong>إشارة «حروف مفقودة»</strong> منفصلة لـ<code>?????</code> (pypdf-true وpypdf-false).</li>
<li><strong>إبقاء القاعدة الحرفية</strong> — مرفوض بالجدول (FP و«إجابة بالخطأ»).</li>
</ol>
<h2>6. ما لم يُثبت</h2>
<ul class="small">
<li>سلوك Chrome/PDFium الرسمي: مُقاس فقط؛ تذكرة Chromium محجوبة (تنتهي 2027-03-02).</li>
<li><code>code_verdict=shaped</code> قد يفلت خطًا برمز واحد لكل صيغة + ToUnicode للأساس (2027-03-02).</li>
<li>مسار pypdf إلى <code>?</code> ومسار poppler إلى الفراغ: مُقاسان، غير موثَّقين (2027-03-02).</li>
<li>الفرق 161 − 155 = 6: <strong>4 نظيفة مقيسة</strong> (66 لا 70) + <strong>2 معايرة/مالك غير مفصولتين</strong> (مجهول)؛ لا ملف مفقود مُثبت (2027-03-02 أو حتى يُقدَّم <code>calibration.json</code>).</li>
<li>لا <code>type0</code> معطوب في المجموعة؛ لا حكم ولا ادعاء (حتى تظهر عينة).</li>
<li>A وA-rebuilt: البنية والقياس متطابقان، البايتات لا (دائم لهذا الزوج).</li>
</ul>
<h2>7. الأوامر</h2>
<pre class="small"><code>env -u PYTHONPATH .venv/bin/python scripts/test_pr15_fields.py
env -u PYTHONPATH .venv/bin/python scripts/pr15_collect.py
env -u PYTHONPATH .venv/bin/python scripts/human_review.py
bash docs/checker-v0/measurements/pr15/scripts/build_all.sh
OWNER_CORPUS_DIR=$OWNER_DIR env -u PYTHONPATH .venv/bin/python scripts/pr15_population.py</code></pre>
<p class="muted">القيم وهمية؛ لا نص مالك ولا مسار جهاز. التفاصيل في <code>docs/checker-v0/measurements/pr15/README.md</code>.</p>
</body></html>
"""
    if stale and not a.allow_stale:
        print("REFUSED — stale eye verdicts; re-read the crops, --accept-eye, then render")
        return 1
    out = a.standalone or a.out
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(doc)
    print(f"wrote {out} ({len(doc)} chars)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
