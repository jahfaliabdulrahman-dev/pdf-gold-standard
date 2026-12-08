"""The builder's trace: the CLOSED contract between `render.build` and the consumers that read it.

The certificate (F-G7) consumes `attachment` and `engine`; the demo reads `lines`; the F2d step-0
reproduction reads `markup_sha256`. Those four fields are the whole contract. It is a frozen dataclass,
not an open dict, on purpose: an extra key or a missing one is a TypeError before a document is
certified, so a trace cannot quietly grow a field that no consumer declared — and the identity block
the certificate prints can never be mistaken for something the builder handed in.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import TypedDict


class AttachmentFacts(TypedDict):
    """What `embed.attach` did — returned values only, no paths and no timestamps of our own."""

    name: str
    size: int
    sha256: str
    afrelationship: str
    desc: str


@dataclass(frozen=True)
class BuildFacts:
    """The four values `render.build` returns. Frozen: a consumer cannot rewrite another's input."""

    lines: int
    engine: str
    markup_sha256: str
    attachment: AttachmentFacts
