#!/usr/bin/env python3
"""P-1 — the `mark_cid` allocation order is written into the text layer: seal one TAILED invoice.

`FontState.mark_cid` hands out the next CID on the FIRST use of a mark text, so the order the passes
visit the page is a contract that `/ToUnicode` and the content-stream bytes carry. The four shipped
documents carry no address tail, so `test_fix_text_layer_parity.py` cannot see the tail pass's place in
that order (tail → ins → objs).

The pinned case is `standard-no-crn.xml`, not the first tailed invoice found: moving the tail pass after
the `ins` allocation moves the layer HERE (`1f569fd9…` → `54ea7e88…`, measured across all 19 accepted
corpus documents) and NOT on `standard-clear`/`simplified`/the notes, where the tail and `ins` marks land
in different fonts or on the same mark text. A seal whose mutation cannot move it guards nothing, so the
mutation this test runs is exactly the move the order forbids: the TAIL block relocated after the `ins`
loop. The seal is a number a command produced, not a hand copy:

    python3 scripts/test_invoice_layer_seal.py --seal --because "why the layer was re-pinned"

A re-seal without a reason is refused: a seal rewritten silently is a gate switched off.
"""
import argparse
import json
import os
import shutil
import sys
import tempfile
import types

PROJ = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path[:0] = [PROJ, os.path.join(PROJ, "scripts")]

import fix_text_layer  # noqa: E402
from layer_sha import layer_hash  # noqa: E402
from pdf_gold.invoice.render import build  # noqa: E402

CASE = "standard-no-crn.xml"
CORPUS = os.path.join(PROJ, "conformance", "corpus", "invoices", CASE)
SEAL = os.path.join(PROJ, "docs", "invoice", "layer-seal.json")
FIX_TEXT_LAYER = os.path.join(PROJ, "scripts", "fix_text_layer.py")
#: The mutation this seal exists for: the whole TAIL pass moved after the `ins` allocation loop.
TAIL_START = "    for row_index, (_y, line, _line_text) in enumerate(rows):"
TAIL_END = '                stats["tail_marks"] += 1\n'
INS_ANCHOR = ('        edit_marks.setdefault(g[4], []).append((g[5] + after, c)); '
              'stats["dir_marks"] += 1\n')

FAILS: list[str] = []
BUILT_DIRS: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + name + (f" — {detail}" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


def _mutant_module() -> types.ModuleType:
    """`fix_text_layer` with ONE measured mutation: the TAIL pass runs after the `ins` allocation."""
    with open(FIX_TEXT_LAYER, encoding="utf-8") as fh:
        source = fh.read()
    if source.count(TAIL_START) != 1 or source.count(TAIL_END) != 1 or source.count(INS_ANCHOR) != 1:
        raise RuntimeError("the mutation site is not unique in fix_text_layer.py: the tail block and the "
                           "`ins` loop are no longer the shapes this mutation is defined against")
    start = source.index(TAIL_START)
    end = source.index(TAIL_END, start) + len(TAIL_END)
    tail = source[start:end]
    rest = source[:start] + source[end:]
    mutated = rest.replace(INS_ANCHOR, INS_ANCHOR + tail)
    if mutated == source or mutated.index(TAIL_START) < mutated.index(INS_ANCHOR):
        raise RuntimeError("the tail block did not move after the `ins` loop; refusing to run a no-op mutant")
    module = types.ModuleType("fix_text_layer")
    module.__file__ = FIX_TEXT_LAYER
    exec(compile(mutated, FIX_TEXT_LAYER, "exec"), module.__dict__)
    return module


def build_case(*, mutated: bool = False) -> tuple[str, dict]:
    """Build the corpus invoice once; `mutated` moves the TAIL pass after the `ins` allocation only.

    Returns the PDF path and the writer's OWN stats for that pass, so `tail_marks` is a number this
    command printed — not a claim copied into a docstring.
    """
    with open(CORPUS, "rb") as fh:
        data = fh.read()
    work = tempfile.mkdtemp(prefix="invoice-layer-seal-")
    BUILT_DIRS.append(work)
    out = os.path.join(work, CASE.removesuffix(".xml") + ".pdf")
    saved = sys.modules.get("fix_text_layer")
    module = fix_text_layer
    if mutated:
        module = _mutant_module()
        sys.modules["fix_text_layer"] = module
    seen: dict = {}
    original = module.process

    def record(src, dst, strict_widths=False):
        stats = original(src, dst, strict_widths=strict_widths)
        seen.update(stats or {})
        return stats

    module.process = record
    try:
        build(data, out)
    finally:
        module.process = original
        if mutated:
            if saved is None:
                sys.modules.pop("fix_text_layer", None)
            else:
                sys.modules["fix_text_layer"] = saved
    return out, seen                        # the temp dir lives as long as the process


def sealed(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seal", action="store_true", help="write the seal from an honest build")
    parser.add_argument("--because", default="", help="why the seal is being written (required with --seal)")
    args = parser.parse_args(argv)

    if args.seal and not args.because.strip():
        print('INCOMPLETE — --seal needs --because "why the layer was re-pinned": a seal rewritten '
              "without a reason is a gate switched off")
        return 1

    honest_pdf, honest_stats = build_case()
    honest = layer_hash(honest_pdf)

    if args.seal:
        # A seal is only worth writing if its control still fails and its premise still holds: a
        # re-seal over a tail-less invoice or a dead mutation would bless exactly what P-1 guards.
        if honest_stats.get("tail_marks", 0) < 1:
            print(f"INCOMPLETE — {CASE} no longer carries an address tail (stats={honest_stats}): "
                  "a seal on a tail-less invoice guards nothing")
            return 1
        mutant_pdf, _mutant_stats = build_case(mutated=True)
        mutant = layer_hash(mutant_pdf)
        if mutant == honest:
            print("INCOMPLETE — the tail-after-ins mutation no longer moves the layer: refusing to "
                  "write a seal whose control cannot fail")
            return 1
        old = sealed(SEAL)["sha256"] if os.path.exists(SEAL) else None
        with open(SEAL, "w", encoding="utf-8") as fh:
            json.dump({"case": CASE, "sha256": honest, "because": args.because.strip()}, fh,
                      ensure_ascii=False, indent=1)
            fh.write("\n")
        change = (f"BODY CHANGED {old[:12]} → {honest[:12]}" if old and old != honest
                  else "same body" if old else "first seal")
        print(f"SEALED — {CASE} layer sha256:{honest} · tail_marks:{honest_stats.get('tail_marks')} "
              f"· {change} · mutant {mutant[:12]} (because: {args.because.strip()})")
        return 0

    if not os.path.exists(SEAL):
        print(f"INCOMPLETE — no seal at {os.path.relpath(SEAL, PROJ)}: without it a reordering of the "
              "allocation passes is invisible. Run once with --seal --because \"…\"")
        return 1
    seal = sealed(SEAL)
    if seal.get("case") != CASE or len(str(seal.get("sha256", ""))) != 64:
        print(f"INCOMPLETE — {os.path.relpath(SEAL, PROJ)} does not name a case and a 64-hex hash: {seal}")
        return 1
    # The invoice must still BE the tailed one the seal claims: `tail_marks` is the writer's own count
    # for this build, printed here, not a number copied into a docstring.
    check("the sealed invoice carries an address tail", honest_stats.get("tail_marks", 0) > 0,
          f"stats={honest_stats}")
    check("the tailed invoice's text layer is the sealed one", honest == seal["sha256"],
          f"{honest} != {seal['sha256']}")

    # The seal is a layer, not a build: a second pass over it must add nothing and move nothing
    # (the parity invariant, now on an invoice — whose tail the four shipped documents do not carry).
    second = os.path.join(os.path.dirname(honest_pdf), "second.pdf")
    stats = fix_text_layer.process(honest_pdf, second, strict_widths=True)
    check("a second writer pass adds nothing and does not move the layer",
          not stats and layer_hash(second) == honest, f"stats={stats}")

    mutant_pdf, _mutant_stats = build_case(mutated=True)
    mutant = layer_hash(mutant_pdf)
    check("the mutation moves the layer (the seal can fail)",
          mutant != honest and mutant != seal["sha256"], f"mutant={mutant} honest={honest}")

    print()
    if FAILS:
        print(f"INVOICE LAYER SEAL FAILED — {FAILS}")
        return 1
    print(f"INVOICE LAYER SEAL PASSED — {CASE} {seal['sha256'][:12]} pinned · "
          f"tail_marks:{honest_stats.get('tail_marks')} · "
          f"the tail-after-ins mutation moves it ({mutant[:12]})")
    return 0


if __name__ == "__main__":
    try:
        code = main()
    finally:
        for _dir in BUILT_DIRS:
            shutil.rmtree(_dir, ignore_errors=True)
    sys.exit(code)
