#!/usr/bin/env python3
"""Build the diacritics fixture variants — the SAME Chrome print, ablating one text-layer stage at a time.

Every variant except `raw` goes through the production `scripts/fix_text_layer.py` `process()`; a stage is
disabled by binding its module-global to a neutral implementation, so the remaining stages are literally the
production code. Nothing under `scripts/` or the build pipeline is modified.

Usage: python3 experiments/diacritics/build_variants.py [--out DIR]
Writes run/<variant>.pdf plus run/build.json (hashes, page counts, writer stats, pixel comparison).
"""
import argparse
import glob
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, ROOT)

import fitz  # noqa: E402
import pikepdf  # noqa: E402

from conformance import chrome_pin  # noqa: E402
import fix_text_layer as F  # noqa: E402


def chrome_bin() -> str:
    """CHROME_PATH, or the pinned Chrome-for-Testing install; the version is checked, never assumed."""
    cand = os.environ.get("CHROME_PATH", "")
    if not cand:
        pat = os.path.expanduser(f"~/.cache/cft/chrome/mac_arm-{chrome_pin.CHROME_VERSION}/chrome-mac-arm64/"
                                 "Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing")
        hits = glob.glob(pat)
        cand = hits[0] if hits else ""
    if not cand or not os.path.exists(cand):
        raise SystemExit("Chrome for Testing not found: set CHROME_PATH (README, «Build»)")
    ver = subprocess.run([cand, "--version"], capture_output=True, text=True, timeout=60).stdout.split()[-1]
    if ver != chrome_pin.CHROME_VERSION:
        raise SystemExit(f"CHROME_PATH runs «{ver}», the fixture is pinned to {chrome_pin.CHROME_VERSION}")
    return cand


def print_raw(html_path: str, out_pdf: str) -> None:
    from conformance.adapters.chrome import launch_args
    r = subprocess.run([chrome_bin(), *launch_args(), f"--print-to-pdf={out_pdf}", "file://" + html_path],
                       capture_output=True, text=True, timeout=240)
    if not os.path.exists(out_pdf):
        raise SystemExit(f"chrome failed: {(r.stderr or r.stdout)[-400:]}")


def strip_vm(data, fontmap, st_of, stats):
    """`hoist_marks` disabled, keeping the half of it every later stage relies on: the %%VM%% marker is an
    internal tag (`hoist_marks` itself removes it when it cannot hoist a line with `body.replace(VM, b"")`),
    so a stream that leaves it behind would turn the rest of a merged line into a PDF comment. No glyph moves.

    DECLARED CASCADE: the VM markers also feed `join_lines`, so this arm changes the join statistics
    (measured: body-plex rtl_runs_joined 7 -> 97). The difference to `full` is therefore a stage-family
    effect, not «mark hoisting alone»; the report tags it مرجّح.
    """
    stats["hoist_disabled"] += 1
    return data.replace(F.VM, b"")

def make_no_rlm(prod):
    """Production `hoist_marks`, minus ONLY the `3 Tr <RLM>` helper.

    `hoist_marks` applies per `BLOCK` (= one Chrome `BT..ET`, i.e. one WORD at this stage — the code's own
    comment says "line", but `join_lines` merges the words only later) and inserts the helper at the block's
    first `Tm` when that block opens with a mark glyph. The wrapper records the alias CIDs the helper allocates
    (`FontState.want` with text RLM and width 0 is that call site and no other) and deletes exactly those show
    objects. Zero-width, so this ablation cannot move a glyph; the number removed is returned in the stats and
    a zero voids the variant.
    """
    def wrapped(data, fontmap, st_of, stats):
        made = set()
        orig_want = F.FontState.want

        def want(self, cid, text, width=None):
            c = orig_want(self, cid, text, width)
            if text == F.RLM and width == 0.0:
                made.add(c)
            return c
        F.FontState.want = want
        try:
            out = prod(data, fontmap, st_of, stats)
        finally:
            F.FontState.want = orig_want
        removed = 0
        for c in sorted(made):
            pat = re.compile(rb"(Tm\n)3 Tr <%04X> Tj [0-7] Tr\n" % c)
            out, n = pat.subn(rb"\1", out)
            removed += n
        stats["rlm_start_removed"] += removed
        return out
    return wrapped


def make_rlm_as(char):
    """Production `hoist_marks`, with ONLY the start-of-word RLM helper mapped to another zero-width character.

    Geometry is untouched (the alias width stays 0), so this isolates the CHARACTER IDENTITY of the helper
    from the extra text object it inserts: if PDFKit's overhang follows the character, the bidi class is the
    trigger; if it stays, the object's position is.
    """
    def wrap(prod):
        def wrapped(data, fontmap, st_of, stats):
            made = set()
            orig_want = F.FontState.want

            def want(self, cid, text, width=None):
                if text == F.RLM and width == 0.0:
                    c = orig_want(self, cid, char, width)
                    made.add(c)
                    return c
                return orig_want(self, cid, text, width)
            F.FontState.want = want
            try:
                out = prod(data, fontmap, st_of, stats)
            finally:
                F.FontState.want = orig_want
            stats["rlm_as_%04X" % ord(char)] += len(made)
            return out
        return wrapped
    return wrap


NO_SEP = re.compile(rb"0 -?[\d.]+ Td 3 Tr [0-9A-Fa-f]{4} Tj [0-7] Tr\n(EMC\nET\n)")


def make_no_sep(prod):
    """Production `hoist_marks`, minus the invisible separator a mark block ends with (the copy it exists to
    end sits ABOVE the line: the one glyph in the stream whose y is not the line's own)."""
    def wrapped(data, fontmap, st_of, stats):
        out, n = NO_SEP.subn(rb"\1", prod(data, fontmap, st_of, stats))
        stats["sep_removed"] += n
        return out
    return wrapped


def make_rlm_width(width_units: float):
    """Production `hoist_marks`, with ONLY the helper alias given a non-zero /W (250 = 0.25 em).

    The box PDFKit draws for a zero-width strong char might be the problem; a real advance is the cheapest
    alternative that keeps the character identity. Geometry is NOT guaranteed: if the line's first show has
    no `Td` of its own, the pen the helper moves carries into it and the pixels shift — the pixel check in
    build.json is the verdict, not an assumption.
    """
    def wrap(prod):
        def wrapped(data, fontmap, st_of, stats):
            orig_want = F.FontState.want

            def want(self, cid, text, width=None):
                if text == F.RLM and width == 0.0:
                    stats["rlm_width"] += 1
                    return orig_want(self, cid, text, width_units)
                return orig_want(self, cid, text, width)
            F.FontState.want = want
            try:
                return prod(data, fontmap, st_of, stats)
            finally:
                F.FontState.want = orig_want
        return wrapped
    return wrap


def make_rlm_page_one(prod):
    """Production `hoist_marks`, keeping only the FIRST start-of-word RLM helper in each content stream.

    Tests whether the character itself is enough to mis-box PDFKit, or whether the defect needs the helper
    repeated before many words. The kept one is the first inserted; every later helper show is deleted.
    """
    def wrapped(data, fontmap, st_of, stats):
        made = []
        orig_want = F.FontState.want

        def want(self, cid, text, width=None):
            c = orig_want(self, cid, text, width)
            if text == F.RLM and width == 0.0:
                made.append(c)
            return c
        F.FontState.want = want
        try:
            out = prod(data, fontmap, st_of, stats)
        finally:
            F.FontState.want = orig_want
        kept = [False]

        def repl(m):
            if not kept[0]:
                kept[0] = True
                return m.group(0)
            stats["rlm_page_removed"] += 1
            return m.group(1)
        for c in sorted(set(made)):
            out = re.sub(rb"(Tm\n)3 Tr <%04X> Tj [0-7] Tr\n" % c, repl, out)
        return out
    return wrapped


RLM_HELPER_SHOW = re.compile(rb"(1 0 0 -1 -?[\d.]+ (-?[\d.]+) Tm\n)3 Tr <([0-9A-Fa-f]{4})> Tj [0-7] Tr\n")


def make_rlm_line_one(prod):
    """Production `hoist_marks`, keeping only the first start-of-word RLM helper per BASELINE y.

    Blocks that share a `Tm` y are one visual line before `join_lines` merges them; this is the cheapest
    stand-in for «one direction mark per line» (the H1 candidate) without moving code between stages.
    """
    def wrapped(data, fontmap, st_of, stats):
        cids = set()
        orig_want = F.FontState.want

        def want(self, cid, text, width=None):
            c = orig_want(self, cid, text, width)
            if text == F.RLM and width == 0.0:
                cids.add(c)
            return c
        F.FontState.want = want
        try:
            out = prod(data, fontmap, st_of, stats)
        finally:
            F.FontState.want = orig_want
        seen = set()

        def repl(m):
            y, cid = m.group(2), int(m.group(3), 16)
            if cid not in cids:
                return m.group(0)
            if y in seen:
                stats["rlm_line_removed"] += 1
                return m.group(1)
            seen.add(y)
            return m.group(0)
        return RLM_HELPER_SHOW.sub(repl, out)
    return wrapped


VARIANTS = {
    # id: (disable stage names, strip start-of-line RLM helper, extra wrapper for hoist_marks)
    "full": ((), False, None),
    "no-hoist": (("hoist_marks",), False, None),
    "no-rlm": ((), True, None),
    "no-hoist-no-rlm": (("hoist_marks",), True, None),
    "no-join": (("join_lines",), False, None),
    "no-gaps": (("close_gaps",), False, None),
    "no-direction": (("direction_marks",), False, None),
    "no-sep": ((), False, make_no_sep),
    "rlm-wj": ((), False, make_rlm_as("\u200b")),
    "rlm-alm": ((), False, make_rlm_as("\u061c")),
    "rlm-lrm": ((), False, make_rlm_as("\u200e")),
    "rlm-width": ((), False, make_rlm_width(250.0)),
    "rlm-page-one": ((), False, make_rlm_page_one),
    "rlm-line-one": ((), False, make_rlm_line_one),
}


def build_one(raw: str, dst: str, disable, no_rlm: bool, wrapper=None) -> dict:
    identity = lambda data, fontmap, st_of, stats: data          # noqa: E731
    # Snapshot the production functions FIRST: a variant that stacks two levers must restore what the module
    # had before the variant, not what the first lever left behind (a restore-order bug measured in this
    # harness's first run: the three variants after `no-hoist-no-rlm` silently ran with hoisting disabled).
    originals = {n: getattr(F, n) for n in ("hoist_marks", "close_gaps", "direction_marks", "join_lines")}
    try:
        for name in disable:
            setattr(F, name, strip_vm if name == "hoist_marks" else identity)
        if "hoist_marks" not in disable:
            base = originals["hoist_marks"]
            if no_rlm:
                # stacked with `no-hoist` the helper is never created, so there is nothing to remove;
                # wrapping the production hoister here would run the hoisting this variant disables
                base = make_no_rlm(base)
            if wrapper is not None:
                base = wrapper(base)
            F.hoist_marks = base
        stats = F.process(raw, dst, strict_widths=True)          # build.py uses strict_widths=True
    finally:
        for name, fn in originals.items():
            setattr(F, name, fn)
    return dict(stats)


def page_hashes(path: str, dpi: int = 150) -> list:
    doc = fitz.open(path)
    out = []
    for page in doc:
        pix = page.get_pixmap(dpi=dpi, alpha=False)
        out.append(hashlib.sha256(pix.samples).hexdigest())
    doc.close()
    return out


def sha(path: str) -> str:
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def page_count(path: str) -> int:
    with pikepdf.open(path) as pdf:
        return len(pdf.pages)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(HERE, "run"))
    ap.add_argument("--html", default=os.path.join(HERE, "source.html"))
    ap.add_argument("--raw", help="use this Chrome-produced PDF instead of printing --html again")
    ap.add_argument("--only", help="comma-separated variant ids to build (default: all)")
    ap.add_argument("--merge", action="store_true", help="merge into an existing build.json instead of replacing it")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    source = args.html
    if not args.raw and not os.path.exists(source):
        raise SystemExit(f"{source} is missing — run experiments/diacritics/make_source.py first")

    selected = list(VARIANTS)
    if args.only:
        selected = [s.strip() for s in args.only.split(",") if s.strip()]
        unknown = [s for s in selected if s not in VARIANTS]
        if unknown:
            raise SystemExit(f"unknown variant(s): {unknown}")

    raw = os.path.join(args.out, "raw.pdf")
    if args.raw:
        import shutil
        shutil.copyfile(args.raw, raw)
    else:
        print_raw(os.path.abspath(source), raw)
    base_pixels = page_hashes(raw)
    result = {
        "chrome": {"path": os.path.basename(chrome_bin()), "version": chrome_pin.CHROME_VERSION},
        "fixture": ({"raw_pdf": os.path.abspath(args.raw), "sha256": sha(raw)} if args.raw
                    else {"source_html": os.path.relpath(source, ROOT), "sha256": sha(source)}),
        "variants": {"raw": {"pdf": os.path.relpath(raw, HERE), "sha256": sha(raw),
                             "pages": page_count(raw), "pixels": "baseline"}},
    }
    build_json = os.path.join(args.out, "build.json")
    if args.merge and os.path.exists(build_json):
        old = json.load(open(build_json))
        old["variants"].update(result["variants"])
        result = {"chrome": result["chrome"], "fixture": result["fixture"], "variants": old["variants"]}
    print(f"raw: {result['variants']['raw']['pages']} pages, {len(base_pixels)} pixel hashes")

    for name in selected:
        disable, no_rlm, wrapper = VARIANTS[name]
        dst = os.path.join(args.out, f"{name}.pdf")
        stats = build_one(raw, dst, disable, no_rlm, wrapper)
        pix = page_hashes(dst)
        same = sum(a == b for a, b in zip(pix, base_pixels))
        rec = {"pdf": os.path.relpath(dst, HERE), "sha256": sha(dst), "pages": page_count(dst),
               "stats": stats, "pixel_same_pages": same, "pixel_pages": len(base_pixels),
               "pixels": "SAME" if same == len(pix) == len(base_pixels) else "DIFF",
               "disabled": list(disable), "no_rlm": no_rlm}
        if name == "no-sep" and stats.get("sep_removed", 0) == 0:
            stats["void"] = "sep_removed=0 — the separator was not exercised; this variant proves nothing"
        if name == "no-rlm":
            removed, start = stats.get("rlm_start_removed", 0), stats.get("rlm_line_start", 0)
            if start <= 0:
                raise SystemExit("no-rlm: the fixture inserted no start-of-word helper — the ablation was "
                                 "never exercised, so this variant proves nothing")
            if removed != start:
                raise SystemExit(f"no-rlm removed {removed} of {start} helpers — the ablation is incomplete")
        if name in ("no-rlm", "no-hoist-no-rlm"):
            rec["rlm_start_removed"] = stats.get("rlm_start_removed", 0)
        result["variants"][name] = rec
        print(f"{name:18s} pages={rec['pages']} pixels={rec['pixels']} ({same}/{len(base_pixels)}) "
              f"hoisted={stats.get('marks_hoisted', 0)} rlm-start={stats.get('rlm_line_start', 0)} "
              f"removed={stats.get('rlm_start_removed', 0)}")

    tmp = os.path.join(args.out, "build.json.tmp")
    json.dump(result, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, os.path.join(args.out, "build.json"))
    print("wrote", os.path.join(args.out, "build.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
