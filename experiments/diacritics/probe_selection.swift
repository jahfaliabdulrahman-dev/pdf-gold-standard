// PDFKit selection-geometry probe for the diacritics fixture (Phase 1).
//
// Measures, per page, exactly the quantities PLAN.md fixed before the first run:
//   badX          characterBounds(at:) with minX < -EPS
//   badRight      characterBounds(at:) with maxX > pageWidth + EPS
//   emptyBounds   non-whitespace characters with a zero/null rect
//   badLineBoxes  selectionsByLine() line bounds out of the page (or empty while carrying text)
//   droppedLines  lines whose in-box horizontal drag returns < 1/2 of the line's base letters.
//                 CALIBRATED AFTER the first run: a page-edge drag (width−2 → 2) returned nil on 12 clean
//                 v3 lines, so the drag stays inside the line box, tries both y conventions and exempts
//                 lines under 4 base letters. PLAN.md carries the dated addendum; the number is tagged
//                 مرجّح, not مُثبت.
// Metrics count UTF-16 code units (ns.length), not grapheme clusters; base letters are counted at scalar
// level, so a vocalised letter (letter + mark) is one base letter, not zero.
//
// Usage: swift probe_selection.swift <a.pdf> [<b.pdf> ...]  -> JSON on stdout.
// A document that PDFKit cannot open is reported as {"error": ...}, never silently dropped.

import Foundation
import PDFKit

let EPS = 0.5
let v = ProcessInfo.processInfo.operatingSystemVersion
let osStamp = "macOS \(v.majorVersion).\(v.minorVersion).\(v.patchVersion)"
let kitBundle = Bundle(for: PDFDocument.self)
let kitVersion = kitBundle.infoDictionary?["CFBundleShortVersionString"] as? String ?? "unknown"
let kitBuild = kitBundle.infoDictionary?["CFBundleVersion"] as? String ?? "unknown"
let stamp = "PDFKit \(kitVersion) (build \(kitBuild)) on \(osStamp)"

func scalarName(_ ch: Character) -> String {
    let scalars = ch.unicodeScalars.map { String(format: "U+%04X", $0.value) }
    return scalars.joined(separator: "+")
}

func rectDict(_ r: CGRect) -> [String: Any] {
    ["x": Double(r.origin.x), "y": Double(r.origin.y), "w": Double(r.size.width), "h": Double(r.size.height)]
}

func isBaseScalar(_ v: UInt32) -> Bool {
    // Arabic base letters of the Uthmani text (including alef wasla U+0671); marks are excluded on purpose.
    // SCALAR level: a vocalised letter is one grapheme of two scalars (letter + mark) and must still count.
    return (0x0621...0x063A).contains(v) || (0x0641...0x064A).contains(v) || v == 0x0671
}

func scalarMultiset(_ s: String) -> [UInt32: Int] {
    var m: [UInt32: Int] = [:]
    for u in s.unicodeScalars where isBaseScalar(u.value) { m[u.value, default: 0] += 1 }
    return m
}

func commonScalars(_ a: [UInt32: Int], _ b: [UInt32: Int]) -> Int {
    var n = 0
    for (u, count) in a { n += min(count, b[u] ?? 0) }
    return n
}

func trunc(_ s: String, _ n: Int = 70) -> String {
    let t = s.replacingOccurrences(of: "\n", with: "\\n")
    return t.count <= n ? t : String(t.prefix(n)) + "…"
}

func measure(path: String) -> [String: Any] {
    guard let doc = PDFDocument(url: URL(fileURLWithPath: path)) else {
        return ["error": "PDFKit could not open the document"]
    }
    var pageRecords: [[String: Any]] = []
    var tBadX = 0, tBadRight = 0, tEmpty = 0, tBadLines = 0, tDropped = 0, tChars = 0, tNegWidth = 0
    var tCopyShort = 0, tCopyTested = 0, tCopyExempt = 0, tCopyNil = 0

    for pi in 0..<doc.pageCount {
        guard let page = doc.page(at: pi) else { continue }
        let box = page.bounds(for: .mediaBox)
        let width = box.width, height = box.height
        let text = page.string ?? ""
        let ns = text as NSString

        var badX = 0, badRight = 0, empty = 0, negWidth = 0
        var worstMinX = 0.0, worstMaxX = width, worstWidth = 0.0
        var badChars: [[String: Any]] = []
        var badCharOverflow = 0

        for i in 0..<ns.length {
            let r = page.characterBounds(at: i)
            let ch = ns.character(at: i)
            let sw = CharacterSet.whitespacesAndNewlines
            let isSpace = sw.contains(UnicodeScalar(ch) ?? UnicodeScalar(0x20)!)
            if r.isNull || r.isInfinite || r.isEmpty {
                if !isSpace { empty += 1 }
                continue
            }
            if r.size.width < 0 { negWidth += 1; worstWidth = min(worstWidth, Double(r.size.width)) }
            let overLeft = r.minX < -EPS
            let overRight = r.maxX > width + EPS
            if overLeft { badX += 1; worstMinX = min(worstMinX, Double(r.minX)) }
            if overRight { badRight += 1; worstMaxX = max(worstMaxX, Double(r.maxX)) }
            if overLeft || overRight {
                if badChars.count < 40 {
                    badChars.append(["i": i, "scalar": scalarName(Character(UnicodeScalar(ch) ?? "?")),
                                     "rect": rectDict(r), "left": overLeft, "right": overRight])
                } else { badCharOverflow += 1 }
            }
        }

        var lineRecords: [[String: Any]] = []
        var totalLines = 0
        var badLines = 0, dropped = 0, dragEmpty = 0, copyShort = 0, copyTested = 0, copyExempt = 0, copyNil = 0
        if ns.length > 0, let whole = page.selection(for: NSRange(location: 0, length: ns.length)) {
            let lines = whole.selectionsByLine()
            totalLines = lines.count
            for (li, line) in lines.enumerated() {
                let lb = line.bounds(for: page)
                let ls = line.string ?? ""
                let emptyBox = lb.isNull || lb.isInfinite || lb.isEmpty
                let out = !emptyBox && (lb.minX < -EPS || lb.maxX > width + EPS)
                let bad = out || (emptyBox && !ls.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
                if bad { badLines += 1 }

                var dragText = ""
                var dragLetters: Int? = nil
                var copyLetters: Int? = nil
                let wantLetters = scalarMultiset(ls).values.reduce(0, +)
                // RANGE-COPY (the paste path): select ALL the line's text ranges and read the strings back.
                // `range(at: 0)` alone is only the first contiguous range of a line that PDFKit may split in
                // several; the app's paste gets the whole line, so the union is the honest measurement.
                var copyShortThis = false
                if wantLetters < 4 {
                    copyExempt += 1          // no base letters, or fewer than the 4-letter ratio floor
                } else {
                    let nRanges = line.numberOfTextRanges(on: page)
                    var parts: [String] = []
                    for ri in 0..<nRanges {
                        let rng = line.range(at: ri, on: page)
                        if rng.location == NSNotFound { continue }
                        if let sel = page.selection(for: rng) { parts.append(sel.string ?? "") }
                    }
                    if parts.isEmpty {
                        copyNil += 1
                        copyShortThis = true
                    } else {
                        copyTested += 1
                        let n = commonScalars(scalarMultiset(ls), scalarMultiset(parts.joined(separator: "")))
                        copyLetters = n
                        if Double(n) / Double(wantLetters) < 0.5 { copyShortThis = true }
                    }
                }
                if copyShortThis { copyShort += 1 }
                var isDropped = false
                if !emptyBox {
                    // Points INSIDE the line's own box: PDFKit returns no selection when a point falls in the
                    // margin (measured on the clean v3 guide: a width−2 / 2 drag returned nil on 12 good
                    // lines). y is read top-down by selection(from:to:) while characterBounds is bottom-up, so
                    // both are tried and the reading that matches more of the line is kept.
                    let x0 = min(max(lb.maxX - 2.0, 2.0), width - 2.0)
                    let x1 = min(max(lb.minX + 2.0, 2.0), width - 2.0)
                    var best = ""
                    var bestN = 0
                    for y in [lb.midY, height - lb.midY] {
                        let yy = min(max(y, 1.0), height - 1.0)
                        guard let sel = page.selection(from: CGPoint(x: x0, y: yy),
                                                      to: CGPoint(x: x1, y: yy)) else { continue }
                        let t = sel.string ?? ""
                        let n = commonScalars(scalarMultiset(ls), scalarMultiset(t))
                        if n > bestN || best.isEmpty { best = t; bestN = n }
                    }
                    dragText = best
                    dragLetters = bestN
                    if wantLetters >= 4 && Double(bestN) / Double(wantLetters) < 0.5 { isDropped = true }
                    if best.isEmpty && wantLetters > 0 { isDropped = true; dragEmpty += 1 }
                } else if !ls.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                    isDropped = true
                }
                if isDropped { dropped += 1 }

                var rec: [String: Any] = ["index": li, "text": (bad || isDropped || copyShortThis) ? ls : trunc(ls),
                                          "chars": ls.count,
                                          "letters": wantLetters, "bounds": rectDict(lb),
                                          "bad": bad, "out": out, "empty": emptyBox, "dropped": isDropped,
                                          "copyShort": copyShortThis,
                                          "dragChars": dragText.count, "dragText": trunc(dragText)]
                if let c = copyLetters { rec["copyLetters"] = c }
                if let d = dragLetters { rec["dragLetters"] = d }
                // whole list only when the page is small; bad/short lines always
                if lines.count <= 30 || bad || isDropped || copyShortThis { lineRecords.append(rec) }
            }
        }

        var rec: [String: Any] = ["page": pi, "width": Double(width), "height": Double(height),
                                  "chars": ns.length, "badX": badX, "badRight": badRight,
                                  "emptyBounds": empty, "negWidth": negWidth, "worstWidth": worstWidth,
                                  "worstMinX": worstMinX, "worstMaxX": worstMaxX,
                                  "badChars": badChars, "badCharOverflow": badCharOverflow,
                                  "lineBoxes": totalLines, "lines": lineRecords,
                                  "badLineBoxes": badLines, "droppedLines": dropped, "dragEmpty": dragEmpty,
                                  "copyShortLines": copyShort, "copyTested": copyTested,
                                  "copyExempt": copyExempt, "copyNil": copyNil,
                                  "rotation": page.rotation,
                                  "boxOriginX": Double(box.minX), "boxOriginY": Double(box.minY)]
        if lineRecords.count < totalLines { rec["linesTruncated"] = true }
        pageRecords.append(rec)
        tBadX += badX; tBadRight += badRight; tEmpty += empty
        tBadLines += badLines; tDropped += dropped; tChars += ns.length
        tNegWidth += negWidth; tCopyShort += copyShort
        tCopyTested += copyTested; tCopyExempt += copyExempt; tCopyNil += copyNil
    }

    return ["pages": pageRecords, "totals": ["pages": pageRecords.count, "chars": tChars,
            "badX": tBadX, "badRight": tBadRight, "emptyBounds": tEmpty, "negWidth": tNegWidth,
            "badLineBoxes": tBadLines, "droppedLines": tDropped, "copyShortLines": tCopyShort,
            "copyTested": tCopyTested, "copyExempt": tCopyExempt, "copyNil": tCopyNil]]
}

var documents: [String: Any] = [:]
for path in CommandLine.arguments.dropFirst() {
    documents[path] = measure(path: path)
}
let out: [String: Any] = ["version": stamp, "documents": documents]
let data = try JSONSerialization.data(withJSONObject: out, options: [])
FileHandle.standardOutput.write(data)
