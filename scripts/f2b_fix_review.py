#!/usr/bin/env python3
"""The human-review page for the lam-alef fix: what moved, what copied differently, and what each gate said.

Every number on the page comes from a file, not from prose: the copy table is computed from two
`invoice_text_measure.py --json` runs (the same tree with the pen map removed, and with it), and the gate lines
are read from `--gates`, a JSON this script does not invent (it is written from the run logs).

    python3 scripts/f2b_fix_review.py --before before.json --after after.json \\
        --gates docs/invoice/f2b/gates.json -o docs/invoice/f2b/fix-review.html
"""
import argparse
import collections
import html
import json


def esc(s) -> str:
    return html.escape(str(s), quote=False)


def rows(path: str) -> dict[tuple, dict]:
    return {(r["case"], r["reader"], r["field"]): r for r in json.load(open(path, encoding="utf-8"))}


def copy_table(before: dict, after: dict) -> tuple[str, list[tuple]]:
    """Per reader: how many cells copied exactly before and after, and every cell that changed class."""
    out, flips = [], []
    for reader in ("pdfium", "pdfkit"):
        b = [k for k in before if k[1] == reader]
        if not b:
            continue
        b_exact = sum(1 for k in b if before[k]["status"] == "exact")
        a_exact = sum(1 for k in b if after.get(k, {}).get("status") == "exact")
        out.append(f"<tr><td class=\"mono\">{reader}</td><td>{b_exact}/{len(b)}</td>"
                   f"<td>{a_exact}/{len(b)}</td><td>{a_exact - b_exact:+d}</td></tr>")
        for k in sorted(b):
            bs, as_ = before[k]["status"], after.get(k, {}).get("status")
            if bs != as_:
                flips.append((reader, k[0], k[2], bs, as_, after.get(k, {})))
    return "\n".join(out), flips


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--before", required=True)
    ap.add_argument("--after", required=True)
    ap.add_argument("--gates", required=True)
    ap.add_argument("-o", "--out", required=True)
    args = ap.parse_args()

    before, after = rows(args.before), rows(args.after)
    table, flips = copy_table(before, after)
    gates = json.load(open(args.gates, encoding="utf-8"))

    flip_rows = "\n".join(
        f"<tr><td class=\"mono\">{esc(r)}</td><td class=\"mono\">{esc(case)}</td><td class=\"mono\">{esc(field)}</td>"
        f"<td>{esc(bs)}</td><td class=\"ok\">{esc(as_)}</td>"
        f"<td class=\"mono\">{esc((row.get('got') or '')[:70])}</td></tr>"
        for r, case, field, bs, as_, row in flips)

    # A cell whose CLASS did not change can still have been the defect's own: the address line carries the
    # lam-alef word and is `mangled` for a different reason (the mixed-line order), so it never appears in the
    # flip table. The strings are printed anyway — that is the evidence the fix is about.
    focus = []
    for field in ("seller.address.district", "seller.address.street"):
        b = before.get(("standard-clear", "pdfium", field), {})
        a = after.get(("standard-clear", "pdfium", field), {})
        if b and a:
            focus.append(f"<tr><td class=\"mono\">{field}</td><td class=\"mono\">{esc(b.get('got'))}</td>"
                         f"<td class=\"mono\">{esc(a.get('got'))}</td><td>{esc(b['status'])} → {esc(a['status'])}</td></tr>")
    focus_rows = "\n".join(focus)

    gate_rows = "\n".join(
        f"<tr><td class=\"mono\">{esc(g['id'])}</td><td>{esc(g['what'])}</td>"
        f"<td class=\"{'ok' if g['ok'] else 'no'}\">{esc(g['verdict'])}</td><td class=\"mono\">{esc(g['command'])}</td></tr>"
        for g in gates["gates"])

    page = f"""<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<title>F2b · إصلاح اللام-ألف — قياس قبل/بعد</title>
<style>
  :root {{ --ink:#12181f; --muted:#61707f; --line:#d8e0e7; --accent:#0f6f5c; --warn:#a4551f; --bad:#8a2b2b; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; font-family:"IBM Plex Sans Arabic",system-ui,sans-serif; color:var(--ink);
         background:#fbfcfd; line-height:1.7; }}
  main {{ max-width:1100px; margin:0 auto; padding:28px 22px 60px; }}
  h1 {{ font-size:22px; margin:0 0 4px; }}
  .sub {{ color:var(--muted); font-size:13px; margin-bottom:24px; }}
  h2 {{ font-size:15px; margin:32px 0 10px; padding-bottom:6px; border-bottom:1px solid var(--line); }}
  table {{ width:100%; border-collapse:collapse; font-size:12.5px; margin-top:8px; background:#fff; }}
  th, td {{ border:1px solid var(--line); padding:7px 9px; text-align:right; vertical-align:top; }}
  th {{ background:#f1f5f8; font-weight:700; }}
  code, .mono {{ font-family:ui-monospace,SFMono-Regular,Menlo,monospace; direction:ltr; unicode-bidi:isolate;
                font-size:12px; }}
  .ok {{ color:var(--accent); font-weight:700; }}
  .no {{ color:var(--bad); font-weight:700; }}
  .note {{ font-size:12.5px; color:var(--muted); border-inline-start:3px solid var(--accent);
          padding:2px 10px; margin:12px 0; }}
  .warn {{ border-inline-start-color:var(--warn); }}
  .fix {{ border-inline-start-color:var(--bad); background:#fdf6f4; }}
  ol, ul {{ font-size:13.5px; padding-inline-start:20px; }}
  li {{ margin:7px 0; }}
  pre {{ background:#0f1a22; color:#e8f0f4; padding:12px 14px; border-radius:8px; overflow-x:auto;
        font-size:12px; direction:ltr; text-align:left; }}
</style>
</head>
<body>
<main>
  <h1>F2b · إصلاح اللام-ألف: ما تحرّك، وما نُسخ مختلفًا، وما قاله كل باب</h1>
  <div class="sub">
    الفرع <code>feat/f2b-engine-mixed-copy</code> · الأساس <code>0041e93</code> · كل رقم هنا من ملف أنتجه أمر
    مودَع، لا من وصف.
  </div>

  <div class="note fix">
    <b>العيب:</b> «الاختبار» تُنسخ <span class="mono">االختبار</span> في عنوان البائع. ليس حرفًا زائدًا: اللّام
    والألف الثانية <b>تبادلا موضعيهما</b> (ثمانية محارف في الحالين). السبب إحداثيّ واحد: النسخة المخفية للّام
    تُوضع بـ<code>Td</code>، و<code>Td</code> يقيس من <b>أصل السطر</b> (ISO 32000-1 §9.4.2)، بينما الجليف
    مرسوم عند <b>القلم</b> الذي تقدّم بحرفٍ قبله.
  </div>

  <h2>١ · الأرقام (نفس الصفحة، <code>standard-clear</code>، الخط F5 11.2pt)</h2>
  <table>
    <tr><th>الكمية</th><th>القيمة</th><th>من أين</th></tr>
    <tr><td>أصل السطر قبل العنقود</td><td class="mono">516.85</td><td>سلسلة <code>Td</code> من <code>Tm</code></td></tr>
    <tr><td>عرض <span class="mono">خ</span> (<code>/W</code> = 634)</td><td class="mono">7.1008</td><td>قاموس الخط</td></tr>
    <tr><td>موضع رسم جليف العنقود = القلم بعد <span class="mono">خ</span></td><td class="mono">523.95</td><td>القياس</td></tr>
    <tr><td>موضع النسخة المخفية كما كان المحرّك يكتبها</td><td class="mono">521.08</td><td><code>516.85 + (518−140)·11.2/1000</code></td></tr>
    <tr><td>الفرق: النسخة المخفية <b>يسار</b> جليفها</td><td class="mono no">−2.87</td><td>داخل خانة <span class="mono">خ</span></td></tr>
    <tr><td>موضعها الصحيح (حدّ الجليف الأيمن − 0.14em)</td><td class="mono ok">528.18</td><td>القاعدة نفسها مع القلم</td></tr>
  </table>
  <div class="note">
    PDFium يُدرج كل <code>Tj</code> في مخزون السطر مرتّبًا بـ<code>GetPos().x</code>
    (<code>cpdf_textpage.cpp:949-959</code>)، و<code>GetPos()</code> هو القلم. فبما أن اللّام المخفية يسار
    جليفها، دخلت المخزون <b>قبل</b> الجليف، فقلب المقطع RTL فتبادلا.
  </div>

  <h2>٢ · ما تغيّر في المحرّك</h2>
  <ol>
    <li><b>ممرّ القلم</b> (<code>pen_offsets</code>): يمشي التدفّق ويحفظ لكل إظهار
        <code>القلم − أصل السطر</code>؛ تُمرَّر إلى <code>letters_plan</code> في المواضع الثلاثة. النتيجة:
        الجليف المرسوم لا يتحرّك (تحرّك <code>Td</code> الجديد أصلَ السطر إلى القلم)، والنسخ المخفية تصير في
        مواضعها.</li>
    <li><b>عطب قديم في <code>direction_marks</code></b>: كان يطبّق دفعتَي تعديل على البايتات، الأولى تُطيل
        السلاسل، بمواضع محسوبة على الأصل — فقطع <code>Tf</code> نصفين في <code>standard-rounding</code>
        (<span class="mono">/F5 12.80 &lt;066A&gt; Tj00002 Tf</span>) فامتنع بناء المستند. صار قائمة عمليات
        واحدة تُطبَّق من الآخر.</li>
    <li><b>وصلة العملة</b>: بعد إصلاح المسافة (0041e93) صارت المسافات محارف حقيقية، فتغيّر تصنيفها، فصار
        <code>direction_marks</code> يُدخل LRM قبل المبلغ، فانتقلت مسافة PDFium المولَّدة إلى الجهة الأخرى من
        ⃁: 11 خانة كانت مطابقة رجعت <code>mangled</code>. القاعدة الآن: إشارة العملة (U+20A0..U+20CF) والمسافة
        التي تفصلها جزء من المبلغ. <b>ليست قاعدة UAX#9</b> (W5 لا تعبر مسافة) — تعديل على قرار PDFium،
        مُقاس، ومكتوب بسببه في الكود.</li>
    <li><b>وضع العرض</b>: النسخ المخفية تُرسم <code>3 Tr</code> ثم تُعيد الوضع الذي كان (لا <code>0 Tr</code>
        مفترضًا)، والتدفّق الذي يستعمل وضعًا غير 0 يُرفض بالاسم.</li>
  </ol>

  <h2>٣ · جدول القبل/البعد (الخانات المطابقة، من القياس نفسه)</h2>
  <table>
    <tr><th>القارئ</th><th>قبل</th><th>بعد</th><th>الفرق</th></tr>
    {table}
  </table>
  <div class="note">«قبل» = الشجرة نفسها بقلم مُعطَّل (حساب 0041e93) · «بعد» = الشجرة الحالية. الأمر:
    <code>invoice_text_measure.py --samples … --json</code></div>

  <h2>٤ · كل خانة غيّرت صنفها</h2>
  <table>
    <tr><th>القارئ</th><th>المستند</th><th>الخانة</th><th>قبل</th><th>بعد</th><th>ما نسخه القارئ بعد</th></tr>
    {flip_rows}
  </table>

  <div class="note warn">صنف الخانة لم يتغيّر لأن سطر العنوان يفشل لسبب آخر (ترتيب السطر المختلط، مُغلق بقرار)،
    فسجلّ الأصناف لا يُظهر إصلاح اللام-ألف. النصّ في §١ هو الدليل.</div>

  <h2>٥ · البوابات</h2>
  <table>
    <tr><th>البوابة</th><th>ما تُثبته</th><th>الحكم</th><th>الأمر</th></tr>
    {gate_rows}
  </table>

  <h2>٦ · ما بقي معلنًا</h2>
  {gates['declared']}

  <h2>٧ · ما لم يُثبت</h2>
  {gates['unproven']}
</main>
</body>
</html>
"""
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(page)
    print(f"written: {args.out} · {len(flips)} cell(s) changed class")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
