#!/usr/bin/env python3
"""F2D Phase A2 — the three surgical probes the supervisor asked for, as one re-runnable command.

Each probe is an A/B on an ALREADY-BUILT invoice: the mutation is applied to a copy, and the copy
must pass four gates before its text is believed (pixels, six readers, tagged text, veraPDF).
Nothing here touches a production file.

  probe 1  the address tail `SA ،12345 ،Riyadh`      -> three RLM placements
  probe 2  the brackets in `(700)`                    -> LRM marks, and /ActualText removed
  probe 3  the missing space in `بأقصىسرعة`           -> a real space glyph, and the char array

The result is a NEGATIVE-first report: a variant that changes nothing is as valuable as one that
works, and it is written down with the numbers that show it.

Run:  .venv/bin/python experiments/f2d/f2d_probe_a2.py
In:   ~/.hermes/cache/scratch/f2d-work/*.pdf   (built by f2d_phasea.py)
Out:  experiments/f2d/probe-a2.json, probe-a2.txt
"""
from __future__ import annotations

import json
import os
import re
import sys

PROJ = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path[:0] = [PROJ, os.path.join(PROJ, "scripts"), os.path.join(PROJ, "experiments", "f2c"),
                os.path.join(PROJ, "experiments", "f2d")]

import pypdfium2 as pdfium  # noqa: E402
import pikepdf  # noqa: E402

from f2d_marks import (PageBlocks, add_marks, mcid_contains,  # noqa: E402
                       pixel_gate, readers_text, strip_actualtext, verapdf_rules)

WORK = os.path.expanduser("~/.hermes/cache/scratch/f2d-work")
OUT_JSON = os.path.join(PROJ, "experiments", "f2d", "probe-a2.json")
OUT_TXT = os.path.join(PROJ, "experiments", "f2d", "probe-a2.txt")
READERS = ("pdfium", "pdfkit", "poppler", "mupdf", "pdfminer", "pdfjs")
NEEDLE2 = "الرقم الموحد"


def built(name: str) -> str:
    path = os.path.join(WORK, f"{name}.pdf")
    if not os.path.exists(path):
        raise SystemExit(f"missing {path} — run experiments/f2d/f2d_phasea.py first")
    return path


def tail_site(name: str) -> dict:
    """The seller's tail run: the blocks spelling `SA … 12345 … <city>` with no Arabic LETTER.

    Two traps, both measured: Chrome splits one visual line into one text object per run, and the
    buyer's address shares the seller's baseline. So the site is the shortest contiguous run of
    blocks on that baseline that spells the tail. U+060C (the Arabic comma) is punctuation, not an
    RTL letter — testing `0x0600 <= ch <= 0x06FF` would reject every candidate.
    """
    def is_arabic_letter(ch: str) -> bool:
        return "\u0620" <= ch <= "\u065f" and ch.isalpha()

    pdf = pikepdf.open(built(name))
    try:
        blocks = PageBlocks(pdf, pdf.pages[0])
        by_y: dict[float, list] = {}
        for row in blocks.rows:
            if row["glyphs"]:
                by_y.setdefault(round(row["glyphs"][0]["y"], 1), []).append(row)
        candidates = []
        for y, rows in by_y.items():
            rows.sort(key=lambda row: min(g["x"] for g in row["glyphs"]))
            for start in range(len(rows)):
                for end in range(start + 1, len(rows) + 1):
                    glyphs = [g for row in rows[start:end] for g in row["glyphs"]]
                    text = "".join(g["ch"] for g in glyphs)
                    if any(is_arabic_letter(ch) for ch in text):
                        break                     # extending further cannot remove the Arabic
                    # The tail is a comma-separated run with no Arabic LETTER: at least two
                    # Arabic commas, the country token and a digit group. Requiring the city by
                    # name made the probe miss Simplified_Invoice, whose city differs.
                    if text.count("،") < 2 or "SA" not in text:
                        continue
                    if text.rstrip().endswith("،"):
                        continue              # a run that stops on a comma has not reached a segment
                    if not any(ch.isdigit() for ch in text):
                        continue
                    candidates.append({"y": y, "left": min(g["x"] for g in glyphs),
                                       "right": max(g["x"] for g in glyphs),
                                       "size": max(g["size"] for g in glyphs),
                                       "blocks": end - start, "painted": text})
        if not candidates:
            raise SystemExit(f"{name}: no tail run found on any baseline")
        # The SHORTEST run is the seller's tail: every longer run merely glues the buyer's address
        # on, and picking one of those would move the anchors to the wrong half of the page.
        shortest = min(c["blocks"] for c in candidates)
        best = [c for c in candidates if c["blocks"] == shortest]
        if len(best) > 1:
            # The buyer's address shares the shape of the seller's tail. Both are real instances of
            # the same defect, so the probe takes the RIGHTMOST one deterministically and records
            # that the file carries more than one.
            best = sorted(best, key=lambda c: c["left"])[-1:]
            best[0]["sibling_tails"] = len(candidates)
        return best[0]
    finally:
        pdf.close()


def lines_with(text: str, needle: str) -> list[str]:
    """Every line carrying `needle` as a PHRASE (its tokens, consecutively, in order).

    Two instrument defects are paid for here, both measured:
      · a plain substring match found `12345` inside the invoice number `7001234567`;
      · a single-token match made `NEEDLE2 = "الرقم الموحد"` — a two-word phrase — impossible to
        satisfy, so probe 2 published six empty strings per variant while the report quoted numbers.
    Returning a LIST (not the first hit, not "") is deliberate: the caller must face multiplicity
    and absence instead of receiving a plausible line.
    """
    want = [tok for tok in re.split(r"[^\w]+", needle) if tok]
    if not want:
        raise ValueError(f"needle {needle!r} has no tokens")
    hits: list[str] = []
    for line in text.splitlines():
        tokens = [tok for tok in re.split(r"[^\w]+", line) if tok]
        for start in range(len(tokens) - len(want) + 1):
            if tokens[start:start + len(want)] == want:
                hits.append(line)
                break
    return hits


def one_line(text: str, needle: str, who: str) -> str:
    """The single line carrying the phrase — absence and ambiguity are both named refusals."""
    hits = lines_with(text, needle)
    if not hits:
        raise SystemExit(f"{who}: no line carries {needle!r} — the instrument found nothing, "
                         f"so nothing about this reader may be claimed")
    if len(hits) > 1:
        raise SystemExit(f"{who}: {len(hits)} lines carry {needle!r}: {[h[:50] for h in hits]}")
    return hits[0]


def read_all(path: str) -> dict:
    raw = readers_text(path)
    out = {}
    for name in READERS:
        rec = raw[name]
        out[name] = {"ran": rec["ran"], "why": rec.get("why")} if not rec["ran"] else {
            "ran": True, "text": rec["text"]}
    return out


def bracket_state(text: str) -> dict:
    """Classify each line that shows the `700` group WITH parentheses, by ORDER not by a needle.

    A needle cannot carry this: three readers store the Arabic label in presentation forms, and the
    line splits differently per reader. Two further traps are measured, not assumed:
      · PDFium writes `الرقم الموحد) 700(` — the pair is separated by a space;
      · poppler wraps each run in U+202A..U+202E, so its raw line is `(  )700` and a substring test
        sees no pair at all.
    So the direction controls are stripped first, and the three positions are compared:
    `(` before `700` before `)` is CORRECT; the reverse is MIRRORED; anything else is AMBIGUOUS and
    is reported as such rather than scored either way.
    """
    controls = "".join(chr(cp) for cp in (*range(0x202A, 0x202F), *range(0x2066, 0x206A)))
    lines = [line for line in text.splitlines()
             if "700" in line and ("(" in line or ")" in line)]
    verdicts = []
    for line in lines:
        clean = line
        for ch in controls:
            clean = clean.replace(ch, "")
        open_at, close_at, num_at = clean.find("("), clean.find(")"), clean.find("700")
        if open_at < 0 or close_at < 0 or num_at < 0:
            verdicts.append("ambiguous")
        elif open_at < num_at < close_at:
            verdicts.append("correct")
        elif close_at < num_at < open_at:
            verdicts.append("mirrored")
        else:
            verdicts.append("ambiguous")
    if "mirrored" in verdicts:
        state = "mirrored"
    elif "correct" in verdicts:
        state = "correct"
    else:
        state = "ambiguous" if verdicts else "absent"
    return {"lines": lines, "verdicts": verdicts, "state": state}


def bracket_row(path: str) -> dict:
    texts = read_all(path)
    out = {}
    for name, rec in texts.items():
        out[name] = (f"NOT RUN: {rec['why']}" if not rec["ran"]
                     else bracket_state(rec["text"]))
    return out


def tail_row(path: str, needle: str = "12345") -> dict:
    """Per reader, the one line carrying the phrase; a reader that cannot find it says so loudly."""
    texts = read_all(path)
    out = {}
    for name, rec in texts.items():
        if not rec["ran"]:
            out[name] = f"NOT RUN: {rec['why']}"
            continue
        try:
            out[name] = one_line(rec["text"], needle, f"{os.path.basename(path)}/{name}")
        except SystemExit as exc:
            out[name] = f"INSTRUMENT: {exc}"
    return out


def probe1() -> dict:
    """RLM at the tail: right edge, left edge, and beside each Arabic comma."""
    src = built("standard-clear")
    site = tail_site("standard-clear")
    variants = {
        "rlm-right": [(site["right"] + 0.1, site["y"], site["size"])],
        "rlm-left": [(site["left"] - 0.6, site["y"], site["size"])],
        "rlm-both": [(site["right"] + 0.1, site["y"], site["size"]),
                     (site["left"] - 0.6, site["y"], site["size"])],
    }
    base_rules = verapdf_rules(src)
    rows = {"baseline": {"pixels": None, "lines": tail_row(src), "verapdf_rules": base_rules}}
    for tag, marks in variants.items():
        out = os.path.join(WORK, f"probe1-{tag}.pdf")
        info = add_marks(src, out, marks, mark="\u200f", inside=True)
        gate = pixel_gate(src, out)
        rules = verapdf_rules(out)
        rows[tag] = {"marks": marks, "anchor": info, "pixels_identical": gate["identical"],
                     "lines": tail_row(out), "mcid": mcid_contains(out, "12345"),
                     "verapdf_rules": rules, "rules_same_as_base": rules == base_rules}
    return {"site": site, "variants": rows}


def probe1_all() -> dict:
    """Apply the winning placement (RLM on BOTH ends) to all eight documents and judge the tail.

    The tail is judged on ITS OWN LINE, not by borrowing a part from another line: that borrowing
    is exactly the measurement defect this phase set out to remove.
    """
    names = ["standard-clear", "simplified", "standard-doc-allowance", "standard-rounding",
             "standard-latin-id", "standard-no-crn", "Standard_Invoice", "Simplified_Invoice"]
    rows = {}
    skipped = {}
    for name in names:
        src = built(name)
        base_rules = verapdf_rules(src)
        try:
            site = tail_site(name)
        except SystemExit as exc:
            skipped[name] = f"no Arabic-free tail run: {exc}"
            continue
        # The premise of this variant is a run with NO Arabic letter. When the city is Arabic the
        # run ends at the last comma, and reversing it would invent a different line — so the file
        # is reported as outside the premise instead of being scored on a line it does not have.
        if not any(ch.isascii() and ch.isalpha() for ch in site["painted"].split("،")[-1]):
            skipped[name] = f"tail shares its line with Arabic: {site['painted']!r}"
            continue
        out = os.path.join(WORK, f"probe1all-{name}.pdf")
        info = add_marks(src, out, [(site["right"] + 0.1, site["y"], site["size"]),
                                    (site["left"] - 0.6, site["y"], site["size"])],
                         mark="\u200f", inside=True)
        doc_rules = verapdf_rules(out)
        # The needle must come from THIS file's tail: the constant "12345" picked the invoice
        # number line in standard-no-crn and found nothing at all in Standard_Invoice (postal 23333).
        digits = [seg.strip() for seg in site["painted"].split("،") if any(c.isdigit() for c in seg)]
        needle = digits[0] if digits else "SA"
        before = read_all(src)
        after = read_all(out)
        if not before["pdfkit"]["ran"] or not after["pdfkit"]["ran"]:
            raise SystemExit(f"{name}: pdfkit did not run — the row cannot be scored")
        before_hits = lines_with(before["pdfkit"]["text"], needle)
        after_hits = lines_with(after["pdfkit"]["text"], needle)
        if not before_hits:
            raise SystemExit(f"{name}: pdfkit baseline carries no {needle!r} line — instrument failure")
        # The logical order of a visual-order RTL run with no Arabic letter is the REVERSE of its
        # comma-separated segments — derived from the file, not typed in.
        segments = [seg.strip() for seg in site["painted"].split("،")]
        want = "، ".join(reversed(segments))
        rows[name] = {
            "anchor": info,
            "pixels_identical": pixel_gate(src, out)["identical"],
            "needle": needle, "hits_before": len(before_hits), "hits_after": len(after_hits),
            "pdfkit_before": before_hits[0].replace("\u200f", ""),
            "pdfkit_after": (after_hits[0] if after_hits else "").replace("\u200f", ""),
            "pdfium_after": "; ".join(h.replace("\u200f", "") for h in
                                      lines_with(after["pdfium"]["text"], needle)),
            "expected": want,
            # EVERY occurrence of the tail must read logically, not just the first one.
            "pdfkit_tail_exact": bool(after_hits) and all(h.replace("\u200f", "") == want for h in after_hits),
            "verapdf_rules": doc_rules, "mcid": mcid_contains(out, needle),
            "rules_same_as_base": doc_rules == base_rules,
        }
    return {"expected": "the reverse of each file's own segments", "documents": rows, "skipped": skipped,
            "pdfkit_exact": sum(1 for r in rows.values() if r["pdfkit_tail_exact"]), "total": len(rows)}


def probe2() -> dict:
    """The brackets: (a) LRM marks at both brackets, (b) the /ActualText declaration removed."""
    src = built("standard-no-crn")
    pdf = pikepdf.open(src)
    try:
        blocks = PageBlocks(pdf, pdf.pages[0])
        parser_errors = blocks.errors()
        marks = []
        for row in blocks.rows:
            glyphs = row["glyphs"]
            if not glyphs:
                continue
            for glyph in glyphs:
                if glyph["ch"] in "()":
                    marks.append((glyph["x"], glyph["y"], glyph["size"]))
    finally:
        pdf.close()
    if len(marks) < 2:
        raise SystemExit(f"expected at least two bracket glyphs, found {len(marks)}")
    parser_errors = []

    base_rules = verapdf_rules(src)
    baseline_lines = bracket_row(src)
    unreadable = {k: v for k, v in baseline_lines.items()
                  if not isinstance(v, dict) or v["state"] in ("absent", "ambiguous")}
    scored = {k: v for k, v in baseline_lines.items() if isinstance(v, dict) and v["state"] in ("correct", "mirrored")}
    if len(scored) < 4:
        # Gate 0: a variant scored against a baseline that shows no pair at all is not a measurement.
        raise SystemExit(f"probe 2 baseline shows no classifiable pair in {len(scored)} readers: {unreadable}")
    rows = {"baseline": {"lines": baseline_lines, "verapdf_rules": base_rules}}
    out_lrm = os.path.join(WORK, "probe2-lrm.pdf")
    info = add_marks(src, out_lrm, marks, mark="\u200e", inside=True)
    lrm_rules = verapdf_rules(out_lrm)
    rows["lrm-marks"] = {"marks": len(marks), "anchor": info,
                         "pixels_identical": pixel_gate(src, out_lrm)["identical"],
                         "lines": bracket_row(out_lrm),
                         "mcid": mcid_contains(out_lrm, "700"),
                         "verapdf_rules": lrm_rules, "rules_same_as_base": lrm_rules == base_rules}

    out_strip = os.path.join(WORK, "probe2-strip.pdf")
    strip = strip_actualtext(src, out_strip, "()")
    strip_rules = verapdf_rules(out_strip)
    rows["no-actualtext"] = {"spans": strip,
                             "pixels_identical": pixel_gate(src, out_strip)["identical"],
                             "lines": bracket_row(out_strip),
                             "mcid": mcid_contains(out_strip, "700"),
                             "verapdf_rules": strip_rules, "rules_same_as_base": strip_rules == base_rules}
    return {"bracket_glyphs": len(marks), "variants": rows, "blocks_error": parser_errors}


def probe3() -> dict:
    """The glued pair: what the char array holds, and whether a real space glyph heals it."""
    src = built("Standard_Invoice")

    def chars_near(path: str, needle: str) -> list[dict]:
        doc = pdfium.PdfDocument(path)
        try:
            page = doc[0]
            textpage = page.get_textpage()
            text = textpage.get_text_range()
            out = []
            for start in range(len(text)):
                if text.startswith(needle, start):
                    for index in range(max(0, start - 3), min(len(text), start + len(needle) + 3)):
                        try:
                            box = [round(v, 2) for v in textpage.get_charbox(index)]
                        except Exception:                 # noqa: BLE001
                            box = None
                        out.append({"index": index, "ch": text[index], "box": box})
                    break
            return out
        finally:
            doc.close()

    # The space glyph IS in the file (measured: a 236-unit space between the two words), so the
    # question is not "is a space missing from the stream" but "does PDFium emit it". The char array
    # shows PDFium's own answer; the variant shows whether a second, zero-pixel space glyph heals it.
    pdf = pikepdf.open(src)
    try:
        blocks = PageBlocks(pdf, pdf.pages[0])
        site = None
        for row in blocks.rows:
            glyphs = row["glyphs"]
            if not glyphs or abs(glyphs[0]["y"] - 18.0) > 1.5:
                continue
            # File order is LEFT to RIGHT, and the glued boundary is `س` (start of سرعة) followed by
            # `ى` (end of بأقصى) — the logical pair reversed. The space the writer DID emit sits
            # between them at x=483.58; recording that is the point, not an assumption.
            ordered = sorted(glyphs, key=lambda g: g["x"])
            for index, left in enumerate(ordered):
                if left["ch"] != "س":
                    continue
                # A space glyph sits BETWEEN the two letters in the list (measured at x=483.58),
                # so adjacency in the array is not adjacency on the page.
                probe = index + 1
                spaces = []
                while probe < len(ordered) and ordered[probe]["ch"] == " ":
                    spaces.append(ordered[probe]["x"])
                    probe += 1
                if probe < len(ordered) and ordered[probe]["ch"] == "ى":
                    right = ordered[probe]
                    site = {"x": round((left["x"] + right["x"]) / 2, 3), "y": glyphs[0]["y"],
                            "size": glyphs[0]["size"],
                            "space_glyphs_between": len(spaces),
                            "space_x": [round(v, 2) for v in spaces],
                            "gap_pt": round(right["x"] - left["x"], 3)}
        if site is None:
            raise SystemExit("the `س`+`ى` boundary was not found on the footer line")
    finally:
        pdf.close()

    # Independent falsification of the "overlapping boxes" reading: the ADVANCE widths come from the
    # embedded font's /W, not from PDFium's charbox (which is the component under test).
    pdf = pikepdf.open(src)
    try:
        blocks = PageBlocks(pdf, pdf.pages[0])
        advances = {}
        for row in blocks.rows:
            glyphs = row["glyphs"]
            if not glyphs or abs(glyphs[0]["y"] - 18.0) > 1.5:
                continue
            table, default = blocks.fonts.widths(glyphs[0]["font"])
            for glyph in glyphs:
                if glyph["ch"] in ("س", "ى"):
                    advances[glyph["ch"]] = round(table.get(glyph["code"], default) / 1000.0
                                                  * glyph["size"], 3)
    finally:
        pdf.close()
    advance_sum = round(sum(advances.values()), 3)
    site["advances_pt"] = advances
    site["advance_sum_pt"] = advance_sum
    # NOT a verdict: Chrome positions every glyph with its own `Td`, so /W advances do not drive the
    # layout and "advance sum > gap" says nothing about the page. Recorded so the next reader sees
    # that this test was run and failed to settle the question, instead of re-running it.
    site["advances_are_not_layout"] = True

    out = os.path.join(WORK, "probe3-space.pdf")
    info = add_marks(src, out, [(site["x"], site["y"], site["size"])], mark=" ", inside=True)
    texts = read_all(out)
    healed = {name: ("بأقصى سرعة" in rec["text"] if rec["ran"] else f"NOT RUN: {rec['why']}")
              for name, rec in texts.items()}
    glued = {name: ("بأقصىسرعة" in rec["text"] if rec["ran"] else f"NOT RUN: {rec['why']}")
             for name, rec in texts.items()}
    return {"site": site, "anchor": info,
            "pixels_identical": pixel_gate(src, out)["identical"],
            "char_array_around_glue": chars_near(src, "بأقصىسرعة"),
            # The 'spaced' array must come from the MUTATED file: reading it from `src` returned 0
            # characters and turned a missing measurement into a decorative empty list.
            "char_array_spaced": chars_near(out, "بأقصى سرعة"),
            "char_array_spaced_baseline": chars_near(src, "بأقصى سرعة"),
            "space_mark_healed": healed, "still_glued": glued,
            "verapdf_rules": verapdf_rules(out)}


def main() -> int:
    result = {"probe1": probe1(), "probe1_all": probe1_all(), "probe2": probe2(), "probe3": probe3()}
    with open(OUT_JSON + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=1)
    os.replace(OUT_JSON + ".tmp", OUT_JSON)

    lines: list[str] = []
    lines.append("PROBE 1 — the address tail (target: `Riyadh، 12345، SA`)")
    lines.append(f"  site: y={result['probe1']['site']['y']} x={result['probe1']['site']['left']}"
                 f"..{result['probe1']['site']['right']}")
    for tag, row in result["probe1"]["variants"].items():
        lines.append(f"  [{tag}] pixels_identical={row.get('pixels_identical')} "
                     f"rules_same_as_base={row.get('rules_same_as_base')}")
        for reader, line in row["lines"].items():
            lines.append(f"      {reader:9} {line!r}")
    lines.append("")
    lines.append("PROBE 1b — the winning placement applied to all eight (target "
                 f"`{result['probe1_all']['expected']}`)")
    for name, row in result["probe1_all"]["documents"].items():
        lines.append(f"  {name:24} pixels={row['pixels_identical']} pdfkit_exact={row['pdfkit_tail_exact']}"
                     f"  want={row['expected']!r}")
        lines.append(f"      before {row['pdfkit_before']!r}")
        lines.append(f"      after  {row['pdfkit_after']!r}   (pdfium: {row['pdfium_after']!r})")
    lines.append(f"  PDFKit exact: {result['probe1_all']['pdfkit_exact']}/{result['probe1_all']['total']}")
    for name, why in result["probe1_all"]["skipped"].items():
        lines.append(f"  SKIPPED {name}: {why}")
    lines.append("")
    lines.append("PROBE 2 — the brackets")
    for tag, row in result["probe2"]["variants"].items():
        lines.append(f"  [{tag}] pixels_identical={row.get('pixels_identical')} "
                     f"rules_same_as_base={row.get('rules_same_as_base')}")
        for reader, rec in row["lines"].items():
            if isinstance(rec, dict):
                lines.append(f"      {reader:9} {rec['state']:9} {rec['verdicts']} | {rec['lines']}")
            else:
                lines.append(f"      {reader:9} {rec}")
    lines.append("")
    lines.append("PROBE 3 — the glued pair")
    p3 = result["probe3"]
    lines.append(f"  site: {p3['site']} pixels_identical={p3['pixels_identical']}")
    lines.append(f"  advances (informational only): {p3['site']['advances_pt']} "
                 f"sum={p3['site']['advance_sum_pt']}pt gap={p3['site']['gap_pt']}pt")
    lines.append(f"  space mark healed: {' '.join(f'{k}={v}' for k, v in p3['space_mark_healed'].items())}")
    lines.append(f"  still glued      : {' '.join(f'{k}={v}' for k, v in p3['still_glued'].items())}")
    for key in ("char_array_around_glue", "char_array_spaced"):
        chars = p3[key]
        lines.append(f"  [{key}] {len(chars)} chars")
        for rec in chars:
            lines.append(f"      {rec['index']:4} {rec['ch']!r:6} {rec['box']}")
    text = "\n".join(lines)
    with open(OUT_TXT + ".tmp", "w", encoding="utf-8") as fh:
        fh.write(text + "\n")
    os.replace(OUT_TXT + ".tmp", OUT_TXT)
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
