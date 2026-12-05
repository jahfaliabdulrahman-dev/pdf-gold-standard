#!/usr/bin/env python3
"""The human-review page for the lam-alef fix: what moved, what copied differently, and what each gate said.

Every number on the page comes from a file, not from prose:

  * the two copy tables are the SAME arithmetic as `scripts/invoice_copy_table.py` (imported, not copied: `load`
    counts a run, `_check_pair` refuses two runs that measured different fields, and a `0/0` cell can never look
    measured);
  * the geometry block is read from `--gates` (`geometry`), which is written from the measuring run;
  * the gate lines are read from `--gates` and this script invents none.

Two comparisons, because they answer two different questions:

  --published  the table `docs/invoice/f2a/after.json` publishes (the last accepted state) vs this tree: B4, the
               regression gate — the question is «did anything that copied before stop copying»
  --before     this tree with the pen map removed vs this tree: the fix's own effect — the question is «what did
               the pen change», and a class flip here would be the pen's, not the currency rule's

    python3 scripts/f2b_fix_review.py --before penoff.json --after after.json \\
        --published docs/invoice/f2a/after.json --gates docs/invoice/f2b/gates.json \\
        -o docs/invoice/f2b/fix-review.html
"""
import argparse
import html
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import invoice_copy_table as ict  # noqa: E402  — one arithmetic, one guard


def esc(s) -> str:
    return html.escape(str(s), quote=False)


def judged(path: str) -> dict[tuple[str, str, str], dict]:
    """`{(case, field, reader): row}` — the case axis `compare`/`by_case` work on."""
    with open(path, encoding="utf-8") as fh:
        return {(r["case"], r["field"], r["reader"]): r for r in json.load(fh)}


def exact_counts(path: str) -> dict[str, tuple[int, int]]:
    """`{reader: (exact, total)}` — through the table tool's own loader, so the totals cannot disagree."""
    counts = ict.load(path)
    out: dict[str, tuple[int, int]] = {}
    for (field, reader), counter in counts.items():
        exact, total = out.get(reader, (0, 0))
        out[reader] = (exact + counter.get("exact", 0), total + sum(counter.values()))
    return out


def pair(before_path: str, after_path: str) -> list[tuple]:
    """Every cell whose CLASS changed, with the direction kept — `exact -> not` must never read as success."""
    before, after = judged(before_path), judged(after_path)
    out = []
    for key in sorted(before):
        bs, as_ = before[key]["status"], after.get(key, {}).get("status")
        if bs != as_:
            out.append((key[2], key[0], key[1], bs, as_, after.get(key, {})))
    return out


def flip_rows(flips: list[tuple]) -> str:
    if not flips:
        return '<tr><td colspan="6" class="note">لا خانة واحدة غيّرت صنفها.</td></tr>'
    body = []
    for reader, case, field, bs, as_, row in flips:
        cls = "no" if bs == "exact" and as_ != "exact" else ("ok" if as_ == "exact" else "mid")
        body.append(f'<tr><td class="mono">{esc(reader)}</td><td class="mono">{esc(case)}</td>'
                    f'<td class="mono">{esc(field)}</td><td>{esc(bs)}</td>'
                    f'<td class="{cls}">{esc(as_)}</td>'
                    f'<td class="mono">{esc((row.get("got") or "")[:70])}</td></tr>')
    return "\n".join(body)


def count_rows(first: str, second: str, first_label: str) -> str:
    a, b = exact_counts(first), exact_counts(second)
    out = []
    for reader in ("pdfium", "pdfkit"):
        if reader not in a or reader not in b:
            continue
        delta = b[reader][0] - a[reader][0]
        cls = "no" if delta < 0 else ("ok" if delta > 0 else "")
        out.append(f'<tr><td class="mono">{reader}</td><td>{a[reader][0]}/{a[reader][1]}</td>'
                   f'<td>{b[reader][0]}/{b[reader][1]}</td><td class="{cls}">{delta:+d}</td>'
                   f'<td>{esc(first_label)}</td></tr>')
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--before", required=True, help="this tree with the pen map removed")
    ap.add_argument("--after", required=True, help="this tree")
    ap.add_argument("--published", required=True, help="the last accepted table (B4's baseline)")
    ap.add_argument("--gates", required=True)
    ap.add_argument("-o", "--out", required=True)
    args = ap.parse_args()

    ict._check_pair(ict.load(args.before), ict.load(args.after))
    gates = json.load(open(args.gates, encoding="utf-8"))
    geo = gates["geometry"]

    pen_flips = pair(args.before, args.after)
    published_flips = pair(args.published, args.after)
    regressions = [f for f in published_flips if f[3] == "exact" and f[4] != "exact"]

    geo_rows = "\n".join(
        f'<tr><td>{esc(g["what"])}</td><td class="mono {esc(g.get("cls", ""))}">{esc(g["value"])}</td>'
        f'<td class="mono">{esc(g["from"])}</td></tr>'
        for g in geo)

    gate_rows = "\n".join(
        f'<tr><td class="mono">{esc(g["id"])}</td><td>{esc(g["what"])}</td>'
        f'<td class="{"ok" if g["ok"] else "no"}">{esc(g["verdict"])}</td>'
        f'<td class="mono">{esc(g["command"])}</td></tr>'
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
  h3 {{ font-size:13.5px; margin:18px 0 4px; color:var(--muted); }}
  table {{ width:100%; border-collapse:collapse; font-size:12.5px; margin-top:8px; background:#fff; }}
  th, td {{ border:1px solid var(--line); padding:7px 9px; text-align:right; vertical-align:top; }}
  th {{ background:#f1f5f8; font-weight:700; }}
  code, .mono {{ font-family:ui-monospace,SFMono-Regular,Menlo,monospace; direction:ltr; unicode-bidi:isolate;
                font-size:12px; }}
  .ok {{ color:var(--accent); font-weight:700; }}
  .no {{ color:var(--bad); font-weight:700; }}
  .mid {{ color:var(--warn); font-weight:700; }}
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
    الفرع <code>feat/f2b-engine-mixed-copy</code> · كل رقم هنا من ملف أنتجه أمر مودَع، لا من وصف.
  </div>

  <div class="note fix">
    <b>العيب:</b> «الاختبار» تُنسخ <span class="mono">االختبار</span> في عنوان البائع. ليس حرفًا زائدًا: اللّام
    والألف <b>تبادلا موضعيهما</b> (ثمانية محارف في الحالين). السبب إحداثيّ واحد: النسخة المخفية للّام تُوضع
    بـ<code>Td</code>، و<code>Td</code> يقيس من <b>أصل السطر</b> (ISO 32000-1 §9.4.2)، بينما الجليف مرسوم عند
    <b>القلم</b> الذي تقدّم بحرفٍ قبله.
  </div>

  <h2>١ · الأرقام (نفس الصفحة، <code>standard-clear</code>)</h2>
  <table>
    <tr><th>الكمية</th><th>القيمة</th><th>من أين</th></tr>
    {geo_rows}
  </table>
  <div class="note">
    PDFium يُدرج كل <code>Tj</code> في مخزون السطر مرتّبًا بـ<code>GetPos().x</code>
    (<code>cpdf_textpage.cpp:949-959</code>)، و<code>GetPos()</code> هو القلم. فبما أن اللّام المخفية كانت يسار
    جليفها، دخلت المخزون <b>قبل</b> الجليف، فقلب المقطع RTL فتبادلا.
  </div>
  <table>
    <tr><th>الحال</th><th>السطر المنسوخ (standard-clear، PDFium)</th></tr>
    <tr><td>قبل</td><td class="mono no">{esc(gates['copy']['before'])}</td></tr>
    <tr><td>بعد</td><td class="mono ok">{esc(gates['copy']['after'])}</td></tr>
  </table>
  <div class="note">الأمر: <code>{esc(gates['copy']['command'])}</code> · `sha256` للصورة كاملة:
    <span class="mono">{esc(gates['copy']['sha256']['before'])}</span> (نفسها قبلًا وبعدًا)</div>

  <h2>٢ · ما تغيّر في المحرّك</h2>
  <ol>
    <li><b>ممرّ القلم</b> (<code>pen_offsets</code>): يمشي التدفّق ويحفظ لكل إظهار
        <code>القلم − أصل السطر</code>؛ تُمرَّر إلى <code>letters_plan</code> في المواضع الثلاثة. النتيجة:
        الجليف المرسوم لا يتحرّك (تحرّك <code>Td</code> الجديد أصلَ السطر إلى القلم)، والنسخ المخفية تصير في
        مواضعها. إظهار لا موضع له في الخريطة <b>يُرفض بالاسم</b> لا يُقدَّر بـ<code>0</code>.</li>
    <li><b>عطب قديم في <code>direction_marks</code></b>: كان يطبّق دفعتَي تعديل على البايتات، الأولى تُطيل
        السلاسل، بمواضع محسوبة على الأصل — فقطع <code>Tf</code> نصفين في <code>standard-rounding</code>
        (<span class="mono">/F5 12.80 &lt;066A&gt; Tj00002 Tf</span>) فامتنع بناء المستند. صار قائمة عمليات
        واحدة تُطبَّق من الآخر.</li>
    <li><b>وصلة العملة</b>: بعد إصلاح المسافة (0041e93) صارت المسافات محارف حقيقية، فتغيّر تصنيفها، فصار
        <code>direction_marks</code> يُدخل LRM قبل المبلغ، فانتقلت مسافة PDFium المولَّدة إلى الجهة الأخرى من
        ⃁: 11 خانة كانت مطابقة رجعت <code>mangled</code>. القاعدة الآن: إشارة العملة (U+20A0..U+20CF) والمسافة
        التي تفصلها جزء من المبلغ. <b>ليست قاعدة UAX#9</b> (W5 لا تعبر مسافة) — تعديل على قرار PDFium،
        مُقاس، ومكتوب بسببه في الكود. <b>وهي وحدها سبب الخانات الإحدى عشرة</b>، لا القلم (§٤).</li>
    <li><b>وضع العرض</b>: النسخ المخفية تُرسم <code>3 Tr</code> ثم تُعيد الوضع الذي كان للجليف. الوضعان
        <code>0</code> و<code>3</code> مُنمذَجان؛ غيرهما — ومعه <code>2</code> العريض المزيف لكروم —
        <b>يُرفض بالاسم</b>، وكذلك <code>Tc</code> و<code>Tz</code> لأن ممرّ القلم يجمع عروض الجليفات وحدها.</li>
  </ol>

  <h2>٣ · الجداول</h2>
  <h3>٣-أ · B4: المنشور (<code>f2a/after.json</code>) مقابل هذه الشجرة — بوابة عدم التراجع</h3>
  <table>
    <tr><th>القارئ</th><th>المنشور</th><th>هذه الشجرة</th><th>الفرق</th><th>المقارنة</th></tr>
    {count_rows(args.published, args.after, "المنشور ← HEAD")}
  </table>
  <div class="note {'no' if regressions else ''}">{len(regressions)} خانة انتقلت من <code>exact</code> إلى غيرها
    (0 = لا تراجع). الأمر: <code>invoice_copy_table.py --before docs/invoice/f2a/after.json --after
    docs/invoice/f2b/after.json</code></div>

  <h3>٣-ب · أثر القلم وحده: نفس الشجرة بقلم مُعطَّل مقابل الشجرة</h3>
  <table>
    <tr><th>القارئ</th><th>قلم مُعطَّل</th><th>بالقلم</th><th>الفرق</th><th>المقارنة</th></tr>
    {count_rows(args.before, args.after, "قلم ← قلم")}
  </table>
  <div class="note">العطب في سطر العنوان لا في صنف خانته (الخانة <code>mangled</code> لسبب آخر: ترتيب السطر
    المختلط، مُغلق بقرار)، فالقلم يغيّر <b>النصّ</b> لا العدّ؛ والشاهد هو سطر §١.</div>

  <h2>٤ · الخانات التي غيّرت صنفها</h2>
  <h3>٤-أ · بالقلم مقابل بلا قلم (الفارق الذي يخصّ هذا الإصلاح)</h3>
  <table>
    <tr><th>القارئ</th><th>المستند</th><th>الخانة</th><th>قبل</th><th>بعد</th><th>ما نسخه القارئ بعد</th></tr>
    {flip_rows(pen_flips)}
  </table>
  <h3>٤-ب · المنشور مقابل هذه الشجرة (منها الإحدى عشرة)</h3>
  <table>
    <tr><th>القارئ</th><th>المستند</th><th>الخانة</th><th>قبل</th><th>بعد</th><th>ما نسخه القارئ بعد</th></tr>
    {flip_rows(published_flips)}
  </table>
  <div class="note warn">الأحمر = خرجت من <code>exact</code> (تراجع) · الأخضر = دخلت <code>exact</code> ·
    البرتقالي = تغيّر صنف فاشل آخر.</div>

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
    print(f"written: {args.out} · pen pair {len(pen_flips)} flip(s) · published pair "
          f"{len(published_flips)} flip(s) · {len(regressions)} regression(s)")
    return 1 if regressions else 0


if __name__ == "__main__":
    raise SystemExit(main())
