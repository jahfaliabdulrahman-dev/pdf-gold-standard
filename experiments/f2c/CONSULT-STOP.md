# Qwen3.8-max stop consult — 2026-12-05T14:33:29+00:00

You are an independent senior PDF engineer arbitrating a measured experiment (F2C Phase A). Be terse and tag claims PROVEN/LIKELY/UNKNOWN.

Measured facts:
- Lever 2 literal design: a /Span with /ActualText carrying the logical seller line around the original BT...ET, glyphs and /ReversedChars untouched. PDFium 159.0.8149.0 emits the ActualText twice (one emission at the Latin->Arabic mark-chain boundary, one at the next object); both target lines are doubled. The same PDF with U+200E prefixed to ActualText (plain-lrm) reproduces the same double emission.
- The task's stop rule: two failures of the same defect => stop and consult before a third attempt.
- Candidate diagnostics already built in the same run: `uniform` (/ReversedChars moved outside the Span to cover the Latin too, U+200E in ActualText) gives one emission and exact text in PDFium/PDFKit/pdf.js, but /ReversedChars falsely covers the Latin; `no-rev` (remove /ReversedChars, U+200E) gives one emission and exact PDFium/PDFKit/pdf.js but leaves the visual Arabic untagged, violating the task's representation rule.
- The deliverable's candidate verdict must not include a third/fourth attempt after the stop; the stop rule is binding.

Question: Should the probe (a) stop after plain + plain-lrm and report Lever 2 as failed, or (b) run uniform/no-rev as post-stop exploratory diagnostics outside the Lever-2 candidate verdict? Give a decision, the reason, and whether the diagnostics may appear on the same human-inspection page. Do not propose a new lever.


---

**Decision: (b).** Stop Lever 2, report it failed, and include `uniform`/`no-rev` as post-stop exploratory diagnostics on the same human-inspection page.

**Reason:**

The stop rule forbids a *third attempt at the same lever*. `uniform` and `no-rev` are not third/fourth attempts at Lever 2 — they alter the design (move or remove `/ReversedChars`), so they are distinct constructions. They were already built in the same run. Their purpose is to localise the defect (is it the `/ReversedChars` scope? the mark-chain boundary?) and to furnish the consultation with evidence. Excluding them would waste measured data and leave the consultant without diagnostic context.

**Page layout:**

| Section | Content |
|---|---|
| Lever 2 verdict | **FAILED** — double emission in PDFium, reproduced with and without U+200E prefix. Two failures, stop rule invoked. |
| Post-stop diagnostics | `uniform` and `no-rev` results, each tagged with its known trade-off (`/ReversedChars` scope error / visual-Arabic untagged). Clearly labelled *exploratory, not candidate*. |

**Tags:**

- Double emission on plain and plain-lrm: **PROVEN** (measured, PDFium 159.0.8149.0).
- `uniform` gives single emission + exact text but mis-scopes `/ReversedChars`: **PROVEN** (measured same run).
- `no-rev` gives single emission + exact text but drops visual-Arabic tagging: **PROVEN** (measured same run).
- Root cause is `/ReversedChars` interaction with mark-chain boundary: **LIKELY** (consistent with both diagnostics pointing at `/ReversedChars` scope as the differentiator, but no isolated minimal repro yet).

No new lever proposed.