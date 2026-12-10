# Stage 2b — ARIA roles Chrome honours, zero pixel (2026-12-10)

Branch `feat/screen-reader-layers`, measured on a fresh build of the current source. The change is
attributes only: no tag, no CSS, no text. `render_sha --same` is the proof.

## The progression (all measured, 150 dpi SAME)

| Step | `text MCID(s) without a semantic ancestor` | Tree roles added | Pixel |
| :-- | --: | :-- | :-- |
| Base (`1c3a991` + stage-1) | **301** | — | — |
| `role=table/row/cell/columnheader` on `.ztable` (1 table, 7 rows, 4 TH, 24 TD) | **265** | `/Table` 1 · `/TR` 7 · `/TH` 4 · `/TD` 24 | SAME 17/17 |
| `role=list` + `role=listitem` on `.toc` (8), `.ts-table` (4), `.cards2` (7×cards), `.cards3`, `.cards4`, `.blist` (8), `.refs` (4), `.glist` (3) | **103** | `/L` 15 · `/LI` 53 | SAME 17/17 |
| `role=paragraph` on 19 containers (`.band` 9, `.div-badge` 3, `.insight` 4, `.sw` 6, `.div-title` 3, `.ts-lbl/val` 6, `.flabel/lbl`, `.cover-eyebrow`, `.eyebrow`, `.s1-date`, `.back-foot`, `.toc-hint`, `.b-t`, `.cover-tags`, `.glyphbox`, `.op`) | **25** | `/P` 68 | SAME 17/17 |

`dom_semantics()` now counts the ARIA roles Chrome maps to the tag tree (measured, not assumed):
`role=table` → `/Table`, `role=list` → `/L`, `role=listitem` → `/LI`, `role=paragraph` → `/P`.

## Structure completion (postprocess, measured)

`feature_structure_semantics` fills what Chrome leaves implicit, after the features and before `pdfua`:

- `/TH` gets `/Scope /Column`: **4/4** (was 0/4).
- Every `/LI` gets an `/LBody` wrapper (existing `/Lbl` kept as first child): **53/53** (was 0/53).
- **ParentTree:** the direct integers Chrome writes under `/LI` move with their entry; after the fix
  `parent-tree` = **0** mismatches (2c: 49 `/LBody`→`/LI`; the broad first draft corrupted 182 `/NonStruct`
  entries — fixed and measured back to 0). Shared nav annotations now use one `/Link` element with several
  OBJRs instead of duplicate keys; the 24 OBJR mismatches are **0**.
- veraPDF: 3b **0** · ua1 **0** (was `7.2-20`) · 4f 6 (baseline) — `VERAPDF BASELINE HELD`.
- `render_sha --same` vs the roles build: **SAME 17/17**.

## What remains in `roles` (25 + 10)

- **25** text MCIDs: `.div-badge` 10 · `.span` 6 · `.sec-sub` 3 · `.bdi` 2 · `.lbl` 2 · `.ver-tag` 1 · **unmatched 1** (merged MCID, page 9).
- **10** running-header MCIDs — the `Artifact /Pagination /Subtype /Header` step (next), not a role.

The list distribution is in `stage2-after-roles.json` (same method as `stage2-inventory.json`: exact word-window
match on the rendered DOM; the unmatched entry is printed, not hidden).

## Why attributes, not tags

`docs/layers/CONTRACT.md` allows `role=table/row/cell` if Chrome honours it in the tag tree. It does: the build
produced real `/Table/TR/TH/TD` and `/L/LI` and `/P` elements, and the pixel hash did not move on any page.
Native `<table>/<ul>/<p>` would need CSS surgery for the same tree; this path keeps R4 (zero pixel) intact.
The `.g-row` ordered-list decision is recorded; it is a list role today, and an `<ol>` conversion can follow
without touching the text layer if the reviewer wants the ordered semantics in the tree.

**Scope:** this pass is `guide-v2.html` and its print copy (same source). `report-v1.html` / `report-print` are
**not** converted in this commit — they enter in the next batch with the same role pass; this is a scheduled
entry, not an exception.

## Next

1. Header → Artifact `/Pagination /Subtype /Header` (10 MCIDs).
2. `Span+ActualText` for the 54 non-contiguous blocks (with the §2 caveat of `STAGE2-DECISION.md`: engines ignore
   structure ActualText; Read Out Loud / at-read may not).
3. Draw-order investigation.
4. C1 (fontTools duplicate glyph) / C2 (TJ) on one gap, per the review's one-attempt rule.
