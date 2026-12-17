// pdf.js as a READER, not a fixer: whatever `getTextContent()` gives, with `hasEOL` to rebuild the lines.
// No BiDi normalisation, no reordering, no trimming of Arabic — a reader that repairs cannot be measured
// against the others, and this one is here to be measured.
//
// Usage: node pdfjs_text.mjs <path> [<path> ...]
// Output: {"version": "6.5.438", "pages": {path: [[line, ...], ...]}, "texts": {path: "..."}}
//
// One process for the whole batch (the same shape as `pdfkit_text.swift`): pdf.js keeps font caches between
// documents, so a per-file process would pay for the same parse twice.
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

// The explicit `arabic-pdf-check install-pdfjs` command runs `npm ci` from the shipped lockfile into the
// cache (never site-packages); the CLI always hands that cache path in `ARABIC_PDF_CHECK_PDFJS_MODULES`.
// There is no site-packages or checkout-local node_modules fallback.
const modules = process.env.ARABIC_PDF_CHECK_PDFJS_MODULES;
if (!modules) {
  console.error("ARABIC_PDF_CHECK_PDFJS_MODULES is not set — run pdf.js through arabic-pdf-check");
  process.exit(2);
}
const pkg = JSON.parse(readFileSync(join(modules, "pdfjs-dist/package.json"), "utf8"));

// The legacy build runs on Node without a DOM; the modern one expects browser globals.
const pdfjs = await import(pathToFileURL(join(modules, "pdfjs-dist/legacy/build/pdf.mjs")).href);

const pages = {};
const texts = {};

for (const path of process.argv.slice(2)) {
  const data = new Uint8Array(readFileSync(path));
  const doc = await pdfjs.getDocument({
    data,
    useSystemFonts: true,
    isEvalSupported: false,       // a reader of untrusted files must not eval
    disableFontFace: true,
    verbosity: 0,
  }).promise;
  const perPage = [];
  for (let n = 1; n <= doc.numPages; n++) {
    const page = await doc.getPage(n);
    const content = await page.getTextContent();
    let line = "";
    const lines = [];
    for (const item of content.items) {
      if (typeof item.str !== "string") continue;      // marked-content markers carry no text
      line += item.str;
      if (item.hasEOL) {
        lines.push(line);
        line = "";
      }
    }
    if (line !== "") lines.push(line);
    perPage.push(lines);
    page.cleanup();
  }
  await doc.cleanup();              // pdf.js v6: `destroy` moved off the document proxy; cleanup frees the pages
  pages[path] = perPage;
  texts[path] = perPage.map((l) => l.join("\n")).join("\n");
}

process.stdout.write(JSON.stringify({ version: pkg.version, pages, texts }));
