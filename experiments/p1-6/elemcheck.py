"""For every geometry candidate, resolve the *structure element* of each line (Chrome's own ParentTree)
and decide whether the two lines are fragments of ONE source block (a real wrap) or two different blocks
(an element boundary, where the source has no space).

Run: .venv/bin/python experiments/p1-6/elemcheck.py <raw.pdf> [<raw.pdf> ...]
"""
import sys
sys.path.insert(0, "scripts")
sys.path.insert(0, ".")
sys.path.insert(0, "experiments/p1-6")
import pikepdf
import fix_text_layer as F
import genrule as G

TEXT_BLOCK = {"/P", "/TD", "/TH", "/LI", "/LBody", "/Caption",
              "/H1", "/H2", "/H3", "/H4", "/H5", "/H6", "/Span", "/Quote", "/Note", "/BibEntry"}


def parent_table(pdf):
    root = pdf.Root.get("/StructTreeRoot")
    if root is None:
        return {}
    pt = root.get("/ParentTree")
    nums = pt.get("/Nums") if pt is not None else None
    if nums is None:
        return {}
    return {int(nums[i]): nums[i + 1] for i in range(0, len(nums), 2)}


def element_for(page, mcid, table):
    sp = page.obj.get("/StructParents")
    if sp is None:
        return None
    arr = table.get(int(sp))
    if arr is None:
        return None
    try:
        item = arr[mcid]
    except Exception:
        return None
    items = item if isinstance(item, pikepdf.Array) else [item]
    for it in items:
        if isinstance(it, pikepdf.Dictionary):
            p = it.get("/P")
            if isinstance(p, pikepdf.Dictionary):
                return p
    return None


def ancestors(el):
    out = []
    while isinstance(el, pikepdf.Dictionary):
        out.append((el.objgen, str(el.get("/S"))))
        el = el.get("/P")
    return out


def same_block(a, b):
    """The deepest common ancestor of the two structure elements, and whether it is a text block."""
    ca, cb = ancestors(a), ancestors(b)
    if ca and cb and ca[0][0] == cb[0][0]:
        return True, ca[0][1]
    common = None
    for x, y in zip(reversed(ca), reversed(cb)):
        if x[0] != y[0]:
            break
        common = x
    return bool(common and common[1] in TEXT_BLOCK), (common[1] if common else None)


def main():
    for path in sys.argv[1:]:
        pdf = pikepdf.open(path)
        table = parent_table(pdf)
        total = ok = rej = unres = 0
        rejected = []
        for pi, pg in enumerate(pdf.pages):
            data = ([pg.Contents] if isinstance(pg.Contents, pikepdf.Stream) else list(pg.Contents))[0].read_bytes()
            sp = G.mcid_spans(data)
            states = F.FontStates()
            fm = {str(k): v for k, v in pg.Resources.get("/Font", {}).items()}
            gl = F.stream_glyphs(data, fm, states)
            for s in G.candidates(gl):
                total += 1
                m1 = sorted(G.mcids_at(sp, s["run"][0][4]))
                m2 = sorted(G.mcids_at(sp, s["next"][1][0][4]))
                e1 = element_for(pg, m1[0], table) if m1 else None
                e2 = element_for(pg, m2[0], table) if m2 else None
                if e1 is None or e2 is None:
                    unres += 1
                    continue
                same, role = same_block(e1, e2)
                if same:
                    ok += 1
                else:
                    rej += 1
                    if len(rejected) < 12:
                        rejected.append((pi + 1, round(s["y"], 0), s["last_word"], role,
                                         str(e1.get("/S")), str(e2.get("/S"))))
        print(f"{path}: sites {total} | same block {ok} | element boundary {rej} | unresolved {unres}")
        for r in rejected:
            print("   ", r)


if __name__ == "__main__":
    main()
