import sys

import pikepdf

pdf = pikepdf.open(sys.argv[1])
seen = set()


def summarize(kid):
    if isinstance(kid, int):
        return str(kid)
    if isinstance(kid, pikepdf.Dictionary):
        if "/S" in kid:
            return "%s#%s" % (kid.get("/S"), kid.objgen)
        if "/MCID" in kid:
            return "MCR(%s)#%s" % (kid.MCID, kid.objgen)
        return "dict#%s" % (kid.objgen,)
    if isinstance(kid, pikepdf.Array):
        return "[%s]" % ", ".join(summarize(x) for x in kid)
    return str(kid)


def walk(node, depth=0):
    if isinstance(node, pikepdf.Array):
        for child in node:
            walk(child, depth)
        return
    if not isinstance(node, pikepdf.Dictionary):
        return
    if node.objgen in seen:
        return
    seen.add(node.objgen)
    role = str(node.get("/S", "")) or str(node.get("/Type", ""))
    kids = node.get("/K")
    print("  " * depth, role, "obj", node.objgen, "K=", summarize(kids) if kids is not None else "-")
    if kids is not None:
        walk(kids, depth + 1)


walk(pdf.Root.StructTreeRoot["/K"])
