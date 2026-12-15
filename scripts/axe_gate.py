#!/usr/bin/env python3
"""WCAG contrast gate on a document's source HTML — axe-core, vendored and pinned.

The guide's gold was a text colour and an ornament colour at once: #B8893A on the paper/cream
surfaces measures 2.59–3.09:1, below the 4.5:1 normal-text floor. axe-core is the judge (no
hand-written contrast formula); the spec declares which token is text and which dark ink replaces
it, so the gate can also refuse a regression that axe's visibility heuristics happen to skip.

Usage (spec comes from PDF_SPEC, as in build.py):
    PDF_SPEC=nav_spec .venv/bin/python scripts/axe_gate.py --json /tmp/axe.json
    PDF_SPEC=nav_spec .venv/bin/python scripts/axe_gate.py --selftest

Exit: 0 pass, 1 violation, 2 the tool itself failed.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import chrome_pin          # noqa: E402  (path setup must precede the import)
import spec_loader         # noqa: E402
from conformance.adapters.chrome import launch_args  # noqa: E402

AXE = os.path.join(ROOT, "tools", "axe", "axe.min.js")
MARK = "AXE_JSON:"


def chrome_bin() -> str:
    """The pinned engine, and only the pinned engine — the same rule build.py enforces."""
    path = os.environ.get("CHROME_PATH", "")
    if not path or not os.path.exists(path):
        raise SystemExit(
            f"CHROME_PATH is not set: point it at Chrome for Testing {chrome_pin.CHROME_VERSION}"
        )
    got = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=60).stdout.strip()
    ver = got.split()[-1] if got else ""
    if ver != chrome_pin.CHROME_VERSION:
        raise SystemExit(
            f"CHROME_PATH runs «{got or 'an unknown version'}», the gate is pinned to {chrome_pin.CHROME_VERSION}"
        )
    return path


def run_axe(source_html: str, label: str) -> dict:
    """Run axe's color-contrast rule on the source markup in the pinned Chrome.

    The source (not the rendered copy) is what the brief names, and it keeps the gate runnable for
    «نجد» whose licensed font is not in the repository. Contrast is a property of the CSS, not of the
    glyph shapes, so the fallback font does not change the judgment.
    """
    if not os.path.exists(AXE):
        raise SystemExit(f"axe-core is missing: {AXE}")
    inject = f"""
<script src="file://{AXE}"></script>
<script>
window.addEventListener('load', function () {{
  axe.run(document, {{ runOnly: {{ type: 'rule', values: ['color-contrast'] }} }})
    .then(function (r) {{ document.body.textContent = {json.dumps(MARK)} + JSON.stringify(r); }})
    .catch(function (e) {{ document.body.textContent = 'AXE_ERR:' + (e && e.message ? e.message : e); }});
}});
</script>
"""
    if "</body>" not in source_html:
        raise SystemExit(f"{label}: source has no </body>")
    page = source_html.replace("</body>", inject + "</body>")
    with tempfile.TemporaryDirectory(prefix="axe-") as tmp:
        path = os.path.join(tmp, "page.html")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(page)
        cmd = [chrome_bin(),
               *[a for a in launch_args() if not a.startswith("--virtual-time-budget")],
               "--dump-dom", "--virtual-time-budget=120000", "file://" + path]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    dom = r.stdout
    k = dom.rfind(MARK)
    if k < 0:
        kerr = dom.rfind("AXE_ERR:")
        detail = dom[kerr:kerr + 400] if kerr >= 0 else (r.stderr[-600:] or "no output")
        raise SystemExit(f"{label}: axe did not return a result — {detail}")
    start = k + len(MARK)
    end = dom.find("</body>", start)
    if end < 0:
        raise SystemExit(f"{label}: the dumped DOM has no end marker")
    try:
        return json.loads(dom[start:end])
    except json.JSONDecodeError as exc:
        raise SystemExit(f"{label}: axe result is not JSON ({exc})") from None


def forbidden_colors(source_html: str, tokens: dict[str, str]) -> list[str]:
    """`color:` must not name a token that the spec declares ornamental.

    axe's color-contrast rule skipped real failures on this document (`.running-cat`, `.eyebrow`,
    `.tag`, `.zc.gold`): they were neither violations nor incomplete. The token policy is the rule
    the tool cannot see, so it is checked directly.
    """
    hits = []
    for old in tokens:
        pat = re.compile(r"(?<![-\w])color\s*:\s*var\(\s*" + re.escape(old) + r"\s*\)")
        for no, line in enumerate(source_html.splitlines(), 1):
            if pat.search(line):
                hits.append(f"line {no}: {line.strip()[:200]}")
    return hits


def report(label: str, res: dict) -> tuple[list[str], list[str]]:
    """Print every node with its reason; return (violations, incomplete) as readable lines."""
    violations, incomplete = [], []
    for v in res.get("violations", []):
        for n in v.get("nodes", []):
            reasons = (n.get("failureSummary") or "").replace("\n", " ")
            violations.append(f"{v['id']} [{v.get('impact')}] {' '.join(n.get('target', []))} :: {reasons}")
    for v in res.get("incomplete", []):
        for n in v.get("nodes", []):
            reasons = (n.get("failureSummary") or "").replace("\n", " ")
            incomplete.append(f"{v['id']} {' '.join(n.get('target', []))} :: {reasons}")
    print(f"[axe] {label}: {len(violations)} violation node(s), {len(incomplete)} incomplete, "
          f"{sum(len(v.get('nodes', [])) for v in res.get('passes', []))} pass node(s)")
    for line in violations:
        print("  VIOLATION", line)
    for line in incomplete:
        print("  incomplete", line)
    return violations, incomplete


def main() -> int:
    # `--spec NAME` (the same choice as PDF_SPEC) is consumed here, before argparse sees the command line.
    spec = spec_loader.load()
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", help="HTML source (default: the spec's SOURCE_HTML)")
    ap.add_argument("--json", help="write the full axe result here")
    ap.add_argument("--selftest", action="store_true",
                    help="run the declared ink mutation; it must fail, then the original must pass")
    args = ap.parse_args()

    source_path = args.source or os.path.join(ROOT, spec.SOURCE_HTML)
    with open(source_path, encoding="utf-8") as fh:
        source = fh.read()
    tokens = dict(getattr(spec, "TEXT_INK_TOKENS", {}) or {})
    label = os.path.basename(source_path)

    if args.selftest:
        mutation = getattr(spec, "INK_MUTATION", None)
        if not mutation:
            raise SystemExit(f"{label}: the spec declares no INK_MUTATION")
        token, old_value = mutation
        pat = re.compile(r"(" + re.escape(token) + r"\s*:\s*)#[0-9A-Fa-f]{6}")
        if not pat.search(source):
            raise SystemExit(f"{label}: the source does not declare {token}")
        bad = pat.sub(r"\g<1>" + old_value, source)
        res = run_axe(bad, label + " [mutation]")
        violations, _ = report(label + " [mutation]", res)
        caught = [v for v in violations if old_value.lower() in v.lower()]
        if not caught:
            print("SELFTEST FAILED: the old value did not produce a named color-contrast violation")
            return 1
        print(f"MUTATION CAUGHT: {len(caught)} node(s) fail with {old_value} — e.g. {caught[0]}")
        res = run_axe(source, label)
        violations, _ = report(label + " [restored]", res)
        if violations:
            print("SELFTEST FAILED: the restored source still fails")
            return 1
        print("SELFTEST PASSED — mutation caught, restored source clean")
        return 0

    res = run_axe(source, label)
    violations, _ = report(label, res)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(res, fh, ensure_ascii=False, indent=1)
    bad_tokens = forbidden_colors(source, tokens)
    for line in bad_tokens:
        print("  FORBIDDEN text colour:", line)
    if violations or bad_tokens:
        print(f"FAIL axe: {len(violations)} node(s), {len(bad_tokens)} forbidden colour use(s)")
        return 1
    print("PASS axe: 0 color-contrast violations and no ornamental token used as text")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
