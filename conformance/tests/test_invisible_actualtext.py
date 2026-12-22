#!/usr/bin/env python3
"""`invisible-format` judges the text AS READ: a closed `/Span /ActualText` scope is read by its value.

The text-layer repair writes every drawn tashkeel mark glyph with `U+200B` in its ToUnicode and wraps the
hoisted marks in `/Span <</ActualText <FEFF0009>>> BDC … EMC` — a reader copies the value (a tab, or nothing),
not the U+200B. The checker used to count the painted layer, so it failed files whose copied text carries no
hidden character at all (measured: 161 in report.pdf and 27 in guide-v3-ar.pdf sit inside 87 / 41 scopes,
and PDFium, PDFKit, MuPDF and poppler all return 0 of them).

The rule now, in `mcid_text.scan` (the same walk; no second reading) + `structure.file_checks`:
  · a closed marked-content scope whose property list carries `/ActualText` contributes the value and its
    drawn glyph text is replaced (PDF 32000-1 §14.9.4);
  · still failing, named in the check's reason:
      - a hidden character OUTSIDE any /ActualText scope,
      - a hidden character INSIDE the /ActualText value itself,
      - an /ActualText scope never closed (it covers only part of the drawn text).

Mutations — built on the corpus case `bld-heading` (both tier-1 readers exact) by rewriting the heading
font's ToUnicode for the letter `ع` to U+200B and wrapping the two shows of that code in a `/Span /ActualText`:
  1. `mut:outside-actualtext-fails`      — the U+200B glyphs drawn, no scope        → verdict FAIL, invisible-format fail
  2. `mut:inside-actualtext-value-fails` — the value itself carries a U+200B        → verdict FAIL, invisible-format fail
  3. `mut:drawn-in-correct-actualtext-passes` — the same drawn U+200B inside a
     correct scope whose value is the letter it stands for                          → verdict PASS, invisible-format pass
  4. `mut:partial-coverage-fails`        — only one of the two shows wrapped       → verdict FAIL (the other is outside)
  5. `mut:unclosed-scope-fails`          — a scope left open to end of content     → verdict FAIL (covers only part)
  control: the OLD rule (count hidden in the painted layer `scan["text"]`) fails all of 1–3 and 4; the new rule
  agrees on 1, 2 and 4 and differs on 3 only.
  6. THE XOBJECT DOOR (PR #101) + /ActualText: a running header drawn in a Form XObject, called by `Do` under
     `/Artifact /Type /Pagination`, whose glyph text U+200B is inside a `/Span /ActualText` carrying the header —
     the scope inside the form (`xobject:actualtext-inside-form-*`) and on the page around the `Do`
     (`xobject:actualtext-around-do-*`). Measured: the text as read is the value (no U+200B, the hidden glyphs
     counted as replaced) and the /Pagination bag is the value, matching the furniture reference characters.
     Reader boundary (measured, named): tier-1 readers do not apply /ActualText inside a form — pdfium drops the
     wrapped RTL line, pdfkit reads the glyphs — so the overall verdict stays FAIL, never a silent pass.
"""
import os
import re
import sys
import tempfile

import pikepdf

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, REPO)
os.chdir(REPO)

from conformance import certificate  # noqa: E402
from conformance.adapters import chrome  # noqa: E402
from conformance.checks import mcid_text  # noqa: E402
from conformance.corpus import cases as corpus_cases  # noqa: E402

ZW = "\u200b\u200c\u200d\u2060"
fails = []
ran = []


def check(name, ok, detail=""):
    ran.append(name)
    print(("PASS " if ok else "FAIL ") + name + (" - " + detail if detail else ""))
    if not ok:
        fails.append(name)


def ins(op, *args):
    return pikepdf.ContentStreamInstruction(list(args), pikepdf.Operator(op))


def count_zw(text):
    return sum(1 for ch in text if ch in ZW)


def old_rule(pdf_path):
    """THE RULE BEFORE: hidden characters in the painted layer (glyph ToUnicode only, /ActualText ignored)."""
    scan = mcid_text.scan(pdf_path)
    return count_zw("\n".join(scan["text"].values()))


def rewrite_tu(pdf, fontname, code_hex, new_hex):
    """Map one code of a font's ToUnicode to another Unicode value (the mutation's drawn U+200B)."""
    font = pdf.pages[0].obj["/Resources"]["/Font"][pikepdf.Name(fontname)]
    cmap = font["/ToUnicode"].read_bytes().decode("latin-1")
    m = re.search(r"<%s>\s+<[0-9A-Fa-f]{4}>" % code_hex, cmap)
    if not m:
        raise SystemExit(f"no ToUnicode entry for {code_hex} in {fontname}")
    new = cmap[:m.start()] + f"<{code_hex}> <{new_hex}>" + cmap[m.end():]
    font["/ToUnicode"] = pdf.make_stream(new.encode("latin-1"))


def shows_of(instr, code_hex):
    """Indices of the `Tj` shows whose bytes are exactly that single two-byte code."""
    return [i for i, x in enumerate(instr) if str(x.operator) == "Tj"
            and mcid_text._string_bytes(x.operands[0]).hex().upper() == code_hex.upper()]


def wrap(instr, targets, value):
    """Put `/Span <</ActualText (value)>>` around each `Tj` show at `targets`."""
    out = []
    for i, x in enumerate(instr):
        if i in targets:
            out.append(ins("BDC", pikepdf.Name("/Span"), pikepdf.Dictionary(ActualText=pikepdf.String(value))))
            out.append(x)
            out.append(ins("EMC"))
        else:
            out.append(x)
    return out


tmp = tempfile.mkdtemp(prefix="inv-actualtext-")
case = corpus_cases.by_id(["bld-heading"])[0]
truth = "\n".join(b["text"] for b in case["blocks"])
base = os.path.join(tmp, "base.pdf")
chrome.render_case(case, base, "chrome")
with pikepdf.open(base) as pdf:
    instr0 = list(pikepdf.parse_content_stream(pdf.pages[0]))
# the heading letter «ع» (code 058D in /F4) appears twice — two single-code shows
idx = shows_of(instr0, "058D")
if len(idx) != 2:
    raise SystemExit(f"expected two shows of the heading's «ع» (058D), found {idx}")

base_cert = certificate.certify(base, truth_text=truth)
base_scan = mcid_text.scan(base)
check("base:clean-file-passes", base_cert["verdict"] == "PASS" and old_rule(base) == 0
      and "actualtext" in base_scan and base_scan["actualtext"]["scopes"] == 0,
      f"verdict {base_cert['verdict']} · painted hidden 0 · scopes 0")


def build(name, wrap_idx, value, tu=("058D", "200B"), extra=None):
    with pikepdf.open(base) as pdf:
        rewrite_tu(pdf, "/F4", tu[0], tu[1])
        newinstr = wrap(instr0, set(wrap_idx), value)
        if extra is not None:
            newinstr = newinstr + extra
        pdf.pages[0].obj["/Contents"] = pdf.make_stream(pikepdf.unparse_content_stream(newinstr))
        path = os.path.join(tmp, name + ".pdf")
        pdf.save(path)
        return path


def invisible(cert):
    return next(c for c in cert["checks"] if c["id"] == "invisible-format")


# 1. U+200B drawn OUTSIDE any /ActualText scope → fails
m_out = build("outside", [], "x")
c_out = certificate.certify(m_out, truth_text=truth)
s_out = mcid_text.scan(m_out)
iv = invisible(c_out)
check("mut:outside-actualtext-fails", c_out["verdict"] == "FAIL" and iv["status"] == "fail"
      and "2 outside any /ActualText scope" in iv["reason"]
      and count_zw("\n".join(s_out["text_read"].values())) == 2,
      iv["reason"][:120])

# 2. U+200B inside the /ActualText VALUE itself → fails
m_in = build("inside", idx, "ع\u200b")
c_in = certificate.certify(m_in, truth_text=truth)
s_in = mcid_text.scan(m_in)
iv = invisible(c_in)
check("mut:inside-actualtext-value-fails", c_in["verdict"] == "FAIL" and iv["status"] == "fail"
      and "2 inside an /ActualText value" in iv["reason"] and s_in["actualtext"]["hidden_in_values"] == 2,
      iv["reason"][:120])

# 3. the drawn U+200B glyphs inside a CORRECT /ActualText span → passes (verdict PASS, both readers exact)
m_ok = build("good", idx, "ع")
c_ok = certificate.certify(m_ok, truth_text=truth)
s_ok = mcid_text.scan(m_ok)
iv = invisible(c_ok)
check("mut:drawn-in-correct-actualtext-passes", c_ok["verdict"] == "PASS" and iv["status"] == "pass"
      and s_ok["actualtext"] == {"scopes": 2, "hidden_replaced": 2, "hidden_in_values": 0, "unclosed": 0}
      and c_ok["readers"]["pdfium"]["exact"] == 1.0 and c_ok["readers"]["pdfkit"]["exact"] == 1.0,
      f"verdict {c_ok['verdict']} · act {s_ok['actualtext']} · exact pdfium/pdfkit 1/1")
# the painted layer still carries the 2 hidden characters the scope replaced (the rule did not hide anything)
check("mut:painted-layer-still-has-them",
      old_rule(m_ok) == 2 and s_ok["actualtext"]["hidden_replaced"] == 2
      and iv["reason"].startswith("no invisible joiner in the text as read"),
      f"painted hidden {old_rule(m_ok)} → replaced by the scope value")

# 4. a scope that covers only PART of the drawn text (one of the two shows) → fails (the other is outside)
m_part = build("partial", [idx[0]], "ع")
c_part = certificate.certify(m_part, truth_text=truth)
s_part = mcid_text.scan(m_part)
iv = invisible(c_part)
check("mut:partial-coverage-fails", c_part["verdict"] == "FAIL" and iv["status"] == "fail"
      and "1 outside any /ActualText scope" in iv["reason"] and s_part["actualtext"]["scopes"] == 1
      and s_part["actualtext"]["hidden_replaced"] == 1,
      iv["reason"][:120])

# 5. a scope left open when the content ends (it would replace only its covered glyphs) → fails, named
m_open = build("unclosed", idx, "ع", extra=[
    ins("BDC", pikepdf.Name("/Span"), pikepdf.Dictionary(ActualText=pikepdf.String("x")))])
c_open = certificate.certify(m_open, truth_text=truth)
s_open = mcid_text.scan(m_open)
iv = invisible(c_open)
check("mut:unclosed-scope-fails", c_open["verdict"] == "FAIL" and iv["status"] == "fail"
      and "not closed when the content ends" in iv["reason"] and "covers only part of the drawn text" in iv["reason"]
      and s_open["actualtext"]["unclosed"] == 1 and c_open["readers"]["pdfium"]["exact"] == 1.0,
      iv["reason"][:140])

# control — the OLD rule vs the NEW rule on the same mutations: same on 1, 2, 4; differs on 3 only
new = {"outside": invisible(c_out)["status"], "inside": invisible(c_in)["status"],
       "good": invisible(c_ok)["status"], "partial": invisible(c_part)["status"]}
old = {k: ("fail" if old_rule(p) else "pass") for k, p in
       (("outside", m_out), ("inside", m_in), ("good", m_ok), ("partial", m_part))}
check("control:old-rule-same-on-first-two", old["outside"] == new["outside"] == "fail"
      and old["inside"] == new["inside"] == "fail", f"old {old} · new {new}")
check("control:new-rule-differs-only-on-correct-span", old["good"] == "fail" and new["good"] == "pass"
      and old["partial"] == new["partial"] == "fail", f"old {old} · new {new}")

# ============================================================== 6. THE HEADER IN A FORM XOBJECT
# The XObject door (PR #101) + the /ActualText reading (this branch): a running header drawn in a Form
# XObject, called by `Do` under `/Artifact /Type /Pagination`, whose glyph text U+200B sits inside a
# `/Span /ActualText` whose value is the header itself. Two placements, both measured on the verdict:
#   A. the scope inside the Form XObject (the XObject's own stream wraps its shows);
#   B. the scope on the page around the `Do` call (the value crosses into the form through ctx).
# In both: the text as read is the value; the value — not the hidden glyphs — counts in the header bag;
# `pagination-text` passes against the furniture reference; `invisible-format` passes.
from conformance.checks import metrics, pagination  # noqa: E402

HEADER = "عنوان عريض"
TRUTH2 = truth + "\n" + truth
REF2 = HEADER + "\n" + HEADER


def block_range(instr, mcid):
    depth, start = 0, None
    for i, x in enumerate(instr):
        op = str(x.operator)
        if op in ("BMC", "BDC"):
            depth += 1
            if start is None and op == "BDC" and len(x.operands) > 1:
                d = x.operands[1]
                try:
                    if hasattr(d, "get") and d.get("/MCID") is not None and int(d.get("/MCID")) == mcid:
                        start = i
                except Exception:
                    pass
        elif op == "EMC":
            depth -= 1
            if start is not None and depth == 0:
                return start, i
    return None


def two_page(pdf, page1_instr, path, page2_instr=None):
    page2_instr = page1_instr if page2_instr is None else page2_instr
    pdf.pages[0].obj["/Contents"] = pdf.make_stream(pikepdf.unparse_content_stream(page1_instr))
    mb = pdf.pages[0].MediaBox
    p2 = pdf.add_blank_page(page_size=(float(mb[2]), float(mb[3])))
    p2.obj["/Resources"] = pdf.pages[0].obj["/Resources"]
    p2.obj["/Contents"] = pdf.make_stream(pikepdf.unparse_content_stream(page2_instr))
    pdf.save(path)


def add_form(pdf, name, content, resources, bbox=(0, 0, 2000, 200)):
    fm = pdf.make_stream(pikepdf.unparse_content_stream(content))
    fm["/Type"] = pikepdf.Name("/XObject")
    fm["/Subtype"] = pikepdf.Name("/Form")
    fm["/BBox"] = pikepdf.Array(list(bbox))
    fm["/Resources"] = resources
    res = pdf.pages[0].obj["/Resources"]
    if "/XObject" not in res:
        res["/XObject"] = pdf.make_indirect(pikepdf.Dictionary())
    res["/XObject"][pikepdf.Name(name)] = fm
    return fm


def form_resources_with_hidden_heading(pdf, code):
    """Page resources with the heading font CLONED and its ToUnicode for «ع» → U+200B — the header's copy
    only, so the tagged body heading keeps its real letter."""
    res = pdf.pages[0].obj["/Resources"]
    font_name = None
    for x in inner:
        if str(x.operator) == "Tf" and x.operands:
            font_name = str(x.operands[0])
            break
    font = res["/Font"][pikepdf.Name(font_name)]
    cmap = font["/ToUnicode"].read_bytes().decode("latin-1")
    m = re.search(r"<%s>\s+<0639>" % code, cmap, re.I)
    if not m:
        raise SystemExit(f"no ToUnicode entry {code} → 0639 in {font_name}")
    new_cmap = cmap[:m.start()] + f"<{code}> <200B>" + cmap[m.end():]
    clone = pikepdf.Dictionary({k: v for k, v in font.items()})
    clone["/ToUnicode"] = pdf.make_stream(new_cmap.encode("latin-1"))
    fonts = pikepdf.Dictionary({k: v for k, v in res["/Font"].items()})
    fonts[pikepdf.Name(font_name)] = pdf.make_indirect(clone)
    res2 = pikepdf.Dictionary({k: v for k, v in res.items()})
    res2["/Font"] = pdf.make_indirect(fonts)
    return pdf.make_indirect(res2)


def with_form_header(instr, rng, name, span_value=None):
    """`/name Do` drawn right after `rng` inside /Artifact /Type /Pagination; `span_value` puts the
    /Span /ActualText scope on the page around the Do call (otherwise the scope lives in the form)."""
    open_mark = ins("BDC", pikepdf.Name("/Artifact"), pikepdf.Dictionary(Type=pikepdf.Name("/Pagination")))
    call = [ins("Do", pikepdf.Name(name))]
    if span_value is not None:
        call = [ins("BDC", pikepdf.Name("/Span"), pikepdf.Dictionary(ActualText=pikepdf.String(span_value)))] \
            + call + [ins("EMC")]
    return (list(instr[:rng[1] + 1]) + [ins("q"), ins("cm", 1, 0, 0, 1, 0, 100), open_mark]
            + call + [ins("EMC"), ins("Q")] + list(instr[rng[1] + 1:]))


with pikepdf.open(base) as _pdf:
    _instr = list(pikepdf.parse_content_stream(_pdf.pages[0]))
_rng0 = block_range(_instr, 0)
inner = list(_instr[_rng0[0] + 1:_rng0[1]])          # the heading drawing ops only (no BDC/EMC wrapper)
_fname = next(str(x.operands[0]) for x in inner if str(x.operator) == "Tf" and x.operands)
with pikepdf.open(base) as _pdf:
    _res = _pdf.pages[0].obj["/Resources"]
    _cm = _res["/Font"][pikepdf.Name(_fname)]["/ToUnicode"].read_bytes().decode("latin-1")
_hm = re.search(r"<([0-9A-Fa-f]{4})>\s+<0639>", _cm)
HEAD_CODE = _hm.group(1).upper()

# A. the scope INSIDE the Form XObject
with pikepdf.open(base) as pdf:
    res2 = form_resources_with_hidden_heading(pdf, HEAD_CODE)
    content = ([ins("BDC", pikepdf.Name("/Span"), pikepdf.Dictionary(ActualText=pikepdf.String(HEADER)))]
               + inner + [ins("EMC")])
    add_form(pdf, "/Fm0", content, res2)
    p_a = os.path.join(tmp, "xactual-form.pdf")
    two_page(pdf, with_form_header(_instr, _rng0, "/Fm0"), p_a)

# B. the scope ON THE PAGE around the `Do` call
with pikepdf.open(base) as pdf:
    res2 = form_resources_with_hidden_heading(pdf, HEAD_CODE)
    add_form(pdf, "/Fm0", inner, res2)
    p_b = os.path.join(tmp, "xactual-do.pdf")
    two_page(pdf, with_form_header(_instr, _rng0, "/Fm0", span_value=HEADER), p_b)

for tag, path in (("inside-form", p_a), ("around-do", p_b)):
    xc = certificate.certify(path, truth_text=TRUTH2, furniture_text=REF2)
    xs = mcid_text.scan(path)
    xiv = invisible(xc)
    bag_x = pagination.bag(xs)
    ref_x = pagination._nonspace(metrics.N(REF2))
    pages_x = pagination.page_texts(xs)
    painted_x = count_zw("\n".join(xs["text"].values()))
    read_x = count_zw("\n".join(xs["text_read"].values()))
    # 1. THE TEXT AS READ: the header in the XObject reads as the scope's value — no U+200B in the reading,
    #    and the scope's 2 hidden glyphs per page are counted as replaced (4 over the two pages).
    check(f"xobject:actualtext-{tag}-reads-value",
          xiv["status"] == "pass" and read_x == 0 and painted_x == 4
          and xs["actualtext"] == {"scopes": 2, "hidden_replaced": 4, "hidden_in_values": 0, "unclosed": 0}
          and xs["text_read"].get((1, -1)) == HEADER and xs["text_read"].get((2, -1)) == HEADER,
          f"text_read (p,-1) {xs['text_read'].get((1, -1))!r} · act {xs['actualtext']} · "
          f"painted {painted_x} → read {read_x} · invisible-format {xiv['status']}")
    # 2. COUNTED IN THE HEADER: the /Artifact /Pagination bag is the value (not the hidden glyphs), its
    #    characters are the furniture reference's (TXT-7), on both pages.
    check(f"xobject:actualtext-{tag}-counts-in-header",
          bag_x == ref_x and sum(bag_x.values()) == sum(ref_x.values())
          and all(HEADER in metrics.N(t) and not count_zw(t) for t in pages_x.values())
          and len(pages_x) == 2,
          f"bag {sum(bag_x.values())} chars = reference {sum(ref_x.values())} · pages {sorted(pages_x)}")
    # 3. READER BOUNDARY, measured: the tier-1 readers do not apply /ActualText inside a Form XObject
    #    (or around its Do) — pdfium drops the wrapped RTL line, pdfkit reads the glyphs (a letter missing).
    #    So the overall verdict stays FAIL: the checker never turns a reading into PASS on text the reader
    #    itself does not read (CHK-2). The header is excluded only when the reader's own reading supports it.
    exacts = {k: v["exact"] for k, v in xc["readers"].items()}
    check(f"xobject:actualtext-{tag}-verdict-fails-on-readers",
          xc["verdict"] == "FAIL" and xc["readers"]["pdfium"]["exact"] < 1.0
          and xc["readers"]["pdfkit"]["exact"] < 1.0
          and next(c for c in xc["checks"] if c["id"] == "pagination-text")["status"] == "fail",
          f"verdict {xc['verdict']} · reader exacts {exacts}")

print(f"\nINVISIBLE-ACTUALTEXT CONTROLS: {len(ran)} checked · base {case['id']!r} · fixture {os.path.basename(tmp)}")
if fails:
    print(f"TEST FAILED — {fails}")
    raise SystemExit(1)
print("INVISIBLE-ACTUALTEXT GUARD PASSED")
