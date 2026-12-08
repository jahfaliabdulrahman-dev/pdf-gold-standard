"""The builder's trace: the CLOSED contract between `render.build` and the consumers that read it.

The certificate (F-G6) consumes `attachment` and `engine`; the demo reads `lines`; the F2d step-0
reproduction reads `markup_sha256`. Those four fields are the whole contract, and both levels are frozen
dataclasses — not open dicts — on purpose: an extra key or a missing one is a TypeError before a document
is certified, a dict cannot stand in for `AttachmentFacts`, and neither record can be rewritten after the
build. So a trace can neither quietly grow a field that no consumer declared nor carry an undeclared
attachment key, and the identity block the certificate prints can never be mistaken for something the
builder handed in.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AttachmentFacts:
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

    def __post_init__(self) -> None:
        # A runtime guard, not a type hint: `TypedDict` used to accept a plain dict here, and a dict
        # brought its own undeclared keys straight into the certificate JSON.
        if not isinstance(self.attachment, AttachmentFacts):
            raise TypeError("attachment must be AttachmentFacts, got " + type(self.attachment).__name__)
