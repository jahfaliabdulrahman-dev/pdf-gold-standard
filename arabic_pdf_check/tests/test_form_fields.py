#!/usr/bin/env python3
"""The stage-B form-field rules: synthetic controls for every declared clause.

These are the §1 controls the assignment names, written BEFORE the stage-B
producers were built and before the ten fixtures were measured in stage B:

  · appearance guard: every refusal (symbolic, Type3, empty, stale, comb,
    password, hidden, shaped, reversed, no resource/decode) ⇒ no signal;
  · missing letters: `?`×2 ⇒ no; `?` in `/V` itself ⇒ not counted; U+FFFD
    counts; the appearance carries Arabic ⇒ no; empty appearance ⇒ no;
  · the level: NeedAppearances false ⇒ high, true ⇒ medium;
  · the empty appearance ⇒ ONE info line at level low, never a raise;
  · the unjudged categories are counted, never judged.

The rules live in `arabic_pdf_check/form_field_signals.py` / `form_fields.py`;
this file drives those functions, not a copy. The ten-fixture equivalence and
the unseen-producer sample are measured after the first commit.
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, REPO)

import json  # noqa: E402

import pikepdf  # noqa: E402

from arabic_pdf_check import blind  # noqa: E402
from arabic_pdf_check import form_field_signals as fs  # noqa: E402
from arabic_pdf_check import form_fields as ff  # noqa: E402

passed = 0


def check(name: str, ok: bool, detail: str = "") -> None:
    global passed
    if not ok:
        print(f"FAIL {name} — {detail}")
        raise SystemExit(1)
    passed += 1
    print(f"PASS {name}")


def base_field(**over) -> dict:
    f = {
        "has_arabic": True, "ap_font_kind": "simple", "ap_font_kind_arabic": "simple",
        "join_pairs": 5, "forms": {"declared": {"presentation": 0, "base": 5}},
        "ap_type3": False, "ap_symbolic": False, "comb": False, "hidden": False,
        "password": False, "ap_present": True, "ap_empty": False,
        "resource_missing": False, "decode_path": "ToUnicode", "ap_matches_value": True,
        "glyph_order": "matches", "code_verdict": "unshaped", "ap_kind": "stream",
        "ap_arabic_letters": 4, "ap_marks": 0, "value_marks": 0, "field": 1,
    }
    f.update(over)
    return f


def counts(**over) -> dict:
    c = {"fields_text": 5, "fields_arabic": 4, "fields_separated": 0,
         "fields_missing_letters": 0, "fields_empty_ap": 0, "fields_unjudged": 0,
         "need_appearances": False}
    c.update(over)
    return c


def tu_cmap(mapping: dict) -> str:
    body = "".join(f"<{int(c):02X}> <{ord(u):04X}>\n" for c, u in mapping.items())
    return ("/CIDInit /ProcSet findresource begin\n12 dict begin\nbegincmap\n"
            "/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def\n"
            "/CMapName /Adobe-Identity-UCS def\n/CMapType 2 def\n"
            "1 begincodespacerange\n<00> <FF>\nendcodespacerange\n"
            f"{len(mapping)} beginbfchar\n{body}endbfchar\nendcmap\n"
            "CMapName currentdict /CMap defineresource pop\nend\nend\n")


def make_pdf(path: str, value: str, ap: str, need: bool = False,
             differences=None, tu=None, font_name: str = "Helvetica") -> None:
    pdf = pikepdf.new()
    page = pdf.add_blank_page(page_size=(400, 200))
    font = pdf.make_indirect(pikepdf.Dictionary({
        "/Type": pikepdf.Name("/Font"), "/Subtype": pikepdf.Name("/Type1"),
        "/BaseFont": pikepdf.Name("/" + font_name),
        "/Encoding": pikepdf.Dictionary({
            "/Type": pikepdf.Name("/Encoding"),
            "/BaseEncoding": pikepdf.Name("/WinAnsiEncoding"),
            "/Differences": pikepdf.Array(differences or [128, "/afii57433"]),
        }),
    }))
    if tu:
        font["/ToUnicode"] = pdf.make_stream(tu.encode("latin-1"))
    content = (f"q BT /F1 12 Tf 120 10 Td {ap} Tj ET Q").encode("latin-1")
    ap_stream = pdf.make_stream(content)
    ap_stream["/Type"] = pikepdf.Name("/XObject")
    ap_stream["/Subtype"] = pikepdf.Name("/Form")
    ap_stream["/BBox"] = pikepdf.Array([0, 0, 335, 26])
    ap_stream["/Resources"] = pikepdf.Dictionary({
        "/Font": pikepdf.Dictionary({"/F1": font}),
    })
    widget = pdf.make_indirect(pikepdf.Dictionary({
        "/Type": pikepdf.Name("/Annot"), "/Subtype": pikepdf.Name("/Widget"),
        "/Rect": pikepdf.Array([10, 10, 390, 50]), "/F": 4,
    }))
    field = pdf.make_indirect(pikepdf.Dictionary({
        "/FT": pikepdf.Name("/Tx"), "/T": pikepdf.String("f"),
        "/V": pikepdf.String(value), "/Kids": pikepdf.Array([widget]),
    }))
    widget["/Parent"] = field
    widget["/AP"] = pikepdf.Dictionary({"/N": ap_stream})
    page["/Annots"] = pikepdf.Array([widget])
    pdf.Root["/AcroForm"] = pikepdf.Dictionary({
        "/Fields": pikepdf.Array([field]), "/NeedAppearances": need,
    })
    pdf.save(path)


def main() -> int:
    # ---- appearance guard: the clean field fires; every refusal does not ----
    check("appearance: clean fires", ff.would_fire(base_field()))
    for key, value in (("ap_type3", True), ("ap_symbolic", True), ("comb", True),
                       ("hidden", True), ("password", True), ("ap_present", False),
                       ("ap_empty", True), ("resource_missing", True),
                       ("decode_path", "none"), ("ap_matches_value", False),
                       ("glyph_order", "reversed"), ("code_verdict", "shaped")):
        check(f"appearance: {key} refuses", not ff.would_fire(base_field(**{key: value})))
    check("appearance: no Arabic refuses", not ff.would_fire(base_field(has_arabic=False)))
    check("appearance: type0 Arabic refuses", not ff.would_fire(base_field(ap_font_kind_arabic="type0")))
    check("appearance: two join pairs refuses", not ff.would_fire(base_field(join_pairs=2)))
    check("appearance: presentation form refuses",
          not ff.would_fire(base_field(forms={"declared": {"presentation": 1, "base": 4}})))

    # ---- missing letters: the three declared clauses -----------------------
    m = base_field(ap_arabic_letters=0, ap_marks=5, value_marks=0)
    check("missing: 5 marks beyond value fires", fs.missing_letters_fire(m))
    check("missing: 2 marks does not", not fs.missing_letters_fire(base_field(ap_arabic_letters=0, ap_marks=2)))
    check("missing: marks in /V are subtracted", not fs.missing_letters_fire(
        base_field(ap_arabic_letters=0, ap_marks=5, value_marks=3)))
    check("missing: U+FFFD counts", fs.missing_letters_fire(
        base_field(ap_arabic_letters=0, ap_marks=3, value_marks=0)))
    check("missing: Arabic in appearance does not", not fs.missing_letters_fire(
        base_field(ap_arabic_letters=1, ap_marks=5, value_marks=0)))
    check("missing: empty does not", not fs.missing_letters_fire(
        base_field(ap_arabic_letters=0, ap_marks=5, ap_empty=True)))
    check("missing: non-Arabic value does not", not fs.missing_letters_fire(
        base_field(has_arabic=False, ap_arabic_letters=0, ap_marks=5)))
    check("missing: insufficient is judged here (pypdf shape)", fs.missing_letters_fire(
        base_field(code_verdict="insufficient", ap_arabic_letters=0, ap_marks=5)))
    check("missing: type0 is not judged here", not fs.missing_letters_fire(
        base_field(ap_font_kind_arabic="type0", ap_arabic_letters=0, ap_marks=5)))
    check("missing: symbolic is not judged here", not fs.missing_letters_fire(
        base_field(ap_symbolic=True, ap_arabic_letters=0, ap_marks=5)))
    for key in ("password", "comb", "hidden", "resource_missing"):
        check(f"missing: {key} is not judged here", not fs.missing_letters_fire(
            base_field(ap_arabic_letters=0, ap_marks=5, **{key: True})))

    # ---- level and the two sentences + the empty info ----------------------
    high = fs.signals_for(counts(fields_separated=4))
    check("level: separated high", high["signals"][0]["level"] == "high")
    check("sentence: separated N of M", "4 من 4" in high["signals"][0]["detail"])
    check("sentence: separated saved-appearance wording",
          high["signals"][0]["detail"].startswith("مظهر خانات النموذج المحفوظ يحمل")
          and "فتظهر مقطّعة أو مشوّهة في بعض البرامج" in high["signals"][0]["detail"])
    check("sentence: separated carries the redraw clause",
          "وبعض البرامج تعيد رسمها فتظهر سليمة." in high["signals"][0]["detail"])
    med = fs.signals_for(counts(fields_separated=4, need_appearances=True))
    check("level: separated medium with NeedAppearances", med["signals"][0]["level"] == "medium")
    check("sentence: separated redraw clause in both levels",
          "وبعض البرامج تعيد رسمها فتظهر سليمة." in med["signals"][0]["detail"])
    miss = fs.signals_for(counts(fields_missing_letters=4, need_appearances=False))
    check("level: missing high", miss["signals"][0]["level"] == "high")
    check("sentence: missing N of M", "4 من 4" in miss["signals"][0]["detail"])
    check("sentence: missing saved-appearance wording, no redraw clause",
          miss["signals"][0]["detail"].startswith("مظهر خانات النموذج المحفوظ يُظهر علامات استفهام")
          and "تعيد رسمها" not in miss["signals"][0]["detail"])
    missmed = fs.signals_for(counts(fields_missing_letters=4, need_appearances=True))
    check("level: missing medium with NeedAppearances", missmed["signals"][0]["level"] == "medium")
    check("sentence: missing same wording at medium",
          "تعيد رسمها" not in missmed["signals"][0]["detail"])
    emptyf = fs.signals_for(counts(fields_empty_ap=4))
    check("level: empty is low", emptyf["signals"][0]["level"] == "low")
    check("sentence: empty info", "بلا مظهر محفوظ" in emptyf["signals"][0]["detail"])
    check("empty: never raises the file", emptyf["signals"][0]["level"] != "high")
    none = fs.signals_for(counts())
    check("no counts: no signals", none["signals"] == [])

    # ---- unjudged categories: counted, never judged ------------------------
    check("unjudged: symbolic", fs.unjudged_reason(base_field(ap_symbolic=True)) == "symbolic")
    check("unjudged: type3", fs.unjudged_reason(base_field(ap_type3=True)) == "type3")
    check("unjudged: type0", fs.unjudged_reason(base_field(ap_font_kind_arabic="type0")) == "type0")
    check("unjudged: shaped", fs.unjudged_reason(base_field(code_verdict="shaped")) == "shaped")
    check("unjudged: insufficient", fs.unjudged_reason(base_field(code_verdict="insufficient")) == "insufficient")
    check("unjudged: clean has no reason", fs.unjudged_reason(base_field()) is None)

    # ---- integration: the same rule through a real PDF ---------------------
    tmp = tempfile.mkdtemp(prefix="pr15b-test-")
    p = os.path.join(tmp, "separated.pdf")
    make_pdf(p, "بببب", r"(\310\310\310\310)", differences=[128, "/afii57433"],
             tu=tu_cmap({0xC8: "ب"}))
    r = fs.evaluate(p)
    check("pdf: separated count", r["counts"]["fields_separated"] == 1)
    check("pdf: separated signal high", r["signals"][0]["id"] == "form-field-appearance"
          and r["signals"][0]["level"] == "high")
    r2 = fs.evaluate(p)
    check("pdf: deterministic", r2["counts"] == r["counts"])

    p = os.path.join(tmp, "needtrue.pdf")
    make_pdf(p, "بببب", r"(\310\310\310\310)", need=True, differences=[128, "/afii57433"],
             tu=tu_cmap({0xC8: "ب"}))
    r = fs.evaluate(p)
    check("pdf: NeedAppearances medium", r["signals"][0]["level"] == "medium")

    p = os.path.join(tmp, "missing.pdf")
    make_pdf(p, "بببب", r"(?????)")
    r = fs.evaluate(p)
    check("pdf: missing count", r["counts"]["fields_missing_letters"] == 1)
    check("pdf: missing signal", r["signals"][0]["id"] == "form-field-missing-letters")
    check("pdf: missing high", r["signals"][0]["level"] == "high")

    p = os.path.join(tmp, "empty.pdf")
    make_pdf(p, "بببب", r"()")
    r = fs.evaluate(p)
    check("pdf: empty count", r["counts"]["fields_empty_ap"] == 1)
    check("pdf: empty signal low", r["signals"][0]["id"] == "form-field-empty-appearance"
          and r["signals"][0]["level"] == "low")

    p = os.path.join(tmp, "latin.pdf")
    make_pdf(p, "abcd", r"(abcd)")
    r = fs.evaluate(p)
    check("pdf: latin no signal", r["signals"] == [])
    check("pdf: latin arabic zero", r["counts"]["fields_arabic"] == 0)

    # ---- the judged/unjudged partition: a field judged by EITHER rule is not unjudged ----------------
    pypdf = os.path.join(REPO, "docs", "checker-v0", "measurements", "pr15", "fixtures",
                         "pypdf-true.pdf")
    r = fs.evaluate(pypdf)
    check("partition: pypdf missing counted", r["counts"]["fields_missing_letters"] == 4)
    check("partition: pypdf not also unjudged", r["counts"]["fields_unjudged"] == 0)

    # ---- U+FFFD in the decoded appearance counts, not just in a hand-fed ap_marks --------------------
    p = os.path.join(tmp, "replacement.pdf")
    make_pdf(p, "بببب", r"(\357\277\275\357\277\275\357\277\275)",
             tu=tu_cmap({0xEF: "\uFFFD", 0xBF: "\uFFFD", 0xBD: "\uFFFD"}))
    r = fs.evaluate(p)
    check("missing: decoded U+FFFD counts", r["counts"]["fields_missing_letters"] == 1)
    check("missing: U+FFFD signal", r["signals"][0]["id"] == "form-field-missing-letters")

    # ---- a malformed field tree degrades, it does not refuse the file --------------------------------
    p = os.path.join(tmp, "malformed.pdf")
    make_pdf(p, "بببب", r"(\310\310\310\310)")
    p2 = os.path.join(tmp, "malformed-bad.pdf")
    pdf = pikepdf.open(p)
    pdf.pages[0]["/Annots"][0]["/Rect"] = pikepdf.Array([10, 10, 390, pikepdf.Name("/Nope")])
    pdf.save(p2)
    pdf.close()
    try:
        r = fs.evaluate(p2)
        check("malformed: evaluate is total", True)
    except Exception as exc:  # pragma: no cover - this is the failure the fix removes
        check("malformed: evaluate is total", False, repr(exc))
        raise
    check("malformed: zero counts", r["counts"]["fields_text"] == 0
          and r["counts"]["fields_arabic"] == 0)
    check("malformed: declared note", any("تعذّرت" in n for n in r["notes"]))

    # ---- the blind seam: the report carries the counts, the signal and the not_judged note ----------
    thresholds = json.load(open(os.path.join(REPO, "arabic_pdf_check", "thresholds.json"),
                                encoding="utf-8"))
    rep_mal = blind.check(p2, thresholds)
    check("blind: the form-field note reaches not_judged",
          any("تعذّرت" in s for s in rep_mal["not_judged"]))
    second_form = os.path.join(REPO, "docs", "checker-v0", "measurements", "pr15b", "fixtures",
                               "second-form-filled.pdf")
    rep = blind.check(second_form, thresholds)
    check("seam: the form counts reach the report",
          rep["form_fields"]["fields_separated"] == 2 and rep["form_fields"]["fields_arabic"] == 2)
    check("seam: the signal and its level",
          any(s["id"] == "form-field-appearance" and s["level"] == "high" for s in rep["signals"]))
    check("seam: the evidence carries exactly the seven counts",
          all(set(s["evidence"]) == set(fs.COUNT_KEYS) for s in rep["signals"]
              if s["id"].startswith("form-field")))

    print(f"\nFORM FIELD SYNTHETIC TESTS PASSED — {passed} checks")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
