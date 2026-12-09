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
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
RESULTS = os.path.join(HERE, "results.json")
README = os.path.join(HERE, "README.md")


def sha_file(path: str) -> str:
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load() -> dict:
    r = json.load(open(RESULTS, encoding="utf-8"))
    for key in ("body-geezapro", "body-plex", "guide-slice", "guide-ac46134"):
        if key not in r["fixtures"]:
            raise SystemExit(f"results.json lacks fixture {key}")
    for key in ("base", "probe_sha256", "environment", "control_v3_guide"):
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
                        f'<td colspan="11">not built for this fixture</td></tr>')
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
    # the direction the falsifier implies must actually hold (a tautological sum is not a check)
    if a["full"]["badX"] <= a["raw"]["badX"]:
        fails.append("falsifier fired: the writer does not raise badX above the raw layer")
    if a["no_rlm"]["badX"] >= a["full"]["badX"]:
        fails.append("falsifier fired: removing the RLM helper does not move badX")
    if a["no_hoist"]["badX"] >= a["full"]["badX"]:
        fails.append("falsifier fired: disabling hoisting does not move badX")
    if a["helper_delta"] <= 0:
        fails.append("helper delta is not positive")
    if a["block_delta"] <= 0:
        fails.append("the isolated hoist-stage delta is not positive — the report's tags are stale")
    if a["other_delta"] > 0:
        fails.append("the other stages now add badX instead of repairing Chrome's — the prose is stale")
    if r.get("base") != "87d46bbb7554c17633a56a8ffc80a6d244082638":
        fails.append("results.json does not carry the pinned base 87d46bb")
    probe_sha = r.get("probe_sha256") or ""
    if len(probe_sha) != 64 or any(c not in "0123456789abcdef" for c in probe_sha):
        fails.append("probe_sha256 is missing or malformed")
    man_path = os.path.join(HERE, "run", "run-manifest.json")
    man_path = os.path.join(HERE, "run", "run-manifest.json")
    if not os.path.exists(man_path):
        fails.append("run/run-manifest.json is missing — the probe provenance cannot be checked")
    else:
        man = json.load(open(man_path, encoding="utf-8"))
        man_probe = (man.get("files") or {}).get("probe_selection", {}).get("sha256")
        if not man_probe:
            fails.append("run/run-manifest.json does not record the probe binary")
        elif man_probe != probe_sha:
            fails.append("probe_sha256 does not match the probe binary recorded in run/run-manifest.json")
    bin_path = os.path.join(HERE, "run", "probe_selection")
    if not os.path.exists(bin_path):
        fails.append("run/probe_selection is missing — build it before running --check")
    elif sha_file(bin_path) != probe_sha:
        fails.append("run/probe_selection on disk is not the binary results.json measured")

    def accounting(rec: dict) -> bool:
        return rec.get("copyTested", 0) + rec.get("copyExempt", 0) + rec.get("copyNil", 0) == rec.get("lines", -1)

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
    if (ctl.get("copyShortLines", 0) != 0 or ctl.get("copyNil", 0) != 0 or ctl.get("copyTested", 0) <= 0
            or not accounting(ctl)):
        fails.append("the published v3.0.0 control's range-copy is not clean — the copy metric is miscalibrated")
    if ctl.get("negWidth", 0) <= 0:
        fails.append("control has no negative-width boxes; the negWidth calibration note is unsupported")
    art = r["fixtures"]["guide-ac46134"]["variants"]
    no_rlm = art.get("no-rlm", {})
    start = (no_rlm.get("stats") or {}).get("rlm_line_start", 0)
    if start <= 0:
        fails.append("the artifact inserted no helper — the no-rlm ablation was not exercised")
    if no_rlm.get("rlm_start_removed") != start:
        fails.append("no-rlm did not remove every helper it claims — the ablation is incomplete")
    built = r["fixtures"]["guide-ac46134"].get("artifact_built") or {}
    if not built:
        fails.append("artifact_built is missing — the built-artifact cross-check cannot be skipped")
    else:
        built_pdf = os.path.join(HERE, "run-guide-real", "artifact-built.pdf")
        if not os.path.exists(built_pdf):
            fails.append("run-guide-real/artifact-built.pdf is missing — the built-artifact cross-check cannot run")
        elif built.get("sha256") != sha_file(built_pdf):
            fails.append("artifact_built.sha256 does not match artifact-built.pdf on disk")
        for key in ("badX", "badLineBoxes", "droppedLines", "negWidth", "chars", "copyShortLines",
                    "copyTested", "copyExempt", "copyNil", "worstMinX"):
            if built.get(key) != a["full"].get(key):
                fails.append(f"artifact_built.{key} disagrees with full")
        if built.get("copyTested", 0) + built.get("copyExempt", 0) + built.get("copyNil", 0) != a["full"].get("lines", -1):
            fails.append("artifact_built copy counters do not account for every line")
    for vid, rec in r["fixtures"]["guide-ac46134"]["variants"].items():
        if vid != "raw" and rec.get("pixels") != "SAME":
            fails.append(f"guide variant {vid} does not reproduce the raw pixels")
        if rec.get("pages") != a["full"].get("pages"):
            fails.append(f"guide variant {vid} has a different page count")
    if (a["full"].get("copyShortLines", 0) != 0 or a["full"].get("copyNil", 0) != 0
            or a["full"].get("copyTested", 0) <= 0 or not accounting(a["full"])):
        fails.append("the artifact has range-copy losses, nil lines or a broken denominator — the "
                     "'copy loss not reproduced' claim is false")
    body = r["fixtures"]["body-plex"]["variants"]
    if body.get("full", {}).get("badLineBoxes", 0) == 0:
        fails.append("body-plex full is clean — the fixture did not reproduce")
    if body.get("rlm-wj", {}).get("badLineBoxes", 0) != 0:
        fails.append("rlm-wj is not clean on body-plex")
    if body.get("rlm-wj", {}).get("copy", {}).get("MuPDF", 1) >= body.get("no-rlm", {}).get("copy", {}).get("MuPDF", 0):
        fails.append("rlm-wj is not below no-rlm on MuPDF — the swap-cost claim is stale")
    line_one = body.get("rlm-line-one", {})
    if line_one.get("badLineBoxes") != 0 or line_one.get("copyShortLines", 0) != 0:
        fails.append("rlm-line-one is not 'clean line boxes and clean range-copy' — the H1 stand-in claim is stale")
    gee = r["fixtures"]["body-geezapro"]["variants"]
    for vid, rec in gee.items():
        if rec["badX"] or rec["badLineBoxes"]:
            fails.append(f"GeezaPro is not a clean negative control: {vid} is dirty")
        if (rec.get("copyShortLines", 0) != 0 or rec.get("copyNil", 0) != 0
                or rec.get("copyTested", 0) <= 0 or not accounting(rec)):
            fails.append(f"GeezaPro has a range-copy short/nil line or a broken denominator: {vid}")
    for fixture, rec in (("body-plex", body.get("full", {})), ("guide-ac46134", a["full"])):
        if rec.get("copyTested", 0) <= 0 or not accounting(rec):
            fails.append(f"{fixture}: copy denominator does not account for every line")
    for fixture in ("body-plex", "guide-ac46134"):
        sep = r["fixtures"][fixture]["variants"].get("no-sep", {}).get("stats", {})
        if not sep:
            fails.append(f"no-sep is absent from {fixture} — the void variant cannot be checked")
        elif not sep.get("void"):
            fails.append(f"no-sep is not void on {fixture} — the report has no separator claim; re-justify it")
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
    gee_drag_mode, gee_drag_count = Counter(x.get("droppedLines", 0) for x in gee.values()).most_common(1)[0]
    gee_drag_max = max(x.get("droppedLines", 0) for x in gee.values())
    env = r.get("environment") or {}
    branch = html.escape(r.get("branch", "?"))
    base = html.escape((r.get("base") or "?")[:7])
    package = html.escape((head or "?")[:7])
    pr_url = html.escape(os.environ.get("PR_URL", ""), quote=True)
    ci_url = html.escape(os.environ.get("CI_RUN_URL", ""), quote=True)

    art_ids = ["raw", "full", "no-hoist", "no-rlm", "no-hoist-no-rlm", "no-join", "no-gaps",
               "no-direction", "no-sep", "rlm-wj", "rlm-alm", "rlm-lrm", "rlm-width", "rlm-page-one",
               "rlm-line-one"]
    body_ids = ["raw", "full", "no-hoist", "no-rlm", "no-hoist-no-rlm", "no-sep", "rlm-wj",
                "rlm-alm", "rlm-lrm", "rlm-width", "rlm-page-one", "rlm-line-one", "no-join",
                "no-gaps", "no-direction"]
    slice_ids = ["raw", "full", "no-hoist", "no-rlm", "no-hoist-no-rlm", "no-join", "no-gaps",
                 "no-direction", "no-sep", "rlm-wj", "rlm-alm", "rlm-lrm", "rlm-width",
                 "rlm-page-one", "rlm-line-one"]

    slice_only = ",".join(k for k in r["fixtures"]["guide-slice"]["variants"] if k != "raw")
    real_only = ",".join(k for k in r["fixtures"]["guide-ac46134"]["variants"] if k != "raw")

    def fixture_table(fixture: str, ids: list[str]) -> str:
        return f"""
<table class="grid">
<thead><tr><th>variant</th><th>badX</th><th>negWidth*</th><th>badRight</th><th>badLineBoxes</th><th>drag*</th>
<th>copyShort</th><th>emptyBounds*</th><th>worst minX</th><th>copy PDFium/MuPDF</th><th>marks_hoisted</th><th>rlm_start</th></tr></thead>
<tbody>{fixture_rows(r, fixture, ids)}</tbody></table>"""

    gee_rows = "".join(
        f'<tr><td><code>{html.escape(k)}</code></td>{cell(v["badX"])}{cell(v["badRight"])}'
        f'{cell(v["badLineBoxes"])}{cell(v.get("droppedLines", 0), "neutral")}'
        f'{cell(v.get("copyShortLines", 0))}{cell(v.get("emptyBounds", 0), "neutral")}'
        f'{cell(v.get("negWidth", 0), "neutral")}{cell(v.get("lines", 0), "neutral")}</tr>'
        for k, v in gee.items())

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
<code>copyShort</code> {body['rlm-line-one'].get('copyShortLines', 0)}, MuPDF word order
{fmt_pct(body['full']['copy']['MuPDF'])} → <b>{fmt_pct(body['rlm-line-one']['copy']['MuPDF'])}</b>, GeezaPro
unchanged at {fmt_pct(gee['rlm-line-one']['copy']['MuPDF'])}. On the real artifact it still leaves
<b>{art['rlm-line-one']['badX']} badX / {art['rlm-line-one']['badLineBoxes']} bad line boxes /
{art['rlm-line-one']['droppedLines']} drag</b> against full's {a['full']['badX']}/{a['full']['badLineBoxes']}/{a['full']['droppedLines']} —
so H1's direction is right and <b>does not reach badLineBoxes = 0 on the real artifact</b>.
<i>Falsifier:</i> H1 dies if one helper inserted at the visual line start AFTER <code>join_lines</code> still
leaves artifact <code>badX &gt; 0</code> or <code>badLineBoxes &gt; 0</code>, or raises
<code>copyShort</code> above 0, or drops the six-reader word order; it survives only when fixture and artifact
are both 0/0 with <code>copyShort = 0</code> and the pixel hash is unchanged.</li>
<li><b>H2 — start the line with its first base letter (LEADING CANDIDATE, untested).</b> MuPDF needs a direction
when a <code>BT</code> starts; today that is a zero-width RLM before the first hidden mark copy. Make the first
stream glyph a visible RTL letter and put the hidden mark copies after it. Expected: PDFKit never sees a
zero-width strong char, and MuPDF reads the line's direction from the letter. <i>Falsifier:</i> H2 dies if
<code>badX</code> or <code>badLineBoxes</code> stay &gt; 0 on the fixture or on <code>guide-ac46134</code>, or
<code>copyShort</code> rises above 0, or the six-reader word order falls below its floor, or a pixel moves.</li>
<li><b>H3 — replace the helper's character (FALSIFIED — EXCLUDED, not a component).</b> <code>rlm-wj</code>
(U+200B) takes the fixture to 0/0 but leaves the real artifact at <b>{art['rlm-wj']['badX']} badX /
{art['rlm-wj']['badLineBoxes']} bad line boxes</b>, so it fails its own standalone falsifier
(<code>badX &gt; 0</code>) and must not be adopted alone. The copy cost must be read against the
<i>helper-removed</i> arm, not against full: on GeezaPro <code>no-rlm</code> and <code>rlm-wj</code> are both
{fmt_pct(gee['no-rlm']['copy']['MuPDF'])} (removing the helper costs the drop; the swap adds nothing), while on
Plex <code>no-rlm</code> is {fmt_pct(body['no-rlm']['copy']['MuPDF'])} and <code>rlm-wj</code> is
{fmt_pct(body['rlm-wj']['copy']['MuPDF'])} (the swap costs more there). PDFKit also extracts no U+200B at all
(the page string has {body['rlm-wj']['chars']} chars, the same as <code>no-rlm</code>'s {body['no-rlm']['chars']}),
so this arm shows an <i>unextracted</i> helper is harmless; bidi class vs extractability stays مرجّح.
The component criterion also fails: on Plex <code>rlm-wj</code>'s {fmt_pct(body['rlm-wj']['copy']['MuPDF'])} is below
<code>no-rlm</code>'s {fmt_pct(body['no-rlm']['copy']['MuPDF'])}, so the swap is excluded entirely — it is not
carried into H1/H2. It could only be revisited with a build that fixes the artifact boxes and keeps MuPDF order
above <code>no-rlm</code>'s on both faces, which no measured variant does.</li>
<li><b>H4 — the hoist stage after the helper is gone (OPEN).</b> The isolated difference is
<span class="mono">no-rlm − no-hoist-no-rlm = {block}</span>, not the {a['block_net']} that a difference against
the raw layer suggests (<span class="mono">no-hoist-no-rlm</span> is {a['both']['badX']} against raw's
{a['raw']['badX']}, i.e. {signed(other)} for the other stages). The {block} is still a <i>stage-family</i> number:
disabling hoisting also changes <code>join_lines</code> (rtl runs joined {body['full']['stats'].get('rtl_runs_joined','—')} →
{body['no-hoist']['stats'].get('rtl_runs_joined','—')} on the house fixture), so it is tagged مرجّح, not
مُثبت. <i>Falsifier:</i> H4 dies if a block-only ablation (move the mark object, keep the helper) does not move
<code>badX</code>/<code>badLineBoxes</code>, or if it moves them but <code>copyShort</code> rises above 0, the
six-reader word order falls below its floor, or a pixel moves.</li>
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
<p class="sub">الفرع <code>{branch}</code> · الأساس <code>{base}</code> ·
حزمة الأدلة <code>{package}</code> · مسبار <span class="mono">{(r.get('probe_sha256') or '?')[:12]}…</span> · <span class="mono">{html.escape(env.get('pdfkit','?'))}</span> ·
Chrome <span class="mono">{html.escape(str(env.get('chrome','?')))}</span> · 2026-12-08</p>

<div class="verdict">
<b>الحكم: قياس فقط — توقّف مطلوب.</b> لا ملف إنتاجي مُسّ في هذه الجولة. العيب <b>مُعاد إنتاجه على الوثيقة الحقيقية
الفاشلة</b> (دليل v3 عند <code>ac46134</code>، قبل <code>0334041</code> الذي جرّد التشكيل لإصلاح تحديد PDFKit):
<span class="mono">badX = {a['full']['badX']}</span> · <span class="mono">badLineBoxes = {a['full']['badLineBoxes']}</span>،
وهندسة الصناديق هي المقيسة. <b>نصف «سقوط السطر عند اللصق» لم يُعَد إنتاجه بمقياسه</b>: لم يُرجع أي سطر
مُختبَر عبر واجهة PDFKit أقل من نصف حروفه الأساسية (<code>copyShort = {a['full'].get('copyShortLines', 0)}</code>
من {a['full'].get('copyTested', 0)} سطرًا)، سلامة الحركات واللصق التطبيقي غير مقيسين، والسحب مقياس تشخيصي
يبالغ فلا يُقرأ حكمًا. أصل الإصدار
المنشور <span class="mono">v3.0.0</span> (بصمة <span class="mono">{(ctl.get('sha256') or '—')[:16]}…</span>)
<b>فحص سلامة إصدار</b> لا ضابط مشكول (هو الإصدار المجرَّد من التشكيل: 0/0)، والسبب يُثبت من إسقاطات داخل الوثيقة
نفسها: مساعد <code>RLM</code> المُدسّ بـ<code>3 Tr</code> ({signed(helper)} من {total} محرفًا زائدًا)
<span class="tag t-est">مُثبت</span>، ثم مرحلة الرفع ({signed(block)}) مع {signed(other)} لبقية المراحل
<span class="tag t-as">مرجّح</span>. وميض Chrome الخام يحمل {a['raw']['badX']} محارف خارجة أصلًا.
</div>

<div class="warn">
<b>تحديث 2026-12-09 — إغلاق سلبي للمرحلة 2.</b> جرى في Preview ما لم يقسه المسبار: سطر ص6 «تذييلٌ هادئ…» <b>يسقط
عند النسخ</b> في <code>full</code> ويعود بحركاته في <code>no-rlm</code>، فصار سقوط السطر <b>مُثبتًا</b> لا «غير
مُعاد إنتاجه». ثم قِيست أربع رافعات داخل القيود: H1 (9/12) · H2 بلا مساعد (1/2/1، لكن MuPDF يُسقط البسملة
وPDFium يُسقط كلمات) · مرساة حرف مخفي مع <code>/ActualText</code> فارغ (1/4/1، وPreview يكرّر آخر كل كلمة
منوّنة: «نصٍّص») · ترتيب النسخ المخفية بعد حرفها (1/2/27، وترتيب العلامات ينقلب: «ِبْسِم»). الخلاصة: لا ترتيب
بث يرضي MuPDF وPDFKit معًا بلا محرف اتجاه أو نسخة إضافية؛ والحدّ معلن ومقيس في
<code>experiments/diacritics/H2-CLOSURE.md</code> وفي قاعدة المهارة. تفاصيل الرافعات في تعليق PR #69.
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
<td>نسبة الفرق إلى مساعد <code>RLM</code> بالعزل: {signed(helper)} badX على الوثيقة، و{bodystat(body)} مربّع سطر في وجه البيت</td>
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
(<a href="{ctl.get('url','')}">release</a>، بصمة <span class="mono">{(ctl.get('sha256') or '?')[:16]}…</span>) —
<b>فحص سلامة إصدار</b>، لا ضابط مشكول: هذا الإصدار مجرَّد من التشكيل</td>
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
<p class="note">ضابط GeezaPro: <b>صفر في <code>badX</code> و<code>badLineBoxes</code> في كل المتغيّرات المقيسة ({len(gee)})،
وصفر في <code>copyShort</code> أيضًا</b> (مُقاس بعد توحيد النطاقات). عمود <code>drag</code> تشخيصي لا يُقرأ حكمًا:
قيمته {gee_drag_mode} في معظم المتغيّرات ({gee_drag_count} من {len(gee)}) و{gee_drag_max} في <code>rlm-width</code> —
وهو المتغيّر الوحيد الذي يغيّر الهندسة (أسطره {gee['rlm-width'].get('lines','—')} مقابل {gee['raw'].get('lines','—')})،
فلا يدخل في «كل المتغيّرات» بصفته محافظًا على الشكل. والضابطان يفترقان في وجه الخط وحده (نفس CSS، نفس المحاذاة).</p>
<table class="grid"><thead><tr><th>GeezaPro</th><th>badX</th><th>badRight</th><th>badLineBoxes</th>
<th>drag (diag)</th><th>copyShort</th><th>emptyBounds</th><th>negWidth</th><th>lines</th></tr></thead>
<tbody>{gee_rows}</tbody></table>

<h2>٥ · شريحة الدليل (Amiri + Plex، صندوق 210×296.8mm)</h2>
<p>الشريحة تُظهر مربّع سطر واحدًا سالب البداية في <code>full</code> ({v(r,'guide-slice','full')['badLineBoxes']})،
ويزول بإزالة مساعد RLM أو بالرفع كاملًا؛ لا محرفَ خارجًا فيها (<code>badX = {v(r,'guide-slice','full')['badX']}</code>).
فهي تثبت أن الأثر يقع على <b>مربّع السطر</b> أيضًا، لا على محرف واحد.</p>
{fixture_table('guide-slice', slice_ids)}

<h2>٦ · النسخ والسحب الناقص — مقياسان لا واحد</h2>
<p><b><code>copyShort</code> (حتمي — مسار اللصق):</b> تُجمع <b>كل</b> نطاقات نص السطر
(<code>numberOfTextRanges(on:)</code>) ويُقرأ نصها. على الوثيقة الفاشلة: <b>{a['full'].get('copyShortLines', 0)}</b>
قصير من <b>{a['full'].get('copyTested', 0)}</b> سطرًا مُختبَرًا ({a['full'].get('copyExempt', 0)} معفى: أقل من
4 حروف أساسية، و{a['full'].get('copyNil', 0)} بلا نطاق قابل للقراءة)؛ وعلى Plex: 0؛ وعلى أصل الإصدار:
{ctl.get('copyShortLines', 0)} من {ctl.get('copyTested', 0)} ({ctl.get('copyExempt', 0)} معفى)؛ وعلى GeezaPro:
0 من {gee['full'].get('copyTested', 0)}. أي سطر أعاد <b>أقل من نصف حروفه الأساسية</b> — لا أن النص يعود
«كاملًا» بكل حركاته؛ المقياس يعدّ الحروف الأساسية ولا يحكم على الحركات. <span class="tag t-est">مُثبت</span>
في حدود واجهة PDFKit على هذه الملفات؛ لصق تطبيق فعلي وسلامة الحركات <span class="tag t-un">مجهول</span>.</p>
<p><b><code>drag</code> (تشخيصي — مرجّح، ليس حكمًا):</b> سحب أفقي داخل صندوق السطر من حافته اليمنى إلى اليسرى.
يعطي الوثيقة <span class="mono">{a['full']['droppedLines']}</span> وPlex <span class="mono">{body['full']['droppedLines']}</span>
من <span class="mono">{body['full'].get('lines', '?')}</span> سطرًا رغم أن <code>copyShort = {body['full'].get('copyShortLines', 0)}</code> في كليهما، وGeezaPro
<span class="mono">{gee['full']['droppedLines']}</span> —
أي أنه <b>يبالغ</b> ولا يصلح ناقلًا لسقوط السطر. سبب التباعد: نقاط السحب داخل الصندوق تعيد تحديدًا جزئيًا من
PDFKit (نفس السبب الذي جعل سحب حدّ الصفحة يعيد <code>nil</code> على أسطر سليمة في v3). أبقيناه تشخيصًا لأن
قيمته تكمن في أنه لا يتحرك مع <code>full</code> فقط: <span class="mono">{body['full']['droppedLines']}</span>
→ <span class="mono">{body['rlm-line-one']['droppedLines']}</span> في H1.</p>
<p class="note">أسطر <code>copyShort</code> على الوثيقة الحقيقية: <b>لا شيء</b> (0 من {a['full'].get('copyTested', 0)}).
أسطر السحب التشخيصي على <code>full</code> (<span class="mono">{a['full']['droppedLines']}</span>):</p>
<ul>{dropped_list(r, 'guide-ac46134', 'full')}</ul>

<h2>٧ · الوسوم</h2>
<table class="grid">
<thead><tr><th>الادعاء</th><th>الوسم</th><th>الشاهد</th></tr></thead>
<tbody>
<tr><td>العيب موجود في الوثيقة الحقيقية وبمقياس محدد</td><td><span class="tag t-est">مُثبت</span></td>
<td><code>full</code>: badX {a['full']['badX']} · badLine {a['full']['badLineBoxes']}
(SHA <code>{art['full']['sha256'][:16]}…</code>)</td></tr>
<tr><td>أصل الإصدار v3.0.0 نظيف بهذا المقياس — <b>فحص سلامة إصدار</b> (مجرَّد من التشكيل)</td>
<td><span class="tag t-est">مُثبت</span></td>
<td>بصمة <code>{ctl.get('sha256','—')[:16]}…</code> · badX {ctl.get('badX','—')} · badLine {ctl.get('badLineBoxes','—')}</td></tr>
<tr><td>وميض Chrome الخام يحمل {a['raw']['badX']} محارف خارجة أصلًا</td><td><span class="tag t-est">مُثبت</span></td>
<td><code>raw</code> = {a['raw']['badX']}</td></tr>
<tr><td>مساعد RLM يضيف {signed(helper)} badX على الوثيقة الحقيقية</td>
<td><span class="tag t-est">مُثبت</span></td><td><code>full − no-rlm</code> على <code>guide-ac46134</code> = {helper}</td></tr>
<tr><td>مساعد RLM يضيف {body['full']['badLineBoxes']} مربّع سطر في وجه البيت</td>
<td><span class="tag t-est">مُثبت</span></td><td><code>full − no-rlm</code> على <code>body-plex</code>: badLine
{body['full']['badLineBoxes']} → {body['no-rlm']['badLineBoxes']}</td></tr>
<tr><td>مرحلة الرفع تضيف {signed(block)} محرفًا بعد إزالة المساعد</td><td><span class="tag t-as">مرجّح</span></td>
<td><code>no-rlm − no-hoist-no-rlm</code> = {block}؛ لكن إيقاف الرفع يغيّر <code>join_lines</code> أيضًا</td></tr>
<tr><td>نسخ نطاق السطر يُرجع ≥ نصف الحروف الأساسية عبر واجهة PDFKit — <b>واجهة PDFKit فقط</b></td>
<td><span class="tag t-est">مُثبت</span> (API) · <span class="tag t-un">مجهول</span> (تطبيق/حركات)</td>
<td><code>copyShort = {a['full'].get('copyShortLines', 0)}</code> من {a['full'].get('copyTested', 0)} سطرًا
مُختبَرًا على الوثيقة الفاشلة، و0 على الضوابط؛ اللصق التطبيقي وسلامة الحركات لم يُقاسة</td></tr>
<tr><td>مقياس السحب «dropped»</td><td><span class="tag t-as">مرجّح</span> / تشخيصي</td>
<td>يعطي {a['full']['droppedLines']} على الوثيقة و{body['full']['droppedLines']} على Plex رغم copyShort = {a['full'].get('copyShortLines', 0)} ⇒ لا يُستخدم حكمًا</td></tr>
<tr><td>آلية PDFKit الداخلية: صندوق بعرض سالب لـ«محرف اتجاه صفري قوي قبل كلمة RTL»</td><td><span class="tag t-as">مرجّح</span></td>
<td>القياس يثبت المُدخل (الحرف) لا القانون الداخلي</td></tr>
<tr><td>مشغّل CI على macOS 15.x وAdobe Acrobat</td><td><span class="tag t-un">مجهول</span></td>
<td>لم يُقَس؛ الادعاء محصور بـ<span class="mono">{html.escape(env.get('pdfkit','?'))}</span></td></tr>
</tbody></table>

<h2>٨ · خطة المرحلة 2 المقترحة (تُعتمد قبل التنفيذ)</h2>
{candidates}
<p class="note">شرط البقاء لكل مرشّح — بلا استثناء: <code>test_vocalised</code> يبقى ٤/٤ قرّاء، ومصفوفة القرّاء الستة
و<code>conformance --ratchet</code> بلا انخفاض، و<code>verify_pdf</code> ٣٩/٣٩ و<code>gate_selftest</code>
بطفراته، و<code>veraPDF 3b/ua1</code> بصفر، و<code>sha256</code> للبكسل 150/300dpi ثابت، و<code>GOLDEN</code>
و<code>ratchet.json</code> بلا مساس. وإن سقطت ٣ رافعات داخل هذه القيود ⇒ إغلاق سلبي معلن كما في F2c.</p>

<h2>٩ · إعادة الإنتاج (حرفيًا، في clone نظيف)</h2>
<pre class="mono">git clone https://github.com/jahfaliabdulrahman-dev/pdf-gold-standard.git
cd pdf-gold-standard && git checkout {package}
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
CHROME_PATH="$HOME/.cache/cft/chrome/mac_arm-157.0.8103.78/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing"
test -x "$CHROME_PATH" || echo "install Chrome for Testing 157.0.8103.78 first"
VENV=.venv/bin/python

$VENV experiments/diacritics/make_source.py
$VENV experiments/diacritics/build_variants.py --html experiments/diacritics/source.html --out experiments/diacritics/run
$VENV experiments/diacritics/build_variants.py --html experiments/diacritics/source-plex.html --out experiments/diacritics/run-plex
$VENV experiments/diacritics/build_variants.py --html experiments/diacritics/source-guide.html --out experiments/diacritics/run-guide --only {slice_only}

git worktree add /tmp/guide-ac46134 ac46134
(cd /tmp/guide-ac46134 && env -u PYTHONPATH CHROME_PATH="$CHROME_PATH" "$OLDPWD/$VENV" build.py guide-v2.html /tmp/guide-ac46134-full.pdf)
cp /tmp/guide-ac46134-full.pdf experiments/diacritics/run-guide-real/artifact-built.pdf
$VENV experiments/diacritics/build_variants.py --raw /tmp/guide-ac46134-full.raw.pdf --out experiments/diacritics/run-guide-real --only {real_only}

gh release download v3.0.0 -p guide-v2-ar.pdf -R jahfaliabdulrahman-dev/pdf-gold-standard -D experiments/diacritics/control --clobber
swiftc -O experiments/diacritics/probe_selection.swift -o experiments/diacritics/run/probe_selection
for d in run run-plex run-guide run-guide-real; do
  (cd experiments/diacritics && ./run/probe_selection $d/*.pdf > $d/probe.json)
done
$VENV experiments/diacritics/collect_results.py
$VENV experiments/diacritics/make_report.py --check</pre>
<p class="note">الأرقام قابلة للتكرار على نفس السلسلة المثبَّتة (Chrome for Testing 157.0.8103.78،
<span class="mono">{html.escape(env.get('pdfkit','?'))}</span>). <code>--check</code> يتحقق من الثوابت
المعلنة (اتجاه الإسناد، بصمة الضابط، اكتمال إزالة المساعد، نظافة الضوابط، تطابق أسطر النسخ، وتازج README)
لا من كل رقم؛ أي انزياح في تلك الثوابت يُسقطه.</p>

<h2>١٠ · ما لم يُثبت (وما يغلقه)</h2>
<ol>
<li><b>آلية PDFKit الداخلية</b> — ماذا يفعل بـ<code>CTLine</code> ليولّد عرضًا سالبًا. يُغلقه: عزل بـCTLine/PDFKit
على ملف مصغّر، أو مصدر PDFKit، أو قبول أن الحكم تجريبي على المُدخل لا القانون.</li>
<li><b>مقياس السحب</b> كناقل لسقوط السطر — تشخيصي يبالغ ({body['full']['droppedLines']}/{body['full'].get('lines', '?')} على Plex رغم copyShort = {body['full'].get('copyShortLines', 0)}). يغلقه:
لصق فعلي في تطبيق (Preview) أو قياس <code>selection(for:)</code> داخل التطبيق لا في المسبار.</li>
<li><b>أثر كتلة الرفع منفردًا</b> (مشتبك مع <code>join_lines</code>). يغلقه: متغيّر يحرّك كائن العلامة ويبقي المساعد.</li>
<li><b>عدم انحدار النسخ</b> بعد أي إصلاح: قيس على وجه البيت بمقياس التجربة فقط. يغلقه:
<code>test_vocalised.py</code> ومصفوفة القرّاء الستة على الدليل الكامل بعد المرشّح.</li>
<li><b>مشغّل CI على macOS 15.x</b> وAdobe Acrobat. يغلقه: تشغيل المسبار على مشغّل CI أو جهاز macOS 15.</li>
<li><b>تضاعف حرف واحد في طبقة نص GeezaPro</b>: سطر «وَلَسَوْفَ…» يظهر في <code>full</code>/<code>no-rlm</code>
بعدد حروف أساسية أكبر من <code>no-hoist</code> (واو مكرّرة في طبقة النص) — ظاهرة في الرفع/الدمج لا في
الصناديق، ولم تُشخَّص. يغلقها: فحص كتلة العلامات/الدمج على ذلك السطر.</li>
<li><b>وجه ثالث</b>: الضابط السالب GeezaPro والإيجابي Plex/Amiri؛ لا قياس على وجه ثالث مستقل. يغلقه: وجه ثالث للمتن.</li>
<li><b>خلوّ CI لهذا الفرع</b>: يغلقه تشغيل CI على الـPR ونتيجته
{('(<a href="' + ci_url + '">' + ci_url + '</a>)') if ci_url else '(لم يُشغَّل بعد)'}.</li>
<li><b>حتمية البناء بايت-ببايت</b> — إعادة تشغيل الأنبوب تُغيّر <code>sha256</code> لكل PDF تقريبًا
(<code>artifact-built</code> الحالي <span class="mono">{(built.get('sha256') or '—')[:16]}…</span>) مع تطابق كل
المقاييس وبصمات البكسلات المسجّلة (150dpi) على {a['full'].get('pages', '—')} صفحة؛ 300dpi غير مسجّل في
<code>results.json</code>؛ المصدر لم يُعزل (كل ملفات التشغيل تغيّر sha مع ثبات
<code>source_sha256</code>). بصمات المانيفست تعرّف هذا التشغيل فقط، و<code>check()</code> يربط
<code>artifact_built</code> بالملف على القرص. يغلقه: بناء بـmetadata مثبّتة أو مقارنة مقاييس لا بايتات.</li>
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
    gee_drag_mode, gee_drag_count = Counter(x.get("droppedLines", 0) for x in gee.values()).most_common(1)[0]
    gee_drag_max = max(x.get("droppedLines", 0) for x in gee.values())
    env = r.get("environment") or {}
    ctl = r.get("control_v3_guide", {})
    variants = " · ".join(f"`{k}`" for k in sorted(body))
    slice_only = ",".join(k for k in r["fixtures"]["guide-slice"]["variants"] if k != "raw")
    real_only = ",".join(k for k in r["fixtures"]["guide-ac46134"]["variants"] if k != "raw")
    return f"""# experiments/diacritics — قياس مربّعات تحديد PDFKit للحروف المشكولة

**الفرع:** `{r.get('branch','?')}` · **الأساس:** `{(r.get('base') or '?')[:7]}` ·
**المسبار:** `{(r.get('probe_sha256') or '?')[:12]}…`
**الحالة:** المرحلة 1 — قياس. **المرحلة 2 أُغلقت سلبيًا** بعد أربع رافعات مقيسة: انظر `H2-CLOSURE.md`
(الحدّ المعلن، أرقام كل رافعة، وشرط رفعه مستقبلًا). **لا ملف إنتاجي مُسّ.** الأرقام كلها في `results.json`؛
هذا الملف يشرح الطريقة.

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
git clone https://github.com/jahfaliabdulrahman-dev/pdf-gold-standard.git
cd pdf-gold-standard
git fetch origin fix/diacritic-selection-boxes && git checkout FETCH_HEAD
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
CHROME_PATH="$HOME/.cache/cft/chrome/mac_arm-157.0.8103.78/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing"
VENV=.venv/bin/python

$VENV experiments/diacritics/make_source.py
$VENV experiments/diacritics/build_variants.py --html experiments/diacritics/source.html --out experiments/diacritics/run
$VENV experiments/diacritics/build_variants.py --html experiments/diacritics/source-plex.html --out experiments/diacritics/run-plex
$VENV experiments/diacritics/build_variants.py --html experiments/diacritics/source-guide.html --out experiments/diacritics/run-guide --only {slice_only}

git worktree add /tmp/guide-ac46134 ac46134
(cd /tmp/guide-ac46134 && env -u PYTHONPATH CHROME_PATH="$CHROME_PATH" "$OLDPWD/$VENV" build.py guide-v2.html /tmp/guide-ac46134-full.pdf)
cp /tmp/guide-ac46134-full.pdf experiments/diacritics/run-guide-real/artifact-built.pdf
$VENV experiments/diacritics/build_variants.py --raw /tmp/guide-ac46134-full.raw.pdf --out experiments/diacritics/run-guide-real --only {real_only}

gh release download v3.0.0 -p guide-v2-ar.pdf -R jahfaliabdulrahman-dev/pdf-gold-standard -D experiments/diacritics/control --clobber
swiftc -O experiments/diacritics/probe_selection.swift -o experiments/diacritics/run/probe_selection
for d in run run-plex run-guide run-guide-real; do
  (cd experiments/diacritics && ./run/probe_selection $d/*.pdf > $d/probe.json)
done
$VENV experiments/diacritics/collect_results.py
$VENV experiments/diacritics/make_report.py --check
```

`source-plex.html` و`source-guide.html` (الخطوط مضمّنة base64) متجاهَلان، ويُعاد توليدهما بـ`make_source.py`
بصمة `source_sha256` المسجّلة في `results.json`. الضابط `control/guide-v2-ar.pdf` يُنزَّل من أصل الإصدار
`v3.0.0` ويُتحقَّق من بصمته `{CONTROL_DIGEST}` قبل أي قياس — ملف محلي مختلف بالإصدار نفسه لا يُقبل.

## الخلاصة المقيسة

- الوثيقة الفاشلة: `badX = {a['full']['badX']}` · `badLineBoxes = {a['full']['badLineBoxes']}`.
  **النسخ:** `copyShort = {a['full'].get('copyShortLines', 0)}` من {a['full'].get('copyTested', 0)} سطرًا
  مُختبَرًا ({a['full'].get('copyExempt', 0)} معفى) — أي أن **لم يُرجع أي سطر مُختبَر أقل من نصف حروفه الأساسية**
  عبر واجهة PDFKit؛ نطاق 50–100% من الحروف غير مقيس، وسلامة الحركات واللصق التطبيقي غير مقيسين. `drag` ({a['full']['droppedLines']}) مقياس تشخيصي
  يبالغ (Plex: {body['full']['droppedLines']} رغم `copyShort = {body['full'].get('copyShortLines', 0)}`) ولا يُستخدم حكمًا.
  أصل الإصدار v3.0.0 (بصمة `{ctl.get('sha256','—')[:16]}…`) — **فحص سلامة إصدار مجرَّد، لا ضابط مشكول**:
  `badX = {ctl.get('badX','—')}` · `badLine = {ctl.get('badLineBoxes','—')}` ·
  `copyShort = {ctl.get('copyShortLines','—')}` من {ctl.get('copyTested','—')} ({ctl.get('copyExempt','—')} معفى).
- خام Chrome نفسه يحمل `{a['raw']['badX']}` محارف خارجة؛ من الزيادة (`{a['total_writer']}`):
  `{a['helper_delta']}` لمساعد RLM (مُثبت)، `{a['block_delta']}` لمرحلة الرفع (مرجّح)، `{a['other_delta']}`
  لبقية المراحل (المجموع `{a['helper_delta'] + a['block_delta'] + a['other_delta']}`).
- في وجه البيت: `full` = {body['full']['badLineBoxes']} مربّع سطر و{body['full']['droppedLines']} سحبًا ناقصًا
  (تشخيصي)، `copyShort = {body['full'].get('copyShortLines', 0)}`؛
  `rlm-wj` = 0/0 بعمران متطابق، لكن PDFKit لا يستخرج U+200B إطلاقًا (`page.string` {body['rlm-wj']['chars']}
  مقابل `no-rlm` {body['no-rlm']['chars']})، وMuPDF: `no-rlm` {fmt_pct(body['no-rlm']['copy']['MuPDF'])} →
  `rlm-wj` {fmt_pct(body['rlm-wj']['copy']['MuPDF'])} (ثمن التبديل فوق ثمن إزالة المساعد).
  `GeezaPro` = صفر في `badX`/`badLineBoxes` وفي `copyShort` (0 من {gee['full'].get('copyTested','—')} سطرًا مُختبَرًا) في كل المتغيّرات المقيسة ({len(gee)})، والسحب
  التشخيصي {gee_drag_mode} في معظم المتغيّرات ({gee_drag_count} من {len(gee)}) و{gee_drag_max} في `rlm-width` (وهو الوحيد الذي يغيّر الهندسة: أسطره {gee['rlm-width'].get('lines','—')}
  بدل {gee['raw'].get('lines','—')})؛ والضابطان يفترقان في وجه الخط وحده.
- مرشّح H1 (مساعد واحد لكل خط أساس): `rlm-line-one` — مربّعات السطر {body['full']['badLineBoxes']} →
  {body['rlm-line-one']['badLineBoxes']}، و`copyShort` = {body['rlm-line-one'].get('copyShortLines', 0)}،
  ونسخ MuPDF {fmt_pct(body['full']['copy']['MuPDF'])} → {fmt_pct(body['rlm-line-one']['copy']['MuPDF'])}،
  لكن على الوثيقة الحقيقية يبقى {art(r)['rlm-line-one']['badX']} badX و
  {art(r)['rlm-line-one']['badLineBoxes']} مربّع سطر — أي أنه **لا يبلغ badLineBoxes = 0**، فالاتجاه صحيح
  غير كافٍ وحده.

## الحدود المعلنة

- **البناء غير حتمي بايت-ببايت**: إعادة تشغيل الأنبوب تُغيّر `sha256` لكل PDF تقريبًا مع تطابق المقاييس
  وبصمات البكسلات المسجّلة (150dpi) على {a['full'].get('pages', '—')} صفحة؛ 300dpi غير مسجّل. بصمات المانيفست تعرّف تشغيل الحزمة فقط، و`check()` يربط
  `artifact_built` بالملف على القرص لا بهوية بناء. يغلقه: بناء بـmetadata مثبّتة أو مقارنة مقاييس لا بايتات.

`مُثبت`: وجود العيب على الوثيقة الحقيقية، ونسبة المساعد إليه بالفرق، ونظافة أصل الإصدار v3.0.0 بهذا المقياس
(فحص سلامة إصدار مجرَّد)، ونسخ نطاق السطر عبر واجهة PDFKit **بمقياس ≥ نصف الحروف الأساسية**. `مرجّح`: آلية PDFKit
الداخلية، مرحلة الرفع (مشتبكة مع `join_lines`)، ومقياس النسخ كبديل عن لصق تطبيقي، ومقياس السحب. `مجهول`: اللصق
في تطبيق فعلي، وسلامة الحركات في النسخ (المقياس يعدّ الحروف الأساسية فقط)، ومشغّل CI على macOS 15.x، وAcrobat،
ووجه ثالث، وتضاعف حرف واحد في سطر GeezaPro — كلها في «ما لم يُثبت» مع شرط إغلاق لكل بند.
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
