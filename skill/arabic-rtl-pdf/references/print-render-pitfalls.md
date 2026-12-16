# Print-render pitfalls & local PDF production

## Force independent pages (reference-style)
- Chrome PDF output leaves page presentation to the viewer; some viewers show two-up pages.
- Fix at build time via PyMuPDF: `/PageLayout /SinglePage` plus
  `/ViewerPreferences /Direction /R2L` (+ `/DisplayDocTitle true`). Verify by reading the flags back.

## The box-shadow flattening trap
- Low-alpha `box-shadow` on light pages (cards/rows/chips) can flatten in some viewers into hard,
  displaced tinted rectangles behind elements — looks like "the box lost its background".
- Can survive a raster spot-check at ~150dpi, so verify at the viewer level too.
- Rule: on light print pages use borders only — no blur/offset shadows; dark-page art glows are fine.
- Recipe: render pages, scan for tinted runs between elements, crop-zoom vs the reference
  (the reference standard uses plain borders, no shadows).

## Tagged PDF
- Chrome headless emits Tagged PDFs (accessibility structure) — no extra tooling needed.

## Art layer & pipeline
- Art (cover/dividers/back) via OpenRouter Image API — see `image` skill:
  `references/openrouter-image-api.md`; generator `gen_art.py` (repo root).
- Pipeline: designed HTML → `build.py` (base64-local fonts → Chrome headless print → PyMuPDF
  links/outline/layout flags) → deliver. Gold-standard forensics: `docs/PDF-Gold-Standard.md` (repo).

## macOS Preview (`PDFKit 27.2.1`) copy crash on bordered grid tables
- Bordered HTML tables (`border`, explicit gridlines, or tightly framed multi-column cell boxes) can trigger macOS Preview's `NSTextTable` / `NSRTFWriter` crash when copying (`Cmd+C`).
- Fix: render horizontal data tables on light pages using borderless zebra-striped rows (`.ztable` with soft alternating fills and zero cell borders/gridlines).

## Body diacritics & `PDFKit` selection boxes — a declared, measured limit
- Running `fix_text_layer` mark-hoisting / `3 Tr` start-of-line helpers over dense inline diacritics in multi-line Arabic body prose can leave `PDFKit` character/line selection boxes overhanging outside the page (`x < 0`), causing drag-selected text to drop lines on paste.
- This is not a style preference: it is a **measured limit** of the current text-layer pipeline. Measured on the real guide (`ac46134`) with a Swift `PDFKit` probe (`experiments/diacritics/probe_selection.swift`): the writer's hoisted-mark layer gives `badX = 18`, `badLineBoxes = 15`, `droppedLines = 13`, and Preview drops a full line on copy (`full`). Four independent levers were built and measured inside the project's constraints (no word lists, no special cases, no second mechanism beside a broken one), and every one failed in at least one reader or in Preview:
  1. **RLM-less, marks block after the line (H2).** `badX = 1`, `badLineBoxes = 2`, pixels identical at 150/300 dpi — but MuPDF loses the basmala marks (`vocalised` fails) and PDFium loses words ("زمردٌ داكن يقود" → "زمردٌ").
  2. **One helper per visual line (H1).** 9 bad boxes / 12 bad lines — no better than H2, and it keeps the direction character.
  3. **A hidden base-letter anchor with empty `/ActualText`.** Basmala exact, pixels identical, but `badLineBoxes = 4`, and Preview copies every diacritised word with its last letter duplicated ("نصٍّص", "حروفٌف"): **PDFKit ignores an empty `/ActualText`** and extracts the hidden duplicate glyph.
  4. **Moving only the hidden (`3 Tr`) mark copies after their base letter.** The line opens with a real letter, but a reader that reverses the visual stream puts every mark before its letter (`ِبْسِم`, `droppedLines = 27`). This failure is inherent: readers reverse the visual stream, so a copy placed after its letter comes out before it. (The measured run also changed pixels on page 5, which moving invisible copies alone cannot do: that was an implementation defect of that run, not a property of the lever, and its patch was not kept.)
- Why the two obvious repairs do not work:
  * a **zero-width direction character** (RLM) fixes MuPDF but its zero-width box still sits at the line origin, which is off-page for right-aligned body lines: `PDFKit` draws a box outside the page and Preview drops the line. Measured: removing the helper alone removes the box and the drop; why `PDFKit` builds a negative-width box for it is not proven (likely, from the input, not from `PDFKit` source).
  * **`/ActualText` is not a hiding place**: macOS Preview/PDFKit does not honour an empty `/ActualText` for extraction, so a hidden anchor becomes a duplicated character in copied text.
- Rule (the declared limit): restrict full vocalisation to isolated showcase blocks (e.g., the Basmala in `GeezaPro` listed in `VOCALISED_PAGES`), keep body prose/headings undiacritised, and audit `PDFKit` `characterBounds(at:)` / `selection(for:)` (`badX == 0`, `badLineBoxes == 0`) across every page. A future pipeline may lift this limit only by passing **all** of: the box probe, the copy probe **in Preview** (no missing **and no extra** characters), MuPDF `vocalised`, PDFium `page-words`, and 150/300 dpi pixel equality. The experiments and exact numbers live in `experiments/diacritics/`.
- Also check display Arabic-Indic version numbers (e.g., `الإصدار ٣٫٠`) in `PDFKit`: if a sans face splits digits across the separator, set that badge in the display face (`Amiri`) on its own line separate from dates.

## Adobe Acrobat `/PageLabels` prefix hygiene
- In `postprocess.py`, NEVER stringify an integer `/St` start value into `/P`: writing both `/P "1"` and `/S /D /St 1` makes Adobe Acrobat concatenate `"1"` onto every decimal page number (`11, 12, ..., 111, 112`).
- Keep `verify_pdf.derived_page_labels()` reading `/P` ahead of `/S` numbers so prefix leaks always fail `page-labels`. When matching printed footers `1..N` in Acrobat, prefer `[(0, "D", 1)]` (prefix-only Arabic labels like `"غ"` can display as `0` in Acrobat's right-rail counter).

## Fast design iteration vs full delivery gate
- Use `python3 build.py <source.html> <preview.pdf> --fast` during visual iteration (~12–15s: runs full pipeline including `fix_text_layer` and `postprocess` without running the 39-check gate or keeping `.raw.pdf`).
- Before committing or shipping, run the full gated build (`python3 build.py` without `--fast`), parallel `scripts/gate_selftest.py`, `veraPDF`, `claim_probe`, `conformance`, and (when re-measuring locally) `scripts/checker_measure.py --reuse`.

## Pure-Line Authoring Standard (قانون السطر الصافي)

Render the source text the reader will copy, not only the page they will see:

1. **One line = one direction and one weight.** Keep a bold lead-in on its own title line above the paragraph; keep Latin words, symbols, and European digits (`0–9`) out of Arabic copy lines (put `OpenType Sanitizer`, a version label, or a term on its own block/line instead). Arabic-Indic numbers follow rule 5. Where a Latin run is intentional, wrap it in `<bdi dir="ltr">` and let the `ltr-runs` gate keep it whole on one line.
2. **Sadr and ajuz on staggered lines, mirrored, with no ornament beside them.** A classical Arabic couplet puts each hemistich on its own line, never two on one horizontal line; this prevents the ajuz preceding the sadr in copy order in MuPDF, Acrobat, and pdf.js.
   - Mirror the two insets: the sadr starts from the right edge and the ajuz ends at the left edge by the same amount (`.line{text-align:right; padding-right:16mm}`, `.line.ajuz{text-align:left; padding-left:16mm; padding-right:0}`). Measured on the Najd magazine p8: 22.22 mm against 22.03 mm from the card edges.
   - No ornament hangs beside one hemistich: it breaks the balance and puts a drawing between the two in paint order. Separate couplets with vertical space (6 mm there) and centre the source line under them.
   - This is a **house rule, measured in our readers**. We found no couplet layout in ALReq or in Unicode core spec ch. 9; do not cite them for one.
3. **Strip prose diacritics.** Remove combining marks, shadda, and tanween from ordinary prose and headings to prevent Acrobat's mark misplacement; keep full vocalisation only for deliberate showcase blocks (the couplets page in the Najd magazine) and declare that exception (`VOCALISED_CLAIM=False`).
4. **Confine full vocalisation and guaranteed Arabic–Latin mixing to the EPUB 3.3 companion — apart from a declared showcase block (rule 3).** Keep the PDF text layer plain and single-direction per line; the living `EPUB 3.3` reading copy carries the full display vocalisation, declared/embedded fonts, and mixed-script reading, validated separately.
5. **One digit system in the running text, named correctly, with its own separators.**
   - For a Mashriq publication that is `٠–٩` (U+0660–U+0669). Footer page numbers sit alone in their own box and follow `professional-pdf-standard.md`, item 4: European by default, Arabic-Indic where the design chooses it, as the Najd magazine does. Never mix the two within one document's footers. Version labels, code and URLs keep their own digits, isolated as in rule 1. This is a house choice: the standards describe the systems and do not impose one.
   - Separators for `٠–٩` are U+066B ARABIC DECIMAL SEPARATOR `٫` and U+066C ARABIC THOUSANDS SEPARATOR `٬` (ALReq §6.1.3, example `١٬٢٣٤٫٥`). Not the Latin `.`/`,`, not the Arabic comma `،`.
   - **Check both code points in the `cmap` of every weight used before typing them**, or the renderer silently falls back to another font. In Najd 3.2 all five static weights carry both; `٬` sits high and `٫` sits low. That height is the font's design, not a Unicode property, so look at the render too.
   - Names, and what may be cited for them:

     | Digits | Unicode Standard (Table 9-1) and ALReq §6.1.1 | Arabic label we may print |
     | :-- | :-- | :-- |
     | `٠–٩` U+0660–U+0669 | Arabic-Indic | الأرقام العربية المشرقية |
     | `0–9` U+0030–U+0039 | European (ALReq avoids «Western Arabic» too) | الأرقام العربية الغبارية |
     | `۰–۹` U+06F0–U+06F9 | **Eastern** Arabic-Indic (Persian, Urdu) | الأرقام الفارسية والأردية |

   - The two Arabic labels are traditional Arabic usage. **Never attribute them to W3C or Unicode**: neither text contains «غبارية», Unicode keeps "Eastern" for `۰–۹`, and ALReq §6.1.1 says "Eastern Arabic Numerals" should be avoided as ambiguous. The Najd magazine p9 prints that false attribution (found 2026-12-16, correction pending).
   - Sources, read 2026-12-16: W3C ALReq `https://www.w3.org/TR/alreq/` §6.1.1–§6.1.3; Unicode 17.0 core spec ch. 9 `https://www.unicode.org/versions/Unicode17.0.0/core-spec/chapter-9/` Table 9-1; U+066B/U+066C names in `https://www.unicode.org/Public/17.0.0/ucd/NamesList.txt`.
