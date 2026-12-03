import Foundation
import PDFKit

// Producer 3 of the owner's new sample: Preview's engine (PDFKit) fills the
// second form and saves it. PDFKit is the same PDF engine Preview uses for
// forms; this is not driven through Preview's UI, and the record says so.
let args = CommandLine.arguments
guard args.count >= 3 else {
    fputs("usage: fill_pdfkit.swift in.pdf out.pdf\n", stderr)
    exit(2)
}
let inURL = URL(fileURLWithPath: args[1])
let outURL = URL(fileURLWithPath: args[2])
guard let doc = PDFDocument(url: inURL) else {
    fputs("cannot open \(inURL.path)\n", stderr)
    exit(1)
}
let values = [
    "name": "عبدالله بن محمد الأحمد",
    "note": "يرجى تسليم الفاتورة قبل نهاية الشهر",
]
var seen: [String] = []
for i in 0..<doc.pageCount {
    guard let page = doc.page(at: i) else { continue }
    for annot in page.annotations {
        let fn = annot.fieldName ?? "-"
        seen.append("page \(i + 1): \(fn) type=\(annot.widgetFieldType.rawValue) value=\(annot.widgetStringValue ?? "-")")
        if let v = values[fn] {
            annot.widgetStringValue = v
        }
    }
}
for line in seen { print(line) }
if doc.write(to: outURL) {
    print("wrote \(outURL.path)")
} else {
    fputs("write failed\n", stderr)
    exit(1)
}
