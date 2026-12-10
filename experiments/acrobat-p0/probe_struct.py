"""List every structure element that carries /ActualText, with its page, MCID and parent chain."""
import os
import sys

sys.path.insert(0, os.getcwd())

import pikepdf

import page_text
import structure_repair


def walk(pdf, texts, page_of):
    st = pdf.Root['/StructTreeRoot']
    rows = []

    def rec(node, page, chain):
        if isinstance(node, pikepdf.Array):
            for kid in node:
                rec(kid, page, chain)
            return
        if isinstance(node, pikepdf.Dictionary):
            if '/Pg' in node:
                try:
                    page = page_of.get(node['/Pg'].objgen, page)
                except Exception:
                    pass
            role = str(node.get('/S', ''))
            at = node.get('/ActualText')
            mcids = []
            k = node.get('/K')
            if isinstance(k, int):
                mcids = [(int(k), {})]
            elif isinstance(k, pikepdf.Dictionary) and '/MCID' in k:
                mcids = [(int(k.MCID), k)]
            elif isinstance(k, pikepdf.Array):
                for kid in k:
                    if isinstance(kid, int):
                        mcids.append((int(kid), {}))
                    elif isinstance(kid, pikepdf.Dictionary) and '/MCID' in kid:
                        mcids.append((int(kid.MCID), kid))
            if at is not None:
                for mcid, _ in mcids:
                    raw = texts.get(page, {}).get(mcid, '') if page is not None else ''
                    rows.append((page, mcid, role, str(at), raw[:80].replace('\n', ' '), '/'.join(chain[-3:])))
            rec(node.get('/K'), page, chain + [role or '?'])

    rec(st.get('/K'), None, [])
    return rows


def main(path):
    pdf = pikepdf.open(path)
    texts = page_text.read_pages(pdf)[2]
    page_of = structure_repair.page_index(pdf)
    rows = walk(pdf, texts, page_of)
    rows.sort(key=lambda r: (r[0] if r[0] is not None else -1, r[1]))
    for page, mcid, role, at, raw, chain in rows:
        if page is not None and page + 1 in (2, 10):
            print(f'p{page+1} mc{mcid} {role} chain={chain}')
            print(f'   actual={at[:100]!r}')
            print(f'   raw   ={raw!r}')


if __name__ == '__main__':
    main(sys.argv[1])
