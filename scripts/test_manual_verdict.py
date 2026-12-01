#!/usr/bin/env python3
"""The manual check's `head` and `verdict` are the PRODUCER's, not a hand edit (PR-12).

The committed artifact had two writers: `pr11_manual_check.py` wrote `rule` + `checks`, and `9121902` typed
`head: 82c78e2` and a `verdict` block into the JSON by hand. The typed head was wrong on its own terms — the
crops were rendered at 18:05 and `82c78e2` was committed at 18:18 — so the artifact made a provenance claim
that was never true. Four things are asserted here, each against the file that ships:

  1. the artifact's keys are EXACTLY the producer's (a key added by hand is a failure, not a feature);
  2. `verdict` equals `verdict_of(checks)` — the counts are derived, never typed;
  3. `pending` is zero for every committed check: an unrecorded position may not read as a pass;
  4. every check carries the `crop_sha256` of the image the judgement is about, and `head` is a full commit id
     (resolved when the clone is not shallow — a depth-1 CI checkout cannot see an ancestor commit, and the
     skip names that rather than pretending the claim was checked).

And the derivation itself is proved to BITE: flipping one `match` moves `matched`/`mismatched`, and a doctored
verdict (counts inflated, checks unchanged) is rejected by the same comparison.
"""
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, REPO)
sys.path.insert(0, HERE)

from pr11_manual_check import METHOD, verdict_of                    # noqa: E402

ARTIFACT = os.path.join(REPO, "docs", "checker-v0", "measurements", "pr11", "manual-check.json")
KEYS = {"rule", "checks", "head", "dirty", "verdict"}
CHECK_KEYS = {"group", "label", "reader", "page", "band", "run", "scope", "two_word", "words", "dpi",
              "renderer", "crop_sha256", "match"}
FAILS = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + name + (f" — {detail}" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


def _git(*args: str) -> str:
    r = subprocess.run(["git", "-C", REPO, *args], capture_output=True, text=True, timeout=60)
    return r.stdout.strip() if r.returncode == 0 else ""


def main() -> int:
    artifact = json.load(open(ARTIFACT, encoding="utf-8"))
    checks = artifact.get("checks") or []

    check("manual-check: the artifact has exactly the producer's keys", set(artifact) == KEYS,
          f"extra {sorted(set(artifact) - KEYS)}, missing {sorted(KEYS - set(artifact))}")
    check("manual-check: every check has exactly the producer's fields",
          all(set(c) == CHECK_KEYS for c in checks),
          str([sorted(set(c) ^ CHECK_KEYS) for c in checks if set(c) != CHECK_KEYS][:3]))
    check("manual-check: the verdict is DERIVED, byte for byte",
          artifact.get("verdict") == verdict_of(checks), json.dumps(artifact.get("verdict")))
    check("manual-check: method is the producer's constant",
          artifact.get("verdict", {}).get("method") == METHOD, str(artifact.get("verdict", {}).get("method")))
    check("manual-check: nothing is pending", artifact.get("verdict", {}).get("pending") == 0,
          str(artifact.get("verdict")))
    check("manual-check: every crop has its own 64-hex digest",
          all(isinstance(c.get("crop_sha256"), str) and re.fullmatch(r"[0-9a-f]{64}", c["crop_sha256"])
              for c in checks), str([c.get("crop_sha256") for c in checks][:2]))
    check("manual-check: the head is a full commit id", bool(re.fullmatch(r"[0-9a-f]{40}", artifact.get("head") or "")),
          str(artifact.get("head")))
    # The tree state is the PRODUCER's claim, and it must be the strong one: `dirty: true` would mean the head
    # names "some tree near that commit", which is exactly the ambiguity this artifact was rewritten to remove.
    check("manual-check: the producer ran on a clean tree", artifact.get("dirty") is False, str(artifact.get("dirty")))
    if _git("rev-parse", "--is-shallow-repository") == "true":
        print("SKIP manual-check: the head resolves — a depth-1 clone cannot see an ancestor commit")
    else:
        resolved = subprocess.run(["git", "-C", REPO, "cat-file", "-e", f"{artifact.get('head')}^{{commit}}"],
                                  capture_output=True).returncode == 0
        check("manual-check: the head resolves in this repository", resolved, str(artifact.get("head")))

    # The derivation bites: one flipped judgement moves two counters, and a doctored verdict is caught by the
    # comparison above (not by a second rule).
    flipped = [dict(c) for c in checks]
    if flipped:
        flipped[0]["match"] = not (flipped[0]["match"] is True)
        moved = verdict_of(flipped)
        check("verdict_of: flipping one judgement moves matched and mismatched",
              moved["matched"] == artifact["verdict"]["matched"] - (1 if checks[0]["match"] is True else -1)
              and moved["matched"] + moved["mismatched"] == len(checks),
              json.dumps(moved))
    doctored = json.loads(json.dumps(artifact))
    doctored["verdict"]["matched"] = len(checks) + 1
    check("verdict_of: a doctored verdict does not survive the comparison",
          doctored["verdict"] != verdict_of(doctored["checks"]), json.dumps(doctored["verdict"]))

    print()
    if FAILS:
        print(f"MANUAL VERDICT FAILED — {FAILS}")
        return 1
    print(f"MANUAL VERDICT PASSED — {len(checks)} check(s), derived from the recorded judgements")
    return 0


if __name__ == "__main__":
    sys.exit(main())
