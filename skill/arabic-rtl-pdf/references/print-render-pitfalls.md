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

## Body diacritics & `PDFKit` selection boxes
- Running `fix_text_layer` mark-hoisting / `3 Tr` start-of-line helpers over dense inline diacritics in multi-line Arabic body prose can leave `PDFKit` character/line selection boxes overhanging outside the page (`x < 0`), causing drag-selected text to drop lines on paste.
- Rule: restrict full vocalisation to isolated showcase blocks (e.g., the Basmala in `GeezaPro` listed in `VOCALISED_PAGES`), keep body prose/headings undiacritised, and audit `PDFKit` `characterBounds(at:)` / `selection(for:)` (`badX == 0`, `badLineBoxes == 0`) across every page.
- Also check display Arabic-Indic version numbers (e.g., `الإصدار ٣٫٠`) in `PDFKit`: if a sans face splits digits across the separator, set that badge in the display face (`Amiri`) on its own line separate from dates.

## Adobe Acrobat `/PageLabels` prefix hygiene
- In `postprocess.py`, NEVER stringify an integer `/St` start value into `/P`: writing both `/P "1"` and `/S /D /St 1` makes Adobe Acrobat concatenate `"1"` onto every decimal page number (`11, 12, ..., 111, 112`).
- Keep `verify_pdf.derived_page_labels()` reading `/P` ahead of `/S` numbers so prefix leaks always fail `page-labels`. When matching printed footers `1..N` in Acrobat, prefer `[(0, "D", 1)]` (prefix-only Arabic labels like `"غ"` can display as `0` in Acrobat's right-rail counter).

## Fast design iteration vs full delivery gate
- Use `python3 build.py <source.html> <preview.pdf> --fast` during visual iteration (~12–15s: runs full pipeline including `fix_text_layer` and `postprocess` without running the 39-check gate or keeping `.raw.pdf`).
- Before committing or shipping, run the full gated build (`python3 build.py` without `--fast`), parallel `scripts/gate_selftest.py`, `veraPDF`, `claim_probe`, `conformance`, and (when re-measuring locally) `scripts/checker_measure.py --reuse`.
