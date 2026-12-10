#!/usr/bin/env python3
"""List the in-word formatting characters poppler reports for a build."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, ROOT)

from conformance.readers import poppler  # noqa: E402
import ctrl_chars  # noqa: E402


def main():
    pages = poppler.pages_many([os.environ["PDF_PATH"]])[0]
    for i, page in enumerate(pages):
        for v in ctrl_chars.violations(page, arabic_only=True):
            print("p%d %s %s %r" % (i + 1, v["code"], v["name"], v["context"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
