// Dump PDFKit's view of a character range: index, scalar, characterBounds, and the page.string around it.
// Usage: swift probe_chars.swift <pdf> <page-index> <start> <count>
// Read-only instrument for the diacritics attribution; not a gate.

import Foundation
import PDFKit

let a = CommandLine.arguments
guard a.count == 5, let pi = Int(a[2]), let start = Int(a[3]), let count = Int(a[4]) else {
    FileHandle.standardError.write("usage: probe_chars <pdf> <page> <start> <count>\n".data(using: .utf8)!)
    exit(2)
}
guard let doc = PDFDocument(url: URL(fileURLWithPath: a[1])), let page = doc.page(at: pi) else {
    print("{\"error\":\"cannot open\"}"); exit(1)
}
let text = page.string ?? ""
let ns = text as NSString
let lo = max(0, start - 12), hi = min(ns.length, start + count + 12)
let context = ns.substring(with: NSRange(location: lo, length: hi - lo))
var chars: [[String: Any]] = []
for i in max(0, start)..<min(ns.length, start + count) {
    let r = page.characterBounds(at: i)
    let ch = ns.character(at: i)
    let scalar = String(format: "U+%04X", ch)
    chars.append(["i": i, "scalar": scalar,
                  "rect": ["x": r.origin.x, "y": r.origin.y, "w": r.size.width, "h": r.size.height]])
}
let out: [String: Any] = ["page": pi, "chars": chars,
                          "contextStart": lo, "context": context]
let data = try JSONSerialization.data(withJSONObject: out, options: [.prettyPrinted])
FileHandle.standardOutput.write(data)
