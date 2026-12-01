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
  1. PRODUCTION — for every `checker-v*` tag, the schema shipped at that tag must equal the working file of the
     same version, byte for byte; a schema that the tag shipped and the tree no longer has is a violation too
     (retiring a RELEASED contract is a version bump, not a deletion). No tag in the clone ⇒ a NAMED skip.
  2. TAMPER — a throwaway repository with a tag and a modified schema; the same function must report it. This
     half runs everywhere, so an empty production set cannot hide a broken comparison.

The checker has no release tag today (`git tag --contains` on the first checker commit returns nothing), so the
production half is expected to skip until the owner cuts one; the skip names itself and its count, never silence.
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
    r = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, timeout=60)
    return r.stdout.strip() if r.returncode == 0 else ""


def released_edits(repo: str) -> tuple[list[str], int]:
    """(violations, tags read) — every schema a `checker-v*` tag shipped must still be that version's file."""
    tags = [t for t in _git(repo, "tag", "-l", "checker-v*").splitlines() if t]
    violations = []
    for tag in tags:
        shipped = [p for p in _git(repo, "ls-tree", "-r", "--name-only", tag, "--", SCHEMA_DIR).splitlines()
                   if p.endswith(".json")]
        for path in shipped:
            blob = _git(repo, "show", f"{tag}:{path}")
            if not blob:
                continue
            live = os.path.join(repo, path)
            if not os.path.exists(live):
                violations.append(f"{tag}: {path} was shipped and is gone from the tree")
                continue
            try:
                released_version = json.loads(blob)["properties"]["schema_version"]["const"]
                working_version = json.load(open(live, encoding="utf-8"))["properties"]["schema_version"]["const"]
            except (KeyError, json.JSONDecodeError):
                violations.append(f"{tag}: {path} does not declare a schema_version const")
                continue
            if released_version != working_version:
                continue          # a NEW version in a NEW file: that is how a contract changes
            if open(live, encoding="utf-8").read() != blob:
                violations.append(f"{tag}: {path} ({released_version}) was edited in place after release")
    return violations, len(tags)


def _fixture() -> tuple[str, str]:
    """A repo with a released schema that is then edited — the case the production half must catch."""
    repo = tempfile.mkdtemp(prefix="schema-seal-")
    os.makedirs(os.path.join(repo, SCHEMA_DIR))
    path = os.path.join(repo, SCHEMA_DIR, "report.v9.json")
    body = {"properties": {"schema_version": {"const": "arabic-pdf-check/9"}}, "title": "v9"}
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(body, fh)
    for args in (("init", "-q"), ("add", "-A"), ("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "v9"),
                 ("tag", "checker-v0.0.9")):
        _git(repo, *args)
    body["title"] = "v9 edited in place"
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(body, fh)
    return repo, path


def main() -> int:
    violations, tags = released_edits(REPO)
    check("no released schema was edited in place", not violations, "; ".join(violations))
    if tags:
        print(f"seal: {tags} release tag(s) read")
    else:
        print("seal: 0 release tag(s) in this clone — nothing is sealed yet (the rule arms at the first "
              "`checker-v*` tag); the tamper half below is what proves the comparison bites")

    # The tamper half: the same function, on a repo where the edit DID happen after the tag.
    repo, path = _fixture()
    try:
        tampered, fixture_tags = released_edits(repo)
        check("tamper: an in-place edit after a tag is caught", bool(tampered) and fixture_tags == 1,
              f"tags={fixture_tags} violations={tampered}")
        # And the control: an UNTAGGED edit is not this rule's business (it is a version bump's job).
        _git(repo, "tag", "-d", "checker-v0.0.9")
        clean, _ = released_edits(repo)
        check("control: without the tag the same file is not a seal violation", not clean, str(clean))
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
