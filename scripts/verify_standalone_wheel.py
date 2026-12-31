#!/usr/bin/env python3
"""Prove the installed wheel is self-contained and runs from an empty directory.

Run with the clean environment's own Python, from the empty directory (the repository must not be on sys.path):
the script imports only what `pip install <wheel>` put in that environment and drives the installed command.
It checks the wheel's runtime payload, the build-stamped code identity (never an enclosing user repository),
the explicit pdf.js install into the cache, controls (Chrome's absence is named, not a missing module), the
Arabic guide check and a reference certificate.

Usage:
  <venv>/bin/python verify_standalone_wheel.py --empty-dir DIR --pdf guide.pdf \
      --truth-pdf file.pdf --truth file.txt --expected-commit SHA --licensing-sha256 SHA \
      [--foreign-commit SHA] --require-readers pdfium,poppler,pdfminer,pdfjs [--forbid-readers pdfkit]
"""
import argparse
import hashlib
import importlib.metadata as md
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
    ap.add_argument("--licensing-sha256", required=True,
                    help="sha256 of the checkout's conformance/licensing.py at the expected commit; the gate "
                         "must not trust a licence predicate shipped inside the artifact it audits")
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
    repo_markers = []
    for entry in sys.path:
        if not entry:
            continue
        p = Path(entry).resolve()
        if (p / "pyproject.toml").is_file() and (p / "conformance").is_dir() and (p / "arabic_pdf_check").is_dir():
            repo_markers.append(str(p))
    check("repository-is-not-on-sys-path",
          "PYTHONPATH" not in os.environ and str(Path.cwd().resolve()) == str(empty) and not repo_markers,
          f"cwd={Path.cwd()} PYTHONPATH={os.environ.get('PYTHONPATH')} repo_on_path={repo_markers}")
    from conformance import licensing as installed_licensing
    installed_licensing_sha = hashlib.sha256(Path(installed_licensing.__file__).read_bytes()).hexdigest()
    check("licensing-predicate-matches-checkout", installed_licensing_sha == a.licensing_sha256,
          f"installed={installed_licensing_sha} expected={a.licensing_sha256}")

    payload = list((md.distribution("arabic-pdf-check").files or []))
    dist = md.distribution("arabic-pdf-check")
    missing = [str(f) for f in payload if not dist.locate_file(f).is_file()]
    check("wheel-record-matches-installed-files", bool(payload) and not missing, f"missing: {missing[:8]}")
    strays = [str(f) for f in payload
              if any(part in str(f) for part in ("/tests/", "corpus/invoices", "node_modules"))]
    check("wheel-excludes-repo-tests-and-invoices", not strays, f"shipped: {strays[:8]}")

    from conformance.certificate import _stamped_commit
    stamp = _stamped_commit()
    check("wheel-stamps-the-build-commit",
          stamp is not None and stamp[0] == a.expected_commit and stamp[1] is False,
          f"stamp={stamp!r} expected=({a.expected_commit!r}, False)")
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
    from conformance.licensing import audit_node_modules
    npm = audit_node_modules(str(target / "node_modules"))
    check("pdfjs-node-closure-has-no-copyleft",
          bool(npm["seen"]) and not npm["bad"],
          f"read {len(npm['seen'])}; bad={npm['bad'][:4]}")

    r = run([sys.executable, "-m", "arabic_pdf_check", "controls", "--refresh"], empty, env, timeout=600)
    controls_out = r.stdout + r.stderr
    check("controls-refresh-exit", r.returncode == 0, controls_out[-400:])
    lines = controls_out.splitlines()
    stored_lines = [line for line in lines if line.startswith("PASS ")]
    refused_lines = [line for line in lines if line.startswith("FAIL ")]
    counts = re.search(r"controls: (\d+) stored, (\d+) refused", controls_out)
    check("controls-refresh-counts",
          bool(counts) and int(counts.group(1)) == len(stored_lines) == 2
          and int(counts.group(2)) == len(refused_lines) == 0,
          controls_out[-500:])
    check("poppler-limit-control-stored", any(line.startswith("PASS limit:") for line in stored_lines),
          controls_out[-400:])
    check("pdfium-behaviour-control-stored", any(line.startswith("PASS behaviour:pdfium") for line in stored_lines),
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
    known_limits = report.get("known_limits") or []
    guide_text = guide_report.read_text(encoding="utf-8") if guide_report.exists() else ""
    check("guide-limits-all-proven",
          bool(known_limits)
          and all(lim.get("applies") is True for lim in known_limits)
          and not any(str(lim.get("kind", "")).endswith("-refused") for lim in known_limits)
          and any(lim.get("id") == "pdfium-rtl-row-order" for lim in known_limits)
          and "حدود القرّاء غير مثبتة" not in guide_text,
          f"known_limits={known_limits}")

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
    # The installed console command has its own `validate` subcommand: after `pipx install`, `python -m
    # conformance` fails because the package is isolated, so the wheel must carry this entry point itself.
    patched_validate = run([Path(sys.executable).with_name("arabic-pdf-check"), "validate", str(cert_path),
                            a.truth_pdf, "--recheck", "--truth", a.truth], empty, env)
    check("verify-certificate-validates-with-arabic-pdf-check",
          patched_validate.returncode == 0 and "CERTIFICATE VALID" in patched_validate.stdout
          and "re-measured" in patched_validate.stdout,
          (patched_validate.stdout + patched_validate.stderr)[-400:])

    print()
    if FAILS:
        print(f"STANDALONE WHEEL FAILED — {FAILS}")
        return 1
    print("STANDALONE WHEEL PASSED — self-contained payload, stamped identity, explicit pdf.js, named controls, "
          "guide verdict and valid reference certificate from an empty directory")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
