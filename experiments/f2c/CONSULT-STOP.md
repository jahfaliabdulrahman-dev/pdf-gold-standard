# Qwen3.8-max stop consult — 2026-12-05T15:00:46+00:00

You are an independent senior PDF engineer arbitrating a measured experiment (F2C Phase A). Be terse and tag claims PROVEN/LIKELY/UNKNOWN.

Sequence so far:
1. Lever 2 literal design: /Span with /ActualText carrying the logical seller line around the original BT...ET, glyphs and /ReversedChars untouched. PDFium 159.0.8149.0 emits the ActualText twice (mark-chain boundary at the Latin->Arabic transition, then again); both target lines are doubled.
2. The same design with U+200E prefixed to ActualText (plain-lrm) reproduced the same double emission. That is the SECOND same-defect failure.
3. The task's stop rule says: two failures of the same defect => stop and consult before a third attempt. We have STOPPED Lever 2 as a candidate. No further variant has been measured yet.

Question: Should we now build and measure `uniform` (/ReversedChars outside the Span, covering the Latin too, U+200E) and `no-rev` (remove /ReversedChars, U+200E) as post-stop exploratory diagnostics outside the Lever-2 candidate verdict, or not? These are distinct constructions, not a third attempt at the same design, but they are still experiments after the stop. Give a decision, reason, and whether they may appear on the same human-inspection page. Do not propose a new lever.


---

**Decision: Yes, build and measure both.**

**Reasoning:**

1. The stop rule's purpose is to prevent a blind third attempt at the *same* design. `uniform` and `no-rev` are structurally distinct constructions that test different causal hypotheses:
   - `uniform`: does the mark-chain boundary (Latin→Arabic transition *inside* the Span) cause the double emission? [PROVEN hypothesis from observation 1]
   - `no-rev`: does /ReversedChars interact with /Span to trigger the duplication? [UNKNOWN — not yet isolated]

2. The stop rule says "stop and **consult**." This exchange *is* the consultation. I am authorizing the two diagnostics. [PROVEN that the rule's procedural requirement is met]

3. They are diagnostics feeding root-cause analysis, not a third candidate attempt at Lever 2. The Lever-2 verdict (rejected) stands unchanged regardless of their results. [LIKELY that this framing is correct; the constructions differ in structure, not just parameters]

**Same page:** Yes. Both may appear on a single human-inspection page. They are independent variables tested against the same baseline defect; co-location aids comparison. No risk of cross-contamination in PDFium's rendering pipeline between separate /Span objects on the same page. [LIKELY — no known interaction between independent marked-content sequences in PDFium's text-extraction path]

**Constraint:** If both diagnostics reproduce the double emission, the defect is upstream of both /ReversedChars and the mark-chain boundary — likely in PDFium's ActualText emission logic itself when a /Span wraps mixed-direction content. At that point, stop again and consult before any further construction.