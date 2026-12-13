import sys

sys.path.insert(0, "scripts")
sys.path.insert(0, ".")
import pikepdf

import page_text
import screen_reader as sr

pdf = pikepdf.open(sys.argv[1])
_draw, spoken, _texts, _art = page_text.read_pages(pdf)
bad = sr.text_without_semantic(pdf, spoken)
print("text without semantic:", len(bad))
for row in bad:
    print(row["page"], row["mcid"], "chain", row["chain"])

print("\n-- ancestors and siblings around page 1 mc10-15 --")
pages = list(pdf.pages)
idx = {p.obj.objgen: i for i, p in enumerate(pages)}


def walk(node, parent=None, chain=()):
    if isinstance(node, pikepdf.Array):
        for child in node:
            walk(child, parent, chain)
        return
    if isinstance(node, pikepdf.Dictionary):
        role = str(node.get("/S", "")) or str(node.get("/Type", ""))
        if "/K" in node:
            kids = node["/K"]
            kids = list(kids) if isinstance(kids, pikepdf.Array) else [kids]
            for kid in kids:
                if isinstance(kid, int) and 10 <= kid <= 15 and role:
                    print("under", role, "child", kid, "chain", chain)
                elif isinstance(kid, pikepdf.Dictionary) and "/MCID" in kid and 10 <= int(kid.MCID) <= 15:
                    print("under", role, "child MCR", int(kid.MCID), "chain", chain)
        walk(node.get("/K"), node, chain + (role,))


walk(pdf.Root.StructTreeRoot["/K"])
