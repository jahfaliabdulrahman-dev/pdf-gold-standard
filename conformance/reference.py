"""One measurement path for "a file against a text", shared by the corpus certificate and the checker.

`certificate.certify` judges a file against a **corpus case**. `arabic-pdf-check verify` judges a file
against a **free text** the customer supplies. Both need the same block per reader: its version, the five
metrics, the defect counters, the limits that were applied and the ones refused. Writing that loop twice
would let the two disagree about the same file — the same reason `checks/metrics.py` is one module, and the
reason the assignment forbids the checker from carrying its own metrics.

`runner.run` (the corpus floors) consumes the SAME loop through `measure_readings`: it batches the readers'
texts for speed and then calls this module per case, so a new counter or a new limit is added here once.

What this module deliberately does NOT decide: which checks run on the file's structure. Those need a case
(headings, tables, block order), so they stay in `checks/structure.evaluate`; the checker's reference mode
reports the metrics and the file-level text facts only.
"""
from .checks import metrics

# Bidirectional control characters are removed from every excerpt: they are invisible, they can reorder the
# report line they sit in, and a copied excerpt carrying them can hijack the paste target. They are not
# evidence of a copy defect — the orientation signal carries its own scores and reader votes.
BIDI_CONTROLS = frozenset(chr(c) for c in range(0x202A, 0x202F)) | frozenset(chr(c) for c in range(0x2066, 0x206A))


def sanitize_line(line: str) -> str:
    """The one rule for an excerpt: keep spaces, drop non-printables and bidi controls.

    Shared by the blind report and the reference certificate so the two surfaces cannot drift on what an
    excerpt may carry. A newline/tab/ESC is not text in a one-line report; U+202A…U+202E and U+2066…U+2069
    are invisible controls that can reorder the line around them.
    """
    return "".join(ch for ch in (line or "") if ch == " " or (ch.isprintable() and ch not in BIDI_CONTROLS))


def file_block(scan: dict) -> dict:
    """The file-level numbers read from the content stream — defined once, next to the scan that gives them."""
    text = "\n".join(scan["text"].values())
    return {"bidi": metrics.bidi_count(text), "zero_width": metrics.zero_width_count(text),
            "notdef": scan["notdef"], "codes": scan["codes"],
            "missing_unicode": scan["missing_unicode"], "pua": scan["pua"],
            "replacement": scan["replacement"],
            "untagged_chars": len("".join(v for k, v in scan["text"].items() if k[1] < 0))}


def measure_readings(scan: dict, readings: dict, truth_text: str, furniture_text: str | None = None) -> dict:
    """The single per-reader loop: metrics, limits applied, limits refused.

    `readings` is `{reader_name: extracted_text}` for ONE file — batched by the caller when it measures many
    files. `truth_text` is REQUIRED: a measurement without a truth is `exact 0` by construction, and a
    function that silently produced that would be a trap for the next caller.

    `exact` is TXT-7's exact match with its ONE exclusion: the characters drawn inside `/Artifact`
    `/Pagination` blocks (`conformance.checks.pagination`, read from the file's structure) are excluded from
    the comparison. With no such block the predicate is the plain `N(out) == N(truth)` — the empty bag makes
    `strip_check` reduce to equality (`conformance/tests/test_pagination.py` proves that equivalence).

    The exclusion alone NEVER makes a reading exact: the excess the reader carries beyond the reference must
    equal the user's header/footer reference (`furniture_text`), checked by the same exact match, in the same
    reader. Without that reference a file with excluded text is NOT JUDGED — `exact` stays 0 and
    `pagination-text` says `na` (CHK-2, AGT-6: a not-approved check never turns into `exact 1`).
    """
    if not isinstance(truth_text, str):
        raise TypeError("measure_readings needs the truth text (str); measuring without it is not a comparison")
    from .readers import limitations, load
    from .checks import pagination

    floor_bidi = metrics.bidi_count("\n".join(scan["text"].values()))
    bag = pagination.bag(scan)
    block = {}
    for name, reading in readings.items():
        mod = load(name)
        version = mod.version()
        limits, refused, controls = limitations.usable(name, version, mode="live")
        result = metrics.measure(reading, truth_text, floor_bidi)
        # TXT-7: the running header/footer marked /Artifact /Pagination is out of the comparison; the rest
        # of the reading must be the reference, word for word in order. And the excluded part must be the
        # header/footer the user names: without that reference there is no exact match to grant.
        if not pagination.strip_check(reading, truth_text, bag)["ok"]:
            exact = 0.0
        elif not bag:
            exact = 1.0
        elif furniture_text is None:
            exact = 0.0                            # NOT JUDGED — the exclusion alone is not a proof
        else:
            exact = 1.0 if pagination.furniture_check(
                reading, truth_text, furniture_text, bag)["ok"] is True else 0.0
        result["metrics"]["exact"] = exact
        applied = [limitations.apply(lim, truth_text, reading, result, control, floor_bidi)
                   for lim, control in zip(limits, controls)]
        block[name] = {
            "version": version,
            **result["metrics"],
            "defects": result["defects"],
            "limitations_applied": [a for a in applied if a["excused"]],
            "limitations_refused": refused,
        }
    return block


def as_results(block: dict) -> dict:
    """The corpus results shape (`per_reader[name].metrics.*`), from the one flat block.

    `results.json` and `ratchet.json` were written with the metrics nested under `metrics`; a certificate
    stores them flat. The NUMBERS are computed once (`measure_readings`); this adapter only changes the shape
    the corpus contract already published, so the floors keep reading the file they know.
    """
    return {name: {"version": b["version"],
                   "metrics": {m: b[m] for m in metrics.METRICS},
                   "defects": b["defects"],
                   "limitations_applied": b["limitations_applied"],
                   "limitations_refused": b.get("limitations_refused", [])}
            for name, b in block.items()}


def mismatch_examples(truth_text: str, reading: str, limit: int = 5) -> list[dict]:
    """Up to `limit` lines of the reader's text that carry a word the truth does not.

    The free truth has no page structure, so `page` is null by construction — never a guessed number. The
    line is cut to 80 characters, not skipped: a long broken line is exactly the case a reader must see.
    """
    want = set(metrics.N(truth_text).split())
    out = []
    for raw in (reading or "").splitlines():
        # Normalize THE LINE, not the whole reading: N also folds newlines into spaces, and a reading
        # normalized whole would collapse every line into one 80-character excerpt.
        line = " ".join(metrics.N(raw).split())
        # Control characters (a PDFKit reading can carry U+0000) and bidi controls are not text: they would
        # break the reader's display and can reorder the line. One rule, shared with the blind report.
        line = sanitize_line(line)
        if not line:
            continue
        if [w for w in line.split() if w not in want]:
            out.append({"page": None, "text": line[:80]})
        if len(out) >= limit:
            break
    return out


def measure_text(pdf_path: str, truth_text: str, reader_names=None, furniture_text: str | None = None) -> dict:
    """Measure every available reader on one file against one truth text.

    Returns `{"readers": {...}, "readings": {...}, "missing": {...}, "file": {...}, "scan": {...},
    "pagination": {...}}`. `readings` carries the extracted text per reader for the caller's examples (never
    serialized as-is); `scan` is returned so a certificate can run its structure checks on the SAME parse
    instead of opening the file a second time.

    `furniture_text` is the user's reference for the running header/footer — the text TXT-7 checks on its
    own after excluding it. Without it the per-reader `ok` is `None`: NOT CHECKED, never a silent pass.

    A reader that fails on the file raises (poppler's own behaviour): a tool that could not read a file is
    not a reader that read zero characters, and an exact 0 attributed to it would enter a floor as that
    reader's number.
    """
    from .checks import mcid_text, pagination
    from .readers import available, text_many

    ok, missing = available()
    if reader_names:
        ok = {k: v for k, v in ok.items() if k in reader_names}

    scan = mcid_text.scan(pdf_path)
    readings = {name: text_many(name, [pdf_path])[0] for name in ok}
    bag = pagination.bag(scan)
    furniture = {}
    for name, reading in readings.items():
        if furniture_text is None:
            furniture[name] = {"ok": None, "detail": "not checked — no reference text for the running header/footer"}
        else:
            got = pagination.furniture_check(reading, truth_text, furniture_text, bag)
            furniture[name] = {"ok": got["ok"], "detail": got["detail"]}
    held = pagination.held_blocks(scan)
    return {"readers": measure_readings(scan, readings, truth_text, furniture_text=furniture_text),
            "readings": readings, "missing": missing, "file": file_block(scan), "scan": scan,
            "pagination": {"bag_chars": sum(bag.values()),
                           "pages": pagination.page_texts(scan),
                           "raw_pages": pagination.raw_pages(scan),
                           "held": [{"page": p, "text": t} for p, t in held],
                           "reference_supplied": furniture_text is not None,
                           "readers": furniture}}


def page_count(pdf_path: str) -> int:
    """Pages in the file, from the file's own page tree (one parser: pikepdf)."""
    import pikepdf
    with pikepdf.open(pdf_path) as pdf:
        return len(pdf.pages)
