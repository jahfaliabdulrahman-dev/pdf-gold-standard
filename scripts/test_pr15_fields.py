#!/usr/bin/env python3
"""PR-15 stage A — the field probe's synthetic controls (no real PDF needed).

One positive per declared condition and one negative per exception:
  · a broken simple Arabic appearance (same code per letter in two contexts);
  · a shaped simple appearance (two codes for the same letter in two contexts);
  · a Latin field; a `join_pairs == 2` field; a presentation-form field;
  · a Type0 field; no AcroForm; no AP; a stale AP; `NeedAppearances` true.
The probe is a MEASUREMENT tool; these tests pin what it reports, not the
checker's signal.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

import pikepdf

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "scripts"))

import pr15_fields  # noqa: E402
import pr15_collect  # noqa: E402
import pr15_verdicts  # noqa: E402
import human_review  # noqa: E402

FAILS = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f" — {detail}" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


def simple_font(pdf, differences, to_unicode=None, flags=32):
    """A TrueType simple font with /Differences names (no font program needed).

    flags=32 is non-symbolic: the /Differences names carry the meaning, as in
    A-chrome. flags=4 is symbolic: the code is font-specific, the guard's
    separate case. The test suite must be able to tell which guard fired.
    """
    font = pikepdf.Dictionary({
        "/Type": pikepdf.Name("/Font"), "/Subtype": pikepdf.Name("/TrueType"),
        "/BaseFont": pikepdf.Name("/TestArabic"),
        "/FirstChar": 128, "/LastChar": 255,
        "/Widths": pikepdf.Array([500] * (255 - 128 + 1)),
        "/Encoding": pikepdf.Dictionary({
            "/Type": pikepdf.Name("/Encoding"),
            "/BaseEncoding": pikepdf.Name("/WinAnsiEncoding"),
            "/Differences": pikepdf.Array(differences),
        }),
        "/FontDescriptor": pikepdf.Dictionary({
            "/Type": pikepdf.Name("/FontDescriptor"), "/FontName": pikepdf.Name("/TestArabic"),
            "/Flags": flags, "/FontBBox": pikepdf.Array([0, -200, 1000, 800]),
            "/ItalicAngle": 0, "/Ascent": 800, "/Descent": -200, "/CapHeight": 700,
            "/StemV": 80,
        }),
    })
    if to_unicode is not None:
        font["/ToUnicode"] = to_unicode if isinstance(to_unicode, pikepdf.Object) else pdf.make_indirect(to_unicode)
    return pdf.make_indirect(font)


def tu_cmap(mapping):
    body = ["/CIDInit /ProcSet findresource begin", "12 dict begin", "begincmap",
            "/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def",
            "/CMapName /Test-UCS def", "/CMapType 2 def",
            "1 begincodespacerange", "<00> <FF>", "endcodespacerange",
            f"{len(mapping)} beginbfchar"]
    for code, text in mapping.items():
        body.append(f"<{code:02X}> <{''.join(f'{ord(c):04X}' for c in text)}>")
    body += ["endbfchar", "endcmap", "CMapName currentdict /CMap defineresource pop",
             "end", "end"]
    return "\n".join(body).encode()


def type0_font(pdf):
    cid = pdf.make_indirect(pikepdf.Dictionary({
        "/Type": pikepdf.Name("/Font"), "/Subtype": pikepdf.Name("/CIDFontType2"),
        "/BaseFont": pikepdf.Name("/TestCID"),
        "/CIDSystemInfo": pikepdf.Dictionary({"/Registry": pikepdf.String("Adobe"),
                                              "/Ordering": pikepdf.String("Identity"),
                                              "/Supplement": 0}),
        "/DW": 1000,
    }))
    tu = pdf.make_indirect(pdf.make_stream(tu_cmap({0x01: "ب", 0x02: "ن", 0x03: "ت"})))
    return pdf.make_indirect(pikepdf.Dictionary({
        "/Type": pikepdf.Name("/Font"), "/Subtype": pikepdf.Name("/Type0"),
        "/BaseFont": pikepdf.Name("/TestCID"), "/Encoding": pikepdf.Name("/Identity-H"),
        "/DescendantFonts": pikepdf.Array([cid]), "/ToUnicode": tu,
    }))


def make_pdf(path, value, codes, need=False, with_form=True, ap=True,
             font="simple", differences=None, tu=None, stale=None,
             cm=None, font_flags=32, matrix=None):
    pdf = pikepdf.new()
    page = pdf.add_blank_page(page_size=(400, 200))
    if not with_form:
        pdf.save(path)
        return
    if font == "type0":
        f = type0_font(pdf)
        raw = b"".join(int(c).to_bytes(2, "big") for c in codes)
        content = (b"/Tx BMC\nq\nBT\n0 0 0 rg\n120 10 Td\n/F1 12 Tf\n<"
                   + raw.hex().encode() + b"> Tj\nET\nQ\nEMC\n")
    else:
        f = simple_font(pdf, differences or [128, "/afii57433"], tu, flags=font_flags)
        parts = []
        for i, code in enumerate(codes):
            if i:
                parts.append(b"-6 0 Td\n")
            parts.append(b"(" + bytes([code]) + b") Tj\n")
        content = b"/Tx BMC\nq\n"
        if cm:
            content += cm.encode("ascii") + b" cm\n"
        content += (b"BT\n0 0 0 rg\n120 10 Td\n/F1 12 Tf\n"
                    + b"".join(parts) + b"ET\nQ\nEMC\n")
    ap_stream = pdf.make_stream(content)
    ap_stream["/Type"] = pikepdf.Name("/XObject")
    ap_stream["/Subtype"] = pikepdf.Name("/Form")
    ap_stream["/BBox"] = pikepdf.Array([0, 0, 335, 26])
    if matrix:
        ap_stream["/Matrix"] = pikepdf.Array(matrix)
    ap_stream["/Resources"] = pikepdf.Dictionary({
        "/Font": pikepdf.Dictionary({"/F1": f}),
    })
    widget = pdf.make_indirect(pikepdf.Dictionary({
        "/Type": pikepdf.Name("/Annot"), "/Subtype": pikepdf.Name("/Widget"),
        "/Rect": pikepdf.Array([10, 10, 390, 50]), "/F": 4,
    }))
    field = pdf.make_indirect(pikepdf.Dictionary({
        "/FT": pikepdf.Name("/Tx"), "/T": pikepdf.String("f"),
        "/V": pikepdf.String(stale if stale is not None else value),
        "/Kids": pikepdf.Array([widget]),
    }))
    widget["/Parent"] = field
    if ap:
        widget["/AP"] = pikepdf.Dictionary({"/N": ap_stream})
    page["/Annots"] = pikepdf.Array([widget])
    pdf.Root["/AcroForm"] = pikepdf.Dictionary({
        "/Fields": pikepdf.Array([field]), "/NeedAppearances": need,
    })
    pdf.save(path)


def field(path):
    record = pr15_fields.probe(path, allow_text=True)
    return record, (record.get("fields") or [None])[0]


def main() -> int:
    tmp = tempfile.mkdtemp(prefix="pr15-test-")
    # A: broken simple — same code for ب in initial and medial positions.
    p = os.path.join(tmp, "broken.pdf")
    # "بب" in two contexts: first initial-ish, second medial-ish; the probe
    # does not need a real word, only two codes for the same letter.
    make_pdf(p, "ببن", [0xC8, 0xC8, 0xE4],
             differences=[128, "/Euro", "/afii57433", "/afii57415", "/afii57416",
                          "/afii57421", "/afii57423", "/afii57425", "/afii57427",
                          "/afii57444", "/afii57445", "/afii57446", "/afii57470"],
             tu=tu_cmap({0xC8: "ب", 0xE4: "ن"}))
    rec, f = field(p)
    check("broken: has_arabic", f and f["has_arabic"])
    check("broken: simple", f and f["ap_font_kind_arabic"] == "simple")
    check("broken: join_pairs 2", f and f["join_pairs"] == 2)
    check("broken: code_by_letter sees one code", f and f["code_verdict"] == "unshaped")
    check("broken: no presentation forms", f and f["forms"]["declared"].get("presentation", 0) == 0)

    # B2: shaped simple — the SAME letter in initial and medial positions uses
    # two different codes. The declared rule still fires (forms.declared is 0
    # because ToUnicode returns the base letter); `code_verdict` is the
    # glyph-level witness that the appearance is shaped. This is the FP hole.
    p = os.path.join(tmp, "shaped.pdf")
    make_pdf(p, "بببب", [0xC8, 0xC9, 0xC8, 0xC9],
             differences=[128, "/Euro"],
             tu=tu_cmap({0xC8: "ب", 0xC9: "ب"}))
    rec, f = field(p)
    check("shaped: code verdict", f and f["code_verdict"] == "shaped")
    check("shaped: non-symbolic (so code_verdict is the guard)", f and f["ap_symbolic"] is False)
    check("shaped: raw rule fires", f and pr15_fields.would_fire(f, guarded=False))
    check("shaped: guarded refuses", f and not pr15_fields.would_fire(f, guarded=True))
    check("shaped: rule_inputs literal/raw/guarded",
          f and f["rule_inputs"]["would_fire_literal"] is True
          and f["rule_inputs"]["would_fire_raw"] is True
          and f["rule_inputs"]["would_fire_guarded"] is False)

    # B3: a genuinely broken simple appearance with join_pairs >= 3. Positive
    # control for the declared/raw/guarded rule (the shaped fixture is not one).
    p = os.path.join(tmp, "broken3.pdf")
    make_pdf(p, "بببب", [0xC8, 0xC8, 0xC8, 0xC8],
             differences=[128, "/Euro"], tu=tu_cmap({0xC8: "ب"}))
    rec, f = field(p)
    check("broken3: join_pairs 3", f and f["join_pairs"] == 3)
    check("broken3: literal fires", f and pr15_fields.literal_fire(f))
    check("broken3: raw fires", f and pr15_fields.raw_fire(f))
    check("broken3: guarded fires", f and pr15_fields.would_fire(f))
    check("broken3: ap_forms presentation 0",
          f and f["ap_forms"]["declared"]["presentation"] == 0)

    # B4: pypdf-like — the AP's font is simple but draws no Arabic (?????).
    # The literal rule fires because ap_font_kind is simple; raw/guarded do not
    # because the font that draws Arabic is `none`. This is the separating case.
    p = os.path.join(tmp, "pypdflike.pdf")
    make_pdf(p, "بببب", [0x3F, 0x3F, 0x3F, 0x3F],
             differences=[128, "/Euro"], tu=tu_cmap({0x3F: "?"}))
    rec, f = field(p)
    check("pypdflike: literal fires", f and pr15_fields.literal_fire(f))
    check("pypdflike: raw silent", f and not pr15_fields.raw_fire(f))
    check("pypdflike: guarded silent", f and not pr15_fields.would_fire(f))

    # B5: symbolic font (flags=4) — the guard must refuse it on its own.
    p = os.path.join(tmp, "symbolic.pdf")
    make_pdf(p, "بببب", [0xC8, 0xC8, 0xC8, 0xC8], font_flags=4,
             differences=[128, "/Euro"], tu=tu_cmap({0xC8: "ب"}))
    rec, f = field(p)
    check("symbolic: ap_symbolic", f and f["ap_symbolic"] is True)
    check("symbolic: raw fires", f and pr15_fields.raw_fire(f))
    check("symbolic: guarded refuses", f and not pr15_fields.would_fire(f))

    # B6: a flip CTM — the AP's letters are in reverse x-order. The guarded
    # rule must not call this "separated"; the eye would call it "reversed".
    p = os.path.join(tmp, "reversed.pdf")
    make_pdf(p, "بنبن", [0xC8, 0xE4, 0xC8, 0xE4], cm="-1 0 0 1 400 0",
             differences=[128, "/Euro"], tu=tu_cmap({0xC8: "ب", 0xE4: "ن"}))
    rec, f = field(p)
    check("reversed: glyph_order", f and f["glyph_order"] == "reversed")
    check("reversed: ap_matches false", f and f["ap_matches_value"] is False)
    check("reversed: literal/raw fire",
          f and pr15_fields.literal_fire(f) and pr15_fields.raw_fire(f))
    check("reversed: guarded refuses", f and not pr15_fields.would_fire(f))

    # B7: same Arabic letters, different digit — the full /V must mismatch.
    p = os.path.join(tmp, "mixeddigit.pdf")
    make_pdf(p, "بببب2", [0xC8, 0xC8, 0xC8, 0xC8, 0x32], stale="بببب1",
             differences=[128, "/Euro"], tu=tu_cmap({0xC8: "ب", 0x32: "2"}))
    rec, f = field(p)
    check("mixeddigit: match false", f and f["ap_matches_value"] is False)
    check("mixeddigit: raw fires", f and pr15_fields.raw_fire(f))
    check("mixeddigit: guarded refuses", f and not pr15_fields.would_fire(f))

    # B8: the top-level AP /Matrix flips x — the same flip as the cm test,
    # but in the stream dictionary, where some producers put it.
    p = os.path.join(tmp, "matrix.pdf")
    make_pdf(p, "بنبن", [0xC8, 0xE4, 0xC8, 0xE4],
             tu=tu_cmap({0xC8: "ب", 0xE4: "ن"}), matrix=[-1, 0, 0, 1, 400, 0])
    rec, f = field(p)
    check("matrix: glyph_order reversed", f and f["glyph_order"] == "reversed")
    check("matrix: guarded refuses", f and not pr15_fields.would_fire(f))

    # B: presentation form in the appearance → no signal.
    p = os.path.join(tmp, "forms.pdf")
    make_pdf(p, "ببب", [0x80],
             differences=[128, "/uniFEFB"],
             tu=tu_cmap({0x80: "\uFEFB"}))
    rec, f = field(p)
    check("presentation: declared form", f and f["forms"]["declared"].get("presentation", 0) >= 1)
    check("presentation: no fire", f and not pr15_fields.would_fire(f))

    # C: Latin.
    p = os.path.join(tmp, "latin.pdf")
    make_pdf(p, "Abdullah", [ord(c) for c in "Abdullah"],
             differences=[128, "/Euro"],
             tu=tu_cmap({ord(c): c for c in "Abdullah"}))
    rec, f = field(p)
    check("latin: no Arabic", f and not f["has_arabic"])
    check("latin: no fire", f and not pr15_fields.would_fire(f))

    # D: Type0 → unjudged, no fire.
    p = os.path.join(tmp, "type0.pdf")
    make_pdf(p, "بنت", [1, 2, 3], font="type0")
    rec, f = field(p)
    check("type0: kind", f and f["ap_font_kind_arabic"] == "type0")
    check("type0: no fire", f and not pr15_fields.would_fire(f))
    check("type0: counted", rec["summary"]["fields_unjudged_type0"] == 1)

    # E: no AcroForm.
    p = os.path.join(tmp, "noform.pdf")
    make_pdf(p, "", [], with_form=False)
    rec, _ = field(p)
    check("noform: no AcroForm", rec.get("acroform") is False)
    check("noform: no fields", rec.get("summary", {}).get("fields_text") == 0)

    # F: no AP.
    p = os.path.join(tmp, "noap.pdf")
    make_pdf(p, "عبدالله", [0xDA, 0xC8], ap=False,
             differences=[128, "/Euro", "/afii57433", "/afii57416"],
             tu=tu_cmap({0xDA: "ع", 0xC8: "ب"}))
    rec, f = field(p)
    check("noap: ap absent", f and not f["ap_present"])
    check("noap: kind none", f and f["ap_font_kind_arabic"] == "none")
    check("noap: no fire", f and not pr15_fields.would_fire(f))

    # G: NeedAppearances true.
    p = os.path.join(tmp, "need.pdf")
    make_pdf(p, "بب", [0xC8, 0xC8], need=True,
             differences=[128, "/Euro", "/afii57416"], tu=tu_cmap({0xC8: "ب"}))
    rec, f = field(p)
    check("need: true", rec.get("need_appearances") is True)
    check("need: per field", f and f["need_appearances"] is True)

    # H: stale AP — /V says محمد, AP draws عبدالله.
    p = os.path.join(tmp, "stale.pdf")
    make_pdf(p, "محمد", [0xDA, 0xC8], stale="عبدالله",
             differences=[128, "/Euro", "/afii57433", "/afii57416"],
             tu=tu_cmap({0xDA: "ع", 0xC8: "ب"}))
    rec, f = field(p)
    check("stale: mismatch", f and f["ap_matches_value"] is False)
    check("stale: guarded no fire", f and not pr15_fields.would_fire(f, guarded=True))

    # I: joining direction.
    check("join_pairs: با", pr15_fields.join_pairs("با")[0] == 1)
    check("join_pairs: اب", pr15_fields.join_pairs("اب")[0] == 0)
    check("join_pairs: بب", pr15_fields.join_pairs("بب")[0] == 1)

    # J: data file pinned.
    import hashlib
    got = hashlib.sha256(open(pr15_fields.DATA, "rb").read()).hexdigest()
    check("data sha256 pinned", got == pr15_fields.DATA_SHA256, got)

    # K: stage boundary — the shipped checker must not import the probe.
    from pathlib import Path
    checker_src = Path(REPO) / "arabic_pdf_check"
    hits = [str(p) for p in checker_src.rglob("*.py")
            if "pr15_fields" in p.read_text(encoding="utf-8")]
    check("stage: checker does not import the probe", not hits, ", ".join(hits))

    # L: the committed evidence artifacts are the generator's, not a hand copy.
    M = os.path.join(REPO, "docs", "checker-v0", "measurements", "pr15")
    evidence = json.load(open(os.path.join(M, "fields.json"), encoding="utf-8"))
    labels = {f.get("label") for f in evidence.get("files", [])}
    check("evidence: labels", {"A-chrome", "Preview", "LibreOffice", "C-ours-flat"} <= labels)
    check("evidence: command", str(evidence.get("command", "")).startswith("env -u PYTHONPATH"))
    check("evidence: rule_inputs",
          all("rule_inputs" in fld for f in evidence.get("files", [])
              for fld in (f.get("fields") or [])))
    check("evidence: ap_forms presentation",
          all("presentation" in fld.get("ap_forms", {}).get("declared", {})
              for f in evidence.get("files", [])
              for fld in (f.get("fields") or [])))
    eye = json.load(open(os.path.join(M, "eye-verdicts.json"), encoding="utf-8"))
    eye_fields = json.load(open(os.path.join(M, "eye", "fields.json"), encoding="utf-8"))
    live = {label: hashlib.sha256(open(os.path.join(M, "fixtures", name), "rb").read()).hexdigest()
            for label, name in pr15_collect.LABELS}
    check("evidence: fields live sha",
          all(f.get("sha256") == live.get(f.get("label")) for f in evidence.get("files", [])))
    check("evidence: eye live sha",
          all(f.get("sha256") == live.get(f.get("label")) for f in eye_fields.get("files", [])))
    check("evidence: verdicts live sha",
          all(f.get("source_sha256") == live.get(f.get("label")) for f in eye.get("files", [])))
    gen = os.path.join(tmp, "fields-gen.json")
    subprocess.run([sys.executable, pr15_collect.__file__, "--out", gen],
                   check=True, capture_output=True, text=True)
    generated = json.load(open(gen, encoding="utf-8"))
    check("evidence: generator cmp", generated == evidence)
    check("evidence: labels set",
          {f["label"] for f in evidence.get("files", [])} ==
          {label for label, _ in pr15_collect.LABELS})
    check("evidence: eye labels set",
          {f["label"] for f in eye.get("files", [])} ==
          {label for label, _ in pr15_collect.LABELS})
    check("evidence: eye pair set",
          {(f["label"], x["field"]) for f in evidence.get("files", []) for x in f.get("fields", [])}
          == {(e["label"], x["field"]) for e in eye.get("files", []) for x in e.get("fields", [])})
    all_fields = [x for file in evidence.get("files", []) for x in file.get("fields", [])]
    canonical = [f.get("field") for f in all_fields
                 if (f.get("rule_inputs") or {}).get("would_fire_literal") != pr15_fields.literal_fire(f)
                 or (f.get("rule_inputs") or {}).get("would_fire_raw") != pr15_fields.raw_fire(f)
                 or (f.get("rule_inputs") or {}).get("would_fire_guarded") != pr15_fields.would_fire(f)]
    check("evidence: rule_inputs canonical", not canonical)
    bad_summary = []
    for file in evidence.get("files", []):
        fields = file.get("fields", [])
        summ = file.get("summary") or {}
        if summ.get("fields_broken_literal") != sum(1 for f in fields if pr15_fields.literal_fire(f)):
            bad_summary.append(file.get("label"))
        if summ.get("fields_broken_guarded") != sum(1 for f in fields if pr15_fields.would_fire(f)):
            bad_summary.append(file.get("label"))
    check("evidence: summary canonical", not bad_summary)
    check("evidence: field-level rule_inputs",
          all("rule_inputs" in f and "has_arabic" in f for f in all_fields))
    bad_views = []
    for f in all_fields:
        for view in ("declared", "by_name", "positional"):
            for key in ("presentation", "base", "other", "joining", "isolated", "ligature"):
                if (f.get("ap_forms", {}).get(view, {}).get(key) or 0) != \
                   int((f.get("forms", {}).get(view) or {}).get(key, 0)):
                    bad_views.append((f.get("field"), view, key))
    check("evidence: ap_forms derived from forms", not bad_views)
    raw_bad = [file.get("label") for file in evidence.get("files", [])
               if (file.get("summary") or {}).get("fields_broken")
               != sum(1 for f in file.get("fields", []) if pr15_fields.raw_fire(f))]
    check("evidence: raw summary canonical", not raw_bad)
    mut = os.path.join(tmp, "mut.pdf")
    with open(os.path.join(M, "fixtures", "A-rebuilt.pdf"), "rb") as src, open(mut, "wb") as dst:
        dst.write(src.read() + b"\0")
    check("evidence: mutation control",
          hashlib.sha256(open(mut, "rb").read()).hexdigest() != live["A-rebuilt"])

    # The install gate itself: consistent, stale, accepted, and an unread field.
    fields_path = os.path.join(M, "fields.json")
    verdicts_path = os.path.join(M, "eye-verdicts.json")
    good = os.path.join(tmp, "eye-good.json")
    shutil.copyfile(verdicts_path, good)
    proc = subprocess.run([sys.executable, pr15_verdicts.__file__,
                           "--verdicts", good, "--fields", fields_path],
                          capture_output=True, text=True)
    check("verdicts: consistent 0", proc.returncode == 0)
    stale = os.path.join(tmp, "eye-stale.json")
    stale_data = json.load(open(good, encoding="utf-8"))
    stale_data["files"][0]["source_sha256"] = "0" * 64
    with open(stale, "w", encoding="utf-8") as fh:
        json.dump(stale_data, fh)
    proc = subprocess.run([sys.executable, pr15_verdicts.__file__,
                           "--verdicts", stale, "--fields", fields_path],
                          capture_output=True, text=True)
    check("verdicts: stale 1", proc.returncode == 1)
    proc = subprocess.run([sys.executable, pr15_verdicts.__file__,
                           "--verdicts", stale, "--fields", fields_path,
                           "--accept-eye"], capture_output=True, text=True)
    check("verdicts: accept 0", proc.returncode == 0)
    sha_map = {f["label"]: f["sha256"] for f in json.load(open(fields_path, encoding="utf-8"))["files"]}
    check("verdicts: accepted sha",
          all(f["source_sha256"] == sha_map[f["label"]]
              for f in json.load(open(stale, encoding="utf-8"))["files"]))
    extra = os.path.join(tmp, "fields-extra.json")
    extra_data = json.load(open(fields_path, encoding="utf-8"))
    extra_data["files"].append({"label": "NEW-unread", "sha256": "0" * 64})
    with open(extra, "w", encoding="utf-8") as fh:
        json.dump(extra_data, fh)
    proc = subprocess.run([sys.executable, pr15_verdicts.__file__,
                           "--verdicts", good, "--fields", extra],
                          capture_output=True, text=True)
    check("verdicts: unread field refused", proc.returncode == 1)
    orphan = os.path.join(tmp, "eye-orphan.json")
    orphan_data = json.load(open(good, encoding="utf-8"))
    orphan_data["files"].append({"label": "NEW-verdict", "fields": []})
    with open(orphan, "w", encoding="utf-8") as fh:
        json.dump(orphan_data, fh)
    proc = subprocess.run([sys.executable, pr15_verdicts.__file__,
                           "--verdicts", orphan, "--fields", fields_path],
                          capture_output=True, text=True)
    check("verdicts: orphan verdict refused", proc.returncode == 1)
    short = os.path.join(tmp, "eye-short.json")
    short_data = json.load(open(good, encoding="utf-8"))
    short_data["files"][0]["fields"] = short_data["files"][0]["fields"][:-1]
    with open(short, "w", encoding="utf-8") as fh:
        json.dump(short_data, fh)
    proc = subprocess.run([sys.executable, pr15_verdicts.__file__,
                           "--verdicts", short, "--fields", fields_path],
                          capture_output=True, text=True)
    check("verdicts: missing field refused", proc.returncode == 1)

    # A refused render must not write (the default --out is the committed page).
    stale_human = os.path.join(tmp, "eye-stale-human.json")
    stale_human_data = json.load(open(good, encoding="utf-8"))
    stale_human_data["files"][0]["source_sha256"] = "0" * 64
    with open(stale_human, "w", encoding="utf-8") as fh:
        json.dump(stale_human_data, fh)
    stale_html = os.path.join(tmp, "human-stale.html")
    proc = subprocess.run([sys.executable, human_review.__file__,
                           "--fields", fields_path, "--eye", stale_human,
                           "--population", os.path.join(M, "population.json"),
                           "--base", M, "--out", stale_html],
                          capture_output=True, text=True)
    check("human: stale refuses without writing",
          proc.returncode == 1 and not os.path.exists(stale_html))
    proc = subprocess.run([sys.executable, human_review.__file__,
                           "--fields", fields_path, "--eye", stale_human,
                           "--population", os.path.join(M, "population.json"),
                           "--base", M, "--out", stale_html, "--allow-stale"],
                          capture_output=True, text=True)
    check("human: allow-stale writes", proc.returncode == 0 and os.path.exists(stale_html))

    print()
    if FAILS:
        print(f"PR15 FIELD TESTS FAILED — {FAILS}")
        return 1
    print("PR15 FIELD TESTS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
