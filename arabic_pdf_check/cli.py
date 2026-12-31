"""Command line: `check` (blind), `verify` (reference), `validate` (a certificate against its file)."""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
THRESHOLDS = os.path.join(HERE, "thresholds.json")


def load_thresholds() -> dict:
    with open(THRESHOLDS, encoding="utf-8") as fh:
        return json.load(fh)


def check_command(a) -> int:
    from . import blind, markdown
    try:
        report = blind.check(a.pdf, load_thresholds())
    except blind.Refused as exc:
        print(f"REFUSED — {exc}")
        return 2
    except Exception as exc:
        print(f"REFUSED — {type(exc).__name__}: {' '.join(str(exc).split())[:300]}")
        return 2
    text = markdown.render_blind(report)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as fh:
            json.dump(report, fh, ensure_ascii=False, indent=1, sort_keys=True)
            fh.write("\n")
    if a.md:
        with open(a.md, "w", encoding="utf-8") as fh:
            fh.write(text)
    if not a.out and not a.md:
        print(text)
    else:
        # The file's verdict first, the highest reader risk second: a reader's known behaviour is not the
        # file's grade (the assignment's «تُعلَن ولا تُحسب على الملف»). One line, two different claims.
        from .markdown import LEVEL_AR
        reader_top = LEVEL_AR[max(list(report["risk"]["readers"].values()) + ["low"],
                                  key=lambda lv: {"low": 0, "medium": 1, "high": 2}[lv])]
        # `null` is not a level: the console line says why there is no verdict instead of printing «None».
        file_claim = report["risk"]["file"]
        if file_claim.get("level") is None:
            floor = report["risk"].get("floor")
            print(f"حكم الملف: لا حكم — قرأ {file_claim.get('voters')} من "
                  f"{report['majority']['declared']}، والحكم يحتاج {floor} قرّاء · "
                  f"أعلى خطر لدى قارئ: {reader_top} · "
                  f"القرّاء: {', '.join(report['readers'])}")
        else:
            print(f"حكم الملف: {file_claim['level']} · الثقة: {file_claim['confidence']} · "
                  f"أعلى خطر لدى قارئ: {reader_top} · "
                  f"القرّاء: {', '.join(report['readers'])}")
        if a.out:
            print(f"JSON: {a.out}")
        if a.md:
            print(f"Markdown: {a.md}")
    return 0


def verify_command(a) -> int:
    from conformance import certificate
    from . import markdown
    try:
        truth = open(a.truth, encoding="utf-8-sig").read()   # a BOM is not a character of the text
    except OSError as exc:
        print(f"REFUSED — the truth file cannot be read: {exc}")
        return 2
    furniture_text = None
    if getattr(a, "furniture_truth", None):
        try:
            furniture_text = open(a.furniture_truth, encoding="utf-8-sig").read()
        except OSError as exc:
            print(f"REFUSED — the header/footer reference file cannot be read: {exc}")
            return 2
    try:
        cert = certificate.certify(a.pdf, truth_text=truth, truth_name=os.path.basename(a.truth),
                                   furniture_text=furniture_text)
    except (certificate.CertError, RuntimeError) as exc:
        print(f"REFUSED — {exc}")
        return 2
    except Exception as exc:
        print(f"REFUSED — {type(exc).__name__}: {' '.join(str(exc).split())[:300]}")
        return 2
    text = markdown.render_reference(cert)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as fh:
            json.dump(cert, fh, ensure_ascii=False, indent=1, sort_keys=True)
            fh.write("\n")
    if a.md:
        with open(a.md, "w", encoding="utf-8") as fh:
            fh.write(text)
    if not a.out and not a.md:
        print(text)
    else:
        print(certificate.human_summary(cert))
    return 0 if cert["verdict"] == "PASS" else 1


def words_command(a) -> int:
    """Are the words a reader copies the words the source separated? Glued and split words, per reader."""
    from conformance.checks import copied_words
    from conformance.readers import available
    try:
        truth = open(a.truth, encoding="utf-8-sig").read()
    except OSError as exc:
        print(f"REFUSED — the truth file cannot be read: {exc}")
        return 2
    ok, missing = available()
    if "pdfium" not in ok:
        print(f"REFUSED — PDFium is not available: {missing.get('pdfium', 'no reason given')}")
        return 2
    report = {"readers": {}, "missing_readers": missing}
    try:
        for name, module in sorted(ok.items()):
            pages = [copied_words.as_read(name, page) for page in module.pages_many([a.pdf])[0]]
            source = truth.split("\f")
            if len(source) > 1 and not source[-1].strip():
                source = source[:-1]
            if len(source) > 1 and len(source) != len(pages):
                print(f"REFUSED — the truth text has {len(source)} page(s) (form feeds), the document {len(pages)}")
                return 2
            per_page = len(source) == len(pages) and len(pages) > 1
            if not per_page:                       # no page breaks in the truth text: the document as a whole
                source, pages = [truth], ["\n".join(pages)]
            report["readers"][name] = [
                {"page": page if per_page else None, "kind": kind, "words": what}
                for page, kind, what in copied_words.compare_pages(source, pages, strict=name == "pdfium")]
    except Exception as exc:
        print(f"REFUSED — {type(exc).__name__}: {' '.join(str(exc).split())[:300]}")
        return 2
    if a.out:
        with open(a.out, "w", encoding="utf-8") as fh:
            json.dump(report, fh, ensure_ascii=False, indent=1, sort_keys=True)
            fh.write("\n")
    for name, rows in report["readers"].items():
        counts = {kind: sum(row["kind"] == kind for row in rows) for kind in copied_words.KINDS}
        print(f"{name}: " + (" · ".join(f"{kind} {n}" for kind, n in counts.items() if n) or "0"))
        for row in rows:
            if row["kind"] != "boundary":
                where = f"p{row['page']} " if row["page"] else ""
                print(f"  {where}{row['kind']} «{row['words']}»")
    for name, why in missing.items():
        print(f"{name}: NOT MEASURED — {why}")
    return 1 if report["readers"]["pdfium"] else 0


def controls_command(a) -> int:
    """Run the controls now and store them — the only command that runs the controls (readers and PDF tools)."""
    from conformance.readers import available, declared, limitations
    from conformance.readers.controls_runner import cache_root
    ok, _missing = available()
    if not ok:
        print("REFUSED — no reader is available; no control can be proved")
        return 2
    if not a.refresh:
        print(f"cache: {cache_root()} · {len(ok)} reader(s); pass --refresh to run and store the controls")
        return 0
    stored = refused = 0
    for name, mod in ok.items():
        version = mod.version()
        for kind, registry in (("limit", limitations), ("behaviour", declared)):
            held, refusals, controls = registry.usable(name, version, mode="refresh")
            for control in controls:
                stored += 1
                print(f"PASS {kind}:{name} {version} — stored")
            for why in refusals:
                refused += 1
                print(f"FAIL {kind}:{name} {version} — {why}")
    print(f"controls: {stored} stored, {refused} refused · cache {cache_root()}")
    return 0


def install_pdfjs_command(a) -> int:
    """Install the pinned pdf.js package into the cache with `npm ci` from the shipped lockfile."""
    from conformance.readers import pdfjs
    try:
        target = pdfjs.install()
    except Exception as exc:
        print(f"REFUSED — {' '.join(str(exc).split())[:300]}")
        return 2
    print(f"pdf.js installed in {target} (npm ci from conformance/readers/package-lock.json)")
    return 0


def manifest_command(a) -> int:
    from conformance.readers import MUPDF_INSTALL, MUPDF_REMOVE, available, declared, limitations
    ok, missing = available()
    payload = {"thresholds": load_thresholds(), "readers": {}, "missing_readers": missing,
               # The licence of what this tool does NOT install, named where a customer looks. PyMuPDF is the one
               # optional reader with obligations; the shipped set is AGPL-free (`test_packaging.py` proves it,
               # the `checker-bare` CI job proves it physically).
               "optional_readers": {"mupdf": {
                   "licence": "AGPLv3 or commercial (pymupdf.io/licensing)",
                   "installed": "mupdf" in ok,
                   "install": MUPDF_INSTALL,
                   "remove": MUPDF_REMOVE,
                   "shipped": False}}}
    for name, mod in ok.items():
        version = mod.version()
        limits, refused, controls = limitations.usable(name, version, mode="cached")
        held, refused_d, controls_d = declared.usable(name, version, mode="cached")
        payload["readers"][name] = {
            "version": version,
            "limits": [lim["id"] for lim in limits],
            "limits_refused": refused,
            "behaviours": [e["id"] for e in held],
            "behaviours_refused": refused_d,
            "controls": [c.get("detail") for c in controls + controls_d],
        }
    text = json.dumps(payload, ensure_ascii=False, indent=1, sort_keys=True)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
        print(f"written: {a.out}")
    else:
        print(text)
    return 0


def main(argv=None) -> int:
    from . import __version__
    ap = argparse.ArgumentParser(prog="arabic-pdf-check", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version=f"arabic-pdf-check {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="blind: named signals and a risk level, no source text")
    c.add_argument("pdf")
    c.add_argument("-o", "--out", default=None, help="write the JSON report here")
    c.add_argument("--md", default=None, help="write the Arabic Markdown report here (else printed)")
    v = sub.add_parser("verify", help="reference: a certificate/3 against a UTF-8 truth text, every error by kind and place")
    v.add_argument("pdf")
    v.add_argument("--truth", required=True, help="the UTF-8 text the file must reproduce")
    v.add_argument("--furniture-truth", default=None,
                   help="UTF-8 text: the reference of the running header/footer only (TXT-7). Without it the "
                        "header/footer text is reported NOT CHECKED — never `pass`")
    v.add_argument("-o", "--out", default=None, help="write the certificate JSON here")
    v.add_argument("--md", default=None, help="write the Arabic Markdown certificate here (else printed)")
    w = sub.add_parser("words", help="glued and split words against a UTF-8 truth text (form feeds = page breaks)")
    w.add_argument("pdf")
    w.add_argument("--truth", required=True, help="the UTF-8 text the file was made from")
    w.add_argument("-o", "--out", default=None, help="write the JSON report here")
    from conformance.cli import add_validate_parser, validate_command
    add_validate_parser(sub)
    m = sub.add_parser("manifest", help="the thresholds, the readers and the controls they rest on")
    m.add_argument("-o", "--out", default=None)
    ctl = sub.add_parser("controls", help="run and store the reader controls (check never runs them)")
    ctl.add_argument("--refresh", action="store_true", help="run every control now and store the result")
    ip = sub.add_parser("install-pdfjs", help="install the pinned pdf.js reader into the cache (runs npm ci)")
    ip.set_defaults(cmd="install-pdfjs")
    a = ap.parse_args(argv)
    if a.cmd == "check":
        return check_command(a)
    if a.cmd == "words":
        return words_command(a)
    if a.cmd == "verify":
        return verify_command(a)
    if a.cmd == "validate":
        return validate_command(a)
    if a.cmd == "controls":
        return controls_command(a)
    if a.cmd == "install-pdfjs":
        return install_pdfjs_command(a)
    return manifest_command(a)


if __name__ == "__main__":
    sys.exit(main())
