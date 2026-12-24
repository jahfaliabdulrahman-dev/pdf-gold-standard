#!/usr/bin/env python3
"""copied-words — no two words are pasted together, and no word is cut, in what a reader copies.

Usage: PDF_SPEC=report_spec python3 scripts/copied_words.py report.pdf [--json out.json] [--propose]

Source: the words of every `.page` of the rendered markup, as the pinned Chrome lays it out (`CHROME_PATH`): a
boundary at white space, at every element that is not laid out inline (a flex item, a table cell, a chip, a <br>),
and where two Arabic words touch at an inline element's edge — a space left out of the source is a defect, not the
author's word. Reader: the four required readers, page by page. The comparison is `conformance/checks/copied_words.py`.

PDFium: zero. The one exception is `reader_defect` — a `recombined` finding that is the reader's own defect, named
by page and words with the link of its bug report; it is warned on every run and may not outlive the defect. No
other PDFium finding can be declared. Other readers: every position left is declared by
name in docs/layers/copied-words-limits.json, a position that no longer occurs is refused as well, and the
script-boundary joins (Arabic·Latin·digit, a habit of those readers) are declared as a count that may not move
in either direction. A reader that cannot run fails by name.

A position under `warn` is one the owner has NOT accepted and has not decided on: it does not stop the build,
it is printed as a warning on every run, and like any entry it may not outlive the defect or cover a second one.

`--propose` prints the declaration that would match this file, for a person to read and decide on; it never
writes the file.
"""
import argparse
import base64
import json
import os
import re
import subprocess
import sys
import tempfile
import unicodedata
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, ".."))
sys.path[:0] = [HERE, PROJ]

import render_markup  # noqa: E402
import spec_loader  # noqa: E402
from conformance import readers  # noqa: E402
from conformance.adapters.chrome import chrome_bin, launch_args  # noqa: E402
from conformance.checks import copied_words  # noqa: E402

LIMITS_PATH = os.path.join(PROJ, "docs", "layers", "copied-words-limits.json")
STRICT = "pdfium"                                  # zero, but for a declared defect of the reader itself
#: the one kind of PDFium finding that may be declared, under `reader_defect`, with the link of its bug report
DEFECT_KIND = "recombined"
REQUIRED_READERS = (STRICT, "mupdf", "poppler", "pdfjs")

# Runs inside Chrome. An element laid out as anything but `inline` separates the words on its two sides, which
# is what a reader of the page sees (`innerText` glues two inline-block chips: measured on the report's cover).
WALK = """<script>addEventListener('load', () => {
  const walk = (node, out) => {
    if (node.nodeType === 3) { out.push(node.data); return; }
    if (node.nodeType !== 1) return;
    const tag = node.tagName.toLowerCase();
    if (tag === 'script' || tag === 'style' || tag === 'svg') return;
    if (tag === 'br') { out.push('\\n'); return; }
    const style = getComputedStyle(node);
    if (style.display === 'none' || style.visibility === 'hidden') return;
    const apart = style.display !== 'inline' && style.display !== 'contents';
    out.push(apart ? '\\n' : '\\x01');
    node.childNodes.forEach(child => walk(child, out));
    out.push(apart ? '\\n' : '\\x01');
  };
  const pages = [...document.querySelectorAll('.page')].map(page => { const out = []; walk(page, out); return out.join(''); });
  const done = document.createElement('pre');
  done.id = '__page_words';
  done.textContent = btoa(unescape(encodeURIComponent(JSON.stringify(pages))));
  document.body.appendChild(done);
});</script>"""


#: the mark the walker leaves at each edge of an inline element
EDGE = "\x01"
#: a proclitic chain: conjunction, then س or a preposition, then the article — «وبالتالي», «ولذلك», «وسيتم». Arabic
#: writes it onto the word, so a run matching it whole is not a word of its own.
PROCLITIC = re.compile(r"[وف]?(?:س|[بكل])?(?:ال|لل)?\Z")
#: endings Arabic writes onto the word before: a run that is only one of them is not a word of its own. «تم» is not
#: here — it is also a common word on its own, and joining it would hide a space left out before it.
ENCLITICS = frozenset("ه ها هم هن هما ك كم كن كما نا ي ة ات ون ين ان وا ني".split())
#: a definite noun never takes an attached pronoun, so after «ال»/«لل» these begin a word of their own
PRONOUNS = frozenset("هم كما كم كن هن هما نا تم".split())


def _letters(chunk: str) -> str:
    return "".join(ch for ch in chunk if unicodedata.category(ch)[0] == "L" and ch != "\u0640")


def _arabic(ch: str) -> bool:
    return unicodedata.name(ch, "").startswith("ARABIC LETTER")


def _definite(word: str) -> bool:
    return bool(re.match(r"[وف]?[بك]?(?:ال|لل)", word))


def separate_abutting(page: str) -> str:
    """`page` without its edge marks, with a space where two Arabic words touch at one.

    Two whole words: a proclitic chain on the left, an ending on the right, or one letter either side are one word
    of the source, so they stay joined. After a definite noun a pronoun cannot be attached, so it is a word.
    """
    parts = re.split(EDGE + "+", page)
    out = parts[0]
    for part in parts[1:]:
        left, right = re.search(r"\S*\Z", out).group(0), re.match(r"\S*", part).group(0)
        before, after = _letters(left), _letters(right)
        # a pronoun after a definite noun is a word of its own, though it is one of the endings above
        if _definite(before) and after in PRONOUNS:
            out += " "
        elif (len(before) > 1 and len(after) > 1 and _arabic(before[-1]) and _arabic(after[0])
              and not left.endswith("\u0640") and not PROCLITIC.match(before) and after not in ENCLITICS):
            out += " "
        out += part
    return out


def laid_out_pages(markup: str) -> list[str]:
    """The text of every `.page` of `markup`, words separated as the page separates them."""
    chrome, _version = chrome_bin()
    if "</body>" not in markup:
        raise RuntimeError("the markup has no </body>: the page walker cannot be attached")
    with tempfile.TemporaryDirectory(prefix="copied-words-") as tmp:
        path = os.path.join(tmp, "page.html")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(markup.replace("</body>", WALK + "</body>"))
        run = subprocess.run([chrome, *launch_args(), "--dump-dom", "file://" + path],
                             capture_output=True, text=True, timeout=240)
    found = re.search(r'<pre id="__page_words">([A-Za-z0-9+/=]*)</pre>', run.stdout)
    if not found:
        raise RuntimeError("Chrome returned no page text: " + run.stderr[-300:])
    pages = [separate_abutting(page) for page in json.loads(base64.b64decode(found.group(1)).decode("utf-8"))]
    if not pages or not any(page.strip() for page in pages):
        raise RuntimeError("the markup has no `.page` with text: nothing to compare against")
    return pages


def source_pages(spec) -> list[str]:
    with open(os.path.join(PROJ, spec.SOURCE_HTML), encoding="utf-8") as handle:
        return laid_out_pages(render_markup.rendered_markup(spec, handle.read(), PROJ))


def read_document(pdf_path: str, names=REQUIRED_READERS) -> tuple[dict, dict]:
    """({reader: page texts}, {reader: why it could not run})."""
    pages, errors = {}, {}
    for name in names:
        try:
            pages[name] = [copied_words.as_read(name, page) for page in readers.load(name).pages_many([pdf_path])[0]]
        except Exception as exc:
            errors[name] = "%s: %s" % (type(exc).__name__, exc)
    return pages, errors


def measure(source: list[str], reader_pages: dict) -> list[dict]:
    """One row per finding: {reader, page, kind, words}."""
    return [{"reader": reader, "page": page, "kind": kind, "words": words}
            for reader, pages in sorted(reader_pages.items())
            for page, kind, words in copied_words.compare_pages(source, pages, strict=reader == STRICT)]


def declared(spec_name: str, path: str = LIMITS_PATH) -> dict:
    with open(path, encoding="utf-8") as handle:
        entry = json.load(handle).get(spec_name, {})
    return {"positions": entry.get("positions", []), "boundary": entry.get("boundary", {}),
            "warn": entry.get("warn", []), "reader_defect": entry.get("reader_defect", [])}


#: the SHAPE of a link to one report: a host, then a path ending in a number. It does not prove the report exists.
BUG_LINK = re.compile(r"https://[\w.-]+\.[a-z]{2,}/\S*\d/?\Z", re.ASCII)


def _bug(row) -> str:
    link = row.get("bug")
    return link if isinstance(link, str) and BUG_LINK.match(link) else ""


def _defect_refused(row) -> str:
    """Why this `reader_defect` entry covers nothing, or "" when it may."""
    if row["reader"] != STRICT or row["kind"] != DEFECT_KIND:
        return "reader_defect takes a %s %s only: " % (STRICT, DEFECT_KIND)
    if not _bug(row):
        return "a reader defect needs the link of its bug report (`bug`): "
    return ""


def warnings(rows: list[dict], limits: dict) -> list[str]:
    """The warned positions and reader defects that occur in this file, to be said out loud on every run."""
    found = {_key(row) for row in rows}
    said = ["awaiting the owner's decision, NOT accepted: %s p%d %s «%s»" % _key(row)
            for row in limits.get("warn", []) if _key(row) in found]
    return said + ["reader defect, declared and NOT accepted: %s p%d %s «%s» — %s" % (_key(row) + (_bug(row),))
                   for row in limits.get("reader_defect", []) if _key(row) in found and not _defect_refused(row)]


def _key(row):
    return (row["reader"], row["page"], row["kind"], row["words"])


def problems(rows: list[dict], limits: dict, measured) -> list[str]:
    """New findings, stale declarations, moved boundary counts. `measured` names the readers that ran."""
    name = "%s p%d %s «%s»"
    out = []
    entries = limits["positions"] + limits.get("warn", [])
    for row in entries:
        if row["reader"] == STRICT:
            out.append("a position may not be declared for %s: " % STRICT + name % _key(row))
    defects = limits.get("reader_defect", [])
    out += [_defect_refused(row) + name % _key(row) for row in defects if _defect_refused(row)]
    strict = Counter(_key(row) for row in rows if row["reader"] == STRICT)
    excused = Counter(_key(row) for row in defects if not _defect_refused(row))
    out += [name % key for key in sorted((strict - excused).elements())]
    for key in sorted((excused - strict).elements()):
        out.append(("declared reader defect no longer occurs, remove it: " if STRICT in measured
                    else "declared position names a reader that was not measured: ") + name % key)
    found = Counter(_key(row) for row in rows if row["reader"] != STRICT and row["kind"] != "boundary")
    listed = Counter(_key(row) for row in entries if row["reader"] != STRICT)
    out += ["not declared: " + name % key for key in sorted((found - listed).elements())]
    for key in sorted((listed - found).elements()):
        out.append(("declared position no longer occurs, remove it: " if key[0] in measured
                    else "declared position names a reader that was not measured: ") + name % key)
    counts = Counter(row["reader"] for row in rows if row["kind"] == "boundary")
    for reader in sorted(set(counts) | set(limits["boundary"])):
        if reader == STRICT:
            if reader in limits["boundary"]:
                out.append("a boundary count may not be declared for %s" % STRICT)
            continue
        if reader in measured and counts[reader] != limits["boundary"].get(reader, 0):
            out.append("%s: %d script-boundary join(s), declared %d"
                       % (reader, counts[reader], limits["boundary"].get(reader, 0)))
    return out


def evaluate(pdf_path: str, spec, source: list[str] | None = None, limits_path: str = LIMITS_PATH) -> dict:
    source = source_pages(spec) if source is None else source
    reader_pages, errors = read_document(pdf_path)
    rows, broken = [], ["required reader failed: %s (%s)" % item for item in sorted(errors.items())]
    for reader, pages in sorted(reader_pages.items()):
        try:
            rows += measure(source, {reader: pages})
        except ValueError as exc:
            broken.append("%s: %s" % (reader, exc))
    limits = declared(spec.__name__, limits_path)
    return {"rows": rows, "limits": limits, "problems": broken + problems(rows, limits, set(reader_pages)),
            "warnings": warnings(rows, limits), "readers": sorted(reader_pages)}


def summary(rows: list[dict]) -> str:
    counts = Counter((row["reader"], row["kind"]) for row in rows)
    return " · ".join("%s %s" % (reader, " ".join("%s %d" % (kind, counts[reader, kind])
                                                 for kind in copied_words.KINDS if counts[reader, kind]) or "0")
                      for reader in REQUIRED_READERS)


def proposal(rows: list[dict]) -> dict:
    return {"positions": [dict(zip(("reader", "page", "kind", "words"), _key(row))) for row in rows
                          if row["reader"] != STRICT and row["kind"] != "boundary"],
            "boundary": dict(sorted(Counter(row["reader"] for row in rows
                                            if row["kind"] == "boundary" and row["reader"] != STRICT).items()))}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("pdf", nargs="?", default=None)
    spec_loader.add_spec_flag(parser)
    parser.add_argument("--json")
    parser.add_argument("--propose", action="store_true", help="print the declaration that matches this file")
    parser.add_argument("--limits", default=LIMITS_PATH,
                        help="the declaration file (the test drives this command with a copy missing a row)")
    args = parser.parse_args()
    spec = spec_loader.load(args.spec)
    pdf_path = args.pdf or spec_loader.default_pdf(spec)
    if not os.path.isfile(pdf_path):
        print("copied-words: no such file: %s" % pdf_path, file=sys.stderr)
        return 2
    result = evaluate(os.path.abspath(pdf_path), spec, limits_path=args.limits)
    if args.propose:
        print(json.dumps({spec.__name__: proposal(result["rows"])}, ensure_ascii=False, indent=1))
        return 0
    if args.json:
        with open(args.json, "w", encoding="utf-8") as handle:
            json.dump({"pdf": os.path.basename(pdf_path), "spec": spec.__name__, **result}, handle,
                      ensure_ascii=False, indent=1)
    for line in result["problems"]:
        print("  " + line)
    for line in result["warnings"]:
        # `::warning::` puts it on the run's page in GitHub, not only in the step's log
        print(("::warning title=copied-words::" if os.environ.get("GITHUB_ACTIONS") else "WARNING copied-words - ")
              + line)
    print("%s copied-words - %s · declared positions: %d · reader defects: %d · warnings: %d" % (
        "FAIL" if result["problems"] else "PASS", summary(result["rows"]), len(result["limits"]["positions"]),
        len(result["limits"]["reader_defect"]), len(result["warnings"])))
    return 1 if result["problems"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
