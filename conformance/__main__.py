"""conformance CLI — run · certify · validate · selftest · manifest.

  python3 -m conformance manifest --write          # derive corpus/MANIFEST.json from the cases
  python3 -m conformance run --engine chrome [--cases all|<id>…] --out DIR
  python3 -m conformance certify FILE --case ID -o FILE.cert.json
  python3 -m conformance validate FILE.cert.json FILE.pdf
  python3 -m conformance selftest [--engine chrome]
  python3 -m conformance ratchet accept --from results.json    # record one reader version's floors
  python3 -m conformance ratchet check  --from results.json    # the same comparison `run --ratchet` makes
"""
import argparse
import sys


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="conformance", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    m = sub.add_parser("manifest", help="derive corpus/MANIFEST.json (or check it)")
    m.add_argument("--write", action="store_true", help="rewrite the file; without it, only report drift")
    m.add_argument("--check", action="store_true", help="exit 1 when the stored manifest is not derived")

    r = sub.add_parser("run", help="build the corpus with one engine and measure every declared reader")
    r.add_argument("--engine", default="chrome", choices=["chrome", "chrome-raw", "typst", "weasyprint"])
    r.add_argument("--cases", nargs="*", default=["all"])
    r.add_argument("--out", default="/tmp/conformance")
    r.add_argument("--readers", nargs="*", default=None, help="subset of reader names (default: all)")
    r.add_argument("--ratchet", action="store_true", help="compare the run to ratchet.json (exit 1 on a drop)")
    r.add_argument("--accept", action="store_true", help="record this run as the new floors (manual, per commit)")
    r.add_argument("--force", action="store_true",
                   help="with --accept/ratchet accept: write floors even where the run is below the recorded one "
                        "(a deliberate rebase; not for a regression)")
    r.add_argument("--time-repeats", type=int, default=1, help="builds per case for the median time (E uses 3)")
    r.add_argument("--no-structure", action="store_true",
                   help="skip the structural checks and veraPDF (a quick text-metric run only)")

    c = sub.add_parser("certify", help="write a certificate for one file against one case or a truth text")
    c.add_argument("pdf")
    one = c.add_mutually_exclusive_group(required=True)
    one.add_argument("--case", help="a corpus case id")
    one.add_argument("--truth", help="a UTF-8 text file: the reference the file must reproduce")
    c.add_argument("--truth-name", default=None, help="a label for the truth text (never a path in the report)")
    c.add_argument("--furniture-truth", default=None,
                   help="a UTF-8 text file: the reference text of the running header/footer (TXT-7); "
                        "without it the header/footer text is NOT CHECKED, never `pass`")
    c.add_argument("--engine", default="unknown", choices=["chrome", "chrome-raw", "unknown"],
                   help="the producer you declare for this file (recorded as a declaration, not a measurement)")
    c.add_argument("-o", "--out", required=True)

    v = sub.add_parser("validate", help="validate a certificate against its file (schema, sha, verdict)")
    v.add_argument("cert")
    v.add_argument("pdf")
    v.add_argument("--recheck", action="store_true",
                   help="re-extract the file with the tier-1 readers and re-run every check")
    v.add_argument("--truth", default=None,
                   help="the same text the certificate was issued against (required to recheck a free-text one)")
    v.add_argument("--furniture-truth", default=None,
                   help="the same running header/footer reference the certificate was issued with (rechecks "
                        "the TXT-7 furniture check; without it a `pagination-text: pass` cannot be re-derived)")

    rt = sub.add_parser("ratchet", help="record or check floors from a saved results.json (one file per run)")
    rt.add_argument("action", choices=["accept", "check"])
    rt.add_argument("--from", dest="source", required=True, help="the results.json of the run")
    rt.add_argument("--file", dest="path", default=None, help="the floors file (default conformance/ratchet.json)")
    rt.add_argument("--force", action="store_true",
                    help="write floors even where the run is below the recorded one (a deliberate rebase)")

    s = sub.add_parser("selftest", help="planted mutations: every check must be seen failing")
    s.add_argument("--engine", default="chrome", choices=["chrome", "chrome-raw", "typst", "weasyprint"])

    a = ap.parse_args(argv)
    if a.cmd == "run" and a.force and not a.accept:
        ap.error("--force is only meaningful with --accept")
    if a.cmd == "run" and a.accept and a.ratchet:
        ap.error("--accept and --ratchet are alternatives: accept records the run, it does not check it")
    if a.cmd == "ratchet" and a.force and a.action != "accept":
        ap.error("--force is only meaningful with `ratchet accept`")
    if a.cmd == "manifest":
        from .corpus import manifest, coverage, cases
        if a.write:
            man = manifest.write()
            print(f"MANIFEST WRITTEN — {man['total']} cases · {coverage.summary(cases.load_all())}")
            return 0
        drift = manifest.problems()
        print("MANIFEST DRIFT:\n  " + "\n  ".join(drift) if drift else "MANIFEST OK — exactly what the cases derive")
        return 1 if drift else 0
    from .cli import run_command, certify_command, validate_command, selftest_command, ratchet_command
    if a.cmd == "ratchet":
        return ratchet_command(a)
    if a.cmd == "run":
        return run_command(a)
    if a.cmd == "certify":
        return certify_command(a)
    if a.cmd == "validate":
        return validate_command(a)
    if a.cmd == "selftest":
        return selftest_command(a)
    return 2


if __name__ == "__main__":
    sys.exit(main())
