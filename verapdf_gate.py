"""`python3 -m verapdf_gate …` — the veraPDF gate, runnable from the repository root.

The implementation lives in `scripts/verapdf_gate.py`; it imports the one JSON reader
(`conformance.verapdf_json`) shared with `claim_probe`. This module only makes it reachable as
`-m verapdf_gate` (the invocation the brief names) without a second copy of the logic.
"""
import os
import runpy
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))

if __name__ == "__main__":
    if _HERE not in sys.path:
        sys.path.insert(0, _HERE)
    runpy.run_path(os.path.join(_HERE, "scripts", "verapdf_gate.py"), run_name="__main__")
