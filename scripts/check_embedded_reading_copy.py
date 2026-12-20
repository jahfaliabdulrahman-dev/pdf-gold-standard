#!/usr/bin/env python3
"""Guard: the EPUB embedded in a built PDF is the published reading copy, byte for byte.

It reads the PDF with pikepdf (the same library the producer used), extracts the /EmbeddedFiles
entry programmatically, and compares its sha256 with the EPUB file that the release publishes.
It also checks the structure the reviewer requires:

  * /EmbeddedFiles entry is present under the name declared by the spec (`READING_COPY_EMBED`)
  * /AF lists the same Filespec object, with /AFRelationship /Alternative
  * the embedded file stream /Subtype is `/application/epub+zip`
  * the Filespec carries an Arabic /Desc
  * sha256(embedded bytes) == sha256(published EPUB file)

Exit 0 only when every check passes; every failure is named on stdout.
"""
import argparse
import hashlib
import importlib
import os
import sys

import pikepdf

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

CHECKS = ("embedded-missing", "hash-mismatch", "relationship", "subtype", "description", "af")


def load_spec(name):
    return importlib.import_module(name)


def evaluate(pdf_path, epub_path, spec):
    """Return list of (check_name, ok, detail) rows; every row is measured, never defaulted."""
    rows = []

    def add(name, ok, detail=""):
        rows.append((name, bool(ok), detail))

    embed = getattr(spec, "READING_COPY_EMBED", None)
    if not embed:
        add("embedded-missing", False, f"{spec.__name__} declares no READING_COPY_EMBED")
        return rows
    name = embed["name"]
    if not os.path.isfile(epub_path):
        add("embedded-missing", False, f"published EPUB not found: {epub_path}")
        return rows
    published = open(epub_path, "rb").read()
    published_sha = hashlib.sha256(published).hexdigest()
    with pikepdf.open(pdf_path) as pdf:
        if name not in pdf.attachments:
            add("embedded-missing", False, f"{name} is not in /EmbeddedFiles: {sorted(pdf.attachments)}")
            return rows
        spec_obj = pdf.attachments[name]
        try:
            embedded = spec_obj.get_file().read_bytes()
        except Exception as exc:  # noqa: BLE001
            add("embedded-missing", False, f"{name}: extraction failed: {exc}")
            return rows
        embedded_sha = hashlib.sha256(embedded).hexdigest()
        add("embedded-missing", bool(embedded), f"{name}: {len(embedded)} bytes extracted")
        add("hash-mismatch", embedded_sha == published_sha,
            f"embedded {embedded_sha[:12]} vs published {published_sha[:12]}")
        role = str(spec_obj.obj.get("/AFRelationship", ""))
        add("relationship", role == "/Alternative", f"/AFRelationship {role or 'missing'}")
        try:
            subtype = str(spec_obj.obj["/EF"]["/F"].get("/Subtype", ""))
        except Exception:  # noqa: BLE001
            subtype = ""
        add("subtype", subtype == "/application/epub+zip", f"/Subtype {subtype or 'missing'}")
        desc = str(spec_obj.obj.get("/Desc", "") or "")
        has_arabic = any("\u0600" <= ch <= "\u06ff" for ch in desc)
        add("description", bool(desc.strip()) and has_arabic, f"/Desc {desc[:40]!r}")
        af = pdf.Root.get("/AF")
        af_objs = {a.objgen for a in af if hasattr(a, "objgen")} if isinstance(af, pikepdf.Array) else set()
        add("af", spec_obj.obj.objgen in af_objs, f"listed in catalog /AF ({len(af_objs)} objects)")
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf", required=True)
    parser.add_argument("--epub", required=True)
    parser.add_argument("--spec", default=os.environ.get("PDF_SPEC", "nav_spec"))
    args = parser.parse_args()
    spec = load_spec(args.spec)
    rows = evaluate(args.pdf, args.epub, spec)
    failed = [name for name, ok, _ in rows if not ok]
    for name, ok, detail in rows:
        print(("PASS " if ok else "FAIL ") + name + (f" — {detail}" if detail else ""))
    if failed:
        print("EMBEDDED-READING-COPY FAILED — " + ", ".join(failed))
        return 1
    print("PASS embedded-reading-copy — embedded bytes == published EPUB, /Alternative, epub+zip, Arabic /Desc")
    return 0


if __name__ == "__main__":
    sys.exit(main())
