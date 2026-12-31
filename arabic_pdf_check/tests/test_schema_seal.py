#!/usr/bin/env python3
"""A RELEASED schema version may not be edited in place — the rule `report.v1.json` broke 18 times.

SemVer 2.0.0 (released versions): "Once a versioned package has been released, the contents of that version MUST
NOT be modified. Any modifications MUST be released as a new version." `/1` was edited in place 18 times, twice
changing what `line` MEANS (PR-8: a number inside the band -> `band*100+run`; PR-11: -> `band*1000+run`) while
its `const` stayed `/1` — so a consumer that pinned `/1` could not tell the shapes apart. PR-12 emits `/2`.

WHY A TAG AND NOT A HASH FILE: a hash written into the repo is updated in the SAME diff as the edit it is meant
to catch — that is exactly how `/1` drifted, and a `SEALS.json` would have passed every one of those 18 commits.
A tag is the only artefact that cannot be rewritten without moving the release itself.

HOW THE COMPARISON IS MADE — three answers, two of them wrong, each measured and replaced:

  1. `subprocess.run(text=True).stdout.strip()` vs a text read of the working file. Every schema ends with `}\\n`,
     so the shipped side lost its newline and the working side kept it: the production half would have called the
     FIRST release an in-place edit. Nothing caught it — the tamper fixture writes with `json.dump` (no trailing
     newline) and there was no clean-tag control.
  2. Raw bytes: `git show <tag>:<path>` vs `open(path,'rb').read()`. Correct until a checkout attribute applies —
     with `* text eol=crlf` the worktree is CRLF and the blob is LF, so a pristine released schema is reported as
     edited (measured on a fixture). Git already answers this question through its filters.
  3. `git diff --quiet <tag> -- <path>` — the filter-aware primitive: exit 0 = unchanged, 1 = changed, >1 = could
     not compare. This is what ships; the blob is read only to NAME the two versions in the message.

FIVE HALVES, and the last four are why this is not a dead check before the first release:
  1. PRODUCTION — for every `checker-v*` tag: every schema the tag shipped must be unchanged in the working tree;
     a schema the tag shipped and the tree no longer has is a violation (retiring a RELEASED contract is a
     version bump, not a deletion); a tag whose tree cannot be listed, and a path that cannot be compared, are
     VIOLATIONS — never skips. No tag in the clone ⇒ an explicit SKIP, not a PASS: a green line for a rule that
     read zero tags tells a CI reader nothing.
  2. CONTROL — a tagged, untouched schema must produce nothing. This is the check that fails when the two sides
     disagree about a byte git normalises (trailing newline, CRLF checkout).
  3. TAMPER — both in-place shapes must be caught: a changed field, and a `schema_version.const` bumped in the
     SAME path (not a new contract; a new contract is a new PATH, and a new path never reaches this comparison).
  4. CONTROL 2 — an untagged edit is not this rule's business (it is a version bump's job).
  5. CONTROL 3 — a tag that ships no schema is NAMED per tag and claims nothing; a tag that cannot be listed is a
     violation (the seal is not asserted), which is the distinction `_git_bytes`'s None exists to carry.

The checker now has release tags (`checker-v0.1.0` is the first); when a `checker-v*` tag is present the
production half reads every tag and prints `seal: N release tag(s) read`. A clone with no tags still prints its
named SKIP — never silence or a green pass for a rule that read zero tags.
"""
import json
import os
import subprocess
import sys
import tempfile

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
SCHEMA_DIRS = ("arabic_pdf_check/schema", "conformance/schema")
# The two folders the package ships; the controls below build a fixture in each one, so dropping a folder from
# SCHEMA_DIRS leaves its tamper control uncaught and fails that check by name.
CONTROL_SCHEMA_DIRS = ("arabic_pdf_check/schema", "conformance/schema")
failures = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + name + (f" — {detail}" if detail and not ok else ""))
    if not ok:
        failures.append(name)


def _git(repo: str, *args: str) -> str:
    """Text output for LISTING (tags, paths). Never for the comparison — see HOW THE COMPARISON IS MADE."""
    r = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, timeout=60)
    return r.stdout if r.returncode == 0 else ""


def _git_bytes(repo: str, *args: str) -> bytes | None:
    """The exact bytes of a git object, or None when git could not produce them (a failure, not an empty value)."""
    r = subprocess.run(["git", "-C", repo, *args], capture_output=True, timeout=60)
    return r.stdout if r.returncode == 0 else None


def _const(blob: bytes | None) -> str:
    """The `schema_version.const` a blob declares, or `?`. For the message only, never for the decision."""
    if blob is None:
        return "?"
    try:
        return json.loads(blob.decode("utf-8"))["properties"]["schema_version"]["const"]
    except (KeyError, ValueError, TypeError):       # ValueError covers JSONDecodeError and UnicodeDecodeError
        return "?"


def _unchanged(repo: str, tag: str, path: str) -> int:
    """`git diff --quiet <tag> -- <path>`: 0 = the working file is the released one, 1 = it is not, >1 = error."""
    return subprocess.run(["git", "-C", repo, "diff", "--quiet", tag, "--", path], timeout=120).returncode


def released_edits(repo: str, dirs: tuple[str, ...] = SCHEMA_DIRS) -> tuple[list[str], int]:
    """(violations, tags read) — every schema a `checker-v*` tag shipped in ANY sealed dir is unchanged."""
    tags = [t for t in _git(repo, "tag", "-l", "checker-v*").splitlines() if t]
    violations = []
    for tag in tags:
        shipped = []
        unlistable = False
        for schema_dir in dirs:
            try:
                listed = _git_bytes(repo, "ls-tree", "-r", "--name-only", tag, "--", schema_dir)
            except OSError as exc:
                violations.append(f"{tag}: the tag's tree under {schema_dir} could not be listed ({exc}) — "
                                  f"the seal is not asserted")
                unlistable = True
                continue
            if listed is None:
                violations.append(f"{tag}: the tag's tree under {schema_dir} could not be listed — the seal "
                                  f"is not asserted")
                unlistable = True
                continue
            shipped += [p for p in listed.decode("utf-8", "replace").splitlines() if p.endswith(".json")]
        if unlistable:
            continue
        if not shipped:
            print(f"seal: {tag} ships no schema under {' / '.join(dirs)} — nothing to seal at that tag "
                  f"(named, not a pass)")
            continue
        for path in sorted(set(shipped)):
            live = os.path.join(repo, path)
            if not os.path.exists(live):
                violations.append(f"{tag}: {path} was shipped and is gone from the tree")
                continue
            try:
                status = _unchanged(repo, tag, path)
            except OSError as exc:
                violations.append(f"{tag}: {path} could not be compared ({exc}) — the seal is not asserted")
                continue
            if status > 1:
                violations.append(f"{tag}: {path} could not be compared (git diff exit {status}) — the seal is "
                                  f"not asserted")
                continue
            if status == 1:
                released = _git_bytes(repo, "show", f"{tag}:{path}")
                try:
                    working: bytes | None = open(live, "rb").read()
                except OSError:
                    working = None
                violations.append(f"{tag}: {path} ({_const(released)} -> {_const(working)}) was edited in place "
                                  f"after release")
    return violations, len(tags)


def _write(path: str, body: dict) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(body) + "\n")          # the shape every real schema has: a trailing newline


def _commit_tag(repo: str, tag: str, message: str = "v9") -> None:
    for args in (("init", "-q"), ("add", "-A"),
                 ("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", message), ("tag", tag)):
        _git(repo, *args)


def _fixture(crlf: bool = False, schema_dir: str = SCHEMA_DIRS[0]) -> tuple[str, str, dict]:
    """A repo with a RELEASED schema, untouched: the control the first version of this test was missing."""
    repo = tempfile.mkdtemp(prefix="schema-seal-")
    os.makedirs(os.path.join(repo, schema_dir))
    if crlf:
        with open(os.path.join(repo, ".gitattributes"), "w", encoding="utf-8") as fh:
            fh.write("* text eol=crlf\n")
    path = os.path.join(repo, schema_dir, "report.v9.json")
    body = {"properties": {"schema_version": {"const": "arabic-pdf-check/9"}}, "title": "v9"}
    _write(path, body)
    _commit_tag(repo, "checker-v0.0.9")
    return repo, path, body


def main() -> int:
    violations, tags = released_edits(REPO)
    if tags:
        check("no released schema was edited in place", not violations, "; ".join(violations))
        print(f"seal: {tags} release tag(s) read")
    else:
        print("SKIP seal production half: 0 `checker-v*` tag(s) in this clone — no released schema is present "
              "to compare. The control and tamper halves below are what prove the comparison bites; a clone "
              "with a checker-v* tag runs this half.")

    # CONTROL / TAMPER per sealed folder: each shipped schema folder is sealed by the same rule. If
    # `conformance/schema` is dropped from SCHEMA_DIRS its tamper control below stops being caught and the
    # check named for that folder fails.
    check("schema dirs cover both shipped schema folders", set(SCHEMA_DIRS) == set(CONTROL_SCHEMA_DIRS),
          f"SCHEMA_DIRS={SCHEMA_DIRS!r}")
    for sealed_dir in CONTROL_SCHEMA_DIRS:
        repo, path, body = _fixture(schema_dir=sealed_dir)
        try:
            clean, fixture_tags = released_edits(repo)
            check(f"control({sealed_dir}): an untouched released schema is not a violation",
                  not clean and fixture_tags == 1, f"tags={fixture_tags} violations={clean}")

            # TAMPER 1: a field changed in place, same `const`.
            body["title"] = "v9 edited in place"
            _write(path, body)
            tampered, _ = released_edits(repo)
            check(f"tamper({sealed_dir}): a field edited in place after a tag is caught", bool(tampered),
                  str(tampered))

            # TAMPER 2: `const` bumped in the SAME path — the shape `/1` took; not a new contract, an edit.
            body["properties"]["schema_version"]["const"] = "arabic-pdf-check/10"
            _write(path, body)
            bumped, _ = released_edits(repo)
            check(f"tamper({sealed_dir}): a version bumped in the same file is caught", bool(bumped),
                  str(bumped))
        finally:
            subprocess.run(["rm", "-rf", repo], timeout=60)

    # CONTROL 2: an UNTAGGED edit is not this rule's business (it is a version bump's job).
    repo, path, body = _fixture()
    try:
        _git(repo, "tag", "-d", "checker-v0.0.9")
        body["title"] = "edited with no tag"
        _write(path, body)
        untagged, _ = released_edits(repo)
        check("control: without the tag the same file is not a seal violation", not untagged, str(untagged))
    finally:
        subprocess.run(["rm", "-rf", repo], timeout=60)

    # CONTROL 3: a checkout that normalises line endings must not read as an edit (git compares through filters).
    repo, path, body = _fixture(crlf=True)
    try:
        crlf, _ = released_edits(repo)
        check("control: a CRLF checkout of an untouched schema is not a violation", not crlf, str(crlf))
    finally:
        subprocess.run(["rm", "-rf", repo], timeout=60)

    # TAMPER 3: a tag whose tree cannot be listed is a VIOLATION, not a skip (a blob is not a tree).
    repo, path, body = _fixture()
    try:
        _git(repo, "tag", "-d", "checker-v0.0.9")
        blob = subprocess.run(["git", "-C", repo, "hash-object", "-w", path], capture_output=True,
                              text=True).stdout.strip()
        _git(repo, "tag", "checker-v0.0.2", blob)
        unlisted, listed_tags = released_edits(repo)
        check("tamper: a tag that cannot be listed is a violation, not a skip",
              bool(unlisted) and listed_tags == 1 and any("could not be listed" in v for v in unlisted),
              f"tags={listed_tags} violations={unlisted}")
    finally:
        subprocess.run(["rm", "-rf", repo], timeout=60)

    # CONTROL 4: a release tag that ships no schema is NAMED per tag, and nothing is claimed about it.
    repo, path, body = _fixture()
    try:
        _git(repo, "tag", "-d", "checker-v0.0.9")
        _git(repo, "rm", "-q", path)
        _git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "no schema")
        _git(repo, "tag", "checker-v0.0.3")
        empty, _ = released_edits(repo)
        check("control: a tag with no schema is not a violation", not empty, str(empty))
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
