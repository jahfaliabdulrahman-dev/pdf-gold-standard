#!/usr/bin/env python3
"""The product path must import nothing AGPL or GPL — proved in a SUBPROCESS, not by reading imports.

Why a subprocess: an import scan of the source tree answers "what is written down", while the licence
question is "what is loaded". A module imported indirectly by a dependency is exactly the case a grep
misses, and `fitz` (PyMuPDF, AGPL) reaches `sys.modules` through `pymupdf` under a different name.

LGPL is allowed (it is not GPL, and the checker's own optional extras are separate); AGPL and GPL are
not. The distinction is made by name, and the mapping distribution -> top-level module comes from
`importlib.metadata`, so a renamed import still resolves to its distribution.

Run: python3 scripts/test_invoice_licence.py
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, ".."))

FAILS: list[str] = []

PROBE = r"""
import json, sys
sys.path.insert(0, %r)
import pdf_gold.invoice  # noqa: F401
print(json.dumps(sorted({m.split('.')[0] for m in sys.modules if m and not m.startswith('_')})))
"""


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + name + (f" — {detail}" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


def main() -> int:
    proc = subprocess.run(
        [sys.executable, "-c", PROBE % PROJ], capture_output=True, text=True, cwd=PROJ
    )
    check("pdf_gold.invoice imports in a clean interpreter", proc.returncode == 0, proc.stderr[-400:])
    if proc.returncode != 0:
        return 1
    loaded = set(json.loads(proc.stdout.strip().splitlines()[-1]))

    check("PyMuPDF is not loaded (fitz / pymupdf)", not ({"fitz", "pymupdf"} & loaded),
          str({"fitz", "pymupdf"} & loaded))
    check("the checker is not loaded either (the product does not depend on it)",
          "arabic_pdf_check" not in loaded and "conformance" not in loaded,
          str(loaded & {"arabic_pdf_check", "conformance"}))

    try:
        from importlib.metadata import packages_distributions, metadata
    except Exception as exc:                                    # pragma: no cover
        print(f"NOT RUN — importlib.metadata unavailable: {exc}")
        return _verdict()

    mapping = packages_distributions()
    dists = set()
    for mod in loaded:
        for dist in mapping.get(mod, []):
            dists.add(dist)

    flagged, unread = [], []
    for dist in sorted(dists):
        try:
            meta = metadata(dist)
        except Exception:
            unread.append(dist)
            continue
        fields = " ".join(
            str(meta.get(k) or "") for k in ("License", "License-Expression", "Classifier")
        )
        if _declares_copyleft(fields):
            flagged.append(dist)

    check("no loaded distribution declares AGPL or GPL", not flagged, str(flagged))
    if unread:
        print(f"  (metadata unreadable for {len(unread)} distribution(s): {sorted(unread)})")
    print(f"  loaded distributions: {len(dists)}")

    # a classifier that has never flagged anything is not evidence: prove it bites, and prove it
    # leaves LGPL alone (the checker's own extras are LGPL/LGPL-adjacent and must not trip this).
    check("the licence classifier flags a GPL declaration",
          _declares_copyleft("GNU General Public License v3 (GPLv3)"))
    check("the licence classifier flags an AGPL declaration",
          _declares_copyleft("AGPL-3.0-or-later"))
    check("the licence classifier leaves LGPL alone",
          not _declares_copyleft("GNU Lesser General Public License v3 (LGPL-3.0)"))
    check("the licence classifier flags the FULL name of the AGPL",
          _declares_copyleft("License :: OSI Approved :: GNU Affero General Public License v3"))
    check("the licence classifier flags the FULL name of the GPL",
          _declares_copyleft("License :: OSI Approved :: GNU General Public License v3 (GPLv3)"))
    check("the licence classifier leaves the LGPL full name alone",
          not _declares_copyleft("License :: OSI Approved :: GNU Lesser General Public License v3 (LGPLv3)"))
    return _verdict()


def _declares_copyleft(text: str) -> bool:
    """AGPL/GPL by abbreviation OR by full name; LGPL by either spelling is not copyleft for us.

    Measured defect: the first version stripped only the literal "lgpl", so a distribution whose
    Trove classifier reads `License :: OSI Approved :: GNU Affero General Public License v3` passed
    the gate — the very thing the gate exists for.
    """
    lowered = text.lower()
    stripped = (
        lowered.replace("lgpl", "")
        .replace("lesser general public license", "")
        .replace("library general public license", "")
    )
    return (
        "agpl" in stripped
        or "gpl" in stripped
        or "affero" in stripped
        or "general public license" in stripped
    )


def _verdict() -> int:
    print()
    if FAILS:
        print(f"FAILED — {len(FAILS)} check(s): {FAILS}")
        return 1
    print("OK — the product import path is free of AGPL/GPL code")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
