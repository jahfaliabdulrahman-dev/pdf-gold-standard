// Producer 1 of the owner's new sample: pdf.js fills the second form and saves.
// Run from a scratch dir with pdfjs-dist installed (the legacy build is the
// engine Firefox's viewer uses; this is not driven through Firefox's UI):
//   mkdir -p /tmp/pdfjs-prod && cd /tmp/pdfjs-prod && npm install pdfjs-dist@6.5.438
//   node <repo>/docs/checker-v0/measurements/pr15b/scripts/fill_pdfjs.mjs in.pdf out.pdf
import fs from 'node:fs';
import { getDocument } from 'pdfjs-dist/legacy/build/pdf.mjs';

const data = new Uint8Array(fs.readFileSync(process.argv[2]));
const doc = await getDocument({ data }).promise;
const values = { name: 'عبدالله بن محمد الأحمد', note: 'يرجى تسليم الفاتورة قبل نهاية الشهر' };
for (let i = 1; i <= doc.numPages; i++) {
  const page = await doc.getPage(i);
  for (const a of await page.getAnnotations()) {
    if (a.subtype === 'Widget' && values[a.fieldName] !== undefined) {
      doc.annotationStorage.setValue(a.id, { value: values[a.fieldName] });
    }
  }
}
const saved = await doc.saveDocument();
fs.writeFileSync(process.argv[3], Buffer.from(saved));
console.log('wrote', process.argv[3], saved.byteLength);
