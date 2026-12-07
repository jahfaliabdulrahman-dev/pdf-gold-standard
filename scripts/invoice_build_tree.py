#!/usr/bin/env python3
"""Build the 30-document set (21 invoices + 4 large documents + 5 F3a notes) from ONE tree, into <out>/final.

    python3 scripts/invoice_build_tree.py <tree> <out-dir>            # 21 + 4 + 5 = 30 PDFs
    python3 scripts/render_sha.py --same-tree <old>/final <new>/final # the pixel verdict

Every document is byte-identical to `main` except ONE declared move: the authority's `Self-billing
invoice` sample, whose title carries the DD row 10 mark. So the honest verdict is `29/30 SAME + 1 MOVED`,
and the comparison command must declare it (`--expect-moved "official-Self-billing invoice.pdf"`).

The set: the authority's 15 official `388` invoices (12 standard + 3 simplified), the corpus's six `388`
cases, and the four large documents (guide, report, report-print, najd). Each invoice goes through THAT
tree's `pdf_gold.invoice.render.build`; each large document through that tree's own `build.py` with its own
`PDF_SPEC`, so the comparison is between two builds of the same source, not between a build and a file.

`final/` holds only the documents: the `.raw.pdf` intermediates the large builder writes stay in
`big-<label>/`, because a count that includes an artefact of the build is a bigger number than the claim.
"""
import os
import shutil
import subprocess
import sys

#: The authority's 15 `388` samples, by the name the SDK files them under (12 standard, 3 simplified).
OFFICIAL_388 = (
    "Nominal supply invoice",
    "Simplified Tax Invoice with Zero Rated Item",
    "Simplified_Invoice",
    "Advance Payment adjustments with foreign currency invoice",
    "Advance Payment adjustments with rate change scenarios",
    "Advance Payment adjustments",
    "Exempt Tax Invoice",
    "Export invoice",
    "Out of Scope Standard Tax Invoice",
    "Self-billing invoice",
    "Standard Invoice with Document Level Charge",
    "Standard Invoice with Payable Rounding Adjustment",
    "Standard_Invoice",
    "Summary Invoice",
    "Third party billing",
)
#: The corpus's six `388` cases — the ones the gates build on every run.
CORPUS_388 = ("standard-clear", "simplified", "standard-doc-allowance", "standard-rounding",
              "standard-latin-id", "standard-no-crn")
#: F3a's five notes, built as a SECOND set beside the 25: they are the documents whose fonts, party
#: cards and reason rows must stay pixel-identical while F3b adds pagination. Keeping them in their own
#: group is what lets the report say `25/25` for the owner's zero-change set and `5/5` for the notes
#: without one number standing for the other.
NOTE_CASES = ("standard-credit-note", "standard-debit-note", "simplified-credit-note",
              "simplified-debit-note", "standard-credit-note-latin")
#: label, filename, PDF_SPEC, source HTML — each tree's own entry point for the four large documents.
BIG = (("guide", "guide.pdf", "nav_spec", "guide-v2.html"),
       ("report", "report.pdf", "report_spec", "report-v1.html"),
       ("report-print", "report-print.pdf", "report_print_spec", "report-v1.html"),
       ("najd", "najd.pdf", "najd_spec", "najd.html"))
SAMPLES = os.path.expanduser("~/.cache/zatca-sdk/238-R3.4.8/zatca-einvoicing-sdk-Java-238-R3.4.8/Data/Samples")


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    tree = os.path.abspath(argv[0])
    out = os.path.abspath(argv[1])
    final = os.path.join(out, "final")
    os.makedirs(final, exist_ok=True)

    sys.path[:0] = [tree]
    from pdf_gold.invoice.render import build  # noqa: E402  (the tree under test, not this checkout)

    by_stem = {}
    for root, _dirs, files in os.walk(SAMPLES):
        for name in files:
            if name.endswith(".xml"):
                by_stem.setdefault(name[:-4], os.path.join(root, name))
    sources = [(os.path.join(tree, "conformance", "corpus", "invoices", n + ".xml"), "corpus-" + n)
               for n in CORPUS_388]
    sources += [(by_stem[stem], "official-" + stem) for stem in OFFICIAL_388]

    for path, name in sources:
        with open(path, "rb") as fh:
            data = fh.read()
        build(data, os.path.join(final, name + ".pdf"))

    for stem in NOTE_CASES:
        with open(os.path.join(tree, "conformance", "corpus", "invoices", stem + ".xml"), "rb") as fh:
            data = fh.read()
        build(data, os.path.join(final, "note-" + stem + ".pdf"))

    for label, filename, spec, source in BIG:
        work = os.path.join(out, "big-" + label)
        os.makedirs(work, exist_ok=True)
        out_pdf = os.path.join(work, filename)
        proc = subprocess.run([sys.executable, "build.py", source, out_pdf], cwd=tree,
                              env=dict(os.environ, PDF_SPEC=spec), capture_output=True, text=True)
        if proc.returncode != 0:
            print(f"{label}: BUILD FAILED\n{proc.stdout[-400:]}\n{proc.stderr[-400:]}", file=sys.stderr)
            return 1
        shutil.copyfile(out_pdf, os.path.join(final, filename))

    total = len(sources) + len(NOTE_CASES) + len(BIG)
    print(f"{tree}\n  built {total} PDFs into {final}: {len(sources)} invoices + {len(BIG)} big documents "
          f"+ {len(NOTE_CASES)} notes (note-*.pdf, the F3a set)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
