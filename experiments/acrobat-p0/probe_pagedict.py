"""Compare page-dictionary keys and resource kinds across all pages."""
import os
import sys

sys.path.insert(0, os.getcwd())

import pikepdf


def main(path):
    pdf = pikepdf.open(path)
    for i, page in enumerate(pdf.pages):
        d = page.obj
        keys = sorted(str(k) for k in d.keys())
        res = d.get("/Resources", {})
        rkeys = {str(k): len(v) if hasattr(v, "__len__") else 1 for k, v in res.items()}
        print(f"p{i+1:>2}: keys={keys} res={rkeys}")


if __name__ == "__main__":
    main(sys.argv[1])
