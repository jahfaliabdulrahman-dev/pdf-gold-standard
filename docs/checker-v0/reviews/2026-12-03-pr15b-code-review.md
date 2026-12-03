# Code Review — PR-15 stage B (the two form-field signals)

**Target:** `04d318b...72dec83` (two commits; 29 files; +3,413/−925). **Seats:** three isolated
reviews (Standards / Spec / Structure) on that range; the findings below are theirs, each checked
against the code before it was adopted. **The fixes here are the closure commit after the reviewed
head; the reviewed SHA is `72dec83` and the fixes' delta was not re-seat-reviewed** — the tests that
cover each fix were re-run and are named. The branch remains **stopped at condition C** (the owner's
decision is `measurements/pr15b/STOP.md`).

## Verdict

**REQUEST CHANGES** — the branch must not merge until the owner answers the condition-C questions
(the saved appearance vs the live PDFium view, and the sentence's scope). The code's P1 defects
(a double-counted judged/unjudged partition, a malformed widget refusing the whole file, a
missing-letters rule bypassing the UI guard, a tautological equivalence) are **closed** and measured.
Blocking: the owner's C decision; the sentence/eye scope; the unmeasured D–I conditions.

## Standards

1. **P1 · the judged/unjudged partition was not a partition.** `arabic_pdf_check/form_field_signals.py:186`
   — `evaluate` set the reason even when a rule fired, so `pypdf-true/false` reported 4 missing and
   4 unjudged on the same four fields. Fixed: the reason is set only when neither rule fired; a
   field judged by either rule is not unjudged. Evidence: `test_form_fields.py` — 70 checks, the
   `partition: pypdf not also unjudged` pair; the equivalence's pypdf rows now `unj=0`. Tag: مُثبت.
2. **P2 · the unjudged note was built and dropped.** `arabic_pdf_check/blind.py:876` — `signals_for`
   returned the note in `notes`, and `blind.check` never appended it to `not_judged`. Fixed:
   `not_judged` carries `ff["notes"]`. Evidence: `blind: the form-field note reaches not_judged`
   (the malformed fixture) and the note on a real report. Tag: مُثبت.
3. **P2 · the shipped sentence was unqualified while the branch's own eye contradicts it.**
   `arabic_pdf_check/form_field_signals.py:255` — `«…تُظهر الحروف العربية منفصلة»` is false for the
   second form's PDFium live view (connected) and for MuPDF/poppler (garbled/boxes). Escalated to
   the owner in `STOP.md`; the code keeps the assignment's literal sentence; **not mergeable
   until the answer**. Evidence: `STOP.md:40-52`; the crops. Tag: مُثبت.
4. **P2 · the joining table was not in the wheel.** `pyproject.toml:58` — the new module-level
   `load_joining()` dependency had no package-data entry; a wheel built from the tree raised
   `FileNotFoundError`. Fixed: `conformance = [… "data/*.txt"]`. Evidence: `test_packaging.py` —
   PACKAGING PASSED. Tag: مُثبت.
5. **P2 · the equivalence was tautological after the move.** `scripts/pr15b_equivalence.py:55` —
   both sides imported the same `would_fire`; the per-field leg could never fail. Fixed: the script
   reads the **frozen stage-A tool at `04d318b`** via `git show` and runs its `--summary` per-field
   `guarded=…`; the workflow fetches the history (`fetch-depth: 0`). Evidence: `EQUIVALENCE PASSED —
   10 fixtures vs the frozen tool at 04d318b`; `equivalence.json` records `frozen_sha` and the two
   independent legs. Tag: مُثبت.
6. **P2 · SPEC still named `/2` as the current contract.** `docs/checker-v0/SPEC.md:378` — the
   report section now names `/3`, retires `/1` and `/2`, and lists the additive delta; the letter-
   reversal test reads `blind.SCHEMA_VERSION` instead of `report.v2.json`. Evidence: `test_schema`
   and `test_letter_reversal_signal` pass. Tag: مُثبت.
7. **P3 · the 1k split was deferred.** `arabic_pdf_check/form_fields.py:942` — the stage-A body
   moved wholesale; the file now mixes font decode, content-stream interpretation and the rule. The
   P-1 below is the follow-up; not a merge blocker. Tag: مُثبت.
8. **P3 · `values-second.json` carried an undeclared Arabic name.** `measurements/pr15b/README.md:39`
   — the README now declares the five values synthetic (the same class as the stage-A fixture);
   `test_no_owner_names` passes. Tag: مُثبت (the file's content is the measurement's input).
9. **P3 · the seven counts were written twice in the schema.** `arabic_pdf_check/schema/report.v3.json:904`
   — one `$defs.form_field_counts` now serves both `properties.form_fields` and the form-signal
   `evidence`; `test_schema` binds the definition's keys to `form_field_signals.COUNT_KEYS` and
   checks both `$ref`s. Evidence: `test_schema` — 37 checks pass. Tag: مُثبت.

## Spec

1. **P1 · condition C failed on count and agreement.** `measurements/pr15b/README.md:10` — only the
   Chrome/PDFium second form was built; Firefox and pypdf+font are not built; the one built form
   disagrees 2/2 with the eye. Escalated: the stop is recorded and the owner decides whether to
   build the second producer or waive it. Evidence: `STOP.md`; the README's producer list. Tag: مُثبت.
2. **P1 · the sentence contradicts its own sample.** As Standards 3 (`form_field_signals.py:255`); escalated. Tag: مُثبت.
3. **P1 · missing-letters bypassed the UI guard.** `arabic_pdf_check/form_field_signals.py:75` —
   `password`, `comb`, `hidden` and `resource_missing` fields still fired the question-mark signal.
   Fixed: the rule refuses the same structural/UI classes as the appearance guard, while staying
   independent of `stale`/`insufficient` (the pypdf case). Evidence: four new controls
   (`missing: password/comb/hidden/resource_missing is not judged here`) — 70 checks. Tag: مُثبت.
4. **P1 · the D–I conditions have no evidence.** `measurements/pr15b/README.md:25` — D's 155
   clause, E, F and T were not run because C stopped; the owner's stop instruction is the reason,
   not an omission. The Spec seat measured that D's 155 and E are independent of the new sample and
   can run now; the owner decides whether to resume. Tag: مُثبت (the absence); the measurements
   themselves **مجهول**.
5. **P2 · the partition and the note.** As Standards 1 and 2 (`form_field_signals.py:186`, `blind.py:876`); fixed. Tag: مُثبت.
6. **P2 · `/3` is not the assignment's named `report.v2.json`.** `docs/checker-v0/SPEC.md:449` — the
   assignment's §1هـ names `/2`; the branch ships `/3` (additive) and keeps `/2` valid. Escalated:
   the owner's approval of `/3` (or the counters in `/2`) is required; `test_schema` validates `/3`,
   `test_schema_seal` keeps `/2` immutable. Tag: مُثبت.
7. **P2 · a malformed widget refused the whole file.** `arabic_pdf_check/form_field_signals.py:181`
   — `/Rect [10 10 390 /Nope]` raised out of `blind.check`. Fixed: `evaluate` is total and degrades
   to zero counts plus a declared `تعذّرت قراءة خانات النموذج` note; the test crafts the widget.
   Evidence: `malformed: evaluate is total`; `blind: the form-field note reaches not_judged`. Tag: مُثبت.
8. **P2 · a public repo file named an external model.** `measurements/pr15b/STOP.md:80` and the PR
   body — replaced by «مراجعة خارجية». Evidence: the delivery rule; the file. Tag: مُثبت.
9. **P3 · U+FFFD was only hand-fed.** `arabic_pdf_check/tests/test_form_fields.py:225` — the test
   fed `ap_marks=3` directly; a crafted AP with a ToUnicode mapping to U+FFFD now exercises the
   decoder. Evidence: `missing: decoded U+FFFD counts` — 70 checks. Tag: مُثبت.
10. **P1 (the P-1) · the unit of judgement is written in the code but not in the product.** The rule reads
    the saved `/AP`, the sentence claims a visible defect, and the eye renders PDFium's live form
    (`may_draw_forms=True`). Declare the saved `/AP` as the unit, qualify the sentence, render the
    eye with the form off against a font that maps the AP, and re-run C on two new producers. This
    is the class-level fix the owner's answer should adopt; it cannot be forced unilaterally because
    it changes the signal's scope. Tag: مرجّح.

## Structure

1. **P1 · the checker gained a whole-file refusal path.** `arabic_pdf_check/blind.py:513` — the
   unguarded AcroForm walk; fixed as Spec 7. Tag: مُثبت.
2. **P2 · the equivalence gate was a function compared with its wrapper.** As Standards 5 (`scripts/pr15b_equivalence.py:55`); fixed
   with the frozen tool. Tag: مُثبت.
3. **P2 · `fields_unjudged` was a second hand-maintained refusal list.** As Standards 1 (`form_field_signals.py:186`); fixed for
   the count; the single `refusal()` source is the P-1. Tag: مُثبت.
4. **P2 · the unjudged note was dead code.** As Standards 2 (`blind.py:876`); fixed. Tag: مُثبت.
5. **P2 · the seam between the module and the report was untested.** `arabic_pdf_check/tests/test_form_fields.py:255`
   — `blind.check` never ran on a file with a non-zero form field. Fixed: the second-form fixture
   asserts the counts (2/2), the appearance signal at `high`, and the seven-key evidence; the
   malformed fixture asserts the note in `not_judged`. Evidence: the three `seam:` checks. Tag: مُثبت.
6. **P3 · the file passed the 1k boundary.** `arabic_pdf_check/form_fields.py:942` — the P-1.
   Tag: مُثبت.
7. **P3 · the count names were written four times; `cause` was dead.** Fixed: `COUNT_KEYS` (`form_field_signals.py:44`) is the
   single list (module, schema `$defs`, test_schema, test_privacy), and the redundant `cause` key
   left `signals_for` (the blind passes `file` itself). Tag: مُثبت.
8. **P3 · two docstrings asserted the opposite of the move.** `arabic_pdf_check/form_fields.py:4`
   and `scripts/pr15_fields.py:5` — rewritten to «the form-field reader shared by the checker and
   the stage-A CLI» / «the thin adapter»; «unchanged» removed. Tag: مُثبت.

## Declined to judge / declared limits

- The owner's choice between the saved appearance and the live PDFium view — a policy decision,
  not spec compliance; recorded in `STOP.md`.
- The visual verdicts in the eye crops themselves — the stop is declared, not a defect of this
  diff; the seats read the crops only as the branch's own evidence.
- The stage-A fixtures and the 155 corpus files — outside the pinned diff.
- The printed report's RTL quality — T was not produced.
- qpdf's installability in this environment.

## Not proven

- Conditions D (the 155 clause), E (PR-12 neutrality), F (mac6/linux4) and T (printed report):
  **not measured** — condition C stopped the stage, and the owner has not resumed it. What would
  verify them: the stage-A tool and the PR-12 witness on the 155, the mac6/linux4 runs, the printed
  page on `A-chrome-filled` and `pypdf-false`.
- Condition C's two new producers (Firefox/pdf.js, pypdf+font): not built; the second form is one
  producer and it disagrees with the eye. The owner's waiver or a new build would settle it.
- Whether PDFium's live redraw (the connected render) is version- or build-specific — measured on
  one build only.
- The wheel's customer impact: `pyproject` calls the wheel out of scope for v0; the package-data fix
  makes the import work but no shipped wheel was exercised.
- The fixes' delta itself: the seats reviewed `72dec83`; the closure commit changed the module,
  the schema, the tests and the docs, and was self-verified by the named tests, not re-seat-reviewed.
- The local full suite is 17/19: `test_blind`/`test_reference` fail on the local Chrome 158 vs the
  pinned 157; CI pins 157 — the final CI result is not in this report.

## Next steps (owner)

1. Answer `STOP.md`'s three questions: the unit (saved `/AP` vs live view), the eye's renderer, and
   the sentence's qualification. Then either resume D–I or close stage B with the stop as the result.
2. Decide `/3` vs the assignment's `/2` for the seven counters.
3. Approve or waive the second new producer for condition C.
