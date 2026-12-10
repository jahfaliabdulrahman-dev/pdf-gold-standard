import sys

import pikepdf

sys.path.insert(0, "scripts")


def spans(path):
    pdf = pikepdf.open(path)
    found = []
    parents = []

    def walk(node, chain):
        if isinstance(node, pikepdf.Array):
            for child in node:
                walk(child, chain)
            return
        if not isinstance(node, pikepdf.Dictionary):
            return
        if "/S" in node:
            chain = chain + [str(node["/S"])]
        if "/ActualText" in node and str(node.get("/S", "")) == "/Span":
            pg = node.get("/Pg")
            mcid = None
            k = node.get("/K")
            if isinstance(k, pikepdf.Dictionary) and "/MCID" in k:
                mcid = int(k.MCID)
            found.append((pg.objgen if pg is not None else None, mcid, str(node.ActualText)))
            parents.append(chain[-2] if len(chain) > 1 else "?")
        walk(node.get("/K", []), chain)

    walk(pdf.Root.StructTreeRoot.get("/K", []), [])
    return found, parents


for path in ("/tmp/sr-clean-18ab3aa/guide-v2-ar.partial.pdf", "guide-v2-ar.partial.pdf"):
    found, parents = spans(path)
    print(path, "spans", len(found), "parents", sorted(set(parents)))
    print("  by parent", {p: parents.count(p) for p in sorted(set(parents))})
    print("  first", found[:3])
