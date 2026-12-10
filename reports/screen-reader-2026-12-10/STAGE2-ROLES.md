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
  entries — fixed and measured back to 0). Shared nav annotations were given one `/Link` element with several
  OBJRs in 2d; **2e replaced that shape** (one annotation object per page, one `/Link` each) — see below.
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

## Stage 2e — P1-2, header artifact, ActualText, draw-order (2026-12-10)

All numbers below were measured on a fresh guide build of this branch, Chrome for Testing 157.0.8103.78;
the build fails its gate by design on stage-1 `no-ctrl-in-word` and `page-words`, so the measured artifact is
`guide-v2-ar.partial.pdf`.

### P1-2 — one annotation object per page (§12.5.2; /P is a project rule)

- **The producer was ours, not Chrome/Skia.** Chrome's raw file has **0 annotations** (links are injected by
  `build.interactivize` through PyMuPDF). `save(garbage=3)` de-duplicates identical annotation dictionaries:
  measured on a two-page fixture, **garbage=3 → 2 objects each referenced by both pages**, `garbage=2 → 4
  objects, 0 shared` (`experiments/screen-reader-2e/annot-dedup-probe.py`). The two page-independent nav
  buttons became one object each across 13 pages, with no `/P`.
- **Fix at the root:** `structure_repair.split_shared_annotations` clones a shared object before any tagging and
  `normalise` stamps `/P` on every annotation. 2d's file: **43 distinct annotations / 67 page references,
  2 shared, 40 without `/P`** → 2e: **67 distinct / 67 references, 0 shared, 0 without `/P`**. The `/Link`
  tree is one element per OBJR again (64 links), the `seen` branch is gone.
- **New gate check `annot-shared`** (screen_reader, 6th check): no annotation dictionary may be referenced
  from more than one page, `/P` must name the carrying page, and a Header-like wrong `/P` is rejected by kind.
  Five planted cases in `scripts/test_screen_reader.py` (shared, no `/P`, wrong `/P`, clean, named detail).
- **Link count:** 64 links and 64 `/Link` elements; `link_tagging_problems` still reads a `/K` array, so an
  old-shape file cannot pass silently.

### Header — `/Artifact /Pagination /Subtype /Header`

- 10 running-header MCIDs (pages 5, 6, 7, 9, 10, 12, 13, 14, 15, 16) were tagged content; `roles` reported
  **10 running-header MCIDs inside the tree**. `structure_repair.feature_header_artifact` rewrites the
  page's content stream with only the header BDC operands changed (the `/MCID` BDC becomes `/Artifact` with
  `/Type /Pagination /Subtype /Header`),
  removes the MCID's structure leaf (a bare integer under a `/NonStruct`; a semantic owner keeps its
  identity and loses only the MCID), and nulls its ParentTree slot.
- **Result:** `roles` furniture **10 → 0**; the new check `header-artifact` (7th) reads the painted text back
  out of each Header artifact and compares its page-ordered sequence with the DOM `.running-cat` strings:
  **PASS, 10/10**. Seven planted cases (missing, extra, wrong words, wrong page, wrong `/Type`, leftover
  tagged copy, two on one page), and the producer converts only page-edge MCIDs.
- `furniture-band` still holds: pagination text shows 809 → 1149 (the header's shows are now pagination), all
  inside the declared bands.

### ActualText — the blocks the text layer cannot place

- Final build: **79 blocks wrapped in `/Span /ActualText`** — measured composition: **61 non-contiguous**
  (8 of them also fail to round-trip), **4 round-trip-only** (contiguous but `invert_verified` refuses them, so
  they never become at-read units without an override) and **14 control-only** (a formatting character inside
  a word; contiguous otherwise). Classifier: `experiments/screen-reader-2e/classify_actualtext.py`. Of the 79
  Spans, **69 have a semantic immediate parent** (34 `/P` — 33 original + one fallback — 2 `/H1`, 1 `/H2`,
  28 `/LBody`, 4 `/TD`); **10 sit under a `/NonStruct`** (7 under a roleless chain inside a semantic element;
  3 under a roleless container with siblings). Their `/P` is the **actual** container, not the semantic
  ancestor (ISO 32000-1 Table 323), so `/K` and `/P` agree. **p9 mc4 has no semantic ancestor at all**, so it
  gets a **`/P` fallback** — the least-invented semantic role, the move the Standards seat sanctioned — in the
  block's own position; reading order is unchanged. Consequence, declared: `roles` reports **p 68 vs /P 69**
  (one fallback; the role pass reconciles it) and the no-semantic count is **14**. The override is the **DOM
  window's own text**, found by a character-multiset match (letters/digits/marks only) from a monotonic
  cursor, so two blocks cannot claim the same DOM text; a block with no window is left visible, never guessed
  (`experiments/screen-reader-2e/actualtext_multiset.py`: 52/54 unique before the round-trip/control classes
  joined).
- **Measured effect on `at-read`:** 2d **279/333 contiguous · sequence 0.711 · controls 28** → 2e
  **334/335 · 0.983 · controls 0**, `structure-actualtext 79`. (Both endpoints are reproducible builds; an
  intermediate header-only number is not published because no switch stops the pipeline there.) One block
  still falls out of at-read: p17 mc8 (back-cover line; its letters differ from the DOM window by the
  article `ال`, no exact match — printed, not hidden).
- **Scope stays the one declared in `STAGE2-DECISION.md` §2:** PDFium/PDFKit/MuPDF/poppler still read the
  painted `U+2060` (28/25/24/28); structure `/ActualText` is not a text-layer fix. The at-read column of
  `no-ctrl-in-word` now reads **0** because it judges the unit a structure reader speaks; the engine columns
  are unchanged. `verify_pdf`'s `no-ctrl-in-word` and `page-words` remain the stage-1 red — C1/C2 follow.

### Draw order — 82 vs 65, and 51 vs 61 (P3)

| Build | drawn MCIDs | text MCIDs | text inversions | all-MCID inversions |
| :-- | --: | --: | --: | --: |
| `1c3a991` baseline | 434 | 344 | 61 | 65 |
| 2d (`c0f48f3`) | 498 | 344 | **61** | **82** |
| 2e (this build) | 488 | 334 | **51** | **82** |

- **Why 65 → 82 (+17):** 2b's ARIA roles changed Chrome's marked-content emission: **434 → 498 drawn MCIDs,
  and all 64 additions are empty** (text MCIDs stay 344). The all-MCID metric counts adjacent pairs in the
  **unfiltered** tree sequence, so the empty MCIDs are counted there; the text-bearing metric filters to text
  before counting. The text count stayed 61, but the pair **identity** changed for 29 pairs (29 new, 29 gone)
  because Chrome also re-ordered text MCIDs; the count is stable, the list is not. This is a metric-population
  change, not a second paint defect — `render_sha` is SAME and the content is the same.
- **Why 61 → 51 after 2e:** the 10 running-header MCIDs leave the tree. The removed text pairs are exactly
  those 10 (`p5 mc32`, `p6 mc47`, `p7 mc25`, `p9 mc41`, `p10 mc53`, `p12 mc28`, `p13 mc56`, `p14 mc49`,
  `p15 mc3`, `p16 mc3`), and the all-MCID pair set is **identical** between 2d and 2e. So the governing number
  for the draw-order fix is now 51, and the 82 had no relationship to the header work.

### Gates and pixels

- veraPDF 1.30.4: guide **3b 0 · ua1 0 · 4f 6 (baseline)**; report and print the same — `VERAPDF BASELINE
  HELD` on all three.
- `render_sha --same` vs the 2d build: guide **SAME 17/17**, report **SAME 17/17**, report-print **SAME
  17/17** — the header retag and the ActualText wrap move no ink.
- `scripts/test_screen_reader.py`: all planted defects caught (annot-shared 7, header-artifact 7, plus the
  producer prune fixture).
- The producer and the gate now decode a page through one function, `page_text.read_pages` (honouring a
  marked-content `/ActualText`, the same `FontState` decoder); the 17-MCID disagreement between the two
  readers is gone by construction.
- **The pass is generic, and its second and third documents are measured too.** `report.pdf` and
  `report-print.pdf` each get **47** `/Span /ActualText` blocks: at-read **310/313 · 0.991 · controls 0**,
  `parent-tree` PASS, `annot-shared` PASS, `header-artifact` PASS 0 (no `.running-cat` in that document),
  veraPDF `3b 0 · ua1 0 · 4f 6`, and `render_sha --same` **SAME 17/17** against the 2d builds. The report/print `roles` moved 240 → 201 because 39 counted blocks now sit under a `/P` fallback and 2
  already sat inside a `/P`; the tree does carry `/H1` 13 and `/H2` 4, so it is not roleless — the remaining
  201-block role pass is the scheduled work. The report/print ActualText candidates are 47 each and all are
  wrapped: 44 under `/P` (39 of them fallbacks), 1 under `/H2`, 2 under `/NonStruct` (enclosed); `roles`
  reads **p 16 vs /P 55** and 201.
- Still red, by declaration: `at-read` 334/335 · 0.983 (one missing block, p17 mc8), `roles` 14 + the one /P
  fallback (guide) / 201 + 39 fallbacks (report and print, role pass scheduled), `draw-order` 51,
  `no-ctrl-in-word`, `page-words`, print `line-order` 0.748.

## Stage 2f — ActualText with the sentence's punctuation (2026-12-10)

The 2e review measured **49 of 79** spans dropping punctuation that is present in their own glyphs
(`.` 44, `:` 2, `»` 1, `—` 1, `)` 1). The word window fixed the first and last word; marks between
those words were already inside the slice, but a trailing full stop or a separator dash after the last
word (or an opener before the first) was outside it. ActualText replaces the whole span, so a tree-walking
reader (Acrobat; the `at-read` proxy) lost those marks; the drawn-text copy paths do not read structure
ActualText at all (see the `U+2060` paragraph below).

Fix in `structure_repair.feature_actualtext`: after the word window, compare the punctuation multiset of
the Span's own painted text (`raw`, the MCID it replaces) with the DOM slice, then extend the slice over
the spaces and exactly the missing marks (`_punctuation_counts`, `_extend_end`, `_extend_start`). A mark
the DOM does not have is not invented; `actualtext-exact` reports it.

New gate check `actualtext-exact`: for every `/Span /ActualText`, the replacement must carry exactly the
punctuation of its own glyphs and be a contiguous, non-overlapping segment of the displayed source in tree
order after NFC and space normalization (BPG §5.5.3). The monotonic source cursor rejects two spans that
both claim the same source mark. The punctuation class lives in `text_contract.punctuation` (one copy for
producer and gate). Fixtures: a dropped full stop, a dropped `)`, an equal-punctuation absent string, two
spans on one comma, and a matching control. Pure helper `actualtext_exact_findings(units, source)`;
`test_screen_reader.py` is 69 checks.

Measured after the fix:
- **49 → 0** measured by `actualtext_punct_probe.py` on the 4dcaa73 build (49 problem(s) over 79 units)
  and on this build (0); the reviewer's `pdfminer` count saw the same 49 population.
- guide `actualtext-exact` **PASS 79**; report and report-print **PASS 47** each.
- `at-read` unchanged: guide **334/335 · 0.983 · controls 0 · 79**; report/print **310/313 · 0.991 · 47**.
- `render_sha --same` vs 2d: **SAME 17/17** on all three; `test_invoice_gates.py` **278/278**.
- `parent-tree`, `annot-shared`, `header-artifact` still PASS on the three.

**This is not a `U+2060` fix.** `no-ctrl-in-word` still reports PDFium 28 · MuPDF 25 · poppler 24 on the
guide (8 · 7 · 12 on the report) because the structure `/ActualText` is read only by a tree walker
(Acrobat, `at-read`). Falcon and the copy paths read the drawn text. C1/C2 remain mandatory with the
decision file's conditions; after C1, every Span added only to hide `U+2060` is re-checked and removed if
it has no other reason.

## Stage 2g — C1: a duplicate glyph closes the gap, no U+2060 (2026-12-10)

The decision file (`reports/screen-reader-2026-12-10/2026-12-10-hermes-decision-stage2-u2060.md`) made C1 the first attempt on one gap
(page 3 «خريطة»): add a copy of the glyph to the embedded TrueType program with `hmtx` = the real
advance, draw the letter with it, keep `/W` equal to the font program (PDF/A 6.2.11.5), and leave no
invisible joiner.

**Implementation.** `FontState._duplicate_glyph` appends a copy of the glyph (same outlines, new hmtx
advance) to `glyf`/`hmtx`/`maxp`/glyph order; `FontState.want(..., width=...)` maps the alias CID through
`CIDToGIDMap` to that GID and writes the matching `/W`. `close_gaps` replaces the drawn CID with the alias
(the old path drew the letter and a hidden U+2060 copy). `FontFile2` is recompiled with fontTools and
replaced; `Length1` follows. `GAP_JOINER` is gone; the 28 gaps on the guide and 8 on the report all use C1.

**Measured (three builds, `/tmp/c1-*.pdf`)**
| Item | Guide | Report | Print |
| :-- | :-- | :-- | :-- |
| gaps closed by C1 (`gap_closed_by_width`) | 28 | 8 | 8 |
| new GIDs added to the font programs (all width aliases, not only gaps) | 103 | 166 | 167 |
| U+2060 in all six readers (total, all pages) | **0** | **0** | **0** |
| «خريطة» p3 (pdfium/pdfkit/mupdf/poppler/pdfjs) | exact 1, broken 0, spaced 0 | — | — |
| pdfminer p3 | reversed letters (known), broken 0, spaced 0, U+2060 0 | — | — |
| veraPDF 3b / ua1 / 4f | 0 / 0 / 6 (baseline held) | 0 / 0 / 6 | 0 / 0 / 6 |
| `render_sha --same` vs 2d | SAME 17/17 | SAME 17/17 | SAME 17/17 |
| `verify_pdf` | PASS (42 checks) | PASS | PASS |
| `actualtext-exact` | PASS 65 | PASS 40 | PASS 40 |
| `at-read` | 334/335 · 0.983 | 310/313 · 0.991 | 310/313 · 0.991 |
| `roles` | p 68 vs /P 69; 14 | p 16 vs /P 51; 205 | same |
| `draw-order` | 51 text / 82 all | 72 / 80 | 72 / 80 |

- **ActualText fell 79→65 and 47→40:** the spans that existed only to hide U+2060 are gone; the remaining
  spans still carry a reason (at-read unchanged, actualtext-exact passes).
- **Report/print `roles` moved 201→205 and `/P` 55→51; draw-order did not move.** The seven spans that
  existed only to hide U+2060 were removed; their blocks are now counted as text MCIDs without a semantic
  ancestor. Draw-order is 51/82 on the guide and 72/80 on report/print both before and after C1. This is the
  role work already scheduled, not a content regression: at-read and ActualText-exact are unchanged, and
  the pixels are SAME.
- **The remaining `no-ctrl-in-word` red is not U+2060.** Poppler reports one RLM (U+200F) at a line end
  on guide p2 (the basmala) and five in the report/print p2/p10 (Quran lines), where the PDF really carries
  the line-start RLM and poppler's bidi reorders it between letters. PDFium and MuPDF report 0; all six
  report U+2060 0. This is the separate line-start/bidi item, not a C1 gap.
- `test_vocalised`: `drawn-widths 0`, pixels 0, the gap fixture closes by C1 with no filler.
- `test_screen_reader` 69/69; `test_invoice_gates` 278/278.

**C1 succeeded; C2 was not tried.** The old `U+2060` branch is removed (`GAP_JOINER` deleted), and the
`strict_widths=False` width-only path remains only for its fixture and is not used by the build.

## CI closure after C1 (run 48605801197 → next)

C1 made three **intentional text-layer re-seats** fail their pins; each was re-seated only after the
idempotence and no-ink proofs, and no pin was loosened silently.

- **Text-layer parity (`test_fix_text_layer_parity.py`).** Guide/report/report-print second-pass hashes are
  now `6a74ed98…` / `f8e3dfe3…` / `6423d49e…` (were `4300b482…` / `4b093185…` / `c178e9f8…`). Proof: a
  third writer pass over the second is layer-identical (the layer hash is equal; whole-file bytes need not be equal), and the second pass renders SAME 17/17 at 150 dpi.
  najd was not rebuilt and keeps its old golden.
- **Invoice seal (`docs/invoice/layer-seal.json`).** The tailed `standard-no-crn.xml` layer moved
  `1f569fd9…`→`5fce361e…`; the second writer pass adds nothing, and the tail-after-ins mutation still
  moves the layer (`1bf9aa8b…`), so the seal still bites.
- **Conformance `poppler-bidi-decorations`.** C1 joined a heading that 2f had split on U+2060: poppler's
  output controls fell 14→12 on `mix-numbers-ltr`, but the limitation credited only `per_line=4` per line;
  with 2 lines instead of 3 the same absolute controls became 4 "defects". The control fixture was measured
  again: a simple line = 4 controls, a line with two number runs, a comma and a final period = **10**
  controls (PDFium 0 on both). The limit now excuses up to the control maximum **per line** (10), not 4, and
  it is a true per-line cap: controls piled on one line cannot unlock another line's allowance
  (`test_limits` puts all 34 on one line and still leaves 24; 10/10/14 leaves 4). `mix-numbers-ltr` bidi
  4→0; a line with 12 reader decorations is left with 2, and file-carried controls are floored separately
  (`dig-mixed-order` leaves 2, not 0 — 0 was the over-excuse symptom), so the cap still bites.

`test_invoice_layer_seal` PASS; `test_fix_text_layer_parity` PASS (guide/report/report-print); `test_limits`
PASS; `test_invoice_gates` 278/278; `test_vocalised` PASS. CI run `48605801197` is the before; the next run
is the proof.

## Next

1. Draw-order repair against the 51 text pairs (the 82 is explained above and is not a target).
2. Roles 15 (guide) and the report role pass (240).
3. Roles: 14 on the guide and 205 on report/print (the 201→205 movement is the removed U+2060-only
   spans; reparent the four MCIDs if zero semantic movement is required).
4. The poppler RLM line-start item (1 guide / 5 report-print), separate from U+2060.

**Merge:** the owner decides. This branch is not merged until the three owner conditions hold (`U+2060`
fixed, green gate, stage-3 listening test accepted by the owner). No report says otherwise.
