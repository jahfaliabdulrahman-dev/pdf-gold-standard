"""The blind mode: what a file says about itself, with no source text to compare against.

Every number here is either deterministic (a count of characters or of codes drawn without a Unicode
value) or comes from a detector that is measured and cited:
  · ToUnicode coverage  — `conformance.checks.mcid_text.scan`, per font (ISO 32000-1 §14.8.2.4.2;
    Matterhorn 10-001, 31-027…31-030);
  · orientation         — `conformance.checks.visual_order` (arafix, MIT; UAX #9 and W3C alreq §3.2);
  · numeral rules       — the gate's own `structure.persian_digits` / `structure.mixed_numbers`;
  · reader disagreement — the deterministic case only: a page a reader returns empty while two or more
    readers read it. The metric form (`content_f1` with a threshold) was measured on the clean set and
    refused — the clean minimum is 0.0, so no threshold separates (measurements/thresholds.json).

What it does NOT do: no percentage, no PASS, no OCR, no judgement of the drawn glyphs — only of the text
layer and of what the readers make of it. The risk is reported at two levels, and they are different claims:
`risk.file` is about the document, `risk.readers.<name>` is about copying from that tool. A reader's known
limit never raises `risk.file` — that is the assignment's «تُعلَن ولا تُحسب على الملف», as code.
"""
import os
import re

from conformance import certificate as cert_mod
from conformance import reference
from conformance import readers
from conformance.checks import lexical, mcid_text, metrics, partial_reversal, structure, visual_order
from conformance.checks import segment_order
from . import form_field_signals
from conformance.checks.metrics import arabic_count, pf_count, pf_share
from conformance.hashing import sha256_file
from conformance.readers import GEOMETRY_READER, MATRIX, available, declared, isolate, limitations

LEVELS = {"low": 0, "medium": 1, "high": 2}
CONFIDENCE = {"low": 0, "medium": 1, "high": 2}
ARABIC = metrics.ARABIC

#: The report contract this module emits — ONE source: the schema file name, its `const`, and the tests all read
#: it from here. `/2` (PR-12) because `/1` was edited in place 18 times, including a CHANGE OF MEANING for
#: `line` (a number inside the band -> `band*100+run`, PR-8) and again (`*1000`, PR-11) while `const` stayed
#: `/1`: a consumer that pinned `/1` could not tell the two apart. Nothing in this repo consumed a `/1` report
#: and no release tag contains the checker, so `/1` is retired rather than re-published (SPEC, 12-cleanup).
SCHEMA_VERSION = "arabic-pdf-check/3"


class Refused(RuntimeError):
    """A file the checker will not judge: encrypted, empty, or not a readable PDF."""


def _preflight(pdf_path: str) -> None:
    """Classify a refusal BEFORE a reader touches the file.

    `pikepdf` is the one parser: an owner-password-only PDF opens without a password and is readable, so it
    is not refused; a user-password PDF raises `PasswordError`, and a corrupt/zero-page file is named. A
    traceback from a C reader is not a refusal — it is a tool failure, and it is reported as one line.
    """
    import pikepdf
    try:
        with pikepdf.open(pdf_path) as pdf:
            if len(pdf.pages) == 0:
                raise Refused("no pages")
    except Refused:
        raise
    except pikepdf.PasswordError:
        raise Refused("encrypted (password required)") from None
    except Exception:
        raise Refused("unreadable PDF") from None


# A file-level verdict is an accusation about somebody's document, so it needs a real jury: a majority of the
# readers that voted AND at least this many of them. Measured 2026-11-26 on the shipped Linux install (three
# readers, no `mupdf` extra): the ZATCA set gained a file-level `visual-order` on 5 documents that the five-reader
# jury does not convict — two voters, one of them `pdfminer`, which also rates the CLEAN base file `high`. Dropping
# the readers that disagreed turned their absence into a vote. With this floor the three-reader install makes no
# file-level claim at all and says so; four readers (Linux + the extra) reach the same verdicts as five.
FILE_CLAIM_MIN_VOTERS = 4
# The signals whose ACCUSATION is a majority vote (as opposed to a fact the file itself carries, like
# `no-text-layer` or `numerals-persian`). Only these can be withdrawn when the jury is too small: the facts keep
# their level on any jury, the votes do not.
# `visual-order` is NOT here, and not because it was quiet: it is a property of the READER'S COPY, not of the
# file (the same file is reversed in pdfium, pdf.js and pdfminer and logical in poppler and Preview). A majority
# vote on it produced a verdict that moved when only the JURY changed — +5 ZATCA invoices between juries, −14
# owner files between juries — while the file stayed byte-identical. So it no longer produces a file cause and
# never raises `risk.file`; it is reported as a permanent table (`copy_order`), one row per reader.
_MAJORITY_SIGNALS = ("lexical-validity", "lam-alef-transposition")
# `tounicode-gaps` is deliberately NOT here. A composite font with no `/ToUnicode`, a code mapped to U+0000,
# U+FFFD or a PUA, a drawn `.notdef` — those are facts the FILE carries, whatever jury is installed; hiding them
# because three readers happened to vote would hide the one defect a silent layer is actually made of. What the
# vote decides is only whether the GAP IS RECOVERED (the downgrade), and that grant is withheld when the jury is
# short: below the floor the verdict keeps its unrecovered level.


def majority_needed(voters: int) -> int | None:
    """A majority of the readers that actually vote — `None` when fewer than two can.

    The assignment's item 1 (`len(lexical_passing) >= need`) and item 5 («الأغلبية تُحسب على القرّاء الذين
    قرؤوا») replace the earlier declared-matrix rule: the two-reader test (both failing ⇒ high) cannot be met
    by a fixed 3 of 5. A majority of one is not a majority.

    This is the RECOVERY rule, and it stays a majority of whoever voted: saying «these readers recover the text»
    is a statement about the readers that ran. A file-level ACCUSATION needs more — see `FILE_CLAIM_MIN_VOTERS`
    and the jury gate in `check`, because dropping readers must not turn their absence into a vote.
    """
    return voters // 2 + 1 if voters >= 2 else None


def recovery_state(judged: dict, lexical_th: float) -> tuple[bool | None, str, int | None, list[str], list[str]]:
    """(recovered, label, need, passing, failing) — the assignment's item 1, with a split as `None`.

    `True` only when a majority of the judgeable readers passes; `False` only when a majority fails; a split
    (or fewer than two voters) is `None`, and `None` never lowers the ToUnicode gap. This is the function the
    two-reader test drives directly; `check` has no second copy of the rule.
    """
    passing = sorted(name for name, v in judged.items() if v["ratio"] >= lexical_th)
    failing = sorted(name for name, v in judged.items() if v["ratio"] < lexical_th)
    need = majority_needed(len(judged))
    if need is None:
        return None, "no-voters", need, passing, failing
    if len(passing) >= need:
        return True, "recovered", need, passing, failing
    if len(failing) >= need:
        return False, "failed", need, passing, failing
    return None, "split", need, passing, failing


def lam_alef_majority(judged: dict, rate: float, min_runs: int) -> tuple[dict[str, float], dict[str, float], int | None]:
    """(all rates, the readers at or above `rate`, the majority needed) — the rule, one copy.

    Everything is returned because the report needs all three: «N of M judged readers» is a different claim
    from «N of N», and a reader's own rate decides whether its single transposition is a near-miss or the
    finding itself. Only a reading with at least `min_runs` Arabic runs is judged. `check` and
    `test_lam_alef_signal` call this function; a second copy of the arithmetic would let the test certify a
    rule the report does not run.
    """
    rates = {n: v["lam_alef"] / v["runs"] * 1000.0 for n, v in judged.items() if v["runs"] >= min_runs}
    over = {n: r for n, r in rates.items() if r >= rate}
    return rates, over, majority_needed(len(rates))


#: The reference probe itself. Its reading is the geometry the others are judged against, and it reverses every
#: Arabic word by construction — judging it would be judging the reference.
REVERSAL_EXCLUDED = ("pdfminer",)


def letter_reversal_evidence(row: dict | None, threshold: int) -> dict | None:
    """The numbers behind one reader's `letter-reversal`, or None when it must not fire.

    THE RULE, declared before any population was measured (PR-14):
      · a reader carries the signal when `letter_reversed >= threshold`, and `threshold` is
        `letter_reversal_min` from the manifest — 3, a number PR-13 declared before measuring. No RATIO
        floor: three reversed words in a long invoice are a real defect on copy, and a ratio hides them.
      · the judgement is PR-13's four-class classifier unchanged: `words_judged = same + letter-reversed`,
        and the three exclusions (palindrome, ambiguous, and the reported `anagram` bucket) are COUNTED and
        never judged.
      · VACUITY IS NOT A ZERO. A reader that returned no run, or a file whose segments all failed to pair,
        has `words_judged == 0`; it carries NO signal and its ratio is `null`. A zero it did not earn would
        lower every derived threshold and hide the next regression.
      · pdfminer never enters: it is the geometry probe itself and reverses every Arabic word by
        construction, so judging it would be judging the reference.
      · DEDUPLICATION: when the same reader already has a `visual-order` finding on the same file, these
        numbers are attached INSIDE that finding as evidence and no second finding and no second sentence
        are added — the customer reads one sentence about one defect.
    The evidence is numbers only: no word text, no page position.
    """
    if not row:
        return None
    judged = row.get("words_judged") or 0
    reversed_words = row.get("letter_reversed") or 0
    if judged == 0 or reversed_words < threshold:
        return None
    counts = row.get("counts") or {}
    return {"words_judged": judged, "letter_reversed": reversed_words,
            "ratio": row.get("ratio"), "threshold": threshold,
            "excluded": {name: counts.get(name, 0) for name in ("palindrome", "ambiguous", "anagram")}}


def letter_reversal_sentence(numbers: dict) -> str:
    """The customer's Arabic sentence — one line, no page, no word: N of M words come out letter-reversed."""
    return (f"هذا البرنامج يقلب حروف بعض الكلمات عند النسخ: {numbers['letter_reversed']} من "
            f"{numbers['words_judged']} كلمة")


def letter_reversal_file_sentence(numbers: dict) -> str:
    """The same claim when EVERY judged reader reverses it: then the file is what is wrong, not the program.

    The numbers are the worst reader's (largest `letter_reversed`, ties broken by the larger denominator), and
    that choice is declared here rather than made after seeing which reader it lands on.
    """
    return (f"الملف نفسه يُخرج حروف بعض الكلمات مقلوبة عند النسخ في كل البرامج: {numbers['letter_reversed']} "
            f"من {numbers['words_judged']} كلمة")


def letter_reversal_attribution(judged: list[str], carriers: list[str], sentenced: bool,
                                complete: bool = True) -> dict:
    """Whose defect is it — the file's or the program's? A pure function, so the rule is testable without a PDF.

    THE RULE, declared before this round was measured:
      · `judged` is every reader that judged words (pdfminer excluded by name; `words_judged == 0` is not a
        judge). `carriers` is those whose count reached the threshold.
      · EVERY judge carrying it, and at least two, means the same words come out reversed in every program ⇒
        the file's defect, ONE sentence at file level, and the per-reader findings collapse into it.
      · Anything less — one reader of five, or a single judge — is that program's defect, and the sentence
        names the program. `sentenced` says a real reader already carries a `visual-order` sentence on this
        file; then rule 5 wins and the numbers stay evidence, never a second sentence.
      · `complete` is the jury: a FILE-level claim needs every reader installed. The same file is measured
        `cause: file` on a machine that has pdfkit and `cause: reader` on one that does not, because a reader
        that is ABSENT is not a reader that agreed — and turning absence into a vote is the accuracy paradox
        this repository refused in PR-6. On a shrunken jury the claim is withheld and says so, exactly like
        `_MAJORITY_SIGNALS` does.
    """
    if len(judged) >= 2 and sorted(judged) == sorted(carriers) and not sentenced and complete:
        return {"cause": "file"}
    out = {"cause": "reader", "readers_judged": len(judged), "readers_carrying": len(carriers)}
    if not complete:
        out["withheld_from_file_level"] = "a reader is not installed on this machine: absence is not agreement"
    return out


def visual_orders(texts: dict, th: dict) -> dict:
    """arafix's diagnosis per reader, with the manifest's thresholds PASSED (not assumed)."""
    thresholds = {"visual_order": th["visual_order"]["value"],
                  "presentation_forms": th["presentation_forms"]["value"],
                  "min_arabic_chars": th["min_arabic_chars"]["value"]}
    return {name: visual_order.inspect(text, thresholds) for name, text in texts.items()}


def _copy_order(orders: dict, threshold: float, missing: dict, reversals: dict | None = None) -> dict:
    """{'rows', 'reversed', 'logical', 'inconclusive', 'missing'} — what the copy looks like, per reader.

    `reversed` and `logical` are the two ends; a score between the two thresholds is `inconclusive`, which is a
    real answer and not a quiet `logical`. The Arabic names are NOT here: this is data, and the report's words
    live in `markdown.py` (`READER_AR`), so a renamed reader cannot leave two spellings behind.
    """
    reversals = reversals or {}
    rows = []
    for name, got in orders.items():
        score = got.get("score")
        if got.get("visual"):
            order = "reversed"
        elif score is not None and score <= -float(threshold):
            order = "logical"
        else:
            order = "inconclusive"
        # WORDS, beside the line: the table's question is «does my employee paste garbage?», and the order
        # column answers it for the line while these two answer it for the words inside it. `None` is «not
        # judged» and prints as a dash — a zero the reader did not earn is the accuracy paradox in a cell.
        nums = reversals.get(name)
        rows.append({"reader": name, "order": order, "score": score,
                     "confidence": got.get("confidence"),
                     "words_judged": (nums or {}).get("words_judged"),
                     "letters_reversed": (nums or {}).get("letter_reversed")})
    return {
        "rows": rows,
        "reversed": [r["reader"] for r in rows if r["order"] == "reversed"],
        "logical": [r["reader"] for r in rows if r["order"] == "logical"],
        "inconclusive": [r["reader"] for r in rows if r["order"] == "inconclusive"],
        # A reader that is not installed is not a reader that read logically: it is named so the table never
        # looks complete when it is not.
        "missing": {n: why_class(w) for n, w in missing.items()},
        "threshold": float(threshold),
        "note": ("the copied text keeps the order this reader stores; a reversed copy is a property of the "
                 "reader, not a defect of the file"),
    }


def empty_pages_for(pages: dict, names) -> dict:
    """{reader: [pages it returns empty while two or more others read]} — no threshold, a fact."""
    out = {}
    for name in names:
        gaps = []
        for i, page in enumerate(pages.get(name) or []):
            if ARABIC.search(page or ""):
                continue
            others = sum(1 for other in names if other != name and i < len(pages.get(other) or [])
                         and ARABIC.search(pages[other][i] or ""))
            if others >= 2:
                gaps.append(i + 1)
        out[name] = gaps
    return out


def _finding(sid: str, level: str, cause: str, confidence: str, detail: str, **evidence) -> dict:
    return {"id": sid, "level": level, "cause": cause, "confidence": confidence,
            "detail": detail, "evidence": evidence}


def _top(signals: list[dict]) -> str:
    if not signals:
        return "low"
    return max((s["level"] for s in signals), key=lambda lv: LEVELS[lv])


def _confidence(signals: list[dict]) -> str:
    """The weakest confidence among the signals that decided the level — never an average."""
    if not signals:
        return "medium"                      # absence of evidence is not evidence of absence
    top = _top(signals)
    return min((s["confidence"] for s in signals if s["level"] == top), key=lambda c: CONFIDENCE[c])


def _examples(text: str, pages: list[str], limit: int = 5, predicate=None) -> list[dict]:
    """Up to `limit` bounded lines; a page number is measured by finding the line in that reader's page.

    A line longer than 80 characters is CUT, not skipped: the long broken line is exactly the evidence a
    reader of the report needs, and skipping it can leave a signal with no example at all. The page is found
    with the RAW line (the page text carries whatever the reader returned), and the excerpt is the sanitized
    one: no control character, no bidi override, no reverse-line mark.
    """
    out = []
    for line in (text or "").splitlines():
        raw = (line or "").strip()
        if not raw:
            continue
        if predicate and not predicate(raw):
            continue
        page = next((i + 1 for i, p in enumerate(pages) if raw in (p or "")), None)
        shown = reference.sanitize_line(raw)[:80]
        if not shown:
            continue
        out.append({"page": page, "text": shown})
        if len(out) >= limit:
            break
    return out


def _font_signals(scan: dict, gap_high: float = 0.01,
                  recovered: bool | None = None,
                  recovered_by_font: dict[str, bool] | None = None) -> tuple[list[dict], list[dict]]:
    """(file signals, font rows for the report) — the RULE lives in `conformance.checks.structure.font_verdicts`.

    This function only shapes the verdicts into the report: the same per-font decision the certificate's
    `tounicode-coverage` check uses, with the measured share as its threshold. A second copy here would let
    the report and the certificate disagree about one font.
    """
    signals, rows = [], []
    # A diagnosis, not a certificate: a gap between words (a bullet, a tab) is a warning, and a gap inside a
    # word is the finding. The certificate gate calls the same rule with `inside_words_only=False`.
    for v in structure.font_verdicts(scan, gap_high, inside_words_only=True, recovered=recovered,
                                     recovered_by_font=recovered_by_font):
        rows.append({"font": v["key"], "family": v["family"], "subtype": v["subtype"],
                     "embedded": v["embedded"], "tounicode": v["tounicode"],
                     "two_byte": v["two_byte"], "codes": v["codes"],
                     "encoding": v["encoding"], "missing_in_word": v["missing_in_word"],
                     "missing_examples": v["missing_examples"], "symbol": v["symbol"],
                     "missing_unicode": v["missing_unicode"], "notdef": v["notdef"],
                     "pua": v["pua"], "replacement": v["replacement"],
                     "zero_value": v["zero_value"], "bom": v["bom"], "note": v["note"],
                     "unparsable": bool(v.get("unparsable")), "capped": int(v.get("capped") or 0),
                     "width_mismatch": bool(v.get("width_mismatch")), "status": v.get("status")})
        if v["level"]:
            signals.append(_finding(
                "tounicode-unparsable" if (v.get("status") in ("unparsable", "capped")
                                           or v.get("unparsable") or v.get("capped"))
                else "tounicode-gaps",
                v["level"], "file", "high",
                f"{v['name']} ({v['subtype']}): " + "; ".join(v["problems"] or v["warnings"]),
                font=v["key"], codes=v["codes"], missing_unicode=v["missing_unicode"],
                notdef=v["notdef"], pua=v["pua"], replacement=v["replacement"],
                zero_value=v["zero_value"], bom=v["bom"], threshold=gap_high))
    return signals, rows


def why_class(why) -> str:
    """The failure CLASS only, never the exception text — one definition, in `conformance.readers`."""
    return readers.why_class(why)


def why_reason(why) -> str:
    """A one-line reason with absolute paths replaced by `<path>` — one definition, in `conformance.readers`.

    The class alone answers "did it hang or crash?" with nothing; the assignment asks for `reader-failed`
    «مع السبب بسطر», and a report may name a timeout without leaking the home directory.
    """
    return readers.why_reason(why)


def geometry_reference(pdf_path: str, ok: dict) -> tuple[list[dict] | None, str | None]:
    """(per-page reference, why it is absent) — glyph positions from ONE reader, never a vote.

    `segment-order` is judged against where the glyphs are, so the reference comes from the one installed
    reader that DRAWS its characters (pdfminer.six, MIT, a core dependency). It is a REFERENCE, not a voter:
    its own text order is never read (it returns Arabic letter-reversed), only its boxes. A failure here is
    named — the signal goes silent with that reason instead of falling back to a majority.
    """
    if GEOMETRY_READER not in ok:
        return None, f"{GEOMETRY_READER} did not read this file"
    try:
        boxes = isolate.boxes(GEOMETRY_READER, pdf_path)
    except Exception as exc:                       # noqa: BLE001 — a named silence, never a crash
        reason = why_reason(exc)
        return None, f"{why_class(exc)}" + (f": {reason}" if reason else "")
    try:
        reference = segment_order.reference_pages(boxes)
    except Exception as exc:                       # noqa: BLE001
        return None, f"ReferenceFailed: {why_class(exc)}"
    if not any(page.get("segments") or page.get("islands") or page.get("page_ar")
               or page.get("ltr_pieces") or page.get("short_pieces") for page in reference):
        rotated = sum(1 for page in reference if page.get("rotate"))
        return None, (f"{rotated} rotated page(s)" if rotated else "no Arabic glyph positions")
    return reference, None


def check(pdf_path: str, thresholds: dict, lexicon_path: str = lexical.SHIPPED_DATA) -> dict:
    # ABSOLUTE before anything touches it. Every reader runs in a child process started with `cwd=REPO`
    # (`readers/isolate.py`), so `check invoice.pdf` from the customer's own directory had four readers open
    # `REPO/invoice.pdf`, fail, and the surviving one accuse a clean file — the first command a customer types.
    pdf_path = os.path.abspath(pdf_path)
    _preflight(pdf_path)
    ok, missing = available()
    if not ok:
        raise RuntimeError("no reader is available — a report with no reader is not a report")

    texts, pages, page_unsupported, failed = {}, {}, [], {}
    for name in list(ok):
        try:
            got_pages, text = isolate.read(name, pdf_path)
            if got_pages is None:
                # A reader that cannot name its pages still has text; its examples carry `page: null`, and
                # the report names it. Folding this to an empty page list would report zero characters.
                page_unsupported.append(name)
                pages[name] = []
                texts[name] = text
            else:
                pages[name] = got_pages
                # ONE extraction per reader: the text is the pages joined, so an example's page and the
                # metrics cannot come from two readings. `test_pages.py` proves the join equals `text()`.
                texts[name] = "\n".join(got_pages)
        except Exception as exc:
            # A crash, an abort or a timeout inside a reader is a fact about this file's parser-hostility.
            # It must not take the report down, and it must not disappear: the file is not clean. The reason
            # is kept beside the class (sanitized) so "timed out after 120s" is not flattened to "ReaderFailed".
            reason = why_reason(exc)
            failed[name] = f"{why_class(exc)}: {reason}" if reason else why_class(exc)
            del ok[name]
    if not ok:
        raise RuntimeError("every reader failed on this file — a report with no reading is not a report")
    scan = mcid_text.scan(pdf_path)
    file_text = "\n".join(scan["text"].values())

    # ---- file-level signals -------------------------------------------------------------------
    th = thresholds["values"]
    lexical_th = th["lexical_validity"]["value"]
    lexical_min_runs = th["lexical_min_runs"]["value"]
    lexicon = lexical.lexicon(lexicon_path)
    # `segment-order` is judged by the page, not by a jury: one reference from glyph positions, and each
    # reader compared with it alone. `geometry_why` is the reason the reference is absent, printed in
    # `not_judged` — a silent signal with no reason would read as «nothing reversed».
    geometry, geometry_why = geometry_reference(pdf_path, ok)
    seg_findings, seg_stats = segment_order.evaluate({n: texts[n] for n in ok}, lexicon, geometry, pages)
    # `letter-reversal` reads the SAME reference and the same page views as `segment-order` — one probe, and one
    # reason for its absence. It is computed here, once, so no second `geometry_reference` call can produce a
    # second reference; `partial_reversal.evaluate` requires the reference (no default) and reports «absent»
    # when it is missing, exactly as `segment_order.evaluate` does.
    reversal_rows, _reversal_stats = partial_reversal.evaluate({n: texts[n] for n in ok}, lexicon,
                                                               geometry, pages)
    lex = {name: lexical.validity(text, lexicon) for name, text in texts.items()}
    # A short reading is not judged: 20 runs is the declared floor, below it a report about words is not
    # about this file. The map-recovery question is answered only by the readers that can judge words.
    judged = {name: v for name, v in lex.items() if v["runs"] >= lexical_min_runs}
    recovered, recovery, need_lex, lexical_passing, lexical_failing = recovery_state(judged, lexical_th)
    text_fonts = [k for k, row in scan["fonts"].items() if row.get("codes")]
    recovered_by_font = ({text_fonts[0]: recovered}
                         if len(text_fonts) == 1 and recovered is not None else None)
    # The recovery DOWNGRADE is a vote outcome («a majority of readers still produce the word»), so it is granted
    # only by a jury that could carry a file claim. Below the floor the gap keeps its unrecovered level: the fact
    # is not withheld, the leniency is.
    jury_now = len(ok) >= FILE_CLAIM_MIN_VOTERS
    file_signals, font_rows = _font_signals(scan, th["tounicode_gap_ratio"]["value"],
                                            recovered=recovered if jury_now else None,
                                            recovered_by_font=recovered_by_font if jury_now else None)
    # A reader that crashed or timed out is a fact about this file's parser-hostility: the file is not clean.
    # The signal is medium, and the majority is computed after the reader is dropped (and says so).
    for name, why in sorted(failed.items()):
        file_signals.append(_finding(
            "reader-failure", "medium", "file", "high",
            f"{name} failed on this file ({why}); the majority was computed after dropping it",
            reader=name, reason=why))
    file_arabic = arabic_count(file_text)
    forms = pf_count(file_text)
    # The share is computed by the same function the measurement derives the threshold with.
    if pf_share(file_text) > th["presentation_forms"]["value"]:
        file_signals.append(_finding(
            "presentation-forms", "high", "file", "high",
            f"{forms} presentation-form character(s) in the text layer of {file_arabic + forms} Arabic "
            f"character(s) — a reader that trusts the CMap shows a glyph name, not a letter",
            forms=forms, arabic=file_arabic + forms, threshold=th["presentation_forms"]["value"]))
    persian = structure.persian_digits(file_text)
    if persian:
        file_signals.append(_finding(
            "numerals-persian", "high", "file", "high",
            f"{len(persian)} Persian digit(s) (U+06F0–U+06F9) in the layer — an Arabic file uses ٠-٩ or 0-9",
            digits=len(persian)))
    mixed = structure.mixed_numbers(file_text)
    if mixed:
        file_signals.append(_finding(
            "numerals-mixed", "medium", "file", "high",
            f"{len(mixed)} number(s) mix digit systems: " + ", ".join(mixed[:4]), numbers=mixed[:4]))

    all_empty = not any(metrics.N(t) for t in texts.values())
    if all_empty:
        file_signals.append(_finding("no-text-layer", "high", "file", "high",
                                     "every reader returned no text — the file has no copyable layer "
                                     "(a scan is the usual cause; OCR is out of scope)"))
    elif file_arabic + forms < th["min_arabic_chars"]["value"]:
        # The threshold is the DECLARED one, read from the manifest: below it a report about Arabic copy is
        # not about this file. Presentation forms count as Arabic here — a layer of only forms is still Arabic
        # and has its own signal; counting it as "no text" would double-report one defect.
        file_signals.append(_finding(
            "no-text-layer", "low", "file", "medium",
            f"the layer carries {file_arabic + forms} Arabic character(s) of {len(metrics.N(file_text))} "
            f"— below the declared {th['min_arabic_chars']['value']}; is this an Arabic document?",
            arabic=file_arabic + forms, threshold=th["min_arabic_chars"]["value"]))

    # ---- form-field signals (PR-15b) ------------------------------------------------------------
    # The field rules are file facts, not a reader vote: they read the saved /AP and /V.
    ff = form_field_signals.evaluate(pdf_path)
    for _sig in ff["signals"]:
        file_signals.append(_finding(
            _sig["id"], _sig["level"], "file", _sig["confidence"], _sig["detail"],
            **_sig["evidence"]))

    # ---- per-reader signals --------------------------------------------------------------------
    orders = visual_orders(texts, th)
    visual_readers = [n for n, o in orders.items() if o["visual"]]
    need_visual = majority_needed(len(ok))
    # The rows are built ONCE, from the measurement, and every surface (JSON, Markdown, tests) reads them — a
    # second derivation of "who reversed" is how one page starts disagreeing with another.
    # The words, per reader, beside the line: `None` where the reader was not judged (pdfminer, or nothing
    # read), so the table can print a dash instead of a zero it did not earn.
    _reversals = {n: {"words_judged": r.get("words_judged"), "letter_reversed": r.get("letter_reversed")}
                  for n, r in (reversal_rows or {}).items() if n not in REVERSAL_EXCLUDED}
    copy_order = _copy_order(orders, th["visual_order"]["value"], missing, reversals=_reversals)
    # Lexical validity: the words themselves. A majority of the readers that can judge words is a file
    # finding; one failing reader is that reader's risk and never the file's.
    lexical_file_high = need_lex is not None and len(lexical_failing) >= need_lex
    if lexical_file_high:
        shown = ", ".join(f"{n} {judged[n]['known']} of {judged[n]['runs']}" for n in lexical_failing[:5])
        file_signals.append(_finding(
            "lexical-validity", "high", "file", "high",
            f"{len(lexical_failing)} of {len(judged)} judged readers return Arabic runs that are not Arabic "
            f"words ({shown}; a run counts as a word when it is in the lexicon, or when one prefix and at most "
            f"one pronoun are stripped and the rest is in it) — the letters are shaped, the words do not exist",
            readers=lexical_failing,
            counts={n: {"runs": judged[n]["runs"], "known": judged[n]["known"]} for n in lexical_failing},
            threshold=lexical_th, min_runs=lexical_min_runs))
    # Lam-alef: a doubled alef is orthographically impossible («اال»), so the measure is a DENSITY, not a
    # count — the clean population's only hit is `report.pdf` quoting the defect itself («األتمتة», 1 of 1140
    # runs = 0.88/1000), while the calibration lesson measures 43.0–43.7/1000 in three readers. The shipped
    # value is the geometric midpoint of those two measured bounds (measurements/lam-alef-separation.json), and
    # the rate is judged only on a reading with enough runs for a rate to mean anything.
    lam_rates, lam_over, need_lam = lam_alef_majority(judged, th["lam_alef_rate_per_1000"]["value"],
                                                      th["lam_alef_min_runs"]["value"])
    if need_lam is not None and len(lam_over) >= need_lam:
        file_signals.append(_finding(
            "lam-alef-transposition", "medium", "file", "high",
            f"{len(lam_over)} of {len(lam_rates)} judged readers carry a lam-alef transposition density at or "
            f"above {th['lam_alef_rate_per_1000']['value']} per 1000 Arabic runs ("
            + ", ".join(f"{n} {r:.1f}" for n, r in sorted(lam_over.items()))
            + ") — a doubled alef is orthographically impossible: the words are shaped and the letters are "
              "transposed",
            readers=sorted(lam_over), rates={n: round(r, 2) for n, r in sorted(lam_over.items())},
            judged=len(lam_rates),
            counts={n: judged[n]["lam_alef"] for n in lam_over},
            runs={n: judged[n]["runs"] for n in lam_over},
            threshold=th["lam_alef_rate_per_1000"]["value"],
            min_runs=th["lam_alef_min_runs"]["value"]))
    # Reader disagreement: ONLY the deterministic form ships. The metric form (`content_f1` between
    # readers) was measured on the clean set and REFUSED: single-word and digit-only corpus cases reach 0.0
    # between clean readers (docs/checker-v0/measurements/clean.json), so no threshold above zero separates
    # a clean file from a broken one. What remains is a fact with no threshold: a page this reader returns
    # empty while two or more readers read it.
    reader_signals, examples = {}, {}
    # readers whose numbers must fire as a finding (not as evidence under `visual-order`), filled in the loop
    reversal_carriers: dict[str, dict] = {}
    reversal_dedup: set[str] = set()
    gaps_by_reader = empty_pages_for(pages, list(ok))
    for name, text in texts.items():
        signals = []
        order = orders[name]
        seg = seg_findings.get(name) or []
        if len(seg) >= th["segment_order_min"]["value"]:
            # Prefer the island example when the file has one: `seg` appends runs first, so `seg[0]` would
            # quote a run even when the new key is the finding the owner asked about.
            sample = next((p for p in seg if p.get("scope") == segment_order.SCOPE_ISLAND), seg[0])
            # `display` is the reader's words with presentation forms folded to base letters and marks stripped
            # — the report says «كما يعرضها القارئ», because it is not a byte-for-byte quote: a reader that
            # returned U+FExx or a tashkeel is shown in its letters, not its codepoints.
            shown = reference.sanitize_line(" ".join(sample["display"]))[:80]
            # The threshold is unchanged (`segment_order_min`, on the TOTAL positions). `scope` names the
            # example's kind and `scope_counts` counts both kinds — numbers only, so the evidence still says
            # WHERE to look, never WHAT the page says.
            scope_counts = {kind: sum(1 for p in seg if p.get("scope", segment_order.SCOPE_RUN) == kind)
                            for kind in segment_order.SCOPES}
            signals.append(_finding(
                "segment-order", "medium", "reader", "high",
                f"{len(seg)} position(s) whose Arabic words are the exact reverse of the order the page "
                f"shows (reference: glyph positions, page {sample['page']}, band {sample.get('band')} — no "
                f"reader voted: the verdict needs no jury) "
                f"— the letters are logical and the words are not (كما يعرضها القارئ، بأشكال العرض مطويّة إلى "
                f"حروفه): «{shown}»",
                runs=len(seg), reference="geometry", line=sample["line"], page=sample["page"],
                scope=sample.get("scope", segment_order.SCOPE_RUN), scope_counts=scope_counts,
                example={"words": sample["words"][:6], "display": sample["display"][:6],
                         "reversed_of": sample["reversed_of"][:6]},
                threshold=th["segment_order_min"]["value"]))
        if name in judged and judged[name]["ratio"] < lexical_th:
            signals.append(_finding(
                "lexical-validity", "high", "file" if lexical_file_high else "reader", "high",
                f"{judged[name]['known']} of {judged[name]['runs']} Arabic run(s) in this reader's text are "
                f"words — in the lexicon as they stand, or once one prefix and at most one pronoun are stripped "
                f"— the remaining runs are shaped letters that do not make Arabic words",
                runs=judged[name]["runs"], known=judged[name]["known"],
                reversed_known=judged[name]["reversed"], threshold=lexical_th))
        elif name in judged and judged[name].get("lam_alef") and name in lam_rates \
                and lam_rates[name] < th["lam_alef_rate_per_1000"]["value"]:
            # A near-miss is a reader whose OWN rate is BELOW the file-level density: the reading passes the
            # floor and carries one or two transpositions (a document quoting the defect). A reader at or above
            # the density is the file finding itself and must not be described as «below the threshold».
            signals.append(_finding(
                "lam-alef-transposition", "low", "reader", "medium",
                f"{judged[name]['lam_alef']} lam-alef transposition(s) (e.g. «األهداف» for «الأهداف») — "
                f"{lam_rates[name]:.1f} per 1000 runs, below the file-level {th['lam_alef_rate_per_1000']['value']}"
                f"; recorded, not raised",
                runs=judged[name]["runs"], known=judged[name]["known"],
                lam_alef=judged[name]["lam_alef"], rate=round(lam_rates[name], 2),
                threshold=th["lam_alef_rate_per_1000"]["value"]))
        if order["visual"]:
            confidence = "high" if (order["confidence"] or 0) >= 0.9 else \
                         ("medium" if (order["confidence"] or 0) >= 0.6 else "low")
            signals.append(_finding(
                "visual-order", "high", "reader", confidence,
                f"returns {'reversed' if (order['score'] or 0) > 0 else 'logical'} text "
                f"(score {order['score']:+.2f}; +1 reversed, −1 logical) — "
                f"{len(visual_readers)} of {len(ok)} readers that read return reversed text",
                score=order["score"], votes=order["evidence"]))
            # A DETAIL BELOW, NOT A SECOND FINDING: the same reader on the same file already carries an
            # accusation — naming the letters as well is evidence for that one, and the customer must read one
            # sentence about one defect, not two about two. (Counted per group in the measurement README.)
            reversal_dedup.add(name)
        arabic = arabic_count(text)
        forms_r = pf_count(text)
        if pf_share(text) > th["presentation_forms"]["value"]:
            # The cause is the FILE only when the file-level signal fired — the same name, not an inference
            # from a count. A reader whose count is high while the file's is below the threshold is the one
            # that turned the letters into forms.
            signals.append(_finding(
                "presentation-forms", "high",
                "file" if any(s["id"] == "presentation-forms" for s in file_signals) else "reader", "high",
                f"{forms_r} presentation-form character(s) in this reader's text of {arabic + forms_r} Arabic "
                f"character(s)", forms=forms_r, arabic=arabic + forms_r))
        # `letter-reversal`: the words themselves. pdfminer is excluded by name — it is the geometry probe, and
        # its reading is the reference the other readers are judged against.
        numbers = (None if name in REVERSAL_EXCLUDED
                   else letter_reversal_evidence(reversal_rows.get(name),
                                                 th["letter_reversal_min"]["value"]))
        if numbers:
            reversal_carriers[name] = numbers
            existing_visual = next((s for s in signals if s["id"] == "visual-order"), None)
            if existing_visual is not None:
                # Deduplication: the numbers ride inside the finding that already exists. `dict.setdefault`
                # rather than an assignment, so a future second writer cannot silently overwrite them.
                existing_visual["evidence"].setdefault("letter_reversal", numbers)
            else:
                signals.append(_finding(
                    "letter-reversal", "high", "reader", "medium",
                    f"{numbers['letter_reversed']} of {numbers['words_judged']} judged Arabic word(s) are the "
                    f"exact reverse of the word the page shows (threshold {numbers['threshold']}, reference: "
                    f"glyph positions, no reader voted) — the letters are shaped and the words copy reversed",
                    **numbers))
        # a page this reader returns empty while two others read it — deterministic, no threshold
        empty_pages = gaps_by_reader[name]
        if empty_pages:
            signals.append(_finding(
                "reader-disagreement", "high", "reader", "high",
                f"no Arabic text on page(s) {empty_pages[:5]} while two or more readers read them",
                pages=empty_pages[:5]))

        predicate = (lambda ln: pf_count(ln) > 0) if any(s["id"] == "presentation-forms" for s in signals) \
            else (lambda ln: bool(ARABIC.search(ln)))
        examples[name] = _examples(text, pages[name], predicate=predicate) if signals else []
        reader_signals[name] = signals

    # ---- attribution: the file, or the program --------------------------------------------------
    # THE RULE, declared before this round was measured: when EVERY judged reader on a file carries the
    # signal — pdfminer excluded by name, and a reader with `words_judged == 0` is not a judge — the same
    # words come out reversed in every program, so the defect is the FILE's. Then the per-reader findings
    # collapse into ONE file-level finding with ONE sentence, and the numbers stay per reader in the
    # copy-order table. Otherwise each reader keeps its own finding and the sentence blames that program.
    #
    # THE LEVEL DOES NOT MOVE, and that is arithmetic, not a promise: the finding is `low`, and `_top` returns
    # `low` for an empty list, so max(...) cannot rise; its confidence is `medium`, which is exactly what
    # `_confidence` answers for an empty list. And it is only emitted when no `visual-order` sentence exists,
    # because two sentences about one defect is what rule 5 forbids.
    _judged = sorted(n for n, r in (reversal_rows or {}).items()
                     if n not in REVERSAL_EXCLUDED and (r.get("words_judged") or 0) > 0)
    _carriers = sorted(reversal_carriers)
    # Rule 5's «one sentence» test is about a REAL reader's copy. pdfminer's `visual-order` is the reference's
    # own reversed reading — it is excluded from the judgement above, so it cannot be the sentence this rule
    # defers to; counting it would let the probe silence the finding it is the probe for.
    _sentenced = any(s["id"] == "visual-order" for n, sigs in reader_signals.items()
                     if n not in REVERSAL_EXCLUDED for s in sigs)
    _verdict = letter_reversal_attribution(_judged, _carriers, _sentenced, complete=not missing)
    if _verdict["cause"] == "file":
        _worst = max(_carriers, key=lambda n: (reversal_carriers[n]["letter_reversed"],
                                               reversal_carriers[n]["words_judged"]))
        _nums = reversal_carriers[_worst]
        file_signals.append(_finding(
            "letter-reversal", "low", "file", "medium", letter_reversal_file_sentence(_nums), **_nums,
            readers_judged=len(_carriers), readers_carrying=len(_carriers)))
        for _name in reader_signals:
            reader_signals[_name] = [s for s in reader_signals[_name] if s["id"] != "letter-reversal"]
    else:
        # Not every judge agrees: the numbers were counted above, and the reader that does not agree is what
        # makes this the program's defect — the sentence stays that program's. `readers_judged` and
        # `readers_carrying` are published so a reader of the artifact can check the rule, not trust it.
        for _name in reader_signals:
            for _sig in reader_signals[_name]:
                if _sig["id"] == "letter-reversal":
                    _sig["evidence"]["readers_judged"] = _verdict["readers_judged"]
                    _sig["evidence"]["readers_carrying"] = _verdict["readers_carrying"]
                    if _verdict.get("withheld_from_file_level"):
                        _sig["withheld_from_file_level"] = _verdict["withheld_from_file_level"]

    # ---- risk, both claims ---------------------------------------------------------------------
    # A file-level claim is an accusation, so it needs a jury: a majority of those who voted AND
    # FILE_CLAIM_MIN_VOTERS of them. Measured 2026-11-26: on the three-reader Linux install the ZATCA set gained a
    # file-level `visual-order` on five documents the five-reader jury does not convict — two voters, one of them
    # `pdfminer`, which also rates the CLEAN base file `high`. Removing the readers that disagreed turned their
    # absence into a vote, which is the accuracy paradox this repository refuses to ship.
    jury = len(ok) >= FILE_CLAIM_MIN_VOTERS
    withheld = None
    if not jury:
        for _name, _sigs in reader_signals.items():
            for _i, _sig in enumerate(_sigs):
                if _sig["id"] in _MAJORITY_SIGNALS and _sig["cause"] == "file":
                    _sigs[_i] = {**_sig, "cause": "reader",
                                 "withheld_from_file_level": f"{len(ok)} reader(s) voted; a file verdict needs "
                                                             f"{FILE_CLAIM_MIN_VOTERS}"}
        kept = []
        for sig in file_signals:
            if sig["cause"] == "file" and sig["id"] in _MAJORITY_SIGNALS:
                sig = {**sig, "cause": "reader",
                       "withheld_from_file_level": f"{len(ok)} reader(s) voted; a file verdict needs "
                                                   f"{FILE_CLAIM_MIN_VOTERS}"}
            kept.append(sig)
        file_signals = kept
        withheld = (f"no file-level verdict: {len(ok)} of {len(MATRIX)} readers voted and a file-level claim "
                    f"needs {FILE_CLAIM_MIN_VOTERS} — the majority-of-voters rule on a shrunken jury convicts a "
                    f"file for the readers that are missing (install the absent readers, or read the per-reader "
                    f"levels)")
    file_level = _top(file_signals) if jury else None
    file_conf = _confidence(file_signals) if jury else None
    reader_levels = {n: _top(s) for n, s in reader_signals.items()}
    total = max([lv for lv in [file_level, *reader_levels.values()] if lv is not None] or ["low"],
                key=lambda lv: LEVELS[lv])
    all_signals = file_signals + [s for n in reader_signals for s in reader_signals[n]]
    at_top = [s for s in all_signals if s["level"] == total]
    causes = sorted({s["cause"] for s in at_top})

    # ---- the declared reader facts (limits + behaviours), each with its live control -------------
    known_limits = []
    for name, mod in ok.items():
        version = mod.version()
        limits, refused, _controls = limitations.usable(name, version, mode="cached")
        for lim in limits:
            known_limits.append({"id": lim["id"], "reader": name, "kind": "limit",
                                 "version": version, "measured_on": lim["reader_version_measured"],
                                 "statement": lim["claim"], "applies": True})
        for why in refused:
            known_limits.append({"id": why.split(":")[0], "reader": name, "kind": "limit-refused",
                                 "version": version, "measured_on": version,
                                 "statement": why, "applies": False})
        held, refused_d, _ = declared.usable(name, version, mode="cached")
        for entry in held:
            note = (f" (declared on {entry['reader_version_measured']}, live {entry['reader_version_now']})"
                    if entry["version_mismatch"] else "")
            known_limits.append({"id": entry["id"], "reader": name, "kind": "behaviour",
                                 "version": entry["reader_version_now"],
                                 "measured_on": entry["reader_version_measured"],
                                 "statement": entry["claim"] + note,
                                 "applies": True})
        for why in refused_d:
            known_limits.append({"id": why.split(":")[0], "reader": name, "kind": "behaviour-refused",
                                 "version": version, "measured_on": version,
                                 "statement": why, "applies": False})

    try:
        commit, dirty = cert_mod.pipeline_commit()
    except cert_mod.CertError:
        # The tool can run from a copy without a git checkout; the report then says so instead of failing a
        # customer's file because our provenance is unavailable.
        commit, dirty = "unknown", None
    thresholds_sha = sha256_file(os.path.join(os.path.dirname(os.path.abspath(__file__)), "thresholds.json"))
    return {
        "schema_version": SCHEMA_VERSION,
        "mode": "blind",
        "file": {"sha256": _sha256(pdf_path), "bytes": os.path.getsize(pdf_path),
                 "pages": reference.page_count(pdf_path)},
        "tool": {"version": _tool_version(), "commit": commit, "dirty": dirty,
                 "arafix": visual_order.VERSION, "thresholds_sha256": thresholds_sha,
                 "lexicon": {"file": os.path.basename(lexicon_path),
                             "sha256": sha256_file(lexicon_path)}},
        "readers": {name: {"version": ok[name].version(), "chars": len(metrics.N(texts[name])),
                           "empty": not metrics.N(texts[name]),
                           "pages": "unsupported" if name in page_unsupported else "per-page",
                           "risk": reader_levels[name],
                           "confidence": _confidence(reader_signals[name]),
                           "signals": reader_signals[name],
                           "examples": examples[name]}
                    for name in ok},
        # The class is what the schema promises; the REASON is what a customer can act on («pip install .[mupdf]»),
        # and `why_reason` scrubs absolute paths so the privacy rule still holds. Two fields, not one string.
        "missing_readers": {n: why_class(w) for n, w in missing.items()},
        "missing_reasons": {n: why_reason(w) for n, w in missing.items()},
        "failed_readers": dict(sorted(failed.items())),
        "majority": {
            "declared": len(MATRIX),
            "readers": {"read": len(ok), "needed": need_visual, "floor": FILE_CLAIM_MIN_VOTERS},
            "lexical": {"read": len(judged), "needed": need_lex},
            "recovery": recovery,
        },
        "fonts": font_rows,
        # A permanent description of the copy, one row per reader that read, whether or not anything is reversed:
        # the reader that reads logically and the one that cannot decide are part of the answer, and a missing
        # reader is named instead of dropped.
        "copy_order": copy_order,
        "signals": file_signals,
        "form_fields": ff["counts"],
        "risk": {"level": total, "confidence": _confidence(at_top), "causes": causes, "floor": FILE_CLAIM_MIN_VOTERS,
                 "file": {"level": file_level, "confidence": file_conf, "voters": len(ok),
                          **({"withheld": withheld} if withheld else {})},
                 "readers": reader_levels},
        "known_limits": known_limits,
        "not_judged": [s for s in [
            "هذا ليس حكم PDF/UA ولا PDF/A، وليس شهادة مطابقة من أي نوع",
            "لا يُحكم على رسم الحروف: التقرير يقرأ طبقة النص لا الشكل المرئي",
            "لا OCR: الملف بلا طبقة نصية يُبلَّغ عنه كما هو، ولا يُصلَح",
            "سلوك قارئ معلن يفسّر خطر ذلك القارئ، ولا يرفع حكم الملف",
            "خط بسيط بلا /ToUnicode يُعلَن ولا يُنذر (Matterhorn 31-027)؛ خريطته عبر /Encoding أو أسماء "
            "المحارف لا تُتحقَّق هنا — قيد معلن، لا حكم",
            "صحة الكلمات تُحكم على 20 تشكيلة عربية على الأقل في نص القارئ؛ ما دونها لا يُحكم عليه (لا يُعدّ "
            "مرورًا ولا فشلًا)",
            (f"كثافة انقلاب لام-ألف (لكل 1000 تشكيلة) تُحكم على قراءة تحمل {th['lam_alef_min_runs']['value']} "
             f"تشكيلة على الأقل وبأغلبية القرّاء؛ الانقلاب المفرد (مستند يقتبس العيب) يُسجَّل ولا يُرفع"),
            "ترتيب المقاطع يُحكم بموضع الحروف على الصفحة (هندسة pdfminer) لا بأغلبية القرّاء: ملف يخزّن الترتيب "
            "البصري حقّ لا عيب، وقارئ يعيد الكلمات عكس ما تُظهره الصفحة هو الإشارة؛ وسطر لا يجد مطابقًا هندسيًا "
            "لا يُحكم عليه ولا يُتّهم به أحد، ولا رجوع إلى الأغلبية (حدّ معلن)",
            (f"ترتيب المقاطع صامت على هذا الملف: {geometry_why} — لا مرجع هندسي، فلم يُحكم على قارئ "
             f"ولم يُتّهم أحد" if geometry_why else ""),
            (f"قلب حروف الكلمات صامت على هذا الملف: {geometry_why} — لا مرجع هندسي" if geometry_why else ""),
            "قلب حروف الكلمات يُحكم على **الصفحة** لا على السطر: سطران متساويا الطول على صفحة واحدة قد "
            "يتبادلان، فتُتَّهم كلمة صحيحة — والفحص البصري هو الحارس، لا العتبة",
            "قلب حروف الكلمات يُقاس بقراءة ثانية تعمل بلا إصلاح معجمي؛ قارئ لم يُنتج تشغيلًا لا يُحكم عليه "
            "(نسبته فارغة، لا صفرًا)",
            (f"{seg_stats['unmatched']} سطرًا لم تجد مطابقًا هندسيًا فلم تُحكم؛ حُكم على {seg_stats['judged']} "
             f"سطرًا ({seg_stats['correct']} منها بترتيب الصفحة نفسه)" if seg_stats["unmatched"] else ""),
            (f"مفتاح السطر عبر الجزيرة (إشارة segment-order، نطاق line-across-ltr): "
             f"{seg_stats['island_keys']} مفتاحًا مرجعيًا، حُكم على {seg_stats['island_lines_judged']} سطر "
             f"قراءة مختلط ({seg_stats['island_lines_correct']} منها بترتيب الصفحة نفسه)، و"
             f"{seg_stats['island_lines_unmatched']} سطرًا بلا مطابق، و{seg_stats['island_lines_other']} "
             f"سطرًا بترتيب جزئي (غير محكوم)، و{seg_stats['island_letter']} سطرًا معكوس الحروف "
             f"(visual-order)، و{seg_stats['island_ltr']} قطعة «LTR غير محكوم»، و"
             f"{seg_stats['island_short']} قطعة دون كلمتين — لا اتهام بترتيب جزئي"
             if seg_stats["island_keys"] else ""),
            "الكلمة الموصولة بجاراتها في نصّ القارئ تُعدّ تشكيلة واحدة (لا تُجزَّأ بالمعجم)؛ نصّ كثير الوصل قد "
            "يخفض النسبة — لذلك العتبة مشتقة بهامش 0.20 ولا يرفع الحكم إلا فشل الأغلبية",
            f"الأغلبية تُحسب على القرّاء الذين قرؤوا: {len(ok)} من {len(MATRIX)} للاتجاه، و{len(judged)} "
            f"للكلمات — تغيير معلن عن قاعدة المقام المعلن 3 من 5 (ST-5)؛ الجدول المنشور يقيس قلب الأحكام",
            (f"قارئ واحد بلغ حدّ الحكم لا يكفي: لا حكم ملفي على الاسترداد ({recovery})"
             if recovery == "no-voters" else
             f"الاسترداد غير محسوم: القرّاء انقسموا ({len(lexical_passing)} ناجح، {len(lexical_failing)} فاشل) "
             f"— الانقسام لا يخفّض غطاء ToUnicode، والإشارة تبقى عالية" if recovery == "split" else ""),
            (f"استرداد نص القارئ منسوب إلى الملف لا إلى خط بعينه: الملف يرسم بـ{len(text_fonts)} خطوط؛ "
             "لا يُربط بخط إلا حين يكون خطًا واحدًا" if len(text_fonts) != 1 and recovered is not None else ""),
            ("قارئ فشل على هذا الملف وأُسقط من الأغلبية؛ فشله إشارة على الملف، والتقرير يسمّيه"
             if failed else ""),
            ("حدود القرّاء غير مثبتة في هذه البيئة — شغّل `arabic-pdf-check controls --refresh`"
             if any(not lim["applies"] for lim in known_limits) else ""),
        ] if s] + list(ff.get("notes") or []),
    }


def _tool_version() -> str:
    from . import __version__ as v
    return v


def _sha256(path: str) -> str:
    return sha256_file(path)
