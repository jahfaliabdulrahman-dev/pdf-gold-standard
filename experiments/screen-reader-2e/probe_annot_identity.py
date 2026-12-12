"""List annotation identity across pages: objgen -> pages, plus /P and /StructParent."""
import sys
import pikepdf


def main(path):
    pdf = pikepdf.open(path)
    seen = {}
    for pi, page in enumerate(pdf.pages):
        for a in page.obj.get("/Annots", []):
            key = a.objgen
            seen.setdefault(key, {"pages": [], "subtype": str(a.get("/Subtype")),
                                  "p": None, "sp": None, "rect": None})
            seen[key]["pages"].append(pi + 1)
            seen[key]["p"] = None if "/P" not in a else (a["/P"].objgen if hasattr(a["/P"], "objgen") else "direct")
            seen[key]["sp"] = None if "/StructParent" not in a else int(a["/StructParent"])
            seen[key]["rect"] = [float(v) for v in a.get("/Rect", [])]
    shared = {k: v for k, v in seen.items() if len(v["pages"]) > 1}
    print(f"{path}: {len(seen)} distinct annots, {sum(len(v['pages']) for v in seen.values())} page-references, "
          f"{len(shared)} shared")
    for k, v in sorted(shared.items(), key=lambda kv: -len(kv[1]["pages"]))[:10]:
        print(f"  {k}: {v['subtype']} pages {v['pages'][0]}..{v['pages'][-1]} ({len(v['pages'])}), "
              f"/P={v['p']} /StructParent={v['sp']} rect={v['rect']}")
    lacking_p = [k for k, v in seen.items() if v["p"] is None]
    print(f"  annots without /P: {len(lacking_p)}")
    # Page -> StructParents and top of page identity for page 4..5
    for pi in range(min(5, len(pdf.pages))):
        page = pdf.pages[pi]
        annots = page.obj.get("/Annots", [])
        print(f"  p{pi+1}: /StructParents={page.obj.get('/StructParents')} annots={len(annots)}")


if __name__ == "__main__":
    main(sys.argv[1])
