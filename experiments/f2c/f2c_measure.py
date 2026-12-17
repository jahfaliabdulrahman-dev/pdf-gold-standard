"""Measure the F2C probe: pixels, the six declared readers, mcid_text, veraPDF.

The unit of the reader table is the seller-name LINE, not the whole page: a reader that
fragments the line (MuPDF/pdf.js/pdfminer on the anchored variant) must show its fragments,
because hiding them behind a "correct/incorrect" verdict is exactly the kind of claim the
assignment forbids.

The locator is anchored on the Latin company token and admits the adjacent Arabic fragment,
so a reader that splits the line in two is reported as two lines, not as "exact". It never
truncates to two before the verdict; `f2c_common.verdict` decides on the full list.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

PROJ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(PROJ), str(PROJ / "scripts")]

from conformance import readers  # noqa: E402
from conformance.checks import mcid_text  # noqa: E402
from f2c_common import render_sha  # noqa: E402

#: A line with one of these is an address row, not the seller-name line, unless it also
#: carries the Latin company name.
ADDRESS_MARKERS = ("Street", "District", "Riyadh", "Buyer", "1234", "العنوان", "شارع", "مدينة")
ARABIC_SELLER = ("شركة", "ةكرش", "اختبار", "رابتخا", "إضافية", "ةيفاضإ", "ركةش")
#: The company word, including the permutations the readers produce. The address's
#: "الاختبار" (Test District) is NOT the company word and must not satisfy the Arabic side.
COMPANY_ARABIC = ("شركة", "ةكرش", "ركةش", "شكرة")
LATIN_COMPANY = ("Company", "ynapmoC")
LATIN_SELLER = ("Test", "tseT")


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


def _has_arabic(line: str) -> bool:
    return any(token in line for token in COMPANY_ARABIC)


def _has_company(line: str) -> bool:
    return any(token in line for token in LATIN_COMPANY)


def _has_latin_seller(line: str) -> bool:
    return _has_company(line) or any(token in line for token in LATIN_SELLER)


def _is_address(line: str) -> bool:
    return any(marker in line for marker in ADDRESS_MARKERS) and not _has_company(line)


def _window_score(window: str) -> tuple:
    """Smaller and complete beats larger and incomplete; an address-only line never wins."""
    company = _has_company(window)
    arabic = _has_arabic(window)
    address = any(marker in window for marker in ADDRESS_MARKERS) and not company
    return (int(company) + int(arabic), int(not address), -len(window.splitlines()), len(window))


def seller_window_spans(text: str) -> list[tuple[int, int, str]]:
    """(start_line, end_line, literal_window), every seller occurrence, in reading order.

    Anchors are the lines that print `Company` (or its visual reversal); the window expands up
    to three lines on either side to include an Arabic-only fragment. Address-only lines are
    excluded unless they are merged with a `Company` line. Callers that need a verdict must
    pass the start lines to `f2c_common.verdict`, so a split line or a duplicated header cannot
    pass as two exact occurrences.
    """
    lines = text.splitlines()
    anchors = [i for i, line in enumerate(lines) if _has_company(line)]
    if not anchors:  # a reader that dropped the Latin token: fall back to the seller markers
        anchors = [i for i, line in enumerate(lines)
                   if _has_arabic(line) or any(token in line for token in LATIN_SELLER)]
    starts: list[tuple[tuple, int, str]] = []
    for i in anchors:
        best = None
        for a in range(max(0, i - 3), i + 1):
            for b in range(i, min(len(lines), a + 5)):
                window = "\n".join(lines[a:b + 1])
                if _is_address(window) and not _has_company(window):
                    continue
                score = _window_score(window)
                if best is None or score > best[0]:
                    best = (score, a, window)
        if best is not None:
            starts.append(best)
    # Merge overlapping windows, keeping the higher score. Header and card do not overlap.
    chosen: list[tuple[int, int, str]] = []
    for score, a, window in sorted(starts, key=lambda row: (row[1], -row[0][0])):
        b = a + len(window.splitlines()) - 1
        if any(not (b < c or a > d) for c, d, _w in chosen):
            for idx, (c, d, old) in enumerate(chosen):
                if not (b < c or a > d):
                    if score > _window_score(old):
                        chosen[idx] = (a, b, window)
                    break
            continue
        chosen.append((a, b, window))
    return sorted(chosen)


def seller_windows(text: str) -> list[str]:
    """The literal windows only (for callers that do not need their source lines)."""
    return [window for _a, _b, window in seller_window_spans(text)]


def mcid_windows(path: str) -> list[tuple[tuple[int, int], str]]:
    scan = mcid_text.scan(path)
    out = []
    for key, text in scan["text"].items():
        if any(marker in text for marker in ARABIC_SELLER + LATIN_COMPANY + LATIN_SELLER) and not (
                any(marker in text for marker in ADDRESS_MARKERS) and not _has_company(text)):
            out.append((key, text))
    return out


def verapdf_version() -> str:
    try:
        proc = subprocess.run(["verapdf", "--version"], capture_output=True, text=True, timeout=30)
        first = (proc.stdout or proc.stderr).strip().splitlines()
        return first[0] if first else "unknown"
    except OSError as exc:
        return f"unavailable: {type(exc).__name__}: {exc}"


def verapdf_counts(path: str) -> dict:
    from conformance.verapdf_json import failing_rules_detail
    out = {}
    for flavour in ("ua1", "3b"):
        try:
            rules = failing_rules_detail(path, flavour)
            out[flavour] = {"count": len(rules), "rules": [r for r, _d in rules]}
        except (SystemExit, OSError) as exc:
            out[flavour] = {"count": None, "error": str(exc) or type(exc).__name__}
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
            spans = seller_window_spans(text)
            out[name] = {"status": "ok", "windows": [w for _a, _b, w in spans],
                         "lines": [a for a, _b, _w in spans]}
        except Exception as exc:  # noqa: BLE001
            out[name] = {"status": "error", "reason": f"{type(exc).__name__}: {exc}"}
    return out


def measure(path: str, *, include_verapdf: bool = False) -> dict:
    out = {
        "pixel_sha256": render_sha(path),
        "readers": measure_readers(path),
        "mcid": [{"key": list(k), "text": v} for k, v in mcid_windows(path)],
    }
    if include_verapdf:
        out["verapdf"] = verapdf_counts(path)
    return out
