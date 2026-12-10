#!/usr/bin/env python3
"""The tagged structure of a built PDF, measured against the content stream — baseline for CONTRACT.md.

Usage: python3 reports/screen-reader-2026-12-10/measure_structure.py guide-v2-ar.pdf [--json out.json]

Measures, per page and for the whole document:

  * every MCID in the content stream, and every MCID the structure tree references (missing / duplicated),
  * the role of every structure element (the counter the contract quotes),
  * /ActualText and /Alt on STRUCTURE elements (not on marked content),
  * /ActualText on marked-content sequences (the mark layer's own copies),
  * adjacent inversions between the depth-first structure order and the content-stream draw order — the
    metric `draw-order` is defined on. A pair with an unpositioned side is NOT an inversion: it is a
    `missing` entry, so the count cannot stay flat while the damage grows,
  * running headers that are real content: MCIDs whose text carries both a section needle and the middle
    dot «·» (the running form). A bare «القسم الأول» is a chapter title — a heading, not a running header —
    and is reported apart so the two are never added together.

No judgement: a zero here is a reading, not a pass. `at-read` (stage 1) turns the sequence comparison into a
gate; this script only reports what is there today.
"""
import argparse
import hashlib
import json
import os
import sys
from collections import Counter, defaultdict

import pikepdf

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, PROJ)
sys.path.insert(0, os.path.join(PROJ, "scripts"))

HEADER_NEEDLES = ("القسم", "الفصل", "الباب")
RUNNING_SEPARATOR = "\u00b7"          # the middle dot the running header prints between section and title


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def repo_state():
    """The tool that produced the reading, by hash — a number measured by an unnamed build is not reproducible."""
    return {"tool_sha256": sha256(os.path.abspath(__file__))}


def read_pages(pdf):
    """(draw order of MCIDs, MCIDs that carry text) per page, from the content stream itself.

    A reader that walks the drawing order speaks only what carries text: a background or a rule has no
    word to say. The primary `draw-order` metric is therefore computed on the text-bearing subsequence;
    the all-MCID count is kept beside it so the difference is visible.
    """
    draw = {}
    spoken = {}
    for page_no, page in enumerate(pdf.pages):
        order = []
        with_text = set()
        stack = [None]
        for operands, operator in pikepdf.parse_content_stream(page):
            op = str(operator)
            if op == "BDC":
                mcid = stack[-1]
                try:
                    if len(operands) > 1 and "/MCID" in operands[1]:
                        mcid = int(operands[1]["/MCID"])
                        order.append(mcid)
                except Exception:
                    pass
                stack.append(mcid)
            elif op == "BMC":
                stack.append(stack[-1])
            elif op == "EMC":
                if len(stack) > 1:
                    stack.pop()
            elif op in ("Tj", "TJ") and stack[-1] is not None:
                with_text.add(stack[-1])
        draw[page_no] = order
        spoken[page_no] = with_text
    return draw, spoken


def read_tree(pdf):
    """Depth-first structure order: [(page, mcid, role, depth)], with the role counter and the alt/actual text."""
    pages = list(pdf.pages)
    page_index = {page.obj.objgen: i for i, page in enumerate(pages)}
    leaves, roles, actual, alts = [], Counter(), [], []
    root = pdf.Root.StructTreeRoot

    def walk(node, page, depth=0, role=None):
        if isinstance(node, pikepdf.Array):
            for child in node:
                walk(child, page, depth, role)
            return
        if isinstance(node, int):
            leaves.append((page, int(node), role, depth))
            return
        if not isinstance(node, pikepdf.Dictionary):
            return
        if "/Pg" in node:
            try:
                page = page_index.get(node["/Pg"].objgen, page)
            except Exception:
                pass
        kind = str(node.get("/Type", ""))
        if kind == "/MCR":
            if "/MCID" in node:
                leaves.append((page, int(node.MCID), role, depth))
            return
        if kind == "/OBJR":
            return
        role = str(node["/S"]) if "/S" in node else role
        if role:
            roles[role] += 1
        if "/ActualText" in node:
            actual.append({"page": (page + 1) if page is not None else None, "role": role,
                           "text": str(node.ActualText)[:120]})
        if "/Alt" in node:
            alts.append({"page": (page + 1) if page is not None else None, "role": role,
                         "text": str(node.Alt)[:120]})
        if "/MCID" in node:
            leaves.append((page, int(node.MCID), role, depth))
        if "/K" in node:
            walk(node["/K"], page, depth + 1, role)

    walk(root["/K"], None)
    return leaves, roles, actual, alts


def marked_actual_text(pdf):
    """Every /ActualText on a marked-content sequence, with its page and value."""
    found = []
    for page_no, page in enumerate(pdf.pages, 1):
        for operands, operator in pikepdf.parse_content_stream(page):
            if str(operator) != "BDC" or len(operands) < 2:
                continue
            try:
                if "/ActualText" in operands[1]:
                    found.append({"page": page_no, "text": str(operands[1]["/ActualText"])[:60]})
            except Exception:
                pass
    return found


def decode_mcid_text(pdf, page_no):
    """({mcid: text}, [decode errors]) for one page, through the font's own ToUnicode with the writer's reader."""
    from fix_text_layer import FontState
    page = pdf.pages[page_no - 1]
    resources = page.obj.Resources.Font
    states = {}
    errors = []

    def state(name):
        font = resources[name]
        key = font.objgen
        if key not in states:
            try:
                states[key] = FontState(font)
            except Exception as exc:
                states[key] = exc
        cached = states[key]
        if isinstance(cached, Exception):
            raise cached
        return cached

    current = None
    stack = [(None, "root")]
    texts = defaultdict(str)
    for operands, operator in pikepdf.parse_content_stream(page):
        op = str(operator)
        if op == "Tf":
            current = str(operands[0])
        elif op == "BDC":
            mcid, kind = stack[-1]
            try:
                if len(operands) > 1 and "/MCID" in operands[1]:
                    mcid = int(operands[1]["/MCID"])
            except Exception:
                pass
            stack.append((mcid, str(operands[0])))
        elif op == "BMC":
            mcid, kind = stack[-1]
            stack.append((mcid, str(operands[0]) if operands else kind))
        elif op == "EMC":
            if len(stack) > 1:
                stack.pop()
        elif op in ("Tj", "TJ"):
            mcid, kind = stack[-1]
            if mcid is None or current is None:
                continue
            try:
                font = state(current)
            except Exception as exc:                   # a dead decoder is reported, never a silent empty page
                errors.append({"page": page_no, "font": current, "error": "%s: %s" % (type(exc).__name__, exc)})
                continue

            def decode(value):
                hexed = bytes(value).hex()
                return "".join(font.old.get(int(hexed[i:i + 4], 16), "")
                               for i in range(0, len(hexed), 4))

            if op == "Tj":
                texts[mcid] += decode(operands[0])
            else:
                for element in operands[0]:
                    if isinstance(element, (bytes, pikepdf.String)):
                        texts[mcid] += decode(element)
    return dict(texts), errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("pdf")
    parser.add_argument("--json")
    args = parser.parse_args()
    pdf = pikepdf.open(args.pdf)
    root = pdf.Root.get("/StructTreeRoot")
    if root is None or "/K" not in root:
        print("measure_structure: %s has no tagged structure (StructTreeRoot/K): refusing to report a zero"
              % os.path.basename(args.pdf), file=sys.stderr)
        return 2
    draw, spoken = read_pages(pdf)
    leaves, roles, actual, alts = read_tree(pdf)

    drawn_pairs = Counter((page, mcid) for page, order in draw.items() for mcid in order)
    referenced = Counter((page, mcid) for page, mcid, _role, _depth in leaves)
    missing = []
    for (page, mcid) in sorted(drawn_pairs, key=lambda pair: (pair[0], pair[1])):
        if (page, mcid) not in referenced:
            missing.append({"page": page + 1, "mcid": mcid, "why": "drawn but not referenced"})
    for (page, mcid) in sorted(referenced, key=lambda pair: (pair[0] is None, pair[0], pair[1])):
        if (page, mcid) not in drawn_pairs:
            missing.append({"page": (page + 1) if page is not None else None, "mcid": mcid,
                            "why": "referenced but not drawn"})
    duplicated = []
    for (page, mcid), count in drawn_pairs.items():
        if count > 1:
            duplicated.append({"page": page + 1, "mcid": mcid, "drawn": count})
    for (page, mcid), count in referenced.items():
        if count > 1:
            duplicated.append({"page": (page + 1) if page is not None else None, "mcid": mcid, "referenced": count})

    by_page = defaultdict(list)
    for page, mcid, role, _depth in leaves:
        if page is not None:
            by_page[page].append((mcid, role))
    position = {page: {mcid: i for i, mcid in enumerate(order)} for page, order in draw.items()}

    def order_problems(keep):
        """Adjacent inversions on a subsequence of the structure order; unpositioned pairs are not order."""
        found, unpositioned = [], 0
        for page, sequence in by_page.items():
            sequence = [item for item in sequence if keep(page, item[0])]
            for index, (a, b) in enumerate(zip(sequence, sequence[1:])):
                pos_a = position.get(page, {}).get(a[0])
                pos_b = position.get(page, {}).get(b[0])
                if pos_a is None or pos_b is None:
                    unpositioned += 1            # already a `missing` entry; not an order verdict
                    continue
                if pos_a > pos_b:
                    found.append({
                        "page": page + 1,
                        "index": index,
                        "before": {"mcid": a[0], "role": a[1], "draw": pos_a},
                        "after": {"mcid": b[0], "role": b[1], "draw": pos_b},
                    })
        return found, unpositioned

    inversions, unpositioned_pairs = order_problems(lambda page, mcid: mcid in spoken.get(page, ()))
    inversions_all, unpositioned_all = order_problems(lambda page, mcid: True)
    mcids_with_text = sum(len(items) for items in spoken.values())

    running, chapters, decode_errors = [], [], []
    for page_no in range(1, len(pdf.pages) + 1):
        texts, errors = decode_mcid_text(pdf, page_no)
        decode_errors += errors
        for mcid, text in texts.items():
            reversed_text = text[::-1]
            if not any(needle in text or needle in reversed_text for needle in HEADER_NEEDLES):
                continue
            row = {"page": page_no, "mcid": mcid, "text": text[:80]}
            if RUNNING_SEPARATOR in text or RUNNING_SEPARATOR in reversed_text:
                running.append(row)
            else:
                chapters.append(row)

    mcids_drawn = sum(len(order) for order in draw.values())
    result = {
        "pdf": os.path.basename(args.pdf),
        "pdf_sha256": sha256(args.pdf),
        "repo": repo_state(),
        "pages": len(pdf.pages),
        "mcids_drawn": mcids_drawn,
        "mcids_referenced": len(leaves),
        "missing": missing,
        "duplicated": duplicated,
        "roles": dict(roles.most_common()),
        "structure_actualtext": actual,
        "structure_alt": alts,
        "marked_content_actualtext": marked_actual_text(pdf),
        "decode_errors": decode_errors,
        "inversions": inversions,
        "inversion_count": len(inversions),
        "unpositioned_pairs": unpositioned_pairs,
        "inversions_all_mcids": inversions_all,
        "inversion_count_all_mcids": len(inversions_all),
        "unpositioned_pairs_all_mcids": unpositioned_all,
        "mcids_with_text": mcids_with_text,
        "mcids_without_text": mcids_drawn - mcids_with_text,
        "headers_as_content": running,
        "chapter_titles_as_content": chapters,
    }
    payload = json.dumps(result, ensure_ascii=False, indent=2)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as handle:
            handle.write(payload + "\n")
        print("pages=%d mcids=%d referenced=%d missing=%d duplicated=%d inversions=%d unpositioned=%d"
              % (result["pages"], result["mcids_drawn"], result["mcids_referenced"], len(missing),
                 len(duplicated), len(inversions), unpositioned_pairs))
        print("draw-order: text-bearing=%d (primary) · all-mcids=%d · MCIDs with text=%d/%d"
              % (len(inversions), len(inversions_all), mcids_with_text, mcids_drawn))
        print("roles:", dict(roles.most_common()))
        print("structure ActualText=%d Alt=%d; marked-content ActualText=%d; decode_errors=%d"
              % (len(actual), len(alts), len(result["marked_content_actualtext"]), len(decode_errors)))
        print("running headers as content:", [(h["page"], h["mcid"]) for h in running])
        print("chapter titles as content:", [(h["page"], h["mcid"]) for h in chapters])
    else:
        print(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
