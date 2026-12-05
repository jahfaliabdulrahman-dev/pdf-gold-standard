# F2C stop decision — 2026-12-05T15:18:06Z

Two same-defect failures of Lever 2:
- `lever2-plain`: /Span + /ActualText emitted the logical line twice in PDFium (L1 and L2).
- `lever2-plain-lrm`: U+200E in /ActualText reproduced the same double emission.

The Phase-A stop rule is binding: two failures of the same defect => stop and consult. Prior Qwen3.8-max consultations are in the session history: the 14:33 consult chose (b) stop the candidate; the 15:00 consult authorized post-stop diagnostics, but the owner's gated Phase-A run stops at the second failure and **does not build uniform/no-rev in the reported run**.

Decision: STOP Lever 2; no post-stop variant is part of `results.json` or the human report. The exploratory uniform/no-rev files from earlier scratch runs are not evidence in this gated run.
