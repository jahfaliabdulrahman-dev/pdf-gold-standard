#!/usr/bin/env python3
"""The writer must not change the text layer it is handed.

The audit's acceptance is byte-identical output on the four shipped documents. The whole PDF is NOT
byte-identical between two runs of the OLD writer either — pikepdf reassigns object numbers — so the
invariant that matters is the layer: per page, the content stream bytes and the /ToUnicode bytes of every
font.

The constants below are the layer of the SECOND pass — the writer run over a document this writer built — and
they moved once, deliberately, with the pen fix (f1ba458): the invisible copies of a lam-alef cluster are now
written at the glyph's own x instead of the line origin, so `report` and `report-print` carry different copy
bytes than the pre-fix build. That is the change working, not the writer drifting: the 150 dpi render of both
documents is identical page for page before and after the second pass (`render_sha.py --same`:
`SAME · 17 vs 17`), and the pen only moves copies that draw nothing. Any OTHER movement here is a regression.

`najd.pdf` is built locally with a font that CI does not ship; the test skips it by name when absent and the
delivery report carries its local measurement.

`guide-v2-ar` moved once more with the Edition 3.0 17-page redesign (emerald/gold layout, Amiri display
pairing, full F1–F3b scope); `report`, `report-print`, and `najd` remain unchanged byte-for-byte.
"""
import hashlib
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, ".."))

GOLDEN = {
    "guide-v2-ar": "ff011fbe1000033030610602f364b5c41375070c18ff6573bc143385af3ee0ed",
    "report": "32eaffb34bd422bdf6cfe6c2609a1fd6f1189c40cd9c7d0367a68fda802680ed",
    "najd": "45d40668155d263b6fa4713ae6d28754c7a38d3b0dd52efcd562092b960f76a3",
    "report-print": "faf403ea68c0107df5b71c919aea9f18b245bf2c82efa22ce776c33be8104f47",
}

fails = []


def report_inputs(paths):
    """Say WHICH bytes were compared: a parity pass that does not name its inputs cannot be filed against a
    build, and two runs of it are indistinguishable in the log."""
    for path in paths:
        if not os.path.exists(path):
            print(f"input {os.path.basename(path)}: absent (skipped by name)")
            continue
        with open(path, "rb") as fh:
            print(f"input {os.path.basename(path)}: {os.path.getsize(path)} B sha256:{hashlib.sha256(fh.read()).hexdigest()[:16]}")


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f" - {detail}" if detail and not ok else ""))
    if not ok:
        fails.append(name)


def layer_hash(path: str) -> str:
    import pikepdf
    h = hashlib.sha256()
    with pikepdf.open(path) as pdf:
        h.update(f"pages:{len(pdf.pages)}\n".encode())
        for pi, page in enumerate(pdf.pages, 1):
            contents = page.obj.get("/Contents")
            if contents is None:
                data = b""
            elif isinstance(contents, pikepdf.Array):
                data = b"".join(s.read_bytes() for s in contents)
            else:
                data = contents.read_bytes()
            h.update(f"page:{pi}:content:".encode())
            h.update(hashlib.sha256(data).digest())
            res = page.obj.get("/Resources") or {}
            fonts = {str(k): (f.get("/ToUnicode").read_bytes() if f.get("/ToUnicode") is not None else b"")
                     for k, f in (res.get("/Font") or {}).items()}
            for k in sorted(fonts):
                h.update(f"page:{pi}:font:{k}:".encode())
                h.update(hashlib.sha256(fonts[k]).digest())
    return h.hexdigest()


with tempfile.TemporaryDirectory(prefix="ftl-parity-") as tmp:
    report_inputs([os.path.join(REPO, name + ".pdf") for name in GOLDEN])
    for name, golden in GOLDEN.items():
        source = os.path.join(REPO, name + ".pdf")
        if not os.path.exists(source):
            print(f"SKIP {name}: the built PDF is absent (najd is not built in CI; measured locally)")
            continue
        out = os.path.join(tmp, name + ".pdf")
        r = subprocess.run([sys.executable, os.path.join(HERE, "fix_text_layer.py"), source, out],
                           cwd=REPO, capture_output=True, text=True, timeout=600)
        check(f"{name}:writer-exit", r.returncode == 0, (r.stderr or r.stdout)[-300:])
        if r.returncode == 0:
            got = layer_hash(out)
            check(f"{name}:layer-identical", got == golden, f"{got} != {golden}")

print()
if fails:
    print(f"FIX TEXT LAYER PARITY FAILED — {fails}")
    raise SystemExit(1)
print("FIX TEXT LAYER PARITY PASSED — the text layer is the old one, byte for byte")
