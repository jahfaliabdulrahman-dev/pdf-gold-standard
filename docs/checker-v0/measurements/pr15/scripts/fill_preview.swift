// PR-15 stage A — fill the empty form through PDFKit (the engine inside Preview)
// and save. This is a producer measurement, not a fix.
//
// Usage: swift fill_preview.swift <in.pdf> <out.pdf> <values.json>
// PDFKit has no `stringValue`; the widget setter is `widgetStringValue`.
import Foundation
import PDFKit

let args = CommandLine.arguments
guard args.count >= 4 else {
    fputs("usage: fill_preview <in.pdf> <out.pdf> <values.json>\n", stderr)
    exit(2)
}
let inURL = URL(fileURLWithPath: args[1])
let outURL = URL(fileURLWithPath: args[2])
let valuesURL = URL(fileURLWithPath: args[3])
let values = try JSONSerialization.jsonObject(with: Data(contentsOf: valuesURL)) as! [String: String]
guard let doc = PDFDocument(url: inURL) else {
    fputs("cannot open \(inURL.path)\n", stderr)
    exit(3)
}
var filled = 0
for i in 0..<doc.pageCount {
    guard let page = doc.page(at: i) else { continue }
    for annot in page.annotations {
        if let name = annot.fieldName, let value = values[name] {
            annot.widgetStringValue = value
            filled += 1
        }
    }
}
guard doc.write(to: outURL) else {
    fputs("write failed\n", stderr)
    exit(4)
}
print("filled \(filled) field(s) -> \(outURL.path)")
