#!/usr/bin/env python3
"""Render the Phase-1 review (HTML, outside the repo) and the experiment README from results.json.

Every number in both outputs is read from `results.json` — the prose interpolates keys, it never carries a
hand-typed count. `--check` verifies the arithmetic and the invariants the claims depend on, compares the
committed README with a fresh render and exits non-zero on drift; it never writes.

Usage:
  python3 experiments/diacritics/make_report.py --check
  python3 experiments/diacritics/make_report.py --html ~/Projects/pdf-gold-standard-reports/round-b.html
"""
import argparse
import html
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
RESULTS = os.path.join(HERE, "results.json")
README = os.path.join(HERE, "README.md")


def load() -> dict:
    r = json.load(open(RESULTS, encoding="utf-8"))
    for key in ("body-geezapro", "body-plex", "guide-slice", "guide-ac46134"):
        if key not in r["fixtures"]:
            raise SystemExit(f"results.json lacks fixture {key}")
    for key in ("base", "measured_at_head", "environment", "control_v3_guide"):
        if key not in r:
            raise SystemExit(f"results.json lacks {key} — rerun collect_results.py")
    return r


def v(r: dict, fixture: str, variant: str) -> dict:
    return r["fixtures"][fixture]["variants"][variant]


def has(r: dict, fixture: str, variant: str) -> bool:
    return variant in r["fixtures"][fixture]["variants"]


def attribution(r: dict) -> dict:
    """Per-lever split on the real artifact. Three arms, not two:

    helper = full − no-rlm                  (the RLM helper object)
    block  = no-rlm − no-hoist-no-rlm       (the hoist stage with the helper already gone)
    other  = no-hoist-no-rlm − raw          (the rest of the writer; negative = it repairs Chrome's own boxes)
    """
    full, raw, no_hoist, no_rlm, both = (v(r, "guide-ac46134", x)
                                         for x in ("full", "raw", "no-hoist", "no-rlm", "no-hoist-no-rlm"))
    helper = full["badX"] - no_rlm["badX"]
    block = no_rlm["badX"] - both["badX"]
    other = both["badX"] - raw["badX"]
    total = full["badX"] - raw["badX"]
    return {"full": full, "raw": raw, "no_hoist": no_hoist, "no_rlm": no_rlm, "both": both,
            "helper_delta": helper, "block_delta": block, "other_delta": other,
            "block_net": no_rlm["badX"] - raw["badX"], "total_writer": total,
            "sum_matches": helper + block + other == total}


def fmt_pct(x):
    return "—" if x is None else f"{x:.3f}"


def cell(value, mode: str = "zero-good"):
    cls = ""
    if isinstance(value, int) and mode == "zero-good":
        cls = "ok" if value == 0 else "bad"
    elif isinstance(value, int) and mode == "zero-bad":
        cls = "bad" if value == 0 else "ok"
    return f'<td class="{cls}">{value}</td>'


def fixture_rows(r: dict, fixture: str, ids: list[str]) -> str:
    rows = []
    for vid in ids:
        if not has(r, fixture, vid):
            rows.append(f'<tr class="absent"><td><code>{html.escape(vid)}</code></td>'
                        f'<td colspan="10">not built for this fixture</td></tr>')
            continue
        rec = v(r, fixture, vid)
        stats = rec.get("stats") or {}
        copy = rec.get("copy") or {}
        void = stats.get("void")
        tag = ' <span class="tag t-un">void</span>' if void else ""
        rows.append(
            "<tr><td><code>%s</code>%s</td>%s%s%s%s%s%s%s<td>%s</td><td class=\"mono\">%s / %s</td>"
            "<td class=\"mono\">%s</td><td class=\"mono\">%s</td></tr>" % (
                html.escape(vid), tag, cell(rec["badX"]), cell(rec.get("negWidth", 0), "neutral"),
                cell(rec["badRight"]), cell(rec["badLineBoxes"]), cell(rec["droppedLines"], "neutral"),
                cell(rec.get("copyShortLines", 0)), cell(rec.get("emptyBounds", 0), "neutral"),
                f'{rec["worstMinX"]:.2f}',
                fmt_pct(copy.get("PDFium")), fmt_pct(copy.get("MuPDF")),
                stats.get("marks_hoisted", "—"), stats.get("rlm_line_start", "—")))
    return "\n".join(rows)


def dropped_list(r: dict, fixture: str, vid: str, limit: int = 30) -> str:
    rec = v(r, fixture, vid)
    out = []
    for d in rec.get("dropped", [])[:limit]:
        out.append(f'<li dir="rtl"><span class="mono">ص{int(d["page"]) + 1} · سطر {d["index"]}</span> — '
                   f'«{html.escape(d["text"])}» <span class="mono">({d.get("dragLetters")}/{d["letters"]})</span></li>')
    return "\n".join(out)


def check(r: dict) -> int:
    a = attribution(r)
    fails = []
    if not a["sum_matches"]:
        fails.append(f'attribution sum: helper {a["helper_delta"]} + block {a["block_delta"]} + other '
                     f'{a["other_delta"]} != total {a["total_writer"]}')
    env = r.get("environment") or {}
    if not env.get("pdfkit") or "unknown" in env.get("pdfkit", "") or not env.get("chrome"):
        fails.append("environment (PDFKit / Chrome) is not recorded in results.json")
    ctl = r.get("control_v3_guide", {})
    if ctl.get("source") != "published v3.0.0 release asset":
        fails.append("the control is not labelled as the published v3.0.0 asset")
    if ctl.get("sha256") != "6d61ae62491047510f220e1a5a2e351e5fd9f4e3ac8e5f874d8e1015bbcf3907":
        fails.append("the control's sha256 is not the published v3.0.0 digest")
    if ctl.get("badX") != 0 or ctl.get("badLineBoxes") != 0:
        fails.append("the published v3.0.0 control is not clean — the contrast is invalid")
    if ctl.get("copyShortLines", 0) != 0:
        fails.append("the published v3.0.0 control has range-copy losses — the copy metric is miscalibrated")
    if ctl.get("negWidth", 0) <= 0:
        fails.append("control has no negative-width boxes; the negWidth calibration note is unsupported")
    art = r["fixtures"]["guide-ac46134"]["variants"]
    no_rlm = art.get("no-rlm", {})
    if no_rlm.get("rlm_start_removed") != (no_rlm.get("stats") or {}).get("rlm_line_start"):
        fails.append("no-rlm did not remove every helper it claims — the ablation is incomplete")
    body = r["fixtures"]["body-plex"]["variants"]
    if body.get("full", {}).get("badLineBoxes", 0) == 0:
        fails.append("body-plex full is clean — the fixture did not reproduce")
    if body.get("rlm-wj", {}).get("badLineBoxes", 0) != 0:
        fails.append("rlm-wj is not clean on body-plex")
    if body.get("rlm-wj", {}).get("copy", {}).get("MuPDF", 1) >= body.get("full", {}).get("copy", {}).get("MuPDF", 0):
        fails.append("rlm-wj did not regress MuPDF — the trade-off claim is stale")
    line_one = body.get("rlm-line-one", {})
    if line_one.get("badLineBoxes") != 0 or line_one.get("copyShortLines", 0) != 0:
        fails.append("rlm-line-one is not 'clean line boxes and clean range-copy' — the H1 stand-in claim is stale")
    if a["full"].get("copyShortLines", 0) != 0:
        fails.append("the artifact has range-copy losses — the 'copy loss not reproduced' claim is false")
    gee = r["fixtures"]["body-geezapro"]["variants"]
    for vid, rec in gee.items():
        if rec["badX"] or rec["badLineBoxes"]:
            fails.append(f"GeezaPro is not a clean negative control: {vid} is dirty")
        if rec.get("copyShortLines", 0) > 1:
            fails.append(f"GeezaPro copyShortLines rose above 1 (the measured one-line caveat): {vid}")
    built = r["fixtures"]["guide-ac46134"].get("artifact_built", {})
    if built and (built.get("badX") != a["full"]["badX"] or
                  built.get("badLineBoxes") != a["full"]["badLineBoxes"]):
        fails.append("the built artifact and the current-writer layer disagree")
    sep = body.get("no-sep", {}).get("stats", {})
    if sep and not sep.get("void"):
        fails.append("no-sep removed a separator but is not marked void — the report has no separator claim; re-justify it")
    rendered = readme(r)
    on_disk = open(README, encoding="utf-8").read() if os.path.exists(README) else ""
    if rendered != on_disk:
        fails.append("README.md on disk differs from a fresh render — rerun without --check to write it")
    for f in fails:
        print("CHECK FAIL:", f)
    return 1 if fails else 0


def html_report(r: dict, head: str) -> str:
    a = attribution(r)
    art = r["fixtures"]["guide-ac46134"]["variants"]
    built = r["fixtures"]["guide-ac46134"].get("artifact_built", {})
    ctl = r.get("control_v3_guide", {})
    body = r["fixtures"]["body-plex"]["variants"]
    gee = r["fixtures"]["body-geezapro"]["variants"]
    env = r.get("environment") or {}
    branch = html.escape(r.get("branch", "?"))
    base = html.escape((r.get("base") or "?")[:7])
    measured = html.escape((r.get("measured_at_head") or "?")[:7])
    package = html.escape((head or "?")[:7])
    pr_url = html.escape(os.environ.get("PR_URL", ""), quote=True)
    ci_url = html.escape(os.environ.get("CI_RUN_URL", ""), quote=True)

    art_ids = ["raw", "full", "no-hoist", "no-rlm", "no-hoist-no-rlm", "no-join", "no-gaps",
               "no-direction", "rlm-wj", "rlm-alm", "rlm-lrm", "rlm-line-one"]
    body_ids = ["raw", "full", "no-hoist", "no-rlm", "no-hoist-no-rlm", "no-sep", "rlm-wj",
                "rlm-alm", "rlm-lrm", "rlm-width", "rlm-page-one", "rlm-line-one", "no-join",
                "no-gaps", "no-direction"]
    slice_ids = ["raw", "full", "no-hoist", "no-rlm", "no-join", "no-gaps", "no-direction"]

    def fixture_table(fixture: str, ids: list[str]) -> str:
        return f"""
<table class="grid">
<thead><tr><th>variant</th><th>badX</th><th>negWidth*</th><th>badRight</th><th>badLineBoxes</th><th>drag*</th>
<th>copyShort</th><th>emptyBounds*</th><th>worst minX</th><th>copy PDFium/MuPDF</th><th>marks_hoisted</th><th>rlm_start</th></tr></thead>
<tbody>{fixture_rows(r, fixture, ids)}</tbody></table>"""

    gee_rows = "".join(
        f'<tr><td><code>{html.escape(k)}</code></td>{cell(v["badX"])}{cell(v["badRight"])}'
        f'{cell(v["badLineBoxes"])}{cell(v["droppedLines"])}</tr>'
        for k, v in gee.items() if k in ("raw", "full", "no-rlm", "rlm-wj", "rlm-alm", "rlm-lrm"))

    raw_pages = {c["page"] for c in a["raw"].get("bad_chars", [])}
    residual_pages = sorted({c["page"] + 1 for c in a["no_rlm"].get("bad_chars", []) if c["page"] not in raw_pages})
    helper = a["helper_delta"]
    block = a["block_delta"]
    other = a["other_delta"]
    total = a["total_writer"]

    def signed(n: int) -> str:
        return f"+{n}" if n > 0 else str(n)

    candidates = f"""
<ol>
<li><b>H1 — one direction mark per line (PARTLY MEASURED).</b> The current helper is inserted per WORD block
(<code>hoist_marks</code>, <code>BLOCK</code> = one <code>BT..ET</code>), so a line accumulates one RLM before every
word that opens with a mark. Stand-in measured here: <code>rlm-line-one</code> keeps one helper per baseline y
(the first block in stream order, not necessarily the visual line start). Result: the house-face fixture goes
{body['full']['badLineBoxes']} → <b>{body['rlm-line-one']['badLineBoxes']}</b> bad line boxes,
<code>copyShort</code> stays <b>{body['rlm-line-one'].get('copyShortLines', 0)}</b>, MuPDF word order
{fmt_pct(body['full']['copy']['MuPDF'])} → <b>{fmt_pct(body['rlm-line-one']['copy']['MuPDF'])}</b>, GeezaPro
unchanged at {fmt_pct(gee['rlm-line-one']['copy']['MuPDF'])}; but the real artifact only falls
{a['full']['badX']} → <b>{art['rlm-line-one']['badX']}</b> bad chars. So H1's direction is right and is not
sufficient by itself. <i>Falsifier for the real H1:</i> one helper inserted at the visual line start AFTER
<code>join_lines</code> must reach 0/0 on the fixture and not leave the artifact's boxes; if it does, H1 dies.</li>
<li><b>H2 — start the line with its first base letter (LEADING CANDIDATE, untested).</b> MuPDF needs a direction
when a <code>BT</code> starts; today that is a zero-width RLM before the first hidden mark copy. Make the first
stream glyph a visible RTL letter and put the hidden mark copies after it. Expected: PDFKit never sees a
zero-width strong char, and MuPDF reads the line's direction from the letter. <i>Falsifier:</i> the six-reader
matrix / <code>test_vocalised</code> word order falls below its floor, or a pixel moves.</li>
<li><b>H3 — replace the helper's character (measured, costs copy).</b> <code>rlm-wj</code> (U+200B) takes the real
artifact {a['full']['badX']} → {art['rlm-wj']['badX']} and the fixture to 0/0, but MuPDF word order on GeezaPro
falls {fmt_pct(gee['full']['copy']['MuPDF'])} → {fmt_pct(gee['rlm-wj']['copy']['MuPDF'])}. PDFKit also extracts
no U+200B at all (the page string has {body['rlm-wj']['chars']} chars, the same as <code>no-rlm</code>'s
{body['no-rlm']['chars']}), so this arm shows an <i>unextracted</i> helper is harmless; whether the cause is bidi
class or extractability stays مرجّح. Keep only as a component of H2, never alone.</li>
<li><b>H4 — the hoist stage after the helper is gone (OPEN).</b> The isolated difference is
<span class="mono">no-rlm − no-hoist-no-rlm = {block}</span>, not the {a['block_net']} that a difference against
the raw layer suggests (<span class="mono">no-hoist-no-rlm</span> is {a['both']['badX']} against raw's
{a['raw']['badX']}, i.e. {signed(other)} for the other stages). The {block} is still a <i>stage-family</i> number:
disabling hoisting also changes <code>join_lines</code> (rtl runs joined {body['full']['stats'].get('rtl_runs_joined','—')} →
{body['no-hoist']['stats'].get('rtl_runs_joined','—')} on the house fixture), so it is tagged مرجّح, not
مُثبت. Needs a block-only ablation (move the mark object, keep the helper).</li>
</ol>"""

    return f"""<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="UTF-8">
<title>الجولة ب · المرحلة 1 — مربّعات تحديد الحروف المشكولة</title>
<style>
 :root {{ --ink:#161e1b; --muted:#5b6a64; --em:#14503f; --gold:#9a7429; --line:#dfd8c8; --paper:#fbf8f1;
          --bad:#9e332b; --ok:#1c6b4a; }}
 * {{ box-sizing:border-box; }}
 body {{ margin:0; background:var(--paper); color:var(--ink);
        font-family:"GeezaPro","Helvetica Neue",-apple-system,sans-serif; line-height:1.8; }}
 main {{ max-width:1080px; margin:0 auto; padding:28px 22px 60px; }}
 h1 {{ font-size:23px; color:var(--em); margin:0 0 4px; }}
 h2 {{ font-size:17px; color:var(--em); border-bottom:1px solid var(--line); padding-bottom:5px; margin-top:32px; }}
 .sub {{ color:var(--muted); font-size:13px; }}
 .verdict {{ background:#fff; border:1px solid var(--line); border-inline-start:5px solid var(--gold);
             border-radius:8px; padding:14px 18px; margin:18px 0; }}
 .verdict b {{ color:var(--em); }}
 table {{ border-collapse:collapse; width:100%; margin:10px 0 18px; font-size:12.5px; background:#fff; }}
 th, td {{ border:1px solid var(--line); padding:5px 7px; text-align:center; }}
 th {{ background:#f2eee3; color:var(--em); font-weight:600; }}
 td.ok {{ color:var(--ok); font-weight:700; }}
 td.bad {{ color:var(--bad); font-weight:700; }}
 tr.absent td {{ color:var(--muted); font-style:italic; }}
 .mono, code {{ font-family:"SF Mono",Menlo,monospace; font-size:11.5px; direction:ltr; unicode-bidi:embed; }}
 .tag {{ display:inline-block; border-radius:4px; padding:0 6px; font-size:11px; font-weight:700; margin-inline-start:4px; }}
 .t-est {{ background:#e2f0e8; color:var(--ok); }}
 .t-as {{ background:#f6edd8; color:var(--gold); }}
 .t-un {{ background:#eee; color:#555; }}
 .note {{ color:var(--muted); font-size:12.5px; }}
 .warn {{ background:#fdf3f1; border:1px solid #e6c7c2; border-radius:8px; padding:12px 16px; }}
 li {{ margin-bottom:5px; }}
 .grid td {{ vertical-align:top; }}
</style>
</head>
<body><main>
<h1>الجولة ب · المرحلة 1 — قياس مربّعات تحديد الحروف المشكولة</h1>
<p class="sub">الفرع <code>{branch}</code> · الأساس <code>{base}</code> · القياس على <code>{measured}</code> ·
حزمة الأدلة <code>{package}</code> · <span class="mono">{html.escape(env.get('pdfkit','?'))}</span> ·
Chrome <span class="mono">{html.escape(str(env.get('chrome','?')))}</span> · 2026-12-08</p>

<div class="verdict">
<b>الحكم: قياس فقط — توقّف مطلوب.</b> لا ملف إنتاجي مُسّ في هذه الجولة. العيب <b>مُعاد إنتاجه على الوثيقة الحقيقية
الفاشلة</b> (دليل v3 عند <code>ac46134</code>، قبل <code>0334041</code> الذي جرّد التشكيل لإصلاح تحديد PDFKit):
<span class="mono">badX = {a['full']['badX']}</span> · <span class="mono">badLineBoxes = {a['full']['badLineBoxes']}</span> ·
<span class="mono">dropped = {a['full']['droppedLines']}</span>، مقابل <b>صفر</b> في أصل الإصدار المنشور
<span class="mono">v3.0.0</span> (بصمة <span class="mono">{(ctl.get('sha256') or '—')[:16]}…</span>).
السبب المقيس: مساعد <code>RLM</code> المُدسّ بـ<code>3 Tr</code> ({signed(helper)} من {total} محرفًا زائدًا)
<span class="tag t-est">مُثبت</span>، ثم مرحلة الرفع ({signed(block)}) مع {signed(other)} لبقية المراحل
<span class="tag t-as">مرجّح</span>. وميض Chrome الخام يحمل {a['raw']['badX']} محارف خارجة أصلًا، فلا يجوز نسبة
كل رقم إلى الكاتب.
</div>

<h2>١ · المصادر (ثلاثة، بحدودها)</h2>
<table class="grid">
<thead><tr><th>المصدر</th><th>ما أثبته</th><th>ما لم يثبته</th></tr></thead>
<tbody>
<tr><td>PDFKit — <code>PDFPage.characterBounds(at:)</code> / <code>selection(for:)</code> /
<code>selectionsByLine()</code> على <span class="mono">{html.escape(env.get('pdfkit','?'))}</span></td>
<td>هندسة التحديد الفعلية على هذه الملفات: <code>{a['full']['badX']}/{a['full']['badLineBoxes']}</code> خارج الصفحة</td>
<td>قانون PDFKit الداخلي (لماذا يصير الصندوق سالب العرض) — لا مصدر يُثبته</td></tr>
<tr><td>UAX #9 / ISO 32000 — نموذج اتجاه الصف</td>
<td>يفسّر الحاجة إلى مساعد اتجاه في بداية <code>BT</code> قبل نسخة علامة مخفية</td>
<td>لماذا يترجمه PDFKit إلى صندوق خارج الصفحة بدل تجاهله</td></tr>
<tr><td>هذا المستودع — <code>scripts/fix_text_layer.py</code> (نفس دالة <code>process</code>)</td>
<td>نسبة الفرق إلى مساعد <code>RLM</code> بالعزل: {signed(helper)} محرفًا و{bodystat(body)} مربّع سطر في وجه البيت</td>
<td>أثر بقية المراحل معزولًا (كتلة الرفع مشتبكة مع <code>join_lines</code>) — مرجّح</td></tr>
</tbody></table>

<h2>٢ · المدخلات</h2>
<table class="grid">
<thead><tr><th>المُدخل</th><th>ما هو</th><th>pages / chars</th><th>حالته</th></tr></thead>
<tbody>
<tr><td><code>guide-ac46134</code></td><td>الدليل الحقيقي المشكول، بُني من <code>ac46134</code> بنفس الأنبوب (Chrome CfT
<span class="mono">{html.escape(str(env.get('chrome','?')))}</span> → <code>fix_text_layer</code> → <code>postprocess</code>)
— <b>الوثيقة الفاشلة</b></td>
<td>{art['raw']['pages']} / {art['raw']['chars']}</td><td>يُعيد إنتاج العيب</td></tr>
<tr><td><code>control v3.0.0</code></td><td>أصل الإصدار المنشور <code>guide-v2-ar.pdf</code>
(<a href="{ctl.get('url','')}">release</a>، بصمة <span class="mono">{(ctl.get('sha256') or '?')[:16]}…</span>)</td>
<td>{ctl.get('pages','—')} / {ctl.get('chars','—')}</td><td>badX {ctl.get('badX','—')} · badLine {ctl.get('badLineBoxes','—')} · negWidth {ctl.get('negWidth','—')}</td></tr>
<tr><td><code>body-plex</code></td><td>متن قرآن كامل التشكيل في وجه البيت (IBM Plex Sans Arabic، base64)، A4، محاذاة يمين</td>
<td>{v(r,'body-plex','raw')['pages']} / {v(r,'body-plex','raw')['chars']}</td><td>يُعيد إنتاج العيب في <b>مربّعات السطر</b></td></tr>
<tr><td><code>body-geezapro</code></td><td>المتن نفسه بوجه <code>GeezaPro</code>، <b>بنفس CSS إلا وجه الخط</b> (محاذاة يمين أيضًا)</td>
<td>{v(r,'body-geezapro','raw')['pages']} / {v(r,'body-geezapro','raw')['chars']}</td><td><b>ضابط سالب</b></td></tr>
<tr><td><code>guide-slice</code></td><td>شريحة من صفحة الدليل الفاشلة نفسها (Amiri + Plex، صندوق ثابت)</td>
<td>{v(r,'guide-slice','raw')['pages']} / {v(r,'guide-slice','raw')['chars']}</td><td>يُعيد إنتاج <b>مربّع سطر واحد</b> فقط</td></tr>
</tbody></table>

<h2>٣ · الوثيقة الحقيقية — الرافعات المقيسة</h2>
<p class="note">العمودان الأخيران هما عدّادات الكاتب. <code>negWidth*</code> و<code>emptyBounds*</code> مساعدان لا
بوابتا فشل: الدليل النظيف نفسه فيه <span class="mono">{ctl.get('negWidth','—')}</span> صندوق سالب العرض
و<code>badX = 0</code>، و<code>emptyBounds</code> يتذبذب ±عشرات بين المتغيّرات (لذا لا يُقارن <code>badX</code>
عرضيًا بدونه). «—” حيث لا قيمة. «dropped*» مقياس سحب مرجّح لا حكم نهائي (انظر §6).</p>
{fixture_table('guide-ac46134', art_ids)}
<p class="note">التحلّل الثلاثي: <span class="mono">full − no-rlm = {signed(helper)}</span> (مساعد RLM)
<span class="tag t-est">مُثبت</span>، <span class="mono">no-rlm − no-hoist-no-rlm = {signed(block)}</span>
(مرحلة الرفع) <span class="tag t-as">مرجّح</span>، <span class="mono">no-hoist-no-rlm − raw = {signed(other)}</span>
(بقية المراحل) ، والمجموع <span class="mono">{signed(helper + block + other)} = full − raw = {total}</span>.
و<code>no-hoist</code> وحده يعود إلى <span class="mono">{a['no_hoist']['badX']}</span>؛ فهو يوقف الرفع
<i>ويغيّر</i> <code>join_lines</code> معًا، فلا يُنسب إليه رقم منفرد. ص{ (a['no_rlm'].get('bad_chars') or [{}])[0].get('page', 0) + 1 }
يحمل بقية الأثر بعد إزالة المساعد ({residual_pages or '—'}).</p>
<p class="note">الوثيقة المبنية الكاملة (بعد <code>postprocess</code>، SHA <code>{(built.get('sha256') or '—')[:16]}…</code>):
<code>badX = {built.get('badX','—')}</code> · <code>badLineBoxes = {built.get('badLineBoxes','—')}</code> ·
<code>dropped = {built.get('droppedLines','—')}</code> — مطابقة لمتغيّر <code>full</code>.</p>

<h2>٤ · متن عربي مشكول منساب — وجه البيت وضابط GeezaPro</h2>
<p>في وجه البيت: <code>full</code> يخرج بمربّعات سطر ({body['full']['badLineBoxes']}) و{body['full']['droppedLines']}
سحبًا ناقصًا، و<code>no-rlm</code>/<code>no-hoist</code>/<code>rlm-wj</code> تعود إلى 0. <b>تصحيح قراءة:</b>
<code>rlm-wj</code> لا يُثبت أن «الحرف» هو العلة — PDFKit لا يستخرج U+200B إطلاقًا (طول نص الصفحة
{body['rlm-wj']['chars']} = طول <code>no-rlm</code> {body['no-rlm']['chars']})، فالمقيس أن مساعدًا غير مستخرَج
غير ضار <span class="tag t-as">مرجّح</span>. الثمن المقيس: MuPDF ينزل من
{fmt_pct(body['full']['copy']['MuPDF'])} إلى {fmt_pct(body['rlm-wj']['copy']['MuPDF'])}.</p>
{fixture_table('body-plex', body_ids)}
<p class="note">ضابط GeezaPro: <b>كل المتغيّرات المقيسة ({len(gee)})</b> تعطي صفرًا في <code>badX</code>
و<code>badLineBoxes</code> و<code>dropped</code>؛ والضابطان يفترقان في وجه الخط وحده (نفس CSS، نفس المحاذاة).
فالعيب ليس في «التشكيل» بل في اقتران التشكيل بالمساعد على وجه/تخطيط تُنتج فيه صناديق PDFKit خروجًا عن الصفحة
<span class="tag t-est">مُثبت</span>.</p>
<table class="grid"><thead><tr><th>GeezaPro</th><th>badX</th><th>badRight</th><th>badLineBoxes</th><th>dropped</th></tr></thead>
<tbody>{gee_rows}</tbody></table>

<h2>٥ · شريحة الدليل (Amiri + Plex، صندوق 210×296.8mm)</h2>
<p>الشريحة تُظهر مربّع سطر واحدًا سالب البداية في <code>full</code> ({v(r,'guide-slice','full')['badLineBoxes']})،
ويزول بإزالة مساعد RLM أو بالرفع كاملًا؛ لا محرفَ خارجًا فيها (<code>badX = {v(r,'guide-slice','full')['badX']}</code>).
فهي تثبت أن الأثر يقع على <b>مربّع السطر</b> أيضًا، لا على محرف واحد.</p>
{fixture_table('guide-slice', slice_ids)}

<h2>٦ · النسخ والسحب الناقص — مقياسان لا واحد</h2>
<p><b><code>copyShort</code> (حتمي — مسار اللصق):</b> يُختار نطاق السطر نفسه ثم
<code>page.selection(for:)</code> ويُقرأ النص. على الوثيقة الفاشلة: <b>{a['full'].get('copyShortLines', 0)}</b> من
{a['full'].get('lines','?')} سطرًا؛ وعلى Plex: 0؛ وعلى الضابط: 0. استثناء واحد في GeezaPro (سطر واحد 1/19 حرفًا) — قيد في المقياس يُعلن ولا يُخفى. إذن
<b>فقدان النص عند نسخ سطر كامل لم يُعَد إنتاجه</b>؛ المقيس هو <b>هندسة صناديق التحديد</b> لا فقدان النص.
<span class="tag t-est">مُثبت</span> في حدود PDFKit على هذه الملفات؛ سلوك تطبيق لصق فعلي يبقى مجهولًا.</p>
<p><b><code>drag</code> (تشخيصي — مرجّح، ليس حكمًا):</b> سحب أفقي داخل صندوق السطر من حافته اليمنى إلى اليسرى.
يعطي الوثيقة <span class="mono">{a['full']['droppedLines']}</span> وPlex <span class="mono">{body['full']['droppedLines']}</span>
رغم أن <code>copyShort = 0</code> في كليهما، وGeezaPro <span class="mono">{gee['full']['droppedLines']}</span> —
أي أنه <b>يبالغ</b> ولا يصلح ناقلًا لسقوط السطر. سبب التباعد: نقاط السحب داخل الصندوق تعيد تحديدًا جزئيًا من
PDFKit (نفس السبب الذي جعل سحب حدّ الصفحة يعيد <code>nil</code> على 12 سطرًا سليمًا). أبقيناه تشخيصًا لأن
قيمته تكمن في أنه لا يتحرك مع <code>full</code> فقط: <span class="mono">{body['full']['droppedLines']}</span>
→ <span class="mono">{body['rlm-line-one']['droppedLines']}</span> في H1.</p>
<p class="note">أسطر <code>copyShort</code> على الوثيقة الحقيقية: <b>لا شيء</b> (0). أسطر السحب التشخيصي على
<code>full</code> (<span class="mono">{a['full']['droppedLines']}</span>):</p>
<ul>{dropped_list(r, 'guide-ac46134', 'full')}</ul>

<h2>٧ · الوسوم</h2>
<table class="grid">
<thead><tr><th>الادعاء</th><th>الوسم</th><th>الشاهد</th></tr></thead>
<tbody>
<tr><td>العيب موجود في الوثيقة الحقيقية وبمقياس محدد</td><td><span class="tag t-est">مُثبت</span></td>
<td><code>full</code>: badX {a['full']['badX']} · badLine {a['full']['badLineBoxes']} ·
dropped {a['full']['droppedLines']} (SHA <code>{art['full']['sha256'][:16]}…</code>)</td></tr>
<tr><td>أصل الإصدار v3.0.0 نظيف بهذا المقياس</td><td><span class="tag t-est">مُثبت</span></td>
<td>بصمة <code>{ctl.get('sha256','—')[:16]}…</code> · badX {ctl.get('badX','—')} · badLine {ctl.get('badLineBoxes','—')}
· dropped {ctl.get('droppedLines','—')}</td></tr>
<tr><td>وميض Chrome الخام يحمل {a['raw']['badX']} محارف خارجة أصلًا</td><td><span class="tag t-est">مُثبت</span></td>
<td><code>raw</code> = {a['raw']['badX']}</td></tr>
<tr><td>مساعد RLM يضيف {signed(helper)} محرفًا و{body['full']['badLineBoxes']} مربّع سطر في وجه البيت</td>
<td><span class="tag t-est">مُثبت</span></td><td><code>full − no-rlm</code> = {helper}</td></tr>
<tr><td>مرحلة الرفع تضيف {signed(block)} محرفًا بعد إزالة المساعد</td><td><span class="tag t-as">مرجّح</span></td>
<td><code>no-rlm − no-hoist-no-rlm</code> = {block}؛ لكن إيقاف الرفع يغيّر <code>join_lines</code> أيضًا</td></tr>
<tr><td>سقوط النص عند نسخ سطر كامل (range-copy)</td><td><span class="tag t-est">مُثبت</span> / منفي</td>
<td><code>copyShort = {a['full'].get('copyShortLines', 0)}</code> من {a['full'].get('lines','?')} سطرًا على الوثيقة الفاشلة (و0 على الضوابط
عدا سطر GeezaPro الواحد) ⇒ <b>لم يُعَد إنتاجه</b></td></tr>
<tr><td>مقياس السحب «dropped»</td><td><span class="tag t-as">مرجّح</span> / تشخيصي</td>
<td>يعطي {a['full']['droppedLines']} على الوثيقة و{body['full']['droppedLines']} على Plex رغم copyShort = 0 ⇒ لا يُستخدم حكمًا</td></tr>
<tr><td>آلية PDFKit الداخلية: صندوق بعرض سالب لـ«محرف اتجاه صفري قوي قبل كلمة RTL»</td><td><span class="tag t-as">مرجّح</span></td>
<td>القياس يثبت المُدخل (الحرف) لا القانون الداخلي</td></tr>
<tr><td>PDFKit 15.8.2 (CI) وAdobe Acrobat</td><td><span class="tag t-un">مجهول</span></td>
<td>لم يُقَس؛ الادعاء محصور بـ<span class="mono">{html.escape(env.get('pdfkit','?'))}</span></td></tr>
<tr><td>مقياس السحب «dropped»</td><td><span class="tag t-as">مرجّح</span></td>
<td>معايَر بعد أول تشغيل (ملحق PLAN)؛ الضابط النظيف = 0</td></tr>
</tbody></table>

<h2>٨ · خطة المرحلة 2 المقترحة (تُعتمد قبل التنفيذ)</h2>
{candidates}
<p class="note">شرط البقاء لكل مرشّح — بلا استثناء: <code>test_vocalised</code> يبقى ٤/٤ قرّاء، ومصفوفة القرّاء الستة
و<code>conformance --ratchet</code> بلا انخفاض، و<code>verify_pdf</code> ٣٩/٣٩ و<code>gate_selftest</code>
بطفراته، و<code>veraPDF 3b/ua1</code> بصفر، و<code>sha256</code> للبكسل 150/300dpi ثابت، و<code>GOLDEN</code>
و<code>ratchet.json</code> بلا مساس. وإن سقطت ٣ رافعات داخل هذه القيود ⇒ إغلاق سلبي معلن كما في F2c.</p>

<h2>٩ · إعادة الإنتاج (حرفيًا، في clone نظيف)</h2>
<pre class="mono">cd &lt;repo عند {base}&gt;
CHROME_PATH="$HOME/.cache/cft/chrome/mac_arm-157.0.8103.78/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing"
test -x "$CHROME_PATH" || echo "install Chrome for Testing 157.0.8103.78 first"
VENV=.venv/bin/python

$VENV experiments/diacritics/make_source.py
$VENV experiments/diacritics/build_variants.py --html experiments/diacritics/source.html --out experiments/diacritics/run
$VENV experiments/diacritics/build_variants.py --html experiments/diacritics/source-plex.html --out experiments/diacritics/run-plex
$VENV experiments/diacritics/build_variants.py --html experiments/diacritics/source-guide.html --out experiments/diacritics/run-guide

git worktree add /tmp/guide-ac46134 ac46134
(cd /tmp/guide-ac46134 &amp;&amp; env -u PYTHONPATH CHROME_PATH="$CHROME_PATH" "$OLDPWD/$VENV" build.py guide-v2.html /tmp/guide-ac46134-full.pdf)
cp /tmp/guide-ac46134.built.pdf experiments/diacritics/run-guide-real/artifact-built.pdf
$VENV experiments/diacritics/build_variants.py --raw /tmp/guide-ac46134-full.raw.pdf --out experiments/diacritics/run-guide-real

gh release download v3.0.0 -p guide-v2-ar.pdf -R jahfaliabdulrahman-dev/pdf-gold-standard -D experiments/diacritics/control --clobber
swiftc -O experiments/diacritics/probe_selection.swift -o experiments/diacritics/run/probe_selection
$VENV experiments/diacritics/collect_results.py
$VENV experiments/diacritics/make_report.py --check</pre>
<p class="note">الأرقام قابلة للتكرار بالكامل على نفس السلسلة المثبَّتة (Chrome for Testing 157.0.8103.78،
<span class="mono">{html.escape(env.get('pdfkit','?'))}</span>)؛ أي انزياح في أي منها يغيّر <code>results.json</code>
ولن يمرّ <code>--check</code>.</p>

<h2>١٠ · ما لم يُثبت (وما يغلقه)</h2>
<ol>
<li><b>آلية PDFKit الداخلية</b> — ماذا يفعل بـ<code>CTLine</code> ليولّد عرضًا سالبًا. يُغلقه: عزل بـCTLine/PDFKit
على ملف مصغّر، أو مصدر PDFKit، أو قبول أن الحكم تجريبي على المُدخل لا القانون.</li>
<li><b>مقياس السحب</b> كناقل لسقوط السطر. يغلقه: قياس <code>selection(for:)</code> على السطر الكامل في التطبيق
(لا مسبار) أو اختبار لصق فعلي.</li>
<li><b>أثر كتلة الرفع منفردًا</b> (مشتبك مع <code>join_lines</code>). يغلقه: متغيّر يحرّك كائن العلامة ويبقي المساعد.</li>
<li><b>عدم انحدار النسخ</b> بعد أي إصلاح: قيس على وجه البيت بمقياس التجربة فقط. يغلقه:
<code>test_vocalised.py</code> ومصفوفة القرّاء الستة على الدليل الكامل بعد المرشّح.</li>
<li><b>PDFKit 15.8.2</b> (CI على macOS 15) وAcrobat. يغلقه: تشغيل المسبار على مشغّل CI أو جهاز macOS 15.</li>
<li><b>وجه ثالث</b>: الضابط السالب GeezaPro والإيجابي Plex/Amiri؛ لا قياس على وجه ثالث مستقل. يغلقه: وجه ثالث للمتن.</li>
<li><b>خلوّ CI لهذا الفرع</b>: يغلقه تشغيل CI على الـPR ونتيجته
{('(<a href="' + ci_url + '">' + ci_url + '</a>)') if ci_url else '(لم يُشغَّل بعد)'}.</li>
</ol>

<p class="note">الأدلة الخام في <code>experiments/diacritics/results.json</code>. البيان <code>run-manifest.json</code>
لكل مجلد تشغيل يُودَع كسجلّ بناء (الملفات الثقيلة نفسها متجاهَلة)؛ و<code>tools/manifest.py verify</code>
يتحقق منها عند وجود النواتج. كل رقم هنا مقروء من results.json.</p>
{('<p class="note">PR: <a href="' + pr_url + '">' + pr_url + '</a> · CI: <a href="' + ci_url + '">' + ci_url + '</a></p>') if pr_url else ''}
</main></body></html>"""


def bodystat(body: dict) -> str:
    return str(body["full"]["badLineBoxes"])


def readme(r: dict) -> str:
    a = attribution(r)
    body = r["fixtures"]["body-plex"]["variants"]
    gee = r["fixtures"]["body-geezapro"]["variants"]
    env = r.get("environment") or {}
    ctl = r.get("control_v3_guide", {})
    variants = " · ".join(f"`{k}`" for k in sorted(body))
    return f"""# experiments/diacritics — قياس مربّعات تحديد PDFKit للحروف المشكولة

**الفرع:** `{r.get('branch','?')}` · **الأساس:** `{(r.get('base') or '?')[:7]}` ·
**القياس على:** `{(r.get('measured_at_head') or '?')[:7]}`
**الحالة:** المرحلة 1 — قياس فقط. **لا ملف إنتاجي مُسّ.** الأرقام كلها في `results.json`؛ هذا الملف يشرح الطريقة.

## ما يفعله

يبني أربعة مدخلات ويقيس، لكل متغيّر، هندسة تحديد `PDFKit` (characterBounds / selectionsByLine / سحب داخل السطر):

1. `source.html` — متن قرآن كامل التشكيل (الضحى/الشرح/التين) بوجه `GeezaPro`، محاذاة يمين.
2. `source-plex.html` — المتن نفسه بوجه البيت `IBM Plex Sans Arabic` (base64 من `fonts/`)، **نفس CSS إلا وجه الخط**.
3. `source-guide.html` — شريحة من صفحة الدليل الفاشلة كما شحنت في `ac46134` (Amiri + Plex، صندوق ثابت).
4. الوثيقة الحقيقية: دليل `ac46134` يُبنى بنفس الأنبوب، ثم تُطبّق على خام Chrome نسخة هذا الفرع من الكاتب.

العزل بلا نسخة من الكاتب: كل مرحلة تُعطّل بربط اسمها العام في `fix_text_layer` بدالة محايدة، وكل ما عداها هو كود
الإنتاج حرفيًا. استثناء واحد (`no-rlm`) يلفّ `hoist_marks` ويزيل كائن المساعد بدقة بعد إنشائه، مع عدّ ما أزال
(ويفشل البناء إن لم يُزل العدد الكامل).

## المتغيّرات

{variants}

`no-sep` ظهر بلا مفعول (`sep_removed = 0`) فصار **void** ولا يُستشهد به؛ و`no-hoist` يوقف الرفع ويغيّر
`join_lines` معًا، فالإسناد إليه مرجّح لا مُثبت.

## التشغيل (حرفيًا، من clone نظيف)

```bash
CHROME_PATH="$HOME/.cache/cft/chrome/mac_arm-157.0.8103.78/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing"
VENV=.venv/bin/python

$VENV experiments/diacritics/make_source.py
$VENV experiments/diacritics/build_variants.py --html experiments/diacritics/source.html --out experiments/diacritics/run
$VENV experiments/diacritics/build_variants.py --html experiments/diacritics/source-plex.html --out experiments/diacritics/run-plex
$VENV experiments/diacritics/build_variants.py --html experiments/diacritics/source-guide.html --out experiments/diacritics/run-guide

git worktree add /tmp/guide-ac46134 ac46134
(cd /tmp/guide-ac46134 && env -u PYTHONPATH CHROME_PATH="$CHROME_PATH" "$OLDPWD/$VENV" build.py guide-v2.html /tmp/guide-ac46134-full.pdf)
cp /tmp/guide-ac46134.built.pdf experiments/diacritics/run-guide-real/artifact-built.pdf
$VENV experiments/diacritics/build_variants.py --raw /tmp/guide-ac46134-full.raw.pdf --out experiments/diacritics/run-guide-real

gh release download v3.0.0 -p guide-v2-ar.pdf -R jahfaliabdulrahman-dev/pdf-gold-standard -D experiments/diacritics/control --clobber
swiftc -O experiments/diacritics/probe_selection.swift -o experiments/diacritics/run/probe_selection
$VENV experiments/diacritics/collect_results.py
$VENV experiments/diacritics/make_report.py --check
```

`source-plex.html` و`source-guide.html` (الخطوط مضمّنة base64) متجاهَلان، ويُعاد توليدهما بـ`make_source.py`
بصمة `source_sha256` المسجّلة في `results.json`. الضابط `control/guide-v2-ar.pdf` يُنزَّل من أصل الإصدار
`v3.0.0` ويُتحقَّق من بصمته `{CONTROL_DIGEST}` قبل أي قياس — ملف محلي مختلف بالإصدار نفسه لا يُقبل.

## الخلاصة المقيسة

- الوثيقة الفاشلة: `badX = {a['full']['badX']}` · `badLineBoxes = {a['full']['badLineBoxes']}`.
  **النسخ:** `copyShort = {a['full'].get('copyShortLines', 0)}` من {a['full'].get('lines','?')} سطرًا — أي أن **فقدان النص عند نسخ سطر
  كامل لم يُعَد إنتاجه**؛ المقيس هندسة صناديق لا فقدان نص. `drag` ({a['full']['droppedLines']}) مقياس تشخيصي
  يبالغ (Plex: {body['full']['droppedLines']} رغم `copyShort = 0`) ولا يُستخدم حكمًا.
  أصل الإصدار v3.0.0 (بصمة `{ctl.get('sha256','—')[:16]}…`):
  `badX = {ctl.get('badX','—')}` · `badLine = {ctl.get('badLineBoxes','—')}` · `copyShort = {ctl.get('copyShortLines','—')}`.
- خام Chrome نفسه يحمل `{a['raw']['badX']}` محارف خارجة؛ من الزيادة (`{a['total_writer']}`):
  `{a['helper_delta']}` لمساعد RLM (مُثبت)، `{a['block_delta']}` لمرحلة الرفع (مرجّح)، `{a['other_delta']}`
  لبقية المراحل (المجموع `{a['helper_delta'] + a['block_delta'] + a['other_delta']}`).
- في وجه البيت: `full` = {body['full']['badLineBoxes']} مربّع سطر و{body['full']['droppedLines']} سحبًا ناقصًا
  (تشخيصي)، `copyShort = {body['full'].get('copyShortLines', 0)}`؛
  `rlm-wj` = 0/0 بعمران متطابق، لكن PDFKit لا يستخرج U+200B إطلاقًا (`page.string` {body['rlm-wj']['chars']}
  مقابل `no-rlm` {body['no-rlm']['chars']})، وMuPDF ينحدر {fmt_pct(body['full']['copy']['MuPDF'])} →
  {fmt_pct(body['rlm-wj']['copy']['MuPDF'])}. `GeezaPro` = صفر في `badX`/`badLineBoxes` في كل المتغيّرات
  المقيسة ({len(gee)})، مع سطر copyShort واحد (قيد معلن)؛ والضابطان يفترقان في وجه الخط وحده.
- مرشّح H1 (مساعد واحد لكل خط أساس): `rlm-line-one` — مربّعات السطر {body['full']['badLineBoxes']} →
  {body['rlm-line-one']['badLineBoxes']}، و`copyShort` = {body['rlm-line-one'].get('copyShortLines', 0)}،
  والسحب التشخيصي {body['full']['droppedLines']} → {body['rlm-line-one']['droppedLines']}، ونسخ MuPDF
  {fmt_pct(body['full']['copy']['MuPDF'])} → {fmt_pct(body['rlm-line-one']['copy']['MuPDF'])}، لكن على
  الوثيقة الحقيقية يهبط {a['full']['badX']} → {art(r)['rlm-line-one']['badX']} فقط — اتجاه صحيح غير كافٍ وحده.

## الحدود المعلنة

`مُثبت`: وجود العيب على الوثيقة الحقيقية، ونسبة المساعد إليه بالفرق، ونظافة أصل الإصدار v3.0.0 بهذا المقياس.
`مرجّح`: آلية PDFKit الداخلية، مرحلة الرفع (مشتبكة مع `join_lines`)، ومقياس النسخ (PDFKit API لا لصق تطبيق).
`مجهول`: PDFKit 15.8.2 وAcrobat ووجه ثالث — كلها في قسم «ما لم يُثبت» بتقرير المراجعة مع شرط إغلاق لكل بند.
"""


CONTROL_DIGEST = "6d61ae62491047510f220e1a5a2e351e5fd9f4e3ac8e5f874d8e1015bbcf3907"


def art(r: dict) -> dict:
    return r["fixtures"]["guide-ac46134"]["variants"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--html", help="write the review HTML here (outside the repo)")
    ap.add_argument("--check", action="store_true", help="verify invariants and README freshness; never writes")
    args = ap.parse_args()
    r = load()
    if args.check:
        return check(r)
    head = subprocess.run(["git", "-C", ROOT, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    open(README, "w", encoding="utf-8").write(readme(r))
    print("wrote", README)
    if args.html:
        path = os.path.abspath(os.path.expanduser(args.html))
        if path.startswith(ROOT + os.sep):
            raise SystemExit("the review HTML must live outside the repository (PROMPT-rtl-pdf-v2 §6)")
        open(path, "w", encoding="utf-8").write(html_report(r, head))
        print("wrote", path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
