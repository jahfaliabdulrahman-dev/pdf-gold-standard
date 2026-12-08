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
import subprocess
import sys
from dataclasses import asdict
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
BASE_L1 = "Test Company | اختبار شركة"
BASE_L2 = "شركة اختبار إضافية | Company Test"
SELLER_RE = re.compile(r"<cbc:RegistrationName>([^<]*)</cbc:RegistrationName>")

CRITERIA = ("full success = ONE lever passes BOTH L1 and L2; on each document pixel SAME on "
            "150 dpi AND every one of the six readers returns the seller line exact for BOTH "
            "occurrences (header and card), each occurrence ONE line at the base reader's lines "
            "(a split line is fragmented, a duplicate header is wrong-occurrence) AND all six "
            "base readers are ok with two source lines AND no reader that was exact before "
            "becomes not-exact after AND veraPDF ua1/3b report 0 failing rules on the base and "
            "the candidate; mcid_text is printed, not gated.")


def seller_names(xml: str) -> list[str]:
    return [m.group(1) for m in SELLER_RE.finditer(xml)]


def seller_runs(text: str) -> tuple[int, int]:
    """(Arabic-word runs, Latin-word runs); the pipe is neutral."""
    arabic = sum(1 for word in text.split() if any("\u0600" <= ch <= "\u06FF" for ch in word))
    latin = sum(1 for word in text.split() if any("A" <= ch <= "Z" or "a" <= ch <= "z" for ch in word))
    return arabic, latin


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
            facts[name] = asdict(build(xml.encode("utf-8"), str(pdf)))
        text = C.pdfium_text(str(pdf))
        spans = M.seller_window_spans(text)
        windows = [w for _a, _b, w in spans]
        if len(windows) != 2:
            raise SystemExit(f"{name}: expected two seller windows, found {len(windows)}")
        joined = "\n".join(windows)
        if ("إضافية" in joined) != (name == "L2"):
            raise SystemExit(f"{name}: the 3R/2L marker is not where the document says it is")
        # The base MUST still be in the defect state; otherwise the probe has nothing to fix.
        if C.verdict(windows, L2_TEXT if name == "L2" else L1_TEXT,
                     window_lines=[a for a, _b, _w in spans]) == "exact":
            raise SystemExit(f"{name}: the base already reads exactly; there is no defect to measure")
        expected_base = BASE_L1 if name == "L1" else BASE_L2
        if windows != [expected_base, expected_base]:
            raise SystemExit(f"{name}: base windows are not the measured defect literals: {windows!r}")
        facts[name]["base_expected"] = expected_base
        seller_xml = names2[0] if name == "L2" else names[0]
        expected_constant = L2_TEXT if name == "L2" else L1_TEXT
        if seller_xml != expected_constant:
            raise SystemExit(f"{name}: the XML seller {seller_xml!r} is not the assignment text")
        facts[name]["expected"] = seller_xml          # the XML is the source of the expectation
        facts[name]["expected_constant"] = expected_constant
        facts[name]["seller_xml"] = seller_xml
        runs = seller_runs(seller_xml)
        if runs != ((3, 2) if name == "L2" else (2, 2)):
            raise SystemExit(f"{name}: seller runs {runs} are not the assignment's R/L mix")
        facts[name]["runs"] = runs
        facts[name]["base_windows"] = windows
        facts[name]["base_lines"] = [a for a, _b, _w in spans]
        facts[name]["base_sha256"] = C.render_sha(str(pdf))
        print(f"{name}: {pdf}  {windows[0][:80]!r}")
    return facts


def apply_candidates(work: Path, facts: dict) -> dict:
    """Build the candidate and its second same-defect attempt; no post-stop variants here."""
    out = {}
    for name in ("L1", "L2"):
        base = str(work / name / "base.pdf")
        text = facts[name]["expected"]
        rows = {}
        dst = work / name / "lever1.pdf"
        rows["lever1"] = {"pdf": str(dst), "blocks": L1.run(base, str(dst))}
        dst = work / name / "lever1-left.pdf"
        diag = {"lever1-left": {"pdf": str(dst), "blocks": L1.run(base, str(dst), side="left")}}
        dst = work / name / "lever2-plain.pdf"
        rows["lever2-plain"] = {"pdf": str(dst), "blocks": L2.run(base, str(dst), text, "plain")}
        dst = work / name / "lever2-plain-lrm.pdf"
        diag["lever2-plain-lrm"] = {"pdf": str(dst), "blocks": L2.run(base, str(dst), text, "plain-lrm")}
        out[name] = {"levers": rows, "diagnostics": diag}
    return out


def _entry(name: str, row: dict, base_sha: list[str],
           expected: str, skip_verapdf: bool, base_readers: dict) -> dict:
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
    entry["verdicts"] = {
        reader: (C.verdict(v.get("windows", []), expected,
                           window_lines=v.get("lines"),
                           expected_lines=(base_readers.get(reader) or {}).get("lines"))
                 if v.get("status") == "ok" else v.get("status", "error"))
        for reader, v in meas["readers"].items()}
    entry["verdict_tags"] = {reader: ("مجهول" if verdict in ("n/a", "error") else "مُثبت")
                             for reader, verdict in entry["verdicts"].items()}
    if not skip_verapdf:
        entry["verapdf"] = M.verapdf_counts(pdf)
    return entry


def _dirty(status_text: str) -> bool:
    generated = {"experiments/f2c/results.json", "experiments/f2c/report.html"}
    return any(line.strip() and line[3:].strip() not in generated
               for line in status_text.splitlines())


def _consult_when() -> str:
    path = PROJ / "experiments" / "f2c" / "CONSULT-STOP.md"
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    match = re.search(r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z)", text)
    return match.group(1) if match else "unknown"


def _git(*args: str) -> str:
    proc = subprocess.run(["git", "-C", str(PROJ), *args], capture_output=True, text=True)
    return proc.stdout.strip() if proc.returncode == 0 else "unknown"


def measure_all(work: Path, facts: dict, levers: dict, skip_verapdf: bool) -> dict:
    results = {"meta": {}, "docs": {}}
    base_sha = _git("rev-parse", "main")
    results["meta"] = {
        "generated": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "branch": _git("rev-parse", "--abbrev-ref", "HEAD"),
        "commit": _git("rev-parse", "HEAD"),
        "dirty": _dirty(_git("status", "--porcelain", "--untracked-files=no")),
        "base": f"main = {base_sha[:7]}",
        "pdfium": C.pdfium_version(),
        "chrome": facts["L1"].get("engine"),
        "readers": M.reader_versions(),
        "verapdf": M.verapdf_version(),
        "criteria": CRITERIA,
        "lever2_stop": ("lever2-plain: double emission; lever2-plain-lrm reproduced the same "
                        "defect -> Lever 2 stopped after two same-defect failures. No post-stop "
                        "variant is part of this gated run."),
        "deviation": {
            "anchor_side": "right",
            "assignment_side": "left",
            "measurement": "lever1-left fails on all six readers; see diagnostics",
            "status": "declared, awaiting owner acceptance",
        },
        "lever2_consult": {
            "when": _consult_when(),
            "who": "Qwen3.8-max (two independent consults; decision recorded by the owner)",
            "decision": ("stop Lever 2 after the second same-defect failure; no uniform/no-rev "
                         "in the gated run"),
            "evidence": "experiments/f2c/CONSULT-STOP.md",
        },
    }
    when = results["meta"]["lever2_consult"]["when"]
    if when != "unknown" and when > results["meta"]["generated"]:
        raise SystemExit(f"consult timestamp {when} is after the run {results['meta']['generated']}")
    for name in ("L1", "L2"):
        base = str(work / name / "base.pdf")
        expected = facts[name]["expected"]
        doc = {
            "seller_xml": facts[name]["seller_xml"],
            "runs": facts[name].get("runs"),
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
                doc[bucket][lever] = _entry(name, row, base_sha, expected, skip_verapdf,
                                             doc["base"]["measure"]["readers"])
        results["docs"][name] = doc
    # Derived process facts: a full success means ONE lever passes BOTH documents,
    # with all six readers bound to the base lines, pixel SAME, base/candidate veraPDF 0.
    success_by_lever = {}
    for lever in ("lever1", "lever2-plain"):
        ok = True
        for name in ("L1", "L2"):
            doc = results["docs"][name]
            base_readers = doc["base"]["measure"]["readers"]
            if any((base_readers.get(r) or {}).get("status") != "ok"
                   or len((base_readers.get(r) or {}).get("lines") or []) != 2
                   for r in ("pdfium", "pdfkit", "mupdf", "poppler", "pdfminer", "pdfjs")):
                ok = False
                continue
            base_vp = all((doc["base"].get("verapdf") or {}).get(f, {}).get("count") == 0
                          for f in ("ua1", "3b")) if not skip_verapdf else False
            entry = doc["levers"].get(lever) or {}
            after = {reader for reader, v in (entry.get("verdicts") or {}).items() if v == "exact"}
            before = {reader for reader, v in base_readers.items()
                      if v.get("status") == "ok"
                      and C.verdict(v.get("windows", []), doc["expected"],
                                    window_lines=v.get("lines"),
                                    expected_lines=v.get("lines")) == "exact"}
            entry_vp = (all((entry.get("verapdf") or {}).get(f, {}).get("count") == 0
                            for f in ("ua1", "3b")) if not skip_verapdf else False)
            if not (entry.get("pixel_same") and entry.get("verdicts")
                    and len(after) == len(entry["verdicts"]) and not (before - after)
                    and entry_vp and base_vp):
                ok = False
        success_by_lever[lever] = ok
    results["meta"]["lever_success"] = success_by_lever
    results["meta"]["full_success"] = any(success_by_lever.values())
    results["meta"]["verapdf_ok"] = (all(
        (entry.get("verapdf") or {}).get(f, {}).get("count") == 0
        for name in ("L1", "L2")
        for entry in [results["docs"][name]["base"]] + list(results["docs"][name]["levers"].values())
        for f in ("ua1", "3b")) if not skip_verapdf else None)
    regressed = {}
    for name in ("L1", "L2"):
        doc = results["docs"][name]
        before = {reader for reader, v in doc["base"]["measure"]["readers"].items()
                  if v.get("status") == "ok"
                  and C.verdict(v.get("windows", []), doc["expected"],
                                window_lines=v.get("lines"),
                                expected_lines=v.get("lines")) == "exact"}
        regressed[name] = {}
        for bucket in ("levers", "diagnostics"):
            for lever, entry in doc[bucket].items():
                if not entry.get("pixel_same") or not entry.get("verdicts"):
                    regressed[name][lever] = "not measured"
                    continue
                after = {reader for reader, v in entry["verdicts"].items() if v == "exact"}
                regressed[name][lever] = sorted(before - after)
    results["meta"]["regressed"] = regressed
    left_entries = [results["docs"][n]["diagnostics"]["lever1-left"] for n in ("L1", "L2")]
    left_fail = all(entry.get("pixel_same") and entry.get("verdicts")
                    and all(v != "exact" for v in entry["verdicts"].values())
                    for entry in left_entries)
    results["meta"]["deviation"]["measurement"] = (
        "lever1-left is not exact for any reader in L1 or L2" if left_fail
        else "lever1-left is exact for at least one reader; inspect the diagnostics")
    return results


def _validate_facts(facts: dict, work: Path) -> None:
    """facts.json must describe the base PDF on disk, not a stale earlier build."""
    for name, expected in (("L1", L1_TEXT), ("L2", L2_TEXT)):
        if facts.get(name, {}).get("expected") != expected:
            raise SystemExit(f"{name}: facts.json does not carry the expected seller text")
        if facts[name].get("seller_xml") != expected or facts[name].get("expected") != expected:
            raise SystemExit(f"{name}: the XML seller does not match the expected text")
        pdf = work / name / "base.pdf"
        if not pdf.exists():
            raise SystemExit(f"{name}: base.pdf is missing under {work}")
        if facts[name].get("base_sha256") != C.render_sha(str(pdf)):
            raise SystemExit(f"{name}: facts.json is stale relative to base.pdf")
        spans = M.seller_window_spans(C.pdfium_text(str(pdf)))
        windows = [w for _a, _b, w in spans]
        lines = [a for a, _b, _w in spans]
        if windows != facts[name].get("base_windows") or lines != facts[name].get("base_lines"):
            raise SystemExit(f"{name}: facts.json windows do not match base.pdf")
        if len(windows) != 2 or ("إضافية" in "\n".join(windows)) != (name == "L2"):
            raise SystemExit(f"{name}: the built base does not carry the 3R/2L marker correctly")
        if tuple(facts[name].get("runs") or []) != ((3, 2) if name == "L2" else (2, 2)):
            raise SystemExit(f"{name}: facts.json does not carry the 2R/2L or 3R/2L run mix")
        if C.verdict(windows, expected, window_lines=lines) == "exact":
            raise SystemExit(f"{name}: the base already reads exactly; there is no defect to measure")
        expected_base = BASE_L1 if name == "L1" else BASE_L2
        if windows != [expected_base, expected_base]:
            raise SystemExit(f"{name}: base windows are not the measured defect literals: {windows!r}")
        facts[name]["base_expected"] = expected_base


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
    _validate_facts(facts, work)
    candidates = apply_candidates(work, facts)
    consult = PROJ / "experiments" / "f2c" / "CONSULT-STOP.md"
    if not consult.exists():
        raise SystemExit(f"stop consult missing: {consult}")
    results = measure_all(work, facts, candidates, args.skip_verapdf)
    out = Path(__file__).resolve().parent / "results.json"
    report = Path(__file__).resolve().parent / "report.html"
    out_tmp = out.with_name(out.name + ".tmp")
    report_tmp = report.with_name(report.name + ".tmp")
    out_tmp.write_text(json.dumps(results, ensure_ascii=False, indent=1))
    f2c_report.build(out_tmp, work, report_tmp)
    os.replace(out_tmp, out)
    os.replace(report_tmp, report)
    print("wrote", out)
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
