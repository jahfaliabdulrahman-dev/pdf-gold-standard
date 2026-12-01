#!/usr/bin/env python3
"""The segment-order rule: a reader is judged against the PAGE, never against the other readers.

Every case here is synthetic — boxes at known coordinates — so the rule is proved without a corpus, before
any measurement. One case per branch of the declared rule (SPEC §`segment-order`, PR-8):

  · a correct segment, an exactly reversed one, and a permutation that is neither;
  · a line with no reference match ⇒ not judged, counted, nobody accused;
  · a letter-reversed reading ⇒ outside the judgement (`visual-order`'s finding);
  · two columns ⇒ two segments (a gutter must not become one line);
  · a Latin or a numeric word between two Arabic runs ⇒ the run ends there;
  · a rotated glyph and a rotated page ⇒ excluded, and the rotation is counted;
  · an ambiguous multiset ⇒ judged only when every candidate says the same thing;
  · the jury independence condition هـ asks for: a reader's positions do not move when the other readers do.

The real population is deposited in `docs/checker-v0/measurements/segment-order.json` and the conditions are
re-read from it at the end — no number is typed here.
"""
import ast
import json
import os
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, REPO)

from conformance.checks import lexical, segment_order                          # noqa: E402
from conformance.readers import GEOMETRY_READER                                 # noqa: E402
import arabic_pdf_check.blind as blind                                          # noqa: E402

A, B, C = "كتاب", "مدرسة", "قلم"
NA, NB, NC = (lexical.normalize(w) for w in (A, B, C))
VOCAB = frozenset({NA, NB, NC})
ARTIFACT = os.path.join(REPO, "docs", "checker-v0", "measurements", "segment-order.json")

passed = 0


# A COMMITTED text-bearing PDF, not a build output: `report.pdf` exists only after the macOS build job, so the
# Linux checker job (which runs this test before any artifact is downloaded) never had it, and the fixture
# silently returned None under a message that blamed pikepdf (CI run 46459715467, checker-linux).
ROTATE_SOURCE = os.path.join(REPO, "conformance", "readers", "controls", "poppler-bidi-fixture.pdf")


def _rotated_copy() -> tuple[str | None, str]:
    """(path, why) — a one-page copy of a committed PDF with /Rotate 90, the only fixture that proves the reader
    reports it. On failure the path is None and `why` names the real cause; nothing is swallowed silently."""
    try:
        import pikepdf
        src = pikepdf.open(ROTATE_SOURCE)
        out = pikepdf.new()
        out.pages.extend(src.pages[:1])
        out.pages[0].Rotate = 90
        path = os.path.join(os.environ.get("TMPDIR", "/tmp"), "segment-order-rot90.pdf")
        out.save(path)
        return path, ""
    except Exception as exc:                                              # noqa: BLE001 — reported, not hidden
        return None, f"{type(exc).__name__}: {exc}"


def check(name: str, condition: bool, detail: str = "") -> None:
    global passed
    if not condition:
        print(f"FAIL {name} — {detail}")
        raise SystemExit(1)
    passed += 1
    print(f"PASS {name}")


def glyph(text: str, x0: float, y0: float = 100.0, size: float = 10.0, width: float = 6.0,
          upright: bool = True) -> dict:
    return {"x0": x0, "x1": x0 + width, "y0": y0, "y1": y0 + size, "size": size, "text": text,
            "upright": upright}


def word(text: str, right: float, y0: float = 100.0, size: float = 10.0, step: float = 6.0) -> list[dict]:
    """Glyphs of one word laid out RIGHT TO LEFT: the first logical letter has the largest x0."""
    return [glyph(ch, right - (i + 1) * step, y0=y0, size=size, width=step * 0.9)
            for i, ch in enumerate(text)]


def word_width(text: str, step: float = 6.0) -> float:
    return len(text) * step


def line(*words: str, right: float = 300.0, gap: float = 6.0, y0: float = 100.0, size: float = 10.0) -> list[dict]:
    """Words laid out right to left with `gap` points between them (0.6 em by default: one word space)."""
    boxes, x = [], right
    for w in words:
        boxes += word(w, x, y0=y0, size=size)
        x -= word_width(w) + gap
    return boxes


def latin_word(text: str, left: float, y0: float = 100.0, size: float = 10.0, step: float = 6.0) -> list[dict]:
    """A Latin word laid out LEFT TO RIGHT: its glyphs are drawn in reading order, unlike an Arabic word."""
    return [glyph(ch, left + i * step, y0=y0, size=size, width=step * 0.9)
            for i, ch in enumerate(text)]


def mixed_line(*parts: tuple[str, str], right: float = 300.0, gap: float = 6.0,
          y0: float = 100.0, size: float = 10.0) -> list[dict]:
    """Parts laid out right to left, each Arabic word in `word()` and each Latin word in `latin_word()`.

    `gap` is kept under `COLUMN_GAP` so the parts stay one PIECE; a test that wants a gutter passes a larger
    gap and gets two pieces.
    """
    boxes, x = [], right
    for kind, text in parts:
        if kind == "ar":
            boxes += word(text, x, y0=y0, size=size)
            x -= word_width(text)
        else:
            left = x - word_width(text)
            boxes += latin_word(text, left, y0=y0, size=size)
            x = left
        x -= gap
    return boxes


def page(*box_groups: list[dict], rotate: int = 0) -> dict:
    return {"rotate": rotate, "boxes": [b for group in box_groups for b in group]}


def reference(*pages: dict) -> list[dict]:
    return segment_order.reference_pages(list(pages))


def _imports(path: str) -> set[str]:
    """Every module and imported name a file names — `ast`, because a text scan misses `import pr8_measure`."""
    tree = ast.parse(open(path, encoding="utf-8").read())
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module.split(".")[0])
            names |= {alias.name for alias in node.names}
    return names


def _island_literals(path: str) -> list[str]:
    """String constants that spell the island wire value, docstrings excluded (prose may describe, code may not)."""
    tree = ast.parse(open(path, encoding="utf-8").read())
    docstrings = {id(node.body[0].value) for node in ast.walk(tree)
                  if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                  and node.body and isinstance(node.body[0], ast.Expr)
                  and isinstance(node.body[0].value, ast.Constant)
                  and isinstance(node.body[0].value.value, str)}
    return [node.value for node in ast.walk(tree)
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
            and id(node) not in docstrings and "line-across-ltr" in node.value]


def _vote_surface() -> set[str]:
    """The transitive import closure of `scripts/` onto the retired vote — producers only, not their tests."""
    scripts = os.path.join(REPO, "scripts")
    modules = {name[:-3]: _imports(os.path.join(scripts, name))
               for name in sorted(os.listdir(scripts))
               if name.endswith(".py") and not name.startswith("test_") and name != "retired_segment_order.py"}
    reach = {name for name, imports in modules.items()
             if "retired_segment_order" in imports or "majority_rule" in imports}
    grew = True
    while grew:
        grew = False
        for name, imports in modules.items():
            if name not in reach and imports & reach:
                reach.add(name)
                grew = True
    return {f"{name}.py" for name in reach}


def main() -> int:
    # 0. the SCOPES are a WIRE CONTRACT with one definition (PR-12). The values are pinned here on purpose: a
    # test that imported them without pinning would pass while the emitted string changed under every consumer
    # that had a copy. The literal appears in exactly two places now — this assertion and `$defs.scope` — and
    # `test_schema.py` binds the second to this one.
    check("scope: the wire values are the contract",
          (segment_order.SCOPE_RUN, segment_order.SCOPE_ISLAND) == ("run", "line-across-ltr")
          and segment_order.SCOPES == (segment_order.SCOPE_RUN, segment_order.SCOPE_ISLAND),
          str(segment_order.SCOPES))

    # 0b. THE RETIRED VOTE HAS A DECLARED SURFACE (PR-12). `segment_order` ships "no majority anywhere", and a
    # measurement script may only reach the retired rule when its job IS the before column. The surface is the
    # TRANSITIVE import closure over `scripts/` (an AST walk, not a string scan): the first version matched the
    # module name and `majority_rule` textually, so `pr9_house_drops` — which reaches the vote through
    # `pr8_measure.measure` and never spells either name — was invisible while the check printed PASS next to a
    # sentence claiming the surface was enumerated. Tests inherit their subject's surface and are not counted as
    # consumers. A module outside the declared set fails; a declared module that no longer reaches it fails too
    # (a stale excuse is how a surface shrinks).
    ALLOWED_VOTE = {
        "pr8_measure.py": "the `before` column of the PR-8 measurement: the retired rule IS the subject",
        "pr8_manual_check.py": "the PR-8 manual page check compares the vote with the geometry",
        "pr8_verify.py": "the negative control: the retired rule must FAIL the same test",
        "pr9_silence.py": "numerator of the silence coverage (`majority_judged`)",
        "pr10_diagnose.py": "the PR-10 diagnosis reads the retired key against the shipped rule",
        "pr9_manual_check.py": "the page-check plumbing reads through `pr8_measure`",
        "pr9_house_drops.py": "the House drop count calls `pr8_measure.measure` — reached by CALL, not by name",
        "pr11_manual_check.py": "imports `pr9_manual_check` for the crop and reading plumbing; reads no vote",
    }
    reach = _vote_surface()
    check("vote surface: the modules that reach the retired rule are the declared ones",
          reach == set(ALLOWED_VOTE), f"unexpected: {sorted(reach - set(ALLOWED_VOTE))}, "
                                      f"stale: {sorted(set(ALLOWED_VOTE) - reach)}")
    check("vote surface: pr11_measure does not reach the vote, directly or through pr8_measure",
          "pr11_measure.py" not in reach, str(sorted(reach)))

    # 0c. THE WIRE VALUE HAS ONE SPELLING IN THE PRODUCERS (PR-12). `line-across-ltr` is unique enough to scan
    # for; `"run"` is an ordinary word, so its guarantee is the import closure above (both producers that spelled
    # the pair — `pr11_cross_host` and `segment_order_measure` — were rewritten to import `SCOPE_*`). The scan
    # reads string CONSTANTS through `ast` and skips docstrings: the value may be DESCRIBED in prose, never typed.
    offenders = {name: hits for name in sorted(os.listdir(os.path.join(REPO, "scripts")))
                 if name.endswith(".py") and not name.startswith("test_")
                 for hits in [_island_literals(os.path.join(REPO, "scripts", name))] if hits}
    check("scope: no producer spells the island wire value itself", not offenders, str(offenders))

    # 1. the reference reads the page right to left
    ref = reference(page(line(A, B)))
    check("reference: one segment of two words", len(ref[0]["segments"]) == 1, str(ref[0]["segments"]))
    check("reference: the rightmost word is first (logical order)",
          ref[0]["segments"][0]["words"] == (NA, NB), str(ref[0]["segments"][0]))

    # 1b. PR-9: a gap inside a word is NOT a word boundary. «حروفًا» with its tanween tail past WORD_GAP: before
    # the repair the reference held «حرو», the reader's «حروفًا» had no multiset match, and two true pdf.js
    # positions were lost (report page 6, PR-8 condition د). The rule is declared in the module docstring.
    letters = word("حروف", 300.0)
    tail_x = min(float(b["x0"]) for b in letters) - (segment_order.WORD_GAP * 10.0 + 1.0)
    tail = [glyph("\u064b", tail_x), glyph("ا", tail_x - 5.4)]
    marked = letters + tail
    leftmost = min(float(b["x0"]) for b in marked)
    ref = reference(page(marked + word(B, leftmost - 6.0)))
    words = ref[0]["segments"][0]["words"]
    check("boundary: a tanween tail past WORD_GAP joins its word (one word, not a fragment)",
          words == (lexical.normalize("حروفًا"), NB), str(words))

    # 1c. two words with a real gap stay two words: the repair never glues a segment into one word
    ref = reference(page(line(A, B)))
    words = ref[0]["segments"][0]["words"]
    check("boundary: a real inter-word gap is still a boundary", words == (NA, NB), str(words))

    # 1d. a DRAWN space is a boundary even when the boxes overlap: only the glyph can separate these two
    first = word(A, 300.0)
    after = min(float(b["x0"]) for b in first)
    space = glyph(" ", after - 1.5, width=1.0)
    second = word(B, float(space["x0"]) - 0.1)
    ref = reference(page(first + [space] + second))
    words = ref[0]["segments"][0]["words"]
    check("boundary: a drawn space separates two words with no gap at all", words == (NA, NB), str(words))

    # 1e. the repair must NOT glue a two-letter word: «في» carries no mark, so it keeps its own boundary
    row = sorted(line("في", A), key=lambda b: float(b["x0"]))
    groups = segment_order._word_groups(row)
    check("boundary: a mark-free short word is not joined", len(groups) == 2, f"{len(groups)} group(s)")

    # 1f. the WIDER rule was rejected on measurement: a vocalised letter («رَّ») is not a tail. Measured on the
    # full population it DROPPED three true positions (owner-25, owner-26 for pdfium, calibration-51 for pdfkit)
    # — that drop is why it was refused (SPEC §segment-order PR-9). Coverage was not the reason.
    marked_letter = word("ر", 300.0) + [glyph("\u0651", 294.0), glyph("\u064e", 291.0)]
    row = sorted(marked_letter + word(A, 270.0), key=lambda b: float(b["x0"]))
    groups = segment_order._word_groups(row)
    check("boundary: a vocalised letter is not a tail and keeps its boundary", len(groups) == 2,
          f"{len(groups)} group(s)")

    # 1g. PR-9 round 2: a FORMAT glyph (category Cf) is transparent. Rebuilt from the measured boxes of report
    # page 6: «و» ends at 427.95, a zero-width U+200B sits at 424.11, «ف» starts at 422.99. Reading the gap from
    # the zero-width box's x1 gave 3.84 pt (past WORD_GAP = 1.2 pt at size 10) and split «حروفًا» into «حرو» +
    # «‏فًا». The anchor is the right edge of the group's LETTERS, so the gap is 0.
    def literal(text_x: list[tuple[str, float, float]]) -> list[dict]:
        return [{"x0": x0, "x1": x0 + w, "y0": 100.0, "y1": 110.0, "size": 10.0, "text": t, "upright": True}
                for t, x0, w in text_x]

    measured = literal([("ح", 436.46, 6.97), ("ر", 432.95, 3.51), ("و", 427.95, 4.96),
                        ("\u200b", 424.11, 0.0), ("ف", 422.99, 4.96), ("ً", 422.77, 0.22), ("ا", 420.03, 2.97)])
    row = sorted(measured, key=lambda b: float(b["x0"]))
    groups = segment_order._word_groups(row)
    check("transparent: a zero-width format box inside a word does not split it",
          len(groups) == 1, f"{len(groups)} group(s): {[segment_order._glyph_text(g) for g in groups]}")
    check("transparent: the joined word is the whole word «حروفًا»",
          lexical.tokens(segment_order._glyph_text(groups[0])) == [(lexical.normalize("حروفًا"),
                                                                   lexical.normalize("حروفًا"))],
          str(lexical.tokens(segment_order._glyph_text(groups[0]))))

    # 1h. a REAL gap with a format glyph in it stays a boundary: transparency must not glue two words
    first = word(A, 300.0)
    left_edge = min(float(b["x0"]) for b in first)         # 276.0
    cf_in_gap = glyph("\u200b", left_edge - 1.5, width=0.0)
    second = word(B, left_edge - 3.0)                      # a 3 pt gap, past WORD_GAP (1.2 pt at size 10)
    row = sorted(first + [cf_in_gap] + second, key=lambda b: float(b["x0"]))
    groups = segment_order._word_groups(row)
    check("transparent: a real gap with a format glyph in it is still a boundary",
          len(groups) == 2, f"{len(groups)} group(s): {[segment_order._glyph_text(g) for g in groups]}")

    # 1i. RLM at the START of a line opens no empty group and adds no boundary
    first = word(A, 300.0)
    rlm = glyph("\u200f", 312.0, width=0.0)
    row = sorted([rlm] + first, key=lambda b: float(b["x0"]))
    groups = segment_order._word_groups(row)
    check("transparent: RLM at the line start opens no group", len(groups) == 1 and all(groups),
          f"{len(groups)} group(s)")
    check("transparent: RLM at the line start leaves the word intact",
          [segment_order._glyph_text(g) for g in groups] == [lexical.normalize(A)],
          str([segment_order._glyph_text(g) for g in groups]))

    # 1j. the anchor being the MAX edge does not erase a gap that exists: a wide (bold) letter that reaches past
    # the letter after it joins THAT letter, and the word beyond the real gap keeps its own boundary
    wide = glyph("ك", 300.0, width=14.0)                   # x1 = 314: reaches past the next letter's x0
    touching = glyph("ت", 306.0, width=6.0)                # inside the wide letter's span
    far = [glyph("م", 322.0, width=6.0)]                   # x0 322: an 8 pt gap past the group's edge (314)
    row = sorted([wide, touching] + far, key=lambda b: float(b["x0"]))
    groups = segment_order._word_groups(row)
    check("anchor: an overlapping wide letter does not swallow the word after a real gap",
          len(groups) == 2 and len(groups[0]) == 2,
          f"{len(groups)} group(s), first has {len(groups[0]) if groups else 0} glyph(s)")

    # 2. the reader that matches the page is correct and is not accused
    found, stats = segment_order.evaluate({"r": f"{A} {B}"}, VOCAB, ref)
    check("correct: the page's order is not a position", found == {}, str(found))
    check("correct: counted as judged and correct",
          (stats["judged"], stats["correct"], stats["unmatched"]) == (1, 1, 0), str(stats))

    # 3. the exact reverse of the page IS the position
    found, stats = segment_order.evaluate({"r": f"{B} {A}"}, VOCAB, ref)
    check("reversed: the exact reverse is one position", len(found.get("r") or []) == 1, str(found))
    check("reversed: the evidence names the geometric reference and the place",
          (found["r"][0]["reference"], found["r"][0]["page"], isinstance(found["r"][0]["line"], int))
          == ("geometry", 1, True), str(found["r"][0]))
    check("reversed: the reference order is carried for the reader of the report",
          found["r"][0]["reversed_of"] == [NA, NB], str(found["r"][0]))
    check("reversed: no `voters`/`agree` anywhere in the evidence",
          not ({"voters", "agree"} & set(found["r"][0])), str(found["r"][0]))

    # 4. a permutation that is neither the page's order nor its reverse is not this signal
    three = reference(page(line(A, B, C)))
    found, stats = segment_order.evaluate({"r": f"{A} {C} {B}"}, VOCAB, three)
    check("permutation: not a reversal, not a position", found == {}, str(found))
    check("permutation: still judged (so it counts toward coverage)", stats["judged"] == 1, str(stats))

    # 5. no reference match ⇒ not judged, and nobody is accused
    found, stats = segment_order.evaluate({"r": "نصٌّ آخر تمامًا"}, VOCAB, ref)
    check("no-match: no position and no accusation", found == {}, str(found))
    check("no-match: counted as not judged", stats["unmatched"] == 1 and stats["judged"] == 0, str(stats))

    # 6. a letter-reversed reader is visual-order's finding, not this one
    reversed_letters = " ".join(w[::-1] for w in (B, A))
    found, stats = segment_order.evaluate({"v": reversed_letters}, VOCAB, ref)
    check("letter-reversed: outside the judgement", found == {} and stats["letter_reversed"] == 1, str(stats))

    # 7. no reference at all: silent, with a state a caller can print
    found, stats = segment_order.evaluate({"r": f"{B} {A}"}, VOCAB, None)
    check("no-reference: silent and declared", found == {} and stats["reference"] == "absent", str(stats))
    found, stats = segment_order.evaluate({"r": f"{B} {A}"}, VOCAB, reference(page([], rotate=0)))
    check("empty-reference: silent and declared", found == {} and stats["reference"] == "empty", str(stats))

    # 8. a gutter makes two segments, so a merged reader line cannot be judged against a merged reference
    two_columns = reference(page(line(A, B, right=300.0) + line(C, A, right=150.0)))
    check("columns: two segments, not one line", len(two_columns[0]["segments"]) == 2,
          str([s["words"] for s in two_columns[0]["segments"]]))
    found, stats = segment_order.evaluate({"r": f"{A} {B} {C} {A}"}, VOCAB, two_columns)
    check("columns: a reader that merges them is not judged (silence, not an accusation)", found == {},
          str(found))

    # 9. a Latin word ends the Arabic run
    mixed = page(line(A, B) + [glyph("L", 200.0), glyph("a", 206.0), glyph("t", 212.0)]
                 + line(C, A, right=190.0))
    runs = reference(mixed)[0]["segments"]
    check("latin: the run ends at a Latin word", sorted(s["words"] for s in runs) == sorted([(NA, NB), (NC, NA)]),
          str([s["words"] for s in runs]))
    found, stats = segment_order.evaluate({"r": f"{A} {B} {C} {A}"}, VOCAB, reference(mixed))
    check("latin: a reader that spans the Latin word is not judged", found == {}, str(found))

    # 10. a numeric run is TRANSPARENT: UAX #9 keeps the Arabic words' order across it (the report's own
    #     footer «الإصدار ١٫٤ · نوفمبر ٢٠٢٦» is one run of two Arabic words, and making the digits a boundary
    #     cost five real pdf.js positions there). Laid out here with every gap under the column gap, so the
    #     only boundary under test is the digits themselves.
    numeric = page(word(A, 300.0) + [glyph("2", 264.0), glyph("1", 258.0)] + word(B, 252.0) + word(C, 216.0))
    runs = reference(numeric)[0]["segments"]
    check("digits: transparent, the run continues across a number",
          len(runs) == 1 and runs[0]["words"] == (NA, NB, NC), str([s["words"] for s in runs]))

    # 11. punctuation is transparent: «A B:» is one run of two words
    punctuated = page(line(A, B, right=300.0) + [glyph(":", 210.0, width=3.0)])
    check("punctuation: does not break the run", len(reference(punctuated)[0]["segments"]) == 1,
          str(reference(punctuated)[0]["segments"]))
    found, _ = segment_order.evaluate({"r": f"{B} {A}"}, VOCAB, reference(punctuated))
    check("punctuation: a reversed reader is still judged", len(found.get("r") or []) == 1, str(found))

    # 11b. a two-letter word («في») is dropped by the tokenizer on BOTH sides, and it keeps the run open on
    #      both — an asymmetry here cost coverage: the reference closed the run, the reader did not
    short_word = page(line(A, "في", B, right=300.0))
    check("short-word: transparent, the run continues", len(reference(short_word)[0]["segments"]) == 1,
          str(reference(short_word)[0]["segments"]))
    found, _stats = segment_order.evaluate({"r": f"{B} في {A}"}, VOCAB, reference(short_word))
    check("short-word: a reversed reader is still judged", len(found.get("r") or []) == 1, str(found))

    # 12. rotated glyphs and rotated pages
    rotated_glyph = page(line(A, B) + [{**g, "upright": False} for g in line(C, A, y0=300.0)])
    check("upright: a rotated line is excluded from the reference",
          len(reference(rotated_glyph)[0]["segments"]) == 1, str(reference(rotated_glyph)[0]["segments"]))
    rotated_page = reference(page(line(A, B), rotate=90))
    check("rotation: a rotated page is not judged", rotated_page[0]["segments"] == [], str(rotated_page))
    # The hand-made dict above proves the RULE honours `rotate`; it does not prove the READER reports it. The
    # first version of this guard read `LTPage.rotate`, which pdfminer always sets to 0 (measured in
    # 20260107: `PDFPageAggregator.begin_page` passes no rotate), so the guard could never fire. This one goes
    # through the real extraction on a real /Rotate 90 page.
    rotated_pdf, why = _rotated_copy()
    if rotated_pdf:
        got = segment_order.reference_pages(blind.isolate.boxes(GEOMETRY_READER, rotated_pdf))
        check("rotation: the reader reports /Rotate, so the guard can fire",
              bool(got) and all(page["rotate"] == 90 for page in got), str([p["rotate"] for p in got]))
        os.unlink(rotated_pdf)
    else:
        check("rotation: the reader reports /Rotate, so the guard can fire", False,
              f"could not build the /Rotate 90 fixture from {os.path.relpath(ROTATE_SOURCE, REPO)}: {why}")
    _found, stats = segment_order.evaluate({"r": f"{B} {A}"}, VOCAB, rotated_page)
    check("rotation: counted, not silently clean", stats["rotated_pages"] == 1, str(stats))

    # 13. an ambiguous multiset: judged when every candidate agrees, refused when they disagree
    twice = reference(page(line(A, B, right=300.0), line(A, B, right=300.0, y0=300.0)))
    found, stats = segment_order.evaluate({"r": f"{B} {A}"}, VOCAB, twice)
    check("ambiguity: two identical segments ⇒ the verdict is the same either way", len(found.get("r") or []) == 1,
          str(found))
    disagree = reference(page(line(A, B, right=300.0), line(B, A, right=300.0, y0=300.0)))
    found, stats = segment_order.evaluate({"r": f"{B} {A}"}, VOCAB, disagree)
    check("ambiguity: candidates that disagree ⇒ not judged", found == {} and stats["unmatched"] == 1, str(stats))

    # 14. a palindrome cannot be told apart from its reverse
    palindrome = reference(page(line(A, A)))
    found, stats = segment_order.evaluate({"r": f"{A} {A}"}, VOCAB, palindrome)
    check("palindrome: skipped", found == {}, str(found))

    # 15. condition هـ, structurally: the reader set cannot move a reader's verdict
    docs = {"a": f"{B} {A}", "b": f"{A} {B}", "c": f"{A} {B}"}
    alone, _ = segment_order.evaluate({"a": docs["a"]}, VOCAB, ref)
    crowd, _ = segment_order.evaluate(docs, VOCAB, ref)
    check("jury: one reader alone and one among three are judged the same",
          alone.get("a") == crowd.get("a") and alone["a"][0]["line"] == crowd["a"][0]["line"],
          f"{alone} vs {crowd}")

    # 16. PR-11 — the line across a Latin island: the piece's Arabic words, ordered descending x, with the
    #     Latin island skipped. Every shape the rule declares has a case here; the numbers are synthetic.
    island = reference(page(mixed_line(("ar", A), ("la", "PDF"), ("ar", B))))
    check("island: the piece yields one island key of the two Arabic words",
          [k["words"] for k in island[0]["islands"]] == [(NA, NB)],
          str([k["words"] for k in island[0]["islands"]]))
    check("island: the two one-word Arabic runs are not runs (the island key is the only object)",
          island[0]["segments"] == [], str(island[0]["segments"]))
    found, stats = segment_order.evaluate({"r": f"{A} PDF {B}"}, VOCAB, island)
    check("island: the page's order is correct and is not a position", found == {}, str(found))
    check("island: the correct line is judged and counted",
          (stats["island_lines_judged"], stats["island_lines_correct"]) == (1, 1), str(stats))
    found, stats = segment_order.evaluate({"r": f"{B} PDF {A}"}, VOCAB, island)
    check("island: swapping the two Arabic parts around the island is one position",
          len(found.get("r") or []) == 1, str(found))
    check("island: the position carries scope line-across-ltr",
          found["r"][0]["scope"] == "line-across-ltr", str(found["r"][0]))
    check("island: the position names the page and the place",
          (found["r"][0]["page"], isinstance(found["r"][0]["line"], int)) == (1, True),
          str(found["r"][0]))

    # 16a. a line already judged by a run is NOT judged a second time: the island pass abstains.
    guarded = reference(page(mixed_line(("ar", A), ("ar", B), ("la", "PDF"), ("ar", C))))
    found, stats = segment_order.evaluate({"r": f"{A} {B} PDF {C}"}, VOCAB, guarded)
    check("island: a line whose run was judged is guarded (no second judgement)",
          stats["island_lines_guarded"] == 1 and stats["island_lines_judged"] == 0, str(stats))
    check("island: the guarded line produces no position", found == {}, str(found))

    # 16b. a piece with no Latin word has no island key (the run rule owns it)
    plain = reference(page(line(A, B)))
    check("island: a piece without a Latin word has no island key",
          plain[0]["islands"] == [] and plain[0]["ltr_pieces"] == 0, str(plain[0]))
    found, stats = segment_order.evaluate({"r": f"{A} {B}"}, VOCAB, plain)
    check("island: a line without a Latin token is never guarded as an island candidate",
          stats["island_lines_guarded"] == 0 and stats["judged"] == 1 and stats["island_lines_judged"] == 0, str(stats))

    # 16c. the rightmost STRONG word is Latin ⇒ the piece is not a right-to-left paragraph: no key, counted.
    right_latin = reference(page(mixed_line(("la", "PDF"), ("ar", A), ("ar", B))))
    check("island: a Latin word at the right edge leaves the piece undetermined",
          right_latin[0]["islands"] == [] and right_latin[0]["ltr_pieces"] == 1,
          str((right_latin[0]["islands"], right_latin[0]["ltr_pieces"])))

    # 16d. Arabic does not outnumber Latin ⇒ no key, counted.
    few_arabic = reference(page(mixed_line(("ar", A), ("la", "PDF"), ("la", "XY"))))
    check("island: Arabic words must outnumber Latin ones",
          few_arabic[0]["islands"] == [] and few_arabic[0]["ltr_pieces"] == 1,
          str((few_arabic[0]["islands"], few_arabic[0]["ltr_pieces"])))

    # 16e. a partial order is NOT judged (this key has no block alignment)
    three_island = reference(page(mixed_line(("ar", A), ("ar", B), ("la", "PDF"), ("ar", C))))
    found, stats = segment_order.evaluate({"r": f"{A} {C} {B} PDF"}, VOCAB, three_island)
    check("island: a partial order is other, not judged and not a position",
          found == {} and stats["island_lines_other"] == 1 and stats["island_lines_judged"] == 0,
          str((found, stats)))

    # 16e2. a piece that passes the RTL test but yields fewer than two tokenisable words is COUNTED as short,
    #      not silently dropped from every counter.
    under_floor = reference(page(mixed_line(("ar", A), ("la", "PDF"), ("ar", "في"))))
    check("island: an under-floor piece is counted as short and yields no key",
          under_floor[0]["islands"] == [] and under_floor[0]["short_pieces"] == 1,
          str((under_floor[0]["islands"], under_floor[0]["short_pieces"])))

    # 16e3. a palindrome island key has no reader twin (its reverse is itself); the key exists, no position.
    palindromic = reference(page(mixed_line(("ar", A), ("la", "PDF"), ("ar", A))))
    found, stats = segment_order.evaluate({"r": f"{A} PDF {A}"}, VOCAB, palindromic)
    check("island: a palindrome key is built but never judged",
          palindromic[0]["islands"] and len(palindromic[0]["islands"]) == 1
          and found == {} and stats["island_lines_judged"] == 0 and stats["island_lines_other"] == 0,
          str((palindromic[0]["islands"], found, stats)))

    # 16e4. a letter-reversed mixed line is visual-order's finding; the island pass abstains and counts it.
    rev_vocab = frozenset((VOCAB - {NA}) | {NA[::-1]})
    found, stats = segment_order.evaluate({"r": f"{A} PDF {B}"}, rev_vocab, island)
    check("island: a letter-reversed mixed line is guarded, not judged",
          found == {} and stats["island_letter"] == 1 and stats["island_lines_judged"] == 0,
          str((found, stats)))

    # 16b2. the line encoding is band*1000+run and refuses a 1000th key in one band.
    boxes, x = [], 100000.0
    for _ in range(1000):
        boxes += word(A, x)
        boxes += word(B, x - word_width(A) - 6.0)
        x -= word_width(A) + word_width(B) + 6.0 + 20.0
    bounded = False
    try:
        reference({"rotate": 0, "boxes": boxes})
    except ValueError:
        bounded = True
    check("encoding: a band refuses a 1000th key instead of colliding", bounded, "no ValueError")

    # 16f. a gutter ends the piece: no island key across two columns
    guttered = reference(page(mixed_line(("ar", A), ("la", "PDF"), ("ar", B), gap=1.5 * 10.0)))
    check("island: a column gutter forbids the key (no piece spans it)",
          guttered[0]["islands"] == [], str(guttered[0]["islands"]))

    # 16g. the reader's line needs a Latin token: without one the island pass never sees it
    found, stats = segment_order.evaluate({"r": f"{B} {A}"}, VOCAB, island)
    check("island: a reader line without a Latin token is not an island line",
          found == {} and stats["island_lines_judged"] == 0, str((found, stats)))

    # 16h. candidates that disagree are not evidence
    two_keys = reference(page(mixed_line(("ar", A), ("la", "PDF"), ("ar", B)),
                              mixed_line(("ar", B), ("la", "PDF"), ("ar", A), y0=300.0)))
    found, stats = segment_order.evaluate({"r": f"{A} PDF {B}"}, VOCAB, two_keys)
    check("island: two keys with the same words but opposite orders ⇒ not judged",
          found == {} and stats["island_lines_unmatched"] == 1, str((found, stats)))

    # 16i. a rotated page has no island keys either
    rotated_island = reference(page(mixed_line(("ar", A), ("la", "PDF"), ("ar", B)), rotate=90))
    check("island: a rotated page carries no island key",
          rotated_island[0]["islands"] == [] and rotated_island[0]["ltr_pieces"] == 0,
          str(rotated_island[0]))

    # 16j. the two-word key is the declared floor, and a run position keeps scope=run
    found, _stats = segment_order.evaluate({"r": f"{B} {A}"}, VOCAB, ref)
    check("scope: a run position carries scope=run", found["r"][0]["scope"] == "run", str(found["r"][0]))
    check("island: the shipped floor is two words (najd's line 15 after «في» is dropped)",
          segment_order.ISLAND_MIN_WORDS == 2, str(segment_order.ISLAND_MIN_WORDS))

    # 17. the deposited population (regenerated by `scripts/pr8_measure.py` from the real files)
    if os.path.exists(ARTIFACT):
        art = json.load(open(ARTIFACT, encoding="utf-8"))
        rule = (art["sets"].get("zatca") or {}).get("rule") or ""
        check("artifact: produced by the geometric rule",
              rule.startswith("geometry") and "no majority" in rule, rule[:80])
        check("artifact: one schema for every set", art.get("schema") == "segment-order/5", str(art.get("schema")))
        # Condition (ب) needs a regression guard: clean-documents-02 is najd, and its pdf.js evidence must stay
        # one run position plus one island position. Losing the island would otherwise leave this suite green.
        najd = next(row for row in art["sets"]["clean-documents"]["files"]
                    if row.get("label") == "clean-documents-02")
        check("artifact: najd keeps two pdf.js positions — one run, one island",
              najd["readers"].get("pdfjs") == 2
              and najd.get("scopes") == {"run": 1, "line-across-ltr": 1},
              str({k: najd.get(k) for k in ("readers", "scopes")}))
        zatca = art["sets"]["zatca"]
        pdfium = [row["readers"].get("pdfium", 0) for row in zatca["files"]]
        others = [v for row in zatca["files"] for k, v in row["readers"].items() if k != "pdfium"]
        check("artifact: pdfium carries the ZATCA reversal and no other reader does",
              sum(pdfium) > 0 and all(v == 0 for v in others), str(zatca["totals"]))
        must = json.load(open(os.path.join(REPO, "arabic_pdf_check", "thresholds.json"), encoding="utf-8"))
        value = must["values"]["segment_order_min"]["value"]
        # The clean floor is derived with the same exemption `scripts/checker_measure.py` uses: pdf.js's clean
        # positions are TRUE findings while the Firefox gate passes, so they do not raise the floor.
        exempt = ()
        try:
            gate = json.load(open(os.path.join(REPO, "docs", "checker-v0", "measurements", "pr5c",
                                               "firefox-compare.json"), encoding="utf-8"))
            if gate.get("verdict") == "pass" and all(f.get("passes") for f in gate.get("files") or []):
                exempt = ("pdfjs",)
        except (OSError, ValueError):
            pass
        clean_all = [{k: v for k, v in f["readers"].items() if k not in exempt}
                     for name in ("clean-documents", "clean-corpus-cases")
                     for f in art["sets"][name]["files"]]
        worst_clean = max([n for readers in clean_all for n in readers.values()] or [0])
        check("artifact: the clean maximum is below the shipped value", worst_clean < value,
              f"{worst_clean} vs {value}")
        # PR-3 established the constant this guards: eleven SDK files carry the pdfium row-order reversal,
        # 52 segments in all. The geometric reference may move a segment's LINE but not the reader it names.
        carrying = [n for n in pdfium if n >= 1]
        check("separation: eleven SDK files still name pdfium, and no other reader is named",
              len(carrying) == 11 and sum(pdfium) >= 52 and all(v == 0 for v in others),
              f"{len(carrying)} files, {sum(pdfium)} positions")
    else:
        print("SKIP artifact — not deposited yet (the measurement commit produces it)")

    print(f"\nSEGMENT-ORDER RULE PASSED — {passed} check(s); the page judges, the jury does not")
    return 0



if __name__ == "__main__":
    sys.exit(main())
