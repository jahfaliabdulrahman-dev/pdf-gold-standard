#!/usr/bin/env python3
"""Negative proof for the outline gate: real mutations must make `outline` fail, the fixed document passes.

The gate must not be able to pass by construction.  This test builds three actual PDFs from the built document:
  1. the pre-fix outline (the seven fabricated level-3 titles + the stale «أربعة وثلاثون»),
  2. a level-3 child whose destination is exactly its parent's,
  3. one outline title that is not a heading on its page.
Each mutation is fed to verify_pdf.outline_problems with its own spec fixture AND to the real CLI gate; the
fixed document is fed to the CLI gate too.  WCAG 2.2 PDF2: bookmarks are built from the tagged headings and
link to the correct sections; ISO 32000-1 §12.3.3: every item has its own destination.

Usage: python3 scripts/test_outline_gate.py <built.pdf>   (PDF_SPEC selects the document spec)
"""
import os
import subprocess
import sys
import tempfile
import types
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))

import pymupdf as fitz  # noqa: E402
import spec_loader  # noqa: E402
import verify_pdf  # noqa: E402


def _is_report(spec) -> bool:
    return getattr(spec, "__name__", "").startswith("report")


def old_toc(spec) -> list[list]:
    """The pre-fix outline: seven fabricated level-3 entries and the stale gate number."""
    toc = []
    for entry in spec.TOC:
        title = entry[1]
        if _is_report(spec) and title.startswith("البوابة:"):
            toc.append([2, "البوابة: أربعة وثلاثون فحصًا", entry[2]])
        elif title.startswith("إصلاح ١ —"):
            toc.append(list(entry))
            toc.append([3, "النسخ المخفية وعرض الشكل", 8])
        elif title.startswith("إصلاح ٢ —"):
            toc.append(list(entry))
            toc.append([3, "اثنان وعشرون شكلًا، مئة وتسعة وثلاثون موضعًا", 9])
        else:
            toc.append(list(entry))
            if title == "الهوية البصرية وهندسة الخط العربي":
                toc.append([3, "لوحة الزمرد والذهب والورق العاجي", 6])
                toc.append([3, "الميزان التايبوغرافي وبوابة قبول الخط", 6])
            elif title == "طبقة النص العربية وإعادة بنائها":
                toc.append([3, "الإصلاحات الحتمية وعنقود لام ألف", 9])
            elif title == "مصفوفة القراء الستة وفاحص النسخ":
                toc.append([3, "فاحص النسخ العربي الخالي من القيود", 10])
            elif title == "الفاتورة الضريبية المعتمدة":
                toc.append([3, "الإشعارات وتعدد الصفحات والاعتماد", 12])
    return toc


def child_toc(spec) -> list[list]:
    """A real parent heading duplicated as a level-3 child: the child destination is the parent's exactly."""
    toc = [list(entry) for entry in spec.TOC]
    target = "إصلاح ١ — شكل واحد = حرف واحد" if _is_report(spec) else "الهوية البصرية وهندسة الخط العربي"
    for index, entry in enumerate(toc):
        if entry[1] == target:
            toc.insert(index + 1, [3, target, entry[2]])
            break
    return toc


def fake_toc(spec) -> list[list]:
    """One outline title that exists nowhere on its page."""
    toc = [list(entry) for entry in spec.TOC]
    for entry in toc:
        if entry[0] == 2 and "لماذا" in entry[1]:
            entry[1] = "عنوان مختلق للاختبار"
            break
    return toc


def fixture(spec, toc) -> types.SimpleNamespace:
    return types.SimpleNamespace(TOC=toc, COVER=spec.COVER, BASMALA=spec.BASMALA, PAGES=spec.PAGES)


def mutate(path: Path, toc: list[list], out: Path) -> Path:
    doc = fitz.open(path)
    doc.set_toc([tuple(entry) for entry in toc])
    doc.save(out)
    doc.close()
    return out


def problems(path: Path, spec) -> list[str]:
    doc = fitz.open(path)
    try:
        return verify_pdf.outline_problems(doc, spec)
    finally:
        doc.close()


def run_gate(path: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(REPO / "scripts" / "verify_pdf.py"), str(path)],
        cwd=REPO, capture_output=True, text=True, timeout=300,
    )


def main() -> int:
    source = Path(sys.argv[1]).resolve()
    spec = spec_loader.load()
    label = source.name

    fixed = problems(source, spec)
    assert not fixed, f"{label}: the fixed document still has outline problems: {fixed}"
    gate = run_gate(source)
    assert gate.returncode == 0, f"{label}: fixed document failed the gate:\n{gate.stdout}\n{gate.stderr}"
    assert "PASS outline" in gate.stdout, f"{label}: no PASS outline in the gate output:\n{gate.stdout}"

    with tempfile.TemporaryDirectory(prefix="outline-gate-") as tmp:
        tmpdir = Path(tmp)

        old_path = mutate(source, old_toc(spec), tmpdir / "old.pdf")
        old = problems(old_path, fixture(spec, old_toc(spec)))
        # The guide carried five fabricated titles, the report two plus the stale gate number.
        assert sum("not a heading" in item for item in old) >= 3, f"{label}: old fabricated titles not caught: {old}"
        assert sum("parent's destination" in item for item in old) >= 2, f"{label}: old duplicate destinations not caught: {old}"
        gate = run_gate(old_path)
        assert gate.returncode != 0 and "FAIL outline" in gate.stdout, f"{label}: old outline passed the gate:\n{gate.stdout}"

        child_path = mutate(source, child_toc(spec), tmpdir / "child.pdf")
        child = problems(child_path, fixture(spec, child_toc(spec)))
        assert any("parent's destination" in item for item in child), f"{label}: child/parent destination not caught: {child}"
        gate = run_gate(child_path)
        assert gate.returncode != 0 and "FAIL outline" in gate.stdout, f"{label}: child destination passed the gate:\n{gate.stdout}"

        fake_path = mutate(source, fake_toc(spec), tmpdir / "fake.pdf")
        fake = problems(fake_path, fixture(spec, fake_toc(spec)))
        assert any("not a heading" in item for item in fake), f"{label}: fabricated title not caught: {fake}"
        gate = run_gate(fake_path)
        assert gate.returncode != 0 and "FAIL outline" in gate.stdout, f"{label}: fabricated title passed the gate:\n{gate.stdout}"

    print(f"OUTLINE GATE PASSED - {label}: fixed document passes; old, duplicate-destination and fabricated-title mutations all fail")
    return 0


if __name__ == "__main__":
    sys.exit(main())
