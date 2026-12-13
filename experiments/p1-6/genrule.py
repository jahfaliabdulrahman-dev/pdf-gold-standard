"""Detector probe for the general line-end-space rule (P1-6).

Run:  .venv/bin/python experiments/p1-6/genrule.py <raw.pdf> [--variant A|B|none]
"""
import collections, re, sys
sys.path.insert(0, "scripts")
sys.path.insert(0, ".")
import fix_text_layer as F

# Break opportunities that do NOT consume a space in the source (UAX #14: HY, BA, SY, ZWSP/BOM/WJ):
# a line ending on one of these was broken inside a token, so no space may be added.
NO_SPACE_AFTER = {"-", "\u00ad", "\u2010", "\u2011", "\u2012", "\u2013", "\u2014", "\u2015",
                  "/", "\\", "\u2212", "\u200b", "\ufeff", "\u2060"}


def adv(g):
    st = g[3]
    return st.neww.get(g[11], st.width.get(g[11], st.dw)) / 1000.0 * g[9]


def runs_of(row):
    runs, cur = [], []
    for g in row:
        if cur and g[10] - cur[-1][10] > 1.5 * max(cur[-1][9], g[9]):
            runs.append(cur)
            cur = []
        cur.append(g)
    if cur:
        runs.append(cur)
    return runs


def is_rtl(run):
    ar = sum(1 for g in run if "\u0600" <= g[2] <= "\u06ff" or "\ufb50" <= g[2] <= "\ufdff")
    la = sum(1 for g in run if g[2].isascii() and g[2].isalpha())
    return ar >= la


def describe(run):
    s = "".join(g[2] for g in run)
    return s


def collect(glyphs):
    """[(y, run, start, size, rtl)] sorted by y ascending (top of page = small y ... larger y = lower)."""
    out = []
    for y, row, _txt in F.rows_from_lines(F.lines_of(glyphs)):
        for run in runs_of(row):
            if not run:
                continue
            rtl = is_rtl(run)
            if rtl:
                start = max(g[10] + adv(g) for g in run)
            else:
                start = min(g[10] for g in run)
            out.append((y, run, start, run[0][9], rtl))
    out.sort(key=lambda t: t[0])
    return out


def next_line(allr, i):
    y, run, start, size, rtl = allr[i]
    for y2, run2, start2, size2, rtl2 in allr[i + 1:]:
        dy = y2 - y
        if dy > 2.2 * size:
            break
        if dy < 0.9 * size:
            continue
        if rtl != rtl2:
            continue
        if abs(size2 - size) > 0.03 * size:
            continue
        if abs(start2 - start) > 0.35 * size:
            continue
        return (y2, run2, start2, size2, rtl2)
    return None


BDC = re.compile(rb"/([A-Za-z0-9]+)\s*(?:<<(.*?)>>\s*)?(BDC|BMC)|\bEMC\b", re.S)


def mcid_spans(data):
    """[(start, end, mcid)] for every marked-content region that carries an MCID, nested included.

    The dictionary is matched with `.*?`: a BDC whose dictionary we do not parse (an /ActualText span) must
    still be PUSHED, or its EMC pops the enclosing region and the line loses its element. Measured on the
    raw guide: the first version matched only MCID dictionaries, so every /Span EMC popped one level early
    and the second line of each cell looked unmarked.
    """
    spans, stack = [], []
    for m in BDC.finditer(data):
        if m.group(0) == b"EMC":
            if stack:
                start, mcid = stack.pop()
                if mcid is not None:
                    spans.append((start, m.end(), mcid))
        else:
            mcid = None
            if m.group(2):
                mm = re.search(rb"/MCID\s+(\d+)", m.group(2))
                if mm:
                    mcid = int(mm.group(1))
            stack.append((m.start(), mcid))
    return spans


def mcids_at(spans, pos):
    return {mcid for s, e, mcid in spans if s <= pos < e}


def logical_text(run, rtl):
    s = "".join(g[2] for g in run)
    return s[::-1] if rtl else s


def candidates(glyphs, data=None):
    allr = collect(glyphs)
    spans = mcid_spans(data) if data is not None else None
    sites, cross = [], 0
    for i, (y, run, start, size, rtl) in enumerate(allr):
        if run[0][2].isspace():
            continue
        nxt = next_line(allr, i)
        if nxt is None:
            continue
        if spans is not None:
            here = mcids_at(spans, run[0][4])
            there = mcids_at(spans, nxt[1][0][4])
            if not (here & there):
                cross += 1
                continue
        first_char = logical_text(run, rtl)[0]          # the line's last logical char
        nfirst = logical_text(nxt[1], nxt[4])[-1]       # the next line's first logical char
        if first_char in NO_SPACE_AFTER or first_char.isspace() or nfirst.isspace():
            continue
        sites.append({"y": y, "run": run, "next": nxt, "first": first_char, "nfirst": nfirst,
                      "last_word": logical_text(run, rtl).split(" ")[0],
                      "next_word": logical_text(nxt[1], nxt[4]).split(" ")[-1]})
    if data is not None:
        candidates.cross = cross
    return sites


def empty_space_cid(st, cache):
    key = id(st)
    cid = cache.get(key)
    if cid is not None:
        return cid
    for c in sorted(st.empty):
        if c not in st.old and c not in st.map:
            cache[key] = c
            st.map[c] = " "
            return c
    return None


def insert_sites(data, fontmap, st_of, stats, variant="A", verbose=False):
    glyphs = F.stream_glyphs(data, fontmap, st_of)
    sites = candidates(glyphs, data)
    stats["line_end_cross_element"] += getattr(candidates, "cross", 0)
    cache, cache2, inserts = {}, {}, []
    for s in sites:
        run = s["run"]
        rtl = is_rtl(run)
        first = run[0]
        st = first[3]
        cid = empty_space_cid(st, cache)
        if cid is None:
            stats["line_end_space_no_cid"] += 1
            continue
        width = st.width.get(cid, st.dw) / 1000.0 * first[9]
        pre_start = max(0, first[4] - 400)
        matches = list(re.finditer(rb"1 0 0 -1 ([\d.]+) ([\d.]+) Tm\n", data[pre_start:first[4]]))
        if not matches:
            continue
        match = matches[-1]
        x, y = float(match.group(1)), float(match.group(2))
        at = pre_start + match.start()
        if rtl:
            at = pre_start + match.start()
            if variant == "A":
                inserts.append((at, b"1 0 0 -1 %.7f %.7f Tm\n<%04X> Tj\n" % (x - width, y, cid)))
            elif variant == "B":
                # end of the line's own show sequence: the space inherits the RTL bidi level of the last glyph
                end = max(g[7] for g in run)
                inserts.append((end, b"1 0 0 -1 %.7f %.7f Tm\n<%04X> Tj\n" % (x - width, y, cid)))
            elif variant == "E":
                # end of the PREVIOUS text object: the space inherits that object's last bidi level and
                # starts the new line itself, so the line's own run keeps its order (no mixed-bidi merge).
                prev = None
                for m in re.finditer(rb"\bET\b", data[:at]):
                    prev = m
                prev_et = prev.start() if prev else -1
                tf = None
                for t in re.finditer(rb"(/F\w+)\s+([\d.]+)\s+Tf", data[:prev_et if prev_et > 0 else 0]):
                    tf = t
                if prev_et < 0 or tf is None:
                    stats["line_end_space_prev_unresolved"] += 1
                    continue
                F2 = fontmap.get(tf.group(1).decode())
                st2 = st_of(F2) if F2 is not None and F2.get("/Subtype") == "/Type0" else None
                cid2 = empty_space_cid(st2, cache2) if st2 is not None else None
                if cid2 is None:
                    stats["line_end_space_prev_unresolved"] += 1
                    continue
                w2 = st2.width.get(cid2, st2.dw) / 1000.0 * float(tf.group(2))
                inserts.append((prev_et, b"1 0 0 -1 %.7f %.7f Tm\n<%04X> Tj\n" % (x - w2, y, cid2)))
            elif variant == "C":
                inserts.append((at, b"1 0 0 -1 %.7f %.7f Tm\n<%04X> Tj\n" % (x, y, cid)))
            elif variant == "D":
                st.neww[cid] = 0.0
                inserts.append((at, b"1 0 0 -1 %.7f %.7f Tm\n<%04X> Tj\n" % (x, y, cid)))
        else:
            # LTR: put the space after the run's last glyph, at its pen.
            last = run[-1]
            inserts.append((last[7], b"1 0 0 -1 %.7f %.7f Tm\n<%04X> Tj\n" % (last[10] + adv(last), y, cid)))
        stats["line_end_space"] += 1
        if verbose:
            print("  %8.1f %-28r -> %r" % (s["y"], s["last_word"], s["next_word"]))
    if not inserts:
        return data
    out, last = [], 0
    for at, ins in sorted(inserts):
        out.append(data[last:at])
        out.append(ins)
        last = at
    out.append(data[last:])
    return b"".join(out)


def make(variant):
    def fn(data, fontmap, st_of, stats):
        if variant == "none":
            return data
        return insert_sites(data, fontmap, st_of, stats, variant=variant,
                            verbose=bool(len(sys.argv) > 2 and "--dump" in sys.argv))
    return fn


if __name__ == "__main__":
    raw = sys.argv[1]
    variant = "A"
    dump = "--dump" in sys.argv
    for a in sys.argv[2:]:
        if a.startswith("--variant="):
            variant = a.split("=", 1)[1]
    # what the detector sees on the INPUT (before any insertion)
    import pikepdf
    pin = pikepdf.open(raw)
    total, skipped, cross = 0, 0, 0
    for pi, page in enumerate(pin.pages):
        states = F.FontStates()
        fontmap = {str(k): v for k, v in page.Resources.get("/Font", {}).items()}
        streams = [page.Contents] if isinstance(page.Contents, pikepdf.Stream) else list(page.Contents)
        for cs in streams:
            data = cs.read_bytes()
            gl = F.stream_glyphs(data, fontmap, states)
            sites = candidates(gl, data)
            cross += getattr(candidates, "cross", 0)
            total += len(sites)
            if dump:
                for s in sites:
                    print("ADD  p%d y=%.1f %r -> %r" % (pi + 1, s["y"], s["last_word"], s["next_word"]))
    F.space_line_end_words = make(variant)
    out = "/tmp/g_%s.pdf" % variant
    F.process(raw, out)
    print("wrote", out, "| candidate sites", total, "| across an element boundary (skipped)", cross)

