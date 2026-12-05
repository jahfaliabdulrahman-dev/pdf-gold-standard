#!/usr/bin/env python3
"""F2C Phase-A probe: build the two invoices, apply the levers, gate, measure, report.

This is an experiment, not a product path. It writes only under --work and under
experiments/f2c/ (results.json + report.html). It never edits a production file.

    CHROME_PATH=... .venv/bin/python experiments/f2c/f2c_probe.py --work <dir>

The two documents are the SAME corpus invoice with one value changed:
  L1 standard-clear                     seller name = شركة اختبار | Test Company       (2R/2L)
  L2 standard-clear + إضافية             seller name = شركة اختبار إضافية | Test Company (3R/2L)
"""
from __future__ import annotations

import argparse
import contextlib
import datetime
import json
import os
import re
import sys
import unicodedata
from pathlib import Path

PROJ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(PROJ), str(PROJ / "scripts"), str(Path(__file__).resolve().parent)]

import pikepdf  # noqa: E402

import f2c_common as C  # noqa: E402
import f2c_lever1 as L1  # noqa: E402
import f2c_lever2 as L2  # noqa: E402
import f2c_measure as M  # noqa: E402
import f2c_report  # noqa: E402

CORPUS = PROJ / "conformance" / "corpus" / "invoices" / "standard-clear.xml"
L1_TEXT = "شركة اختبار | Test Company"
L2_TEXT = "شركة اختبار إضافية | Test Company"


def build_docs(work: Path) -> dict:
    if not os.environ.get("CHROME_PATH"):
        raise SystemExit("CHROME_PATH is unset: the build refuses to pick another engine by name")
    from pdf_gold.invoice.render import build

    base = CORPUS.read_bytes()
    patched, n = re.subn(r"<cbc:RegistrationName>[^<]*</cbc:RegistrationName>",
                         f"<cbc:RegistrationName>{L2_TEXT}</cbc:RegistrationName>", base.decode(), count=1)
    if n != 1:
        raise SystemExit("the corpus carries no seller RegistrationName")
    (work / "L1.xml").write_bytes(base)
    (work / "L2.xml").write_text(patched, encoding="utf-8")
    facts = {}
    for name, xml in (("L1", base), ("L2", patched.encode())):
        pdf = work / name / "base.pdf"
        pdf.parent.mkdir(parents=True, exist_ok=True)
        with contextlib.redirect_stdout(sys.stderr):
            facts[name] = build(xml, str(pdf))
        text = C.pdfium_text(str(pdf))
        windows = M.seller_windows(text)
        expected = L1_TEXT if name == "L1" else L2_TEXT
        norm = " ".join("".join(ch for ch in w if unicodedata.category(ch) != "Cf") for w in windows)
        if not windows:
            raise SystemExit(f"{name}: the seller-name line was not found in the build")
        facts[name]["expected"] = expected
        facts[name]["base_windows"] = windows
        facts[name]["base_normalized"] = norm
        print(f"{name}: {pdf}  {windows[0][:80]!r}")
    return facts


def apply_levers(work: Path, facts: dict) -> dict:
    out = {}
    for name in ("L1", "L2"):
        base = str(work / name / "base.pdf")
        text = facts[name]["expected"]
        rows = {}
        dst = work / name / "lever1.pdf"
        rows["lever1"] = {"pdf": str(dst), "blocks": L1.run(base, str(dst))}
        for variant in ("plain", "plain-lrm", "uniform", "no-rev"):
            dst = work / name / f"lever2-{variant}.pdf"
            rows[f"lever2-{variant}"] = {"pdf": str(dst), "blocks": L2.run(base, str(dst), text, variant)}
        out[name] = rows
    return out


def _verdict(windows: list[str], expected: str) -> str:
    def norm(text: str) -> str:
        kept = "".join(ch for ch in text if unicodedata.category(ch) != "Cf")
        return " ".join(kept.split())
    return "exact" if any(norm(w) == norm(expected) for w in windows) else "not-exact"


def measure_all(work: Path, facts: dict, levers: dict, skip_verapdf: bool) -> dict:
    results = {"meta": {}, "docs": {}}
    results["meta"] = {
        "generated": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "branch": "feat/f2c-chrome-mixed-order",
        "base": "main = 8cac795",
        "pdfium": C.pdfium_version(),
        "chrome": facts["L1"].get("engine"),
        "readers": M.reader_versions(),
    }
    for name in ("L1", "L2"):
        base = str(work / name / "base.pdf")
        expected = facts[name]["expected"]
        doc = {
            "expected": expected,
            "base": {"pdf": f"work/{name}/base.pdf", "measure": M.measure(base)},
            "levers": {},
        }
        if not skip_verapdf:
            doc["base"]["verapdf"] = M.verapdf_counts(base)
        for lever, row in levers[name].items():
            pdf = row["pdf"]
            meas = M.measure(pdf)
            same = meas["pixel_sha256"] == doc["base"]["measure"]["pixel_sha256"]
            entry = {
                "pdf": f"work/{name}/{Path(pdf).name}",
                "blocks": row["blocks"],
                "pixel_same": same,
                "measure": meas,
                "windows_exact": {reader: _verdict(v.get("windows", []), expected)
                                  for reader, v in meas["readers"].items()},
            }
            if not skip_verapdf and lever in ("lever1", "lever2-plain", "lever2-uniform"):
                entry["verapdf"] = M.verapdf_counts(pdf)
            doc["levers"][lever] = entry
        results["docs"][name] = doc
    return results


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
    levers = apply_levers(work, facts)
    results = measure_all(work, facts, levers, args.skip_verapdf)
    out = Path(__file__).resolve().parent / "results.json"
    out.write_text(json.dumps(results, ensure_ascii=False, indent=1))
    print("wrote", out)
    report = Path(__file__).resolve().parent / "report.html"
    f2c_report.build(out, work, report)
    print("wrote", report)
    # summary
    for name in ("L1", "L2"):
        print(f"== {name}: {results['docs'][name]['expected']}")
        for lever, e in results["docs"][name]["levers"].items():
            exact = {r: v for r, v in e["windows_exact"].items() if v == "exact"}
            print(f"  {lever:18} pixel={'SAME' if e['pixel_same'] else 'MOVED'} "
                  f"exact={sorted(exact)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
