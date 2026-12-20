#!/usr/bin/env python3
"""Plant the defects the embedded-reading-copy guard exists to catch; every one must FAIL by name."""
import os
import sys
import tempfile
import types

import pikepdf

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_embedded_reading_copy as guard  # noqa: E402

SPEC = types.SimpleNamespace(__name__="fixture_spec", READING_COPY_EMBED={
    "name": "fixture-reading-copy.epub",
    "description": "نسخة القراءة النصية — اختبار",
})


def make_pdf(path, payload, *, rel="/Alternative", desc="نسخة القراءة النصية — اختبار",
             mime="application/epub+zip", include_af=True):
    pdf = pikepdf.new()
    pdf.add_blank_page(page_size=(200, 200))
    spec = pikepdf.AttachedFileSpec(pdf, payload, mime_type=mime, filename=SPEC.READING_COPY_EMBED["name"])
    spec.obj["/AFRelationship"] = pikepdf.Name(rel)
    if desc:
        spec.obj["/Desc"] = pikepdf.String(desc)
    spec.obj["/Params"] = pikepdf.Dictionary(ModDate=pikepdf.String("D:20261219000000Z"))
    pdf.attachments[SPEC.READING_COPY_EMBED["name"]] = spec
    if include_af:
        pdf.Root.AF = pikepdf.Array([spec.obj])
    pdf.save(path)


def run_case(tmp, name, mutate, expect):
    payload = b"PK\x03\x04fixture-epub-bytes"
    epub = os.path.join(tmp, "fixture-reading-copy.epub")
    open(epub, "wb").write(payload)
    pdf = os.path.join(tmp, f"{name}.pdf")
    make_pdf(pdf, payload)
    if mutate:
        mutate(pdf, epub)
    rows = guard.evaluate(pdf, epub, SPEC)
    failed = [row[0] for row in rows if not row[1]]
    ok = expect in failed
    print(("PASS " if ok else "FAIL ") + name + f" — failed={failed}")
    return ok


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="embedded-guard-") as tmp:
        cases = []

        def missing(pdf, epub):
            p = pikepdf.open(pdf)
            del p.attachments[SPEC.READING_COPY_EMBED["name"]]
            p.Root.AF = pikepdf.Array([])
            p.save(pdf + ".tmp")
            os.replace(pdf + ".tmp", pdf)

        def hash_epub_changed(pdf, epub):
            open(epub, "wb").write(b"PK\x03\x04different-published-bytes")

        def wrong_rel(pdf, epub):
            p = pikepdf.open(pdf)
            p.attachments[SPEC.READING_COPY_EMBED["name"]].obj["/AFRelationship"] = pikepdf.Name("/Data")
            p.save(pdf + ".tmp")
            os.replace(pdf + ".tmp", pdf)

        def wrong_mime(pdf, epub):
            p = pikepdf.open(pdf)
            s = p.attachments[SPEC.READING_COPY_EMBED["name"]].obj
            s["/EF"]["/F"]["/Subtype"] = pikepdf.Name("/application/json")
            s["/EF"]["/UF"]["/Subtype"] = pikepdf.Name("/application/json")
            p.save(pdf + ".tmp")
            os.replace(pdf + ".tmp", pdf)

        def no_desc(pdf, epub):
            p = pikepdf.open(pdf)
            del p.attachments[SPEC.READING_COPY_EMBED["name"]].obj["/Desc"]
            p.save(pdf + ".tmp")
            os.replace(pdf + ".tmp", pdf)

        def not_in_af(pdf, epub):
            p = pikepdf.open(pdf)
            p.Root.AF = pikepdf.Array([])
            p.save(pdf + ".tmp")
            os.replace(pdf + ".tmp", pdf)

        # clean must have zero failures
        payload = b"PK\x03\x04fixture-epub-bytes"
        epub = os.path.join(tmp, "fixture-reading-copy.epub")
        open(epub, "wb").write(payload)
        clean_pdf = os.path.join(tmp, "clean.pdf")
        make_pdf(clean_pdf, payload)
        clean_rows = guard.evaluate(clean_pdf, epub, SPEC)
        clean_ok = all(ok for _, ok, _ in clean_rows)
        print(("PASS " if clean_ok else "FAIL ") + "clean-fixture — all checks pass")
        cases.append(clean_ok)
        cases.append(run_case(tmp, "mut-missing-attachment", missing, "embedded-missing"))
        cases.append(run_case(tmp, "mut-hash-mismatch", hash_epub_changed, "hash-mismatch"))
        cases.append(run_case(tmp, "mut-wrong-relationship", wrong_rel, "relationship"))
        cases.append(run_case(tmp, "mut-wrong-subtype", wrong_mime, "subtype"))
        cases.append(run_case(tmp, "mut-missing-description", no_desc, "description"))
        cases.append(run_case(tmp, "mut-not-in-af", not_in_af, "af"))
        print(f"{sum(cases)}/{len(cases)} embedded-reading-copy guard controls passed")
        return 0 if all(cases) else 1


if __name__ == "__main__":
    sys.exit(main())
