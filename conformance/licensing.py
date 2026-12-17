"""One licence predicate for the shipped dependency closures (PyPI metadata and npm node_modules).

Both `arabic_pdf_check/tests/test_packaging.py` and `scripts/verify_standalone_wheel.py` refuse copyleft in
the packages a customer installs; a second regex copy in either gate would let one tighten without the other.
"""
import json
import os
import re

# Copyleft is refused in the shipped set — AGPL because network use is the obligation the product cannot pass
# on, and plain GPL because a closed product cannot ship it either. LGPL is a different obligation (relinking)
# and is explicitly out, as is AGPL inside GPL's arm. A name deny-list would be a word list the next package
# walks past, so the gates read the licence itself. The regexes match both American and British spellings,
# the `GPLv3` / `GPL-3.0` tokens, and prose names without letting `LGPL` / `Library General Public` or
# `Affero General Public` fall through into GPL.
class _LicenceRegex:
    """Case-insensitive licence search over whitespace-normalised text.

    A regex cannot express a variable-width negative lookbehind, so a qualifier exclusion written as
    `(?<!lesser )` would miss `Lesser\nGeneral…` or `Lesser  General…`. Normalising every whitespace run to
    one space before matching keeps the exclusions honest for wrapped and double-spaced metadata.
    """

    def __init__(self, pattern: str):
        self._compiled = re.compile(pattern, re.I)

    def search(self, text: str) -> re.Match | None:
        return self._compiled.search(re.sub(r"\s+", " ", str(text)))


AGPL = _LicenceRegex(r"agpl|affero")
GPL = _LicenceRegex(r"(?<![a-z])gpl(?:\s*v?\s*[-]?\s*[23](?:\.\d+)?)?\b"
                    r"|\bgnu\s+general\s+public\s+licen[cs]e(?:\s*v?\s*[-]?\s*[23](?:\.\d+)?)?\b"
                    r"|(?<!lesser )(?<!library )(?<!affero )\bgeneral\s+public\s+licen[cs]e"
                    r"(?:\s*v?\s*[-]?\s*[23](?:\.\d+)?)?\b")

def audit_node_modules(node_modules: str) -> dict:
    """Read every package.json under node_modules (scopes included, .bin skipped).

    Returns `{"seen": [...], "bad": [...]}`: `seen` is `name version` for every package read, `bad` names
    copyleft or missing-licence metadata. A closure, not a listing: `os.listdir` sees `@napi-rs` as one
    directory and would undercount the tree pdfjs-dist pulls.
    """
    seen, bad = [], []
    for root, dirs, files in os.walk(node_modules):
        dirs[:] = [d for d in dirs if d != ".bin"]
        if "package.json" not in files:
            continue
        try:
            with open(os.path.join(root, "package.json"), encoding="utf-8") as fh:
                meta = json.load(fh)
        except (OSError, json.JSONDecodeError) as exc:
            bad.append(f"{os.path.basename(root)}: unreadable package.json ({type(exc).__name__})")
            continue
        name = str(meta.get("name") or os.path.basename(root))
        lic = str(meta.get("license") or meta.get("licenses") or "")
        seen.append(f"{name} {meta.get('version', '?')}")
        if not lic.strip() or AGPL.search(lic) or GPL.search(lic):
            bad.append(f"{name}: {lic or 'NO LICENCE FIELD'}")
    return {"seen": seen, "bad": bad}
