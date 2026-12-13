"""Correlate every structure /ActualText Span with the marked content it replaces.

Prints, per span: page, MCID, role chain, the painted glyph text (raw), the /ActualText value, whether the
raw text is the visual (reversed) reading, and content-stream features inside that MCID (nested
/ReversedChars blocks, /ActualText blocks, text-show operators, BT/ET pairs).
"""
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.getcwd())

import pikepdf

import page_text
import structure_repair


def content_features(page):
    """{mcid: {'rev': n, 'actual': n, 'shows': n, 'bt': n, 'actual_texts': [...]}}"""
    feats = defaultdict(lambda: {"rev": 0, "actual": 0, "shows": 0, "bt": 0, "actual_texts": []})
    stack = [{"mcid": None}]
    for operands, operator in pikepdf.parse_content_stream(page):
        op = str(operator)
        if op == "BDC":
            parent = stack[-1]
            entry = {"mcid": parent["mcid"]}
            tag = str(operands[0]) if operands else ""
            props = operands[1] if len(operands) > 1 else None
            if props is not None and hasattr(props, "get"):
                if "/MCID" in props:
                    entry["mcid"] = int(props["/MCID"])
                if "/ActualText" in props and entry["mcid"] is not None:
                    feats[entry["mcid"]]["actual"] += 1
                    feats[entry["mcid"]]["actual_texts"].append(str(props["/ActualText"]))
            if tag == "/ReversedChars" and entry["mcid"] is not None:
                feats[entry["mcid"]]["rev"] += 1
            stack.append(entry)
        elif op == "BMC":
            parent = stack[-1]
            entry = {"mcid": parent["mcid"]}
            if str(operands[0]) == "/ReversedChars" and entry["mcid"] is not None:
                feats[entry["mcid"]]["rev"] += 1
            stack.append(entry)
        elif op == "EMC":
            if len(stack) > 1:
                stack.pop()
        elif op in ("Tj", "TJ"):
            mcid = stack[-1]["mcid"]
            if mcid is not None:
                feats[mcid]["shows"] += 1
        elif op == "BT":
            mcid = stack[-1]["mcid"]
            if mcid is not None:
                feats[mcid]["bt"] += 1
    return feats


def spans(pdf):
    st = pdf.Root["/StructTreeRoot"]
    page_of = structure_repair.page_index(pdf)
    rows = []

    def rec(node, page, chain):
        if isinstance(node, pikepdf.Array):
            for kid in node:
                rec(kid, page, chain)
            return
        if not isinstance(node, pikepdf.Dictionary):
            return
        if "/Pg" in node:
            try:
                page = page_of.get(node["/Pg"].objgen, page)
            except Exception:
                pass
        role = str(node.get("/S", ""))
        k = node.get("/K")
        at = node.get("/ActualText")
        if at is not None:
            pairs = []
            if isinstance(k, int):
                pairs = [int(k)]
            elif isinstance(k, pikepdf.Dictionary) and "/MCID" in k:
                pairs = [int(k.MCID)]
            elif isinstance(k, pikepdf.Array):
                pairs = [int(x) for x in k if isinstance(x, int)]
            for mcid in pairs:
                rows.append((page, mcid, role, str(at), "/".join(chain[-3:])))
        rec(k, page, chain + [role or "?"])

    rec(st.get("/K"), None, [])
    return rows


def main(path):
    pdf = pikepdf.open(path)
    texts = page_text.read_pages(pdf)[2]
    feats = {pi: content_features(page) for pi, page in enumerate(pdf.pages)}
    rows = sorted(spans(pdf), key=lambda r: (r[0] if r[0] is not None else -1, r[1]))
    print(f"{'page':>4} {'mcid':>4} {'rev':>3} {'at':>3} {'show':>4} {'bt':>3} {'raw':>4} {'act':>4} chain")
    for page, mcid, role, at, chain in rows:
        raw = texts.get(page, {}).get(mcid, "")
        f = feats.get(page, {}).get(mcid, {})
        rev_ok = raw.strip() == at.strip()[::-1]
        print(f"{page + 1 if page is not None else -1:>4} {mcid:>4} {f.get('rev', 0):>3} {f.get('actual', 0):>3} "
              f"{f.get('shows', 0):>4} {f.get('bt', 0):>3} {len(raw):>4} {len(at):>4} {chain}"
              f"{'  REVERSED-EQ' if rev_ok else ''}")
        if page is not None and page + 1 in (2, 10):
            print(f"      actual={at[:70]!r}")
            print(f"      raw   ={raw[:70]!r}")


if __name__ == "__main__":
    main(sys.argv[1])
