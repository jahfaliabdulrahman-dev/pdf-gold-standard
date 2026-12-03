#!/usr/bin/env python3
"""The `letter-reversal` rule: three reversed words make a reader signal, and a zero it did not earn does not.

The rule is declared in `docs/checker-v0/SPEC.md` and in `blind.letter_reversal_evidence`, BEFORE the
population was measured. These checks drive the same function the report calls — not a copy of it — with the
five shapes the assignment names, plus the two the code must refuse:

  · three reversed words  ⇒ fires
  · two                   ⇒ does not
  · palindromes only      ⇒ nothing judged, `null`, no signal
  · a reader that read nothing ⇒ no row, `null`, no signal
  · `words_judged == 0` with a stale count ⇒ still no signal (vacuity is not a zero)

and the deduplication shape: when `visual-order` already fires for the same reader, the numbers attach to it
and no second finding is created. That branch is exercised here because it does NOT occur on any of the 161
measured files (every standalone firing is inside the five SDK samples, which already carry `visual-order`).

The threshold is read from the manifest, never typed: a literal here would be a second registry free to drift.
"""
import json
import os
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, REPO)

from arabic_pdf_check import blind                                              # noqa: E402

with open(os.path.join(REPO, "arabic_pdf_check", "thresholds.json"), encoding="utf-8") as _fh:
    TH = json.load(_fh)["values"]

passed = 0


def check(name: str, condition: bool, detail: str = "") -> None:
    global passed
    if not condition:
        print(f"FAIL {name} — {detail}")
        raise SystemExit(1)
    passed += 1
    print(f"PASS {name}")


def must(ev: dict | None) -> dict:
    """The evidence or a hard failure — a test that reads through a `None` proves nothing about the else branch."""
    if ev is None:
        raise SystemExit("FAIL the signal did not fire where the rule says it must")
    return ev


def row(reversed_words: int, judged: int, *, palindrome: int = 0, ambiguous: int = 0,
        anagram: int = 0, ratio: float | None = None) -> dict:
    """One reader's slice of `partial_reversal.evaluate`'s output — the shape the report actually receives."""
    return {"letter_reversed": reversed_words, "words_judged": judged,
            "ratio": ratio if ratio is not None else (round(reversed_words / judged, 6) if judged else None),
            "counts": {"same": max(judged - reversed_words, 0), "letter-reversed": reversed_words,
                       "other": 0, "unmatched": 0, "palindrome": palindrome,
                       "ambiguous": ambiguous, "anagram": anagram}}


def main() -> int:
    floor = TH["letter_reversal_min"]["value"]

    # ---- the declared floor ----------------------------------------------------------------
    check("the floor is the declared 3 and lives in the manifest", floor == 3, str(floor))
    check("the manifest says where the number came from",
          "PR-13" in TH["letter_reversal_min"].get("source", ""),
          TH["letter_reversal_min"].get("source", "")[:120])

    # ---- 1. three reversed words fire ------------------------------------------------------
    three = must(blind.letter_reversal_evidence(row(3, 40), floor))
    check("three reversed words fire", three["letter_reversed"] == 3, str(three))
    check("the evidence is numbers only",
          set(three) == {"words_judged", "letter_reversed", "ratio", "threshold", "excluded"},
          str(sorted(three)))
    check("the exclusions are counted and named, not judged",
          three["excluded"] == {"palindrome": 0, "ambiguous": 0, "anagram": 0}, str(three["excluded"]))
    check("the sentence names the two numbers and nothing else",
          blind.letter_reversal_sentence(three) ==
          "هذا البرنامج يقلب حروف بعض الكلمات عند النسخ: 3 من 40 كلمة",
          blind.letter_reversal_sentence(three))

    # ---- 2. two do not --------------------------------------------------------------------
    check("two reversed words do not fire", blind.letter_reversal_evidence(row(2, 40), floor) is None,
          str(blind.letter_reversal_evidence(row(2, 40), floor)))

    # ---- 3. palindromes only: nothing judged, nothing claimed ------------------------------
    only_palindromes = blind.letter_reversal_evidence(row(0, 0, palindrome=7), floor)
    check("palindromes only: no signal", only_palindromes is None, str(only_palindromes))
    check("palindromes are counted in the evidence when the signal does fire",
          must(blind.letter_reversal_evidence(row(5, 30, palindrome=2), floor))["excluded"]["palindrome"] == 2,
          str(blind.letter_reversal_evidence(row(5, 30, palindrome=2), floor)))

    # ---- 4. a reader that read nothing ----------------------------------------------------
    check("no row at all: no signal", blind.letter_reversal_evidence(None, floor) is None, "None")
    check("a reader without runs is not a clean reader either",
          blind.letter_reversal_evidence({"words_judged": 0, "letter_reversed": 0, "ratio": None}, floor)
          is None, "fired")

    # ---- 5. vacuity is not a zero ----------------------------------------------------------
    check("a stale count with nothing judged does not fire",
          blind.letter_reversal_evidence(row(9, 0), floor) is None, "fired on words_judged = 0")
    check("a null ratio is carried through, never replaced by 0.0",
          blind.letter_reversal_evidence({"words_judged": 0, "letter_reversed": 5, "ratio": None}, floor)
          is None, "converted a null into a claim")

    # ---- 6. pdfminer never enters -----------------------------------------------------------
    check("pdfminer is excluded by name, in one place",
          "pdfminer" in blind.REVERSAL_EXCLUDED, str(blind.REVERSAL_EXCLUDED))

    # ---- 7. the five measured samples, from the numbers the checker produced ----------------
    for label, reversed_words, judged in (("zatca-09", 78, 105), ("zatca-11", 67, 88),
                                          ("zatca-12", 84, 119), ("zatca-13", 84, 119),
                                          ("zatca-14", 84, 110)):
        ev = must(blind.letter_reversal_evidence(row(reversed_words, judged), floor))
        check(f"{label} carries the signal", ev["letter_reversed"] == reversed_words, str(ev))
    for label in ("zatca-01", "zatca-10", "zatca-16"):
        check(f"{label} does not (nothing reversed)", blind.letter_reversal_evidence(row(0, 120), floor) is None,
              "fired on a clean reading")

    # ---- 8. the FINDING shape the report emits, against the shipped schema -------------------------------
    # No file among the 161 produces this branch (every firing sits inside a file that already carries
    # `visual-order`), so the report path is exercised here with the same `_finding` and the same schema a
    # customer's report is validated against — a claim the product makes must be a shape the contract accepts.
    import jsonschema
    from arabic_pdf_check import markdown

    _version = blind.SCHEMA_VERSION.split("/")[-1]
    schema = json.load(open(os.path.join(REPO, "arabic_pdf_check", "schema",
                                        f"report.v{_version}.json"), encoding="utf-8"))
    signal_schema = schema["$defs"]["signal"]
    finding = blind._finding("letter-reversal", "high", "reader", "medium",
                             "the machine sentence", **three)
    jsonschema.validate(finding, signal_schema)
    check(f"the finding validates against report.v{_version}'s signal contract",
          finding["evidence"]["words_judged"] == 40, str(finding["evidence"]))
    check("the customer's sentence is Arabic and names both numbers",
          markdown._statement(finding) == "هذا البرنامج يقلب حروف بعض الكلمات عند النسخ: 3 من 40 كلمة",
          markdown._statement(finding))
    for missing in ("words_judged", "letter_reversed", "ratio", "threshold", "excluded"):
        broken = {**finding, "evidence": {k: v for k, v in finding["evidence"].items() if k != missing}}
        try:
            jsonschema.validate(broken, signal_schema)
        except jsonschema.ValidationError:
            check(f"evidence without {missing} is refused by the contract", True)
        else:
            check(f"evidence without {missing} is refused by the contract", False, "accepted")

    # ---- 9. WHOSE defect: the file, or the program (round 2, declared before the round was measured) -----
    five = ["pdfium", "pdfjs", "mupdf", "poppler", "pdfkit"]
    check("every judge carries it ⇒ the file",
          blind.letter_reversal_attribution(five, five, False)["cause"] == "file",
          str(blind.letter_reversal_attribution(five, five, False)))
    two = blind.letter_reversal_attribution(five, ["pdfium", "pdfjs"], False)
    check("two of five ⇒ the program, with the counts published",
          two["cause"] == "reader" and two["readers_judged"] == 5 and two["readers_carrying"] == 2, str(two))
    one = blind.letter_reversal_attribution(["pdfium"], ["pdfium"], False)
    check("one judge only ⇒ the program (fewer than two is not a jury)",
          one["cause"] == "reader" and one["readers_judged"] == 1, str(one))
    check("pdfminer alone is not a judge at all",
          blind.letter_reversal_attribution([], [], False)["cause"] == "reader"
          and blind.letter_reversal_attribution([], [], False)["readers_judged"] == 0)
    check("a visual-order sentence already on the file wins (rule 5, no second sentence)",
          blind.letter_reversal_attribution(five, five, True)["cause"] == "reader")
    shrunken = blind.letter_reversal_attribution(five[:4], five[:4], False, complete=False)
    check("a shrunken jury cannot convict the file: absence is not agreement",
          shrunken["cause"] == "reader" and "withheld_from_file_level" in shrunken, str(shrunken))
    check("the same four readers WITH a complete jury do convict it",
          blind.letter_reversal_attribution(five[:4], five[:4], False, complete=True)["cause"] == "file")

    # the two sentences are different claims and must not be swapped
    check("the file sentence blames the file", "الملف نفسه" in blind.letter_reversal_file_sentence(three)
          and "البرنامج" not in blind.letter_reversal_file_sentence(three),
          blind.letter_reversal_file_sentence(three))
    check("the reader sentence blames the program", "هذا البرنامج" in blind.letter_reversal_sentence(three)
          and "الملف" not in blind.letter_reversal_sentence(three), blind.letter_reversal_sentence(three))
    file_finding = blind._finding("letter-reversal", "low", "file", "medium", "machine", **three,
                                  readers_judged=5, readers_carrying=5)
    jsonschema.validate(file_finding, signal_schema)
    check("the file finding validates and prints the file sentence",
          markdown._statement(file_finding) == blind.letter_reversal_file_sentence(three),
          markdown._statement(file_finding))
    check("a `low` finding cannot raise a file level (the arithmetic the no-move rule rests on)",
          blind._top([file_finding]) == "low" and blind._confidence([file_finding]) == "medium",
          f"{blind._top([file_finding])}/{blind._confidence([file_finding])}")

    # ---- 10. the copy-order table carries the numbers, and a dash where nobody judged ----------------
    no_numbers = blind._copy_order({"pdfium": {"score": 0.61, "visual": True}}, 0.30, {})
    with_numbers = blind._copy_order({"pdfium": {"score": 0.61, "visual": True}}, 0.30, {},
                                     reversals={"pdfium": {"words_judged": 105, "letter_reversed": 78}})
    report = {"copy_order": with_numbers}
    line = [ln for ln in markdown._copy_order_section(report) if ln.startswith("| PDFium")]
    check("the row prints «N of M word»", bool(line) and "78 من 105 كلمة" in line[0], str(line))
    dash = [ln for ln in markdown._copy_order_section({"copy_order": no_numbers}) if ln.startswith("| PDFium")]
    check("a reader nobody judged prints a dash, never a zero", bool(dash) and "—" in dash[0], str(dash))
    print(f"\n{passed} checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
