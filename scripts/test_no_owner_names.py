#!/usr/bin/env python3
"""No owner filename may enter this PUBLIC repository — the guard, not the intention.

The owner decided on 2026-11-25: the repository is public, the only filenames it may carry are the three
calibration files (an explicit exemption, already published in `measurements/calibration.json`) and the names
this project builds itself.

What is scanned, and how a name is read:

  · TRACKED PATHS as well as their contents (`git ls-files -z`, so a non-ASCII path is not mangled by quoting
    and a path with spaces is one entry). A tracked `.pdf` is binary, so its NAME is the only thing there is to
    check — and a name is exactly what this guard is about.
  · a candidate name is taken from the last delimiter on the line to `.pdf`, so a name with SPACES is seen
    whole (a spaced name is not reduced to its last word). A candidate is allowed only when it IS an
    exempt name, or ENDS WITH one (a prose sentence that mentions the exempt file), or is pure ASCII (the
    corpus cases, builds and fixtures are ASCII by convention).
  · a name that is on the FORBIDDEN list is found by HASH, as a run of 1-5 adjacent words, with or without a
    `.pdf` extension — the extension-keyed rule alone missed a bare name that was already in the tree.
  · **Declared limit:** an owner file whose name is plain ASCII and shaped like a fixture (`scan1.pdf`) would
    pass; the population this guard was written for is Arabic or space-bearing. The three calibration names
    themselves are public by the owner's exemption.

A guard that cannot fail is theatre, so `--self-test` plants controls in both directions: an unlisted Arabic
name must bite, a spaced name with an ASCII tail must bite, a spaced name sharing an exempt surname must bite,
an exempt name and a prose mention of it must be spared.
"""
import hashlib
import os
import re
import subprocess
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

# The three calibration files are the owner's exemption; the two guides are this project's own deliverables.
EXEMPT_NAMES = (
    "نظام الشركات 1439 سعد الخنفري.pdf",
    "٣ - درس - البايثون.pdf",
    "7  - درس - مهارات التواصل.pdf",
    "دليل-معيار-إنتاج-PDF.pdf",
    "دليل-معيار-إنتاج-PDF-v2.pdf",
)

# Names the tree has carried and must never carry again. Stored as sha256 of the whitespace-normalised term, so
# the guard can find them without republishing them; each entry is (hash, what it was). They are found in the
# text as a run of 1-5 adjacent words — the owner's names appear with AND without a .pdf extension, so a rule
# keyed on the extension alone missed one of them.
FORBIDDEN_SHA256 = {
    "5f14be50f5328954": "a case file the review quoted as a bare name (no extension)",
    "4b9756a6e9b2853b": "the statute name the lexicon probe used to hide behind an env var",
}

BINARY = (".pdf", ".png", ".jpg", ".jpeg", ".gz", ".zip", ".woff", ".woff2", ".ttf", ".otf", ".xcassets")
# A candidate may contain spaces; it stops at the delimiters this repository's prose and tables use.
# `—`, `–` and `→` are prose glue, not part of a name: without them a sentence like «the fixture — x.pdf» made
# the ASCII filename look like a non-ASCII candidate and the guard failed on its own evidence line.
CANDIDATE = re.compile(r"[^\n\"'`«»،:|()\[\]<>*—–→]+\.pdf")


def allowed(candidate: str) -> bool:
    """Is this candidate a name the repository may carry? Exact exemption, a prose mention of one, or ASCII."""
    candidate = candidate.strip().rstrip(".,;")
    if candidate.isascii():
        return True
    if candidate in EXEMPT_NAMES:
        return True
    return any(candidate.endswith(" " + name) or candidate.endswith("`" + name) for name in EXEMPT_NAMES)


def forbidden_terms(line: str) -> list[str]:
    """The hashed terms found in this line as 1-5 adjacent words (extension or not)."""
    words = line.split()
    hits = []
    for n in range(1, 6):
        for i in range(len(words) - n + 1):
            term = " ".join(words[i:i + n]).strip("`«»،.:;()[]|\"'")
            if len(term) < 5:
                continue
            if hashlib.sha256(term.encode()).hexdigest()[:16] in FORBIDDEN_SHA256:
                hits.append(term)
    return hits


def scan_text(rel: str, text: str) -> list[tuple[str, int, str]]:
    bad = []
    for lineno, line in enumerate(text.splitlines(), 1):
        for candidate in CANDIDATE.findall(line):
            if not allowed(candidate):
                bad.append((rel, lineno, candidate.strip()))
        for term in forbidden_terms(line):
            bad.append((rel, lineno, f"<forbidden term {len(term)} chars>"))
    return bad


def path_hit(rel: str) -> bool:
    """Is this PATH a name the tree may not carry? A path is a claim about a name even when its bytes are binary."""
    name = os.path.basename(rel)
    if forbidden_terms(name):
        return True
    return name.lower().endswith(BINARY) and not name.isascii() and not allowed(name)


def tracked(root: str) -> list[str]:
    """`git ls-files -z`: one entry per path, unquoted, spaces intact."""
    out = subprocess.run(["git", "-C", root, "ls-files", "-z"], capture_output=True, check=True).stdout
    return [p for p in out.decode("utf-8").split("\0") if p]


MEASUREMENTS = "docs/checker-v0/measurements/"
# The shipped thresholds file is evidence too: its `command` names the run that produced it, and its digest is
# written into every report (`thresholds_sha256`). It carried the owner's device path until 2026-12-03.
DEVICE_PATH_SCOPE = (MEASUREMENTS, "arabic_pdf_check/thresholds.json", "reports/")
# ONE declared exception: the PR-11 archived input is pinned BY DIGEST (`test_evidence_provenance`: «the file
# that was hashed»), so editing its `command` would break the evidence chain it exists for. Its device path stays,
# named here rather than hidden; the git history carries the old paths of every other artifact anyway.
DEVICE_PATH_PINNED = {"docs/checker-v0/measurements/pr11/inputs/main-161dcb7.json"}
DEVICE_PATH = re.compile(r"/(?:Users|home)/[A-Za-z0-9_][A-Za-z0-9_.-]*")


def device_path_leaks(root: str, prefix: str | tuple[str, ...]) -> list[tuple[str, int, str]]:
    """`/Users/...` or `/home/...` in a MEASUREMENT artifact — a device path is a device spoke, not a number.

    The measurement directories are the ones that get pasted into PR bodies, so the rule is scanned there
    rather than trusted to review. `/tmp/...` is not a device path: a scratch directory says nothing about who
    ran it.

    THE SCOPE IS EVERY MEASUREMENT ARTIFACT (`docs/checker-v0/measurements/` and `reports/`): PR-14 scoped it to
    its own directory while `pr7/thresholds.json`, `pr7/lexical-before-after.json`, `segment-order.json` and
    `pr11/inputs/main-161dcb7.json` still carried device paths. The first three `command` fields now name
    `$OWNER_DIR` and `$ZATCA_SDK`, so the scope is widened as that docstring promised; the fourth is
    pinned by digest and is the one declared exception (`DEVICE_PATH_PINNED`). `reports/` entered the scope
    with its first timing artifact, which had recorded an absolute interpreter path.

    A device path is the token FOLLOWED BY A NAME (`/Users/<name>`), so a prose mention of the rule itself
    (pr13's «`grep /Users/` … = 0») is not a leak, and the guard does not have to be argued with.
    """
    out = []
    for rel in tracked(root):
        if not rel.startswith(prefix):
            continue
        if rel.lower().endswith(BINARY) or rel in DEVICE_PATH_PINNED:
            continue
        path = os.path.join(root, rel)
        try:
            with open(path, encoding="utf-8") as fh:
                for lineno, line in enumerate(fh, 1):
                    for match in DEVICE_PATH.finditer(line):
                        out.append((rel, lineno, match.group(0)))
        except (UnicodeDecodeError, FileNotFoundError):
            continue
    return out


def violations(root: str) -> tuple[list[tuple[str, int, str]], list[str]]:
    """(leaks in text, leaks in path names) — a path is a claim about a name even when its bytes are binary."""
    leaks, paths = [], []
    for rel in tracked(root):
        if path_hit(rel):
            paths.append(rel)          # a tracked PATH that is a removed name, extension or not
            continue
        if rel.lower().endswith(BINARY):
            continue
        path = os.path.join(root, rel)
        try:
            with open(path, encoding="utf-8") as fh:
                leaks.extend(scan_text(rel, fh.read()))
        except UnicodeDecodeError:
            continue
        except FileNotFoundError:
            # A tracked file that cannot be opened means the scan is incomplete — that is a failure, not a skip.
            leaks.append((rel, 0, "<tracked file is missing on disk>"))
    return leaks, paths


def main() -> int:
    if "--self-test" in sys.argv:
        # Built at run time: a literal control name would be a violation of this very guard (the file is
        # scanned like every other tracked file).
        control = "ملف-المالك-الخاص" + ".pdf"
        spaced = "كشف حساب " + "2025" + ".pdf"
        surname = "عقد " + "الخنفري" + ".pdf"
        cases = {
            "unlisted Arabic name": (control, True),
            "spaced name with an ASCII tail": (spaced, True),
            "spaced name sharing an exempt surname": (surname, True),
            "exempt name": ("٣ - درس - البايثون.pdf", False),
            "prose mention of an exempt name": ("see `٣ - درس - البايثون.pdf` for the case", False),
            "ASCII fixture": ("planted-lam-alef.pdf", False),
        }
        # the two REAL entries are the mechanism's actual job: a synthetic probe alone would stay green after
        # someone deleted them from the dict, so the list itself is asserted before the probe is added.
        if len(FORBIDDEN_SHA256) != 2 or not all(re.fullmatch(r"[0-9a-f]{16}", k) for k in FORBIDDEN_SHA256):
            print(f"GUARD FAILED — the forbidden-term list holds {len(FORBIDDEN_SHA256)} entr(ies): "
                  f"{sorted(FORBIDDEN_SHA256)}")
            return 1

        # the hash path is a mechanism of its own, so it gets its own control (a synthetic entry, not a real name)
        probe = "hash path control term"
        FORBIDDEN_SHA256[hashlib.sha256(probe.encode()).hexdigest()[:16]] = "self-test"
        try:
            caught = scan_text("fabricated.md", "prefix " + probe + " suffix")
            path_ok = path_hit("docs/" + probe) and not path_hit("docs/planted-lam-alef.pdf")
        finally:
            FORBIDDEN_SHA256.pop(hashlib.sha256(probe.encode()).hexdigest()[:16], None)
        if len(caught) != 1:
            print(f"GUARD FAILED — a hashed term must be found as a word run, got {caught}")
            return 1
        if not path_ok:
            print("GUARD FAILED — the PATH arm does not separate a removed name from an ASCII fixture")
            return 1

        for label, (text, must_bite) in cases.items():
            caught = scan_text("fabricated.md", text)
            if bool(caught) != must_bite:
                print(f"GUARD FAILED — {label}: expected {'a violation' if must_bite else 'a pass'}, got {caught}")
                return 1
        # the device-path arm: a home directory followed by a name bites; the rule quoted in prose does not.
        device = {
            "macOS home dir": ('"command": "x --owner-dir ' + "/Us" + 'ers/someone/corpus"', True),
            "Linux home dir": ("out " + "/ho" + "me/someone/scratch", True),
            "prose mention of the rule": ("`grep " + "/Us" + "ers/` in the artifact = 0", False),
            "placeholder": ('"command": "x --owner-dir $OWNER_DIR --out /tmp/x.json"', False),
        }
        for label, (text, must_bite) in device.items():
            if bool(DEVICE_PATH.search(text)) != must_bite:
                print(f"GUARD FAILED — device path, {label}: expected {'a hit' if must_bite else 'a pass'}")
                return 1
        print(f"PASS self-test — {len(cases)} controls and 1 hash-run probe: three unlisted names bite "
              f"(including a spaced name and one sharing an exempt surname), three exempt/ASCII forms are "
              f"spared, a hashed term is found without a `.pdf` extension, and {len(device)} device-path "
              f"controls (two home directories bite, a prose mention and a placeholder are spared)")
    leaks, paths = violations(REPO)
    for rel, lineno, token in leaks[:40]:
        print(f"  owner-name leak: {rel}:{lineno}: {token}")
    for rel in paths[:40]:
        print(f"  owner-name path: {rel}")
    n_paths = len(tracked(REPO))
    print(f"  {n_paths} tracked path(s) and their text scanned · {len(leaks)} leak(s) · {len(paths)} named path(s)")
    if leaks or paths:
        print("OWNER-NAME GUARD FAILED — a filename outside the exemption list is in the tree")
        return 1
    # A device path in a measurement artifact names the machine that measured, and these artifacts are pasted
    # into PR bodies. The scan is over tracked files under docs/checker-v0/measurements/, not the whole tree:
    # the rule is about what ships as evidence.
    dev = device_path_leaks(REPO, DEVICE_PATH_SCOPE)
    for rel, lineno, token in dev[:20]:
        print(f"  device-path leak: {rel}:{lineno}: {token}")
    if dev:
        print("OWNER-NAME GUARD FAILED — a measurement artifact carries a device path")
        return 1
    print(f"DEVICE-PATH GUARD PASSED — 0 device path(s) in the measurement artifacts and thresholds.json "
          f"({len(DEVICE_PATH_PINNED)} digest-pinned input declared and skipped)")
    print("OWNER-NAME GUARD PASSED — every non-ASCII PDF name in the tree is a declared exemption")
    return 0


if __name__ == "__main__":
    sys.exit(main())
