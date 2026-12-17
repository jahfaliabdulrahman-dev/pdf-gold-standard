// pdf.js geometry reader for the reflow gate: text runs in content/draw order with font sizes,
// plus the number of image paint operations on each page.
//
// Usage: node pdfjs_reflow.mjs <pdf> [<pdf> ...]
// Output: {"version": "6.x", "pages": {path: [{items: [...], image_ops: n}, ...]}}
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const readerDir = join(here, "..", "conformance", "readers");
const pkg = JSON.parse(readFileSync(join(readerDir, "node_modules/pdfjs-dist/package.json"), "utf8"));
const pdfjs = await import(join(readerDir, "node_modules/pdfjs-dist/legacy/build/pdf.mjs"));

const pages = {};
for (const path of process.argv.slice(2)) {
  const data = new Uint8Array(readFileSync(path));
  const doc = await pdfjs.getDocument({
    data,
    useSystemFonts: true,
    isEvalSupported: false,
    disableFontFace: true,
    verbosity: 0,
  }).promise;
  const perPage = [];
  for (let n = 1; n <= doc.numPages; n++) {
    const page = await doc.getPage(n);
    const content = await page.getTextContent();
    const items = [];
    for (const item of content.items) {
      if (typeof item.str !== "string") continue;
      if (item.str === "") continue;
      const t = item.transform;
      items.push({
        str: item.str,
        x: t[4],
        y: t[5],
        width: item.width,
        height: item.height,
        font: item.fontName,
        hasEOL: !!item.hasEOL,
      });
    }
    const ops = await page.getOperatorList();
    const O = pdfjs.OPS;
    let imageOps = 0;
    for (let i = 0; i < ops.fnArray.length; i++) {
      if (ops.fnArray[i] === O.paintImageXObject || ops.fnArray[i] === O.paintImageXObjectRepeat ||
          ops.fnArray[i] === O.paintInlineImageXObject) imageOps++;
    }
    perPage.push({ items, image_ops: imageOps });
    page.cleanup();
  }
  await doc.cleanup();
  pages[path] = perPage;
}
process.stdout.write(JSON.stringify({ version: pkg.version, pages }));
