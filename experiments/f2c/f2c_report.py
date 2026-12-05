"""Render the F2C Phase-A human-inspection page from results.json.

Every number in the tables is read from results.json. The page never re-derives an `exact`
verdict with a private normalizer: it calls `f2c_common.verdict`, the one owner of that rule.
Reader labels come from `meta["readers"]`/`meta["pdfium"]`, not from a hand-written table.
"""
from __future__ import annotations

import base64
import html
import json
import sys
from pathlib import Path

PROJ = Path(__file__).resolve().parents[2]

sys.path[:0] = [str(PROJ), str(PROJ / "scripts"), str(Path(__file__).resolve().parent)]

import f2c_common as C  # noqa: E402

READER_ORDER = ("pdfium", "pdfkit", "pdfjs", "mupdf", "poppler", "pdfminer")


def _esc(text: str | None) -> str:
    return html.escape(text if text is not None else "")


def _win(windows: list[str]) -> str:
    if not windows:
        return "—"
    return "<br>".join(_esc(w).replace("\n", "<br>") for w in windows)


def _labels(meta: dict) -> dict[str, str]:
    out = {"pdfium": f"PDFium {meta.get('pdfium', '?')}"}
    for name, version in (meta.get("readers") or {}).items():
        if name == "pdfium":
            continue
        text = str(version)
        out[name] = text if (name.lower() in text.lower() or text.lower().startswith("pdfminer")) else f"{name} {text}"
    return out


def _verapdf_version(meta: dict) -> str:
    text = str(meta.get("verapdf") or "?")
    return text[len("veraPDF "):] if text.lower().startswith("verapdf ") else text


def _status(entry: dict) -> str:
    if not entry.get("pixel_same", False):
        return "STOPPED: " + str(entry.get("stopped", "pixel changed"))
    return ""


def _reader_windows(entry: dict, reader: str = "pdfium") -> list[str]:
    """An entry with no measurement (a MOVED lever) has no windows; it must not crash the page."""
    return (((entry.get("measure") or {}).get("readers", {}) or {}).get(reader, {}) or {}).get("windows", [])


def _exact_set(doc: dict, entry: dict, order: tuple[str, ...]) -> list[str]:
    """Readers whose EVERY seller occurrence is one exact line, derived from stored windows."""
    out = []
    for name in order:
        reader = (entry.get("measure") or {}).get("readers", {}).get(name, {})
        if reader.get("status") != "ok":
            continue
        if C.verdict(reader.get("windows", []), doc["expected"],
                     window_lines=reader.get("lines")) == "exact":
            out.append(name)
    return out


def _before_set(doc: dict, order: tuple[str, ...]) -> list[str]:
    out = []
    for name in order:
        reader = doc["base"]["measure"]["readers"].get(name, {})
        if reader.get("status") != "ok":
            continue
        if C.verdict(reader.get("windows", []), doc["expected"],
                     window_lines=reader.get("lines")) == "exact":
            out.append(name)
    return out


def _vp(entry: dict) -> str:
    vp = entry.get("verapdf") or {}
    if not vp:
        return "—"
    bits = []
    for flavour in ("ua1", "3b"):
        item = vp.get(flavour) or {}
        if item.get("count") is None:
            bits.append(f"{flavour} ERROR")
        else:
            bits.append(f"{flavour} {item['count']}")
    return " · ".join(bits)


def crop_occurrences(pdf: Path, name: str, tag: str, out_dir: Path,
                     expected_sha: list[str] | None = None) -> list[Path]:
    """Crop one band per distinct seller-line baseline, from the file the entry names.

    The earlier version took the first two `Test` hits; in the double-emission PDF both hits
    can be on the header, so the card was never shown. Hits are now deduped by baseline, two
    distinct baselines are required, and the crop file's pixel hash must equal the entry's.
    """
    import pypdfium2 as pdfium
    from PIL import Image

    if expected_sha is not None and C.render_sha(str(pdf)) != expected_sha:
        raise RuntimeError(f"{name}/{tag}: crop PDF does not match the measured pixel hash")
    doc = pdfium.PdfDocument(str(pdf))
    try:
        page = doc[0]
        try:
            scale = 150 / 72
            img = page.render(scale=scale).to_pil()  # type: ignore[arg-type]
            textpage = page.get_textpage()
            try:
                text = textpage.get_text_range()
                hits: list[tuple[float, int]] = []
                start = 0
                while True:
                    i = text.find("Test", start)
                    if i < 0:
                        break
                    start = i + 1
                    window = text[max(0, i - 15):i + 15]
                    if "Company" in window:
                        box = textpage.get_charbox(i)
                        hits.append((round(float(box[1]), 1), i))
                # One hit per distinct baseline: the header duplicates must not hide the card.
                by_baseline: dict[float, int] = {}
                for bottom, i in hits:
                    by_baseline.setdefault(bottom, i)
                if len(by_baseline) < 2:
                    raise RuntimeError(f"{name}/{tag}: expected two distinct seller baselines, "
                                       f"found {len(by_baseline)}")
                page_h = float(page.get_size()[1])
                out = []
                for n, i in enumerate(list(by_baseline.values())[:2], 1):
                    box = textpage.get_charbox(i)
                    left, bottom, right, top = (float(v) for v in box)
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
                    dst = out_dir / f"{name}-{tag}-line{n}.png"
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


def _summary_rows(results: dict, bucket: str, order: tuple[str, ...]) -> str:
    rows = []
    total = len(order)
    for name in ("L1", "L2"):
        doc = results["docs"][name]
        for lever, entry in doc[bucket].items():
            if not entry.get("pixel_same", False):
                rows.append(f"<tr><td>{name}</td><td>{lever}</td><td class='bad'>✘ MOVED</td>"
                            f"<td>—</td><td>—</td><td>—</td><td>{_esc(_status(entry))}</td></tr>")
                continue
            after = _exact_set(doc, entry, order)
            before = _before_set(doc, order)
            ok_readers = [r for r in order
                          if entry["measure"]["readers"].get(r, {}).get("status") == "ok"]
            na = total - len(ok_readers)
            denom = f"{len(after)}/{len(ok_readers)}" + (f" (+{na} n/a)" if na else "")
            rows.append(
                "<tr>"
                f"<td>{name}</td><td>{lever}</td><td class='ok'>✔</td>"
                f"<td>{', '.join(after) or '—'}</td><td>{', '.join(before) or '—'}</td>"
                f"<td>{_vp(entry)}</td><td>{denom}</td>"
                "</tr>")
    return "\n".join(rows)


def _literal_tables(results: dict, labels: dict[str, str], order: tuple[str, ...]) -> str:
    blocks = []
    for name in ("L1", "L2"):
        doc = results["docs"][name]
        for bucket in ("levers", "diagnostics"):
            for lever, entry in doc[bucket].items():
                rows = []
                if not entry.get("pixel_same", False):
                    rows.append(f"<tr><td colspan='3' class='bad'>{_esc(_status(entry))}</td></tr>")
                else:
                    for reader in order:
                        before = doc["base"]["measure"]["readers"].get(reader, {})
                        after = entry["measure"]["readers"].get(reader, {})
                        bw = before.get("windows", [])
                        aw = after.get("windows", [])
                        if before.get("status") != "ok":
                            verdict = f"قبل: {before.get('status')}"
                        elif after.get("status") != "ok":
                            verdict = f"بعد: {after.get('status')}"
                        else:
                            verdict = C.verdict(aw, doc["expected"], window_lines=after.get("lines"))
                        mark = "✔" if verdict == "exact" else "✘"
                        if verdict not in ("exact",):
                            mark = f"✘ <span class='sub'>{_esc(verdict)}</span>"
                        rows.append(
                            "<tr>"
                            f"<td>{_esc(labels.get(reader, reader))}</td>"
                            f"<td class='lit'>{_win(bw)}</td>"
                            f"<td class='lit'>{_win(aw)} <span class='mark'>{mark}</span></td>"
                            "</tr>")
                    bm = doc["base"]["measure"].get("mcid", [])
                    am = entry["measure"].get("mcid", [])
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
    labels = _labels(meta)
    order = tuple((meta.get("readers") or {}).keys()) or READER_ORDER
    img_dir = work / "crops"
    img_dir.mkdir(parents=True, exist_ok=True)

    crop_specs = [("L1", "base", work / "L1" / "base.pdf"),
                  ("L1", "lever1", work / "L1" / "lever1.pdf"),
                  ("L1", "lever2-plain", work / "L1" / "lever2-plain.pdf"),
                  ("L2", "base", work / "L2" / "base.pdf"),
                  ("L2", "lever1", work / "L2" / "lever1.pdf"),
                  ("L2", "lever2-plain", work / "L2" / "lever2-plain.pdf")]
    sha_by = {}
    for name in ("L1", "L2"):
        doc = results["docs"][name]
        sha_by[(name, "base")] = doc["base"]["measure"]["pixel_sha256"]
        for bucket in ("levers", "diagnostics"):
            for lever, entry in doc[bucket].items():
                sha_by[(name, lever)] = entry.get("pixel_sha256")
    crops = {}
    for name, tag, pdf in crop_specs:
        if not pdf.exists():
            raise FileNotFoundError(f"crop fixture missing: {pdf}")
        crops[(name, tag)] = crop_occurrences(pdf, name, tag, img_dir, sha_by.get((name, tag)))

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

    summary = _summary_rows(results, "levers", order)
    diag_summary = _summary_rows(results, "diagnostics", order)
    literals = _literal_tables(results, labels, order)

    # veraPDF table: every measured entry, including the diagnostics and plain-lrm.
    vp_rows = []
    for name in ("L1", "L2"):
        doc = results["docs"][name]
        entries = [("base", doc["base"])]
        for bucket in ("levers", "diagnostics"):
            entries += [(lever, entry) for lever, entry in doc[bucket].items()]
        for label, entry in entries:
            if not entry.get("verapdf"):
                continue
            vp_rows.append(f"<tr><td>{name}</td><td>{label}</td>"
                           f"<td>{_vp(entry)}</td></tr>")

    images = []
    for (name, tag), paths in crops.items():
        for i, p in enumerate(paths, 1):
            images.append(f"<figure><img src='data:image/png;base64,{_img64(p)}' alt='{name} {tag} line {i}'>"
                          f"<figcaption class='sub'>{name} · {tag} · السطر {i} · الصورة من <code>{name}/{tag}</code></figcaption></figure>")

    # Pixel hashes: full values, one row per measured file; no hand-written "all identical".
    sha_rows = []
    all_same = True
    for name in ("L1", "L2"):
        doc = results["docs"][name]
        base_sha = doc["base"]["measure"]["pixel_sha256"]
        sha_rows.append(f"<tr><td>{name}</td><td>base</td><td class='lit'>{_esc(' · '.join(base_sha))}</td><td class='ok'>مرجع</td></tr>")
        for bucket in ("levers", "diagnostics"):
            for lever, entry in doc[bucket].items():
                shas = entry.get("pixel_sha256") or []
                same = entry.get("pixel_same", False)
                all_same = all_same and same
                sha_rows.append(f"<tr><td>{name}</td><td>{lever}</td>"
                                f"<td class='lit'>{_esc(' · '.join(shas)) or '—'}</td>"
                                f"<td class='{'ok' if same else 'bad'}'>{'SAME' if same else 'MOVED'}</td></tr>")
    pixel_sentence = ("الأساس وكل الرافعات والوسوم التشخيصية متطابقة بكسلًا (150dpi، PDFium)."
                      if all_same else "بعض الملفات حرّكت البكسل؛ انظر عمود SAME/MOVED — الملف المتحرك موقوف قبل القياس.")

    # Derive the verdict rows from the stored data; the prose is the author's interpretation.
    def exact_for(name: str, lever: str, bucket: str = "levers") -> list[str]:
        doc = results["docs"][name]
        return _exact_set(doc, doc[bucket][lever], order) if doc[bucket].get(lever) else []

    def vrow(item: str, verdict: str, klass: str, evidence: str) -> str:
        return f"<tr><td>{item}</td><td class='{klass}'>{verdict}</td><td>{evidence}</td></tr>"

    lever1_l1 = exact_for("L1", "lever1")
    lever1_l2 = exact_for("L2", "lever1")
    plain_l1 = exact_for("L1", "lever2-plain")
    plain_l2 = exact_for("L2", "lever2-plain")
    uniform_l1 = exact_for("L1", "lever2-uniform", "diagnostics")
    uniform_l2 = exact_for("L2", "lever2-uniform", "diagnostics")
    left_l1 = exact_for("L1", "lever1-left", "diagnostics")
    left_l2 = exact_for("L2", "lever1-left", "diagnostics")
    pixel_l1 = results["docs"]["L1"]["levers"]["lever1"]["pixel_same"]
    pixel_l2 = results["docs"]["L2"]["levers"]["lever1"]["pixel_same"]
    full_success = bool(meta.get("full_success"))
    full_evidence = ("كل القرّاء الستة exact للظهورين، والصورة SAME، وveraPDF 0/0 — الشرط تحقق."
                     if full_success else
                     f"لا رافعة تعطي exact للستة على السطرين معًا؛ L1={lever1_l1 or '—'} · L2={lever1_l2 or '—'}.")
    verdict_rows = [
        vrow("الرافعة ١ — PDFium", "مُثبت" if "pdfium" in lever1_l1 and "pdfium" in lever1_l2 else "مُثبت (غير محقق)",
             "ok" if "pdfium" in lever1_l1 and "pdfium" in lever1_l2 else "bad",
             f"PDFium بعد الرافعة ١: L1={lever1_l1} · L2={lever1_l2}؛ الصورة {'SAME' if pixel_l1 and pixel_l2 else 'MOVED'}."),
        vrow("الرافعة ١ — بقية القرّاء", "مُثبت (قياس)" if lever1_l1 or lever1_l2 else "—", "ok",
             f"المطابقون بعدها: L1={lever1_l1} · L2={lever1_l2}؛ من لم يُذكر يُفتّت (MuPDF)، أو يفقد Company (pdf.js)، أو يعكس (pdfminer) — الجدول الحرفي."),
        vrow("الرافعة ١ — المرساة يسارًا (كما في نصّ التكليف)", "مُثبت (فشل تشخيصي)" if not left_l1 and not left_l2 else "مُثبت (نجاح)",
             "bad" if not left_l1 and not left_l2 else "ok",
             f"قياس <code>lever1-left</code> على الستة: L1={left_l1 or 'لا أحد'} · L2={left_l2 or 'لا أحد'}؛ النسخة المخفية 3Tr تنتقل إلى نهاية السطر فتخرج «شركة» ناقصة، مع مسافة زائدة؛ لذلك اختيرت المراسي عند الحافة اليمنى، وهذا خروج معلن عن صياغة التكليف، لا نجاح خفي."),
        vrow("الرافعة ٢ (plain) — البثّ المزدوج", "مُثبت (فشل)" if "pdfium" not in plain_l1 and "pdfium" not in plain_l2 else "مُثبت (نجاح)",
             "bad" if "pdfium" not in plain_l1 and "pdfium" not in plain_l2 else "ok",
             f"المطابقون بعد plain: L1={plain_l1 or 'لا أحد'} · L2={plain_l2 or 'لا أحد'}؛ PDFium غير مطابق (بثّ مزدوج)، والوسم الصادق وحده لا يكفي."),
        vrow("الرافعة ٢ (uniform) — البثّ الواحد", "مُثبت (قياس، غير صالح للتوصية)" if "pdfium" in uniform_l1 and "pdfium" in uniform_l2 else "مُثبت (غير مطابق)",
             "bad",
             f"سلسلة marks موحّدة + U+200E؛ المطابقون بعدها: L1={uniform_l1 or 'لا أحد'} · L2={uniform_l2 or 'لا أحد'}؛ لكن <code>/ReversedChars</code> يغطي اللاتيني — وسم كاذب وفق ISO 32000-1 §14.8.2.3.3."),
        vrow("الرافعة ٢ (no-rev)", "مُثبت (مخالف للمعيار)", "bad",
             "العربية البصرية تخرج من <code>/ReversedChars</code>؛ يخالف قاعدة التمثيل في التكليف."),
        vrow("الرافعة ٣ (المصدر)", "مُثبت من المصدر", "ok",
             "لا مسار لـ<code>CloseTempLine()</code> داخل السطر بلا <code>\\r\\n</code>؛ الموضعان 770 و1360–1364، و<code>m_LineObj</code> غير موجود في chromium/8149؛ الأمر في §٧."),
        vrow("النجاح الكامل (الستة معًا)", "مُثبت" if full_success else "مُثبت (غير متحقق)",
             "ok" if full_success else "bad", full_evidence),
    ]

    commands = f"""<pre class='cmd'># 0) pin (the versions this page measured)
# Chrome for Testing {_esc(meta.get("chrome") or "?")}
# PDFium {_esc(meta.get('pdfium', '?'))}
# veraPDF {_esc(_verapdf_version(meta))}

# export WORK=/path/to/f2c-work   (the caller sets it; step 5 passes "$WORK" explicitly)
# 1) build both documents, apply every lever, enforce the pixel gate, measure the six readers
CHROME_PATH="$CHROME_PATH" .venv/bin/python experiments/f2c/f2c_probe.py --work "$WORK"

# 2) the probe's own gates (a missing fixture is a failure, not a skip)
.venv/bin/python experiments/f2c/f2c_selftest.py --work "$WORK"

# 3) the pixel gate alone (150 dpi, PDFium; the probe calls the same function)
.venv/bin/python scripts/render_sha.py --same "$WORK/L1/base.pdf" "$WORK/L1/lever1.pdf"

# 4) one measured row, literally
.venv/bin/python - <<'PY'
import json
r = json.load(open('experiments/f2c/results.json'))
print(json.dumps(r['docs']['L1']['levers']['lever1'], ensure_ascii=False, indent=1))
PY

# 5) veraPDF counts for one file (ua1 and 3b); $WORK is a positional argument, not a quoted heredoc
.venv/bin/python - "$WORK" <<'PY'
import sys
sys.path.insert(0, 'scripts')
from verapdf_json import failing_rules_detail
work = sys.argv[1]
for f in ('ua1', '3b'):
    print(f, len(failing_rules_detail(f'{{work}}/L1/lever1.pdf', f)))
PY

# 6) lever 3 source evidence (chromium/8149, cpdf_textpage.cpp)
curl -s 'https://chromium.googlesource.com/chromium/src/+/refs/heads/8149/core/fpdftext/cpdf_textpage.cpp?format=TEXT' \
  | base64 -d | sed -n '765,775p;1355,1365p'
# the same file has no m_LineObj member:
# curl ... | base64 -d | grep -n 'm_LineObj' || echo 'no m_LineObj'</pre>"""

    html_doc = f"""<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<title>F2C — المرحلة أ: الفحص البشري</title><style>{css}</style></head><body>
<h1>F2C — المرحلة أ: ترتيب السطر المختلط في كروم</h1>
<div class="sub">الفرع <code>{_esc(meta['branch'])}</code> · الأساس <code>{_esc(meta['base'])}</code> ·
التاريخ {_esc(meta['generated'])} · PDFium {_esc(meta['pdfium'])} · Chrome {_esc(meta.get('chrome') or '')} ·
veraPDF {_esc(_verapdf_version(meta))}</div>

<div class="note"><b>ما يفحصه الإنسان هنا:</b> الصفحة تبدو صحيحة قبل الإصلاح وبعده — العيب في <b>نص النسخ</b> لا في الرسم.
لذلك جدول النص الحرفي هو الدليل، والصورة تثبت أن الحبر لم يتحرك (<code>sha256</code> 150dpi).</div>

<div class="note"><b>تعريف النجاح المستخدم (ثابت في <code>meta.criteria</code>):</b> {_esc(meta.get('criteria'))}</div>
<div class="note"><b>انحراف معلن:</b> نصّ التكليف يطلب المراسي يسار السطر، والتصميم العامل يستخدم الحافة اليمنى. حالة الانحراف: {_esc((meta.get('deviation') or {}).get('status'))}؛ القياس: {_esc((meta.get('deviation') or {}).get('measurement'))}.</div>

<h2>١ · الحكم المختصر — المرشّحان</h2>
<table><thead><tr><th>السطر</th><th>الرافعة</th><th>الصورة</th><th>مطابق بعد</th><th>كان مطابقًا قبل</th><th>veraPDF (ua1 · 3b)</th><th>العدد</th></tr></thead>
<tbody>{summary}</tbody></table>
<div class="note"><b>انحدار صريح:</b> {_esc(str(meta.get('regressed')))}؛ أي قارئ كان exact قبل الرافعة وصار غيرها مسجَّل هنا، ولا يدخل أي منهما «نجاحًا».</div>

<h2>٢ · الحكم المختصر — التشخيصات (ليست مرشّحات)</h2>
<div class="note">{_esc(meta.get('lever2_stop'))}<br><b>الاستشارة:</b> {_esc((meta.get('lever2_consult') or {}).get('who'))} — {_esc((meta.get('lever2_consult') or {}).get('decision'))}</div>
<table><thead><tr><th>السطر</th><th>الرافعة</th><th>الصورة</th><th>مطابق بعد</th><th>كان مطابقًا قبل</th><th>veraPDF (ua1 · 3b)</th><th>العدد</th></tr></thead>
<tbody>{diag_summary}</tbody></table>

<h2>٣ · السطران</h2>
<table><thead><tr><th>المستند</th><th>المتوقع منطقيًّا</th><th>حالة PDFium قبل</th><th>حالة PDFium بعد — الرافعة ١</th></tr></thead><tbody>
<tr><td>L1 (2R/2L)</td><td class="lit">{_esc(results['docs']['L1']['expected'])}</td>
<td class="lit">{_win(_reader_windows(results['docs']['L1']['base']))}</td>
<td class="lit">{_win(_reader_windows(results['docs']['L1']['levers']['lever1']))}</td></tr>
<tr><td>L2 (3R/2L)</td><td class="lit">{_esc(results['docs']['L2']['expected'])}</td>
<td class="lit">{_win(_reader_windows(results['docs']['L2']['base']))}</td>
<td class="lit">{_win(_reader_windows(results['docs']['L2']['levers']['lever1']))}</td></tr>
</tbody></table>

<h2>٤ · الصورة والهاش (قبل/بعد)</h2>
<div class="note">{_esc(pixel_sentence)}</div>
<div class="crop">{''.join(images)}</div>
<h3>sha256 الكامل لكل ملف (150dpi، كل الصفحات)</h3>
<table><thead><tr><th>المستند</th><th>الملف</th><th>sha256</th><th>الحكم</th></tr></thead><tbody>
{''.join(sha_rows)}</tbody></table>

<h2>٥ · النص الحرفي لكل قارئ (المرشّحون والتشخيصات)</h2>
<div class="sub">النافذة حرفية كما خرجت؛ قد تضم سطرًا مجاورًا دمجه القارئ (مثل عنوان الفاتورة أو عمود المشتري). الحكم <code>not-exact/fragmented</code> لا يعدّها نجاحًا. السطران المطلوبان هما الترويسة والبطاقة، لا أي نافذة واحدة.</div>
{literals}

<h2>٦ · veraPDF</h2>
<div class="sub">الإصدار: <code>{_esc(_verapdf_version(meta))}</code>؛ القارئ واحد: <code>scripts/verapdf_json.py</code>؛ المطابقة على اسم الملف الشخصي بالضبط.</div>
<table><thead><tr><th>المستند</th><th>الملف</th><th>ua1 · 3b</th></tr></thead><tbody>
{''.join(vp_rows)}</tbody></table>

<h2>٧ · الأوامر التي تعيد كل رقم</h2>
{commands}

<h2>٨ · الحكم الموسوم</h2>
<table><thead><tr><th>البند</th><th>الحكم</th><th>الدليل</th></tr></thead><tbody>
{''.join(verdict_rows)}
</tbody></table>
<div class="note"><b>الوسوم:</b> «مُثبت» = له أمر أو ملف في هذا التقرير يعيده؛ «مرجّح» = فرضية آلية لم تُقس هنا؛
«مجهول» = لم يُفحص. لا حكم جملي يخفي تفصيلًا.</div>

<h2>٩ · الاستشارة والتحكيم المستقل</h2>
<div class="note">
<b>Claude (Opus، جولة مراجعة الخطة) — رأي خارجي، مرجّح:</b> توقّع فشل الرافعة ١ وشرط توحيد سلسلة marks في الرافعة ٢. القياس صحّح جزءًا من توقعه:
الرافعة ١ تُصلح PDFium، وPDFKit/poppler يبقيان مطابقين، إذا بُني كل وحدة في <code>BT…ET</code> مستقل بـ<code>Tm</code> مطلق، وفصل المراسي ٠٫٥em،
وأُبقيت النسخ المخفية في موضعها. وأكّد القياس توقّعه في: البثّ المزدوج عند تغيّر سلسلة marks، وحاجة 3R/2L إلى <code>U+200E</code>.
نسخة PDFium المقيسة <code>159.0.8149.0@sourcebuild-toolchained</code> تطابق <code>chromium/8149</code>.
<br><b>Qwen3.8-max (تحكيم مستقل) — رأي خارجي، مرجّح:</b> حكم بأن <code>no-rev</code> و<code>rev-whole</code> غير مطابقين للمعيار، وأن البنية الصادقة الوحيدة
هي <code>Span</code> خارجي و<code>/ReversedChars</code> على العربي وحده — وهي نفسها التي قاسها المسبار فأنتجت <b>بثًّا مزدوجًا</b> في PDFium.
<br><b>استشارة التوقّف:</b> بعد فشل <code>plain</code> و<code>plain-lrm</code>، سُجّلت استشارة Qwen في
<code>experiments/f2c/CONSULT-STOP.md</code>: القرار (ب) — إيقاف الرافعة ٢ كمرشّح، وإبقاء
<code>uniform</code>/<code>no-rev</code> تشخيصات بعد التوقّف خارج حكم المرشّح.
</div>

<h2>١٠ · ما لم يُثبت</h2>
<ul>
<li>لم تُقَس الرافعة ١ أو ٢ على مستندات غير هاتين الفاتورتين؛ الحكم مقيد بهذين السطرين.</li>
<li>لم يُقَس أثر التعديل على البحث داخل Chrome (find) ولا على التحديد.</li>
<li>«النجاح» هنا هو نصّ السطر بعد إسقاط Cf؛ لم يُحكم على تجربة القراءة الكاملة للمستند.</li>
<li>لم تُقَس الرافعة ٣ بمسبار PDF، لأن المصدر يثبت غياب الانقسام داخل السطر؛ هذا استنتاج من المصدر، لا قياس مستند.</li>
<li>التشخيص <code>lever1-left</code> قيس على الستة وكلهم ✘؛ PDFium هو سبب اختيار المراسي عند اليمين لا نجاحًا بديلًا.</li>
</ul>

<div class="sub">هذه الصفحة مولَّدة من <code>results.json</code>. كل رقم في الجداول مسحوب من الملف؛
العناوين والشروح النصية مكتوبة بواسطة المؤلف. القياسات في <code>experiments/f2c/results.json</code>، والأوامر في القسم ٧.</div>
</body></html>"""
    out_html.parent.mkdir(parents=True, exist_ok=True)
    out_html.write_text(html_doc, encoding="utf-8")
    print("wrote", out_html)
