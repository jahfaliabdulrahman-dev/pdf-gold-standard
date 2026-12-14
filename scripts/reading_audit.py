#!/usr/bin/env python3
"""Find the reading defects @Voice exposes in a built PDF — and prove the detector bites.

THE SEVEN CATEGORIES (each is a measured geometry rule, not a vocabulary guess)
  1. lone-punctuation      a VISIBLE row that is punctuation only. The F-5 separators are `3 Tr` (invisible), so
                           the shipped guide/report must score 0; a build that paints them visibly
                           (`report-table-comma-y10.pdf`) score 48.
  2. orphan-fragment       a short paragraph ending in a comma whose predecessor has no sentence terminator —
                           the @Voice line-gap rule cut one sentence into two blocks. The calibrated gap is
                           14.0 text units (= 10.5 pt), separating «المتصاعدة ،» (14.25 units) from
                           «خمسة أضعاف ،» (13.50 units, merged).
  3. rotated-text-drop-risk  a run whose text matrix is not horizontal (|sin θ| > 0.01). @Voice drops such runs:
                           the report's cover lost «المقلوب», page 4 lost «التشخيص», page 7 lost «والإثبات».
  4. late-heading          the running header (or a heading) is painted after the page's body text in draw order.
                           The baseline is measured per document; only a NEW late page is a regression.
  5. sibling-split-risk    two short sibling rows (a colour name and its hex value) sit within the merge gap, so
                           the paragraph simulator merges them although @Voice split one of the six cards.
  6. weird-char            U+FFFD / PUA / C0-C1 control characters in the PDF text.
  7. missing-source-text   any word the structure-tagged reading drops.

CALIBRATION
`--reference-epub` reads the owner's private @Voice exports (never committed) and prints the paragraph counts
page by page against the simulator. The totals are the document's real paragraph count (guide 228, report 138,
including the empty `<p>` elements @Voice emits). The acceptance is "measured and reported", not "equal":
the report publishes every page's delta.

USAGE
    python3 scripts/reading_audit.py guide-v2-ar.pdf --spec nav_spec --json audit.json
    python3 scripts/reading_audit.py report.pdf --reference-epub /private/report-atvoice.epub
"""
import argparse
import json
import re
import sys
import zipfile
import html
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import reading_pdf  # noqa: E402

# The measured @Voice merge threshold: 14.0 text-space units at a 9.2 pt face (the owner's calibration), i.e.
# 10.5 pt in the PDF's own coordinates. Both sides are real gaps in this repository: «المتصاعدة ،» is 14.25
# units away from its predecessor (split) and «خمسة أضعاف ،» is 13.50 (merged). The threshold sits between them.
MERGE_GAP_UNITS = 14.0
PUNCTUATION_ONLY = re.compile(r"^[\s\u060c\u061b\u061f,.;:!?…·\-–—]+$")
TERMINAL = ".!?؟:؛"
HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")


def load_spec(name):
    import importlib
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    return importlib.import_module(name)


def rows_of(chars, furniture=()):
    """Visual rows (same baseline), top first, each row carrying its chars and its visible-only text.

    A rotated run is one row per marked-content block: at 6° its letters span ~12 pt of y, and a y-band would cut
    «التشخيص» into «التشخي» + «ص» — which then reads as two orphan fragments in the audit.
    """
    kept = [c for c in chars if not any(low <= c["y"] <= high for low, high in furniture)]
    raw = reading_pdf.line_groups(kept)
    out = []
    for row in raw:
        out.append({
            "chars": row,
            "y": sum(c["y"] for c in row) / len(row),
            "x0": min(c["x0"] for c in row), "x1": max(c["x1"] for c in row),
            "size": max(c["size"] for c in row),
            "text": reading_pdf.assemble_text(row, drop_separators=False),
            "visible": reading_pdf.assemble_text([c for c in row if c["mode"] != 3], drop_separators=False),
        })
    return out


def paragraph_groups(rows):
    """Merge rows into paragraphs with the calibrated @Voice gap, per column.

    A page can interleave two columns row by row (the reader matrix on guide page 10 does): «مضاعفة الترتيب…»
    at y=493.17 and «خمسة أضعاف ،» at y=479.67 are consecutive in the RIGHT column but a LEFT-column row sits
    between them in global y order. Comparing only the immediately preceding row split a paragraph @Voice keeps
    whole. So the predecessor is the nearest earlier row that shares the column (x-overlap >= 30%), and the gap
    is measured to THAT row.
    """
    groups = []
    for row in rows:
        best = None
        for group in groups:
            last = group[-1]
            gap = last["y"] - row["y"]
            if gap < 0 or gap > MERGE_GAP_UNITS:
                continue
            overlap = min(last["x1"], row["x1"]) - max(last["x0"], row["x0"])
            width = min(last["x1"] - last["x0"], row["x1"] - row["x0"])
            sizes = (last["size"], row["size"])
            if overlap > 0.3 * max(width, 1.0) and max(sizes) <= 1.2 * min(sizes):
                if best is None or gap < best[0]:
                    best = (gap, group)
        if best is not None:
            best[1].append(row)
        else:
            groups.append([row])
    return groups


def group_text(group):
    return reading_pdf.assemble_text([c for row in group for c in row["chars"]], drop_separators=False)


def reference_counts(path):
    """{page: count} from an @Voice export: every <p>, including the empty ones @Voice emits."""
    with zipfile.ZipFile(path) as zf:
        name = next(n for n in zf.namelist() if n.endswith("part_0001.html"))
        text = zf.read(name).decode("utf-8")
    counts = {}
    current = 1
    for match in re.finditer(r"<p\b[^>]*>(.*?)</p>", text, re.S):
        body = match.group(1)
        pagebreak = re.search(r'epub:type="pagebreak"[^>]*title="(\d+)"', body)
        if pagebreak:
            current = int(pagebreak.group(1))
        counts[current] = counts.get(current, 0) + 1
    return counts


def reference_paragraphs_by_page(path):
    """{page: [paragraph texts]} from an @Voice export (empty <p> elements are kept as '')."""
    with zipfile.ZipFile(path) as zf:
        name = next(n for n in zf.namelist() if n.endswith("part_0001.html"))
        text = zf.read(name).decode("utf-8")
    out = {}
    current = 1
    for match in re.finditer(r"<p\b[^>]*>(.*?)</p>", text, re.S):
        body = match.group(1)
        pagebreak = re.search(r'epub:type="pagebreak"[^>]*title="(\d+)"', body)
        if pagebreak:
            current = int(pagebreak.group(1))
        value = html.unescape(re.sub(r"<[^>]+>", "", body)).strip()
        out.setdefault(current, []).append(re.sub(r"\s+", " ", value))
    return out


def audit(pdf_path, spec, reference=None):
    pages = reading_pdf.read_pages(pdf_path)
    tree, _ = reading_pdf.structure(pdf_path)
    furniture = tuple(getattr(spec, "FURNITURE_BANDS", ()))
    findings = {"lone-punctuation": [], "orphan-fragment": [], "rotated-text-drop-risk": [],
                "late-heading": [], "sibling-split-risk": [], "weird-char": [], "missing-source-text": []}
    simulated = {}
    total_rows = 0
    for pno, page in enumerate(pages):
        cover = len(pages) > 2 and pno in (0, len(pages) - 1)
        bands = () if cover else furniture
        # Only the F-5 separator is invisible text that must leave the geometry. Spaces and ligature letters are
        # painted `3 Tr` too (the text-layer repair keeps them selectable), so "drop every invisible char" removes
        # the spaces and letters themselves — measured: «لا نصلح» became «انصلح».
        group_chars = [c for c in page["chars"] if not (c["text"] == "\u060c" and c["mode"] == 3)]
        rows = rows_of(group_chars, bands)
        total_rows += len(rows)
        groups = paragraph_groups(rows)
        simulated[pno + 1] = len(groups)

        # 1 — lone punctuation
        for row in rows:
            value = row["visible"].strip()
            if value and PUNCTUATION_ONLY.match(value):
                findings["lone-punctuation"].append({"page": pno + 1, "text": value,
                                                     "y": round(row["y"], 2), "mode": "visible"})
        # The F-5 separator is invisible text, but @Voice does not honour `3 Tr`: it either merges the separator's
        # line into the cell (shipped descent 5.87–6.75 units → attached) or makes it a paragraph of its own
        # (the y10 variant's descent 8.17–8.47 → lone). The measured boundary is 7.0 units; a separator within
        # 7.0 units of a text row's baseline and within 12 pt horizontally belongs to that row, otherwise it is
        # a lone punctuation paragraph. No @Voice export of y10 exists, so this is a measured two-point bound,
        # not a reconstructed paragraph rule — and the report says so.
        separator_chars = [c for c in page["chars"] if c["text"] == "\u060c"]
        for sep_row in rows_of(separator_chars, bands):
            candidates = []
            for row in rows:
                horizontal = min(row["x1"], sep_row["x1"]) + 12.0 - max(row["x0"], sep_row["x0"])
                vertical = abs(row["y"] - sep_row["y"])
                if horizontal > 0 and vertical <= 20.0:
                    candidates.append(vertical)
            nearest = min(candidates) if candidates else None
            if nearest is None or nearest > 7.0:
                for ch in sep_row["chars"]:
                    findings["lone-punctuation"].append({"page": pno + 1, "text": "\u060c",
                                                         "y": round(ch["y"], 2), "mode": "separator"})

        # 2 — orphan fragment: a short, body-sized, narrow block cut from a sentence whose predecessor does not end
        #     a sentence. The visible word is «المتصاعدة»; the comma @Voice shows after it is the invisible F-5
        #     separator, so requiring a comma would miss the very defect this category exists for.
        body_sizes = sorted(row["size"] for row in rows)
        median_size = body_sizes[len(body_sizes) // 2] if body_sizes else 12.0
        headings = {row["text"].strip() for row in rows if row["size"] >= 1.25 * median_size}
        for index, group in enumerate(groups):
            if cover:
                continue
            text = group_text(group).strip()
            glyphs = len(text.replace(" ", ""))
            width = group[0]["x1"] - group[0]["x0"]
            if not text or glyphs > 24 or group[0]["size"] >= 1.25 * median_size:
                continue
            if not any("\u0600" <= ch <= "\u06FF" for ch in text) and not text.endswith(("\u060c", ",")):
                continue
            if width > 0.45 * page["page_width"] or text in headings:
                continue
            previous = None
            for candidate in reversed(groups[:index]):
                last = candidate[-1]
                overlap = min(last["x1"], group[0]["x1"]) - max(last["x0"], group[0]["x0"])
                if overlap > 0:
                    previous = candidate
                    break
            if previous is None:
                continue
            predecessor = group_text(previous).strip()
            if not predecessor or predecessor.endswith(tuple(TERMINAL)):
                continue
            if previous[0]["x1"] - previous[0]["x0"] > 0.45 * page["page_width"]:
                continue
            gap = previous[-1]["y"] - group[0]["y"]
            if gap > 15.0:
                continue
            findings["orphan-fragment"].append({"page": pno + 1, "text": text[-40:],
                                                "predecessor": predecessor[-40:], "gap_units": round(gap, 2),
                                                "visible_comma": text.endswith(("\u060c", ","))})

        # 3 — rotated runs
        rotated = {}
        for ch in page["chars"]:
            if abs(ch["angle"]) > 0.5:
                rotated.setdefault(ch["mcid"], []).append(ch)
        for mcid, group in rotated.items():
            value = reading_pdf.assemble_text(group).strip()
            if value:
                findings["rotated-text-drop-risk"].append({"page": pno + 1, "text": value,
                                                           "angle": round(group[0]["angle"], 2)})

        # 4 — late heading / running header (draw order). Two kinds: a running header in the band, and a real
        # H1/H2 block whose first glyph is painted after the page's body text starts.
        body = [c for c in page["chars"] if not any(low <= c["y"] <= high for low, high in bands)]
        header_bands = () if not bands else (tuple(bands) + ((765, 815),) if not any(low >= 700 for low, _ in bands) else tuple(bands))
        header = [c for c in page["chars"] if any(low <= c["y"] <= high for low, high in header_bands) and c["y"] > 765]
        if body and header:
            header_index = min(c["index"] for c in header)
            body_index = min(c["index"] for c in body)
            if header_index > body_index:
                findings["late-heading"].append({"page": pno + 1, "kind": "running-header",
                                                 "header_index": header_index, "body_index": body_index})
        heading_groups = []
        for block in reading_pdf.page_blocks(tree, pno):
            role = block.get("role")
            if role in ("/H1", "/H2"):
                owned = [c for c in reading_pdf.element_chars(block, page["chars"]) if c["text"].strip()]
                if owned:
                    heading_groups.append((role, owned))
        if heading_groups:
            heading_indexes = {c["index"] for _, owned in heading_groups for c in owned}
            heading_index = min(index for index in heading_indexes)
            body_text = [c for c in body if c["text"].strip() and c["index"] not in heading_indexes]
            if body_text and heading_index > min(c["index"] for c in body_text):
                role = min(heading_groups, key=lambda item: min(c["index"] for c in item[1]))[0]
                findings["late-heading"].append({"page": pno + 1, "kind": f"heading-{role[-2:].lower()}",
                                                 "level": role[-1], "heading_index": heading_index,
                                                 "body_index": min(c["index"] for c in body_text)})

        # 6 — weird characters
        for ch in page["chars"]:
            code = ord(ch["text"])
            if ch["text"] == "\ufffd" or 0xE000 <= code < 0xF900 or (code < 32 and ch["text"] not in "\t\r\n"):
                findings["weird-char"].append({"page": pno + 1, "codepoint": f"U+{code:04X}", "mcid": ch["mcid"]})

        # 6b — text present on the page but absent from the structure-tagged blocks
        page_words = set(re.findall(r"[\w\u0600-\u06FF]{3,}", reading_pdf.assemble_text(
            [c for c in group_chars if not any(low <= c["y"] <= high for low, high in bands)])))
        tagged_words = set()
        for block in reading_pdf.page_blocks(tree, pno):
            tagged_words |= set(re.findall(r"[\w\u0600-\u06FF]{3,}", reading_pdf.assemble_text(
                reading_pdf.element_chars(block, page["chars"]), drop_separators=True)))
        missing = sorted(word for word in page_words if word not in tagged_words and word[::-1] not in tagged_words)
        if missing:
            findings["missing-source-text"].append({"page": pno + 1, "words": missing[:8], "count": len(missing)})

    # 5 — sibling split risk: a colour name and its hex value on adjacent rows. The geometry says "merge"
    #     (gap 12.75 units < 14.0), and @Voice merged five of the six cards — but split the first one anyway.
    #     The finding records both facts instead of pretending the gap rule predicts the split.
    reference_paragraphs = {}
    if reference is not None:
        reference_paragraphs = reference_paragraphs_by_page(reference)
    for pno, page in enumerate(pages):
        rows = rows_of([c for c in page["chars"] if not (c["text"] == "\u060c" and c["mode"] == 3)],
                       () if (len(pages) > 2 and pno in (0, len(pages) - 1)) else furniture)
        for row_index in range(1, len(rows)):
            label_row, value_row = rows[row_index - 1], rows[row_index]
            gap = label_row["y"] - value_row["y"]
            if not 0 < gap <= 20:
                continue
            # ASCII runs in the value row, left→right: a hex value is one run of seven chars.
            ascii_chars = sorted([c for c in value_row["chars"] if c["text"].isascii() and not c["text"].isspace()],
                                 key=lambda c: c["x0"])
            runs = []
            for ch in ascii_chars:
                if runs and ch["x0"] - runs[-1][-1]["x1"] <= 0.25 * ch["size"]:
                    runs[-1].append(ch)
                else:
                    runs.append([ch])
            for run in runs:
                token = "".join(c["text"] for c in run)
                if not HEX.match(token):
                    continue
                x0 = min(c["x0"] for c in run)
                x1 = max(c["x1"] for c in run)
                label_chars = sorted(label_row["chars"], key=lambda c: c["x0"])
                label_runs = []
                for ch in label_chars:
                    if label_runs and ch["x0"] - label_runs[-1][-1]["x1"] <= 2.5 * ch["size"]:
                        label_runs[-1].append(ch)
                    else:
                        label_runs.append([ch])
                label = ""
                for run in label_runs:
                    run_x0 = min(c["x0"] for c in run)
                    run_x1 = max(c["x1"] for c in run)
                    if min(run_x1, x1) - max(run_x0, x0) > 0:
                        label = reading_pdf.assemble_text(run).strip()
                        break
                if not label:
                    continue
                split = any(p.strip() == token for p in reference_paragraphs.get(pno + 1, []))
                findings["sibling-split-risk"].append({
                    "page": pno + 1, "label": label, "hex": token, "gap_units": round(gap, 2),
                    "merged_by_simulation": gap <= MERGE_GAP_UNITS,
                    "atvoice_split": split,
                })
    return pages, findings, simulated, total_rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pdf")
    parser.add_argument("--spec", default=os.environ.get("PDF_SPEC", "nav_spec"))
    parser.add_argument("--json", help="write the findings and calibration here")
    parser.add_argument("--reference-epub", help="local-only @Voice export used to calibrate paragraph counts")
    parser.add_argument("--baseline", help="JSON with accepted late-heading pages per document")
    parser.add_argument("--expect", action="append", default=[], metavar="CATEGORY=N",
                        help="assert a finding count (e.g. rotated-text-drop-risk=3); repeatable")
    args = parser.parse_args()

    spec = load_spec(args.spec)
    pages, findings, simulated, total_rows = audit(args.pdf, spec, args.reference_epub)
    page_count = len(pages)

    calibration = None
    if args.reference_epub:
        reference = reference_counts(args.reference_epub)
        deltas = []
        for page in range(1, page_count + 1):
            expected = reference.get(page, 0)
            got = simulated.get(page, 0)
            deltas.append({"page": page, "reference": expected, "simulated": got, "delta": got - expected})
        calibration = {
            "reference_total": sum(reference.values()),
            "simulated_total": sum(simulated.values()),
            "exact_pages": sum(1 for row in deltas if row["delta"] == 0),
            "mean_abs_delta": round(sum(abs(row["delta"]) for row in deltas) / max(len(deltas), 1), 2),
            "pages": deltas,
        }

    if args.baseline and not os.path.isfile(args.baseline):
        parser.error(f"--baseline file not found: {args.baseline}")
    baseline_pages = None
    if args.baseline:
        with open(args.baseline, encoding="utf-8") as fh:
            baseline_data = json.load(fh)
        document = os.path.basename(args.pdf)
        if document not in baseline_data:
            parser.error(f"--baseline has no entry for {document!r} — a missing key would silently disable the gate")
        baseline_pages = set(baseline_data[document].get("late-heading", []))
    late_pages = {row["page"] for row in findings["late-heading"]}
    late_regressions = sorted(late_pages - baseline_pages) if baseline_pages is not None else []

    print(f"document: {os.path.basename(args.pdf)}  pages={page_count}  rows={total_rows}")
    for name in ("lone-punctuation", "orphan-fragment", "rotated-text-drop-risk", "late-heading",
                 "sibling-split-risk", "weird-char", "missing-source-text"):
        print(f"{name}: {len(findings[name])}")
    if late_regressions:
        print(f"late-heading REGRESSION (not in baseline): pages {late_regressions}")
    if calibration:
        print(f"calibration: @Voice {calibration['reference_total']} vs simulated {calibration['simulated_total']} "
              f"(exact pages {calibration['exact_pages']}/{page_count}, mean |delta| {calibration['mean_abs_delta']})")

    if args.json:
        payload = {"document": os.path.basename(args.pdf), "pages": page_count, "findings": findings,
                   "simulated_paragraphs": simulated, "calibration": calibration,
                   "late_heading_baseline": sorted(baseline_pages) if baseline_pages is not None else None,
                   "late_heading_regressions": late_regressions}
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)

    failed = False
    for expectation in args.expect:
        name, _, value = expectation.partition("=")
        if name not in findings:
            print(f"UNKNOWN CATEGORY {name}", file=sys.stderr)
            failed = True
        elif len(findings[name]) != int(value):
            print(f"EXPECTATION FAILED {name}: {len(findings[name])} != {value}", file=sys.stderr)
            failed = True
    if late_regressions:
        failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
