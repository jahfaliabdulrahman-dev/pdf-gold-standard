#!/usr/bin/env python3
"""Planted faults for the phase-2 gate rules: one per new assertion, run on a built document.

The gate self-test's declared, printed suite (`MUTATION_SUITE_SIZE = 65`) is a published claim in the
guide and the report; adding a mutation there changes their printed counts and therefore their text
layer. These phase-2 assertions are proved here instead — five mutations (four negatives + one
positive control), same mechanics as `gate_selftest.py`, same `verify_pdf.gate()` — wired into CI
next to the self-test:

  · misplaced_toc_row     → contents-links (row box moved 6 pt while the order is unchanged)
  · misplaced_ref_row     → ref-links (the reference row's declared box)
  · foreign_dr_face       → acroform (a valid cloned face with a foreign BaseFont under /DR — only the
                            house-family assertion fails, message «outside the house family»)
  · foreign_dr_key        → acroform (the declared face renamed to an undeclared /DR key — only the
                            declared-key assertion fails, message «font entry»)
  · symbol_presentation_form → text-layer, positive: an unused CID mapped to U+FDFC (a Sc symbol that
    shares FB50-FDFF with letter variants) must still pass; a gate that calls it a letter form fails.

Each negative mutation is held to ONE failure (the expected check must be the only FAIL printed) and to
its message where declared, so a mutation cannot pass on a pre-existing failure. A document that declares
no AcroForm fields names those AcroForm mutations in `GATE_NA_EXTRA` (najd_gift_spec, phase 3): the runner
accepts a declared `NA` only when the mutation really cannot apply, and fails both an undeclared `NA` and a
stale declaration whose mutation did apply.

Usage: python3 scripts/test_gate_mutations_extra.py <built.pdf> [--spec <spec>]   (or PDF_SPEC=<spec>)
"""
import argparse
import contextlib
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

import spec_loader  # noqa: E402
import gate_selftest as S  # noqa: E402


def run_one(index: int, pdf: str, spec_name: str):
    S.bind(spec_loader.load(spec_name))
    S.SRC = pdf
    mutate, expect, green, require = S.EXTRA_MUTATIONS[index]
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        doc = S.fresh()
        try:
            out = mutate(doc)
            if out is S.NA:
                return mutate.__name__, "na", expect, buf.getvalue()
            if out is not None and hasattr(out, "page_count"):
                doc = out
            failed = S.G.gate(S.reread(doc))
        finally:
            S.restore_all()
            S.NS.SOURCE_HTML, S.NS.GATE_CHECKS = S.OLD_SOURCE, S.OLD_CHECKS
    text = buf.getvalue()
    if green:
        ok = not failed
    else:
        ok = (failed == [expect]) and (require is None or require in text)
    return mutate.__name__, ("ok" if ok else "missed"), failed, text


def main() -> int:
    spec_mod, rest = spec_loader.for_cli()
    ap = argparse.ArgumentParser(description="Planted faults for the phase-2 gate rules.")
    ap.add_argument("pdf", nargs="?", default=None)
    args = ap.parse_args(rest)
    if not args.pdf:
        ap.error("a built PDF is required (or pass --spec NEWS with a positional PDF)")
    pdf = args.pdf
    spec_name = spec_mod.__name__
    bad = 0
    declared_na = dict(getattr(spec_mod, "GATE_NA_EXTRA", {}) or {})
    suite_names = {fn.__name__ for fn, _expect, _green, _require in S.EXTRA_MUTATIONS}
    unknown_na = sorted(set(declared_na) - suite_names)
    if unknown_na:
        print(f"FAIL GATE_NA_EXTRA names not in EXTRA_MUTATIONS: {unknown_na}")
        return 1
    applied = na_declared = 0
    for i, (fn, expect, green, _require) in enumerate(S.EXTRA_MUTATIONS):
        name, status, _failed, log = run_one(i, pdf, spec_name)
        if status == "na":
            if name in declared_na:
                print(f"DECLARED-NA {name} -> {expect} — {declared_na[name]}")
                na_declared += 1
            else:
                print(f"FAIL {name} -> {expect} [{status}] (not declared n/a for {spec_name})")
                print(log[-400:])
                bad += 1
            continue
        if name in declared_na:
            print(f"FAIL {name} -> {expect} [stale exemption: mutation applied despite GATE_NA_EXTRA]")
            print(log[-400:])
            bad += 1
            continue
        print(("PASS " if status == "ok" else "FAIL ") + f"{name} -> {expect}"
              + (" (positive: gate must stay green)" if green else "")
              + f" [{status}]")
        if status != "ok":
            print(log[-400:])
            bad += 1
        else:
            applied += 1
    if bad:
        print(f"\nEXTRA MUTATIONS FAILED — {bad} of {len(S.EXTRA_MUTATIONS)} not caught by {spec_name}")
        return 1
    extra = f" + {na_declared} declared n/a" if na_declared else ""
    print(f"\nEXTRA MUTATIONS PASSED — {applied}/{len(S.EXTRA_MUTATIONS) - na_declared} applicable{extra} on {spec_name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
