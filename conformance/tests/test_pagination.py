#!/usr/bin/env python3
"""TXT-7 guard: the header/footer — `/Artifact` with `/Type /Pagination` — is excluded only by the ONE
predicate, and the exclusion never stands without its own independent reference.

The amended standard (draft 0.4, §TXT-7, 21 December 2026): the header/footer is excluded from the
comparison ONLY when it is marked `/Artifact` with `/Type /Pagination` AND its own text matches an
independent reference text by the same exact match; without that reference no match is claimed; what of it
appears on one page is named in the report with its page. The «repeated only» condition of round 2 is gone.

The predicate is an INTERLEAVING: the reader's words are a shuffle of the reference text's words and the
header/footer reference's words, each sequence in its own order, nothing added, nothing lost — decided by a
dynamic program (`pagination._interleaves`), never by a greedy embedding. Tied to the file: the reference's
characters are the characters drawn inside `/Artifact /Pagination`.

Controls, each of which fails by name (and on the verdict where the audit asked for the verdict):
  1. THE DP AND ITS TIES — ambiguous prefix accepted (truth «نص القسم الأول.» with a header «نص الفرع
     الأول.» repeated at the top: a greedy embedding fails on it, the interleaving accepts it); wrong order,
     wrong length and mismatched characters rejected; an empty header reference is the plain exact match.
  2. BASE FIXTURE `bld-heading` (both tier-1 readers exact) — no `/Artifact /Pagination` text: the bag is
     empty and the verdict is unchanged (PASS, exact = N(out) == N(truth) for every reader).
  3. GOOD RUNNING HEADER + REFERENCE = PASS; the raw reading is NOT N-equal (the exclusion is what passes it).
  4. SAME GOOD HEADER, NO REFERENCE — NOT PASS: `exact` stays 0, `pagination-text` says NOT CHECKED.
  5. BROKEN BODY, HEADER REPEATS THE BODY LINE — the character multiset alone would accept it; the verdict
     is FAIL with the reference (`pagination-text` fails) and FAIL without it.
  6. LETTER TRANSPOSED IN THE HEADER — FAIL (same multiset, the reference catches it).
  7. HEADER WITHOUT `/Type /Pagination` (bare `/Artifact`) — not excluded: `exact` 0, FAIL.
  8. REAL PARAGRAPH IN A BARE `/Artifact` — FAIL from `pagination-content`, naming word and page.
  9. TEXT WITH NO MARKING AT ALL — FAIL from `all-text-tagged`.
 10. (أ) PARAGRAPH CARRYING ITS /MCID INSIDE `/Artifact` — FAIL from `artifact-nesting`, naming the words
     and the page (the verdict-level gap of round 2).
 11. `/Artifact` INSIDE MARKED TEXT — FAIL from `artifact-nesting` too.
 12. (ج) SINGLE-PAGE DOCUMENT WITH A HEADER/FOOTER AND ITS REFERENCE — PASS (was FAIL under the «repeated»
     rule); a transposed letter in it FAILS; without the reference NOT PASS.
 13. (ب) HEADER THAT STARTS WITH THE WORD THE BODY STARTS WITH — PASS with its reference (see 1 for why a
     greedy embedding would refuse it); with a transposed letter FAILS.
 14. (ج) HEADER WHOSE TITLE CHANGES FROM PAGE TO PAGE — PASS with its reference; transposed letter FAILS.
 15. THE REPORT lists the excluded text page by page and names the one-page block with its page.
 16. HEADER IN A FORM XOBJECT — the marking lives in the caller (`BDC /Artifact /Pagination` around `/Fm Do`),
     the shows in the form: the kind crosses `Do`. Header with its reference PASSES; a transposed letter in
     the same XObject header FAILS.
 17. REAL PARAGRAPH ONLY IN AN XOBJECT UNDER A BARE /Artifact — its /MCID kept: FAIL from `artifact-nesting`;
     plain shows with no /MCID: FAIL from `pagination-content`, naming the word and the page.
"""
import os
import sys
import tempfile
from collections import Counter

import pikepdf

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, REPO)
os.chdir(REPO)

from conformance import certificate  # noqa: E402
from conformance.adapters import chrome  # noqa: E402
from conformance.checks import metrics, mcid_text, pagination  # noqa: E402
from conformance.corpus import cases as corpus_cases  # noqa: E402
from conformance.readers import text_many  # noqa: E402

fails = []
ran = []


def check(name, ok, detail=""):
    ran.append(name)
    print(("PASS " if ok else "FAIL ") + name + (" - " + detail if detail else ""))
    if not ok:
        fails.append(name)


def ins(op, *args):
    return pikepdf.ContentStreamInstruction(list(args), pikepdf.Operator(op))


def block_range(instr, mcid):
    """(start, end) inclusive indices of the BDC..EMC block whose dict carries /MCID mcid."""
    depth, start = 0, None
    for i, ins_ in enumerate(instr):
        op = str(ins_.operator)
        if op in ("BMC", "BDC"):
            depth += 1
            if start is None and op == "BDC" and len(ins_.operands) > 1:
                d = ins_.operands[1]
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


def copy_block(instr, rng, kind="pagination", swap=False):
    """The block re-marked as a /Artifact: 'pagination' -> BDC /Type /Pagination; 'bare' -> BMC /Artifact.
    `swap` transposes the 2nd and 3rd glyph shows (a letter reversed inside the text)."""
    blk = list(instr[rng[0]:rng[1] + 1])
    if kind == "pagination":
        blk[0] = ins("BDC", pikepdf.Name("/Artifact"), pikepdf.Dictionary(Type=pikepdf.Name("/Pagination")))
    else:
        blk[0] = ins("BMC", pikepdf.Name("/Artifact"))
    if swap:
        idx = [i for i, x in enumerate(blk) if str(x.operator) == "Tj"]
        a, b = idx[1], idx[2]
        blk[a], blk[b] = ins("Tj", blk[b].operands[0]), ins("Tj", blk[a].operands[0])
    return blk


def remark(instr, rng, kind="pagination", swap=False):
    """The stream with the block at `rng` re-marked in place (same length)."""
    blk = copy_block(instr, rng, kind=kind, swap=swap)
    return list(instr[:rng[0]]) + blk + list(instr[rng[1] + 1:])


def drop(instr, rng):
    """The stream without the block at `rng` (the structure tree is left as it is: only the stream is read)."""
    return list(instr[:rng[0]]) + list(instr[rng[1] + 1:])


def with_header(instr, rng, header, dy=100):
    """The page content with the header block inserted right after `rng`, translated `dy` points up."""
    return (list(instr[:rng[1] + 1]) + [ins("q"), ins("cm", 1, 0, 0, 1, 0, dy)] + header + [ins("Q")]
            + list(instr[rng[1] + 1:]))


def inner_block(instr, rng):
    """The drawing operations of the block at `rng` without its BDC..EMC wrapper (so no /MCID, no Artifact)."""
    return list(instr[rng[0] + 1:rng[1]])


def swap_tj(ops, a=1, b=2):
    """The operations with the 2nd and 3rd glyph shows transposed (a letter reversed inside the text)."""
    ops = list(ops)
    idx = [i for i, x in enumerate(ops) if str(x.operator) == "Tj"]
    ops[idx[a]], ops[idx[b]] = ins("Tj", ops[idx[b]].operands[0]), ins("Tj", ops[idx[a]].operands[0])
    return ops


def add_form(pdf, name, content, bbox=(0, 0, 2000, 200)):
    """A Form XObject `name` holding `content`, with the page resources — drawn later by `/name Do`."""
    fm = pdf.make_stream(pikepdf.unparse_content_stream(content))
    fm["/Type"] = pikepdf.Name("/XObject")
    fm["/Subtype"] = pikepdf.Name("/Form")
    fm["/BBox"] = pikepdf.Array(bbox)
    fm["/Resources"] = pdf.pages[0].obj["/Resources"]
    res = pdf.pages[0].obj["/Resources"]
    if "/XObject" not in res:
        res["/XObject"] = pdf.make_indirect(pikepdf.Dictionary())
    res["/XObject"][pikepdf.Name(name)] = fm
    return fm


def with_form_header(instr, rng, name="/Fm0", wrapper="pagination", dy=100):
    """The page content with `/name Do` drawn right after `rng` inside `/Artifact` (typed /Pagination or bare)."""
    if wrapper == "pagination":
        open_mark = ins("BDC", pikepdf.Name("/Artifact"), pikepdf.Dictionary(Type=pikepdf.Name("/Pagination")))
    else:
        open_mark = ins("BMC", pikepdf.Name("/Artifact"))
    return (list(instr[:rng[1] + 1]) + [ins("q"), ins("cm", 1, 0, 0, 1, 0, dy), open_mark,
            ins("Do", pikepdf.Name(name)), ins("EMC"), ins("Q")] + list(instr[rng[1] + 1:]))


def two_page(pdf, page1_instr, path, page2_instr=None):
    """Page 1 as given; page 2 the same content unless `page2_instr` says otherwise (so a header really runs
    on two pages and both readers read it the way they already read page 1 — a lone drawn line is read
    unreliably by both)."""
    page2_instr = page1_instr if page2_instr is None else page2_instr
    pdf.pages[0].obj["/Contents"] = pdf.make_stream(pikepdf.unparse_content_stream(page1_instr))
    mb = pdf.pages[0].MediaBox
    p2 = pdf.add_blank_page(page_size=(float(mb[2]), float(mb[3])))
    p2.obj["/Resources"] = pdf.pages[0].obj["/Resources"]
    p2.obj["/Contents"] = pdf.make_stream(pikepdf.unparse_content_stream(page2_instr))
    pdf.save(path)


def single_page(pdf, content, path):
    pdf.pages[0].obj["/Contents"] = pdf.make_stream(pikepdf.unparse_content_stream(content))
    pdf.save(path)


def custom_case(cid, paragraphs, path):
    """One rendered case of plain paragraphs (chrome + the pipeline's text layer), the way the corpus is built."""
    case = {"id": cid, "category": "pagination", "lang": "ar", "font": "amiri",
            "blocks": [{"type": "paragraph", "text": t} for t in paragraphs]}
    chrome.render_case(case, path, "chrome")
    return case


def statuses(cert, prefix="pagination"):
    return {c["id"]: (c["status"], c["reason"]) for c in cert["checks"] if c["id"].startswith(prefix)}


def status(cert, cid):
    return next((c["status"] for c in cert["checks"] if c["id"] == cid), None)


# ============================================================== 1. THE PREDICATE — interleaving, by DP
PAIRS = [
    ("مرحبا بالعالم", "مرحبا بالعالم", True),
    ("مرحبا  بالعالم", "مرحبا بالعالم", True),          # N collapses whitespace
    ("مرحبا بالعالم", "مرحبا بالعال", False),           # a letter missing
    ("أ ب", "اب", False),                               # a space dropped inside a word
    ("اب", "أ ب", False),
    ("ب مرحبا", "مرحبا ب", False),                      # order changed
]
bad = []
for out, truth_i, want in PAIRS:
    got = pagination.interleave_check(out, truth_i, "", Counter())["ok"]
    if got != want:
        bad.append((out, truth_i, want, got))
check("empty-bag-plain-exact", not bad, str(bad[:3]))

# (ب) the ambiguous prefix: truth starts with «نص», the header also starts with «نص» and differs after it.
# A greedy embedding of the truth in the reading takes the header's «نص» for truth's first word and leaves a
# leftover that is not the reference; the interleaving DP finds the assignment.
T_PREFIX, F_PREFIX = "نص القسم الأول.", "نص الفرع الأول."
R_PREFIX = metrics.N(F_PREFIX + " " + T_PREFIX)          # header drawn first (top of page), then the body
prefix_ok = pagination.interleave_check(R_PREFIX, T_PREFIX, F_PREFIX, pagination._nonspace(F_PREFIX))
check("shuffle:ambiguous-prefix-accepted", prefix_ok["ok"] is True and prefix_ok["chars"] is True,
      "the DP accepts header-then-body with a shared first word")
# the greedy embedding (round 2's `_embedding`) would have failed on exactly this reading
g_out = metrics.N(R_PREFIX).split()
g_truth = metrics.N(T_PREFIX).split()
gi, g_rest = 0, []
for tok in g_out:
    if gi < len(g_truth) and tok == g_truth[gi]:
        gi += 1
    else:
        g_rest.append(tok)
check("shuffle:greedy-embedding-would-reject", " ".join(g_rest) != metrics.N(F_PREFIX),
      f"greedy leftover «{' '.join(g_rest)}» is not the reference — why the DP replaced it")

# wrong order: the same words, but the header's second word appears before its first
r_wrong = metrics.N("الفرع نص الأول. نص القسم الأول.")
check("shuffle:wrong-order-rejected",
      pagination.interleave_check(r_wrong, T_PREFIX, F_PREFIX,
                                  pagination._nonspace(F_PREFIX))["ok"] is False, "")
# a word lost / added
check("shuffle:length-rejected",
      pagination.interleave_check(metrics.N(F_PREFIX + " زائد " + T_PREFIX), T_PREFIX, F_PREFIX,
                                  pagination._nonspace(F_PREFIX))["ok"] is False, "")
# characters tied to the file: an interleaving whose reference characters are not the ones drawn is refused
check("shuffle:chars-tied-to-file",
      pagination.interleave_check(R_PREFIX, T_PREFIX, F_PREFIX, Counter())["chars"] is False
      and pagination.interleave_check(R_PREFIX, T_PREFIX, F_PREFIX,
                                      pagination._nonspace(F_PREFIX))["chars"] is True, "")

# ============================================================== the base fixture: `bld-heading`, a corpus
# case both tier-1 readers read exactly (CI report 2026-12-21: exact 1 in PDFium and PDFKit).
tmp = tempfile.mkdtemp(prefix="pag-txt7-")
case = corpus_cases.by_id(["bld-heading"])[0]
truth = "\n".join(b["text"] for b in case["blocks"])
base = os.path.join(tmp, "case.pdf")
chrome.render_case(case, base, "chrome")
truth2 = truth + "\n" + truth                        # the two-page fixture repeats the case content
REF2 = "عنوان عريض\nعنوان عريض"                        # the running header: the heading line, on two pages
base_cert = certificate.certify(base, truth_text=truth)
base_scan = mcid_text.scan(base)
check("no-pagination-empty-bag", pagination.bag(base_scan) == Counter()
      and base_scan["pagination"] == {}, str(base_scan.get("pagination")))
mism = []
for name, blk in base_cert["readers"].items():
    reading = text_many(name, [base])[0]
    if blk["exact"] != float(metrics.N(reading) == metrics.N(truth)):
        mism.append(name)
check("no-pagination-same-verdict", not mism and base_cert["verdict"] == "PASS",
      "readers whose exact moved: " + ", ".join(mism) + f" · verdict {base_cert['verdict']}")

# ============================================================== fixtures on the base case
with pikepdf.open(base) as pdf:
    instr = list(pikepdf.parse_content_stream(pdf.pages[0]))
rng0 = block_range(instr, 0)                          # the heading «عنوان عريض»
rng1 = block_range(instr, 1)                          # the paragraph «فقرة تحت العنوان العريض.»
paths = {}

# good running header: two pages, clean header copy of the heading
with pikepdf.open(base) as pdf:
    paths["good"] = os.path.join(tmp, "good.pdf")
    two_page(pdf, with_header(instr, rng0, copy_block(instr, rng0)), paths["good"])
# broken body: the body heading transposed (same characters, wrong word), header keeps the clean line
with pikepdf.open(base) as pdf:
    tjs = [i for i in range(rng0[0], rng0[1] + 1) if str(instr[i].operator) == "Tj"]
    body = list(instr)
    body[tjs[1]], body[tjs[2]] = ins("Tj", instr[tjs[2]].operands[0]), ins("Tj", instr[tjs[1]].operands[0])
    paths["broken"] = os.path.join(tmp, "broken.pdf")
    two_page(pdf, with_header(body, rng0, copy_block(instr, rng0)), paths["broken"])
# reversed letter inside the header (the header copy itself transposed)
with pikepdf.open(base) as pdf:
    paths["rev"] = os.path.join(tmp, "rev.pdf")
    two_page(pdf, with_header(instr, rng0, copy_block(instr, rng0, swap=True)), paths["rev"])
# header in a bare /Artifact (no /Type /Pagination): never excluded
with pikepdf.open(base) as pdf:
    paths["bare"] = os.path.join(tmp, "bare.pdf")
    two_page(pdf, with_header(instr, rng0, copy_block(instr, rng0, kind="bare")), paths["bare"])
# a real paragraph in a bare /Artifact (plus a good header)
with pikepdf.open(base) as pdf:
    body = list(instr)
    body[rng1[0]] = ins("BMC", pikepdf.Name("/Artifact"))
    page1 = (body[:rng1[1] + 1] + [ins("q"), ins("cm", 1, 0, 0, 1, 0, 100)]
             + copy_block(instr, rng0) + [ins("Q")] + body[rng1[1] + 1:])
    paths["barepara"] = os.path.join(tmp, "barepara.pdf")
    two_page(pdf, page1, paths["barepara"])
# text with no marking at all: the heading's BDC/EMC dropped
with pikepdf.open(base) as pdf:
    paths["unmarked"] = os.path.join(tmp, "unmarked.pdf")
    single_page(pdf, list(instr[:rng0[0]]) + list(instr[rng0[0] + 1:rng0[1]]) + list(instr[rng0[1] + 1:]),
                paths["unmarked"])
# (أ) a paragraph that keeps its /MCID but is wrapped in a bare /Artifact
with pikepdf.open(base) as pdf:
    wrapped = ([ins("BMC", pikepdf.Name("/Artifact"))] + list(instr[rng1[0]:rng1[1] + 1]) + [ins("EMC")])
    paths["nested_mcid"] = os.path.join(tmp, "nested-mcid.pdf")
    single_page(pdf, list(instr[:rng1[0]]) + wrapped + list(instr[rng1[1] + 1:]), paths["nested_mcid"])
# an /Artifact (the header) opened inside marked text that carries an /MCID
with pikepdf.open(base) as pdf:
    hdr = copy_block(instr, rng0)
    page_w = (list(instr[:rng0[1] + 1]) + [ins("q"), ins("cm", 1, 0, 0, 1, 0, 100),
              ins("BDC", pikepdf.Name("/Span"), pikepdf.Dictionary(MCID=900))] + hdr
              + [ins("EMC"), ins("Q")] + list(instr[rng0[1] + 1:]))
    paths["nested_art"] = os.path.join(tmp, "nested-art.pdf")
    single_page(pdf, page_w, paths["nested_art"])

# ---- Form XObject fixtures: the header, and real text, drawn inside a Form XObject called by `Do` ----
# header in an XObject, typed /Artifact /Pagination opened in the page content around the Do call
with pikepdf.open(base) as pdf:
    add_form(pdf, "/Fm0", inner_block(instr, rng0))
    paths["xgood"] = os.path.join(tmp, "xgood.pdf")
    two_page(pdf, with_form_header(instr, rng0), paths["xgood"])
# the same XObject header with a letter transposed
with pikepdf.open(base) as pdf:
    add_form(pdf, "/Fm0", swap_tj(inner_block(instr, rng0)))
    paths["xrev"] = os.path.join(tmp, "xrev.pdf")
    two_page(pdf, with_form_header(instr, rng0), paths["xrev"])
# the paragraph drawn ONLY inside an XObject under a bare /Artifact, its /MCID kept (nesting)
with pikepdf.open(base) as pdf:
    add_form(pdf, "/Fm1", list(instr[rng1[0]:rng1[1] + 1]), bbox=(0, 0, 2000, 200))
    paths["xbare_mcid"] = os.path.join(tmp, "xbare-mcid.pdf")
    single_page(pdf, with_form_header(drop(instr, rng1), rng0, name="/Fm1", wrapper="bare"),
                paths["xbare_mcid"])
# the paragraph drawn ONLY inside an XObject under a bare /Artifact, no /MCID at all (content)
with pikepdf.open(base) as pdf:
    add_form(pdf, "/Fm1", inner_block(instr, rng1))
    paths["xbare_plain"] = os.path.join(tmp, "xbare-plain.pdf")
    single_page(pdf, with_form_header(drop(instr, rng1), rng0, name="/Fm1", wrapper="bare"),
                paths["xbare_plain"])

# ============================================================== custom fixtures (own text, own truth)
# (ج) single page with a footer: «تقرير قصير» is the footer text, the body is «نص القسم الأول.»
f_onepage = os.path.join(tmp, "one-page-base.pdf")
custom_case("pag-onepage", ["تقرير قصير", "نص القسم الأول."], f_onepage)
with pikepdf.open(f_onepage) as pdf:
    ci = list(pikepdf.parse_content_stream(pdf.pages[0]))
o_r0, o_r1 = block_range(ci, 0), block_range(ci, 1)
paths["onepage"] = os.path.join(tmp, "one-page.pdf")
paths["onepage_rev"] = os.path.join(tmp, "one-page-rev.pdf")
with pikepdf.open(f_onepage) as pdf:
    single_page(pdf, remark(ci, o_r0), paths["onepage"])
with pikepdf.open(f_onepage) as pdf:
    single_page(pdf, remark(ci, o_r0, swap=True), paths["onepage_rev"])

# (ب) header whose first word is the body's first word
f_prefix = os.path.join(tmp, "prefix-base.pdf")
custom_case("pag-prefix", [F_PREFIX, T_PREFIX], f_prefix)
with pikepdf.open(f_prefix) as pdf:
    ci_p = list(pikepdf.parse_content_stream(pdf.pages[0]))
p_r0, p_r1 = block_range(ci_p, 0), block_range(ci_p, 1)
paths["prefix"] = os.path.join(tmp, "prefix.pdf")
paths["prefix_rev"] = os.path.join(tmp, "prefix-rev.pdf")
with pikepdf.open(f_prefix) as pdf:
    single_page(pdf, remark(ci_p, p_r0), paths["prefix"])
with pikepdf.open(f_prefix) as pdf:
    single_page(pdf, remark(ci_p, p_r0, swap=True), paths["prefix_rev"])

# (ج) header whose title changes from page to page
f_vary = os.path.join(tmp, "vary-base.pdf")
custom_case("pag-vary", ["عنوان الفصل الأول", "عنوان الفصل الثاني", "نص القسم الأول."], f_vary)
with pikepdf.open(f_vary) as pdf:
    ci_v = list(pikepdf.parse_content_stream(pdf.pages[0]))
v_r0, v_r1, v_r2 = block_range(ci_v, 0), block_range(ci_v, 1), block_range(ci_v, 2)
paths["vary"] = os.path.join(tmp, "vary.pdf")
paths["vary_rev"] = os.path.join(tmp, "vary-rev.pdf")
vary_p1 = remark(drop(ci_v, v_r1), v_r0)               # p1: title 1 (as the header) + body
vary_p2 = drop(remark(ci_v, v_r1), v_r0)               # p2: title 2 (as the header) + body
vary_p1_rev = remark(drop(ci_v, v_r1), v_r0, swap=True)
with pikepdf.open(f_vary) as pdf:
    two_page(pdf, vary_p1, paths["vary"], vary_p2)
with pikepdf.open(f_vary) as pdf:
    two_page(pdf, vary_p1_rev, paths["vary_rev"], vary_p2)

# ============================================================== 3. GOOD RUNNING HEADER + REFERENCE = PASS
good = certificate.certify(paths["good"], truth_text=truth2, furniture_text=REF2)
good_reading = text_many("pdfium", [paths["good"]])[0]
check("good:raw-reading-differs", metrics.N(good_reading) != metrics.N(truth2),
      "without the exclusion the reading is NOT exact — the exclusion is what makes it pass")
check("good:verdict-pass-with-reference", good["verdict"] == "PASS", good["verdict_detail"][:120])
check("good:furniture-text-passes", status(good, "pagination-text") == "pass",
      statuses(good).get("pagination-text", ("", ""))[1][:80])

# ============================================================== 4. GOOD HEADER, NO REFERENCE: NOT PASS
good_noref = certificate.certify(paths["good"], truth_text=truth2)
check("good:no-reference-not-pass", good_noref["verdict"] != "PASS"
      and good_noref["readers"]["pdfium"]["exact"] == 0
      and status(good_noref, "pagination-text") == "na"
      and "NOT CHECKED" in statuses(good_noref).get("pagination-text", ("", ""))[1],
      good_noref["verdict_detail"][:100] + " · " + statuses(good_noref).get("pagination-text", ("", ""))[1][:60])

# ============================================================== 5. BROKEN BODY, HEADER REPEATS THE LINE
broken_scan = mcid_text.scan(paths["broken"])
broken_reading = text_many("pdfium", [paths["broken"]])[0]
broken_multiset_ok = (Counter(ch for ch in metrics.N(broken_reading) if not ch.isspace())
                      == Counter(ch for ch in metrics.N(truth2) if not ch.isspace()) + pagination.bag(broken_scan))
check("broken:multiset-alone-would-accept", broken_multiset_ok,
      "the character multiset (and the old bag) would accept it — the interleaving refuses it")
broken_ref = certificate.certify(paths["broken"], truth_text=truth2, furniture_text=REF2)
check("broken:with-reference-fails", broken_ref["verdict"] == "FAIL"
      and status(broken_ref, "pagination-text") == "fail",
      statuses(broken_ref).get("pagination-text", ("", ""))[1][:100])
broken_noref = certificate.certify(paths["broken"], truth_text=truth2)
check("broken:no-reference-not-pass", broken_noref["verdict"] == "FAIL",
      broken_noref["verdict_detail"][:110])

# ============================================================== 6. A LETTER TRANSPOSED IN THE HEADER
rev = certificate.certify(paths["rev"], truth_text=truth2, furniture_text=REF2)
check("rev:furniture-text-fails", rev["verdict"] == "FAIL" and status(rev, "pagination-text") == "fail",
      statuses(rev).get("pagination-text", ("", ""))[1][:100])

# ============================================================== 7. HEADER WITHOUT /Pagination: NOT excluded
bare = certificate.certify(paths["bare"], truth_text=truth2, furniture_text=REF2)
check("bare:not-excluded", bare["readers"]["pdfium"]["exact"] == 0 and bare["verdict"] == "FAIL",
      bare["verdict_detail"][:110])

# ============================================================== 8. PARAGRAPH IN A BARE /Artifact
barepara = certificate.certify(paths["barepara"], truth_text=truth2, furniture_text=REF2)
bp_reason = statuses(barepara).get("pagination-content", ("", ""))[1]
check("barepara:content-fails-by-name", barepara["verdict"] == "FAIL"
      and status(barepara, "pagination-content") == "fail" and "فقرة" in bp_reason and "p1" in bp_reason,
      bp_reason[:130])

# ============================================================== 9. UNMARKED TEXT: all-text-tagged fails
unmarked = certificate.certify(paths["unmarked"], truth_text=truth)
check("unmarked:all-text-tagged-fails", unmarked["verdict"] == "FAIL"
      and status(unmarked, "all-text-tagged") == "fail",
      next((c["reason"] for c in unmarked["checks"] if c["id"] == "all-text-tagged"), "")[:90])

# ============================================================== 10. (أ) /MCID INSIDE /Artifact: FAIL by name
nested_mcid = certificate.certify(paths["nested_mcid"], truth_text=truth)
nm_reason = next((c["reason"] for c in nested_mcid["checks"] if c["id"] == "artifact-nesting"), "")
check("nested:mcid-in-artifact-fails", nested_mcid["verdict"] == "FAIL"
      and status(nested_mcid, "artifact-nesting") == "fail" and "mcid-in-artifact" in nm_reason
      and "p1" in nm_reason and "«" in nm_reason, nm_reason[:130])

# ============================================================== 11. /Artifact INSIDE MARKED TEXT: FAIL
nested_art = certificate.certify(paths["nested_art"], truth_text=truth, furniture_text="عنوان عريض")
na_reason = next((c["reason"] for c in nested_art["checks"] if c["id"] == "artifact-nesting"), "")
check("nested:artifact-in-marked-fails", nested_art["verdict"] == "FAIL"
      and status(nested_art, "artifact-nesting") == "fail" and "artifact-in-marked" in na_reason,
      na_reason[:130])

# ============================================================== 12. (ج) SINGLE-PAGE DOCUMENT WITH ITS REFERENCE
T_ONE, F_ONE = "نص القسم الأول.", "تقرير قصير"
onepage = certificate.certify(paths["onepage"], truth_text=T_ONE, furniture_text=F_ONE)
check("onepage:verdict-pass-with-reference", onepage["verdict"] == "PASS", onepage["verdict_detail"][:120])
onepage_rev = certificate.certify(paths["onepage_rev"], truth_text=T_ONE, furniture_text=F_ONE)
check("onepage:reversed-header-fails", onepage_rev["verdict"] == "FAIL"
      and status(onepage_rev, "pagination-text") == "fail",
      statuses(onepage_rev).get("pagination-text", ("", ""))[1][:100])
onepage_noref = certificate.certify(paths["onepage"], truth_text=T_ONE)
check("onepage:no-reference-not-pass", onepage_noref["verdict"] != "PASS"
      and status(onepage_noref, "pagination-text") == "na", onepage_noref["verdict_detail"][:100])

# ============================================================== 13. (ب) SHARED FIRST WORD
prefix = certificate.certify(paths["prefix"], truth_text=T_PREFIX, furniture_text=F_PREFIX)
check("prefix:verdict-pass-with-reference", prefix["verdict"] == "PASS", prefix["verdict_detail"][:120])
prefix_rev = certificate.certify(paths["prefix_rev"], truth_text=T_PREFIX, furniture_text=F_PREFIX)
check("prefix:reversed-header-fails", prefix_rev["verdict"] == "FAIL"
      and status(prefix_rev, "pagination-text") == "fail",
      statuses(prefix_rev).get("pagination-text", ("", ""))[1][:100])

# ============================================================== 14. (ج) HEADER TITLE CHANGES PER PAGE
T_VARY = "نص القسم الأول.\nنص القسم الأول."
F_VARY = "عنوان الفصل الأول\nعنوان الفصل الثاني"
vary = certificate.certify(paths["vary"], truth_text=T_VARY, furniture_text=F_VARY)
check("varying:verdict-pass-with-reference", vary["verdict"] == "PASS", vary["verdict_detail"][:120])
vary_rev = certificate.certify(paths["vary_rev"], truth_text=T_VARY, furniture_text=F_VARY)
check("varying:reversed-header-fails", vary_rev["verdict"] == "FAIL"
      and status(vary_rev, "pagination-text") == "fail",
      statuses(vary_rev).get("pagination-text", ("", ""))[1][:100])

# ============================================================== 15. THE REPORT
from arabic_pdf_check import markdown  # noqa: E402
md = markdown.render_reference(onepage)
check("report:lists-excluded-text", "pagination-excluded" in md and "p1 «" in md,
      "the human report lists the excluded text page by page")
check("report:names-one-page-block", "one page only" in md and "p1 «" in md,
      "the block drawn on one page is named with its page for a human to review")

# ============================================================== 16. FORM XOBJECT: the kind crosses `Do`
# A header drawn inside a Form XObject called by `/Fm Do` while the page stream holds
# `BDC /Artifact <</Type /Pagination>> … EMC`: the marking is in the caller, the shows are in the form.
xscan = mcid_text.scan(paths["xgood"])
head_chars = sum(pagination._nonspace(metrics.N(case["blocks"][0]["text"])).values()) * 2
check("xobject:header-in-bag", sum(pagination.bag(xscan).values()) == head_chars,
      f"bag {sum(pagination.bag(xscan).values())} == {head_chars} — the XObject header is /Pagination text")
xgood = certificate.certify(paths["xgood"], truth_text=truth2, furniture_text=REF2)
check("xobject:verdict-pass-with-reference", xgood["verdict"] == "PASS"
      and status(xgood, "all-text-tagged") == "pass" and status(xgood, "pagination-text") == "pass",
      xgood["verdict_detail"][:120])
xrev = certificate.certify(paths["xrev"], truth_text=truth2, furniture_text=REF2)
check("xobject:reversed-header-fails", xrev["verdict"] == "FAIL" and status(xrev, "pagination-text") == "fail",
      statuses(xrev).get("pagination-text", ("", ""))[1][:100])
# a real paragraph drawn ONLY inside an XObject under a bare /Artifact — its /MCID kept: nesting
xb_mcid = certificate.certify(paths["xbare_mcid"], truth_text=truth)
xbm_reason = next((c["reason"] for c in xb_mcid["checks"] if c["id"] == "artifact-nesting"), "")
check("xobject:bare-mcid-fails-by-nesting", xb_mcid["verdict"] == "FAIL"
      and status(xb_mcid, "artifact-nesting") == "fail" and "mcid-in-artifact" in xbm_reason
      and "«" in xbm_reason, xbm_reason[:130])
# the same paragraph as plain shows (no /MCID): only the /Artifact text — content lives in decoration
xb_plain = certificate.certify(paths["xbare_plain"], truth_text=truth)
xbp_reason = statuses(xb_plain).get("pagination-content", ("", ""))[1]
check("xobject:bare-plain-fails-by-content", xb_plain["verdict"] == "FAIL"
      and status(xb_plain, "pagination-content") == "fail" and "فقرة" in xbp_reason and "p1" in xbp_reason,
      xbp_reason[:130])

print(f"\nTXT-7 CONTROLS: {len(ran)} checked · base case {case['id']!r} · fixture {os.path.basename(tmp)}")
if fails:
    print(f"TEST FAILED — {fails}")
    raise SystemExit(1)
print("TXT-7 PAGINATION GUARD PASSED")
