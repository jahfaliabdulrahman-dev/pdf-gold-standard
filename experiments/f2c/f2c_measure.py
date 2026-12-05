"""Measure the F2C probe: pixels, the six declared readers, mcid_text, veraPDF.

The unit of the reader table is the seller-name LINE, not the whole page: a reader that
fragments the line (MuPDF/pdf.js/pdfminer on the anchored variant) must show its fragments,
because hiding them behind a "correct/incorrect" verdict is exactly the kind of claim the
assignment forbids.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

PROJ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(PROJ), str(PROJ / "scripts")]

from conformance import readers  # noqa: E402
from conformance.checks import mcid_text  # noqa: E402
from f2c_common import pdfium_text, render_sha  # noqa: E402

#: A line with one of these is an address row, not the seller-name line, unless it also
#: carries the Latin company name.
ADDRESS_MARKERS = ("Street", "District", "Riyadh", "Buyer", "1234", "العنوان", "شارع", "مدينة")
SELLER_MARKERS = ("Test", "Company", "شركة", "ةكرش", "اختبار", "رابتخا", "إضافية", "ةيفاضإ")


def reader_matrix() -> tuple[dict, dict]:
    return readers.available()


def reader_versions() -> dict[str, str]:
    ok, missing = readers.available()
    out = {}
    for name in readers.MATRIX:
        if name in ok:
            try:
                out[name] = ok[name].version()
            except Exception as exc:  # noqa: BLE001
                out[name] = f"version error: {type(exc).__name__}"
        else:
            out[name] = f"n/a: {missing[name]}"
    return out


def _is_seller_candidate(line: str) -> bool:
    if not any(marker in line for marker in SELLER_MARKERS):
        return False
    if any(marker in line for marker in ADDRESS_MARKERS) and "Company" not in line:
        return False
    return True


def seller_windows(text: str, limit: int = 2) -> list[str]:
    """The literal seller-name windows, fragments included. Two windows = header + card."""
    lines = text.splitlines()
    hits = [i for i, line in enumerate(lines) if _is_seller_candidate(line)]
    if not hits:
        return []
    groups: list[list[int]] = []
    for i in hits:
        if groups and i == groups[-1][-1] + 1:
            groups[-1].append(i)
        else:
            groups.append([i])
    windows = ["\n".join(lines[i] for i in group) for group in groups]
    # Two windows = header + card, even when the two lines carry identical text; do not dedupe.
    return windows[:limit]


def mcid_windows(path: str, limit: int = 2) -> list[tuple[tuple[int, int], str]]:
    scan = mcid_text.scan(path)
    out = []
    for key, text in scan["text"].items():
        if any(marker in text for marker in SELLER_MARKERS) and not (
                any(marker in text for marker in ADDRESS_MARKERS) and "Company" not in text):
            out.append((key, text))
    return out[:limit]


def verapdf_counts(path: str) -> dict:
    from verapdf_json import failing_rules_detail
    out = {}
    for flavour in ("ua1", "3b"):
        try:
            rules = failing_rules_detail(path, flavour)
            out[flavour] = {"count": len(rules), "rules": [r for r, _d in rules]}
        except SystemExit as exc:
            out[flavour] = {"count": None, "error": str(exc)}
    return out


def measure_readers(path: str) -> dict:
    ok, missing = readers.available()
    out = {}
    for name in readers.MATRIX:
        if name not in ok:
            out[name] = {"status": "n/a", "reason": missing[name]}
            continue
        try:
            text = ok[name].text(path)
            out[name] = {"status": "ok", "windows": seller_windows(text)}
        except Exception as exc:  # noqa: BLE001
            out[name] = {"status": "error", "reason": f"{type(exc).__name__}: {exc}"}
    return out


def measure(path: str) -> dict:
    return {
        "pixel_sha256": render_sha(path),
        "readers": measure_readers(path),
        "mcid": [{"key": list(k), "text": v} for k, v in mcid_windows(path)],
    }
