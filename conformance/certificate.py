"""The certificate: what was measured on one file, by which tools, and a verdict that is recomputed.

Three properties make it worth more than a JSON dump:

  · **Every claim is a named check with a status.** `PASS` never stands alone; it names the tier-1 readers it
    was measured with, and `tier1_unavailable[]` records a missing one with its reason, so a PDFium-only
    certificate cannot pass for a two-reader one.
  · **The verdict is derived, not stored and believed.** `validate` re-derives PASS/FAIL from `checks`,
    `readers` and `ratchet.json`, and refuses a certificate whose stored verdict disagrees — the same lesson
    as the pipeline's veraPDF guard.
  · **The claim is bounded in the document itself.** `not_checked` carries the published totals of the
    Matterhorn Protocol (136 conditions; 87 machine-determinable, 47 requiring human judgment, 2 with no
    specific test) and says in one sentence what this certificate does *not* do: it does not claim all 87,
    it claims the ids in `checks`. PDF/UA conformance also needs the human half; a machine verdict that
    forgot that would be the most expensive kind of wrong.

`validate` never runs a control script: a certificate must be checkable without producing new facts. The
controls run in `run` and `certify`, and a limit whose control stopped reproducing is refused there.
"""
import hashlib
import json
import os
import re
import subprocess
import tomllib

import pikepdf

from .checks import metrics
from .hashing import sha256_file

MATTERHORN = {
    "source": "Matterhorn Protocol 1.1 (PDF Association, CC BY 4.0, 2021), «Matterhorn Protocol Checkpoints»",
    "conditions_total": 136,
    "machine_determinable": 87,
    "human_judgment": 47,
    "no_specific_test": ["23-001", "27-001"],
    "note": "This certificate claims only the ids listed in `checks`. The 87 machine-determinable conditions "
            "are conditions software CAN determine, not conditions this tool checks; the 47 that need human "
            "judgment are outside it by construction.",
}

_COMMIT_RE = re.compile(r"^[0-9a-f]{40}$")

HERE = os.path.dirname(os.path.abspath(__file__))
SCHEMA = os.path.join(HERE, "schema", "certificate.v1.json")
SCHEMA_V2 = os.path.join(HERE, "schema", "certificate.v2.json")


class CertError(RuntimeError):
    """The certificate cannot be issued or is not valid — refused by name."""


def _sha256(path: str) -> str:
    return sha256_file(path)


def _stamped_commit() -> tuple[str, bool] | None:
    """The commit and dirty bit setuptools-scm stamped into the wheel at build time — read from the package, never git."""
    try:
        from . import _version
    except ImportError:
        return None
    raw = getattr(_version, "commit_id", None) or getattr(_version, "__commit_id__", None)
    if not raw:
        return None
    node = str(raw).strip()
    if node.startswith("g"):
        node = node[1:]
    commit = node.split(".", 1)[0]
    if not _COMMIT_RE.fullmatch(commit):
        return None
    dirty = bool(getattr(_version, "dirty", getattr(_version, "__dirty__", False)))
    if ".d" in node:
        dirty = True
    return commit, dirty


def _own_checkout_commit() -> tuple[str, bool] | None:
    """Developer checkout only: read git AFTER proving the package root is our own repository root.

    `git -C` climbs to the nearest repository; without the top-level equality and the project-name check, a
    wheel installed inside a customer's repository would name the customer's HEAD as our code. A wheel in
    site-packages has no root `pyproject.toml`, so `pipeline_commit()` skips this path and reads its stamped
    `_version.py` commit; no subprocess is spawned in an installed wheel.
    """
    root = os.path.dirname(HERE)
    try:
        with open(os.path.join(root, "pyproject.toml"), "rb") as fh:
            if (tomllib.load(fh).get("project") or {}).get("name") != "arabic-pdf-check":
                return None
        top = subprocess.run(["git", "-C", root, "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True, timeout=60)
        if top.returncode != 0 or os.path.realpath(top.stdout.strip()) != os.path.realpath(root):
            return None
        head = subprocess.run(["git", "-C", root, "rev-parse", "HEAD"],
                              capture_output=True, text=True, timeout=60)
        if head.returncode != 0 or not _COMMIT_RE.fullmatch(head.stdout.strip()):
            return None
        status = subprocess.run(["git", "-C", root, "status", "--porcelain", "--untracked-files=no"],
                                capture_output=True, text=True, timeout=60)
        if status.returncode != 0:
            return None
        return head.stdout.strip(), bool(status.stdout.strip())
    except Exception:
        return None


def pipeline_commit() -> tuple[str, bool]:
    """Own checkout first (git after proof), then the build stamp; a wheel in site-packages has no own
    checkout and never reads an enclosing repository."""
    own = _own_checkout_commit()
    if own is not None:
        return own
    stamped = _stamped_commit()
    if stamped is not None:
        return stamped
    raise CertError("the pipeline commit cannot be read: this install carries no stamped build commit, and the "
                    "code is not a checkout of our repository (git is never read from an enclosing repository)")


def certify(pdf_path: str, case_id: str | None = None, engine: str = "unknown",
            truth_text: str | None = None, truth_name: str | None = None,
            furniture_text: str | None = None) -> dict:
    """Issue a certificate for a corpus case OR for a free text — one rule, one measurement path.

    The second form is the generalization the checker needs: the same certificate, with `source` naming the
    truth text instead of a corpus case. The checks that need a case (headings, tables, block order, outline,
    the case's font family) cannot run against free text and are ABSENT from `checks` there — a reader of the
    certificate sees exactly what ran, and `not_checked` says what a machine cannot claim at all.

    `furniture_text` is the reference text of the running header/footer (TXT-7). Without it the TXT-7
    furniture check is `na` — «not checked» — and never `pass` (CHK-2, AGT-6).
    """
    from . import ratchet, reference
    from .checks import structure
    from .corpus import cases as corpus_cases, manifest
    from .readers import TIER1
    from . import readers as readers_mod

    if (case_id is None) == (truth_text is None):
        raise CertError("certify takes exactly one of a corpus case and a truth text — "
                        "neither a guess nor both")

    case = None
    if case_id is not None:
        drift = manifest.problems()
        if drift:
            raise CertError("the corpus manifest is not what the cases derive — refusing to certify against an "
                            "unknown corpus: " + "; ".join(drift[:3]))
        case = corpus_cases.by_id([case_id])[0]
        truth = structure._truth_text(case)
        source = {"kind": "case", "case": case_id, "category": case["category"],
                  "manifest_sha256": _sha256(manifest.MANIFEST), "cases": manifest.derive()["total"]}
    else:
        assert truth_text is not None                     # guaranteed by the exactly-one rule above
        truth = truth_text
        # A hash of the TEXT, named as such: the caller may pass a file, a block, or a string, and a field
        # called `sha256` would be read as the file's hash while it is not (the file hash is `file.sha256`).
        source = {"kind": "truth", "text_sha256": hashlib.sha256(truth_text.encode("utf-8")).hexdigest(),
                  "chars": len(truth_text), "name": truth_name}
    # Provenance is DECLARED, never guessed: the file's own /Producer key is a claim, not a measurement, and
    # a certificate that invented an engine would be certifying its own assumption. `unknown` is a value.
    declared = {"chrome": ("conformance chrome adapter", True), "chrome-raw": ("Chrome for Testing (raw)", False)}
    engine_name, postprocessed = declared.get(engine, ("unknown", False))
    producer = {"engine": engine_name, "engine_version": version_of_engine(engine),
                "postprocess": postprocessed}
    commit, dirty = pipeline_commit()
    # One measurement path (`conformance/reference.py`): the checker measures a free text with the same
    # function, so a corpus case and a customer's file cannot be scored by two different loops.
    measured = reference.measure_text(pdf_path, truth, furniture_text=furniture_text)
    readers = measured["readers"]
    unavailable = [{"reader": name, "reason": reason}
                   for name, reason in measured["missing"].items() if name in TIER1]

    floors = ratchet.load()
    for name, block in readers.items():
        # Per-reader judgement and evidence, in the shape the assignment's output names: the metrics are the
        # judgement, the confidence grades how clear that judgement is (a clean pass or a clearly broken
        # output is high; a partial one can flip with a small change), and the examples are the lines that
        # carry a word the truth does not — none when the reader reproduced the truth exactly. The free truth
        # has no pages, so an example's page is null rather than invented.
        block["confidence"] = ("high" if block["exact"] == 1.0 or block["word_f1"] < 0.5 else "medium")
        block["examples"] = ([] if block["exact"] == 1.0 else
                             reference.mismatch_examples(truth, measured["readings"].get(name, "")))
        floor = (((floors.get(name) or {}).get("floors") or {}).get(block["version"]) or {}).get(
            "cases", {}).get(case_id)
        block["ratcheted"] = floor is not None
        block.pop("limitations_refused", None)   # a refused limit never reaches the certificate; the run prints it

    # honour_second_file=False: a certificate names ONE file and judges that file. An engine that writes a
    # separate PDF/A-3b file can be measured in a bakeoff (`a3b_path`), but never certified through it.
    if case is not None:
        checks = structure.evaluate(pdf_path, case, producer, run_verapdf=True, honour_second_file=False,
                                     scan=measured["scan"])
        claims = {"pdfua": "1", "pdfa": "3b"}
    else:
        # A free text declares no PDF/UA or PDF/A claim, so veraPDF is not run and `claims` is null: a
        # machine verdict that invented a claim would be judging a document nobody made.
        with pikepdf.open(pdf_path) as pdf:
            checks, _tree = structure.file_checks(pdf, pdf_path, measured["scan"], producer)
        claims = None
    checks = list(checks) + _pagination_checks(measured, truth, furniture_text)
    verdict, detail = decide(checks, readers, unavailable, floors, case_id)
    cert = {
        "schema_version": "certificate/2",
        "file": {"sha256": _sha256(pdf_path), "bytes": os.path.getsize(pdf_path), "pages": reference.page_count(pdf_path)},
        "producer": {"engine": producer["engine"], "engine_version": str(producer["engine_version"]),
                     "pipeline_commit": commit, "postprocess": bool(producer["postprocess"])},
        "source": source,
        # The floors in force when this certificate was issued: a later --accept makes the record visible
        # instead of silently re-judging an old certificate against new floors.
        "ratchet_sha256": _sha256(ratchet.FILE) if os.path.exists(ratchet.FILE) else None,
        "tools": {"verapdf": _verapdf_version(),
                  # certificate/2's tools object is sealed (additionalProperties false) and has no pdfjs slot;
                  # the pdf.js version is recorded under readers. Adding it would change the report shape.
                  **{n: (readers[n]["version"] if n in readers else None)
                     for n in ("pdfium", "mupdf", "poppler", "pdfminer", "pdfkit")}},
        "claims": claims,
        "checks": checks,
        "readers": readers,
        "missing_readers": {n: readers_mod.why_class(why) for n, why in measured["missing"].items()},
        # The class is the machine token; the reason is what a customer can act on («pip install ...»). The
        # certificate is the document a customer forwards, so it carries both — same two functions as the report.
        "missing_reasons": {n: readers_mod.why_reason(why) for n, why in measured["missing"].items()},
        "tier1_unavailable": unavailable,
        "not_checked": dict(MATTERHORN, **({} if case is not None else {
            "note": MATTERHORN["note"] + " · the free truth has no page structure: an example's page is null"})),
        "verdict": verdict,
        "verdict_detail": detail + (" · pipeline tree dirty" if dirty else "")
                          + ("" if case is not None else
                             " · free text: the case-only checks (headings, tables, block order, outline, "
                             "font family) did not run, and no PDF/UA or PDF/A claim is judged"),
    }
    return cert


def version_of_engine(engine: str) -> str:
    """The engine's own version when we can ask it; «unknown» otherwise (never a guess)."""
    if engine in ("chrome", "chrome-raw"):
        try:
            from .adapters import chrome
            return chrome.chrome_bin()[1]
        except Exception as exc:
            return f"unavailable ({type(exc).__name__})"
    return "unknown"


def _verapdf_version() -> str:
    from .checks import verapdf as v
    try:
        return v.version()
    except Exception as exc:
        return f"unavailable ({type(exc).__name__})"


def _pagination_checks(measured: dict, truth_text: str, furniture_text: str | None) -> list[dict]:
    """The TXT-7 checks: what was excluded (page by page, in its own text, and what appears on one page only),
    the header/footer text checked alone against the user's independent reference, reference text found only
    inside /Artifact, and marked content nested with /Artifact.

    The header/footer check is judged on the tier-1 readers (pdfium, pdfkit) — the two TXT-6 requires at
    least — because `recheck` re-reads exactly those two; a check whose status depended on a reader the
    recheck never runs could not be re-derived (and `validate --recheck` would refuse an honest
    certificate). Without a reference text the status is `na`: «not checked», never `pass` (CHK-2, AGT-6).
    """
    from .checks import pagination

    scan = measured.get("scan") or {}
    pg = measured.get("pagination") or {}
    raw_pages = pg.get("raw_pages") or {}
    out: list[dict] = []
    if raw_pages:
        out.append({"id": "pagination-excluded", "status": "pass",
                    "reason": pagination.excluded_report(scan)})
    else:
        out.append({"id": "pagination-excluded", "status": "na",
                    "reason": "no /Artifact /Pagination text in the file — nothing was excluded"})
    readers = pg.get("readers") or {}
    judged = {n: v for n, v in readers.items() if n in ("pdfium", "pdfkit")} or readers
    if furniture_text is None:
        out.append({"id": "pagination-text", "status": "na",
                    "reason": "NOT CHECKED — no reference text for the header/footer was supplied "
                              "(TXT-7 requires the header/footer text to be checked on its own; CHK-2, "
                              "AGT-6). A reader's text is not counted as exact on the exclusion alone: "
                              "no reader is exact while the header/footer text is unchecked"})
    else:
        bad = [n for n, v in judged.items() if v.get("ok") is False]
        good = [n for n, v in judged.items() if v.get("ok") is True]
        unknown = [n for n, v in judged.items() if v.get("ok") is None]
        if bad:
            out.append({"id": "pagination-text", "status": "fail",
                        "reason": "the header/footer text does not match the reference: "
                                  + "; ".join(f"{n}: {judged[n].get('detail') or 'differs'}" for n in bad)})
        elif good:
            extra = ""
            if unknown:
                extra = "; not judged: " + ", ".join(f"{n} ({judged[n].get('detail') or 'differs'})"
                                                    for n in unknown)
            out.append({"id": "pagination-text", "status": "pass",
                        "reason": f"the header/footer text matches the reference in "
                                  f"{len(good)} of {len(judged)} tier-1 reader(s){extra}"})
        else:
            # CHK-2: a check that could not isolate what it judges says NOT JUDGED — it never passes by default
            out.append({"id": "pagination-text", "status": "na",
                        "reason": "not judged — the reader's words are not an interleaving of the reference "
                                  "words and the header/footer reference words, so the header/footer cannot "
                                  "be told apart from the other differences: "
                                  + "; ".join(f"{n}: {judged[n].get('detail') or 'differs'}"
                                              for n in sorted(set(bad + unknown)))})
    suspects = pagination.content_in_artifacts(scan, truth_text)
    if suspects:
        out.append({"id": "pagination-content", "status": "fail",
                    "reason": "text of the reference exists in the file only inside /Artifact: "
                              + ", ".join(f"p{s['page']} «{s['word']}»" for s in suspects[:8])})
    else:
        out.append({"id": "pagination-content", "status": "pass",
                    "reason": "no reference word lives in the file only inside /Artifact"})
    nests = pagination.nesting(scan)
    if nests:
        named = ", ".join(f"p{n['page']} {n['kind']} «{metrics.N(n['text'])[:40]}»" for n in nests[:8])
        out.append({"id": "artifact-nesting", "status": "fail",
                    "reason": "marked content and /Artifact are nested — text cannot be both: " + named})
    else:
        out.append({"id": "artifact-nesting", "status": "pass",
                    "reason": "no text with an /MCID inside /Artifact and no /Artifact inside marked text"})
    return out


def decide(checks: list[dict], readers: dict, unavailable: list[dict], floors: dict,
           case_id: str | None) -> tuple[str, str]:
    """The one rule. Re-derived by `validate`; never taken from the file being checked."""
    failed = [c["id"] for c in checks if c["status"] == "fail"]
    if failed:
        return "FAIL", "failed checks: " + ", ".join(failed)
    if "pdfium" not in readers:
        return "FAIL", "pdfium (tier-1) is unavailable — the primary metric was not measured"
    if readers["pdfium"]["exact"] != 1:
        return "FAIL", "pdfium exact 0 (the primary metric P)"
    if "pdfkit" in readers and readers["pdfkit"]["exact"] != 1:
        return "FAIL", "pdfkit exact 0 (tier-1)"
    low = []
    for name, block in readers.items():
        # The floor of THIS reader's version: a certificate is judged against the floors its own tools imply.
        floor = ((((floors.get(name) or {}).get("floors") or {}).get(block.get("version")) or {})
                 .get("cases", {}).get(case_id))
        if floor is None:
            continue
        for metric in ("exact", "word_f1", "order", "digit_runs", "skeleton_exact"):
            if float(block[metric]) + 1e-9 < float(floor.get(metric, 0.0)):
                low.append(f"{name}.{metric} {block[metric]:.4f} < {floor.get(metric):.4f}")
    if low:
        return "FAIL", "below the recorded floor: " + "; ".join(low[:4])
    if unavailable:
        return "PASS", "PASS (tier-1 incomplete: " + ", ".join(u["reader"] for u in unavailable) + " n/a)"
    return "PASS", "PASS (both tier-1 readers exact, every check passed)"


def recheck(pdf_path: str, cert: dict, truth_text: str | None = None,
            furniture_text: str | None = None) -> list[str]:
    """Re-measure the file and compare with what the certificate claims. A forged reading has no place to hide.

    Works for both sources: a corpus case (its truth is derived here) and a free text (the caller must pass
    the same text — a certificate cannot re-measure a truth it does not carry, and inventing one would be the
    defect this function exists to catch). `furniture_text` is the same reference the certificate was issued
    with: the TXT-7 furniture check is re-run from it, so a certificate issued with `pagination-text: pass`
    and rechecked without the reference is refused by name (the same rule for both).
    """
    from . import ratchet, reference
    from .checks import metrics as metrics_mod
    from .checks import structure
    from .corpus import cases as corpus_cases
    from .readers import available

    problems = []
    source = cert.get("source") or {"kind": "case", "case": cert["corpus"]["case"]}
    case = None
    if source["kind"] == "truth":
        if truth_text is None:
            return ["this certificate judges a free text: pass the same text (--truth FILE) to re-measure it"]
        got = hashlib.sha256(truth_text.encode("utf-8")).hexdigest()
        declared_hash = source.get("text_sha256") or source.get("sha256")
        if got != declared_hash:
            return [f"the truth text hashes to {got[:12]}, the certificate names {str(declared_hash)[:12]}"]
        truth, case_id = truth_text, None
    else:
        case_id = source["case"]
        case = next((c for c in corpus_cases.load_all() if c["id"] == case_id), None)
        if case is None:
            return [f"the case {case_id!r} named in the certificate is not in this corpus"]
        truth = structure._truth_text(case)

    ok, _missing = available()
    names = [n for n in ("pdfium", "pdfkit") if n in ok]
    measured = reference.measure_text(pdf_path, truth, reader_names=names, furniture_text=furniture_text)
    for name, live in measured["readers"].items():
        stored = cert["readers"].get(name)
        if stored is None:
            problems.append(f"{name}: the file was re-read but the certificate has no block for it")
            continue
        for metric in metrics_mod.METRICS:
            if abs(float(live[metric]) - float(stored[metric])) > 1e-9:
                problems.append(f"{name}.{metric}: re-read {live[metric]:.4f} but the certificate "
                                f"says {stored[metric]:.4f}")
        for kind, n in live["defects"].items():
            if int(n) != int(stored.get("defects", {}).get(kind, 0)):
                problems.append(f"{name}.defect {kind}: re-read {n}, certificate says "
                                f"{stored.get('defects', {}).get(kind, 0)}")
        if live["version"] and stored.get("version") != live["version"]:
            problems.append(f"{name}: the installed reader is {live['version']}, the certificate names "
                            f"{stored.get('version')} — re-issue it")
    producer = {"postprocess": cert["producer"].get("postprocess")}
    if case is not None:
        live_checks = structure.evaluate(pdf_path, case, producer, run_verapdf=True, scan=measured["scan"])
    else:
        with pikepdf.open(pdf_path) as pdf:
            live_checks, _tree = structure.file_checks(pdf, pdf_path, measured["scan"], producer)
    live_checks = list(live_checks) + _pagination_checks(measured, truth, furniture_text)
    stored_checks = {c["id"]: c["status"] for c in cert["checks"]}
    live_ids = {c["id"] for c in live_checks}
    for chk in live_checks:
        if stored_checks.get(chk["id"]) != chk["status"]:
            problems.append(f"check {chk['id']}: re-ran {chk['status']}, certificate says "
                            f"{stored_checks.get(chk['id'])}")
    # Both directions: a check the certificate names but the gate no longer runs is a stale claim, not a
    # match. (A renamed/removed id would otherwise keep its stored `pass` forever.)
    for cid in sorted(set(stored_checks) - live_ids):
        problems.append(f"check {cid}: the certificate names it and the gate no longer runs it — re-issue")
    if problems:
        return problems
    verdict, detail = decide(live_checks, {k: cert["readers"][k] for k in measured["readers"]},
                             cert["tier1_unavailable"], ratchet.load(), case_id)
    if verdict != cert["verdict"]:
        problems.append(f"verdict {cert['verdict']} does not follow from the re-measured file "
                        f"(recomputed {verdict}: {detail})")
    return problems


def validate(cert_path: str, pdf_path: str, do_recheck: bool = False,
             truth_path: str | None = None, furniture_path: str | None = None) -> list[str]:
    """[] means valid. Every refusal names its reason — schema, file hash, verdict, or a limit's evidence.

    `certificate/1` (corpus only) and `certificate/2` (case or free text) are both accepted: an issued
    certificate keeps the schema it was issued with, and re-writing old files to fit a new shape would erase
    the history of what was claimed.
    """
    import jsonschema
    try:
        cert = json.load(open(cert_path, encoding="utf-8"))
    except Exception as exc:
        return [f"{os.path.basename(cert_path)} is not JSON: {exc}"]
    version = cert.get("schema_version")
    schema_path = {"certificate/1": SCHEMA, "certificate/2": SCHEMA_V2}.get(version)
    if schema_path is None:
        return [f"unknown schema_version {version!r} — a certificate names its own shape"]
    if cert.get("schema_version") == "certificate/2":
        source0 = cert.get("source")
        readers0 = cert.get("readers")
        if not isinstance(source0, dict) or not isinstance(readers0, dict):
            return ["source and readers must be JSON objects (the schema names the exact shape)"]
        if source0.get("kind") == "truth" and not (source0.get("text_sha256") or source0.get("sha256")):
            return [f"source.kind is 'truth' but the certificate names no text hash "
                    f"(text_sha256 or sha256); it cannot be re-measured"]
        # A certificate the current emitter produced carries text_sha256 or missing_readers; one that does
        # and lacks per-reader evidence is refused. A legacy/2 certificate (sha256 only, no missing_readers)
        # predates the fields and stays valid — validate says so, the schema cannot express "issued before".
        if source0.get("text_sha256") or "missing_readers" in cert:
            bare = [n for n, r in readers0.items()
                    if not isinstance(r, dict) or "confidence" not in r or "examples" not in r]
            if bare:
                return [f"certificate/2 (new shape) without per-reader confidence/examples: {bare} — "
                        f"the assignment's report requires both for every reader"]
    schema = json.load(open(schema_path, encoding="utf-8"))
    problems: list[str] = []
    try:
        jsonschema.validate(cert, schema)
    except jsonschema.ValidationError as exc:
        problems.append(f"schema: {exc.message} at {list(exc.absolute_path)}")
        return problems                                  # nothing below is meaningful without the shape
    if not os.path.exists(pdf_path):
        return [f"the file being certified is missing: {pdf_path}"]
    got = _sha256(pdf_path)
    if got != cert["file"]["sha256"]:
        problems.append(f"file sha256 {got[:12]} is not the certified {cert['file']['sha256'][:12]}")
    if os.path.getsize(pdf_path) != cert["file"]["bytes"]:
        problems.append(f"file size {os.path.getsize(pdf_path)} is not the certified {cert['file']['bytes']}")
    from . import ratchet
    floors = ratchet.load()
    source = cert.get("source") or cert.get("corpus") or {}
    case_id = source.get("case")                      # None for a free text: no floors apply
    verdict, detail = decide(cert["checks"], cert["readers"], cert["tier1_unavailable"], floors, case_id)
    if verdict != cert["verdict"]:
        problems.append(f"verdict {cert['verdict']} does not follow from the checks and readers (recomputed "
                        f"{verdict}: {detail})")
    if do_recheck:
        truth_text = None
        if truth_path:
            if not os.path.exists(truth_path):
                return problems + [f"the truth file is missing: {truth_path}"]
            truth_text = open(truth_path, encoding="utf-8-sig").read()
        furniture_text = None
        if furniture_path:
            if not os.path.exists(furniture_path):
                return problems + [f"the furniture reference file is missing: {furniture_path}"]
            furniture_text = open(furniture_path, encoding="utf-8-sig").read()
        problems.extend(recheck(pdf_path, cert, truth_text, furniture_text))
    # A limit must name an evidence-carrying entry for this reader, at the version the control was measured on.
    from .readers import limitations
    known = {lim["id"]: lim for lim in limitations.load()}
    for name, block in cert["readers"].items():
        for applied in block["limitations_applied"]:
            lim = known.get(applied["id"])
            if lim is None:
                problems.append(f"limitation {applied['id']} applied to {name} but not declared in limitations.json")
            elif lim["reader"] != name:
                problems.append(f"limitation {applied['id']} declares reader {lim['reader']}, applied to {name}")
            elif applied["reader_version_measured"] != lim.get("reader_version_measured"):
                problems.append(f"limitation {applied['id']} was measured on "
                                f"{lim.get('reader_version_measured')}, the certificate records "
                                f"{applied['reader_version_measured']}")
            elif not lim.get("control_script"):
                problems.append(f"limitation {applied['id']} has no control script — an exemption, not a limit")
    return problems


def human_summary(cert: dict) -> str:
    source = cert.get("source") or {}
    if source.get("kind") == "truth":
        src = f"truth: sha256 {str(source.get('text_sha256') or source.get('sha256'))[:12]} · {source['chars']} chars"
    else:
        src = (f"corpus: {source.get('case', (cert.get('corpus') or {}).get('case'))} "
               f"({source.get('category', (cert.get('corpus') or {}).get('category'))}) · "
               f"MANIFEST {str(source.get('manifest_sha256', ''))[:12]}")
    lines = [f"verdict: {cert['verdict']} — {cert['verdict_detail']}",
             f"file: {cert['file']['sha256'][:12]} · {cert['file']['bytes']} B · {cert['file']['pages']} page(s)",
             src,
             "checks:"]
    for c in cert["checks"]:
        lines.append(f"  [{c['status']:<4}] {c['id']}: {c['reason'][:120]}")
    lines.append("readers:")
    for name, r in cert["readers"].items():
        limits = ", ".join(f"{a['id']}({a['excused']})" for a in r["limitations_applied"]) or "none"
        lines.append(f"  {name:<8} {r['version']:<28} exact {r['exact']} · order {r['order']:.2f} · "
                     f"digit_runs {r['digit_runs']:.2f} · limits {limits}"
                     + ("" if r["ratcheted"] else " · unratcheted"))
    if cert["tier1_unavailable"]:
        lines.append("tier-1 unavailable: " + "; ".join(f"{u['reader']}: {u['reason'][:80]}"
                                                        for u in cert["tier1_unavailable"]))
    return "\n".join(lines)
