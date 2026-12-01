#!/usr/bin/env python3
"""A RELEASED schema version may not be edited in place — the rule `report.v1.json` broke 18 times.

SemVer 2.0.0 (released versions): "Once a versioned package has been released, the contents of that version MUST
NOT be modified. Any modifications MUST be released as a new version." `/1` was edited in place 18 times, twice
changing what `line` MEANS (PR-8: a number inside the band -> `band*100+run`; PR-11: -> `band*1000+run`) while
its `const` stayed `/1` — so a consumer that pinned `/1` could not tell the shapes apart. PR-12 emits `/2`.

WHY A TAG AND NOT A HASH FILE: a hash written into the repo is updated in the SAME diff as the edit it is meant
to catch — that is exactly how `/1` drifted, and a `SEALS.json` would have passed every one of those 18 commits.
A tag is the only artefact that cannot be rewritten without moving the release itself.

TWO HALVES, and the second is why this is not a dead check before the first release:
  1. PRODUCTION — for every `checker-v*` tag, every schema the tag shipped must still be that same BYTES in the
     working tree; a schema that the tag shipped and the tree no longer has is a violation too (retiring a
     RELEASED contract is a version bump, not a deletion); a blob that cannot be read is a violation, never a
     skip. No tag in the clone ⇒ a NAMED skip.
  2. TAMPER — a throwaway repository with a tag; the same function must report BOTH in-place shapes (a changed
     field, and a bumped `schema_version` const), and must report NOTHING on the untouched tagged file. The
     untouched control is what catches a comparison that fails on formatting alone (git strips nothing, so a
     `text=True` read that trims the trailing newline reported a clean schema as edited).

WHY BYTES: the first version of this test compared `subprocess.run(text=True).stdout.strip()` to a text read of
the working file. Every schema in this repo ends with `}\\n`, so the shipped blob lost its newline and the
working file kept it: the production half would have called the FIRST release an in-place edit. A control on an
untagged-clean fixture did not exist, and the tamper fixture passed anyway because `json.dump` writes no
trailing newline. Measured, then fixed here (PR-12 review round).

The checker has no release tag today, so the production half is expected to skip until the owner cuts one; the
skip names itself and its count, never silence.
"""
import json
import os
import subprocess
import sys
import tempfile

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
SCHEMA_DIR = "arabic_pdf_check/schema"
failures = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + name + (f" — {detail}" if detail and not ok else ""))
    if not ok:
        failures.append(name)


def _git(repo: str, *args: str) -> str:
    """Text output for inspection; NEVER for byte comparison (see WHY BYTES)."""
    r = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, timeout=60)
    return r.stdout if r.returncode == 0 else ""


def _git_bytes(repo: str, *args: str) -> bytes | None:
    """The exact bytes of a git object, or None when git could not produce them."""
    r = subprocess.run(["git", "-C", repo, *args], capture_output=True, timeout=60)
    return r.stdout if r.returncode == 0 else None


def _const(blob: bytes) -> str:
    """The `schema_version.const` a blob declares, or `?` — for the message only, never for the decision."""
    try:
        return json.loads(blob)["properties"]["schema_version"]["const"]
    except (KeyError, json.JSONDecodeError, TypeError):
        return "?"


def released_edits(repo: str) -> tuple[list[str], int]:
    """(violations, tags read) — every schema a `checker-v*` tag shipped must still be that version's bytes."""
    tags = [t for t in _git(repo, "tag", "-l", "checker-v*").splitlines() if t]
    violations = []
    for tag in tags:
        shipped = [p for p in _git(repo, "ls-tree", "-r", "--name-only", tag, "--", SCHEMA_DIR).splitlines()
                   if p.endswith(".json")]
        for path in shipped:
            blob = _git_bytes(repo, "show", f"{tag}:{path}")
            live = os.path.join(repo, path)
            if blob is None:
                violations.append(f"{tag}: {path} could not be read from the tag — the seal is not asserted")
                continue
            if not os.path.exists(live):
                violations.append(f"{tag}: {path} was shipped and is gone from the tree")
                continue
            with open(live, "rb") as fh:
                working = fh.read()
            if working != blob:
                # A bumped `const` in the SAME path is not a new contract, it is an in-place edit of a released
                # file — the exact shape `/1` took when PR-11 changed `line` and left `const` alone. There is no
                # skip here: a new contract is a new PATH, and a new path never reaches this comparison.
                violations.append(f"{tag}: {path} ({_const(blob)} -> {_const(working)}) was edited in place "
                                  f"after release")
    return violations, len(tags)


def _fixture() -> tuple[str, str, dict]:
    """A repo with a RELEASED schema, untouched: the control the first version of this test was missing."""
    repo = tempfile.mkdtemp(prefix="schema-seal-")
    os.makedirs(os.path.join(repo, SCHEMA_DIR))
    path = os.path.join(repo, SCHEMA_DIR, "report.v9.json")
    body = {"properties": {"schema_version": {"const": "arabic-pdf-check/9"}}, "title": "v9"}
    _write(path, body)
    for args in (("init", "-q"), ("add", "-A"), ("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "v9"),
                 ("tag", "checker-v0.0.9")):
        _git(repo, *args)
    return repo, path, body


def _write(path: str, body: dict) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(body) + "\n")          # the shape every real schema has: a trailing newline


def main() -> int:
    violations, tags = released_edits(REPO)
    check("no released schema was edited in place", not violations, "; ".join(violations))
    if tags:
        print(f"seal: {tags} release tag(s) read")
    else:
        print("seal: 0 release tag(s) in this clone — nothing is sealed yet (the rule arms at the first "
              "`checker-v*` tag); the tamper and control halves below are what prove the comparison bites")

    repo, path, body = _fixture()
    try:
        # CONTROL: the tagged file was not edited, so nothing may be reported. This is the check that fails on
        # a comparison whose two sides disagree about a byte git does not strip (the trailing newline).
        clean, fixture_tags = released_edits(repo)
        check("control: an untouched released schema is not a violation", not clean and fixture_tags == 1,
              f"tags={fixture_tags} violations={clean}")

        # TAMPER 1: a field changed in place, same `const`.
        body["title"] = "v9 edited in place"
        _write(path, body)
        tampered, _ = released_edits(repo)
        check("tamper: a field edited in place after a tag is caught", bool(tampered), str(tampered))

        # TAMPER 2: `const` bumped in the SAME path — the shape `/1` took; not a new contract, an edit.
        body["properties"]["schema_version"]["const"] = "arabic-pdf-check/10"
        _write(path, body)
        bumped, _ = released_edits(repo)
        check("tamper: a version bumped in the same file is caught", bool(bumped), str(bumped))

        # CONTROL 2: an UNTAGGED edit is not this rule's business (it is a version bump's job).
        _git(repo, "tag", "-d", "checker-v0.0.9")
        untagged, _ = released_edits(repo)
        check("control: without the tag the same file is not a seal violation", not untagged, str(untagged))
    finally:
        subprocess.run(["rm", "-rf", repo], timeout=60)

    print()
    if failures:
        print(f"SCHEMA SEAL FAILED — {failures}")
        return 1
    print("SCHEMA SEAL PASSED — a released version is immutable; a new shape is a new file")
    return 0


if __name__ == "__main__":
    sys.exit(main())
