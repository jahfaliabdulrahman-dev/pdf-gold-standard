"""One hash for a text layer: per page, the content-stream bytes and every font's `/ToUnicode`.

The whole PDF is NOT byte-identical between two builds either — pikepdf reassigns object numbers — so
the invariant that matters is the layer, not the file: the bytes that decide what a reader copies.
`test_fix_text_layer_parity.py` compares the four shipped documents with it; `test_invoice_layer_seal.py`
pins one tailed invoice with it (P-1: the `mark_cid` allocation order is written into these bytes).
"""
import hashlib

import pikepdf


def layer_hash(path: str) -> str:
    h = hashlib.sha256()
    with pikepdf.open(path) as pdf:
        h.update(f"pages:{len(pdf.pages)}\n".encode())
        for pi, page in enumerate(pdf.pages, 1):
            contents = page.obj.get("/Contents")
            if contents is None:
                data = b""
            elif isinstance(contents, pikepdf.Array):
                data = b"".join(s.read_bytes() for s in contents)
            else:
                data = contents.read_bytes()
            h.update(f"page:{pi}:content:".encode())
            h.update(hashlib.sha256(data).digest())
            # `Page.resources` follows `/Resources` inheritance; a raw `page.obj.get("/Resources")`
            # would see page-local keys only, and an inherited dictionary would silently degrade the
            # hash to content streams while still "passing".
            res = pikepdf.Page(page).resources or {}
            fonts = {str(k): (f.get("/ToUnicode").read_bytes() if f.get("/ToUnicode") is not None else b"")
                     for k, f in (res.get("/Font") or {}).items()}
            for k in sorted(fonts):
                h.update(f"page:{pi}:font:{k}:".encode())
                h.update(hashlib.sha256(fonts[k]).digest())
    return h.hexdigest()
