#!/usr/bin/env python3
"""TXT-8 / CHK-8 guard: every error by its kind and its place, counted by characters — and the verdict
(`exact`, PASS/FAIL, every score) untouched.

Controls, each failing by its own name:
  1. TABLE 3.1 — each row a case: exact 1 -> []; /Pagination text without its reference -> null +
     `furniture-not-supplied`; clean interleaving with a marking mismatch -> [] + `furniture-marking-mismatch`
     (including the real incomplete-marking file: header typed /Pagination on one page, bare /Artifact on the
     other); otherwise a non-empty list. The first and last rows are checked on the whole corpus, every reader.
  2. RECONSTRUCTION — from the published records and the reader's words the reference is rebuilt word by word:
     every reference and reader word position is covered once (a match or one error); `expected`/`got` equal
     `sanitize_line` of the slices the indices point to; `got`'s first word sits on the mentioned raw line.
     On the corpus, on 1000 seeded random texts, and on the report/guide (when present on this machine).
  3. SIZE — no error covers a word position the alignment matched; the shape of every kind is fixed.
     Two dummy implementations (one `mixed` for the whole file; one `mixed` per region over 4 words) must
     fail here.
  4. TABLE 3.3 — every kind and reversal with its `chars` (CHK-8: missing/extra/wrong/moved), the composite
     examples, two different errors on one line, the «من» tie in step 4, one wrong character in the header
     (one `wrong-char`, `where: furniture`), and «س1 س2 صحيح نهاية» -> «صحيح ز1 ز2 نهاية» (no `displaced`).
     FIELDS — `line_text` is the 80-character window AROUND a late word (not the first 80); `page`/`line`/
     `anchor` of a missing word on page 2 (`after`) and at the start (`start`, null place); `expected_after`
     of a displaced word (after X, or null at the beginning); `codepoints` of char kinds and of a word changed
     by `sanitize_line`. A missing header/footer reference word is always reported (even when no reader word
     was assigned to the section), and a header-repair candidate needs a matched header word on its line and
     must not be a word the body still lacks.
  5. PDF PER KIND (CHK-3) — one PDF per kind through test_pagination.py's generator, the error on page 2 with
     a correct line before and after; PDFium's text is first proved to be the intended broken text, then
     exactly one error of that kind at page 2, line 2.
  6. MUTATIONS — each rule is disabled INSIDE `text_errors` (its function replaced at test time), then the
     named row/guard runs and must fail: one mutant per kind, and one each for `chars`, `moved`, `line_text`,
     `anchor`, and skipping the furniture section. Forged certificates (a deleted error, a changed count,
     `errors: null` without a reason, an empty list with `furniture-marking-mismatch` on a file whose error
     is in the text) are refused. What `validate` alone catches and what needs `--recheck` is named.
  7. NEGATIVE CONTROL — a clean multi-page file with a header/footer and its reference: `[]`.
"""
import json
import os
import random
import sys
import tempfile
from collections import Counter
from contextlib import contextmanager

import pikepdf

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, REPO)
os.chdir(REPO)

from conformance import certificate, reference                # noqa: E402
from conformance.adapters import chrome                     # noqa: E402
from conformance.checks import metrics, mcid_text, pagination, text_errors  # noqa: E402
from conformance.corpus import cases as corpus_cases        # noqa: E402
from conformance.reference import sanitize_line             # noqa: E402
from conformance.readers import available, pages_many       # noqa: E402

fails = []
ran = []


def check(name, ok, detail=""):
    ran.append(name)
    print(("PASS " if ok else "FAIL ") + name + (f" - {detail}" if not ok and detail else ""))
    if not ok:
        fails.append(name)


# ------------------------------------------------------------------ PDF helpers (same generator as test_pagination)
def ins(op, *args):
    return pikepdf.ContentStreamInstruction(list(args), pikepdf.Operator(op))


def block_range(instr, mcid):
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
    blk = copy_block(instr, rng, kind=kind, swap=swap)
    return list(instr[:rng[0]]) + blk + list(instr[rng[1] + 1:])


def drop(instr, rng):
    return list(instr[:rng[0]]) + list(instr[rng[1] + 1:])


def with_header(instr, rng, header, dy=100):
    return (list(instr[:rng[1] + 1]) + [ins("q"), ins("cm", 1, 0, 0, 1, 0, dy)] + header + [ins("Q")]
            + list(instr[rng[1] + 1:]))


def two_page(pdf, page1_instr, path, page2_instr=None):
    page2_instr = page1_instr if page2_instr is None else page2_instr
    pdf.pages[0].obj["/Contents"] = pdf.make_stream(pikepdf.unparse_content_stream(page1_instr))
    mb = pdf.pages[0].MediaBox
    p2 = pdf.add_blank_page(page_size=(float(mb[2]), float(mb[3])))
    p2.obj["/Resources"] = pdf.pages[0].obj["/Resources"]
    p2.obj["/Contents"] = pdf.make_stream(pikepdf.unparse_content_stream(page2_instr))
    pdf.save(path)


def custom_case(cid, paragraphs, path):
    case = {"id": cid, "category": "text-errors", "lang": "ar", "font": "amiri",
            "blocks": [{"type": "paragraph", "text": t} for t in paragraphs]}
    chrome.render_case(case, path, "chrome")
    return case


# ------------------------------------------------------------------ invariants (guards 2 and 3)
def check_error_list(errors, pages, truth, furniture, bag, exact):
    """Every problem of guards 2 and 3 for ONE reader's error list ([] = clean)."""
    problems = []
    if exact == 1:
        if errors != []:
            problems.append(f"exact 1 but errors is {type(errors).__name__} with "
                            f"{len(errors) if isinstance(errors, list) else '?'} item(s)")
        return problems
    if errors is None:
        return problems                                  # table 3.1 row 2 — nothing to rebuild
    if not isinstance(errors, list):
        return [f"errors is {type(errors).__name__}"]
    if errors == []:
        return problems                                  # row 3 is judged by the table test
    layout = text_errors.reader_layout(pages)
    got_all = [x["word"] for x in layout]
    t = metrics.words(truth)
    has_bag = bool(bag)
    f = metrics.words(furniture) if (has_bag and furniture is not None) else None
    body_idx, furn_idx = text_errors.split_sections(got_all, t, f, has_bag, layout)
    sections = [("body", t, body_idx)]
    if f is not None:
        # the section is checked whenever its reference exists — even with zero reader words (fix 1)
        sections.append(("furniture", f, furn_idx))
    known = 0
    for where, ref, idx in sections:
        got = [layout[i]["word"] for i in idx]
        matched = text_errors._indel_matches(ref, got)
        mref, mgot = set(matched), set(matched.values())
        sec = [e for e in errors if e.get("where") == where]
        known += len(sec)
        cov_r, cov_g = Counter(), Counter()
        for r in mref:
            cov_r[r] += 1
        for g in mgot:
            cov_g[g] += 1
        for e in sec:
            kind = e.get("kind")
            r0, r1 = e.get("ref_index", [-1, -1])
            g0, g1 = e.get("got_index", [-1, -1])
            if not (0 <= r0 <= r1 <= len(ref) and 0 <= g0 <= g1 <= len(got)):
                problems.append(f"{where}: {kind} range out of bounds ref {r0}:{r1} got {g0}:{g1}")
                continue
            for x in range(r0, r1):
                cov_r[x] += 1
            for x in range(g0, g1):
                cov_g[x] += 1
            want_exp = sanitize_line(" ".join(ref[r0:r1])) if r1 > r0 else None
            want_got = sanitize_line(" ".join(got[g0:g1])) if g1 > g0 else None
            if e.get("expected") != want_exp:
                problems.append(f"{where}: {kind} expected {e.get('expected')!r} != sanitize(slice) {want_exp!r}")
            if e.get("got") != want_got:
                problems.append(f"{where}: {kind} got {e.get('got')!r} != sanitize(slice) {want_got!r}")
            if any(x in mref for x in range(r0, r1)) or any(x in mgot for x in range(g0, g1)):
                problems.append(f"{where}: {kind} covers a word position the alignment matched")
            nr, ng = r1 - r0, g1 - g0
            if kind in ("wrong-char", "missing-char", "extra-char", "reordered", "mixed"):
                if (nr, ng) != (1, 1):
                    problems.append(f"{where}: {kind} must be one word each side (got {nr} x {ng})")
            elif kind == "glued":
                if nr < 2 or ng != 1:
                    problems.append(f"{where}: glued must be 2+ words vs 1 (got {nr} x {ng})")
            elif kind == "split":
                if nr != 1 or ng < 2:
                    problems.append(f"{where}: split must be 1 word vs 2+ (got {nr} x {ng})")
            elif kind == "space-moved":
                if nr < 2 or ng < 2:
                    problems.append(f"{where}: space-moved must be 2+ words each side (got {nr} x {ng})")
            elif kind == "missing-word":
                if nr != 1 or ng != 0:
                    problems.append(f"{where}: missing-word must be one word vs nothing (got {nr} x {ng})")
            elif kind == "extra-word":
                if nr != 0 or ng != 1:
                    problems.append(f"{where}: extra-word must be nothing vs one word (got {nr} x {ng})")
            elif kind == "displaced":
                if nr < 1 or ng < 1 or ref[r0:r1] != got[g0:g1] or nr != ng:
                    problems.append(f"{where}: displaced must be two identical subsequences (got {nr} x {ng})")
            else:
                problems.append(f"{where}: unknown kind {kind!r}")
            if e.get("got") is not None:
                p, ln = e.get("page"), e.get("line")
                if p is None or ln is None:
                    problems.append(f"{where}: {kind} with got but no page/line")
                else:
                    lines = pages[p - 1].splitlines() if 1 <= p <= len(pages) else []
                    line_words = ([sanitize_line(w) for w in metrics.words(lines[ln - 1])]
                                  if 1 <= ln <= len(lines) else [])
                    first = sanitize_line(e["got"].split(" ")[0])
                    if first not in line_words:
                        problems.append(f"{where}: {kind} first word {first!r} is not on page {p} line {ln}")
            if kind in ("wrong-char", "missing-char", "extra-char", "mixed") and not e.get("codepoints"):
                problems.append(f"{where}: {kind} without codepoints")
        for i in range(len(ref)):
            if cov_r[i] != 1:
                problems.append(f"{where}: reference word {i} covered {cov_r[i]} time(s), not once")
        for i in range(len(got)):
            if cov_g[i] != 1:
                problems.append(f"{where}: reader word {i} covered {cov_g[i]} time(s), not once")
    if known != len(errors):
        problems.append(f"{len(errors) - known} error(s) name an unknown `where`")
    return problems


def layout_of(pages):
    return text_errors.reader_layout(pages), [x["word"] for x in text_errors.reader_layout(pages)]


# ============================================================== 1. TABLE 3.1 (synthetic rows first)
T_BODY = "يقرأ الفاحص النص العربي كاملا ثم يكتب التقرير."
F_HDR, F_BAD = "عنوان عريض", "عنوان عرير"
TWO_TRUTH = T_BODY + "\n" + T_BODY
TWO_FURN = F_HDR + "\n" + F_HDR
BAG_FULL = Counter(ch for ch in metrics.N(TWO_FURN) if not ch.isspace())
BAG_HALF = Counter(ch for ch in metrics.N(F_HDR) if not ch.isspace())

row1 = text_errors.errors_for([T_BODY], T_BODY, None, Counter(), 1.0)
check("table3.1-row1-exact1-empty", row1["errors"] == [] and "errors_reason" not in row1
      and all(v == 0 for v in row1["error_counts"]["by_kind"].values())
      and all(v == 0 for v in row1["error_counts"]["by_chars"].values()), str(row1)[:200])

row2 = text_errors.errors_for([F_HDR + "\n" + T_BODY, F_HDR + "\n" + T_BODY], TWO_TRUTH, None, BAG_FULL, 0.0)
check("table3.1-row2-no-reference-null", row2["errors"] is None
      and row2.get("errors_reason") == "furniture-not-supplied" and row2["error_counts"] is None, str(row2)[:200])

row3 = text_errors.errors_for([F_HDR + "\n" + T_BODY, F_HDR + "\n" + T_BODY], TWO_TRUTH, TWO_FURN, BAG_HALF, 0.0)
check("table3.1-row3-marking-mismatch-empty", row3["errors"] == []
      and row3.get("errors_reason") == "furniture-marking-mismatch"
      and row3["error_counts"] == text_errors.count_errors([]), str(row3)[:200])

row4 = text_errors.errors_for([T_BODY.replace("العربي", "الغربي")], T_BODY, None, Counter(), 0.0)
check("table3.1-row4-otherwise-nonempty", isinstance(row4["errors"], list) and len(row4["errors"]) >= 1
      and "errors_reason" not in row4 and row4["error_counts"]["by_kind"]["wrong-char"] == 1, str(row4)[:200])

# Furniture separation (step 1): a wrong character in the header is ONE error in `furniture`, not two.
hdr_pages = [F_HDR + "\n" + T_BODY, F_BAD + "\n" + T_BODY]
hdr = text_errors.errors_for(hdr_pages, TWO_TRUTH, TWO_FURN, BAG_FULL, 0.0)
check("furniture:wrong-char-is-one-error-where-furniture",
      len(hdr["errors"]) == 1 and hdr["errors"][0]["kind"] == "wrong-char"
      and hdr["errors"][0]["where"] == "furniture" and hdr["errors"][0]["expected"] == "عريض"
      and hdr["errors"][0]["got"] == "عرير" and hdr["errors"][0]["page"] == 2 and hdr["errors"][0]["line"] == 1,
      str(hdr["errors"])[:300])
check("furniture:chars-match-helper",
      text_errors.furniture_chars_match(TWO_FURN, BAG_FULL) is True
      and text_errors.furniture_chars_match(TWO_FURN, BAG_HALF) is False
      and text_errors.furniture_chars_match(None, BAG_FULL) is None
      and text_errors.furniture_chars_match(TWO_FURN, Counter()) is None, "")


# Fix 1: a header/footer reference whose words no reader word fills is NOT skipped — every reference word
# is a missing-word error (`anchor: start`, no invented page/line), even when the reader section is empty.
def furniture_missing_all_problems():
    label = "furniture:missing-header-all-synthetic"
    res = text_errors.errors_for([T_BODY], T_BODY, TWO_FURN, BAG_FULL, 0.0)
    errs = res["errors"]
    if not isinstance(errs, list) or not errs:
        return [f"{label}: expected a non-empty error list, got {errs!r}"]
    probs = []
    miss = [e for e in errs if e["where"] == "furniture" and e["kind"] == "missing-word"]
    if [e["expected"] for e in miss] != ["عنوان", "عريض", "عنوان", "عريض"]:
        probs.append(f"{label}: furniture missing words {[e['expected'] for e in miss]!r}")
    if any(e.get("anchor") != "start" or e["page"] is not None or e["line"] is not None for e in miss):
        probs.append(f"{label}: a missing furniture word invented an anchor place")
    if any(e["where"] == "body" for e in errs):
        probs.append(f"{label}: body errors on a clean body")
    if res.get("errors_reason"):
        probs.append(f"{label}: errors_reason {res.get('errors_reason')!r} on a non-empty list")
    return probs


# Fix 2: a header missing a word on one page and a body extra word that resembles it (not identical):
# the body line holds no matched header word, so it is NOT stolen — missing-word in the header and
# extra-word in the body. The «عرير» header wrong-character check above stays one wrong-char.
def furniture_body_extra_problems():
    label = "furniture:missing-header-word-and-body-extra-word"
    p1 = F_HDR + "\n" + T_BODY
    p2 = "عنوان\n" + T_BODY.replace("النص", "النص عريضة")
    res = text_errors.errors_for([p1, p2], TWO_TRUTH, TWO_FURN, BAG_FULL, 0.0)
    errs = res["errors"]
    if not isinstance(errs, list):
        return [f"{label}: errors is {errs!r}"]
    got = sorted((e["kind"], e["where"]) for e in errs)
    if got != [("extra-word", "body"), ("missing-word", "furniture")]:
        return [f"{label}: expected missing-word/furniture + extra-word/body, got {got!r}"]
    miss = next(e for e in errs if e["kind"] == "missing-word")
    extra = next(e for e in errs if e["kind"] == "extra-word")
    probs = []
    if (miss["expected"], miss["got"], miss.get("anchor"), miss["page"], miss["line"]) != (
            "عريض", None, "after", 2, 1):
        probs.append(f"{label}: missing-word fields "
                     f"{(miss['expected'], miss['got'], miss.get('anchor'), miss['page'], miss['line'])!r}")
    if (extra["expected"], extra["got"], extra["page"], extra["line"]) != (None, "عريضة", 2, 2):
        probs.append(f"{label}: extra-word fields "
                     f"{(extra['expected'], extra['got'], extra['page'], extra['line'])!r}")
    return probs


def furniture_body_missing_word_problems():
    label = "furniture:body-still-lacks-same-word-not-stolen"
    body = "يقرأ الفاحص النص العربي"
    hdr = "عنوان عريض"
    bag = Counter(ch for ch in metrics.N(hdr) if not ch.isspace())
    res = text_errors.errors_for(["عنوان عريضة\n" + body], body + "\nعريضة", hdr, bag, 0.0)
    errs = res["errors"]
    if not isinstance(errs, list):
        return [f"{label}: errors is {errs!r}"]
    got = sorted((e["kind"], e["where"]) for e in errs)
    if got != [("displaced", "body"), ("missing-word", "furniture")]:
        return [f"{label}: expected missing-word/furniture + displaced/body, got {got!r}"]
    miss = next(e for e in errs if e["kind"] == "missing-word")
    disp = next(e for e in errs if e["kind"] == "displaced")
    probs = []
    if (miss["expected"], miss["got"], miss.get("anchor"), miss["page"], miss["line"]) != (
            "عريض", None, "after", 1, 1):
        probs.append(f"{label}: missing-word {miss!r}")
    if (disp["expected"], disp["got"]) != ("عريضة", "عريضة"):
        probs.append(f"{label}: displaced expected {disp['expected']!r} got {disp['got']!r}")
    return probs


def furniture_lowest_cost_problems():
    label = "furniture:lowest-pair-cost-not-first"
    body = "يقرأ الفاحص النص العربي"
    hdr = "عنوان عريض"
    bag = Counter(ch for ch in metrics.N(hdr) if not ch.isspace())
    res = text_errors.errors_for(["عنوان عرضان عريص\n" + body], body, hdr, bag, 0.0)
    errs = res["errors"]
    if not isinstance(errs, list):
        return [f"{label}: errors is {errs!r}"]
    got = sorted((e["kind"], e["where"]) for e in errs)
    if got != [("extra-word", "body"), ("wrong-char", "furniture")]:
        return [f"{label}: expected wrong-char/furniture + extra-word/body, got {got!r}"]
    wc = next(e for e in errs if e["kind"] == "wrong-char")
    extra = next(e for e in errs if e["kind"] == "extra-word")
    probs = []
    if (wc["expected"], wc["got"]) != ("عريض", "عريص"):
        probs.append(f"{label}: wrong-char pair {(wc['expected'], wc['got'])!r}")
    if (extra["expected"], extra["got"]) != (None, "عرضان"):
        probs.append(f"{label}: extra-word got {extra['got']!r}")
    return probs


for _label, _fn in (("furniture:missing-header-all-synthetic", furniture_missing_all_problems),
                    ("furniture:missing-header-word-and-body-extra-word", furniture_body_extra_problems),
                    ("furniture:body-still-lacks-same-word-not-stolen", furniture_body_missing_word_problems),
                    ("furniture:lowest-pair-cost-not-first", furniture_lowest_cost_problems)):
    _probs = _fn()
    check(_label, not _probs, "; ".join(_probs[:2]))

# ============================================================== Chrome fixtures: base case + two-page files
tmp = tempfile.mkdtemp(prefix="txt8-")
base_case = corpus_cases.by_id(["bld-heading"])[0]
base_truth = "\n".join(b["text"] for b in base_case["blocks"])
base_path = os.path.join(tmp, "base.pdf")
chrome.render_case(base_case, base_path, "chrome")
with pikepdf.open(base_path) as pdf:
    base_instr = list(pikepdf.parse_content_stream(pdf.pages[0]))
rng0 = block_range(base_instr, 0)                     # the heading «عنوان عريض»
truth2 = base_truth + "\n" + base_truth
REF2 = "عنوان عريض\nعنوان عريض"

# row 2 on a real file: typed /Pagination header on both pages, NO reference supplied
good_pdf = os.path.join(tmp, "good.pdf")
with pikepdf.open(base_path) as pdf:
    two_page(pdf, with_header(base_instr, rng0, copy_block(base_instr, rng0)), good_pdf)
good_noref = certificate.certify(good_pdf, truth_text=truth2)
bad_row2 = {n: r for n, r in good_noref["readers"].items()
            if not (r["errors"] is None and r.get("errors_reason") == "furniture-not-supplied"
                    and r["error_counts"] is None)}
check("table3.1-row2-real-file-no-reference", not bad_row2 and good_noref["furniture_chars_match"] is None,
      f"{sorted(bad_row2)} · fcm {good_noref['furniture_chars_match']}")

# row 3 on a real file: header typed /Pagination on page 1, bare /Artifact on page 2 — the marking is wrong,
# the text is right. The clean interleaving holds while the characters of the marked text are half the
# reference -> [] + furniture-marking-mismatch, and the certificate says furniture_chars_match false.
partial_pdf = os.path.join(tmp, "partial-marking.pdf")
with pikepdf.open(base_path) as pdf:
    p1 = with_header(base_instr, rng0, copy_block(base_instr, rng0))
    p2 = with_header(base_instr, rng0, copy_block(base_instr, rng0, kind="bare"))
    two_page(pdf, p1, partial_pdf, p2)
partial = certificate.certify(partial_pdf, truth_text=truth2, furniture_text=REF2)
bad_row3 = {}
for n, r in partial["readers"].items():
    if r["exact"] == 1.0 or r["errors"] == []:
        if r.get("errors_reason") != "furniture-marking-mismatch" or r["errors"] != []:
            bad_row3[n] = (r.get("errors_reason"), r["errors"])
tier_row3 = {n: partial["readers"][n] for n in ("pdfium", "pdfkit") if n in partial["readers"]}
check("table3.1-row3-real-file-incomplete-marking",
      bool(tier_row3) and partial["furniture_chars_match"] is False and not bad_row3
      and all(r.get("errors_reason") == "furniture-marking-mismatch" and r["errors"] == []
              for r in tier_row3.values()),
      f"fcm {partial['furniture_chars_match']} · {sorted(bad_row3)} · "
      f"{ {n: (r.get('errors_reason'), r['errors']) for n, r in tier_row3.items()} }")
# Both real table rows are valid certificate/3 records: validate accepts them (schema, file, verdict, table 3.1).
for tag_r, cert_obj, pdf_file in (("row2", good_noref, good_pdf), ("row3", partial, partial_pdf)):
    row_path = os.path.join(tmp, f"table-{tag_r}.cert.json")
    json.dump(cert_obj, open(row_path, "w", encoding="utf-8"), ensure_ascii=False)
    row_probs = certificate.validate(row_path, pdf_file)
    check(f"table3.1-{tag_r}-real-file-certificate-validates", row_probs == [], "; ".join(row_probs[:2]))

# Fix 1 on a real file: header «عنوان عريض» typed /Pagination on two pages, but the supplied header reference
# is «١» و«٢» — every reader word is present yet both reference words are missing. They must appear as
# missing-word in the furniture section for every reader (not silently dropped), and validate accepts the
# honest certificate.
ones_cert = certificate.certify(good_pdf, truth_text=truth2, furniture_text="١\n٢")
ones_probs = []
for _n, _r in ones_cert["readers"].items():
    _errs = _r["errors"] or []
    _miss = [(e["expected"], e.get("anchor"), e["page"], e["line"]) for e in _errs
             if e["where"] == "furniture" and e["kind"] == "missing-word"]
    if _miss != [("١", "start", None, None), ("٢", "start", None, None)]:
        ones_probs.append(f"{_n}: {_miss}")
ones_path = os.path.join(tmp, "header-ref-12.cert.json")
json.dump(ones_cert, open(ones_path, "w", encoding="utf-8"), ensure_ascii=False)
_ones_val = certificate.validate(ones_path, good_pdf)
check("furniture:header-ref-missing-words-real-file", not ones_probs and _ones_val == [],
      "; ".join(ones_probs[:2]) + f" · validate {_ones_val[:2]}")

# ============================================================== 2/3. TABLE 3.3, composites, special ties
C_PRE = "يكتب فريق العمل "
C_SUF = " ثم يراجع المدير النص"


def synth(a, b):
    truth = (C_PRE + a + C_SUF).split()
    reader = (C_PRE + b + C_SUF).split()
    truth_s, reader_s = " ".join(truth), " ".join(reader)
    exact = 1.0 if truth_s == reader_s else 0.0
    return text_errors.errors_for([reader_s], truth_s, None, Counter(), exact)["errors"]


# (ref, reader, [(kind, reversal, expected, got, chars(missing, extra, wrong, moved)), ...])
TABLE = [
    ("PDF/A-3b", "b-3A/PDF", [("reordered", "partial", "PDF/A-3b", "b-3A/PDF", (0, 0, 0, 8))]),
    ("٨١٪", "٪٨١", [("reordered", "partial", "٨١٪", "٪٨١", (0, 0, 0, 3))]),
    ("pdf.js", "js.pdf", [("reordered", "partial", "pdf.js", "js.pdf", (0, 0, 0, 6))]),
    ("#0F352B", "B352F#0", [("reordered", "partial", "#0F352B", "B352F#0", (0, 0, 0, 7))]),
    ("علم", "عمل", [("reordered", "partial", "علم", "عمل", (0, 0, 0, 3))]),
    ("كتاب", "باتك", [("reordered", "full", "كتاب", "باتك", (0, 0, 0, 4))]),
    ("المدرسة", "المدرصة", [("wrong-char", None, "المدرسة", "المدرصة", (0, 0, 1, 0))]),
    ("المدرسة", "المدسة", [("missing-char", None, "المدرسة", "المدسة", (1, 0, 0, 0))]),
    ("محرك", ")محرك", [("extra-char", None, "محرك", ")محرك", (0, 1, 0, 0))]),
    ("(زمرد)", "زمرد(", [("mixed", None, "(زمرد)", "زمرد(", (1, 0, 1, 0))]),
    ("المقابل", "المقا بل", [("split", None, "المقابل", "المقا بل", (0, 1, 0, 0))]),
    ("الصحيح مقابل", "الصحيحمقابل", [("glued", None, "الصحيح مقابل", "الصحيحمقابل", (1, 0, 0, 0))]),
    ("كتاب جديد", "كتا بجديد", [("space-moved", None, "كتاب جديد", "كتا بجديد", (1, 1, 0, 0))]),
    ("أولا ثانيا", "ثانيا أولا", [("displaced", None, "ثانيا", "ثانيا", (0, 0, 0, 5))]),
    ("كلمة", "", [("missing-word", None, "كلمة", None, (4, 0, 0, 0))]),
    ("", "زائدة", [("extra-word", None, None, "زائدة", (0, 5, 0, 0))]),
    ("سكيا (Skia)", "سكيا) Skia", [("extra-char", None, "سكيا", "سكيا)", (0, 1, 0, 0)),
                                   ("missing-char", None, "(Skia)", "Skia", (2, 0, 0, 0))]),
    ("و", "ق", [("missing-word", None, "و", None, (1, 0, 0, 0)),
                ("extra-word", None, None, "ق", (0, 1, 0, 0))]),
    ("الصحيح مقابل كتاب جديد", "الصحيحمقابل كتا بجديد",
     [("glued", None, "الصحيح مقابل", "الصحيحمقابل", (1, 0, 0, 0)),
      ("space-moved", None, "كتاب جديد", "كتا بجديد", (1, 1, 0, 0))]),
]
CHAR_KEYS_T = ("missing", "extra", "wrong", "moved")


def table_label(ref, expected):
    key = expected[0][0] + ("-" + expected[0][1] if expected[0][1] else "")
    return f"table3.3:{key}:{ref}"[:90]


def row_failures(label, ref, read, expected):
    """The named checks of one table row (kind, reversal, expected, got, chars, codepoints). Empty = holds."""
    out = []
    try:
        got = synth(ref, read)
    except Exception as exc:                                    # noqa: BLE001
        return [f"{label}-raised-{type(exc).__name__}"]
    if len(got) != len(expected):
        out.append(f"{label}-count={len(got)}!={len(expected)}")
    for i, exp in enumerate(expected):
        k, rev, want_e, want_g, want_chars = exp
        if i >= len(got):
            out.append(f"{label}-missing-error-{i}")
            continue
        e = got[i]
        fields = (e["kind"], e.get("reversal"), e["expected"], e["got"])
        if fields != (k, rev, want_e, want_g):
            out.append(f"{label}-got-{fields!r}!={(k, rev, want_e, want_g)!r}")
        want_chars_dict = dict(zip(CHAR_KEYS_T, want_chars))
        if e.get("chars") != want_chars_dict:
            out.append(f"{label}-chars-{e.get('chars')!r}!={want_chars_dict!r}")
        if k in ("wrong-char", "missing-char", "extra-char", "mixed"):
            want_cp = {"expected": [ord(c) for c in want_e], "got": [ord(c) for c in want_g]}
            if e.get("codepoints") != want_cp:
                out.append(f"{label}-codepoints-{e.get('codepoints')!r}!={want_cp!r}")
    return out


def row_entry(ref, read):
    for r, rd, exp in TABLE:
        if r == ref and rd == read:
            return table_label(r, exp), r, rd, exp
    raise KeyError((ref, read))


def row_check(ref, read):
    label, r, rd, exp = row_entry(ref, read)
    return label, row_failures(label, r, rd, exp)


for ref, read, expected in TABLE:
    label, probs = row_check(ref, read)
    check(label, not probs, "; ".join(probs[:3]))

# Two different errors on one line, both located on that line
two_line = "المدرسة كتاب جديد هنا"
two_read = "المدرصة كتا بجديد هنا"
two = text_errors.errors_for([two_read], two_line, None, Counter(), 0.0)["errors"]
check("table3.3:two-different-errors-on-one-line",
      len(two) == 2 and sorted(e["kind"] for e in two) == ["space-moved", "wrong-char"]
      and all(e["page"] == 1 and e["line"] == 1 for e in two)
      and all(e["line_text"] == two_read for e in two), str(two)[:300])

# «من» tie (step 4): expected at 5 and 31, appeared at 28 -> the displaced one is 31, not 5.
B = [f"كلمة{i}" for i in range(40)]
tie_t = B[:5] + ["من"] + B[5:30] + ["من"] + B[30:]
tie_r = B[:28] + ["من"] + B[28:]
tie = text_errors.errors_for([" ".join(tie_r)], " ".join(tie_t), None, Counter(), 0.0)["errors"]
disp = [e for e in tie if e["kind"] == "displaced"]
missing = [e for e in tie if e["kind"] == "missing-word"]
check("table3.3:displaced-tie-nearest-31-not-5",
      len(disp) == 1 and disp[0]["ref_index"] == [31, 32] and disp[0]["got_index"] == [28, 29]
      and disp[0]["expected_after"] == "كلمة29"
      and len(missing) == 1 and missing[0]["expected"] == "من" and missing[0]["ref_index"] == [5, 6],
      str([(e["kind"], e["ref_index"], e.get("expected_after")) for e in tie]))

# «س1 س2 صحيح نهاية» -> «صحيح ز1 ز2 نهاية»: NO displaced (the missing and extra words are split by a match)
no_disp = synth("س1 س2 صحيح نهاية", "صحيح ز1 ز2 نهاية")
check("table3.3:no-displaced-when-match-separates",
      sorted(e["kind"] for e in no_disp) == ["extra-word", "extra-word", "missing-word", "missing-word"]
      and not any(e["kind"] == "displaced" for e in no_disp),
      str([(e["kind"], e["expected"], e["got"]) for e in no_disp]))

# ---------------------------------------------------------------- fields: line_text / page / line / anchor /
# expected_after / codepoints (guard 4). Each returns problems prefixed by its own name.
def line_text_window_problems():
    label = "fields:line-text-window-around-got"
    words = [f"حرف{i}" for i in range(30)]
    words[20] = "المدرسة"
    truth_long = " ".join(words)
    words2 = list(words)
    words2[20] = "المدرصة"
    reader_long = " ".join(words2)
    errs = text_errors.errors_for([reader_long], truth_long, None, Counter(), 0.0)["errors"]
    if len(errs) != 1 or errs[0]["kind"] != "wrong-char":
        return [f"{label}: expected one wrong-char, got {[e['kind'] for e in errs]!r}"]
    e = errs[0]
    offset = reader_long.index("المدرصة")
    probs = []
    if offset <= 80:
        probs.append(f"{label}: fixture word sits at {offset}, not after character 80")
    lt = e.get("line_text") or ""
    if len(lt) != 80:
        probs.append(f"{label}: window length {len(lt)} != 80")
    if "المدرصة" not in lt:
        probs.append(f"{label}: first word of got is not visible in the window")
    if lt == reader_long[:80]:
        probs.append(f"{label}: window is the first 80 characters, not around the error")
    lo = max(0, min(offset - 40, len(reader_long) - 80))
    if lt != reader_long[lo:lo + 80]:
        probs.append(f"{label}: window {lt!r} is not the 40-before/40-after window")
    return probs


def missing_word_page2_problems():
    label = "fields:missing-word-page2-anchor-after"
    truth_pages = ["أ ب ج\nد هـ و", "ح ط ي\nك ل م"]
    read_pages = ["أ ب ج\nد هـ و", "ح ي\nك ل م"]
    errs = text_errors.errors_for(read_pages, "\n".join(truth_pages), None, Counter(), 0.0)["errors"]
    if len(errs) != 1 or errs[0]["kind"] != "missing-word":
        return [f"{label}: expected one missing-word, got "
                f"{[(e['kind'], e['expected']) for e in errs]!r}"]
    e = errs[0]
    probs = []
    if (e["expected"], e["got"], e.get("anchor"), e["page"], e["line"]) != ("ط", None, "after", 2, 1):
        probs.append(f"{label}: fields "
                     f"{(e['expected'], e['got'], e.get('anchor'), e['page'], e['line'])!r}")
    if e.get("line_text") is not None:
        probs.append(f"{label}: missing-word carries line_text {e.get('line_text')!r}")
    return probs


def missing_word_start_problems():
    label = "fields:missing-word-start-null-place"
    errs = text_errors.errors_for(["ب ج"], "أ ب ج", None, Counter(), 0.0)["errors"]
    if len(errs) != 1 or errs[0]["kind"] != "missing-word":
        return [f"{label}: expected one missing-word, got {[(e['kind'], e['expected']) for e in errs]!r}"]
    e = errs[0]
    probs = []
    if (e["expected"], e.get("anchor"), e["page"], e["line"]) != ("أ", "start", None, None):
        probs.append(f"{label}: fields {(e['expected'], e.get('anchor'), e['page'], e['line'])!r}")
    return probs


def displaced_expected_after_problems():
    label = "fields:displaced-expected-after"
    probs = []
    got = synth("أولا ثانيا", "ثانيا أولا")
    if len(got) != 1 or got[0]["kind"] != "displaced" or got[0].get("expected_after") != "أولا":
        after_word = got[0].get("expected_after") if got else None
        probs.append(f"{label}: after-word {after_word!r}")
    at_start = text_errors.errors_for(["كلمة1 كلمة2 كلمة3 كلمة0"],
                                      "كلمة0 كلمة1 كلمة2 كلمة3", None, Counter(), 0.0)["errors"]
    disp = [e for e in at_start if e["kind"] == "displaced"]
    if len(disp) != 1 or disp[0]["expected"] != "كلمة0" or disp[0].get("expected_after") is not None:
        probs.append(f"{label}: at-start "
                     f"{[(e['kind'], e['expected'], e.get('expected_after')) for e in at_start]!r}")
    return probs


def codepoints_problems():
    label = "fields:codepoints"
    probs = []
    e = synth("المدرسة", "المدرصة")[0]
    want = {"expected": [ord(c) for c in "المدرسة"], "got": [ord(c) for c in "المدرصة"]}
    if e.get("codepoints") != want:
        probs.append(f"{label}: wrong-char codepoints {e.get('codepoints')!r}")
    m = synth("(زمرد)", "زمرد(")[0]
    if m["kind"] != "mixed" or m.get("codepoints") != {
            "expected": [ord(c) for c in "(زمرد)"], "got": [ord(c) for c in "زمرد("]}:
        probs.append(f"{label}: mixed codepoints {m.get('codepoints')!r}")
    # a non-char kind whose text sanitize_line changes: the word carries U+200B, the display drops it
    hidden = text_errors.errors_for(["أ ب د"], "أ ب كلمة\u200b د", None, Counter(), 0.0)["errors"]
    if len(hidden) != 1 or hidden[0]["kind"] != "missing-word" or hidden[0]["expected"] != "كلمة":
        probs.append(f"{label}: hidden-char fixture {[(x['kind'], x.get('expected')) for x in hidden]!r}")
    elif hidden[0].get("codepoints") != {"expected": [ord(c) for c in "كلمة\u200b"], "got": None}:
        probs.append(f"{label}: sanitize-changed codepoints {hidden[0].get('codepoints')!r}")
    return probs


FIELD_CHECKS = [
    ("fields:line-text-window-around-got", line_text_window_problems),
    ("fields:missing-word-page2-anchor-after", missing_word_page2_problems),
    ("fields:missing-word-start-null-place", missing_word_start_problems),
    ("fields:displaced-expected-after", displaced_expected_after_problems),
    ("fields:codepoints", codepoints_problems),
]
for _flabel, _ffn in FIELD_CHECKS:
    _fprobs = _ffn()
    check(_flabel, not _fprobs, "; ".join(_fprobs[:2]))

# ============================================================== 6. CODE MUTATIONS (the rule is disabled
# inside text_errors — its function replaced at test time — and the named row/guard must fail)
@contextmanager
def patched(name, value):
    old = getattr(text_errors, name)
    setattr(text_errors, name, value)
    try:
        yield
    finally:
        setattr(text_errors, name, old)


_orig_pair_kind = text_errors._pair_kind
_orig_joins = text_errors._joins
_orig_section_errors = text_errors._section_errors


def _pair_kind_without(target, replacement="mixed"):
    def f(x, y):
        kind, rev = _orig_pair_kind(x, y)
        if kind == target:
            return replacement, None
        return kind, rev
    return f


def _joins_without(target):
    def f(a, b):
        hits, ua, ub = _orig_joins(a, b)
        keep, ua2, ub2 = [], list(ua), list(ub)
        for i, p, k, q in hits:
            kind = ("glued" if p - i >= 2 and q - k == 1
                    else "split" if p - i == 1 and q - k >= 2 else "space-moved")
            if kind == target:
                ua2 += list(range(i, p))
                ub2 += list(range(k, q))
            else:
                keep.append((i, p, k, q))
        return keep, sorted(set(ua2)), sorted(set(ub2))
    return f


KIND_CODE_MUTANTS = [
    ("reordered", "_pair_kind", lambda: _pair_kind_without("reordered"), "PDF/A-3b", "b-3A/PDF"),
    ("wrong-char", "_pair_kind", lambda: _pair_kind_without("wrong-char"), "المدرسة", "المدرصة"),
    ("missing-char", "_pair_kind", lambda: _pair_kind_without("missing-char"), "المدرسة", "المدسة"),
    ("extra-char", "_pair_kind", lambda: _pair_kind_without("extra-char"), "محرك", ")محرك"),
    ("mixed", "_pair_kind", lambda: _pair_kind_without("mixed", "wrong-char"), "(زمرد)", "زمرد("),
    ("split", "_joins", lambda: _joins_without("split"), "المقابل", "المقا بل"),
    ("glued", "_joins", lambda: _joins_without("glued"), "الصحيح مقابل", "الصحيحمقابل"),
    ("space-moved", "_joins", lambda: _joins_without("space-moved"), "كتاب جديد", "كتا بجديد"),
    ("displaced", "_displaced_runs", lambda: (lambda ref, got, ms, xs: []), "أولا ثانيا", "ثانيا أولا"),
    ("missing-word", "_missing_word_record", lambda: (lambda *a, **k: None), "كلمة", ""),
    ("extra-word", "_extra_word_record", lambda: (lambda *a, **k: None), "", "زائدة"),
]
for _kind, _attr, _mutant, _ref, _read in KIND_CODE_MUTANTS:
    _label = row_entry(_ref, _read)[0]
    with patched(_attr, _mutant()):
        _label2, _probs = row_check(_ref, _read)
    check(f"mutation:code-{_kind}:named-row-fails",
          bool(_probs) and any(_label in p for p in _probs), f"{_label} · {_probs[:2]}")

FIELD_MUTANTS = [
    ("chars", "_char_ops", lambda: (lambda x, y: text_errors._zero_chars()),
     "row", "المدرسة", "المدرصة", "table3.3:wrong-char:المدرسة"),
    ("moved", "_moved_chars", lambda: (lambda words: text_errors._zero_chars()),
     "row", "PDF/A-3b", "b-3A/PDF", "table3.3:reordered-partial:PDF/A-3b"),
    ("moved-displaced", "_moved_chars", lambda: (lambda words: text_errors._zero_chars()),
     "row", "أولا ثانيا", "ثانيا أولا", "table3.3:displaced:أولا ثانيا"),
    ("line_text", "_window",
     lambda: (lambda line_text, offset: line_text[:text_errors.WINDOW]),
     "field", None, None, "fields:line-text-window-around-got"),
    ("anchor", "_anchor_match", lambda: (lambda i, matched, matched_keys: None),
     "field", None, None, "fields:missing-word-page2-anchor-after"),
]
_FIELD_FNS = dict(FIELD_CHECKS)
for _mname, _attr, _mutant, _mode, _ref, _read, _label in FIELD_MUTANTS:
    with patched(_attr, _mutant()):
        if _mode == "row":
            _lbl, _probs = row_check(_ref, _read)
        else:
            _probs = _FIELD_FNS[_label]()
    check(f"mutation:code-{_mname}:named-check-fails",
          bool(_probs) and any(_label in p for p in _probs), f"{_label} · {_probs[:2]}")


def _skip_furniture(ref, layout, indices, where):
    if where == "furniture":
        return []
    return _orig_section_errors(ref, layout, indices, where)


with patched("_section_errors", _skip_furniture):
    _skip_probs = furniture_missing_all_problems()
check("mutation:code-skip-furniture:named-check-fails",
      bool(_skip_probs) and any("furniture:missing-header-all-synthetic" in p for p in _skip_probs),
      str(_skip_probs[:2]))

with patched("_body_lacks_like", lambda word, body_missing: False):
    _lacks_probs = furniture_body_missing_word_problems()
check("mutation:code-body-still-lacks-rule:named-check-fails",
      bool(_lacks_probs) and any("furniture:body-still-lacks-same-word-not-stolen" in p for p in _lacks_probs),
      str(_lacks_probs[:2]))

with patched("_better_candidate", lambda best, cost, position: (cost, position) if best is None else best):
    _cost_probs = furniture_lowest_cost_problems()
check("mutation:code-lowest-cost-rule:named-check-fails",
      bool(_cost_probs) and any("furniture:lowest-pair-cost-not-first" in p for p in _cost_probs),
      str(_cost_probs[:2]))

# ============================================================== 4.5 PDF PER KIND (CHK-3)
P1 = "هذه الصفحة الأولى سليمة."
T_SENT = "يقرأ الفاحص النص العربي كاملا ثم يكتب التقرير."
L1 = "السطر السابق في الصفحة الثانية سليم."
L2 = "والسطر التالي في الصفحة الثانية سليم أيضا."
KIND_PDFS = {
    "wrong-char": ("يقرأ الفاحص النص الغربي كاملا ثم يكتب التقرير.", "wrong-char"),
    "missing-char": ("يقرأ الفاحص النص العري كاملا ثم يكتب التقرير.", "missing-char"),
    "extra-char": ("يقرأ الفاحص النص العرربي كاملا ثم يكتب التقرير.", "extra-char"),
    "reordered-full": ("يقرأ الفاحص النص يبرعلا كاملا ثم يكتب التقرير.", "reordered"),
    "reordered-partial": ("يقرأ الفاحص النص العبري كاملا ثم يكتب التقرير.", "reordered"),
    "split": ("يقرأ الفاحص النص العر بي كاملا ثم يكتب التقرير.", "split"),
    "glued": ("يقرأ الفاحص النصالعربي كاملا ثم يكتب التقرير.", "glued"),
    "space-moved": ("يقرأ الفاحص النصا لعربي كاملا ثم يكتب التقرير.", "space-moved"),
    "displaced": ("يقرأ النص العربي كاملا ثم الفاحص يكتب التقرير.", "displaced"),
    "missing-word": ("يقرأ الفاحص النص كاملا ثم يكتب التقرير.", "missing-word"),
    "extra-word": ("يقرأ الفاحص النص العربي العربي كاملا ثم يكتب التقرير.", "extra-word"),
    "mixed": ("يقرأ الفاحص النص بريلاعع كاملا ثم يكتب التقرير.", "mixed"),
}
pdf_truth = P1 + "\n" + L1 + "\n" + T_SENT + "\n" + L2
kind_paths = {}
for key, (broken, want_kind) in KIND_PDFS.items():
    base_pdf = os.path.join(tmp, f"kind-{key}-base.pdf")
    custom_case(f"txt8-{key}", [P1, L1, broken, L2], base_pdf)
    with pikepdf.open(base_pdf) as pdf:
        ci = list(pikepdf.parse_content_stream(pdf.pages[0]))
        p1 = ci
        for m in (3, 2, 1):
            p1 = drop(p1, block_range(p1, m))
        out_pdf = os.path.join(tmp, f"kind-{key}.pdf")
        two_page(pdf, p1, out_pdf, drop(ci, block_range(ci, 0)))
    kind_paths[key] = out_pdf
kind_pages = pages_many("pdfium", list(kind_paths.values()))
for i, (key, (broken, want_kind)) in enumerate(KIND_PDFS.items()):
    pf_pages = kind_pages[i]
    intended = len(pf_pages) == 2 and metrics.words(pf_pages[1]) == metrics.words(L1 + " " + broken + " " + L2)
    # prove first that PDFium's text IS the intended broken text
    check(f"pdf:{key}:intended-broken-text", intended,
          f"page2 words {metrics.words(pf_pages[1]) if len(pf_pages) > 1 else pf_pages!r}")
    if not intended:
        check(f"pdf:{key}:one-error-at-page-2-line-2", False, "text not as intended")
        continue
    got = text_errors.errors_for(pf_pages, pdf_truth, None, Counter(), 0.0)["errors"]
    ok = (len(got) == 1 and got[0]["kind"] == want_kind and got[0]["page"] == 2 and got[0]["line"] == 2)
    detail = str([(e["kind"], e["where"], e["page"], e["line"], e["expected"], e["got"]) for e in got])[:300]
    if ok and want_kind == "reordered":
        ok = got[0].get("reversal") == ("full" if key.endswith("full") else "partial")
        if not ok:
            detail += f" · reversal {got[0].get('reversal')}"
    check(f"pdf:{key}:one-error-at-page-2-line-2", ok, detail)

# ============================================================== forced certificate + forged certificates
# A two-page fixture with TWO errors in the text of page 2 (wrong-char and space-moved) — enough to delete one
# and keep a plausible non-empty list.
two_pdf = os.path.join(tmp, "forge-base.pdf")
two_broken = "يقرأ الفاحص النص الغربي كاملا ثم يكتب التقرير"
custom_case("txt8-forge", [P1, L1, two_broken, L2], two_pdf)
with pikepdf.open(two_pdf) as pdf:
    ci = list(pikepdf.parse_content_stream(pdf.pages[0]))
    p1 = ci
    for m in (3, 2, 1):
        p1 = drop(p1, block_range(p1, m))
    forge_pdf = os.path.join(tmp, "forge.pdf")
    two_page(pdf, p1, forge_pdf, drop(ci, block_range(ci, 0)))
forge_truth = P1 + "\n" + L1 + "\n" + T_SENT + "\n" + L2
forge_truth_path = os.path.join(tmp, "forge-truth.txt")
open(forge_truth_path, "w", encoding="utf-8").write(forge_truth)
forge_cert = certificate.certify(forge_pdf, truth_text=forge_truth, truth_name="forge-truth.txt")
forge_errs = forge_cert["readers"]["pdfium"]["errors"]
forge_path = os.path.join(tmp, "forge.cert.json")
json.dump(forge_cert, open(forge_path, "w", encoding="utf-8"), ensure_ascii=False)
honest = certificate.validate(forge_path, forge_pdf, do_recheck=True, truth_path=forge_truth_path)
honest_plain = certificate.validate(forge_path, forge_pdf)
check("certificate:v3-honest-validates-and-rechecks", not honest and not honest_plain,
      f"{honest[:3]} / {honest_plain[:3]}")
check("certificate:forge-fixture-has-2-errors", len(forge_errs) == 2, str(forge_errs)[:200])

# (a) a deleted error, counts adjusted to the shorter list: `validate` alone cannot see it; `--recheck` can.
forged = json.loads(json.dumps(forge_cert))
forged["readers"]["pdfium"]["errors"] = forge_errs[1:]
forged["readers"]["pdfium"]["error_counts"] = text_errors.count_errors(forged["readers"]["pdfium"]["errors"])
fpath = os.path.join(tmp, "forge-deleted.json")
json.dump(forged, open(fpath, "w", encoding="utf-8"), ensure_ascii=False)
plain = certificate.validate(fpath, forge_pdf)
rechecked = certificate.validate(fpath, forge_pdf, do_recheck=True, truth_path=forge_truth_path)
check("forge:deleted-error-validate-alone-cannot-see-it", plain == [], str(plain[:2]))
check("forge:deleted-error-needs-recheck",
      any("pdfium.errors" in p or "error list" in p for p in rechecked), str(rechecked[:2]))

# (b) a changed count: `validate` alone refuses (the count must equal the list)
forged = json.loads(json.dumps(forge_cert))
forged["readers"]["pdfium"]["error_counts"]["by_kind"]["wrong-char"] += 1
fpath = os.path.join(tmp, "forge-count.json")
json.dump(forged, open(fpath, "w", encoding="utf-8"), ensure_ascii=False)
plain = certificate.validate(fpath, forge_pdf)
check("forge:count-mismatch-validate-refuses", any("by_kind" in p for p in plain), str(plain[:2]))

# (c) errors: null without a reason: `validate` alone refuses
forged = json.loads(json.dumps(forge_cert))
forged["readers"]["pdfium"]["errors"] = None
forged["readers"]["pdfium"]["error_counts"] = None
forged["readers"]["pdfium"].pop("errors_reason", None)
fpath = os.path.join(tmp, "forge-null.json")
json.dump(forged, open(fpath, "w", encoding="utf-8"), ensure_ascii=False)
plain = certificate.validate(fpath, forge_pdf)
check("forge:null-without-reason-validate-refuses",
      any("furniture-not-supplied" in p for p in plain), str(plain[:3]))

# (d) an empty list with furniture-marking-mismatch in a file whose error is in the text: a clean header with
# its reference matching /Pagination (furniture_chars_match true) and a body whose letter was transposed.
body_instr = list(base_instr)
tjs = [i for i in range(rng0[0], rng0[1] + 1) if str(body_instr[i].operator) == "Tj"]
body_instr[tjs[1]], body_instr[tjs[2]] = ins("Tj", body_instr[tjs[2]].operands[0]), ins("Tj", body_instr[tjs[1]].operands[0])
mark_pdf = os.path.join(tmp, "forge-marking.pdf")
with pikepdf.open(base_path) as pdf:
    two_page(pdf, with_header(body_instr, rng0, copy_block(base_instr, rng0)), mark_pdf)
mark_cert = certificate.certify(mark_pdf, truth_text=truth2, furniture_text=REF2)
forged = json.loads(json.dumps(mark_cert))
forged["readers"]["pdfium"]["errors"] = []
forged["readers"]["pdfium"]["error_counts"] = text_errors.count_errors([])
forged["readers"]["pdfium"]["errors_reason"] = "furniture-marking-mismatch"
fpath = os.path.join(tmp, "forge-mismatch.json")
json.dump(forged, open(fpath, "w", encoding="utf-8"), ensure_ascii=False)
plain = certificate.validate(fpath, mark_pdf)
check("forge:mismatch-reason-without-false-chars-validate-refuses",
      mark_cert["furniture_chars_match"] is True
      and any("furniture_chars_match false" in p for p in plain), str(plain[:3]))

# ============================================================== 7. NEGATIVE CONTROL: clean two-page file
clean_cert = certificate.certify(good_pdf, truth_text=truth2, furniture_text=REF2)
clean_ok = clean_cert["furniture_chars_match"] is True
for n in ("pdfium", "pdfkit"):
    r = clean_cert["readers"].get(n)
    if r is None:
        continue
    clean_ok = clean_ok and r["exact"] == 1.0 and r["errors"] == [] and "errors_reason" not in r
    clean_ok = clean_ok and all(v == 0 for v in r["error_counts"]["by_kind"].values())
check("clean:header-footer-reference-is-empty", clean_ok,
      str({n: (clean_cert["readers"][n]["exact"], clean_cert["readers"][n]["errors"])
           for n in ("pdfium", "pdfkit") if n in clean_cert["readers"]})[:250])

# ============================================================== 2/3. CORPUS: rows 1 & 4, reconstruction, shapes
print("building the corpus (66 cases)…")
corpus_tmp = os.path.join(tmp, "corpus")
os.makedirs(corpus_tmp, exist_ok=True)
corpus_list = corpus_cases.load_all()
corpus_paths = []
for case in corpus_list:
    p = os.path.join(corpus_tmp, f"{case['id']}.pdf")
    chrome.render_case(case, p, "chrome")
    corpus_paths.append(p)
ok_readers, _missing = available()


def corpus_truth(case):
    from conformance.checks import structure
    return structure._truth_text(case)


reader_pages = {name: pages_many(name, corpus_paths) for name in ok_readers}
row_fail = {name: [] for name in ok_readers}
recon_fail = {name: [] for name in ok_readers}
shape_fail = {name: [] for name in ok_readers}
for i, case in enumerate(corpus_list):
    truth = corpus_truth(case)
    scan = mcid_text.scan(corpus_paths[i])
    bag = pagination.bag(scan)
    for name in ok_readers:
        pages = reader_pages[name][i]
        reading = "\n".join(pages)
        exact = 0.0 if bag else metrics.exact(reading, truth)
        res = text_errors.errors_for(pages, truth, None, bag if bag else Counter(), exact)
        errs = res["errors"]
        if exact == 1 and errs != []:
            row_fail[name].append(f"{case['id']}: exact 1 but {len(errs)} error(s)")
        if exact == 0 and (errs is None or errs == []):
            row_fail[name].append(f"{case['id']}: not exact and errors is {type(errs).__name__}"
                                  f"/empty")
        probs = check_error_list(errs, pages, truth, None, bag if bag else Counter(), exact)
        if probs:
            recon_fail[name].append(f"{case['id']}: {probs[0]}")
            shape_fail[name].append(f"{case['id']}: {probs[0]}")
for name in sorted(ok_readers):
    check(f"table3.1-corpus:{name}:exact1-empty-and-otherwise-nonempty", not row_fail[name],
          "; ".join(row_fail[name][:3]))
    check(f"reconstruction-corpus:{name}", not recon_fail[name], "; ".join(recon_fail[name][:2]))
    check(f"shape-corpus:{name}", not shape_fail[name], "; ".join(shape_fail[name][:2]))

# ============================================================== 2/3. 1000 seeded random texts
rng = random.Random(3)
rand_problems = []
for trial in range(1000):
    alphabet = rng.choice(["اب", "ابت", "ابتجدهوز"])
    t = ["".join(rng.choice(alphabet) for _ in range(rng.randint(1, 3))) for _ in range(rng.randint(0, 9))]
    if trial % 2:
        r = ["".join(rng.choice(alphabet) for _ in range(rng.randint(1, 3))) for _ in range(rng.randint(0, 9))]
    else:
        s = list(" ".join(t))
        for _ in range(rng.randint(0, 3)):
            if s:
                i = rng.randrange(len(s))
                op = rng.random()
                if op < 0.4:
                    del s[i]
                elif op < 0.8:
                    s.insert(i, rng.choice(alphabet + " "))
                else:
                    s[i] = rng.choice(alphabet + " ")
        r = "".join(s).split()
    truth_s, reading_s = " ".join(t), " ".join(r)
    exact = 1.0 if truth_s == reading_s else 0.0
    res = text_errors.errors_for([reading_s], truth_s, None, Counter(), exact)
    errs = res["errors"]
    if exact == 1.0 and errs != []:
        rand_problems.append(f"trial {trial}: exact 1 but {len(errs)} error(s)")
    if exact == 0.0 and not errs:
        rand_problems.append(f"trial {trial}: not exact and errors is {type(errs).__name__}/empty")
    probs = check_error_list(errs, [reading_s], truth_s, None, Counter(), exact)
    if probs:
        rand_problems.append(f"trial {trial}: {probs[0]}")
        if len(rand_problems) > 5:
            break
check("reconstruction-and-shape:random-1000", not rand_problems, "; ".join(rand_problems[:4]))

# ============================================================== 2/3. THE REPORT AND THE GUIDE (when present)
REPORTS = os.environ.get("PDF_GOLD_REPORTS", os.path.expanduser("~/Projects/pdf-gold-standard-reports"))
ROUND = os.path.join(REPORTS, "round-2026-12-21")
DOCS = {
    "report": (os.path.join(ROUND, "punct-space", "after", "report.pdf"),
               os.path.join(ROUND, "checker-pagination", "truth", "report.txt"),
               os.path.join(ROUND, "checker-pagination", "truth", "report.furniture.txt"),
               "fc50c8b7a337d3ed6840369755c654e5e2c720b82602be7f427018410830a531"),
    "guide": (os.path.join(ROUND, "punct-space", "after", "guide-v3-ar.pdf"),
              os.path.join(ROUND, "checker-pagination", "truth", "guide.txt"),
              os.path.join(ROUND, "checker-pagination", "truth", "guide.furniture.txt"),
              "3d1be2c55bb917b311649d080605e06a353e31409621e86c491f8f4b844b2d6e"),
}
if not all(os.path.exists(doc[0]) for doc in DOCS.values()):
    print("SKIP reconstruction-and-shape:report+guide — the round-2026-12-21 files are not on this machine")
else:
    import hashlib
    for doc_name, (pdf_path, truth_path, furn_path, want_sha) in DOCS.items():
        got_sha = hashlib.sha256(open(pdf_path, "rb").read()).hexdigest()
        check(f"doc:{doc_name}:is-the-round-2026-12-21-file", got_sha == want_sha, f"sha256 {got_sha[:16]}…")
        truth = open(truth_path, encoding="utf-8-sig").read()
        furn = open(furn_path, encoding="utf-8-sig").read()
        scan = mcid_text.scan(pdf_path)
        bag = pagination.bag(scan)
        doc_pages = {n: pages_many(n, [pdf_path])[0] for n in ok_readers}
        for name, pages in doc_pages.items():
            reading = "\n".join(pages)
            exact = 1.0 if pagination.interleave_check(reading, truth, furn, bag)["ok"] else 0.0
            res = text_errors.errors_for(pages, truth, furn, bag, exact)
            probs = check_error_list(res["errors"], pages, truth, furn, bag, exact)
            check(f"reconstruction-and-shape:{doc_name}:{name}", not probs, "; ".join(probs[:2]))

# ============================================================== 3. DUMMY IMPLEMENTATIONS MUST FAIL
def dummy_whole_document(pages, truth):
    """A trivial implementation: one `mixed` error for the whole document."""
    ref = metrics.words(truth)
    got = metrics.words("\n".join(pages))
    return [{"kind": "mixed", "where": "body",
             "expected": sanitize_line(" ".join(ref)), "got": sanitize_line(" ".join(got)),
             "page": 1, "line": 1, "line_text": sanitize_line(pages[0].splitlines()[0]) if pages[0] else None,
             "ref_index": [0, len(ref)], "got_index": [0, len(got)], "chars": text_errors._zero_chars(),
             "codepoints": {"expected": [ord(c) for c in " ".join(ref)],
                            "got": [ord(c) for c in " ".join(got)]}}]


def dummy_mixed_per_big_region(pages, truth):
    """A second implementation: one `mixed` for every difference region longer than 4 words."""
    ref = metrics.words(truth)
    got = metrics.words("\n".join(pages))
    from rapidfuzz.distance import Indel
    errors = []
    for op in Indel.opcodes(ref, got):
        if op.tag == "equal":
            continue
        nr, ng = op.src_end - op.src_start, op.dest_end - op.dest_start
        if nr + ng > 4:
            errors.append({"kind": "mixed", "where": "body",
                           "expected": sanitize_line(" ".join(ref[op.src_start:op.src_end])),
                           "got": sanitize_line(" ".join(got[op.dest_start:op.dest_end])),
                           "page": 1, "line": 1, "line_text": None,
                           "ref_index": [op.src_start, op.src_end],
                           "got_index": [op.dest_start, op.dest_end],
                           "chars": text_errors._zero_chars(),
                           "codepoints": {"expected": [ord(c) for c in " ".join(ref[op.src_start:op.src_end])],
                                          "got": [ord(c) for c in " ".join(got[op.dest_start:op.dest_end])]}})
    return errors


dummy_truth = "ثابت أ ب ج د ه و ثابت"
dummy_reader = "ثابت خ ح ط ي ك ل ثابت"
whole_probs = check_error_list(dummy_whole_document([dummy_reader], dummy_truth), [dummy_reader],
                               dummy_truth, None, Counter(), 0.0)
check("dummy:one-mixed-for-whole-file-rejected", bool(whole_probs), "the dummy passed the guard")
region_probs = check_error_list(dummy_mixed_per_big_region([dummy_reader], dummy_truth), [dummy_reader],
                                dummy_truth, None, Counter(), 0.0)
check("dummy:mixed-per-region-over-4-words-rejected", bool(region_probs), "the dummy passed the guard")

print(f"\nTXT-8 CONTROLS: {len(ran)} checked · fixture {os.path.basename(tmp)}")
if fails:
    print(f"TEST FAILED — {fails}")
    raise SystemExit(1)
print("TXT-8 TEXT ERRORS GUARD PASSED")
