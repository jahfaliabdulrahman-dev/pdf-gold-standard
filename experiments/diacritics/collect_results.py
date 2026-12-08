#!/usr/bin/env python3
"""Assemble experiments/diacritics/results.json from the built variants and the PDFKit probe.

Refuses to write if a PDF's hash no longer matches the hash its build recorded: a number quoted from a
rebuilt directory would otherwise describe a file that is no longer there.

Usage: python3 experiments/diacritics/collect_results.py
"""
import pymupdf
import pypdfium2

import hashlib
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
OUT = os.path.join(HERE, "results.json")
sys.path.insert(0, HERE)
from copy_score import score  # noqa: E402  (one definition of the word-sequence metric)

AYAT_SOURCE = {"body-geezapro", "body-plex"}

FIXTURES = {
    "body-geezapro": ("run", "source.html"),
    "body-plex": ("run-plex", "source-plex.html"),
    "guide-slice": ("run-guide", "source-guide.html"),
    "guide-ac46134": ("run-guide-real", None),          # Chrome raw from the real v3 guide (commit ac46134)
}
CONTROL = {
    "pdf": os.environ.get("CONTROL_PDF", os.path.join(HERE, "control", "guide-v2-ar.pdf")),
    # The PUBLISHED v3.0.0 asset, not a local rebuild: fetched with
    #   gh release download v3.0.0 -p guide-v2-ar.pdf -R jahfaliabdulrahman-dev/pdf-gold-standard \
    #      -D experiments/diacritics/control --clobber
    "github_sha256": "6d61ae62491047510f220e1a5a2e351e5fd9f4e3ac8e5f874d8e1015bbcf3907",
    "url": "https://github.com/jahfaliabdulrahman-dev/pdf-gold-standard/releases/download/v3.0.0/guide-v2-ar.pdf",
}


BASE_PIN = "87d46bbb7554c17633a56a8ffc80a6d244082638"   # the merge point this round is measured against


def sha(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def probe(paths: list[str]) -> dict:
    exe = os.path.join(HERE, "run", "probe_selection")
    r = subprocess.run([exe, *paths], capture_output=True, text=True, timeout=600)
    if r.returncode != 0:
        raise SystemExit(f"probe failed: {r.stderr[:300]}")
    return json.loads(r.stdout)


def main() -> int:
    want = []
    for s in json.load(open(os.path.join(HERE, "ayat.json"), encoding="utf-8"))["surahs"]:
        want += [w for a in s["ayahs"] for w in a["text"].split()]
    base = subprocess.run(["git", "-C", ROOT, "merge-base", "origin/main", "HEAD"],
                          capture_output=True, text=True).stdout.strip()
    if base != BASE_PIN:
        raise SystemExit(f"merge-base origin/main HEAD is {base}, not the pinned {BASE_PIN} — "
                         "the branch has moved; re-pin deliberately, do not measure against a moving base")
    result = {
        "base": base,
        "probe_sha256": sha(os.path.join(HERE, "run", "probe_selection")),
        "branch": subprocess.run(["git", "-C", ROOT, "rev-parse", "--abbrev-ref", "HEAD"], capture_output=True, text=True).stdout.strip(),
        "fixtures": {},
    }
    env_seen = {}
    for name, (run, source) in FIXTURES.items():
        d = os.path.join(HERE, run)
        build = json.load(open(os.path.join(d, "build.json"), encoding="utf-8"))
        paths = []
        variants = {}
        for vid, rec in build["variants"].items():
            p = os.path.join(HERE, rec["pdf"])
            if not os.path.exists(p):
                raise SystemExit(f"{run}/{vid}: build.json lists a PDF that is missing — rebuild or remove it "
                                 "from build.json deliberately; a silent skip loses evidence")
            if sha(p) != rec["sha256"]:
                raise SystemExit(f"{run}/{vid}: hash drift — the recorded number describes another file")
            paths.append(p)
            variants[vid] = {k: rec[k] for k in ("pdf", "sha256", "pages", "pixels", "stats") if k in rec}
            if vid == "no-sep" and (rec.get("stats") or {}).get("sep_removed", 0) == 0:
                variants[vid].setdefault("stats", {})["void"] = "sep_removed=0 — the separator was not exercised"
            for extra in ("rlm_start_removed", "disabled", "no_rlm"):
                if extra in rec:
                    variants[vid][extra] = rec[extra]
        pr = probe(paths)
        env_seen.setdefault("pdfkit", pr.get("version", "unknown"))
        env_seen.setdefault("chrome", (build.get("chrome") or {}).get("version", "unknown"))
        for vid, path in zip(variants, paths):
            doc = pr["documents"][path]
            pages = doc["pages"]
            variants[vid].update({
                "chars": doc["totals"]["chars"],
                "badX": doc["totals"]["badX"],
                "badRight": doc["totals"]["badRight"],
                "emptyBounds": doc["totals"]["emptyBounds"],
                "negWidth": doc["totals"].get("negWidth", 0),
                "worstWidth": min(p.get("worstWidth", 0.0) for p in pages),
                "badLineBoxes": sum(p["badLineBoxes"] for p in pages),
                "lines": sum(p["lineBoxes"] for p in pages),
                "droppedLines": sum(p["droppedLines"] for p in pages),
                "copyShortLines": sum(p.get("copyShortLines", 0) for p in pages),
                "copyTested": sum(p.get("copyTested", 0) for p in pages),
                "copyExempt": sum(p.get("copyExempt", 0) for p in pages),
                "copyNil": sum(p.get("copyNil", 0) for p in pages),
                "worstMinX": min(p["worstMinX"] for p in pages),
                "bad_pages": [{"page": p["page"], "badX": p["badX"], "badLineBoxes": p["badLineBoxes"],
                               "droppedLines": p["droppedLines"], "worstMinX": p["worstMinX"]}
                              for p in pages if p["badX"] or p["badLineBoxes"] or p["droppedLines"]],
                "bad_chars": [{"page": p["page"], **bc} for p in pages for bc in p["badChars"]],
                "dropped": [{"page": p["page"], "index": ln["index"], "text": ln["text"],
                             "bounds": ln["bounds"], "dragLetters": ln.get("dragLetters"),
                             "letters": ln["letters"]}
                            for p in pages for ln in p["lines"] if ln.get("dropped")],
                "copy_short": [{"page": p["page"], "index": ln["index"], "text": ln["text"],
                                "copyLetters": ln.get("copyLetters"), "letters": ln["letters"]}
                               for p in pages for ln in p["lines"] if ln.get("copyShort")],
            })
        entry = {"run": run, "source": source, "fixture": build.get("fixture"),
                 "chrome": build.get("chrome"), "variants": variants}
        if source:
            src_sha = sha(os.path.join(HERE, source))
            recorded = (build.get("fixture") or {}).get("sha256")
            if recorded and src_sha != recorded:
                raise SystemExit(f"{run}: {source} changed since the PDFs were built — the fixture on disk is "
                                 "not the one measured")
            entry["source_sha256"] = src_sha
        if name in AYAT_SOURCE:
            for vid, rec in variants.items():
                p = os.path.join(HERE, rec["pdf"])
                doc = pypdfium2.PdfDocument(p)
                pdfium = "\n".join(doc[i].get_textpage().get_text_range() for i in range(len(doc)))
                mu = "\n".join(pg.get_text() for pg in pymupdf.open(p))
                rec["copy"] = {"PDFium": round(score(pdfium, want), 3),
                               "MuPDF": round(score(mu, want), 3),
                               "metric": "words-in-order vs ayat.json (experiment metric, NOT the project gate)"}
        built = os.path.join(d, "artifact-built.pdf")
        if name == "guide-ac46134":
            if not os.path.exists(built):
                raise SystemExit("run-guide-real/artifact-built.pdf is missing — the built-artifact "
                                 "cross-check cannot be skipped")
            bp = probe([built])["documents"][built]
            entry["artifact_built"] = {
                "pdf": os.path.relpath(built, HERE), "sha256": sha(built),
                "chars": bp["totals"]["chars"], "badX": bp["totals"]["badX"],
                "badLineBoxes": sum(p["badLineBoxes"] for p in bp["pages"]),
                "droppedLines": sum(p["droppedLines"] for p in bp["pages"]),
                "copyShortLines": sum(p.get("copyShortLines", 0) for p in bp["pages"]),
                "copyTested": sum(p.get("copyTested", 0) for p in bp["pages"]),
                "copyExempt": sum(p.get("copyExempt", 0) for p in bp["pages"]),
                "copyNil": sum(p.get("copyNil", 0) for p in bp["pages"]),
                "negWidth": bp["totals"].get("negWidth", 0),
                "worstMinX": min(p["worstMinX"] for p in bp["pages"]),
            }
        result["fixtures"][name] = entry
        print(f"{name}: {len(variants)} variants")

    if not os.path.exists(CONTROL["pdf"]):
        raise SystemExit(
            f"control PDF missing: {CONTROL['pdf']} — fetch the published asset with\n"
            f"  gh release download v3.0.0 -p guide-v2-ar.pdf -R jahfaliabdulrahman-dev/pdf-gold-standard "
            f"-D {os.path.dirname(CONTROL['pdf'])} --clobber")
    if sha(CONTROL["pdf"]) != CONTROL["github_sha256"]:
        raise SystemExit(f"control hash {sha(CONTROL['pdf'])} is not the published v3.0.0 asset "
                         f"{CONTROL['github_sha256']}")
    pr = probe([CONTROL["pdf"]])["documents"]
    fixed = next(v for k, v in pr.items() if k.endswith("guide-v2-ar.pdf"))

    def control_record(doc):
        return {"pages": doc["totals"]["pages"], "chars": doc["totals"]["chars"],
                "lines": sum(p["lineBoxes"] for p in doc["pages"]),
                "badX": doc["totals"]["badX"], "negWidth": doc["totals"].get("negWidth", 0),
                "badLineBoxes": doc["totals"]["badLineBoxes"], "droppedLines": doc["totals"]["droppedLines"],
                "copyShortLines": doc["totals"].get("copyShortLines", 0),
                "copyTested": doc["totals"].get("copyTested", 0),
                "copyExempt": doc["totals"].get("copyExempt", 0),
                "copyNil": doc["totals"].get("copyNil", 0),
                "emptyBounds": doc["totals"].get("emptyBounds", 0),
                "worstMinX": min(p["worstMinX"] for p in doc["pages"])}
    result["control_v3_guide"] = {"pdf": os.path.relpath(CONTROL["pdf"], HERE),
                                  "source": "published v3.0.0 release asset", "url": CONTROL["url"],
                                  "sha256": sha(CONTROL["pdf"]), "fixed": control_record(fixed)}
    result["control_v3_guide"].update(control_record(fixed))
    result["environment"] = env_seen

    tmp = OUT + ".tmp"
    json.dump(result, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, OUT)
    print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
