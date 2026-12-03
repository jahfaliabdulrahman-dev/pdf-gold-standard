"""PR-15 stage-B form-field signals: the two rules and the unjudged evidence.

DECLARED before any stage-B measurement and not re-fitted after it:

  · form-field-appearance — `would_fire(field, guarded=True)` from
    `form_fields` (the stage-A rule, unchanged). The unit is the SAVED
    appearance (`/AP`), as the owner decided on 2026-12-03: the live viewer
    view is information, never the verdict. Level `high` when the file's
    `/AcroForm /NeedAppearances` is false, `medium` when true.
    «مظهر خانات النموذج المحفوظ يحمل الحروف العربية غير موصولة، فتظهر مقطّعة
    أو مشوّهة في بعض البرامج: N من M خانة. وبعض البرامج تعيد رسمها فتظهر سليمة.»
  · form-field-missing-letters — `/V` has an Arabic letter, the saved appearance
    is non-empty and its decoded text has NO Arabic letter, and its U+003F/
    U+FFFD marks exceed the marks in `/V` by at least 3. Same level rule.
    «مظهر خانات النموذج المحفوظ يُظهر علامات استفهام بدل الحروف العربية: N من M خانة.»
    The 3 is declared in the PR-15b assignment (the same number as
    PR-13/14/15A); this rule was NOT derived from a population.
    It refuses the same structural/UI classes as the appearance guard
    (symbolic, Type3, type0, shaped, password, comb, hidden, a missing
    resource), but stays INDEPENDENT of the stale/insufficient verdicts: the
    pypdf Helvetica `?` appearance is `insufficient` for the separation rule
    and is exactly the missing-letters case.
  · form-field-empty-appearance — an Arabic field with no saved appearance:
    ONE info line, level `low`, never a file raise:
    «خانات عربية بلا مظهر محفوظ: يرسمها كل برنامج بطريقته». No browser name:
    the stage-A measurement was PDFium only.
  · UNJUDGED (counted, never judged): symbolic, Type3, type0, shaped,
    insufficient, a stale AP, a missing resource/decode. A field judged by
    EITHER rule is not counted here: `fields_unjudged` is the number of Arabic
    fields where neither rule fired and the appearance rule declares a reason.
    The reasons are named in `notes` (counts only) and, through the blind
    report, in its `not_judged` list.

The guard was formed after Preview was seen; the stage-B producer list in
`docs/checker-v0/measurements/pr15b/README.md` names producers that did not
enter stage A, and the stage-B eye must agree with `evaluate` on every field.
The eye (owner's decision, 2026-12-03) renders the SAVED appearance: MuPDF and
poppler both draw the widgets' `/AP`. PDFium without `init_forms` draws no
widget at all (measured: zero pixels on `second-form-filled`), so it cannot be
an eye; its live form view (`init_forms` + `may_draw_forms`) is recorded as
information only. A field is broken by eye when its Arabic is not connected
and in correct order in either saved-appearance renderer.
"""
from collections import Counter

from .form_fields import probe, would_fire

SIGNAL_IDS = ("form-field-appearance", "form-field-missing-letters",
              "form-field-empty-appearance")

# The seven counts, one list: the schema's $defs, test_schema and test_privacy all read this name.
COUNT_KEYS = ("fields_text", "fields_arabic", "fields_separated",
              "fields_missing_letters", "fields_empty_ap", "fields_unjudged",
              "need_appearances")


def missing_letters_fire(field: dict, min_marks: int = 3) -> bool:
    """`form-field-missing-letters`: the appearance shows no Arabic letter and
    at least `min_marks` question-mark/replacement marks BEYOND the value's own.

    Refuses the same structural/UI classes as the appearance guard (symbolic,
    Type3, type0, shaped, password, comb, hidden, a missing resource); stays
    independent of `stale`/`insufficient` (the pypdf `?` appearance is exactly
    this shape). Empty and no-AP fields are the info line, not this rule.
    """
    if not field.get("has_arabic") or not field.get("ap_present") or field.get("ap_empty"):
        return False
    if field.get("ap_kind") != "stream":
        return False
    if (field.get("ap_type3") or field.get("ap_symbolic")
            or field.get("ap_font_kind_arabic") == "type0"
            or field.get("code_verdict") == "shaped"
            or field.get("password") or field.get("comb") or field.get("hidden")
            or field.get("resource_missing")):
        return False
    if field.get("ap_arabic_letters", 0) > 0:
        return False
    return (field.get("ap_marks", 0) - field.get("value_marks", 0)) >= min_marks


def unjudged_reason(field: dict) -> str | None:
    """Why the appearance rule cannot judge this Arabic field, or None.

    Only the classes where the appearance rule is silent; the empty/no-AP field
    is the info line (`form-field-empty-appearance`) and is not named here.
    A field that is simply clean (the rule does not fire) has no reason and is
    not counted.
    """
    if not field.get("has_arabic"):
        return None
    if field.get("ap_kind") not in ("stream", "none"):
        return "ap-not-a-stream"
    if field.get("ap_type3"):
        return "type3"
    if field.get("ap_symbolic"):
        return "symbolic"
    if field.get("ap_font_kind_arabic") == "type0" or field.get("ap_font_kind") == "type0":
        return "type0"
    if field.get("resource_missing"):
        return "resource-missing"
    if field.get("decode_path") == "none":
        return "no-decode"
    if field.get("ap_matches_value") is False:
        return "stale"
    if field.get("code_verdict") == "shaped":
        return "shaped"
    if field.get("code_verdict") == "insufficient":
        return "insufficient"
    return None


def evaluate(path: str, missing_marks_min: int = 3) -> dict:
    """The stage-B form-field evidence and signals for one PDF.

    Returns `counts` (the seven numbers), `signals` (dicts ready for
    `blind._finding`), `notes` (the unjudged reasons, numbers only) and the
    per-field verdicts the equivalence test compares with the frozen stage-A
    artifact. Total by construction: a malformed field tree degrades to zero
    counts plus a declared `form-fields-unread` note, never to a refusal of the
    whole file.
    """
    counts = {key: 0 for key in COUNT_KEYS}
    counts["need_appearances"] = False
    try:
        record = probe(path, allow_text=False)
        fields = record.get("fields") or []
        counts["fields_text"] = len(fields)
        counts["need_appearances"] = bool(record.get("need_appearances"))
        reasons: Counter = Counter()
        per_field = []
        for f in fields:
            if not f.get("has_arabic"):
                per_field.append({"field": f.get("field"), "appearance": False,
                                  "missing_letters": False, "empty": False, "unjudged": None})
                continue
            counts["fields_arabic"] += 1
            separated = would_fire(f, guarded=True)
            missing = missing_letters_fire(f, missing_marks_min)
            empty = (not f.get("ap_present")) or f.get("ap_kind") == "none" or \
                    (f.get("ap_kind") == "stream" and f.get("ap_empty"))
            reason = None if (separated or missing or empty) else unjudged_reason(f)
            if separated:
                counts["fields_separated"] += 1
            if missing:
                counts["fields_missing_letters"] += 1
            if empty:
                counts["fields_empty_ap"] += 1
            if reason:
                counts["fields_unjudged"] += 1
                reasons[reason] += 1
            per_field.append({"field": f.get("field"), "appearance": separated,
                              "missing_letters": missing, "empty": empty, "unjudged": reason})
    except Exception as exc:  # a malformed /AcroForm must not refuse the whole file
        counts = {key: 0 for key in COUNT_KEYS}
        counts["need_appearances"] = False
        return {"counts": counts, "signals": [],
                "notes": ["تعذّرت قراءة خانات النموذج: " + type(exc).__name__],
                "per_field": [], "record": {}}
    built = signals_for(counts, reasons)
    return {"counts": counts,
            "signals": built["signals"], "notes": built["notes"],
            "per_field": per_field, "record": record}


def signals_for(counts: dict, reasons=None) -> dict:
    """The two sentences + the empty info + the unjudged note, from counts.

    Pure: no PDF, no probe. The level rule (NeedAppearances => medium) and the
    empty-appearance info (low, never a raise) are declared here, once.
    """
    reasons = reasons or {}
    need = bool(counts.get("need_appearances"))
    level = "medium" if need else "high"
    evidence = {key: counts.get(key, 0) for key in COUNT_KEYS}
    signals = []
    if counts.get("fields_separated"):
        detail = (f"مظهر خانات النموذج المحفوظ يحمل الحروف العربية غير موصولة، "
                  f"فتظهر مقطّعة أو مشوّهة في بعض البرامج: {counts['fields_separated']} "
                  f"من {counts['fields_arabic']} خانة. وبعض البرامج تعيد رسمها فتظهر سليمة.")
        signals.append({"id": "form-field-appearance", "level": level,
                        "confidence": "high", "detail": detail, "evidence": dict(evidence)})
    if counts.get("fields_missing_letters"):
        detail = (f"مظهر خانات النموذج المحفوظ يُظهر علامات استفهام بدل الحروف العربية: "
                  f"{counts['fields_missing_letters']} من {counts['fields_arabic']} خانة.")
        signals.append({"id": "form-field-missing-letters", "level": level,
                        "confidence": "high", "detail": detail, "evidence": dict(evidence)})
    if counts.get("fields_empty_ap"):
        signals.append({"id": "form-field-empty-appearance", "level": "low",
                        "confidence": "high",
                        "detail": "خانات عربية بلا مظهر محفوظ: يرسمها كل برنامج بطريقته",
                        "evidence": dict(evidence)})
    notes = []
    if reasons:
        notes.append("خانات عربية غير محكومة (تُعدّ ولا تُحكم): " +
                     "، ".join(f"{k} {v}" for k, v in sorted(reasons.items())))
    return {"signals": signals, "notes": notes}
