#!/usr/bin/env python3
"""TXT-7 guard: the running header/footer — `/Artifact` with `/Type /Pagination` — is excluded, and only it.

The rule (standard §TXT-7): the running header/footer is excluded from the exact match ONLY when the file
marks it `/Artifact` with `/Type /Pagination`; its text is then checked on its own by the same exact match;
a real paragraph marked as decoration fails; without a reference text for the header/footer the outcome is
«not checked» — never `pass` (CHK-2, AGT-6).

Controls, each of which fails by name:
  1. EMPTY BAG IS THE PLAIN EXACT MATCH — a file without a header/footer is judged exactly as before: with
     no `/Artifact /Pagination` text the predicate is `N(out) == N(truth)` (proved on strings and on a real
     corpus case).
  2. GOOD HEADER IS EXCLUDED — a line duplicated into an `/Artifact /Pagination` block: the reading is no longer
     N-equal to the reference (raw exact would be 0), the exclusion makes `exact` 1, and the furniture text
     equals its reference.
  3. BODY AS PAGINATION FAILS — a real paragraph marked `/Artifact /Pagination`: `exact` 0, and
     `pagination-content` fails naming its words and the page.
  4. HEADER WITHOUT /Pagination IS NOT EXCLUDED — the same duplicated line in a bare `/Artifact` (no `/Type`):
     exact 0.
  5. A LETTER SWAPPED IN THE FOOTER FAILS — the character multiset is unchanged, so the exclusion still holds,
     but the header/footer text read is not the reference: `pagination-text` fails.
  6. NO HEADER/FOOTER REFERENCE — `pagination-text` is `na` («NOT CHECKED»), never `pass`.
"""
import os
import sys
import tempfile

import pikepdf

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, REPO)
os.chdir(REPO)

from conformance import certificate  # noqa: E402
from conformance.adapters import chrome  # noqa: E402
from conformance.checks import metrics, mcid_text, pagination, structure  # noqa: E402
from conformance.corpus import cases as corpus_cases  # noqa: E402

fails = []
ran = []


def check(name, ok, detail=""):
    ran.append(name)
    print(("PASS " if ok else "FAIL ") + name + (" - " + detail if detail else ""))
    if not ok:
        fails.append(name)


# ---------------------------------------------------------------- 1. with no pagination text the predicate
# is the plain exact match: N(out) == N(truth). The cases below include the two traps — a space moved, and a
# word gluing — where a character-multiset approach would be fooled.
from collections import Counter  # noqa: E402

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

# and a real corpus case (no /Artifact /Pagination in it): the bag is empty and every reader's exact is exactly
# what `N(out) == N(truth)` says — a file without a header/footer is judged as before the change.
tmp = tempfile.mkdtemp(prefix="pag-txt7-")
case = corpus_cases.by_id(["head-h1-h3"])[0]
base = os.path.join(tmp, "case.pdf")
chrome.render_case(case, base, "chrome")
truth = structure._truth_text(case)
base_cert = certificate.certify(base, truth_text=truth)
base_scan = mcid_text.scan(base)
check("no-pagination-empty-bag", pagination.bag(base_scan) == Counter()
      and base_scan["pagination"] == {}, str(base_scan.get("pagination")))
raw_exact = None
# one measurement path: compare every reader block against the plain formula on the same reading
from conformance.readers import text_many  # noqa: E402
mism = []
for name, blk in base_cert["readers"].items():
    reading = text_many(name, [base])[0]
    if blk["exact"] != float(metrics.N(reading) == metrics.N(truth)):
        mism.append(name)
check("no-pagination-same-verdict", not mism, "readers whose exact moved: " + ", ".join(mism))

# ---------------------------------------------------------------- the mutation harness: duplicate one tagged
# block as a running header/footer (translated so a reader actually reads both copies).
def block_range(instr, mcid):
    """(start, end) inclusive indices of the BDC..EMC block whose dict carries /MCID mcid."""
    depth, start = 0, None
    for i, ins in enumerate(instr):
        op = str(ins.operator)
        if op in ("BMC", "BDC"):
            depth += 1
            if start is None and op == "BDC" and len(ins.operands) > 1:
                d = ins.operands[1]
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


def ins(op, *args):
    return pikepdf.ContentStreamInstruction(list(args), pikepdf.Operator(op))


def copy_as(instr, rng, kind, swap=False):
    """The block as a /Artifact (kind='pagination' -> BDC /Type /Pagination; 'bare' -> BMC /Artifact),
    translated 80pt up so a reader reads both copies; `swap` swaps the first two text shows (a letter
    reversed inside the footer")."""
    blk = list(instr[rng[0]:rng[1] + 1])
    if kind == "pagination":
        blk[0] = ins("BDC", pikepdf.Name("/Artifact"), pikepdf.Dictionary(Type=pikepdf.Name("/Pagination")))
    else:
        blk[0] = ins("BMC", pikepdf.Name("/Artifact"))
    if swap:
        idx = [i for i, x in enumerate(blk) if str(x.operator) == "Tj"]
        if len(idx) >= 2:
            a, b = idx[0], idx[1]
            blk[a], blk[b] = ins("Tj", blk[b].operands[0]), ins("Tj", blk[a].operands[0])
    return [ins("q"), ins("cm", 1, 0, 0, 1, 0, 80)] + blk + [ins("Q")]


def rewrite(pdf, instructions, path):
    pdf.pages[0].obj["/Contents"] = pdf.make_stream(pikepdf.unparse_content_stream(instructions))
    pdf.save(path)


def statuses(cert, prefix="pagination"):
    return {c["id"]: (c["status"], c["reason"]) for c in cert["checks"] if c["id"].startswith(prefix)}


REF = "مقدمة قصيرة تحت العنوان الأول."          # the reference text of the duplicated line (TXT-7 furniture)

with pikepdf.open(base) as pdf:
    instr = list(pikepdf.parse_content_stream(pdf.pages[0]))
    rng = block_range(instr, 1)
    paths = {}
    for name, tail in (
        ("good", copy_as(instr, rng, "pagination")),
        ("bare", copy_as(instr, rng, "bare")),
        ("rev", copy_as(instr, rng, "pagination", swap=True)),
    ):
        path = os.path.join(tmp, name + ".pdf")
        rewrite(pdf, list(instr[:rng[1] + 1]) + tail + list(instr[rng[1] + 1:]), path)
        paths[name] = path
    # 3: the body block itself becomes /Artifact /Pagination (its words leave the tagged text)
    body_blk = list(instr[rng[0]:rng[1] + 1])
    body_blk[0] = ins("BDC", pikepdf.Name("/Artifact"), pikepdf.Dictionary(Type=pikepdf.Name("/Pagination")))
    path = os.path.join(tmp, "body.pdf")
    rewrite(pdf, list(instr[:rng[0]]) + body_blk + list(instr[rng[1] + 1:]), path)
    paths["body"] = path

# ---------------------------------------------------------------- 2. GOOD HEADER
good = certificate.certify(paths["good"], truth_text=truth, furniture_text=REF)
gst = statuses(good)
check("good:exclusion-applies", good["readers"]["pdfium"]["exact"] == 1,
      f"exact pdfium {good['readers']['pdfium']['exact']} (raw reading differs from the reference); "
      f"pdfkit {good['readers'].get('pdfkit', {}).get('exact')} — that reader's text of a corpus case "
      f"is not exact on every engine")
good_reading = text_many("pdfium", [paths["good"]])[0]
check("good:raw-reading-differs", metrics.N(good_reading) != metrics.N(truth),
      "without the exclusion the same reading is NOT exact — the exclusion is what makes it pass")
check("good:furniture-text-passes", gst.get("pagination-text", ("", ""))[0] == "pass",
      gst.get("pagination-text", ("", ""))[1][:80])
check("good:content-not-artifact", gst.get("pagination-content", ("", ""))[0] == "pass"
      and gst.get("pagination-excluded", ("", ""))[0] == "pass",
      gst.get("pagination-excluded", ("", ""))[1][:80])

# ---------------------------------------------------------------- 4. HEADER WITHOUT /Pagination: NOT excluded
bare = certificate.certify(paths["bare"], truth_text=truth, furniture_text=REF)
bst = statuses(bare)
check("bare:not-excluded", bare["readers"]["pdfium"]["exact"] == 0
      and bst.get("pagination-excluded", ("", ""))[0] == "na",
      f"exact {bare['readers']['pdfium']['exact']} · {bst.get('pagination-excluded', ('', ''))[1][:60]}")

# ---------------------------------------------------------------- 5. A LETTER SWAPPED IN THE FOOTER
rev = certificate.certify(paths["rev"], truth_text=truth, furniture_text=REF)
rst = statuses(rev)
check("rev:exclusion-holds", rev["readers"]["pdfium"]["exact"] == 1,
      "the multiset is unchanged, so the exclusion still holds (pdfium)")
check("rev:furniture-text-fails", rst.get("pagination-text", ("", ""))[0] == "fail",
      rst.get("pagination-text", ("", ""))[1][:80])

# ---------------------------------------------------------------- 3. BODY TAGGED AS PAGINATION FAILS
body = certificate.certify(paths["body"], truth_text=truth, furniture_text=REF)
yst = statuses(body)
check("body:exact-fails", body["readers"]["pdfium"]["exact"] == 0
      and body["readers"].get("pdfkit", {"exact": 0})["exact"] == 0,
      f"exact pdfium {body['readers']['pdfium']['exact']}")
check("body:content-check-fails-by-name", yst.get("pagination-content", ("", ""))[0] == "fail"
      and "مقدمة" in yst.get("pagination-content", ("", ""))[1]
      and "p1" in yst.get("pagination-content", ("", ""))[1],
      yst.get("pagination-content", ("", ""))[1][:120])

# ---------------------------------------------------------------- 6. NO HEADER/FOOTER REFERENCE: NOT CHECKED
noref = certificate.certify(paths["good"], truth_text=truth)
nst = statuses(noref)
check("noref:not-checked-not-pass", nst.get("pagination-text", ("", ""))[0] == "na"
      and "NOT CHECKED" in nst.get("pagination-text", ("", ""))[1],
      nst.get("pagination-text", ("", ""))[1][:90])

# ---------------------------------------------------------------- the markdown report carries what was excluded
from arabic_pdf_check import markdown  # noqa: E402
md = markdown.render_reference(good)
check("report:lists-excluded-text", "pagination-excluded" in md and "p1 «" in md,
      "the human report lists the excluded text page by page")

print(f"\nTXT-7 CONTROLS: {len(ran)} checked · corpus case {case['id']!r} · fixture {os.path.basename(tmp)}")
if fails:
    print(f"TEST FAILED — {fails}")
    raise SystemExit(1)
print("TXT-7 PAGINATION GUARD PASSED")
