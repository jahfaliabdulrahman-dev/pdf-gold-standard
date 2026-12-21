#!/usr/bin/env python3
"""TXT-7 guard: the RUNNING header/footer — `/Artifact` with `/Type /Pagination` — is excluded, and only it.

The rule (standard §TXT-7): the running header/footer is excluded from the exact match ONLY when the file
marks it `/Artifact` with `/Type /Pagination` AND it is running (its text repeats across pages; a block
drawn on one page only is held back into the comparison); its text is then checked on its own against the
user's reference, and the exclusion alone NEVER makes a reading exact — the excess the reader carries must
equal that reference, or the result is «not judged» (CHK-2, AGT-6). A real paragraph marked `/Artifact`
(typed or bare) fails by name.

Controls, each of which fails by name (and on the verdict where the audit asked for the verdict):
  1. EMPTY BAG IS THE PLAIN EXACT MATCH — a file with no `/Artifact /Pagination` text is `N(out) == N(truth)`.
  2. GOOD RUNNING HEADER + ITS REFERENCE = PASS — the two-page fixture with a clean repeated header: the raw
     reading is NOT N-equal to the reference; the exclusion + the reference make it PASS. (Positive control.)
  3. SAME GOOD HEADER, NO REFERENCE — NOT PASS: `exact` stays 0 and `pagination-text` says NOT CHECKED.
  4. BROKEN BODY, HEADER REPEATS THE BODY LINE — with the reference FAIL (`pagination-text` fails: the excess
     is not the reference), without the reference NOT PASS — even though the exclusion predicate alone
     (multiset + order) would accept the reading.
  5. LETTER TRANSPOSED INSIDE THE FOOTER — FAIL: the exclusion holds (same multiset) and the header/footer
     text read is not the reference.
  6. HEADER WITHOUT `/Type /Pagination` (bare `/Artifact`) — not excluded: `exact` 0, FAIL.
  7. REAL PARAGRAPH IN A BARE `/Artifact` — FAIL from `pagination-content`, naming word and page.
  8. TEXT WITH NO MARKING AT ALL — FAIL from `all-text-tagged`.
  9. SINGLE-PAGE `/Pagination` HEADER — not running: held, not excluded, FAIL.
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
from conformance.checks import metrics, mcid_text, pagination, structure  # noqa: E402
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
    `swap` transposes the 2nd and 3rd glyph shows (a letter reversed inside the running text)."""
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


def with_header(instr, rng, header, dy=100):
    """The page content with the header block inserted right after `rng`, translated `dy` points up."""
    return (list(instr[:rng[1] + 1]) + [ins("q"), ins("cm", 1, 0, 0, 1, 0, dy)] + header + [ins("Q")]
            + list(instr[rng[1] + 1:]))


def two_page(pdf, page1_instr, path):
    """Page 1 as given; page 2 the same content (so the header really runs on two pages and both readers
    read it the way they already read page 1 — a lone drawn line is read unreliably by both)."""
    pdf.pages[0].obj["/Contents"] = pdf.make_stream(pikepdf.unparse_content_stream(page1_instr))
    mb = pdf.pages[0].MediaBox
    p2 = pdf.add_blank_page(page_size=(float(mb[2]), float(mb[3])))
    p2.obj["/Resources"] = pdf.pages[0].obj["/Resources"]
    p2.obj["/Contents"] = pdf.make_stream(pikepdf.unparse_content_stream(page1_instr))
    pdf.save(path)


def single_page(pdf, content, path):
    pdf.pages[0].obj["/Contents"] = pdf.make_stream(pikepdf.unparse_content_stream(content))
    pdf.save(path)


def statuses(cert, prefix="pagination"):
    return {c["id"]: (c["status"], c["reason"]) for c in cert["checks"] if c["id"].startswith(prefix)}


def status(cert, cid):
    return next((c["status"] for c in cert["checks"] if c["id"] == cid), None)


# ---------------------------------------------------------------- 1. with no pagination text the predicate
# is the plain exact match: N(out) == N(truth). The cases include the two traps — a space moved, and a word
# glued — where a character-multiset approach would be fooled.
PAIRS = [
    ("مرحبا بالعالم", "مرحبا بالعالم", True),
    ("مرحبا  بالعالم", "مرحبا بالعالم", True),          # N collapses whitespace
    ("مرحبا بالعالم", "مرحبا بالعال", False),           # a letter missing
    ("أ ب", "اب", False),                               # a space dropped inside a word
    ("اب", "أ ب", False),
    ("ب مرحبا", "مرحبا ب", False),                      # order changed
]
bad = []
for out, truth, want in PAIRS:
    got = pagination.strip_check(out, truth, Counter())["ok"]
    if got != want:
        bad.append((out, truth, want, got))
check("empty-bag-is-plain-exact", not bad, str(bad[:3]))

# ---------------------------------------------------------------- the base fixture: `bld-heading`, a corpus
# case both tier-1 readers read exactly (CI report 2026-12-21: exact 1 in PDFium and PDFKit).
tmp = tempfile.mkdtemp(prefix="pag-txt7-")
case = corpus_cases.by_id(["bld-heading"])[0]
truth = structure._truth_text(case)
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

# ---------------------------------------------------------------- fixtures
with pikepdf.open(base) as pdf:
    instr = list(pikepdf.parse_content_stream(pdf.pages[0]))
rng0 = block_range(instr, 0)                          # the heading «عنوان عريض»
rng1 = block_range(instr, 1)                          # the paragraph «فقرة تحت العنوان العريض.»
paths = {}

# 2. good running header: two pages, clean header copy of the heading
with pikepdf.open(base) as pdf:
    paths["good"] = os.path.join(tmp, "good.pdf")
    two_page(pdf, with_header(instr, rng0, copy_block(instr, rng0)), paths["good"])
# 3. broken body: the body heading transposed (same characters, wrong word), header keeps the clean line
with pikepdf.open(base) as pdf:
    tjs = [i for i in range(rng0[0], rng0[1] + 1) if str(instr[i].operator) == "Tj"]
    body = list(instr)
    body[tjs[1]], body[tjs[2]] = ins("Tj", instr[tjs[2]].operands[0]), ins("Tj", instr[tjs[1]].operands[0])
    paths["broken"] = os.path.join(tmp, "broken.pdf")
    two_page(pdf, with_header(body, rng0, copy_block(instr, rng0)), paths["broken"])
# 4. reversed letter inside the footer (the header copy itself transposed)
with pikepdf.open(base) as pdf:
    paths["rev"] = os.path.join(tmp, "rev.pdf")
    two_page(pdf, with_header(instr, rng0, copy_block(instr, rng0, swap=True)), paths["rev"])
# 5. header in a bare /Artifact (no /Type /Pagination): never excluded
with pikepdf.open(base) as pdf:
    paths["bare"] = os.path.join(tmp, "bare.pdf")
    two_page(pdf, with_header(instr, rng0, copy_block(instr, rng0, kind="bare")), paths["bare"])
# 6. a real paragraph in a bare /Artifact (plus a good running header)
with pikepdf.open(base) as pdf:
    body = list(instr)
    body[rng1[0]] = ins("BMC", pikepdf.Name("/Artifact"))
    page1 = (body[:rng1[1] + 1] + [ins("q"), ins("cm", 1, 0, 0, 1, 0, 100)]
             + copy_block(instr, rng0) + [ins("Q")] + body[rng1[1] + 1:])
    paths["barepara"] = os.path.join(tmp, "barepara.pdf")
    two_page(pdf, page1, paths["barepara"])
# 7. text with no marking at all: the heading's BDC/EMC dropped
with pikepdf.open(base) as pdf:
    paths["unmarked"] = os.path.join(tmp, "unmarked.pdf")
    single_page(pdf, list(instr[:rng0[0]]) + list(instr[rng0[0] + 1:rng0[1]]) + list(instr[rng0[1] + 1:]),
                paths["unmarked"])
# 8. a /Pagination header on ONE page only — not running, held
with pikepdf.open(base) as pdf:
    paths["onepage"] = os.path.join(tmp, "onepage.pdf")
    single_page(pdf, with_header(instr, rng0, copy_block(instr, rng0)), paths["onepage"])

# ---------------------------------------------------------------- 2. GOOD RUNNING HEADER + REFERENCE = PASS
good = certificate.certify(paths["good"], truth_text=truth2, furniture_text=REF2)
good_reading = text_many("pdfium", [paths["good"]])[0]
check("good:raw-reading-differs", metrics.N(good_reading) != metrics.N(truth2),
      "without the exclusion the reading is NOT exact — the exclusion is what makes it pass")
check("good:verdict-pass-with-reference", good["verdict"] == "PASS", good["verdict_detail"][:120])
check("good:furniture-text-passes", status(good, "pagination-text") == "pass",
      statuses(good).get("pagination-text", ("", ""))[1][:80])

# ---------------------------------------------------------------- 3. GOOD HEADER, NO REFERENCE: NOT PASS
good_noref = certificate.certify(paths["good"], truth_text=truth2)
check("good:no-reference-not-pass", good_noref["verdict"] != "PASS"
      and good_noref["readers"]["pdfium"]["exact"] == 0
      and status(good_noref, "pagination-text") == "na"
      and "NOT CHECKED" in statuses(good_noref).get("pagination-text", ("", ""))[1],
      good_noref["verdict_detail"][:100] + " · " + statuses(good_noref).get("pagination-text", ("", ""))[1][:60])

# ---------------------------------------------------------------- 4. BROKEN BODY, HEADER REPEATS THE LINE
broken_scan = mcid_text.scan(paths["broken"])
broken_bag = pagination.bag(broken_scan)
broken_strip = pagination.strip_check(text_many("pdfium", [paths["broken"]])[0], truth2, broken_bag)
check("broken:exclusion-predicate-alone-would-accept", broken_strip["ok"],
      "multiset + order alone say ok — which is why the reference is required")
broken_ref = certificate.certify(paths["broken"], truth_text=truth2, furniture_text=REF2)
check("broken:with-reference-fails", broken_ref["verdict"] == "FAIL"
      and status(broken_ref, "pagination-text") == "fail",
      statuses(broken_ref).get("pagination-text", ("", ""))[1][:100])
broken_noref = certificate.certify(paths["broken"], truth_text=truth2)
check("broken:no-reference-not-pass", broken_noref["verdict"] == "FAIL",
      broken_noref["verdict_detail"][:110])

# ---------------------------------------------------------------- 5. A LETTER TRANSPOSED IN THE FOOTER
rev = certificate.certify(paths["rev"], truth_text=truth2, furniture_text=REF2)
check("rev:exclusion-holds", rev["readers"]["pdfium"]["exact"] == 0 and
      pagination.strip_check(text_many("pdfium", [paths["rev"]])[0], truth2, pagination.bag(mcid_text.scan(paths["rev"])))["ok"],
      "the multiset is unchanged, so the exclusion predicate still holds — only the reference catches it")
check("rev:furniture-text-fails", rev["verdict"] == "FAIL" and status(rev, "pagination-text") == "fail",
      statuses(rev).get("pagination-text", ("", ""))[1][:100])

# ---------------------------------------------------------------- 6. HEADER WITHOUT /Pagination: NOT excluded
bare = certificate.certify(paths["bare"], truth_text=truth2, furniture_text=REF2)
check("bare:not-excluded", bare["readers"]["pdfium"]["exact"] == 0 and bare["verdict"] == "FAIL",
      bare["verdict_detail"][:110])

# ---------------------------------------------------------------- 7. PARAGRAPH IN A BARE /Artifact
barepara = certificate.certify(paths["barepara"], truth_text=truth2, furniture_text=REF2)
bp_reason = statuses(barepara).get("pagination-content", ("", ""))[1]
check("barepara:content-fails-by-name", barepara["verdict"] == "FAIL"
      and status(barepara, "pagination-content") == "fail" and "فقرة" in bp_reason and "p1" in bp_reason,
      bp_reason[:130])

# ---------------------------------------------------------------- 8. UNMARKED TEXT: all-text-tagged fails
unmarked = certificate.certify(paths["unmarked"], truth_text=truth)
check("unmarked:all-text-tagged-fails", unmarked["verdict"] == "FAIL"
      and status(unmarked, "all-text-tagged") == "fail",
      next((c["reason"] for c in unmarked["checks"] if c["id"] == "all-text-tagged"), "")[:90])

# ---------------------------------------------------------------- 9. SINGLE-PAGE /Pagination: NOT RUNNING
onepage = certificate.certify(paths["onepage"], truth_text=truth, furniture_text="عنوان عريض")
op_excl = statuses(onepage).get("pagination-excluded", ("", ""))[1]
check("onepage:not-running-held", onepage["verdict"] == "FAIL" and "held" in op_excl
      and onepage["readers"]["pdfium"]["exact"] == 0,
      op_excl[:120])

# ---------------------------------------------------------------- the markdown report carries what was excluded
from arabic_pdf_check import markdown  # noqa: E402
md = markdown.render_reference(good)
check("report:lists-excluded-text", "pagination-excluded" in md and "p1 «" in md,
      "the human report lists the excluded text page by page")

print(f"\nTXT-7 CONTROLS: {len(ran)} checked · base case {case['id']!r} · fixture {os.path.basename(tmp)}")
if fails:
    print(f"TEST FAILED — {fails}")
    raise SystemExit(1)
print("TXT-7 PAGINATION GUARD PASSED")
