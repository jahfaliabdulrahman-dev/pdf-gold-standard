#!/usr/bin/env python3
"""Acrobat's own reading of the guide: the reader the owner started from, and the one no Python engine copies.

`getPageNumWords` / `getPageNthWord` are Acrobat's text extraction; the P0 of 2026-12-11 was that pages 2 and
10 came back duplicated, reversed and scattered there while PDFium, MuPDF, poppler, pdf.js and pdfminer read
them cleanly. This gate measures that reader directly and answers three questions that a count alone cannot:

  (a) words/page  no page above the accepted baseline (the accepted build was measured against main: every
                  page is at or below main after the U+2060 joins, so the baseline is main's count minus the
                  joins actually measured, stored per page);
  (b) reversal    no Arabic word that is not in the source vocabulary while its reverse is (the signature of
                  Acrobat reading a visual-order run backwards);
  (c) repetition  no source sentence occurs more often in Acrobat's words than in the source itself;
  (d) the join list  each of the 26 words that carried a U+2060 gap reads whole, the same number of times as
                  the source (the 28 occurrences of the 2026-12-10 report);
  (e) diacritised  every vocalised source word (one carrying an Arabic combining mark) is returned whole, its
                  marks in their logical order, by a reader that builds words from positions. The declared
                  limit of 2026-12-11 is that Acrobat does not: 0/11 occurrences in the guide, 0/97 in the
                  report and 0/98 in the print copy (P2-9; the print copy adds «تنقّل» to its own sentence
                  and every text carries the footer word «وُلد»). The baseline pins the measured triple; an
                  improvement and a regression both stop the gate, so a change is adopted by a deliberate
                  re-measure, never by drift.

  (f) order moved  the per-page count of structure blocks whose logical text Acrobat does not return in
                  tag order, plus one for a page where consecutive digit tokens were merged (2.1 -> 21).
                  The baseline is a pinned known-defect list: an improvement and a regression both stop
                  the gate, so the 2026-12-11 S1/S3 defects stay visible instead of becoming the baseline.

The command is macOS-only and drives Adobe Acrobat through AppleScript; it is a delivery step, not a CI job
(Acrobat is not on the runner). It exits 2 with a named reason when Acrobat is unavailable instead of
pretending the check passed.

    python scripts/acrobat_gate.py guide-v3-ar.pdf
    python scripts/acrobat_gate.py guide-v3-ar.pdf --spec nav_spec --dump acrobat-words.txt
    python scripts/acrobat_gate.py guide-v3-ar.pdf --write-baseline docs/layers/acrobat-baseline.json

The baseline is per document and carries the source hash it was measured against; a content edit changes the
counts legitimately, so the gate refuses a stale baseline by name and asks for a re-measure.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import unicodedata
from collections import Counter

import pikepdf

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
sys.path.insert(0, PROJ)
sys.path.insert(0, HERE)

import render_markup  # noqa: E402
import spec_loader  # noqa: E402
import text_contract  # noqa: E402

APPLESCRIPT = """
on run argv
    set target to item 1 of argv
    set js to item 2 of argv
    tell application id "com.adobe.Acrobat.Pro"
        close every document saving no
        open POSIX file target
        delay 3.0
        set res to do script js
        return res
    end tell
end run
"""

JS_PAGE = ('(function(d){var p=%d,o=[];for(var n=0;n<d.getPageNumWords(p);n++){'
           'var w=d.getPageNthWord(p,n),s="";for(var i=0;i<w.length;i++){'
           'var h=w.charCodeAt(i).toString(16);while(h.length<4)h="0"+h;s+=h;}o.push(s);}'
           'return o.join("\\n");})(this)')

JS_COUNTS = ('(function(d){var o=[];for(var i=0;i<d.numPages;i++)o.push(d.getPageNumWords(i));'
             'return o.join(" ");})(this)')

# Closing a document to open ours is safe only when nothing in Acrobat carries unsaved work. The gate asks
# before it closes; a busy editor must never lose a document to a measurement.
DOCUMENTS = """
tell application id "com.adobe.Acrobat.Pro"
    set out to ""
    repeat with d in documents
        set out to out & (name of d) & tab & (modified of d) & linefeed
    end repeat
    return out
end tell
"""

# The 26 words the 2026-12-10 report measured as split by a U+2060 gap (28 positions). After C1 they read
# whole in the five engines; Acrobat must read them whole too.
JOIN_WORDS = [
    "أكاديمية", "أكروبات", "الاكتفاء", "البصرية", "الرئيسي", "الضريبية", "المحتويات",
    "المستويات", "الهوية", "اليمين", "بأكثر", "بأكمله", "تشويه", "خريطة", "خمسين", "داكن",
    "قارئين", "لتتأكد", "للتأكد", "مشترك", "معيارية", "موزيلا", "نسختين", "والهوية",
    "وتضمين", "وخمسين",
]

PUNCT = "\u060c\u061b\u061f.,:;!?()[]{}\u00ab\u00bb\u2013\u2014\u2026\u066b\u066c"
# The project's one mark definition, shared with the writer and the screen-reader gate (`text_contract`).
ARABIC_MARK = re.compile("[%s]" % text_contract.ARABIC_MARKS)


def run_js(pdf, js, timeout=180):
    # `open POSIX file target` with a value from argv silently does not open the document on this Acrobat
    # (26.003): the following `do script` then fails with -1708.  A literal POSIX path in the script works, so
    # the target is interpolated (its only quote is escaped) while the JS still travels through argv.
    target = os.path.abspath(pdf).replace("\\", "\\\\").replace('"', '\\"')
    script = APPLESCRIPT.replace("open POSIX file target", f'open POSIX file "{target}"')
    proc = subprocess.run(["osascript", "-e", script, os.path.abspath(pdf), js],
                          capture_output=True, text=True, timeout=timeout)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or proc.stdout.strip())
    return proc.stdout.rstrip("\n")


def open_documents():
    """(name, modified) for every document Acrobat has open — read before the gate closes them."""
    proc = subprocess.run(["osascript", "-e", DOCUMENTS], capture_output=True, text=True, timeout=60)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or proc.stdout.strip())
    rows = []
    for line in proc.stdout.splitlines():
        if not line.strip():
            continue
        name, _, modified = line.rpartition("\t")
        rows.append((name, modified.strip().lower() == "true"))
    return rows


def decode(hexword):
    if not hexword:
        return ""
    return "".join(chr(int(hexword[i:i + 4], 16)) for i in range(0, len(hexword), 4))


def acrobat_pages(pdf):
    modified = [name for name, dirty in open_documents() if dirty]
    if modified:
        raise RuntimeError(f"Acrobat has unsaved changes in {modified}; refusing to close them — save or "
                           f"close the document(s), then re-run")
    expected = os.path.basename(os.path.abspath(pdf))
    actual = run_js(pdf, "this.documentFileName").strip()
    if actual != expected:
        raise RuntimeError(f"Acrobat opened {actual!r}, not {expected!r}; refusing to measure another document")
    counts = [int(x) for x in run_js(pdf, JS_COUNTS).split()]
    pages = []
    for index in range(len(counts)):
        raw = run_js(pdf, JS_PAGE % index)
        words = [decode(x) for x in raw.split("\n")] if raw else []
        if len(words) != counts[index]:
            raise RuntimeError(f"page {index + 1}: counted {counts[index]} words but read {len(words)}")
        pages.append(words)
    return pages


def strip_marks(text):
    text = unicodedata.normalize("NFC", text)
    text = "".join(c for c in text if unicodedata.category(c) not in ("Mn", "Me", "Cf", "Cc"))
    return text.strip()


def word_only(text):
    text = strip_marks(text)
    return "".join(c for c in text if c not in PUNCT and not c.isspace())


def bare(text):
    """NFC, punctuation and whitespace removed — marks stay: a mark attached to the neighbour is the defect."""
    text = unicodedata.normalize("NFC", text)
    return "".join(c for c in text if c not in PUNCT and not c.isspace())


def count_diacritised(pages, dom_words):
    """P2-9: vocalised words in the document, and how many Acrobat returns whole.

    `words` counts occurrences (a word repeated twice counts twice), `distinct` the unique spellings, and
    `read_whole` is a multiset match: Acrobat's token must equal the source word (NFC, no punctuation or
    whitespace; marks kept). A mark attached to the neighbouring letter changes the token, so it fails —
    which is exactly the defect of 2026-12-11 (`getPageNthWord` builds the word from glyph positions).
    The population is the document's own text with running furniture: `getPageNthWord` copies artifact text
    too, so a vocalised footer word is part of the same claim.
    """
    wanted = [w for w in (bare(word) for word in dom_words) if ARABIC_MARK.search(w)]
    got = Counter(bare(word) for words in pages for word in words)
    matched = Counter()
    for word in wanted:
        if got[word] > matched[word]:
            matched[word] += 1
    return {"words": len(wanted), "distinct": len(set(wanted)), "read_whole": sum(matched.values())}


def diacritised_problems(measured, expected):
    """A pinned triple, not a ceiling: any movement in either direction is a decision, not a drift."""
    if not expected:
        return ["baseline has no diacritised count (P2-9): re-measure with --write-baseline"]
    problems = []
    for key, label in (("words", "occurrences"), ("distinct", "distinct words"), ("read_whole", "read whole")):
        if expected.get(key) is None:
            return [f"baseline diacritised entry is missing {key!r} (P2-9): re-measure with --write-baseline"]
        if measured[key] != expected[key]:
            direction = "improved" if measured[key] > expected[key] else "regressed"
            problems.append(f"diacritised words {direction}: {label} {measured[key]} vs baseline "
                            f"{expected[key]} — re-measure with --write-baseline after review")
    return problems


def norm_sentence(text):
    """Letters only, no spaces: a joined or split word compares the same."""
    text = strip_marks(text)
    return "".join(c for c in text if c.isalpha() or c.isdigit())


def source_dom(spec_name="nav_spec", keep_furniture=False, body=False):
    NS = spec_loader.load(spec_name)
    markup = render_markup.rendered_markup(
        NS, open(os.path.join(PROJ, NS.SOURCE_HTML), encoding="utf-8").read(), PROJ)
    if body:
        # The repetition check compares printed words: <head><title> is metadata, never a page sentence.
        markup = re.sub(r"<head\b.*?</head>", " ", markup, flags=re.S | re.I)
    dom = unicodedata.normalize("NFC", text_contract.dom_text(markup, keep_furniture=keep_furniture))
    return dom, text_contract.words(dom)


def find_reversals(pages, dom_words):
    vocab = {word_only(w) for w in dom_words}
    vocab.discard("")
    fragments = {w for w in vocab if len(w) >= 2}
    bad = []
    for index, words in enumerate(pages, 1):
        for word in words:
            plain = word_only(word)
            if len(plain) < 3 or not plain or plain in vocab:
                continue
            backwards = plain[::-1]
            if len(backwards) < 3 or backwards not in vocab or backwards == plain:
                continue
            # A short split fragment of a source word ("ام" out of "لام") is not a reversed word; a whole
            # word read backwards is never a substring of a source word.
            if any(plain in candidate for candidate in fragments):
                continue
            bad.append({"page": index, "word": word, "reverse": backwards})
    return bad


def find_repetitions(pages, dom):
    acrobat = norm_sentence(" ".join(" ".join(words) for words in pages))
    sentences = [s for s in re.split(r"[.!\u061f?\n:]+", dom) if len(text_contract.words(s)) >= 4]
    bad = []
    for sentence in sentences:
        needle = norm_sentence(sentence)
        if len(needle) < 12:
            continue
        want = norm_sentence(dom).count(needle)
        got = acrobat.count(needle)
        if got > want:
            bad.append({"sentence": " ".join(sentence.split())[:90], "source": want, "acrobat": got})
    return bad


def find_split_joins(pages, dom_words):
    """Each join word must appear at least as often as in the source and must not be split.

    A split leaves the two fragments as separate tokens ("خمس" + "ين"), so an exact-token count finds a
    whole occurrence and misses a split one; a merged neighbour ("منخمسين") does NOT carry the word as a
    whole token, and is the space defect this gate must reject. Counting substrings accepted the merge.
    """
    acrobat = [word_only(w) for words in pages for w in words]
    bad = []
    for word in JOIN_WORDS:
        key = word_only(word)
        want = sum(1 for w in dom_words if word_only(w) == key)
        got = sum(1 for token in acrobat if key and token == key)
        if got < want:
            bad.append({"word": word, "source": want, "acrobat": got})
    return bad


def order_moved(pdf, pages):
    """Per-page count of structure blocks whose text Acrobat does not return in tag order.

    The unit is the structure block (a paragraph, a cell, a list body) — the same `struct_units` /
    `blocks_from_units` pair the screen-reader gate reads, so the two gates cannot drift into two
    definitions of "what the tag tree says". A block is moved when its concatenated letters cannot be
    found, in order and without skipping, in Acrobat's word stream; the concatenation makes diacritic
    and spacing splits invisible (they are the declared tashkeel limit), while a swapped line or cell
    changes the character order and fails. A page adds one more when Acrobat merges consecutive digit
    tokens of a block (WCAG 2.1 -> 21, 4.10.2 -> 4102): that is the p13 defect the audit named.
    Figure /Alt text is excluded: Acrobat does not speak an image alternative as page words.
    """
    import page_text
    import screen_reader

    _draw, _spoken, texts, _artifacts = page_text.read_pages(pdf)
    units = screen_reader.struct_units(pdf)
    blocks, _bad, _controls = screen_reader.blocks_from_units(units, texts)
    by_page = {}
    for block in blocks:
        if block.get("source") == "figure-alt":
            continue
        by_page.setdefault(block["page"], []).append(block)

    def letters(word):
        word = unicodedata.normalize("NFC", word)
        word = "".join(c for c in word if unicodedata.category(c) not in ("Mn", "Me", "Cf", "Cc"))
        return "".join(c for c in word if c.isalpha() or c.isdigit())

    counts, samples, digit_pages = [], {}, []
    for index, words in enumerate(pages):
        page_letters = "".join(letters(word) for word in words if letters(word))
        cursor = 0
        moved = []
        for block in by_page.get(index, []):
            text = "".join(letters(word) for word in block["words"])
            if len(text) < 4:
                continue
            at = page_letters.find(text, cursor)
            if at >= 0:
                cursor = at + len(text)
            else:
                moved.append({"mcid": block.get("mcid"), "text": " ".join(block["words"])[:90]})
        # A merged number is a word-boundary loss, not a character-order loss; one per page is the unit
        # the 2026-12-11 audit named (p13 = 1).
        page_tokens = {letters(word) for word in words if letters(word)}
        merged = False
        for block in by_page.get(index, []):
            tokens = [letters(word) for word in block["words"]]
            tokens = [token for token in tokens if token]
            run = []
            for token in tokens + [""]:
                if token.isdigit():
                    run.append(token)
                    continue
                if len(run) >= 2:
                    joined = "".join(run)
                    if joined in page_tokens and joined not in set(tokens):
                        merged = True
                run = []
        if merged:
            moved.append({"mcid": None, "text": "merged digit tokens"})
            digit_pages.append(index + 1)
        counts.append(len(moved))
        if moved:
            samples[index + 1] = moved[:4]
    return counts, samples, digit_pages


def order_problems(measured, expected, samples=()):
    """The order counts are a pinned known-defect list: either direction is a decision, not drift."""
    if expected is None:
        return ["baseline has no order_moved counts: re-measure with --write-baseline"]
    if len(measured) != len(expected):
        return [f"order_moved page count changed: baseline {len(expected)} vs {len(measured)}"]
    problems = []
    samples = samples or {}
    for page, (got, want) in enumerate(zip(measured, expected), 1):
        if got != want:
            direction = "improved" if got < want else "regressed"
            detail = samples.get(page, [])
            problems.append(f"order_moved page {page} {direction}: {got} vs baseline {want}"
                            + (f" — {detail}" if detail else ""))
    return problems


def count_problems(counts, expected):
    """The baseline is an exact per-page count: a new word and a vanished word are both defects."""
    problems = []
    if len(expected) != len(counts):
        return [f"page count changed: baseline {len(expected)} vs {len(counts)}"]
    over = [{"page": i, "acrobat": c, "baseline": b}
            for i, (c, b) in enumerate(zip(counts, expected), 1) if c > b]
    if over:
        problems.append(f"{len(over)} page(s) above baseline: {over[:5]}")
    under = [{"page": i, "acrobat": c, "baseline": b}
             for i, (c, b) in enumerate(zip(counts, expected), 1) if c < b]
    if under:
        problems.append(f"{len(under)} page(s) below baseline (a vanished word is not a pass): {under[:5]}")
    return problems


def source_hash(spec_name="nav_spec"):
    NS = spec_loader.load(spec_name)
    with open(os.path.join(PROJ, NS.SOURCE_HTML), "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def acrobat_baseline_for(spec) -> str:
    """The Acrobat baseline file of a spec: its declared `ACROBAT_BASELINE`, else derived from its veraPDF one."""
    explicit = getattr(spec, "ACROBAT_BASELINE", None)
    if explicit:
        return explicit
    v = os.path.splitext(os.path.basename(str(getattr(spec, "VERAPDF_BASELINE", "verapdf-baseline.toml"))))[0]
    suffix = v[len("verapdf-baseline"):] if v.startswith("verapdf-baseline") else ""
    return f"acrobat-baseline{suffix}.json"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf", nargs="?", default=None, help="built PDF (default: the spec's OUTPUT_PDF)")
    ap.add_argument("--baseline", default=None,
                    help="baseline JSON (default: docs/layers/acrobat-baseline*.json for the spec)")
    ap.add_argument("--write-baseline", nargs="?", const="", default=None,
                    help="write the baseline (optionally to this path) instead of checking")
    ap.add_argument("--dump", help="write Acrobat's per-page words to this file (the evidence attached to a report)")
    spec_loader.add_spec_flag(ap)
    args = ap.parse_args()
    spec = spec_loader.load(args.spec)
    if args.pdf is None:
        args.pdf = spec_loader.default_pdf(spec)
    if args.baseline is None:
        args.baseline = os.path.join(PROJ, "docs", "layers", acrobat_baseline_for(spec))

    if sys.platform != "darwin":
        print("NOT RUN — Acrobat text extraction is macOS-only; a green CI is not this gate", file=sys.stderr)
        return 2
    pages = acrobat_pages(args.pdf)
    pdf_book = pikepdf.open(args.pdf)
    counts = [len(words) for words in pages]
    if args.dump:
        with open(args.dump, "w", encoding="utf-8") as fh:
            for index, words in enumerate(pages, 1):
                fh.write(f"page {index}: {len(words)} words\n")
                fh.write("\n".join(words) + "\n")
        print(f"words written: {args.dump}")
    dom, dom_words = source_dom(args.spec)
    document_words = source_dom(args.spec, keep_furniture=True)[1]
    digest = source_hash(args.spec)

    if args.write_baseline is not None:
        destination = args.write_baseline or args.baseline
        os.makedirs(os.path.dirname(destination) or ".", exist_ok=True)
        diacritised = count_diacritised(pages, document_words)
        order, order_samples, digit_pages = order_moved(pdf_book, pages)
        payload = {"document": os.path.basename(args.pdf), "source_sha256": digest, "pages": counts,
                   "diacritised": diacritised, "order_moved": order, "order_digit_pages": digit_pages}
        with open(destination, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=1)
        print(f"baseline written: {len(counts)} page(s), {sum(counts)} word(s), "
              f"diacritised {diacritised['read_whole']}/{diacritised['words']} whole, "
              f"order_moved {sum(order)} block(s) on {len(order) - order.count(0)} page(s) -> {destination}")
        return 0

    if not os.path.exists(args.baseline):
        print(f"FAIL baseline — missing {args.baseline}; measure an accepted build first", file=sys.stderr)
        return 1
    baseline = json.load(open(args.baseline, encoding="utf-8"))
    problems = []
    if baseline.get("source_sha256") != digest:
        problems.append("baseline was measured against another source (re-measure with --write-baseline)")
    expected = baseline.get("pages", [])
    problems.extend(count_problems(counts, expected))

    reversals = find_reversals(pages, dom_words)
    if reversals:
        problems.append(f"{len(reversals)} reversed word(s): {reversals[:5]}")
    body_dom = source_dom(args.spec, body=True)[0]
    repeats = find_repetitions(pages, body_dom)
    if repeats:
        problems.append(f"{len(repeats)} repeated sentence(s): {repeats[:3]}")
    splits = find_split_joins(pages, dom_words)
    if splits:
        problems.append(f"{len(splits)} join word(s) not whole: {splits[:5]}")
    diacritised = count_diacritised(pages, document_words)
    problems.extend(diacritised_problems(diacritised, baseline.get("diacritised")))
    order, order_samples, _digit_pages = order_moved(pdf_book, pages)
    problems.extend(order_problems(order, baseline.get("order_moved"), order_samples))

    print(f"{'FAIL' if problems else 'PASS'} acrobat-words — {len(counts)} pages · {sum(counts)} words · "
          f"reversed {len(reversals)} · repeated sentences {len(repeats)} · join words broken {len(splits)} · "
          f"diacritised {diacritised['read_whole']}/{diacritised['words']} whole "
          f"({diacritised['distinct']} distinct) · order-moved {sum(order)} block(s)")
    for problem in problems:
        print(f"   {problem}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
