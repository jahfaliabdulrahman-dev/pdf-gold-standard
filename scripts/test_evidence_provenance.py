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
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, REPO)

from conformance.hashing import sha256_file                       # noqa: E402

MEASUREMENTS = os.path.join(REPO, "docs", "checker-v0", "measurements", "pr11")
INPUTS = os.path.join(MEASUREMENTS, "inputs")
COMPARE = os.path.join(MEASUREMENTS, "compare.json")
NEUTRALITY = os.path.join(REPO, "docs", "checker-v0", "measurements", "pr12", "neutrality.json")
HEX40 = re.compile(r"[0-9a-f]{40}")
FAILS = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + name + (f" — {detail}" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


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
    # A boolean is not enough: `true` says the head names a tree NEAR that commit, which is the ambiguity this
    # field was added to end. Every committed artifact must be produced on a clean tree — same rule the archived
    # inputs are held to below, applied to the artifact that actually carries the field.
    check("compare: the producer ran on a clean tree", producer.get("dirty") is False, str(producer.get("dirty")))
    check("compare: the producer records the command that made it",
          isinstance(producer.get("command"), str) and "pr11_compare.py" in producer.get("command", ""),
          str(producer.get("command")))

    manifest = sums(os.path.join(INPUTS, "SHA256SUMS"))
    check("inputs: both archived inputs are listed", set(manifest) == {"main-161dcb7.json", "branch-82c78e2.json"},
          str(sorted(manifest)))
    for name, digest in sorted(manifest.items()):
        path = os.path.join(INPUTS, name)
        check(f"inputs: {name} is the file that was hashed", os.path.exists(path) and sha256_file(path) == digest,
              f"{digest} vs {sha256_file(path) if os.path.exists(path) else 'missing'}")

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

    # THE NEUTRALITY LEDGER (PR-12). The plan's first gate is "re-measure the whole population at this PR's head
    # and show the digests did not move". That claim lived in prose; the artifact makes it checkable, and this
    # block is what keeps the artifact honest: a clean tree, a head of its own, zero differences, and the archived
    # input it compared against is the one on disk (by digest, not by name).
    check("neutrality: the re-measurement artifact is present", os.path.exists(NEUTRALITY), NEUTRALITY)
    if os.path.exists(NEUTRALITY):
        neu = json.load(open(NEUTRALITY, encoding="utf-8"))
        check("neutrality: it names its own head and ran on a clean tree",
              bool(HEX40.fullmatch(str(neu.get("head") or ""))) and neu.get("dirty") is False,
              f"{neu.get('head')} dirty={neu.get('dirty')!r}")
        check("neutrality: it records the command that made it",
              "pr11_measure.py" in str(neu.get("command")), str(neu.get("command"))[:120])
        archived = sorted(f"{r['group']}/{r['label']}" for r in payload["branch-82c78e2.json"]["rows"])
        recorded = (neu.get("compared") or {}).get("population") or []
        # IDENTITY, not a count: a different population of 161 files would pass a cardinality check while the
        # name ("the population is the archived one") claimed equality.
        check("neutrality: the population is the archived one, label for label",
              recorded == archived, f"missing {len(set(archived) - set(recorded))}, "
                                    f"extra {len(set(recorded) - set(archived))}")
        check("neutrality: the ledger names the command that compared it",
              "neutrality_summary.py" in str(neu.get("summary_command")),
              str(neu.get("summary_command"))[:120])
        check("neutrality: every difference counter is zero",
              (neu.get("differences") or {}).get("total") == 0,
              json.dumps(neu.get("differences"))[:200])
        check("neutrality: it compared the archived input it names, by digest",
              (neu.get("archived_input") or {}).get("sha256")
              == sha256_file(os.path.join(INPUTS, "branch-82c78e2.json")),
              str((neu.get("archived_input") or {}).get("sha256")))

    # THE CLAIM, MADE CHECKABLE: "every producer takes head+dirty from `pipeline_commit`" was written in the
    # evidence document while three producers still hand-rolled it (`pr10_diagnose` with no dirty, `lexicon_compare`
    # and `signal_separation` with a 7-char head nobody can resolve). The set is now greppable, and this is the grep:
    # a producer that reads the head itself fails here instead of quietly publishing "some tree near that commit".
    resolver = {"pr7_verify.py"}          # a VERIFIER resolving a candidate commit, not a producer stamping one
    offenders = sorted(name for name in os.listdir(os.path.join(REPO, "scripts"))
                       if name.endswith(".py") and not name.startswith("test_") and name not in resolver
                       and "rev-parse" in open(os.path.join(REPO, "scripts", name), encoding="utf-8").read())
    check("provenance: no producer reads the head with its own git call", not offenders, str(offenders))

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
