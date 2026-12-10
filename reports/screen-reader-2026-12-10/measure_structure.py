#!/usr/bin/env python3
"""The tagged structure of a built PDF, measured against the content stream — baseline for CONTRACT.md.

Usage: python3 reports/screen-reader-2026-12-10/measure_structure.py guide-v2-ar.pdf [--json out.json]

Measures, per page and for the whole document:

  * every MCID in the content stream, and every MCID the structure tree references (missing / duplicated),
  * the role of every structure element (the counter the contract quotes),
  * /ActualText and /Alt on STRUCTURE elements (not on marked content),
  * /ActualText on marked-content sequences (the mark layer's own copies),
  * adjacent inversions between the depth-first structure order and the content-stream draw order — the
    metric `draw-order` is defined on,
  * running headers that are real content: the text of each MCID is decoded with the font's own ToUnicode
    (the same reader the writer uses) and searched for a heading needle.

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


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_pages(pdf):
    """Draw order of MCIDs per page, from the content stream itself."""
    draw = {}
    for page_no, page in enumerate(pdf.pages):
        order = []
        for operands, operator in pikepdf.parse_content_stream(page):
            if str(operator) != "BDC" or len(operands) < 2:
                continue
            try:
                if "/MCID" in operands[1]:
                    order.append(int(operands[1]["/MCID"]))
            except Exception:
                pass
        draw[page_no] = order
    return draw


def read_tree(pdf):
    """Depth-first structure order: [(page, mcid, role, depth)], with the leaf counter and role counter."""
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
            actual.append({"page": page, "role": role, "text": str(node.ActualText)[:120]})
        if "/Alt" in node:
            alts.append({"page": page, "role": role, "text": str(node.Alt)[:120]})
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
    """{mcid: text} for one page, decoded through the font's own ToUnicode with the writer's reader."""
    from fix_text_layer import FontState
    page = pdf.pages[page_no - 1]
    resources = page.obj.Resources.Font
    states = {}

    def state(name):
        font = resources[name]
        key = font.objgen
        if key not in states:
            states[key] = FontState(font)
        return states[key]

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
            except Exception:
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
    return dict(texts)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("pdf")
    parser.add_argument("--json")
    args = parser.parse_args()
    pdf = pikepdf.open(args.pdf)
    draw = read_pages(pdf)
    leaves, roles, actual, alts = read_tree(pdf)

    referenced = Counter((page, mcid) for page, mcid, _role, _depth in leaves)
    missing = []
    duplicated = []
    for page, order in draw.items():
        for mcid in order:
            if (page, mcid) not in referenced:
                missing.append({"page": page + 1, "mcid": mcid})
        for mcid in set(order):
            if order.count(mcid) > 1:
                duplicated.append({"page": page + 1, "mcid": mcid, "shown": order.count(mcid)})
        for (p, mcid), count in referenced.items():
            if p == page and mcid not in order:
                missing.append({"page": page + 1, "mcid": mcid, "why": "referenced but not drawn"})
            if p == page and count > 1:
                duplicated.append({"page": page + 1, "mcid": mcid, "references": count})

    by_page = defaultdict(list)
    for page, mcid, role, _depth in leaves:
        if page is not None:
            by_page[page].append((mcid, role))
    position = {page: {mcid: i for i, mcid in enumerate(order)} for page, order in draw.items()}
    inversions = []
    for page, sequence in by_page.items():
        for index, (a, b) in enumerate(zip(sequence, sequence[1:])):
            pa = position.get(page, {}).get(a[0], 10 ** 9)
            pb = position.get(page, {}).get(b[0], 10 ** 9)
            if pa > pb:
                inversions.append({
                    "page": page + 1,
                    "index": index,
                    "before": {"mcid": a[0], "role": a[1], "draw": pa},
                    "after": {"mcid": b[0], "role": b[1], "draw": pb},
                })

    headers = []
    for page_no in range(1, len(pdf.pages) + 1):
        try:
            texts = decode_mcid_text(pdf, page_no)
        except Exception as exc:                       # a font the writer's reader refuses: report, don't guess
            headers.append({"page": page_no, "error": "%s: %s" % (type(exc).__name__, exc)})
            continue
        for mcid, text in texts.items():
            reversed_text = text[::-1]
            if any(needle in text or needle in reversed_text for needle in HEADER_NEEDLES):
                headers.append({"page": page_no, "mcid": mcid, "text": text[:80]})

    result = {
        "pdf": os.path.basename(args.pdf),
        "pdf_sha256": sha256(args.pdf),
        "pages": len(pdf.pages),
        "mcids_drawn": sum(len(order) for order in draw.values()),
        "mcids_referenced": len(leaves),
        "missing": missing,
        "duplicated": duplicated,
        "roles": dict(roles.most_common()),
        "structure_actualtext": actual,
        "structure_alt": alts,
        "marked_content_actualtext": marked_actual_text(pdf),
        "inversions": inversions,
        "inversion_count": len(inversions),
        "headers_as_content": headers,
    }
    payload = json.dumps(result, ensure_ascii=False, indent=2)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as handle:
            handle.write(payload + "\n")
        print("pages=%d mcids=%d referenced=%d missing=%d duplicated=%d inversions=%d"
              % (result["pages"], result["mcids_drawn"], result["mcids_referenced"], len(missing),
                 len(duplicated), len(inversions)))
        print("roles:", dict(roles.most_common()))
        print("structure ActualText=%d Alt=%d; marked-content ActualText=%d"
              % (len(actual), len(alts), len(result["marked_content_actualtext"])))
        print("headers as content:", [(h.get("page"), h.get("mcid")) for h in headers if "mcid" in h])
    else:
        print(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
