// PDFKit selection reader — the exact extraction a macOS Preview copy goes through.
//
// `PDFDocument.page(at:).selection(for: page bounds).string`. Measured 2026-12-19: this DIFFERS from
// `PDFPage.string` / `PDFDocument.string` (the conformance reader) on table rows and mixed lines —
// `page.string` reorders them, the selection keeps the visual block order the user actually copies.
// Output: JSON {path: [pageText, ...]} on stdout. Usage: swift pdfkit_selection.swift a.pdf b.pdf
import Foundation
import PDFKit

var out: [String: [String]] = [:]
for path in CommandLine.arguments.dropFirst() {
    guard let d = PDFDocument(url: URL(fileURLWithPath: path)) else { out[path] = []; continue }
    var pages: [String] = []
    for i in 0..<d.pageCount {
        if let pg = d.page(at: i), let sel = pg.selection(for: pg.bounds(for: .mediaBox)), let t = sel.string {
            pages.append(t)
        } else {
            pages.append("")
        }
    }
    out[path] = pages
}
let data = try JSONSerialization.data(withJSONObject: out, options: [])
FileHandle.standardOutput.write(data)
