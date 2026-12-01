#!/usr/bin/env python3
"""An evidence artifact is bound to the content that produced it (PR-12).

The PR-11 review's note: "the artifact head differs from the code head". It was true and it was unavoidable — an
artifact cannot name the commit that carries it — but the file did not say WHICH head it meant: `compare.json`
recorded the two MEASUREMENT heads (`82c78e2`, `161dcb7`) and nothing about the compare step itself, which ran at
a later commit. Two heads, one ambiguous.

The rule now, and what this test checks:

  · every producer records `head` + `dirty` from `conformance.certificate.pipeline_commit()` — one definition,
    the same one the shipped report uses — so `dirty: false` pins the whole tree at that commit;
  · `compare.json` names its PRODUCER separately from its inputs (`producer.head`), and its `main.head` /
    `branch.head` must equal the heads of the two input files it was computed from;
  · the input files are ARCHIVED beside it with `SHA256SUMS` (the `shasum -a 256` format), because `/tmp` is
    volatile and they were the only link from the artifact to its populations;
  · a `sha256sum -c` equivalent is recomputed here, so an edited input is caught.

A depth-1 CI clone cannot see an ancestor commit; the resolution half then prints a NAMED skip (the shape and
the content links still run), rather than pretending a claim was checked.
"""
import hashlib
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, ".."))
MEASUREMENTS = os.path.join(REPO, "docs", "checker-v0", "measurements", "pr11")
INPUTS = os.path.join(MEASUREMENTS, "inputs")
COMPARE = os.path.join(MEASUREMENTS, "compare.json")
HEX40 = re.compile(r"[0-9a-f]{40}")
FAILS = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + name + (f" — {detail}" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


def _sha256(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _resolves(commit: str) -> bool:
    return subprocess.run(["git", "-C", REPO, "cat-file", "-e", f"{commit}^{{commit}}"],
                          capture_output=True).returncode == 0


def sums(path: str) -> dict[str, str]:
    out = {}
    for line in open(path, encoding="utf-8").read().splitlines():
        if line.strip():
            digest, name = line.split(None, 1)
            out[name.strip().lstrip("*")] = digest
    return out


def main() -> int:
    compare = json.load(open(COMPARE, encoding="utf-8"))
    producer = compare.get("producer") or {}
    check("compare: the producer names its own head and dirty flag",
          bool(HEX40.fullmatch(str(producer.get("head") or ""))) and isinstance(producer.get("dirty"), bool),
          json.dumps(producer)[:200])
    check("compare: the producer records the command that made it",
          isinstance(producer.get("command"), str) and "pr11_compare.py" in producer.get("command", ""),
          str(producer.get("command")))

    manifest = sums(os.path.join(INPUTS, "SHA256SUMS"))
    check("inputs: both archived inputs are listed", set(manifest) == {"main-161dcb7.json", "branch-82c78e2.json"},
          str(sorted(manifest)))
    for name, digest in sorted(manifest.items()):
        path = os.path.join(INPUTS, name)
        check(f"inputs: {name} is the file that was hashed", os.path.exists(path) and _sha256(path) == digest,
              f"{digest} vs {_sha256(path) if os.path.exists(path) else 'missing'}")

    payload = {name: json.load(open(os.path.join(INPUTS, name), encoding="utf-8")) for name in manifest}
    for side, expected in (("main", "main-161dcb7.json"), ("branch", "branch-82c78e2.json")):
        recorded = (compare.get(side) or {}).get("head")
        input_head = payload[expected].get("head")
        check(f"compare: {side}.head is the head of {expected}", recorded == input_head and bool(HEX40.fullmatch(recorded or "")),
              f"{recorded} vs {input_head}")
        # The two archived inputs were produced on 2026-12-01, BEFORE the producer recorded `dirty` (PR-12). Their
        # tree state is therefore NOT claimed: the field is absent, and the absence is printed rather than filled
        # with a value nobody measured. What replaces it is the re-measurement at the PR-12 head
        # (`measurements/pr12/neutrality.json`), whose producer DOES record `dirty` — and a clean one.
        if "dirty" in payload[expected]:
            check(f"inputs: {expected} was produced on a clean tree",
                  payload[expected]["dirty"] is False, str(payload[expected].get("dirty")))
        else:
            print(f"inputs: {expected} records no `dirty` — declared: it predates the flag, and no tree state "
                  f"is claimed for it")
        check(f"inputs: {expected} records the command that made it",
              "pr11_measure.py" in str(payload[expected].get("command")),
              str(payload[expected].get("command"))[:120])

    if subprocess.run(["git", "-C", REPO, "rev-parse", "--is-shallow-repository"],
                      capture_output=True, text=True).stdout.strip() == "true":
        print("SKIP provenance: the heads resolve — a depth-1 clone cannot see an ancestor commit")
    else:
        heads = {producer.get("head"), compare["main"]["head"], compare["branch"]["head"]}
        check("provenance: every recorded head resolves in this repository",
              all(_resolves(str(h)) for h in heads), str(sorted(str(h) for h in heads if not _resolves(str(h)))))

    print()
    if FAILS:
        print(f"EVIDENCE PROVENANCE FAILED — {FAILS}")
        return 1
    print("EVIDENCE PROVENANCE PASSED — producer and inputs are named, hashed and linked")
    return 0


if __name__ == "__main__":
    sys.exit(main())
