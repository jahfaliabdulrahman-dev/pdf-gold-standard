import sys

sys.path.insert(0, "scripts")
sys.path.insert(0, ".")
import pikepdf

import page_text
import screen_reader as sr

pdf = pikepdf.open(sys.argv[1])
_draw, spoken, _texts, _art = page_text.read_pages(pdf)
bad = sr.text_without_semantic(pdf, spoken)
want = {(row["page"] - 1, row["mcid"]) for row in bad}
print("bad", len(bad))


def kids_of(node):
    k = node.get("/K")
    if k is None:
        return []
    return list(k) if isinstance(k, pikepdf.Array) else [k]


def summary(kid):
    if isinstance(kid, int):
        return str(kid)
    if isinstance(kid, pikepdf.Dictionary):
        if "/S" in kid:
            return "%s#%s" % (kid.get("/S"), kid.objgen)
        if "/MCID" in kid:
            return "MCR(%s)" % kid.MCID
        return "dict#%s" % (kid.objgen,)
    return str(kid)


def mcids(node):
    out = set()
    if isinstance(node, int):
        out.add(node)
    elif isinstance(node, pikepdf.Dictionary):
        if "/MCID" in node:
            out.add(int(node.MCID))
        for kid in kids_of(node):
            out |= mcids(kid)
    elif isinstance(node, pikepdf.Array):
        for kid in node:
            out |= mcids(kid)
    return out


def walk(node, ancestor=None):
    if isinstance(node, pikepdf.Array):
        for kid in node:
            walk(kid, ancestor)
        return
    if not isinstance(node, pikepdf.Dictionary):
        return
    role = str(node.get("/S", ""))
    if role:
        kids = kids_of(node)
        for kid in kids:
            if mcids(kid) & {m for _p, m in want}:
                print("page-hint", sorted(mcids(kid) & {m for _p, m in want}),
                      "ancestor", role, node.objgen, "siblings", [summary(x) for x in kids])
        ancestor = node
    walk(node.get("/K"), ancestor)


walk(pdf.Root.StructTreeRoot["/K"])
