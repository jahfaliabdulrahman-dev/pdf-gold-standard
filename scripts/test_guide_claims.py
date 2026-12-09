#!/usr/bin/env python3
"""Prove the guide's derived printed claims can fail by name — from both sides of the comparison.

`gate_selftest.py` carries the document mutations every CI-built document must exercise. The claim
mutations are guide-only (the report, print copy and najd have no invoice or certificate page), so they
live here instead of being declared n/a in a document CI builds — the same rule that keeps a CI document
from carrying an exemption.

Two kinds of case:
  * expected-side: the build reads a value the page does not print (the original four cases). They prove
    the comparison runs; they do NOT prove a number typed into the ink is noticed.
  * ink-side: the source is changed and BUILT, so the defect is on the page (a hand-typed ٢٥٤ instead of
    the placeholder, an extra code, an extra report row, a deleted report row). `gate-claims` must fail.
  * ink-copy: the built guide is mutated directly — one of three printed `PDF` identifiers is broken while
    the other two stay whole, and the independent copy of a short token that also occurs inside a longer
    source token is broken (`Chrome` inside `Chrome for Testing`). `ltr-runs` must fail in both: a clean
    copy — or a prefix of a longer token — cannot certify a broken copy.

Usage: python3 scripts/test_guide_claims.py guide-v2-ar.pdf
"""
import contextlib
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)

import render_markup  # noqa: E402
import spec_loader  # noqa: E402
import verify_pdf as G  # noqa: E402

NS = spec_loader.load()
if NS.__name__ != "nav_spec":
    raise SystemExit(f"this check is for the guide; PDF_SPEC selected {NS.__name__}")

CASES = []
INK_CASES = []


def case(name, apply, restore):
    CASES.append((name, apply, restore))


def ink_case(name, transform):
    INK_CASES.append((name, transform))


def _set(attr, value):
    old = getattr(NS, attr)
    return lambda: setattr(NS, attr, value), lambda: setattr(NS, attr, old)


apply, restore = _set("INVOICE_GATE_CHECKS", NS.INVOICE_GATE_CHECKS + 1)
case("wrong_invoice_count", apply, restore)

apply, restore = _set("BUG_REPORTS", NS.BUG_REPORTS[:-1])
case("wrong_report_count", apply, restore)

apply, restore = _set("INVOICE_TYPE_CODES", NS.INVOICE_TYPE_CODES + ("389",))
case("wrong_invoice_types", apply, restore)

apply, restore = _set("COPY_EXACT", NS.COPY_EXACT + 1)
case("wrong_copy_claim", apply, restore)


# ---------------------------------------------------------------- ink-side variants (built, not compared)
def _rows() -> str:
    return render_markup.bug_report_rows(NS)


def _row_parts(rows: str) -> list[str]:
    return re.findall(r'<div class="brow">.*?</div></div>', rows)


def _handwritten_check_count(src: str) -> str:
    """٢٥٤ typed into the markup where the sealed count placeholder belongs."""
    return src.replace("{{INVOICE_CHECK_CLAIM}}", "٢٥٤")


def _extra_type_code(src: str) -> str:
    """The page prints ٣٨٠ as a fifth accepted code; the card says four."""
    return src.replace(
        "{{INVOICE_TYPES_CLAIM}}",
        "٤ أنواع معتمدة (٣٨١، ٣٨٣، ٣٨٦، ٣٨٨، ٣٨٠)",
    )


def _extra_report_row(src: str) -> str:
    """A ninth row typed beside the generated eight: gate-claims must count rows, not ids alone."""
    extra = ('<div class="brow"><div class="beng">محرك اختبار</div>'
             '<div class="bissue">صف زائد يجب أن تكشفه البوابة بالاسم</div>'
             '<div class="bid">TEST-999</div></div>')
    return src.replace("{{BUG_REPORT_ROWS}}", _rows() + extra)


def _dropped_report_row(src: str) -> str:
    """The Adobe row deleted from the ink while BUG_REPORTS still declares eight."""
    kept = "".join(row for row in _row_parts(_rows()) if "UserVoice #51965133" not in row)
    return src.replace("{{BUG_REPORT_ROWS}}", kept)


ink_case("handwritten_invoice_count", _handwritten_check_count)
ink_case("extra_type_code", _extra_type_code)
ink_case("extra_report_row", _extra_report_row)
ink_case("dropped_report_row", _dropped_report_row)


def _break_one_duplicate_ltr_run(pdf: str) -> tuple[str, str]:
    """Break one of the three printed `PDF`s; the other two stay whole.

    The source declares three `<bdi>PDF</bdi>`s. Deleting one and drawing its halves on two lines leaves
    two whole copies; the old "any occurrence" check would pass. The count must name `PDF`.
    """
    d = tempfile.mkdtemp(prefix="ltr-dup-")
    out = os.path.join(d, "variant.pdf")
    doc = G.fitz.open(pdf)
    hit = None
    for page in doc:
        words = [w for w in page.get_text("words") if w[4] == "PDF"]
        if words:
            hit = (page, words[0])
            break
    if hit is None:
        doc.close()
        shutil.rmtree(d, ignore_errors=True)
        raise RuntimeError("no standalone PDF token in the ink")
    page, word = hit
    x0, y0, x1, y1 = word[:4]
    page.add_redact_annot((x0, y0, x1, y1), fill=(1, 1, 1))
    page.apply_redactions()
    page.insert_text((x0, y0 + 6), "PD", fontsize=7, fontname="helv")
    page.insert_text((x0, y0 + 14), "F", fontsize=7, fontname="helv")
    doc.save(out, garbage=3, deflate=True)
    doc.close()
    return out, d


_OVERLAP_IDENT = r"A-Za-z0-9_.+/\-"


def _overlap_pair(segments: list[str]) -> tuple[str, str] | None:
    """The longest source segment that contains a shorter source segment as a whole token.

    The separator is whatever is not an identifier character — a space today (`Chrome` inside
    `Chrome for Testing`). It is derived from the source; no name is special-cased.
    """
    order = sorted(set(segments), key=lambda s: (-len(s), s))
    for long in order:
        for short in order:
            if len(short) >= len(long):
                continue
            pattern = re.compile(rf"(?<![{_OVERLAP_IDENT}]){re.escape(short)}(?![{_OVERLAP_IDENT}])")
            if pattern.search(long):
                return short, long
    return None


def _standalone_word(pdf: str, short: str, long: str):
    """A printed `short` on a line that does not also carry `long` (its independent copy)."""
    doc = G.fitz.open(pdf)
    long_pattern = re.compile(rf"(?<![{_OVERLAP_IDENT}]){re.escape(long)}(?![{_OVERLAP_IDENT}])")
    for page in doc:
        lines = {}
        for word in page.get_text("words"):
            lines.setdefault((word[5], word[6]), []).append(word)
        for words in lines.values():
            text = " ".join(word[4] for word in words)
            if long_pattern.search(text):
                continue
            for word in words:
                if word[4] == short:
                    return doc, page, word
    doc.close()
    return None


def _break_one_overlapping_ltr_run(pdf: str) -> tuple[str, str, str, str]:
    """Break the independent copy of a short token that also lives inside a longer source token.

    `Chrome` is declared once and `Chrome for Testing` once; the shorter token's prefix inside the
    longer one must not stand in for its broken independent copy. The pair is derived, not named.
    """
    pair = _overlap_pair(G.source_ltr_segments())
    if pair is None:
        raise RuntimeError("no whole source token occurs inside a longer source token")
    short, long = pair
    found = _standalone_word(pdf, short, long)
    if found is None:
        raise RuntimeError(f"no independent printed occurrence of {short!r} outside {long!r}")
    doc, page, word = found
    d = tempfile.mkdtemp(prefix="ltr-overlap-")
    out = os.path.join(d, "variant.pdf")
    x0, y0, x1, y1 = word[:4]
    page.add_redact_annot((x0, y0, x1, y1), fill=(1, 1, 1))
    page.apply_redactions()
    if " " in short:
        head, tail = short.split(" ", 1)
    else:
        cut = max(1, len(short) // 2)
        head, tail = short[:cut], short[cut:]
    page.insert_text((x0, y0 + 6), head, fontsize=7, fontname="helv")
    page.insert_text((x0, y0 + 14), tail, fontsize=7, fontname="helv")
    doc.save(out, garbage=3, deflate=True)
    doc.close()
    return out, d, short, long


_WRAPPER = '''\
import os, runpy, sys
ROOT = {root!r}
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import nav_spec as NS
NS.SOURCE_HTML = sys.argv[1]
sys.argv = [os.path.join(ROOT, "build.py"), sys.argv[1], sys.argv[2]]
try:
    runpy.run_path(sys.argv[0], run_name="__main__")
except SystemExit:
    pass
'''


def _build_variant(transform) -> tuple[str, str, str]:
    """Build the guide from a mutated source; return (pdf, variant html, temp dir).

    The wrapper points the spec's SOURCE_HTML at the variant before build.py imports it, so the gate
    inside build.py reads the same source it built from. Without that, the row-count check would read
    the unmutated template and a ninth ink row would pass.
    """
    src = open(os.path.join(ROOT, NS.SOURCE_HTML), encoding="utf-8").read()
    new = transform(src)
    if new == src:
        raise RuntimeError("the ink mutation did not change the source")
    d = tempfile.mkdtemp(prefix="claim-variant-")
    srcp = os.path.join(d, "variant.html")
    out = os.path.join(d, "variant.pdf")
    with open(srcp, "w", encoding="utf-8") as fh:
        fh.write(new)
    wrapper = os.path.join(d, "run_build.py")
    with open(wrapper, "w", encoding="utf-8") as fh:
        fh.write(_WRAPPER.format(root=ROOT))
    env = {**os.environ, "PDF_SPEC": "nav_spec"}
    r = subprocess.run([sys.executable, wrapper, srcp, out], capture_output=True, text=True, env=env)
    partial = out[:-4] + ".partial.pdf"
    pdf = out if os.path.exists(out) else partial
    if not os.path.exists(pdf):
        raise RuntimeError("the variant produced no PDF:\n" + (r.stdout + r.stderr)[-3000:])
    return pdf, srcp, d


def _run_ink(name, transform) -> bool:
    pdf, srcp, d = _build_variant(transform)
    old_src = NS.SOURCE_HTML
    NS.SOURCE_HTML = srcp
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            bad = G.gate(G.open_for_gate(pdf))
    finally:
        NS.SOURCE_HTML = old_src
        shutil.rmtree(d, ignore_errors=True)
    caught = "gate-claims" in bad
    print(f">>> {name:24s} expect FAIL gate-claims -> "
          f"{'CAUGHT' if caught else 'MISSED'} {bad}")
    return caught


def run(pdf: str) -> int:
    failures = []
    with contextlib.redirect_stdout(io.StringIO()):
        base = G.gate(G.open_for_gate(pdf))
    if base:
        print(f"BASELINE FAILED — {base}")
        return 1
    print("baseline: PASS")
    for name, apply, restore in CASES:
        try:
            apply()
            with contextlib.redirect_stdout(io.StringIO()):
                bad = G.gate(G.open_for_gate(pdf))
        finally:
            restore()
        caught = "gate-claims" in bad
        print(f">>> {name:24s} expect FAIL gate-claims -> "
              f"{'CAUGHT' if caught else 'MISSED'} {bad}")
        if not caught:
            failures.append(name)
    if os.environ.get("CHROME_PATH") is None:
        print("note: CHROME_PATH is unset — the ink-side cases need the pinned Chrome and will fail loudly if it cannot build")
    for name, transform in INK_CASES:
        try:
            if not _run_ink(name, transform):
                failures.append(name)
        except RuntimeError as exc:
            print(f">>> {name:24s} BUILD FAILED — {exc}")
            failures.append(name)

    # A duplicated source token with one broken ink copy: the count must notice, not any clean copy.
    d = None
    try:
        mut, d = _break_one_duplicate_ltr_run(pdf)
        with contextlib.redirect_stdout(io.StringIO()):
            bad = G.gate(G.open_for_gate(mut))
        caught = "ltr-runs" in bad
        print(f">>> {'broken_duplicate_ltr_run':24s} expect FAIL ltr-runs        -> "
              f"{'CAUGHT' if caught else 'MISSED'} {bad}")
        if not caught:
            failures.append("broken_duplicate_ltr_run")
    except RuntimeError as exc:
        print(f">>> {'broken_duplicate_ltr_run':24s} MUTATION FAILED — {exc}")
        failures.append("broken_duplicate_ltr_run")
    finally:
        if d:
            shutil.rmtree(d, ignore_errors=True)

    # A short token that also occurs inside a longer source token: break its independent copy.
    d = None
    try:
        mut, d, short, long = _break_one_overlapping_ltr_run(pdf)
        with contextlib.redirect_stdout(io.StringIO()):
            bad = G.gate(G.open_for_gate(mut))
        caught = "ltr-runs" in bad
        print(f">>> {'broken_overlapping_ltr_run':24s} ({short} inside {long}) expect FAIL ltr-runs -> "
              f"{'CAUGHT' if caught else 'MISSED'} {bad}")
        if not caught:
            failures.append("broken_overlapping_ltr_run")
    except RuntimeError as exc:
        print(f">>> {'broken_overlapping_ltr_run':24s} NONE — {exc}")
        failures.append("broken_overlapping_ltr_run")
    finally:
        if d:
            shutil.rmtree(d, ignore_errors=True)

    if failures:
        print(f"GUIDE CLAIM MUTATIONS FAILED — {failures}")
        return 1
    print(f"GUIDE CLAIM MUTATIONS PASSED — {len(CASES) + len(INK_CASES) + 2} cases, "
          f"gate-claims caught each (and ltr-runs caught both overlap shapes)")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python3 scripts/test_guide_claims.py guide-v2-ar.pdf")
    raise SystemExit(run(sys.argv[1]))
