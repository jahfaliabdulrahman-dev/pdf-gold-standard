#!/usr/bin/env python3
"""Packaging is a claim: the dependency set is one set, the licence is readable from it, and every licence ships.

Four failures this test exists for:
  · `pyproject.dependencies`/extras and `requirements.txt` drifting into two truths;
  · an AGPL package (PyMuPDF today) reaching the SHIPPED dependency set — a customer who installs the checker
    must never be handed an AGPL obligation they did not ask for;
  · the CC-BY-SA word list shipping in an MIT-declared wheel without its notice;
  · the Unicode data file (`DerivedJoiningType-18.0.0.txt`) shipping without the Unicode-3.0 licence text.
It builds the wheel with pip (about two seconds, no install) and reads the archive back, so the claim is about
the artifact a user receives, not about the source tree.
"""
import importlib.metadata as md
import os
import re
import subprocess
import sys
import tempfile
import tomllib
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, REPO)
from conformance.licensing import AGPL, GPL, audit_node_modules  # noqa: E402

# Proved against the expression itself before it is trusted; test vectors live with the test, not the wheel.
SPELLINGS = (("GPL-3.0", True), ("GPL 3.0", True), ("GPLv3", True), ("GNU General Public License v3.0", True),
             ("GNU General Public Licence", True), ("General Public License v3", True),
             ("General  Public License v3", True),
             ("GNU Library General Public License", False),
             ("GNU Lesser General Public License", False), ("GNU Lesser  General Public License", False),
             ("GNU Lesser\nGeneral Public License", False), ("LGPL-2.1", False), ("AGPL-3.0", False))
AGPL_SPELLINGS = (("AGPL-3.0", True), ("AGPLv3", True), ("GNU Affero General Public License v3.0", True),
                  ("GNU Affero General Public Licence", True), ("GPL-3.0", False),
                  ("LGPL-2.1", False), ("GNU Library General Public License", False))
from conformance.readers import (cache_dir, MUPDF_INSTALL, MUPDF_REMOVE, WHY_REASON_LIMIT,  # noqa: E402
                                  why_reason)
import json  # noqa: E402

fails = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f" - {detail}" if detail and not ok else ""))
    if not ok:
        fails.append(name)


def requirements() -> list[str]:
    out = []
    with open(os.path.join(REPO, "requirements.txt"), encoding="utf-8") as fh:
        for line in fh:
            line = line.split("#", 1)[0].strip()
            if line:
                out.append(line)
    return out


def licence_of(meta) -> tuple[list[str], str]:
    """ALL the licence statements a distribution carries: (texts, source).

    Every source is read, not the first one that answers: a `License-Expression` of «MIT» can sit above a
    classifier that says something else, and "else" would let the first hide the second. `source` is the list of
    fields that were non-empty, or `"UNKNOWN"` when all three are silent.
    """
    texts, sources = [], []
    expr = (meta.get("License-Expression") or "").strip()
    if expr:
        texts.append(expr)
        sources.append("License-Expression")
    lic = (meta.get("License") or "").strip()
    if lic:
        texts.append(lic)
        sources.append("License")
    cls = [c.split("::")[-1].strip() for c in (meta.get_all("Classifier") or []) if c.startswith("License ::")]
    if cls:
        texts.append(", ".join(cls))
        sources.append("classifier")
    return texts, (", ".join(sources) if sources else "UNKNOWN")


def dist_name(requirement: str) -> str:
    return re.split(r"[\s<>=!~;\[(@]", requirement.strip(), maxsplit=1)[0]


def normalise(name: str) -> str:
    """PEP 503: `pdfminer.six`, `pdfminer_six` and `pdfminer-six` are one distribution, not three scans."""
    return re.sub(r"[-_.]+", "-", name).lower()


def closure(roots: list[str]) -> dict[str, list[str]]:
    """{name: [who required it]} over the INSTALLED metadata — bounded by what is installed, not by the network."""
    seen, why = set(), {}
    queue = [dist_name(r) for r in roots]
    for name in queue:                      # the ROOTS are part of the closure: a licence gate that skips the
        why.setdefault(normalise(name), ["(direct)"])  # packages we choose cannot see the one we added
    while queue:
        name = queue.pop(0)
        key = normalise(name)
        if key in seen:
            continue
        seen.add(key)
        try:
            dist = md.distribution(name)
        except md.PackageNotFoundError:
            why.setdefault(key, []).append("not installed here")
            continue
        for req in (dist.requires or []):
            if "extra ==" in req or "extra==" in req:
                continue          # an OPTIONAL requirement of a dependency is not installed by `pip install` of it
            child = dist_name(req)
            why.setdefault(normalise(child), []).append(name)
            queue.append(child)
    return why


with open(os.path.join(REPO, "pyproject.toml"), "rb") as fh:
    project = tomllib.load(fh)["project"]

req = requirements()
deps = list(project.get("dependencies") or [])
extras = {name: list(spec) for name, spec in (project.get("optional-dependencies") or {}).items()}
flat_extras = [item for spec in extras.values() for item in spec]
check("requirements-are-dependencies-plus-extras", sorted(req) == sorted(deps + flat_extras),
      f"requirements={req} declared={deps + flat_extras}")
check("extras-are-disjoint-from-dependencies", not (set(deps) & set(flat_extras)),
      f"both: {sorted(set(deps) & set(flat_extras))}")
check("license-expression", project.get("license") == "MIT AND CC-BY-SA-4.0 AND Unicode-3.0",
      str(project.get("license")))

# The documented install is the shipped set: a README that points a customer at the PRODUCER's list hands them
# an AGPL package they did not ask for, and no test below would notice — the wheel is still clean.
checker_readme = open(os.path.join(REPO, "arabic_pdf_check", "README.md"), encoding="utf-8").read()
check("checker-readme-does-not-install-the-producer-list",
      "pip install -r requirements.txt" not in checker_readme)
check("checker-readme-documents-the-mupdf-extra", ".[mupdf]" in checker_readme)
check("mupdf-install-message-names-pipx-and-venv",
      all(s in MUPDF_INSTALL for s in ("pipx uninstall arabic-pdf-check",
                                       "pipx install 'arabic-pdf-check[mupdf]'",
                                       "pip install 'arabic-pdf-check[mupdf]'"))
      and "--force" not in MUPDF_INSTALL,
      MUPDF_INSTALL)
check("mupdf-remove-message-names-pipx-without-extra-and-venv",
      all(s in MUPDF_REMOVE for s in ("pipx uninstall arabic-pdf-check",
                                      "pipx install arabic-pdf-check",
                                      "pip uninstall pymupdf"))
      and "[mupdf]" not in MUPDF_REMOVE and "--force" not in MUPDF_REMOVE,
      MUPDF_REMOVE)

# The REAL message `conformance/readers/mupdf.py` raises when pymupdf is absent must survive why_reason without
# losing a single character: the 160-char limit cut the licence text ("...(PyMuPDF is A"). A fresh interpreter
# blocks pymupdf via a meta_path finder, runs available(), and returns what the report/certificate will print.
_probe = subprocess.run([sys.executable, "-c", r'''
import json, sys
class BlockPymupdf:
    def find_spec(self, fullname, path, target=None):
        if fullname == "pymupdf" or fullname.startswith("pymupdf."):
            raise ModuleNotFoundError("No module named 'pymupdf'", name="pymupdf")
        return None
sys.meta_path.insert(0, BlockPymupdf())
from conformance.readers import available, why_reason
_ok, missing = available()
print(json.dumps({"missing": missing.get("mupdf", ""),
                  "reason": why_reason(missing.get("mupdf", ""))}, ensure_ascii=False))
'''], cwd=REPO, capture_output=True, text=True, timeout=120)
_mupdf_probe = json.loads(_probe.stdout) if _probe.returncode == 0 and _probe.stdout.strip() else {}
_mupdf_missing = _mupdf_probe.get("missing", "")
_mupdf_reason = _mupdf_probe.get("reason", "")
check("mupdf-absence-message-is-the-real-import-error",
      _mupdf_missing.startswith("ModuleNotFoundError: optional extra not installed — ")
      and MUPDF_INSTALL in _mupdf_missing
      and "AGPLv3 or commercial" in _mupdf_missing and _mupdf_missing.endswith("runs without it)"),
      _probe.stderr[-300:] or _mupdf_missing)
check("why-reason-keeps-the-whole-mupdf-message-without-truncation",
      WHY_REASON_LIMIT == 300 and len(_mupdf_missing) > 160 and _mupdf_reason == _mupdf_missing
      and "AGPLv3 or commercial" in _mupdf_reason and _mupdf_reason.endswith("runs without it)"),
      f"limit={WHY_REASON_LIMIT} len={len(_mupdf_reason)}/{len(_mupdf_missing)} reason={_mupdf_reason!r}")

# The licence claim, read from the INSTALLED metadata of the whole closure, not from a name list. Two rules:
#   · a direct dependency with unreadable licence metadata FAILS — the list is ten lines we own, and an unknown
#     licence there is an unknown obligation in the artifact we ship;
#   · a transitive one WARNS — it is the dependency author's omission, not ours, and it is printed for doc 11.
# A dependency whose metadata says nothing is not a known-good dependency. The override table is the escape
# hatch, and it is pinned to the VERSION: a bump fails again and forces a fresh look at the new metadata.
LICENCE_OVERRIDES: dict[str, tuple[str, str, str]] = {
    # name: (version, SPDX, where it was read)
}
who = closure(deps)
# One distribution, one scan: `who` is keyed by PEP 503, so `Pillow`/`pillow` cannot be two keys, two metadata
# reads, or 21 distributions in a count of 20. The parent lists keep the spelling the requirement used, for the
# message a human reads.
directs = [dist_name(d) for d in deps]
agpl, gpl, unknown, scanned = [], [], [], 0
for name in sorted(who):
    if "not installed here" in who[name] and len(who[name]) == 1:
        continue
    try:
        meta = md.metadata(name)
        version = md.version(name)
    except md.PackageNotFoundError:
        continue
    scanned += 1
    texts, source = licence_of(meta)
    override = LICENCE_OVERRIDES.get(name)
    if source == "UNKNOWN":
        if override and override[0] == version:
            texts, source = [override[1]], f"override ({override[2]})"
        else:
            unknown.append(f"{name} {version}")
    joined = " | ".join(texts)
    if AGPL.search(joined):
        agpl.append(f"{name}: {joined[:60]}")
    elif GPL.search(joined):
        gpl.append(f"{name}: {joined[:60]}")
check("no-agpl-in-the-installed-closure", not agpl, "; ".join(agpl))
check("no-gpl-in-the-installed-closure", not gpl, "; ".join(gpl))
# The expression itself is the gate, so it is proved against the known spellings before it is trusted.
check("gpl-expression-catches-its-spellings",
      all(bool(GPL.search(text)) == want for text, want in SPELLINGS),
      str({text: bool(GPL.search(text)) for text, _ in SPELLINGS}))
check("agpl-expression-catches-its-spellings",
      all(bool(AGPL.search(text)) == want for text, want in AGPL_SPELLINGS),
      str({text: bool(AGPL.search(text)) for text, _ in AGPL_SPELLINGS}))
check("every-distribution-declares-its-licence", not unknown,
      f"no licence metadata (add a pinned override): {unknown}")
print(f"     licences read for {scanned} installed distribution(s) reachable from {len(directs)} direct "
      f"dependencies, extras excluded")
# The same refusal for the OPTIONAL JavaScript reader: `pdfjs-dist` is npm, not PyPI, so its licence is read from
# the installed package's own `package.json` — the licence itself, not a name list. Not installed is not a pass:
# it says «not installed» and names the command. The one install location is the shared cache root
# (`conformance.readers.cache_dir()`), written by `arabic-pdf-check install-pdfjs`.
NODEMODULES = os.path.join(cache_dir(), "pdfjs", "node_modules")
if os.path.isdir(NODEMODULES):
    audit = audit_node_modules(NODEMODULES)
    check("no-copyleft-in-the-node-closure", not audit["bad"], "; ".join(audit["bad"]))
    print(f"     npm licences read for {len(audit['seen'])} package(s): {', '.join(audit['seen'])}")
else:
    print("SKIP no-copyleft-in-the-node-closure — pdf.js is not installed in the cache "
          "(run `arabic-pdf-check install-pdfjs`)")

notice = os.path.join(REPO, "conformance", "data", "LICENSE-ar_words.txt")
check("notice-exists", os.path.isfile(notice))
text = open(notice, encoding="utf-8").read()
check("notice-names-both-licences", "CC-BY-SA" in text and "MIT" in text, text[:160])
unicode_notice = os.path.join(REPO, "conformance", "data", "LICENSE-Unicode.txt")
check("unicode-notice-exists", os.path.isfile(unicode_notice))
unicode_text = open(unicode_notice, encoding="utf-8").read()
check("unicode-notice-is-the-unicode-licence",
      "UNICODE LICENSE V3" in unicode_text and "Copyright ©" in unicode_text, unicode_text[:120])

with tempfile.TemporaryDirectory(prefix="wheel-") as tmp:
    r = subprocess.run([sys.executable, "-m", "pip", "wheel", ".", "--no-deps", "-w", tmp],
                       cwd=REPO, capture_output=True, text=True, timeout=300)
    wheels = [f for f in os.listdir(tmp) if f.endswith(".whl")]
    check("wheel-built", r.returncode == 0 and len(wheels) == 1, (r.stderr or r.stdout)[-400:])
    if wheels:
        with zipfile.ZipFile(os.path.join(tmp, wheels[0])) as zf:
            names = set(zf.namelist())
            check("wheel-thresholds", "arabic_pdf_check/thresholds.json" in names)
            check("wheel-word-list", "conformance/data/ar_words_wiki50k.txt.gz" in names)
            check("wheel-word-list-baseline", "conformance/data/ar_words_50k.txt.gz" in names)
            check("wheel-word-notice", "conformance/data/LICENSE-ar_words.txt" in names)
            check("wheel-unicode-notice", "conformance/data/LICENSE-Unicode.txt" in names)
            licences = [n for n in names if "/licenses/" in n]
            check("wheel-license-files", any(n.endswith("LICENSE-ar_words.txt") for n in licences)
                  and any(n.endswith("LICENSE-Unicode.txt") for n in licences)
                  and any(n.endswith("/LICENSE") for n in licences), str(sorted(licences)))
            unicode_lic = next((n for n in licences if n.endswith("LICENSE-Unicode.txt")), None)
            check("wheel-license-text-is-the-unicode-licence",
                  bool(unicode_lic) and b"UNICODE LICENSE V3" in zf.read(unicode_lic), str(unicode_lic))
            # The artifact, not the source tree: what a `pip install` of this wheel will pull in.
            meta_name = next((n for n in names if n.endswith(".dist-info/METADATA")), None)
            requires = []
            if meta_name:
                requires = [line.split(":", 1)[1].strip()
                            for line in zf.read(meta_name).decode("utf-8").splitlines()
                            if line.startswith("Requires-Dist:")]
            hard = [r for r in requires if "extra ==" not in r]
            check("wheel-no-agpl-hard-requirement", not any("pymupdf" in r.lower() for r in hard), str(hard))
            check("wheel-extra-declares-mupdf",
                  any("pymupdf" in r.lower() and 'extra == "mupdf"' in r for r in requires), str(requires))

print()
if fails:
    print(f"PACKAGING FAILED — {fails}")
    raise SystemExit(1)
print("PACKAGING PASSED — one dependency set, no AGPL in the shipped closure, every licence inside the wheel")
