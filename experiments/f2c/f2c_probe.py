#!/usr/bin/env python3
"""F2C Phase-A probe: build the two invoices, apply the levers, gate, measure, report.

This is an experiment, not a product path. It writes only under --work and under
experiments/f2c/ (results.json + report.html). It never edits a production file.

    CHROME_PATH=... .venv/bin/python experiments/f2c/f2c_probe.py --work <dir>

The two documents are the SAME corpus invoice with one value changed:
  L1 standard-clear                     seller name = شركة اختبار | Test Company       (2R/2L)
  L2 standard-clear + إضافية             seller name = شركة اختبار إضافية | Test Company (3R/2L)

The pixel gate is enforced before any reader is called: a MOVED lever gets no reader/mcid
measurement and no verdict. The adoption bar is fixed in `meta["criteria"]`: full success
means the seller line is `exact` for EVERY reader and for BOTH occurrences.
"""
from __future__ import annotations

import argparse
import contextlib
import datetime
import json
import os
import re
import sys
from pathlib import Path

PROJ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(PROJ), str(PROJ / "scripts"), str(Path(__file__).resolve().parent)]

import f2c_common as C  # noqa: E402
import f2c_lever1 as L1  # noqa: E402
import f2c_lever2 as L2  # noqa: E402
import f2c_measure as M  # noqa: E402
import f2c_report  # noqa: E402

CORPUS = PROJ / "conformance" / "corpus" / "invoices" / "standard-clear.xml"
L1_TEXT = "شركة اختبار | Test Company"
L2_TEXT = "شركة اختبار إضافية | Test Company"
SELLER_RE = re.compile(r"<cbc:RegistrationName>([^<]*)</cbc:RegistrationName>")

CRITERIA = ("full success = pixel SAME on 150 dpi AND every one of the six readers returns "
            "the seller line exact for BOTH occurrences (header and card) AND veraPDF ua1/3b "
            "report 0 failing rules before and after; mcid_text is printed, not gated.")


def seller_names(xml: str) -> list[str]:
    return [m.group(1) for m in SELLER_RE.finditer(xml)]


def build_docs(work: Path) -> dict:
    if not os.environ.get("CHROME_PATH"):
        raise SystemExit("CHROME_PATH is unset: the build refuses to pick another engine by name")
    from pdf_gold.invoice.render import build

    base = CORPUS.read_text(encoding="utf-8")
    names = seller_names(base)
    if not names or names[0] != L1_TEXT:
        raise SystemExit(f"the corpus seller is not the L1 text: {names[:2]!r}")
    patched, n = SELLER_RE.subn(lambda m: f"<cbc:RegistrationName>{L2_TEXT}</cbc:RegistrationName>",
                                base, count=1)
    if n != 1:
        raise SystemExit("the corpus carries no seller RegistrationName")
    names2 = seller_names(patched)
    if names2[0] != L2_TEXT:
        raise SystemExit(f"the L2 patch did not hit the seller: {names2[:2]!r}")
    if names2[1:] != names[1:]:
        raise SystemExit("the L2 patch changed a RegistrationName other than the seller")
    if "إضافية" not in names2[0] or "إضافية" in names[0]:
        raise SystemExit("the 3R/2L marker is not exactly where the L2 document needs it")
    (work / "L1.xml").write_text(base, encoding="utf-8")
    (work / "L2.xml").write_text(patched, encoding="utf-8")
    facts = {}
    for name, xml in (("L1", base), ("L2", patched)):
        pdf = work / name / "base.pdf"
        pdf.parent.mkdir(parents=True, exist_ok=True)
        with contextlib.redirect_stdout(sys.stderr):
            facts[name] = build(xml.encode("utf-8"), str(pdf))
        text = C.pdfium_text(str(pdf))
        windows = M.seller_windows(text)
        if len(windows) != 2:
            raise SystemExit(f"{name}: expected two seller windows, found {len(windows)}")
        joined = "\n".join(windows)
        if ("إضافية" in joined) != (name == "L2"):
            raise SystemExit(f"{name}: the 3R/2L marker is not where the document says it is")
        facts[name]["expected"] = L2_TEXT if name == "L2" else L1_TEXT
        facts[name]["seller_xml"] = names2[0] if name == "L2" else names[0]
        facts[name]["base_windows"] = windows
        print(f"{name}: {pdf}  {windows[0][:80]!r}")
    return facts


def apply_levers(work: Path, facts: dict) -> dict:
    """Candidates first, then the post-stop diagnostics.

    Lever 2's literal design (`plain`) is the candidate. `plain-lrm` reproduced the same
    double-emission defect; after that second same-defect failure Lever 2 as a candidate was
    stopped. `uniform` and `no-rev` are post-stop diagnostics: they test whether ANY one-emission
    structure exists, and both are disqualified by the representation rule (they tag the Latin
    run as reversed, or leave the visual Arabic untagged).
    """
    out = {}
    for name in ("L1", "L2"):
        base = str(work / name / "base.pdf")
        text = facts[name]["expected"]
        rows = {}
        dst = work / name / "lever1.pdf"
        rows["lever1"] = {"pdf": str(dst), "blocks": L1.run(base, str(dst))}
        dst = work / name / "lever2-plain.pdf"
        rows["lever2-plain"] = {"pdf": str(dst), "blocks": L2.run(base, str(dst), text, "plain")}
        out[name] = {"levers": rows, "diagnostics": {}}
        dst = work / name / "lever1-left.pdf"
        out[name]["diagnostics"]["lever1-left"] = {
            "pdf": str(dst), "blocks": L1.run(base, str(dst), side="left")}
        for variant in ("plain-lrm", "uniform", "no-rev"):
            dst = work / name / f"lever2-{variant}.pdf"
            out[name]["diagnostics"][f"lever2-{variant}"] = {
                "pdf": str(dst), "blocks": L2.run(base, str(dst), text, variant)}
    return out


def _entry(work: Path, name: str, lever: str, row: dict, base_sha: list[str],
           expected: str, skip_verapdf: bool) -> dict:
    """One lever row: the pixel gate is checked BEFORE any reader is called."""
    pdf = row["pdf"]
    after_sha = C.render_sha(pdf)
    entry = {
        "pdf": f"work/{name}/{Path(pdf).name}",
        "blocks": row["blocks"],
        "pixel_sha256": after_sha,
    }
    if after_sha != base_sha:
        entry["pixel_same"] = False
        entry["stopped"] = "pixel changed: the lever is refused before readout"
        return entry
    entry["pixel_same"] = True
    meas = M.measure(pdf)
    entry["measure"] = meas
    entry["verdicts"] = {reader: C.verdict(v.get("windows", []), expected)
                         for reader, v in meas["readers"].items()}
    if not skip_verapdf:
        entry["verapdf"] = M.verapdf_counts(pdf)
    return entry


def measure_all(work: Path, facts: dict, levers: dict, skip_verapdf: bool) -> dict:
    results = {"meta": {}, "docs": {}}
    results["meta"] = {
        "generated": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "branch": "feat/f2c-chrome-mixed-order",
        "base": "main = 8cac795",
        "pdfium": C.pdfium_version(),
        "chrome": facts["L1"].get("engine"),
        "readers": M.reader_versions(),
        "verapdf": M.verapdf_version(),
        "criteria": CRITERIA,
        "lever2_stop": ("lever2-plain: double emission; lever2-plain-lrm reproduced the same "
                        "defect -> Lever 2 as a candidate stopped. lever2-uniform and "
                        "lever2-no-rev are post-stop diagnostics, not candidates."),
    }
    for name in ("L1", "L2"):
        base = str(work / name / "base.pdf")
        expected = facts[name]["expected"]
        doc = {
            "seller_xml": facts[name]["seller_xml"],
            "expected": expected,
            "base": {"pdf": f"work/{name}/base.pdf", "measure": M.measure(base)},
            "levers": {},
            "diagnostics": {},
        }
        if not skip_verapdf:
            doc["base"]["verapdf"] = M.verapdf_counts(base)
        base_sha = doc["base"]["measure"]["pixel_sha256"]
        for bucket in ("levers", "diagnostics"):
            for lever, row in levers[name][bucket].items():
                doc[bucket][lever] = _entry(work, name, lever, row, base_sha, expected, skip_verapdf)
        results["docs"][name] = doc
    return results


def _validate_facts(facts: dict) -> None:
    for name, expected in (("L1", L1_TEXT), ("L2", L2_TEXT)):
        if facts.get(name, {}).get("expected") != expected:
            raise SystemExit(f"{name}: facts.json does not carry the expected seller text")
        if facts[name].get("seller_xml") != expected:
            raise SystemExit(f"{name}: the XML seller does not match the expected text")
        windows = facts[name].get("base_windows") or []
        if len(windows) != 2 or ("إضافية" in "\n".join(windows)) != (name == "L2"):
            raise SystemExit(f"{name}: the built base does not carry the 3R/2L marker correctly")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="~/.hermes/cache/scratch/f2c/f2c-work")
    ap.add_argument("--skip-verapdf", action="store_true")
    ap.add_argument("--no-build", action="store_true")
    args = ap.parse_args(argv)
    work = Path(os.path.expanduser(args.work))
    work.mkdir(parents=True, exist_ok=True)
    facts_path = work / "facts.json"
    if args.no_build and facts_path.exists():
        facts = json.loads(facts_path.read_text())
    else:
        facts = build_docs(work)
        facts_path.write_text(json.dumps(facts, ensure_ascii=False, indent=1))
    _validate_facts(facts)
    levers = apply_levers(work, facts)
    results = measure_all(work, facts, levers, args.skip_verapdf)
    out = Path(__file__).resolve().parent / "results.json"
    out.write_text(json.dumps(results, ensure_ascii=False, indent=1))
    print("wrote", out)
    report = Path(__file__).resolve().parent / "report.html"
    f2c_report.build(out, work, report)
    print("wrote", report)
    for name in ("L1", "L2"):
        print(f"== {name}: {results['docs'][name]['expected']}")
        for bucket in ("levers", "diagnostics"):
            for lever, e in results["docs"][name][bucket].items():
                if not e["pixel_same"]:
                    print(f"  {lever:18} STOPPED pixel= MOVED")
                    continue
                exact = sorted(r for r, v in e["verdicts"].items() if v == "exact")
                print(f"  {lever:18} pixel=SAME exact={exact}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
