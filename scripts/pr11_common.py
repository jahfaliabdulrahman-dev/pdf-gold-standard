#!/usr/bin/env python3
"""One identity function for the PR-11 artifacts — page + word sequence, hashed.

`pr11_measure` and `pr11_cross_host` must agree on what a position IS; two copies of this function would let a
later edit change one and leave the other, and the cross-host "identical" verdict would then compare two
different identities while still printing pass.
"""
import hashlib


def digest(page, words) -> str:
    """A position's identity for a two-tree comparison: the page and the word sequence, hashed."""
    return hashlib.sha256(f"{page}\x1f{' '.join(words)}".encode()).hexdigest()[:16]
