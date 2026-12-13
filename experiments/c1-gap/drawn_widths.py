#!/usr/bin/env python3
"""Drawn glyph /W versus font program for a built PDF (C1 witness)."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, ROOT)

import fix_text_layer  # noqa: E402


def main():
    bad = fix_text_layer.drawn_width_mismatches(os.environ["PDF_PATH"])
    print("drawn-width mismatches:", len(bad), bad[:5])
    return 0


if __name__ == "__main__":
    sys.exit(main())
