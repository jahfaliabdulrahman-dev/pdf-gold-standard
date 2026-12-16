#!/usr/bin/env python3
"""Prove the installed wheel is self-contained and runs from an empty directory.

Run with the clean environment's own Python, from the empty directory (the repository must not be on sys.path):
the script imports only what `pip install <wheel>` put in that environment and drives the installed command.
It checks the wheel's runtime payload, the build-stamped code identity (never an enclosing user repository),
the explicit pdf.js install into the cache, controls (Chrome's absence is named, not a missing module), the
Arabic guide check and a reference certificate.

Usage:
  <venv>/bin/python verify_standalone_wheel.py --empty-dir DIR --pdf guide.pdf \
      --truth-pdf file.pdf --truth file.txt --expected-commit SHA [--foreign-commit SHA] \
      --require-readers pdfium,poppler,pdfminer,pdfjs [--forbid-readers pdfkit]
"""
import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

FAILS: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + name + (f" — {detail}" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


def run(command: list[str], cwd: Path, env: dict[str, str], timeout: int = 900) -> subprocess.CompletedProcess:
    shown = " ".join(str(c) for c in command)
    print(f"+ {shown}", flush=True)
    return subprocess.run([str(c) for c in command], cwd=str(cwd), env=env,
                          capture_output=True, text=True, timeout=timeout)


def clean_env(cache: str) -> dict[str, str]:
    """The environment a customer gets: no repository on PYTHONPATH, no Chrome, one cache root."""
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    env.pop("CHROME_PATH", None)
    env["ARABIC_PDF_CHECK_CACHE"] = cache
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--empty-dir", required=True)
    ap.add_argument("--pdf", required=True, help="the built Arabic guide")
    ap.add_argument("--truth-pdf", required=True)
    ap.add_argument("--truth", required=True)
    ap.add_argument("--expected-commit", required=True, help="git HEAD the wheel was built from")
    ap.add_argument("--foreign-commit", default="", help="HEAD of the enclosing foreign repository, if any")
    ap.add_argument("--require-readers", default="")
    ap.add_argument("--forbid-readers", default="")
    ap.add_argument("--cache", default=None)
    a = ap.parse_args()

    empty = Path(a.empty_dir).resolve()
    cache = a.cache or os.path.join(os.environ.get("RUNNER_TEMP", str(empty)), "apc-standalone-cache")
    env = clean_env(cache)
    os.environ.update({"ARABIC_PDF_CHECK_CACHE": cache})

    import arabic_pdf_check                                            # noqa: F401
    import conformance
    from conformance.certificate import pipeline_commit

    pkg = Path(conformance.__file__).resolve().parent
    prefix = Path(sys.prefix).resolve()
    check("imports-from-the-clean-venv", str(pkg).startswith(str(prefix)), f"{pkg} not under {prefix}")
    check("repository-is-not-on-sys-path",
          "PYTHONPATH" not in os.environ and str(Path.cwd().resolve()) == str(empty),
          f"cwd={Path.cwd()} PYTHONPATH={os.environ.get('PYTHONPATH')}")

    payload = [
        "verapdf_json.py", "pdfops.py", "chrome_pin.py", "_version.py",
        "readers/pdfkit_text.swift", "readers/pdfjs_text.mjs",
        "readers/package.json", "readers/package-lock.json",
        "readers/controls/__init__.py", "readers/controls/mupdf_digits.py",
        "readers/controls/pdfium_row_order.py", "readers/controls/poppler_bidi.py",
        "readers/controls/poppler-bidi-fixture.pdf", "readers/controls/poppler-bidi-numbers-fixture.pdf",
        "adapters/features.toml", "data/LICENSE-ar_words.txt", "schema/certificate.v2.json",
        "ratchet.json", "corpus/MANIFEST.json",
    ]
    missing = [rel for rel in payload if not (pkg / rel).is_file()]
    check("wheel-ships-every-runtime-file", not missing, f"missing: {missing}")
    strays = [str(p) for p in (Path(arabic_pdf_check.__file__).resolve().parent / "tests",
                               pkg / "tests", pkg / "corpus" / "invoices") if p.exists()]
    check("wheel-excludes-repo-tests-and-invoices", not strays, f"shipped: {strays}")

    from conformance import _version
    raw = getattr(_version, "commit_id", None) or getattr(_version, "__commit_id__", None) or ""
    stamp = raw[1:] if raw.startswith("g") else raw
    check("wheel-stamps-the-build-commit", stamp == a.expected_commit, f"stamp={stamp!r} expected={a.expected_commit!r}")
    commit, dirty = pipeline_commit()
    check("runtime-identity-reads-the-stamp",
          commit == a.expected_commit and dirty is False, f"got {(commit, dirty)}")
    if a.foreign_commit:
        check("identity-is-not-the-enclosing-repository",
              commit != a.foreign_commit, f"got our-code commit {commit} == foreign {a.foreign_commit}")

    r = run([sys.executable, "-m", "arabic_pdf_check", "install-pdfjs"], empty, env)
    check("install-pdfjs-exit", r.returncode == 0, (r.stderr or r.stdout)[-400:])
    check("install-pdfjs-message", "pdf.js installed" in r.stdout, (r.stdout + r.stderr)[-300:])
    from conformance.readers import pdfjs
    target = Path(pdfjs.install_dir()).resolve()
    check("pdfjs-installed-in-the-cache-not-site-packages",
          target.is_dir() and str(target).startswith(str(Path(cache).resolve()))
          and not (pkg / "readers" / "node_modules").exists(),
          f"target={target} pkg_node_modules={(pkg / 'readers' / 'node_modules').exists()}")
    check("pdfjs-package-present", (target / "node_modules" / "pdfjs-dist" / "package.json").is_file())
    agpl = re.compile(r"agpl|affero", re.I)
    gpl = re.compile(r"(?<![la])(?:\bgpl\b|gpl-?v?[23])|(?<![Ll]esser )(?<![Aa]ffero )general public license",
                     re.I)
    bad, unlicensed, seen = [], [], 0
    for root, dirs, files in os.walk(target / "node_modules"):
        dirs[:] = [d for d in dirs if d != ".bin"]
        if "package.json" not in files:
            continue
        meta = json.loads((Path(root) / "package.json").read_text(encoding="utf-8"))
        name = str(meta.get("name") or Path(root).name)
        lic = str(meta.get("license") or meta.get("licenses") or "")
        seen += 1
        if not lic.strip():
            unlicensed.append(name)
        elif agpl.search(lic) or gpl.search(lic):
            bad.append(f"{name}: {lic}")
    check("pdfjs-node-closure-has-no-copyleft",
          seen > 0 and not bad and not unlicensed,
          f"read {seen}; copyleft={bad[:4]} no-licence={unlicensed[:4]}")

    r = run([sys.executable, "-m", "arabic_pdf_check", "controls", "--refresh"], empty, env, timeout=600)
    controls_out = r.stdout + r.stderr
    check("controls-refresh-exit", r.returncode == 0, controls_out[-400:])
    counts = re.search(r"controls: (\d+) stored, (\d+) refused", controls_out)
    check("controls-refresh-counts", bool(counts) and (int(counts.group(1)), int(counts.group(2))) == (1, 1),
          controls_out[-500:])
    lines = controls_out.splitlines()
    chrome_refused = [line for line in lines if line.startswith("FAIL behaviour:pdfium")]
    check("chrome-missing-is-a-named-reason",
          bool(chrome_refused) and "CHROME_PATH" in chrome_refused[0] and "No module named" not in controls_out,
          chrome_refused[0] if chrome_refused else controls_out[-400:])
    check("poppler-limit-control-stored", any(line.startswith("PASS limit:poppler") for line in lines),
          controls_out[-400:])
    r = run([sys.executable, "-m", "arabic_pdf_check", "controls"], empty, env, timeout=120)
    check("controls-cached-exit", r.returncode == 0 and "cache:" in r.stdout, (r.stdout + r.stderr)[-300:])

    guide_report = empty / "guide.report.json"
    r = run([sys.executable, "-m", "arabic_pdf_check", "check", a.pdf, "-o", str(guide_report)], empty, env)
    check("check-guide-exit", r.returncode == 0, (r.stderr or r.stdout)[-500:])
    report = json.loads(guide_report.read_text(encoding="utf-8")) if guide_report.exists() else {}
    ran = set(report.get("readers") or {})
    wanted = {n for n in a.require_readers.split(",") if n}
    check("check-guide-required-readers", wanted <= ran, f"ran={sorted(ran)} required={sorted(wanted)}")
    forbidden = {n for n in a.forbid_readers.split(",") if n}
    check("check-guide-forbidden-readers-absent", not (forbidden & ran), f"ran={sorted(ran)} forbid={sorted(forbidden)}")
    check("check-guide-stamped-commit", (report.get("tool") or {}).get("commit") == a.expected_commit,
          str((report.get("tool") or {}).get("commit")))
    file_risk = (report.get("risk") or {}).get("file") or {}
    check("check-guide-issues-a-file-verdict",
          file_risk.get("level") in ("low", "medium") and not file_risk.get("withheld"),
          str(file_risk))

    cert_path = empty / "verdict.cert.json"
    r = run([sys.executable, "-m", "arabic_pdf_check", "verify", a.truth_pdf, "--truth", a.truth,
             "-o", str(cert_path)], empty, env)
    check("verify-runs-and-judges", r.returncode in (0, 1), f"exit={r.returncode} {(r.stderr or r.stdout)[-400:]}")
    cert = json.loads(cert_path.read_text(encoding="utf-8")) if cert_path.exists() else {}
    check("verify-certificate-commit", (cert.get("producer") or {}).get("pipeline_commit") == a.expected_commit,
          str(cert.get("producer")))
    if a.foreign_commit:
        check("verify-certificate-is-not-the-foreign-commit",
              (cert.get("producer") or {}).get("pipeline_commit") != a.foreign_commit,
              str(cert.get("producer")))
    check("verify-certificate-verdict", cert.get("verdict") in ("PASS", "FAIL"), str(cert.get("verdict")))
    r = run([sys.executable, "-m", "conformance", "validate", str(cert_path), a.truth_pdf], empty, env)
    check("verify-certificate-validates", r.returncode == 0, (r.stdout + r.stderr)[-400:])

    print()
    if FAILS:
        print(f"STANDALONE WHEEL FAILED — {FAILS}")
        return 1
    print("STANDALONE WHEEL PASSED — self-contained payload, stamped identity, explicit pdf.js, named controls, "
          "guide verdict and valid reference certificate from an empty directory")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
